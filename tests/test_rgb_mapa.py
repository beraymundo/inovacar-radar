"""Cor natural (RGB) e camadas opcionais do mapa, sem internet."""

import json

import geopandas as gpd
import numpy as np
import rasterio
from PIL import Image

from inovacar.base_atualizada import gerar_base_atualizada
from inovacar.cruzamento import cruzar
from inovacar.mapa import mapa_html
from inovacar.mosaico import estirar, gravar_saidas_rgb
from tests.conftest import CRS, EPSG


def _rgb(n=40):
    rng = np.random.default_rng(1)
    rgb = rng.uniform(0.02, 0.3, (3, n, n)).astype(np.float32)
    rgb[:, :5, :5] = np.nan
    return rgb


def test_estirar_reserva_zero_para_sem_dado():
    img, lo, hi = estirar(_rgb())
    assert img.dtype == np.uint8 and hi > lo
    assert (img[:, :5, :5] == 0).all() and img[:, 10:, 10:].min() >= 1
    # estiramento fixo e reaproveitavel entre epocas
    img2, lo2, hi2 = estirar(_rgb(), lo, hi)
    assert (lo2, hi2) == (lo, hi) and np.array_equal(img, img2)


def test_gravar_saidas_rgb(cenario, tmp_path):
    from rasterio.transform import from_origin

    t = from_origin(500000.0, 9000000.0, 20, 20)
    rel = gravar_saidas_rgb(_rgb(), t, CRS, tmp_path / "rgb_base.tif", extra={"n": 1})
    assert (tmp_path / "rgb_base.tif").exists() and (tmp_path / "rgb_base.json").exists()
    png = Image.open(tmp_path / "rgb_base.png")
    assert png.mode == "RGBA" and rel["pct_pixels_sem_dado"] > 0
    sul, oeste, norte, leste = rel["limites_wgs84_sul_oeste_norte_leste"]
    assert sul < norte and oeste < leste
    with rasterio.open(tmp_path / "rgb_base.tif") as src:
        assert src.count == 3 and src.dtypes[0] == "uint8"


def test_mapa_camadas_e_anonimizacao(cenario, tmp_path):
    pasta = cenario["pasta"]
    perda = gpd.GeoDataFrame(
        {"id_perda": [1], "area_ha": [16.0]}, geometry=[cenario["caixa"](20, 60, 20, 60)], crs=CRS
    )
    res, _ = cruzar(perda, cenario["imoveis"], EPSG)
    limite = gpd.read_file(pasta / "limite.gpkg")
    # perda.tif sintetico com a mesma grade do mosaico, para gerar a base atualizada
    with rasterio.open(pasta / "mosaico_base.tif") as m:
        perfil = m.profile
    perfil.update(count=1, dtype="uint8", nodata=255)
    chaves = ("driver", "height", "width", "crs", "transform", "dtype", "count", "nodata")
    with rasterio.open(tmp_path / "perda.tif", "w", **{k: perfil[k] for k in chaves}) as dst:
        a = np.zeros((perfil["height"], perfil["width"]), np.uint8)
        a[20:60, 20:60] = 1
        dst.write(a, 1)
    gerar_base_atualizada(
        pasta / "cobertura.tif", tmp_path / "perda.tif", [3], tmp_path / "base_atualizada.tif"
    )
    from rasterio.transform import from_origin

    gravar_saidas_rgb(
        _rgb(), from_origin(500000.0, 9000000.0, 20, 20), CRS, tmp_path / "rgb_base.tif"
    )
    gravar_saidas_rgb(
        _rgb(), from_origin(500000.0, 9000000.0, 20, 20), CRS, tmp_path / "rgb_final.tif"
    )

    kw = dict(
        base_atualizada=tmp_path / "base_atualizada.tif",
        rgb_antes=tmp_path / "rgb_base.tif",
        rgb_depois=tmp_path / "rgb_final.tif",
    )
    publico = mapa_html(limite, perda, res, tmp_path / "pub.html", **kw).read_text(encoding="utf-8")
    for nome in ("Vegetacao nativa da base", "Base atualizada", "Cor natural antes",
                 "Cor natural depois", "Legenda"):  # fmt: skip
        assert nome in publico
    # anonimizado: sem contorno nem tooltip de imovel; so os poligonos de indicio
    assert "Imovel 01" not in publico and "Imovel, prioridade" not in publico
    assert "Imoveis com perda" not in publico and "Posicao na lista" not in publico
    assert "data:image/png;base64" in publico
    assert '"A"' not in publico and "cod_imovel" not in publico

    interno = mapa_html(limite, perda, res, tmp_path / "int.html", anonimizar=False).read_text(
        encoding="utf-8"
    )
    assert "cod_imovel" in interno and "Cor natural antes" not in interno
    assert json.loads(json.dumps({"ok": 1}))  # sanidade
