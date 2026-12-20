"""Testes da uniao das deteccoes de duas epocas (comando 'unir')."""

import json

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from inovacar.cli import main
from inovacar.deteccao import gravar_mascara
from inovacar.uniao import ler_perdas, unir, unir_mascaras

CRS = "EPSG:31983"
TR = from_origin(500000, 9000000, 10, 10)


def _mascaras():
    a = np.zeros((60, 60), bool)
    b = np.zeros((60, 60), bool)
    a[5:20, 5:20] = True      # so 2025 (2,25 ha)
    b[45:58, 40:55] = True    # so 2026 (1,95 ha)
    a[25:30, 25:35] = True    # 2025 e 2026 tocam a mesma mancha
    b[28:40, 25:35] = True
    b[0:3, 50:53] = True      # 0,09 ha: some na limpeza
    return {"2025": a, "2026": b}


def test_uniao_ou_e_epoca_deteccao():
    uniao, gdf = unir_mascaras(_mascaras(), TR, CRS)
    assert uniao[10, 10] and uniao[50, 45] and uniao[26, 30]
    assert not uniao[1, 51]  # limpeza de area minima
    por = dict(zip(gdf["area_ha"].round(2), gdf["epoca_deteccao"], strict=True))
    assert por[2.25] == "2025" and por[1.95] == "2026"
    assert set(gdf["epoca_deteccao"]) == {"2025", "2026", "2025 e 2026"}
    assert gdf.crs.to_string() == CRS
    assert list(gdf["id_perda"]) == list(range(1, len(gdf) + 1))


def test_uniao_grava_arquivos(tmp_path):
    cam = {}
    for r, m in _mascaras().items():
        cam[r] = tmp_path / f"perda_{r}.tif"
        gravar_mascara(cam[r], m, TR, CRS)
    res = unir(cam, tmp_path / "produto")
    assert res["n_poligonos"] == 3
    assert set(res["por_epoca_deteccao"]) == {"2025", "2026", "2025 e 2026"}
    gdf = gpd.read_file(tmp_path / "produto" / "perda.gpkg")
    assert "epoca_deteccao" in gdf.columns
    with rasterio.open(tmp_path / "produto" / "perda.tif") as s:
        assert s.read(1).sum() * 100 / 10_000 == pytest.approx(res["area_ha"], abs=0.01)


def test_uniao_grade_diferente_da_erro_claro(tmp_path):
    a, b = tmp_path / "a.tif", tmp_path / "b.tif"
    gravar_mascara(a, np.zeros((10, 10), bool), TR, CRS)
    gravar_mascara(b, np.zeros((10, 12), bool), TR, CRS)
    with pytest.raises(ValueError, match="mesmo"):
        ler_perdas({"2025": a, "2026": b})


def test_uniao_crs_geografico_recusado():
    with pytest.raises(ValueError, match="metrico"):
        unir_mascaras(_mascaras(), TR, "EPSG:4326")


def test_cli_unir_e_cruzar_com_epoca_produto(tmp_path):
    raiz = tmp_path
    (raiz / "config").mkdir()
    (raiz / "config" / "area.yaml").write_text(
        "nome: Area\nepsg: 31983\nepocas:\n"
        "  validacao:\n    antes: ['2024-06-01','2024-08-31']\n"
        "    depois: ['2025-06-01','2025-08-31']\n"
        "  atual:\n    antes: ['2024-06-01','2024-08-31']\n"
        "    depois: ['2026-06-01','2026-08-31']\n",
        encoding="utf-8",
    )
    for ep, r in (("validacao", "2025"), ("atual", "2026")):
        gravar_mascara(raiz / "saidas" / "area" / ep / "perda.tif", _mascaras()[r], TR, CRS)
    assert main(["unir", "--config", str(raiz / "config" / "area.yaml"),
                 "--epocas", "validacao", "atual", "--saida-epoca", "produto"]) == 0  # fmt: skip
    pasta = raiz / "saidas" / "area" / "produto"
    uniao = json.loads((pasta / "uniao.json").read_text(encoding="utf-8"))
    assert uniao["n_poligonos"] == 3 and (pasta / "perda.gpkg").exists()


def test_cli_unir_sem_perda_da_erro(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "area.yaml").write_text(
        "nome: A\nepsg: 31983\nepocas:\n  validacao:\n    antes: ['2024-06-01','2024-08-31']\n"
        "    depois: ['2025-06-01','2025-08-31']\n", encoding="utf-8")  # fmt: skip
    with pytest.raises(SystemExit, match="detectar"):
        main(["unir", "--config", str(tmp_path / "config" / "area.yaml"), "--epocas", "validacao"])


def test_cruzar_com_epoca_deteccao_gera_colunas_por_epoca(cenario):
    from inovacar.cruzamento import cruzar
    from tests.conftest import EPSG

    perda = gpd.GeoDataFrame(
        {"id_perda": [1, 2], "area_ha": [16.0, 1.0],
         "epoca_deteccao": ["2025", "2026"]},
        geometry=[cenario["caixa"](20, 60, 20, 60), cenario["caixa"](100, 110, 100, 110)],
        crs=CRS,
    )  # fmt: skip
    res, resumo = cruzar(perda, cenario["imoveis"], EPSG)
    a = res[res["cod_imovel"] == "A"].iloc[0]
    assert a["epocas"] == "2025" and a["ha_2025"] == pytest.approx(16.0)
    assert "perda_por_epoca_deteccao_ha" in resumo


