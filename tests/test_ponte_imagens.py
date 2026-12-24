"""Testes dos recortes por mancha (sem internet: busca e leitura sao falsas)."""

import _thread
import importlib.util
import json
import threading
import time
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from inovacar import ponte_esquema as pe
from inovacar import ponte_imagens as pi
from inovacar import ponte_revisao as pr
from inovacar.configuracao import carregar
from tests import ponte_dados as pd_


class Item:
    def __init__(self, ano, mes_dia, nuvem=1.0, clara=1.0):
        self.id = f"cena-{ano}-{mes_dia}"
        self.geometry = None
        self.clara = clara  # fracao (de cima para baixo) sem nuvem na janela
        self.properties = {"datetime": f"{ano}-{mes_dia}T13:00:00Z", "eo:cloud_cover": nuvem}


class Leitor:
    lidas: list = []
    falhar: set = set()  # anos cuja imagem sempre da erro

    def ler(self, item, ativo, crs, transformada, n):
        Leitor.lidas.append((item.id, ativo))
        if ativo == "scl":
            scl = np.full((n, n), 9, np.uint8)
            scl[: round(n * item.clara)] = 4
            return scl
        if int(item.id.split("-")[1]) in Leitor.falhar:
            raise OSError("falhou em C:/caminho/que/nao/deve/aparecer")
        return np.full((3, n, n), 60, np.uint8)

    def fechar(self):
        pass


@pytest.fixture
def projeto(tmp_path):
    proj = pd_.criar_projeto(tmp_path)
    pe.gravar_proposta(pd_.proposta_sintetica(), proj["pasta"])
    proj["cfg"] = carregar(proj["config"])
    Leitor.lidas, Leitor.falhar = [], set()
    return proj


def _busca(registro=None):
    def buscar(wgs, inicio, fim):
        if registro is not None:
            registro.append((wgs, inicio, fim))
        return [Item(int(inicio[:4]), "07-12")]

    return buscar


def _gerar(projeto, **opcoes):
    base = dict(
        ano_depois=2026, funcao_busca=_busca(), fabrica_leitor=Leitor, avisar=lambda *_: None,
        espera=lambda _: None,
    )  # fmt: skip
    return pi.gerar_recortes(projeto["cfg"], projeto["pasta"], **{**base, **opcoes})


def test_anos_das_imagens():
    assert pi.ano_mais_recente(date(2026, 12, 24)) == 2026
    assert pi.ano_mais_recente(date(2026, 8, 31)) == 2025
    assert pi.ano_antes_da_mancha(2025, 2024) == 2024
    assert pi.ano_antes_da_mancha(2022, 2024) == 2021  # perda antiga: ano anterior ao dela
    assert pi.ano_antes_da_mancha(2014, 2024) == pi.ANO_MINIMO
    assert pi.ano_antes_da_mancha(2022, 2024, fixo=True) == 2024


def test_busca_uma_vez_por_epoca_e_ano(projeto):
    pedidos = []
    r = _gerar(projeto, funcao_busca=_busca(pedidos))
    assert sorted((i, f) for _, i, f in pedidos) == [
        ("2021-06-01", "2021-07-31"), ("2024-06-01", "2024-07-31"), ("2026-06-01", "2026-08-31"),
    ]  # fmt: skip
    assert all(w[0] < w[2] and w[1] < w[3] for w, _, _ in pedidos)
    assert r["recortes_prontos"] == r["recortes_pedidos"] == 8 and not r["falhas"]


def test_so_as_n_maiores(projeto):
    assert _gerar(projeto, n=2)["recortes_pedidos"] == 4


def test_agrupa_manchas_do_mesmo_ladrilho():
    def m(nome, x, y):
        return {"id": nome, "janela": (x, y, 600.0)}

    grupos = pi.agrupar(
        [m("a", 601_000, 9_399_000), m("b", 603_000, 9_397_000), m("c", 640_000, 9_350_000)]
    )
    assert sorted(sorted(x["id"] for x in g) for g in grupos) == [["a", "b"], ["c"]]


def test_escolhe_uma_cena_limpa_ou_tapa_buracos():
    def mascara(ini, fim):
        v = np.zeros(100, bool)
        v[ini:fim] = True
        return v

    assert pi.escolher_cenas([mascara(0, 50), mascara(0, 100)]) == [1]
    assert pi.escolher_cenas([mascara(0, 70), mascara(0, 40), mascara(60, 100)]) == [0, 2]
    assert pi.escolher_cenas([]) == []
    imgs = [np.full((3, 1, 100), v, np.uint8) for v in (10, 20)]
    saida, usadas = pi.compor(imgs, [mascara(0, 70)[None], mascara(60, 100)[None]])
    assert usadas == [0, 1] and saida[0, 0, 0] == 10 and saida[0, 0, 90] == 20


