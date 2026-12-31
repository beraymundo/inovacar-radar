"""scripts/lote_ponte.py e lote_estado.py com outra UF (--uf), sem rede."""

import json
import sys
from argparse import Namespace
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import lote_estado as est  # noqa: E402

XML_2013 = '<CreaDate>20180523</CreaDate><Process Date="20150715"/>'
XML_2020 = '<CreaDate>20221031</CreaDate><Process Date="20220630"/>'


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    """Tudo o que o modo --estado grava vai para tmp_path; os globais voltam no fim."""
    for modulo, nomes in (
        (est, ("RAIZ", "TRABALHO", "SAIDA")),
        (est.lote, ("TRABALHO", "SAIDA", "TRAVA", "rodar")),
    ):
        for nome in nomes:
            monkeypatch.setattr(modulo, nome, getattr(modulo, nome))
    monkeypatch.setattr(est, "RAIZ", tmp_path)
    monkeypatch.setattr(est.lote, "TRAVA", tmp_path / "saidas" / ".trava_pesado")
    return tmp_path


def municipio(codigo, uf="TO", bioma="cerrado", cerrado=1.0):
    return {
        "codigo": codigo, "uf": uf, "nome": f"Cidade Inventada {codigo[-1]}", "bioma": bioma,
        "na_fbds": True, "fracao_cerrado": cerrado, "fracao_amazonia": 0.0, "epsg": 31982,
    }  # fmt: skip


def argumentos(**extra):
    base = {
        "uf": None, "somente": None, "refazer_falhas": False, "maximo": None, "processos": 1,
        "so_estimar": True, "manter_ensaio": False,
    }  # fmt: skip
    return Namespace(**{**base, **extra})


def test_pastas_por_uf_e_maranhao_como_antes():
    assert est.pastas("MA") == (RAIZ / "dados" / "estado_ma", RAIZ / "saidas" / "estado_ma")
    assert est.pastas("TO") == (RAIZ / "dados" / "estado_to", RAIZ / "saidas" / "estado_to")


def test_listagem_da_fbds_e_da_uf():
    html = '<a href="/TO/ABC_D/">x</a><a href="/MA/OUTRO/">y</a><a href="/TO/Everything.db">z</a>'
    assert est.lote.pastas_fbds_na_listagem(html, "TO") == {"ABC_D"}


def test_yaml_leva_a_uf_e_o_padrao_e_ma(raiz, monkeypatch):
    monkeypatch.setattr(est.lote, "TRABALHO", raiz / "t")
    assert "uf: TO\n" in est.lote.gravar_config(municipio("1700001")).read_text(encoding="utf-8")
    antigo = municipio("2100001")
    del antigo["uf"]  # universo.json do Maranhão gravado antes
    assert "uf: MA\n" in est.lote.gravar_config(antigo).read_text(encoding="utf-8")


def test_montar_universo_de_outra_uf(raiz, monkeypatch):
    """Endereços, arquivos e regex da UF, com respostas sintéticas no lugar da rede."""
    from inovacar import fontes

    def quadrado(x0, y0, x1, y1, props):
        anel = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
        return {"type": "Feature", "properties": props,
                "geometry": {"type": "Polygon", "coordinates": [anel]}}  # fmt: skip

    def colecao(*f):
        return json.dumps({"type": "FeatureCollection", "features": list(f)})

    pedidos = []

    def get(sessao, url, params=None, timeout=None):
        pedidos.append(url)
        if "localidades" in url:
            texto = json.dumps([{"id": 1708254, "nome": "Novo"}, {"id": 1700002, "nome": "Sem"}])
        elif "malhas" in url:
            texto = colecao(quadrado(-49, -10, -48.9, -9.9, {"codarea": "1708254"}),
                            quadrado(-47, -10, -46.9, -9.9, {"codarea": "1700002"}))  # fmt: skip
        elif "geo.fbds" in url:
            texto = '<a href="/TO/FORTALEZA_DO_TABOCAO/">a</a>'
        elif "cerrado" in url:
            texto = colecao(quadrado(-49.5, -10.5, -48.5, -9.5, {}))
        else:
            texto = colecao(quadrado(-60, -5, -59, -4, {}))
        return Namespace(content=texto.encode())

    monkeypatch.setattr(fontes, "_get", get)
    monkeypatch.setattr(est.lote.time, "sleep", lambda s: None)
    monkeypatch.setattr(est.lote, "TRABALHO", raiz / "t")
    com, sem = sorted(est.lote.montar_universo("TO"), key=lambda m: m["codigo"], reverse=True)
    assert com["uf"] == "TO" and com["na_fbds"] and com["bioma"] == "cerrado"
    assert com["epsg"] == 31982
    assert not sem["na_fbds"] and sem["bioma"] is None
    assert any(u.endswith("/estados/17/municipios") for u in pedidos)
    assert any(u.endswith("/malhas/estados/17") for u in pedidos)
    assert "https://geo.fbds.org.br/TO/" in pedidos
    assert (raiz / "t" / "fontes" / "fbds_to.html").exists()
    assert (raiz / "t" / "fontes" / "malha_to.geojson").exists()


