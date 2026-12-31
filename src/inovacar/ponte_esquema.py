"""Contrato da "ponte": dos alertas oficiais para a base de referencia do CAR.

Constantes, leitura da secao `base_referencia` do YAML, leitura e gravacao da proposta,
identificador estavel da mancha, disjuncao, ordem de precedencia, hashes e gravacao atomica.
Nao imprime nem encerra o programa: devolve valores e levanta ValueError com mensagem clara.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely
import yaml
from shapely.geometry import MultiPolygon, Polygon

from inovacar.cruzamento import _so_poligonos

CRS_PONTE = "EPSG:4674"

# Arquivos e subpastas da pasta de trabalho (saidas\<area>\ponte\)
ARQ_PROPOSTA = "proposta.gpkg"
ARQ_PROPOSTA_JSON = "proposta.json"
ARQ_REVISAO = "revisao.html"
ARQ_DECISOES_MODELO = "decisoes_modelo.csv"
ARQ_DECISOES_LOG = "decisoes_log.csv"
ARQ_DECISOES_SERVIDOR = "decisoes_servidor.csv"  # gravado por `ponte servir`
ARQ_HISTORICO = "historico.json"
ARQ_MEDIDAS = "medidas.json"
ARQ_MANIFESTO = "manifesto.json"
ARQ_BASE_VERSAO = "base.gpkg"
DIR_VERSOES = "versoes"

# Camadas (comparar sem diferenciar maiusculas; ver nome_camada)
CAMADA_PROPOSTAS = "propostas"
CAMADA_VEGETACAO = "VEGETACAO_ATUAL"
CAMADA_ANTROPIZADA = "AREA_ANTROPIZADA"
CAMADAS_PONTE = (CAMADA_VEGETACAO, CAMADA_ANTROPIZADA)  # as unicas que mudam
CAMADAS_OBRIGATORIAS = (
    CAMADA_ANTROPIZADA, "AREA_CONSOLIDADA", "HIDROGRAFIA", CAMADA_VEGETACAO, "VEGETACAO_2008",
)  # fmt: skip
CAMADAS_OPCIONAIS = ("APP", "SERVIDAO", "RELEVO", "USO_RESTRITO", "APP_ESPECIAL")
CAMADAS_VALIDADOR = CAMADAS_OBRIGATORIAS + CAMADAS_OPCIONAIS
CAMADAS_COM_CLASSE = ("HIDROGRAFIA", *CAMADAS_OPCIONAIS)  # nas outras 4, CLASSE e proibida
COL_ID_PONTE = "ID_PONTE"

# Fontes, na ordem de precedencia
FONTE_PRODES, FONTE_DETER, FONTE_RADAR = "PRODES", "DETER", "RADAR"
FONTES = (FONTE_PRODES, FONTE_DETER, FONTE_RADAR)
LETRA_FONTE = {FONTE_PRODES: "P", FONTE_DETER: "D", FONTE_RADAR: "R"}
CLASSES_DETER = ("DESMATAMENTO_CR", "DESMATAMENTO_VEG")  # so corte

# Situacao e decisao
PENDENTE, ACEITA, RECUSADA = "pendente", "aceita", "recusada"
SITUACOES = (PENDENTE, ACEITA, RECUSADA)
MODOS_DECISAO = ("individual", "lote")
MOTIVOS = {
    "sem_mudanca_visivel": "Sem mudança visível",
    "vegetacao_voltou": "A vegetação voltou",
    "fogo_sem_corte": "Fogo, sem corte",
    "limite_errado": "Limite errado",
    "outro": "Outro",
}
AVISOS = {
    "so_radar": "Nenhuma fonte oficial sustenta este indício (só o radar).",
    "so_deter": "Alerta do DETER ainda sem PRODES.",
    "prodes_preliminar": "PRODES preliminar, pode mudar.",
    "pode_ter_voltado": "Perda antiga: confira na imagem se a vegetação voltou.",
}
CABECALHO_CSV = ("id_mancha", "situacao", "motivo", "responsavel", "decidido_em", "modo_decisao")

# Parametros padrao
AREA_MIN_HA = 1.0
PRELIMINAR_DESDE = 2026
ANOS_PODE_TER_VOLTADO = 2
FRAC_SUSTENTA = 0.10
FRANJA_M = 10.0
LADRILHO_M = 2000.0

# Colunas da camada `propostas`, na ordem: nome -> "texto", "inteiro" ou "real"
COLUNAS = {
    "id_mancha": "texto",
    "fonte_principal": "texto",
    "fontes": "texto",
    "n_fontes": "inteiro",
    "ano": "inteiro",
    "prodes_ano": "inteiro",
    "prodes_data_imagem": "texto",
    "deter_data_inicio": "texto",
    "deter_data_fim": "texto",
    "radar_epoca": "texto",
    "radar_inicio": "texto",
    "radar_fim": "texto",
    "frac_prodes": "real",
    "frac_deter": "real",
    "frac_radar": "real",
    "area_alerta_ha": "real",
    "area_mancha_ha": "real",
    "area_ha": "real",
    "a_conferir": "texto",
    "situacao": "texto",
    "decidido_em": "texto",
    "responsavel": "texto",
    "motivo": "texto",
    "modo_decisao": "texto",
}
COLUNAS_DECISAO = ("situacao", "decidido_em", "responsavel", "motivo", "modo_decisao")

_VAZIOS = {"", "nan", "none", "nat", "<na>"}
MSG_ABERTO = "Não consegui gravar {nome}: feche o arquivo no QGIS ou no programa que o usa."


# --- configuracao -----------------------------------------------------------------------


def ler_config_ponte(caminho_yaml: Path, raiz: Path | None = None) -> dict:
    """Secao opcional `base_referencia` do YAML da area, com os padroes preenchidos.

    Chaves devolvidas: arquivo (Path ou None), ano_imagem (int ou None), fonte (str),
    licenca (str), prodes (Path ou None: usar cfg.prodes), prodes_preliminar_desde (int).
    Caminhos relativos a raiz do projeto, como em `configuracao.carregar`. Com `origem` e sem
    `arquivo` ou `prodes`, valem caminhos com o nome do YAML.
    """
    caminho_yaml = Path(caminho_yaml)
    raiz = Path(raiz) if raiz else caminho_yaml.resolve().parent.parent
    dados = yaml.safe_load(caminho_yaml.read_text(encoding="utf-8")) or {}
    sec = dados.get("base_referencia") or {}
    if not isinstance(sec, dict):
        raise ValueError("A seção base_referencia do YAML precisa ter chaves (arquivo, ...).")

    def _inteiro(chave: str, padrao: int | None) -> int | None:
        valor = sec.get(chave)
        if valor is None or valor == "":
            return padrao
        try:
            return int(valor)
        except (TypeError, ValueError):
            raise ValueError(f"base_referencia.{chave} precisa ser um ano: {valor!r}") from None

    nome = caminho_yaml.stem
    padroes = {
        "arquivo": f"dados/base_referencia/{nome}.gpkg",
        "prodes": f"dados/{nome}/prodes_ponte.gpkg",
    } if sec.get("origem") else {}  # fmt: skip

    def _caminho(chave: str) -> Path | None:
        valor = sec.get(chave) or padroes.get(chave)
        return raiz / str(valor) if valor else None

    return {
        "arquivo": _caminho("arquivo"),
        "ano_imagem": _inteiro("ano_imagem", None),
        "fonte": str(sec.get("fonte") or ""),
        "licenca": str(sec.get("licenca") or "não encontrada"),
        "prodes": _caminho("prodes"),
        "prodes_preliminar_desde": _inteiro("prodes_preliminar_desde", PRELIMINAR_DESDE),
    }


# --- utilitarios ------------------------------------------------------------------------


def agora_iso() -> str:
    """Data e hora local com fuso, ao segundo."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ano_ciclo(data) -> int:
    """Ano do ciclo PRODES de uma data: de 01/08 em diante conta no ano seguinte."""
    d = pd.Timestamp(data)
    return int(d.year + (1 if d.month >= 8 else 0))


