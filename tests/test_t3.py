"""Correcoes T3 (reproducao em clone limpo): dados ausentes, janela pequena, caminhos, anonimato."""

import csv
import json
from pathlib import Path

import geopandas as gpd
import pytest

from inovacar.cli import _rel, _texto_concordancia, main
from inovacar.cruzamento import cruzar
from inovacar.mapa import mapa_html
from inovacar.relatorio import faixa_area, gerar_relatorio
from tests.conftest import CRS, EPSG


def test_dados_ausentes_mensagem_curta(tmp_path):
    raiz = tmp_path / "proj"
    (raiz / "config").mkdir(parents=True)
    cfg = raiz / "config" / "area.yaml"
    cfg.write_text(
        "nome: A\nepsg: 31983\nuf: MA\ncodigo_ibge: 2105922\n"
        "epocas:\n  validacao:\n    base: [2024-06-01, 2024-08-31]\n"
        "    final: [2025-06-01, 2025-08-31]\n",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as e:
        main(["mosaico", "--config", str(cfg), "--janela-km", "5"])
    msg = str(e.value)
    assert "faltam os dados de area" in msg and "python -m inovacar.fontes" in msg
    assert "2105922" in msg and "Traceback" not in msg


def test_concordancia_sem_metade_de_teste():
    rel = {"teste_resumo": None, "area_toda": {"geral": {"precisao": 0.9, "revocacao": 0.7,
                                                         "f1": 0.8}}}  # fmt: skip
    txt = _texto_concordancia(rel)
    assert "janela pequena: sem metade de validacao" in txt and "None" not in txt
    assert "precisao 0.9" in txt
    normal = _texto_concordancia({"teste_resumo": {"precisao": 1, "revocacao": 2, "f1": 3}})
    assert "AVISO" not in normal and "F1 3" in normal


def test_caminho_relativo_nao_expoe_pasta_de_usuario(tmp_path):
    raiz = tmp_path / "proj"
    assert _rel(raiz / "saidas" / "x" / "limiares.json", raiz) == "saidas/x/limiares.json"
    assert _rel(Path("C:/Users/fulano/outro/limiares.json"), raiz) == "limiares.json"


def test_n_imoveis_so_na_area_analisada(cenario):
    from shapely.geometry import box

    perda = gpd.GeoDataFrame(
        {"id_perda": [1], "area_ha": [16.0]}, geometry=[cenario["caixa"](20, 60, 20, 60)], crs=CRS
    )
    _, todos = cruzar(perda, cenario["imoveis"], EPSG)
    assert todos["n_imoveis_analisados"] == 3
    janela = cenario["caixa"](0, 100, 0, 100)  # toca A e B; C comeca na linha 120
    _, so_janela = cruzar(perda, cenario["imoveis"], EPSG, area_analisada=janela)
    assert so_janela["n_imoveis_analisados"] == 2
    longe = box(0, 0, 1, 1)
    _, nenhum = cruzar(perda, cenario["imoveis"], EPSG, area_analisada=longe)
    assert nenhum["n_imoveis_analisados"] == 0


@pytest.mark.parametrize(
    "ha,faixa", [(10, "<100"), (100, "100-500"), (499, "100-500"), (500, "500-1000"),
                 (1000, "500-1000"), (1001, ">1000"), ("x", "")],
)  # fmt: skip
def test_faixa_area(ha, faixa):
    assert faixa_area(ha) == faixa


def test_mapa_anonimo_sem_contorno_de_imovel(cenario, tmp_path):
    perda = gpd.GeoDataFrame(
        {"id_perda": [1], "area_ha": [16.0]}, geometry=[cenario["caixa"](20, 60, 20, 60)], crs=CRS
    )
    res, _ = cruzar(perda, cenario["imoveis"], EPSG)
    limite = gpd.read_file(cenario["pasta"] / "limite.gpkg")
    anon = mapa_html(limite, perda, res, tmp_path / "a.html", anonimizar=True).read_text(
        encoding="utf-8"
    )
    assert "Imoveis com perda" not in anon and "Imovel, prioridade" not in anon
    assert "perda_pct" not in anon and "Perda detectada" in anon
    interno = mapa_html(limite, perda, res, tmp_path / "i.html", anonimizar=False).read_text(
        encoding="utf-8"
    )
    assert "Imoveis com perda" in interno


def test_relatorio_e_csv_anonimos_sem_area_nem_percentual(tmp_path):
    cab = ["ordem", "cod_imovel", "area_imovel_ha", "perda_ha", "perda_pct", "prioridade"]
    with open(tmp_path / "imoveis_prioridade.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cab)
        w.writerow([1, "MA-111-AAA", 1234.567, 10, 0.81, "alta"])
        w.writerow([2, "MA-222-BBB", 80.123, 2, 2.5, "media"])
    (tmp_path / "mapa.png").write_bytes(b"\x89PNG-COM-IMOVEIS")
    (tmp_path / "mapa_anonimo.png").write_bytes(b"\x89PNG-ANONIMO")
    h = gerar_relatorio(tmp_path, "X", "e", "b", anonimizar=True).read_text(encoding="utf-8")
    saida = (tmp_path / "imoveis_prioridade_anonimizado.csv").read_text(encoding="utf-8")
    for texto in (h, saida):
        assert "1234" not in texto and "80.123" not in texto and "MA-111" not in texto
        assert "area_imovel_ha" not in texto and "perda_pct" not in texto
    assert ">1000" in saida and "<100" in saida
    assert "reduz, mas nao elimina" in h
    import base64

    assert base64.b64encode(b"\x89PNG-ANONIMO").decode() in h
    assert base64.b64encode(b"\x89PNG-COM-IMOVEIS").decode() not in h
    assert json.loads("{}") == {}
