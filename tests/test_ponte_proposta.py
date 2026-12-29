"""Testes de `ponte propor` com os dados sinteticos (ver tests/ponte_dados.py)."""

import json
from datetime import date

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely
from shapely.geometry import GeometryCollection, LineString, Polygon

from inovacar import configuracao, ponte_proposta
from inovacar import ponte_esquema as pe
from inovacar.ponte_proposta import Ladrilhos, _abrir, propor
from tests import ponte_dados as pdd
from tests.ponte_dados import CRS, EPSG, caixa

HOJE = date(2026, 12, 23)


@pytest.fixture
def proj(tmp_path):
    return pdd.criar_projeto(tmp_path)


def rodar(proj, pasta=None, **opcoes):
    cfg = configuracao.carregar(proj["config"])
    opcoes.setdefault("hoje", HOJE)
    return propor(cfg, pe.ler_config_ponte(proj["config"]), pasta or proj["pasta"], **opcoes)


def por_id(gdf, fonte, ano, limites):
    """Mancha que veio do alerta dado (o id usa a geometria original, apos ida e volta)."""
    sub = gdf[(gdf["fonte_principal"] == fonte) & (gdf["ano"] == ano)]
    metrico, centro = sub.to_crs(EPSG), gpd.GeoSeries([caixa(*limites)], crs=CRS).iloc[0]
    sub = sub[metrico.intersection(centro).area > 0.5 * metrico.area]
    assert len(sub) == 1, sub
    return sub.iloc[0]


def medidas(proj):
    return json.loads((proj["pasta"] / pe.ARQ_MEDIDAS).read_text(encoding="utf-8"))["proposta"]


def test_tres_fontes_sem_sobreposicao(proj):
    res = rodar(proj, area_min_ha=0.5)
    g = pe.ler_proposta(proj["pasta"]).to_crs(EPSG)
    # A, B, C, E (PRODES), F, G, J (DETER) e K (radar); D, H, I, L, M e N ficam fora
    assert res["n_manchas"] == len(g) == 8
    assert g["area_mancha_ha"].sum() == pytest.approx(31.0, abs=0.02)
    assert g.union_all().area / 1e4 == pytest.approx(31.0, abs=0.02)
    assert g["area_ha"].sum() == pytest.approx(31.0, abs=0.02)

    a = por_id(g, "PRODES", 2025, pdd.PRODES["A"][1])
    assert a["fontes"] == "PRODES+DETER+RADAR" and a["n_fontes"] == 3
    assert a["frac_prodes"] == pytest.approx(1, abs=1e-3)
    assert a["frac_deter"] == pytest.approx(0.25, abs=1e-3)
    assert a["frac_radar"] == pytest.approx(1, abs=1e-3)
    assert (a["deter_data_inicio"], a["radar_epoca"]) == ("2025-05-01", "2025")
    assert (a["radar_inicio"], a["radar_fim"]) == ("2024-08-31", "2025-08-31")
    assert a["a_conferir"] is None

    f = por_id(g, "DETER", 2026, pdd.DETER["F"][2])
    assert f["fontes"] == "DETER+RADAR" and f["a_conferir"] == "so_deter"
    assert f["radar_epoca"] == "2025 e 2026" and pd.isna(f["prodes_ano"])
    k = por_id(g, "RADAR", 2026, pdd.RADAR["K"][1])
    assert k["fontes"] == "RADAR" and k["a_conferir"] == "so_radar"
    assert por_id(g, "PRODES", 2026, pdd.PRODES["E"][1])["a_conferir"] == "prodes_preliminar"

    m = medidas(proj)
    assert m["area_proposta_ha"] == pytest.approx(31.0, abs=0.02)
    for chave in ("por_fonte_principal", "por_n_fontes"):
        assert sum(v["area_ha"] for v in m[chave].values()) == pytest.approx(
            m["area_proposta_ha"], abs=0.02
        )
    assert m["acrescimo_radar_ha"] == pytest.approx(2.25, abs=0.01)
    assert m["vegetacao_mapa_ha"] == pytest.approx(599, abs=0.1)
    assert m["descartes"]["fora_da_vegetacao_ha"]["RADAR"] == pytest.approx(2.25, abs=0.01)
    assert 0 < m["descartes"]["descartado_franja_ha"]["RADAR"] < 1
    # a cobertura por fonte se sobrepoe e passa do proposto
    assert sum(m["cobertura_por_fonte_ha"].values()) > m["area_proposta_ha"]
    registro = json.loads((proj["pasta"] / pe.ARQ_PROPOSTA_JSON).read_text(encoding="utf-8"))
    assert registro["parametros"]["desde"] == 2021
    assert registro["entradas"]["deter"]["classes_fora"] == {"CICATRIZ_DE_QUEIMADA": 1}
    assert len(registro["entradas"]["base"]["sha256"]) == 64


