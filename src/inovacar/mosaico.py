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


def blocos(altura: int, largura: int, tamanho: int = 512, fase: tuple[int, int] = (0, 0)):
    """Gera janelas (linha0, linha1, col0, col1) cobrindo a grade, de cima para baixo.

    `fase` = (linha, coluna) por onde passa uma divisa de bloco; os da borda ficam menores.
    """

    def faixas(total: int, inicio: int):
        cortes = [0, *range(inicio % tamanho or tamanho, total, tamanho), total]
        return list(zip(cortes[:-1], cortes[1:], strict=True))

    for r0, r1 in faixas(altura, fase[0]):
        for c0, c1 in faixas(largura, fase[1]):
            yield r0, r1, c0, c1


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


def _nanpercentil_eixo0(a: np.ndarray, percentil: float) -> np.ndarray:
    """Igual a `np.nanpercentile(a, percentil, axis=0)` (metodo linear), vetorizado.

    O `nanpercentile` do numpy faz um laco em Python por pixel (cerca de 11 s por bloco de 250 x 250
    com 3 cenas); aqui ordena-se uma vez o eixo das cenas (NaN vai para o fim) e interpola-se com a
    mesma formula (`_lerp` do numpy), dando resultado identico bit a bit. NaN onde nao ha valor.
    """
    a = np.sort(a, axis=0)
    n = np.isfinite(a).sum(axis=0)  # valores validos por pixel
    q = percentil / 100
    virtual = np.maximum(n - 1, 0) * q
    anterior = np.floor(virtual).astype(np.intp)
    proximo = np.minimum(anterior + 1, np.maximum(n - 1, 0))
    gama = virtual - anterior  # float64, como no numpy
    ini = np.take_along_axis(a, anterior[None], axis=0)[0]
    fim = np.take_along_axis(a, proximo[None], axis=0)[0]
    t = gama.astype(a.dtype)
    dif = fim - ini
    res = ini + dif * t
    # como o numpy: para gama >= 0,5 interpola a partir do limite superior (1 - gama em float64)
    res = np.where(gama >= 0.5, fim - dif * (1 - gama).astype(a.dtype), res)
    return np.where(n > 0, res, np.nan).astype(a.dtype)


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
            [_nanpercentil_eixo0(ndvi, percentil), _nanpercentil_eixo0(nbr, percentil)]
        )
    return saida.astype(np.float32)


def reflectancia(dn: np.ndarray, escala: float = 0.0001, deslocamento: float = -0.1) -> np.ndarray:
    """Converte DN do L2A em reflectancia; DN 0 vira NaN."""
    saida = dn.astype(np.float32) * escala + deslocamento
    saida[dn == 0] = np.nan
    return saida


def quantizar(mediana: np.ndarray) -> np.ndarray:
    """Reflectancia float -> int16 (x 10000); NaN e fora do intervalo do int16 viram sem dado."""
    escalado = np.round(mediana * ESCALA_SAIDA)
    # fora do intervalo do int16 vira sem dado (em vez de dar a volta e virar valor negativo)
    ok = np.isfinite(escalado) & (np.abs(escalado) <= 32767)
    return np.where(ok, escalado, NODATA_SAIDA).astype(np.int16)


def _perfil_temporario(n_bandas: int, altura: int, largura: int, transform, crs) -> dict:
    return dict(
        driver="GTiff", dtype="int16", count=n_bandas, height=altura, width=largura,
        crs=crs, transform=transform, nodata=NODATA_SAIDA,
        tiled=True, blockxsize=256, blockysize=256, compress="deflate",
    )  # fmt: skip


def _converter_para_cog(temporario: Path, caminho: Path) -> None:
    """Converte o GeoTIFF temporario em COG (le do disco, em blocos) e apaga o temporario."""
    try:
        rio_copy(temporario, caminho, driver="COG", compress="deflate")
    finally:
        temporario.unlink(missing_ok=True)


