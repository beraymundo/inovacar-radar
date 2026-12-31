"""scripts/lote_estado.py (modo --estado), sem rede."""

import sys
import threading
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import lote_estado as est  # noqa: E402

XML_2013 = '<CreaDate>20180523</CreaDate><Process Date="20150715"/><Process Date="20230622"/>'
XML_2020 = '<CreaDate>20221031</CreaDate><Process Date="20150715"/><Process Date="20220630"/>'


@pytest.fixture
def pastas(tmp_path, monkeypatch):
    monkeypatch.setattr(est, "SAIDA", tmp_path / "saidas" / "estado_ma")
    monkeypatch.setattr(est, "TRABALHO", tmp_path / "dados" / "estado_ma")
    monkeypatch.setattr(est.lote, "TRAVA", tmp_path / "saidas" / ".trava_pesado")
    est.SAIDA.mkdir(parents=True)
    return tmp_path


def municipios(n=4):
    return {
        f"210000{i}": {
            "codigo": f"210000{i}", "nome": f"Cidade Inventada {i}", "bioma": "cerrado",
            "na_fbds": True, "fracao_cerrado": 1.0, "fracao_amazonia": 0.0, "epsg": 31983,
        }
        for i in range(1, n + 1)
    }  # fmt: skip


def preparo_ok(info, informados, sessao):
    info = {**info, "ano_imagem": 2013, "ano_fonte": "metadado"}
    return info, {"cod": 0, "texto": "", "medidas": {"preparar_s": 1.0}}, False


def calculo_ok(info, rotulo, preparo):
    return {
        "rotulo": rotulo, "codigo": info["codigo"], "nome": info["nome"], "status": "ok",
        "bioma": "cerrado", "vegetacao_ha": 1000.0, "perda_ha": 100.0, "perda_pct": 10.0,
    }  # fmt: skip


def execucao(muns, preparar=preparo_ok, calcular=calculo_ok, lista=None, processos=2):
    return est.Execucao(
        muns, {}, sorted(muns) if lista is None else lista, processos, {}, False, est.Filhos(),
        10**12, preparar=preparar, calcular=calcular, pausa_s=0,
    )  # fmt: skip


@pytest.mark.parametrize(
    "texto, ano",
    [
        (XML_2013, 2013),
        (XML_2020, 2020),
        ("<xml/>", None),
        ("<CreaDate>20200101</CreaDate>", None),
        # criado em 2018, mas com processamento de 2020: nao da para afirmar
        ('<CreaDate>20180101</CreaDate><Process Date="20200101"/>', None),
        ("<CreaDate>20221031</CreaDate>", None),
    ],
)
def test_ano_do_metadado(texto, ano):
    assert est.ano_do_metadado(texto) == ano


def test_anos_informados(tmp_path):
    arq = tmp_path / "anos.csv"
    assert est.ler_anos(arq) == {}
    arq.write_text("codigo,ano\n2100001, 2020\n2100002;2013\nlixo\n", encoding="utf-8-sig")
    assert est.ler_anos(arq) == {"2100001": 2020, "2100002": 2013}


class Resposta:
    def __init__(self, status, texto=""):
        self.status_code, self.content = status, texto.encode()
        self.headers = {"content-type": "application/xml"}

    def raise_for_status(self):
        assert self.status_code < 400


def test_ano_do_mapa_baixa_uma_vez_e_marca_o_assumido(pastas):
    class Sessao:
        pedidos = 0

        def get(self, url, timeout):
            self.pedidos += 1
            return Resposta(404) if "2100002" in url else Resposta(200, XML_2020)

    s, muns = Sessao(), municipios(3)
    assert est.ano_do_mapa(muns["2100001"], {}, s) == (2020, "metadado", True)
    assert est.ano_do_mapa(muns["2100001"], {}, s) == (2020, "metadado", False)
    assert est.ano_do_mapa(muns["2100002"], {}, s) == (2013, "assumido", True)
    assert est.ano_do_mapa(muns["2100003"], {"2100003": 2019}, s) == (2019, "informado", False)
    assert s.pedidos == 2