def test_perda_por_epoca_e_total_real_e_nao_soma_por_imovel():
    """Poligono fora de imovel e imoveis sobrepostos: o total por epoca nao pode errar."""
    from shapely.geometry import box

    from inovacar.cruzamento import cruzar
    from tests.conftest import EPSG

    # perda 2025: 100 x 100 m = 1 ha, dentro de dois imoveis sobrepostos (conta em dobro por imovel)
    # perda 2026: 1 ha totalmente fora de imoveis
    perda = gpd.GeoDataFrame(
        {"id_perda": [1, 2], "area_ha": [1.0, 1.0], "epoca_deteccao": ["2025", "2026"]},
        geometry=[box(0, 0, 100, 100), box(1000, 1000, 1100, 1100)], crs=CRS,
    )
    imoveis = gpd.GeoDataFrame(
        {"cod_imovel": ["A", "B"]},
        geometry=[box(-50, -50, 200, 200), box(-20, -20, 150, 150)], crs=CRS,
    )
    _, resumo = cruzar(perda, imoveis, EPSG)
    assert resumo["perda_por_epoca_deteccao_ha"] == {
        "2025": pytest.approx(1.0), "2026": pytest.approx(1.0)}
    assert resumo["soma_perda_por_imovel_por_epoca_ha"]["2025"] == pytest.approx(2.0)
    assert "2026" not in resumo["soma_perda_por_imovel_por_epoca_ha"]
    assert sum(resumo["perda_por_epoca_deteccao_ha"].values()) == pytest.approx(
        resumo["perda_total_ha"])


def test_limiares_herdados_pelo_produto(tmp_path):
    from inovacar.cli import _herdar_limiares
    from inovacar.configuracao import Epoca, carregar  # noqa: F401

    (tmp_path / "config").mkdir()
    yml = tmp_path / "config" / "a.yaml"
    yml.write_text(
        "nome: A\nepsg: 31983\nepocas:\n  validacao:\n    antes: ['2024-06-01','2024-08-31']\n"
        "    depois: ['2025-06-01','2025-08-31']\n  atual:\n"
        "    antes: ['2024-06-01','2024-08-31']\n"
        "    depois: ['2026-06-01','2026-08-31']\n", encoding="utf-8")  # fmt: skip
    cfg = carregar(yml)
    for ep, q in (("validacao", 0.25), ("atual", 0.25)):
        d = cfg.saida(ep)
        d.mkdir(parents=True)
        (d / "limiares_usados.json").write_text(
            json.dumps({"queda_ndvi": q, "origem": ep}), encoding="utf-8")
    _herdar_limiares(cfg, ["validacao", "atual"], cfg.saida("produto"))
    g = json.loads((cfg.saida("produto") / "limiares_usados.json").read_text(encoding="utf-8"))
    assert g["queda_ndvi"] == 0.25 and "por_epoca" not in g
    (cfg.saida("atual") / "limiares_usados.json").write_text(
        json.dumps({"queda_ndvi": 0.3}), encoding="utf-8")
    _herdar_limiares(cfg, ["validacao", "atual"], cfg.saida("produto"))
    g = json.loads((cfg.saida("produto") / "limiares_usados.json").read_text(encoding="utf-8"))
    assert set(g["por_epoca"]) == {"2025", "2026"}


def test_mapa_e_relatorio_do_produto(cenario, tmp_path):
    from inovacar.cruzamento import cruzar, gravar
    from inovacar.mapa import mapa_html
    from inovacar.relatorio import gerar_relatorio
    from tests.conftest import EPSG

    perda = gpd.GeoDataFrame(
        {"id_perda": [1, 2], "area_ha": [16.0, 1.0],
         "epoca_deteccao": ["2025", "2025 e 2026"]},
        geometry=[cenario["caixa"](20, 60, 20, 60), cenario["caixa"](100, 110, 100, 110)],
        crs=CRS,
    )  # fmt: skip
    res, _ = cruzar(perda, cenario["imoveis"], EPSG)
    gravar(res, tmp_path)
    uniao = {"por_epoca_deteccao": {"2025": {"n_poligonos": 1, "area_ha": 16.0}}}
    (tmp_path / "uniao.json").write_text(json.dumps(uniao), encoding="utf-8")
    limite = gpd.GeoDataFrame(geometry=[cenario["caixa"](0, 200, 0, 200)], crs=CRS)
    html = mapa_html(limite, perda, res, tmp_path / "m.html").read_text(encoding="utf-8")
    assert "Perda detectada em 2025 e 2026" in html
    rel = gerar_relatorio(tmp_path, "Area", "x", "y", anonimizar=True).read_text(encoding="utf-8")
    assert "rebrota" in rel and "Epoca de deteccao" in rel and "Perda por epoca" in rel


def test_relatorio_do_produto_mostra_acuracia_temporal_so_se_houver_json(tmp_path):
    from inovacar.relatorio import gerar_relatorio

    (tmp_path / "imoveis_prioridade.csv").write_text(
        "ordem,cod_imovel,prioridade\n1,X,alta\n", encoding="utf-8")
    (tmp_path / "uniao.json").write_text(
        json.dumps({"por_epoca_deteccao": {}}), encoding="utf-8")
    sem = gerar_relatorio(tmp_path, "A", "x", "y").read_text(encoding="utf-8")
    assert "teste temporal" not in sem
    (tmp_path / "acuracia_temporal.json").write_text(json.dumps(
        {"referencia": "PRODES/INPE 2025 + 2026 (preliminar)", "escopo": "no municipio todo",
         "precisao": 0.78, "revocacao": 0.7, "f1": 0.74, "nota": "teste temporal"}),
        encoding="utf-8")  # fmt: skip
    com = gerar_relatorio(tmp_path, "A", "x", "y").read_text(encoding="utf-8")
    assert "precisao 0,78, revocacao 0,7, F1 0,74" in com
