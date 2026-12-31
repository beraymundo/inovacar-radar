"""Testes offline de scripts/conferir_estado.py."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import conferir_estado as ce  # noqa: E402


@pytest.fixture
def pastas(tmp_path, monkeypatch):
    p = {n: tmp_path / n for n in ("dados", "lote", "recortes", "saida")}
    monkeypatch.setattr(ce, "pastas", lambda uf: p)
    return p


def _gravar(caminho, dados):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados), encoding="utf-8")


def _variante(f1, conc, veg):
    return {"f1": f1, "concordancia_pct": conc, "omissao_pct": 1.0, "comissao_pct": 1.0,
            "vegetacao_mapa_ha": veg}  # fmt: skip


def _exatidao(f1_todas):
    v = {"original": _variante(0.8, 70.0, 100.0), "todas": _variante(f1_todas, 71.0, 90.0),
         "lote": _variante(0.8, 70.0, 100.0)}  # fmt: skip
    return {"ok": True, "reguas": {r: {"variantes": v} for r in ce.el.REGUAS}}


def test_lista_exclui_falha_e_separa_o_cerrado(pastas):
    _gravar(pastas["lote"] / "m1" / "estado.json", {"status": "ok", "bioma": "cerrado"})
    _gravar(pastas["lote"] / "m2" / "estado.json", {"status": "ok", "bioma": "amazonia"})
    _gravar(pastas["lote"] / "m3" / "estado.json", {"status": "falha", "bioma": "cerrado"})
    assert ce.lista(pastas, "validador") == ["1", "2"]
    assert ce.lista(pastas, "exatidao") == ["1"]


def test_contar_exatidao_usa_o_limiar_do_metodo():
    c = ce.contar_exatidao([_exatidao(0.82), _exatidao(0.78), _exatidao(0.8005)], "mapbiomas_2024")
    assert c["todas"]["f1"] == {"sobe": 1, "desce": 1, "sem efeito": 1}
    assert c["todas"]["retirado_ha"] == 30
    assert c["lote"]["f1"] == {"sem efeito": 3}


def test_resumo_nao_traz_codigo_nem_nome(pastas, capsys):
    _gravar(pastas["lote"] / "m1234567" / "estado.json",
            {"status": "ok", "bioma": "cerrado", "ano_imagem": 2013, "nome": "Fulana"})  # fmt: skip
    aprovado = {"resultado": "aprovado", "motivo": ""}
    _gravar(pastas["saida"] / "validador" / "m1234567.json",
            {"ok": True, "codigo": "1234567", "partida": aprovado, "gerada": None})  # fmt: skip
    _gravar(pastas["saida"] / "exatidao" / "m1234567.json",
            {**_exatidao(0.9), "codigo": "1234567"})  # fmt: skip
    r = ce.resumo("MA")
    assert r["validador"]["gerada"] == {"sem_mancha": 1}
    assert r["exatidao"]["mapa_2013"]["mapbiomas_2024"]["todas"]["f1"] == {"sobe": 1}
    texto = capsys.readouterr().out
    assert "1234567" not in texto and "Fulana" not in texto


def test_falha_de_um_municipio_fica_registrada(pastas, monkeypatch):
    def quebra(p, codigo):
        raise RuntimeError("sem rede")

    monkeypatch.setattr(ce, "exatidao", quebra)
    assert ce.um("MA", "exatidao", "1", None) == 1
    r = json.loads((pastas["saida"] / "exatidao" / "m1.json").read_text(encoding="utf-8"))
    assert not r["ok"] and "sem rede" in r["erro"]


def test_sem_manchas_nao_muda_nada():
    g = ce.sem_manchas(31983)
    v = ce.el.variantes(g.prodes_ano, g.a_conferir, 2024)
    assert all(len(x) == 0 for x in v.values())


def test_dentro_das_manchas_e_o_minimo_para_o_f1_subir():
    def f1(p):
        return 2 * p[3] / (2 * p[3] + p[1] + p[2])

    def caso(depois):
        antes = [0, 200, 200, 800]  # F1 0,8: o minimo e 60%
        v = {"original": {"f1": f1(antes), "pixels": antes}, "todas": {"pixels": depois}}
        return {"reguas": {"mapbiomas_2024": {"variantes": v}}}, f1(depois) > f1(antes)

    acima, sobe = caso([70, 230, 130, 770])  # retira 100, 70 sem vegetacao na regua
    abaixo, desce = caso([50, 250, 150, 750])  # 50 de 100
    assert sobe and not desce
    d = ce.dentro_das_manchas([acima, abaixo], "mapbiomas_2024")
    assert (d["municipios"], d["retirado_ha"], d["pct_sem_vegetacao_na_regua"]) == (2, 2, 60.0)
    assert d["mediana_do_minimo_para_o_f1_subir_pct"] == 60.0
    assert d["municipios_acima_do_minimo"] == 1
    assert ce.dentro_das_manchas([], "mapbiomas_2024") == {"municipios": 0}
