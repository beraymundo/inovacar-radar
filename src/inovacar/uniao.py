"""Uniao das deteccoes de varias epocas (produto atual): OU das mascaras de perda."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import shapes
from scipy import ndimage
from shapely.geometry import shape

from inovacar.deteccao import AREA_MIN_HA, _crs_metrico, gravar_mascara, limpar_ruido


def ler_perdas(caminhos: dict[str, Path]) -> tuple[dict[str, np.ndarray], object, object]:
    """Le os perda.tif (rotulo -> mascara booleana). Erro claro se a grade diferir."""
    mascaras: dict[str, np.ndarray] = {}
    ref = None
    for rotulo, caminho in caminhos.items():
        with rasterio.open(caminho) as src:
            grade = (src.crs, src.transform, src.shape)
            if ref is None:
                ref = grade
            elif grade != ref:
                raise ValueError(
                    f"Grade diferente em '{rotulo}' ({caminho}): as perdas precisam ter o mesmo "
                    "CRS, a mesma origem/resolucao e o mesmo tamanho para serem unidas."
                )
            mascaras[rotulo] = src.read(1) == 1
    if ref is None:
        raise ValueError("Nenhuma epoca informada para unir.")
    return mascaras, ref[1], ref[0]


def _nome_epoca(rotulos: list[str]) -> str:
    return " e ".join(rotulos)


def unir_mascaras(
    mascaras: dict[str, np.ndarray],
    transform,
    crs,
    area_min_ha: float = AREA_MIN_HA,
    resolucao: float = 10.0,
) -> tuple[np.ndarray, gpd.GeoDataFrame]:
    """OU das mascaras, mesma limpeza (abertura + area minima) e poligonos com epoca_deteccao.

    `mascaras` mapeia o rotulo da epoca (ex.: "2025") para a mascara. O atributo
    `epoca_deteccao` lista, em ordem, as epocas cuja mascara toca o poligono (ex.: "2025 e 2026").
    """
    if not _crs_metrico(crs):
        raise ValueError(f"unir precisa de CRS metrico (area em hectares); recebeu {crs}.")
    rotulos = list(mascaras)
    formas = {m.shape for m in mascaras.values()}
    if len(formas) != 1:
        raise ValueError("As mascaras precisam ter o mesmo tamanho.")
    uniao = np.zeros(next(iter(formas)), bool)
    for m in mascaras.values():
        uniao |= m
    uniao = limpar_ruido(uniao, area_min_ha, resolucao)
    estrutura = np.ones((3, 3), int)
    ids, n = ndimage.label(uniao, structure=estrutura)
    # quais epocas tocam cada mancha (8-conectada, igual a vetorizacao)
    toca = {
        r: np.bincount(ids[m & uniao], minlength=n + 1) > 0 for r, m in mascaras.items()
    }
    geoms, rotulos_id = [], []
    for g, v in shapes(ids.astype(np.int32), mask=uniao, transform=transform, connectivity=8):
        geoms.append(shape(g))
        rotulos_id.append(int(v))
    gdf = gpd.GeoDataFrame({"_id": rotulos_id}, geometry=geoms, crs=crs)
    gdf["epoca_deteccao"] = [
        _nome_epoca([r for r in rotulos if toca[r][i]]) for i in gdf["_id"]
    ]
    gdf = gdf.drop(columns="_id")
    gdf["area_ha"] = gdf.geometry.area / 10_000
    gdf = gdf[gdf["area_ha"] >= area_min_ha].reset_index(drop=True)
    gdf["id_perda"] = np.arange(1, len(gdf) + 1)
    return uniao, gdf[["id_perda", "area_ha", "epoca_deteccao", "geometry"]]


def resumir(gdf: gpd.GeoDataFrame, rotulos: list[str]) -> dict:
    """Contagens e hectares por epoca_deteccao."""
    por = {}
    for r, sub in gdf.groupby("epoca_deteccao"):
        por[r] = {"n_poligonos": int(len(sub)), "area_ha": round(float(sub["area_ha"].sum()), 2)}
    return {
        "epocas_unidas": rotulos,
        "n_poligonos": int(len(gdf)),
        "area_ha": round(float(gdf["area_ha"].sum()), 2),
        "por_epoca_deteccao": por,
    }


def unir(
    caminhos: dict[str, Path],
    pasta_saida: Path,
    area_min_ha: float = AREA_MIN_HA,
    resolucao: float = 10.0,
) -> dict:
    """Le os perda.tif, une e grava perda.tif, perda.gpkg e uniao.json em pasta_saida."""
    mascaras, transform, crs = ler_perdas(caminhos)
    uniao, gdf = unir_mascaras(mascaras, transform, crs, area_min_ha, resolucao)
    pasta_saida = Path(pasta_saida)
    pasta_saida.mkdir(parents=True, exist_ok=True)
    gravar_mascara(pasta_saida / "perda.tif", uniao, transform, crs)
    gdf.to_file(pasta_saida / "perda.gpkg", layer="perda", driver="GPKG")
    res = resumir(gdf, list(mascaras))
    res["por_epoca_original_ha"] = {
        r: round(float(m.sum()) * resolucao**2 / 10_000, 2) for r, m in mascaras.items()
    }
    return res
