"""Protecao contra arquivos de outro municipio, epsg em graus e campos faltando (sem rede)."""

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

from inovacar import configuracao, fontes
from inovacar import ponte_esquema as pe
from inovacar.cli import main
from inovacar.ponte_area import conferir_area
from tests import ponte_dados as pdd

RAIZ = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("preparar_ponte", RAIZ / "scripts/preparar_ponte.py")
prep = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prep)

# caminhos explicitos e compartilhados, como no YAML copiado de outro municipio
YAML = """\
nome: Area
uf: MA
codigo_ibge: {codigo}
epsg: 31983
bioma: cerrado
dados:
  limite: dados/sintetica/limite.gpkg
  prodes: dados/sintetica/prodes.gpkg
base_referencia:
  origem: fbds
  arquivo: dados/base_referencia/sintetica.gpkg
  ano_imagem: 2020
  prodes: dados/sintetica/prodes.gpkg
"""


@pytest.fixture(autouse=True)
def sem_rede(monkeypatch):
    def proibido(*a, **k):
        raise AssertionError("não devia baixar")

    for nome in ("baixar_limite", "baixar_prodes", "_paginar_wfs", "sessao_http"):
        monkeypatch.setattr(fontes, nome, proibido)
    monkeypatch.setattr(prep, "baixar_fbds", proibido)


@pytest.fixture
def proj(tmp_path):
    p = pdd.criar_projeto(tmp_path)
    p["config"].write_text(YAML.format(codigo=2100001), encoding="utf-8")
    limite = pdd.limite().assign(codigo_ibge=2100001)
    limite.to_file(p["limite"], driver="GPKG")
    p["radar"].unlink()  # este YAML nao tem epocas do radar
    return p


def copia(proj, texto=None, nome="outro"):
    arq = proj["config"].with_name(f"{nome}.yaml")
    arq.write_text(texto or YAML.format(codigo=2100002), encoding="utf-8")
    return arq


def arvore(raiz: Path) -> dict:
    return {p: pe.sha256_arquivo(p) for p in raiz.rglob("*") if p.is_file()}


def conferir(config, **opcoes):
    cfg = configuracao.carregar(config)
    conferir_area(config, cfg, pe.ler_config_ponte(config, raiz=cfg.raiz), **opcoes)


@pytest.mark.parametrize("comando", ["preparar", "propor"])
def test_yaml_copiado_para_outro_municipio_para_sem_gravar(proj, capsys, comando):
    outro = copia(proj)
    antes = arvore(proj["raiz"])
    if comando == "preparar":
        codigo = prep.main(["--config", str(outro)])
    else:
        codigo = main(["ponte", "propor", "--config", str(outro)])
    erro = capsys.readouterr().err
    assert codigo == 1 and "é do município 2100001" in erro and "2100002" in erro
    assert arvore(proj["raiz"]) == antes


def test_original_continua_passando_com_a_copia_na_pasta(proj):
    copia(proj)
    conferir(proj["config"])
    assert main(["ponte", "propor", "--config", str(proj["config"])]) == 0


def test_base_compartilhada_sem_limite_para_antes_de_baixar(proj, capsys):
    """So o limite foi trocado na copia: a base e o PRODES ainda sao do outro."""
    original = proj["config"].rename(proj["config"].with_name("sintetica.yaml"))
    assert original.exists()
    texto = YAML.format(codigo=2100002).replace("sintetica/limite", "outro/limite")
    assert prep.main(["--config", str(copia(proj, texto))]) == 1
    assert "arquivo de sintetica.yaml" in capsys.readouterr().err
    assert not (proj["raiz"] / "dados" / "outro").exists()


def test_base_de_outro_lugar_nao_cabe_no_limite(proj, capsys):
    longe = pdd.limite().assign(codigo_ibge=2100001)
    longe.geometry = longe.geometry.translate(50_000, 0)
    longe.to_file(proj["limite"], driver="GPKG")
    assert main(["ponte", "propor", "--config", str(proj["config"])]) == 1
    assert "cai fora dele" in capsys.readouterr().err
    assert not proj["pasta"].exists()
    # quem passa a propria base nao e conferido por ela
    conferir(proj["config"], base_do_usuario=True)


def test_base_maior_que_o_municipio_e_aceita(proj):
    pequeno = pdd.limite().assign(codigo_ibge=2100001)
    pequeno.geometry = [pdd.caixa(500, 500, 900, 900)]
    pequeno.to_file(proj["limite"], driver="GPKG")
    conferir(proj["config"])


def test_propria_base_pela_linha_de_comando(proj):
    minha = proj["raiz"] / "minha.gpkg"
    shutil.copyfile(proj["base"], minha)
    assert main(["ponte", "propor", "--config", str(proj["config"]), "--base", str(minha)]) == 0


