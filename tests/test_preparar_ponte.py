"""scripts/preparar_ponte.py, sem rede."""

import importlib.util
from pathlib import Path

import geopandas as gpd
import pytest
import requests

from inovacar import fontes
from inovacar import ponte_esquema as pe
from tests import ponte_dados as pdd

RAIZ = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("preparar_ponte", RAIZ / "scripts/preparar_ponte.py")
prep = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prep)


def mapa_fbds(pasta: Path, classes=("Formação florestal", "Área antropizada", "Água")) -> Path:
    geoms = [pdd.caixa(0, 0, 2000, 3500), pdd.caixa(2000, 0, 3000, 3000), pdd.caixa(0, 0, 9, 9)]
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / "uso.shp"
    gpd.GeoDataFrame({"CLASSE_USO": list(classes)}, geometry=geoms, crs=pdd.CRS).to_file(
        caminho, encoding="utf-8"
    )
    return caminho


def limite(pasta: Path) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    pdd.limite().to_file(pasta / "limite.gpkg", driver="GPKG")
    return pasta / "limite.gpkg"


def test_pasta_fbds():
    assert prep.pasta_fbds("Santa Maria de Jetibá") == "SANTA_MARIA_DE_JETIBA"
    assert prep.pasta_fbds("Lagoa do Mato") == "LAGOA_DO_MATO"
    assert prep.pasta_fbds("Apicum-Açu") == "APICUM_ACU"
    assert prep.pasta_fbds("Olho d'Água das Cunhãs") == "OLHO_DAGUA_DAS_CUNHAS"


def test_deter_sem_alerta_nao_para(tmp_path, monkeypatch):
    monkeypatch.setattr(fontes, "_paginar_wfs", lambda *a, **k: [])
    destino = tmp_path / "deter.gpkg"
    assert prep.baixar_deter(limite(tmp_path), "2024-08-01", destino, pdd.EPSG, object()) == 0
    assert not destino.exists()


def test_gerar_base_classifica_e_recorta(tmp_path):
    destino = tmp_path / "base.gpkg"
    contagem = prep.gerar_base(mapa_fbds(tmp_path), "fbds", limite(tmp_path), destino)
    assert contagem == {pe.CAMADA_VEGETACAO: 1, pe.CAMADA_ANTROPIZADA: 1}
    veg = gpd.read_file(destino, layer=pe.CAMADA_VEGETACAO)
    assert veg.crs == pe.CRS_PONTE and veg.is_valid.all()
    # recortado ao municipio (3000 m de altura, o mapa vai a 3500)
    assert veg.to_crs(pdd.EPSG).area.sum() == pytest.approx(6e6, rel=1e-4)


def test_cobertura_do_mapa(tmp_path):
    lim = limite(tmp_path)
    inteiro = gpd.read_file(lim).to_crs(pdd.EPSG).union_all().area
    # o que passa do limite nao conta: 2000 x 3000 + 1000 x 3000, mais o quadrado de agua
    esperado = (2000 * 3000 + 1000 * 3000 + 81) / inteiro
    assert prep.cobertura_do_mapa(mapa_fbds(tmp_path), lim, pdd.EPSG) == pytest.approx(
        esperado, rel=1e-3
    )


def test_classe_desconhecida_para(tmp_path):
    mapa = mapa_fbds(tmp_path, ("Formação florestal", "Área antropizada", "Nuvem"))
    with pytest.raises(ValueError, match="nuvem"):
        prep.gerar_base(mapa, "fbds", limite(tmp_path), tmp_path / "base.gpkg")
    assert not (tmp_path / "base.gpkg").exists()


class Resposta:
    def __init__(self, erro=None, tipo="application/octet-stream"):
        self.erro, self.headers, self.content = erro, {"content-type": tipo}, b"x"
        self.status_code = int(erro or 200)

    def raise_for_status(self):
        if self.erro:
            raise requests.HTTPError(self.erro, response=self)


class Sessao:
    def __init__(self, resposta):
        self.resposta, self.urls = resposta, []

    def get(self, url, **_):
        self.urls.append(url)
        return self.resposta


