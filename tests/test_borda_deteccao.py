"""Casos de borda da deteccao: nodata, bordas do raster, conectividade, CRS e grades."""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from inovacar import deteccao as dt
from inovacar.mosaico import gravar_cog

CRS = "EPSG:31983"


def test_nan_nos_indices_nunca_vira_perda():
    base = np.full((60, 60), 0.8)
    final = np.full((60, 60), 0.1)
    final[10:40, 10:40] = np.nan
    base[45:55, 45:55] = np.nan
    veg = np.ones((60, 60), bool)
    perda = dt.detectar_perda(base, final, veg, limpar=False)
    assert not perda[10:40, 10:40].any()
    assert not perda[45:55, 45:55].any()
    assert perda[0:5, 0:5].all()


def test_ndvi_com_soma_zero_e_nan_nao_gera_perda():
    z = np.zeros((20, 20))
    n = dt.ndvi(z, z)
    assert np.isnan(n).all()


def test_mancha_encostada_na_borda_do_raster_nao_perde_pixels():
    m = np.zeros((30, 30), bool)
    m[0:10, 0:20] = True  # 200 px = 2 ha, colada no canto
    assert dt.limpar_ruido(m, 1.0).sum() == 200


def test_mancha_de_99_pixels_cai_e_de_100_fica():
    a = np.zeros((40, 40), bool)
    a[0:9, 0:11] = True  # 99 px
    b = np.zeros((40, 40), bool)
    b[0:10, 0:10] = True  # 100 px
    assert dt.limpar_ruido(a, 1.0).sum() == 0
    assert dt.limpar_ruido(b, 1.0).sum() == 100


def test_vetorizar_um_hectare_exato_e_mantido():
    m = np.zeros((20, 20), bool)
    m[2:12, 2:12] = True
    g = dt.vetorizar(m, from_origin(500000, 9000200, 10, 10), CRS)
    assert len(g) == 1 and g["area_ha"].iloc[0] == pytest.approx(1.0)


def test_vetorizar_mantem_buraco_na_area():
    m = np.zeros((40, 40), bool)
    m[2:32, 2:32] = True
    m[10:20, 10:20] = False
    g = dt.vetorizar(m, from_origin(500000, 9000400, 10, 10), CRS)
    assert g["area_ha"].sum() == pytest.approx((900 - 100) * 100 / 10_000)


def test_manchas_ligadas_so_pela_diagonal_nao_somem_na_vetorizacao():
    m = np.zeros((40, 40), bool)
    m[2:8, 2:12] = True  # 60 px
    m[8:14, 12:22] = True  # 60 px, toca a primeira so no vertice
    perda = dt.detectar_perda(np.ones((40, 40)), np.zeros((40, 40)), m)
    assert perda.sum() == 120  # a limpeza mantem (componente de 120 px >= 100)
    g = dt.vetorizar(perda, from_origin(500000, 9000400, 10, 10), CRS)
    assert g["area_ha"].sum() == pytest.approx(1.2)


def test_vetorizar_recusa_crs_geografico():
    m = np.ones((20, 20), bool)
    with pytest.raises(ValueError):
        dt.vetorizar(m, from_origin(-45.0, -5.0, 0.0001, 0.0001), "EPSG:4674")


def test_limiar_de_queda_e_estrito():
    base = np.full((30, 30), 0.75)
    final = np.full((30, 30), 0.50)  # queda 0.25, final < 0.55
    veg = np.ones((30, 30), bool)
    lim = dt.Limiares(queda_ndvi=0.25, ndvi_final_max=0.55)
    assert not dt.detectar_perda(base, final, veg, lim, limpar=False).any()
    lim2 = dt.Limiares(queda_ndvi=0.24, ndvi_final_max=0.50)
    assert not dt.detectar_perda(base, final, veg, lim2, limpar=False).any()  # final == limiar
    lim3 = dt.Limiares(queda_ndvi=0.24, ndvi_final_max=0.51)
    assert dt.detectar_perda(base, final, veg, lim3, limpar=False).all()