class Sessao:
    def __init__(self, texto):
        self.texto, self.urls = texto, []

    def get(self, url, timeout):
        self.urls.append(url)
        return Namespace(
            status_code=200, content=self.texto.encode(), headers={},
            raise_for_status=lambda: None,
        )  # fmt: skip


@pytest.mark.parametrize("xml", [XML_2013, XML_2020, "<x/>"])
def test_uf_sem_regra_conferida_nao_adivinha(raiz, monkeypatch, xml):
    monkeypatch.setattr(est, "TRABALHO", raiz / "t")
    monkeypatch.setattr(est, "REGRA_CONFERIDA", {"MA": {2013: 14, 2020: 13}})
    s = Sessao(xml)
    assert est.ano_do_mapa(municipio("1700001"), {}, s) == (None, "sem_ano", True)
    assert s.urls == [
        "https://geo.fbds.org.br/TO/CIDADE_INVENTADA_1/USO/TO_1700001_USO.shp.xml"
    ]
    assert est.ano_do_mapa(municipio("1700001"), {"1700001": 2020}, s)[1] == "informado"


def test_ano_da_legenda_vale_sem_rede_e_perde_para_anos_csv(raiz, monkeypatch):
    monkeypatch.setattr(est, "TRABALHO", raiz / "t")
    tabela = raiz / "anos_da_legenda.csv"
    tabela.write_text("codigo,ano\n1700001,2013\n", encoding="utf-8")
    monkeypatch.setattr(est, "ANOS_DA_LEGENDA", tabela)
    s = Sessao(XML_2020)
    assert est.ano_do_mapa(municipio("1700001"), {}, s) == (2013, "legenda", False)
    assert est.ano_do_mapa(municipio("1700001"), {"1700001": 2020}, s)[1] == "informado"
    assert s.urls == []


def test_tabela_da_legenda_tem_o_piaui_inteiro():
    anos = est.ler_anos(est.ANOS_DA_LEGENDA)
    pi = [a for c, a in anos.items() if c.startswith("22")]
    assert (pi.count(2013), pi.count(2019), pi.count(2021)) == (40, 170, 14)


def test_uf_conferida_so_aceita_o_ano_conferido(raiz, monkeypatch):
    monkeypatch.setattr(est, "TRABALHO", raiz / "t")
    monkeypatch.setattr(est, "REGRA_CONFERIDA", {"TO": {2013: 5}})
    assert est.ano_do_mapa(municipio("1700001"), {}, Sessao(XML_2013))[:2] == (2013, "metadado")
    assert est.ano_do_mapa(municipio("1700002"), {}, Sessao(XML_2020))[:2] == (None, "sem_ano")


XML_MARCO_2023 = XML_2013 + '<Process Date="20230307"/>'


def test_mapa_refeito_em_marco_de_2023_e_de_2020(raiz, monkeypatch):
    assert est.ano_do_metadado(XML_MARCO_2023) == 2020
    assert est.ano_do_metadado(XML_2013 + '<Process Date="20230623"/>') == 2013
    monkeypatch.setattr(est, "TRABALHO", raiz / "t")
    monkeypatch.setattr(est, "REGRA_CONFERIDA", {"TO": {2013: 1, 2020: 1}})
    s = Sessao(XML_MARCO_2023)
    assert est.ano_do_mapa(municipio("1700001"), {}, s)[:2] == (2020, "metadado")


def test_mapa_refeito_em_marco_de_2023_vale_no_maranhao(raiz, monkeypatch):
    monkeypatch.setattr(est, "TRABALHO", raiz / "t")
    s = Sessao(XML_MARCO_2023)
    assert est.ano_do_mapa(municipio("2100001", "MA"), {}, s)[:2] == (2020, "metadado")


def test_maranhao_continua_assumindo_2013(raiz, monkeypatch):
    monkeypatch.setattr(est, "TRABALHO", raiz / "t")
    assert est.ano_do_mapa(municipio("2100001", "MA"), {}, Sessao("<x/>"))[:2] == (2013, "assumido")


