"""Confere o lote de um estado: validador da Dataprev e comparacao com MapBiomas e WorldCover.

Depois de `python scripts/lote_ponte.py --estado`. Metodo em docs/exatidao_estado.md. So le
dados/estado_<uf> e saidas/estado_<uf>; grava em saidas/conferencia_<uf> e baixa recortes para
dados/conferencia_<uf>. Um processo por municipio; o que ja terminou e pulado.
As versoes sao de ENSAIO (aceita tudo): nunca sao um mapa revisado.

    python scripts/conferir_estado.py validador --validador <validator.py> [--processos 4]
    python scripts/conferir_estado.py exatidao [--processos 4]
    python scripts/conferir_estado.py resumo
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import exatidao_lote as el  # noqa: E402
import lote_ponte as lote  # noqa: E402

PARTES = ("validador", "exatidao")
TENTATIVAS = 3
FOLGA_HA = 0.05  # diferenca aceita entre este ensaio e o do lote


def pastas(uf: str) -> dict[str, Path]:
    e, c = f"estado_{uf.lower()}", f"conferencia_{uf.lower()}"
    return {
        "dados": RAIZ / "dados" / e,
        "lote": RAIZ / "saidas" / e,
        "recortes": RAIZ / "dados" / c,
        "saida": RAIZ / "saidas" / c,
    }


def estados(p: dict) -> dict[str, dict]:
    """Municipios que terminaram no lote, por codigo."""
    achados = {}
    for arquivo in sorted(p["lote"].glob("m*/estado.json")):
        e = lote.ler_json(arquivo) or {}
        if e.get("status") == "ok":
            achados[arquivo.parent.name[1:]] = e
    return achados


def arquivos(p: dict, codigo: str) -> dict[str, Path]:
    d, slug = p["dados"], f"m{codigo}"
    return {
        "config": d / "config" / f"{slug}.yaml",
        "limite": d / "dados" / slug / "limite.gpkg",
        "base": d / "dados" / "base_referencia" / f"{slug}.gpkg",
        "ponte": p["lote"] / slug / "ponte",
    }


# --- um municipio -----------------------------------------------------------------------


def validar(p: dict, codigo: str, validador: Path) -> dict:
    """Refaz o ensaio numa pasta propria e valida o mapa de partida e a versao gerada."""
    from inovacar import ponte_esquema as pe
    from inovacar import ponte_versoes as pv

    a = arquivos(p, codigo)
    estado = lote.ler_json(p["lote"] / f"m{codigo}" / "estado.json")
    r = {"partida": pv._rodar_validador(validador, a["base"], "parcial"), "gerada": None}
    if not estado.get("n_manchas_proposta"):
        return r
    logs = p["saida"] / "ensaios" / f"m{codigo}"
    ensaio = logs / "ensaio_NAO_REVISADO"
    medidas = lote.ensaio_aplicar(a["config"], a["ponte"], ensaio, logs)
    r["removido_ha"] = medidas["ensaio_removido_ha"]
    r["igual_ao_lote"] = abs(r["removido_ha"] - estado["ensaio_removido_ha"]) <= FOLGA_HA
    versoes = ensaio / pe.DIR_VERSOES
    r["gerada"] = pv._rodar_validador(validador, versoes / "v0001" / pe.ARQ_BASE_VERSAO, "parcial")
    shutil.rmtree(versoes, ignore_errors=True)  # criada agora, por esta funcao
    return r


def baixar(p: dict, codigo: str, limite: Path) -> dict[str, Path]:
    from inovacar import fontes

    funcoes = {
        "mapbiomas_2024": fontes.baixar_mapbiomas,
        "worldcover_2021": fontes.baixar_worldcover,
    }
    pasta = p["recortes"] / f"m{codigo}"
    pasta.mkdir(parents=True, exist_ok=True)
    destinos = {nome: pasta / f"{nome}.tif" for nome in funcoes}
    for nome, destino in destinos.items():
        for i in range(TENTATIVAS):
            if destino.exists():
                break
            tmp = destino.with_name("parcial_" + destino.name)
            try:
                funcoes[nome](fontes.bbox_do_limite(limite), tmp)
                os.replace(tmp, destino)
            except Exception:  # noqa: BLE001 - rede: tenta de novo e depois vira falha
                if i == TENTATIVAS - 1:
                    raise
                time.sleep(20 * (i + 1))
    return destinos


def sem_manchas(epsg: int):
    """Tabela vazia: municipio sem nenhuma mancha proposta (as variantes ficam iguais)."""
    import geopandas as gpd

    colunas = {"prodes_ano": [], "a_conferir": []}
    return gpd.GeoDataFrame(colunas, geometry=gpd.GeoSeries([], crs=epsg), crs=epsg)


def exatidao(p: dict, codigo: str) -> dict:
    import geopandas as gpd

    os.environ.setdefault("GDAL_CACHEMAX", "128")
    a = arquivos(p, codigo)
    reguas = baixar(p, codigo, a["limite"])
    meta = lote.ler_json(a["ponte"] / "proposta.json")
    epsg = int(meta["parametros"]["epsg"])
    limite = gpd.read_file(a["limite"]).to_crs(epsg)
    veg = gpd.read_file(a["base"], layer="VEGETACAO_ATUAL").to_crs(epsg)
    if meta["n_manchas"]:
        manchas = gpd.read_file(a["ponte"] / "proposta.gpkg", layer="propostas").to_crs(epsg)
    else:
        manchas = sem_manchas(epsg)
    return {
        "reguas": {
            nome: el.medir(limite, veg, manchas, reguas[nome], epsg, corte, nativas, sem_dado)
            for nome, (corte, nativas, sem_dado) in el.REGUAS.items()
        }
    }


def um(uf: str, parte: str, codigo: str, validador: Path | None) -> int:
    p, t0 = pastas(uf), time.time()
    try:
        r = validar(p, codigo, validador) if parte == "validador" else exatidao(p, codigo)
        r["ok"] = True
    except Exception as erro:  # noqa: BLE001 - falha e resultado
        r = {"ok": False, "erro": f"{type(erro).__name__}: {erro}"[:600]}
    r |= {"codigo": codigo, "segundos": round(time.time() - t0, 1), "pico_mb": el.pico_mb()}
    lote.gravar_json(p["saida"] / parte / f"m{codigo}.json", r)
    return 0 if r["ok"] else 1


# --- o estado ---------------------------------------------------------------------------


def lista(p: dict, parte: str) -> list[str]:
    """Validador: todos. Exatidao: os de Cerrado, como no metodo."""
    todos = estados(p)
    if parte == "validador":
        return list(todos)
    return [c for c, e in todos.items() if e.get("bioma") == "cerrado"]


def executar(a) -> int:
    p = pastas(a.uf)
    codigos = a.somente or lista(p, a.parte)
    feito = {
        c for c in codigos
        if (lote.ler_json(p["saida"] / a.parte / f"m{c}.json") or {}).get("ok")
    }  # fmt: skip
    faltam = [c for c in codigos if c not in feito]
    print(f"{a.parte}: {len(codigos)} municípios, {len(faltam)} por fazer", flush=True)
    comando = [sys.executable, str(Path(__file__).resolve()), a.parte, "--uf", a.uf]
    if a.validador:
        comando += ["--validador", str(a.validador)]
    ambiente = {**os.environ, "PYTHONUTF8": "1"}
    inicio, falhas = time.time(), 0

    def filho(codigo: str) -> int:
        return subprocess.run(
            [*comando, "--um", codigo], cwd=RAIZ, env=ambiente, check=False
        ).returncode

    with ThreadPoolExecutor(a.processos) as grupo:
        for i, cod in enumerate(grupo.map(filho, faltam), 1):
            falhas += cod != 0
            if i % 10 == 0 or i == len(faltam):
                minutos = (time.time() - inicio) / 60
                print(f"{i}/{len(faltam)}, {falhas} falhas, {minutos:.0f} min", flush=True)
    resumo(a.uf)
    return int(falhas > 0)


def contar_exatidao(resultados: list[dict], regua: str) -> dict:
    """Quantos sobem e descem e as medianas, para `todas` e `lote` contra `original`."""
    from statistics import median

    saida = {"municipios": len(resultados)}
    for v in ("todas", "lote"):
        pares = [
            (r["reguas"][regua]["variantes"][v], r["reguas"][regua]["variantes"]["original"])
            for r in resultados
        ]
        pares = [(x, y) for x, y in pares if x["f1"] is not None and y["f1"] is not None]
        d = {
            k: [x[k] - y[k] for x, y in pares if x[k] is not None and y[k] is not None]
            for k in ("f1", "concordancia_pct", "omissao_pct", "comissao_pct")
        }
        saida[v] = {
            "f1": dict(Counter(el.comparar(x, y) for x, y in pares)),
            "concordancia": {
                "sobe": sum(x > 0 for x in d["concordancia_pct"]),
                "desce": sum(x < 0 for x in d["concordancia_pct"]),
                "igual": sum(x == 0 for x in d["concordancia_pct"]),
            },
            "mediana_da_mudanca": {k: round(median(x), 5) if x else None for k, x in d.items()},
            "retirado_ha": round(
                sum(y["vegetacao_mapa_ha"] - x["vegetacao_mapa_ha"] for x, y in pares)
            ),
        }
    return saida


def dentro_das_manchas(resultados: list[dict], regua: str) -> dict:
    """So na area retirada por `todas`: em quanto dela a regua tambem nao ve vegetacao.

    O F1 sobe quando essa parte passa de 1 - F1/2 (F1 antes de retirar). E conta parcialmente
    circular: MapBiomas e PRODES olham as mesmas imagens Landsat. Pixels de 10 m, 100 por ha.
    """
    from statistics import median

    linhas = []
    for r in resultados:
        v = r["reguas"][regua]["variantes"]
        antes, depois = v["original"].get("pixels"), v["todas"].get("pixels")
        if not antes or v["original"]["f1"] is None:
            continue
        sem, com = antes[2] - depois[2], antes[3] - depois[3]
        if sem + com:
            linhas.append((sem, sem + com, 100 * (1 - v["original"]["f1"] / 2), antes))
    if not linhas:
        return {"municipios": 0}
    sem, total = sum(x[0] for x in linhas), sum(x[1] for x in linhas)
    mapa_sem = sum(x[3][2] for x in linhas)
    mapa = mapa_sem + sum(x[3][3] for x in linhas)
    return {
        "municipios": len(linhas),
        "retirado_ha": round(total / 100),
        "pct_sem_vegetacao_na_regua": round(100 * sem / total, 1),
        "pct_sem_vegetacao_no_resto_do_mapa": round(100 * (mapa_sem - sem) / (mapa - total), 1),
        "mediana_por_municipio_pct": round(median(100 * x[0] / x[1] for x in linhas), 1),
        "mediana_do_minimo_para_o_f1_subir_pct": round(median(x[2] for x in linhas), 1),
        "municipios_acima_do_minimo": sum(100 * x[0] / x[1] > x[2] for x in linhas),
    }


def resumo(uf: str) -> dict:
    """Totais sem nome nem codigo de municipio; tambem em saidas/conferencia_<uf>/resumo.json."""
    p = pastas(uf)
    lidos = {
        parte: [lote.ler_json(f) for f in sorted((p["saida"] / parte).glob("m*.json"))]
        for parte in PARTES
    }
    bons = [r for r in lidos["validador"] if r["ok"]]
    saida = {
        "validador": {
            "municipios": len(bons),
            "falhas": len(lidos["validador"]) - len(bons),
            "partida": dict(Counter(r["partida"]["resultado"] for r in bons)),
            "gerada": dict(Counter((r["gerada"] or {"resultado": "sem_mancha"})["resultado"]
                                   for r in bons)),
            "removido_diferente_do_lote": sum(not r.get("igual_ao_lote", True) for r in bons),
        }
    }  # fmt: skip
    bons = [r for r in lidos["exatidao"] if r["ok"]]
    todos = estados(p)
    grupos = {"todos": bons}
    for r in bons:
        grupos.setdefault(f"mapa_{todos[r['codigo']].get('ano_imagem')}", []).append(r)
    saida["exatidao"] = {"falhas": len(lidos["exatidao"]) - len(bons)} | {
        g: {
            regua: contar_exatidao(rs, regua) | {"dentro": dentro_das_manchas(rs, regua)}
            for regua in el.REGUAS
        }
        for g, rs in grupos.items()
    }
    lote.gravar_json(p["saida"] / "resumo.json", saida)
    print(json.dumps(saida, indent=2, ensure_ascii=False))
    return saida


def main(argv: list[str] | None = None) -> int:
    q = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    q.add_argument("parte", choices=[*PARTES, "resumo"])
    q.add_argument("--uf", default="MA")
    q.add_argument("--validador", type=Path, help="validator.py do validador da Dataprev")
    q.add_argument("--processos", type=int, default=2)
    q.add_argument("--somente", nargs="+", metavar="CODIGO")
    q.add_argument("--um", help=argparse.SUPPRESS)
    a = q.parse_args(argv)
    if a.parte == "resumo":
        resumo(a.uf)
        return 0
    if a.parte == "validador" and not (a.validador and a.validador.is_file()):
        q.error("informe --validador com o caminho do validator.py")
    if a.um:
        return um(a.uf, a.parte, a.um, a.validador)
    return executar(a)


if __name__ == "__main__":
    sys.exit(main())
