"""Testes de aplicar e desfazer (sem internet, dados sinteticos).

As checagens aqui sao calculadas pelo proprio teste, mais estritas que as do validador.
"""

import json
import os

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import pytest
import shapely
from shapely.geometry import MultiPolygon, Polygon

from inovacar import ponte_esquema as pe
from inovacar import ponte_versoes as pv
from tests import ponte_dados as dados

VEG, ANTR = pe.CAMADA_VEGETACAO, pe.CAMADA_ANTROPIZADA


def _linha(limites, ano=2025, fonte="PRODES", situacao="aceita"):
    geom = dados.caixa(*limites)
    return {
        "id_mancha": pe.id_mancha(fonte, ano, geom),
        "fonte_principal": fonte,
        "fontes": fonte,
        "n_fontes": 1,
        "ano": ano,
        "area_alerta_ha": geom.area / 1e4,
        "area_mancha_ha": geom.area / 1e4,
        "area_ha": geom.area / 1e4,
        "situacao": situacao,
        "geometry": geom,
    }


def _propor(pasta, *linhas):
    pe.gravar_proposta(pe.montar_proposta(list(linhas), crs=dados.CRS), pasta)


@pytest.fixture
def amb(tmp_path):
    base = dados.criar_base(tmp_path / "base.gpkg")
    return base, tmp_path / "ponte"


def _aplicar(base, pasta, **kw):
    return pv.aplicar(pasta, base, dados.EPSG, **kw)


def _camada(pasta, versao, nome):
    return gpd.read_file(pasta / "versoes" / versao / "base.gpkg", layer=nome)


def _hashes(pasta, versao):
    return pv._hashes_camadas(pasta / "versoes" / versao / "base.gpkg")


def _ha(geoms):
    return float(gpd.GeoSeries(list(geoms), crs=pe.CRS_PONTE).to_crs(dados.EPSG).area.sum()) / 1e4


def _historico(pasta):
    return json.loads((pasta / "historico.json").read_text(encoding="utf-8"))


def _estrito(gdf):
    g = np.array(gdf.geometry.values, dtype=object)
    assert gdf.crs == pe.CRS_PONTE
    assert (shapely.get_type_id(g) == 6).all()
    assert shapely.is_valid(g).all() and not shapely.has_z(g).any()
    assert not shapely.is_empty(g).any() and (shapely.area(g) > 0).all()
    assert shapely.is_simple(shapely.get_rings(shapely.get_parts(g))).all()
    assert not [c for c in gdf.columns if c.lower() == "classe"]


def _conferir_conservacao(pasta, versao):
    v0, v1 = _camada(pasta, "v0000", VEG), _camada(pasta, versao, VEG)
    a0, a1 = _camada(pasta, "v0000", ANTR), _camada(pasta, versao, ANTR)
    _estrito(v1)
    _estrito(a1)
    uv0, uv1 = v0.union_all(), v1.union_all()
    ua0, ua1 = a0.union_all(), a1.union_all()
    removido = uv0.difference(uv1)
    ref = max(removido.area, 1e-12)
    assert abs(uv0.area - uv1.area - removido.area) / ref < 1e-9
    assert uv1.difference(uv0).area / ref < 1e-9
    # o que saiu da vegetacao esta na area antropizada; nada alem disso entrou
    assert removido.difference(ua1).area / ref < 1e-9
    assert ua1.difference(ua0).difference(removido).area / ref < 1e-9
    # trecho novo nao se sobrepoe a vegetacao restante
    assert ua1.difference(ua0).intersection(uv1).area / ref < 1e-9