def test_sem_ano_nao_prepara_nao_para_o_lote_e_volta_com_anos_csv(raiz, monkeypatch):
    monkeypatch.setattr(est, "TRABALHO", raiz / "t")
    monkeypatch.setattr(est, "SAIDA", raiz / "s")
    est.SAIDA.mkdir()
    monkeypatch.setattr(est.lote, "rodar_preparo", lambda *a: pytest.fail("não devia preparar"))
    muns = {c: municipio(c, "PI") for c in (f"220000{i}" for i in range(1, 8))}
    ex = est.Execucao(
        muns, {}, sorted(muns), 1, {}, False, est.Filhos(), 10**12, pausa_s=0,
        preparar=lambda info, inf, s: est.preparar_um(info, inf, Sessao(XML_2020)),
        calcular=lambda *a: pytest.fail("não devia calcular"),
    )  # fmt: skip
    assert ex.executar() == 0
    estados = est.ler_estados()
    assert [e["status"] for e in estados.values()] == ["sem_ano"] * 7
    assert est.pendentes(sorted(muns), estados, {}, False) == sorted(muns)
    texto = (raiz / "s" / "resumo_publicavel.md").read_text(encoding="utf-8")
    assert "| Sem ano das imagens conferido (não rodam) | 7 |" in texto
    assert "| Ainda por rodar (inclui 0 parados por rede) | 0 |" in texto


def test_resumo_so_conta_como_rodado_o_que_rodou(raiz, monkeypatch):
    monkeypatch.setattr(est, "SAIDA", raiz / "s")
    muns = {c: {**municipio(c, "PI"), "fracao_cerrado": 0.6, "fracao_amazonia": 0.0}
            for c in ("2200001", "2200002")}  # fmt: skip
    estados = {"2200001": {"codigo": "2200001", "nome": "x", "status": "ok"}}
    recebido = []
    monkeypatch.setattr(est, "texto_publicavel", lambda *a: recebido.append(a[-1]) or "")
    est.gravar_resumos(estados, muns, {}, 0.0)
    assert recebido == [1]


def test_texto_do_resumo_por_uf(monkeypatch):
    monkeypatch.setattr(est, "REGRA_CONFERIDA", {"MA": {2013: 17}, "TO": {2013: 5}})
    ma = est.texto_publicavel([], 1, {}, 0.0)
    assert "municípios do Maranhão" in ma and "conferida com a legenda em 17 mapas)" in ma
    assert "Fora do Cerrado" not in ma and "denominador" not in ma
    to = est.texto_publicavel([], 3, {"1": est.BIOMA_FORA, "2": "sem pasta na FBDS"}, 0.0, "TO", 2)
    assert "municípios do Tocantins" in to and "em 5 mapas do Tocantins" in to
    assert "| Sem mapa disponível | 1 |" in to
    assert "| Fora dos biomas do PRODES (não rodam) | 1 |" in to
    assert "Em 2 municípios rodados" in to
    pi = est.texto_publicavel([], 1, {}, 0.0, "PI")
    assert "do Piauí" in pi and "NÃO conferida" in pi


def test_executar_outra_uf_grava_na_pasta_dela_e_avisa_o_bioma(raiz, capsys):
    _, saida = est.pastas("PI")
    sem_bioma = {**municipio("2200002", "PI", bioma=None, cerrado=0.2), "fracao_caatinga": 0.1}
    muns = [municipio("2200001", "PI"), sem_bioma]
    est.lote.gravar_json(saida / "universo.json", {m["codigo"]: m for m in muns})
    assert est.executar(argumentos(uf="PI")) == 0
    tela = capsys.readouterr().out
    assert "Piauí: 2 municípios" in tela
    assert "m2200002 não roda: sem bioma predominante" in tela
    assert est.SAIDA == saida and est.TRABALHO == raiz / "dados" / "estado_pi"
    assert not (raiz / "saidas" / "estado_ma").exists()


def test_uf_so_com_estado_e_sigla_valida(capsys):
    for argv in (["--uf", "TO"], ["--estado", "--uf", "XX"]):
        with pytest.raises(SystemExit) as erro:
            est.lote.main(argv)
        assert erro.value.code == 2


def test_lista_antiga_com_municipio_sem_bioma_e_refeita(raiz, monkeypatch):
    monkeypatch.setattr(est, "SAIDA", raiz / "s")
    com = municipio("2200001", "PI")
    sem = municipio("2200002", "PI", bioma=None, cerrado=0.2)
    refeito = {**sem, "bioma": "caatinga", "fracao_caatinga": 0.8}
    monkeypatch.setattr(est.lote, "montar_universo", lambda uf: [com, refeito])
    est.lote.gravar_json(raiz / "s" / "universo.json", {"2200001": com})
    assert list(est.universo("PI")) == ["2200001"]  # completa: nao refaz
    est.lote.gravar_json(raiz / "s" / "universo.json", {"2200001": com, "2200002": sem})
    assert est.universo("PI")["2200002"]["bioma"] == "caatinga"
