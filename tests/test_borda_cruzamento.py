"""Casos de borda do cruzamento perda x imoveis (CRS, geometrias ruins, sobreposicao)."""

from __future__ import annotations

import geopandas as gpd
import pytest
from shapely.geometry import Polygon, box

from inovacar import cruzamento as cz

EPSG = 31983
CRS = f"EPSG:{EPSG}"
X0, Y0 = 500000.0, 9000000.0


def _perda(*caixas):
    return gpd.GeoDataFrame(
        {"id_perda": range(1, len(caixas) + 1)}, geometry=list(caixas), crs=CRS
    )  # fmt: skip


def _imoveis(geoms, crs=CRS):
    return gpd.GeoDataFrame({"cod_imovel": [f"I{i}" for i in range(len(geoms))]},
                            geometry=geoms, crs=crs)  # fmt: skip


def _b(x0, y0, x1, y1):
    return box(X0 + x0, Y0 + y0, X0 + x1, Y0 + y1)


def test_hectares_corretos_com_imoveis_em_graus():
    """Imoveis em SIRGAS 2000 geografico (como vem do Sicar) sao reprojetados antes da area."""
    perda = _perda(_b(0, 0, 1000, 1000))  # 100 ha
    im = _imoveis([_b(0, 0, 1000, 1000)]).to_crs(4674)
    res, resumo = cz.cruzar(perda, im, EPSG)
    assert res["perda_ha"].iloc[0] == pytest.approx(100.0, rel=1e-3)
    assert res["area_imovel_ha"].iloc[0] == pytest.approx(100.0, rel=1e-3)
    assert resumo["perda_total_ha"] == pytest.approx(100.0, rel=1e-3)


def test_imoveis_sobrepostos_total_usa_uniao():
    perda = _perda(_b(0, 0, 1000, 1000))
    im = _imoveis([_b(0, 0, 800, 1000), _b(400, 0, 1000, 1000)])  # sobrepoe 400-800
    res, resumo = cz.cruzar(perda, im, EPSG)
    assert resumo["perda_em_imoveis_ha"] == pytest.approx(100.0, rel=1e-3)
    assert resumo["soma_perda_por_imovel_ha"] == pytest.approx(140.0, rel=1e-3)
    assert len(res) == 2


def test_imovel_identico_duplicado_conta_nos_dois_mas_uma_vez_no_total():
    perda = _perda(_b(0, 0, 500, 500))
    im = _imoveis([_b(0, 0, 500, 500), _b(0, 0, 500, 500)])
    res, resumo = cz.cruzar(perda, im, EPSG)
    assert len(res) == 2
    assert resumo["perda_em_imoveis_ha"] == pytest.approx(25.0, rel=1e-3)


def test_perda_cruzando_varios_imoveis_e_fora_de_todos():
    perda = _perda(_b(0, 0, 1000, 100))  # 10 ha em faixa
    im = _imoveis([_b(0, 0, 300, 100), _b(300, 0, 600, 100)])
    res, resumo = cz.cruzar(perda, im, EPSG)
    assert res["perda_ha"].sum() == pytest.approx(6.0, rel=1e-3)
    assert resumo["perda_fora_imoveis_ha"] == pytest.approx(4.0, rel=1e-3)


def test_perda_sem_intersecao_devolve_tabela_vazia_com_resumo_completo():
    perda = _perda(_b(0, 0, 100, 100))
    im = _imoveis([_b(5000, 5000, 5100, 5100)])
    res, resumo = cz.cruzar(perda, im, EPSG)
    assert len(res) == 0
    assert resumo["n_imoveis_com_perda"] == 0
    assert resumo["perda_fora_imoveis_ha"] == pytest.approx(1.0, rel=1e-3)


def test_geometria_vazia_nao_quebra():
    perda = _perda(_b(0, 0, 100, 100))
    res, _ = cz.cruzar(perda, _imoveis([Polygon(), _b(0, 0, 100, 100)]), EPSG)
    assert len(res) == 1


def test_laco_em_gravata_borboleta_e_corrigido():
    perda = _perda(_b(0, 0, 100, 100))
    gravata = Polygon([(X0, Y0), (X0 + 100, Y0 + 100), (X0 + 100, Y0), (X0, Y0 + 100)])
    res, _ = cz.cruzar(perda, _imoveis([gravata]), EPSG)
    assert res["perda_ha"].iloc[0] == pytest.approx(0.5, rel=1e-3)


def test_imovel_com_geometria_nula_e_ignorado():
    perda = _perda(_b(0, 0, 100, 100))
    res, resumo = cz.cruzar(perda, _imoveis([None, _b(0, 0, 100, 100)]), EPSG)
    assert len(res) == 1
    assert resumo["n_imoveis_analisados"] in (1, 2)


def test_imovel_com_espinho_vira_geometrycollection_e_nao_quebra():
    espinho = Polygon([
        (X0, Y0), (X0 + 100, Y0), (X0 + 100, Y0 + 100), (X0 + 50, Y0 + 100),
        (X0 + 50, Y0 + 150), (X0 + 50, Y0 + 100), (X0, Y0 + 100),
    ])  # fmt: skip
    perda = _perda(_b(0, 0, 100, 100))
    res, _ = cz.cruzar(perda, _imoveis([espinho]), EPSG)
    assert res["perda_ha"].iloc[0] == pytest.approx(1.0, rel=1e-3)


@pytest.mark.parametrize(
    ("ha", "pct", "esperado"),
    [(5.0, 0.1, "alta"), (4.99, 19.99, "media"), (0.99, 4.99, "baixa"), (1.0, 0.0, "media")],
)
def test_limiares_de_prioridade(ha, pct, esperado):
    assert cz.prioridade(ha, pct) == esperado


def test_prioridade_alta_nao_vem_de_fragmento_minusculo():
    assert cz.prioridade(0.02, 25.0) != "alta"
