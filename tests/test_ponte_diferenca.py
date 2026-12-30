"""`pe.diferenca` aguenta o defeito do GEOS que devolve a feicao inteira como resto.

O caso real (um municipio, GEOS 3.14.1) some ao mexer em qualquer vertice; aqui o defeito e
simulado com formas inventadas.
"""

import numpy as np
import pytest
import shapely

from inovacar import ponte_esquema as pe
from inovacar import ponte_versoes as pv
from tests import ponte_dados as dados


def _camada(*geoms):
    return dados.gpd.GeoDataFrame(geometry=list(geoms), crs=pe.CRS_PONTE)


@pytest.fixture
def geos_com_defeito(monkeypatch):
    """`difference` devolve `a` inteira quando `b` a cobre, menos na segunda tentativa."""
    certo = shapely.difference
    chamadas = []

    def errado(a, b, grid_size=None, **k):
        chamadas.append(grid_size)
        if grid_size is None and isinstance(a, shapely.Geometry) and shapely.covers(b, a):
            return a
        return certo(a, b, grid_size=grid_size, **k)

    monkeypatch.setattr(shapely, "difference", errado)
    return chamadas


def _formas(crs):
    f = dados.gpd.GeoSeries(
        [
            shapely.box(600000, 9300000, 600100, 9300100),  # coberta pela mancha
            shapely.box(600200, 9300000, 600900, 9300500),  # tocada em parte
            shapely.box(599900, 9299900, 600400, 9300200),  # mancha
            shapely.box(605000, 9300000, 606000, 9301000),  # antropizada
        ],
        crs=dados.CRS,
    ).to_crs(crs)
    return [pe.multipoligono(g) for g in f]


@pytest.mark.parametrize("crs", [dados.CRS, pe.CRS_PONTE])
def test_resto_errado_e_refeito(geos_com_defeito, crs):
    coberta, parcial, mancha, _ = _formas(crs)
    assert shapely.difference(coberta, mancha).equals(coberta)  # o defeito simulado
    assert pe.diferenca(coberta, mancha).area == pytest.approx(0, abs=1e-15)
    inteira = parcial.area
    comum = shapely.intersection(parcial, mancha).area
    assert pe.diferenca(parcial, mancha).area == pytest.approx(inteira - comum)


def test_caso_normal_nao_muda(geos_com_defeito):
    _, parcial, mancha, _ = _formas(dados.CRS)
    esperado = shapely.difference(parcial, mancha)
    geos_com_defeito.clear()
    assert shapely.to_wkb(pe.diferenca(parcial, mancha)) == shapely.to_wkb(esperado)
    assert geos_com_defeito == [None]  # uma chamada so


def test_aplicar_nao_para_nem_deixa_a_feicao(geos_com_defeito):
    coberta, parcial, mancha, antr = _formas(pe.CRS_PONTE)
    v, a, m = _camada(coberta, parcial), _camada(antr), [mancha]
    v1, a1, calculo = pv._calcular(v, a, [{"id_mancha": "x"}], m, dados.EPSG)
    assert len(v1) == 1 and calculo["sumiram"] == {0}
    pv._conferir(v, a, v1, a1, calculo, m, dados.EPSG)


def test_feicao_sumida_sem_dever_ainda_para():
    """A conferencia usa `sumiram` do calculo; uma feicao a menos tem de ser recusada."""
    coberta, parcial, mancha, antr = _formas(pe.CRS_PONTE)
    v, a, m = _camada(coberta, parcial), _camada(antr), [mancha]
    v1, a1, calculo = pv._calcular(v, a, [{"id_mancha": "x"}], m, dados.EPSG)
    calculo["sumiram"] = {0, 1}
    sem = dados.gpd.GeoDataFrame(geometry=[antr], crs=pe.CRS_PONTE)
    with pytest.raises(ValueError, match="Checagem falhou"):
        pv._conferir(v, a, sem.iloc[:0], a1, calculo, m, dados.EPSG)
    with pytest.raises(ValueError, match="Checagem falhou"):
        pv._conferir(v, a, v1, a1, calculo, m, dados.EPSG)


