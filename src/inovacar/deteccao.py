"""Deteccao de perda de vegetacao nativa entre dois mosaicos Sentinel-2."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize, shapes
from rasterio.warp import reproject
from scipy import ndimage
from shapely.geometry import shape

from inovacar.mosaico import ler_mosaico

AREA_MIN_HA = 1.0


@dataclass
class Limiares:
    queda_ndvi: float = 0.25  # NDVI_base - NDVI_final acima disso
    ndvi_final_max: float = 0.55  # NDVI_final abaixo disso
    queda_nbr: float | None = None  # opcional: dNBR acima disso (None = nao usa)

    def dict(self) -> dict:
        return asdict(self)


def ndvi(red: np.ndarray, nir: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return (nir - red) / (nir + red)


def nbr(nir: np.ndarray, swir22: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return (nir - swir22) / (nir + swir22)


def indices(mosaico: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """mosaico (3, h, w) = red, nir, swir22 -> (NDVI, NBR)."""
    return ndvi(mosaico[0], mosaico[1]), nbr(mosaico[1], mosaico[2])


def classes_na_grade(cobertura_tif: Path, transform, crs, forma: tuple[int, int]) -> np.ndarray:
    """Raster de classes reamostrado por vizinho mais proximo para a grade de 10 m."""
    destino = np.zeros(forma, dtype=np.int32)
    with rasterio.open(cobertura_tif) as src:
        reproject(
            source=rasterio.band(src, 1),
            destination=destino,
            dst_transform=transform,
            dst_crs=crs,
            resampling=Resampling.nearest,
            dst_nodata=0,
        )
    return destino


def mascara_vegetacao(classes: np.ndarray, classes_nativas: list[int]) -> np.ndarray:
    return np.isin(classes, classes_nativas)


def limpar_ruido(mascara: np.ndarray, area_min_ha: float, resolucao: float = 10.0) -> np.ndarray:
    """Abertura 3x3 (tira pixels isolados) e remocao de manchas menores que area_min_ha."""
    if not mascara.any():
        return mascara
    aberta = ndimage.binary_opening(mascara, structure=np.ones((3, 3), bool))
    rotulos, n = ndimage.label(aberta, structure=np.ones((3, 3), int))
    if n == 0:
        return aberta
    tamanhos = np.bincount(rotulos.ravel())
    min_pixels = area_min_ha * 10_000 / (resolucao**2)
    manter = tamanhos >= min_pixels
    manter[0] = False
    return manter[rotulos]


def detectar_perda(
    ndvi_base: np.ndarray,
    ndvi_final: np.ndarray,
    vegetacao: np.ndarray,
    limiares: Limiares | None = None,
    nbr_base: np.ndarray | None = None,
    nbr_final: np.ndarray | None = None,
    area_min_ha: float = AREA_MIN_HA,
    resolucao: float = 10.0,
    limpar: bool = True,
) -> np.ndarray:
    """Mascara booleana de perda de vegetacao nativa."""
    lim = limiares or Limiares()
    with np.errstate(invalid="ignore"):
        queda = ndvi_base - ndvi_final
        perda = vegetacao & (queda > lim.queda_ndvi) & (ndvi_final < lim.ndvi_final_max)
        if lim.queda_nbr is not None and nbr_base is not None and nbr_final is not None:
            perda &= (nbr_base - nbr_final) > lim.queda_nbr
    perda &= np.isfinite(ndvi_base) & np.isfinite(ndvi_final)
    return limpar_ruido(perda, area_min_ha, resolucao) if limpar else perda


def vetorizar(
    mascara: np.ndarray, transform, crs, area_min_ha: float = AREA_MIN_HA
) -> gpd.GeoDataFrame:
    """Poligonos da mascara; descarta os menores que area_min_ha (CRS metrico)."""
    geoms = [
        shape(g) for g, v in shapes(mascara.astype(np.uint8), mask=mascara, transform=transform)
        if v == 1
    ]  # fmt: skip
    gdf = gpd.GeoDataFrame({"geometry": geoms}, geometry="geometry", crs=crs)
    gdf["area_ha"] = gdf.geometry.area / 10_000
    gdf = gdf[gdf["area_ha"] >= area_min_ha].reset_index(drop=True)
    gdf["id_perda"] = np.arange(1, len(gdf) + 1)
    return gdf


def gravar_mascara(caminho: Path, mascara: np.ndarray, transform, crs) -> None:
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        caminho, "w", driver="GTiff", dtype="uint8", count=1, height=mascara.shape[0],
        width=mascara.shape[1], crs=crs, transform=transform, nodata=255,
        compress="deflate", tiled=True, blockxsize=256, blockysize=256,
    ) as dst:  # fmt: skip
        dst.write(mascara.astype(np.uint8), 1)


def preparar_entradas(
    mosaico_base: Path,
    mosaico_final: Path,
    cobertura_tif: Path,
    classes_nativas: list[int],
    limite: gpd.GeoDataFrame | None = None,
    excluir: gpd.GeoDataFrame | None = None,
) -> dict:
    """Le mosaicos e cobertura e devolve as matrizes na grade comum (NDVI, NBR, vegetacao)."""
    base, transform, crs = ler_mosaico(mosaico_base)
    final, transform2, _ = ler_mosaico(mosaico_final)
    if transform != transform2 or base.shape != final.shape:
        raise ValueError("Os mosaicos de base e final precisam estar na mesma grade.")
    ndvi_b, nbr_b = indices(base)
    ndvi_f, nbr_f = indices(final)
    classes = classes_na_grade(cobertura_tif, transform, crs, ndvi_b.shape)
    veg = mascara_vegetacao(classes, classes_nativas)
    if limite is not None:
        dentro = rasterize(
            [(g, 1) for g in limite.to_crs(crs).geometry], out_shape=ndvi_b.shape,
            transform=transform, fill=0, dtype="uint8",
        ).astype(bool)  # fmt: skip
        veg &= dentro
        ent_dentro = dentro
    else:
        ent_dentro = np.ones(ndvi_b.shape, bool)
    if excluir is not None and len(excluir):
        ja_desmatado = rasterize(
            [(g, 1) for g in excluir.to_crs(crs).geometry if g is not None and not g.is_empty],
            out_shape=ndvi_b.shape, transform=transform, fill=0, dtype="uint8",
        ).astype(bool)  # fmt: skip
        veg &= ~ja_desmatado
    return dict(ndvi_base=ndvi_b, ndvi_final=ndvi_f, nbr_base=nbr_b, nbr_final=nbr_f,
                vegetacao=veg, dentro=ent_dentro, transform=transform, crs=crs)  # fmt: skip
