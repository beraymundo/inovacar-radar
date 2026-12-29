"""`ponte propor`: junta PRODES, DETER e radar em manchas sem sobreposicao.

Cada mancha e um poligono de alerta menos o que uma fonte de maior precedencia ja cobriu. O
alerta NAO e recortado pela vegetacao; `area_ha` mede a parte dele dentro de VEGETACAO_ATUAL.
Nao imprime nem encerra: devolve um dicionario e levanta ValueError.
"""

from __future__ import annotations

import json
from datetime import date
from functools import partial, reduce
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from inovacar import __version__
from inovacar import ponte_esquema as pe
from inovacar.autorizacoes import janela_deteccao
from inovacar.execucao import commit_git

HA = 10_000.0
FOLGA_M = 1e-4  # contas de area: 0,1 mm ao longo do contorno
NOTA_COBERTURA = "As fontes se sobrepõem: estes valores não podem ser somados."


# --- leitura das fontes -----------------------------------------------------------------


def _coluna(gdf: gpd.GeoDataFrame, nome: str, arquivo: Path) -> str:
    for c in gdf.columns:
        if str(c).lower() == nome:
            return c
    raise ValueError(f"Falta a coluna {nome} em {arquivo.name}.")


def _metrico(gdf: gpd.GeoDataFrame, epsg: int, arquivo: str) -> np.ndarray:
    """Geometrias reparadas, so poligonos, no CRS metrico."""
    if gdf.crs is None:
        raise ValueError(f"{arquivo} está sem sistema de coordenadas.")
    crua = gpd.GeoSeries(pe.reparar(np.array(gdf.geometry.values, dtype=object)),
                         crs=gdf.crs).to_crs(epsg)  # fmt: skip
    geoms = pe.reparar(np.array(crua.values, dtype=object))
    return np.array([pe.so_poligonos(g) for g in geoms], dtype=object)


def _dentro_de(geom, geoms: np.ndarray) -> np.ndarray:
    """Intersecao de cada item com `geom`, refeita se dentro + fora nao der a area do item."""
    partes = shapely.intersection(geoms, geom)
    restos = shapely.area(shapely.difference(geoms, geom))
    erro = np.abs(shapely.area(geoms) - shapely.area(partes) - restos)
    for k in np.flatnonzero(erro > FOLGA_M * shapely.length(geoms)):
        partes[k] = pe.intersecao_conferida(geoms[k], geom)
    return partes


def _recortar(geoms: np.ndarray, limite) -> np.ndarray:
    saida = geoms.copy()
    if len(saida):
        fora = ~shapely.contains(limite, saida)
        saida[fora] = _dentro_de(limite, saida[fora])
    return np.array([pe.so_poligonos(g) for g in saida], dtype=object)


