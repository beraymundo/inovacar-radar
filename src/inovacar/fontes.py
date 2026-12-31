"""Obtenção de dados abertos: limite municipal, imóveis do CAR, PRODES e cobertura do solo.

Todas as funções recebem o código IBGE (7 dígitos) e o caminho de saída, e só usam fontes
abertas, sem conta. Dados pessoais (nome, CPF) nunca são mantidos: os imóveis passam por uma
lista de colunas permitidas.
"""

from __future__ import annotations

import argparse
import json
import math
import ssl
import time
from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from shapely.geometry import box

URL_IBGE_MALHA = "https://servicodados.ibge.gov.br/api/v3/malhas/municipios/{codigo}"
URL_IBGE_LOCALIDADE = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios/{codigo}"
URL_CAR_WFS = "https://geoserver.car.gov.br/geoserver/sicar/wfs"
URL_PRODES_WFS = "https://terrabrasilis.dpi.inpe.br/geoserver/{ws}/ows"
URL_SINAFLOR_WFS = (
    "https://pamgia.ibama.gov.br/server/services/SINAFLORGEO/sinaflor_proj_externo_merge_a/"
    "MapServer/WFSServer"
)
CAMADA_SINAFLOR = "sinaflor_proj_externo_merge_a"
URL_WORLDCOVER = (
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/{versao}/{ano}/map/"
    "ESA_WorldCover_10m_{ano}_{versao}_{tile}_Map.tif"
)
# MapBiomas Brasil, Coleção 10 (2019-2024), COG de 30 m em espelho público no Source Cooperative
# (terceiros: WRI; não é o canal oficial do MapBiomas). O acesso anônimo ao bucket oficial
# (storage.googleapis.com/mapbiomas-public) devolve 403. Ver docs/dados.md.
URL_MAPBIOMAS = (
    "https://data.source.coop/tristangruppwri/mapbiomas/mapbiomas-brazil/"
    "mapbiomas_brazil_{ano}/mapbiomas_brazil_{ano}.tif"
)

URL_GEOBASES_WFS = "https://ide.geobases.es.gov.br/geoserver/ows"
CAMADA_IJSN_USO = "geonode:ijsn_map_uso_solo_es_2019_20200"
COLUNAS_IJSN = ["cod_ibge", "codigo", "classe", "legenda", "area_ha"]

CRS_GEOGRAFICO = "EPSG:4674"  # SIRGAS 2000

# Única lista de colunas mantidas dos imóveis (sem nome, sem CPF).
COLUNAS_IMOVEIS = ["cod_imovel", "area", "condicao", "status_imovel", "tipo_imovel", "m_fiscal"]
COLUNAS_PRODES = ["year", "class_name", "main_class", "area_km", "image_date", "state"]

# Autorizacoes do Sinaflor: unica lista de colunas mantidas. Nome do detentor, CPF/CNPJ (mesmo
# mascarado) e nome do empreendimento NUNCA sao mantidos. `nu_car_imovel` e so de uso interno.
COLUNAS_AUTORIZACOES = [
    "objectid", "origem", "nu_autorizacao", "tipo_atividade", "nm_orgao", "municipio", "uf",
    "dt_valid_inicio", "dt_valid_fim", "status_autorizacao", "nu_car_imovel", "area_pamgia_ha",
    "bioma_pamgia", "dt_atualizacao",
]  # fmt: skip
CAMPOS_DATA_AUTORIZACAO = ("dt_valid_inicio", "dt_valid_fim", "dt_atualizacao")

BIOMA_PRODES = {
    "cerrado": "prodes-cerrado-nb",
    "mata_atlantica": "prodes-mata-atlantica-nb",
    "amazonia": "prodes-amazon-nb",
    "caatinga": "prodes-caatinga-nb",
    "pampa": "prodes-pampa-nb",
    "pantanal": "prodes-pantanal-nb",
}
# Nome da camada anual em cada workspace; o da Amazônia é diferente dos demais.
CAMADA_PRODES_PADRAO = "yearly_deforestation"
CAMADA_PRODES = {"amazonia": "yearly_deforestation_biome"}

