"""scripts/lote_ponte.py, sem rede."""

import csv
import importlib.util
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("lote_ponte", RAIZ / "scripts/lote_ponte.py")
lote = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lote)


def test_sorteio_fixo_e_independe_da_ordem_de_entrada():
    codigos = [str(2100000 + i) for i in range(50)]
    assert lote.sortear(codigos) == lote.sortear(reversed(codigos))
    assert sorted(lote.sortear(codigos)) == codigos
    assert lote.sortear(codigos) != codigos


def test_universo_tira_controle_caatinga_e_sem_fbds():
    def m(codigo, bioma="cerrado", na_fbds=True):
        return {"codigo": codigo, "bioma": bioma, "na_fbds": na_fbds}

    lista = [m("1"), m(lote.CONTROLE), m("2", bioma=None), m("3", na_fbds=False), m("4")]
    assert lote.universo(lista) == ["1", "4"]


@pytest.mark.parametrize(
    "fracoes, esperado",
    [
        ({"cerrado": 0.9, "amazonia": 0.1}, "cerrado"),
        ({"cerrado": 0.3, "amazonia": 0.7}, "amazonia"),
        ({"cerrado": 0.2, "amazonia": 0.1}, None),
    ],
)
def test_bioma_predominante(fracoes, esperado):
    assert lote.bioma_predominante(fracoes) == esperado


def test_epsg_do_fuso():
    assert lote.epsg_utm_sul(-43.9) == 31983
    assert lote.epsg_utm_sul(-46.5) == 31983
    assert lote.epsg_utm_sul(-48.5) == 31982
    assert lote.epsg_utm_sul(-41.9) == 31984


def test_yaml_e_lido_pelo_projeto(tmp_path):
    from inovacar import ponte_esquema as pe
    from inovacar.configuracao import carregar

    arq = tmp_path / "config" / "m2100000.yaml"
    arq.parent.mkdir()
    arq.write_text(lote.texto_yaml("Olho d'Água", "2100000", 31983, "cerrado"), encoding="utf-8")
    cfg = carregar(arq)
    ponte = pe.ler_config_ponte(arq, raiz=cfg.raiz)
    assert cfg.nome == "Olho d'Água" and cfg.raiz == tmp_path.resolve()
    assert ponte["ano_imagem"] == 2013
    assert ponte["prodes"] == tmp_path.resolve() / "dados/m2100000/prodes_ponte.gpkg"


def test_yaml_leva_a_pasta_de_nome_antigo():
    for codigo, pasta in lote.PASTAS_OUTRO_NOME.items():
        assert f"  pasta_fbds: {pasta}\n" in lote.texto_yaml("Novo", codigo, 31983, "cerrado")
    assert "pasta_fbds" not in lote.texto_yaml("Outro", "2100000", 31983, "cerrado")


def test_medir_perda_so_prodes_ate_2025():
    linhas = [("PRODES", 2014, 10.0), ("PRODES", 2025, 5.0), ("PRODES", 2026, 100.0),
              ("DETER", 2025, 50.0)]  # fmt: skip
    assert lote.medir_perda(linhas, 150.0) == {
        "perda_ha": 15.0, "n_manchas_perda": 2, "perda_pct": 10.0,
    }  # fmt: skip
    assert lote.medir_perda([], 0)["perda_pct"] is None


@pytest.mark.parametrize(
    "texto, tipo",
    [
        ("Falha ao acessar x: 403 Client Error: Forbidden", "bloqueio"),
        ("429 Too Many Requests", "bloqueio"),
        ("Não consegui baixar https://geo.fbds.org.br/MA/X (404 Client Error)", "sem_dado"),
        ("Falha ao acessar https://servicodados.ibge.gov.br: 404 Client Error", "falha"),
        ("Erro: Classes do mapa sem camada definida: ['x']", "falha"),
        ("2025 403 ha", "falha"),
    ],
)
def test_classificar_erro(texto, tipo):
    assert lote.classificar_erro(texto) == tipo


def test_resumir():
    assert lote.resumir([1, 3, None, "", 8]) == {
        "n": 3, "mediana": 3.0, "minimo": 1.0, "maximo": 8.0, "total": 12.0,
    }  # fmt: skip
    assert lote.resumir([None]) is None


