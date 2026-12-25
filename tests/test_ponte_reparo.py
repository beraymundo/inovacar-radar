"""Aviso das feicoes invalidas reparadas na preparacao da base (poligonos inventados)."""

import json

import geopandas as gpd
import pytest
from shapely.geometry import MultiPolygon, Polygon, box

from inovacar import ponte_esquema as pe
from inovacar import ponte_versoes as pv
from tests import ponte_dados as dados
from tests.test_ponte_versoes import VEG, _aplicar, _linha, _propor

# quadrados em metros, fora da area usada pelas manchas
LACO = Polygon([(3100, 0), (3200, 100), (3200, 0), (3100, 100)])
SOBREPOSTAS = MultiPolygon(
    [box(3300, 0, 3400, 100), box(3350, 0, 3450, 100)]
)  # fmt: skip
PARTE_DENTRO = MultiPolygon([box(3600, 0, 3700, 100), box(3620, 20, 3640, 40)])
FURO_FORA = Polygon(
    box(3800, 0, 3900, 100).exterior, [box(3920, 0, 3940, 20).exterior]
)  # fmt: skip


def _deslocar(geom):
    return gpd.GeoSeries([geom]).translate(dados.X0, dados.Y0).iloc[0]


def _camada(*invalidas):
    """Um quadrado valido de 1 ha mais as feicoes pedidas, em EPSG:4674."""
    geoms = [dados.caixa(0, 0, 100, 100), *map(_deslocar, invalidas)]
    return gpd.GeoDataFrame(geometry=geoms, crs=dados.CRS).to_crs(pe.CRS_PONTE)


def _ha_depois(geom):
    reparada = pe.multipoligono(pe.reparar(_camada(geom).geometry.iloc[1]))
    return pv._ha([reparada], dados.EPSG)


def _reparo(avisos):
    return [a for a in avisos if "repara" in a]


def test_sem_invalida_nada_muda():
    _, info, avisos = pv._normalizar(_camada(), VEG, dados.EPSG)
    assert not _reparo(avisos) and "invalidas" not in info
    assert info["diferenca_area_ha"] == 0


@pytest.mark.parametrize(
    ("geom", "antes_ha"),
    [(SOBREPOSTAS, 1.5), (PARTE_DENTRO, 1.0), (FURO_FORA, 1.0)],
    ids=["partes sobrepostas", "parte dentro de outra", "furo fora do anel"],
)
def test_invalida_com_area_medida(geom, antes_ha):
    _, info, avisos = pv._normalizar(_camada(geom), VEG, dados.EPSG)
    r = info["invalidas"]
    assert (r["reparadas"], r["sem_medida"]) == (1, 0)
    assert r["area_antes_ha"] == pytest.approx(antes_ha, rel=5e-3)
    assert r["area_depois_ha"] == pytest.approx(_ha_depois(geom), rel=1e-6)
    assert r["diferenca_area_ha"] == pytest.approx(_ha_depois(geom) - antes_ha, abs=5e-3)
    # o total da camada nao conta mais a feicao reparada inteira como diferenca
    assert info["diferenca_area_ha"] == pytest.approx(r["diferenca_area_ha"], abs=1e-6)
    (aviso,) = _reparo(avisos)
    assert aviso.startswith(f"{VEG}: 1 feição inválida foi reparada.")
    assert "bem definida" not in aviso


def test_laco_nao_inventa_numero():
    _, info, avisos = pv._normalizar(_camada(LACO), VEG, dados.EPSG)
    r = info["invalidas"]
    assert (r["reparadas"], r["sem_medida"]) == (1, 1)
    assert info["diferenca_area_ha"] is None and r["diferenca_area_ha"] is None
    assert r["area_depois_sem_medida_ha"] == pytest.approx(0.5, rel=5e-3)
    (aviso,) = _reparo(avisos)
    assert "não é bem definida" in aviso and "a área mudou" not in aviso


def test_mistura_conta_e_separa():
    _, info, avisos = pv._normalizar(_camada(LACO, FURO_FORA), VEG, dados.EPSG)
    r = info["invalidas"]
    assert (r["reparadas"], r["sem_medida"]) == (2, 1)
    assert r["diferenca_area_ha"] == pytest.approx(0.04, rel=5e-3)
    (aviso,) = _reparo(avisos)
    assert "2 feições inválidas foram reparadas" in aviso
    assert "a área mudou +0,04" in aviso and "não é bem definida" in aviso


def test_ganho_e_perda_nao_se_anulam():
    _, info, avisos = pv._normalizar(_camada(FURO_FORA, PARTE_DENTRO), VEG, dados.EPSG)
    r = info["invalidas"]
    assert r["ganho_ha"] == pytest.approx(0.04, rel=5e-3)
    assert r["perda_ha"] == pytest.approx(0.04, rel=5e-3)
    (aviso,) = _reparo(avisos)
    assert "ganharam 0,04" in aviso and "perderam 0,04" in aviso and "não mudou" not in aviso


def _base_com_invalida(tmp_path):
    base = dados.criar_base(tmp_path / "base.gpkg")
    veg = gpd.read_file(base, layer=VEG)
    extra = gpd.GeoDataFrame(geometry=[MultiPolygon([_deslocar(FURO_FORA)])], crs=dados.CRS)
    extra = extra.to_crs(veg.crs)
    gpd.GeoDataFrame(
        geometry=[*veg.geometry, *extra.geometry], crs=veg.crs
    ).to_file(base, layer=VEG, driver="GPKG", geometry_type="MultiPolygon")  # fmt: skip
    return base


def _manifesto(pasta, versao):
    return json.loads((pasta / "versoes" / versao / "manifesto.json").read_text(encoding="utf-8"))


def test_manifesto_e_aviso_em_todas_as_versoes(tmp_path):
    base, pasta = _base_com_invalida(tmp_path), tmp_path / "ponte"
    _propor(pasta, _linha((300, 300, 500, 500)))
    r1 = _aplicar(base, pasta)
    _propor(pasta, _linha((300, 300, 500, 500)), _linha((600, 600, 800, 800), ano=2024))
    r2 = _aplicar(base, pasta)
    for r in (r1, r2):
        (aviso,) = _reparo(r["avisos"])
        manifesto = _manifesto(pasta, r["versao"])
        assert aviso in manifesto["avisos"]
        assert manifesto["reparos"][VEG]["reparadas"] == 1
    assert _manifesto(pasta, "v0000")["normalizacao"][VEG]["invalidas"]["reparadas"] == 1


def test_base_valida_sem_chave_nova_no_manifesto(tmp_path):
    base, pasta = dados.criar_base(tmp_path / "base.gpkg"), tmp_path / "ponte"
    _propor(pasta, _linha((300, 300, 500, 500)))
    r = _aplicar(base, pasta)
    assert not _reparo(r["avisos"]) and "reparos" not in _manifesto(pasta, "v0001")