def test_retoma_sem_ler_de_novo(projeto):
    _gerar(projeto)
    Leitor.lidas = []
    r = _gerar(projeto)
    assert Leitor.lidas == [] and r["ja_prontos_antes"] == 8 and r["recortes_prontos"] == 8
    # recorte apagado: so ele e refeito
    alvo = next((projeto["pasta"] / pr.DIR_RECORTES).glob("*_depois.tif"))
    alvo.unlink()
    r = _gerar(projeto)
    assert alvo.exists() and r["ja_prontos_antes"] == 7
    assert [a for _, a in Leitor.lidas] == ["scl", "visual"]


def test_outro_ano_refaz(projeto):
    _gerar(projeto)
    r = _gerar(projeto, ano_depois=2025)
    assert r["ja_prontos_antes"] == 4 and r["recortes_prontos"] == 8


def test_falha_nao_derruba_e_tem_limite(projeto):
    Leitor.falhar = {2021}
    r = _gerar(projeto, tentativas=2)
    assert r["recortes_prontos"] == 7 and len(r["falhas"]) == 1
    assert r["falhas"][0]["epoca"] == "antes" and r["falhas"][0]["motivo"] == "OSError"
    assert "caminho" not in json.dumps(r, ensure_ascii=False)
    assert Leitor.lidas.count(("cena-2021-07-12", "visual")) == 2
    html = pr.gerar_pagina(projeto["cfg"], projeto["pasta"]).read_text(encoding="utf-8")
    assert html.count('<p class="sem">sem imagem</p>') == 1
    Leitor.falhar = set()
    assert _gerar(projeto)["recortes_prontos"] == 8


def test_busca_que_falha_vira_motivo(projeto):
    def quebra(*_):
        raise ConnectionError("sem rede")

    with pytest.raises(ConnectionError, match="Confira a internet"):  # para na primeira
        _gerar(projeto, funcao_busca=quebra, tentativas=2)

    def so_depois_quebra(w, inicio, fim):
        if inicio.startswith("2026"):
            raise ConnectionError("sem rede")
        return _busca()(w, inicio, fim)

    r = _gerar(projeto, funcao_busca=so_depois_quebra, tentativas=2)
    assert r["recortes_prontos"] == 4 and len(r["falhas"]) == 4
    assert "busca de cenas falhou" in r["falhas"][0]["motivo"]


def test_so_nuvem_fica_sem_imagem(projeto):
    r = _gerar(projeto, funcao_busca=lambda w, i, f: [Item(int(i[:4]), "07-12", clara=0.1)])
    assert r["recortes_prontos"] == 0 and "nuvem" in r["falhas"][0]["motivo"]


def test_datas_no_cartao(projeto):
    _gerar(projeto)
    html = pr.gerar_pagina(projeto["cfg"], projeto["pasta"]).read_text(encoding="utf-8")
    assert "sem imagem" not in html and html.count("data:image/jpeg") == 8
    assert html.count("12/07/2021") == 1 and html.count("12/07/2024") == 3
    assert html.count("12/07/2026") == 4
    assert "Copernicus Sentinel modificados (2021 e 2024 e 2026)" in html


def test_data_de_duas_cenas():
    assert pr._lista_datas([date(2024, 7, 2), date(2024, 7, 12)]) == "02/07/2024 e 12/07/2024"


def test_script(projeto, monkeypatch, capsys):
    arq = Path(__file__).resolve().parents[1] / "scripts" / "imagens_ponte.py"
    spec = importlib.util.spec_from_file_location("imagens_ponte", arq)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(
        pi, "gerar_recortes",
        lambda *a, **k: {
            "recortes_prontos": 1, "recortes_pedidos": 2, "tempo_s": 1.0,
            "falhas": [{"id": "x"}],
        },
    )  # fmt: skip
    assert script.main(["--config", str(projeto["config"])]) == 0
    assert "1 de 2 recortes prontos" in capsys.readouterr().out
    assert script.main(["--config", "nao_existe.yaml"]) == 1


