"""A ponte em todos os municipios de um estado (modo --estado de lote_ponte.py).

Uso, da raiz do projeto (guia em docs/estado_inteiro.md):
    python scripts/lote_ponte.py --estado [--uf TO] [--processos N] [--so-estimar]
                                  [--refazer-falhas]

Um municipio por vez baixa e prepara (servidores publicos, com pausa); N calculam ao mesmo
tempo, cada etapa num processo proprio. Retoma de onde parou. Downloads em dados/estado_<uf>/,
saidas em saidas/estado_<uf>/, padrao MA (nada se mistura com a amostra). As decisoes do
`aplicar` sao de ENSAIO (aceita tudo): nunca sao um mapa revisado.
"""

from __future__ import annotations

import csv
import ctypes
import os
import queue
import re
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import lote_ponte as lote

RAIZ = lote.RAIZ
TRABALHO = RAIZ / "dados" / "estado_ma"  # trocadas por `executar` conforme a UF
SAIDA = RAIZ / "saidas" / "estado_ma"

# UF -> {ano que a regra (ano_do_metadado) deu: legendas conferidas}. A regra nao vale em todo
# estado: no PI o mesmo padrao de metadado de 2020 aparece em mapa de 2021, e ha mapas de 2019.
# Fora do MA, o que nao estiver aqui nem em anos.csv nao roda ("sem_ano"): nada e assumido.
REGRA_CONFERIDA = {"MA": {2013: 105, 2020: 112}, "TO": {2013: 97, 2020: 41}, "GO": {2013: 234}}
# Mapas cujo ano so a legenda da: o metadado nao diz ou, no PI, a regra do MA erraria.
ANOS_DA_LEGENDA = Path(__file__).with_name("anos_da_legenda.csv")

PRODES_DESDE_PADRAO = 2013  # ano assumido quando o metadado nao diz (sai marcado)

# Medias por municipio, em MB, medidas em dados/amostra_ma (13) e dados/regiao_ma (6):
# download (FBDS + PRODES + DETER) 30 e 47; base gerada 24 e 40; saidas sem as versoes do ensaio
# cerca de 5; versoes do ensaio 50 e 86.
DOWNLOAD_MB = 35
BASE_MB = 30
SAIDA_MB = 8
VERSOES_MB = 60
FOLGA_DISCO = 1.5
MINIMO_LIVRE_GB = 3.0  # abaixo disso durante a execucao, para de baixar
# segundos por municipio: preparar (media da amostra, 47) e propor + ensaio (media de 17
# municipios, 88; nos vizinhos, maiores, 185)
PREPARO_S = 47
CALCULO_S = 88
# memoria: pico medido de ate cerca de 2 GB por municipio; o preparo chegou a 2,4 GB
GB_POR_PROCESSO = 2.0
GB_PREPARO_E_SISTEMA = 3.5
MAXIMO_PROCESSOS = 6
MINIMO_PUBLICAVEL = 10  # recorte menor que isto nao mostra a distribuicao
FALHAS_SEGUIDAS = 5  # no preparo: provavel problema de rede ou do servidor

OUTROS_BIOMAS = {
    "caatinga": "Caatinga", "mata_atlantica": "Mata Atlântica", "pampa": "Pampa",
    "pantanal": "Pantanal",
}  # fmt: skip

FINAIS = ("ok", "falha", "sem_dado")
REDE = re.compile(
    r"ConnectionError|ConnectTimeout|ReadTimeout|Max retries|timed out|NameResolution|"
    r"getaddrinfo|Connection aborted|Connection refused|RemoteDisconnected|SSLError|"
    r"\b50[0234] (Server Error|Bad Gateway|Service Unavailable|Gateway Time-out)"
)


class Interrompido(BaseException):
    """Ctrl+C: o municipio em andamento nao e gravado e sera refeito na retomada."""


SEM_ANO = "ano das imagens não conferido: leia a legenda do mapa e informe-o em anos.csv"
BIOMA_FORA = (
    "sem bioma predominante: a maior parte da área está fora dos biomas mapeados pelo PRODES"
)

# --- funcoes puras (testadas sem rede) --------------------------------------------------


def ano_do_metadado(texto: str) -> int | None:
    """Ano das imagens inferido do .shp.xml do mapa da FBDS; None se o metadado nao permite.

    Regra conferida com a legenda nos 217 mapas do MA: criado de 2015 a 2018, sem processamento
    entre 2019 e 2022 -> imagens de 2013; criado em 2022 -> imagens de 2020.

    Excecao: parte dos mapas criados de 2015 a 2018 foi refeita em marco de
    2023 e a legenda diz 2020 (conferido em 18 mapas do TO e 14 do MA, todos).
    """
    criado = re.search(r"<CreaDate>(\d{4})", texto)
    if not criado:
        return None
    ano = int(criado.group(1))
    processos = {int(a) for a in re.findall(r'Date="(\d{4})\d{4}"', texto)}
    if 2015 <= ano <= 2018 and not processos & {2019, 2020, 2021, 2022}:
        refeito = re.search(r'Date="202303\d\d"', texto)
        return 2020 if refeito else 2013
    if ano == 2022 and 2022 in processos:
        return 2020
    return None


def ler_anos(caminho: Path) -> dict[str, int]:
    """anos.csv opcional (codigo,ano): o ano lido a mao na legenda vale sobre o metadado."""
    if not caminho.exists():
        return {}
    anos = {}
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
        m = re.match(r"\s*(\d{7})\s*[,;]\s*((19|20)\d\d)\s*$", linha)
        if m:
            anos[m.group(1)] = int(m.group(2))
    return anos