def dados_falsos(n=20):
    codigos = [str(2100000 + i) for i in range(n)]
    return {
        "ordem": codigos,
        "municipios": {c: {"codigo": c, "nome": f"n{c}", "bioma": "cerrado"} for c in codigos},
    }


def test_lote_continua_na_falha_pula_sem_dado_e_retoma(tmp_path, monkeypatch):
    monkeypatch.setattr(lote, "TRABALHO", tmp_path / "trabalho")
    dados = dados_falsos()
    chamados = []

    def processar(info, rotulo):
        chamados.append(rotulo)
        if rotulo == "A2":
            raise RuntimeError("quebrou")
        status = "sem_dado" if rotulo == "A3" else "ok"
        return {"rotulo": rotulo, "codigo": info["codigo"], "status": status, "perda_pct": 1.0}

    saida = tmp_path / "saida"
    lote.lote(dados, 2, False, processar, pausa_s=0, saida=saida)
    assert chamados == ["A1", "A2"]
    r = lote.lote(dados, None, False, processar, pausa_s=0, saida=saida)
    assert chamados == [f"A{i}" for i in range(1, 14)]  # sem repetir; A13 no lugar de A3
    assert len(r) == 12 and [e["status"] for e in r].count("falha") == 1
    with open(saida / "resumo.csv", encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    assert [x["rotulo"] for x in linhas][:3] == ["A1", "A2", "A4"]
    assert "quebrou" in linhas[1]["causa"]
    chamados.clear()
    lote.lote(dados, None, True, processar, pausa_s=0, saida=saida)
    assert chamados == ["A2"]


def test_bloqueio_para_o_lote(tmp_path, monkeypatch):
    monkeypatch.setattr(lote, "TRABALHO", tmp_path / "trabalho")

    def processar(info, rotulo):
        raise lote.Bloqueio("403")

    with pytest.raises(lote.Bloqueio):
        lote.lote(dados_falsos(), None, False, processar, pausa_s=0, saida=tmp_path / "s")


def test_trava_so_remove_a_propria(tmp_path, monkeypatch):
    monkeypatch.setattr(lote, "TRAVA", tmp_path / ".trava_pesado")
    (tmp_path / ".trava_pesado").mkdir()
    with pytest.raises(SystemExit):
        with lote.trava():
            pass
    assert (tmp_path / ".trava_pesado").exists()
    (tmp_path / ".trava_pesado").rmdir()
    with lote.trava():
        assert (tmp_path / ".trava_pesado").exists()
    assert not (tmp_path / ".trava_pesado").exists()


def test_tem_pasta_ignora_pontuacao_e_nome_anterior():
    pastas = {"APICUM_ACU", "GOVERNADOR_EDISON_LOBAO"}
    assert lote.tem_pasta("2100832", "APICUM-ACU", pastas)
    assert lote.tem_pasta("2104552", "RIBEIRAOZINHO_DO_MARANHAO", pastas)
    assert not lote.tem_pasta("2100000", "OUTRO", pastas)


def test_seis_biomas_com_camada_do_prodes_e_do_limite():
    from inovacar import fontes

    assert set(lote.BIOMAS) == set(lote.CAMADA_BIOMA) == set(fontes.BIOMA_PRODES)
    for bioma, (ws, camada) in lote.CAMADA_BIOMA.items():
        assert fontes.BIOMA_PRODES[bioma] == ws and camada.startswith(f"{ws}:")


def test_segundo_bioma():
    info = {"bioma": "caatinga", "fracao_caatinga": 0.6, "fracao_cerrado": 0.3,
            "fracao_mata_atlantica": 0.1}  # fmt: skip
    assert lote.segundo_bioma(info) == ("cerrado", 0.3)
    # lista gravada antes dos seis biomas: so as duas fracoes antigas
    antigo = {"bioma": "cerrado", "fracao_cerrado": 0.98, "fracao_amazonia": 0.02}
    assert lote.segundo_bioma(antigo) == ("amazonia", 0.02)
