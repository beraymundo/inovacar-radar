"""Versoes da base de referencia: aplicar as manchas aceitas e desfazer (plano da ponte, 4).

A versao N e sempre recalculada a partir da original normalizada (v0000) mais o conjunto de
manchas aceitas: nunca se edita uma versao ja editada. So VEGETACAO_ATUAL e AREA_ANTROPIZADA
mudam. Toda versao e conferida (area conservada, geometrias, outras camadas) antes de existir.
Nao imprime nem encerra o programa: devolve dicionarios e levanta ValueError com mensagem clara.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

from inovacar import __version__
from inovacar import ponte_esquema as pe
from inovacar.execucao import commit_git

VERSAO_ORIGINAL = "v0000"
TOL_GRAUS = 1e-9  # conservacao no plano da base (graus2), relativa a area removida
TOL_HA = 1e-5  # conservacao em hectares, relativa a area removida
# O recorte encaixa vertices proximos: o contorno anda micrometros e o erro cresce com o perimetro
# das manchas, nao com a area. Medido com formas inventadas: ate 35 micrometros; aqui, 0,1 mm.
TOL_CONTORNO_GRAUS = 1e-9
HA_POR_GRAU2 = 1.24e6  # no equador, onde o grau2 e maior; so converte a tolerancia de contorno
GRADE_GRAUS = 1e-12  # grade fina: faz o GEOS usar outro algoritmo
DIF_AVISO_HA = 0.1  # mancha: retirado x proposto; por arredondamento, ate 0,07 ha ja visto
PARTE_MIN_M2 = 0.01
VERTICES_GRANDE = 2000  # feicao maior que isto e recortada em volta das manchas antes de operar
CELULA_GRAUS = 0.02  # lado da celula que agrupa manchas vizinhas (cerca de 2 km)
FOLGA_GRAUS = 1e-4  # cerca de 11 m em volta do recorte
DENSIFICAR_GRAUS = 0.001  # cerca de 110 m: area metrica nao depende do numero de vertices
LIMITE_VALIDADOR_S = 300
MSG_DECISOES = (
    "As decisões continuam gravadas; para tirar uma mancha de vez, recuse-a e aplique de novo."
)
SEM_EFEITO = "não retira nada da vegetação."
DIR_INCOMPLETAS = "_incompletas"
MSG_CONFERIR = "Checagem falhou, nenhuma versão foi criada: {motivo}"

_CODIGO_VALIDADOR = """\
import importlib.util, os, sys
programa, base = sys.argv[1], sys.argv[2]
camada = sys.argv[3] if len(sys.argv) > 3 else None
sys.path.append(os.path.dirname(programa))
spec = importlib.util.spec_from_file_location("validador_externo", programa)
modulo = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = modulo
spec.loader.exec_module(modulo)
extra = {"layer_filter": camada} if camada else {}
relatorio = modulo.validate_dataset(base, **extra)
print("PONTE_APROVADO=" + str(int(bool(relatorio.passed))))
"""


# --- areas e geometrias -----------------------------------------------------------------


def _m2_por_grau2(geom) -> float:
    """Fator aproximado graus2 -> m2 na latitude da geometria (so para o limiar de lascas)."""
    _, y0, _, y1 = geom.bounds
    return 111320.0 * 110574.0 * math.cos(math.radians((y0 + y1) / 2))


def _ha(geoms, epsg: int) -> float:
    """Soma das areas em hectares no CRS metrico (geometrias em EPSG:4674).

    Subdivide anel por anel. Num poligono inteiro, o GEOS "conserta" o resultado por conta
    propria quando as partes se encostam, e a area pode mudar.
    """
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return 0.0
    partes = shapely.get_parts(shapely.get_parts(np.array(geoms, dtype=object)))
    partes = partes[shapely.get_type_id(partes) == 3]
    aneis, de_quem = shapely.get_rings(partes, return_index=True)
    externo = np.diff(de_quem, prepend=-1) > 0  # o primeiro anel de cada poligono
    densos = shapely.polygons(shapely.segmentize(aneis, DENSIFICAR_GRAUS))
    areas = gpd.GeoSeries(densos, crs=pe.CRS_PONTE).to_crs(epsg).area.to_numpy()
    return math.fsum(np.where(externo, areas, -areas)) / 1e4


def _area(geoms) -> float:
    """Soma das areas no plano de coordenadas da base (graus2)."""
    return math.fsum(shapely.area(np.array(list(geoms), dtype=object))) if len(geoms) else 0.0


def _sem_lascas(geom):
    """(MultiPolygon sem partes menores que PARTE_MIN_M2, lista das partes retiradas)."""
    multi = pe.multipoligono(geom)
    if multi.is_empty:
        return multi, []
    partes = shapely.get_parts(multi)
    grandes = shapely.area(partes) * _m2_por_grau2(multi) >= PARTE_MIN_M2
    if grandes.all():
        return multi, []
    return shapely.multipolygons(partes[grandes]), list(partes[~grandes])


def _coluna_igual(gdf, nome: str) -> str | None:
    return next((c for c in gdf.columns if str(c).lower() == nome.lower()), None)


# --- reparo de feicoes invalidas --------------------------------------------------------


def _coberto(geom):
    """O que os contornos de uma feicao invalida cobriam, ou None se nao der para saber.

    So da para saber quando cada anel, sozinho, e um poligono valido: a area e a uniao das
    partes (contorno de fora menos os furos), com a sobreposicao contada uma vez. Anel que se
    cruza ou encosta em si mesmo nao tem area bem definida.
    """
    partes = shapely.get_parts(shapely.get_parts(np.array([shapely.force_2d(geom)], dtype=object)))
    cobertas = []
    for parte in partes[shapely.get_type_id(partes) == 3]:
        aneis = []
        for anel in shapely.get_rings(parte):
            if anel.convex_hull.area == 0:  # reduzido a ponto ou linha: nao cobre nada
                aneis.append(shapely.Polygon())
                continue
            poligono = shapely.Polygon(anel)
            if not poligono.is_valid:
                return None
            aneis.append(poligono)
        if aneis:
            cobertas.append(shapely.difference(aneis[0], shapely.union_all(aneis[1:])))
    return pe.multipoligono(shapely.union_all(cobertas))


def _aviso_reparo(nome: str, reparo: dict) -> str:
    """Frase simples sobre as feicoes invalidas reparadas numa camada."""

    def ha(valor: float) -> str:
        return f"{valor:.4f}".replace(".", ",")

    n, sem = reparo["reparadas"], reparo["sem_medida"]
    medidas = n - sem
    foram = "feição inválida foi reparada" if n == 1 else "feições inválidas foram reparadas"
    frases = [f"{nome}: {n} {foram}."]
    if medidas:
        antes, depois = reparo["area_antes_ha"], reparo["area_depois_ha"]
        quais = f"Em {medidas} delas, " if sem else ""
        diferenca = reparo["diferenca_area_ha"]
        ganho, perda = reparo["ganho_ha"], reparo["perda_ha"]
        if max(ganho, perda) < 5e-5:  # menos de meio metro quadrado
            frase = f"a área não mudou ({ha(depois)} ha)."
        else:
            if min(ganho, perda) >= 5e-5:  # um lado nao pode esconder o outro no saldo
                mudou = f"umas feições ganharam {ha(ganho)} ha e outras perderam {ha(perda)} ha"
            else:
                mudou = f"a área mudou {'+' if diferenca > 0 else '-'}{ha(abs(diferenca))} ha"
            frase = (
                f"{mudou} (no total, de {ha(antes)} para {ha(depois)} ha; antes é o que os "
                "contornos cobriam, com sobreposição contada uma vez)."
            )
        frases.append(quais + (frase if quais else frase[0].upper() + frase[1:]))
    if sem:
        quais = f"Em {sem} delas, " if medidas else ""
        frase = (
            "o contorno se cruza ou encosta em si mesmo e a área de antes não é bem definida: "
            "não dá para dizer quanto mudou. Depois do reparo, "
            f"{ha(reparo['area_depois_sem_medida_ha'])} ha."
        )
        frases.append(quais + (frase if quais else frase[0].upper() + frase[1:]))
    frases.append("Confira no mapa original.")
    return " ".join(frases)


# --- leitura, normalizacao e gravacao ---------------------------------------------------


def _ler_camada(caminho: Path, nome: str) -> gpd.GeoDataFrame:
    """Le a camada mantendo os tipos inteiros e logicos mesmo com nulos."""
    gdf = pyogrio.read_dataframe(caminho, layer=nome)
    info = pyogrio.read_info(caminho, layer=nome)
    for campo, tipo in zip(info["fields"], info["dtypes"], strict=True):
        if campo not in gdf.columns:
            continue
        if str(tipo).startswith("int"):
            gdf[campo] = gdf[campo].astype(f"Int{str(tipo)[3:]}")
        elif str(tipo) == "bool":
            gdf[campo] = gdf[campo].astype("boolean")
    return gdf


def _normalizar(gdf: gpd.GeoDataFrame, nome: str, epsg: int):
    """Camada em EPSG:4674, MultiPolygon 2D, valida, sem vazias e sem a coluna CLASSE."""
    if not isinstance(gdf, gpd.GeoDataFrame) or gdf.crs is None:
        raise ValueError(f"A camada {nome} está sem sistema de coordenadas ou sem geometria.")
    avisos = []
    originais = np.array(gdf.geometry.values, dtype=object)
    wkb_antes = shapely.to_wkb(originais, byte_order=1)
    reprojetada = not gdf.crs.equals(pe.CRS_PONTE)
    if reprojetada:
        gdf = gdf.to_crs(pe.CRS_PONTE)
        avisos.append(f"{nome}: reprojetada para EPSG:4674.")
    comparaveis = [
        pe.multipoligono(g) for g in gdf.geometry if g is not None and shapely.is_valid(g)
    ]
    novas, mudadas = [], int(reprojetada and len(gdf))
    cobertas, medidas, sem_medida = [], [], []  # so das feicoes invalidas
    for i, g in enumerate(gdf.geometry):
        coberto, invalida = None, g is not None and not shapely.is_valid(g)
        if invalida:
            coberto = _coberto(g)
            g = pe.reparar(g)
        multi = pe.multipoligono(g)
        if invalida and coberto is None:
            sem_medida.append(multi)
        elif invalida:
            cobertas.append(coberto)
            medidas.append(multi)
        novas.append(multi)
        if not reprojetada:
            mudadas += wkb_antes[i] != shapely.to_wkb(multi, byte_order=1)
    validas = np.array([not g.is_empty and g.area > 0 for g in novas], dtype=bool)
    classe = [c for c in gdf.columns if str(c).lower() == "classe"]
    if classe:
        avisos.append(f"{nome}: coluna CLASSE retirada (o padrão do Sicar não a aceita aqui).")
    atributos = gdf.drop(columns=[gdf.geometry.name, *classe])
    saida = gpd.GeoDataFrame(
        atributos.loc[validas].reset_index(drop=True),
        geometry=gpd.GeoSeries([g for g, v in zip(novas, validas, strict=True) if v],
                               crs=pe.CRS_PONTE),
    )  # fmt: skip
    info = {
        "feicoes": int(len(gdf)),
        "feicoes_mudadas": int(mudadas),
        "feicoes_retiradas": int((~validas).sum()),
        # sem a area de antes de alguma feicao, a diferenca da camada nao existe
        "diferenca_area_ha": None if sem_medida
        else _ha(saida.geometry, epsg) - _ha(comparaveis + cobertas, epsg),
    }  # fmt: skip
    if medidas or sem_medida:
        antes, depois = _ha(cobertas, epsg), _ha(medidas, epsg)
        por_feicao = [
            _ha([d], epsg) - _ha([a], epsg) for a, d in zip(cobertas, medidas, strict=True)
        ]
        info["invalidas"] = {
            "reparadas": len(medidas) + len(sem_medida),
            "sem_medida": len(sem_medida),
            "area_antes_ha": antes if medidas else None,
            "area_depois_ha": depois if medidas else None,
            "diferenca_area_ha": depois - antes if medidas else None,
            "ganho_ha": math.fsum(max(v, 0.0) for v in por_feicao) if medidas else None,
            "perda_ha": math.fsum(max(-v, 0.0) for v in por_feicao) if medidas else None,
            "area_depois_sem_medida_ha": _ha(sem_medida, epsg) if sem_medida else None,
        }
        avisos.append(_aviso_reparo(nome, info["invalidas"]))
    return saida, info, avisos


def _gravar_camadas(caminho: Path, camadas: dict[str, gpd.GeoDataFrame]) -> None:
    for nome, gdf in camadas.items():
        gdf.to_file(caminho, layer=nome, driver="GPKG", geometry_type="MultiPolygon")


def _hashes_camadas(caminho: Path) -> dict[str, str]:
    """sha256 do conteudo de cada camada (ou tabela) do GeoPackage."""
    saida = {}
    for nome, tipo in pyogrio.list_layers(caminho):
        dados = pyogrio.read_dataframe(caminho, layer=str(nome))
        if tipo is None or not isinstance(dados, gpd.GeoDataFrame):
            linhas = sorted(
                json.dumps(r, sort_keys=True, ensure_ascii=False, default=str)
                for r in pd.DataFrame(dados).to_dict("records")
            )
            saida[str(nome)] = hashlib.sha256("\n".join(linhas).encode("utf-8")).hexdigest()
        else:
            saida[str(nome)] = pe.hash_conteudo(dados)
    return saida


# --- aplicacao --------------------------------------------------------------------------


def _mancha_reparada(geom, ident: str):
    """Mancha aceita como MultiPolygon valido, com a mesma area que a pessoa aceitou.

    A mudanca de projecao pode fazer dois furos vizinhos se cruzarem por micrometros. O metodo
    padrao de reparo as vezes preenche um furo inteiro (visto num mapa real); `structure`, nao.
    """
    if geom.is_valid:
        return pe.multipoligono(geom)
    folga = TOL_CONTORNO_GRAUS * geom.length
    for reparo in (
        lambda: pe.reparar(geom),
        lambda: shapely.make_valid(geom, method="structure", keep_collapsed=False),
    ):
        nova = pe.multipoligono(reparo())
        if nova.is_valid and abs(nova.area - geom.area) <= folga:
            return nova
    raise ValueError(
        f"O contorno da mancha {ident} é inválido e o reparo mudaria a área aceita. "
        "Nenhuma versão foi criada. Recuse essa mancha e aplique de novo."
    )


def _manchas_aceitas(pasta: Path):
    """Manchas aceitas em EPSG:4674, na ordem da fusao, sem sobreposicao de arredondamento."""
    proposta = pe.ler_proposta(pasta)
    aceitas = pe.ordem_precedencia(proposta[proposta["situacao"] == pe.ACEITA])
    geoms = [
        _mancha_reparada(g, i) for g, i in zip(aceitas.geometry, aceitas["id_mancha"], strict=True)
    ]
    registro = [
        {
            "id_mancha": linha.id_mancha,
            "fonte_principal": linha.fonte_principal,
            "ano": int(linha.ano),
            "area_proposta_ha": None if pd.isna(linha.area_ha) else float(linha.area_ha),
            "sha_geom": hashlib.sha256(
                shapely.to_wkb(shapely.normalize(g), byte_order=1)
            ).hexdigest(),
        }
        for linha, g in zip(aceitas.itertuples(), geoms, strict=True)
    ]
    disjuntas = pe.separar_disjuntas(np.array(geoms, dtype=object))
    return proposta, registro, [pe.multipoligono(g) for g in disjuntas]


def _vizinhas_recortadas(antigas: np.ndarray, removidos: list) -> list[list]:
    """Para cada trecho retirado, as feicoes antropizadas que o tocam.

    Um mapa pode ter uma unica feicao com centenas de milhares de vertices. Em vez de opera-la
    inteira a cada mancha, ela e recortada em volta de cada grupo de manchas proximas e depois em
    volta da mancha. O trecho dentro da mancha e o mesmo, porque o recorte tem folga.
    """
    trechos = np.array(removidos, dtype=object)
    saida: list[list] = [[] for _ in removidos]
    if not len(trechos) or not len(antigas):
        return saida
    grande = shapely.get_num_coordinates(antigas) > VERTICES_GRANDE
    pares: dict[int, list[int]] = {}
    for j, i in shapely.STRtree(antigas).query(trechos).T:
        pares.setdefault(int(i), []).append(int(j))
    limites = shapely.bounds(trechos)
    caixas = shapely.box(*(limites + [-FOLGA_GRAUS, -FOLGA_GRAUS, FOLGA_GRAUS, FOLGA_GRAUS]).T)
    for i in sorted(pares):
        js = pares[i]
        if not grande[i]:
            for j in js:
                saida[j].append(antigas[i])
            continue
        grupos: dict[tuple, list[int]] = {}
        for j in js:
            celula = tuple(np.floor(limites[j, :2] / CELULA_GRAUS).astype(int))
            grupos.setdefault(celula, []).append(j)
        for grupo in grupos.values():
            perto = pe.so_poligonos(
                shapely.intersection(antigas[i], shapely.box(*shapely.total_bounds(caixas[grupo])))
            )
            for j in grupo:
                saida[j].append(pe.so_poligonos(shapely.intersection(perto, caixas[j])))
    return [
        [g for g in gs if not g.is_empty and shapely.intersects(trechos[j], g)]
        for j, gs in enumerate(saida)
    ]


def _fecha(a, b, comum, resto) -> bool:
    """area(a) = area(comum) + area(resto), com folga de 0,1 mm no contorno."""
    folga = TOL_CONTORNO_GRAUS * (a.length + b.length)
    return abs(a.area - comum.area - resto.area) <= folga


def _calcular(veg: gpd.GeoDataFrame, antr: gpd.GeoDataFrame, registro: list, manchas: list,
              epsg: int):  # fmt: skip
    """Tira as manchas da vegetacao e acrescenta o trecho retirado na area antropizada."""
    originais = np.array(veg.geometry.values, dtype=object)
    arvore = shapely.STRtree(originais)
    tocadas: dict[int, list[int]] = {}
    for j, m in enumerate(manchas):
        if m.is_empty:
            continue
        for i in arvore.query(m, predicate="intersects"):
            tocadas.setdefault(int(i), []).append(j)

    finais = originais.copy()
    pedacos: list[list] = [[] for _ in manchas]
    uniao_por_feicao, soma_removida, descarte_veg = {}, [], []
    for i in sorted(tocadas):
        feicao = originais[i]
        uniao = shapely.union_all([manchas[j] for j in tocadas[i]])
        removido = pe.so_poligonos(shapely.intersection(feicao, uniao))
        if removido.area * _m2_por_grau2(feicao) < PARTE_MIN_M2:
            # vazia por engano? a ordem trocada e outra conta para o GEOS
            removido = pe.so_poligonos(shapely.intersection(uniao, feicao))
        if removido.area * _m2_por_grau2(feicao) < PARTE_MIN_M2:
            continue  # so encosta: a feicao fica identica
        resto = shapely.difference(feicao, uniao)
        if not _fecha(feicao, uniao, removido, resto):  # defeito do GEOS em uma das duas contas
            removido = pe.so_poligonos(pe.intersecao_conferida(feicao, uniao))
            resto = pe.diferenca(feicao, uniao, removido)
        resto, lascas = _sem_lascas(resto)
        finais[i] = resto
        uniao_por_feicao[i] = uniao
        soma_removida.append(removido.area)
        descarte_veg.extend(lascas)
        partes = [removido]
        if len(tocadas[i]) > 1:
            partes = [
                pe.so_poligonos(shapely.intersection(removido, manchas[j])) for j in tocadas[i]
            ]
            contorno = removido.length + math.fsum(manchas[j].length for j in tocadas[i])
            # as manchas nao se sobrepoem: a soma dos pedacos tem de dar o trecho retirado
            if abs(_area(partes) - removido.area) > TOL_CONTORNO_GRAUS * contorno:
                partes = [
                    pe.so_poligonos(pe.intersecao_conferida(removido, manchas[j]))
                    for j in tocadas[i]
                ]
        for j, parte in zip(tocadas[i], partes, strict=True):
            if not parte.is_empty:
                pedacos[j].append(parte)

    antigas = np.array(antr.geometry.values, dtype=object)
    removidos = [
        pe.so_poligonos(
            partes[0] if len(partes) == 1 else shapely.union_all(partes) if partes else None
        )
        for partes in pedacos
    ]
    vizinhas = _vizinhas_recortadas(antigas, removidos)
    novas, ids_novos, por_mancha, descarte_novo = [], [], [], []
    for j, removido in enumerate(removidos):
        previa = shapely.Polygon()
        novo = removido
        if not removido.is_empty:
            if vizinhas[j]:
                existente = shapely.union_all(vizinhas[j])
                previa = pe.so_poligonos(shapely.intersection(removido, existente))
                novo = shapely.difference(removido, existente)
                if not _fecha(removido, existente, previa, novo):
                    previa = pe.so_poligonos(pe.intersecao_conferida(removido, existente))
                    novo = pe.diferenca(removido, existente, previa)
        novo, lascas = _sem_lascas(novo)
        descarte_novo.extend(lascas)
        por_mancha.append(
            {"removido": removido, "previa": previa, "novo": novo, "lascas": _area(lascas)}
        )
        if not novo.is_empty:
            novas.append(novo)
            ids_novos.append(registro[j]["id_mancha"])

    # vegetacao: mesma ordem e atributos; feicao que sumiu e retirada
    mantidas = np.array([not g.is_empty for g in finais], dtype=bool)
    veg_novo = veg.loc[mantidas].copy()
    veg_novo[veg_novo.geometry.name] = gpd.GeoSeries(
        finais[mantidas], index=veg_novo.index, crs=veg.crs
    )
    col_ha = _coluna_igual(veg_novo, "AREA_HA")
    alteradas = [i for i in uniao_por_feicao if mantidas[i]]
    if col_ha and alteradas:
        veg_novo[col_ha] = veg_novo[col_ha].astype("float64")
        for i in alteradas:
            veg_novo.loc[veg.index[i], col_ha] = _ha([finais[i]], epsg)

    antr_novo = antr.copy()
    if novas:
        col_id = _coluna_igual(antr, pe.COL_ID_PONTE) or pe.COL_ID_PONTE
        geom = antr.geometry.name
        bloco = pd.DataFrame(index=range(len(novas)))
        for c in antr.columns:
            if c == geom:
                continue
            tipo = antr[c].dtype
            if tipo.kind in "iu":
                tipo = str(tipo).replace("int", "Int").replace("uInt", "UInt")
                antr_novo[c] = antr_novo[c].astype(tipo)
            elif tipo.kind == "b":
                tipo = "boolean"
                antr_novo[c] = antr_novo[c].astype(tipo)
            bloco[c] = pd.Series([None] * len(novas), dtype=tipo)
        bloco[col_id] = pd.Series(ids_novos, dtype=object)
        col_ha = _coluna_igual(antr, "AREA_HA")
        if col_ha:
            antr_novo[col_ha] = antr_novo[col_ha].astype("float64")
            bloco[col_ha] = [_ha([g], epsg) for g in novas]
        if col_id not in antr_novo.columns:
            antr_novo[col_id] = pd.Series([None] * len(antr_novo), dtype=object,
                                          index=antr_novo.index)  # fmt: skip
        bloco[geom] = gpd.GeoSeries(novas, crs=antr.crs)
        antr_novo = gpd.GeoDataFrame(
            pd.concat([antr_novo, bloco[antr_novo.columns]], ignore_index=True),
            geometry=geom,
            crs=antr.crs,
        )

    calculo = {
        "uniao_por_feicao": uniao_por_feicao,
        "sumiram": {i for i in uniao_por_feicao if finais[i].is_empty},
        "soma_removida": math.fsum(soma_removida),
        "descarte_veg": descarte_veg,
        "descarte_novo": descarte_novo,
        "por_mancha": por_mancha,
        "novas": len(novas),
    }
    return veg_novo, antr_novo, calculo


def _exigir(condicao: bool, motivo: str) -> None:
    if not condicao:
        raise ValueError(MSG_CONFERIR.format(motivo=motivo))


def _conferir(veg0, antr0, veg1, antr1, calculo: dict, manchas: list, epsg: int) -> dict:
    """Checagens da secao 4 do plano; `veg1` e `antr1` sao as camadas relidas do arquivo."""
    for nome, gdf in ((pe.CAMADA_VEGETACAO, veg1), (pe.CAMADA_ANTROPIZADA, antr1)):
        g = np.array(gdf.geometry.values, dtype=object)
        _exigir(gdf.crs is not None and gdf.crs.equals(pe.CRS_PONTE), f"{nome} fora de EPSG:4674")
        _exigir(bool((shapely.get_type_id(g) == 6).all()), f"{nome} com tipo não MultiPolygon")
        _exigir(not shapely.has_z(g).any(), f"{nome} com coordenada Z")
        _exigir(bool(shapely.is_valid(g).all()), f"{nome} com geometria inválida")
        _exigir(not shapely.is_empty(g).any() and bool((shapely.area(g) > 0).all()),
                f"{nome} com geometria vazia ou sem área")  # fmt: skip
        _exigir(_coluna_igual(gdf, "CLASSE") is None, f"{nome} com coluna CLASSE")
    _exigir(len(veg1) > 0, f"{pe.CAMADA_VEGETACAO} ficaria vazia")

    g0 = np.array(veg0.geometry.values, dtype=object)
    uniao_por_feicao = calculo["uniao_por_feicao"]
    # posicao em veg1 de cada feicao de veg0 (as que sumiram nao estao la); se alguma tivesse
    # sumido sem dever, a conta de area logo abaixo nao fecharia
    sumiram = calculo["sumiram"]
    presentes = [i for i in range(len(g0)) if i not in sumiram]
    _exigir(len(presentes) == len(veg1), "número de feições de vegetação inesperado")
    g1 = np.full(len(g0), shapely.MultiPolygon(), dtype=object)
    g1[presentes] = np.array(veg1.geometry.values, dtype=object)

    intactas = [i for i in presentes if i not in uniao_por_feicao]
    _exigir(
        bool((shapely.to_wkb(g0[intactas]) == shapely.to_wkb(g1[intactas])).all()),
        "feição não tocada mudou",
    )

    tocadas = sorted(uniao_por_feicao)
    removido = calculo["soma_removida"]
    descarte = _area(calculo["descarte_veg"])
    erro = abs(_area(g0[tocadas]) - _area(g1[tocadas]) - removido - descarte)
    ref = removido if removido > 0 else 1.0
    folga = TOL_CONTORNO_GRAUS * math.fsum(m.length for m in manchas)
    tol = max(TOL_GRAUS * ref, folga)
    _exigir(erro <= tol, f"área não conservada na vegetação ({erro / ref:.1e})")

    fora = []
    for i in tocadas:
        perdido = shapely.difference(shapely.difference(g0[i], g1[i]), uniao_por_feicao[i])
        if perdido.area > tol:  # pode ser o defeito do GEOS tratado em pe.diferenca
            perdido = pe.diferenca(pe.diferenca(g0[i], g1[i]), uniao_por_feicao[i])
        fora.append(perdido.area - _area_lascas_em(calculo["descarte_veg"], g0[i]))
        a_mais = shapely.difference(g1[i], g0[i])
        if a_mais.area > tol:
            a_mais = pe.diferenca(g1[i], g0[i])
        fora.append(a_mais.area)
        # as contas acima dependem da intersecao feita no calculo; estas duas, nao
        sobra = max(
            g1[i].area - shapely.difference(g1[i], uniao_por_feicao[i]).area,
            shapely.intersection(g1[i], uniao_por_feicao[i]).area,
        )
        if sobra > tol:  # uma das contas pode ter falhado: refaz as duas, por outros caminhos
            sobra = max(
                pe.intersecao_conferida(g1[i], uniao_por_feicao[i]).area,
                g1[i].area
                - shapely.difference(g1[i], uniao_por_feicao[i], grid_size=GRADE_GRAUS).area,
            )
        _exigir(sobra <= tol, "sobrou vegetação dentro de mancha aceita")
    erro_fora = math.fsum(max(v, 0.0) for v in fora)
    _exigir(erro_fora <= tol, f"mudança fora das manchas ({erro_fora / ref:.1e})")

    removido_ha = _ha([p["removido"] for p in calculo["por_mancha"]], epsg)
    retirados = []
    for i in tocadas:
        r = shapely.intersection(g0[i], uniao_por_feicao[i])
        if not _fecha(g0[i], uniao_por_feicao[i], r, g1[i]):
            r = pe.intersecao_conferida(g0[i], uniao_por_feicao[i])
        retirados.append(pe.so_poligonos(r))
    soma_ha = _ha(retirados, epsg)
    erro_ha = abs(
        _ha(g0[tocadas], epsg) - _ha(g1[tocadas], epsg) - soma_ha
        - _ha(calculo["descarte_veg"], epsg)
    )  # fmt: skip
    ref_ha = soma_ha if soma_ha > 0 else 1.0
    # o que foi atribuido as manchas nao pode passar do que saiu da vegetacao
    a_mais_ha = removido_ha - soma_ha
    _exigir(a_mais_ha <= max(TOL_CONTORNO_GRAUS * HA_POR_GRAU2 * math.fsum(
        m.length + p["removido"].length
        for m, p in zip(manchas, calculo["por_mancha"], strict=True)), TOL_HA),
        f"retirado das manchas maior que o retirado da vegetação ({a_mais_ha:.1e} ha)")  # fmt: skip
    tol_ha = max(TOL_HA * ref_ha, folga * HA_POR_GRAU2)
    _exigir(erro_ha <= tol_ha, f"hectares não conservados ({erro_ha / ref_ha:.1e})")

    # area antropizada: antigas identicas; novas dentro das manchas
    n0 = len(antr0)
    _exigir(len(antr1) == n0 + calculo["novas"], "número de feições antropizadas inesperado")
    a0 = np.array(antr0.geometry.values, dtype=object)
    a1 = np.array(antr1.geometry.values, dtype=object)
    _exigir(bool((shapely.to_wkb(a0) == shapely.to_wkb(a1[:n0])).all()),
            "feição antropizada antiga mudou")  # fmt: skip
    com_novo = [j for j, p in enumerate(calculo["por_mancha"]) if not p["novo"].is_empty]
    for pos, j in enumerate(com_novo):
        extra = shapely.difference(a1[n0 + pos], manchas[j]).area
        tol_extra = max(TOL_GRAUS * ref, TOL_CONTORNO_GRAUS * manchas[j].length)
        if extra > tol_extra:  # a propria conferencia pode cair no defeito do GEOS
            extra = pe.area_excedente(a1[n0 + pos], manchas[j])
        _exigir(extra <= tol_extra, "feição nova fora da mancha aceita")
    erro_balanco, pos = [], 0
    for p in calculo["por_mancha"]:
        acrescentado = 0.0
        if not p["novo"].is_empty:
            acrescentado = a1[n0 + pos].area
            pos += 1
        erro_balanco.append(abs(p["removido"].area - acrescentado - p["previa"].area - p["lascas"]))
    erro_bal = math.fsum(erro_balanco)
    total = math.fsum(p["removido"].area for p in calculo["por_mancha"])
    ref_bal = total if total > 0 else 1.0
    _exigir(
        erro_bal <= max(TOL_GRAUS * ref_bal, folga),
        f"removido diferente de acrescentado mais sobreposição prévia ({erro_bal / ref_bal:.1e})",
    )
    return {
        "erro_conservacao_graus2_relativo": erro / ref,
        "erro_fora_das_manchas_relativo": erro_fora / ref,
        "erro_conservacao_ha_relativo": erro_ha / ref_ha,
        "erro_balanco_antropizada_relativo": erro_bal / ref_bal,
        "area_removida_ha": removido_ha,
        "area_acrescentada_ha": _ha(a1[n0:], epsg),
        "sobreposicao_previa_ha": _ha([p["previa"] for p in calculo["por_mancha"]], epsg),
        "descarte_lascas_m2": 1e4 * _ha(calculo["descarte_veg"] + calculo["descarte_novo"], epsg),
    }


def _area_lascas_em(lascas: list, feicao) -> float:
    """Area das lascas retiradas que pertenciam a feicao (para nao contar como mudanca fora)."""
    if not lascas:
        return 0.0
    return math.fsum(shapely.area(shapely.intersection(np.array(lascas, dtype=object), feicao)))


# --- historico --------------------------------------------------------------------------


def _ler_historico(pasta: Path) -> dict:
    caminho = pasta / pe.ARQ_HISTORICO
    if not caminho.exists():
        return {"versao_atual": None, "eventos": []}
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        dados["versao_atual"], list(dados["eventos"])
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError(f"{caminho.name} está ilegível; não alterei nada.") from None
    return dados


def _evento(tipo: str, de, para: str, n_manchas: int, area_ha: float) -> dict:
    return {
        "tipo": tipo,
        "de": de,
        "para": para,
        "quando": pe.agora_iso(),
        "n_manchas": n_manchas,
        "area_removida_ha": area_ha,
        "versao_inovacar": __version__,
        "commit": commit_git(),
    }


def _ler_manifesto(pasta: Path, versao: str) -> dict:
    caminho = pasta / pe.DIR_VERSOES / versao / pe.ARQ_MANIFESTO
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError(f"A versão {versao} está sem manifesto legível.") from None


def _conferir_versao(pasta: Path, versao: str) -> dict:
    """Manifesto da versao, depois de conferir o hash de conteudo de cada camada."""
    manifesto = _ler_manifesto(pasta, versao)
    base = pasta / pe.DIR_VERSOES / versao / pe.ARQ_BASE_VERSAO
    try:
        atual = _hashes_camadas(base) if base.exists() else None
    except Exception:  # arquivo corrompido: o motivo varia com o GDAL
        atual = None
    if atual != manifesto.get("sha256_conteudo"):
        raise ValueError(
            f"A versão {versao} foi alterada ou apagada depois de gravada (o conteúdo não "
            "confere com o manifesto). Nada foi mudado."
        )
    return manifesto


def _proxima_versao(pasta: Path, historico: dict) -> str:
    nomes = [e["para"] for e in historico["eventos"]]
    dir_versoes = pasta / pe.DIR_VERSOES
    if dir_versoes.is_dir():
        nomes += [p.name for p in dir_versoes.iterdir() if p.is_dir()]
    numeros = [int(n[1:]) for n in nomes if n.startswith("v") and n[1:].isdigit()]
    return f"v{max(numeros, default=0) + 1:04d}"


def _atualizar_medidas(pasta: Path, proposta, versao: str, areas: dict) -> None:
    caminho = pasta / pe.ARQ_MEDIDAS
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        assert isinstance(dados, dict)
    except (FileNotFoundError, ValueError, AssertionError):
        dados = {}  # outro erro de leitura sobe: nao sobrescrever o que nao foi lido
    dados.setdefault("aplicada", {})[versao] = areas
    dados["decisoes"] = {
        s: {
            "n": int((proposta["situacao"] == s).sum()),
            "area_ha": float(proposta.loc[proposta["situacao"] == s, "area_ha"].sum()),
        }
        for s in pe.SITUACOES
    }
    pe.gravar_json_atomico(caminho, dados)


def _separar_incompletas(pasta: Path, historico: dict) -> list[str]:
    """Trata o que uma execucao interrompida deixou em versoes\\ e devolve os avisos.

    Temporarios do programa (.tmp-*) sao apagados. Pasta vNNNN que nao consta no historico
    nunca foi registrada: e movida para versoes\\_incompletas (nada e apagado, caso o
    historico e que tenha se perdido). Versao registrada nao e tocada.
    """
    dir_versoes = pasta / pe.DIR_VERSOES
    if not dir_versoes.is_dir():
        return []
    registradas = {e["para"] for e in historico["eventos"]}
    avisos = []
    for item in sorted(dir_versoes.iterdir()):
        if not item.is_dir():
            continue
        if re.fullmatch(r"\.tmp-[0-9a-f]{8}", item.name):
            shutil.rmtree(item, ignore_errors=True)
        elif re.fullmatch(r"v\d{4,}", item.name) and item.name not in registradas:
            destino = dir_versoes / DIR_INCOMPLETAS / f"{item.name}-{uuid.uuid4().hex[:8]}"
            try:
                destino.parent.mkdir(exist_ok=True)
                item.rename(destino)
            except OSError:
                raise ValueError(
                    f"A pasta {item} sobrou de uma execução interrompida e não consegui movê-la: "
                    "feche o programa que usa o arquivo e aplique de novo."
                ) from None
            avisos.append(
                f"Uma execução anterior foi interrompida: {item.name}, sem registro no histórico, "
                f"foi movida para {destino}. As decisões não mudaram."
            )
    return avisos


def _conferir_base_proposta(pasta: Path, sha_base: str) -> list[str]:
    """Para se a base nao e a que `propor` mediu; sem como saber, devolve um aviso."""
    try:
        dados = json.loads((pasta / pe.ARQ_PROPOSTA_JSON).read_text(encoding="utf-8"))
        esperado = dados["entradas"]["base"]["sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        return ["Sem proposta.json legível: não conferi se a base é a mesma usada em 'propor'."]
    if esperado != sha_base:
        raise ValueError(
            "A base não é a mesma usada em 'propor'. Rode 'inovacar ponte propor' de novo com "
            "esta base (--atualizar mantém as decisões) ou informe a base certa. "
            "Nada foi gravado."
        )
    return []


# --- validador oficial ------------------------------------------------------------------


def _validar_atual(pasta: Path, base: Path, versao: str | None, validador: Path,
                   gravar: bool, avisos: list) -> tuple[Path, dict]:  # fmt: skip
    """Valida a versao atual (ou a base de entrada, se nada foi aplicado ainda)."""
    if versao is None:
        arquivo, manifesto = base, None
        ausentes = [c for c in pe.CAMADAS_OBRIGATORIAS if pe.nome_camada(base, c) is None]
        conjunto = "parcial" if ausentes else "completo"
    else:
        arquivo = pasta / pe.DIR_VERSOES / versao / pe.ARQ_BASE_VERSAO
        manifesto = _conferir_versao(pasta, versao)
        conjunto = manifesto["conjunto"]
    resultado = _rodar_validador(validador, arquivo, conjunto)
    if manifesto is not None and gravar:
        manifesto["validador"] = resultado
        try:
            pe.gravar_json_atomico(arquivo.parent / pe.ARQ_MANIFESTO, manifesto)
        except (OSError, ValueError) as erro:
            avisos.append(f"Não gravei o resultado do validador no manifesto: {erro}")
    return arquivo, resultado


def _rodar_validador(validador: Path, base: Path, conjunto: str) -> dict:
    """Chama o validador (GPL) em outro processo; qualquer problema vira `nao_executado`."""
    validador = Path(validador).resolve()
    if not validador.is_file():
        return {"resultado": "nao_executado", "motivo": "programa do validador não encontrado"}
    camadas = [None]
    if conjunto == "parcial":
        camadas = [
            n for alvo in pe.CAMADAS_VALIDADOR if (n := pe.nome_camada(base, alvo)) is not None
        ]
    reprovadas = []
    for camada in camadas:
        comando = [sys.executable, "-I", "-B", "-c", _CODIGO_VALIDADOR, str(validador),
                   str(base.resolve())]  # fmt: skip
        if camada:
            comando.append(camada)
        try:
            r = subprocess.run(
                comando, capture_output=True, text=True, errors="replace",
                timeout=LIMITE_VALIDADOR_S, check=False,
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            return {"resultado": "nao_executado", "motivo": "tempo esgotado"}
        except OSError as erro:
            return {"resultado": "nao_executado", "motivo": f"não consegui executar: {erro}"}
        linhas = [s for s in r.stdout.splitlines() if s.startswith("PONTE_APROVADO=")]
        if r.returncode != 0 or not linhas:
            ultima = (r.stderr.strip().splitlines() or ["sem resposta"])[-1]
            return {"resultado": "nao_executado", "motivo": f"o validador falhou: {ultima[:200]}"}
        if linhas[-1] != "PONTE_APROVADO=1":
            reprovadas.append(camada or "conjunto")
    if reprovadas:
        return {"resultado": "reprovado", "motivo": f"reprovado: {', '.join(reprovadas)}"}
    motivo = ""
    if conjunto == "parcial":
        motivo = "parcial: camadas aprovadas; o conjunto reprova na regra 2.1"
    return {"resultado": "aprovado", "motivo": motivo}


# --- aplicar e desfazer -----------------------------------------------------------------


def aplicar(pasta: Path, base: Path, epsg: int, simular: bool = False,
            validador: Path | None = None) -> dict:  # fmt: skip
    """Gera uma nova versao da base com todas as manchas aceitas (ver o plano, secao 4).

    `base` e o GeoPackage de referencia original (nunca e alterado); `epsg` e o CRS metrico
    das areas. Com `simular`, calcula e confere sem gravar nada. Se o conjunto de aceitas for
    o da versao atual, devolve `nada_a_aplicar` sem criar versao.
    """
    pasta, base = Path(pasta), Path(base)
    if not base.is_file():
        raise ValueError(f"Base de referência não encontrada: {base}")
    proposta, registro, manchas = _manchas_aceitas(pasta)
    historico = _ler_historico(pasta)
    atual = historico["versao_atual"]
    sha_base = pe.sha256_arquivo(base)
    dir_versoes = pasta / pe.DIR_VERSOES
    dir_v0 = dir_versoes / VERSAO_ORIGINAL
    recuperados = [] if simular else _separar_incompletas(pasta, historico)

    manifesto0 = None
    ja_aplicadas = set()
    if atual is not None:
        manifesto0 = _ler_manifesto(pasta, VERSAO_ORIGINAL)
        if manifesto0["base_original"]["sha256"] != sha_base:
            raise ValueError(
                "A base de entrada mudou depois da primeira aplicação. Use outra --pasta."
            )
        ja_aplicadas = {
            (m["id_mancha"], m["sha_geom"]) for m in _ler_manifesto(pasta, atual)["manchas"]
        }
    avisos = recuperados + _conferir_base_proposta(pasta, sha_base)
    if {(m["id_mancha"], m["sha_geom"]) for m in registro} == ja_aplicadas:
        nada = {"nada_a_aplicar": True, "simulado": simular,
                "versao": atual or VERSAO_ORIGINAL, "n_manchas": len(registro),
                "avisos": avisos}  # fmt: skip
        if validador is not None:
            arquivo, resultado_validador = _validar_atual(
                pasta, base, atual, validador, not simular, avisos
            )
            nada.update(base=str(arquivo), validador=resultado_validador)
        return nada

    origem = dir_v0 / pe.ARQ_BASE_VERSAO if manifesto0 else base
    nomes = {alvo: pe.nome_camada(origem, alvo) for alvo in pe.CAMADAS_PONTE}
    ausentes_ponte = [alvo for alvo, nome in nomes.items() if nome is None]
    if ausentes_ponte:
        raise ValueError(f"A base não tem a camada {', '.join(ausentes_ponte)}.")
    ausentes = [c for c in pe.CAMADAS_OBRIGATORIAS if pe.nome_camada(origem, c) is None]
    conjunto = "parcial" if ausentes else "completo"
    if ausentes:
        avisos.append(f"Conjunto parcial: a base não tem {', '.join(ausentes)}.")
    nome_veg, nome_antr = nomes[pe.CAMADA_VEGETACAO], nomes[pe.CAMADA_ANTROPIZADA]

    normalizacao = {}
    if manifesto0:
        _conferir_versao(pasta, VERSAO_ORIGINAL)
        veg, antr = _ler_camada(origem, nome_veg), _ler_camada(origem, nome_antr)
        normalizacao = manifesto0.get("normalizacao", {})
        avisos += [  # as versoes seguintes partem da base reparada: o aviso continua valendo
            _aviso_reparo(nome, info["invalidas"])
            for nome, info in normalizacao.items()
            if "invalidas" in info
        ]
    else:
        lidas = []
        for nome in (nome_veg, nome_antr):
            gdf, info, av = _normalizar(_ler_camada(origem, nome), nome, epsg)
            lidas.append(gdf)
            normalizacao[nome] = info
            avisos += av
        veg, antr = lidas

    veg_novo, antr_novo, calculo = _calcular(veg, antr, registro, manchas, epsg)
    if not len(veg_novo):
        raise ValueError(
            f"{pe.CAMADA_VEGETACAO} ficaria vazia, o que o validador reprova. Nada foi gravado."
        )
    avisos += [
        f"Mancha {m['id_mancha']} {SEM_EFEITO}"
        for m, p in zip(registro, calculo["por_mancha"], strict=True)
        if p["removido"].is_empty
    ]
    for m, p in zip(registro, calculo["por_mancha"], strict=True):
        m["removido_ha"] = _ha([p["removido"]], epsg)
        # `area_proposta_ha` veio de outra conta, em metros: serve de conferencia independente
        proposta_ha = m["area_proposta_ha"]
        if proposta_ha is not None and not p["removido"].is_empty:
            dif = m["removido_ha"] - proposta_ha
            if abs(dif) > DIF_AVISO_HA:
                avisos.append(
                    f"Mancha {m['id_mancha']}: retirada de {m['removido_ha']:.2f} ha, proposta de "
                    f"{proposta_ha:.2f} ha. Confira essa mancha no mapa."
                )

    resultado = {
        "nada_a_aplicar": False,
        "simulado": simular,
        "n_manchas": len(registro),
        "conjunto": conjunto,
        "ausentes": ausentes,
        "avisos": avisos,
    }
    if simular:
        checagens = _conferir(veg, antr, veg_novo, antr_novo, calculo, manchas, epsg)
        return {**resultado, "versao": None, **checagens}

    versao = _proxima_versao(pasta, historico)
    tmp = dir_versoes / f".tmp-{uuid.uuid4().hex[:8]}"
    criadas: list[Path] = []
    sem_versoes = not dir_versoes.exists()
    try:
        if not manifesto0:
            destino0 = tmp / VERSAO_ORIGINAL / pe.ARQ_BASE_VERSAO
            destino0.parent.mkdir(parents=True)
            shutil.copyfile(base, destino0)
            _gravar_camadas(destino0, {nome_veg: veg, nome_antr: antr})
            hashes0 = _hashes_camadas(destino0)
            pe.gravar_json_atomico(
                destino0.parent / pe.ARQ_MANIFESTO,
                {
                    "versao": VERSAO_ORIGINAL,
                    "quando": pe.agora_iso(),
                    "base_original": {"arquivo": base.name, "sha256": sha_base},
                    "conjunto": conjunto,
                    "ausentes": ausentes,
                    "normalizacao": normalizacao,
                    "manchas": [],
                    "sha256_conteudo": hashes0,
                    "sha256_arquivo": pe.sha256_arquivo(destino0),
                },
            )
            origem = destino0
        else:
            hashes0 = manifesto0["sha256_conteudo"]

        destino = tmp / versao / pe.ARQ_BASE_VERSAO
        destino.parent.mkdir(parents=True)
        shutil.copyfile(origem, destino)
        _gravar_camadas(destino, {nome_veg: veg_novo, nome_antr: antr_novo})
        checagens = _conferir(
            veg, antr, _ler_camada(destino, nome_veg), _ler_camada(destino, nome_antr),
            calculo, manchas, epsg,
        )  # fmt: skip
        hashes = _hashes_camadas(destino)
        outras = set(hashes0) - {nome_veg, nome_antr}
        _exigir(
            set(hashes) == set(hashes0) and all(hashes[n] == hashes0[n] for n in outras),
            "outra camada mudou",
        )
        manifesto = {
            "versao": versao,
            "quando": pe.agora_iso(),
            "base_original": {"arquivo": base.name, "sha256": sha_base},
            "epsg": int(epsg),
            "conjunto": conjunto,
            "ausentes": ausentes,
            "avisos": avisos,
            "manchas": registro,
            "checagens": checagens,
            "sha256_conteudo": hashes,
            "sha256_arquivo": pe.sha256_arquivo(destino),
            "validador": {"resultado": "nao_executado", "motivo": "não pedido"},
            "versao_inovacar": __version__,
            "commit": commit_git(),
        }
        reparos = {n: i["invalidas"] for n, i in normalizacao.items() if "invalidas" in i}
        if reparos:
            manifesto["reparos"] = reparos
        pe.gravar_json_atomico(destino.parent / pe.ARQ_MANIFESTO, manifesto)

        eventos = []
        if not manifesto0:
            eventos.append(_evento("importar_base", None, VERSAO_ORIGINAL, 0, 0.0))
        eventos.append(
            _evento("aplicar", atual or VERSAO_ORIGINAL, versao, len(registro),
                    checagens["area_removida_ha"])
        )  # fmt: skip
        try:
            for nome in ([] if manifesto0 else [VERSAO_ORIGINAL]) + [versao]:
                (tmp / nome).rename(dir_versoes / nome)
                criadas.append(dir_versoes / nome)
            pe.gravar_json_atomico(
                pasta / pe.ARQ_HISTORICO,
                {"versao_atual": versao, "eventos": historico["eventos"] + eventos},
            )
        except (OSError, ValueError) as erro:
            for feita in criadas:  # so as pastas criadas agora
                shutil.rmtree(feita, ignore_errors=True)
            if isinstance(erro, PermissionError):
                raise ValueError(pe.MSG_ABERTO.format(nome=pe.ARQ_BASE_VERSAO)) from None
            raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if sem_versoes and dir_versoes.is_dir() and not any(dir_versoes.iterdir()):
            dir_versoes.rmdir()

    # daqui em diante a versao existe e esta no historico: falha so vira aviso
    final = dir_versoes / versao / pe.ARQ_BASE_VERSAO
    if validador is not None:
        try:
            manifesto["validador"] = _rodar_validador(validador, final, conjunto)
            pe.gravar_json_atomico(final.parent / pe.ARQ_MANIFESTO, manifesto)
        except Exception as erro:  # noqa: B902
            avisos.append(f"Versão criada, mas não registrei o resultado do validador: {erro}")
    areas = {
        k: checagens[k]
        for k in ("area_removida_ha", "area_acrescentada_ha", "sobreposicao_previa_ha")
    }
    try:
        _atualizar_medidas(pasta, proposta, versao, areas)
    except Exception as erro:  # noqa: B902
        avisos.append(f"Versão criada, mas {pe.ARQ_MEDIDAS} não foi atualizado: {erro}")
    return {
        **resultado,
        "versao": versao,
        "base": str(final),
        "validador": manifesto["validador"],
        **checagens,
    }


def desfazer(pasta: Path, para: str | None = None) -> dict:
    """Volta `versao_atual` a anterior (ou a `para`); nao apaga versao nem muda decisao."""
    pasta = Path(pasta)
    historico = _ler_historico(pasta)
    atual = historico["versao_atual"]
    if atual is None:
        raise ValueError("Não há nada a desfazer: nenhuma versão foi aplicada nesta pasta.")
    criadas = {e["para"]: e["de"] for e in historico["eventos"] if e["tipo"] != "desfazer"}
    if para is None:
        para = criadas.get(atual)
        if para is None:
            raise ValueError("Já está na base original (v0000): não há versão anterior.")
    elif para not in criadas:
        raise ValueError(f"Versão desconhecida: {para}. Existem: {', '.join(sorted(criadas))}.")
    if para == atual:
        raise ValueError(f"A versão atual já é {para}.")
    manifesto = _conferir_versao(pasta, para)
    n = len(manifesto["manchas"])
    area = manifesto.get("checagens", {}).get("area_removida_ha", 0.0)
    pe.gravar_json_atomico(
        pasta / pe.ARQ_HISTORICO,
        {"versao_atual": para,
         "eventos": historico["eventos"] + [_evento("desfazer", atual, para, n, area)]},
    )  # fmt: skip
    return {
        "de": atual,
        "versao": para,
        "base": str(pasta / pe.DIR_VERSOES / para / pe.ARQ_BASE_VERSAO),
        "n_manchas": n,
        "mensagem": MSG_DECISOES,
    }