def test_intersecao_errada_ainda_para(monkeypatch):
    """Se a intersecao do calculo vier pela metade, a vegetacao aceita ficaria no mapa."""
    _, parcial, mancha, antr = _formas(pe.CRS_PONTE)
    v, a, m = _camada(parcial), _camada(antr), [mancha]
    certo = shapely.intersection
    x0, y0, x1, y1 = certo(parcial, mancha).bounds
    metade = shapely.box(x0, y0, (x0 + x1) / 2, y1)
    with monkeypatch.context() as troca:
        troca.setattr(shapely, "intersection", lambda p, q, **k: certo(certo(p, q, **k), metade))
        troca.setattr(pe, "intersecao_conferida", lambda p, q: shapely.intersection(p, q))
        v1, a1, calculo = pv._calcular(v, a, [{"id_mancha": "x"}], m, dados.EPSG)
    with pytest.raises(ValueError, match="sobrou vegetação"):
        pv._conferir(v, a, v1, a1, calculo, m, dados.EPSG)


# --- defeito da intersecao: um pedaco a mais, fora do segundo poligono -------------------


@pytest.fixture
def intersecao_com_sobra(monkeypatch):
    """`intersection(a, b)` devolve `a` inteira quando `b` cobre so parte de um retangulo.

    So nessa ordem e sem grade, como no caso real (GEOS 3.14.1); `b` e a mancha pequena.
    """
    certo = shapely.intersection
    ligado = {"alvo": None}

    def errado(a, b, grid_size=None, **k):
        alvo = ligado["alvo"]
        if (
            alvo is not None and grid_size is None and isinstance(a, shapely.Geometry)
            and isinstance(b, shapely.Geometry) and b.equals(alvo)
        ):  # fmt: skip
            return a
        return certo(a, b, grid_size=grid_size, **k)

    monkeypatch.setattr(shapely, "intersection", errado)
    return ligado


def _duas_manchas():
    f = dados.gpd.GeoSeries(
        [
            shapely.box(600000, 9300000, 601000, 9301000),  # vegetacao
            shapely.box(600100, 9300100, 600300, 9300300),  # mancha 1
            shapely.box(600600, 9300600, 600900, 9300900),  # mancha 2
            shapely.box(605000, 9300000, 606000, 9301000),  # antropizada
        ],
        crs=dados.CRS,
    ).to_crs(pe.CRS_PONTE)
    return [pe.multipoligono(g) for g in f]


def test_intersecao_conferida_descarta_a_errada(intersecao_com_sobra):
    veg, m1, _, _ = _duas_manchas()
    intersecao_com_sobra["alvo"] = m1
    assert shapely.intersection(veg, m1).equals(veg)  # o defeito simulado
    assert pe.intersecao_conferida(veg, m1).area == pytest.approx(m1.area)


@pytest.mark.parametrize("qual", [1, 2])
def test_pedaco_fora_da_mancha_e_refeito(intersecao_com_sobra, qual):
    formas = _duas_manchas()
    veg, m1, m2, antr = formas
    v, a, ms = _camada(veg), _camada(antr), [m1, m2]
    reg = [{"id_mancha": "x"}, {"id_mancha": "y"}]
    intersecao_com_sobra["alvo"] = formas[qual]
    v1, a1, calculo = pv._calcular(v, a, reg, ms, dados.EPSG)
    for mancha, p in zip(ms, calculo["por_mancha"], strict=True):
        assert p["removido"].area == pytest.approx(mancha.area)
    pv._conferir(v, a, v1, a1, calculo, ms, dados.EPSG)


def test_mancha_unica_com_intersecao_errada(intersecao_com_sobra):
    veg, m1, _, antr = _duas_manchas()
    v, a = _camada(veg), _camada(antr)
    intersecao_com_sobra["alvo"] = m1
    v1, a1, calculo = pv._calcular(v, a, [{"id_mancha": "x"}], [m1], dados.EPSG)
    assert calculo["por_mancha"][0]["removido"].area == pytest.approx(m1.area)
    assert v1.geometry.area.sum() == pytest.approx(veg.area - m1.area)
    pv._conferir(v, a, v1, a1, calculo, [m1], dados.EPSG)


def test_retirado_a_mais_na_conta_da_mancha_para():
    """Um pedaco a mais so na conta da mancha tem de barrar, mesmo se ja era antropizado."""
    veg, m1, _, antr = _duas_manchas()
    v, a = _camada(veg), _camada(antr)
    v1, a1, calculo = pv._calcular(v, a, [{"id_mancha": "x"}], [m1], dados.EPSG)
    p = calculo["por_mancha"][0]
    p["removido"] = pe.multipoligono(shapely.union(p["removido"], antr))
    p["previa"] = antr
    with pytest.raises(ValueError, match="maior que o retirado da vegetação"):
        pv._conferir(v, a, v1, a1, calculo, [m1], dados.EPSG)


