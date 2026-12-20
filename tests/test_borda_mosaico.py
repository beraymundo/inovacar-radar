"""Casos de borda do mosaico (offline): grade, blocos, nodata, cenas parciais e selecao de cenas."""

from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from inovacar import mosaico as ms

CRS_GRADE = "EPSG:31983"
CRS_CENA = "EPSG:32723"  # UTM 23S WGS84: o Sentinel-2 vem em WGS84, a grade em SIRGAS 2000
X0, Y1 = 500000.0, 9000640.0  # grade de 64 x 64 pixels de 10 m
LIMITES = (X0, Y1 - 640.0, X0 + 640.0, Y1)


def _grava(caminho, dados, transform):
    with rasterio.open(
        caminho, "w", driver="GTiff", dtype="uint16", count=1, height=dados.shape[0],
        width=dados.shape[1], crs=CRS_CENA, transform=transform,
    ) as dst:  # fmt: skip
        dst.write(dados.astype(np.uint16), 1)


def _cena(pasta, nome, *, nuvem=False, x_min=499800.0, x_max=500840.0, retangulo=True,
          tile="MGRS-23MQN", cobertura=10.0):  # fmt: skip
    """Cena sintetica de 10 m (red, nir) e 20 m (swir22, scl) cobrindo x_min..x_max."""
    larg = int((x_max - x_min) / 10)
    alt = 104
    topo = Y1 + 200.0
    t10 = from_origin(x_min, topo, 10, 10)
    t20 = from_origin(x_min, topo, 20, 20)
    red = np.full((alt, larg), 400)
    nir = np.full((alt, larg), 4000)
    if retangulo:  # retangulo de solo: linhas 30-50, colunas 40-60 da grade (alinhado a 10 m)
        c0 = int((X0 + 40 * 10 - x_min) / 10)
        r0 = int((topo - (Y1 - 30 * 10)) / 10)
        red[r0 : r0 + 20, c0 : c0 + 20] = 2000
        nir[r0 : r0 + 20, c0 : c0 + 20] = 2500
    swir = np.full((alt // 2, larg // 2), 1500)
    scl = np.full((alt // 2, larg // 2), 9 if nuvem else 4)
    h = {}
    for banda, dados, tr in (("red", red, t10), ("nir", nir, t10), ("swir22", swir, t20),
                             ("scl", scl, t20)):  # fmt: skip
        h[banda] = str(pasta / f"{nome}_{banda}.tif")
        _grava(h[banda], dados, tr)
    assets = {
        k: SimpleNamespace(href=v, extra_fields={"raster:bands": [{"scale": 0.0001}]})
        for k, v in h.items()
    }
    props = {"eo:cloud_cover": cobertura, "earthsearch:boa_offset_applied": True,
             "grid:code": tile}  # fmt: skip
    return SimpleNamespace(id=nome, assets=assets, properties=props)


@pytest.fixture
def rodar(tmp_path, monkeypatch):
    def _rodar(itens, bloco=512, nome="m.tif"):
        monkeypatch.setattr(ms, "buscar_cenas", lambda *a, **k: itens)
        rel = ms.montar_mosaico(
            LIMITES, CRS_GRADE, "2024-06-01", "2024-08-31", tmp_path / nome,
            tamanho_bloco=bloco, threads=2,
        )  # fmt: skip
        dados, transform, crs = ms.ler_mosaico(tmp_path / nome)
        return dados, transform, crs, rel

    return _rodar


def test_alinhamento_retangulo_mesma_posicao_na_grade(tmp_path, rodar):
    """Cena em UTM WGS84 reprojetada para SIRGAS 2000: o retangulo nao pode andar nem um pixel."""
    dados, transform, _, _ = rodar([_cena(tmp_path, "a")])
    assert transform.c == X0 and transform.f == Y1
    esperado = np.zeros((64, 64), bool)
    esperado[30:50, 40:60] = True
    obtido = dados[0] > 0.1  # red: 0.20 no retangulo, 0.04 fora
    assert obtido.sum() == pytest.approx(400, abs=40)  # tolera suavizacao de borda
    linhas, colunas = np.nonzero(obtido)
    assert linhas.mean() == pytest.approx(39.5, abs=0.3)
    assert colunas.mean() == pytest.approx(49.5, abs=0.3)
    assert (obtido & ~esperado).sum() <= 40


def test_resultado_nao_depende_do_tamanho_do_bloco(tmp_path, rodar):
    itens = [_cena(tmp_path, "a"), _cena(tmp_path, "b", retangulo=False)]
    grande, *_ = rodar(itens, bloco=512, nome="g.tif")
    pequeno, *_ = rodar(itens, bloco=16, nome="p.tif")
    np.testing.assert_array_equal(np.isnan(grande), np.isnan(pequeno))
    np.testing.assert_allclose(grande, pequeno, atol=1e-4, equal_nan=True)


def test_bloco_nao_multiplo_da_grade_cobre_tudo(tmp_path, rodar):
    dados, *_ = rodar([_cena(tmp_path, "a")], bloco=23)
    assert np.isfinite(dados).all()


def test_todas_as_cenas_com_nuvem_vira_nodata_sem_quebrar(tmp_path, rodar):
    dados, _, _, rel = rodar([_cena(tmp_path, "a", nuvem=True)])
    assert np.isnan(dados).all()
    assert rel["pct_pixels_sem_dado"] == 100.0
    assert rel["mediana_cenas_validas_por_pixel"] == 0.0


def test_cena_parcial_deixa_nodata_fora_da_cobertura(tmp_path, rodar):
    """Cena cobrindo so as colunas x < 500320 (metade esquerda da grade)."""
    dados, *_ = rodar([_cena(tmp_path, "a", x_min=499800.0, x_max=500320.0, retangulo=False)])
    assert np.isfinite(dados[:, :, :30]).all()
    assert np.isnan(dados[:, :, 34:]).all()


def test_cena_parcial_e_cena_inteira_a_mediana_usa_so_as_validas(tmp_path, rodar):
    parcial = _cena(tmp_path, "a", x_min=499800.0, x_max=500320.0, retangulo=False)
    cheia = _cena(tmp_path, "b", retangulo=False)
    dados, *_ = rodar([parcial, cheia])
    assert np.isfinite(dados).all()  # a metade direita vem so da cena cheia


def test_sem_cenas_levanta_erro_claro(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "buscar_cenas", lambda *a, **k: [])
    with pytest.raises(RuntimeError, match="Nenhuma cena"):
        ms.montar_mosaico(LIMITES, CRS_GRADE, "2024-06-01", "2024-08-31", tmp_path / "x.tif")


def test_blocos_cobrem_a_grade_sem_sobreposicao():
    marca = np.zeros((37, 53), int)
    for r0, r1, c0, c1 in ms.blocos(37, 53, 16):
        marca[r0:r1, c0:c1] += 1
    assert (marca == 1).all()


def test_grade_alinhada_cobre_limites_e_fica_em_multiplo_de_10():
    for lim in ((499995.0, 8999995.0, 500012.0, 9000011.0), (-5.0, -7.0, 13.0, 3.0)):
        t, w, h = ms.grade_alinhada(lim)
        assert t.c % 10 == 0 and t.f % 10 == 0
        assert t.c <= lim[0] and t.c + w * 10 >= lim[2]
        assert t.f >= lim[3] and t.f - h * 10 <= lim[1]


def test_grade_alinhada_limites_exatos_nao_acrescenta_pixel():
    _, w, h = ms.grade_alinhada((500000.0, 9000000.0, 500640.0, 9000640.0))
    assert (w, h) == (64, 64)


def test_cog_preserva_escala_e_nodata(tmp_path):
    a = np.full((3, 8, 8), 0.3, np.float32)
    a[:, 2, 2] = np.nan
    ms.gravar_cog(tmp_path / "c.tif", a, from_origin(0, 80, 10, 10), CRS_GRADE)
    lido, _, _ = ms.ler_mosaico(tmp_path / "c.tif")
    assert np.isnan(lido[:, 2, 2]).all()
    assert lido[0, 0, 0] == pytest.approx(0.3, abs=1e-4)


def test_gravar_cog_reflectancia_alta_nao_da_a_volta(tmp_path):
    a = np.full((3, 4, 4), 4.0, np.float32)  # DN 40000 do L2A, valido em uint16
    ms.gravar_cog(tmp_path / "c.tif", a, from_origin(0, 40, 10, 10), CRS_GRADE)
    lido, _, _ = ms.ler_mosaico(tmp_path / "c.tif")
    assert not (lido < 0).any()  # esperado: saturar em 3,2767 ou virar nodata


def test_buscar_cenas_representa_todas_as_tiles(monkeypatch):
    itens = []
    for i in range(12):
        itens.append(
            SimpleNamespace(id=f"A{i}", properties={"eo:cloud_cover": 1.0 + i, "grid:code": "A"})
        )
    for i in range(3):
        itens.append(
            SimpleNamespace(id=f"B{i}", properties={"eo:cloud_cover": 50.0 + i, "grid:code": "B"})
        )

    class _Busca:
        def items(self):
            return iter(itens)

    class _Client:
        @staticmethod
        def open(url):
            return SimpleNamespace(search=lambda **k: _Busca())

    modulo = types.ModuleType("pystac_client")
    modulo.Client = _Client
    monkeypatch.setitem(sys.modules, "pystac_client", modulo)
    escolhidas = ms.buscar_cenas((0, 0, 1, 1), "2024-06-01", "2024-08-31", max_cenas=10)
    assert {i.properties["grid:code"] for i in escolhidas} == {"A", "B"}
