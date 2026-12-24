"""Municipios que fazem divisa com um centro, pela malha do IBGE (regra em docs/regiao_contigua.md).

python scripts/vizinhos_ibge.py
"""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import shapely

from inovacar import fontes

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "dados" / "regiao_ma" / "fontes"
CENTRO = "2105922"
UFS = ("21", "22")  # MA e PI: o centro fica no leste do MA
URL = "https://servicodados.ibge.gov.br/api/v3/malhas/estados/{uf}"


def vizinhos(malha: gpd.GeoDataFrame, centro: str) -> list[str]:
    """Codigos cujo contorno tem trecho (comprimento > 0) em comum com o do centro."""
    geom = dict(zip(malha["codarea"].astype(str), malha.geometry, strict=True))
    borda = geom[centro].boundary
    return sorted(
        c for c, g in geom.items() if c != centro and borda.intersection(g.boundary).length > 0
    )


def main() -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    sessao = fontes.sessao_http()
    partes = []
    for uf in UFS:
        destino = PASTA / f"malha_{uf}_maxima.geojson"
        if not destino.exists():
            r = fontes._get(sessao, URL.format(uf=uf), {
                "intrarregiao": "municipio", "formato": "application/vnd.geo+json",
                "qualidade": "maxima",
            }, timeout=600)  # fmt: skip
            destino.write_bytes(r.content)
        feicoes = json.loads(destino.read_text(encoding="utf-8"))["features"]
        partes += feicoes
    malha = gpd.GeoDataFrame.from_features(partes, crs=fontes.CRS_GEOGRAFICO)
    malha.geometry = shapely.make_valid(malha.geometry.values)
    lista = vizinhos(malha, CENTRO)
    geom = dict(zip(malha["codarea"].astype(str), malha.geometry, strict=True))
    borda = geom[CENTRO].boundary
    coberta = shapely.union_all([borda.intersection(geom[c].boundary) for c in lista]).length
    print(json.dumps({
        "vizinhos": lista,
        "fracao_do_contorno_coberta": coberta / borda.length,
        "comprimentos_graus": {c: borda.intersection(geom[c].boundary).length for c in lista},
    }, indent=1))  # fmt: skip


if __name__ == "__main__":
    main()