# --- reparo da mancha aceita: nao pode mudar a area --------------------------------------


def _mancha_com_furos_cruzados():
    """Dois furos que se cruzam por um triz, como sobra da mudanca de projecao."""
    e = 1e-10
    g = shapely.Polygon(
        [(0, 0), (0.01, 0), (0.01, 0.01), (0, 0.01)],
        [
            [(0.001, 0.001), (0.001, 0.003), (0.003, 0.003), (0.003, 0.001)],
            [(0.003 - e, 0.001), (0.003 - e, 0.003), (0.005, 0.003), (0.005, 0.001)],
        ],
    )
    assert not g.is_valid
    return g


def test_reparo_que_preenche_furo_e_trocado(monkeypatch):
    g = _mancha_com_furos_cruzados()
    monkeypatch.setattr(pe, "reparar", lambda x: shapely.Polygon(x.exterior))  # preenche
    nova = pv._mancha_reparada(g, "x")
    assert nova.is_valid and nova.area == pytest.approx(g.area, rel=1e-6)


def test_reparo_que_muda_a_area_para(monkeypatch):
    g = _mancha_com_furos_cruzados()
    monkeypatch.setattr(shapely, "make_valid", lambda x, **k: shapely.Polygon(x.exterior))
    with pytest.raises(ValueError, match="mudaria a área aceita"):
        pv._mancha_reparada(g, "x")


# --- achados da revisao: erro igual nas duas ordens e intersecao vazia ---------------------


def test_intersecao_errada_nas_duas_ordens_para(monkeypatch):
    """Se as duas ordens errarem igual, a conta independente ainda barra."""
    veg, m1, m2, antr = _duas_manchas()
    v, a, ms = _camada(veg), _camada(antr), [m1, m2]
    certo, uniao = shapely.intersection, shapely.union(m1, m2)

    def errado(x, y, **k):
        simples = isinstance(x, shapely.Geometry) and isinstance(y, shapely.Geometry)
        if simples and (x.equals(uniao) or y.equals(uniao)):
            return certo(certo(x, y, **k), m1)  # esquece a mancha 2
        return certo(x, y, **k)

    monkeypatch.setattr(shapely, "intersection", errado)
    monkeypatch.setattr(pe, "intersecao_conferida", lambda x, y: shapely.intersection(x, y))
    v1, a1, calculo = pv._calcular(
        v, a, [{"id_mancha": "x"}, {"id_mancha": "y"}], ms, dados.EPSG)  # fmt: skip
    with pytest.raises(ValueError, match="sobrou vegetação"):
        pv._conferir(v, a, v1, a1, calculo, ms, dados.EPSG)


def test_sobra_real_para_mesmo_com_as_duas_ordens_erradas(monkeypatch):
    veg, m1, m2, antr = _duas_manchas()
    v, a, ms = _camada(veg), _camada(antr), [m1, m2]
    reg = [{"id_mancha": "x"}, {"id_mancha": "y"}]
    # resultado que deixou a mancha 2 inteira na vegetacao
    v1, a1, calculo = pv._calcular(v, a, reg[:1], ms[:1], dados.EPSG)
    calculo["uniao_por_feicao"] = {0: shapely.union(m1, m2)}
    calculo["por_mancha"].append(
        {"removido": shapely.Polygon(), "previa": shapely.Polygon(), "novo": shapely.Polygon(),
         "lascas": 0.0})  # fmt: skip
    certo = shapely.intersection
    monkeypatch.setattr(
        shapely, "intersection", lambda x, y, **k: certo(certo(x, y, **k), m1.buffer(1e-6)))
    with pytest.raises(ValueError, match="sobrou vegetação"):
        pv._conferir(v, a, v1, a1, calculo, ms, dados.EPSG)


def test_intersecao_vazia_por_engano_e_refeita(monkeypatch):
    veg, m1, _, antr = _duas_manchas()
    v, a = _camada(veg), _camada(antr)
    certo = shapely.intersection

    def errado(x, y, **k):
        if isinstance(x, shapely.Geometry) and x.equals(veg):
            return shapely.Polygon()
        return certo(x, y, **k)

    monkeypatch.setattr(shapely, "intersection", errado)
    v1, _, calculo = pv._calcular(v, a, [{"id_mancha": "x"}], [m1], dados.EPSG)
    assert calculo["por_mancha"][0]["removido"].area == pytest.approx(m1.area)
    assert v1.geometry.area.sum() == pytest.approx(veg.area - m1.area)