# Classes MapBiomas Coleção 10 consideradas vegetação nativa: 3 formação florestal, 4 formação
# savânica, 5 mangue, 6 floresta alagável, 11 área úmida, 12 formação campestre, 49 restinga
# arbórea, 50 restinga herbácea. Fora: 9 silvicultura, 15 pastagem, 21 mosaico de usos, agricultura.
CLASSES_NATIVAS_MAPBIOMAS = [3, 4, 5, 6, 11, 12, 49, 50]

# Classes ESA WorldCover consideradas vegetação nativa (10 árvores, 20 arbustos,
# 90 áreas úmidas herbáceas, 95 mangue). A classe 30 (campo) mistura pasto e campo nativo.
CLASSES_NATIVAS_WORLDCOVER = [10, 20, 90, 95]

TIMEOUT = 120


class FonteIndisponivel(RuntimeError):
    """A fonte não pôde ser obtida sem conta ou captcha."""


class _AdaptadorTlsAntigo(HTTPAdapter):
    """O servidor do CAR só aceita suítes TLS 1.2 RSA antigas; relaxa só o nível de segurança."""

    def init_poolmanager(self, *args, **kwargs):
        ctx = ssl.create_default_context()
        ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
        kwargs["ssl_context"] = ctx
        super().init_poolmanager(*args, **kwargs)


def sessao_http() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = "inovacar/0.1 (prototipo de codigo aberto)"
    s.mount("https://geoserver.car.gov.br", _AdaptadorTlsAntigo())
    return s


def _get(
    sessao: requests.Session, url: str, params: dict | None = None, tentativas: int = 4,
    timeout: float = TIMEOUT,
):
    ultimo = None
    for i in range(tentativas):
        try:
            r = sessao.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return r
        except requests.RequestException as e:  # rede instável: tenta de novo
            ultimo = e
            time.sleep(2 * (i + 1))
    raise FonteIndisponivel(f"Falha ao acessar {url}: {ultimo}")


def _salvar(gdf: gpd.GeoDataFrame, saida: Path, camada: str) -> Path:
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    if saida.exists():
        saida.unlink()
    gdf.to_file(saida, layer=camada, driver="GPKG")
    return saida


# --------------------------------------------------------------------------- limite


def baixar_limite(codigo_ibge: int | str, saida: Path, sessao=None) -> Path:
    """Limite do município (API de malhas do IBGE) em GeoPackage, SIRGAS 2000."""
    sessao = sessao or sessao_http()
    codigo = str(codigo_ibge)
    r = _get(
        sessao,
        URL_IBGE_MALHA.format(codigo=codigo),
        {"formato": "application/vnd.geo+json", "qualidade": "maxima"},
    )
    gdf = gpd.GeoDataFrame.from_features(r.json()["features"], crs=CRS_GEOGRAFICO)
    if gdf.empty:
        raise FonteIndisponivel(f"IBGE não devolveu geometria para {codigo}")
    gdf = gdf.dissolve().reset_index(drop=True)
    gdf["codigo_ibge"] = int(codigo)
    try:
        nome = _get(sessao, URL_IBGE_LOCALIDADE.format(codigo=codigo)).json()["nome"]
    except (FonteIndisponivel, KeyError, ValueError):
        nome = ""
    gdf["nome"] = nome
    return _salvar(gdf[["codigo_ibge", "nome", "geometry"]], saida, "limite")


# --------------------------------------------------------------------------- WFS genérico


