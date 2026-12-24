"""Recortes de imagem so das manchas mostradas na pagina de revisao (sem mosaico do municipio).

Para cada mancha e cada epoca: busca as cenas Sentinel-2 da estacao seca (mesma busca do
mosaico), olha a mascara de nuvem (SCL) so na janela da mancha, escolhe a cena mais limpa (ate 3,
se precisar tapar buracos) e le dela so a janela da imagem em cor natural (`visual`). Grava em
`<pasta da ponte>\\recortes`, onde `ponte revisar` procura quando nao ha mosaico.

A imagem ajuda quem revisa; ela nao prova a perda. Nao imprime nem encerra o programa.
"""

from __future__ import annotations

import json
import math
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import date
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds
from shapely.geometry import box, shape

from inovacar import mosaico as mo
from inovacar import ponte_esquema as pe
from inovacar import ponte_revisao as pr

EPOCAS = ("antes", "depois")
# A epoca "antes" para em julho: o PRODES de um ano comeca em agosto do ano anterior, entao uma
# imagem de agosto ja poderia mostrar o corte.
MESES = {"antes": ("06-01", "07-31"), "depois": ("06-01", "08-31")}
ANO_ANTES_PADRAO = 2024
ANO_MINIMO = 2018  # antes disso o Sentinel-2 L2A publico quase nao cobre o Brasil
# Cor natural, com a mesma curva fixa nas duas epocas para a comparacao valer. Valores do canal
# `visual` (8 bits): ate o joelho a faixa e linear (10 a 130, o que a vegetacao usa); acima dele o
# solo claro e comprimido em vez de estourar em branco, e so chega ao branco em 255.
TCI_MIN, TCI_CHEIO = 10, 130
CURVA_TCI = (10, 90, 200, 255)  # pontos da curva: entrada ...
CURVA_SAIDA = (0.0, 2 / 3, 0.96, 1.0)  # ... e saida (0 a 1); 2/3 = (90 - 10) / (130 - 10)
REALCE = "joelho-90"  # gravado em cada recorte: se a curva mudar, mude o nome e eles sao refeitos
LIMPA = 0.98  # fracao sem nuvem a partir da qual uma cena sozinha basta
MAX_CENAS_MANCHA = 3
MAX_CANDIDATAS = 8  # mascaras de nuvem olhadas por mancha
CENAS_POR_QUADRICULA = 8
MIN_VALIDO = 0.30  # abaixo disso a janela e quase so nuvem: fica sem imagem
CELULA_M = 10240.0  # ladrilho de 1024 px de 10 m: manchas do mesmo ladrilho sao lidas juntas
THREADS = 6  # no maximo 8 leituras simultaneas
TENTATIVAS = 3
ARQ_RESUMO = "resumo.json"
PREFIXO_LEITURA = "recortes"  # nome das threads de leitura
ESPERA_PARADA_S = 5.0  # no Ctrl+C, quanto esperar pelas leituras em andamento


class Cancelado(BaseException):
    """Pedido de parada. Fora de `Exception` para as novas tentativas não o engolirem."""


def ano_mais_recente(hoje: date | None = None) -> int:
    """Ultimo ano com a estacao seca (junho a agosto) ja encerrada."""
    hoje = hoje or date.today()
    return hoje.year if (hoje.month, hoje.day) > (8, 31) else hoje.year - 1


def ano_antes_da_mancha(ano_mancha: int, ano_antes: int, fixo: bool = False) -> int:
    """Perda do proprio ano da imagem "antes" ou anterior: usa o ano anterior ao da perda."""
    if fixo or ano_mancha > ano_antes:
        return ano_antes
    return min(ano_antes, max(ANO_MINIMO, ano_mancha - 1))


def periodo_busca(epoca: str, ano: int) -> tuple[str, str]:
    ini, fim = MESES[epoca]
    return f"{ano}-{ini}", f"{ano}-{fim}"


# ---------------------------------------------------------------- agrupamento (offline)


def grade_da_janela(esq: float, topo: float, lado: float, resolucao: float = 10.0):
    """(transform, n) da grade quadrada de saida: 10 m, ou mais grossa em manchas muito grandes."""
    res = max(resolucao, lado / pr.LADO_PX)
    n = max(int(round(lado / res)), 1)
    return from_origin(esq, topo, lado / n, lado / n), n