def pastas(uf: str) -> tuple[Path, Path]:
    """(downloads, saidas) do estado."""
    nome = f"estado_{uf.lower()}"
    return RAIZ / "dados" / nome, RAIZ / "saidas" / nome


def uf_de(municipios: dict[str, dict]) -> str:
    """UF da lista de municipios; a do Maranhao gravada antes nao tem o campo."""
    return next((m.get("uf", "MA") for m in municipios.values()), "MA")


def separar(municipios: dict[str, dict]) -> tuple[list[str], dict[str, str]]:
    """(codigos que rodam, em ordem; {codigo: motivo} dos que ficam de fora)."""
    rodam, fora = [], {}
    for codigo in sorted(municipios):
        m = municipios[codigo]
        if not m.get("na_fbds"):
            fora[codigo] = "sem pasta na FBDS"
        elif not m.get("bioma"):
            fora[codigo] = BIOMA_FORA
        else:
            rodam.append(codigo)
    return rodam, fora


def pendentes(codigos, estados: dict, anos: dict, refazer_falhas: bool) -> list[str]:
    saida = []
    for c in codigos:
        e = estados.get(c)
        if (
            not e
            or e.get("status") not in FINAIS
            or (refazer_falhas and e["status"] == "falha")
            or (c in anos and e.get("ano_imagem") != anos[c])
        ):
            saida.append(c)
    return saida