@pytest.mark.parametrize(
    "limites",
    [
        [(300, 300, 500, 500)],  # no meio: cria buraco
        [(0, 0, 300, 300)],  # na borda
        [(1000, 0, 2000, 3000)],  # cobre a feicao inteira
        [(50, 2650, 250, 2850)],  # sobre buraco existente
        [(900, 1000, 1100, 1200)],  # sobre duas feicoes vizinhas
        [(300, 300, 500, 500), (500, 300, 700, 500)],  # duas manchas encostadas
        [(300, 300, 600, 600), (500, 500, 700, 700)],  # sobrepostas: sem contar em dobro
    ],
)
def test_conservacao(amb, limites):
    base, pasta = amb
    _propor(pasta, *[_linha(c, ano=2022 + i) for i, c in enumerate(limites)])
    r = _aplicar(base, pasta)
    assert r["versao"] == "v0001" and r["n_manchas"] == len(limites)
    _conferir_conservacao(pasta, "v0001")
    veg0 = shapely.union_all(dados.vegetacao())
    esperado = shapely.union_all([dados.caixa(*c) for c in limites]).intersection(veg0).area / 1e4
    assert r["area_removida_ha"] == pytest.approx(esperado, rel=1e-4)
    assert r["area_acrescentada_ha"] == pytest.approx(esperado, rel=1e-4)
    assert r["sobreposicao_previa_ha"] == pytest.approx(0, abs=1e-6)
    antr = _camada(pasta, "v0001", ANTR)
    assert set(antr["ID_PONTE"].dropna()) == set(pe.ler_proposta(pasta)["id_mancha"])
    if limites == [(1000, 0, 2000, 3000)]:
        assert len(_camada(pasta, "v0001", VEG)) == 1


def test_nao_tocada_identica_atributos_e_area_ha(tmp_path):
    camadas = dados.camadas_base(False)
    veg, antr = camadas[VEG], camadas[ANTR]
    veg["nome_area"] = ["v1", "v2"]
    veg["codigo"] = [7, 8]
    veg["area_ha"] = [1.0, 2.0]
    antr["codigo"] = [3]
    antr["AREA_HA"] = [300.0]
    base = tmp_path / "base.gpkg"
    for nome, gdf in camadas.items():
        gdf.to_file(base, layer=nome, driver="GPKG")
    pasta = tmp_path / "ponte"
    _propor(pasta, _linha((300, 300, 500, 500)))
    _aplicar(base, pasta)
    v0, v1 = _camada(pasta, "v0000", VEG), _camada(pasta, "v0001", VEG)
    assert v1.geometry.iloc[1].wkb == v0.geometry.iloc[1].wkb
    assert list(v1["nome_area"]) == ["v1", "v2"] and list(v1["codigo"]) == [7, 8]
    assert v1["area_ha"].iloc[0] == pytest.approx(_ha([v1.geometry.iloc[0]]), rel=1e-5)
    assert v1["area_ha"].iloc[1] == 2.0
    a1 = _camada(pasta, "v0001", ANTR)
    assert a1["AREA_HA"].iloc[0] == 300.0
    assert a1["AREA_HA"].iloc[1] == pytest.approx(4.0, rel=1e-4)
    assert a1["codigo"].iloc[0] == 3 and pd.isna(a1["codigo"].iloc[1])
    info = pyogrio.read_info(pasta / "versoes" / "v0001" / "base.gpkg", layer=ANTR)
    tipos = dict(zip(info["fields"], info["dtypes"], strict=True))
    assert tipos["codigo"].startswith("int")
    assert pd.isna(a1["ID_PONTE"].iloc[0])


def test_antropizada_ja_sobreposta(tmp_path):
    camadas = dados.camadas_base(False)
    sobre = gpd.GeoDataFrame(
        geometry=[MultiPolygon([dados.caixa(400, 300, 600, 500)])], crs=dados.CRS
    ).to_crs(pe.CRS_PONTE)
    camadas[ANTR] = pd.concat([camadas[ANTR], sobre], ignore_index=True)
    base = tmp_path / "base.gpkg"
    for nome, gdf in camadas.items():
        gdf.to_file(base, layer=nome, driver="GPKG")
    pasta = tmp_path / "ponte"
    _propor(pasta, _linha((300, 300, 500, 500)))
    r = _aplicar(base, pasta)
    assert r["area_removida_ha"] == pytest.approx(4.0, rel=1e-4)
    assert r["sobreposicao_previa_ha"] == pytest.approx(2.0, rel=1e-4)
    assert r["area_acrescentada_ha"] == pytest.approx(2.0, rel=1e-4)
    a0, a1 = _camada(pasta, "v0000", ANTR), _camada(pasta, "v0001", ANTR)
    assert [g.wkb for g in a1.geometry[: len(a0)]] == [g.wkb for g in a0.geometry]