def _alertas(fonte: str, caminho: Path, desde: int, epsg: int, limite) -> tuple[list, dict]:
    """Alertas de uma fonte dentro do filtro de data e do municipio, sem duplicatas exatas."""
    gdf = gpd.read_file(caminho)
    info = {"feicoes_lidas": int(len(gdf))}
    if fonte == pe.FONTE_PRODES:
        anos = pd.to_numeric(gdf[_coluna(gdf, "year", caminho)], errors="coerce")
        info["ano_mais_antigo"] = int(anos.min()) if anos.notna().any() else None
        datas = pd.to_datetime(gdf[_coluna(gdf, "image_date", caminho)], errors="coerce")
        usar = (anos >= desde).to_numpy()
    elif fonte == pe.FONTE_DETER:
        classes = gdf[_coluna(gdf, "classname", caminho)].astype(str).str.strip().str.upper()
        datas = pd.to_datetime(gdf[_coluna(gdf, "view_date", caminho)], errors="coerce")
        corte = classes.isin(pe.CLASSES_DETER).to_numpy()
        info["classes_fora"] = {str(k): int(v) for k, v in classes[~corte].value_counts().items()}
        info["sem_data"] = int(datas.isna().sum())
        usar = corte & (datas >= pd.Timestamp(desde - 1, 8, 1)).to_numpy()
        anos = datas.map(lambda d: np.nan if pd.isna(d) else pe.ano_ciclo(d))
    else:
        epocas = gdf[_coluna(gdf, "epoca_deteccao", caminho)].astype(str)
        anos = pd.to_numeric(epocas.str.split(" e ").str[0], errors="coerce")
        datas = pd.Series(pd.NaT, index=gdf.index)
        usar = (anos >= desde).to_numpy()

    gdf, anos, datas = gdf[usar], anos[usar], datas[usar]
    originais = _metrico(gdf, epsg, caminho.name)
    recortadas = _recortar(originais, limite)
    epocas_radar = (
        gdf[_coluna(gdf, "epoca_deteccao", caminho)].astype(str).tolist()
        if fonte == pe.FONTE_RADAR else [None] * len(gdf)
    )  # fmt: skip

    unicos: dict[str, dict] = {}
    for original, geom, ano, data, epoca in zip(
        originais, recortadas, anos, datas, epocas_radar, strict=True
    ):
        if geom.is_empty or original.is_empty or geom.area < 1:
            continue
        assinatura = pe.assinatura_mancha(fonte, int(ano), original)
        ident = f"{pe.LETRA_FONTE[fonte]}{int(ano)}-{assinatura[:10]}"
        alerta = {
            "id_mancha": ident,
            "assinatura": assinatura,
            "fonte_principal": fonte,
            "ano": int(ano),
            "data": None if pd.isna(data) else data.date(),
            "epoca": epoca,
            "area_alerta_ha": original.area / HA,
            "geom": geom,
        }
        anterior = unicos.get(ident)
        if anterior is None:
            unicos[ident] = alerta
        elif anterior["assinatura"] != assinatura:
            raise ValueError(f"Colisão de identificador entre alertas diferentes: {ident}.")
        elif alerta["data"] and (anterior["data"] is None or alerta["data"] < anterior["data"]):
            unicos[ident] = alerta
    info["feicoes_no_filtro"] = len(unicos)
    return list(unicos.values()), info


# --- vegetacao em ladrilhos (so para medir) ---------------------------------------------


def _cortar(geom, x0: float, y0: float, x1: float, y1: float):
    """clip_by_rect, com a intersecao comum quando o recorte rapido do GEOS falha."""
    try:
        return shapely.clip_by_rect(geom, x0, y0, x1, y1)
    except shapely.errors.GEOSException:
        return shapely.intersection(geom, shapely.box(x0, y0, x1, y1))


def _intersecao_rapida(geom, x0: float, y0: float, x1: float, y1: float):
    return pe.intersecao_dentro(geom, shapely.box(x0, y0, x1, y1))


def _so_intersecao(geom, x0: float, y0: float, x1: float, y1: float):
    return pe.intersecao_conferida(geom, shapely.box(x0, y0, x1, y1))