def processos_padrao(livre_gb: float | None, nucleos: int | None) -> int:
    if not livre_gb:
        return 1
    por_memoria = int((livre_gb - GB_PREPARO_E_SISTEMA) // GB_POR_PROCESSO)
    return max(1, min(por_memoria, (nucleos or 2) - 1, MAXIMO_PROCESSOS))


def estimar(n: int, processos: int, manter_ensaio: bool = False) -> dict:
    por_mun = DOWNLOAD_MB + BASE_MB + SAIDA_MB + (VERSOES_MB if manter_ensaio else 0)
    base_s = max(n * (PREPARO_S + lote.PAUSA_S), n * CALCULO_S / processos)
    return {
        "municipios": n,
        "download_gb": round(n * DOWNLOAD_MB / 1024, 1),
        "limite_download_gb": round(max(1.0, 2 * n * DOWNLOAD_MB / 1024), 1),
        "disco_gb": round(n * por_mun / 1024, 1),
        "disco_exigido_gb": round(n * por_mun * FOLGA_DISCO / 1024 + MINIMO_LIVRE_GB, 1),
        "horas_min": round(base_s / 3600, 1),
        "horas_max": round(2 * base_s / 3600, 1),
    }


def categoria(estado: dict) -> str:
    """Causa de uma falha sem nome, codigo nem endereco (vai para o resumo publicavel)."""
    texto = estado.get("causa", "")
    regras = (
        (r"Tempo esgotado", "tempo esgotado"),
        (r"MemoryError|Unable to allocate|bad.alloc|OutOfMemory", "falta de memória"),
        (r"sem mensagem", "processo encerrado sem mensagem"),
        (r"GEOSException|TopologyException", "geometria que não pôde ser processada"),
        (r"não conservados|Checagem falhou", "checagem de área da ponte"),
        (r"ficou vazia", "mapa sem uma das duas camadas"),
        (r"Classes do mapa", "classe do mapa sem camada definida"),
        (r"\b404 ", "arquivo não encontrado no servidor"),
        (REDE.pattern, "rede"),
    )
    nome = next((n for r, n in regras if re.search(r, texto)), "outra (ver falhas.csv)")
    return f"{estado.get('etapa_falha') or 'script'}: {nome}"


def _distribuicao(estados: list[dict]) -> dict | None:
    v = [float(e["perda_pct"]) for e in estados if e.get("perda_pct") is not None]
    if not v:
        return None
    q = statistics.quantiles(v, n=4, method="inclusive") if len(v) > 1 else v * 3
    veg = sum(float(e["vegetacao_ha"]) for e in estados if e.get("perda_pct") is not None)
    perda = sum(float(e["perda_ha"]) for e in estados if e.get("perda_pct") is not None)
    return {
        "n": len(v), "min": min(v), "q1": q[0], "mediana": statistics.median(v), "q3": q[2],
        "max": max(v), "perda_ha": perda, "vegetacao_ha": veg,
    }  # fmt: skip


def texto_publicavel(estados: list[dict], n_estado: int, fora: dict, horas: float,
                     uf: str = "MA", parciais: int = 0) -> str:  # fmt: skip
    """Resumo sem nome nem codigo de municipio.

    `parciais`: municipios rodados com parte da area fora dos dois maiores biomas dele.
    """
    _, de, nome_uf = lote.UFS[uf]
    sem_bioma = sum(m == BIOMA_FORA for m in fora.values())
    ok = [e for e in estados if e["status"] == "ok"]
    falhas = [e for e in estados if e["status"] == "falha"]
    sem_dado = [e for e in estados if e["status"] == "sem_dado"]
    rede = [e for e in estados if e["status"] == "rede"]
    sem_ano = sum(e["status"] == "sem_ano" for e in estados)
    pend = n_estado - len(fora) - len(ok) - len(falhas) - len(sem_dado) - sem_ano
    linhas = [
        f"# A ponte nos municípios {de} {nome_uf}: resumo da execução",
        "",
        "O `aplicar` deste lote é **ENSAIO** (aceita todas as manchas). Nenhum mapa aqui foi "
        'revisado. "Perda registrada" é a parte da vegetação do mapa com registro no PRODES '
        "até 2025, em manchas de 1 ha ou mais (cálculo nosso sobre FBDS e PRODES).",
        "",
        f"Gerado em {datetime.now():%d/%m/%Y %H:%M}.",
        "",
        "| Municípios | Quantos |",
        "|---|---|",
        f"| No estado | {n_estado} |",
        f"| Rodaram sem falha | {len(ok)} |",
        f"| Com falha | {len(falhas)} |",
        f"| Sem mapa disponível | {len(sem_dado) + len(fora) - sem_bioma} |",
        f"| Ainda por rodar (inclui {len(rede)} parados por rede) | {pend} |",
    ]
    if sem_bioma:
        linhas.insert(-1, f"| Fora dos biomas do PRODES (não rodam) | {sem_bioma} |")
    if sem_ano:
        linhas.insert(-1, f"| Sem ano das imagens conferido (não rodam) | {sem_ano} |")
    if falhas:
        linhas += ["", "## Falhas por causa", "", "| Etapa: causa | Quantos |", "|---|---|"]
        causas = [categoria(e) for e in falhas]
        linhas += [f"| {c} | {causas.count(c)} |" for c in sorted(set(causas))]
    fontes = [e.get("ano_fonte") for e in ok]
    anos = [e.get("ano_imagem") for e in ok if e.get("ano_fonte") != "assumido"]
    conferidos = REGRA_CONFERIDA.get(uf)
    if conferidos:
        regra = f"conferida com a legenda em {sum(conferidos.values())} mapas"
        if uf != "MA":
            regra += f" {de} {nome_uf}"
    else:
        regra = "regra NÃO conferida neste estado: nada é lido do metadado"
    linhas += ["", "## Ano das imagens dos mapas (rodados sem falha)", ""]
    linhas += [f"- Imagens de {a}: {anos.count(a)}" for a in sorted(set(anos))]
    linhas += [
        f"- Lido do metadado: {fontes.count('metadado')} (inferência pela data de criação do "
        f"arquivo, {regra})",
        f"- Lido direto na legenda do mapa: {fontes.count('legenda')}",
        f"- Informado à mão (anos.csv): {fontes.count('informado')}",
        f"- **Ano NÃO lido, assumido {PRODES_DESDE_PADRAO}: {fontes.count('assumido')}** "
        "(conferir a legenda do mapa antes de usar)",
    ]
    linhas += [
        "",
        "## Distribuição da perda registrada (% da vegetação do mapa)",
        "",
        "| Recorte | n | Mínimo | 1º quartil | Mediana | 3º quartil | Máximo | Perda (ha) | "
        "Vegetação (ha) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    lidos = [e for e in ok if e.get("ano_fonte") != "assumido"]
    recortes = [
        ("Ano lido", lidos),
        ("Ano assumido", [e for e in ok if e.get("ano_fonte") == "assumido"]),
        ("Cerrado, ano lido", [e for e in lidos if e.get("bioma") == "cerrado"]),
        ("Amazônia, ano lido", [e for e in lidos if e.get("bioma") == "amazonia"]),
    ]
    for bioma, nome in OUTROS_BIOMAS.items():
        grupo = [e for e in lidos if e.get("bioma") == bioma]
        if grupo:
            recortes.append((f"{nome}, ano lido", grupo))
    contas = [(nome, _distribuicao(grupo)) for nome, grupo in recortes]
    poucos = any(d and d["n"] < MINIMO_PUBLICAVEL for _, d in contas)
    for i, (nome, d) in enumerate(contas):
        if d and d["n"] >= MINIMO_PUBLICAVEL:
            # com um recorte escondido, total menos os outros daria os hectares dele
            hectares = f"{d['perda_ha']:.0f} | {d['vegetacao_ha']:.0f}"
            if poucos and i:
                hectares = "- | -"
            linhas.append(
                f"| {nome} | {d['n']} | {d['min']:.2f} | {d['q1']:.2f} | {d['mediana']:.2f} | "
                f"{d['q3']:.2f} | {d['max']:.2f} | {hectares} |"
            )
    if poucos:  # com poucos municipios, minimo e maximo seriam os valores de cada um
        linhas += ["", f"Recorte com menos de {MINIMO_PUBLICAVEL} municípios não é mostrado, "
                   "nem os hectares dos demais, que o revelariam por subtração."]
    dois = [e for e in ok if e.get("perda_2biomas_ha") is not None]
    if dois and uf != "MA":  # o resumo do Maranhao fica como foi publicado
        a_mais = sum(e["perda_2biomas_ha"] - e["perda_ha"] for e in dois)
        linhas += [
            "",
            f"A tabela conta só o PRODES do bioma que ocupa a maior parte de cada município. Em "
            f"{len(dois)} deles, outro bioma ocupa 1% ou mais da área"
            + (f": somar o PRODES desse bioma acrescentaria {a_mais:.0f} ha."
               if len(dois) >= MINIMO_PUBLICAVEL else "."),
        ]  # fmt: skip
    if parciais:
        linhas += [
            "",
            f"Em {parciais} municípios rodados, mais de 1% da área está fora dos dois "
            "maiores biomas do município: a perda nessa parte não é medida, e a vegetação dela "
            "entra no denominador.",
        ]
    linhas += [
        "",
        "No bioma Amazônia o PRODES registra só o primeiro corte de floresta: zero não quer "
        "dizer que não houve perda de vegetação. Os biomas não são comparáveis nesta medida.",
        "",
        "## Tempo e memória",
        "",
        "| Etapa | n | Mediana (s) | Máximo (s) | Total (s) | Pico de memória (MB) |",
        "|---|---|---|---|---|---|",
    ]
    for nome, tempo, pico in (
        ("preparar", "preparar_s", "preparar_pico_mb"),
        ("propor", "propor_s", "propor_pico_mb"),
        ("aplicar (ensaio)", "ensaio_aplicar_s", "ensaio_aplicar_pico_mb"),
    ):
        t = lote.resumir(e.get(tempo) for e in estados)
        m = lote.resumir(e.get(pico) for e in estados)
        if t:
            linhas.append(
                f"| {nome} | {t['n']} | {t['mediana']} | {t['maximo']} | {t['total']} | "
                f"{m['maximo'] if m else 'não medido'} |"
            )
    linhas += [
        "",
        f"Tempo de relógio somado das execuções: {horas:.2f} h. O pico é o do maior processo, "
        "não a soma dos que rodaram juntos.",
        "",
    ]
    return "\n".join(linhas)


# --- arquivos ---------------------------------------------------------------------------


def _csv(caminho: Path, colunas, linhas) -> None:
    tmp = caminho.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, colunas, extrasaction="ignore")
        w.writeheader()
        w.writerows(linhas)
    try:
        os.replace(tmp, caminho)
    except PermissionError:  # aberto no Excel: fica o .tmp e a execucao segue
        print(f"Aviso: feche o arquivo {caminho.name}; não consegui atualizar.", flush=True)


def gravar_resumos(estados: dict, municipios: dict, fora: dict, horas: float) -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    lista = [estados[c] for c in sorted(estados)]
    colunas = (*lote.COLUNAS_RESUMO, "ano_imagem", "ano_fonte")
    _csv(SAIDA / "resumo.csv", colunas, lista)
    _csv(SAIDA / "falhas.csv", ("codigo", "nome", "etapa_falha", "status", "causa"),
         [e for e in lista if e["status"] in ("falha", "rede")])  # fmt: skip
    sem = [{"codigo": c, "nome": municipios[c]["nome"], "motivo": m} for c, m in fora.items()]
    sem += [
        {"codigo": e["codigo"], "nome": e["nome"], "motivo": "arquivo do mapa não existe (404)"}
        for e in lista if e["status"] == "sem_dado"
    ]  # fmt: skip
    _csv(SAIDA / "sem_mapa.csv", ("codigo", "nome", "motivo"), sem)
    uf = uf_de(municipios)
    parciais = 0
    if uf != "MA":  # o resumo do Maranhao fica como foi publicado
        parciais = sum(
            (m.get(f"fracao_{m['bioma']}") or 0) + lote.segundo_bioma(m)[1]
            < 1 - lote.FRACAO_SEGUNDO_BIOMA
            for c, m in municipios.items()
            if c not in fora and estados.get(c, {}).get("status") == "ok"
        )  # fmt: skip
    (SAIDA / "resumo_publicavel.md").write_text(
        texto_publicavel(lista, len(municipios), fora, horas, uf, parciais), encoding="utf-8"
    )


def ler_estados() -> dict:
    saida = {}
    for p in SAIDA.glob("m*/estado.json"):
        e = lote.ler_json(p)
        if e:
            saida[e["codigo"]] = e
    return saida


def bytes_baixados() -> int:
    """O que veio da rede (sem contar a base gerada no computador)."""
    dados = TRABALHO / "dados"
    total = lote.tamanho_bytes(TRABALHO / "fontes")
    if dados.exists():
        total += sum(
            lote.tamanho_bytes(p) for p in dados.iterdir()
            if p.is_dir() and p.name != "base_referencia"
        )  # fmt: skip
    return total


def memoria_livre_gb() -> float | None:
    try:
        if sys.platform == "win32":

            class _Estado(ctypes.Structure):
                _fields_ = [("tamanho", ctypes.c_ulong), ("carga", ctypes.c_ulong)] + [
                    (n, ctypes.c_ulonglong)
                    for n in ("total", "livre", "pt", "pl", "vt", "vl", "ext")
                ]  # fmt: skip

            m = _Estado()
            m.tamanho = ctypes.sizeof(m)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return None
            return m.livre / 1024**3
        texto = Path("/proc/meminfo").read_text(encoding="ascii")
        return int(re.search(r"MemAvailable:\s+(\d+)", texto).group(1)) / 1024**2
    except Exception:  # noqa: BLE001 - sem a medida, vale 1 processo
        return None


def _travar_arquivo(f) -> None:
    """Trava do sistema operacional: some sozinha se o processo morrer ou o PC desligar."""
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def trava():
    """Uma execucao do estado por vez, respeitando a trava de trabalho pesado do projeto.

    A trava pesada e uma pasta e sobrevive a um desligamento. A marca `.criou_a_trava` diz que
    a pasta que ficou foi criada por este modo, e so entao ela e reaproveitada.
    """
    SAIDA.mkdir(parents=True, exist_ok=True)
    marca = SAIDA / ".criou_a_trava"
    with open(SAIDA / ".em_uso", "a+") as f:
        try:
            f.seek(0)
            _travar_arquivo(f)
        except OSError:
            raise SystemExit("Já há uma execução do estado em andamento nesta pasta.") from None
        lote.TRAVA.parent.mkdir(parents=True, exist_ok=True)
        if not (marca.exists() and lote.TRAVA.exists()):
            try:
                lote.TRAVA.mkdir()
            except FileExistsError:
                raise SystemExit(
                    f"Outra tarefa pesada em andamento ({lote.TRAVA}); tente depois."
                ) from None
            marca.write_text("trava criada pelo modo --estado\n", encoding="utf-8")
        try:
            yield
        finally:
            lote.TRAVA.rmdir()
            marca.unlink(missing_ok=True)


# --- processos filhos -------------------------------------------------------------------


class Filhos:
    """Substitui `lote.rodar`: guarda os processos filhos para poder encerra-los no Ctrl+C.

    Cada filho abre num grupo proprio, para o Ctrl+C chegar so ao processo principal; senao o
    filho morreria antes e o municipio seria gravado como falha.
    """

    def __init__(self):
        self.parar = threading.Event()
        self._vivos: set[subprocess.Popen] = set()
        self._trinco = threading.Lock()

    def rodar(self, comando: list[str], log: Path, limite_s: int = 3600):
        ambiente = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        grupo = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if os.name == "nt" else {"start_new_session": True}
        )  # fmt: skip
        t0 = time.perf_counter()
        with self._trinco:
            if self.parar.is_set():
                raise Interrompido
            p = subprocess.Popen(
                comando, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                cwd=RAIZ, env=ambiente, **grupo,
            )  # fmt: skip
            self._vivos.add(p)
        try:
            try:
                saida, erros = p.communicate(timeout=limite_s)
                codigo, texto = p.returncode, saida + erros
            except subprocess.TimeoutExpired:
                self._encerrar(p)
                p.communicate()
                codigo, texto = 124, f"Tempo esgotado ({limite_s} s)."
        finally:
            with self._trinco:
                self._vivos.discard(p)
        if self.parar.is_set():
            raise Interrompido
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(texto, encoding="utf-8")
        return codigo, texto, round(time.perf_counter() - t0, 1)

    @staticmethod
    def _encerrar(p: subprocess.Popen) -> None:
        """So o processo criado aqui e os filhos dele."""
        if p.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)],
                           capture_output=True, check=False)  # fmt: skip
        else:
            os.killpg(p.pid, signal.SIGKILL)

    def interromper(self) -> None:
        with self._trinco:
            self.parar.set()
            vivos = list(self._vivos)
        for p in vivos:
            self._encerrar(p)