def lista_avisos(valor) -> list[str]:
    """Converte `a_conferir` (texto separado por ";", ou nulo) em lista."""
    if _nulo(valor):
        return []
    return [a.strip() for a in str(valor).split(";") if a.strip()]


def nome_camada(caminho: Path, alvo: str) -> str | None:
    """Nome real da camada `alvo` no arquivo, sem diferenciar maiusculas (None se nao ha)."""
    for nome, _ in pyogrio.list_layers(caminho):
        if str(nome).lower() == alvo.lower():
            return str(nome)
    return None


def reparar(geoms):
    """`make_valid` que aguenta partes degeneradas (anel reduzido a um ponto ou a uma linha).

    Alguns alertas do INPE trazem partes assim, e o metodo padrao do GEOS para com erro. So
    nesses casos usa o metodo `structure`, que descarta a parte sem area; o resto nao muda.
    Aceita uma geometria ou um vetor.
    """
    try:
        return shapely.make_valid(geoms)
    except shapely.errors.GEOSException:
        if isinstance(geoms, shapely.Geometry):
            return shapely.make_valid(geoms, method="structure", keep_collapsed=False)
    saida = np.empty(len(geoms), dtype=object)
    for i, g in enumerate(geoms):
        saida[i] = reparar(g) if g is not None else None
    return saida


