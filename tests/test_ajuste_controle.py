"""Ajuste por controle estavel (opcao --ajuste-controle): deslocamento mediano de NDVI."""

import json

import numpy as np
import pytest

from inovacar.cli import main
from inovacar.deteccao import Limiares, deslocamento_controle, detectar_perda
from tests.test_ponta_a_ponta import _rodar, projeto  # noqa: F401  (fixture reaproveitada)


def _cena(desl=-0.13, n=120):
    """Base 0,80 em tudo; final = base + desl (ano seco) e uma clareira real de 30x30."""
    nb = np.full((n, n), 0.80, np.float32)
    nf = nb + np.float32(desl)
    nf[10:40, 10:40] = 0.20  # perda real: queda de 0,60
    veg = np.ones((n, n), bool)
    return nb, nf, veg


def test_deslocamento_mediano_do_controle_ignora_a_clareira():
    nb, nf, veg = _cena()
    r = deslocamento_controle(nb, nf, veg, queda_max=0.30)
    assert r["valido"] and r["deslocamento"] == pytest.approx(-0.13, abs=0.001)
    assert r["ano_atipico"] and "atipico" in r["aviso"]
    assert r["n_pixels"] == 120 * 120 - 900  # clareira (queda 0,60 > 0,30) fora do controle


def test_ano_normal_nao_avisa():
    nb, nf, veg = _cena(desl=-0.03)
    r = deslocamento_controle(nb, nf, veg, queda_max=0.30)
    assert r["deslocamento"] == pytest.approx(-0.03, abs=0.001)
    assert not r["ano_atipico"] and r["aviso"] is None


def test_excluir_e_nan_ficam_fora_do_controle():
    nb, nf, veg = _cena()
    excluir = np.zeros(nb.shape, bool)
    excluir[60:, :] = True
    nf[60:, :] = 0.0  # se entrasse no controle, puxaria a mediana
    nb[:5, :5] = np.nan
    r = deslocamento_controle(nb, nf, veg, excluir=excluir, queda_max=0.30)
    assert r["deslocamento"] == pytest.approx(-0.13, abs=0.001)
    assert r["n_pixels"] == 60 * 120 - 900 - 25


def test_blocos_dao_o_mesmo_resultado():
    nb, nf, veg = _cena()
    rng = np.random.default_rng(1)
    nf = nf + rng.normal(0, 0.02, nf.shape).astype(np.float32)
    a = deslocamento_controle(nb, nf, veg, queda_max=0.30, bloco_linhas=7)
    b = deslocamento_controle(nb, nf, veg, queda_max=0.30, bloco_linhas=1000)
    assert a == b


def test_controle_pequeno_desliga_o_ajuste():
    nb, nf, veg = _cena()
    veg[:] = False
    veg[100:102, 100:102] = True
    r = deslocamento_controle(nb, nf, veg, queda_max=0.30)
    assert not r["valido"] and r["deslocamento"] == 0.0 and "nao aplicado" in r["aviso"]


def test_ajuste_derruba_falso_positivo_de_ano_seco_e_mantem_perda_real():
    nb, nf, veg = _cena(desl=-0.30)  # vegetacao estavel caiu 0,30 (queda e NDVI final 0,50)
    lim = Limiares(0.25, 0.55)
    sem = detectar_perda(nb, nf, veg, lim)
    assert sem[80, 80]  # sem ajuste, toda a vegetacao seca vira "perda"
    desl = deslocamento_controle(nb, nf, veg, queda_max=0.45)["deslocamento"]
    com = detectar_perda(nb, nf, veg, lim, deslocamento_ndvi=desl)
    assert not com[80, 80] and com[20, 20]  # a clareira real continua detectada


def test_deslocamento_zero_nao_muda_nada():
    nb, nf, veg = _cena()
    lim = Limiares(0.25, 0.55)
    assert (detectar_perda(nb, nf, veg, lim) == detectar_perda(nb, nf, veg, lim,
                                                               deslocamento_ndvi=0.0)).all()


def test_ajustar_ndvi_final_pode_ser_desligado():
    nb, nf, veg = _cena(desl=-0.30)
    nb[:], nf[:] = 0.80, 0.52  # queda 0,28: acima de 0,25, e NDVI final 0,52 < 0,55
    lim = Limiares(0.25, 0.55)
    # com ajuste de -0,28 a queda some nos dois modos; o que muda e so a condicao do NDVI final
    nb[:], nf[:] = 0.80, 0.40  # queda 0,40, final 0,40
    so_queda = detectar_perda(nb, nf, veg, Limiares(0.25, 0.45), deslocamento_ndvi=-0.10,
                              ajustar_ndvi_final=False, limpar=False)
    ambos = detectar_perda(nb, nf, veg, Limiares(0.25, 0.45), deslocamento_ndvi=-0.10,
                           ajustar_ndvi_final=True, limpar=False)
    assert so_queda.all()  # final 0,40 < 0,45
    assert not ambos.any()  # final corrigido 0,50 >= 0,45
    assert lim.queda_ndvi == 0.25


def test_cli_ajuste_controle_grava_json_e_resumo(projeto, capsys):  # noqa: F811
    raiz, saida = projeto
    _rodar(raiz, "detectar", "--epoca", "validacao", "--ajuste-controle")
    usados = json.loads((saida / "limiares_usados.json").read_text(encoding="utf-8"))
    aj = usados["ajuste_controle"]
    assert aj["valido"] and abs(aj["deslocamento"]) < 0.001 and not aj["ano_atipico"]
    _rodar(raiz, "cruzar")
    resumo = json.loads((saida / "resumo.json").read_text(encoding="utf-8"))
    assert resumo["ajuste_controle"]["n_pixels"] == aj["n_pixels"]
    assert "Ajuste por controle" in capsys.readouterr().out


def test_cli_sem_a_opcao_nao_grava_ajuste(projeto):  # noqa: F811
    raiz, saida = projeto
    _rodar(raiz, "detectar", "--epoca", "validacao")
    usados = json.loads((saida / "limiares_usados.json").read_text(encoding="utf-8"))
    assert "ajuste_controle" not in usados


def test_cli_acuracia_aceita_a_opcao(projeto):  # noqa: F811
    raiz, saida = projeto
    assert main(["acuracia", "--config", str(raiz / "config" / "area.yaml"), "--epoca",
                 "validacao", "--bloco-m", "500", "--ajuste-controle"]) == 0
    rel = json.loads((saida / "acuracia.json").read_text(encoding="utf-8"))
    assert "ajuste_controle" in rel
