import numpy as np
import rasterio
from rasterio.transform import from_origin

from inovacar.base_atualizada import gerar_base_atualizada

CRS = "EPSG:31983"


def _grava(caminho, dados, res, dtype):
    t = from_origin(500000, 9000000, res, res)
    nodata = 255 if dtype == "uint8" else 0
    with rasterio.open(
        caminho, "w", driver="GTiff", dtype=dtype, count=1, height=dados.shape[0],
        width=dados.shape[1], crs=CRS, transform=t, nodata=nodata,
    ) as d:  # fmt: skip
        d.write(dados.astype(dtype), 1)


def test_base_atualizada(tmp_path):
    # base 30 m 20x20 (=60x60 px de 10 m); metade esquerda classe 3 (nativa), resto 15
    cob = np.full((20, 20), 15)
    cob[:, :10] = 3
    _grava(tmp_path / "cob.tif", cob, 30, "int32")
    perda = np.zeros((60, 60), np.uint8)
    perda[0:10, 0:10] = 1  # 100 px dentro da vegetacao
    perda[0:10, 40:50] = 1  # fora da vegetacao: nao conta
    _grava(tmp_path / "perda.tif", perda, 10, "uint8")
    r = gerar_base_atualizada(tmp_path / "cob.tif", tmp_path / "perda.tif", [3],
                              tmp_path / "base.tif", faixa=16)  # fmt: skip
    assert r["vegetacao_base_ha"] == 18.0  # 60*30 px *0.01 ha
    assert r["vegetacao_removida_ha"] == 1.0
    assert r["vegetacao_atualizada_ha"] == 17.0
    assert abs(r["indice_defasagem_pct"] - 5.556) < 0.01
    with rasterio.open(tmp_path / "base.tif") as s:
        a = s.read(1)
    assert a[0, 0] == 2 and a[20, 0] == 1 and a[0, 40] == 0
    assert (a == 1).sum() * 0.01 == 17.0