def so_poligonos(geom):
    """So as partes poligonais de uma geometria (Polygon vazio se nao sobrar nada)."""
    if geom is None or geom.is_empty:
        return Polygon()
    return _so_poligonos(geom)


def multipoligono(geom) -> MultiPolygon:
    """Geometria como MultiPolygon 2D (vazio se nao houver poligonos)."""
    g = so_poligonos(geom)
    if g.is_empty:
        return MultiPolygon()
    g = shapely.force_2d(g)
    return g if isinstance(g, MultiPolygon) else MultiPolygon([g])


def _folga_contorno(a, b) -> tuple[float, float]:
    """(tolerancia de area, grade): 0,1 mm ao longo dos contornos, em metros ou em graus."""
    em_metros = max(abs(v) for v in a.bounds) > 360
    return (1e-4 if em_metros else 1e-9) * (a.length + b.length), 1e-7 if em_metros else 1e-12


def _aneis(geom) -> tuple[list, np.ndarray, np.ndarray]:
    """(coordenadas de cada anel, sinal: +1 contorno e -1 furo, limites) dos poligonos."""
    aneis, dono = shapely.get_rings(shapely.get_parts(so_poligonos(geom)), return_index=True)
    sinais = np.where(np.diff(dono, prepend=-1) > 0, 1.0, -1.0)  # o contorno vem primeiro
    return [shapely.get_coordinates(r)[:-1] for r in aneis], sinais, shapely.bounds(aneis)


def _area_no_triangulo(cantos: np.ndarray, aneis: tuple) -> float:
    """Area de um triangulo dentro dos poligonos de `_aneis`, sem usar o GEOS.

    Corta cada anel pelos tres lados do triangulo (Sutherland-Hodgman) e soma as areas, com os
    furos descontados. O recorte por um convexo pode deixar arestas de ida e volta, sem area.
    """
    coords, sinais, limites = aneis
    origem = cantos.mean(axis=0)
    tri = cantos - origem  # perto da origem a conta perde menos casas
    (x0, y0), (x1, y1), (x2, y2) = tri
    if (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0) < 0:
        tri = tri[::-1]
    (menor_x, menor_y), (maior_x, maior_y) = cantos.min(axis=0), cantos.max(axis=0)
    perto = np.flatnonzero(
        (limites[:, 0] <= maior_x) & (limites[:, 2] >= menor_x)
        & (limites[:, 1] <= maior_y) & (limites[:, 3] >= menor_y)
    )  # fmt: skip
    total = 0.0
    for i in perto:
        p = coords[i] - origem
        for inicio, fim in zip(tri, np.roll(tri, -1, axis=0), strict=True):
            lado = fim - inicio
            d = lado[0] * (p[:, 1] - inicio[1]) - lado[1] * (p[:, 0] - inicio[0])
            seguinte, d2 = np.roll(p, -1, axis=0), np.roll(d, -1)
            dentro = d >= 0
            cruza = dentro != (d2 >= 0)
            t = np.divide(d, d - d2, out=np.zeros_like(d), where=cruza)
            corte = p + t[:, None] * (seguinte - p)
            p = np.stack([p, corte], axis=1).reshape(-1, 2)[
                np.stack([dentro, cruza], axis=1).ravel()
            ]
            if len(p) < 3:
                break
        else:
            x, y = p.T
            total += sinais[i] * abs(float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))) / 2
    return total


