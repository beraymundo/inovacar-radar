import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
from shapely.geometry import Point

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import tamanho_fila as tf


def test_para_somar_conta_da_maior_para_a_menor():
    a = np.array([1.0, 5.0, 2.0, 2.0])
    assert [tf.para_somar(a, p) for p in (0.5, 0.7, 0.8, 1.0)] == [1, 2, 3, 4]
    assert tf.para_somar(np.array([]), 0.5) == 0


def test_medir_separa_perda_antiga(tmp_path):
    arquivos = []
    for i, (areas, marcas) in enumerate([([5, 2], [tf.ANTIGA, None]), ([3], [""])]):
        arq = tmp_path / f"{i}.gpkg"
        gpd.GeoDataFrame(
            {"area_ha": [float(x) for x in areas], "a_conferir": marcas},
            geometry=[Point(0, 0)] * len(areas), crs=4674,
        ).to_file(arq, layer="proposta")  # fmt: skip
        arquivos.append(arq)
    r = tf.medir(arquivos)
    assert (r["municipios_com_proposta"], r["manchas"], r["area_ha"]) == (2, 3, 10)
    assert r["perda_antiga"] == {"n": 1, "area_ha": 5}
    assert r["aceitaveis_em_lote"] == {"n": 2, "area_ha": 5}
    assert r["manchas_que_somam"]["80%"] == 2
