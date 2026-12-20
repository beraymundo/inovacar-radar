"""Mapa HTML (folium) e figura PNG (matplotlib). Sem nome de pessoa nem codigo de imovel."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import folium  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

COR = {"alta": "#b2182b", "media": "#ef8a62", "baixa": "#fddbc7"}


def mapa_html(
    limite: gpd.GeoDataFrame,
    perda: gpd.GeoDataFrame,
    imoveis: gpd.GeoDataFrame,
    caminho: Path,
    max_imoveis: int = 2000,
) -> Path:
    """Mapa interativo: limite, perda e imoveis com perda por prioridade."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    lim = limite.to_crs(4326)
    minx, miny, maxx, maxy = lim.total_bounds
    m = folium.Map(location=[(miny + maxy) / 2, (minx + maxx) / 2], tiles="OpenStreetMap")
    m.fit_bounds([[miny, minx], [maxy, maxx]])
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri World Imagery", name="Imagem de satelite", show=False,
    ).add_to(m)  # fmt: skip
    folium.GeoJson(
        lim[["geometry"]], name="Limite municipal",
        style_function=lambda _: {"color": "#333", "weight": 2, "fill": False},
    ).add_to(m)  # fmt: skip
    if len(imoveis):
        im = imoveis.head(max_imoveis).to_crs(4326)[
            ["ordem", "perda_ha", "perda_pct", "prioridade", "geometry"]
        ]
        folium.GeoJson(
            im, name="Imoveis com perda (prioridade)",
            style_function=lambda f: {
                "color": COR.get(f["properties"]["prioridade"], "#999"),
                "weight": 1.5, "fillOpacity": 0.15,
            },
            tooltip=folium.GeoJsonTooltip(
                fields=["ordem", "perda_ha", "perda_pct", "prioridade"],
                aliases=["Posicao na lista", "Perda (ha)", "Perda (% do imovel)", "Prioridade"],
            ),
        ).add_to(m)  # fmt: skip
    if len(perda):
        p = perda.to_crs(4326)[["area_ha", "geometry"]].copy()
        p["geometry"] = p.geometry.simplify(0.00003)
        folium.GeoJson(
            p, name="Perda detectada",
            style_function=lambda _: {"color": "#d7191c", "weight": 0.5, "fillOpacity": 0.7},
            tooltip=folium.GeoJsonTooltip(fields=["area_ha"], aliases=["Area (ha)"]),
        ).add_to(m)  # fmt: skip
    folium.LayerControl().add_to(m)
    m.save(str(caminho))
    return caminho


def figura_png(
    limite: gpd.GeoDataFrame,
    perda: gpd.GeoDataFrame,
    imoveis: gpd.GeoDataFrame,
    caminho: Path,
    titulo: str = "Perda de vegetacao nativa e imoveis por prioridade",
) -> Path:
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
    if len(perda):
        perda.to_crs(limite.crs).plot(ax=ax, color="#d7191c", label="Perda detectada")
    ax.set_title(titulo)
    ax.set_axis_off()
    itens = [
        Patch(edgecolor=c, facecolor="none", label=f"Imovel, prioridade {n}")
        for n, c in COR.items()
    ]
    itens.append(Patch(facecolor="#d7191c", label="Perda detectada"))
    ax.legend(handles=itens, loc="lower left", fontsize=8)
    fig.savefig(caminho, bbox_inches="tight")
    plt.close(fig)
    return caminho