def test_prodes_sobreposto_fica_com_o_mais_antigo(proj):
    rodar(proj, fontes=["prodes"], area_min_ha=0.5)
    g = pe.ler_proposta(proj["pasta"])
    b = por_id(g, "PRODES", 2022, pdd.PRODES["B"][1])
    c = por_id(g, "PRODES", 2023, pdd.PRODES["C"][1])
    assert b["area_ha"] == pytest.approx(4.0, abs=0.01)
    assert c["area_ha"] == pytest.approx(2.75, abs=0.01)
    assert c["area_alerta_ha"] == pytest.approx(5.0, abs=0.01)
    assert b["prodes_ano"] == c["prodes_ano"] - 1 == 2022
    assert b["a_conferir"] == c["a_conferir"] == "pode_ter_voltado"


def test_filtro_desde(proj):
    rodar(proj, area_min_ha=0.5)
    ids = set(pe.ler_proposta(proj["pasta"])["id_mancha"].str[:5])
    assert ids == {"P2022", "P2023", "P2025", "P2026", "D2025", "D2026", "D2021", "R2026"}
    # J (01/08/2020) entra, I (31/07/2020) e D (2019) nao
    res = rodar(proj, desde=2026, refazer=True, area_min_ha=0.5)
    g = pe.ler_proposta(proj["pasta"])
    assert res["entradas"]["prodes"]["feicoes_no_filtro"] == 1
    assert res["entradas"]["deter"]["feicoes_no_filtro"] == 1  # so F; G e de 05/2025
    assert res["entradas"]["radar"]["feicoes_no_filtro"] == 2  # K e N; M comeca em 2025
    assert set(g["fonte_principal"]) == {"PRODES", "DETER", "RADAR"}


def test_area_minima(proj):
    res = rodar(proj, area_min_ha=3.0)
    assert res["n_manchas"] == 5  # A, B, E, F, G
    assert res["descartado_area_minima_ha"]["PRODES"] == pytest.approx(2.75, abs=0.01)
    assert res["descartado_area_minima_ha"]["RADAR"] == pytest.approx(2.25, abs=0.01)
    res = rodar(proj, refazer=True)  # J tem exatamente 1 ha e entra no padrao
    assert res["n_manchas"] == 8


def test_ids_nao_dependem_da_ordem_nem_da_base(proj, tmp_path):
    rodar(proj)
    ids = set(pe.ler_proposta(proj["pasta"])["id_mancha"])
    for nome, gdf in (("prodes", pdd.prodes()), ("deter", pdd.deter()), ("radar", pdd.radar())):
        proj[nome].unlink()
        gdf.iloc[::-1].to_file(proj[nome], driver="GPKG")
    outra = pdd.criar_base(tmp_path / "parcial.gpkg", completa=False)
    rodar(proj, tmp_path / "outra", base=outra)
    assert set(pe.ler_proposta(tmp_path / "outra")["id_mancha"]) == ids


def test_duplicata_exata_vira_uma(proj):
    pdd.prodes("AAE").to_file(proj["prodes"], driver="GPKG")
    res = rodar(proj, fontes=["prodes"])
    assert res["entradas"]["prodes"]["feicoes_no_filtro"] == 2 == res["n_manchas"]


