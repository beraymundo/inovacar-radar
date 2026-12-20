import numpy as np
import pandas as pd

from inovacar.acuracia import avaliar, mascara_xadrez, metricas, rasterizar_referencia
from inovacar.deteccao import preparar_entradas
from tests.conftest import CRS, N


def test_xadrez_metade_e_alterna():
    m = mascara_xadrez((80, 80), 10, 200)  # blocos de 20 px
    assert m[0, 0] and not m[0, 20] and not m[20, 0] and m[20, 20]
    assert abs(m.mean() - 0.5) < 1e-9


def test_metricas_conhecidas():
    prev = np.zeros((10, 10), bool)
    ref = np.zeros((10, 10), bool)
    prev[0, :5] = True
    ref[0, :4] = True
    ref[1, :4] = True
    m = metricas(prev, ref, np.ones((10, 10), bool))
    assert m["precisao"] == 0.8 and m["revocacao"] == 0.5
    assert np.isclose(m["f1"], 2 * 0.8 * 0.5 / 1.3, atol=1e-3)


def test_metricas_so_dentro_da_regiao():
    prev = np.ones((4, 4), bool)
    ref = np.zeros((4, 4), bool)
    regiao = np.zeros((4, 4), bool)
    regiao[:2] = True
    ref[:2] = True
    assert metricas(prev, ref, regiao)["precisao"] == 1.0


def test_avaliar_sintetico(cenario):
    import geopandas as gpd

    p = cenario["pasta"]
    ent = preparar_entradas(
        p / "mosaico_base.tif", p / "mosaico_final.tif", p / "cobertura.tif", [3]
    )
    prodes = gpd.read_file(p / "prodes.gpkg")
    ref = rasterizar_referencia(prodes, ent["transform"], CRS, (N, N), 2025)
    assert ref.sum() == 40 * 40 + 10 * 10
    lim, rel, prev = avaliar(
        ent["ndvi_base"],
        ent["ndvi_final"],
        ent["vegetacao"],
        ref,
        ent["transform"],
        bloco_m=500,
        dentro=ent["dentro"],
        prodes_ref=prodes,
        crs=ent["crs"],
    )
    assert rel["teste_resumo"]["f1"] > 0.95 and rel["calibracao_resumo"]["f1"] > 0.95
    assert "busca_na_calibracao" in rel


def test_acuracia_so_dentro_do_municipio(cenario):
    """PRODES fora do limite nao pode contar como nao detectado."""
    import geopandas as gpd
    from shapely.geometry import box

    p = cenario["pasta"]
    ent = preparar_entradas(
        p / "mosaico_base.tif", p / "mosaico_final.tif", p / "cobertura.tif", [3],
        limite=gpd.GeoDataFrame(geometry=[cenario["caixa"](0, 100, 0, 200)], crs=CRS),
    )  # fmt: skip
    prodes = gpd.read_file(p / "prodes.gpkg")
    # poligono de PRODES grande, fora do limite (linhas 150-190), sem mudanca no mosaico
    fora = gpd.GeoDataFrame(
        {"year": [2025]}, geometry=[box(*cenario["caixa"](150, 190, 100, 190).bounds)], crs=CRS
    )
    prodes = gpd.GeoDataFrame(
        pd.concat([prodes, fora], ignore_index=True), geometry="geometry", crs=CRS
    )
    ref = rasterizar_referencia(prodes, ent["transform"], CRS, (N, N), 2025)
    _, rel, _ = avaliar(
        ent["ndvi_base"], ent["ndvi_final"], ent["vegetacao"], ref, ent["transform"],
        bloco_m=500, dentro=ent["dentro"], prodes_ref=prodes, crs=ent["crs"],
    )  # fmt: skip
    geral = rel["area_toda"]["geral"]
    assert geral["revocacao"] > 0.95  # sem a correcao cairia para ~0,5
    assert rel["area_toda"]["sem_2_maiores_poligonos"]["area_removida_ha"] > 0
    cls = rel["area_toda"]["por_tamanho_do_poligono"]
    assert cls["maior_50_ha"]["n_poligonos"] == 0 and cls["5_a_50_ha"]["n_poligonos"] >= 1
    assert "revocacao_dentro_da_vegetacao_da_base" in rel["area_toda"]


def test_avaliar_com_limiares_fixos_nao_calibra(cenario):
    import geopandas as gpd

    from inovacar.deteccao import Limiares

    p = cenario["pasta"]
    ent = preparar_entradas(
        p / "mosaico_base.tif", p / "mosaico_final.tif", p / "cobertura.tif", [3]
    )
    ref = rasterizar_referencia(
        gpd.read_file(p / "prodes.gpkg"), ent["transform"], CRS, (N, N), 2025
    )
    lim, rel, _ = avaliar(
        ent["ndvi_base"], ent["ndvi_final"], ent["vegetacao"], ref, ent["transform"],
        limiares=Limiares(0.3, 0.5),
    )  # fmt: skip
    assert lim.queda_ndvi == 0.3 and rel["limiares_calibrados_nesta_rodada"] is False
    assert "busca_na_calibracao" not in rel


def test_prodes_anterior_sai_da_vegetacao(cenario):
    import geopandas as gpd

    from inovacar.acuracia import anteriores

    p = cenario["pasta"]
    prodes = gpd.GeoDataFrame(
        {"year": [2022, 2025]},
        geometry=[cenario["caixa"](100, 120, 100, 120), cenario["caixa"](20, 60, 20, 60)],
        crs=CRS,
    )
    ent = preparar_entradas(
        p / "mosaico_base.tif", p / "mosaico_final.tif", p / "cobertura.tif", [3],
        excluir=anteriores(prodes, 2025),
    )  # fmt: skip
    assert not ent["vegetacao"][110, 110] and ent["vegetacao"][30, 30]