def test_entrada_fora_do_padrao(tmp_path):
    """CLASSE, Z, Polygon simples, geometria invalida, CRS metrico e nomes em minusculas."""
    laco = Polygon(  # gravata em x=1500..1700
        [(dados.X0 + x, dados.Y0 + y) for x, y in ((1500, 0), (1700, 200), (1700, 0), (1500, 200))]
    )
    veg = gpd.GeoDataFrame(
        {"CLASSE": [1, 2, 3]},
        geometry=[
            shapely.force_3d(dados.caixa(0, 0, 1000, 1000), 5.0),
            laco,
            dados.caixa(0, 2000, 500, 2500),
        ],
        crs=dados.CRS,
    )
    antr = gpd.GeoDataFrame(geometry=[dados.caixa(2000, 0, 3000, 1000)], crs=dados.CRS)
    base = tmp_path / "base.gpkg"
    veg.to_file(base, layer="vegetacao_atual", driver="GPKG")
    antr.to_file(base, layer="area_antropizada", driver="GPKG")
    sha = pe.sha256_arquivo(base)
    pasta = tmp_path / "ponte"
    _propor(pasta, _linha((100, 100, 300, 300)))
    r = _aplicar(base, pasta)
    assert pe.sha256_arquivo(base) == sha
    assert any("CLASSE" in a for a in r["avisos"])
    nomes = [n for n, _ in pyogrio.list_layers(pasta / "versoes" / "v0001" / "base.gpkg")]
    assert sorted(nomes) == ["area_antropizada", "vegetacao_atual"]
    for versao in ("v0000", "v0001"):
        _estrito(_camada(pasta, versao, "vegetacao_atual"))
        _estrito(_camada(pasta, versao, "area_antropizada"))
    manifesto = json.loads((pasta / "versoes/v0000/manifesto.json").read_text(encoding="utf-8"))
    info = manifesto["normalizacao"]["vegetacao_atual"]
    assert info["feicoes_mudadas"] == 3
    assert manifesto["base_original"]["sha256"] == sha


def test_base_completa_outras_camadas_iguais(amb):
    base, pasta = amb
    _propor(pasta, _linha((300, 300, 500, 500)))
    r = _aplicar(base, pasta)
    assert r["conjunto"] == "completo" and r["ausentes"] == []
    h0, h1 = _hashes(pasta, "v0000"), _hashes(pasta, "v0001")
    assert len(h1) == 10
    assert {n for n in h1 if h1[n] != h0[n]} == {VEG, ANTR}
    originais = pv._hashes_camadas(base)
    assert all(h1[n] == originais[n] for n in originais if n not in (VEG, ANTR))


def test_base_parcial_declarada(tmp_path):
    base = dados.criar_base(tmp_path / "base.gpkg", completa=False)
    pasta = tmp_path / "ponte"
    _propor(pasta, _linha((300, 300, 500, 500)))
    r = _aplicar(base, pasta)
    assert r["conjunto"] == "parcial"
    assert r["ausentes"] == ["AREA_CONSOLIDADA", "HIDROGRAFIA", "VEGETACAO_2008"]
    assert any("parcial" in a.lower() for a in r["avisos"])
    assert sorted(_hashes(pasta, "v0001")) == sorted([VEG, ANTR])


def test_sem_camada_da_ponte(tmp_path):
    base = tmp_path / "base.gpkg"
    dados.camadas_base(False)[VEG].to_file(base, layer=VEG, driver="GPKG")
    pasta = tmp_path / "ponte"
    _propor(pasta, _linha((300, 300, 500, 500)))
    with pytest.raises(ValueError, match=ANTR):
        _aplicar(base, pasta)
    assert not (pasta / "versoes").exists()


def test_nada_a_aplicar_e_uma_versao_so(amb):
    base, pasta = amb
    _propor(
        pasta,
        _linha((300, 300, 500, 500), situacao="pendente"),
        _linha((600, 600, 700, 700), situacao="recusada"),
    )
    assert _aplicar(base, pasta)["nada_a_aplicar"]
    assert not (pasta / "versoes").exists() and not (pasta / "historico.json").exists()
    _propor(pasta, _linha((300, 300, 500, 500)))
    assert _aplicar(base, pasta)["versao"] == "v0001"
    r = _aplicar(base, pasta)
    assert r["nada_a_aplicar"] and r["versao"] == "v0001"
    assert sorted(p.name for p in (pasta / "versoes").iterdir()) == ["v0000", "v0001"]
    assert [e["tipo"] for e in _historico(pasta)["eventos"]] == ["importar_base", "aplicar"]