def _area_fora(geom, a, b, limite: float = np.inf) -> float:
    """Area de `geom` que nao esta em `a` e em `b` ao mesmo tempo, sem operar `geom` inteira.

    Divide `geom` em triangulos, encolhe cada um em 0,1 mm (a folga das contas de area) e pergunta
    se ele cabe inteiro nos dois. Olhar so o centro nao basta, porque um lado de `b` pode cortar o
    triangulo ao meio. O que nao cabe tem a sobra medida, triangulo a triangulo, por duas contas,
    e vale a pior: ha mapas com fendas de largura zero, que cortam o triangulo sem tirar area.
    As duas contas sao do GEOS, que num mapa real disse estar fora um triangulo inteiro que estava
    dentro: a sobra que passa da folga e medida de novo por `_area_no_triangulo`, que decide.
    Para assim que a sobra passa de `limite`, porque o resultado ja esta reprovado.
    """
    # um recorte pode trazer linhas soltas junto dos poligonos; com elas `covers` responde sempre
    # que nao, e todo triangulo cairia na medicao, que e lenta
    a, b = (so_poligonos(a),) * 2 if a is b else (so_poligonos(a), so_poligonos(b))
    triangulos = shapely.get_parts(shapely.constrained_delaunay_triangles(so_poligonos(geom)))
    if not len(triangulos):
        return 0.0
    margem = 1e-4 if max(abs(v) for v in a.bounds) > 360 else 1e-9
    areas = shapely.area(triangulos)
    cantos = shapely.get_coordinates(triangulos).reshape(-1, 4, 2)[:, :3]
    # comprimento do lado oposto a cada canto: da o centro e o raio do circulo inscrito
    lados = np.linalg.norm(np.roll(cantos, -1, axis=1) - np.roll(cantos, 1, axis=1), axis=2)
    voltas = lados.sum(axis=1)
    centros = (cantos * lados[..., None]).sum(axis=1) / voltas[:, None]
    raios = 2 * areas / voltas
    # triangulo mais fino que a folga vira quase um ponto no centro
    escala = np.clip(1 - margem / np.maximum(raios, margem), 1e-3, None)
    centros = centros[:, None]
    menores = shapely.polygons(centros + (cantos - centros) * escala[:, None, None])
    fora = 0.0
    for lado in (a,) if a is b else (a, b):
        shapely.prepare(lado)
        aneis = None
        longe = ~shapely.intersects(lado, triangulos)
        fora += float(areas[longe].sum())
        cortados = np.flatnonzero(~longe & ~shapely.covers(lado, menores))
        # dos maiores para os menores: um resultado ruim passa do limite logo
        cortados = cortados[np.argsort(-areas[cortados], kind="stable")]
        for i in range(0, len(cortados), 16):
            if fora > limite:
                return fora
            grupo = triangulos[cortados[i : i + 16]]
            pela_soma = shapely.area(grupo) - shapely.area(shapely.intersection(grupo, lado))
            pelo_resto = shapely.area(shapely.difference(grupo, lado))
            sobras = np.maximum(pela_soma, pelo_resto)
            for q in np.flatnonzero(sobras > margem * shapely.length(grupo)):
                aneis = aneis or _aneis(lado)
                tri = shapely.get_coordinates(grupo[q])[:3]
                sobras[q] = max(shapely.area(grupo[q]) - _area_no_triangulo(tri, aneis), 0.0)
            fora += float(sobras.sum())
    return fora


