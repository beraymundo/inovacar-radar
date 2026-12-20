import geopandas as gpd
import pytest

from inovacar.cruzamento import cruzar, gravar, prioridade
from tests.conftest import CRS, EPSG


@pytest.fixture
def perda(cenario):
    g = gpd.GeoDataFrame(
        {"id_perda": [1, 2], "area_ha": [16.0, 1.0]},
        geometry=[cenario["caixa"](20, 60, 20, 60), cenario["caixa"](100, 110, 100, 110)],
        crs=CRS,
    )
    return g


def test_cruzar_por_imovel_e_total_sem_dupla_contagem(cenario, perda):
    res, resumo = cruzar(perda, cenario["imoveis"], EPSG)
    por = dict(zip(res["cod_imovel"], res["perda_ha"], strict=True))
    # A contem toda a perda 1 (16 ha); B contem o canto 40-60 x 40-60 (4 ha)
    assert por == {"A": pytest.approx(16.0), "B": pytest.approx(4.0)}
    assert res["cod_imovel"].tolist()[0] == "A"  # ordenado por perda
    assert resumo["soma_perda_por_imovel_ha"] == pytest.approx(20.0)
    assert resumo["perda_em_imoveis_ha"] == pytest.approx(16.0)  # sem contar duas vezes
    assert resumo["perda_fora_imoveis_ha"] == pytest.approx(1.0)
    assert resumo["perda_total_ha"] == pytest.approx(17.0)
    assert "C" not in por


def test_cruzar_percentual(cenario, perda):
    res, _ = cruzar(perda, cenario["imoveis"], EPSG)
    a = res[res["cod_imovel"] == "A"].iloc[0]
    assert a["perda_pct"] == pytest.approx(16 / 36 * 100, abs=0.01)
    assert a["prioridade"] == "alta"


def test_cruzar_sem_perda(cenario):
    vazia = gpd.GeoDataFrame({"id_perda": [], "area_ha": []}, geometry=[], crs=CRS)
    res, resumo = cruzar(vazia, cenario["imoveis"], EPSG)
    assert len(res) == 0 and resumo["n_imoveis_com_perda"] == 0


def test_gravar_csv_sem_geometria(cenario, perda, tmp_path):
    res, _ = cruzar(perda, cenario["imoveis"], EPSG)
    csv, gpkg = gravar(res, tmp_path)
    assert "geometry" not in csv.read_text(encoding="utf-8").splitlines()[0]
    assert len(gpd.read_file(gpkg)) == len(res)


def test_prioridade():
    assert prioridade(6, 1) == "alta"
    assert prioridade(2, 1) == "media"
    assert prioridade(0.2, 1) == "baixa"
