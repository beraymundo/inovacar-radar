"""Tamanho da fila de revisao de um estado: quantas manchas, quanta area, quantas uma a uma.

Depois de `python scripts/lote_ponte.py --estado`. So le as propostas do lote e imprime somas,
sem codigo nem nome de municipio. As horas sao HIPOTESE (minutos por mancha), nao medida.

    python scripts/tamanho_fila.py --uf MA [--json saida.json]
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

import numpy as np
import pyogrio

RAIZ = Path(__file__).resolve().parents[1]
ANTIGA = "pode_ter_voltado"  # marca de perda antiga: fica fora do aceite em lote
PARTES = (0.5, 0.8, 0.9)
MINUTOS = (1, 3, 5)


def para_somar(areas: np.ndarray, parte: float) -> int:
    """Quantas manchas, da maior para a menor, somam `parte` da area."""
    if not len(areas):
        return 0
    soma = np.cumsum(np.sort(areas)[::-1])
    return int(np.searchsorted(soma, parte * soma[-1] - 1e-9)) + 1


def medir(propostas: list[Path]) -> dict:
    areas, antigas, por_municipio = [], [], []
    for arquivo in propostas:
        d = pyogrio.read_dataframe(arquivo, columns=["area_ha", "a_conferir"], read_geometry=False)
        areas.append(d["area_ha"].to_numpy(float))
        antigas.append(d["a_conferir"].fillna("").str.contains(ANTIGA).to_numpy(bool))
        por_municipio.append(len(d))
    a = np.concatenate(areas) if areas else np.array([])
    v = np.concatenate(antigas) if antigas else np.array([], dtype=bool)
    maiores = {f"{p:.0%}": para_somar(a, p) for p in PARTES}
    return {
        "municipios": len(propostas),
        "com_mancha": sum(n > 0 for n in por_municipio),
        "manchas": len(a),
        "area_ha": round(float(a.sum())),
        "mediana_por_municipio": statistics.median(por_municipio) if por_municipio else 0,
        "perda_antiga": {"n": int(v.sum()), "area_ha": round(float(a[v].sum()))},
        "aceitaveis_em_lote": {"n": int((~v).sum()), "area_ha": round(float(a[~v].sum()))},
        "manchas_que_somam": maiores,
        "horas_hipotese": {
            f"{m} min": {
                "todas": round(len(a) * m / 60),
                "que somam 80% da area": round(maiores["80%"] * m / 60),
            }
            for m in MINUTOS
        },
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--uf", default="MA")
    p.add_argument("--json", type=Path)
    a = p.parse_args(argv)
    lote = RAIZ / "saidas" / f"estado_{a.uf.lower()}"
    propostas = sorted(lote.glob("m*/ponte/proposta.gpkg"))
    if not propostas:
        p.error(f"nenhuma proposta em {lote}")
    texto = json.dumps(medir(propostas), ensure_ascii=False, indent=2)
    print(texto)
    if a.json:
        a.json.write_text(texto, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
