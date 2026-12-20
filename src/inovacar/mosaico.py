"""Mosaico Sentinel-2 sem nuvem (mediana por pixel, mascara pelo SCL).

A rede (busca STAC e leitura dos COGs) fica separada do calculo (mascara, mediana e
gravacao), para o calculo poder ser testado sem internet.
"""

from __future__ import annotations

import json
import math
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.shutil import copy as rio_copy
from rasterio.transform import Affine, from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds

URL_STAC = "https://earth-search.aws.element84.com/v1"
COLECAO = "sentinel-2-l2a"
BANDAS = ("red", "nir", "swir22")
# Bandas extras (indice por cena, depois percentil baixo no tempo): pegam o solo exposto que a
# mediana esconde quando o corte aconteceu no meio da epoca. Ficam depois das 3 primeiras, entao
# mosaicos antigos (3 bandas) continuam validos.
BANDAS_EXTRAS = ("ndvi_p", "nbr_p")
PERCENTIL_PADRAO = 25.0
# SCL: 0 sem dado, 1 saturado, 3 sombra de nuvem, 8 e 9 nuvem, 10 cirro, 11 neve
SCL_INVALIDOS = (0, 1, 3, 8, 9, 10, 11)
NODATA_SAIDA = -32768
ESCALA_SAIDA = 10000  # reflectancia gravada como inteiro (x 10000)


# ---------------------------------------------------------------- calculo (offline)


def grade_alinhada(
    limites: tuple[float, float, float, float], resolucao: float = 10.0
) -> tuple[Affine, int, int]:
    """Grade de saida alinhada a multiplos da resolucao (xmin, ymin, xmax, ymax em metros)."""
    xmin, ymin, xmax, ymax = limites
    x0 = math.floor(xmin / resolucao) * resolucao
    y1 = math.ceil(ymax / resolucao) * resolucao
    largura = int(math.ceil((xmax - x0) / resolucao))
    altura = int(math.ceil((y1 - ymin) / resolucao))
    return from_origin(x0, y1, resolucao, resolucao), largura, altura


def blocos(altura: int, largura: int, tamanho: int = 512):
    """Gera janelas (linha0, linha1, col0, col1) cobrindo a grade."""
    for r in range(0, altura, tamanho):
        for c in range(0, largura, tamanho):
            yield r, min(r + tamanho, altura), c, min(c + tamanho, largura)


def mascara_scl(scl: np.ndarray, invalidos: tuple[int, ...] = SCL_INVALIDOS) -> np.ndarray:
    """True onde o pixel e valido segundo o SCL."""
    return ~np.isin(scl, invalidos)


def mediana_mascarada(
    bandas: np.ndarray, scl: np.ndarray, invalidos: tuple[int, ...] = SCL_INVALIDOS
) -> tuple[np.ndarray, np.ndarray]:
    """Mediana por pixel ignorando pixels invalidos.

    bandas: (n_cenas, n_bandas, h, w) em reflectancia, NaN onde nao ha dado.
    scl: (n_cenas, h, w).
    Retorna (mediana (n_bandas, h, w) com NaN onde nenhuma cena e valida,
    contagem (h, w) de cenas validas).
    """
    valido = mascara_scl(scl, invalidos)[:, None, :, :] & np.isfinite(bandas)
    valido_todas = valido.all(axis=1)  # pixel so conta se todas as bandas existem
    dados = np.where(valido_todas[:, None, :, :], bandas, np.nan).astype(np.float32)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mediana = np.nanmedian(dados, axis=0)
    contagem = valido_todas.sum(axis=0).astype(np.uint16)
    return mediana.astype(np.float32), contagem


