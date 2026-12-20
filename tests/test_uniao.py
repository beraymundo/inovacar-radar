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