def test_separar_e_pendentes():
    muns = municipios(4)
    muns["2100003"]["na_fbds"] = False
    muns["2100004"]["bioma"] = None
    rodam, fora = est.separar(muns)
    assert rodam == ["2100001", "2100002"]
    assert set(fora) == {"2100003", "2100004"}
    estados = {
        "a": {"status": "ok", "ano_imagem": 2013},
        "b": {"status": "falha"},
        "c": {"status": "rede"},
        "d": {"status": "sem_dado"},
    }
    assert est.pendentes("abcde", estados, {}, False) == ["c", "e"]
    assert est.pendentes("abcde", estados, {}, True) == ["b", "c", "e"]
    assert est.pendentes("a", estados, {"a": 2020}, False) == ["a"]


def test_processos_e_estimativa():
    assert est.processos_padrao(None, 16) == 1
    assert est.processos_padrao(3.0, 16) == 1
    assert est.processos_padrao(10.0, 16) == 3
    assert est.processos_padrao(60.0, 32) == est.MAXIMO_PROCESSOS
    assert est.processos_padrao(60.0, 2) == 1
    e = est.estimar(217, 3)
    assert e["limite_download_gb"] > e["download_gb"]
    assert e["disco_exigido_gb"] > e["disco_gb"]
    assert est.estimar(217, 3, manter_ensaio=True)["disco_gb"] > e["disco_gb"]
    assert e["horas_min"] == round(217 * (est.PREPARO_S + 15) / 3600, 1)


def test_resumo_publicavel_sem_nome_nem_codigo():
    muns = municipios(3)
    ok = {**calculo_ok(muns["2100001"], "m2100001", None), "ano_imagem": 2013,
          "ano_fonte": "assumido", "preparar_s": 3.0, "preparar_pico_mb": 500.0}  # fmt: skip
    falha = {
        "codigo": "2100002", "nome": muns["2100002"]["nome"], "status": "falha",
        "etapa_falha": "preparar", "causa": "Erro: MemoryError em Cidade Inventada 2 (2100002)",
    }  # fmt: skip
    texto = est.texto_publicavel([ok, falha], 3, {}, 1.5)
    assert "Inventada" not in texto and "210000" not in texto
    assert "preparar: falta de memória" in texto
    assert "Ano NÃO lido, assumido 2013: 1" in texto
    assert "ENSAIO" in texto


def test_falha_de_um_nao_para_os_outros_e_retoma(pastas):
    muns = municipios(4)

    def calcular(info, rotulo, preparo):
        if info["codigo"] == "2100002":
            raise RuntimeError("quebrou")
        return calculo_ok(info, rotulo, preparo)

    assert execucao(muns, calcular=calcular).executar() == 0
    estados = est.ler_estados()
    assert [estados[c]["status"] for c in sorted(estados)] == ["ok", "falha", "ok", "ok"]
    assert "quebrou" in estados["2100002"]["causa"]
    assert estados["2100001"]["ano_imagem"] == 2013
    assert est.pendentes(sorted(muns), estados, {}, False) == []
    assert est.pendentes(sorted(muns), estados, {}, True) == ["2100002"]
    for nome in ("resumo.csv", "falhas.csv", "sem_mapa.csv", "resumo_publicavel.md"):
        assert (est.SAIDA / nome).exists()


def test_interrupcao_nao_grava_o_municipio_em_andamento(pastas):
    muns = municipios(3)
    ex = None

    def calcular(info, rotulo, preparo):
        if info["codigo"] == "2100002":
            ex.filhos.parar.set()
            raise est.Interrompido
        return calculo_ok(info, rotulo, preparo)

    ex = execucao(muns, calcular=calcular, processos=1)
    assert ex.executar() == 130
    assert sorted(est.ler_estados()) == ["2100001"]
    estados = est.ler_estados()
    assert est.pendentes(sorted(muns), estados, {}, False) == ["2100002", "2100003"]
    assert execucao(muns, lista=["2100002", "2100003"]).executar() == 0
    assert len(est.ler_estados()) == 3