# --- preparo (um por vez, com rede) -----------------------------------------------------


def ano_do_mapa(info: dict, informados: dict, sessao) -> tuple[int, str, bool]:
    """(ano, fonte, usou_rede). Fonte: informado, legenda, metadado, assumido (so no MA) ou
    sem_ano."""
    import preparar_ponte as prep

    codigo = info["codigo"]
    if codigo in informados:
        return informados[codigo], "informado", False
    da_legenda = ler_anos(ANOS_DA_LEGENDA)
    if codigo in da_legenda:
        return da_legenda[codigo], "legenda", False
    uf = info.get("uf", "MA")
    arquivo = f"{uf}_{codigo}_USO.shp.xml"
    destino = TRABALHO / "dados" / "fbds" / arquivo
    usou_rede = False
    if not destino.exists():
        pasta = lote.PASTAS_OUTRO_NOME.get(codigo) or prep.pasta_fbds(info["nome"])
        url = prep.URL_FBDS.format(uf=uf, municipio=pasta, arquivo=arquivo)
        r = sessao.get(url, timeout=60)
        usou_rede = True
        if r.status_code != 404:
            r.raise_for_status()
        if r.status_code == 200 and "text/html" not in r.headers.get("content-type", ""):
            destino.parent.mkdir(parents=True, exist_ok=True)
            tmp = destino.with_suffix(".tmp")
            tmp.write_bytes(r.content)
            os.replace(tmp, destino)
    ano = None
    if destino.exists():
        ano = ano_do_metadado(destino.read_text(encoding="utf-8", errors="replace"))
    if ano is None:
        ano_certo = False
    else:
        ano_certo = ano in REGRA_CONFERIDA.get(uf, {})
    if uf == "MA":
        return (ano, "metadado", usou_rede) if ano_certo else (
            PRODES_DESDE_PADRAO, "assumido", usou_rede)  # fmt: skip
    return (ano, "metadado", usou_rede) if ano_certo else (None, "sem_ano", usou_rede)


