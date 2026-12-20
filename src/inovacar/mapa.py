"""Mapa HTML (folium) e figura PNG (matplotlib). Sem nome de pessoa nem codigo de imovel."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import matplotlib
import numpy as np
import rasterio

matplotlib.use("Agg")
import folium  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from inovacar.autorizacoes import CLASSES, COR_CLASSE  # noqa: E402

VERDE = (46, 139, 87)
VERMELHO = (215, 25, 28)
ATRIBUICAO = (
    "Contains modified Copernicus Sentinel data (via Earth Search) | MapBiomas Project, "
    "Collection 10 | INPE PRODES/DETER (CC BY-SA 4.0), Assis et al. 2019 | "
    "ESA WorldCover 2021 (CC BY 4.0) | IBGE | SFB/MGI Sicar"
)
COR_EPOCA = {"2025": "#d7191c", "2026": "#2c7bb6", "2025 e 2026": "#7b3294"}
COR = {"alta": "#b2182b", "media": "#ef8a62", "baixa": "#fddbc7"}


def _base_png(tif: Path, destino: Path, modo: str, max_lado: int = 2500):
    """PNG lat/lon da base atualizada: 'base' (1 e 2 verdes) ou 'atualizada' (2 vermelho).

    Le o raster reduzido (vizinho mais proximo), nunca inteiro em resolucao cheia.
    """
    from inovacar.mosaico import gravar_png_wgs84

    with rasterio.open(tif) as src:
        fator = max(1.0, max(src.width, src.height) / max_lado)
        h, w = int(src.height / fator), int(src.width / fator)
        v = src.read(1, out_shape=(h, w), resampling=rasterio.enums.Resampling.nearest)
        transform = src.transform @ src.transform.scale(src.width / w, src.height / h)
        crs = src.crs
    rgba = np.zeros((4, h, w), np.uint8)
    verde = (v == 1) | (v == 2) if modo == "base" else (v == 1)
    for i, c in enumerate(VERDE):
        rgba[i][verde] = c
    if modo != "base":
        for i, c in enumerate(VERMELHO):
            rgba[i][v == 2] = c
    rgba[3][verde | (v == 2)] = 150 if modo != "base" else 0
    rgba[3][verde] = 150
    return gravar_png_wgs84(destino, rgba, transform, crs, max_lado), destino


def _camadas_raster(m, saida: Path | None, base_atualizada, rgb_antes, rgb_depois) -> list[str]:
    """Adiciona as camadas raster opcionais (desligadas por padrao); devolve os nomes."""
    import tempfile

    adicionadas = []
    extras = []
    tmp = tempfile.TemporaryDirectory()
    if base_atualizada and Path(base_atualizada).exists():
        pasta = Path(tmp.name)
        nomes = {
            "base": "Vegetacao nativa da base",
            "atualizada": "Base atualizada (verde = mantida, vermelho = perda)",
        }
        for modo, nome in nomes.items():
            limites, png = _base_png(Path(base_atualizada), pasta / f"_camada_{modo}.png", modo)
            extras.append((nome, png, limites))
    for nome, caminho in (("Cor natural antes", rgb_antes), ("Cor natural depois", rgb_depois)):
        if caminho and Path(caminho).exists():
            png = Path(caminho).with_suffix(".png")
            meta = Path(caminho).with_suffix(".json")
            if png.exists() and meta.exists():
                lim = json.loads(meta.read_text(encoding="utf-8"))[
                    "limites_wgs84_sul_oeste_norte_leste"
                ]
                extras.append((nome, png, tuple(lim)))
    for nome, png, (sul, oeste, norte, leste) in extras:
        folium.raster_layers.ImageOverlay(
            image=str(png), bounds=[[sul, oeste], [norte, leste]], name=nome, show=False,
            opacity=1.0 if nome.startswith("Cor") else 0.8,
        ).add_to(m)  # fmt: skip
        adicionadas.append(nome)
    tmp.cleanup()  # o folium ja embutiu as imagens (base64) no HTML
    return adicionadas


def _legenda(
    m, tem_base: bool, epocas: list[str] | None = None, com_imoveis: bool = True,
    classes: list[str] | None = None,
) -> None:
    linhas = (
        [
            f'<span style="background:{COR[n]}">&nbsp;&nbsp;&nbsp;</span> Imovel, prioridade {n}'
            for n in COR
        ]
        if com_imoveis
        else []
    )
    if classes:
        for c in classes:
            linhas.append(
                f'<span style="background:{COR_CLASSE[c]}">&nbsp;&nbsp;&nbsp;</span> Perda: {c}'
            )
        linhas.append("<i>Nas bases consultadas; nao e decisao de legalidade.</i>")
    elif epocas:
        for e in epocas:
            cor = COR_EPOCA.get(e, "#d7191c")
            linhas.append(
                f'<span style="background:{cor}">&nbsp;&nbsp;&nbsp;</span> Perda detectada em {e}'
            )
    else:
        linhas.append('<span style="background:#d7191c">&nbsp;&nbsp;&nbsp;</span> Perda detectada')
    if tem_base:
        linhas.append(
            '<span style="background:rgb(46,139,87)">&nbsp;&nbsp;&nbsp;</span> Vegetacao nativa'
        )
    html = (
        '<div style="position:fixed;bottom:24px;left:12px;z-index:9999;background:white;'
        'padding:8px 10px;border:1px solid #888;font:12px sans-serif;line-height:1.5">'
        "<b>Legenda</b><br>" + "<br>".join(linhas) + "</div>"
    )
    m.get_root().html.add_child(folium.Element(html))


def _rodape_atribuicao(m) -> None:
    html = (
        '<div style="position:fixed;bottom:0;right:0;z-index:9999;background:rgba(255,255,255,.85);'
        f'padding:2px 6px;font:10px sans-serif;max-width:60%">{ATRIBUICAO}</div>'
    )
    m.get_root().html.add_child(folium.Element(html))


def mapa_html(
    limite: gpd.GeoDataFrame,
    perda: gpd.GeoDataFrame,
    imoveis: gpd.GeoDataFrame,
    caminho: Path,
    max_imoveis: int = 2000,
    anonimizar: bool = True,
    base_atualizada: Path | None = None,
    rgb_antes: Path | None = None,
    rgb_depois: Path | None = None,
) -> Path:
    """Mapa interativo: limite, perda e imoveis com perda por prioridade.

    `anonimizar=True` (padrao, mapa publico): sem codigo de imovel e SEM o contorno dos imoveis
    (so os poligonos de indicio de perda, que nao trazem ligacao com imovel). Com False (mapa
    interno) os imoveis aparecem com o codigo no tooltip.
    Camadas opcionais (desligadas no seletor): base atualizada (valores 1 e 2) e RGB antes/depois.
    """
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if anonimizar:  # classes de autorizacao nao saem em versao anonimizada
        perda = perda.drop(columns=["classe_autorizacao"], errors="ignore")
    lim = limite.to_crs(4326)
    minx, miny, maxx, maxy = lim.total_bounds
    m = folium.Map(location=[(miny + maxy) / 2, (minx + maxx) / 2], tiles="OpenStreetMap")
    m.fit_bounds([[miny, minx], [maxy, maxx]])
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri World Imagery", name="Imagem de satelite", show=False,
    ).add_to(m)  # fmt: skip
    epocas: list[str] | None = None
    adicionadas = _camadas_raster(m, caminho.parent, base_atualizada, rgb_antes, rgb_depois)
    folium.GeoJson(
        lim[["geometry"]], name="Limite municipal",
        style_function=lambda _: {"color": "#333", "weight": 2, "fill": False},
    ).add_to(m)  # fmt: skip
    if len(imoveis) and not anonimizar:
        colunas = ["ordem", "perda_ha", "perda_pct", "prioridade", "geometry"]
        im = imoveis.head(max_imoveis).to_crs(4326)[colunas].copy()
        campos = ["ordem", "perda_ha", "perda_pct", "prioridade"]
        rotulos = ["Posicao na lista", "Perda (ha)", "Perda (% do imovel)", "Prioridade"]
        if "ha_sem_autorizacao" in imoveis.columns and "classe_autorizacao" in perda.columns:
            for col, rot in (("ha_sem_autorizacao", "Perda sem autorizacao encontrada (ha)"),
                             ("ha_parcial_a_conferir", "Perda parcial / a conferir (ha)"),
                             ("ha_com_autorizacao", "Perda com autorizacao registrada (ha)")):
                im[col] = imoveis.head(max_imoveis)[col].values
                campos.append(col)
                rotulos.append(rot)
        if "cod_imovel" in imoveis.columns:
            im.insert(0, "cod_imovel", imoveis.head(max_imoveis)["cod_imovel"].astype(str).values)
            campos, rotulos = ["cod_imovel"] + campos, ["Codigo do imovel (Sicar)"] + rotulos
        folium.GeoJson(
            im, name="Imoveis com perda (prioridade)",
            style_function=lambda f: {
                "color": COR.get(f["properties"]["prioridade"], "#999"),
                "weight": 1.5, "fillOpacity": 0.15,
            },
            tooltip=folium.GeoJsonTooltip(fields=campos, aliases=rotulos),
            popup=folium.GeoJsonPopup(fields=campos, aliases=rotulos),
        ).add_to(m)  # fmt: skip
    classes_legenda = None
    if len(perda) and "classe_autorizacao" in perda.columns:
        p = perda.to_crs(4326)[["area_ha", "classe_autorizacao", "geometry"]].copy()
        p["geometry"] = p.geometry.simplify(0.00003)
        folium.GeoJson(
            p, name="Perda detectada (por situacao de autorizacao)",
            style_function=lambda f: {
                "color": COR_CLASSE.get(f["properties"]["classe_autorizacao"], "#d7191c"),
                "weight": 0.5, "fillOpacity": 0.7,
                "fillColor": COR_CLASSE.get(f["properties"]["classe_autorizacao"], "#d7191c"),
            },
            tooltip=folium.GeoJsonTooltip(
                fields=["classe_autorizacao", "area_ha"],
                aliases=["Autorizacao (bases consultadas)", "Area (ha)"],
            ),
        ).add_to(m)  # fmt: skip
        classes_legenda = [c for c in CLASSES if (p["classe_autorizacao"] == c).any()]
    elif len(perda):
        por_epoca = "epoca_deteccao" in perda.columns
        p = perda.to_crs(4326)[["area_ha", *(["epoca_deteccao"] if por_epoca else []), "geometry"]]
        p = p.copy()
        p["geometry"] = p.geometry.simplify(0.00003)
        campos_p, rot_p = ["area_ha"], ["Area (ha)"]
        if por_epoca:
            campos_p, rot_p = ["epoca_deteccao", "area_ha"], ["Detectada em", "Area (ha)"]
            epocas = sorted(p["epoca_deteccao"].unique())
        folium.GeoJson(
            p, name="Perda detectada",
            style_function=lambda f: {
                "color": COR_EPOCA.get(f["properties"].get("epoca_deteccao"), "#d7191c"),
                "weight": 0.5, "fillOpacity": 0.7,
                "fillColor": COR_EPOCA.get(f["properties"].get("epoca_deteccao"), "#d7191c"),
            },
            tooltip=folium.GeoJsonTooltip(fields=campos_p, aliases=rot_p),
        ).add_to(m)  # fmt: skip
    _legenda(
        m, any(n.startswith("Vegetacao") for n in adicionadas), epocas, not anonimizar,
        classes_legenda,
    )
    _rodape_atribuicao(m)
    folium.LayerControl().add_to(m)
    m.save(str(caminho))
    return caminho


def figura_png(
    limite: gpd.GeoDataFrame,
    perda: gpd.GeoDataFrame,
    imoveis: gpd.GeoDataFrame,
    caminho: Path,
    titulo: str = "Perda de vegetacao nativa e imoveis por prioridade",
    anonimizar: bool = False,
) -> Path:
    """Figura PNG. Com `anonimizar=True` nao desenha o contorno dos imoveis."""
    if anonimizar:
        imoveis = imoveis.iloc[0:0]
        titulo = "Perda de vegetacao nativa (indicios)"
        perda = perda.drop(columns=["classe_autorizacao"], errors="ignore")
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, 9), dpi=130)
    limite.plot(ax=ax, facecolor="#f4f4f0", edgecolor="#333", linewidth=1)
    for nivel in ("baixa", "media", "alta"):
        sub = imoveis[imoveis["prioridade"] == nivel] if len(imoveis) else imoveis
        if len(sub):
            sub.to_crs(limite.crs).plot(
                ax=ax, facecolor="none", edgecolor=COR[nivel], linewidth=1.2
            )
    perda_itens = []
    if len(perda) and "classe_autorizacao" in perda.columns:
        for c in CLASSES:
            sub = perda[perda["classe_autorizacao"] == c]
            if len(sub):
                sub.to_crs(limite.crs).plot(ax=ax, color=COR_CLASSE[c])
                perda_itens.append(Patch(facecolor=COR_CLASSE[c], label=f"Perda: {c}"))
    elif len(perda) and "epoca_deteccao" in perda.columns:
        for e, sub in perda.to_crs(limite.crs).groupby("epoca_deteccao"):
            cor = COR_EPOCA.get(e, "#d7191c")
            sub.plot(ax=ax, color=cor)
            perda_itens.append(Patch(facecolor=cor, label=f"Perda detectada em {e}"))
    elif len(perda):
        perda.to_crs(limite.crs).plot(ax=ax, color="#d7191c", label="Perda detectada")
        perda_itens.append(Patch(facecolor="#d7191c", label="Perda detectada"))
    ax.set_title(titulo)
    ax.set_axis_off()
    itens = [] if anonimizar else [
        Patch(edgecolor=c, facecolor="none", label=f"Imovel, prioridade {n}")
        for n, c in COR.items()
    ]
    itens.extend(perda_itens)
    ax.legend(handles=itens, loc="lower left", fontsize=8)
    fig.savefig(caminho, bbox_inches="tight")
    plt.close(fig)
    return caminho