def intersecao_conferida(a, b):
    """Intersecao por varios caminhos; devolve a maior que esta toda dentro de `a` e de `b`.

    Em casos raros o GEOS 3.14.1 devolve em `a` com `b` um pedaco que esta fora de um dos dois
    (visto em mapas reais). Dois caminhos podem errar igual, e o erro muda com o sistema: por isso
    nao basta que concordem, e cada resultado passa por `_area_fora`. Resultado que esta dentro dos
    dois so pode errar por falta, dai a maior. E mais lenta: usar quando uma conta nao fecha.
    """
    if a.is_empty or b.is_empty:
        return shapely.intersection(a, b)
    tol, grade = _folga_contorno(a, b)
    shapely.prepare(a)
    shapely.prepare(b)
    feitas = []
    for tentativa in (
        lambda: shapely.intersection(a, b),
        lambda: shapely.intersection(b, a),
        lambda: shapely.intersection(a, b, grid_size=grade),
        lambda: shapely.difference(a, shapely.difference(a, b)),
        lambda: shapely.difference(b, shapely.difference(b, a)),
    ):
        try:
            nova = tentativa()
        except shapely.errors.GEOSException:
            continue
        if all(abs(nova.area - outra.area) > tol for outra in feitas):
            feitas.append(nova)
    for nova in sorted(feitas, key=lambda g: g.area, reverse=True):
        try:
            if _area_fora(nova, a, b, tol) <= tol:
                return nova
        except shapely.errors.GEOSException:
            continue
    # sem nenhum resultado bom, devolve o comum; `aplicar` tem a propria checagem
    return shapely.intersection(a, b)


def intersecao_dentro(a, b):
    """A primeira intersecao que esta toda dentro de `a` e de `b`, sem procurar a maior.

    So para quem confere depois que nada faltou, como a soma dos quadrados de um mapa: evita as
    subtracoes de `intersecao_conferida`, que num mapa de 400 mil vertices levam segundos cada.
    """
    tol, grade = _folga_contorno(a, b)
    for x, y, opcoes in ((a, b, {}), (b, a, {}), (a, b, {"grid_size": grade})):
        try:
            nova = so_poligonos(shapely.intersection(x, y, **opcoes))
            if _area_fora(nova, a, b, tol) <= tol:
                return nova
        except shapely.errors.GEOSException:
            continue
    return intersecao_conferida(a, b)


def area_excedente(parte, todo) -> float:
    """Quanto de `parte` esta fora de `todo`, sem usar a subtracao `parte` - `todo`.

    Num mapa real essa subtracao devolveu uma lasca de 0,4 m2 que nao existe. Aqui sao duas contas
    e vale a pior: os triangulos de `parte` fora de `todo`, e o balanco `todo` = `parte` + resto.
    """
    balanco = abs(todo.area - parte.area - shapely.difference(todo, parte).area)
    return max(_area_fora(parte, todo, todo), balanco)


def diferenca(a, b, comum=None):
    """`a` menos `b`, conferindo que area(a) = area(comum) + area(resto).

    Em casos raros o GEOS devolve `a` quase inteira quando `b` a cobre toda (visto num mapa real,
    GEOS 3.14.1). Se a conta nao fecha, refaz por outros caminhos e fica com o primeiro que fecha.
    Se nenhum fechar, devolve o resultado original: quem chama tem a propria checagem.
    `comum` e a intersecao de `a` e `b`, se ja calculada.
    """
    resto = shapely.difference(a, b)
    if a.is_empty or b.is_empty:
        return resto
    if comum is None:
        comum = shapely.intersection(a, b)
    tol, grade = _folga_contorno(a, b)

    def fecha(r) -> bool:
        return abs(a.area - comum.area - r.area) <= tol

    if fecha(resto):
        return resto
    for tentativa in (
        lambda: shapely.difference(a, comum),
        lambda: shapely.difference(a, b, grid_size=grade),
    ):
        try:
            outro = tentativa()
        except shapely.errors.GEOSException:
            continue
        if fecha(outro):
            return outro
    return resto


# --- identificador, disjuncao e ordem ---------------------------------------------------


