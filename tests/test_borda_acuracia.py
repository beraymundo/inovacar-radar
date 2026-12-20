"""Casos de borda da acuracia: xadrez, regioes vazias, referencia, anos e consistencia."""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pytest
from rasterio.transform import from_origin
from shapely.geometry import box

from inovacar import acuracia as ac
from inovacar.deteccao import Limiares

CRS = "EPSG:31983"
X0, Y0 = 500000.0, 9000000.0


def test_xadrez_alterna_blocos_e_nao_se_sobrepoe():
    x = ac.mascara_xadrez((120, 120), 10.0, 200.0)  # blocos de 20 px
    assert x[0, 0] and not x[0, 20] and not x[20, 0] and x[20, 20]
    assert x.sum() == 7200  # metade exata em grade multipla do bloco


def test_xadrez_em_grade_menor_que_um_bloco_deixa_teste_vazio():
    x = ac.mascara_xadrez((30, 30), 10.0, 5000.0)
    assert x.all()  # tudo calibracao, nada de teste


def test_avaliar_com_area_menor_que_um_bloco_avisa_que_nao_ha_teste():
    n = 60
    base = np.full((n, n), 0.8)
    final = base.copy()
    final[10:30, 10:30] = 0.1
    ref = np.zeros((n, n), bool)
    ref[10:30, 10:30] = True
    _, rel, _ = ac.avaliar(base, final, np.ones((n, n), bool), ref, from_origin(X0, Y0, 10, 10))
    assert rel["teste_resumo"]["precisao"] is None  # numero ausente, nao inventado


def test_calibracao_sem_referencia_nao_escolhe_canto_da_grade_em_silencio():
    nb = np.full((50, 50), 0.8)
    nf = nb.copy()
    nf[10:30, 10:30] = 0.2
    with pytest.raises(ValueError, match="referencia"):
        ac.escolher_limiares(
            nb, nf, np.ones((50, 50), bool), np.zeros((50, 50), bool), np.ones((50, 50), bool)
        )


def test_metricas_regiao_vazia_devolve_none():
    z = np.zeros((10, 10), bool)
    m = ac.metricas(z, z, np.ones((10, 10), bool))
    assert m["precisao"] is None and m["revocacao"] is None and m["f1"] is None


def test_metricas_so_conta_dentro_da_regiao_e_em_hectares():
    p = np.zeros((20, 20), bool)
    r = np.zeros((20, 20), bool)
    p[0:10, 0:10] = True
    r[0:10, 0:10] = True
    reg = np.zeros((20, 20), bool)
    reg[0:5, :] = True
    m = ac.metricas(p, r, reg)
    assert m["acerto_ha"] == pytest.approx(0.5) and m["precisao"] == 1.0 == m["revocacao"]


def test_avaliar_ignora_fora_do_municipio_e_nodata():
    n = 80
    base = np.full((n, n), 0.8)
    final = base.copy()
    final[:, :] = 0.1  # perda em tudo
    final[0:10, :] = np.nan  # sem dado
    ref = np.ones((n, n), bool)
    dentro = np.zeros((n, n), bool)
    dentro[:, :40] = True
    _, rel, _ = ac.avaliar(
        base, final, np.ones((n, n), bool), ref, from_origin(X0, Y0, 10, 10),
        dentro=dentro, bloco_m=100000.0, limiares=Limiares(),
    )  # fmt: skip
    assert rel["area_avaliada_ha"] == pytest.approx(70 * 40 * 100 / 10_000)
    assert rel["area_toda"]["geral"]["referencia_ha"] == pytest.approx(70 * 40 * 100 / 10_000)


def test_rasterizar_referencia_em_graus_preserva_hectares():
    quadrado = gpd.GeoDataFrame(
        {"year": [2025]}, geometry=[box(X0 + 100, Y0 - 1100, X0 + 1100, Y0 - 100)], crs=CRS
    ).to_crs(4674)
    n = 150
    r = ac.rasterizar_referencia(quadrado, from_origin(X0, Y0, 10, 10), CRS, (n, n), 2025)
    assert r.sum() * 100 / 10_000 == pytest.approx(100.0, rel=0.01)


def test_filtrar_ano_e_anteriores_particionam_sem_perder_poligonos():
    g = gpd.GeoDataFrame(
        {"year": [2022, 2024, 2025, 2025]}, geometry=[box(0, 0, 1, 1)] * 4, crs=CRS
    )
    assert len(ac.filtrar_ano(g, 2025)) == 2
    assert len(ac.anteriores(g, 2025)) == 2


def test_filtrar_ano_sem_coluna_de_ano_nao_devolve_tudo_em_silencio():
    g = gpd.GeoDataFrame({"x": [1, 2]}, geometry=[box(0, 0, 1, 1)] * 2, crs=CRS)
    with pytest.raises((ValueError, KeyError)):
        ac.filtrar_ano(g, 2025)


def test_filtrar_ano_com_ano_nulo_nao_quebra():
    g = gpd.GeoDataFrame({"year": [2025, None]}, geometry=[box(0, 0, 1, 1)] * 2, crs=CRS)
    assert len(ac.filtrar_ano(g, 2025)) == 1
    assert len(ac.anteriores(g, 2025)) == 0


def test_avaliar_respeita_queda_nbr_dos_limiares_recebidos():
    n = 60
    base = np.full((n, n), 0.8)
    final = np.full((n, n), 0.1)
    nbr_b = np.full((n, n), 0.3)
    nbr_f = np.full((n, n), 0.2)  # dNBR 0.1 < 0.5: nenhuma perda se o NBR for aplicado
    _, _, previsao = ac.avaliar(
        base, final, np.ones((n, n), bool), np.zeros((n, n), bool),
        from_origin(X0, Y0, 10, 10), nbr_b, nbr_f, limiares=Limiares(queda_nbr=0.5),
    )  # fmt: skip
    assert not previsao.any()


def test_metricas_detalhadas_sem_2_maiores_remove_so_dois_poligonos():
    n = 120
    t = from_origin(X0, Y0, 10, 10)
    polys = [box(X0, Y0 - 500, X0 + 500, Y0), box(X0 + 600, Y0 - 500, X0 + 1100, Y0),
             box(X0, Y0 - 1100, X0 + 100, Y0 - 1000)]  # 25 ha, 25 ha, 1 ha  # fmt: skip
    ref_gdf = gpd.GeoDataFrame({"year": [2025] * 3}, geometry=polys, crs=CRS)
    ref = ac.rasterizar_referencia(ref_gdf, t, CRS, (n, n), 2025)
    prev = np.zeros((n, n), bool)
    prev[ref] = True
    out = ac.metricas_detalhadas(
        prev, ref, np.ones((n, n), bool), np.ones((n, n), bool), ref_gdf, t, CRS
    )  # fmt: skip
    assert out["sem_2_maiores_poligonos"]["area_removida_ha"] == pytest.approx(50.0)
    assert out["sem_2_maiores_poligonos"]["referencia_ha"] == pytest.approx(1.0)
    assert out["por_tamanho_do_poligono"]["menor_5_ha"]["n_poligonos"] == 1
