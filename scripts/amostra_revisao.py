"""Mede a revisão humana numa amostra sorteada de manchas: tempo por mancha e recusas.

Uso, da raiz do projeto, depois de `inovacar ponte propor`:
    python scripts/amostra_revisao.py sortear --config config/<area>.yaml --de <pasta da proposta>
    (decidir na página, uma mancha de cada vez, e exportar o CSV)
    python scripts/amostra_revisao.py medir --csv decisoes.csv --pasta <pasta da amostra>

O sorteio é estratificado: metade com aviso de perda antiga, metade sem, com semente fixa. A
página já grava a hora de cada decisão; o tempo de uma mancha é o intervalo desde a decisão
anterior, e por isso a primeira não tem tempo. Intervalos acima do limite contam como pausa.
A amostra fica numa pasta própria e não altera a proposta de origem.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import yaml

from inovacar import ponte_esquema as pe
from inovacar import ponte_imagens as pi
from inovacar import ponte_revisao as pr
from inovacar.configuracao import carregar

SEMENTE = 20261224
PAUSA_S = 180
ARQ_AMOSTRA = "amostra_revisao.json"
ANTIGA, RECENTE = "com aviso de perda antiga", "sem aviso de perda antiga"


def estratos(proposta) -> pd.Series:
    antiga = proposta["a_conferir"].fillna("").astype(str).str.contains("pode_ter_voltado")
    return antiga.map({True: ANTIGA, False: RECENTE})


def sortear(proposta, n: int = 60, semente: int = SEMENTE) -> tuple[list[str], dict[str, int]]:
    """(ids sorteados, total de manchas por estrato); metade de cada estrato, se couber."""
    if n < 2:
        raise ValueError("A amostra precisa de 2 manchas ou mais.")
    grupo = estratos(proposta)
    totais = {e: int((grupo == e).sum()) for e in (ANTIGA, RECENTE)}
    antigas = min(n // 2, totais[ANTIGA])
    recentes = min(n - antigas, totais[RECENTE])
    antigas = min(n - recentes, totais[ANTIGA])
    ids: list[str] = []
    for estrato, quantas in ((ANTIGA, antigas), (RECENTE, recentes)):
        # ordem fixa antes do sorteio: o resultado não depende da ordem das linhas do arquivo
        candidatas = proposta.loc[grupo == estrato, "id_mancha"].sort_values()
        ids += list(candidatas.sample(quantas, random_state=semente))
    return ids, totais


def medir(decisoes: pd.DataFrame, amostra: dict, pausa_s: float = PAUSA_S) -> dict:
    """Tempo e recusas das manchas da amostra decididas uma a uma."""
    estrato = amostra["estrato"]
    d = decisoes[decisoes["id_mancha"].isin(estrato) & (decisoes["situacao"] != pe.PENDENTE)].copy()
    lote = int((d["modo_decisao"] == "lote").sum())
    d = d[d["modo_decisao"] != "lote"]
    if d.empty:
        raise ValueError("Nenhuma mancha da amostra foi decidida uma a uma neste CSV.")
    d["quando"] = pd.to_datetime(d["decidido_em"], utc=True, format="ISO8601")
    d = d.sort_values("quando")
    intervalo = d["quando"].diff().dt.total_seconds().dropna()
    tempos = intervalo[intervalo <= pausa_s]
    d["estrato"] = d["id_mancha"].map(estrato)
    d["recusada"] = d["situacao"] == pe.RECUSADA
    por = {}
    for e, g in d.groupby("estrato"):
        por[e] = {
            "manchas_na_proposta": amostra["totais"][e],
            "decididas": len(g),
            "recusadas": int(g["recusada"].sum()),
        }
    completo = set(por) == {e for e, t in amostra["totais"].items() if t}
    peso = sum(v["manchas_na_proposta"] for v in por.values())
    return {
        "sorteadas": len(estrato),
        "decididas_uma_a_uma": len(d),
        "decididas_em_lote_fora_da_conta": lote,
        "tempos_validos": len(tempos),
        "pausas_descartadas": int((intervalo > pausa_s).sum()),
        "limite_da_pausa_s": pausa_s,
        "mediana_s": round(float(tempos.median()), 1) if len(tempos) else None,
        "media_s": round(float(tempos.mean()), 1) if len(tempos) else None,
        "por_estrato": por,
        "motivos": d.loc[d["recusada"], "motivo"].fillna("").value_counts().to_dict(),
        # cada estrato pesa pelo número de manchas que tem na proposta inteira
        "recusa_estimada_pct": round(
            100
            * sum(v["recusadas"] / v["decididas"] * v["manchas_na_proposta"] for v in por.values())
            / peso,
            1,
        )
        if completo
        else None,
    }


def _sortear(a) -> None:
    cfg = carregar(a.config)
    origem = Path(a.de) if a.de else cfg.raiz / "saidas" / cfg.slug / "ponte"
    pasta = Path(a.pasta) if a.pasta else origem.with_name("ponte_amostra_revisao")
    if (pasta / ARQ_AMOSTRA).exists() and not a.continuar:
        raise ValueError(f"Já há uma amostra em {pasta}. Use --continuar ou outra --pasta.")
    if a.continuar:
        ids = list(json.loads((pasta / ARQ_AMOSTRA).read_text(encoding="utf-8"))["estrato"])
        so_elas = pe.ler_proposta(pasta)
    else:
        proposta = pe.ler_proposta(origem)
        ids, totais = sortear(proposta, a.n, a.semente)
        so_elas = proposta[proposta["id_mancha"].isin(ids)].reset_index(drop=True).copy()
        for coluna in pe.COLUNAS_DECISAO:
            so_elas[coluna] = None
        so_elas["situacao"] = pe.PENDENTE
        pasta.mkdir(parents=True, exist_ok=True)
        pe.gravar_proposta(so_elas, pasta)
        quais = dict(zip(so_elas["id_mancha"], estratos(so_elas), strict=True))
        texto = json.dumps(
            {"semente": a.semente, "totais": totais, "estrato": quais}, ensure_ascii=False, indent=1
        )
        pe.gravar_texto_atomico(pasta / ARQ_AMOSTRA, texto)
    r = pi.gerar_recortes(cfg, pasta, n=len(ids))
    pagina = pr.gerar_pagina(
        cfg, pasta, limite=len(ids), imagens=pasta / "sem_mosaico",
        titulo=f"Amostra sorteada para medir a revisão: {cfg.nome}",
    )  # fmt: skip
    print(
        f"{len(ids)} manchas sorteadas; {r['recortes_prontos']} de {r['recortes_pedidos']} imagens"
    )
    print(f"Página: {pagina}")


def _medir(a) -> None:
    pasta = Path(a.pasta)
    amostra = json.loads((pasta / ARQ_AMOSTRA).read_text(encoding="utf-8"))
    linhas = pr._validar(pr._ler_csv(Path(a.csv)), set(amostra["estrato"]))
    r = medir(pd.DataFrame(linhas), amostra, a.pausa)
    texto = json.dumps(r, ensure_ascii=False, indent=1)
    pe.gravar_texto_atomico(pasta / "medida_revisao.json", texto)
    print(texto)


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    p = argparse.ArgumentParser(description="Mede a revisão humana numa amostra sorteada.")
    sub = p.add_subparsers(dest="comando", required=True)
    s = sub.add_parser("sortear", help="sorteia, baixa as imagens e gera a página")
    s.add_argument("--config", required=True, type=Path)
    s.add_argument("--de", type=Path, help="pasta da proposta; padrão saidas/<area>/ponte")
    s.add_argument("--pasta", type=Path, help="pasta nova da amostra")
    s.add_argument("--n", type=int, default=60)
    s.add_argument("--semente", type=int, default=SEMENTE)
    s.add_argument("--continuar", action="store_true", help="mesma amostra; refaz imagens e página")
    s.set_defaults(func=_sortear)
    m = sub.add_parser("medir", help="lê o CSV exportado e calcula tempo e recusas")
    m.add_argument("--csv", required=True, type=Path)
    m.add_argument("--pasta", required=True, type=Path)
    m.add_argument("--pausa", type=float, default=PAUSA_S, help="intervalo que conta como pausa, s")
    m.set_defaults(func=_medir)
    a = p.parse_args(argv)
    try:
        a.func(a)
    except KeyboardInterrupt:
        print("Interrompido. Rode de novo com --continuar.", file=sys.stderr)
        return 1
    except (ValueError, OSError, KeyError, yaml.YAMLError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