def assinatura_mancha(fonte: str, ano: int, geom) -> str:
    """sha256 de `fonte|ano|WKB`; `geom` e a geometria ORIGINAL do alerta, ja no CRS metrico.

    A geometria e reparada, reduzida a MultiPolygon 2D, arredondada a 1 m e normalizada.
    Serve para conferir colisao: mesmo id com assinaturas diferentes.
    """
    if fonte not in FONTES:
        raise ValueError(f"Fonte desconhecida: {fonte!r}")
    g = multipoligono(reparar(geom))
    if g.is_empty:
        raise ValueError("Alerta sem área: não há como gerar o identificador.")
    g = shapely.transform(g, np.round)
    try:
        g = shapely.remove_repeated_points(g, 0)
    except shapely.errors.GEOSException:
        pass  # anel menor que 1 m colapsa no arredondamento; fica com os pontos repetidos
    g = shapely.normalize(g)
    conteudo = f"{fonte}|{int(ano)}|".encode() + shapely.to_wkb(g, byte_order=1)
    return hashlib.sha256(conteudo).hexdigest()


def id_mancha(fonte: str, ano: int, geom) -> str:
    """Identificador estavel, ex.: `P2025-1a2b3c4d5e` (ver `assinatura_mancha`)."""
    return f"{LETRA_FONTE.get(fonte, '?')}{int(ano)}-{assinatura_mancha(fonte, ano, geom)[:10]}"


def separar_disjuntas(geoms: np.ndarray) -> np.ndarray:
    """Cada geometria fica so com o que nenhuma anterior cobriu (a ordem e a precedencia).

    Devolve um array do mesmo tamanho; o que foi todo coberto vira Polygon vazio. As entradas
    precisam ser validas.
    """
    entrada = np.array([so_poligonos(g) for g in geoms], dtype=object)
    saida = entrada.copy()
    if len(entrada) < 2:
        return saida
    arvore = shapely.STRtree(entrada)
    for i, g in enumerate(entrada):
        if g.is_empty:
            continue
        idx = arvore.query(g, predicate="intersects")
        anteriores = np.sort(idx[idx < i])
        if len(anteriores):
            resto = diferenca(g, shapely.union_all(entrada[anteriores]))
            saida[i] = so_poligonos(resto)
    return saida