def test_nbr_so_filtra_quando_base_e_final_vem_juntos():
    base = np.full((30, 30), 0.8)
    final = np.full((30, 30), 0.1)
    veg = np.ones((30, 30), bool)
    lim = dt.Limiares(queda_nbr=0.5)
    sem = dt.detectar_perda(base, final, veg, lim, limpar=False)
    assert sem.all()  # sem NBR fornecido o limiar de NBR e ignorado em silencio (documentado)
    com = dt.detectar_perda(
        base, final, veg, lim, np.full((30, 30), 0.3), np.full((30, 30), 0.2), limpar=False
    )
    assert not com.any()


def _cobertura_4326(tmp_path, classe_fora=0):
    """Cobertura a ~30 m em graus (como o MapBiomas): quadrado de classe 3 em lon/lat conhecidos."""
    passo = 0.00027  # ~30 m
    n = 400
    lon0, lat0 = -44.0, -5.0
    arr = np.full((n, n), classe_fora, np.uint8)
    arr[100:200, 100:200] = 3
    caminho = tmp_path / "cob.tif"
    with rasterio.open(
        caminho, "w", driver="GTiff", dtype="uint8", count=1, height=n, width=n, crs="EPSG:4326",
        transform=from_origin(lon0, lat0, passo, passo), nodata=0,
    ) as dst:  # fmt: skip
        dst.write(arr, 1)
    return caminho, (lon0 + 100 * passo, lat0 - 200 * passo, lon0 + 200 * passo, lat0 - 100 * passo)


def test_classes_na_grade_a_partir_de_graus_preserva_posicao_e_area(tmp_path):
    caminho, (lx0, ly0, lx1, ly1) = _cobertura_4326(tmp_path)
    quadrado = gpd.GeoSeries([box(lx0, ly0, lx1, ly1)], crs=4326).to_crs(31983)
    xmin, ymin, xmax, ymax = quadrado.total_bounds
    x0, y1 = np.floor(xmin / 10) * 10 - 200, np.ceil(ymax / 10) * 10 + 200
    w = int((xmax - xmin) / 10) + 40
    h = int((y1 - ymin) / 10) + 40
    classes = dt.classes_na_grade(caminho, from_origin(x0, y1, 10, 10), CRS, (h, w))
    ha = (classes == 3).sum() * 100 / 10_000
    esperado = quadrado.area.iloc[0] / 10_000
    assert ha == pytest.approx(esperado, rel=0.02)
    rr, cc = np.nonzero(classes == 3)
    cx = x0 + (cc.mean() + 0.5) * 10
    cy = y1 - (rr.mean() + 0.5) * 10
    centro = quadrado.geometry.iloc[0].centroid
    assert abs(cx - centro.x) < 20 and abs(cy - centro.y) < 20


def test_classes_na_grade_fora_da_cobertura_e_zero(tmp_path):
    caminho, _ = _cobertura_4326(tmp_path)
    classes = dt.classes_na_grade(caminho, from_origin(900000, 9000000, 10, 10), CRS, (50, 50))
    assert (classes == 0).all()


def _mosaicos(tmp_path, crs_final=CRS, desloc=0.0):
    t = from_origin(500000, 9000400, 10, 10)
    a = np.zeros((3, 40, 40), np.float32)
    a[0], a[1], a[2] = 0.04, 0.4, 0.15
    gravar_cog(tmp_path / "b.tif", a, t, CRS)
    t2 = from_origin(500000 + desloc, 9000400, 10, 10)
    gravar_cog(tmp_path / "f.tif", a, t2, crs_final)
    return tmp_path / "b.tif", tmp_path / "f.tif"


def test_preparar_entradas_recusa_grades_deslocadas(tmp_path):
    b, f = _mosaicos(tmp_path, desloc=10.0)
    with pytest.raises(ValueError, match="mesma grade"):
        dt.preparar_entradas(b, f, tmp_path / "x.tif", [3])


def test_preparar_entradas_recusa_crs_diferente(tmp_path):
    b, f = _mosaicos(tmp_path, crs_final="EPSG:31984")
    caminho, _ = _cobertura_4326(tmp_path)
    with pytest.raises(ValueError):
        dt.preparar_entradas(b, f, caminho, [3])