def test_simular_nao_grava(amb):
    base, pasta = amb
    _propor(pasta, _linha((300, 300, 500, 500)))
    r = _aplicar(base, pasta, simular=True)
    assert r["simulado"] and r["area_removida_ha"] == pytest.approx(4.0, rel=1e-4)
    assert sorted(p.name for p in pasta.iterdir()) == ["proposta.gpkg"]


def test_recusar_e_reaplicar_igual_a_nunca_aceitar(tmp_path):
    base = dados.criar_base(tmp_path / "base.gpkg")
    a, b = (300, 300, 500, 500), (900, 1000, 1100, 1200)
    p1, p2 = tmp_path / "p1", tmp_path / "p2"
    _propor(p1, _linha(a), _linha(b, ano=2022))
    _aplicar(base, p1)
    _propor(p1, _linha(a), _linha(b, ano=2022, situacao="recusada"))
    assert _aplicar(base, p1)["versao"] == "v0002"
    _propor(p2, _linha(a), _linha(b, ano=2022, situacao="recusada"))
    _aplicar(base, p2)
    assert _hashes(p1, "v0002") == _hashes(p2, "v0001")
    # recusar tudo volta ao conteudo original, em versao nova
    _propor(p1, _linha(a, situacao="recusada"))
    assert _aplicar(base, p1)["versao"] == "v0003"
    h0, h3 = _hashes(p1, "v0000"), _hashes(p1, "v0003")
    assert h3 == h0


def test_desfazer_e_reaplicar(amb):
    base, pasta = amb
    a, b = (300, 300, 500, 500), (900, 1000, 1100, 1200)
    with pytest.raises(ValueError, match="nada a desfazer"):
        pv.desfazer(pasta)
    _propor(pasta, _linha(a))
    _aplicar(base, pasta)
    _propor(pasta, _linha(a), _linha(b, ano=2022))
    _aplicar(base, pasta)
    r = pv.desfazer(pasta)
    assert (r["de"], r["versao"]) == ("v0002", "v0001") and "recuse-a" in r["mensagem"]
    assert pe.ler_proposta(pasta)["situacao"].tolist() == ["aceita", "aceita"]
    r = _aplicar(base, pasta)
    assert r["versao"] == "v0003"
    assert _hashes(pasta, "v0003") == _hashes(pasta, "v0002")
    assert pv.desfazer(pasta)["versao"] == "v0001"
    assert pv.desfazer(pasta)["versao"] == "v0000"
    with pytest.raises(ValueError, match="base original"):
        pv.desfazer(pasta)
    assert pv.desfazer(pasta, para="v0002")["versao"] == "v0002"
    with pytest.raises(ValueError, match="desconhecida"):
        pv.desfazer(pasta, para="v0099")
    assert (pasta / "versoes" / "v0003" / "base.gpkg").exists()
    assert _historico(pasta)["versao_atual"] == "v0002"


def test_versao_adulterada_barrada(amb):
    base, pasta = amb
    _propor(pasta, _linha((300, 300, 500, 500)))
    _aplicar(base, pasta)
    v0 = pasta / "versoes" / "v0000" / "base.gpkg"
    gpd.read_file(v0, layer=VEG).iloc[:1].to_file(v0, layer=VEG, driver="GPKG")
    antes = (pasta / "historico.json").read_bytes()
    with pytest.raises(ValueError, match="alterada"):
        pv.desfazer(pasta)
    _propor(pasta, _linha((600, 600, 700, 700)))
    with pytest.raises(ValueError, match="alterada"):
        _aplicar(base, pasta)
    assert (pasta / "historico.json").read_bytes() == antes


