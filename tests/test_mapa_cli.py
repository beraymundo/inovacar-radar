import json

import geopandas as gpd
import pytest

from inovacar.cli import main
from inovacar.cruzamento import cruzar
from inovacar.mapa import figura_png, mapa_html
from tests.conftest import CRS, EPSG


def test_mapa_html_e_png(cenario, tmp_path):
    perda = gpd.GeoDataFrame(
        {"id_perda": [1], "area_ha": [16.0]}, geometry=[cenario["caixa"](20, 60, 20, 60)], crs=CRS
    )
    res, _ = cruzar(perda, cenario["imoveis"], EPSG)
    limite = gpd.read_file(cenario["pasta"] / "limite.gpkg")
    html = mapa_html(limite, perda, res, tmp_path / "m.html")
    png = figura_png(limite, perda, res, tmp_path / "m.png")
    texto = html.read_text(encoding="utf-8")
    assert "Perda detectada" in texto
    assert '"A"' not in texto  # nao expoe codigo do imovel
    assert png.stat().st_size > 1000


def test_cli_sem_argumentos():
    assert main([]) == 0


def test_cli_ponta_a_ponta_offline(cenario, tmp_path):
    p = cenario["pasta"]
    raiz = tmp_path / "proj"
    (raiz / "config").mkdir(parents=True)
    saida = raiz / "saidas" / "teste" / "validacao"
    saida.mkdir(parents=True)
    for f in ("mosaico_base.tif", "mosaico_final.tif"):
        (saida / f).write_bytes((p / f).read_bytes())
    cfg = raiz / "config" / "teste.yaml"
    cfg.write_text(
        f"""
nome: teste
epsg: {EPSG}
caminhos:
  limite: {(p / "limite.gpkg").as_posix()}
  imoveis: {(p / "imoveis.gpkg").as_posix()}
  prodes: {(p / "prodes.gpkg").as_posix()}
  cobertura: {(p / "cobertura.tif").as_posix()}
epocas:
  validacao:
    base: [2024-06-01, 2024-08-31]
    final: [2025-06-01, 2025-08-31]
cobertura:
  fonte: Cobertura sintetica de teste
classes_vegetacao_nativa: [3]
prodes_ano: 2025
""",
        encoding="utf-8",
    )
    # caminhos absolutos: Path(raiz) / absoluto = absoluto
    base = ["--config", str(cfg), "--epoca", "validacao"]
    assert main(["acuracia", *base, "--bloco-m", "500"]) == 0
    assert (saida / "limiares.json").exists()
    assert main(["detectar", *base]) == 0
    assert main(["cruzar", *base]) == 0
    assert main(["mapa", *base]) == 0
    assert main(["base", *base]) == 0
    b = json.loads((saida / "base_atualizada.json").read_text(encoding="utf-8"))
    assert (saida / "base_atualizada.tif").exists() and b["vegetacao_removida_ha"] > 0
    assert main(["relatorio", *base, "--anonimizar"]) == 0
    assert (saida / "relatorio_anonimo.html").exists()
    assert (saida / "imoveis_prioridade_anonimizado.csv").exists()
    resumo = json.loads((saida / "resumo.json").read_text(encoding="utf-8"))
    assert resumo["perda_total_ha"] == pytest.approx(17.0, abs=0.5)
    assert (saida / "imoveis_prioridade.csv").exists() and (saida / "mapa.html").exists()
    acc = json.loads((saida / "acuracia.json").read_text(encoding="utf-8"))
    assert acc["teste_resumo"]["f1"] > 0.9
    # 3: o resumo registra os limiares efetivamente usados (os calibrados), nao os padroes
    usados = json.loads((saida / "limiares_usados.json").read_text(encoding="utf-8"))
    assert resumo["limiares"]["queda_ndvi"] == usados["queda_ndvi"]
    calibrados = json.loads((saida / "limiares.json").read_text(encoding="utf-8"))
    assert usados["queda_ndvi"] == calibrados["queda_ndvi"]
    # 4: aplicar limiares de outra rodada sem recalibrar
    outro = tmp_path / "outro.json"
    outro.write_text(json.dumps({"queda_ndvi": 0.33, "ndvi_final_max": 0.5}), encoding="utf-8")
    (saida / "limiares.json").unlink()
    assert main(["detectar", *base, "--limiares", str(outro)]) == 0
    usados = json.loads((saida / "limiares_usados.json").read_text(encoding="utf-8"))
    assert usados["queda_ndvi"] == 0.33
    assert main(["acuracia", *base, "--limiares", str(outro)]) == 0
    assert (saida / "acuracia_sem_recalibrar.json").exists()
    assert not (saida / "limiares.json").exists()  # nao recalibrou


