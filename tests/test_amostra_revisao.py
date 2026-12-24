"""Sorteio e medida da revisão humana (scripts/amostra_revisao.py), sem rede."""

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

_spec = importlib.util.spec_from_file_location(
    "amostra_revisao", Path(__file__).parents[1] / "scripts" / "amostra_revisao.py"
)
ar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ar)


def _proposta(antigas=40, recentes=20):
    n = antigas + recentes
    return pd.DataFrame(
        {
            "id_mancha": [f"P2020-{i:010x}" for i in range(n)],
            "a_conferir": ["pode_ter_voltado"] * antigas + [None] * recentes,
        }
    )


def test_sorteio_equilibrado_e_reproduzivel():
    p = _proposta()
    ids, totais = ar.sortear(p, 20)
    assert totais == {ar.ANTIGA: 40, ar.RECENTE: 20}
    grupo = ar.estratos(p[p["id_mancha"].isin(ids)]).value_counts()
    assert grupo[ar.ANTIGA] == grupo[ar.RECENTE] == 10
    embaralhada = p.sample(frac=1, random_state=1).reset_index(drop=True)
    assert ar.sortear(embaralhada, 20)[0] == ids


@pytest.mark.parametrize(("antigas", "recentes"), [(40, 3), (3, 40)])
def test_estrato_pequeno_e_completado_pelo_outro(antigas, recentes):
    ids, _ = ar.sortear(_proposta(antigas, recentes), 20)
    assert len(ids) == len(set(ids)) == 20


def _decisoes(*linhas):
    return pd.DataFrame(
        linhas, columns=["id_mancha", "situacao", "motivo", "decidido_em", "modo_decisao"]
    )


AMOSTRA = {
    "totais": {ar.ANTIGA: 300, ar.RECENTE: 100},
    "estrato": {"a": ar.ANTIGA, "b": ar.ANTIGA, "c": ar.RECENTE, "d": ar.RECENTE},
}


def test_medida_descarta_pausa_e_pondera_recusas():
    r = ar.medir(
        _decisoes(
            ("a", "recusada", "vegetacao_voltou", "2026-12-24T10:00:00-03:00", "individual"),
            ("b", "aceita", "", "2026-12-24T10:00:20-03:00", "individual"),
            ("c", "aceita", "", "2026-12-24T10:20:20-03:00", "individual"),
            ("d", "aceita", "", "2026-12-24T10:20:50-03:00", "individual"),
        ),
        AMOSTRA,
    )
    assert (r["mediana_s"], r["tempos_validos"], r["pausas_descartadas"]) == (25.0, 2, 1)
    assert r["recusa_estimada_pct"] == 37.5  # metade de 300 + nada de 100, em 400
    assert r["motivos"] == {"vegetacao_voltou": 1}


def test_lote_e_pendente_ficam_fora():
    r = ar.medir(
        _decisoes(
            ("a", "aceita", "", "2026-12-24T10:00:00-03:00", "individual"),
            ("b", "pendente", "", "", ""),
            ("c", "aceita", "", "2026-12-24T10:00:05-03:00", "lote"),
        ),
        AMOSTRA,
    )
    assert r["decididas_uma_a_uma"] == 1 and r["decididas_em_lote_fora_da_conta"] == 1
    assert r["mediana_s"] is None and r["recusa_estimada_pct"] is None


def test_sem_decisao_individual_da_erro():
    with pytest.raises(ValueError, match="uma a uma"):
        ar.medir(_decisoes(("a", "pendente", "", "", "")), AMOSTRA)
