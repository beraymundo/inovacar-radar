"""A ponte numa regiao contigua: um municipio e os vizinhos (docs/regiao_contigua.md).

Uso, da raiz do projeto, depois de scripts/vizinhos_ibge.py (um passo por vez; retoma):
    python scripts/regiao_contigua.py            municipios, regiao unida e comparacao
    python scripts/regiao_contigua.py --comparar so refaz a comparacao

Reaproveita scripts/lote_ponte.py. Downloads em dados/regiao_ma/, saidas em saidas/regiao_ma/.
As decisoes do `aplicar` sao de ENSAIO (aceita tudo): nunca sao um mapa revisado.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from itertools import combinations
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd  # noqa: E402
import lote_ponte as lote  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import shapely  # noqa: E402

from inovacar import ponte_esquema as pe  # noqa: E402
from inovacar import ponte_proposta as pp  # noqa: E402
from inovacar.execucao import pico_memoria_mb  # noqa: E402

lote.TRABALHO = RAIZ / "dados" / "regiao_ma"
lote.SAIDA = RAIZ / "saidas" / "regiao_ma"
TRAB, SAIDA = lote.TRABALHO, lote.SAIDA
CENTRO = "2105922"
REPOSITORIO = RAIZ / "dados" / "validador_oficial" / "geo-dataset-readiness"
VALIDADOR = REPOSITORIO / "geo-dataset-readiness" / "validator.py"
EPSG = 31983
HA = 10_000.0
ATE = 2025


def codigos() -> list[str]:
    """R1 e o centro; os vizinhos seguem em ordem de codigo."""
    dados = lote.ler_json(SAIDA / "vizinhos.json")
    return [CENTRO, *sorted(dados["vizinhos"])]


def rotulos() -> dict[str, str]:
    return {f"R{i + 1}": c for i, c in enumerate(codigos())}


def infos() -> dict:
    return lote.ler_json(RAIZ / "saidas" / "amostra_ma" / "sorteio.json")["municipios"]


def config_de(slug: str) -> Path:
    return TRAB / "config" / f"{slug}.yaml"


def base_de(slug: str) -> Path:
    return TRAB / "dados" / "base_referencia" / f"{slug}.gpkg"


# --- validar e desfazer -----------------------------------------------------------------


def validar_e_desfazer(config: Path, pasta: Path) -> dict:
    """Validador oficial (processo externo) na versao criada; depois desfaz."""
    ensaio = pasta / "ensaio_NAO_REVISADO"
    base = [lote._inovacar(), "ponte"]
    saida: dict = {}
    antes = (lote.ler_json(ensaio / pe.ARQ_HISTORICO) or {}).get("versao_atual")
    if antes == "v0000":  # uma rodada anterior ja desfez: volta a v0001 para validar
        lote.rodar([*base, "desfazer", "--config", str(config), "--pasta", str(ensaio),
                    "--para", "v0001"], pasta / "refazer.log")  # fmt: skip
    cod, texto, parede = lote.rodar(
        [*base, "aplicar", "--config", str(config), "--pasta", str(ensaio),
         "--validador", str(VALIDADOR)], pasta / "validar.log",
    )  # fmt: skip
    manifesto = lote.ler_json(ensaio / pe.DIR_VERSOES / "v0001" / pe.ARQ_MANIFESTO) or {}
    saida["validar_codigo"] = cod
    saida["validar_s"] = parede
    saida["validador"] = manifesto.get("validador", {}).get("resultado")
    saida["validador_motivo"] = manifesto.get("validador", {}).get("motivo")

    arquivo = ensaio / pe.DIR_VERSOES / "v0001" / pe.ARQ_BASE_VERSAO
    r = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", str(VALIDADOR), str(arquivo)],
        capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=600, check=False,
    )  # fmt: skip
    (pasta / "validador_conjunto.log").write_text(r.stdout + r.stderr, encoding="utf-8")

    cod, texto, parede = lote.rodar(
        [*base, "desfazer", "--config", str(config), "--pasta", str(ensaio)],
        pasta / "desfazer.log",
    )  # fmt: skip
    historico = lote.ler_json(ensaio / pe.ARQ_HISTORICO) or {}
    saida["desfazer_codigo"] = cod
    saida["desfazer_s"] = parede
    saida["versao_apos_desfazer"] = historico.get("versao_atual")
    if cod:
        saida["desfazer_causa"] = lote.causa(texto)
    return saida


def pos(rotulo: str, config: Path, estado: dict) -> None:
    pasta = SAIDA / rotulo
    if (pasta / "pos.json").exists() or estado.get("ensaio_removido_ha") is None:
        return
    lote.gravar_json(pasta / "pos.json", validar_e_desfazer(config, pasta))


def municipios() -> None:
    todos = infos()
    for rotulo, codigo in rotulos().items():
        pasta = SAIDA / rotulo
        estado = lote.ler_json(pasta / "estado.json")
        if not estado:
            print(f"{rotulo}: processando...", flush=True)
            t0 = time.perf_counter()
            try:
                estado = lote.municipio(todos[codigo], rotulo)
            except lote.Bloqueio:
                raise
            except Exception as erro:  # noqa: BLE001 - falha e resultado
                estado = {"rotulo": rotulo, "codigo": codigo, "nome": todos[codigo]["nome"],
                          "status": "falha", "etapa_falha": "script",
                          "causa": f"{type(erro).__name__}: {erro}"[:600]}  # fmt: skip
            estado["total_parede_s"] = round(time.perf_counter() - t0, 1)
            lote.gravar_json(pasta / "estado.json", estado)
        pos(rotulo, config_de(f"m{codigo}"), estado)
        print(f"{rotulo}: {estado['status']} {estado.get('causa', '')}", flush=True)


# --- regiao unida -----------------------------------------------------------------------


def montar_regiao(nome: str, slug: str, membros: list[str]) -> Path:
    """Limite = uniao dos limites; mapa = camadas municipais empilhadas, sem ajuste."""
    config = config_de(slug)
    config.write_text(
        lote.texto_yaml("Regiao", "0", EPSG, "cerrado").replace("m0", slug),
        encoding="utf-8",
    )
    limite = TRAB / "dados" / slug / "limite.gpkg"
    slugs = [f"m{rotulos()[r]}" for r in membros]
    if not limite.exists():
        limite.parent.mkdir(parents=True, exist_ok=True)
        partes = [gpd.read_file(TRAB / "dados" / s / "limite.gpkg") for s in slugs]
        geo = shapely.union_all(np.concatenate([p.geometry.values for p in partes]))
        gpd.GeoDataFrame(geometry=[geo], crs=partes[0].crs).to_file(
            limite, layer="limite", driver="GPKG"
        )
    base = base_de(slug)
    if not base.exists():
        camadas = {
            nome: pd.concat(
                [gpd.read_file(base_de(s), layer=nome) for s in slugs], ignore_index=True
            )
            for nome in pe.CAMADAS_PONTE
        }

        def escrever(tmp: Path) -> None:
            for nome, gdf in camadas.items():
                gdf.to_file(tmp, layer=nome, driver="GPKG", geometry_type="Polygon")

        pe.gravar_atomico(base, escrever)
    return config


def regiao(nome: str, slug: str, membros: list[str]) -> None:
    pasta = SAIDA / nome
    estado = lote.ler_json(pasta / "estado.json")
    config = montar_regiao(nome, slug, membros)
    if not estado:
        print(f"{nome}: processando...", flush=True)
        estado = {"rotulo": nome, "membros": membros, "status": "ok", "causa": ""}
        t0 = time.perf_counter()
        try:
            comando = [sys.executable, str(Path(lote.__file__).resolve()), "--etapa-preparar",
                       str(config)]  # fmt: skip
            cod, texto, parede = lote.rodar(comando, pasta / "preparar.log")
            if cod:
                raise ValueError(lote.causa(texto))
            pico = [s for s in texto.splitlines() if s.startswith("PICO_MB=")]
            estado["preparar_s"] = parede
            estado["preparar_pico_mb"] = float(pico[-1].split("=")[1]) if pico else None
            estado.update(lote.propor(config, pasta / "ponte", pasta / "propor.log"))
            estado.update(lote.ensaio_aplicar(
                config, pasta / "ponte", pasta / "ensaio_NAO_REVISADO", pasta
            ))  # fmt: skip
        except (ValueError, OSError, KeyError, TypeError, shapely.errors.GEOSException) as erro:
            estado.update(status="falha", causa=str(erro)[:600])
        estado["total_parede_s"] = round(time.perf_counter() - t0, 1)
        lote.gravar_json(pasta / "estado.json", estado)
    pos(nome, config, estado)
    print(f"{nome}: {estado['status']} {estado.get('causa', '')}", flush=True)


# --- comparacao -------------------------------------------------------------------------


def _m(caminho: Path, camada: str | None = None) -> np.ndarray:
    gdf = gpd.read_file(caminho, layer=camada) if camada else gpd.read_file(caminho)
    return pp._metrico(gdf, EPSG, caminho.name)


def _uniao(geoms):
    return pe.so_poligonos(shapely.union_all(np.array(list(geoms), dtype=object)))


def quadros(geoms) -> dict:
    """Uniao das geometrias em quadrados de uma grade fixa: as contas entre mapas ficam locais."""
    tudo = shapely.box(-1e8, -1e8, 1e8, 1e8)
    saida = {}
    for q in pp.Ladrilhos(geoms, tudo).quadros:
        ponto = q.representative_point()
        saida[(int(ponto.x // pe.LADRILHO_M), int(ponto.y // pe.LADRILHO_M))] = q
    return saida


def area_comum_ha(a: dict, b: dict) -> float:
    return sum(a[k].intersection(b[k]).area for k in a.keys() & b.keys()) / HA


def area_so_em_ha(a: dict, b: dict) -> float:
    vazio = shapely.Polygon()
    return sum(a[k].difference(b.get(k, vazio)).area for k in a) / HA


def passo(texto: str) -> None:
    print(f"  {time.strftime('%H:%M:%S')} {texto}", file=sys.stderr, flush=True)


def comparar(nome: str, slug: str, nomes: list[str]) -> dict:
    slugs = {r: f"m{rotulos()[r]}" for r in nomes}
    limites = {r: _uniao(_m(TRAB / "dados" / s / "limite.gpkg")) for r, s in slugs.items()}
    lim_reg = _uniao(_m(TRAB / "dados" / slug / "limite.gpkg"))
    out: dict = {"municipios": nomes}

    out["limites"] = {
        "soma_ha": sum(g.area for g in limites.values()) / HA,
        "uniao_ha": lim_reg.area / HA,
        "sobreposicao_ha": sum(
            limites[a].intersection(limites[b]).area for a, b in combinations(nomes, 2)
        ) / HA,
    }  # fmt: skip

    passo("mapas")
    veg = {r: quadros(_m(base_de(s), pe.CAMADA_VEGETACAO)) for r, s in slugs.items()}
    antr = {r: quadros(_m(base_de(s), pe.CAMADA_ANTROPIZADA)) for r, s in slugs.items()}
    passo("ladrilhos de medida")
    lad = {
        r: pp.Ladrilhos(_m(base_de(s), pe.CAMADA_VEGETACAO), limites[r]) for r, s in slugs.items()
    }
    lad_reg = pp.Ladrilhos(_m(base_de(slug), pe.CAMADA_VEGETACAO), lim_reg)
    passo("sobreposicao entre mapas")
    out["mapas"] = {
        "vegetacao_soma_ha": sum(x.area_ha() for x in lad.values()),
        "vegetacao_regiao_ha": lad_reg.area_ha(),
        "vegetacao_em_dois_mapas_ha": sum(
            area_comum_ha(veg[a], veg[b]) for a, b in combinations(nomes, 2)
        ),
        "vegetacao_num_e_antropizada_no_outro_ha": sum(
            area_comum_ha(veg[a], antr[b]) + area_comum_ha(veg[b], antr[a])
            for a, b in combinations(nomes, 2)
        ),
    }  # fmt: skip
    passo("propostas")

    prop = {r: pe.ler_proposta(SAIDA / r / "ponte") for r in nomes}
    reg = pe.ler_proposta(SAIDA / nome / "ponte")
    # a proposta e gravada em graus (EPSG:4674): as contas de area sao no CRS metrico
    prop = {r: p.to_crs(EPSG) for r, p in prop.items()}
    reg = reg.to_crs(EPSG)

    def consolidado(p):
        return p[(p["fonte_principal"] == pe.FONTE_PRODES) & (p["ano"] <= ATE)]

    out["prodes_ate_2025"] = {
        "soma_ha": float(sum(consolidado(p)["area_ha"].sum() for p in prop.values())),
        "regiao_ha": float(consolidado(reg)["area_ha"].sum()),
        "soma_n": int(sum(len(consolidado(p)) for p in prop.values())),
        "regiao_n": int(len(consolidado(reg))),
    }
    out["por_fonte"] = {
        f: {
            "soma_ha": float(
                sum(p[p["fonte_principal"] == f]["area_ha"].sum() for p in prop.values())
            ),  # fmt: skip
            "regiao_ha": float(reg[reg["fonte_principal"] == f]["area_ha"].sum()),
            "soma_n": int(sum((p["fonte_principal"] == f).sum() for p in prop.values())),
            "regiao_n": int((reg["fonte_principal"] == f).sum()),
        }
        for f in (pe.FONTE_PRODES, pe.FONTE_DETER)
    }

    # geometria: area contada duas vezes e area perdida (parte dentro da vegetacao)
    def dentro(geom, ladrilho) -> float:
        return sum(ladrilho.dentro_ha(p) for p in shapely.get_parts(geom) if not p.is_empty)

    mun_u = {r: _uniao(prop[r].geometry.values) for r in nomes}
    reg_u = _uniao(reg.geometry.values)
    todos_u = _uniao(mun_u.values())
    dobro = _uniao(mun_u[a].intersection(mun_u[b]) for a, b in combinations(nomes, 2))
    out["geometria"] = {
        "em_dois_municipios_ha": dentro(dobro, lad_reg),
        "so_na_regiao_ha": dentro(pe.so_poligonos(reg_u.difference(todos_u)), lad_reg),
        "so_nos_municipios_ha": dentro(pe.so_poligonos(todos_u.difference(reg_u)), lad_reg),
    }

    # PRODES ate 2025, alerta a alerta: o id e o mesmo na regiao e no municipio
    area = {r: dict(zip(consolidado(p)["id_mancha"], consolidado(p)["area_ha"], strict=True))
            for r, p in prop.items()}  # fmt: skip
    creg = consolidado(reg)
    area_reg = dict(zip(creg["id_mancha"], creg["area_ha"], strict=True))
    alertas, _ = pp._alertas(
        pe.FONTE_PRODES, TRAB / "dados" / slug / "prodes_ponte.gpkg", 2014, EPSG, lim_reg
    )
    alertas = [a for a in alertas if a["ano"] <= ATE]
    # a sobra de cada alerta depois da precedencia, como no propor
    tabela = pd.DataFrame({
        "fonte_principal": [a["fonte_principal"] for a in alertas],
        "ano": [a["ano"] for a in alertas],
        "deter_data_inicio": [a["data"].isoformat() if a["data"] else None for a in alertas],
        "area_alerta_ha": [a["area_alerta_ha"] for a in alertas],
        "id_mancha": [a["id_mancha"] for a in alertas],
    })  # fmt: skip
    por_id = {a["id_mancha"]: a for a in alertas}
    ordem = [por_id[i] for i in pe.ordem_precedencia(tabela)["id_mancha"]]
    sobras = pe.separar_disjuntas(np.array([a["geom"] for a in ordem], dtype=object))

    passo("alerta a alerta")
    linhas = []
    for a, sobra in zip(ordem, sobras, strict=True):
        ident = a["id_mancha"]
        if sobra.is_empty:
            continue
        pedacos = {}
        for r in nomes:
            if sobra.intersects(limites[r]):
                corte = pe.so_poligonos(sobra.intersection(limites[r]))
                v = lad[r].dentro_ha(corte) if not corte.is_empty else 0.0
                if v > 1e-4:
                    pedacos[r] = v
        soma = sum(area[r].get(ident, 0.0) for r in nomes)
        na_reg = area_reg.get(ident, 0.0)
        cruza = len(pedacos) > 1
        if not cruza and abs(soma - na_reg) < 0.005:
            continue
        linhas.append({
            "id": ident, "cruza": cruza, "soma": soma, "regiao": na_reg,
            "pedaco_abaixo_de_1ha": sum(
                v for r, v in pedacos.items() if ident not in area[r] and v < 1
            ) if na_reg else 0.0,
            "sem_mancha_com_1ha_ou_mais": sum(
                v for r, v in pedacos.items() if ident not in area[r] and v >= 1
            ),
        })  # fmt: skip
    t = pd.DataFrame(linhas)
    cruzam = t[t["cruza"]]
    difere = t[(t["soma"] - t["regiao"]).abs() >= 0.005]
    so_perda = difere[difere["soma"] < difere["regiao"]]
    out["alertas_prodes_que_cruzam"] = {
        "n": int(len(cruzam)),
        "soma_ha": float(cruzam["soma"].sum()),
        "regiao_ha": float(cruzam["regiao"].sum()),
        "n_com_diferenca": int(((cruzam["soma"] - cruzam["regiao"]).abs() >= 0.005).sum()),
        "pedaco_abaixo_de_1ha_ha": float(t["pedaco_abaixo_de_1ha"].sum()),
        "n_com_pedaco_abaixo_de_1ha": int((t["pedaco_abaixo_de_1ha"] > 0).sum()),
        "sem_mancha_com_1ha_ou_mais_ha": float(t["sem_mancha_com_1ha_ou_mais"].sum()),
    }
    out["diferenca_por_alerta"] = {
        "n": int(len(difere)),
        "n_que_cruzam": int(difere["cruza"].sum()),
        "a_menos_na_soma_ha": float((so_perda["soma"] - so_perda["regiao"]).sum()),
        "a_mais_na_soma_ha": float((difere["soma"] - difere["regiao"]).clip(lower=0).sum()),
        "liquida_ha": float((difere["soma"] - difere["regiao"]).sum()),
        "fora_dos_que_cruzam_liquida_ha": float(
            (difere[~difere["cruza"]]["soma"] - difere[~difere["cruza"]]["regiao"]).sum()
        ),
    }

    # mapas depois do ensaio
    def depois(r):
        return (SAIDA / r / "ensaio_NAO_REVISADO" / pe.DIR_VERSOES / "v0001"
                / pe.ARQ_BASE_VERSAO)  # fmt: skip

    if all(depois(r).exists() for r in (*nomes, nome)):
        passo("mapas depois do ensaio")
        u = quadros(np.concatenate([_m(depois(r), pe.CAMADA_VEGETACAO) for r in nomes]))
        g = quadros(_m(depois(nome), pe.CAMADA_VEGETACAO))
        removido = {r: lote.ler_json(SAIDA / r / "estado.json")["ensaio_removido_ha"]
                    for r in (*nomes, nome)}  # fmt: skip
        out["mapa_depois"] = {
            "removido_soma_ha": sum(removido[r] for r in nomes),
            "removido_regiao_ha": removido[nome],
            "vegetacao_so_nos_municipios_ha": area_so_em_ha(u, g),
            "vegetacao_so_na_regiao_ha": area_so_em_ha(g, u),
        }
    out["pico_comparacao_mb"] = pico_memoria_mb()
    lote.gravar_json(SAIDA / nome / "comparacao.json", out)
    return out


def regioes() -> list[tuple[str, str, list[str]]]:
    """A registrada (todos) e, se algum municipio falhou em propor, a sem os que falharam."""
    todos = list(rotulos())
    saida = [("REGIAO", "regiao", todos)]
    ok = [r for r in todos if (SAIDA / r / "ponte" / pe.ARQ_PROPOSTA).exists()]
    if len(ok) < len(todos):  # desvio do metodo, declarado no documento
        saida.append(("REGIAO_PARCIAL", "regiao_parcial", ok))
    return saida


def confirmar(nomes: list[str]) -> None:
    """Repete o propor com o codigo atual numa pasta a parte e compara ids e hectares."""
    for r in nomes:
        nova = SAIDA / "confirmacao" / r / "ponte"
        lote.propor(config_de(f"m{rotulos()[r]}"), nova, SAIDA / "confirmacao" / r / "propor.log")
        a, b = (pe.ler_proposta(p).set_index("id_mancha")["area_ha"].sort_index()
                for p in (SAIDA / r / "ponte", nova))  # fmt: skip
        ids = a.index.equals(b.index)
        out = {"n_antes": len(a), "n_depois": len(b), "mesmos_ids": ids,
               "maior_diferenca_ha": float((a - b).abs().max()) if ids else None,
               "total_antes_ha": float(a.sum()), "total_depois_ha": float(b.sum())}  # fmt: skip
        lote.gravar_json(SAIDA / "confirmacao" / r / "confirmacao.json", out)
        print(r, out, flush=True)


def resumo() -> None:
    """CSV local com os nomes (fica so em saidas/)."""
    linhas = []
    for r in (*rotulos(), "REGIAO"):
        e = lote.ler_json(SAIDA / r / "estado.json") or {"rotulo": r}
        linhas.append({**e, **(lote.ler_json(SAIDA / r / "pos.json") or {})})
    colunas = list(dict.fromkeys(k for e in linhas for k in e))
    with open(SAIDA / "resumo.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, colunas)
        w.writeheader()
        w.writerows(linhas)


def main() -> int:
    for fluxo in (sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Ponte numa região contígua.")
    p.add_argument("--comparar", action="store_true")
    p.add_argument("--confirmar", nargs="+")
    a = p.parse_args()
    with lote.trava():
        if a.confirmar:
            confirmar(a.confirmar)
            return 0
        if not a.comparar:
            municipios()
            resumo()
            for nome, slug, membros in regioes():
                regiao(nome, slug, membros)
                resumo()
        for nome, slug, membros in regioes():
            if (SAIDA / nome / "ponte" / pe.ARQ_PROPOSTA).exists():
                print(nome, json.dumps(comparar(nome, slug, membros), ensure_ascii=False,
                                       indent=1), flush=True)  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