def test_solo_claro_nao_satura_e_vegetacao_igual():
    def pixel(*rgb):
        return pi.realcar(np.array(rgb, np.uint8).reshape(3, 1, 1))[:, 0, 0].astype(int)

    # vegetacao (abaixo do joelho): exatamente a faixa linear de 10 a 130
    for v in (11, 30, 60, 90):
        assert (pixel(v, v, v) == 1 + round((v - 10) / 120 * 254)).all()
    # solo exposto, que antes virava 255 no vermelho: nao estoura e mantem a cor
    r, g, b = pixel(180, 140, 100)
    assert 255 > r > g > b and abs((g - 1) / (r - 1) - 130 / 170) < 0.01
    # mais claro na entrada continua mais claro na saida, e o branco so chega em 255
    cinzas = [pixel(v, v, v)[0] for v in range(11, 256)]
    assert cinzas == sorted(cinzas) and cinzas[-1] == 255 and pixel(200, 200, 200)[0] < 250
    assert (pixel(0, 0, 0) == 0).all()


def test_recorte_de_curva_antiga_refaz_as_duas_epocas(projeto):
    _gerar(projeto)
    for arq in (projeto["pasta"] / pr.DIR_RECORTES).glob("*.json"):
        if arq.name == pi.ARQ_RESUMO:
            continue
        dados = json.loads(arq.read_text(encoding="utf-8"))
        for epoca in pi.EPOCAS:
            del dados[epoca]["realce"]  # como gravava a versao anterior
        pe.gravar_json_atomico(arq, dados)
    r = _gerar(projeto)
    assert r["ja_prontos_antes"] == 0 and r["recortes_prontos"] == 8


class LeitorLento(Leitor):
    """Cada leitura demora; na terceira, chega o Ctrl+C na thread principal."""

    atraso = 0.3
    soltar = threading.Event()

    def ler(self, *args):
        img = super().ler(*args)
        if len(Leitor.lidas) == 3:
            _thread.interrupt_main()
        LeitorLento.soltar.wait(self.atraso)
        return img


def _sem_threads_de_leitura(prazo=5.0):
    fim = time.monotonic() + prazo
    while any(t.name.startswith(pi.PREFIXO_LEITURA) for t in threading.enumerate()):
        assert time.monotonic() < fim, "leitura não parou"
        time.sleep(0.02)


def test_ctrl_c_para_logo_sem_recorte_quebrado_e_retoma(projeto):
    avisos = []
    LeitorLento.soltar.clear()
    inicio = time.monotonic()
    with pytest.raises(KeyboardInterrupt):
        _gerar(projeto, fabrica_leitor=LeitorLento, threads=2, avisar=avisos.append)
    assert time.monotonic() - inicio < 3  # sem parar seriam 16 leituras de 0,3 s por duas threads
    assert any(a.startswith("Parando") for a in avisos)
    _sem_threads_de_leitura()
    lidas = len(Leitor.lidas)
    assert lidas < 16
    destino = projeto["pasta"] / pr.DIR_RECORTES
    assert not list(destino.glob("*.tmp-*")) and not (destino / pi.ARQ_RESUMO).exists()
    registrados = [
        (destino / d[e]["arquivo"])
        for d in (pi._ler_json(a) for a in destino.glob("*.json"))
        for e in pi.EPOCAS
        if e in d
    ]
    assert sorted(registrados) == sorted(destino.glob("*.tif"))  # tudo o que há está registrado
    r = _gerar(projeto)
    assert r["recortes_prontos"] == 8 and r["ja_prontos_antes"] == len(registrados)


def test_ctrl_c_com_leitura_presa_nao_espera_nem_grava(projeto, monkeypatch):
    monkeypatch.setattr(pi, "ESPERA_PARADA_S", 0.3)
    monkeypatch.setattr(LeitorLento, "atraso", 30)
    LeitorLento.soltar.clear()

    class Preso(LeitorLento):
        def ler(self, *args):
            if not Leitor.lidas:
                threading.Timer(0.2, _thread.interrupt_main).start()
            return super().ler(*args)

    inicio = time.monotonic()
    with pytest.raises(KeyboardInterrupt):
        _gerar(projeto, fabrica_leitor=Preso, threads=1)
    assert time.monotonic() - inicio < 3
    LeitorLento.soltar.set()  # a leitura presa volta depois: não pode gravar mais nada
    _sem_threads_de_leitura()
    assert not list((projeto["pasta"] / pr.DIR_RECORTES).glob("*.tif"))
