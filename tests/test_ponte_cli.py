"""Linha de comando da ponte, com os dados sinteticos (ver tests/ponte_dados.py)."""

import json
import sqlite3
import sys
from pathlib import Path

import pyogrio
import pytest

from inovacar import configuracao
from inovacar import ponte_esquema as pe
from inovacar.cli import main
from tests import ponte_dados as pdd

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def proj(tmp_path):
    return pdd.criar_projeto(tmp_path)


def ponte(proj, acao, *opcoes):
    return main(["ponte", acao, "--config", str(proj["config"]), *map(str, opcoes)])


def decidir(proj, nome, linhas):
    csv = proj["raiz"] / nome
    texto = [",".join(pe.CABECALHO_CSV)]
    texto += [f"{i},{s},{m},analista-1,," for i, s, m in linhas]
    csv.write_text("\n".join(texto) + "\n", encoding="utf-8-sig")
    return csv


def historico(proj):
    return json.loads((proj["pasta"] / pe.ARQ_HISTORICO).read_text(encoding="utf-8"))


def test_fluxo_completo(proj, capsys):
    pasta = proj["pasta"]
    assert ponte(proj, "propor") == 0
    ids = pe.ler_proposta(pasta)["id_mancha"].tolist()
    assert ponte(proj, "revisar") == 0
    assert (pasta / pe.ARQ_REVISAO).exists() and (pasta / pe.ARQ_DECISOES_MODELO).exists()
    csv = decidir(
        proj, "d.csv",
        [(ids[0], "aceita", ""), (ids[1], "aceita", ""), (ids[2], "recusada", "limite_errado")],
    )  # fmt: skip
    assert ponte(proj, "revisar", "--decisoes", csv) == 0

    assert ponte(proj, "aplicar", "--simular") == 0
    assert not (pasta / pe.DIR_VERSOES).exists()
    assert ponte(proj, "aplicar") == 0
    assert historico(proj)["versao_atual"] == "v0001"
    assert (pasta / pe.DIR_VERSOES / "v0001" / pe.ARQ_BASE_VERSAO).exists()
    capsys.readouterr()
    assert ponte(proj, "aplicar") == 0
    assert "Nada a aplicar" in capsys.readouterr().out
    assert ponte(proj, "desfazer") == 0
    assert "decisões continuam gravadas" in capsys.readouterr().out
    assert historico(proj)["versao_atual"] == "v0000"
    assert ponte(proj, "desfazer") == 1
    assert "Erro:" in capsys.readouterr().err

    etapas = json.loads((pasta / "execucao.json").read_text(encoding="utf-8"))["etapas"]
    assert [e["etapa"] for e in etapas][:3] == ["ponte propor", "ponte revisar", "ponte revisar"]
    assert etapas[-1]["status"] == "erro" and all(e["duracao_s"] >= 0 for e in etapas)
    medidas = json.loads((pasta / pe.ARQ_MEDIDAS).read_text(encoding="utf-8"))
    assert set(medidas["desempenho"]) == {
        "propor", "revisar_pagina", "revisar_importar", "aplicar_simular", "aplicar", "desfazer",
    }  # fmt: skip
    assert medidas["proposta"]["n_manchas"] == len(ids)
    assert medidas["aplicada"]["v0001"]["area_removida_ha"] > 0


def test_opcoes_pasta_e_erros(proj, tmp_path, capsys):
    outra = tmp_path / "ensaio"
    assert ponte(proj, "aplicar", "--pasta", outra) == 1
    assert "propor" in capsys.readouterr().err
    assert ponte(proj, "propor", "--pasta", outra, "--fontes", "PRODES", "--desde", "2025") == 0
    assert set(pe.ler_proposta(outra)["fonte_principal"]) == {"PRODES"}
    assert not proj["pasta"].exists()
    assert ponte(proj, "propor", "--pasta", outra) == 1
    assert "--atualizar" in capsys.readouterr().err
    assert main(["ponte", "propor", "--config", str(tmp_path / "nao.yaml")]) == 1
    with pytest.raises(SystemExit) as fim:
        ponte(proj, "propor", "--refazer", "--atualizar")
    assert fim.value.code == 2


def test_arquivo_aberto_em_outro_programa(proj, capsys, monkeypatch):
    assert ponte(proj, "propor") == 0
    antes = pe.sha256_arquivo(proj["pasta"] / pe.ARQ_PROPOSTA)
    trocar = pe.os.replace

    def negar(origem, destino):
        if str(destino).endswith(".gpkg"):
            raise PermissionError(13, "negado", str(destino))
        trocar(origem, destino)

    monkeypatch.setattr(pe.os, "replace", negar)
    capsys.readouterr()
    assert ponte(proj, "propor", "--refazer") == 1
    assert "QGIS" in capsys.readouterr().err
    assert pe.sha256_arquivo(proj["pasta"] / pe.ARQ_PROPOSTA) == antes
    assert not list(proj["pasta"].glob("*.tmp-*"))


