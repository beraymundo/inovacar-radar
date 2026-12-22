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
LIMIAR_ANO_ATIPICO = 0.10  # |deslocamento do controle| acima disso: ano atipico (seca, fumaca)
MARGEM_QUEDA_CONTROLE = 0.20  # controle exclui queda > limiar + margem (queda candidata grande)
MIN_PIXELS_CONTROLE = 1000  # controle menor que isso: ajuste desligado (mediana nao confiavel)


BANDAS_INDICES = [1, 2, 3]  # red, nir, swir22 no mosaico gravado


@dataclass
class Limiares:
    queda_ndvi: float = 0.25  # NDVI_base - NDVI_final acima disso
    ndvi_final_max: float = 0.55  # NDVI_final abaixo disso
    queda_nbr: float | None = None  # opcional: dNBR acima disso (None = nao usa)
    # Segunda camada, so para manchas GRANDES (ver docs/experimentos_deteccao.md): perda mais
    # fraca em NDVI, mas marcada no NBR (dNBR alto e NBR final baixo) e extensa o bastante para
    # nao ser ruido. Une-se a primeira camada. None = desligada.
    queda_nbr_grande: float | None = None
    nbr_final_grande: float | None = None
    area_grande_ha: float = 5.0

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
    deslocamento_ndvi: float = 0.0,
    ajustar_ndvi_final: bool = True,
) -> np.ndarray:
    """Mascara booleana de perda de vegetacao nativa.

    `deslocamento_ndvi` (opcional, padrao 0 = sem efeito) e o deslocamento mediano de NDVI
    (final - base) da vegetacao estavel (ver `deslocamento_controle`). A queda passa a ser
    `base - final + deslocamento` (num ano seco o deslocamento e negativo e a queda diminui). Com
    `ajustar_ndvi_final`, o NDVI final tambem e corrigido (`final - deslocamento`) antes de
    comparar com `ndvi_final_max`, para as duas condicoes verem a mesma imagem "de ano normal".
    """
    lim = limiares or Limiares()
    tem_nbr = nbr_base is not None and nbr_final is not None
    with np.errstate(invalid="ignore"):
        if deslocamento_ndvi:
            queda = ndvi_base - ndvi_final + deslocamento_ndvi
            final_cmp = ndvi_final - deslocamento_ndvi if ajustar_ndvi_final else ndvi_final
        else:
            queda = ndvi_base - ndvi_final
            final_cmp = ndvi_final
        perda = vegetacao & (queda > lim.queda_ndvi) & (final_cmp < lim.ndvi_final_max)
        if lim.queda_nbr is not None and tem_nbr:
            perda &= (nbr_base - nbr_final) > lim.queda_nbr
        grande = None
        if lim.queda_nbr_grande is not None and lim.nbr_final_grande is not None and tem_nbr:
            grande = (
                vegetacao
                & ((nbr_base - nbr_final) > lim.queda_nbr_grande)
                & (nbr_final < lim.nbr_final_grande)
            )
    ok = np.isfinite(ndvi_base) & np.isfinite(ndvi_final)
    perda &= ok
    if grande is not None:
        grande &= ok
    if not limpar:
        return perda | grande if grande is not None else perda
    perda = limpar_ruido(perda, area_min_ha, resolucao)
    if grande is not None:
        perda |= limpar_ruido(grande, max(lim.area_grande_ha, area_min_ha), resolucao)
    return perda


