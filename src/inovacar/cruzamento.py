"""Cruzamento das areas de perda com os imoveis do CAR."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely import make_valid
from shapely.geometry import MultiPolygon, Polygon

CANDIDATOS_CODIGO = ("cod_imovel", "cod_imovel_car", "codigo", "cod_car", "car")


def achar_coluna_codigo(imoveis: gpd.GeoDataFrame) -> str | None:
    minusculas = {c.lower(): c for c in imoveis.columns}
    for nome in CANDIDATOS_CODIGO:
        if nome in minusculas:
            return minusculas[nome]
    return None


def _so_poligonos(geom):
    """Apos make_valid, mantem so as partes poligonais (descarta linhas e pontos)."""
    if isinstance(geom, Polygon | MultiPolygon):
        return geom
    partes = []
    for g in getattr(geom, "geoms", []):
        g = _so_poligonos(g)
        partes.extend(g.geoms if isinstance(g, MultiPolygon) else [g])
    partes = [p for p in partes if isinstance(p, Polygon) and not p.is_empty]
    return MultiPolygon(partes) if partes else Polygon()


def prioridade(perda_ha: float, perda_pct: float) -> str:
    """Classifica a prioridade de um imovel pela perda de vegetacao.

    Regra (percentual sozinho nao basta, para nao dar alerta por fragmento minusculo):
    - "alta": perda >= 5 ha, OU (perda >= 20% do imovel E perda >= 1 ha);
    - "media": perda >= 1 ha, OU (perda >= 5% do imovel E perda >= 0,5 ha);
    - "baixa": o restante.
    """
    if perda_ha >= 5 or (perda_pct >= 20 and perda_ha >= 1):
        return "alta"
    if perda_ha >= 1 or (perda_pct >= 5 and perda_ha >= 0.5):
        return "media"
    return "baixa"


def cruzar(
    perda: gpd.GeoDataFrame,
    imoveis: gpd.GeoDataFrame,
    epsg: int,
    coluna_codigo: str | None = None,
    area_analisada=None,
) -> tuple[gpd.GeoDataFrame, dict]:
    """Hectares de perda por imovel, ordenados do maior para o menor.

    Imoveis sobrepostos sao comuns no CAR: cada imovel recebe a sua perda, mas o total geral
    e calculado sobre a uniao das geometrias, sem contar duas vezes.
    `area_analisada` (geometria no CRS do `epsg`, opcional): janela ou municipio analisado;
    `n_imoveis_analisados` conta so os imoveis que tocam essa area (sem ela, conta todos).
    Retorna (imoveis com perda, resumo).
    """
    crs = f"EPSG:{epsg}"
    perda = perda.to_crs(crs)
    n_sem_geometria = int(imoveis.geometry.isna().sum())
    imoveis = imoveis[~imoveis.geometry.isna()].to_crs(crs).copy()
    imoveis["geometry"] = imoveis.geometry.apply(lambda g: _so_poligonos(make_valid(g)))
    coluna_codigo = coluna_codigo or achar_coluna_codigo(imoveis)
    if coluna_codigo is None:
        imoveis["cod_imovel"] = [f"sem_codigo_{i}" for i in range(len(imoveis))]
        coluna_codigo = "cod_imovel"
    imoveis = imoveis.reset_index(drop=True)
    imoveis["_idx"] = imoveis.index
    imoveis["area_imovel_ha"] = imoveis.geometry.area / 10_000

    total_perda_ha = float(perda.geometry.area.sum() / 10_000)
    resumo = {
        "n_poligonos_perda": int(len(perda)),
        "perda_total_ha": round(total_perda_ha, 2),
        "n_imoveis_analisados": (
            int(len(imoveis)) if area_analisada is None
            else int(imoveis.geometry.intersects(area_analisada).sum())
        ),
        "n_imoveis_sem_geometria_descartados": n_sem_geometria,
    }
    colunas = [coluna_codigo, "area_imovel_ha", "perda_ha", "perda_pct", "n_poligonos",
               "prioridade", "geometry"]  # fmt: skip
    if perda.empty or imoveis.empty:
        resumo.update(n_imoveis_com_perda=0, perda_em_imoveis_ha=0.0, perda_fora_imoveis_ha=
                      round(total_perda_ha, 2))  # fmt: skip
        vazio = gpd.GeoDataFrame(columns=colunas, geometry="geometry", crs=crs)
        return vazio, resumo

    tem_epoca = "epoca_deteccao" in perda.columns
    inter = gpd.overlay(
        imoveis[["_idx", "geometry"]],
        perda[["id_perda", "geometry"] + (["epoca_deteccao"] if tem_epoca else [])],
        how="intersection", keep_geom_type=True,
    )  # fmt: skip
    inter["ha"] = inter.geometry.area / 10_000
    por_imovel = inter.groupby("_idx").agg(
        perda_ha=("ha", "sum"), n_poligonos=("id_perda", "nunique")
    )
    colunas_epoca: list[str] = []
    if tem_epoca:
        # hectares por epoca_deteccao ("2025", "2026", "2025 e 2026") e epocas que tocam o imovel
        ha_ep = inter.pivot_table(
            index="_idx", columns="epoca_deteccao", values="ha", aggfunc="sum", fill_value=0.0
        )
        ha_ep.columns = ["ha_" + str(c).replace(" ", "_") for c in ha_ep.columns]
        por_imovel = por_imovel.join(ha_ep)
        epocas_imovel = inter.groupby("_idx")["epoca_deteccao"].agg(
            lambda s: ", ".join(sorted({a for v in s for a in str(v).split(" e ")}))
        )
        por_imovel["epocas"] = epocas_imovel
        colunas_epoca = ["epocas", *ha_ep.columns]
    resultado = imoveis.join(por_imovel, on="_idx", how="inner")
    resultado["perda_pct"] = resultado["perda_ha"] / resultado["area_imovel_ha"] * 100
    resultado["prioridade"] = [
        prioridade(h, p) for h, p in zip(resultado["perda_ha"], resultado["perda_pct"], strict=True)
    ]
    resultado = resultado.sort_values("perda_ha", ascending=False).reset_index(drop=True)
    resultado.insert(0, "ordem", resultado.index + 1)
    resultado = resultado[["ordem", *colunas[:-1], *colunas_epoca, "geometry"]]
    numericas = [c for c in colunas_epoca if c != "epocas"]
    for c in ("area_imovel_ha", "perda_ha", "perda_pct", *numericas):
        resultado[c] = resultado[c].round(3)

    uniao_imoveis = imoveis.geometry.union_all()
    dentro_ha = float(perda.geometry.intersection(uniao_imoveis).area.sum() / 10_000)
    soma_por_imovel = float(resultado["perda_ha"].sum())
    resumo.update(
        n_imoveis_com_perda=int(len(resultado)),
        perda_em_imoveis_ha=round(dentro_ha, 2),
        perda_fora_imoveis_ha=round(total_perda_ha - dentro_ha, 2),
        soma_perda_por_imovel_ha=round(soma_por_imovel, 2),
        nota_sobreposicao=(
            "A soma por imovel pode passar de perda_em_imoveis_ha porque imoveis do CAR se "
            "sobrepoem; o total geral usa a uniao dos imoveis, sem contar duas vezes."
        ),
        **(
            {
                # total real por epoca: todos os poligonos de perda, dentro ou fora de imoveis,
                # sem dupla contagem de imoveis sobrepostos
                "perda_por_epoca_deteccao_ha": {
                    str(ep): round(float(ha), 2)
                    for ep, ha in (perda.geometry.area / 10_000)
                    .groupby(perda["epoca_deteccao"]).sum().items()
                },
                "soma_perda_por_imovel_por_epoca_ha": {
                    c[3:].replace("_", " "): round(float(resultado[c].sum()), 2)
                    for c in colunas_epoca if c != "epocas"
                },
                "nota_perda_por_epoca": (
                    "perda_por_epoca_deteccao_ha e o total do municipio por epoca (todos os "
                    "poligonos de perda). soma_perda_por_imovel_por_epoca_ha soma a perda de "
                    "cada imovel: so a parte dentro de imoveis e com dupla contagem onde eles "
                    "se sobrepoem; nao usar como total."
                ),
            } if colunas_epoca else {}
        ),
        contagem_prioridade={k: int(v) for k, v in resultado["prioridade"].value_counts().items()},
    )
    return gpd.GeoDataFrame(resultado, geometry="geometry", crs=crs), resumo


def gravar(resultado: gpd.GeoDataFrame, pasta: Path) -> tuple[Path, Path]:
    """Grava CSV (sem geometria) e GeoPackage."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    csv = pasta / "imoveis_prioridade.csv"
    gpkg = pasta / "imoveis_prioridade.gpkg"
    pd.DataFrame(resultado.drop(columns="geometry")).to_csv(csv, index=False)
    resultado.to_file(gpkg, layer="imoveis_prioridade", driver="GPKG")
    return csv, gpkg
