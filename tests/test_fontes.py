"""Testes de fontes.py: offline (sessão HTTP simulada); os de rede levam @pytest.mark.rede."""

import geopandas as gpd
import pytest
import requests
import yaml
from shapely.geometry import Polygon, box

from inovacar import fontes


class RespostaFalsa:
    def __init__(self, dados, status=200):
        self._dados = dados
        self.status_code = status

    def json(self):
        return self._dados

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class SessaoFalsa:
    """Responde por função (url, params) -> dict e guarda as chamadas."""

    def __init__(self, resposta):
        self.resposta = resposta
        self.chamadas = []

    def get(self, url, params=None, timeout=None, **kw):
        self.chamadas.append((url, dict(params or {})))
        return RespostaFalsa(self.resposta(url, params or {}))


def feicao(i, props=None):
    x = -43.5 + i * 0.001
    ring = [[x, -6.0], [x + 0.0005, -6.0], [x + 0.0005, -6.0005], [x, -6.0]]
    return {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [ring]},
        "properties": props or {},
    }


def test_limite(tmp_path, monkeypatch):
    quadrado = [[[-43.7, -6.3], [-43.3, -6.3], [-43.3, -5.7], [-43.7, -5.7], [-43.7, -6.3]]]

    def resp(url, params):
        if "malhas" in url:
            return {
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Polygon", "coordinates": quadrado},
                        "properties": {"codarea": "2105922"},
                    }
                ]
            }
        return {"nome": "Lagoa do Mato"}

    saida = fontes.baixar_limite(2105922, tmp_path / "limite.gpkg", SessaoFalsa(resp))
    gdf = gpd.read_file(saida)
    assert len(gdf) == 1
    assert gdf.nome.iloc[0] == "Lagoa do Mato"
    assert gdf.codigo_ibge.iloc[0] == 2105922
    assert gdf.crs.to_epsg() == 4674


def test_imoveis_pagina_e_descarta_pessoais(tmp_path):
    total = 5

    def resp(url, params):
        assert params["typeNames"] == "sicar:sicar_imoveis_ma"
        assert params["cql_filter"] == "cod_municipio_ibge=2105922"
        ini, n = params["startIndex"], params["count"]
        props = {
            "cod_imovel": "MA-2105922-X",
            "area": 10.5,
            "condicao": "Em análise",
            "status_imovel": "AT",
            "nome_proprietario": "Fulano de Tal",
            "cpf": "000.000.000-00",
        }
        return {"features": [feicao(i, props) for i in range(ini, min(ini + n, total))]}

    sessao = SessaoFalsa(resp)
    saida = fontes.baixar_imoveis(2105922, "MA", tmp_path / "imoveis.gpkg", sessao, tam_pagina=2)
    gdf = gpd.read_file(saida)
    assert len(gdf) == total
    assert len(sessao.chamadas) == 3  # 2 + 2 + 1
    assert "cpf" not in gdf.columns and "nome_proprietario" not in gdf.columns
    assert set(gdf.columns) <= {*fontes.COLUNAS_IMOVEIS, "geometry"}


def test_imoveis_vazio(tmp_path):
    saida = fontes.baixar_imoveis(
        1, "ES", tmp_path / "i.gpkg", SessaoFalsa(lambda u, p: {"features": []})
    )
    assert len(gpd.read_file(saida)) == 0


def test_prodes_usa_bioma_e_bbox(tmp_path):
    def resp(url, params):
        assert "prodes-mata-atlantica-nb" in url
        assert "BBOX(geom,-41.0,-20.2,-40.6,-19.9" in params["cql_filter"]
        assert "year>=2020" in params["cql_filter"]
        return {"features": [feicao(0, {"year": 2025, "class_name": "d2025", "area_km": 0.01})]}

    saida = fontes.baixar_prodes(
        "mata_atlantica",
        (-41.0, -20.2, -40.6, -19.9),
        tmp_path / "p.gpkg",
        SessaoFalsa(resp),
        ano_minimo=2020,
    )
    gdf = gpd.read_file(saida)
    assert gdf.year.tolist() == [2025]


@pytest.mark.parametrize(
    ("bioma", "camada"),
    [
        ("cerrado", "prodes-cerrado-nb:yearly_deforestation"),
        ("amazonia", "prodes-amazon-nb:yearly_deforestation_biome"),
    ],
)
def test_prodes_camada_de_cada_bioma(tmp_path, bioma, camada):
    def resp(url, params):
        assert camada.split(":")[0] in url
        assert camada in params.values()
        return {"features": [feicao(0, {"year": 2025, "class_name": "d2025", "area_km": 0.01})]}

    bbox = (-57.0, -12.5, -56.0, -12.0)
    fontes.baixar_prodes(bioma, bbox, tmp_path / "p.gpkg", SessaoFalsa(resp))


def test_falha_de_rede_vira_fonte_indisponivel(monkeypatch):
    monkeypatch.setattr(fontes.time, "sleep", lambda s: None)

    class Ruim:
        def get(self, *a, **k):
            raise requests.ConnectionError("sem rede")

    with pytest.raises(fontes.FonteIndisponivel):
        fontes._get(Ruim(), "http://x", tentativas=2)