class GravadorCOG:
    """Grava o mosaico por janelas, sem guardar a area inteira em memoria.

    Uso: `with GravadorCOG(...) as g: g.escrever((r0, r1, c0, c1), reflectancia)`. Ao sair do
    bloco `with` (sem erro) o GeoTIFF temporario vira COG. O resultado e identico ao de
    `gravar_cog` (mesma quantizacao, `quantizar`).
    """

    def __init__(self, caminho, n_bandas, altura, largura, transform, crs, descricoes=BANDAS):
        self.caminho = Path(caminho)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self.temporario = self.caminho.with_suffix(".tmp.tif")
        self._perfil = _perfil_temporario(n_bandas, altura, largura, transform, crs)
        self._descricoes = descricoes
        self._dst = None

    def __enter__(self):
        self._dst = rasterio.open(self.temporario, "w", **self._perfil)
        for i, d in enumerate(self._descricoes, start=1):
            self._dst.set_band_description(i, d)
        self._dst.update_tags(ESCALA=str(ESCALA_SAIDA))
        return self

    def escrever(self, janela: tuple[int, int, int, int], mediana: np.ndarray) -> None:
        """Grava (n_bandas, h, w) em reflectancia na janela (linha0, linha1, col0, col1)."""
        r0, r1, c0, c1 = janela
        win = rasterio.windows.Window(c0, r0, c1 - c0, r1 - r0)
        self._dst.write(quantizar(mediana), window=win)

    def __exit__(self, tipo, valor, tb):
        self._dst.close()
        self._dst = None
        if tipo is None:
            _converter_para_cog(self.temporario, self.caminho)
        else:
            self.temporario.unlink(missing_ok=True)
        return False


def gravar_cog(
    caminho: Path,
    mediana: np.ndarray,
    transform: Affine,
    crs,
    descricoes: tuple[str, ...] = BANDAS,
) -> None:
    """Grava (n_bandas, h, w) em reflectancia como COG int16 (x 10000)."""
    n, h, w = mediana.shape
    with GravadorCOG(caminho, n, h, w, transform, crs, descricoes) as g:
        g.escrever((0, h, 0, w), mediana)


