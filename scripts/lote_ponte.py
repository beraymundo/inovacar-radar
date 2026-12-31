"""Roda a ponte numa amostra sorteada de municipios do Maranhao (docs/amostra_municipios.md).

Uso, da raiz do projeto (um municipio por vez; retoma de onde parou):
    python scripts/lote_ponte.py --sortear              universo e ordem (uma vez so)
    python scripts/lote_ponte.py --controle             Lagoa do Mato (controle)
    python scripts/lote_ponte.py [--maximo N]           os municipios da amostra
    python scripts/lote_ponte.py --refazer-falhas       tenta de novo so os que falharam
    python scripts/lote_ponte.py --estado [--processos N]
                                                        todos os municipios do MA, em
                                                        dados/estado_ma/ e saidas/estado_ma/
                                                        (scripts/lote_estado.py)
    python scripts/lote_ponte.py --estado --uf TO       outra UF com mapa na FBDS, em
                                                        dados/estado_to/ e saidas/estado_to/

Downloads e configuracoes em dados/amostra_ma/ (uma raiz de projeto a parte); saidas em
saidas/amostra_ma/. O arquivo com os nomes dos municipios fica so em saidas/. As decisoes do
`aplicar` sao de ENSAIO (aceita tudo): nunca sao um mapa revisado.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import time
import urllib.parse
from contextlib import contextmanager
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TRABALHO = RAIZ / "dados" / "amostra_ma"  # raiz das configuracoes do lote
SAIDA = RAIZ / "saidas" / "amostra_ma"
TRAVA = RAIZ / "saidas" / ".trava_pesado"

SEMENTE = 20261224
N_AMOSTRA = 12
ANO_IMAGEM = 2013
ANO_FINAL = 2025  # ultimo PRODES consolidado que entra na medida
DETER_DESDE = "2024-08-01"
CONTROLE = "2105922"  # Lagoa do Mato: fora do sorteio
BIOMAS = ("cerrado", "amazonia", "caatinga", "mata_atlantica", "pampa", "pantanal")
FRACAO_SEGUNDO_BIOMA = 0.01
LIMITE_DOWNLOAD_BYTES = 2 * 1024**3
PAUSA_S = 15
# pasta da FBDS com o nome anterior do municipio (conferida pelo codigo IBGE no arquivo)
PASTAS_OUTRO_NOME = {"1708254": "FORTALEZA_DO_TABOCAO", "2104552": "GOVERNADOR_EDISON_LOBAO"}

# UF -> (codigo do IBGE, preposicao, nome); todas tem pasta em https://geo.fbds.org.br/
UFS = {
    "AC": (12, "do", "Acre"), "AL": (27, "de", "Alagoas"), "AM": (13, "do", "Amazonas"),
    "AP": (16, "do", "Amapá"), "BA": (29, "da", "Bahia"), "CE": (23, "do", "Ceará"),
    "DF": (53, "do", "Distrito Federal"), "ES": (32, "do", "Espírito Santo"),
    "GO": (52, "de", "Goiás"), "MA": (21, "do", "Maranhão"), "MG": (31, "de", "Minas Gerais"),
    "MS": (50, "de", "Mato Grosso do Sul"), "MT": (51, "de", "Mato Grosso"),
    "PA": (15, "do", "Pará"), "PB": (25, "da", "Paraíba"), "PE": (26, "de", "Pernambuco"),
    "PI": (22, "do", "Piauí"), "PR": (41, "do", "Paraná"), "RJ": (33, "do", "Rio de Janeiro"),
    "RN": (24, "do", "Rio Grande do Norte"), "RO": (11, "de", "Rondônia"),
    "RR": (14, "de", "Roraima"), "RS": (43, "do", "Rio Grande do Sul"),
    "SC": (42, "de", "Santa Catarina"), "SE": (28, "de", "Sergipe"),
    "SP": (35, "de", "São Paulo"), "TO": (17, "do", "Tocantins"),
}  # fmt: skip

URL_MUNICIPIOS = "https://servicodados.ibge.gov.br/api/v1/localidades/estados/{}/municipios"
URL_MALHA_UF = "https://servicodados.ibge.gov.br/api/v3/malhas/estados/{}"
URL_FBDS_UF = "https://geo.fbds.org.br/{}/"
CAMADA_BIOMA = {
    "cerrado": ("prodes-cerrado-nb", "prodes-cerrado-nb:biome_border"),
    "amazonia": ("prodes-amazon-nb", "prodes-amazon-nb:amazon_biome_border"),
    "caatinga": ("prodes-caatinga-nb", "prodes-caatinga-nb:biome_border"),
    "mata_atlantica": ("prodes-mata-atlantica-nb", "prodes-mata-atlantica-nb:biome_border"),
    "pampa": ("prodes-pampa-nb", "prodes-pampa-nb:biome_border"),
    "pantanal": ("prodes-pantanal-nb", "prodes-pantanal-nb:biome_border"),
}


class Bloqueio(RuntimeError):
    """O servidor recusou o pedido: para o lote inteiro."""


# --- funcoes puras (testadas sem rede) --------------------------------------------------


def sortear(codigos, semente: int = SEMENTE) -> list[str]:
    ordem = sorted(str(c) for c in codigos)
    random.Random(semente).shuffle(ordem)
    return ordem


def tem_pasta(codigo: str, pasta_calculada: str, pastas: set[str]) -> bool:
    """O municipio tem pasta na FBDS, ainda que o preparar_ponte escreva o nome de outro jeito."""

    def simples(t: str) -> str:
        return re.sub(r"[^A-Z0-9]", "", t)

    alternativa = PASTAS_OUTRO_NOME.get(codigo, pasta_calculada)
    return simples(alternativa) in {simples(p) for p in pastas}


def pastas_fbds_na_listagem(listagem: str, uf: str) -> set[str]:
    """Nomes das pastas de municipio na pagina do estado no site da FBDS."""
    achadas = re.findall(rf'href="/{uf}/([^"/]+)/"', listagem)
    return {urllib.parse.unquote(p) for p in achadas}


def bioma_predominante(fracoes: dict[str, float]) -> str | None:
    """Bioma do PRODES com a maior parte da area; None se o resto (sem bioma) for maior."""
    outro = max(0.0, 1.0 - sum(fracoes.values()))
    nome = max(BIOMAS, key=lambda b: fracoes.get(b, 0.0))
    return nome if fracoes.get(nome, 0.0) > outro else None


def segundo_bioma(info: dict) -> tuple[str, float]:
    """(bioma, fracao) do maior bioma do municipio depois do predominante."""
    outros = [b for b in BIOMAS if b != info["bioma"]]
    nome = max(outros, key=lambda b: info.get(f"fracao_{b}") or 0.0)
    return nome, info.get(f"fracao_{nome}") or 0.0


def universo(municipios: list[dict]) -> list[str]:
    """Codigos elegiveis: pasta na FBDS, bioma predominante tratado, sem o controle."""
    return [
        m["codigo"] for m in municipios
        if m["na_fbds"] and m["bioma"] and m["codigo"] != CONTROLE
    ]  # fmt: skip


def epsg_utm_sul(lon: float) -> int:
    """SIRGAS 2000 / UTM sul do fuso da longitude (31983 = 23S)."""
    return 31960 + int((lon + 180) // 6) + 1


def texto_yaml(nome: str, codigo: str, epsg: int, bioma: str,
               ano_imagem: int = ANO_IMAGEM, uf: str = "MA") -> str:  # fmt: skip
    slug = f"m{codigo}"
    pasta = PASTAS_OUTRO_NOME.get(codigo)
    return (
        "# Gerado por scripts/lote_ponte.py; nao editar.\n"
        f"nome: {json.dumps(nome, ensure_ascii=False)}\n"
        f"uf: {uf}\n"
        f"codigo_ibge: {codigo}\n"
        f"epsg: {epsg}\n"
        f"bioma: {bioma}\n"
        "base_referencia:\n"
        "  origem: fbds\n" + (f"  pasta_fbds: {pasta}\n" if pasta else "") +
        f"  deter_desde: {DETER_DESDE}\n"
        f"  arquivo: dados/base_referencia/{slug}.gpkg\n"
        f"  ano_imagem: {ano_imagem}\n"
        f"  prodes: dados/{slug}/prodes_ponte.gpkg\n"
        "  prodes_preliminar_desde: 2026\n"
    )


def medir_perda(linhas, vegetacao_ha: float, ano_final: int = ANO_FINAL) -> dict:
    """`linhas`: (fonte_principal, ano, area_ha) da proposta."""
    areas = [a for f, ano, a in linhas if f == "PRODES" and int(ano) <= ano_final]
    ha = float(sum(areas))
    return {
        "perda_ha": round(ha, 2),
        "n_manchas_perda": len(areas),
        "perda_pct": round(100 * ha / vegetacao_ha, 2) if vegetacao_ha else None,
    }


def classificar_erro(texto: str) -> str:
    """ "bloqueio" (para o lote), "sem_dado" (pula e sorteia o seguinte) ou "falha"."""
    if re.search(r"\b(401|403|429) (Client Error|Forbidden|Unauthorized|Too Many)", texto):
        return "bloqueio"
    if "Too Many Requests" in texto:
        return "bloqueio"
    if "geo.fbds.org.br" in texto and re.search(r"\b404 (Client Error|Not Found)", texto):
        return "sem_dado"
    return "falha"


def resumir(valores) -> dict | None:
    v = [float(x) for x in valores if x not in (None, "")]
    if not v:
        return None
    return {
        "n": len(v),
        "mediana": round(statistics.median(v), 2),
        "minimo": round(min(v), 2),
        "maximo": round(max(v), 2),
        "total": round(sum(v), 2),
    }


def escolher(ordem: list[str], estados: dict[str, dict], n: int = N_AMOSTRA) -> list[str]:
    """Os n primeiros da ordem, pulando so os que a fonte nao tem."""
    saida = []
    for codigo in ordem:
        if estados.get(codigo, {}).get("status") == "sem_dado":
            continue
        saida.append(codigo)
        if len(saida) == n:
            break
    return saida


# --- arquivos ---------------------------------------------------------------------------


def ler_json(caminho: Path, padrao=None):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def gravar_json(caminho: Path, dados) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, caminho)


def tamanho_bytes(pasta: Path) -> int:
    return sum(p.stat().st_size for p in pasta.rglob("*") if p.is_file()) if pasta.exists() else 0


@contextmanager
def trava():
    """Trava de trabalho pesado; so remove a que este processo criou."""
    TRAVA.parent.mkdir(parents=True, exist_ok=True)
    try:
        TRAVA.mkdir()
    except FileExistsError:
        raise SystemExit(f"Outra tarefa pesada em andamento ({TRAVA}); tente depois.") from None
    try:
        yield
    finally:
        TRAVA.rmdir()


# --- universo (rede) --------------------------------------------------------------------


def montar_universo(uf: str = "MA") -> list[dict]:
    import geopandas as gpd
    import preparar_ponte as prep
    import shapely

    from inovacar import fontes

    pasta = TRABALHO / "fontes"
    pasta.mkdir(parents=True, exist_ok=True)
    sessao = fontes.sessao_http()

    def baixar(nome: str, url: str, params: dict | None = None) -> str:
        destino = pasta / nome
        if not destino.exists():
            r = fontes._get(sessao, url, params, timeout=600)
            destino.write_bytes(r.content)
            time.sleep(3)
        return destino.read_text(encoding="utf-8")

    codigo_uf = UFS[uf][0]
    url_municipios = URL_MUNICIPIOS.format(codigo_uf)
    url_malha = URL_MALHA_UF.format(codigo_uf)
    nomes = {str(m["id"]): m["nome"] for m in json.loads(baixar("municipios.json",
                                                                url_municipios))}  # fmt: skip
    malha = json.loads(baixar(f"malha_{uf.lower()}.geojson", url_malha, {
        "intrarregiao": "municipio", "formato": "application/vnd.geo+json",
        "qualidade": "intermediaria",
    }))  # fmt: skip
    mun = gpd.GeoDataFrame.from_features(malha["features"], crs=fontes.CRS_GEOGRAFICO)
    listagem = baixar(f"fbds_{uf.lower()}.html", URL_FBDS_UF.format(uf))
    pastas = pastas_fbds_na_listagem(listagem, uf)

    areas = mun.to_crs(5880).geometry.make_valid()
    fracoes = {}
    for bioma, (ws, camada) in CAMADA_BIOMA.items():
        texto = baixar(f"bioma_{bioma}.geojson", fontes.URL_PRODES_WFS.format(ws=ws), {
            "service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": camada,
            "outputFormat": "application/json", "srsName": fontes.CRS_GEOGRAFICO,
        })  # fmt: skip
        limite = gpd.GeoDataFrame.from_features(
            json.loads(texto)["features"], crs=fontes.CRS_GEOGRAFICO
        )
        quadro = shapely.box(*mun.total_bounds).buffer(0.1)
        recorte = shapely.intersection(shapely.make_valid(limite.geometry.values), quadro)
        uniao = gpd.GeoSeries([shapely.union_all(recorte)], crs=limite.crs).to_crs(5880).iloc[0]
        shapely.prepare(uniao)
        fracoes[bioma] = areas.intersection(uniao).area / areas.area

    centros = areas.centroid.to_crs(fontes.CRS_GEOGRAFICO)
    saida = []
    for i, codigo in enumerate(mun["codarea"].astype(str)):
        f = {b: round(float(min(1.0, fracoes[b].iloc[i])), 4) for b in BIOMAS}
        saida.append({
            "codigo": codigo, "uf": uf, "nome": nomes[codigo],
            "epsg": epsg_utm_sul(centros.iloc[i].x),
            "bioma": bioma_predominante(f), **{f"fracao_{b}": v for b, v in f.items()},
            "na_fbds": tem_pasta(codigo, prep.pasta_fbds(nomes[codigo]), pastas),
            "nome_pasta_confere": prep.pasta_fbds(nomes[codigo]) in pastas,
        })  # fmt: skip
    return sorted(saida, key=lambda m: m["codigo"])


def sorteio() -> dict:
    caminho = SAIDA / "sorteio.json"
    pronto = ler_json(caminho)
    if pronto:
        return pronto
    municipios = montar_universo()
    elegiveis = universo(municipios)
    dados = {
        "semente": SEMENTE,
        "n_municipios_ma": len(municipios),
        "n_com_pasta_fbds": sum(m["na_fbds"] for m in municipios),
        "n_universo": len(elegiveis),
        "ordem": sortear(elegiveis),
        "municipios": {m["codigo"]: m for m in municipios},
    }
    gravar_json(caminho, dados)
    return dados


# --- etapas de um municipio -------------------------------------------------------------


def etapa_preparar(config: Path) -> int:
    """Processo filho: roda o preparar_ponte e informa o pico de memoria dele."""
    import preparar_ponte as prep

    from inovacar.execucao import pico_memoria_mb

    codigo = prep.main(["--config", str(config)])
    print(f"PICO_MB={pico_memoria_mb()}", flush=True)
    return codigo


def rodar(comando: list[str], log: Path, limite_s: int = 3600) -> tuple[int, str, float]:
    ambiente = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    t0 = time.perf_counter()
    try:
        r = subprocess.run(
            comando, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=limite_s, cwd=RAIZ, env=ambiente, check=False,
        )  # fmt: skip
        codigo, texto = r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        codigo, texto = 124, f"Tempo esgotado ({limite_s} s)."
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(texto, encoding="utf-8")
    return codigo, texto, round(time.perf_counter() - t0, 1)


def causa(texto: str) -> str:
    """Ultima linha com conteudo (a mensagem de erro), sem o pico de memoria."""
    linhas = [s.strip() for s in texto.splitlines() if s.strip() and not s.startswith("PICO_MB=")]
    erros = [s for s in linhas if "Erro" in s or "Error" in s]
    return (erros or linhas or ["sem mensagem"])[-1][:600]


def _inovacar() -> str:
    return str(Path(sys.executable).with_name("inovacar.exe" if os.name == "nt" else "inovacar"))


def _desempenho(pasta: Path, comando: str) -> tuple[float | None, float | None]:
    etapas = (ler_json(pasta / "execucao.json") or {}).get("etapas", [])
    for e in reversed(etapas):
        if e.get("etapa") == comando:
            return e.get("duracao_s"), e.get("pico_memoria_mb")
    return None, None


def _linhas_proposta(pasta: Path) -> list[tuple]:
    from inovacar import ponte_esquema as pe

    if not (pasta / pe.ARQ_PROPOSTA).exists():
        return []
    p = pe.ler_proposta(pasta)
    return list(zip(p["fonte_principal"], p["ano"], p["area_ha"], strict=True))


def propor(config: Path, pasta: Path, log: Path, extra: list[str] | None = None) -> dict:
    """`inovacar ponte propor` (sem radar) e a medida (b). ValueError se falhar."""
    comando = [_inovacar(), "ponte", "propor", "--config", str(config), "--pasta", str(pasta),
               "--fontes", "prodes", "deter", *(extra or [])]  # fmt: skip
    if (pasta / "proposta.json").exists():
        comando.append("--refazer")
    codigo, texto, parede = rodar(comando, log)
    if codigo:
        raise ValueError(causa(texto))
    medidas = ler_json(pasta / "medidas.json")["proposta"]
    veg = medidas["vegetacao_mapa_ha"]
    duracao, pico = _desempenho(pasta, "ponte propor")
    return {
        "vegetacao_ha": veg,
        **medir_perda(_linhas_proposta(pasta), veg),
        "n_manchas_proposta": medidas["n_manchas"],
        "proposta_ha": medidas["area_proposta_ha"],
        "propor_s": duracao,
        "propor_parede_s": parede,
        "propor_pico_mb": pico,
        "avisos": "; ".join(medidas["avisos"]),
    }


def ensaio_aplicar(config: Path, origem: Path, pasta: Path, logs: Path) -> dict:
    """ENSAIO: aceita tudo numa copia da proposta e mede tempo, memoria e area."""
    from inovacar import ponte_esquema as pe

    if pasta.exists():  # so a pasta de ensaio do lote, para recomecar do zero
        shutil.rmtree(pasta)
    pasta.mkdir(parents=True)
    for nome in (pe.ARQ_PROPOSTA, pe.ARQ_PROPOSTA_JSON):
        shutil.copyfile(origem / nome, pasta / nome)
    proposta = pe.ler_proposta(pasta)
    with open(pasta / "decisoes_ENSAIO.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(pe.CABECALHO_CSV)
        for ident in proposta["id_mancha"]:
            w.writerow([ident, pe.ACEITA, "", "ENSAIO", "", "lote"])
    base = [_inovacar(), "ponte"]
    codigo, texto, _ = rodar(
        [*base, "revisar", "--config", str(config), "--pasta", str(pasta),
         "--decisoes", str(pasta / "decisoes_ENSAIO.csv")], logs / "ensaio_revisar.log",
    )  # fmt: skip
    if codigo:
        raise ValueError(causa(texto))
    codigo, texto, parede = rodar(
        [*base, "aplicar", "--config", str(config), "--pasta", str(pasta)],
        logs / "ensaio_aplicar.log",
    )  # fmt: skip
    if codigo:
        raise ValueError(causa(texto))
    aplicada = ler_json(pasta / "medidas.json")["aplicada"]["v0001"]
    aceito = float(proposta["area_ha"].sum())
    removido = aplicada["area_removida_ha"]
    duracao, pico = _desempenho(pasta, "ponte aplicar")
    return {
        "ensaio_aplicar_s": duracao,
        "ensaio_aplicar_parede_s": parede,
        "ensaio_aplicar_pico_mb": pico,
        "ensaio_aceito_ha": round(aceito, 2),
        "ensaio_removido_ha": round(removido, 2),
        "ensaio_dif_area_pct": round(100 * (removido - aceito) / aceito, 4) if aceito else None,
    }


def dois_biomas(info: dict, config: Path, pasta: Path, logs: Path) -> dict:
    """Sensibilidade: propor com o PRODES dos dois biomas."""
    import geopandas as gpd
    import pandas as pd

    from inovacar import fontes

    slug = f"m{info['codigo']}"
    dados = TRABALHO / "dados" / slug
    outro, _ = segundo_bioma(info)
    arq_outro = dados / f"prodes_{outro}.gpkg"
    if not arq_outro.exists():
        fontes.baixar_prodes(
            outro, fontes.bbox_do_limite(dados / "limite.gpkg"), arq_outro,
            ano_minimo=info.get("ano_imagem", ANO_IMAGEM) + 1,
        )  # fmt: skip
    juntos = dados / "prodes_2biomas.gpkg"
    partes = [gpd.read_file(p) for p in (dados / "prodes_ponte.gpkg", arq_outro)]
    partes = [p for p in partes if len(p)]
    gpd.GeoDataFrame(pd.concat(partes, ignore_index=True), crs=partes[0].crs).to_file(
        juntos, layer="prodes", driver="GPKG"
    )
    r = propor(config, pasta, logs / "propor_2biomas.log", ["--prodes", str(juntos)])
    return {"perda_2biomas_ha": r["perda_ha"], "perda_2biomas_pct": r["perda_pct"]}


def gravar_config(info: dict) -> Path:
    slug = f"m{info['codigo']}"
    config = TRABALHO / "config" / f"{slug}.yaml"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(
        texto_yaml(info["nome"], info["codigo"], info["epsg"], info["bioma"],
                   info.get("ano_imagem", ANO_IMAGEM), info.get("uf", "MA")),
        encoding="utf-8",
    )  # fmt: skip
    return config


def rodar_preparo(config: Path, pasta: Path) -> dict:
    """Etapa `preparar` num processo filho; reaproveita a que ja deu certo (preparar.json)."""
    pronto = ler_json(pasta / "preparar.json") or {}
    if pronto.get("ok"):
        return {"cod": 0, "texto": "", "medidas": pronto["medidas"]}
    comando = [sys.executable, str(Path(__file__).resolve()), "--etapa-preparar", str(config)]
    cod, texto, parede = rodar(comando, pasta / "preparar.log")
    pico = re.search(r"PICO_MB=([\d.]+)", texto)
    medidas = {"preparar_s": parede, "preparar_pico_mb": float(pico.group(1)) if pico else None}
    if not cod:
        gravar_json(pasta / "preparar.json", {"ok": True, "medidas": medidas})
    return {"cod": cod, "texto": texto, "medidas": medidas}


def municipio(info: dict, rotulo: str, preparo: dict | None = None) -> dict:
    """Todas as etapas de um municipio. Devolve o estado; so Bloqueio interrompe o lote.

    `preparo`: resultado de `rodar_preparo` ja obtido (modo --estado); None = preparar aqui.
    """
    codigo = info["codigo"]
    slug = f"m{codigo}"
    config = gravar_config(info)
    pasta = SAIDA / rotulo
    estado = {
        "rotulo": rotulo, "codigo": codigo, "nome": info["nome"], "bioma": info["bioma"],
        "fracao_bioma": info.get(f"fracao_{info['bioma']}"), "status": "ok", "etapa_falha": "",
        "causa": "",
    }  # fmt: skip

    def falhou(etapa: str, texto: str) -> None:
        tipo = classificar_erro(texto)
        if tipo == "bloqueio":
            raise Bloqueio(f"{rotulo}, {etapa}: {causa(texto)}")
        if tipo == "sem_dado" and not info.get("nome_pasta_confere", True):
            tipo = "falha"  # o dado existe; o script e que escreve o nome da pasta errado
        estado.update(status=tipo, etapa_falha=etapa, causa=causa(texto))

    preparo = preparo or rodar_preparo(config, pasta)
    estado.update(preparo["medidas"])
    if preparo["cod"]:
        falhou("preparar", preparo["texto"])

    dados = TRABALHO / "dados" / slug
    base = TRABALHO / "dados" / "base_referencia" / f"{slug}.gpkg"
    if estado["status"] == "sem_dado" or not (base.exists() and (dados / "prodes_ponte.gpkg")
                                              .exists()):  # fmt: skip
        return estado
    ponte = pasta / "ponte"
    try:
        estado.update(propor(config, ponte, pasta / "propor.log"))
    except (ValueError, OSError, KeyError, TypeError) as erro:
        falhou("propor", str(erro))
        return estado
    if estado["n_manchas_proposta"]:
        try:
            estado.update(ensaio_aplicar(config, ponte, pasta / "ensaio_NAO_REVISADO", pasta))
        except (ValueError, OSError, KeyError, TypeError) as erro:
            falhou("ensaio_aplicar", str(erro))
    _, fracao = segundo_bioma(info)
    if fracao >= FRACAO_SEGUNDO_BIOMA:
        try:
            estado.update(dois_biomas(info, config, pasta / "ponte_2biomas", pasta))
        except Exception as erro:  # noqa: BLE001 - sensibilidade nao derruba a medida
            if classificar_erro(str(erro)) == "bloqueio":
                raise Bloqueio(f"{rotulo}, dois biomas: {erro}") from None
            estado["erro_2biomas"] = causa(str(erro))
    return estado


# --- resumo e lote ----------------------------------------------------------------------

COLUNAS_RESUMO = (
    "rotulo", "codigo", "nome", "bioma", "fracao_bioma", "status", "etapa_falha", "causa",
    "vegetacao_ha", "perda_ha", "perda_pct", "n_manchas_perda", "n_manchas_proposta",
    "proposta_ha", "preparar_s", "preparar_pico_mb", "propor_s", "propor_parede_s",
    "propor_pico_mb", "ensaio_aplicar_s", "ensaio_aplicar_parede_s", "ensaio_aplicar_pico_mb",
    "ensaio_aceito_ha", "ensaio_removido_ha", "ensaio_dif_area_pct", "perda_2biomas_ha",
    "perda_2biomas_pct", "erro_2biomas", "avisos",
)  # fmt: skip
COLUNAS_ESTATISTICA = (
    "vegetacao_ha", "perda_ha", "perda_pct", "preparar_s", "preparar_pico_mb", "propor_s",
    "propor_pico_mb", "ensaio_aplicar_s", "ensaio_aplicar_pico_mb", "ensaio_dif_area_pct",
)  # fmt: skip


def gravar_resumo(estados: list[dict], pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    tmp = pasta / "resumo.tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUNAS_RESUMO, extrasaction="ignore")
        w.writeheader()
        w.writerows(estados)
    os.replace(tmp, pasta / "resumo.csv")
    gravar_json(pasta / "estatisticas.json", {
        "n": len(estados),
        "n_ok": sum(e["status"] == "ok" for e in estados),
        **{c: resumir(e.get(c) for e in estados) for c in COLUNAS_ESTATISTICA},
    })  # fmt: skip


def lote(dados: dict, maximo: int | None, refazer_falhas: bool, processar=None,
         pausa_s: float = PAUSA_S, saida: Path | None = None) -> list[dict]:  # fmt: skip
    """Processa a amostra, um por vez, pulando o que ja tem estado gravado."""
    processar = processar or municipio
    saida = saida or SAIDA
    estados = {
        e["codigo"]: e for p in saida.glob("*/estado.json") if (e := ler_json(p))
        and e["rotulo"] != "CTRL"
    }  # fmt: skip
    feitos, tentados = 0, set()
    while True:
        amostra = escolher(dados["ordem"], estados)
        pendentes = [
            c for c in amostra
            if c not in tentados
            and (c not in estados or (refazer_falhas and estados[c]["status"] == "falha"))
        ]  # fmt: skip
        if not pendentes or (maximo is not None and feitos >= maximo):
            break
        codigo = pendentes[0]
        tentados.add(codigo)
        # o rotulo e a posicao na ordem sorteada (pulados deixam buraco na numeracao)
        rotulo = f"A{dados['ordem'].index(codigo) + 1}"
        if feitos:
            time.sleep(pausa_s)
        if tamanho_bytes(TRABALHO) > LIMITE_DOWNLOAD_BYTES:
            raise SystemExit("Limite de download da tarefa atingido; lote parado.")
        print(f"{rotulo}: processando...", flush=True)
        info = dados["municipios"][codigo]
        try:
            estado = processar(info, rotulo)
        except Bloqueio:
            raise
        except Exception as erro:  # noqa: BLE001 - falha e resultado, o lote continua
            estado = {
                "rotulo": rotulo, "codigo": codigo, "nome": info["nome"],
                "bioma": info["bioma"], "status": "falha", "etapa_falha": "script",
                "causa": f"{type(erro).__name__}: {erro}"[:600],
            }  # fmt: skip
        estados[codigo] = estado
        gravar_json(saida / rotulo / "estado.json", estado)
        feitos += 1
        print(f"{rotulo}: {estado['status']} {estado.get('causa', '')} "
              f"perda {estado.get('perda_pct')}%", flush=True)  # fmt: skip
        finais = [estados[c] for c in escolher(dados["ordem"], estados) if c in estados]
        gravar_resumo(finais, saida)
    return [estados[c] for c in escolher(dados["ordem"], estados) if c in estados]


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    p = argparse.ArgumentParser(description="Ponte numa amostra sorteada de municípios do MA.")
    p.add_argument("--sortear", action="store_true")
    p.add_argument("--controle", action="store_true")
    p.add_argument("--maximo", type=int)
    p.add_argument("--refazer-falhas", action="store_true")
    p.add_argument("--estado", action="store_true", help="todos os municípios de um estado")
    p.add_argument("--uf", type=str.upper, choices=sorted(UFS),
                   help="com --estado: sigla do estado (padrão MA)")  # fmt: skip
    p.add_argument("--processos", type=int, help="com --estado: municípios calculados juntos")
    p.add_argument("--somente", help="com --estado: só estes códigos IBGE, separados por vírgula")
    p.add_argument("--so-estimar", action="store_true", help="com --estado: mostra a conta e sai")
    p.add_argument("--manter-ensaio", action="store_true", help="com --estado: não apaga o ensaio")
    p.add_argument("--etapa-preparar", type=Path, help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    if a.etapa_preparar:
        return etapa_preparar(a.etapa_preparar)
    if a.estado:
        if a.sortear or a.controle:
            p.error("--estado não combina com --sortear nem --controle")
        import lote_estado

        return lote_estado.executar(a)
    if a.uf or a.processos or a.somente or a.so_estimar or a.manter_ensaio:
        p.error("--uf, --processos, --somente, --so-estimar e --manter-ensaio só valem com "
                "--estado")  # fmt: skip
    with trava():
        dados = sorteio()
        if a.sortear:
            print({k: dados[k] for k in ("n_municipios_ma", "n_com_pasta_fbds", "n_universo")})
            return 0
        try:
            if a.controle:
                info = dados["municipios"][CONTROLE]
                estado = municipio(info, "CTRL")
                gravar_json(SAIDA / "CTRL" / "estado.json", estado)
                print(json.dumps(estado, ensure_ascii=False, indent=2))
                return 0 if estado["status"] == "ok" else 1
            lote(dados, a.maximo, a.refazer_falhas)
        except Bloqueio as erro:
            print(f"Lote parado, o servidor recusou o pedido: {erro}", file=sys.stderr)
            return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