def refazer_se_mudou_o_ano(codigo: str, ano: int) -> None:
    """Ano diferente do usado antes: apaga o PRODES e as marcas deste modo para refazer."""
    pasta = SAIDA / f"m{codigo}"
    antes = lote.ler_json(pasta / "ano.json")
    if antes and antes["ano"] != ano:
        dados = TRABALHO / "dados" / f"m{codigo}"
        velhos = [pasta / "preparar.json", pasta / "estado.json", *dados.glob("prodes_*.gpkg")]
        for arquivo in velhos:
            arquivo.unlink(missing_ok=True)


def outro_bioma(info: dict) -> tuple[str, str]:
    outro, _ = lote.segundo_bioma(info)
    return outro, f"fracao_{outro}"


def baixar_outro_bioma(info: dict) -> None:
    """PRODES do segundo bioma, baixado aqui para o calculo nao precisar de rede."""
    from inovacar import fontes

    dados = TRABALHO / "dados" / f"m{info['codigo']}"
    outro, _ = outro_bioma(info)
    destino = dados / f"prodes_{outro}.gpkg"
    if not destino.exists():
        tmp = dados / "baixando_2bioma.gpkg"
        fontes.baixar_prodes(
            outro, fontes.bbox_do_limite(dados / "limite.gpkg"), tmp,
            ano_minimo=info["ano_imagem"] + 1,
        )  # fmt: skip
        os.replace(tmp, destino)
    (dados / "prodes_2biomas.gpkg").unlink(missing_ok=True)