def _cfg_teste(cenario, tmp_path):
    p = cenario["pasta"]
    raiz = tmp_path / "proj"
    (raiz / "config").mkdir(parents=True)
    saida = raiz / "saidas" / "teste" / "validacao"
    saida.mkdir(parents=True)
    for f in ("mosaico_base.tif", "mosaico_final.tif"):
        (saida / f).write_bytes((p / f).read_bytes())
    cfg = raiz / "config" / "teste.yaml"
    cfg.write_text(
        f"""
nome: teste
epsg: {EPSG}
caminhos:
  limite: {(p / "limite.gpkg").as_posix()}
  imoveis: {(p / "imoveis.gpkg").as_posix()}
  prodes: {(p / "prodes.gpkg").as_posix()}
  cobertura: {(p / "cobertura.tif").as_posix()}
epocas:
  validacao:
    base: [2024-06-01, 2024-08-31]
    final: [2025-06-01, 2025-08-31]
cobertura:
  fonte: Cobertura sintetica de teste
classes_vegetacao_nativa: [3]
prodes_ano: 2025
""",
        encoding="utf-8",
    )
    return ["--config", str(cfg), "--epoca", "validacao"], saida


def test_cli_anonimo_nao_sobrescreve_e_atribuicao(cenario, tmp_path):
    base, saida = _cfg_teste(cenario, tmp_path)
    for cmd in ("acuracia", "detectar", "cruzar", "base"):
        extra = ["--bloco-m", "500"] if cmd == "acuracia" else []
        assert main([cmd, *base, *extra]) == 0
    assert main(["mapa", *base]) == 0
    assert main(["mapa", *base, "--anonimizar"]) == 0
    assert (saida / "mapa.html").exists() and (saida / "mapa_anonimo.html").exists()
    assert main(["relatorio", *base]) == 0
    assert main(["relatorio", *base, "--anonimizar"]) == 0
    assert (saida / "relatorio.html").exists() and (saida / "relatorio_anonimo.html").exists()
    assert "Apache 2.0" in (saida / "relatorio.html").read_text(encoding="utf-8")
    assert "Copernicus Sentinel" in (saida / "mapa.html").read_text(encoding="utf-8")


def test_cli_amostrar_e_acuracia_pontos(cenario, tmp_path):
    import pandas as pd

    base, saida = _cfg_teste(cenario, tmp_path)
    for cmd in ("acuracia", "detectar", "base"):
        extra = ["--bloco-m", "500"] if cmd == "acuracia" else []
        assert main([cmd, *base, *extra]) == 0
    assert main(["amostrar", *base, "--n-perda", "6", "--n-estavel", "4", "--n-outros", "3"]) == 0
    assert (saida / "estavel.tif").exists()
    csv = saida / "amostra" / "pontos.csv"
    tab = pd.read_csv(csv)
    assert len(tab) == 13 and (saida / "amostra" / "png" / "ponto_0001.png").exists()
    # rotula pelo estrato (perda = perda; resto = sem_perda)
    tab["rotulo"] = ["perda" if e == "perda" else "sem_perda" for e in tab["estrato"]]
    rot = tmp_path / "rotulos.csv"
    tab.to_csv(rot, index=False)
    assert main(["acuracia-pontos", *base, "--rotulos", str(rot)]) == 0
    assert (saida / "acuracia_pontos.json").exists()
