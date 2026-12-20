import numpy as np

from inovacar.deteccao import (
    Limiares,
    classes_na_grade,
    detectar_perda,
    limpar_ruido,
    ndvi,
    preparar_entradas,
    vetorizar,
)
from tests.conftest import CRS, N


def test_ndvi_valores():
    assert np.isclose(ndvi(np.array([0.1]), np.array([0.3]))[0], 0.5)


def test_limpar_ruido_remove_pixel_isolado_e_mancha_pequena():
    m = np.zeros((100, 100), bool)
    m[5, 5] = True  # pixel isolado
    m[20:25, 20:25] = True  # 0,25 ha
    m[40:70, 40:70] = True  # 9 ha
    out = limpar_ruido(m, 1.0)
    assert out[50, 50] and not out[5, 5] and not out[22, 22]


def test_detectar_perda_exige_vegetacao_e_queda():
    nb = np.full((60, 60), 0.8, np.float32)
    nf = nb.copy()
    nf[10:40, 10:40] = 0.2
    veg = np.ones((60, 60), bool)
    veg[:, :25] = False  # sem vegetacao nativa a esquerda
    perda = detectar_perda(nb, nf, veg, Limiares(0.25, 0.55))
    assert perda[20, 30] and not perda[20, 15] and not perda[50, 50]


def test_detectar_perda_ignora_nan():
    nb = np.full((50, 50), np.nan, np.float32)
    assert not detectar_perda(nb, nb, np.ones((50, 50), bool)).any()


def test_vetorizar_area_minima(cenario):
    m = np.zeros((N, N), bool)
    m[20:60, 20:60] = True  # 16 ha
    m[100:105, 100:105] = True  # 0,25 ha
    gdf = vetorizar(m, cenario["transform"], CRS, 1.0)
    assert len(gdf) == 1 and abs(gdf["area_ha"].iloc[0] - 16) < 1e-6


def test_classes_na_grade_vizinho_mais_proximo(cenario):
    c = classes_na_grade(cenario["pasta"] / "cobertura.tif", cenario["transform"], CRS, (N, N))
    assert set(np.unique(c)) <= {0, 3, 21}
    assert c[30, 30] == 3 and c[170, 30] == 21


def test_pipeline_com_arquivos(cenario):
    p = cenario["pasta"]
    ent = preparar_entradas(p / "mosaico_base.tif", p / "mosaico_final.tif",
                            p / "cobertura.tif", [3])  # fmt: skip
    perda = detectar_perda(ent["ndvi_base"], ent["ndvi_final"], ent["vegetacao"])
    assert perda[30, 30] and perda[105, 105]
    assert not perda[170, 30]  # classe 21 nao e vegetacao nativa