def preparar_um(info: dict, informados: dict, sessao) -> tuple[dict, dict | None, bool]:
    """(info com o ano, preparo, usou_rede). preparo None: falha de rede antes de preparar."""
    codigo = info["codigo"]
    pasta = SAIDA / f"m{codigo}"
    pasta.mkdir(parents=True, exist_ok=True)
    ano, fonte, usou_rede = ano_do_mapa(info, informados, sessao)
    if ano is None:  # nem baixa o mapa: ano errado gera perda falsa
        return info, {"cod": 0, "texto": "", "medidas": {}, "sem_ano": True}, usou_rede
    refazer_se_mudou_o_ano(codigo, ano)
    lote.gravar_json(pasta / "ano.json", {"ano": ano, "fonte": fonte})
    info = {**info, "ano_imagem": ano, "ano_fonte": fonte}
    feito = (lote.ler_json(pasta / "preparar.json") or {}).get("ok")
    if not feito:
        iniciado = pasta / "preparar.iniciado"
        if iniciado.exists():  # caiu no meio: o limite e o unico arquivo sem escrita atomica
            (TRABALHO / "dados" / f"m{codigo}" / "limite.gpkg").unlink(missing_ok=True)
        iniciado.write_text("", encoding="utf-8")
    preparo = lote.rodar_preparo(lote.gravar_config(info), pasta)
    usou_rede = usou_rede or not feito
    base = TRABALHO / "dados" / "base_referencia" / f"m{codigo}.gpkg"
    prodes = TRABALHO / "dados" / f"m{codigo}" / "prodes_ponte.gpkg"
    _, chave = outro_bioma(info)
    if info.get(chave, 0.0) >= lote.FRACAO_SEGUNDO_BIOMA and base.exists() and prodes.exists():
        try:
            baixar_outro_bioma(info)
        except Exception as erro:  # noqa: BLE001 - sensibilidade nao derruba a medida
            if lote.classificar_erro(str(erro)) == "bloqueio":
                raise lote.Bloqueio(f"m{codigo}, dois biomas: {erro}") from None
            if REDE.search(f"{type(erro).__name__}: {erro}"):
                raise  # o municipio fica como "rede" e volta na retomada
            info = {**info, chave: 0.0, "erro_2biomas": lote.causa(str(erro))}
    return info, preparo, usou_rede


# --- execucao ---------------------------------------------------------------------------