def test_fbds_baixa_e_nao_sobrescreve(tmp_path):
    (tmp_path / "MA_2105922_USO.shp").write_bytes(b"meu")
    sessao = Sessao(Resposta())
    shp = prep.baixar_fbds("MA", "Lagoa do Mato", "2105922", tmp_path, sessao=sessao)
    assert shp.read_bytes() == b"meu" and len(sessao.urls) == 4
    assert sessao.urls[0] == ("https://geo.fbds.org.br/MA/LAGOA_DO_MATO/USO/MA_2105922_USO.shx")


@pytest.mark.parametrize("resposta", [Resposta("403"), Resposta(tipo="text/html")])
def test_fbds_recusa_pede_download_manual(tmp_path, resposta):
    sessao = Sessao(resposta)
    with pytest.raises(fontes.FonteIndisponivel, match="Baixe à mão"):
        prep.baixar_fbds("MA", "Lagoa do Mato", "2105922", tmp_path, sessao=sessao)
    assert len(sessao.urls) == 1 and not list(tmp_path.iterdir())  # sem insistir


@pytest.mark.parametrize("existe_maiuscula", [True, False])
def test_fbds_cpg_em_maiusculas_ou_ausente(tmp_path, existe_maiuscula):
    class SessaoCpg(Sessao):
        def get(self, url, **_):
            self.urls.append(url)
            falta = url.endswith(".cpg") or (url.endswith(".CPG") and not existe_maiuscula)
            return Resposta("404" if falta else None)

    shp = prep.baixar_fbds("TO", "Cidade", "1700001", tmp_path, sessao=SessaoCpg(None))
    assert shp.exists() and shp.with_suffix(".cpg").exists() == existe_maiuscula


def test_fbds_cpg_com_o_site_fora_do_ar_para(tmp_path):
    class SessaoCpg(Sessao):
        def get(self, url, **_):
            return Resposta("503" if url.endswith(".cpg") else None)

    with pytest.raises(fontes.FonteIndisponivel):
        prep.baixar_fbds("TO", "Cidade", "1700001", tmp_path, sessao=SessaoCpg(None))


def test_fbds_com_a_pasta_de_nome_antigo(tmp_path):
    sessao = Sessao(Resposta("404"))
    with pytest.raises(fontes.FonteIndisponivel):
        prep.baixar_fbds("MA", "Nome Novo", "2100001", tmp_path, sessao=sessao,
                         pasta_site="NOME_ANTIGO")  # fmt: skip
    assert "/MA/NOME_ANTIGO/USO/" in sessao.urls[0]


def test_preparar_faz_so_o_que_falta(tmp_path, monkeypatch):
    proj = pdd.criar_projeto(tmp_path)
    texto = proj["config"].read_text(encoding="utf-8")
    texto += "  origem: fbds\n  deter_desde: 2024-08-01\nbioma: cerrado\n"
    proj["config"].write_text(texto, encoding="utf-8")

    def proibido(*a, **k):
        raise AssertionError("não devia baixar")

    for nome in ("baixar_limite", "baixar_ijsn_uso_solo", "_paginar_wfs"):
        monkeypatch.setattr(fontes, nome, proibido)
    pedidos = []

    def falso_prodes(bioma, bbox, saida, sessao=None, ano_minimo=None):
        pedidos.append((bioma, ano_minimo))
        pdd.prodes().to_file(saida, layer="prodes", driver="GPKG")

    monkeypatch.setattr(fontes, "baixar_prodes", falso_prodes)
    antes = pe.sha256_arquivo(proj["base"])
    saida = prep.preparar(proj["config"], avisar=lambda _: None)
    assert pe.sha256_arquivo(proj["base"]) == antes
    assert pedidos == [("cerrado", 2021)] and saida["prodes"].exists()


def _com_segundo_bioma(tmp_path, segundo):
    proj = pdd.criar_projeto(tmp_path)
    texto = proj["config"].read_text(encoding="utf-8")
    texto += f"  origem: fbds\nbioma: cerrado\nsegundo_bioma: {segundo}\n"
    proj["config"].write_text(texto, encoding="utf-8")
    return proj


