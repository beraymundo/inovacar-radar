"""Regra da vizinhanca (scripts/vizinhos_ibge.py), sem rede."""

import sys
from pathlib import Path

import geopandas as gpd
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from vizinhos_ibge import vizinhos  # noqa: E402


def test_trecho_em_comum_conta_e_ponto_nao():
    malha = gpd.GeoDataFrame(
        {"codarea": ["centro", "lado", "canto", "longe"]},
        geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1), box(1, 1, 2, 2), box(5, 5, 6, 6)],
        crs="EPSG:4674",
    )
    assert vizinhos(malha, "centro") == ["lado"]
