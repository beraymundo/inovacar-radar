"""Mapa da FBDS com as manchas do aceite em lote, contra MapBiomas 2024 e WorldCover 2021.

Metodo em docs/exatidao_lote.md, escrito antes dos resultados. So le saidas/lagoa_do_mato e
saidas/amostra_ma; grava em saidas/exatidao_lote e baixa recortes para dados/exatidao_lote.
Um municipio por processo (memoria); o que ja foi medido e pulado.
Rodar da raiz: python scripts/exatidao_lote.py          (baixa, mede o que falta e resume)
               python scripts/exatidao_lote.py --municipio A2
               python scripts/exatidao_lote.py --resumo
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window
from shapely.geometry import box

from inovacar import fontes
from inovacar import ponte_esquema as pe

RAIZ = Path(__file__).resolve().parents[1]
SAIDA = RAIZ / "saidas" / "exatidao_lote"
DADOS = RAIZ / "dados" / "exatidao_lote"
TRAVA = RAIZ / "saidas" / ".trava_pesado"
PX = 10.0
LAGOA = "Lagoa"
AMOSTRA = ["A1", "A2", "A5", "A6", "A7", "A8", "A9", "A10", "A11"]  # Cerrado
EMPATE_F1 = 0.001
REGUAS = {
    # nome: (ultimo ano do PRODES que cabe na regua, classes nativas, classes sem dado)
    "mapbiomas_2024": (2024, [3, 4, 5, 6, 11, 12, 49, 50], [0, 27]),
    "worldcover_2021": (2021, [10, 20, 90, 95], [0]),
}


def elegivel(a_conferir) -> np.ndarray:
    """A regra do botao de lote da pagina: tudo menos o que tem `pode_ter_voltado`."""
    return np.array(["pode_ter_voltado" not in pe.lista_avisos(v) for v in a_conferir], bool)


def variantes(prodes_ano, a_conferir, corte: int) -> dict[str, np.ndarray]:
    """Quais manchas saem da vegetacao em cada variante. Sem PRODES (NaN), nunca sai."""
    ate = np.asarray(prodes_ano, float) <= corte
    return {
        "original": np.zeros(len(ate), bool),
        "todas": ate,
        "lote": ate & elegivel(a_conferir),
    }


def metricas(conf) -> dict:
    """`conf` = contagens (nenhum, so regua, so mapa, ambos) em pixels de 10 m."""
    tn, fn, fp, tp = (int(v) for v in conf)

    def razao(a, b):
        return a / b if b else None

    return {
        "vegetacao_mapa_ha": (tp + fp) / 100,
        "vegetacao_regua_ha": (tp + fn) / 100,
        "concordancia_pct": razao(100 * (tp + tn), tp + tn + fp + fn),
        "omissao_pct": razao(100 * fn, tp + fn),
        "comissao_pct": razao(100 * fp, tp + fp),
        "f1": razao(2 * tp, 2 * tp + fp + fn),
        "pixels": [tn, fn, fp, tp],
    }


def medir(limite, veg, manchas, raster: Path, epsg: int, corte: int, nativas, sem_dado,
          faixa: int = 1024) -> dict:  # fmt: skip
    """Compara as variantes com a regua, em faixas. Geometrias ja no CRS metrico."""
    x0, y0, x1, y1 = limite.total_bounds
    x0, y1 = np.floor(x0 / PX) * PX, np.ceil(y1 / PX) * PX
    w, h_total = int(np.ceil((x1 - x0) / PX)), int(np.ceil((y1 - y0) / PX))
    t = from_origin(x0, y1, PX, PX)
    sel = variantes(manchas.prodes_ano, manchas.a_conferir, corte)
    conf = {v: np.zeros(4, np.int64) for v in sel}
    # diagnostico: [pixels, pixels que a regua nao ve como nativos]
    grupos = {g: np.zeros(2, np.int64) for g in ("elegiveis", "nao_elegiveis", "restante")}
    idx_veg, idx_m = veg.sindex, manchas.sindex

    with (
        rasterio.open(raster) as src,
        WarpedVRT(src, crs=f"EPSG:{epsg}", transform=t, width=w, height=h_total, nodata=0) as vrt,
    ):
        for lin in range(0, h_total, faixa):
            h = min(faixa, h_total - lin)
            tj = from_origin(x0, y1 - lin * PX, PX, PX)
            quadro = box(x0, y1 - (lin + h) * PX, x0 + w * PX, y1 - lin * PX)

            def ras(geoms, tj=tj, h=h):
                if not len(geoms):
                    return np.zeros((h, w), bool)
                formas = ((g, 1) for g in geoms)
                return rasterize(formas, (h, w), transform=tj, dtype="uint8").astype(bool)

            dentro = ras(limite.geometry.values)
            base = ras(veg.geometry.values[idx_veg.query(quadro)]) & dentro
            na_faixa = np.zeros(len(manchas), bool)
            na_faixa[idx_m.query(quadro)] = True
            ret = {v: ras(manchas.geometry.values[s & na_faixa]) for v, s in sel.items()}
            classe = vrt.read(1, window=Window(0, lin, w, h))
            valido = dentro & ~np.isin(classe, sem_dado)
            regua = np.isin(classe, nativas)
            for v, r in ret.items():
                mapa = base & ~r
                par = (mapa[valido] * 2 + regua[valido]).astype(np.uint8)
                conf[v] += np.bincount(par, minlength=4)
            partes = {
                "elegiveis": base & ret["lote"],
                "nao_elegiveis": base & ret["todas"] & ~ret["lote"],
                "restante": base & ~ret["todas"],
            }
            for g, s in partes.items():
                s = s & valido
                grupos[g] += [s.sum(), (s & ~regua).sum()]

    esperado = veg.geometry.area.sum() / 10_000
    n_sel = {v: int(s.sum()) for v, s in sel.items()}
    return {
        "corte_prodes": corte,
        "variantes": {v: metricas(c) | {"n_manchas": n_sel[v]} for v, c in conf.items()},
        "diagnostico": {
            g: {
                "ha": n / 100,
                "pct_regua_sem_vegetacao": 100 * fora / n if n else None,
            }
            for g, (n, fora) in grupos.items()
        },
        "vegetacao_vetor_ha": float(esperado),
    }


def comparar(variante: dict, referencia: dict) -> str:
    """'sobe', 'desce' ou 'sem efeito' pelo F1 (limiar fixado no metodo)."""
    d = variante["f1"] - referencia["f1"]
    if abs(d) < EMPATE_F1:
        return "sem efeito"
    return "sobe" if d > 0 else "desce"


# --- arquivos de cada municipio ---------------------------------------------------------


def caminhos(rotulo: str) -> dict:
    if rotulo == LAGOA:
        d = RAIZ / "dados" / "lagoa_do_mato"
        return {
            "epsg": 31983,
            "limite": d / "limite.gpkg",
            "base": RAIZ / "dados" / "base_referencia" / "lagoa_do_mato.gpkg",
            "proposta": RAIZ / "saidas" / "lagoa_do_mato" / "ponte" / "proposta.gpkg",
            "mapbiomas_2024": d / "mapbiomas.tif",
            "worldcover_2021": d / "cobertura.tif",
        }
    pasta = RAIZ / "saidas" / "amostra_ma" / rotulo
    codigo = json.loads((pasta / "estado.json").read_text(encoding="utf-8"))["codigo"]
    d = RAIZ / "dados" / "amostra_ma" / "dados"
    meta = json.loads((pasta / "ponte" / "proposta.json").read_text(encoding="utf-8"))
    return {
        "epsg": int(meta["parametros"]["epsg"]),
        "limite": d / f"m{codigo}" / "limite.gpkg",
        "base": d / "base_referencia" / f"m{codigo}.gpkg",
        "proposta": pasta / "ponte" / "proposta.gpkg",
        "mapbiomas_2024": DADOS / f"m{codigo}" / "mapbiomas.tif",
        "worldcover_2021": DADOS / f"m{codigo}" / "cobertura.tif",
    }


def baixar(rotulo: str) -> None:
    c = caminhos(rotulo)
    faltam = [r for r in REGUAS if not c[r].exists()]
    if not faltam:
        return
    bbox = fontes.bbox_do_limite(c["limite"])
    funcoes = {
        "mapbiomas_2024": fontes.baixar_mapbiomas,
        "worldcover_2021": fontes.baixar_worldcover,
    }
    for r in faltam:
        tmp = c[r].with_name("parcial_" + c[r].name)
        funcoes[r](bbox, tmp)
        os.replace(tmp, c[r])
        print(f"{rotulo}: {r} baixado, {c[r].stat().st_size / 1e6:.2f} MB", flush=True)


def pico_mb() -> float | None:
    try:
        import psutil
    except ImportError:
        return None
    m = psutil.Process().memory_info()
    return round(getattr(m, "peak_wset", m.rss) / 1e6, 1)


@contextmanager
def trava():
    """Trava de trabalho pesado; so remove a que este processo criou."""
    TRAVA.parent.mkdir(parents=True, exist_ok=True)
    try:
        TRAVA.mkdir()
    except FileExistsError:
        raise SystemExit(f"Outra tarefa pesada em andamento ({TRAVA}); tente depois.") from None
    try:
        yield
    finally:
        TRAVA.rmdir()


def municipio(rotulo: str) -> None:
    destino = SAIDA / f"{rotulo}.json"
    if destino.exists():
        print(f"{rotulo}: já medido")
        return
    with trava():
        inicio = time.time()
        os.environ.setdefault("GDAL_CACHEMAX", "128")
        baixar(rotulo)
        c = caminhos(rotulo)
        epsg = c["epsg"]
        limite = gpd.read_file(c["limite"]).to_crs(epsg)
        veg = gpd.read_file(c["base"], layer="VEGETACAO_ATUAL").to_crs(epsg)
        manchas = gpd.read_file(c["proposta"], layer="propostas").to_crs(epsg)
        res = {"rotulo": rotulo, "reguas": {}}
        for nome, (corte, nativas, sem_dado) in REGUAS.items():
            res["reguas"][nome] = medir(
                limite, veg, manchas, c[nome], epsg, corte, nativas, sem_dado
            )
        res["segundos"] = round(time.time() - inicio, 1)
        res["pico_mb"] = pico_mb()
        SAIDA.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_suffix(".tmp")
        tmp.write_text(json.dumps(res, indent=2), encoding="utf-8")
        os.replace(tmp, destino)
    print(f"{rotulo}: {res['segundos']} s, pico {res['pico_mb']} MB", flush=True)


def resumo() -> None:
    feitos = {
        r: json.loads((SAIDA / f"{r}.json").read_text(encoding="utf-8"))
        for r in [LAGOA, *AMOSTRA]
        if (SAIDA / f"{r}.json").exists()
    }
    amostra = [r for r in AMOSTRA if r in feitos]
    for nome in REGUAS:
        print(f"\n## {nome}: {len(amostra)} municipios da amostra e Lagoa")
        print("rotulo | variante | n | veg_mapa | veg_regua | conc | omis | comis | f1")
        for r, res in feitos.items():
            for v, m in res["reguas"][nome]["variantes"].items():
                print(
                    f"{r} | {v} | {m['n_manchas']} | {m['vegetacao_mapa_ha']:.0f} | "
                    f"{m['vegetacao_regua_ha']:.0f} | {m['concordancia_pct']:.2f} | "
                    f"{m['omissao_pct']:.2f} | {m['comissao_pct']:.2f} | {m['f1']:.4f}"
                )
        if not amostra:
            continue
        var = {r: feitos[r]["reguas"][nome]["variantes"] for r in amostra}
        print("medianas (amostra):")
        for v in ("original", "todas", "lote"):
            meds = {
                k: float(np.median([var[r][v][k] for r in amostra]))
                for k in ("concordancia_pct", "omissao_pct", "comissao_pct", "f1")
            }
            ha = sum(var[r][v]["vegetacao_mapa_ha"] for r in amostra)
            print(f"  {v}: {meds} | vegetacao somada {ha:.0f} ha")
        for v, ref in (("todas", "original"), ("lote", "original"), ("lote", "todas")):
            for k in ("f1", "concordancia_pct", "omissao_pct", "comissao_pct"):
                d = [var[r][v][k] - var[r][ref][k] for r in amostra]
                print(
                    f"  {v} x {ref}, {k}: sobem {sum(x > 0 for x in d)}, "
                    f"descem {sum(x < 0 for x in d)}, iguais {sum(x == 0 for x in d)}; "
                    f"mediana da diferenca {np.median(d):+.5f}; min {min(d):+.5f}; "
                    f"max {max(d):+.5f}"
                )
            c = [comparar(var[r][v], var[r][ref]) for r in amostra]
            print(f"  {v} x {ref} pelo limiar de F1: { {x: c.count(x) for x in set(c)} }")
        print("diagnostico (ha, % sem vegetacao na regua):")
        for r, res in feitos.items():
            print(
                " ",
                r,
                {
                    g: (
                        round(d["ha"]),
                        d["pct_regua_sem_vegetacao"] and round(d["pct_regua_sem_vegetacao"], 1),
                    )
                    for g, d in res["reguas"][nome]["diagnostico"].items()
                },
            )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--municipio", choices=[LAGOA, *AMOSTRA])
    p.add_argument("--resumo", action="store_true")
    a = p.parse_args(argv)
    if a.municipio:
        municipio(a.municipio)
        return 0
    falhas = 0
    if not a.resumo:
        for r in [LAGOA, *AMOSTRA]:
            if not (SAIDA / f"{r}.json").exists():
                falhas += (
                    subprocess.run(
                        [sys.executable, __file__, "--municipio", r], cwd=RAIZ
                    ).returncode
                    != 0
                )
    resumo()
    return int(falhas > 0)


if __name__ == "__main__":
    sys.exit(main())