def test_nada_a_aplicar_nao_sobrescreve_desempenho(proj, capsys, monkeypatch):
    pasta = proj["pasta"]
    assert ponte(proj, "propor") == 0
    ident = pe.ler_proposta(pasta)["id_mancha"].iloc[0]
    csv = decidir(proj, "d.csv", [(ident, "aceita", "")])
    assert ponte(proj, "revisar", "--decisoes", csv) == 0
    assert ponte(proj, "aplicar") == 0
    caminho = pasta / pe.ARQ_MEDIDAS
    medidas = json.loads(caminho.read_text(encoding="utf-8"))
    for chave in ("aplicar", "revisar_importar"):
        medidas["desempenho"][chave]["duracao_s"] = 999
    pe.gravar_json_atomico(caminho, medidas)
    assert ponte(proj, "aplicar") == 0  # nada a aplicar
    assert ponte(proj, "revisar", "--decisoes", csv) == 0  # nada muda
    assert ponte(proj, "revisar") == 0
    desempenho = json.loads(caminho.read_text(encoding="utf-8"))["desempenho"]
    assert desempenho["aplicar"]["duracao_s"] == desempenho["revisar_importar"]["duracao_s"] == 999

    # o validador que vier em "nada a aplicar" aparece na tela
    def falso(*a, **k):
        return {"nada_a_aplicar": True, "n_manchas": 1, "versao": "v0001",
                "validador": {"resultado": "nao_executado", "motivo": "teste"}}  # fmt: skip

    monkeypatch.setattr("inovacar.ponte_versoes.aplicar", falso)
    capsys.readouterr()
    assert ponte(proj, "aplicar") == 0
    assert "Validador oficial: nao executado (teste)" in capsys.readouterr().out


def test_proposta_travada_da_mensagem_clara(proj, capsys, monkeypatch):
    # o erro do driver e simulado em todo sistema: a trava real so barra a leitura no Windows
    def travada(*a, **k):
        raise pyogrio.errors.DataSourceError("sqlite3_exec failed: database is locked")

    assert ponte(proj, "propor") == 0
    monkeypatch.setattr("inovacar.ponte_revisao.gerar_pagina", travada)
    capsys.readouterr()
    assert ponte(proj, "revisar") == 1
    erro = capsys.readouterr().err
    assert "feche o arquivo" in erro and "locked" not in erro


@pytest.mark.skipif(sys.platform != "win32", reason="no Linux a leitura nao e barrada")
def test_proposta_travada_de_verdade_no_windows(proj, capsys):
    assert ponte(proj, "propor") == 0
    trava = sqlite3.connect(proj["pasta"] / pe.ARQ_PROPOSTA)
    try:
        trava.execute("BEGIN EXCLUSIVE")
        trava.execute("create table trava(a)")
        capsys.readouterr()
        assert ponte(proj, "revisar") == 1
        erro = capsys.readouterr().err
    finally:
        trava.rollback()
        trava.close()
    assert "feche o arquivo" in erro and "locked" not in erro


def test_ajuda(capsys):
    assert main([]) == 0
    assert "ponte" in capsys.readouterr().out
    assert main(["ponte"]) == 0
    saida = capsys.readouterr().out
    assert all(a in saida for a in ("propor", "revisar", "aplicar", "desfazer"))


@pytest.mark.parametrize("area, ano", [("lagoa_do_mato", 2013), ("santa_maria_de_jetiba", 2020)])
def test_yaml_das_areas(area, ano):
    arquivo = RAIZ / "config" / f"{area}.yaml"
    dados = pe.ler_config_ponte(arquivo)
    assert dados["ano_imagem"] == ano and dados["fonte"] and dados["licenca"] != "não encontrada"
    assert dados["arquivo"] == RAIZ / "dados" / "base_referencia" / f"{area}.gpkg"
    assert dados["prodes"] == RAIZ / "dados" / area / "prodes_ponte.gpkg"
    assert configuracao.carregar(arquivo).prodes == RAIZ / "dados" / area / "prodes.gpkg"


@pytest.mark.parametrize("quantas, frase", [(1, "1 mancha aceita."), (2, "2 manchas aceitas.")])
def test_contagem_das_aceitas_no_singular_e_no_plural(proj, capsys, quantas, frase):
    assert ponte(proj, "propor") == 0
    ids = pe.ler_proposta(proj["pasta"])["id_mancha"].tolist()[:quantas]
    csv = decidir(proj, "d.csv", [(i, "aceita", "") for i in ids])
    assert ponte(proj, "revisar", "--decisoes", csv) == 0
    capsys.readouterr()
    assert ponte(proj, "aplicar") == 0
    assert frase in capsys.readouterr().out