@pytest.mark.parametrize(
    "valor, trecho",
    [("4674", "não é uma projeção em metros"), ("4326", "não é uma projeção em metros"),
     ("2263", "não é uma projeção em metros"), ("999999", "epsg inválido"),
     ("abc", "epsg inválido"), ("", "Falta o campo epsg")],
)  # fmt: skip
def test_epsg_precisa_ser_projecao_em_metros(proj, capsys, valor, trecho):
    texto = proj["config"].read_text(encoding="utf-8").replace("epsg: 31983", f"epsg: {valor}")
    proj["config"].write_text(texto, encoding="utf-8")
    for codigo in (
        main(["ponte", "propor", "--config", str(proj["config"])]),
        prep.main(["--config", str(proj["config"])]),
    ):
        assert codigo == 1
    erro = capsys.readouterr().err
    assert trecho in erro and "31983" in erro and "Traceback" not in erro
    assert not proj["pasta"].exists()


@pytest.mark.parametrize("campo", ["nome", "uf", "codigo_ibge", "bioma", "epsg"])
def test_campo_faltando_para_antes_de_baixar(proj, capsys, campo):
    linhas = proj["config"].read_text(encoding="utf-8").splitlines()
    linhas = [s for s in linhas if not s.startswith(f"{campo}:")]
    proj["config"].write_text("\n".join(linhas), encoding="utf-8")
    proj["limite"].unlink()
    assert prep.main(["--config", str(proj["config"])]) == 1
    erro = capsys.readouterr().err
    assert campo in erro and "KeyError" not in erro


def test_bioma_desconhecido(proj, capsys):
    texto = proj["config"].read_text(encoding="utf-8").replace("bioma: cerrado", "bioma: mangue")
    proj["config"].write_text(texto, encoding="utf-8")
    assert prep.main(["--config", str(proj["config"])]) == 1
    assert "bioma desconhecido" in capsys.readouterr().err


def test_modelo_vazio_explica_e_nao_atrapalha(proj, capsys):
    modelo = proj["config"].with_name("modelo_ponte.yaml")
    shutil.copyfile(RAIZ / "config" / "modelo_ponte.yaml", modelo)
    conferir(proj["config"])
    assert prep.main(["--config", str(modelo)]) == 1
    assert "Falta" in capsys.readouterr().err


def test_modelo_preenchido_usa_o_nome_do_arquivo(tmp_path):
    texto = (RAIZ / "config" / "modelo_ponte.yaml").read_text(encoding="utf-8")
    assert "dados/" not in "".join(s for s in texto.splitlines() if not s.startswith("#"))
    campos = {"nome": "Cidade Inventada", "uf": "MA", "codigo_ibge": "2100001", "epsg": "31983",
              "bioma": "cerrado", "  ano_imagem": "2013"}  # fmt: skip
    for campo, valor in campos.items():
        texto = texto.replace(f"\n{campo}:\n", f"\n{campo}: {valor}\n")
    arq = tmp_path / "config" / "inventada.yaml"
    arq.parent.mkdir()
    arq.write_text(texto, encoding="utf-8")
    cfg = configuracao.carregar(arq)
    ponte = pe.ler_config_ponte(arq, raiz=cfg.raiz)
    raiz = tmp_path.resolve()
    assert cfg.limite == raiz / "dados/inventada/limite.gpkg"
    assert ponte["arquivo"] == raiz / "dados/base_referencia/inventada.gpkg"
    assert ponte["prodes"] == raiz / "dados/inventada/prodes_ponte.gpkg"
    assert ponte["ano_imagem"] == 2013


def test_propor_mostra_o_prodes_consolidado(proj, capsys):
    spec = importlib.util.spec_from_file_location("lote_ponte", RAIZ / "scripts/lote_ponte.py")
    lote = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lote)
    assert main(["ponte", "propor", "--config", str(proj["config"])]) == 0
    saida = capsys.readouterr().out
    g = pe.ler_proposta(proj["pasta"])
    texto = (proj["pasta"] / pe.ARQ_MEDIDAS).read_text(encoding="utf-8")
    veg = json.loads(texto)["proposta"]["vegetacao_mapa_ha"]
    medida = lote.medir_perda(zip(g["fonte_principal"], g["ano"], g["area_ha"], strict=True), veg)
    linha = next(s for s in saida.splitlines() if s.startswith("Só o PRODES consolidado"))
    esperado = f"{medida['perda_ha']:.2f}".replace(".", ",")
    pct = f"{medida['perda_pct']:.2f}".replace(".", ",")
    assert "de 2021 a 2025" in linha and f"{esperado} ha, {pct}%" in linha
