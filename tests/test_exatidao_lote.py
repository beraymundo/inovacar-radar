"""Testes offline de scripts/exatidao_lote.py (dados sinteticos)."""

import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import exatidao_lote as el  # noqa: E402

EPSG = 31983
X0, Y0 = 500000.0, 9000000.0


def _quadro(col0, col1):
    """Faixa vertical de um quadrado de 1 km, entre as colunas (em metros)."""
    return box(X0 + col0, Y0 - 1000, X0 + col1, Y0)


def test_elegivel_so_exclui_pode_ter_voltado():
    valores = [None, np.nan, "so_deter", "so_radar;pode_ter_voltado", "pode_ter_voltado",
               "prodes_preliminar"]  # fmt: skip
    assert el.elegivel(valores).tolist() == [True, True, True, False, False, True]


def test_variantes_respeitam_o_corte_e_a_falta_de_prodes():
    v = el.variantes([2023, 2024, 2025, np.nan], ["pode_ter_voltado", None, None, None], 2024)
    assert v["original"].tolist() == [False] * 4
    assert v["todas"].tolist() == [True, True, False, False]
    assert v["lote"].tolist() == [False, True, False, False]


def test_metricas_de_uma_matriz_conhecida():
    m = el.metricas([50, 10, 20, 120])  # nenhum, so regua, so mapa, ambos
    assert m["concordancia_pct"] == pytest.approx(85.0)
    assert m["omissao_pct"] == pytest.approx(100 * 10 / 130)
    assert m["comissao_pct"] == pytest.approx(100 * 20 / 140)
    assert m["f1"] == pytest.approx(240 / 270)
    assert m["vegetacao_mapa_ha"] == pytest.approx(1.4)


def test_comparar_usa_o_limiar():
    assert el.comparar({"f1": 0.8405}, {"f1": 0.8400}) == "sem efeito"
    assert el.comparar({"f1": 0.842}, {"f1": 0.840}) == "sobe"
    assert el.comparar({"f1": 0.838}, {"f1": 0.840}) == "desce"


@pytest.mark.parametrize("faixa", [7, 1024])
def test_medir_em_faixas(tmp_path, faixa):
    """Mapa: 0-800 m. Regua: 0-600 m. Manchas: 600-700 elegivel, 700-800 antiga, 0-100 de 2025."""
    crs = f"EPSG:{EPSG}"
    limite = gpd.GeoDataFrame(geometry=[_quadro(0, 1000)], crs=crs)
    veg = gpd.GeoDataFrame(geometry=[_quadro(0, 800)], crs=crs)
    manchas = gpd.GeoDataFrame(
        {"prodes_ano": [2024.0, 2015.0, 2025.0], "a_conferir": [None, "pode_ter_voltado", None]},
        geometry=[_quadro(600, 700), _quadro(700, 800), _quadro(0, 100)],
        crs=crs,
    )
    classes = np.full((100, 100), 15, "uint8")
    classes[:, :60] = 3
    tif = tmp_path / "regua.tif"
    with rasterio.open(
        tif, "w", driver="GTiff", height=100, width=100, count=1, dtype="uint8", crs=crs,
        transform=from_origin(X0, Y0, 10, 10), nodata=0,
    ) as dst:  # fmt: skip
        dst.write(classes, 1)
    res = el.medir(limite, veg, manchas, tif, EPSG, 2024, [3], [0], faixa=faixa)
    v = res["variantes"]
    assert [v[k]["vegetacao_mapa_ha"] for k in ("original", "todas", "lote")] == [80, 60, 70]
    assert v["todas"]["f1"] == 1.0
    assert v["lote"]["comissao_pct"] == pytest.approx(100 / 7)
    assert res["diagnostico"]["elegiveis"] == {"ha": 10.0, "pct_regua_sem_vegetacao": 100.0}
    assert res["diagnostico"]["nao_elegiveis"]["ha"] == 10.0
    assert res["diagnostico"]["restante"]["pct_regua_sem_vegetacao"] == 0.0
    assert res["vegetacao_vetor_ha"] == pytest.approx(80.0)