def test_base_de_entrada_mudou(amb):
    base, pasta = amb
    _propor(pasta, _linha((300, 300, 500, 500)))
    _aplicar(base, pasta)
    gpd.read_file(base, layer=VEG).iloc[:1].to_file(base, layer=VEG, driver="GPKG")
    with pytest.raises(ValueError, match="--pasta"):
        _aplicar(base, pasta)


def test_vegetacao_vazia_para(amb):
    base, pasta = amb
    _propor(pasta, _linha((-50, -50, 2050, 3050)))
    with pytest.raises(ValueError, match="vazia"):
        _aplicar(base, pasta)
    assert not (pasta / "versoes").exists()


@pytest.mark.parametrize("ja_tem_versao", [False, True])
def test_falha_na_checagem_nao_deixa_nada(amb, monkeypatch, ja_tem_versao):
    base, pasta = amb
    if ja_tem_versao:
        _propor(pasta, _linha((600, 600, 700, 700)))
        _aplicar(base, pasta)
    _propor(pasta, _linha((300, 300, 500, 500)))
    antes = sorted(str(p.relative_to(pasta)) for p in pasta.rglob("*"))
    historico = (pasta / "historico.json").read_bytes() if ja_tem_versao else None

    def _falhar(*args):
        raise ValueError("falha simulada")

    monkeypatch.setattr(pv, "_conferir", _falhar)
    with pytest.raises(ValueError, match="falha simulada"):
        _aplicar(base, pasta)
    assert sorted(str(p.relative_to(pasta)) for p in pasta.rglob("*")) == antes
    if ja_tem_versao:
        assert (pasta / "historico.json").read_bytes() == historico


def test_checagem_pega_area_perdida(amb, monkeypatch):
    base, pasta = amb
    _propor(pasta, _linha((300, 300, 500, 500)))
    original = pv._calcular

    def _estragar(*args):
        veg, antr, calculo = original(*args)
        g = veg.geometry.iloc[0].difference(
            gpd.GeoSeries([dados.caixa(700, 700, 800, 800)], crs=dados.CRS)
            .to_crs(pe.CRS_PONTE)
            .iloc[0]
        )
        veg.loc[veg.index[0], veg.geometry.name] = pe.multipoligono(g)
        return veg, antr, calculo

    monkeypatch.setattr(pv, "_calcular", _estragar)
    with pytest.raises(ValueError, match="nenhuma versão"):
        _aplicar(base, pasta)
    assert not (pasta / "versoes" / "v0001").exists()


def test_medidas_preservam_o_que_havia(amb):
    base, pasta = amb
    _propor(pasta, _linha((300, 300, 500, 500)))
    (pasta / "medidas.json").write_text('{"area_proposta_ha": 4}', encoding="utf-8")
    _aplicar(base, pasta)
    medidas = json.loads((pasta / "medidas.json").read_text(encoding="utf-8"))
    assert medidas["area_proposta_ha"] == 4
    assert medidas["aplicada"]["v0001"]["area_removida_ha"] == pytest.approx(4.0, rel=1e-4)
    assert medidas["decisoes"]["aceita"]["n"] == 1


def _falso(tmp_path, corpo):
    programa = tmp_path / "validator.py"
    programa.write_text(corpo, encoding="utf-8")
    return programa


FALSO = """\
class R:
    def __init__(self, ok):
        self.passed = ok
def validate_dataset(base, layer_filter=None):
    return R({expressao})
"""


@pytest.mark.parametrize(
    ("corpo", "completa", "esperado"),
    [
        (FALSO.format(expressao="True"), True, "aprovado"),
        (FALSO.format(expressao="layer_filter is not None"), False, "aprovado"),
        (FALSO.format(expressao="False"), True, "reprovado"),
        ("raise RuntimeError('quebrou')", True, "nao_executado"),
        (None, True, "nao_executado"),
    ],
)
def test_validador(tmp_path, corpo, completa, esperado):
    base = dados.criar_base(tmp_path / "base.gpkg", completa)
    pasta = tmp_path / "ponte"
    _propor(pasta, _linha((300, 300, 500, 500)))
    programa = tmp_path / "nao_existe.py" if corpo is None else _falso(tmp_path, corpo)
    r = _aplicar(base, pasta, validador=programa)
    assert r["versao"] == "v0001" and r["validador"]["resultado"] == esperado
    manifesto = json.loads((pasta / "versoes/v0001/manifesto.json").read_text(encoding="utf-8"))
    assert manifesto["validador"] == r["validador"]
    if not completa:
        assert "regra 2.1" in r["validador"]["motivo"]


