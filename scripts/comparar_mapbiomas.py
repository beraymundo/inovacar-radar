"""Mapa FBDS 2013, sem e com as manchas da ponte, contra a vegetacao nativa do MapBiomas.

Lagoa do Mato, grade de 10 m (SIRGAS 2000 / UTM 23S), MapBiomas Colecao 10 (30 m, espelho)
reamostrado por vizinho mais proximo. So le a proposta; nada em saidas/ e alterado.
Precisa de dados/lagoa_do_mato/mapbiomas{_2022,_2023,}.tif, da base e de uma proposta da ponte.
Rodar da raiz: python scripts/comparar_mapbiomas.py [proposta.gpkg] [saida.json]
"""

import json
import sys

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window
from shapely.geometry import box

PADRAO = [
    "saidas/lagoa_do_mato/ponte/proposta.gpkg",
    "saidas/lagoa_do_mato/comparacao_mapbiomas.json",
]
PROPOSTA, SAIDA = [*sys.argv[1:3], *PADRAO[len(sys.argv[1:3]) :]]
D, UTM, PX = "dados/lagoa_do_mato", 31983, 10.0
NATIVAS = [3, 4, 5, 6, 11, 12, 49, 50]
ANOS_MB = {2022: "mapbiomas_2022.tif", 2023: "mapbiomas_2023.tif", 2024: "mapbiomas.tif"}

lim = gpd.read_file(f"{D}/limite.gpkg").to_crs(UTM)
veg = gpd.read_file("dados/base_referencia/lagoa_do_mato.gpkg", layer="VEGETACAO_ATUAL").to_crs(UTM)
m = gpd.read_file(PROPOSTA, layer="propostas").to_crs(UTM)
volta = m.a_conferir.fillna("").str.contains("pode_ter_voltado")

# versoes do mapa: nome -> manchas retiradas da vegetacao
VERSOES = {
    "a_fbds_2013": m.ano < 0,
    "b_prodes_ate_2022": m.prodes_ano <= 2022,
    "b_prodes_ate_2024": m.prodes_ano <= 2024,
    "b_prodes_ate_2025": m.prodes_ano <= 2025,
    "c_prodes_deter_radar": m.ano > 0,
    "c_sem_pode_ter_voltado": ~volta,
}
GRUPOS = {
    "todas": m.ano > 0,
    "ano_ate_2022": m.ano <= 2022,
    "ano_2023_em_diante": m.ano >= 2023,
    "ano_2023_2024": m.ano.isin([2023, 2024]),
    "pode_ter_voltado": volta,
    "prodes_2025": m.prodes_ano == 2025,
    "prodes_2026_preliminar": m.prodes_ano == 2026,
    "so_deter": m.fontes == "DETER",
    "so_radar": m.fontes == "RADAR",
    "deter_radar_sem_prodes": m.fontes == "DETER+RADAR",
    **{f"prodes_{a}": m.prodes_ano == a for a in range(2014, 2025)},
}

x0, y0, x1, y1 = lim.total_bounds
x0, y1 = np.floor(x0 / PX) * PX, np.ceil(y1 / PX) * PX
W, H = int(np.ceil((x1 - x0) / PX)), int(np.ceil((y1 - y0) / PX))
T = from_origin(x0, y1, PX, PX)
idx_veg, idx_m = veg.sindex, m.sindex
fontes = {a: rasterio.open(f"{D}/{f}") for a, f in ANOS_MB.items()}
vrts = {
    a: WarpedVRT(s, crs=f"EPSG:{UTM}", transform=T, width=W, height=H, nodata=0)
    for a, s in fontes.items()
}

conf = {
    (a, v): np.zeros(4, np.int64) for a in ANOS_MB for v in VERSOES
}  # tn, so mb, so mapa, ambos
manchas = {(a, g): np.zeros(2, np.int64) for a in ANOS_MB for g in [*GRUPOS, "fora_das_manchas"]}

for lin in range(0, H, 1024):
    h = min(1024, H - lin)
    jan, tj = Window(0, lin, W, h), from_origin(x0, y1 - lin * PX, PX, PX)
    quadro = box(x0, y1 - (lin + h) * PX, x0 + W * PX, y1 - lin * PX)

    def ras(geoms, tj=tj, h=h):
        if not len(geoms):
            return np.zeros((h, W), bool)
        return rasterize(((g, 1) for g in geoms), (h, W), transform=tj, dtype="uint8").astype(bool)

    dentro = ras(lim.geometry.values)
    base = ras(veg.geometry.values[idx_veg.query(quadro)]) & dentro
    na_janela = np.zeros(len(m), bool)
    na_janela[idx_m.query(quadro)] = True
    ret = {v: ras(m.geometry.values[sel.values & na_janela]) for v, sel in VERSOES.items()}
    grp = {g: ras(m.geometry.values[sel.values & na_janela]) & base for g, sel in GRUPOS.items()}
    grp["fora_das_manchas"] = base & ~grp["todas"]
    for a, vrt in vrts.items():
        classe = vrt.read(1, window=jan)
        valido = dentro & (classe != 0) & (classe != 27)
        mb = np.isin(classe, NATIVAS)
        for v, r in ret.items():
            mapa = base & ~r
            conf[a, v] += np.bincount((mapa[valido] * 2 + mb[valido]).astype(np.uint8), minlength=4)
        for g, sel in grp.items():
            s = sel & valido
            manchas[a, g] += [s.sum(), (s & ~mb).sum()]

res = {"grade_m": PX, "mapas": {}, "manchas": {}}
for (a, v), (tn, fn, fp, tp) in conf.items():
    res["mapas"].setdefault(str(a), {})[v] = {
        "vegetacao_mapa_ha": round((tp + fp) / 100),
        "vegetacao_mapbiomas_ha": round((tp + fn) / 100),
        "concordancia_pct": round(100 * (tp + tn) / (tp + tn + fp + fn), 2),
        "omissao_pct": round(100 * fn / (tp + fn), 2),
        "comissao_pct": round(100 * fp / (tp + fp), 2),
        "f1": round(2 * tp / (2 * tp + fp + fn), 4),
    }
for (a, g), (n, fora) in manchas.items():
    res["manchas"].setdefault(str(a), {})[g] = {
        "ha": round(n / 100, 1),
        "pct_nao_vegetacao_no_mapbiomas": round(100 * fora / n, 1) if n else None,
    }
with open(SAIDA, "w", encoding="utf-8") as f:
    json.dump(res, f, indent=2)
for a, t in res["mapas"].items():
    print("MapBiomas", a)
    for v, r in t.items():
        print("  ", v, *r.values())
for g in res["manchas"]["2024"]:
    print(
        g,
        res["manchas"]["2024"][g]["ha"],
        [res["manchas"][str(a)][g]["pct_nao_vegetacao_no_mapbiomas"] for a in ANOS_MB],
    )