def test_intersecao_recusa_dois_caminhos_que_erram_igual(monkeypatch):
    """No Linux, `a` com `b` e `b` com `a` devolviam o mesmo pedaço a mais (0,5 ha)."""
    a, b = shapely.box(0, 0, 10, 10), shapely.box(6, 0, 20, 10)
    a_mais = shapely.box(3, 0, 10, 10)  # passa 3 m para fora de b
    certa = shapely.intersection

    def errada(x, y, grid_size=None, **k):
        return certa(x, y, grid_size=grid_size, **k) if grid_size else a_mais

    monkeypatch.setattr(pe.shapely, "intersection", errada)
    assert pe.intersecao_conferida(a, b).area == pytest.approx(40)


def test_intersecao_prefere_a_completa(monkeypatch):
    """Um resultado dentro dos dois, mas incompleto, perde para o completo."""
    a, b = shapely.box(0, 0, 10, 10), shapely.box(6, 0, 20, 10)
    certa = shapely.intersection

    def falta(x, y, grid_size=None, **k):
        return certa(x, y, grid_size=grid_size, **k) if grid_size else shapely.box(6, 0, 8, 10)

    monkeypatch.setattr(pe.shapely, "intersection", falta)
    assert pe.intersecao_conferida(a, b).area == pytest.approx(40)


def test_intersecao_recusa_lado_reto_que_corta_o_triangulo(monkeypatch):
    """`b` corta `a` por uma reta sem vértice dentro: o centro do triângulo engana (R10)."""
    a, b = shapely.box(0, 0, 1200, 1000), shapely.box(-100, -100, 1000, 2000)
    assert pe._area_fora(a, a, b) >= 200_000
    certa = shapely.intersection
    monkeypatch.setattr(
        pe.shapely, "intersection",
        lambda x, y, **k: a if x is a and not k else certa(x, y, **k),
    )  # fmt: skip
    assert pe.intersecao_conferida(a, b).area == pytest.approx(1_000_000)


@pytest.mark.parametrize("graus", [False, True])
def test_area_fora_em_formas_sorteadas(graus):
    """Aprova a interseção certa e recusa a forma inteira, em metros e em graus."""
    rng = np.random.default_rng(7)
    escala, origem = (1e-5, (-45.0, -6.0)) if graus else (1.0, (600_000.0, 9_300_000.0))
    folga = 1e-9 if graus else 1e-4
    vistos = 0
    for _ in range(150):
        n = int(rng.integers(5, 40))
        t = np.sort(rng.random(n)) * 2 * np.pi
        r = 200 + 800 * rng.random(n)
        xy = np.c_[r * np.cos(t), r * np.sin(t)] * escala + origem
        a = shapely.make_valid(shapely.Polygon(xy))
        x, y = rng.uniform(-600, 600, 2) * escala + origem
        b = shapely.box(x, y, x + 1500 * escala, y + 1500 * escala)
        certa = pe.so_poligonos(shapely.intersection(a, b))
        a = pe.so_poligonos(a)
        tol = folga * (a.length + b.length)
        assert pe._area_fora(certa, a, b) <= tol
        if a.area - certa.area > tol:
            vistos += 1
            assert pe._area_fora(a, a, b) > tol
    assert vistos > 100


def test_area_fora_ve_o_furo():
    a = shapely.box(0, 0, 10, 10).difference(shapely.box(4, 4, 6, 6))
    assert pe._area_fora(shapely.box(0, 0, 10, 10), a, shapely.box(-1, -1, 11, 11)) > 0
    assert pe._area_fora(a, a, shapely.box(-1, -1, 11, 11)) == 0


def test_area_excedente_nao_usa_a_subtracao_que_erra_e_ve_o_que_passa(monkeypatch):
    mancha, dentro = shapely.box(0, 0, 10, 10), shapely.box(2, 2, 10, 10)
    passa = shapely.box(5, 0, 10.5, 10)  # 5 fora, com o centro dos triangulos dentro
    certa = shapely.difference

    def so_a_outra_ordem(x, y, **k):
        assert x is not dentro and x is not passa, "parte - todo é a que inventa lasca"
        return certa(x, y, **k)

    monkeypatch.setattr(pe.shapely, "difference", so_a_outra_ordem)
    assert pe.area_excedente(dentro, mancha) == pytest.approx(0, abs=1e-9)
    assert pe.area_excedente(passa, mancha) == pytest.approx(5)