def percentil_indices(
    bandas: np.ndarray,
    scl: np.ndarray,
    percentil: float = PERCENTIL_PADRAO,
    invalidos: tuple[int, ...] = SCL_INVALIDOS,
) -> np.ndarray:
    """Percentil (no tempo) do NDVI e do NBR calculados cena a cena, ignorando pixels invalidos.

    bandas: (n_cenas, 3, h, w) = red, nir, swir22. Retorna (2, h, w) = (NDVI_p, NBR_p), NaN onde
    nenhuma cena e valida.
    """
    valido = mascara_scl(scl, invalidos)[:, None, :, :] & np.isfinite(bandas)
    valido_todas = valido.all(axis=1)
    red, nir, swir = bandas[:, 0], bandas[:, 1], bandas[:, 2]
    with np.errstate(divide="ignore", invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        ndvi = np.where(valido_todas, (nir - red) / (nir + red), np.nan)
        nbr = np.where(valido_todas, (nir - swir) / (nir + swir), np.nan)
        saida = np.stack(
            [np.nanpercentile(ndvi, percentil, axis=0), np.nanpercentile(nbr, percentil, axis=0)]
        )
    return saida.astype(np.float32)


def reflectancia(dn: np.ndarray, escala: float = 0.0001, deslocamento: float = -0.1) -> np.ndarray:
    """Converte DN do L2A em reflectancia; DN 0 vira NaN."""
    saida = dn.astype(np.float32) * escala + deslocamento
    saida[dn == 0] = np.nan
    return saida


def gravar_cog(
    caminho: Path,
    mediana: np.ndarray,
    transform: Affine,
    crs,
    descricoes: tuple[str, ...] = BANDAS,
) -> None:
    """Grava (n_bandas, h, w) em reflectancia como COG int16 (x 10000)."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    escalado = np.round(mediana * ESCALA_SAIDA)
    # fora do intervalo do int16 vira sem dado (em vez de dar a volta e virar valor negativo)
    ok = np.isfinite(escalado) & (np.abs(escalado) <= 32767)
    inteiro = np.where(ok, escalado, NODATA_SAIDA).astype(np.int16)
    temporario = caminho.with_suffix(".tmp.tif")
    perfil = dict(
        driver="GTiff", dtype="int16", count=inteiro.shape[0], height=inteiro.shape[1],
        width=inteiro.shape[2], crs=crs, transform=transform, nodata=NODATA_SAIDA,
        tiled=True, blockxsize=256, blockysize=256, compress="deflate",
    )  # fmt: skip
    with rasterio.open(temporario, "w", **perfil) as dst:
        dst.write(inteiro)
        for i, d in enumerate(descricoes, start=1):
            dst.set_band_description(i, d)
        dst.update_tags(ESCALA=str(ESCALA_SAIDA))
    try:
        rio_copy(temporario, caminho, driver="COG", compress="deflate")
    finally:
        temporario.unlink(missing_ok=True)


def ler_mosaico(caminho: Path) -> tuple[np.ndarray, Affine, object]:
    """Le um mosaico gravado por `gravar_cog` e devolve reflectancia float32 com NaN."""
    with rasterio.open(caminho) as src:
        bruto = src.read()
        dados = bruto.astype(np.float32)
        dados[bruto == src.nodata] = np.nan
        escala = float(src.tags().get("ESCALA", ESCALA_SAIDA))
        return dados / escala, src.transform, src.crs


# ---------------------------------------------------------------- rede


def buscar_cenas(
    limites_wgs84: tuple[float, float, float, float],
    inicio: str,
    fim: str,
    nuvem_max: float = 60.0,
    max_cenas: int = 40,
    url: str = URL_STAC,
) -> list:
    """Busca cenas no Earth Search; devolve as `max_cenas` com menos nuvem de CADA tile.

    O limite vale por tile MGRS (`grid:code`), para uma tile nublada nao ficar sem cena.
    """
    from pystac_client import Client

    catalogo = Client.open(url)
    busca = catalogo.search(
        collections=[COLECAO],
        bbox=limites_wgs84,
        datetime=f"{inicio}/{fim}",
        query={"eo:cloud_cover": {"lt": nuvem_max}},
        max_items=500,
    )
    itens = sorted(busca.items(), key=lambda i: i.properties.get("eo:cloud_cover", 100))
    por_tile: dict = {}
    escolhidos = []
    for i in itens:
        tile = i.properties.get("grid:code", i.id.split("_")[1] if "_" in i.id else "")
        if por_tile.get(tile, 0) < max_cenas:
            por_tile[tile] = por_tile.get(tile, 0) + 1
            escolhidos.append(i)
    return escolhidos


class _Cena:
    """Leitor de uma cena: abre os COGs sob demanda, ja reprojetados para a grade de saida."""

    def __init__(self, item, crs, transform, largura, altura):
        self.id = item.id
        self.item = item
        self._args = dict(crs=crs, transform=transform, width=largura, height=altura)
        self._fontes: dict[str, tuple] = {}

    def _vrt(self, nome: str):
        if nome not in self._fontes:
            asset = self.item.assets[nome]
            src = rasterio.open(asset.href)
            metodo = Resampling.nearest if nome == "scl" else Resampling.bilinear
            vrt = WarpedVRT(src, resampling=metodo, src_nodata=0, nodata=0, **self._args)
            info = (asset.extra_fields.get("raster:bands") or [{}])[0]
            escala = info.get("scale", 0.0001)
            # Earth Search ja aplica o offset do baseline 04.00+ nos COGs (boa_offset_applied);
            # confirmado medindo vegetacao: com o offset da metadata a reflectancia fica negativa.
            if self.item.properties.get("earthsearch:boa_offset_applied"):
                desloc = 0.0
            else:
                desloc = info.get("offset", -0.1)
            self._fontes[nome] = (src, vrt, escala, desloc)
        return self._fontes[nome]

    def ler(self, janela) -> tuple[np.ndarray, np.ndarray]:
        r0, r1, c0, c1 = janela
        win = rasterio.windows.Window(c0, r0, c1 - c0, r1 - r0)
        bandas = []
        for nome in BANDAS:
            _, vrt, escala, desloc = self._vrt(nome)
            bandas.append(reflectancia(vrt.read(1, window=win), escala, desloc))
        _, vrt_scl, _, _ = self._vrt("scl")
        scl = vrt_scl.read(1, window=win)
        return np.stack(bandas), scl

    def fechar(self):
        for src, vrt, _, _ in self._fontes.values():
            vrt.close()
            src.close()
        self._fontes.clear()


def montar_mosaico(
    limites: tuple[float, float, float, float],
    crs,
    inicio: str,
    fim: str,
    saida_tif: Path,
    resolucao: float = 10.0,
    nuvem_max: float = 60.0,
    max_cenas: int = 40,
    tamanho_bloco: int = 512,
    threads: int = 6,
    url: str = URL_STAC,
    percentil: float = PERCENTIL_PADRAO,
) -> dict:
    """Busca, le, mascara, tira a mediana (e o percentil baixo dos indices) e grava COG e JSON."""
    t0 = time.time()
    saida_tif = Path(saida_tif)
    transform, largura, altura = grade_alinhada(limites, resolucao)
    xmin, ymax = transform.c, transform.f
    caixa = (xmin, ymax - altura * resolucao, xmin + largura * resolucao, ymax)
    wgs = transform_bounds(crs, "EPSG:4326", *caixa)
    itens = buscar_cenas(wgs, inicio, fim, nuvem_max, max_cenas, url)
    if not itens:
        raise RuntimeError(f"Nenhuma cena Sentinel-2 em {inicio}/{fim} para a area.")

    cenas = [_Cena(i, crs, transform, largura, altura) for i in itens]
    mediana = np.full((len(BANDAS) + len(BANDAS_EXTRAS), altura, largura), np.nan, np.float32)
    contagem = np.zeros((altura, largura), dtype=np.uint16)
    ambiente = rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
        GDAL_HTTP_MULTIPLEX="YES",
        GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
        VSI_CACHE="TRUE",
        VSI_CACHE_SIZE=str(50_000_000),
        GDAL_CACHEMAX=256,
    )
    try:
        with ambiente, ThreadPoolExecutor(max_workers=threads) as pool:
            for janela in blocos(altura, largura, tamanho_bloco):
                r0, r1, c0, c1 = janela
                partes = list(pool.map(lambda c, j=janela: c.ler(j), cenas))
                b = np.stack([p[0] for p in partes])
                s = np.stack([p[1] for p in partes])
                m, n = mediana_mascarada(b, s)
                mediana[: len(BANDAS), r0:r1, c0:c1] = m
                mediana[len(BANDAS) :, r0:r1, c0:c1] = percentil_indices(b, s, percentil)
                contagem[r0:r1, c0:c1] = n
    finally:
        for c in cenas:
            c.fechar()

    gravar_cog(saida_tif, mediana, transform, crs, BANDAS + BANDAS_EXTRAS)
    sem_dado = float(np.mean(contagem == 0) * 100)
    relatorio = {
        "periodo": [inicio, fim],
        "colecao": COLECAO,
        "n_cenas_usadas": len(cenas),
        "cenas": [c.id for c in cenas],
        "nuvem_max_cena": nuvem_max,
        "percentil_indices": percentil,
        "grade": {"largura": largura, "altura": altura, "resolucao_m": resolucao},
        "pct_pixels_sem_dado": round(sem_dado, 3),
        "mediana_cenas_validas_por_pixel": float(np.median(contagem[contagem > 0]))
        if (contagem > 0).any()
        else 0.0,
        "tempo_s": round(time.time() - t0, 1),
    }
    saida_tif.with_suffix(".json").write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return relatorio