def test_geometrias_ruins(proj):
    laco = Polygon(
        [(pdd.X0 + x, pdd.Y0 + y) for x, y in ((100, 100), (500, 500), (500, 100), (100, 500))]
    )
    geoms = [
        laco,
        GeometryCollection(
            [caixa(1200, 100, 1400, 300), LineString([(pdd.X0, pdd.Y0), (pdd.X0 + 9, pdd.Y0)])]
        ),
        shapely.force_3d(caixa(1200, 600, 1400, 800), 7.0),
        caixa(5000, 5000, 5200, 5200),  # fora do municipio
        caixa(2300, 1000, 2500, 1200),  # fora da vegetacao
        caixa(2900, 2900, 3200, 3200),  # so um pedaco no municipio, fora da vegetacao
    ]
    gpd.GeoDataFrame(
        {"year": [2025] * 6, "image_date": ["2025-08-01"] * 6}, geometry=geoms, crs=CRS
    ).to_file(proj["prodes"], driver="GPKG")
    res = rodar(proj, fontes=["prodes"])
    g = pe.ler_proposta(proj["pasta"])
    assert res["n_manchas"] == 3
    assert sorted(g["area_ha"].round(1)) == [4.0, 4.0, 8.0]
    assert g.is_valid.all() and not g.has_z.any()
    assert res["fora_da_vegetacao_ha"]["PRODES"] == pytest.approx(5.0, abs=0.01)


def test_buraco_menor_que_um_metro_nao_derruba():
    furo = caixa(50, 50, 50.3, 50.3)
    geom = caixa(0, 0, 100, 100).difference(furo)
    assert pe.id_mancha("PRODES", 2025, geom) == pe.id_mancha("PRODES", 2025, geom)


def test_sem_deter_sem_radar_e_sem_nada(proj, tmp_path):
    proj["deter"].unlink()
    proj["radar"].unlink()
    res = rodar(proj)
    assert res["n_manchas"] == 4
    assert sum(a.startswith(("Sem DETER", "Sem RADAR")) for a in res["avisos"]) == 2
    proj["prodes"].unlink()
    with pytest.raises(ValueError, match="Nenhuma fonte"):
        rodar(proj, tmp_path / "x")
    with pytest.raises(ValueError, match="não encontrado"):
        rodar(proj, tmp_path / "x", deter=tmp_path / "nao_existe.gpkg")


def test_sem_ano_da_base_e_zero_manchas(proj):
    cfg = configuracao.carregar(proj["config"])
    with pytest.raises(ValueError, match="ano_imagem"):
        propor(cfg, {"arquivo": proj["base"]}, proj["pasta"])
    res = rodar(proj, desde=2035)
    assert res["n_manchas"] == 0
    assert not (proj["pasta"] / pe.ARQ_PROPOSTA).exists()
    assert (proj["pasta"] / pe.ARQ_PROPOSTA_JSON).exists()


def test_lacuna_do_prodes(proj):
    res = rodar(proj, desde=2015)
    assert any("de 2015 a 2018" in a for a in res["avisos"])


def test_atualizar_mantem_decididas(proj):
    rodar(proj)
    with pytest.raises(ValueError, match="atualizar"):
        rodar(proj)
    g = pe.ler_proposta(proj["pasta"])
    b = g.index[g["ano"] == 2022][0]
    g.loc[b, ["situacao", "decidido_em", "motivo"]] = ["recusada", "2026-12-23T10:00:00", "outro"]
    pe.gravar_proposta(g, proj["pasta"])
    with pytest.raises(ValueError, match="decisão"):
        rodar(proj, refazer=True)
    antes = g.loc[b]

    res = rodar(proj, atualizar=True)
    assert res["n_decididas_mantidas"] == 1 and res["n_manchas"] == len(g)
    novo = pe.ler_proposta(proj["pasta"])
    assert set(novo["id_mancha"]) == set(g["id_mancha"])
    mantida = novo[novo["id_mancha"] == antes["id_mancha"]].iloc[0]
    assert (mantida["situacao"], mantida["motivo"]) == ("recusada", "outro")
    assert mantida.geometry.equals_exact(antes.geometry, 1e-12)

    # sem o alerta B nos dados, a decisao continua; C volta a ser medida sem a parte de B
    pdd.prodes("AC").to_file(proj["prodes"], driver="GPKG")
    rodar(proj, atualizar=True)
    novo = pe.ler_proposta(proj["pasta"]).to_crs(EPSG)
    assert antes["id_mancha"] in set(novo["id_mancha"])
    assert por_id(novo, "PRODES", 2023, pdd.PRODES["C"][1])["area_ha"] == pytest.approx(
        2.75, abs=0.01
    )


