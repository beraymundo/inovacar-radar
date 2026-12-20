"""Base de vegetacao atualizada: base MapBiomas (30 m) menos a perda detectada (10 m).

Produto: GeoTIFF COG em 10 m, uint8, com os valores
    0 = sem vegetacao nativa na base;
    1 = vegetacao nativa da base e sem perda detectada (vegetacao nativa atualizada);
    2 = vegetacao nativa da base com perda detectada (removida).
Processa em faixas de linhas, sem carregar a cena inteira.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.shutil import copy as rio_copy
from rasterio.warp import reproject
from rasterio.windows import Window
from rasterio.windows import transform as janela_transform

VALOR_SEM_VEGETACAO = 0
VALOR_VEGETACAO = 1
VALOR_REMOVIDA = 2
FAIXA_LINHAS = 512


def gerar_base_atualizada(
    cobertura_tif: Path,
    perda_tif: Path,
    classes_nativas: list[int],
    saida_tif: Path,
    faixa: int = FAIXA_LINHAS,
) -> dict:
    """Grava a base atualizada (COG, 10 m) e devolve o resumo em hectares.

    A grade de saida e a de `perda_tif`. A base e reamostrada por vizinho mais proximo.
    `indice_defasagem_pct` = ha removidos / ha de vegetacao nativa na base * 100.
    """
    saida_tif = Path(saida_tif)
    saida_tif.parent.mkdir(parents=True, exist_ok=True)
    temporario = saida_tif.with_suffix(".tmp.tif")
    veg_px = removida_px = 0
    with rasterio.open(perda_tif) as perda, rasterio.open(cobertura_tif) as cob:
        area_px_ha = abs(perda.transform.a * perda.transform.e) / 10_000
        perfil = dict(
            driver="GTiff", dtype="uint8", count=1, height=perda.height, width=perda.width,
            crs=perda.crs, transform=perda.transform, nodata=255, tiled=True,
            blockxsize=256, blockysize=256, compress="deflate",
        )  # fmt: skip
        with rasterio.open(temporario, "w", **perfil) as dst:
            for linha in range(0, perda.height, faixa):
                janela = Window(0, linha, perda.width, min(faixa, perda.height - linha))
                p = perda.read(1, window=janela) == 1
                classes = np.zeros((janela.height, janela.width), dtype=np.int32)
                reproject(
                    source=rasterio.band(cob, 1), destination=classes,
                    dst_transform=janela_transform(janela, perda.transform), dst_crs=perda.crs,
                    resampling=Resampling.nearest, dst_nodata=0,
                )  # fmt: skip
                veg = np.isin(classes, classes_nativas)
                saida = np.full(classes.shape, VALOR_SEM_VEGETACAO, dtype=np.uint8)
                saida[veg & ~p] = VALOR_VEGETACAO
                saida[veg & p] = VALOR_REMOVIDA
                dst.write(saida, 1, window=janela)
                veg_px += int(veg.sum())
                removida_px += int((veg & p).sum())
    try:
        rio_copy(temporario, saida_tif, driver="COG", compress="deflate")
    finally:
        temporario.unlink(missing_ok=True)

    veg_ha = veg_px * area_px_ha
    removida_ha = removida_px * area_px_ha
    return {
        "vegetacao_base_ha": round(veg_ha, 2),
        "vegetacao_removida_ha": round(removida_ha, 2),
        "vegetacao_atualizada_ha": round(veg_ha - removida_ha, 2),
        "indice_defasagem_pct": round(removida_ha / veg_ha * 100, 3) if veg_ha > 0 else 0.0,
        "classes_nativas": [int(c) for c in classes_nativas],
        "legenda": {
            "0": "sem vegetacao nativa na base",
            "1": "vegetacao nativa atualizada",
            "2": "vegetacao nativa da base removida (perda detectada)",
        },  # fmt: skip
        "arquivo": str(saida_tif),
    }


def gerar_estavel(
    base_atualizada_tif: Path, saida_tif: Path, faixa: int = FAIXA_LINHAS
) -> dict:
    """Raster 0/1 de vegetacao estavel (base nativa e sem perda), na grade da base atualizada.

    1 = valor 1 de base_atualizada.tif. Processa em faixas de linhas.
    """
    saida_tif = Path(saida_tif)
    saida_tif.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with rasterio.open(base_atualizada_tif) as src:
        perfil = dict(
            driver="GTiff", dtype="uint8", count=1, height=src.height, width=src.width,
            crs=src.crs, transform=src.transform, nodata=255, tiled=True,
            blockxsize=256, blockysize=256, compress="deflate",
        )  # fmt: skip
        with rasterio.open(saida_tif, "w", **perfil) as dst:
            for linha in range(0, src.height, faixa):
                jan = Window(0, linha, src.width, min(faixa, src.height - linha))
                est = (src.read(1, window=jan) == VALOR_VEGETACAO).astype(np.uint8)
                dst.write(est, 1, window=jan)
                n += int(est.sum())
    return {"pixels_estaveis": n, "arquivo": str(saida_tif)}
