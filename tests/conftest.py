"""Dados sinteticos pequenos compartilhados pelos testes (sem internet)."""

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from inovacar.mosaico import gravar_cog

EPSG = 31983
CRS = f"EPSG:{EPSG}"
N = 200  # 200 x 200 pixels de 10 m = 2 km x 2 km
X0, Y0 = 500000.0, 9000000.0


@pytest.fixture
def cenario(tmp_path):
    """Mosaicos base/final, cobertura 30 m, limite, imoveis e PRODES sinteticos."""
    transform = from_origin(X0, Y0, 10, 10)
    refl = np.zeros((3, N, N), np.float32)
    # vegetacao densa: red 0.04, nir 0.40 -> NDVI ~0.82
    refl[0], refl[1], refl[2] = 0.04, 0.40, 0.15
    base = refl.copy()
    final = refl.copy()
    # desmatamento 1: linhas 20-60, colunas 20-60 (16 ha); desmatamento 2: 100-110 (1 ha)
    for r0, r1, c0, c1 in ((20, 60, 20, 60), (100, 110, 100, 110)):
        final[0, r0:r1, c0:c1] = 0.20
        final[1, r0:r1, c0:c1] = 0.25
    # area nao vegetacao nativa (classe 21) com queda: nao deve contar
    final[0, 150:190, 20:60] = 0.20
    final[1, 150:190, 20:60] = 0.25
    gravar_cog(tmp_path / "mosaico_base.tif", base, transform, CRS)
    gravar_cog(tmp_path / "mosaico_final.tif", final, transform, CRS)

    # cobertura a 30 m (66 x 66 aprox.): classe 3 (floresta) exceto bloco classe 21
    n30 = N // 3 + 1
    classes = np.full((n30, n30), 3, np.uint8)
    classes[int(150 / 3) : int(190 / 3) + 1, 0 : int(60 / 3) + 1] = 21
    with rasterio.open(
        tmp_path / "cobertura.tif", "w", driver="GTiff", dtype="uint8", count=1,
        height=n30, width=n30, crs=CRS, transform=from_origin(X0, Y0, 30, 30), nodata=0,
    ) as dst:  # fmt: skip
        dst.write(classes, 1)

    def caixa(r0, r1, c0, c1):
        return box(X0 + c0 * 10, Y0 - r1 * 10, X0 + c1 * 10, Y0 - r0 * 10)

    limite = gpd.GeoDataFrame({"nome": ["x"]}, geometry=[caixa(0, N, 0, N)], crs=CRS)
    limite.to_file(tmp_path / "limite.gpkg", driver="GPKG")
    # dois imoveis sobrepostos na area 1 e um imovel sem perda
    imoveis = gpd.GeoDataFrame(
        {"cod_imovel": ["A", "B", "C"]},
        geometry=[caixa(10, 70, 10, 70), caixa(40, 80, 40, 80), caixa(120, 190, 120, 190)],
        crs=CRS,
    )
    imoveis.to_file(tmp_path / "imoveis.gpkg", driver="GPKG")
    prodes = gpd.GeoDataFrame(
        {"year": [2025, 2025]},
        geometry=[caixa(20, 60, 20, 60), caixa(100, 110, 100, 110)],
        crs=CRS,
    )
    prodes.to_file(tmp_path / "prodes.gpkg", driver="GPKG")
    return dict(pasta=tmp_path, transform=transform, imoveis=imoveis, caixa=caixa)