def test_atualizar_com_base_trocada_remede_as_decididas(proj, tmp_path):
    rodar(proj)
    g = pe.ler_proposta(proj["pasta"])
    g["situacao"], g["decidido_em"] = "aceita", "2026-12-23T10:00:00"
    pe.gravar_proposta(g, proj["pasta"])
    # base nova: a vegetacao vira um quadrado de 1 ha dentro do alerta A
    pequena = tmp_path / "pequena.gpkg"
    gpd.GeoDataFrame(geometry=[caixa(100, 100, 200, 200)], crs=CRS).to_crs(4674).to_file(
        pequena, layer=pe.CAMADA_VEGETACAO, driver="GPKG"
    )
    res = rodar(proj, atualizar=True, base=pequena)
    novo = pe.ler_proposta(proj["pasta"])
    assert res["area_proposta_ha"] == pytest.approx(1.0, abs=0.01)
    assert medidas(proj)["percentual_vegetacao_mapa"] <= 100
    assert any("medida de novo" in a for a in res["avisos"])
    antes = g.set_index("id_mancha").sort_index()
    depois = novo.set_index("id_mancha").loc[antes.index]
    assert depois.geometry.geom_equals_exact(antes.geometry, 1e-12).all()
    assert (depois["situacao"] == "aceita").all()


def test_ladrilhos_preservam_a_area():
    anel = caixa(0, 0, 9000, 7000).difference(caixa(1500, 1500, 6500, 5500))
    sobreposta = caixa(0, 0, 3000, 3000)
    lad = Ladrilhos(np.array([anel, sobreposta], dtype=object), caixa(-10, -10, 9999, 9999))
    esperado = shapely.union_all([anel, sobreposta]).area / 1e4
    assert lad.area_ha() == pytest.approx(esperado)
    assert len(lad.quadros) > 10
    assert lad.dentro_ha(caixa(-500, -500, 20000, 20000)) == pytest.approx(esperado)


def test_radar_sem_epocas_explica(proj):
    cfg = configuracao.carregar(proj["config"])
    cfg.epocas.clear()
    with pytest.raises(ValueError, match="épocas no YAML"):
        propor(cfg, pe.ler_config_ponte(proj["config"]), proj["pasta"], hoje=HOJE)


def test_abrir_aguenta_contorno_que_cruza_a_si_mesmo():
    # polígono inventado: válido, mas a abertura com quinas vivas sai inválida e o GEOS para
    xy = [(139, 135), (78, 147), (55, 137), (55, 103), (54, 99), (73, 79), (78, 82), (84, 78),
          (70, 52), (105, 83), (156, 30), (119, 81), (143, 74), (163, 72), (133, 96)]  # fmt: skip
    geom = Polygon(xy)
    m = pe.FRANJA_M
    aberta = geom.buffer(-m, join_style="mitre").buffer(m, join_style="mitre")
    assert geom.is_valid and not aberta.is_valid
    saida = _abrir(geom)
    miolo = geom.buffer(-m, join_style="mitre")
    assert saida.is_valid and 0 < saida.area < geom.area
    assert saida.difference(geom).area < 1e-6 and miolo.difference(saida).area < 1e-6


def _feicao_em_quatro_quadrados():
    """Poligono inventado com furo, sobre o encontro de quatro quadrados de 2 km."""
    fora = [(1500, 1500), (2700, 1500), (2700, 2400), (1500, 2400)]
    furo = [(1900, 1900), (2100, 1900), (2100, 2100), (1900, 2100)]
    return Polygon(fora, [furo])


