"""As conferencias do `aplicar` aguentam arredondamento e ainda pegam erro de verdade."""

import pytest
import shapely

from inovacar import ponte_esquema as pe
from inovacar import ponte_versoes as pv
from tests import ponte_dados as dados

# contornos inventados; coordenadas exatas, porque arredondar esconde a falha
VEG = (
    "01060000000100000001030000000100000007000000B1D26E44A10A46C00AC5323C8E4619C09C352AA7130A46"
    "C0E937C563F84419C04DDBDF66070A46C00804FB7A334519C02275F838320A46C007A15666244619C0890C2A04"
    "190A46C0E1C1D7B9E84519C0D887BBE3100A46C0F3C06183304619C0B1D26E44A10A46C00AC5323C8E4619C0"
)
MANCHA = (
    "01060000000100000001030000000100000006000000E5F87121380A46C0ED4191F8144519C02A0E179B0F0A46"
    "C0F9FF44BC2A4619C080B569320B0A46C0DB62D83AFD4419C03861CD800A0A46C00CFF4D93D14519C042E960DE"
    "180A46C0B355ACFE114A19C0E5F87121380A46C0ED4191F8144519C0"
)
ANTR = (
    "01060000000100000001030000000100000020000000A6E62CB6310A46C0AA8E34827D4119C0E2117ABB440946"
    "C053BCE7247A4119C0969A05AD430946C0F9A0BB56005419C0770ED4A9300A46C0EA2485B6035419C05EF5D947"
    "310A46C09DA60BD21C4919C037AC5F67250A46C00E2729A88A4919C08CEEC24A310A46C09F335561E94819C094"
    "B2FB50310A46C01C2100657B4819C0FEC50B21220A46C0663C18E0A84819C0648B1C6C200A46C0B4BA32983B48"
    "19C09E29A0E9130A46C07758D269AA4719C04DFC8071130A46C004929754004719C09001D1320E0A46C05D849F"
    "0B004719C06E834767FE0946C06754B5C5D04619C0BE0C14FC290A46C06725AA9C9B4619C0D887BBE3100A46C0"
    "F3C06183304619C02108FEF4000A46C0EF883D10D04519C0890C2A04190A46C0E1C1D7B9E84519C0BAB2F67231"
    "0A46C008109391224619C0BFA0DC73310A46C05F474CAF124619C02DF4CDAE010A46C0E438495D254519C04DDB"
    "DF66070A46C00804FB7A334519C09C352AA7130A46C0E937C563F84419C03A6259CD120A46C00C863B02C34419"
    "C001F381C90B0A46C08E493EFB2D4419C0507D014A2D0A46C0F11B6A6A014519C0C5FD1D941C0A46C053F438F7"
    "104419C0437D7E87310A46C0A96CAD73B74419C07B4F668E310A46C09DEFFA4B3D4419C0298AA8C42B0A46C0C9"
    "3DC865CD4319C045B93190310A46C05E8BD98C1D4419C0A6E62CB6310A46C0AA8E34827D4119C0"
)


def _camada(*geoms):
    return dados.gpd.GeoDataFrame(geometry=list(geoms), crs=pe.CRS_PONTE)


def _calcular(veg, mancha, antr):
    v, a, m = _camada(veg), _camada(antr), [mancha]
    v1, a1, calculo = pv._calcular(v, a, [{"id_mancha": "x"}], m, dados.EPSG)
    return v, a, v1, a1, calculo, m


def test_arredondamento_nao_para_o_aplicar():
    caso = _calcular(*(shapely.from_wkb(g) for g in (VEG, MANCHA, ANTR)))
    pv._conferir(*caso, dados.EPSG)


def test_retirada_minima_nao_para_o_aplicar():
    """Ponta de triangulo sobre um quadrado de 1 km: cerca de 49 m2 retirados."""
    x, y = 601000, 9300000
    formas = dados.gpd.GeoSeries(
        [
            shapely.Polygon([(x, y), (x, y + 1000), (x - 1000, y + 1000), (x - 1000, y)]),
            shapely.Polygon(
                [(600090.248, 9301109), (599819.035, 9300444.942), (599897.257, 9300639.567)]
            ),
            shapely.box(605000, y, 606000, y + 1000),
        ],
        crs=dados.CRS,
    ).to_crs(pe.CRS_PONTE)
    caso = _calcular(*(pe.multipoligono(g) for g in formas))
    pv._conferir(*caso, dados.EPSG)


@pytest.mark.parametrize("lado_m", [1.0, 3.0])
def test_erro_de_poucos_metros_quadrados_ainda_para(lado_m):
    """Numa mancha de 1 ha, um furo de 1 m2 a mais na vegetacao nova tem de ser recusado."""
    formas = dados.gpd.GeoSeries(
        [
            shapely.box(600000, 9300000, 601000, 9301000),
            shapely.box(600100, 9300100, 600200, 9300200),
            shapely.box(605000, 9300000, 606000, 9301000),
            shapely.box(600500, 9300500, 600500 + lado_m, 9300500 + lado_m),
        ],
        crs=dados.CRS,
    ).to_crs(pe.CRS_PONTE)
    veg, mancha, antr, furo = (pe.multipoligono(g) for g in formas)
    v, a, v1, a1, calculo, m = _calcular(veg, mancha, antr)
    pv._conferir(v, a, v1, a1, calculo, m, dados.EPSG)
    v1.geometry = [pe.multipoligono(g.difference(furo)) for g in v1.geometry]
    with pytest.raises(ValueError, match="Checagem falhou"):
        pv._conferir(v, a, v1, a1, calculo, m, dados.EPSG)
