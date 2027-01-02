"""Baixa das fontes publicas o que a ponte precisa e monta o mapa de referencia de uma area.

Uso, da raiz do projeto:
    python scripts/preparar_ponte.py --config config/lagoa_do_mato.yaml [--sobrescrever]

Gera (so o que ainda nao existe):
    dados/<area>/limite.gpkg            limite do municipio (IBGE; nunca e sobrescrito)
    dados/fbds/ ou dados/ijsn/          mapa de uso do solo como publicado
    dados/base_referencia/<area>.gpkg   VEGETACAO_ATUAL e AREA_ANTROPIZADA, EPSG:4674
    dados/<area>/prodes_ponte.gpkg      PRODES desde o ano seguinte ao do mapa (INPE)
    dados/<area>/deter.gpkg             alertas DETER (so Cerrado, se o YAML pedir deter_desde)
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
import shapely
import yaml

from inovacar import fontes
from inovacar import ponte_esquema as pe
from inovacar.configuracao import Configuracao, carregar
from inovacar.ponte_area import conferir_area

URL_FBDS = "https://geo.fbds.org.br/{uf}/{municipio}/USO/{arquivo}"
COBERTURA_MINIMA = 0.95  # abaixo disso, avisa: divisa que mudou ou mapa incompleto
EXT_FBDS = ("shp", "shx", "dbf", "prj", "cpg")
URL_DETER = "https://terrabrasilis.dpi.inpe.br/geoserver/{area}/ows"
# bioma -> (area do servidor, camada, coluna de geometria). So estes dois biomas entram aqui.
DETER = {
    "cerrado": ("deter-cerrado-nb", "deter-cerrado-nb:deter_cerrado", "st_multi"),
    "amazonia": ("deter-amz", "deter-amz:deter_amz", "geom"),
}

# Classe do mapa (sem acento, minuscula) -> camada. Silvicultura nao e vegetacao nativa.
CLASSES = {
    "fbds": {
        "coluna": "CLASSE_USO",
        pe.CAMADA_VEGETACAO: {"formacao florestal", "formacao nao florestal"},
        pe.CAMADA_ANTROPIZADA: {"area antropizada", "area edificada", "silvicultura"},
        "fora": {"agua"},
    },
    "ijsn": {
        "coluna": "classe",
        pe.CAMADA_VEGETACAO: {
            "mata nativa", "mata nativa em estagio inicial de regeneracao", "brejo",
        },
        pe.CAMADA_ANTROPIZADA: {
            "pastagem", "solo exposto", "area edificada", "extracao mineracao",
            "reflorestamento - eucalipto", "reflorestamento - seringueira",
            "cultivo agricola - banana", "cultivo agricola - cafe",
            "cultivo agricola - cana-de-acucar", "cultivo agricola - coco-da-baia",
            "cultivo agricola - outros cultivos permanentes",
            "cultivo agricola - outros cultivos temporarios",
        },
        # o conteudo de "Macega" e "Outros" nao foi conferido: ficam fora das duas camadas
        "fora": {"massa d'agua", "afloramento rochoso", "macega", "outros"},
    },
}  # fmt: skip


def chave(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return t.strip().lower()


def pasta_fbds(nome: str) -> str:
    """Nome da pasta do municipio no site da FBDS: maiusculas, sem acento, com "_".

    O hifen tambem vira "_", e o apostrofo some (APICUM_ACU, OLHO_DAGUA_DAS_CUNHAS).
    """
    limpo = re.sub(r"['’`´]", "", chave(re.sub(r"['’`´]", "", nome)))
    return "_".join(re.sub(r"[^a-z0-9]+", " ", limpo).upper().split())


def baixar_fbds(uf: str, nome: str, codigo: str, pasta: Path, sobrescrever=False,
                sessao=None, pasta_site: str | None = None) -> Path:  # fmt: skip
    """Shapefile de uso do solo da FBDS. Se o site recusar, pede o download manual.

    `pasta_site`: nome da pasta no site, quando nao e o nome atual do municipio.
    """
    pasta_site = pasta_site or pasta_fbds(nome)
    sessao = sessao or fontes.sessao_http()
    base = f"{uf.upper()}_{codigo}_USO"
    shp = pasta / f"{base}.shp"
    for ext in EXT_FBDS:
        destino = pasta / f"{base}.{ext}"
        if destino.exists() and not sobrescrever:
            continue
        url = URL_FBDS.format(uf=uf.upper(), municipio=pasta_site, arquivo=destino.name)
        try:
            r = sessao.get(url, timeout=120)
            if r.status_code == 404:  # ha mapa com a extensao em maiusculas no site
                r = sessao.get(url[: -len(ext)] + ext.upper(), timeout=120)
            r.raise_for_status()
            if "text/html" in r.headers.get("content-type", ""):
                raise requests.RequestException("o site devolveu uma página, não o arquivo")
        except requests.RequestException as erro:
            if ext == "cpg" and getattr(erro.response, "status_code", None) == 404:
                # so diz a codificacao do texto; falta em alguns mapas
                continue
            arquivos = ", ".join(f"{base}.{e}" for e in EXT_FBDS)
            raise fontes.FonteIndisponivel(
                f"Não consegui baixar {url} ({erro}).\nBaixe à mão, no navegador, os arquivos "
                f"{arquivos} de {url.rsplit('/', 1)[0]}/ e salve em {pasta}. Depois rode este "
                "comando de novo."
            ) from None
        pe.gravar_atomico(destino, lambda tmp, dados=r.content: tmp.write_bytes(dados))
    return shp


def poligonos(geoms):
    """Repara, separa as partes e fica so com poligonos 2D."""
    g = shapely.force_2d(pe.reparar(geoms))
    g = shapely.get_parts(shapely.get_parts(g))
    return g[(shapely.get_type_id(g) == 3) & ~shapely.is_empty(g)]


def gerar_base(mapa: Path, origem: str, limite: Path, destino: Path) -> dict:
    """Grava as duas camadas da base, recortadas ao municipio. Devolve poligonos por camada."""
    regras = CLASSES[origem]
    g = gpd.read_file(mapa)
    classes = g[regras["coluna"]].map(chave)
    conhecidas = regras["fora"] | regras[pe.CAMADA_VEGETACAO] | regras[pe.CAMADA_ANTROPIZADA]
    desconhecidas = set(classes) - conhecidas
    if desconhecidas:
        raise ValueError(f"Classes do mapa sem camada definida: {sorted(desconhecidas)}")
    lim = pe.reparar(gpd.read_file(limite).to_crs(pe.CRS_PONTE).union_all())
    shapely.prepare(lim)
    camadas = {}
    for camada in pe.CAMADAS_PONTE:
        sel = g[classes.isin(regras[camada])].to_crs(pe.CRS_PONTE)
        geo = pe.reparar(sel.geometry.values)
        borda = ~shapely.contains(lim, geo)
        geo[borda] = shapely.intersection(geo[borda], lim)
        camadas[camada] = gpd.GeoDataFrame(geometry=poligonos(geo), crs=pe.CRS_PONTE)
        if camadas[camada].empty:
            raise ValueError(f"{camada} ficou vazia: confira o mapa e o limite.")

    def escrever(tmp: Path) -> None:
        for nome, gdf in camadas.items():
            gdf.to_file(tmp, layer=nome, driver="GPKG", geometry_type="Polygon")

    pe.gravar_atomico(destino, escrever)
    return {nome: len(gdf) for nome, gdf in camadas.items()}


def cobertura_do_mapa(mapa: Path, limite: Path, epsg: int) -> float:
    """Parte da area do limite que o mapa cobre, com qualquer classe (0 a 1)."""
    geo = pe.reparar(gpd.read_file(mapa).to_crs(epsg).geometry.values)
    lim = pe.reparar(gpd.read_file(limite).to_crs(epsg).union_all())
    shapely.prepare(lim)
    borda = ~shapely.contains(lim, geo)
    geo[borda] = shapely.intersection(geo[borda], lim)
    return float(shapely.area(geo).sum() / lim.area)


def baixar_deter(limite: Path, desde: str, destino: Path, epsg: int, sessao=None,
                 bioma: str = "cerrado") -> int:  # fmt: skip
    """Alertas DETER do bioma desde `desde` (AAAA-MM-DD), recortados ao municipio.

    Devolve quantos gravou; sem nenhum alerta, devolve 0 e nao cria o arquivo.
    """
    sessao = sessao or fontes.sessao_http()
    lim = gpd.read_file(limite).to_crs(pe.CRS_PONTE)
    x0, y0, x1, y1 = lim.total_bounds
    area_wfs, camada, coluna = DETER[bioma]
    filtro = f"BBOX({coluna},{x0},{y0},{x1},{y1},'EPSG:4326') AND view_date>='{desde}'"
    partes = fontes._paginar_wfs(
        sessao, URL_DETER.format(area=area_wfs), camada, filtro, 5000,
        {"srsName": pe.CRS_PONTE},
    )
    if not partes:
        return 0
    gdf = gpd.GeoDataFrame(
        {
            "classname": [c for p in partes for c in p["classname"]],
            "view_date": [str(d)[:10] for p in partes for d in p["view_date"]],
        },
        geometry=[g for p in partes for g in p.geometry],
        crs=pe.CRS_PONTE,
    )
    area = pe.reparar(lim.union_all())
    gdf = gdf[gdf.geometry.notna()]
    geoms = [pe.multipoligono(pe.reparar(g).intersection(area)) for g in gdf.geometry]
    gdf = gdf.set_geometry(gpd.GeoSeries(geoms, index=gdf.index, crs=pe.CRS_PONTE))
    gdf = gdf[~gdf.geometry.is_empty]
    if gdf.empty:
        return 0
    gdf.insert(2, "ha", gdf.geometry.to_crs(epsg).area / 1e4)
    pe.gravar_atomico(destino, lambda tmp: gdf.to_file(tmp, layer="deter", driver="GPKG"))
    return len(gdf)


def baixar_prodes_dos_biomas(biomas: list[str], limites, destino: Path, sessao,
                             desde: int) -> int:  # fmt: skip
    """PRODES de um ou mais biomas num arquivo so. Devolve quantas feicoes gravou.

    Se um dos downloads falhar, nada e gravado: arquivo pela metade pareceria completo. A area
    repetida entre biomas nao conta duas vezes, porque a proposta une as fontes.
    """
    partes = []
    with tempfile.TemporaryDirectory() as pasta:
        for bioma in biomas:
            arquivo = Path(pasta) / f"{bioma}.gpkg"
            fontes.baixar_prodes(bioma, limites, arquivo, sessao, ano_minimo=desde)
            partes.append(gpd.read_file(arquivo))
    cheias = [p for p in partes if len(p)] or partes[:1]
    juntas = gpd.GeoDataFrame(pd.concat(cheias, ignore_index=True), crs=cheias[0].crs)
    pe.gravar_atomico(
        destino, lambda tmp: juntas.to_file(tmp, layer="prodes", driver="GPKG")
    )
    return len(juntas)


def preparar(config: Path, sobrescrever: bool = False, avisar=print) -> dict:
    """Executa as etapas que faltam para a area do YAML. Devolve os caminhos."""
    cfg: Configuracao = carregar(config)
    campos = yaml.safe_load(Path(config).read_text(encoding="utf-8"))
    faltam = [c for c in ("nome", "uf", "codigo_ibge", "bioma") if campos.get(c) in (None, "")]
    if faltam:
        raise ValueError(
            f"Falta no YAML {Path(config).name}: {', '.join(faltam)}. Veja o exemplo comentado "
            "em config/modelo_ponte.yaml."
        )
    bioma = str(campos["bioma"])
    biomas = [bioma]
    if campos.get("segundo_bioma") not in (None, ""):
        biomas.append(str(campos["segundo_bioma"]))
    for b in biomas:
        if b not in fontes.BIOMA_PRODES:
            raise ValueError(
                f"bioma desconhecido no YAML: {b!r}. Use um de: "
                f"{', '.join(sorted(fontes.BIOMA_PRODES))}."
            )
    if len(set(biomas)) < len(biomas):
        raise ValueError("segundo_bioma repete o bioma no YAML: deixe em branco ou troque.")
    ponte = pe.ler_config_ponte(config, raiz=cfg.raiz)
    secao = campos.get("base_referencia") or {}
    origem = str(secao.get("origem") or "").lower()
    if origem not in CLASSES or not ponte["arquivo"] or ponte["ano_imagem"] is None:
        raise ValueError(
            "O YAML precisa de base_referencia com origem (fbds ou ijsn) e ano_imagem."
        )
    conferir_area(config, cfg, ponte, base_sera_refeita=sobrescrever)
    dados = cfg.raiz / "dados"
    sessao = fontes.sessao_http()

    def precisa(caminho: Path) -> bool:
        if caminho.exists() and not sobrescrever:
            avisar(f"Já existe, não mexi: {caminho}")
            return False
        return True

    if not cfg.limite.exists():
        avisar("Baixando o limite do município (IBGE)...")
        fontes.baixar_limite(cfg.codigo_ibge, cfg.limite, sessao)
        # com o limite em maos, uma base ja existente pode ser comparada com ele
        conferir_area(config, cfg, ponte, base_sera_refeita=sobrescrever)

    base = ponte["arquivo"]
    if precisa(base):
        avisar(f"Obtendo o mapa de uso do solo ({origem.upper()})...")
        if origem == "fbds":
            mapa = baixar_fbds(cfg.uf, cfg.nome, cfg.codigo_ibge, dados / "fbds", sobrescrever,
                               sessao, secao.get("pasta_fbds"))  # fmt: skip
        else:
            mapa = dados / "ijsn" / f"uso_solo_2019_2020_{cfg.codigo_ibge}.gpkg"
            if sobrescrever or not mapa.exists():
                pe.gravar_atomico(
                    mapa, lambda tmp: fontes.baixar_ijsn_uso_solo(cfg.codigo_ibge, tmp, sessao)
                )
        coberto = cobertura_do_mapa(mapa, cfg.limite, cfg.epsg)
        if coberto < COBERTURA_MINIMA:
            avisar(
                f"Aviso: o mapa cobre só {100 * coberto:.0f}% do limite atual do município. Fora "
                "dele a ponte não propõe nada, e a perda não é medida."
            )
        contagem = gerar_base(mapa, origem, cfg.limite, base)
        avisar(f"Base gravada em {base}: {contagem}")

    prodes = ponte["prodes"] or dados / cfg.slug / "prodes_ponte.gpkg"
    if precisa(prodes):
        desde = ponte["ano_imagem"] + 1
        avisar(f"Baixando o PRODES desde {desde} (INPE): {' e '.join(biomas)}...")
        limites = fontes.bbox_do_limite(cfg.limite)
        baixar_prodes_dos_biomas(biomas, limites, prodes, sessao, desde)
    elif len(biomas) > 1:
        avisar(
            "Aviso: se esse PRODES foi baixado antes de o YAML ter segundo_bioma, ele só tem um "
            "bioma. Mude o arquivo de lugar e rode de novo."
        )

    saida = {"base": base, "prodes": prodes, "limite": cfg.limite}
    desde_deter = secao.get("deter_desde")
    if desde_deter and bioma in DETER:
        deter = dados / cfg.slug / "deter.gpkg"
        if precisa(deter):
            avisar(f"Baixando o DETER desde {desde_deter} (INPE)...")
            n = baixar_deter(cfg.limite, str(desde_deter), deter, cfg.epsg, sessao, bioma)
            avisar(
                f"DETER: {n} alertas no município."
                if n
                else "O DETER não tem alerta nesta área; a ponte segue sem essa fonte."
            )
        if deter.exists():
            saida["deter"] = deter
    elif desde_deter:
        avisar("Sem DETER para esta área: o programa só o baixa no Cerrado e na Amazônia.")
    else:
        avisar("Sem DETER para esta área (o YAML não pede deter_desde).")
    return saida


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    p = argparse.ArgumentParser(description="Prepara os dados da ponte para uma área.")
    p.add_argument("--config", required=True, type=Path, help="config\\<area>.yaml")
    p.add_argument(
        "--sobrescrever", action="store_true", help="baixa e gera de novo o que já existe"
    )
    a = p.parse_args(argv)
    try:
        preparar(a.config, a.sobrescrever)
    except (ValueError, OSError, yaml.YAMLError, fontes.FonteIndisponivel) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    except shapely.errors.GEOSException as erro:
        print(f"Erro: um contorno não pôde ser processado ({erro}).",
              file=sys.stderr)  # fmt: skip
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