def test_recusa_do_servidor_para_os_downloads(pastas):
    pedidos = []

    def preparar(info, informados, sessao):
        pedidos.append(info["codigo"])
        if info["codigo"] == "2100002":
            texto = "Erro: 429 Client Error: Too Many Requests for url"
            return info, {"cod": 1, "texto": texto, "medidas": {}}, True
        return preparo_ok(info, informados, sessao)

    assert execucao(municipios(4), preparar=preparar).executar() == 3
    assert pedidos == ["2100001", "2100002"]
    assert sorted(est.ler_estados()) == ["2100001"]


def test_queda_de_rede_volta_na_retomada_e_para_depois_de_muitas(pastas):
    def preparar(info, informados, sessao):
        raise ConnectionError("Max retries exceeded")

    muns = municipios(8)
    assert execucao(muns, preparar=preparar).executar() == 4
    estados = est.ler_estados()
    assert len(estados) == est.FALHAS_SEGUIDAS
    assert {e["status"] for e in estados.values()} == {"rede"}
    assert est.pendentes(sorted(muns), estados, {}, False) == sorted(muns)


def test_filho_encerrado_no_ctrl_c(tmp_path):
    filhos = est.Filhos()
    erros = []

    def rodar():
        try:
            filhos.rodar([sys.executable, "-c", "import time; time.sleep(60)"], tmp_path / "l")
        except est.Interrompido:
            erros.append("interrompido")

    t = threading.Thread(target=rodar)
    t0 = time.monotonic()
    t.start()
    while not filhos._vivos:
        time.sleep(0.05)
    filhos.interromper()
    t.join(30)
    assert erros == ["interrompido"] and time.monotonic() - t0 < 30
    assert not (tmp_path / "l").exists()
    with pytest.raises(est.Interrompido):
        filhos.rodar([sys.executable, "-c", "pass"], tmp_path / "l")


def test_trava_reaproveita_so_a_propria(pastas):
    trava = est.lote.TRAVA
    with est.trava():
        assert trava.is_dir()
    assert not trava.exists()
    # trava de outra tarefa: nao mexe
    trava.mkdir(parents=True)
    with pytest.raises(SystemExit):
        with est.trava():
            pass
    assert trava.exists()
    # trava que ficou de um desligamento deste modo: reaproveita e remove
    (est.SAIDA / ".criou_a_trava").write_text("x", encoding="utf-8")
    with est.trava():
        pass
    assert not trava.exists()


def test_mudar_o_ano_refaz_o_prodes(pastas):
    pasta = est.SAIDA / "m2100001"
    dados = est.TRABALHO / "dados" / "m2100001"
    pasta.mkdir(parents=True)
    dados.mkdir(parents=True)
    arquivos = [pasta / "preparar.json", pasta / "estado.json", dados / "prodes_ponte.gpkg"]
    for a in arquivos:
        a.write_text("{}", encoding="utf-8")
    est.lote.gravar_json(pasta / "ano.json", {"ano": 2013})
    est.refazer_se_mudou_o_ano("2100001", 2013)
    assert all(a.exists() for a in arquivos)
    est.refazer_se_mudou_o_ano("2100001", 2020)
    assert not any(a.exists() for a in arquivos)


def test_config_leva_o_ano_do_municipio():
    assert "ano_imagem: 2020\n" in est.lote.texto_yaml("A", "2100001", 31983, "cerrado", 2020)
    assert "ano_imagem: 2013\n" in est.lote.texto_yaml("A", "2100001", 31983, "cerrado")


def test_resumo_com_bioma_escondido_nao_deixa_o_valor_sair_por_subtracao():
    muns = municipios(12)
    ok = [
        {**calculo_ok(m, "m", None), "ano_imagem": 2013, "ano_fonte": "legenda", "status": "ok",
         "preparar_s": 3.0, "preparar_pico_mb": 500.0, "bioma": "cerrado"}
        for m in muns.values()
    ]  # fmt: skip
    linha = "| Cerrado, ano lido |"
    todos = next(x for x in est.texto_publicavel(ok, 12, {}, 1.0).splitlines() if linha in x)
    assert "- | -" not in todos
    ok[0]["bioma"] = "pantanal"
    texto = est.texto_publicavel(ok, 12, {}, 1.0)
    assert "| Pantanal, ano lido |" not in texto and "por subtração" in texto
    assert next(x for x in texto.splitlines() if linha in x).endswith("| - | - |")