@pytest.mark.skipif(not os.environ.get("INOVACAR_VALIDADOR"), reason="sem INOVACAR_VALIDADOR")
def test_validador_oficial(amb):
    base, pasta = amb
    _propor(pasta, _linha((300, 300, 500, 500)), _linha((900, 1000, 1100, 1200), ano=2022))
    r = _aplicar(base, pasta, validador=os.environ["INOVACAR_VALIDADOR"])
    assert r["validador"]["resultado"] == "aprovado", r["validador"]


def test_falha_depois_do_historico_vira_aviso(amb, monkeypatch):
    base, pasta = amb
    _propor(pasta, _linha((300, 300, 500, 500)))
    original = pe.gravar_json_atomico

    def _gravar(caminho, conteudo):
        if caminho.name == pe.ARQ_MEDIDAS:
            raise ValueError(pe.MSG_ABERTO.format(nome=caminho.name))
        return original(caminho, conteudo)

    monkeypatch.setattr(pe, "gravar_json_atomico", _gravar)
    r = _aplicar(base, pasta)
    assert r["versao"] == "v0001" and _historico(pasta)["versao_atual"] == "v0001"
    assert any("medidas.json" in a for a in r["avisos"])


def test_recupera_primeira_aplicacao_interrompida(amb, monkeypatch):
    base, pasta = amb
    _propor(pasta, _linha((300, 300, 500, 500)))
    original = pe.gravar_json_atomico

    def _interromper(caminho, conteudo):
        if caminho.name == pe.ARQ_HISTORICO:
            raise KeyboardInterrupt
        return original(caminho, conteudo)

    monkeypatch.setattr(pe, "gravar_json_atomico", _interromper)
    with pytest.raises(KeyboardInterrupt):
        _aplicar(base, pasta)
    monkeypatch.undo()
    versoes = pasta / "versoes"
    assert (versoes / "v0000").is_dir() and not (pasta / "historico.json").exists()
    sobra = versoes / ".tmp-0123abcd" / "v0000"
    sobra.mkdir(parents=True)
    (sobra / "base.gpkg").write_bytes(b"x")
    assert _aplicar(base, pasta, simular=True)["area_removida_ha"] > 0
    assert sobra.exists()  # simular nao mexe em nada
    r = _aplicar(base, pasta)
    assert r["versao"] == "v0001" and any("interrompida" in a for a in r["avisos"])
    assert sorted(p.name for p in versoes.iterdir()) == ["_incompletas", "v0000", "v0001"]
    assert len(list((versoes / "_incompletas").iterdir())) == 2  # movidas, nao apagadas
    # versao registrada nunca e movida; orfa posterior e separada
    (versoes / "v0002").mkdir()
    r = _aplicar(base, pasta)
    assert r["nada_a_aplicar"] and any("v0002" in a for a in r["avisos"])
    assert not (versoes / "v0002").exists() and (versoes / "v0001" / "base.gpkg").exists()
    _conferir_conservacao(pasta, "v0001")


def test_base_diferente_da_usada_em_propor(amb):
    base, pasta = amb
    _propor(pasta, _linha((300, 300, 500, 500)))
    arquivo = pasta / "proposta.json"
    arquivo.write_text('{"entradas": {"base": {"sha256": "outra"}}}', encoding="utf-8")
    with pytest.raises(ValueError, match="propor"):
        _aplicar(base, pasta)
    with pytest.raises(ValueError, match="propor"):
        _aplicar(base, pasta, simular=True)
    assert not (pasta / "versoes").exists() and not (pasta / "historico.json").exists()
    arquivo.unlink()
    r = _aplicar(base, pasta)
    assert r["versao"] == "v0001" and any("proposta.json" in a for a in r["avisos"])