def test_tiles_worldcover():
    assert fontes.tiles_worldcover((-43.73, -6.28, -43.31, -5.74)) == ["S09W045", "S06W045"]
    assert fontes.tiles_worldcover((-41.04, -20.23, -40.60, -19.94)) == ["S21W042"]
    # retângulo que cruza a divisa de blocos
    assert sorted(fontes.tiles_worldcover((-45.5, -6.5, -44.5, -5.5))) == [
        "S06W045",
        "S06W048",
        "S09W045",
        "S09W048",
    ]


def test_hectares_dentro_com_geometria_invalida():
    limite = gpd.GeoDataFrame(geometry=[box(-43.5, -6.5, -43.0, -6.0)], crs=4674)
    # polígono "gravata" (inválido) metade dentro do limite
    gravata = Polygon([(-43.6, -6.3), (-43.4, -6.2), (-43.4, -6.3), (-43.6, -6.2)])
    gdf = gpd.GeoDataFrame(geometry=[gravata, box(-43.3, -6.4, -43.2, -6.3)], crs=4674)
    ha = fontes.hectares_dentro(gdf, limite, 31983)
    assert ha > 0
    assert fontes.hectares_dentro(gdf.iloc[0:0], limite, 31983) == 0.0


def test_mapbiomas_arquivo_inexistente_levanta(tmp_path):
    with pytest.raises(fontes.FonteIndisponivel):
        fontes.baixar_mapbiomas(
            (-43.7, -6.3, -43.3, -5.7), tmp_path / "x.tif", url=str(tmp_path / "nao_existe.tif")
        )


def test_mapbiomas_recorte_local(tmp_path):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    origem = tmp_path / "mb.tif"
    dados = (np.arange(200 * 200, dtype="uint8").reshape(200, 200) % 5) + 1
    with rasterio.open(
        origem,
        "w",
        driver="GTiff",
        height=200,
        width=200,
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=from_origin(-44.0, -5.0, 0.01, 0.01),
        nodata=0,
    ) as dst:
        dst.write(dados, 1)
        dst.update_tags(CLASS_3="Forest Formation", MAPBIOMAS_YEAR="2024", OUTRA="x")
    saida = fontes.baixar_mapbiomas(
        (-43.5, -5.9, -43.2, -5.6), tmp_path / "saida" / "mapbiomas.tif", url=str(origem)
    )
    with rasterio.open(saida) as r:
        assert r.count == 1 and r.dtypes[0] == "uint8"
        assert 30 <= r.width <= 33 and 30 <= r.height <= 33
        assert r.tags()["CLASS_3"] == "Forest Formation" and "OUTRA" not in r.tags()
        assert r.bounds.left <= -43.5 and r.bounds.right >= -43.2


def test_worldcover_recorte_local(tmp_path, monkeypatch):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    # dois blocos vizinhos em latitude (a área cruza a linha de 6 graus sul)
    for tile, topo in (("S06W045", -3), ("S09W045", -6)):
        with rasterio.open(
            tmp_path / f"{tile}.tif",
            "w",
            driver="GTiff",
            height=300,
            width=300,
            count=1,
            dtype="uint8",
            crs="EPSG:4326",
            transform=from_origin(-45, topo, 0.01, 0.01),
        ) as dst:
            dst.write(np.full((1, 300, 300), 10, dtype="uint8"))
    monkeypatch.setattr(fontes, "URL_WORLDCOVER", str(tmp_path) + "/{tile}.tif")
    saida = fontes.baixar_worldcover((-43.7, -6.3, -43.3, -5.7), tmp_path / "cob.tif", margem=0)
    with rasterio.open(saida) as r:
        assert r.crs.to_epsg() == 4326
        assert abs(r.res[0] - 0.01) < 1e-9
        assert (r.read(1) == 10).all()
        assert (r.width, r.height) == (40, 60)


def test_configs_sao_coerentes():
    from pathlib import Path

    raiz = Path(__file__).resolve().parent.parent
    for nome, epsg in (("lagoa_do_mato", 31983), ("santa_maria_de_jetiba", 31984)):
        cfg = yaml.safe_load((raiz / "config" / f"{nome}.yaml").read_text(encoding="utf-8"))
        assert cfg["epsg"] == epsg
        assert cfg["prodes"]["ano_referencia"] == 2025
        assert cfg["epocas"]["validacao"]["antes"][0] == "2024-06-01"
        assert cfg["cobertura"]["classes_nativas"]
        for caminho in cfg["dados"].values():
            assert not Path(caminho).is_absolute() and nome in caminho


@pytest.mark.rede
def test_rede_limite_e_imoveis(tmp_path):
    limite = fontes.baixar_limite(2105922, tmp_path / "l.gpkg")
    assert len(gpd.read_file(limite)) == 1
    sessao = fontes.sessao_http()
    r = sessao.get(
        fontes.URL_CAR_WFS,
        params={
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": "sicar:sicar_imoveis_ma",
            "count": 1,
            "outputFormat": "application/json",
            "cql_filter": "cod_municipio_ibge=2105922",
        },
        timeout=120,
    )
    assert r.json()["features"]