def deslocamento_controle(
    ndvi_base: np.ndarray,
    ndvi_final: np.ndarray,
    vegetacao: np.ndarray,
    excluir: np.ndarray | None = None,
    queda_max: float | None = None,
    bloco_linhas: int = 512,
    passo: float = 0.0005,
    min_pixels: int = MIN_PIXELS_CONTROLE,
) -> dict:
    """Deslocamento mediano de NDVI (final - base) num controle de vegetacao estavel.

    Controle = `vegetacao` (nativa da base), fora de `excluir` (ex.: PRODES) e fora dos pixels
    com queda de NDVI maior que `queda_max` (candidatos a perda grande). Calcula em blocos de
    linhas, com histograma de largura `passo` (mediana com erro de ate `passo`), sem copiar a
    cena. Se o controle tiver menos de `min_pixels`, devolve deslocamento 0 e `valido` falso.
    `queda_max` deve ficar acima do limiar de queda (o CLI usa limiar + MARGEM_QUEDA_CONTROLE):
    em ano muito seco a vegetacao estavel sozinha ja passa do limiar e sairia do controle.
    Obs.: cortar a cauda "queda > queda_max" puxa a mediana um pouco para cima (menos negativa);
    o deslocamento e, se algo, subestimado.
    """
    lim = 2.0
    n_bins = int(round(2 * lim / passo))
    hist = np.zeros(n_bins, np.int64)
    total = 0
    for i in range(0, ndvi_base.shape[0], bloco_linhas):
        sl = slice(i, i + bloco_linhas)
        b, f = ndvi_base[sl], ndvi_final[sl]
        with np.errstate(invalid="ignore"):
            sel = vegetacao[sl] & np.isfinite(b) & np.isfinite(f)
            if excluir is not None:
                sel &= ~excluir[sl]
            if queda_max is not None:
                sel &= (b - f) <= queda_max
            d = (f[sel] - b[sel]).astype(np.float64)
        d = d[(d >= -lim) & (d < lim)]
        if d.size:
            hist += np.bincount(((d + lim) / passo).astype(np.int64), minlength=n_bins)[:n_bins]
            total += int(d.size)
    if total < min_pixels:
        aviso = f"controle com {total} pixels (< {min_pixels}): ajuste nao aplicado."
        return dict(deslocamento=0.0, n_pixels=total, valido=False, ano_atipico=False,
                    aviso=aviso)  # fmt: skip
    acumulado = np.cumsum(hist)
    idx = int(np.searchsorted(acumulado, total / 2.0))
    desl = round(float(-lim + (idx + 0.5) * passo), 4)
    atipico = abs(desl) > LIMIAR_ANO_ATIPICO
    aviso = (
        f"ano atipico: deslocamento mediano de NDVI da vegetacao estavel = {desl:+.3f} "
        f"(|desl| > {LIMIAR_ANO_ATIPICO}); o NDVI do ano final foi corrigido por esse valor."
        if atipico else None
    )  # fmt: skip
    return dict(deslocamento=desl, n_pixels=total, valido=True, ano_atipico=atipico, aviso=aviso)


def _crs_metrico(crs) -> bool:
    from pyproj import CRS

    return not CRS.from_user_input(crs).is_geographic


def vetorizar(
    mascara: np.ndarray, transform, crs, area_min_ha: float = AREA_MIN_HA
) -> gpd.GeoDataFrame:
    """Poligonos da mascara; descarta os menores que area_min_ha (CRS metrico)."""
    if not _crs_metrico(crs):
        raise ValueError(f"vetorizar precisa de CRS metrico (area em hectares); recebeu {crs}.")
    # 8-conectado, igual a limpar_ruido: manchas ligadas so na diagonal formam um poligono
    geoms = [
        shape(g) for g, v in shapes(
            mascara.astype(np.uint8), mask=mascara, transform=transform, connectivity=8
        ) if v == 1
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
    # Um mosaico por vez e so as bandas dos indices: os dois inteiros nao precisam caber juntos.
    base, transform, crs = ler_mosaico(mosaico_base, BANDAS_INDICES)
    ndvi_b, nbr_b = indices(base)
    del base
    final, transform2, crs2 = ler_mosaico(mosaico_final, BANDAS_INDICES)
    if crs != crs2:
        raise ValueError("Os mosaicos de base e final precisam estar no mesmo CRS.")
    if transform != transform2 or ndvi_b.shape != final.shape[1:]:
        raise ValueError("Os mosaicos de base e final precisam estar na mesma grade.")
    ndvi_f, nbr_f = indices(final)
    del final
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