def agrupar(manchas: list[dict], celula: float = CELULA_M) -> list[list[dict]]:
    """Junta as manchas cujo centro cai na mesma celula (mesmo ladrilho da imagem)."""
    grupos: dict[tuple[int, int], list[dict]] = {}
    for m in manchas:
        esq, topo, lado = m["janela"]
        # as quadriculas do Sentinel-2 tem canto em multiplos de 100 km
        x, y = (esq + lado / 2) % 100_000, -(topo - lado / 2) % 100_000
        base = (math.floor((esq + lado / 2) / 100_000), math.floor((topo - lado / 2) / 100_000))
        chave = (base[0] * 100 + int(x // celula), base[1] * 100 + int(y // celula))
        grupos.setdefault(chave, []).append(m)
    return [grupos[k] for k in sorted(grupos)]


def escolher_cenas(mascaras: list[np.ndarray], limpa: float = LIMPA) -> list[int]:
    """Indices das cenas a usar, da principal as que tapam buracos.

    `mascaras` vem na ordem de menos nuvem na cena inteira. A primeira quase limpa na janela
    basta; se nenhuma for, comeca pela mais limpa e acrescenta as que mais tapam buracos.
    """
    for i, m in enumerate(mascaras):
        if m.mean() >= limpa:
            return [i]
    if not mascaras:
        return []
    primeira = max(range(len(mascaras)), key=lambda i: (mascaras[i].mean(), -i))
    escolhidas, coberto = [primeira], mascaras[primeira].copy()
    while len(escolhidas) < MAX_CENAS_MANCHA and coberto.mean() < limpa:
        ganhos = [(mascaras[i] & ~coberto).mean() for i in range(len(mascaras))]
        melhor = int(np.argmax(ganhos))
        if ganhos[melhor] < 0.01:
            break
        escolhidas.append(melhor)
        coberto |= mascaras[melhor]
    return escolhidas


def compor(imagens: list[np.ndarray], mascaras: list[np.ndarray]) -> tuple[np.ndarray, list[int]]:
    """Primeira cena valida em cada pixel. Devolve (3, h, w) e as cenas que contribuiram.

    Onde nenhuma e valida, fica o pixel da primeira cena (nuvem a vista e melhor que buraco).
    """
    saida = imagens[0].copy()
    preenchido = mascaras[0] & (imagens[0] > 0).any(axis=0)
    usadas = [0]
    for i in range(1, len(imagens)):
        novo = mascaras[i] & (imagens[i] > 0).any(axis=0) & ~preenchido
        if novo.any():
            saida[:, novo] = imagens[i][:, novo]
            preenchido |= novo
            usadas.append(i)
    return saida, usadas


def realcar(tci: np.ndarray) -> np.ndarray:
    """Cor natural com a mesma curva fixa nas duas epocas; 0 continua sendo sem dado.

    A compressao das partes claras e calculada no canal mais forte do pixel e aplicada igual aos
    tres, para o solo exposto manter a cor (comprimir canal a canal o deixaria acinzentado).
    """
    linear = np.maximum(tci.astype(np.float32) - TCI_MIN, 0) / (TCI_CHEIO - TCI_MIN)
    forte = tci.max(axis=0)
    claro = forte > CURVA_TCI[1]
    fator = np.ones(forte.shape, np.float32)
    fator[claro] = np.interp(forte[claro], CURVA_TCI, CURVA_SAIDA) / (
        (forte[claro].astype(np.float32) - TCI_MIN) / (TCI_CHEIO - TCI_MIN)
    )
    norm = np.clip(linear * fator, 0, 1)
    saida = (1 + np.round(norm * 254)).astype(np.uint8)
    saida[:, ~(tci > 0).any(axis=0)] = 0
    return saida


# ---------------------------------------------------------------- rede


def buscar(limites_wgs84, inicio: str, fim: str) -> list:
    return mo.buscar_cenas(limites_wgs84, inicio, fim, max_cenas=CENAS_POR_QUADRICULA)


class Leitor:
    """Le janelas das cenas, mantendo os arquivos abertos enquanto o grupo de manchas dura."""

    def __init__(self):
        self._abertos: dict[str, rasterio.DatasetReader] = {}

    def ler(self, item, ativo: str, crs, transformada, n: int) -> np.ndarray:
        href = item.assets[ativo].href
        if href not in self._abertos:
            self._abertos[href] = rasterio.open(href)
        metodo = Resampling.nearest if ativo == "scl" else Resampling.bilinear
        with WarpedVRT(
            self._abertos[href], crs=crs, transform=transformada, width=n, height=n,
            resampling=metodo, src_nodata=0, nodata=0,
        ) as vrt:  # fmt: skip
            return vrt.read(1) if ativo == "scl" else vrt.read()

    def fechar(self):
        for src in self._abertos.values():
            src.close()
        self._abertos.clear()


class _LeitorParavel:
    """Antes de cada leitura, confere se pediram para parar."""

    def __init__(self, leitor, parar: threading.Event):
        self._leitor, self._parar = leitor, parar

    def ler(self, *args):
        if self._parar.is_set():
            raise Cancelado
        return self._leitor.ler(*args)

    def fechar(self):
        self._leitor.fechar()


def _esperar_parada(futuros, limite: float) -> None:
    """Espera as leituras em andamento, por no máximo `limite` segundos (outro Ctrl+C encurta)."""
    fim = time.monotonic() + limite
    try:
        while time.monotonic() < fim and not all(f.done() for f in futuros):
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass


def _insistir(funcao, tentativas: int, ao_falhar=lambda: None, espera=time.sleep):
    for n in range(1, tentativas + 1):
        try:
            return funcao()
        except Exception:
            ao_falhar()
            if n == tentativas:
                raise
            espera(2 ** (n - 1))


def data_da_cena(item) -> str:
    return str(item.properties.get("datetime") or item.datetime.isoformat())[:10]


def _candidatas(itens: list, crs, janela) -> list:
    """Cenas cuja area com dado toca a janela, da menos nublada para a mais."""
    esq, topo, lado = janela
    alvo = box(*transform_bounds(crs, "EPSG:4326", esq, topo - lado, esq + lado, topo))
    toca = [i for i in itens if i.geometry is None or shape(i.geometry).intersects(alvo)]
    return sorted(toca, key=lambda i: (i.properties.get("eo:cloud_cover", 100), i.id))


def recorte_da_mancha(leitor, itens: list, crs, janela) -> tuple[np.ndarray, dict]:
    """Imagem (3, n, n) pronta e {datas, pct_nuvem, transform} de uma mancha numa epoca."""
    transformada, n = grade_da_janela(*janela)
    cenas, mascaras = [], []
    for item in _candidatas(itens, crs, janela)[:MAX_CANDIDATAS]:
        scl = leitor.ler(item, "scl", crs, transformada, n)
        mascara = mo.mascara_scl(scl)
        if not mascara.any():
            continue
        cenas.append(item)
        mascaras.append(mascara)
        if mascara.mean() >= LIMPA:
            break
    escolhidas = escolher_cenas(mascaras)
    if not escolhidas:
        raise ValueError("nenhuma cena com dado nesta janela")
    coberto = np.logical_or.reduce([mascaras[i] for i in escolhidas]).mean()
    if coberto < MIN_VALIDO:
        raise ValueError("só nuvem na janela em todas as cenas do período")
    imagens = [leitor.ler(cenas[i], "visual", crs, transformada, n) for i in escolhidas]
    img, usadas = compor(imagens, [mascaras[i] for i in escolhidas])
    if not img.any():
        raise ValueError("imagem vazia nesta janela")
    info = {
        "datas": sorted({data_da_cena(cenas[escolhidas[i]]) for i in usadas}),
        "cenas": [cenas[escolhidas[i]].id for i in usadas],
        "pct_nuvem": round(float(1 - coberto) * 100, 1),
    }
    return realcar(img), {**info, "transform": transformada}


def _gravar_tif(caminho: Path, img: np.ndarray, transformada, crs) -> None:
    def escrever(tmp: Path) -> None:
        with rasterio.open(
            tmp, "w", driver="GTiff", width=img.shape[2], height=img.shape[1], count=3,
            dtype="uint8", crs=crs, transform=transformada, compress="deflate",
            photometric="RGB",
        ) as dst:  # fmt: skip
            dst.write(img)

    pe.gravar_atomico(caminho, escrever)


# ---------------------------------------------------------------- orquestracao


def _ler_json(caminho: Path) -> dict:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _pronta(registro: dict, epoca: str, ano: int, janela, pasta: Path) -> bool:
    feito = registro.get(epoca) or {}
    return (
        feito.get("ano") == ano
        and feito.get("periodo") == list(periodo_busca(epoca, ano))
        and feito.get("realce") == REALCE  # antes e depois sempre com a mesma curva
        and registro.get("janela") == [round(v, 2) for v in janela]
        and (pasta / str(feito.get("arquivo"))).is_file()
    )


def planejar(sel, crs, ano_antes: int, ano_depois: int, antes_fixo: bool) -> list[dict]:
    """Uma entrada por mancha, com a janela na projecao da area e os anos de cada epoca."""
    geoms = sel.geometry.to_crs(crs)
    return [
        {
            "id": p.id_mancha,
            "janela": pr._janela(g),
            "anos": {
                "antes": ano_antes_da_mancha(int(p.ano), ano_antes, antes_fixo),
                "depois": ano_depois,
            },
        }
        for p, g in zip(sel.itertuples(), geoms, strict=True)
    ]


def gerar_recortes(
    cfg,
    pasta: Path,
    n: int = pr.LIMITE_PADRAO,
    ano_antes: int = ANO_ANTES_PADRAO,
    ano_depois: int | None = None,
    antes_fixo: bool = False,
    tentativas: int = TENTATIVAS,
    threads: int = THREADS,
    avisar=print,
    funcao_busca=buscar,
    fabrica_leitor=Leitor,
    espera=time.sleep,
) -> dict:
    """Baixa o que falta dos recortes das `n` maiores manchas e devolve o resumo."""
    t0 = time.time()
    pasta = Path(pasta)
    ano_depois = ano_depois or ano_mais_recente()
    if ano_antes >= ano_depois:
        raise ValueError("O ano da imagem 'antes' precisa ser menor que o da 'depois'.")
    if ano_antes < ANO_MINIMO:
        raise ValueError(f"Sentinel-2: use ano de {ANO_MINIMO} em diante.")
    if tentativas < 1 or not 1 <= threads <= 8:
        raise ValueError("Use tentativas >= 1 e de 1 a 8 leituras simultâneas.")
    sel = pr._selecionar(pe.ler_proposta(pasta), None, None, None, n)
    crs = rasterio.crs.CRS.from_epsg(cfg.epsg)
    manchas = planejar(sel, crs, ano_antes, ano_depois, antes_fixo)
    destino = pasta / pr.DIR_RECORTES
    destino.mkdir(parents=True, exist_ok=True)

    registros = {m["id"]: _ler_json(destino / f"{m['id']}.json") for m in manchas}
    falta: dict[tuple[str, int], list[dict]] = {}
    ja = 0
    for m in manchas:
        for epoca in EPOCAS:
            ano = m["anos"][epoca]
            if _pronta(registros[m["id"]], epoca, ano, m["janela"], destino):
                ja += 1
                continue
            registros[m["id"]].pop(epoca, None)  # outra epoca pedida antes: nao vale mais
            falta.setdefault((epoca, ano), []).append(m)
    total = sum(map(len, falta.values()))
    avisar(
        f"{len(manchas)} manchas, {2 * len(manchas)} recortes: {ja} já prontos, {total} a baixar."
    )

    # uma busca por epoca e ano, sobre a caixa de todas as manchas que precisam dela
    cenas: dict[tuple[str, int], list] = {}
    falhas: list[dict] = []
    for (epoca, ano), lista in sorted(falta.items()):
        j = [m["janela"] for m in lista]
        caixa = (
            min(e for e, _, _ in j), min(t - a for _, t, a in j),
            max(e + a for e, _, a in j), max(t for _, t, _ in j),
        )  # fmt: skip
        wgs = tuple(transform_bounds(crs, "EPSG:4326", *caixa))
        inicio, fim = periodo_busca(epoca, ano)
        try:
            cenas[epoca, ano] = _insistir(
                lambda w=wgs, i=inicio, f=fim: funcao_busca(w, i, f), tentativas, espera=espera
            )
            motivo = "nenhuma cena no período" if not cenas[epoca, ano] else ""
        except Exception as erro:
            if not cenas:  # nem a primeira busca passou: insistir nas outras so faz esperar
                raise ConnectionError(
                    f"a busca de imagens falhou ({type(erro).__name__}). Confira a internet e "
                    "rode de novo; o que já foi baixado continua valendo."
                ) from None
            cenas[epoca, ano], motivo = [], f"busca de cenas falhou ({type(erro).__name__})"
        avisar(f"Cenas de {epoca} {ano}: {motivo or len(cenas[epoca, ano])}")
        if motivo:
            falhas += [{"id": m["id"], "epoca": epoca, "motivo": motivo} for m in lista]

    tarefas: dict[str, list[tuple[str, int]]] = {}
    for (epoca, ano), lista in falta.items():
        if cenas[epoca, ano]:
            for m in lista:
                tarefas.setdefault(m["id"], []).append((epoca, ano))
    grupos = agrupar([m for m in manchas if m["id"] in tarefas])
    trava = threading.Lock()
    gravacao = threading.Lock()
    parar = threading.Event()
    feitos = [0]
    total = sum(map(len, tarefas.values()))

    def um_grupo(grupo: list[dict]) -> None:
        with mo._ambiente_gdal(), rasterio.Env(GDAL_HTTP_TIMEOUT=60, GDAL_HTTP_CONNECTTIMEOUT=20):
            leitor = _LeitorParavel(fabrica_leitor(), parar)
            try:
                for m in grupo:
                    um(leitor, m)
            except Cancelado:
                pass
            finally:
                leitor.fechar()

    def um(leitor, m: dict) -> None:
        ident = m["id"]
        registro = registros[ident]
        registro["janela"] = [round(v, 2) for v in m["janela"]]
        registro["epsg"] = cfg.epsg
        for epoca, ano in sorted(tarefas[ident]):
            try:
                img, info = _insistir(
                    lambda e=epoca, a=ano: recorte_da_mancha(
                        leitor, cenas[e, a], crs, m["janela"]
                    ),
                    tentativas, leitor.fechar, espera,
                )  # fmt: skip
                nome = f"{ident}_{epoca}.tif"
                # imagem e registro juntos: depois do pedido de parada nada mais é gravado
                with gravacao:
                    if parar.is_set():
                        raise Cancelado
                    _gravar_tif(destino / nome, img, info.pop("transform"), crs)
                    registro[epoca] = {
                        "arquivo": nome, "ano": ano, "periodo": list(periodo_busca(epoca, ano)),
                        "realce": REALCE, **info,
                    }  # fmt: skip
                    pe.gravar_json_atomico(destino / f"{ident}.json", registro)
            except Exception as erro:  # uma mancha com problema nao derruba as outras
                # so o texto das nossas mensagens: erros de rede trazem enderecos e caminhos
                motivo = str(erro) if type(erro) is ValueError else type(erro).__name__
                with trava:
                    falhas.append({"id": ident, "epoca": epoca, "motivo": motivo})
            with trava:
                feitos[0] += 1
                if feitos[0] % 20 == 0 or feitos[0] == total:
                    avisar(f"{feitos[0]} de {total} recortes ({time.time() - t0:.0f} s)")

    # sem `with`: a saída dele esperaria os grupos em andamento até o fim
    pool = ThreadPoolExecutor(max_workers=threads, thread_name_prefix=PREFIXO_LEITURA)
    futuros = []
    try:
        futuros = [pool.submit(um_grupo, g) for g in grupos]
        pendentes = set(futuros)
        while pendentes:
            # com prazo: no Windows, uma espera sem prazo segura o Ctrl+C
            feitas, pendentes = wait(pendentes, timeout=0.2, return_when=FIRST_COMPLETED)
            for futuro in feitas:
                futuro.result()
    except BaseException as erro:
        parar.set()
        pool.shutdown(wait=False, cancel_futures=True)
        if isinstance(erro, KeyboardInterrupt):
            avisar("Parando: esperando só a leitura em andamento (poucos segundos)...")
        _esperar_parada(futuros, ESPERA_PARADA_S)
        with gravacao:  # nenhuma gravação pela metade quando o programa sair
            pass
        raise
    pool.shutdown()

    datas = {e: [] for e in EPOCAS}
    prontos = 0
    for m in manchas:
        for epoca in EPOCAS:
            feito = registros[m["id"]].get(epoca)
            if feito:
                prontos += 1
                datas[epoca] += feito["datas"]
    resumo = {
        "gerado_em": pe.agora_iso(),
        "manchas": len(manchas),
        "recortes_pedidos": 2 * len(manchas),
        "recortes_prontos": prontos,
        "ja_prontos_antes": ja,
        "grupos": len(grupos),
        "ano_antes": ano_antes,
        "ano_depois": ano_depois,
        "intervalo_das_imagens": {e: [min(d), max(d)] for e, d in datas.items() if d},
        "falhas": sorted(falhas, key=lambda f: (f["id"], f["epoca"])),
        "tempo_s": round(time.time() - t0, 1),
    }
    pe.gravar_json_atomico(destino / ARQ_RESUMO, resumo)
    return resumo