def test_linha_solta_junto_do_mapa_nao_manda_tudo_para_a_conta_lenta(monkeypatch):
    # o recorte em faixa de um mapa real veio com linhas soltas; o municipio passava de uma hora
    linha = shapely.LineString([(200, 0), (200, 9)])
    mapa = shapely.GeometryCollection([shapely.box(0, 0, 100, 100), linha])
    parte = shapely.box(10, 10, 60, 60)
    medidos = []
    certa = shapely.intersection
    monkeypatch.setattr(shapely, "intersection", lambda a, b, **k: medidos.append(1) or certa(a, b))
    assert pe._area_fora(parte, mapa, shapely.box(0, 0, 80, 80)) == 0
    assert not medidos


def test_area_fora_para_quando_passa_do_limite(monkeypatch):
    a = shapely.box(0, 0, 100, 100)
    b = shapely.unary_union([shapely.box(i, 0, i + 0.5, 100) for i in range(100)])
    assert pe._area_fora(a, a, b) >= 4999
    certa, n = shapely.intersection, []
    monkeypatch.setattr(shapely, "intersection", lambda x, y, **k: n.append(1) or certa(x, y))
    assert pe._area_fora(shapely.segmentize(a, 1), a, b, limite=1) > 1
    assert len(n) == 1


def test_intersecao_dentro_recusa_a_que_sai_da_area(monkeypatch):
    a, b = shapely.box(0, 0, 100, 100), shapely.box(50, 0, 200, 100)
    certa = shapely.intersection
    # em lote (triangulos) a conta e a de sempre; a de um par devolve `a` inteiro numa das ordens
    monkeypatch.setattr(
        shapely, "intersection", lambda x, y, **k: a if x is a and not k else certa(x, y, **k)
    )
    assert pe.intersecao_dentro(a, b).area == pytest.approx(5000)


@pytest.mark.parametrize("escala, base", [(1.0, (600000, 9300000)), (1e-5, (-47.4, -6.5))])
def test_area_no_triangulo_igual_a_do_geos(escala, base):
    """A conta propria da o mesmo que o GEOS em formas sorteadas, com furos e reentrancias."""
    rng = np.random.default_rng(7)
    for _ in range(60):
        discos = shapely.buffer(shapely.points(rng.uniform(0, 100, (12, 2))), 14, quad_segs=3)
        furos = shapely.buffer(shapely.points(rng.uniform(0, 100, (8, 2))), 6, quad_segs=2)
        forma = shapely.difference(shapely.union_all(discos), shapely.union_all(furos))
        forma = shapely.transform(forma, lambda c: c * escala + base)
        cantos = rng.uniform(0, 100, (3, 2)) * escala + base
        certa = shapely.intersection(shapely.Polygon(cantos), forma).area
        obtida = pe._area_no_triangulo(cantos, pe._aneis(forma))
        assert obtida == pytest.approx(certa, abs=1e-6 * escala**2)


def test_conferencia_nao_reprova_a_certa_quando_o_geos_erra_no_triangulo(monkeypatch):
    """Caso real: a intersecao de um triangulo que esta dentro da mancha volta vazia."""
    a, b = shapely.box(0, 0, 100, 100), shapely.box(50, 0, 200, 100)
    inter, dif = shapely.intersection, shapely.difference
    vazio = shapely.Polygon()
    certa = inter(a, b)
    # o encolhimento nao basta: forca a medicao dos triangulos
    monkeypatch.setattr(shapely, "covers", lambda lado, t: np.zeros(len(t), dtype=bool))
    monkeypatch.setattr(
        shapely, "intersection",
        lambda x, y, **k: np.full(len(x), vazio) if isinstance(x, np.ndarray) else inter(x, y, **k),
    )  # fmt: skip
    monkeypatch.setattr(
        shapely, "difference", lambda x, y, **k: x if isinstance(x, np.ndarray) else dif(x, y, **k)
    )
    assert pe._area_fora(certa, a, b) == pytest.approx(0, abs=1e-9)
    assert pe._area_fora(a, a, b) == pytest.approx(5000)  # o que esta fora continua visto
