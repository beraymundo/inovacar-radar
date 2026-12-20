"""Ponta a ponta offline: CLI inteira sobre rasters e poligonos sinteticos (sem busca STAC)."""

import json
import shutil
import time

import geopandas as gpd
import pandas as pd
import pytest

from inovacar.cli import main

CODIGOS = ["BR-XX-0000001-AAAA1111BBBB2222", "BR-XX-0000002-CCCC3333DDDD4444",
           "BR-XX-0000003-EEEE5555FFFF6666"]  # fmt: skip
YAML = """\
nome: Area Sintetica
uf: XX
codigo_ibge: 0000000
epsg: 31983
dados:
  limite: dados/area/limite.gpkg
  imoveis: dados/area/imoveis.gpkg
  prodes: dados/area/prodes.gpkg
  cobertura: dados/area/cobertura.tif
cobertura:
  fonte: Cobertura sintetica
  classes_nativas: [3]
epocas:
  validacao:
    antes: ["2024-06-01", "2024-08-31"]
    depois: ["2025-06-01", "2025-08-31"]
prodes:
  ano_referencia: 2025
"""


@pytest.fixture
def projeto(cenario):
    """Raiz com config/, dados/area/ e saidas/area/validacao/ (mosaicos ja prontos)."""
    p = cenario["pasta"]
    raiz = p / "raiz"
    (raiz / "config").mkdir(parents=True)
    dados = raiz / "dados" / "area"
    saida = raiz / "saidas" / "area" / "validacao"
    dados.mkdir(parents=True)
    saida.mkdir(parents=True)
    for nome in ("limite", "prodes"):
        shutil.copy(p / f"{nome}.gpkg", dados / f"{nome}.gpkg")
    shutil.copy(p / "cobertura.tif", dados / "cobertura.tif")
    for nome in ("mosaico_base", "mosaico_final"):
        shutil.copy(p / f"{nome}.tif", saida / f"{nome}.tif")
    im = cenario["imoveis"].copy()
    im["cod_imovel"] = CODIGOS
    im.to_file(dados / "imoveis.gpkg", driver="GPKG")
    (raiz / "config" / "area.yaml").write_text(YAML, encoding="utf-8")
    return raiz, saida


def _rodar(raiz, *comando):
    assert main([comando[0], "--config", str(raiz / "config" / "area.yaml"), *comando[1:]]) == 0


def test_cli_completa_offline(projeto):
    raiz, saida = projeto
    t0 = time.time()
    _rodar(raiz, "detectar", "--epoca", "validacao")
    _rodar(raiz, "acuracia", "--epoca", "validacao", "--bloco-m", "500")
    _rodar(raiz, "detectar", "--epoca", "validacao")  # de novo, ja com limiares calibrados
    _rodar(raiz, "cruzar")
    _rodar(raiz, "base")
    _rodar(raiz, "relatorio", "--anonimizar")
    _rodar(raiz, "mapa", "--anonimizar")
    assert time.time() - t0 < 60

    for nome in ("perda.gpkg", "perda.tif", "limiares.json", "limiares_usados.json",
                 "acuracia.json", "imoveis_prioridade.csv", "imoveis_prioridade.gpkg",
                 "resumo.json", "base_atualizada.tif", "base_atualizada.json",
                 "mapa_anonimo.html", "relatorio_anonimo.html", "mapa_anonimo.png"):  # fmt: skip
        assert (saida / nome).exists(), nome
    html_rel = [p for p in saida.glob("*.html") if p.name != "mapa_anonimo.html"]
    assert html_rel, "relatorio HTML nao gerado"

    # hectares: 16 ha (bloco 1) + ~1 ha (bloco 2); classe 21 nao conta. Tolerancia de 1 pixel
    # de borda (0,01 ha por pixel) mais a limpeza de ruido.
    perda = gpd.read_file(saida / "perda.gpkg")
    total = perda["area_ha"].sum()
    assert 16.0 <= total <= 17.5, total
    assert perda["area_ha"].max() == pytest.approx(16.0, abs=0.2)

    # o imovel A cobre o bloco de 16 ha inteiro e vem primeiro
    tab = pd.read_csv(saida / "imoveis_prioridade.csv")
    assert tab.iloc[0]["cod_imovel"] == CODIGOS[0]
    assert tab.iloc[0]["perda_ha"] == pytest.approx(16.0, abs=0.2)
    assert CODIGOS[2] not in set(tab["cod_imovel"])  # imovel C sem perda

    resumo = json.loads((saida / "resumo.json").read_text(encoding="utf-8"))
    assert isinstance(resumo["limiares"], dict)
    assert resumo["limiares"]["queda_ndvi"] > 0
    assert "origem" in resumo["limiares"]
    usados = json.loads((saida / "limiares_usados.json").read_text(encoding="utf-8"))
    assert usados["origem"].startswith("calibrados")

    # anonimizacao: nenhum codigo de imovel em HTML, mapa nem CSV anonimizado
    produtos = [*saida.glob("*.html"), *saida.glob("*anonim*")]
    assert (saida / "imoveis_prioridade_anonimizado.csv").exists()
    assert (saida / "mapa_anonimo.html") in produtos
    for arq in produtos:
        texto = arq.read_text(encoding="utf-8", errors="ignore")
        for cod in CODIGOS:
            assert cod not in texto, (arq.name, cod)
        assert "AAAA1111" not in texto
