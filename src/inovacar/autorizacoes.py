"""Cruzamento dos indicios de perda com as autorizacoes de supressao do Sinaflor (Ibama).

O resultado diz so se ha autorizacao REGISTRADA nas bases consultadas; nunca afirma
legalidade ou ilegalidade. Autorizacoes ausentes do Sinaflor (estaduais ou municipais nao
integradas, atraso de registro) aparecem como "sem autorizacao encontrada nas bases
consultadas", que e um motivo para olhar o caso primeiro, nao uma conclusao.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely import make_valid

CLASSE_COM = "com autorização registrada"
CLASSE_PARCIAL = "parcial / a conferir"
CLASSE_SEM = "sem autorização encontrada nas bases consultadas"
CLASSES = (CLASSE_COM, CLASSE_PARCIAL, CLASSE_SEM)
COR_CLASSE = {CLASSE_COM: "#2c7bb6", CLASSE_PARCIAL: "#fdae61", CLASSE_SEM: "#d7191c"}
LIMIAR_COM = 0.80  # fracao coberta por autorizacao vigente a partir da qual vale "com"
LIMIAR_SEM = 0.10  # abaixo disso (com a incerteza de data), "sem autorizacao encontrada"
COL_HA = {
    CLASSE_COM: "ha_com_autorizacao",
    CLASSE_PARCIAL: "ha_parcial_a_conferir",
    CLASSE_SEM: "ha_sem_autorizacao",
}
FRASE_LIMITACAO = (
    "Autorizacao registrada nao atesta regularidade, e a ausencia de registro nas bases "
    "consultadas (Sinaflor/Ibama) nao prova irregularidade: autorizacoes estaduais ou "
    "municipais podem nao estar no Sinaflor, ou ter sido registradas com atraso. O resultado "
    "indica onde conferir primeiro; a decisao e do orgao ambiental."
)


def _sem_acento(texto) -> str:
    s = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def eh_supressao(tipo) -> bool:
    """Uso alternativo do solo (UAS) ou supressao de vegetacao (ASV). Manejo nao conta."""
    t = _sem_acento(tipo)
    return bool(re.search(r"uso alternativo|supress|\basv\b|\buas\b", t))


def esta_ativa(status) -> bool:
    """Autorizacao cancelada ou suspensa nao conta (so 'emitida' aparece no Sinaflor)."""
    return not re.search(r"cancel|suspens|revog|anulad", _sem_acento(status))


def _data(valor) -> date | None:
    if valor is None or (isinstance(valor, float) and np.isnan(valor)) or valor is pd.NaT:
        return None
    try:
        return pd.Timestamp(valor).date()
    except (ValueError, TypeError):
        return None


def janela_deteccao(cfg, epoca_deteccao: str | None, epoca: str) -> tuple[date, date]:
    """Periodo em que a perda pode ter ocorrido: fim da base ate o fim da deteccao mais cedo.

    No produto (uniao), `epoca_deteccao` e "2025", "2026" ou "2025 e 2026": usa a primeira
    epoca listada (a perda ja existia nela). Numa epoca simples, usa a propria epoca.
    """
    if epoca_deteccao:
        for nome, ep in cfg.epocas.items():
            if cfg.rotulo_epoca(nome) == str(epoca_deteccao).split(" e ")[0]:
                return date.fromisoformat(ep.base[1]), date.fromisoformat(ep.final[1])
    ep = cfg.epocas.get(epoca)
    if ep is None:  # produto sem epoca_deteccao: da base mais antiga a deteccao mais recente
        bases = [date.fromisoformat(e.base[1]) for e in cfg.epocas.values()]
        finais = [date.fromisoformat(e.final[1]) for e in cfg.epocas.values()]
        return min(bases), max(finais)
    return date.fromisoformat(ep.base[1]), date.fromisoformat(ep.final[1])


def preparar_autorizacoes(aut: gpd.GeoDataFrame, epsg: int) -> tuple[gpd.GeoDataFrame, dict]:
    """Filtra tipo e status, repara a geometria e projeta. Devolve (validas, contagens)."""
    n0 = len(aut)
    aut = aut[~aut.geometry.isna()].copy()
    tipo_ok = aut["tipo_atividade"].map(eh_supressao)
    ativa = aut["status_autorizacao"].map(esta_ativa)
    cont = {
        "n_lidas": int(n0),
        "n_outros_tipos_ignorados": int((~tipo_ok).sum()),
        "n_canceladas_ou_suspensas_ignoradas": int((tipo_ok & ~ativa).sum()),
    }
    aut = aut[tipo_ok & ativa].to_crs(f"EPSG:{epsg}")
    aut["geometry"] = aut.geometry.apply(make_valid)
    aut["_ini"] = aut["dt_valid_inicio"].map(_data)
    aut["_fim"] = aut["dt_valid_fim"].map(_data)
    cont["n_usadas"] = int(len(aut))
    cont["n_sem_data_de_validade"] = int((aut["_ini"].isna() | aut["_fim"].isna()).sum())
    return aut.reset_index(drop=True), cont


def _area_uniao(geom, geoms) -> float:
    """Area de `geom` coberta pela uniao de `geoms`."""
    if len(geoms) == 0:
        return 0.0
    return float(geom.intersection(shapely.union_all(geoms)).area)


def classificar_fracao(frac_vigente: float, frac_sem_data: float) -> str:
    """Classe pela fracao coberta por autorizacao vigente e pela de data desconhecida.

    >= 80% vigente: "com"; < 10% (somando o que tem data desconhecida): "sem"; no meio, ou se
    faltar data de validade na area coberta: "parcial / a conferir".
    """
    if frac_vigente >= LIMIAR_COM:
        return CLASSE_COM
    if frac_vigente + frac_sem_data < LIMIAR_SEM:
        return CLASSE_SEM
    return CLASSE_PARCIAL


def cruzar_perda_autorizacoes(
    perda: gpd.GeoDataFrame, aut: gpd.GeoDataFrame, cfg, epoca: str
) -> gpd.GeoDataFrame:
    """Para cada poligono de perda, fracao coberta por autorizacao vigente e a classe.

    `aut` vem de `preparar_autorizacoes` (CRS metrico da area). Vigente = validade que se
    sobrepoe a janela da deteccao (`janela_deteccao`). Autorizacao sem data de inicio ou fim e
    contada a parte como "a conferir". Saida sem nenhum dado do detentor nem numero de CAR.
    """
    perda = perda.to_crs(aut.crs) if len(aut) else perda
    saida = perda[[c for c in ("id_perda", "area_ha", "epoca_deteccao") if c in perda]].copy()
    saida["geometry"] = perda.geometry.values
    saida = gpd.GeoDataFrame(saida, geometry="geometry", crs=perda.crs)
    n = len(saida)
    f_vig, f_sem, f_fora = np.zeros(n), np.zeros(n), np.zeros(n)
    if n and len(aut):
        arvore = aut.sindex
        geoms_aut = aut.geometry.values
        for i, (g, ep) in enumerate(
            zip(saida.geometry, saida.get("epoca_deteccao", [None] * n), strict=True)
        ):
            area = g.area
            if area <= 0:
                continue
            idx = arvore.query(g, predicate="intersects")
            if len(idx) == 0:
                continue
            j_ini, j_fim = janela_deteccao(cfg, ep, epoca)
            sub = aut.iloc[idx]
            tem_data = sub["_ini"].notna() & sub["_fim"].notna()
            vig = tem_data & (sub["_ini"] <= j_fim) & (sub["_fim"] >= j_ini)
            sem = ~tem_data
            fora = tem_data & ~vig
            f_vig[i] = _area_uniao(g, geoms_aut[idx[vig.values]]) / area
            com_ou_sem = vig | sem
            f_sem_total = _area_uniao(g, geoms_aut[idx[com_ou_sem.values]]) / area
            f_sem[i] = max(0.0, f_sem_total - f_vig[i])
            f_fora[i] = _area_uniao(g, geoms_aut[idx[fora.values]]) / area
    saida["frac_vigente"] = np.clip(f_vig, 0, 1).round(4)
    saida["frac_data_a_conferir"] = np.clip(f_sem, 0, 1).round(4)
    saida["frac_fora_da_validade"] = np.clip(f_fora, 0, 1).round(4)
    saida["classe_autorizacao"] = [
        classificar_fracao(v, s) for v, s in zip(f_vig, f_sem, strict=True)
    ]
    return saida


def resumir_classes(perda_cls: gpd.GeoDataFrame) -> dict:
    """Poligonos e hectares por classe; hectares da perda coberta por autorizacao vigente."""
    por = {}
    for c in CLASSES:
        sub = perda_cls[perda_cls["classe_autorizacao"] == c]
        por[c] = {
            "n_poligonos": int(len(sub)),
            "area_ha": round(float(sub["area_ha"].sum()), 2) if len(sub) else 0.0,
        }
    total = float(perda_cls["area_ha"].sum()) if len(perda_cls) else 0.0
    ha_vig = float((perda_cls["area_ha"] * perda_cls["frac_vigente"]).sum()) if total else 0.0
    return {
        "por_classe": por,
        "perda_total_ha": round(total, 2),
        "perda_coberta_por_autorizacao_vigente_ha": round(ha_vig, 2),
    }


def hectares_por_imovel(
    imoveis: gpd.GeoDataFrame, perda_cls: gpd.GeoDataFrame, coluna_codigo: str = "cod_imovel"
) -> gpd.GeoDataFrame:
    """Acrescenta `ha_<classe>` e `classe_autorizacao` (a de mais hectares) a cada imovel."""
    imoveis = imoveis.copy()
    for col in COL_HA.values():
        imoveis[col] = 0.0
    imoveis["classe_autorizacao"] = ""
    if imoveis.empty or perda_cls.empty:
        return imoveis
    crs = perda_cls.crs
    base = imoveis.to_crs(crs).reset_index(drop=True)
    base["_i"] = base.index
    base["geometry"] = base.geometry.apply(make_valid)
    inter = gpd.overlay(
        base[["_i", "geometry"]], perda_cls[["classe_autorizacao", "geometry"]],
        how="intersection", keep_geom_type=True,
    )  # fmt: skip
    inter["ha"] = inter.geometry.area / 10_000
    soma = inter.pivot_table(
        index="_i", columns="classe_autorizacao", values="ha", aggfunc="sum", fill_value=0.0
    )
    imoveis = imoveis.reset_index(drop=True)
    for classe, col in COL_HA.items():
        if classe in soma.columns:
            imoveis[col] = soma[classe].reindex(imoveis.index).fillna(0.0).round(3).values
    cols = list(COL_HA.values())
    maior = imoveis[cols].to_numpy().argmax(axis=1)
    tem = imoveis[cols].sum(axis=1).to_numpy() > 0
    nomes = list(COL_HA)
    imoveis["classe_autorizacao"] = [nomes[m] if t else "" for m, t in zip(maior, tem, strict=True)]
    return imoveis


def resumir_imoveis(imoveis: gpd.GeoDataFrame) -> dict:
    """Imoveis por classe predominante e imoveis com algum hectare sem autorizacao encontrada."""
    por = {c: int((imoveis["classe_autorizacao"] == c).sum()) for c in CLASSES}
    return {
        "n_imoveis_por_classe_predominante": por,
        "n_imoveis_com_algum_ha_sem_autorizacao": int((imoveis[COL_HA[CLASSE_SEM]] > 0).sum()),
        "n_imoveis_com_algum_ha_parcial": int((imoveis[COL_HA[CLASSE_PARCIAL]] > 0).sum()),
        "n_imoveis_com_algum_ha_com_autorizacao": int((imoveis[COL_HA[CLASSE_COM]] > 0).sum()),
        "ha_por_classe_nos_imoveis": {
            c: round(float(imoveis[COL_HA[c]].sum()), 2) for c in CLASSES
        },
    }


def gravar_fila(imoveis_csv: Path, imoveis_gpkg: Path, imoveis: gpd.GeoDataFrame) -> None:
    """Regrava a fila (CSV sem geometria e GeoPackage) com as colunas de autorizacao."""
    pd.DataFrame(imoveis.drop(columns="geometry")).to_csv(imoveis_csv, index=False)
    if imoveis_gpkg.exists():
        imoveis_gpkg.unlink()
    imoveis.to_file(imoveis_gpkg, layer="imoveis_prioridade", driver="GPKG")


def colunas_autorizacao(df) -> list[str]:
    """Colunas de autorizacao presentes numa tabela da fila (para tirar ou conferir)."""
    return [c for c in (*COL_HA.values(), "classe_autorizacao") if c in df.columns]