class Execucao:
    def __init__(self, municipios, fora, lista, processos, informados, manter_ensaio, filhos,
                 limite_download: float, preparar=None, calcular=None,
                 pausa_s: float | None = None):  # fmt: skip
        self.municipios, self.fora, self.lista = municipios, fora, lista
        self.processos, self.informados = processos, informados
        self.manter_ensaio, self.filhos = manter_ensaio, filhos
        self.limite_download = limite_download
        self.preparar = preparar or preparar_um
        self.calcular = calcular or lote.municipio
        self.pausa_s = lote.PAUSA_S if pausa_s is None else pausa_s
        self.estados = ler_estados()
        self.fila: queue.Queue = queue.Queue()
        self.sem_downloads = ""  # motivo pelo qual parou de baixar
        self.codigo_saida = 0
        self.agora: dict[str, str] = {}
        self.feitos = 0
        self.trinco = threading.Lock()
        self.t0 = time.monotonic()
        sessoes = lote.ler_json(SAIDA / "sessoes.json", []) or []
        self.horas_antes = sum(s["horas"] for s in sessoes)
        self.sessoes = sessoes

    def horas(self) -> float:
        return (time.monotonic() - self.t0) / 3600

    def parar_downloads(self, motivo: str, codigo_saida: int) -> None:
        self.sem_downloads, self.codigo_saida = motivo, codigo_saida
        print(f"Downloads parados: {motivo}", file=sys.stderr, flush=True)

    def estado_de_falha(self, info: dict, etapa: str, texto: str, status="falha") -> dict:
        return {
            "rotulo": f"m{info['codigo']}", "codigo": info["codigo"], "nome": info["nome"],
            "bioma": info["bioma"], "status": status, "etapa_falha": etapa, "causa": texto[:600],
        }  # fmt: skip

    def registrar(self, info: dict, estado: dict, segundos: float) -> None:
        for chave in ("ano_imagem", "ano_fonte", "erro_2biomas"):
            if chave in info:
                estado[chave] = info[chave]
        estado["municipio_s"] = round(segundos, 1)
        with self.trinco:
            if self.filhos.parar.is_set():
                return
            codigo = info["codigo"]
            lote.gravar_json(SAIDA / f"m{codigo}" / "estado.json", estado)
            self.estados[codigo] = estado
            self.feitos += 1
            feitos, total = self.feitos, len(self.lista)
            resta = self.horas() / feitos * (total - feitos)
            falhas = sum(e["status"] == "falha" for e in self.estados.values())
            ano = f" imagens {estado.get('ano_imagem')}" + (
                " (ASSUMIDO)" if estado.get("ano_fonte") == "assumido" else "")  # fmt: skip
            if estado["status"] == "sem_ano":
                ano = f" ({SEM_ANO})"
            print(f"[{feitos}/{total}] m{codigo} {estado['status']}{ano}"
                  f" {segundos:.0f}s | falhas {falhas} | restam cerca de {resta:.1f} h",
                  flush=True)  # fmt: skip
            gravar_resumos(self.estados, self.municipios, self.fora,
                           self.horas_antes + self.horas())  # fmt: skip

    def baixar(self) -> None:
        """Faixa unica de download e preparo."""
        from inovacar import fontes

        sessao = fontes.sessao_http()
        seguidas = 0
        try:
            for codigo in self.lista:
                if self.filhos.parar.is_set() or self.sem_downloads:
                    return
                if bytes_baixados() > self.limite_download:
                    return self.parar_downloads("limite de download da execução atingido", 4)
                if shutil.disk_usage(SAIDA).free < MINIMO_LIVRE_GB * 1024**3:
                    return self.parar_downloads("pouco espaço livre no disco", 4)
                info = self.municipios[codigo]
                self.agora["preparo"] = codigo
                t0 = time.monotonic()
                try:
                    info, preparo, usou_rede = self.preparar(info, self.informados, sessao)
                    texto = preparo["texto"] if preparo["cod"] else ""
                except lote.Bloqueio as erro:
                    return self.parar_downloads(f"o servidor recusou o pedido ({erro})", 3)
                except Exception as erro:  # noqa: BLE001 - falha e resultado
                    preparo, usou_rede = None, True
                    texto = f"{type(erro).__name__}: {erro}"
                tipo = lote.classificar_erro(texto) if texto else ""
                if tipo == "bloqueio":
                    return self.parar_downloads(
                        f"o servidor recusou o pedido ({lote.causa(texto)})", 3)  # fmt: skip
                rede = bool(texto) and tipo == "falha" and bool(REDE.search(texto))
                seguidas = seguidas + 1 if texto and tipo != "sem_dado" else 0
                if preparo and preparo.get("sem_ano"):
                    self.registrar(info, self.estado_de_falha(
                        info, "ano do mapa", SEM_ANO, "sem_ano"), time.monotonic() - t0)
                elif rede or preparo is None:
                    etapa = "preparar" if preparo else "ano do mapa"
                    self.registrar(info, self.estado_de_falha(
                        info, etapa, lote.causa(texto), "rede" if rede else "falha"),
                        time.monotonic() - t0)  # fmt: skip
                else:
                    self.fila.put((info, preparo, time.monotonic() - t0))
                if seguidas >= FALHAS_SEGUIDAS:
                    return self.parar_downloads(
                        f"{seguidas} falhas seguidas no preparo; confira a internet e rode de "
                        "novo", 4)  # fmt: skip
                if usou_rede:
                    self.filhos.parar.wait(self.pausa_s)
        except Interrompido:
            pass
        finally:
            self.agora.pop("preparo", None)
            for _ in range(self.processos):
                self.fila.put(None)

    def calculos(self, vaga: int) -> None:
        while not self.filhos.parar.is_set():
            try:
                item = self.fila.get(timeout=0.5)
            except queue.Empty:
                continue
            if item is None:
                return
            info, preparo, preparo_s = item
            codigo = info["codigo"]
            self.agora[f"cálculo {vaga}"] = codigo
            t0 = time.monotonic()
            try:
                estado = self.calcular(info, f"m{codigo}", preparo)
            except Interrompido:
                return
            except lote.Bloqueio as erro:
                self.parar_downloads(f"o servidor recusou o pedido ({erro})", 3)
                continue
            except Exception as erro:  # noqa: BLE001 - falha e resultado, o lote continua
                estado = self.estado_de_falha(info, "script", f"{type(erro).__name__}: {erro}")
            finally:
                self.agora.pop(f"cálculo {vaga}", None)
            if estado["status"] == "ok" and not self.manter_ensaio:
                versoes = SAIDA / f"m{codigo}" / "ensaio_NAO_REVISADO" / "versoes"
                shutil.rmtree(versoes, ignore_errors=True)  # criado por este lote
            self.registrar(info, estado, preparo_s + time.monotonic() - t0)

    def executar(self) -> int:
        threads = [threading.Thread(target=self.baixar, daemon=True)]
        threads += [
            threading.Thread(target=self.calculos, args=(i + 1,), daemon=True)
            for i in range(self.processos)
        ]  # fmt: skip

        def pedir_parada(*_):
            if not self.filhos.parar.is_set():
                print("\nParando... o que estava em andamento será refeito na retomada.",
                      flush=True)  # fmt: skip
                self.filhos.parar.set()

        sinais = [signal.SIGINT]
        if hasattr(signal, "SIGBREAK"):
            sinais.append(signal.SIGBREAK)
        antes = []
        if threading.current_thread() is threading.main_thread():
            antes = [(s, signal.signal(s, pedir_parada)) for s in sinais]
        try:
            for t in threads:
                t.start()
            aviso = time.monotonic()
            while any(t.is_alive() for t in threads) and not self.filhos.parar.is_set():
                time.sleep(0.2)
                if time.monotonic() - aviso > 60:
                    aviso = time.monotonic()
                    andamento = ", ".join(f"{k}: m{v}" for k, v in sorted(dict(self.agora).items()))
                    print(f"  ({self.feitos}/{len(self.lista)}; {self.horas():.2f} h; "
                          f"{andamento})", flush=True)  # fmt: skip
        finally:
            if self.filhos.parar.is_set() or any(t.is_alive() for t in threads):
                self.filhos.interromper()
                self.codigo_saida = 130
            for t in threads:
                t.join(timeout=30)
            for s, anterior in antes:
                signal.signal(s, anterior)
            self.sessoes.append({"quando": f"{datetime.now():%Y-%m-%d %H:%M}",
                                 "horas": round(self.horas(), 4), "feitos": self.feitos,
                                 "processos": self.processos})  # fmt: skip
            lote.gravar_json(SAIDA / "sessoes.json", self.sessoes)
            with self.trinco:
                gravar_resumos(self.estados, self.municipios, self.fora,
                               self.horas_antes + self.horas())  # fmt: skip
        return self.codigo_saida