def _fatiar(parte, lado: float) -> list[tuple]:
    """[((coluna, linha), pedaco)] de um poligono; a soma dos pedacos da a area dele.

    Em casos raros o recorte rapido do GEOS devolve o quadrado inteiro no lugar do pedaco (visto
    num mapa real, GEOS 3.14.1). Se a soma nao fecha, refaz com a intersecao conferida.
    """
    x0, y0, x1, y1 = parte.bounds
    colunas = range(int(x0 // lado), int(x1 // lado) + 1)
    linhas = range(int(y0 // lado), int(y1 // lado) + 1)
    if len(colunas) == 1 and len(linhas) == 1:
        return [((colunas[0], linhas[0]), parte)]
    folga = FOLGA_M * parte.length
    for cortar in (_cortar, _intersecao_rapida, _so_intersecao):
        pedacos = []
        for i in colunas:
            faixa = cortar(parte, i * lado, y0 - lado, (i + 1) * lado, y1 + lado)
            if faixa.is_empty:
                continue
            for j in linhas:
                pedaco = cortar(faixa, i * lado, j * lado, (i + 1) * lado, (j + 1) * lado)
                if not pedaco.is_empty:
                    pedacos.append(((i, j), pedaco))
        if abs(sum(p.area for _, p in pedacos) - parte.area) <= folga:
            return pedacos
    raise ValueError(
        "Checagem falhou: a vegetação dividida em quadrados não tem a área do mapa. "
        "Nenhuma proposta foi gravada."
    )


def _miolo_dentro(pedaco, uniao) -> bool:
    """Um ponto do miolo do pedaco esta na uniao.

    O ponto da biblioteca pode cair numa agulha sem largura, que a uniao descarta com razao;
    nesse caso vale o centro do maior triangulo do pedaco.
    """
    if shapely.intersects(uniao, shapely.point_on_surface(pedaco)):
        return True
    triangulos = shapely.get_parts(shapely.constrained_delaunay_triangles(pedaco))
    maior = triangulos[np.argmax(shapely.area(triangulos))]
    return bool(shapely.intersects(uniao, shapely.centroid(maior)))


def _unir(pedacos: list):
    """Uniao dos pedacos de um quadrado: nem maior que a soma, nem sem algum dos pedacos.

    Num mapa real o GEOS 3.14.1 perdeu um pedaco de 668 m2 na uniao de 19; refeita por outro
    caminho, a conta fecha.
    """
    folga = FOLGA_M * sum(p.length for p in pedacos)
    areas = [p.area for p in pedacos]
    vetor = np.array(pedacos, dtype=object)
    reparados = pe.reparar(vetor)
    for reparo, unir in (
        (lambda: reparados, shapely.union_all),
        (lambda: shapely.make_valid(vetor, method="structure"), shapely.union_all),
        (lambda: reparados[np.argsort(-shapely.area(reparados))], partial(reduce, shapely.union)),
        (lambda: reparados, partial(shapely.union_all, grid_size=1e-7)),
    ):
        partes = reparo()
        try:
            uniao = pe.so_poligonos(unir(partes))
        except shapely.errors.GEOSException:
            continue
        if max(areas) - folga <= uniao.area <= sum(areas) + folga and all(
            _miolo_dentro(p, uniao) for p in partes[shapely.area(partes) > folga]
        ):
            return uniao
    raise ValueError(
        "Checagem falhou: a união da vegetação em um quadrado mudou a área do mapa. "
        "Nenhuma proposta foi gravada."
    )


class Ladrilhos:
    """Vegetacao dividida em quadrados, sem sobreposicao, para intersecoes rapidas."""

    def __init__(self, geoms: np.ndarray, limite, lado: float = pe.LADRILHO_M):
        celulas: dict[tuple[int, int], list] = {}
        for parte in shapely.get_parts(shapely.get_parts(geoms)):
            if parte.is_empty:
                continue
            for celula, pedaco in _fatiar(parte, lado):
                celulas.setdefault(celula, []).append(pedaco)
        quadros = []
        for pedacos in celulas.values():
            uniao = _unir(pedacos)
            if not uniao.is_empty:
                quadros.append(uniao)
        self.quadros = _recortar(np.array(quadros, dtype=object), limite)
        self.arvore = shapely.STRtree(self.quadros)

    def area_ha(self) -> float:
        return float(shapely.area(self.quadros).sum()) / HA if len(self.quadros) else 0.0

    def dentro_ha(self, geom) -> float:
        """Hectares de `geom` dentro da vegetacao."""
        if geom.is_empty:
            return 0.0
        idx = self.arvore.query(geom, predicate="intersects")
        if not len(idx):
            return 0.0
        quadros = self.quadros[idx]
        areas = shapely.area(shapely.intersection(geom, quadros))
        restos = shapely.area(shapely.difference(geom, quadros))
        for k in np.flatnonzero(np.abs(geom.area - areas - restos) > FOLGA_M * geom.length):
            areas[k] = pe.intersecao_conferida(geom, quadros[k]).area
        return float(areas.sum()) / HA


# --- sustentacao ------------------------------------------------------------------------


def _abrir(geom):
    """Abertura de FRANJA_M: tira franjas e pontas mais estreitas que o dobro da margem."""
    m = pe.FRANJA_M
    aberta = geom.buffer(-m, join_style="mitre").buffer(m, join_style="mitre")
    try:
        dentro = aberta.intersection(geom)
    except shapely.errors.GEOSException:
        # o buffer com quinas vivas pode devolver um contorno que cruza a si mesmo
        aberta = shapely.make_valid(aberta, method="structure", keep_collapsed=False)
        dentro = aberta.intersection(geom)
    return pe.so_poligonos(pe.reparar(dentro))


def _sustentacao(geom, alertas: list, arvore) -> tuple[float, list]:
    """(fracao da mancha coberta pela fonte, alertas que contribuem de forma relevante)."""
    idx = arvore.query(geom, predicate="intersects") if arvore is not None else []
    if not len(idx):
        return 0.0, []
    idx = np.sort(idx)
    geoms = np.array([alertas[i]["geom"] for i in idx], dtype=object)
    partes = shapely.intersection(geom, geoms)
    areas = shapely.area(partes)
    coberta = shapely.union_all(partes[areas > 0]).area if (areas > 0).any() else 0.0
    minimo = max(100.0, 0.01 * geom.area)
    quem = [alertas[i] for i, a in zip(idx, areas, strict=True) if a >= minimo]
    if not quem and coberta > 0:
        quem = [alertas[idx[int(np.argmax(areas))]]]
    return float(min(1.0, coberta / geom.area)), quem


def _linha(cand: dict, geom, fontes_dados: dict, cfg, preliminar: int, hoje: date) -> dict:
    """Atributos de uma mancha nova (sem as areas dentro da vegetacao)."""
    principal = cand["fonte_principal"]
    fracs, apoio = {}, {}
    for fonte in pe.FONTES:
        alertas, arvore = fontes_dados.get(fonte, ([], None))
        frac, quem = _sustentacao(geom, alertas, arvore)
        fracs[fonte] = frac
        if fonte == principal or frac >= pe.FRAC_SUSTENTA:
            apoio[fonte] = quem or [cand]
    linha = {
        "id_mancha": cand["id_mancha"],
        "fonte_principal": principal,
        "fontes": "+".join(f for f in pe.FONTES if f in apoio),
        "n_fontes": len(apoio),
        "ano": cand["ano"],
        "frac_prodes": round(fracs[pe.FONTE_PRODES], 4),
        "frac_deter": round(fracs[pe.FONTE_DETER], 4),
        "frac_radar": round(fracs[pe.FONTE_RADAR], 4),
        "area_alerta_ha": round(cand["area_alerta_ha"], 4),
        "area_mancha_ha": round(geom.area / HA, 4),
    }
    avisos, recentes = [], []
    if pe.FONTE_PRODES in apoio:
        quem = apoio[pe.FONTE_PRODES]
        ano = min(a["ano"] for a in quem)
        datas = [a["data"] for a in quem if a["ano"] == ano and a["data"]]
        linha["prodes_ano"] = ano
        linha["prodes_data_imagem"] = min(datas).isoformat() if datas else None
        recentes += [a["data"] or date(a["ano"], 8, 1) for a in quem]
    if pe.FONTE_DETER in apoio:
        datas = [a["data"] for a in apoio[pe.FONTE_DETER]]
        linha["deter_data_inicio"] = min(datas).isoformat()
        linha["deter_data_fim"] = max(datas).isoformat()
        recentes.append(max(datas))
    if pe.FONTE_RADAR in apoio:
        epocas = [a["epoca"] for a in apoio[pe.FONTE_RADAR]]
        janelas = [janela_deteccao(cfg, e, "produto") for e in epocas]
        linha["radar_epoca"] = " e ".join(sorted({x for e in epocas for x in e.split(" e ")}))
        linha["radar_inicio"] = min(j[0] for j in janelas).isoformat()
        linha["radar_fim"] = max(j[1] for j in janelas).isoformat()
        recentes.append(max(j[1] for j in janelas))

    if set(apoio) == {pe.FONTE_RADAR}:
        avisos.append("so_radar")
    if pe.FONTE_DETER in apoio and pe.FONTE_PRODES not in apoio:
        avisos.append("so_deter")
    if linha.get("prodes_ano") is not None and linha["prodes_ano"] >= preliminar:
        avisos.append("prodes_preliminar")
    limiar = pd.Timestamp(hoje) - pd.DateOffset(years=pe.ANOS_PODE_TER_VOLTADO)
    if recentes and pd.Timestamp(max(recentes)) <= limiar:
        avisos.append("pode_ter_voltado")
    linha["a_conferir"] = ";".join(avisos) or None
    return linha


# --- medidas ----------------------------------------------------------------------------


def _soma(df: pd.DataFrame) -> float:
    return round(float(df["area_ha"].sum()), 2)


def _medidas(proposta, vegetacao_ha: float, cobertura: dict, descartes: dict, info: dict,
             avisos: list) -> dict:  # fmt: skip
    total = _soma(proposta)
    por_situacao = {
        s: {"n": int((proposta["situacao"] == s).sum()),
            "area_ha": _soma(proposta[proposta["situacao"] == s])}
        for s in pe.SITUACOES
    }  # fmt: skip
    return {
        "n_manchas": int(len(proposta)),
        "area_proposta_ha": total,
        "vegetacao_mapa_ha": round(vegetacao_ha, 2),
        "percentual_vegetacao_mapa": round(100 * total / vegetacao_ha, 2) if vegetacao_ha else None,
        "por_fonte_principal": {
            f: {
                "n": int((proposta["fonte_principal"] == f).sum()),
                "area_ha": _soma(proposta[proposta["fonte_principal"] == f]),
            }
            for f in pe.FONTES
        },  # fmt: skip
        "por_n_fontes": {
            str(n): {
                "n": int((proposta["n_fontes"] == n).sum()),
                "area_ha": _soma(proposta[proposta["n_fontes"] == n]),
            }
            for n in (1, 2, 3)
        },  # fmt: skip
        "acrescimo_radar_ha": _soma(proposta[proposta["fonte_principal"] == pe.FONTE_RADAR]),
        "anos_prodes": info.get("anos_prodes"),
        "datas_deter": info.get("datas_deter"),
        "cobertura_por_fonte_ha": cobertura,
        "cobertura_por_fonte_nota": NOTA_COBERTURA,
        "descartes": descartes,
        "decisoes": por_situacao,
        "avisos": avisos,
    }


def _prodes_consolidado(proposta, vegetacao_ha: float, desde: int, preliminar: int) -> dict | None:
    """PRODES ate o ultimo ano nao preliminar: a mesma conta de scripts/lote_ponte.py."""
    ate = int(preliminar) - 1
    if ate < desde:
        return None
    usar = (proposta["fonte_principal"] == pe.FONTE_PRODES) & (proposta["ano"] <= ate)
    ha = float(proposta.loc[usar, "area_ha"].sum())
    return {
        "desde": desde,
        "ate": ate,
        "area_ha": round(ha, 2),
        "pct": round(100 * ha / vegetacao_ha, 2) if vegetacao_ha else None,
    }


def _atualizar_medidas(pasta: Path, secao: dict) -> None:
    """Grava a secao "proposta" de medidas.json sem apagar as dos outros comandos."""
    caminho = pasta / pe.ARQ_MEDIDAS
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dados = {}
    dados["proposta"] = secao
    pe.gravar_json_atomico(caminho, dados)


# --- comando ----------------------------------------------------------------------------


def _relativo(caminho: Path, raiz: Path) -> str:
    try:
        return Path(caminho).resolve().relative_to(Path(raiz).resolve()).as_posix()
    except ValueError:
        return Path(caminho).name


def _congeladas(pasta: Path, refazer: bool, atualizar: bool) -> gpd.GeoDataFrame | None:
    """Manchas decididas a manter; para se ja houver proposta e nada disser o que fazer."""
    if refazer and atualizar:
        raise ValueError("Use só uma das opções: --refazer ou --atualizar.")
    if not (pasta / pe.ARQ_PROPOSTA).exists():
        return None
    if not (refazer or atualizar):
        raise ValueError("Já existe uma proposta nesta pasta: use --atualizar ou --refazer.")
    atual = pe.ler_proposta(pasta)
    decididas = atual[atual["situacao"] != pe.PENDENTE]
    if refazer and len(decididas):
        raise ValueError(
            f"A proposta tem {len(decididas)} decisão(ões) gravada(s): use --atualizar, "
            "que as mantém."
        )
    return decididas.reset_index(drop=True) if atualizar else None


def propor(cfg, ponte: dict, pasta: Path, **opcoes) -> dict:
    """Gera proposta.gpkg, proposta.json e a secao "proposta" de medidas.json.

    Opcoes (None = padrao): base, prodes, deter, radar (caminhos), desde, ano_imagem,
    area_min_ha, fontes (lista), refazer, atualizar, hoje (date, para testes).
    """
    desconhecidas = set(opcoes) - {
        "base", "prodes", "deter", "radar", "desde", "ano_imagem", "area_min_ha", "fontes",
        "refazer", "atualizar", "hoje",
    }  # fmt: skip
    if desconhecidas:
        raise ValueError(f"Opções desconhecidas: {sorted(desconhecidas)}")

    def opcao(nome, padrao=None):
        valor = opcoes.get(nome)
        return padrao if valor is None else valor

    pasta = Path(pasta)
    raiz = cfg.raiz
    ano_imagem = opcao("ano_imagem", ponte.get("ano_imagem"))
    desde = opcao("desde", None if ano_imagem is None else ano_imagem + 1)
    if desde is None:
        raise ValueError(
            "Não sei a partir de que ano procurar perda: informe --desde ou "
            "base_referencia.ano_imagem no YAML (ano das imagens do mapa). Sem isso, entraria "
            "perda que o mapa já mostra."
        )
    desde = int(desde)
    area_min = float(opcao("area_min_ha", pe.AREA_MIN_HA))
    fontes = [str(f).upper() for f in opcao("fontes", pe.FONTES)]
    if not fontes or set(fontes) - set(pe.FONTES):
        raise ValueError("Fontes válidas: prodes, deter, radar.")
    preliminar = ponte.get("prodes_preliminar_desde") or pe.PRELIMINAR_DESDE
    hoje = opcao("hoje", date.today())
    atualizar = bool(opcao("atualizar", False))

    base = opcao("base", ponte.get("arquivo"))
    if not base or not Path(base).exists():
        raise ValueError(f"Base de referência não encontrada: {base or 'informe --base'}.")
    base = Path(base)
    camada = pe.nome_camada(base, pe.CAMADA_VEGETACAO)
    if camada is None:
        raise ValueError(f"A base não tem a camada {pe.CAMADA_VEGETACAO}.")
    if not Path(cfg.limite).exists():
        raise ValueError(f"Limite do município não encontrado: {cfg.limite}.")
    congeladas = _congeladas(pasta, bool(opcao("refazer", False)), atualizar)

    padroes = {
        pe.FONTE_PRODES: ponte.get("prodes") or cfg.prodes,
        pe.FONTE_DETER: raiz / "dados" / cfg.slug / "deter.gpkg",
        pe.FONTE_RADAR: raiz / "saidas" / cfg.slug / "produto" / "perda.gpkg",
    }
    avisos, caminhos = [], {}
    for fonte in pe.FONTES:
        if fonte not in fontes:
            continue
        dado = opcoes.get(fonte.lower())
        caminho = Path(dado or padroes[fonte] or "")
        if caminho.is_file():
            if fonte == pe.FONTE_RADAR and not cfg.epocas:
                raise ValueError(
                    f"O radar em {caminho} precisa das épocas no YAML (seção epocas), de onde saem "
                    "as datas de cada indício. Inclua a seção, ou use --fontes prodes deter."
                )
            caminhos[fonte] = caminho
        elif dado:
            raise ValueError(f"Arquivo não encontrado: {dado}.")
        else:
            avisos.append(f"Sem {fonte}: arquivo não encontrado; a proposta segue sem essa fonte.")
    if not caminhos:
        raise ValueError("Nenhuma fonte de alerta disponível (PRODES, DETER ou radar).")

    limite_gdf = gpd.read_file(cfg.limite)
    limite = shapely.union_all(_metrico(limite_gdf, cfg.epsg, Path(cfg.limite).name))
    shapely.prepare(limite)

    fontes_dados, entradas, info, candidatos = {}, {}, {}, []
    for fonte, caminho in caminhos.items():
        alertas, resumo = _alertas(fonte, caminho, desde, cfg.epsg, limite)
        arvore = shapely.STRtree([a["geom"] for a in alertas]) if alertas else None
        fontes_dados[fonte] = (alertas, arvore)
        candidatos += alertas
        entradas[fonte.lower()] = {
            "arquivo": _relativo(caminho, raiz), "sha256": pe.sha256_arquivo(caminho), **resumo,
        }  # fmt: skip
        if fonte == pe.FONTE_PRODES:
            antigo = resumo["ano_mais_antigo"]
            if antigo is not None and antigo > desde:
                avisos.append(
                    f"Nenhum polígono do PRODES de {desde} a {antigo - 1} no município: confira se "
                    "o arquivo cobre esses anos."
                )
            anos = [a["ano"] for a in alertas]
            info["anos_prodes"] = [min(anos), max(anos)] if anos else None
        if fonte == pe.FONTE_DETER:
            datas = [a["data"] for a in alertas]
            info["datas_deter"] = (
                [min(datas).isoformat(), max(datas).isoformat()] if datas else None
            )

    veg = gpd.read_file(base, layer=camada)
    entradas["base"] = {
        "arquivo": _relativo(base, raiz), "sha256": pe.sha256_arquivo(base),
        "feicoes_vegetacao": int(len(veg)),
    }  # fmt: skip
    ladrilhos = Ladrilhos(_metrico(veg, cfg.epsg, base.name), limite)
    del veg

    # ordem: decididas congeladas primeiro, depois a precedencia entre as novas
    n_congeladas = 0 if congeladas is None else len(congeladas)
    geoms_congeladas = (
        _metrico(congeladas, cfg.epsg, pe.ARQ_PROPOSTA) if n_congeladas else np.array([], object)
    )
    if n_congeladas:
        # a base pode ter mudado: area_ha e sempre medida na vegetacao atual
        areas = [round(ladrilhos.dentro_ha(g), 4) for g in geoms_congeladas]
        mudaram = int((np.abs(congeladas["area_ha"].to_numpy(float) - areas) > 0.01).sum())
        congeladas = congeladas.assign(area_ha=areas)
        if mudaram:
            avisos.append(
                f"{mudaram} mancha(s) já decidida(s) com area_ha diferente na base atual: a área "
                "foi medida de novo; geometria e decisão não mudaram."
            )
        ids = set(congeladas["id_mancha"])
        candidatos = [c for c in candidatos if c["id_mancha"] not in ids]
    if candidatos:
        tabela = pd.DataFrame(
            {
                "fonte_principal": [c["fonte_principal"] for c in candidatos],
                "ano": [c["ano"] for c in candidatos],
                "deter_data_inicio": [
                    c["data"].isoformat() if c["data"] else None for c in candidatos
                ],
                "area_alerta_ha": [c["area_alerta_ha"] for c in candidatos],
                "id_mancha": [c["id_mancha"] for c in candidatos],
            }
        )
        por_id = {c["id_mancha"]: c for c in candidatos}
        candidatos = [por_id[i] for i in pe.ordem_precedencia(tabela)["id_mancha"]]
    todas = np.array([*geoms_congeladas, *(c["geom"] for c in candidatos)], dtype=object)
    sobras = pe.separar_disjuntas(todas)[n_congeladas:]

    descartes = {
        chave: {f: 0.0 for f in pe.FONTES}
        for chave in ("descartado_franja_ha", "descartado_area_minima_ha", "fora_da_vegetacao_ha")
    }
    novas = []
    for cand, sobra in zip(candidatos, sobras, strict=True):
        if sobra.is_empty or sobra.area < 1:  # toda coberta (ou residuo numerico)
            continue
        fonte = cand["fonte_principal"]
        dentro = ladrilhos.dentro_ha(sobra)
        descartes["fora_da_vegetacao_ha"][fonte] += max(0.0, sobra.area / HA - dentro)
        geom = sobra
        if fonte != pe.FONTE_PRODES:
            geom = _abrir(sobra)
            if sobra.area - geom.area > 1:
                antes, dentro = dentro, ladrilhos.dentro_ha(geom)
                descartes["descartado_franja_ha"][fonte] += max(0.0, antes - dentro)
        # folga de 1 m2: um poligono de exatamente 1 ha nao pode cair pela reprojecao
        if geom.is_empty or dentro <= 0 or dentro < area_min - 1e-4:
            descartes["descartado_area_minima_ha"][fonte] += dentro
            continue
        linha = _linha(cand, geom, fontes_dados, cfg, preliminar, hoje)
        linha["area_ha"] = round(dentro, 4)
        linha["geometry"] = geom
        novas.append(linha)
    descartes = {k: {f: round(v, 2) for f, v in d.items()} for k, d in descartes.items()}

    proposta = pe.montar_proposta(novas, crs=f"EPSG:{cfg.epsg}")
    if n_congeladas:
        proposta = gpd.GeoDataFrame(
            pd.concat([congeladas, proposta], ignore_index=True), geometry="geometry",
            crs=pe.CRS_PONTE,
        )  # fmt: skip

    cobertura = {}
    for fonte, (alertas, _) in fontes_dados.items():
        uniao = shapely.union_all([a["geom"] for a in alertas]) if alertas else None
        cobertura[fonte] = 0.0 if uniao is None else round(
            sum(ladrilhos.dentro_ha(p) for p in shapely.get_parts(uniao)), 2
        )  # fmt: skip

    if not len(proposta):
        avisos.append("Nenhuma mancha a propor; a camada de propostas não foi gravada.")
    medidas = _medidas(proposta, ladrilhos.area_ha(), cobertura, descartes, info, avisos)
    resultado = {
        "quando": pe.agora_iso(),
        "versao_inovacar": __version__,
        "commit": commit_git(),
        "parametros": {
            "desde": desde,
            "ano_imagem": ano_imagem,
            "area_min_ha": area_min,
            "fontes": [f for f in pe.FONTES if f in fontes],
            "epsg": cfg.epsg,
            "prodes_preliminar_desde": preliminar,
            "atualizar": atualizar,
            "franja_m": pe.FRANJA_M,
            "fracao_sustenta": pe.FRAC_SUSTENTA,
        },  # fmt: skip
        "entradas": entradas,
        "n_manchas": int(len(proposta)),
        "n_decididas_mantidas": n_congeladas,
        "por_fonte_principal": medidas["por_fonte_principal"],
        "area_proposta_ha": medidas["area_proposta_ha"],
        "prodes_consolidado": (
            _prodes_consolidado(proposta, medidas["vegetacao_mapa_ha"], desde, preliminar)
            if pe.FONTE_PRODES in caminhos
            else None
        ),
        **descartes,
        "avisos": avisos,
    }
    pe.gravar_proposta(proposta, pasta)
    pe.gravar_json_atomico(pasta / pe.ARQ_PROPOSTA_JSON, resultado)
    _atualizar_medidas(pasta, medidas)
    return resultado
