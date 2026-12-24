import geopandas as gpd

from inovacar import fontes


class _Resposta:
    def __init__(self, dados):
        self.dados = dados

    def raise_for_status(self):
        pass

    def json(self):
        return self.dados


class _Sessao:
    def __init__(self):
        self.pedidos = []

    def get(self, url, params=None, timeout=None):
        self.pedidos.append(params)
        anel = [[-40.7, -20.0], [-40.6, -20.0], [-40.6, -20.1], [-40.7, -20.0]]
        feicao = {
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [anel]},
            "properties": {"cod_ibge": 3204559, "classe": "Pastagem", "outra": "x"},
        }
        return _Resposta({"features": [feicao] if len(self.pedidos) < 3 else []})


def test_baixar_ijsn_pagina_filtra_municipio_e_colunas(tmp_path):
    sessao = _Sessao()
    saida = fontes.baixar_ijsn_uso_solo(3204559, tmp_path / "u.gpkg", sessao, tam_pagina=1)
    g = gpd.read_file(saida)
    assert len(g) == 2
    assert list(g.columns) == ["cod_ibge", "classe", "geometry"]
    assert sessao.pedidos[0]["cql_filter"] == "cod_ibge=3204559"
    assert [p["startIndex"] for p in sessao.pedidos] == [0, 1, 2]
