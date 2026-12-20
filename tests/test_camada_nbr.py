"""Camada de manchas grandes (NBR), calibracao em duas etapas e percentil dos indices."""

import numpy as np
import pytest

from inovacar import acuracia as ac
from inovacar import deteccao as dt
from inovacar import mosaico as ms


def _cena(n=80):
    base = np.full((n, n), 0.8, np.float32)
    final = base.copy()
    nbr_b = np.full((n, n), 0.5, np.float32)
    nbr_f = nbr_b.copy()
    # mancha grande (30x30 = 9 ha) com queda fraca no NDVI mas forte no NBR
    final[10:40, 10:40] = 0.68
    nbr_f[10:40, 10:40] = 0.0
    # mancha pequena (10x10 = 1 ha) com o mesmo perfil fraco: nao deve entrar
    final[60:70, 60:70] = 0.68
    nbr_f[60:70, 60:70] = 0.0
    return base, final, nbr_b, nbr_f, np.ones((n, n), bool)


def test_camada_grande_pega_mancha_grande_e_ignora_a_pequena():
    base, final, nb, nf, veg = _cena()
    lim = dt.Limiares(queda_ndvi=0.35, ndvi_final_max=0.4)
    assert not dt.detectar_perda(base, final, veg, lim, nb, nf).any()
    lim2 = dt.Limiares(0.35, 0.4, queda_nbr_grande=0.3, nbr_final_grande=0.2, area_grande_ha=5.0)
    p = dt.detectar_perda(base, final, veg, lim2, nb, nf)
    assert p[10:40, 10:40].all() or p[12:38, 12:38].all()
    assert not p[60:70, 60:70].any()


def test_camada_grande_desligada_sem_nbr():
    base, final, _, _, veg = _cena()
    lim = dt.Limiares(0.35, 0.4, queda_nbr_grande=0.3, nbr_final_grande=0.2)
    assert not dt.detectar_perda(base, final, veg, lim).any()


def test_calibracao_adota_camada_so_se_melhora():
    base, final, nb, nf, veg = _cena()
    ref = np.zeros(base.shape, bool)
    ref[10:40, 10:40] = True
    ref[60:70, 60:70] = True
    todo = np.ones(base.shape, bool)
    lim, _ = ac.escolher_limiares(base, final, veg, ref, todo, nb, nf, camada_nbr=True)
    assert lim.queda_nbr_grande is not None
    lim0, _ = ac.escolher_limiares(base, final, veg, ref, todo, nb, nf, camada_nbr=False)
    assert lim0.queda_nbr_grande is None


def test_percentil_indices_pega_o_solo_exposto_da_metade_da_epoca():
    # 5 cenas: vegetacao (NDVI ~0,8) nas 3 primeiras e solo (NDVI ~0,2) nas 2 ultimas
    veg = np.array([0.04, 0.4, 0.2])  # red, nir, swir22
    solo = np.array([0.2, 0.3, 0.35])
    cenas = np.stack(
        [np.broadcast_to(v[:, None, None], (3, 2, 2)) for v in (veg,) * 3 + (solo,) * 2]
    )
    scl = np.full((5, 2, 2), 4)
    mediana, _ = ms.mediana_mascarada(cenas.astype(np.float32), scl)
    p = ms.percentil_indices(cenas.astype(np.float32), scl, 25.0)
    ndvi_med = (mediana[1] - mediana[0]) / (mediana[1] + mediana[0])
    assert p.shape == (2, 2, 2)
    assert p[0, 0, 0] < ndvi_med[0, 0]  # o percentil baixo e menor que o da mediana
    assert p[0, 0, 0] == pytest.approx(0.2, abs=0.15)


def test_percentil_ignora_pixels_invalidos():
    cenas = np.full((2, 3, 1, 1), 0.2, np.float32)
    cenas[0, 1] = 0.9
    scl = np.array([[[4]], [[9]]])  # a 2a cena e nuvem
    p = ms.percentil_indices(cenas, scl)
    assert np.isfinite(p).all()
    scl_todas = np.full((2, 1, 1), 9)
    assert np.isnan(ms.percentil_indices(cenas, scl_todas)).all()


def test_mosaico_de_5_bandas_continua_compativel(tmp_path):
    a = np.full((5, 4, 4), 0.2, np.float32)
    a[3] = 0.5
    ms.gravar_cog(
        tmp_path / "m.tif", a, ms.from_origin(0, 40, 10, 10), "EPSG:31983",
        ms.BANDAS + ms.BANDAS_EXTRAS,
    )  # fmt: skip
    lido, _, _ = ms.ler_mosaico(tmp_path / "m.tif")
    assert lido.shape[0] == 5
    ndvi, nbr = dt.indices(lido)  # usa so as 3 primeiras bandas
    assert ndvi.shape == (4, 4) and nbr.shape == (4, 4)
