"""`pe.diferenca` aguenta o defeito do GEOS que devolve a feicao inteira como resto.

O caso real (um municipio, GEOS 3.14.1) some ao mexer em qualquer vertice; aqui o defeito e
simulado com formas inventadas.
"""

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
        v1, a1, calculo = pv._calcular(v, a, [{"id_mancha": "x"}], m, dados.EPSG)
    with pytest.raises(ValueError, match="sobrou vegetação"):
        pv._conferir(v, a, v1, a1, calculo, m, dados.EPSG)