def _paginar_wfs(
    sessao, url: str, camada: str, cql: str, tam_pagina: int = 2000, extra: dict | None = None
) -> list[gpd.GeoDataFrame]:
    """Lê todas as páginas de um WFS 2.0 em GeoJSON (paginação por startIndex)."""
    partes: list[gpd.GeoDataFrame] = []
    inicio = 0
    while True:
        params = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": camada,
            "outputFormat": "application/json",
            "cql_filter": cql,
            "count": tam_pagina,
            "startIndex": inicio,
        }
        params.update(extra or {})
        dados = _get(sessao, url, params).json()
        feicoes = dados.get("features", [])
        if feicoes:
            partes.append(gpd.GeoDataFrame.from_features(feicoes, crs=CRS_GEOGRAFICO))
        if len(feicoes) < tam_pagina:
            break
        inicio += tam_pagina
    return partes


def _concatenar(partes: list[gpd.GeoDataFrame], colunas: list[str]) -> gpd.GeoDataFrame:
    if not partes:
        return gpd.GeoDataFrame({c: [] for c in colunas}, geometry=[], crs=CRS_GEOGRAFICO)
    gdf = gpd.GeoDataFrame(
        pd.concat(partes, ignore_index=True), geometry="geometry", crs=CRS_GEOGRAFICO
    )
    existentes = [c for c in colunas if c in gdf.columns]
    return gdf[[*existentes, "geometry"]]


# --------------------------------------------------------------------------- imóveis do CAR


def baixar_imoveis(
    codigo_ibge: int | str, uf: str, saida: Path, sessao=None, tam_pagina: int = 2000
) -> Path:
    """Imóveis do CAR do município (WFS público do Sicar), sem nome nem CPF."""
    sessao = sessao or sessao_http()
    camada = f"sicar:sicar_imoveis_{uf.lower()}"
    partes = _paginar_wfs(
        sessao,
        URL_CAR_WFS,
        camada,
        f"cod_municipio_ibge={int(codigo_ibge)}",
        tam_pagina,
        {"sortBy": "cod_imovel", "srsName": CRS_GEOGRAFICO},
    )
    gdf = _concatenar(partes, COLUNAS_IMOVEIS)
    return _salvar(gdf, saida, "imoveis")


# ------------------------------------------------------------------- autorizações (Sinaflor)


def _data_iso(valor) -> str | None:
    """'28/06/2023 03:00:00' (ou ISO) -> '2023-06-28'; None se vazio ou ilegível."""
    if valor is None or (isinstance(valor, float) and math.isnan(valor)):
        return None
    texto = str(valor).strip()
    if not texto or texto.lower() in ("none", "nan", "nat"):
        return None
    for formato, tam in (("%d/%m/%Y %H:%M:%S", 19), ("%d/%m/%Y", 10), ("%Y-%m-%d", 10)):
        try:
            return datetime.strptime(texto[:tam], formato).date().isoformat()
        except ValueError:
            continue
    try:
        return pd.Timestamp(texto).date().isoformat()
    except (ValueError, TypeError):
        return None