def test_recorte_rapido_que_devolve_o_quadrado_inteiro_e_refeito(monkeypatch):
    """Defeito visto num mapa real: clip_by_rect preenche o quadrado todo."""
    feicao = _feicao_em_quatro_quadrados()
    monkeypatch.setattr(shapely, "clip_by_rect",
                        lambda g, x0, y0, x1, y1: shapely.box(x0, y0, x1, y1))  # fmt: skip
    lad = Ladrilhos(np.array([feicao], dtype=object), shapely.box(0, 0, 9999, 9999))
    assert lad.area_ha() == pytest.approx(feicao.area / 1e4, abs=1e-6)
    assert lad.dentro_ha(shapely.box(0, 0, 1900, 1900)) == pytest.approx(16.0, abs=1e-6)


def test_recorte_que_nunca_fecha_para_com_erro(monkeypatch):
    def inteiro(g, *resto):
        return shapely.box(0, 0, 4000, 4000)

    monkeypatch.setattr(ponte_proposta, "_cortar", inteiro)
    monkeypatch.setattr(ponte_proposta, "_intersecao_rapida", inteiro)
    feicao = np.array([_feicao_em_quatro_quadrados()], dtype=object)
    # as duas primeiras erram: vale a terceira, com as cinco contas
    lad = Ladrilhos(feicao, shapely.box(0, 0, 9999, 9999))
    assert lad.area_ha() == pytest.approx(feicao[0].area / 1e4, abs=1e-6)
    monkeypatch.setattr(ponte_proposta, "_so_intersecao", inteiro)
    with pytest.raises(ValueError, match="não tem a área do mapa"):
        Ladrilhos(np.array([_feicao_em_quatro_quadrados()], dtype=object),
                  shapely.box(0, 0, 9999, 9999))  # fmt: skip


def test_interseccao_defeituosa_com_o_quadrado_e_refeita(monkeypatch):
    feicao = _feicao_em_quatro_quadrados()
    lad = Ladrilhos(np.array([feicao], dtype=object), shapely.box(0, 0, 9999, 9999))
    certa = shapely.intersection
    alvo = shapely.box(1000, 1000, 3000, 3000)

    def errada(a, b, **k):  # devolve a mancha inteira so na conta em lote
        return np.array([alvo] * len(b), dtype=object) if isinstance(b, np.ndarray) else (
            certa(a, b, **k))  # fmt: skip

    monkeypatch.setattr(shapely, "intersection", errada)
    assert lad.dentro_ha(alvo) == pytest.approx(feicao.area / 1e4, abs=1e-6)


def test_uniao_que_perde_um_pedaco_para(monkeypatch):
    pedacos = [shapely.box(0, 0, 10, 10), shapely.box(20, 0, 25, 5)]
    assert ponte_proposta._unir(pedacos).area == pytest.approx(125)
    monkeypatch.setattr(ponte_proposta.shapely, "union_all", lambda g, **k: g[0])
    # a uniao em lote perde um pedaco: vale a reserva, um a um
    assert ponte_proposta._unir(pedacos).area == pytest.approx(125)
    monkeypatch.setattr(ponte_proposta.shapely, "union", lambda a, b, **k: a)
    with pytest.raises(ValueError, match="mudou a área"):
        ponte_proposta._unir(pedacos)


def test_agulha_sem_largura_nao_faz_a_uniao_parar():
    # quadrado 10 x 7 com uma agulha de um nanometro; o ponto da biblioteca cai na agulha
    corpo = shapely.box(0, 0, 10, 7)
    x = 10 - 1e-9
    pedaco = shapely.Polygon([(0, 0), (0, 7), (x, 7), (x, 27), (10, 27), (10, 0)])
    assert not corpo.intersects(shapely.point_on_surface(pedaco))
    assert ponte_proposta._miolo_dentro(pedaco, corpo)
    assert not ponte_proposta._miolo_dentro(pedaco, shapely.box(20, 0, 30, 7))