def test_validador_quando_nada_a_aplicar(amb, tmp_path):
    base, pasta = amb
    programa = _falso(tmp_path, FALSO.format(expressao="True"))
    _propor(pasta, _linha((300, 300, 500, 500), situacao="pendente"))
    r = _aplicar(base, pasta, validador=programa)
    assert r["nada_a_aplicar"] and r["validador"]["resultado"] == "aprovado"
    assert r["base"] == str(base) and not (pasta / "versoes").exists()
    _propor(pasta, _linha((300, 300, 500, 500)))
    _aplicar(base, pasta)
    r = _aplicar(base, pasta, validador=programa)
    assert r["nada_a_aplicar"] and r["validador"]["resultado"] == "aprovado"
    manifesto = json.loads((pasta / "versoes/v0001/manifesto.json").read_text(encoding="utf-8"))
    assert manifesto["validador"] == r["validador"]


def test_feicao_antropizada_gigante_recortada_da_o_mesmo(monkeypatch):
    # pente com milhares de vertices e um buraco: o recorte nao pode mudar o resultado
    n = 1500
    x = np.linspace(-44.0, -43.8, 2 * n)
    topo = np.where(np.arange(2 * n) % 4 < 2, -6.0, -6.05)
    pente = shapely.Polygon([*zip(x, topo, strict=True), (-43.8, -6.2), (-44.0, -6.2)])
    pente = pente.difference(shapely.box(-43.95, -6.15, -43.93, -6.13))
    longe = shapely.box(-43.7, -6, -43.6, -5.9)
    antigas = np.array([pe.multipoligono(pente), pe.multipoligono(longe)])
    trechos = [
        shapely.box(-43.99, -6.06, -43.97, -6.01),
        shapely.box(-43.96, -6.16, -43.94, -6.14),  # pega a borda do buraco
        shapely.box(-43.71, -5.95, -43.69, -5.93),
        shapely.box(-43.5, -6.5, -43.4, -6.4),  # nao toca nada
        shapely.Polygon(),
    ]
    assert shapely.get_num_coordinates(antigas[0]) > pv.VERTICES_GRANDE
    recortadas = pv._vizinhas_recortadas(antigas, trechos)
    monkeypatch.setattr(pv, "VERTICES_GRANDE", 10**9)
    inteiras = pv._vizinhas_recortadas(antigas, trechos)
    assert [len(v) for v in recortadas] == [len(v) for v in inteiras] == [1, 1, 1, 0, 0]
    assert shapely.get_num_coordinates(recortadas[0][0]) < 500
    for t, a, b in zip(trechos, recortadas, inteiras, strict=True):
        if a:
            r1, r2 = t.difference(a[0]), t.difference(b[0])
            assert r1.symmetric_difference(r2).area <= pv.TOL_GRAUS * t.area


def test_hectares_nao_dependem_do_conserto_do_segmentize():
    # dois triangulos separados em que o segmentize do poligono inteiro perde quase toda a area
    a = Polygon(
        [
            (-42.8439, -4.507400000000002),
            (-42.8464, -4.509199999999994),
            (-42.84423620694114, -4.507642068997621),
        ]
    )
    b = Polygon(
        [
            (-42.847829643202274, -4.5097248310254825),
            (-42.84740205594252, -4.508406892482036),
            (-42.846953547657044, -4.50909290468591),
        ]
    )
    juntos = MultiPolygon([a, b])
    perdida = shapely.segmentize(juntos, pv.DENSIFICAR_GRAUS).area
    assert juntos.is_valid and perdida < 0.01 * juntos.area
    assert pv._ha([juntos], 31983) == pytest.approx(pv._ha([a], 31983) + pv._ha([b], 31983))
    assert pv._ha([juntos], 31983) == pytest.approx(
        gpd.GeoSeries([juntos], crs=4674).to_crs(31983).area.sum() / 1e4, rel=1e-5
    )


def test_hectares_descontam_buracos():
    furado = shapely.box(-44, -6, -43.98, -5.98) - shapely.box(-43.995, -5.995, -43.99, -5.99)
    cheio, buraco = shapely.box(-44, -6, -43.98, -5.98), shapely.box(-43.995, -5.995, -43.99, -5.99)
    esperado = pv._ha([cheio], 31983) - pv._ha([buraco], 31983)
    assert pv._ha([furado, None, Polygon()], 31983) == pytest.approx(esperado, rel=1e-9)