def universo(uf: str = "MA") -> dict:
    """Municipios do estado (IBGE, FBDS e biomas do INPE), gravados na primeira execucao."""
    caminho = SAIDA / "universo.json"
    pronto = lote.ler_json(caminho)
    # lista gravada quando so o Cerrado e a Amazonia rodavam: quem ficou sem bioma e conferido
    antiga = any(not m.get("bioma") and "fracao_caatinga" not in m for m in (pronto or {}).values())
    if pronto and not antiga:
        return pronto
    print("Montando a lista de municípios (IBGE, FBDS, biomas do INPE)...", flush=True)
    dados = {m["codigo"]: m for m in lote.montar_universo(uf)}
    lote.gravar_json(caminho, dados)
    return dados


def executar(a) -> int:
    """Chamado pelo lote_ponte.py com os argumentos de linha de comando."""
    from inovacar import fontes

    global TRABALHO, SAIDA
    uf = a.uf or "MA"
    TRABALHO, SAIDA = pastas(uf)
    lote.TRABALHO, lote.SAIDA = TRABALHO, SAIDA
    filhos = Filhos()
    lote.rodar = filhos.rodar
    with trava():
        try:
            municipios = universo(uf)
        except fontes.FonteIndisponivel as erro:
            print(f"Não consegui montar a lista de municípios: {erro}", file=sys.stderr)
            return 3 if lote.classificar_erro(str(erro)) == "bloqueio" else 1
        rodam, fora = separar(municipios)
        if a.somente:
            pedidos = [c.strip() for c in a.somente.split(",") if c.strip()]
            estranhos = sorted(set(pedidos) - set(rodam))
            if estranhos:
                print(f"Códigos que não são municípios a rodar: {estranhos}", file=sys.stderr)
                return 2
            rodam = [c for c in rodam if c in pedidos]
        informados = ler_anos(TRABALHO / "anos.csv")
        estados = ler_estados()
        lista = pendentes(rodam, estados, informados, a.refazer_falhas)
        feitos = len(rodam) - len(lista)
        if a.maximo is not None:
            lista = lista[: a.maximo]

        livre_gb, nucleos = memoria_livre_gb(), os.cpu_count()
        processos = a.processos or processos_padrao(livre_gb, nucleos)
        if processos < 1:
            print("--processos precisa ser 1 ou mais.", file=sys.stderr)
            return 2
        e = estimar(len(lista), processos, a.manter_ensaio)
        disco = shutil.disk_usage(SAIDA).free / 1024**3
        memoria = f"{livre_gb:.1f} GB livres" if livre_gb else "livre não medida"
        print(
            f"{lote.UFS[uf][2]}: {len(municipios)} municípios; sem mapa ou bioma: {len(fora)}; "
            f"a rodar agora: {len(lista)} (já feitos: {feitos}).\n"
            f"Processos de cálculo: {processos} (memória {memoria}, {nucleos} núcleos), mais um "
            "de download e preparo.\n"
            f"Estimativa: {e['horas_min']} a {e['horas_max']} h; download de cerca de "
            f"{e['download_gb']} GB (limite {e['limite_download_gb']} GB); disco de cerca de "
            f"{e['disco_gb']} GB (exige {e['disco_exigido_gb']} GB livres; há {disco:.1f} GB).",
            flush=True,
        )
        for codigo, motivo in fora.items():
            print(f"  m{codigo} não roda: {motivo}.")
        if uf not in REGRA_CONFERIDA:
            print(f"Aviso: a regra do ano das imagens não foi conferida em {uf}. Só rodam os "
                  f"municípios com o ano em {ANOS_DA_LEGENDA.name} ou em {TRABALHO / 'anos.csv'};"
                  " os outros ficam como sem_ano.", file=sys.stderr)  # fmt: skip
        if lista and disco < e["disco_exigido_gb"]:
            print("Não cabe no disco: libere espaço ou use outra unidade.", file=sys.stderr)
            return 2
        if livre_gb and livre_gb < 1 + GB_POR_PROCESSO:
            print("Aviso: pouca memória livre; feche outros programas.", file=sys.stderr)
        if a.so_estimar:
            return 0
        if not lista:
            horas = sum(s["horas"] for s in lote.ler_json(SAIDA / "sessoes.json", []) or [])
            gravar_resumos(estados, municipios, fora, horas)
            return 0
        limite = bytes_baixados() + e["limite_download_gb"] * 1024**3
        execucao = Execucao(municipios, fora, lista, processos, informados, a.manter_ensaio,
                            filhos, limite)  # fmt: skip
        codigo = execucao.executar()
        print(f"Resumos em {SAIDA}. O aplicar é ENSAIO: nenhum mapa foi revisado.", flush=True)
        return codigo