def ordem_precedencia(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Ordena pela regra de fusao: PRODES (ano), DETER (data), radar; maior area; id.

    Usa fonte_principal, ano (PRODES), deter_data_inicio (DETER), area_alerta_ha e id_mancha.
    Manchas ja decididas nao sao tratadas aqui: quem chama as coloca na frente.
    """
    if not len(gdf):
        return gdf.copy()
    posto = gdf["fonte_principal"].map({f: i for i, f in enumerate(FONTES)})
    if posto.isna().any():
        raise ValueError("Há mancha com fonte_principal desconhecida.")
    quando = [
        f"{int(ano):04d}" if fonte == FONTE_PRODES
        else ("" if _nulo(data) else str(data)) if fonte == FONTE_DETER
        else ""
        for fonte, ano, data in zip(
            gdf["fonte_principal"], gdf["ano"], gdf["deter_data_inicio"], strict=True
        )
    ]  # fmt: skip
    chaves = pd.DataFrame(
        {
            "posto": posto.to_numpy(),
            "quando": quando,
            "area": -gdf["area_alerta_ha"].to_numpy(dtype=float),
            "id": gdf["id_mancha"].to_numpy(),
        }
    )
    ordem = chaves.sort_values(["posto", "quando", "area", "id"], kind="stable").index
    return gdf.iloc[ordem.to_numpy()].reset_index(drop=True)


# --- proposta ---------------------------------------------------------------------------


def _nulo(v) -> bool:
    if v is None or v is pd.NA or v is pd.NaT:
        return True
    if isinstance(v, str):
        return v.strip().lower() in _VAZIOS
    return isinstance(v, float | np.floating) and bool(np.isnan(v))


def _coluna(valores, tipo: str, indice) -> pd.Series:
    if tipo == "texto":
        dados = [
            None if _nulo(v) else v.isoformat() if isinstance(v, date) else str(v) for v in valores
        ]
        return pd.Series(dados, index=indice, dtype=object)
    dados = [None if _nulo(v) else v for v in valores]
    if tipo == "inteiro":
        return pd.Series(pd.array([None if v is None else int(v) for v in dados], dtype="Int64"),
                         index=indice)  # fmt: skip
    return pd.Series([np.nan if v is None else float(v) for v in dados], index=indice,
                     dtype="float64")  # fmt: skip


def montar_proposta(linhas: list[dict], crs=CRS_PONTE) -> gpd.GeoDataFrame:
    """GeoDataFrame da proposta a partir de dicionarios (chaves de COLUNAS mais `geometry`).

    Chave ausente vira nulo (`situacao` vira "pendente"). `crs` e o das geometrias dadas; a
    saida sai sempre em EPSG:4674, MultiPolygon 2D, com os tipos de COLUNAS.
    """
    extras = {k for linha in linhas for k in linha} - set(COLUNAS) - {"geometry"}
    if extras:
        raise ValueError(f"Colunas fora do contrato da proposta: {sorted(extras)}")
    dados = {c: [linha.get(c) for linha in linhas] for c in COLUNAS}
    dados["situacao"] = [v if not _nulo(v) else PENDENTE for v in dados["situacao"]]
    gdf = gpd.GeoDataFrame(dados, geometry=[linha.get("geometry") for linha in linhas], crs=crs)
    return normalizar_proposta(gdf)


def normalizar_proposta(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Confere o contrato e devolve copia com colunas, tipos, CRS e geometria padronizados."""
    faltam = [c for c in COLUNAS if c not in gdf.columns]
    if faltam:
        raise ValueError(f"Faltam colunas na proposta: {', '.join(faltam)}")
    extras = [c for c in gdf.columns if c not in COLUNAS and c != gdf.geometry.name]
    if extras:
        raise ValueError(f"Colunas fora do contrato da proposta: {', '.join(map(str, extras))}")
    if gdf.crs is None:
        raise ValueError("A proposta está sem sistema de coordenadas.")
    indice = pd.RangeIndex(len(gdf))
    dados = {c: _coluna(gdf[c].tolist(), t, indice) for c, t in COLUNAS.items()}
    geoms = gdf.geometry if gdf.crs == CRS_PONTE else gdf.geometry.to_crs(CRS_PONTE)
    multi = [multipoligono(g) for g in geoms]
    if any(g.is_empty for g in multi):
        raise ValueError("Há mancha sem geometria de polígono na proposta.")
    saida = gpd.GeoDataFrame(dados, geometry=gpd.GeoSeries(multi, index=indice, crs=CRS_PONTE))
    if saida["id_mancha"].isna().any() or saida["id_mancha"].duplicated().any():
        raise ValueError("id_mancha vazio ou repetido na proposta.")
    if not saida["situacao"].isin(SITUACOES).all():
        raise ValueError(f"Situação inválida; use uma de: {', '.join(SITUACOES)}.")
    if not saida["fonte_principal"].isin(FONTES).all():
        raise ValueError(f"fonte_principal inválida; use uma de: {', '.join(FONTES)}.")
    return saida


def ler_proposta(pasta: Path) -> gpd.GeoDataFrame:
    """Le pasta/proposta.gpkg (camada `propostas`) ja normalizada."""
    caminho = Path(pasta) / ARQ_PROPOSTA
    if not caminho.exists():
        raise ValueError(f"Não há proposta em {pasta}. Rode 'inovacar ponte propor' antes.")
    return normalizar_proposta(gpd.read_file(caminho, layer=CAMADA_PROPOSTAS))


def gravar_proposta(gdf: gpd.GeoDataFrame, pasta: Path) -> Path:
    """Grava a proposta de forma atomica e devolve o caminho.

    Proposta vazia: nenhuma camada e gravada e um proposta.gpkg antigo e removido (o caminho
    devolvido nao existe). Quem chama decide se isso e permitido (--refazer, --atualizar).
    """
    caminho = Path(pasta) / ARQ_PROPOSTA
    if not len(gdf):
        try:
            caminho.unlink(missing_ok=True)
        except PermissionError:
            raise ValueError(MSG_ABERTO.format(nome=caminho.name)) from None
        return caminho
    dados = normalizar_proposta(gdf)
    return gravar_atomico(
        caminho,
        lambda tmp: dados.to_file(
            tmp, layer=CAMADA_PROPOSTAS, driver="GPKG", geometry_type="MultiPolygon"
        ),
    )


# --- hashes -----------------------------------------------------------------------------


def _valor_json(v):
    """Valor canonico de um atributo, igual antes e depois de gravar e reler."""
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    if isinstance(v, bool | np.bool_ | int | np.integer):
        return int(v)
    if isinstance(v, float | np.floating):
        f = float(v)
        if np.isnan(f):
            return None
        return int(f) if f.is_integer() else f
    if isinstance(v, date | np.datetime64):
        t = pd.Timestamp(v)
        return None if t is pd.NaT else t.isoformat()
    if isinstance(v, bytes):
        return v.hex()
    return str(v)


def hash_conteudo(gdf: gpd.GeoDataFrame) -> str:
    """sha256 do conteudo de uma camada, sem depender da ordem das linhas nem do `fid`.

    Cada linha: WKB normalizado mais atributos em JSON com chaves ordenadas. Polygon e
    MultiPolygon de uma parte contam como iguais.
    """
    nome_geom = gdf.geometry.name
    cols = sorted(c for c in gdf.columns if c != nome_geom and str(c).lower() != "fid")
    valores = [gdf[c].tolist() for c in cols]
    geoms = np.array(gdf.geometry.values, dtype=object)
    # o GeoPackage promove Polygon a MultiPolygon em camada mista: multi de uma parte = parte
    uma = np.isin(shapely.get_type_id(geoms), (4, 5, 6)) & (shapely.get_num_geometries(geoms) == 1)
    geoms[uma] = shapely.get_geometry(geoms[uma], 0)
    geoms = shapely.to_wkb(shapely.normalize(geoms), byte_order=1)
    linhas = []
    for i, wkb in enumerate(geoms):
        atributos = json.dumps(
            {str(c): _valor_json(v[i]) for c, v in zip(cols, valores, strict=True)},
            sort_keys=True, ensure_ascii=False, allow_nan=False,
        )  # fmt: skip
        h = hashlib.sha256(wkb or b"")
        h.update(b"\x00" + atributos.encode("utf-8"))
        linhas.append(h.digest())
    return hashlib.sha256(b"".join(sorted(linhas))).hexdigest()


def sha256_arquivo(caminho: Path) -> str:
    """sha256 dos bytes do arquivo, lido em blocos."""
    with open(caminho, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


# --- gravacao atomica -------------------------------------------------------------------


def gravar_atomico(caminho: Path, escrever: Callable[[Path], object]) -> Path:
    """Chama `escrever(temporario)` e so entao troca o arquivo de destino.

    O temporario fica na mesma pasta e com a mesma extensao. Se algo falhar, o destino nao
    muda. Arquivo aberto em outro programa vira ValueError.
    """
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_name(f"{caminho.stem}.tmp-{uuid.uuid4().hex[:8]}{caminho.suffix}")
    try:
        escrever(tmp)
        try:
            os.replace(tmp, caminho)
        except PermissionError:
            raise ValueError(MSG_ABERTO.format(nome=caminho.name)) from None
    finally:
        tmp.unlink(missing_ok=True)
    return caminho


def gravar_texto_atomico(caminho: Path, texto: str, encoding: str = "utf-8") -> Path:
    """Grava texto de forma atomica, sem converter as quebras de linha."""
    return gravar_atomico(caminho, lambda tmp: tmp.write_text(texto, encoding=encoding, newline=""))


def gravar_json_atomico(caminho: Path, dados) -> Path:
    """Grava JSON (UTF-8, indentado) de forma atomica; NaN e recusado."""

    def _padrao(v):
        if v is pd.NA or v is pd.NaT:
            return None
        if isinstance(v, np.generic):
            return v.item()
        if isinstance(v, date):
            return v.isoformat()
        if isinstance(v, Path):
            return str(v)
        raise TypeError(f"Valor não serializável: {type(v).__name__}")

    texto = json.dumps(dados, ensure_ascii=False, indent=2, allow_nan=False, default=_padrao)
    return gravar_texto_atomico(caminho, texto)
