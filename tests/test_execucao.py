"""Testes do registro de execucao (offline)."""

import json
from argparse import Namespace
from pathlib import Path

import pytest

from inovacar import execucao as ex


def test_pico_memoria_positivo():
    m = ex.pico_memoria_mb()
    assert m is None or m > 0


def test_acumula_etapas_e_campos(tmp_path):
    (tmp_path / "mosaico_base.json").write_text('{"n_cenas_usadas": 7}', encoding="utf-8")
    (tmp_path / "rgb_final.json").write_text('{"n_cenas_usadas": 3}', encoding="utf-8")
    args = Namespace(janela_km=4.0, limiares=Path("a/b.json"))
    with ex.etapa("mosaico", tmp_path, args, 16.0):
        pass
    with ex.etapa("detectar", tmp_path, args, 16.0):
        pass
    dados = json.loads((tmp_path / "execucao.json").read_text(encoding="utf-8"))
    assert [e["etapa"] for e in dados["etapas"]] == ["mosaico", "detectar"]
    e = dados["etapas"][0]
    assert e["status"] == "ok" and e["duracao_s"] >= 0 and e["area_km2"] == 16.0
    assert e["n_cenas"] == {"mosaico_base": 7, "rgb_final": 3}
    assert e["argumentos"]["limiares"] == str(Path("a/b.json"))
    assert e["versao"] and {"inicio", "fim", "pico_memoria_mb", "commit"} <= set(e)


def test_erro_registra_e_propaga(tmp_path):
    with pytest.raises(RuntimeError), ex.etapa("cruzar", tmp_path):
        raise RuntimeError("falhou")
    dados = json.loads((tmp_path / "execucao.json").read_text(encoding="utf-8"))
    assert dados["etapas"][0]["status"] == "erro"


def test_arquivo_corrompido_nao_quebra(tmp_path):
    (tmp_path / "execucao.json").write_text("{lixo", encoding="utf-8")
    with ex.etapa("mapa", tmp_path):
        pass
    dados = json.loads((tmp_path / "execucao.json").read_text(encoding="utf-8"))
    assert len(dados["etapas"]) == 1


def test_commit_fora_de_repo(tmp_path):
    assert ex.commit_git(tmp_path) is None or isinstance(ex.commit_git(tmp_path), str)