def test_municipio_de_divisa_junta_o_prodes_dos_dois_biomas(tmp_path, monkeypatch):
    proj = _com_segundo_bioma(tmp_path, "caatinga")
    todas = pdd.prodes()
    metade = {"cerrado": todas.iloc[:1], "caatinga": todas.iloc[1:]}

    def falso(bioma, bbox, saida, sessao, ano_minimo):
        metade[bioma].to_file(saida, layer="prodes", driver="GPKG")

    monkeypatch.setattr(fontes, "baixar_prodes", falso)
    saida = prep.preparar(proj["config"], avisar=lambda _: None)
    assert len(gpd.read_file(saida["prodes"], layer="prodes")) == len(todas)
    avisos = []
    prep.preparar(proj["config"], avisar=avisos.append)
    assert any("só tem um bioma" in a for a in avisos)


def test_falha_no_segundo_bioma_nao_deixa_arquivo_pela_metade(tmp_path, monkeypatch):
    proj = _com_segundo_bioma(tmp_path, "caatinga")

    def falso(bioma, bbox, saida, sessao, ano_minimo):
        if bioma == "caatinga":
            raise fontes.FonteIndisponivel("fora do ar")
        pdd.prodes().to_file(saida, layer="prodes", driver="GPKG")

    monkeypatch.setattr(fontes, "baixar_prodes", falso)
    with pytest.raises(fontes.FonteIndisponivel):
        prep.preparar(proj["config"], avisar=lambda _: None)
    assert not list(tmp_path.rglob("prodes_ponte.gpkg"))


@pytest.mark.parametrize("segundo, trecho", [("savana", "desconhecido"), ("cerrado", "repete")])
def test_segundo_bioma_invalido(tmp_path, segundo, trecho):
    proj = _com_segundo_bioma(tmp_path, segundo)
    with pytest.raises(ValueError, match=trecho):
        prep.preparar(proj["config"], avisar=lambda _: None)


def test_deter_recorta_ao_municipio(tmp_path, monkeypatch):
    alertas = gpd.GeoDataFrame(
        {"classname": ["DESMATAMENTO_CR"] * 2, "view_date": ["2025-01-02Z", "2025-02-03"]},
        geometry=[pdd.caixa(2900, 0, 3100, 100), pdd.caixa(8000, 8000, 8100, 8100)],
        crs=pdd.CRS,
    ).to_crs(pe.CRS_PONTE)
    filtros = []

    def falso(sessao, url, camada, cql, *a):
        filtros.append(cql)
        return [alertas]

    monkeypatch.setattr(fontes, "_paginar_wfs", falso)
    n = prep.baixar_deter(limite(tmp_path), "2024-08-01", tmp_path / "deter.gpkg", pdd.EPSG)
    lido = gpd.read_file(tmp_path / "deter.gpkg")
    assert n == 1 and lido["ha"].iloc[0] == pytest.approx(1.0, rel=1e-3)
    assert lido["view_date"].iloc[0] == "2025-01-02"
    assert "st_multi" in filtros[0] and "view_date>='2024-08-01'" in filtros[0]


@pytest.mark.parametrize(
    "bioma, area", [("cerrado", "deter-cerrado-nb"), ("amazonia", "deter-amz")]
)
def test_deter_consulta_o_servico_do_bioma(tmp_path, monkeypatch, bioma, area):
    pedidos = []
    monkeypatch.setattr(
        fontes, "_paginar_wfs", lambda s, url, camada, cql, *a: pedidos.append((url, camada, cql))
    )
    destino = tmp_path / "deter.gpkg"
    assert prep.baixar_deter(limite(tmp_path), "2024-08-01", destino, pdd.EPSG, None, bioma) == 0
    url, camada, cql = pedidos[0]
    assert f"/{area}/" in url and camada.startswith(f"{area}:")
    assert f"BBOX({prep.DETER[bioma][2]}," in cql


@pytest.mark.parametrize(
    "area, origem", [("lagoa_do_mato", "fbds"), ("santa_maria_de_jetiba", "ijsn")]
)
def test_yaml_das_areas_tem_origem(area, origem):
    texto = (RAIZ / "config" / f"{area}.yaml").read_text(encoding="utf-8")
    assert f"origem: {origem}" in texto