class ContagemCenas:
    """Acumula, bloco a bloco, a contagem de cenas validas (sem guardar o raster inteiro)."""

    def __init__(self):
        self.total = 0
        self.zeros = 0
        self.hist: np.ndarray = np.zeros(1, np.int64)  # hist[k] = pixels com k cenas validas

    def somar(self, contagem: np.ndarray) -> None:
        h = np.bincount(contagem.ravel())
        if h.size > self.hist.size:
            self.hist = np.pad(self.hist, (0, h.size - self.hist.size))
        self.hist[: h.size] += h
        self.total += contagem.size
        self.zeros = int(self.hist[0])

    @property
    def pct_sem_dado(self) -> float:
        return float(self.zeros / self.total * 100) if self.total else 0.0

    @property
    def mediana_positiva(self) -> float:
        """Mediana das contagens > 0 (igual a `np.median(contagem[contagem > 0])`)."""
        h = self.hist[1:]
        n = int(h.sum())
        if n == 0:
            return 0.0
        acum = np.cumsum(h)
        baixo = int(np.searchsorted(acum, (n - 1) // 2 + 1)) + 1
        alto = int(np.searchsorted(acum, n // 2 + 1)) + 1
        return float((baixo + alto) / 2)


def ler_mosaico(
    caminho: Path, bandas: list[int] | None = None
) -> tuple[np.ndarray, Affine, object]:
    """Le um mosaico gravado por `gravar_cog` e devolve reflectancia float32 com NaN.

    `bandas` (a partir de 1) le so as pedidas, para nao gastar memoria com as demais.
    """
    with rasterio.open(caminho) as src:
        bruto = src.read(bandas)
        dados = bruto.astype(np.float32)
        dados[bruto == src.nodata] = np.nan
        dados /= float(src.tags().get("ESCALA", ESCALA_SAIDA))
        return dados, src.transform, src.crs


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


# Cache de rede do GDAL (VSI_CACHE) e de blocos (GDAL_CACHEMAX). O VSI_CACHE_SIZE vale POR ARQUIVO
# ABERTO: com 19 cenas x 4 arquivos (3 bandas + SCL) = 76 COGs, 50 MB cada davam ate 3,8 GB
# por si so. (O salto de RAM na quadricula inteira vinha de outra coisa: ver `_Cena.ler`.)
VSI_CACHE_BYTES = 2_000_000
GDAL_CACHEMAX_MB = 256


def _ambiente_gdal() -> rasterio.Env:
    """Ambiente GDAL para leitura remota com memoria limitada, independente do tamanho da area."""
    return rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
        GDAL_HTTP_MULTIPLEX="YES",
        GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
        VSI_CACHE="TRUE",
        VSI_CACHE_SIZE=str(VSI_CACHE_BYTES),
        GDAL_CACHEMAX=GDAL_CACHEMAX_MB,
    )


# Folga em volta da imagem da cena, em pixels de saida: cobre a borda da reamostragem bilinear e o
# erro de aproximacao da reprojecao entre fusos.
FOLGA_COBERTURA_PX = 32


def janela_da_cena(item, ativo: str, crs, transform: Affine):
    """Retangulo (linha0, linha1, col0, col1) da imagem da cena na grade de saida, com folga.

    Vem de `proj:shape` e `proj:transform` do STAC. Devolve None se faltar metadado (a cena e
    entao lida em todos os blocos, como antes).
    """
    extra = item.assets[ativo].extra_fields
    forma = extra.get("proj:shape") or item.properties.get("proj:shape")
    afim = extra.get("proj:transform") or item.properties.get("proj:transform")
    origem = item.properties.get("proj:code") or item.properties.get("proj:epsg")
    if not (forma and afim and origem):
        return None
    if isinstance(origem, int):
        origem = f"EPSG:{origem}"
    t = Affine(*afim[:6])
    oeste, norte = t @ (0, 0)
    leste, sul = t @ (forma[1], forma[0])
    xmin, ymin, xmax, ymax = transform_bounds(origem, crs, oeste, sul, leste, norte, 101)
    f = FOLGA_COBERTURA_PX
    return (
        math.floor((transform.f - ymax) / transform.a) - f,
        math.ceil((transform.f - ymin) / transform.a) + f,
        math.floor((xmin - transform.c) / transform.a) - f,
        math.ceil((xmax - transform.c) / transform.a) + f,
    )


class _Cena:
    """Leitor de uma cena: abre os COGs sob demanda, ja reprojetados para a grade de saida."""

    def __init__(self, item, crs, transform, largura, altura, bandas=BANDAS):
        self.id = item.id
        self.bandas = tuple(bandas)
        self.item = item
        self._args = dict(crs=crs, transform=transform, width=largura, height=altura)
        self._fontes: dict[str, tuple] = {}
        self._cobertura = janela_da_cena(item, self.bandas[0], crs, transform)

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

    def ler(self, janela) -> tuple[np.ndarray, np.ndarray, list] | None:
        """(bandas, scl, ajustes) do bloco, ou None se a cena nao tem nenhum pixel valido nele.

        As bandas ficam no inteiro de 16 bits do arquivo (metade da memoria do float32); `ajustes`
        traz (escala, deslocamento) de cada uma, e `_empilhar` converte pedaco a pedaco.

        A busca traz as quadriculas vizinhas (236 cenas numa quadricula inteira); empilhar todas em
        todo bloco custava varios GB. Pular as que nao contribuem nao muda o resultado.
        """
        r0, r1, c0, c1 = janela
        if self._cobertura is not None:
            l0, l1, k0, k1 = self._cobertura
            if r0 >= l1:  # os blocos vem de cima para baixo: esta cena ja ficou para tras
                self.fechar()
                return None
            if r1 <= l0 or c1 <= k0 or c0 >= k1:
                return None
        win = rasterio.windows.Window(c0, r0, c1 - c0, r1 - r0)
        _, vrt_scl, _, _ = self._vrt("scl")
        scl = vrt_scl.read(1, window=win)
        if not mascara_scl(scl).any():  # so nuvem ou sem dado: nem baixa as bandas
            return None
        bandas, ajustes = [], []
        for nome in self.bandas:
            _, vrt, escala, desloc = self._vrt(nome)
            bandas.append(vrt.read(1, window=win))
            ajustes.append((escala, desloc))
        return np.stack(bandas), scl, ajustes

    def fechar(self):
        for src, vrt, _, _ in self._fontes.values():
            vrt.close()
            src.close()
        self._fontes.clear()


# Os COGs do Sentinel-2 vem em ladrilhos de 1024 px: ler de 512 em 512 baixava cada ladrilho ate 4
# vezes. O download e feito por ladrilho; o calculo, em pedacos menores, para poupar memoria.
LADRILHO_PX = 1024
CALCULO_PX = 256
THREADS_LEITURA = 16  # o tempo e quase todo de rede; acima disso nao houve ganho


def _fase_ladrilhos(cenas, altura: int, largura: int, tamanho: int) -> tuple[int, int]:
    """Alinhamento dos blocos com os ladrilhos da cena que mais cobre a area (so desempenho)."""
    melhor, fase = 0, (0, 0)
    for c in cenas:
        cobertura = getattr(c, "_cobertura", None)
        if cobertura is None:
            continue
        l0, l1, k0, k1 = cobertura
        area = max(min(l1, altura) - max(l0, 0), 0) * max(min(k1, largura) - max(k0, 0), 0)
        if area > melhor:
            f = FOLGA_COBERTURA_PX
            melhor, fase = area, ((l0 + f) % tamanho, (k0 + f) % tamanho)
    return fase


def _ler_bloco(pool, cenas, janela) -> list[tuple]:
    """Saida de `_Cena.ler` no bloco, so das cenas que contribuem nele."""
    return [p for p in pool.map(lambda c: c.ler(janela), cenas) if p is not None]


def _empilhar(partes, sub, n_bandas: int) -> tuple[np.ndarray, np.ndarray]:
    """Pilha (cenas, bandas, h, w) e SCL de um pedaco `sub` (relativo ao bloco lido)."""
    r0, r1, c0, c1 = sub
    if not partes:  # nenhuma cena valida: uma camada toda sem dado mantem o calculo igual
        h, w = r1 - r0, c1 - c0
        return np.full((1, n_bandas, h, w), np.nan, np.float32), np.zeros((1, h, w), np.uint8)
    pilha = np.empty((len(partes), n_bandas, r1 - r0, c1 - c0), np.float32)
    for i, (bandas, _, ajustes) in enumerate(partes):
        for k, (escala, desloc) in enumerate(ajustes):
            pilha[i, k] = reflectancia(bandas[k, r0:r1, c0:c1], escala, desloc)
    return pilha, np.stack([p[1][r0:r1, c0:c1] for p in partes])


def montar_mosaico(
    limites: tuple[float, float, float, float],
    crs,
    inicio: str,
    fim: str,
    saida_tif: Path,
    resolucao: float = 10.0,
    nuvem_max: float = 60.0,
    max_cenas: int = 40,
    tamanho_bloco: int = LADRILHO_PX,
    threads: int = THREADS_LEITURA,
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
    contagem = ContagemCenas()
    ambiente = _ambiente_gdal()
    n_bandas = len(BANDAS) + len(BANDAS_EXTRAS)
    try:
        # cada bloco e lido, calculado e gravado em disco; a memoria nao depende da area
        with (
            ambiente,
            ThreadPoolExecutor(max_workers=threads) as pool,
            GravadorCOG(
                saida_tif, n_bandas, altura, largura, transform, crs, BANDAS + BANDAS_EXTRAS
            ) as gravador,
        ):
            fase = _fase_ladrilhos(cenas, altura, largura, tamanho_bloco)
            for janela in blocos(altura, largura, tamanho_bloco, fase):
                r0, r1, c0, c1 = janela
                partes = _ler_bloco(pool, cenas, janela)
                for sub in blocos(r1 - r0, c1 - c0, CALCULO_PX):
                    b, s = _empilhar(partes, sub, len(BANDAS))
                    m, n = mediana_mascarada(b, s)
                    bloco = np.concatenate([m, percentil_indices(b, s, percentil)])
                    destino = (r0 + sub[0], r0 + sub[1], c0 + sub[2], c0 + sub[3])
                    gravador.escrever(destino, bloco)
                    contagem.somar(n)
                    del b, s, m, bloco
                del partes
    finally:
        for c in cenas:
            c.fechar()

    relatorio = {
        "periodo": [inicio, fim],
        "colecao": COLECAO,
        "n_cenas_usadas": len(cenas),
        "cenas": [c.id for c in cenas],
        "nuvem_max_cena": nuvem_max,
        "percentil_indices": percentil,
        "grade": {"largura": largura, "altura": altura, "resolucao_m": resolucao},
        "pct_pixels_sem_dado": round(contagem.pct_sem_dado, 3),
        "mediana_cenas_validas_por_pixel": contagem.mediana_positiva,
        "tempo_s": round(time.time() - t0, 1),
    }
    saida_tif.with_suffix(".json").write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return relatorio


# ---------------------------------------------------------------- cor natural (visualizacao)

BANDAS_RGB = ("red", "green", "blue")  # ordem de saida: R, G, B
RESOLUCAO_RGB = 20.0


def estirar(
    rgb: np.ndarray, lo: float | None = None, hi: float | None = None, pct: tuple = (2, 98)
) -> tuple[np.ndarray, float, float]:
    """Estira (3, h, w) de reflectancia para uint8 (3, h, w); 0 fica reservado ao sem dado.

    Sem `lo`/`hi`, usa os percentis `pct` de todos os valores validos juntos (mantem a cor).
    Devolve (imagem uint8 com valores 1..255, lo, hi).
    """
    validos = rgb[np.isfinite(rgb)]
    if lo is None or hi is None:
        if validos.size == 0:
            lo, hi = 0.0, 1.0
        else:
            lo, hi = (float(v) for v in np.percentile(validos, pct))
    if hi <= lo:
        hi = lo + 1e-6
    norm = np.nan_to_num(np.clip((rgb - lo) / (hi - lo), 0, 1))
    saida = (1 + np.round(norm * 254)).astype(np.uint8)
    saida[~np.isfinite(rgb)] = 0
    return saida, float(lo), float(hi)


def gravar_rgb_cog(caminho: Path, img: np.ndarray, transform: Affine, crs) -> None:
    """Grava (3, h, w) uint8 como COG de visualizacao (0 = sem dado)."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(".tmp.tif")
    perfil = dict(
        driver="GTiff", dtype="uint8", count=3, height=img.shape[1], width=img.shape[2],
        crs=crs, transform=transform, nodata=0, tiled=True, blockxsize=256, blockysize=256,
        compress="deflate", photometric="RGB",
    )  # fmt: skip
    with rasterio.open(temporario, "w", **perfil) as dst:
        dst.write(img)
    try:
        rio_copy(temporario, caminho, driver="COG", compress="deflate")
    finally:
        temporario.unlink(missing_ok=True)


def gravar_png_wgs84(
    caminho: Path, rgba: np.ndarray, transform: Affine, crs, max_lado: int = 3000
) -> tuple[float, float, float, float]:
    """Reprojeta (4, h, w) uint8 para lat/lon e grava PNG; devolve (sul, oeste, norte, leste).

    O PNG em lat/lon casa com o ImageOverlay do folium. Limita o maior lado a `max_lado` pixels.
    """
    from PIL import Image
    from rasterio.warp import calculate_default_transform, reproject

    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    h, w = rgba.shape[1:]
    t_dst, w_dst, h_dst = calculate_default_transform(
        crs, "EPSG:4326", w, h, *rasterio.transform.array_bounds(h, w, transform)
    )
    fator = max(w_dst, h_dst) / max_lado
    if fator > 1:
        t_dst, w_dst, h_dst = calculate_default_transform(
            crs, "EPSG:4326", w, h, *rasterio.transform.array_bounds(h, w, transform),
            dst_width=int(w_dst / fator), dst_height=int(h_dst / fator),
        )  # fmt: skip
    destino = np.zeros((4, h_dst, w_dst), np.uint8)
    for i in range(4):
        reproject(
            rgba[i], destino[i], src_transform=transform, src_crs=crs,
            dst_transform=t_dst, dst_crs="EPSG:4326", resampling=Resampling.nearest,
        )  # fmt: skip
    Image.fromarray(np.moveaxis(destino, 0, -1), "RGBA").save(caminho, optimize=True)
    oeste, norte = t_dst.c, t_dst.f
    leste, sul = oeste + t_dst.a * w_dst, norte + t_dst.e * h_dst
    return (sul, oeste, norte, leste)


def montar_rgb(
    limites: tuple[float, float, float, float],
    crs,
    inicio: str,
    fim: str,
    saida_tif: Path,
    resolucao: float = RESOLUCAO_RGB,
    nuvem_max: float = 60.0,
    max_cenas: int = 40,
    tamanho_bloco: int = 512,
    threads: int = THREADS_LEITURA,
    url: str = URL_STAC,
    estiramento: tuple[float, float] | None = None,
) -> dict:
    """Composto em cor natural (mediana com mascara SCL) para visualizacao.

    Grava `saida_tif` (COG uint8 RGB), o PNG em lat/lon (mesmo nome, .png) e o JSON com limites,
    estiramento e cenas. Nao altera o mosaico principal. `estiramento` = (lo, hi) em
    reflectancia, para usar a mesma realce em duas epocas.
    """
    t0 = time.time()
    saida_tif = Path(saida_tif)
    transform, largura, altura = grade_alinhada(limites, resolucao)
    xmin, ymax = transform.c, transform.f
    caixa = (xmin, ymax - altura * resolucao, xmin + largura * resolucao, ymax)
    wgs = transform_bounds(crs, "EPSG:4326", *caixa)
    itens = buscar_cenas(wgs, inicio, fim, nuvem_max, max_cenas, url)
    if not itens:
        raise RuntimeError(f"Nenhuma cena Sentinel-2 em {inicio}/{fim} para a area.")
    cenas = [_Cena(i, crs, transform, largura, altura, BANDAS_RGB) for i in itens]
    mediana = np.full((3, altura, largura), np.nan, np.float32)
    ambiente = _ambiente_gdal()
    try:
        with ambiente, ThreadPoolExecutor(max_workers=threads) as pool:
            for janela in blocos(altura, largura, tamanho_bloco):
                r0, r1, c0, c1 = janela
                partes = _ler_bloco(pool, cenas, janela)
                b, s = _empilhar(partes, (0, r1 - r0, 0, c1 - c0), len(BANDAS_RGB))
                mediana[:, r0:r1, c0:c1], _ = mediana_mascarada(b, s)
    finally:
        for c in cenas:
            c.fechar()
    return gravar_saidas_rgb(
        mediana, transform, crs, saida_tif, estiramento,
        {"periodo": [inicio, fim], "n_cenas_usadas": len(cenas), "cenas": [c.id for c in cenas],
         "resolucao_m": resolucao, "tempo_s": round(time.time() - t0, 1)},
    )  # fmt: skip


def gravar_saidas_rgb(
    mediana: np.ndarray,
    transform: Affine,
    crs,
    saida_tif: Path,
    estiramento: tuple[float, float] | None = None,
    extra: dict | None = None,
) -> dict:
    """Parte offline de `montar_rgb`: estira, grava COG, PNG lat/lon e JSON."""
    saida_tif = Path(saida_tif)
    lo, hi = estiramento if estiramento else (None, None)
    img, lo, hi = estirar(mediana, lo, hi)
    gravar_rgb_cog(saida_tif, img, transform, crs)
    alfa = np.where((img > 0).all(axis=0), 255, 0).astype(np.uint8)
    rgba = np.concatenate([img, alfa[None]], axis=0)
    png = saida_tif.with_suffix(".png")
    sul, oeste, norte, leste = gravar_png_wgs84(png, rgba, transform, crs)
    relatorio = {
        **(extra or {}),
        "estiramento_reflectancia": [lo, hi],
        "limites_wgs84_sul_oeste_norte_leste": [sul, oeste, norte, leste],
        "pct_pixels_sem_dado": round(float(np.mean(alfa == 0) * 100), 3),
        "png": png.name,
    }
    saida_tif.with_suffix(".json").write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return relatorio