def limpar_autorizacoes(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Mantém só as colunas permitidas, datas em ISO e sem repetição de `objectid`.

    Descarta nome do detentor, CPF/CNPJ e nome do empreendimento (e qualquer outra coluna).
    """
    if gdf.empty:
        return gpd.GeoDataFrame(
            {c: [] for c in COLUNAS_AUTORIZACOES}, geometry=[], crs=CRS_GEOGRAFICO
        )
    gdf = gdf.copy()
    for c in COLUNAS_AUTORIZACOES:
        if c not in gdf.columns:
            gdf[c] = None
    for c in CAMPOS_DATA_AUTORIZACAO:
        gdf[c] = gdf[c].map(_data_iso)
    gdf = gdf[[*COLUNAS_AUTORIZACOES, "geometry"]]
    gdf = gdf[~gdf.geometry.isna()]
    return gdf.drop_duplicates(subset="objectid").reset_index(drop=True)


def _contar_wfs(sessao, url: str, camada: str, bbox_param: str) -> int:
    """Contagem esperada no servidor (resultType=hits); 0 se a resposta não trouxer o número."""
    import re

    r = _get(
        sessao, url,
        {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": camada,
         "resultType": "hits", "bbox": bbox_param},
        tentativas=5, timeout=300,
    )  # fmt: skip
    m = re.search(r'numberMatched="(\d+)"', r.text)
    return int(m.group(1)) if m else 0


def _ler_paginas_autorizacoes(
    sessao, bbox_param: str, tam_pagina: int, esperado: int
) -> list[gpd.GeoDataFrame]:
    partes: list[gpd.GeoDataFrame] = []
    inicio = 0
    while inicio < max(esperado, 1):
        params = {
            "service": "WFS", "version": "2.0.0", "request": "GetFeature",
            "typeNames": CAMADA_SINAFLOR, "outputFormat": "GEOJSON", "bbox": bbox_param,
            "count": tam_pagina, "startIndex": inicio,
        }  # fmt: skip
        feicoes = _get(sessao, URL_SINAFLOR_WFS, params, tentativas=5, timeout=300).json()[
            "features"
        ]
        if feicoes:
            partes.append(gpd.GeoDataFrame.from_features(feicoes, crs=CRS_GEOGRAFICO))
        if len(feicoes) < tam_pagina:
            break
        inicio += tam_pagina
    return partes


def baixar_autorizacoes(
    bbox: tuple[float, float, float, float],
    saida: Path,
    sessao=None,
    tam_pagina: int = 200,
    rodadas: int = 3,
) -> Path:
    """Autorizações de supressão do Sinaflor/Ibama (WFS público) dentro de `bbox`.

    `bbox` = (oeste, sul, leste, norte) em graus (SIRGAS 2000). O serviço espera a ordem
    latitude/longitude e é lento e às vezes incompleto: confere a contagem baixada com a
    esperada (`resultType=hits`) e repete até `rodadas` vezes. Grava só as colunas de
    COLUNAS_AUTORIZACOES (sem nome nem CPF) em `saida` e, ao lado, `<saida>.json` com a data da
    consulta, a contagem esperada e a baixada. Licença de uso: não encontrada (docs/dados.md).
    """
    sessao = sessao or sessao_http()
    inicio_t = time.time()
    oeste, sul, leste, norte = bbox
    bbox_param = f"{sul},{oeste},{norte},{leste},EPSG:4674"  # o WFS usa lat,lon neste CRS
    esperado = _contar_wfs(sessao, URL_SINAFLOR_WFS, CAMADA_SINAFLOR, bbox_param)
    acumulado = gpd.GeoDataFrame()
    tentativas = 0
    for _ in range(max(1, rodadas)):
        tentativas += 1
        partes = _ler_paginas_autorizacoes(sessao, bbox_param, tam_pagina, esperado)
        novo = limpar_autorizacoes(_concatenar(partes, [c for c in COLUNAS_AUTORIZACOES]))
        acumulado = limpar_autorizacoes(pd.concat([acumulado, novo], ignore_index=True)) if len(
            acumulado
        ) else novo
        if len(acumulado) >= esperado:
            break
    gdf = acumulado
    completo = len(gdf) >= esperado
    if not completo:
        print(f"AVISO: autorizacoes incompletas: {len(gdf)} baixadas de {esperado} esperadas.")
    saida = _salvar(gdf, saida, "autorizacoes")
    saida.with_name(saida.name + ".json").write_text(
        json.dumps(
            {
                "fonte": f"{URL_SINAFLOR_WFS} ({CAMADA_SINAFLOR})",
                "data_consulta": datetime.now(UTC).date().isoformat(),
                "bbox_oeste_sul_leste_norte": list(bbox),
                "n_esperado_servidor": esperado,
                "n_baixado": int(len(gdf)),
                "completo": bool(completo),
                "rodadas": tentativas,
                "tempo_s": round(time.time() - inicio_t, 1),
                "licenca": "nao encontrada",
            },
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )  # fmt: skip
    return saida


# --------------------------------------------------------------------------- PRODES


def baixar_prodes(
    bioma: str,
    bbox: tuple[float, float, float, float],
    saida: Path,
    sessao=None,
    ano_minimo: int | None = None,
    tam_pagina: int = 5000,
) -> Path:
    """Desmatamento anual do PRODES (WFS do INPE) dentro do retângulo (lon/lat), com o ano."""
    sessao = sessao or sessao_http()
    ws = BIOMA_PRODES[bioma]
    x0, y0, x1, y1 = bbox
    cql = f"BBOX(geom,{x0},{y0},{x1},{y1},'EPSG:4326')"
    if ano_minimo:
        cql += f" AND year>={int(ano_minimo)}"
    partes = _paginar_wfs(
        sessao,
        URL_PRODES_WFS.format(ws=ws),
        f"{ws}:{CAMADA_PRODES.get(bioma, CAMADA_PRODES_PADRAO)}",
        cql,
        tam_pagina,
        {"sortBy": "uuid", "srsName": CRS_GEOGRAFICO},
    )
    gdf = _concatenar(partes, COLUNAS_PRODES)
    return _salvar(gdf, saida, "prodes")


def hectares_dentro(gdf: gpd.GeoDataFrame, limite: gpd.GeoDataFrame, epsg: int) -> float:
    """Área (ha) das feições dentro do limite, calculada na projeção métrica `epsg`."""
    if gdf.empty:
        return 0.0
    a = gdf.to_crs(epsg).geometry.make_valid()
    lim = limite.to_crs(epsg).geometry.make_valid().union_all()
    return float(a.intersection(lim).area.sum() / 10_000)


# --------------------------------------------------------------------------- cobertura


def tiles_worldcover(bbox: tuple[float, float, float, float]) -> list[str]:
    """Nomes dos blocos de 3 x 3 graus (canto sudoeste) que cobrem o retângulo."""
    x0, y0, x1, y1 = bbox
    nomes = []
    for lat in range(math.floor(y0 / 3) * 3, math.floor(y1 / 3) * 3 + 1, 3):
        for lon in range(math.floor(x0 / 3) * 3, math.floor(x1 / 3) * 3 + 1, 3):
            ns = "N" if lat >= 0 else "S"
            ew = "E" if lon >= 0 else "W"
            nomes.append(f"{ns}{abs(lat):02d}{ew}{abs(lon):03d}")
    return nomes


def baixar_worldcover(
    bbox: tuple[float, float, float, float],
    saida: Path,
    ano: int = 2021,
    versao: str = "v200",
    margem: float = 0.005,
) -> Path:
    """Recorta o ESA WorldCover 10 m (COG público na AWS, CC BY 4.0) para o retângulo."""
    import rasterio
    from rasterio.merge import merge

    x0, y0, x1, y1 = bbox
    area = (x0 - margem, y0 - margem, x1 + margem, y1 + margem)
    urls = [URL_WORLDCOVER.format(versao=versao, ano=ano, tile=t) for t in tiles_worldcover(area)]
    abertos = [rasterio.open(u) for u in urls]
    try:
        dados, transform = merge(abertos, bounds=area, nodata=0)
        perfil = abertos[0].profile
    finally:
        for d in abertos:
            d.close()
    perfil.update(
        driver="GTiff",
        height=dados.shape[1],
        width=dados.shape[2],
        transform=transform,
        compress="deflate",
        tiled=True,
        blockxsize=256,
        blockysize=256,
        nodata=0,
    )
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(saida, "w", **perfil) as dst:
        dst.write(dados)
    return saida


def baixar_mapbiomas(
    bbox: tuple[float, float, float, float],
    saida: Path,
    ano: int = 2024,
    url: str | None = None,
    margem: float = 0.005,
) -> Path:
    """Recorta o MapBiomas Brasil (Coleção 10, 30 m) para o retângulo (lon/lat).

    Lê só a janela do COG (espelho público do Source Cooperative, sem conta). O valor dos
    pixels é o código nacional da legenda do MapBiomas. `url` permite apontar outro COG.
    """
    import rasterio
    from rasterio.errors import RasterioIOError
    from rasterio.windows import from_bounds

    url = url or URL_MAPBIOMAS.format(ano=ano)
    x0, y0, x1, y1 = bbox
    area = (x0 - margem, y0 - margem, x1 + margem, y1 + margem)
    try:
        with rasterio.open(url) as src:
            janela = from_bounds(*area, transform=src.transform).round_offsets().round_lengths()
            dados = src.read(1, window=janela, boundless=False)
            perfil = src.profile
            transform = src.window_transform(janela)
            tags = src.tags()
    except RasterioIOError as e:
        raise FonteIndisponivel(f"MapBiomas {ano}: não foi possível ler {url}: {e}") from e
    perfil.update(
        driver="GTiff",
        height=dados.shape[0],
        width=dados.shape[1],
        transform=transform,
        count=1,
        compress="deflate",
        tiled=True,
        blockxsize=256,
        blockysize=256,
    )
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(saida, "w", **perfil) as dst:
        dst.write(np.asarray(dados), 1)
        dst.update_tags(**{k: v for k, v in tags.items() if k.startswith(("CLASS_", "MAPBIOMAS"))})
    return saida


# --------------------------------------------------------------------- uso do solo do ES (IJSN)


def baixar_ijsn_uso_solo(
    codigo_ibge: int | str, saida: Path, sessao=None, tam_pagina: int = 2000
) -> Path:
    """Uso e cobertura do solo do ES 2019-2020 (IJSN, WFS do Geobases), um município.

    Geometrias como publicadas, pedidas em SIRGAS 2000. Termos de uso em docs/dados.md.
    """
    sessao = sessao or sessao_http()
    partes = _paginar_wfs(
        sessao,
        URL_GEOBASES_WFS,
        CAMADA_IJSN_USO,
        f"cod_ibge={int(codigo_ibge)}",
        tam_pagina,
        {"sortBy": "fid", "srsName": CRS_GEOGRAFICO},
    )
    return _salvar(_concatenar(partes, COLUNAS_IJSN), saida, "uso_solo")


# --------------------------------------------------------------------------- orquestração


def baixar_area(
    codigo_ibge: int | str,
    uf: str,
    bioma: str,
    pasta: Path,
    ano_prodes_minimo: int | None = 2020,
) -> dict[str, Path]:
    """Baixa limite, imóveis, PRODES e cobertura de um município para `pasta`."""
    pasta = Path(pasta)
    sessao = sessao_http()
    out = {"limite": baixar_limite(codigo_ibge, pasta / "limite.gpkg", sessao)}
    bbox = tuple(gpd.read_file(out["limite"]).total_bounds)
    out["imoveis"] = baixar_imoveis(codigo_ibge, uf, pasta / "imoveis.gpkg", sessao)
    out["prodes"] = baixar_prodes(
        bioma, bbox, pasta / "prodes.gpkg", sessao, ano_minimo=ano_prodes_minimo
    )
    out["cobertura"] = baixar_worldcover(bbox, pasta / "cobertura.tif")
    try:
        out["mapbiomas"] = baixar_mapbiomas(bbox, pasta / "mapbiomas.tif")
    except FonteIndisponivel as e:  # opcional: o WorldCover basta para seguir
        print("aviso:", e)
    return out


def bbox_do_limite(caminho: Path) -> tuple[float, float, float, float]:
    return tuple(gpd.read_file(caminho).to_crs(CRS_GEOGRAFICO).total_bounds)


def _retangulo(bbox):  # utilidade para testes e mapas
    return box(*bbox)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Baixa os dados abertos de um município.")
    p.add_argument("--codigo-ibge", required=True)
    p.add_argument("--uf", required=True)
    p.add_argument("--bioma", required=True, choices=sorted(BIOMA_PRODES))
    p.add_argument("--saida", required=True, type=Path)
    a = p.parse_args(argv)
    for nome, caminho in baixar_area(a.codigo_ibge, a.uf, a.bioma, a.saida).items():
        print(nome, caminho)


if __name__ == "__main__":
    main()
