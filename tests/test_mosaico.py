import numpy as np
import rasterio

from inovacar.mosaico import (
    blocos,
    grade_alinhada,
    gravar_cog,
    ler_mosaico,
    mascara_scl,
    mediana_mascarada,
    reflectancia,
)


def test_grade_alinhada_multiplos_de_10():
    t, w, h = grade_alinhada((500003.0, 8999005.0, 500995.0, 9000001.0), 10)
    assert t.c % 10 == 0 and t.f % 10 == 0
    assert t.c <= 500003 and t.f >= 9000001
    assert t.c + w * 10 >= 500995 and t.f - h * 10 <= 8999005


def test_blocos_cobrem_tudo():
    area = sum((r1 - r0) * (c1 - c0) for r0, r1, c0, c1 in blocos(130, 70, 50))
    assert area == 130 * 70


def test_mascara_scl():
    scl = np.array([0, 1, 3, 4, 5, 6, 8, 9, 10, 11, 7])
    assert mascara_scl(scl).tolist() == [False, False, False, True, True, True, False, False,
                                          False, False, True]  # fmt: skip


def test_mediana_ignora_nuvem():
    bandas = np.zeros((3, 3, 2, 2), np.float32)
    bandas[0] = 0.1
    bandas[1] = 0.2
    bandas[2] = 0.9  # cena nublada, valor absurdo
    scl = np.full((3, 2, 2), 4, np.uint8)
    scl[2] = 9  # nuvem
    scl[0, 0, 0] = 0  # sem dado em uma cena
    mediana, n = mediana_mascarada(bandas, scl)
    assert mediana[0, 1, 1] == np.float32(0.15)
    assert n[1, 1] == 2 and n[0, 0] == 1


def test_mediana_sem_cena_valida_vira_nan():
    bandas = np.full((2, 3, 1, 1), 0.3, np.float32)
    scl = np.full((2, 1, 1), 9, np.uint8)
    mediana, n = mediana_mascarada(bandas, scl)
    assert np.isnan(mediana).all() and n[0, 0] == 0


def test_reflectancia_dn_zero_nan():
    r = reflectancia(np.array([0, 1000, 3000], np.uint16))
    assert np.isnan(r[0]) and np.isclose(r[1], 0.0) and np.isclose(r[2], 0.2)


def test_cog_ida_e_volta(tmp_path):
    t = rasterio.transform.from_origin(500000, 9000000, 10, 10)
    dados = np.random.default_rng(0).uniform(0, 0.5, (3, 40, 40)).astype(np.float32)
    dados[:, 0, 0] = np.nan
    destino = tmp_path / "m.tif"
    gravar_cog(destino, dados, t, "EPSG:31983")
    lido, t2, crs = ler_mosaico(destino)
    assert t2 == t and crs.to_epsg() == 31983
    assert np.isnan(lido[:, 0, 0]).all()
    assert np.allclose(lido[:, 1:, 1:], dados[:, 1:, 1:], atol=1e-4)
    with rasterio.open(destino) as src:
        assert src.profile["driver"] == "GTiff" and src.profile["tiled"]
