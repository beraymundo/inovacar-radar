"""Acuracia por area contra uma referencia independente (PRODES).

A area e dividida em blocos em xadrez: metade para escolher os limiares (calibracao) e a
outra metade para medir o acerto (teste), sem reaproveitar os mesmos dados.
"""

from __future__ import annotations

import itertools
from dataclasses import replace

import geopandas as gpd
import numpy as np
import pandas as pd
from rasterio.features import rasterize

from inovacar.deteccao import AREA_MIN_HA, Limiares, detectar_perda

GRADE_QUEDA = (0.15, 0.2, 0.25, 0.3, 0.35, 0.4)
GRADE_NDVI_FINAL = (0.4, 0.5, 0.55, 0.6, 0.65)


def mascara_xadrez(forma: tuple[int, int], resolucao: float = 10.0, bloco_m: float = 5000.0):
    """Retorna bool (h, w): True = calibracao, False = teste (blocos de bloco_m em xadrez)."""
    lado = max(int(round(bloco_m / resolucao)), 1)
    linhas = (np.arange(forma[0]) // lado)[:, None]
    colunas = (np.arange(forma[1]) // lado)[None, :]
    return (linhas + colunas) % 2 == 0


COLUNAS_ANO = ("year", "ano", "ano_prodes", "YEAR")


def _anos(prodes: gpd.GeoDataFrame) -> pd.Series:
    """Ano de cada poligono (NaN onde vazio); erro claro se a tabela nao tem coluna de ano."""
    for coluna in COLUNAS_ANO:
        if coluna in prodes.columns:
            return pd.to_numeric(prodes[coluna], errors="coerce")
    raise ValueError(
        f"O PRODES nao tem coluna de ano ({', '.join(COLUNAS_ANO)}): "
        "nao da para separar o ano de referencia dos demais."
    )


def filtrar_ano(prodes: gpd.GeoDataFrame, ano: int | None) -> gpd.GeoDataFrame:
    """Fica so com o ano de referencia (linhas sem ano sao ignoradas).

    Com `ano=None` devolve tudo (o chamador escolheu nao filtrar). Sem coluna de ano, erro.
    """
    if ano is None:
        return prodes
    return prodes[_anos(prodes) == int(ano)]


def rasterizar_referencia(
    prodes: gpd.GeoDataFrame, transform, crs, forma: tuple[int, int], ano: int | None = None
) -> np.ndarray:
    prodes = filtrar_ano(prodes, ano)
    if prodes.empty:
        return np.zeros(forma, dtype=bool)
    geoms = [(g, 1) for g in prodes.to_crs(crs).geometry if g is not None and not g.is_empty]
    return rasterize(
        geoms, out_shape=forma, transform=transform, fill=0, dtype="uint8", all_touched=False
    ).astype(bool)


def metricas(
    previsto: np.ndarray, referencia: np.ndarray, regiao: np.ndarray, resolucao: float = 10.0
) -> dict:
    """Precisao, revocacao e F1 por area (pixels) dentro de `regiao`."""
    p = previsto & regiao
    r = referencia & regiao
    ha = resolucao**2 / 10_000
    vp = float((p & r).sum())
    fp = float((p & ~r).sum())
    fn = float((~p & r).sum())
    precisao = vp / (vp + fp) if vp + fp else float("nan")
    revocacao = vp / (vp + fn) if vp + fn else float("nan")
    f1 = (
        2 * precisao * revocacao / (precisao + revocacao)
        if vp > 0
        else (0.0 if (vp + fp + fn) else float("nan"))
    )
    return {
        "precisao": _num(precisao), "revocacao": _num(revocacao), "f1": _num(f1),
        "previsto_ha": round(float(p.sum()) * ha, 2),
        "referencia_ha": round(float(r.sum()) * ha, 2),
        "acerto_ha": round(vp * ha, 2),
    }  # fmt: skip


def _num(x: float):
    return None if x != x else round(float(x), 4)


GRADE_QUEDA_NBR_GRANDE = (0.25, 0.3, 0.35, 0.4)
GRADE_NBR_FINAL_GRANDE = (0.05, 0.1, 0.15, 0.2, 0.3)
GRADE_AREA_GRANDE_HA = (3.0, 5.0, 8.0, 12.0)
GANHO_MINIMO_F1 = 0.005  # a camada extra so entra se o F1 da calibracao subir isto


def escolher_limiares(
    ndvi_base, ndvi_final, vegetacao, referencia, calibracao,
    nbr_base=None, nbr_final=None, resolucao: float = 10.0,
    grade_queda=GRADE_QUEDA, grade_ndvi_final=GRADE_NDVI_FINAL,
    area_min_ha: float = AREA_MIN_HA, camada_nbr: bool = True,
):  # fmt: skip
    """Escolhe, so na parte de calibracao, os limiares com maior F1.

    Etapa 1: grade de (queda de NDVI, NDVI final). Etapa 2 (se houver NBR e `camada_nbr`): com a
    etapa 1 fixa, grade da camada de manchas grandes (dNBR, NBR final, area); ela so entra se
    melhorar o F1. Sem nenhum poligono de referencia na calibracao nao ha o que calibrar: erro.
    """
    if not (referencia & calibracao).any():
        raise ValueError(
            "Nao ha referencia (PRODES) na parte de calibracao: nao da para escolher limiares. "
            "Use uma area maior ou passe limiares ja calibrados (--limiares)."
        )

    def f1_de(lim: Limiares):
        pred = detectar_perda(
            ndvi_base, ndvi_final, vegetacao, lim, nbr_base, nbr_final,
            area_min_ha=area_min_ha, resolucao=resolucao,
        )  # fmt: skip
        m = metricas(pred, referencia, calibracao, resolucao)
        return (m["f1"] if m["f1"] is not None else 0.0), m

    melhor, melhor_f1, tabela = None, -1.0, []
    for q, nf in itertools.product(grade_queda, grade_ndvi_final):
        lim = Limiares(queda_ndvi=q, ndvi_final_max=nf)
        f1, m = f1_de(lim)
        tabela.append({"queda_ndvi": q, "ndvi_final_max": nf, **m})
        if f1 > melhor_f1:
            melhor, melhor_f1 = lim, f1
    if camada_nbr and nbr_base is not None and nbr_final is not None:
        base_f1, escolhido = melhor_f1, melhor
        for q, nf, area in itertools.product(
            GRADE_QUEDA_NBR_GRANDE, GRADE_NBR_FINAL_GRANDE, GRADE_AREA_GRANDE_HA
        ):
            lim = replace(melhor, queda_nbr_grande=q, nbr_final_grande=nf, area_grande_ha=area)
            f1, m = f1_de(lim)
            tabela.append({
                "queda_ndvi": melhor.queda_ndvi, "ndvi_final_max": melhor.ndvi_final_max,
                "queda_nbr_grande": q, "nbr_final_grande": nf, "area_grande_ha": area, **m,
            })  # fmt: skip
            if f1 > melhor_f1:
                escolhido, melhor_f1 = lim, f1
        if melhor_f1 >= base_f1 + GANHO_MINIMO_F1:
            melhor = escolhido
    return melhor, tabela


def anteriores(prodes: gpd.GeoDataFrame, ano: int | None) -> gpd.GeoDataFrame:
    """Poligonos do PRODES de anos anteriores ao de referencia (ja desmatados na base)."""
    if ano is None:
        return prodes.iloc[0:0]
    return prodes[_anos(prodes) < int(ano)]


def _mascara_poligonos(poligonos, transform, crs, forma) -> np.ndarray:
    geoms = [(g, 1) for g in poligonos if g is not None and not g.is_empty]
    if not geoms:
        return np.zeros(forma, bool)
    return rasterize(geoms, out_shape=forma, transform=transform, fill=0, dtype="uint8").astype(
        bool
    )


def metricas_detalhadas(
    previsto, referencia, regiao, vegetacao, prodes_ref: gpd.GeoDataFrame, transform, crs,
    resolucao: float = 10.0,
):  # fmt: skip
    """Metricas na regiao, mais: revocacao dentro da vegetacao da base, sem os 2 maiores
    poligonos de referencia e revocacao por classe de tamanho (<5, 5-50, >50 ha)."""
    forma = previsto.shape
    saida = {"geral": metricas(previsto, referencia, regiao, resolucao)}
    saida["revocacao_dentro_da_vegetacao_da_base"] = metricas(
        previsto, referencia & vegetacao, regiao, resolucao
    )["revocacao"]
    if len(prodes_ref):
        p = prodes_ref.to_crs(crs)
        areas = p.geometry.area / 10_000
        maiores = p.loc[areas.sort_values(ascending=False).index[:2]]
        fora = _mascara_poligonos(maiores.geometry, transform, crs, forma)
        saida["sem_2_maiores_poligonos"] = {
            **metricas(previsto, referencia, regiao & ~fora, resolucao),
            "area_removida_ha": round(
                float((fora & referencia & regiao).sum()) * resolucao**2 / 1e4, 2
            ),
        }  # fmt: skip
        classes = {}
        for nome, lo, hi in (("menor_5_ha", 0, 5), ("5_a_50_ha", 5, 50), ("maior_50_ha", 50, 1e12)):
            sel = p[(areas >= lo) & (areas < hi)]
            m = _mascara_poligonos(sel.geometry, transform, crs, forma)
            r = metricas(previsto, m, regiao, resolucao)
            classes[nome] = {
                "n_poligonos": int(len(sel)),
                "referencia_ha": r["referencia_ha"],
                "revocacao": r["revocacao"],
            }
        saida["por_tamanho_do_poligono"] = classes
    return saida


def avaliar(
    ndvi_base, ndvi_final, vegetacao, referencia, transform,
    nbr_base=None, nbr_final=None, resolucao: float = 10.0, bloco_m: float = 5000.0,
    dentro=None, prodes_ref=None, crs=None, limiares: Limiares | None = None,
    area_min_ha: float = AREA_MIN_HA, camada_nbr: bool = True,
):  # fmt: skip
    """Mede a concordancia com a referencia so dentro do municipio (`dentro`) e onde ha dado.

    Se `limiares` vier, usa-os sem calibrar (aplicacao em outra epoca ou area). Senao calibra
    na metade em xadrez e mede na outra. Devolve (limiares, relatorio, previsao).
    """
    valido = np.isfinite(ndvi_base) & np.isfinite(ndvi_final)
    area = valido if dentro is None else valido & dentro
    xadrez = mascara_xadrez(ndvi_base.shape, resolucao, bloco_m)
    tabela = None
    if limiares is None:
        lim, tabela = escolher_limiares(
            ndvi_base, ndvi_final, vegetacao, referencia, xadrez & area, nbr_base, nbr_final,
            resolucao, area_min_ha=area_min_ha, camada_nbr=camada_nbr,
        )  # fmt: skip
    else:
        lim = limiares
    # mesma chamada de 'detectar' (NBR e area minima incluidos): o numero declarado e o do vetor
    previsao = detectar_perda(
        ndvi_base, ndvi_final, vegetacao, lim, nbr_base, nbr_final,
        area_min_ha=area_min_ha, resolucao=resolucao,
    )  # fmt: skip

    def _bloco(regiao):
        if prodes_ref is None or crs is None:
            return {"geral": metricas(previsao, referencia, regiao, resolucao)}
        return metricas_detalhadas(
            previsao, referencia, regiao, vegetacao, prodes_ref, transform, crs, resolucao
        )

    relatorio = {
        "limiares_usados": lim.dict(),
        "limiares_calibrados_nesta_rodada": limiares is None,
        "area_avaliada_ha": round(float(area.sum()) * resolucao**2 / 1e4, 1),
        "bloco_xadrez_m": bloco_m,
        "area_toda": _bloco(area),
        "aviso": (
            "Concordancia por area (pixels de 10 m) com o PRODES, so dentro do municipio e onde "
            "ha dado. O PRODES mapeia corte raso; perdas menores, degradacao e vegetacao "
            "secundaria ficam fora da referencia e contam como falso positivo."
        ),
    }
    if limiares is None:
        relatorio["calibracao"] = _bloco(area & xadrez)
        relatorio["teste"] = _bloco(area & ~xadrez)
        relatorio["busca_na_calibracao"] = tabela
        relatorio["teste_resumo"] = relatorio["teste"]["geral"]
        relatorio["calibracao_resumo"] = relatorio["calibracao"]["geral"]
    else:
        relatorio["teste_resumo"] = relatorio["area_toda"]["geral"]
    return lim, relatorio, previsao
