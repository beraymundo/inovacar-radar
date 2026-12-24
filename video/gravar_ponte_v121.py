"""Grava o material do vídeo do protótipo com a ponte no programa v1.2.1 (imagens só das manchas).

O gravar_ponte.py segue como o do vídeo anterior (e o pitch depende dele).

Uso:  python video/gravar_ponte_v121.py preparar|centro|quadros
      depois: python video/gerar_video.py video/roteiros/prototipo_v121.yaml
              -o video/saida/prototipo_v121_candidato.mp4 --legenda

preparar: roda `propor` e `scripts/imagens_ponte.py` de verdade (guarda a saída e o tempo),
copia a proposta com os recortes para ponte_gravacao e gera a página com três manchas.
A área não pode ter os mosaicos em saidas\\lagoa_do_mato\\atual: com eles a página ignora os
recortes. Grave de uma cópia do projeto sem essa pasta.
centro: grava a página real no Chrome headless (perfil temporário), exporta o CSV pelo botão,
roda importar, aplicar (com o validador) e desfazer de verdade e grava a saída.
Os identificadores das manchas ficam ocultos na gravação.
"""

from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from html import escape
from pathlib import Path

import numpy as np

VIDEO = Path(__file__).resolve().parent
RAIZ = VIDEO.parent
sys.path[:0] = [str(VIDEO), str(RAIZ / "src")]

import gerar_video as gv  # noqa: E402
from narrar import duracao_wav, sintetizar  # noqa: E402

SAIDAS = RAIZ / "saidas" / "lagoa_do_mato"
ORIGEM = SAIDAS / "ponte"  # proposta e recortes, feitos em `preparar`
PASTA = SAIDAS / "ponte_gravacao"
QUADROS = VIDEO / "saida" / "quadros_v121"
CONFIG = r"config\lagoa_do_mato.yaml"
EXE = Path(sys.executable).with_name("inovacar.exe")
VALIDADOR = os.environ.get("INOVACAR_VALIDADOR", "")
TRAVA = Path(os.environ.get("INOVACAR_TRAVA", RAIZ / "saidas" / ".trava_pesado"))

# manchas do vídeo: a preliminar, uma antiga com o terreno ainda aberto e uma antiga em que a
# vegetação voltou. As três precisam estar entre as 100 maiores, para terem recortes.
# Manchas da gravação: ids só no ambiente, para o repositório não apontar uma área.
PRELIMINAR = os.environ.get("INOVACAR_MANCHA_PRELIMINAR", "")
ANTIGA = os.environ.get("INOVACAR_MANCHA_ANTIGA", "")
VOLTOU = os.environ.get("INOVACAR_MANCHA_VOLTOU", "")
TITULO = "Indícios de perda de vegetação para conferência"
FAIXA = "Demonstração: decisões sem valor de análise"
CSS = "../../slides/prototipo/prototipo.css"
RESPONSAVEL = "setor-demonstração"


def exigir_manchas() -> None:
    """Para com mensagem clara se faltar o id de alguma mancha no ambiente."""
    faltam = [
        f"INOVACAR_MANCHA_{nome}"
        for nome, valor in (("PRELIMINAR", PRELIMINAR), ("ANTIGA", ANTIGA), ("VOLTOU", VOLTOU))
        if not valor
    ]
    if faltam:
        raise SystemExit(
            f"Defina no ambiente: {', '.join(faltam)}. São os ids das manchas mostradas no vídeo "
            "(coluna id_mancha da proposta); não grave esses ids no repositório."
        )


def preencher_responsavel(g) -> None:
    """Digita o responsável na página e tira o foco, para as teclas voltarem a ser atalhos."""
    g.clicar("#responsavel")
    g.pg.keyboard.type(RESPONSAVEL, delay=55)
    g.pg.evaluate("() => document.activeElement.blur()")


def conferir_responsavel(csv: Path, pasta: Path) -> int:
    """Confere o responsável no CSV exportado e na proposta já importada; devolve as linhas."""
    import csv as modulo_csv

    from inovacar import ponte_esquema as pe

    with open(csv, encoding="utf-8-sig", newline="") as f:
        linhas = list(modulo_csv.DictReader(f, delimiter=";"))
    proposta = pe.ler_proposta(pasta).set_index("id_mancha")
    for ln in linhas:
        gravado = proposta.loc[ln["id_mancha"], "responsavel"]
        if ln["responsavel"] != RESPONSAVEL or gravado != RESPONSAVEL:
            raise RuntimeError(f"Responsável não saiu: CSV={ln['responsavel']!r}, {gravado!r}")
    if not linhas:
        raise RuntimeError("CSV sem decisões.")
    print(f"Responsável conferido em {len(linhas)} decisões (CSV e proposta).")
    return len(linhas)


@contextlib.contextmanager
def trava():
    """Uma tarefa pesada por vez (memória curta); remove só a trava que criou."""
    pasta = TRAVA
    while True:
        try:
            pasta.mkdir()
            break
        except FileExistsError:
            time.sleep(10)
    try:
        yield
    finally:
        pasta.rmdir()


def rodar(args: list[str], programa: Path = EXE) -> tuple[list[str], float]:
    """Roda o programa de verdade e devolve (linhas da saída, segundos)."""
    env = dict(os.environ, PYTHONUTF8="1")
    t = time.time()
    r = subprocess.run(
        [str(programa), *args], cwd=RAIZ, env=env, capture_output=True, text=True, encoding="utf-8"
    )
    linhas = (r.stdout + r.stderr).rstrip().splitlines()
    if r.returncode:
        raise RuntimeError("\n".join(linhas[-15:]))
    return linhas, time.time() - t


def _rel(p: Path) -> str:
    return str(p.relative_to(RAIZ))


def _guardar(nome: str, dados) -> None:
    QUADROS.mkdir(parents=True, exist_ok=True)
    (QUADROS / nome).write_text(json.dumps(dados, ensure_ascii=False, indent=1), "utf-8")


def _ler(nome: str):
    return json.loads((QUADROS / nome).read_text("utf-8"))


def _rodar_guardando(nome: str, comando: str, executar) -> None:
    with trava():
        linhas, seg = executar()
    _guardar(nome, {"comando": comando, "linhas": linhas, "s": seg})


def preparar() -> None:
    if PASTA.exists():
        raise SystemExit(f"Já existe {PASTA}: mova antes de gravar de novo.")
    if (SAIDAS / "atual" / "rgb_base.tif").exists():
        raise SystemExit("Há mosaicos em saidas: a página ignoraria os recortes.")
    if (ORIGEM / "recortes").exists():
        raise SystemExit(f"Já há recortes em {ORIGEM}: o tempo medido não valeria.")
    args = ["ponte", "propor", "--config", CONFIG]
    _rodar_guardando("propor.json", "inovacar " + " ".join(args), lambda: rodar(args))
    imagens = ["scripts/imagens_ponte.py", "--config", CONFIG.replace("\\", "/")]
    _rodar_guardando(
        "imagens.json",
        "python " + " ".join(imagens),
        lambda: rodar(imagens, programa=Path(sys.executable)),
    )
    gerar_pagina(PASTA, [PRELIMINAR, ANTIGA, VOLTOU])
    print("pasta de gravação pronta")


def gerar_pagina(pasta: Path, ids: list[str]) -> None:
    """Copia a proposta com os recortes para `pasta` e gera a página só com as manchas `ids`."""
    shutil.copytree(ORIGEM, pasta, ignore=shutil.ignore_patterns("versoes", "*.csv", "*.html"))
    rodar(["ponte", "revisar", "--config", CONFIG, "--pasta", _rel(pasta), "--titulo", TITULO,
           "--ids", *ids])  # fmt: skip


# --- quadros parados ---------------------------------------------------------------------


def _pagina(nome: str, corpo: str, classe: str = "") -> None:
    (QUADROS / nome).write_text(
        f'<!doctype html><meta charset=utf-8><link rel=stylesheet href="{CSS}">'
        f'<body class="{classe}">{corpo}',
        "utf-8",
    )


def _terminal(titulo: str, blocos: list[str], nota: str = "") -> str:
    return (
        f"<div class=terml>{titulo}</div>"
        f'<div class=term style="font-size:28px;top:56px">{"".join(blocos)}</div>'
        f'<div style="position:absolute;left:60px;top:790px;color:#e9d9a8;font-size:28px">'
        f"{nota}</div>"
    )


def _bloco(comando: str, linhas: list[str], destaque: tuple[str, ...] = ()) -> str:
    saida = []
    for ln in linhas:
        classe = "ok" if ln.strip().startswith(destaque) and destaque else ""
        saida.append(f'<span class="{classe}">{escape(ln)}</span>')
    return (
        f"<span class=p>PS&gt;</span> <span class=c>{escape(comando)}</span>\n"
        + "\n".join(saida)
        + "\n\n"
    )


def quadros() -> None:
    import geopandas as gpd
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import rasterio
    from matplotlib.patches import Patch
    from PIL import Image, ImageDraw
    from shapely.geometry import box

    from inovacar import ponte_esquema as pe
    from inovacar import ponte_revisao as pr

    QUADROS.mkdir(parents=True, exist_ok=True)
    proposta = pe.ler_proposta(PASTA)
    metrica = proposta.set_index("id_mancha").to_crs(31983)

    # 1. antes e depois de uma mancha, sem município, id ou coordenada; os mesmos recortes (e a
    # mesma cor) dos cartões da página
    recortes = PASTA / "recortes"
    registro = json.loads((recortes / f"{PRELIMINAR}.json").read_text("utf-8"))
    geom = metrica.geometry[PRELIMINAR]
    esq, topo, lado = pr._janela(geom)
    for nome in ("antes", "depois"):
        with rasterio.open(recortes / registro[nome]["arquivo"]) as src:
            uri = pr._jpeg(src, esq, topo, lado, False)
        img = Image.open(io.BytesIO(base64.b64decode(uri.split(",")[1]))).convert("RGB")
        img = img.resize((720, 720), Image.Resampling.BICUBIC)
        d = ImageDraw.Draw(img)
        for poligono in getattr(geom, "geoms", [geom]):
            pontos = [
                ((x - esq) / lado * 720, (topo - y) / lado * 720)
                for x, y, *_ in poligono.exterior.coords
            ]
            d.line(pontos, fill=(255, 230, 0), width=4)
        img.save(QUADROS / f"{nome}.png")
    etiqueta = '<div class=etq style="left:{x}px;top:56px">{t}</div>'
    _pagina(
        "abertura.html",
        '<img class=img style="left:200px;top:40px;width:720px;height:720px" src="antes.png">'
        '<img class=img style="left:1000px;top:40px;width:720px;height:720px" src="depois.png">'
        + etiqueta.format(x=220, t="Junho a agosto de 2024")
        + etiqueta.format(x=1020, t="Junho a agosto de 2026")
        + '<div style="position:absolute;left:0;right:0;top:775px;text-align:center;color:#ccc;'
        'font-size:28px">Contorno amarelo: polígono do PRODES/INPE (2026, preliminar). '
        "Imagens Copernicus Sentinel-2.</div>",
        "escuro",
    )

    # 2. saída real do propor
    p = _ler("propor.json")
    linhas = [ln for ln in p["linhas"] if not ln.startswith("Arquivos em")]
    _pagina(
        "propor.html",
        _terminal(
            "Terminal: saída real do programa",
            [_bloco(p["comando"], linhas, ("Proposta:",))],
            f"Levou {p['s']:.0f} s nesta máquina. Radar: indício a conferir, sem precisão medida "
            "para esta sobra.",
        ),
        "escuro",
    )

    # 2b. saída real do comando das imagens, com as linhas repetidas cortadas
    im = _ler("imagens.json")
    ls = im["linhas"]
    if any("falharam" in ln for ln in ls):
        raise RuntimeError("Houve recortes com falha: confira antes de gravar.")
    cenas = [ln for ln in ls if ln.startswith("Cenas de")]
    andamento = [ln for ln in ls if " recortes (" in ln]
    fim = next(ln for ln in ls if " recortes prontos em " in ln)
    curtas = [ls[0], cenas[0], "[...]", cenas[-1], andamento[0], "[...]", andamento[-1], fim]
    _pagina(
        "imagens.html",
        _terminal(
            "Terminal: saída real do programa (linhas repetidas cortadas)",
            [_bloco(im["comando"], curtas, (fim,))],
            f"Levou {im['s']:.0f} s nesta máquina, com a internet daqui; a espera foi cortada. "
            "Sentinel-2 público, sem conta e sem API paga.",
        ),
        "escuro",
    )

    # 3. mapa de referência e propostas por fonte
    base = gpd.read_file(
        RAIZ / "dados" / "base_referencia" / "lagoa_do_mato.gpkg", layer=pe.CAMADA_VEGETACAO
    ).to_crs(31983)
    cores = {"PRODES": "#d7301f", "DETER": "#7b3294", "RADAR": "#f2a900"}
    fig, ax = plt.subplots(figsize=(7.6, 8.0), dpi=100)
    base.plot(ax=ax, color="#5b8f5e", linewidth=0)
    for fonte, cor in cores.items():
        metrica[metrica.fonte_principal == fonte].plot(
            ax=ax, color=cor, edgecolor=cor, linewidth=0.6
        )
    ax.set_axis_off()
    ax.legend(
        handles=[Patch(color="#5b8f5e", label="vegetação no mapa da FBDS (2013)")]
        + [Patch(color=c, label=f"proposta: {n.title() if n == 'RADAR' else n}")
           for n, c in cores.items()],
        loc="lower left", fontsize=14, framealpha=0.95,
    )  # fmt: skip
    fig.tight_layout(pad=0)
    fig.savefig(QUADROS / "mapa_fontes.png")
    plt.close(fig)
    _pagina(
        "mapa.html",
        "<div class=faixa></div>"
        '<img src="mapa_fontes.png" style="position:absolute;left:60px;top:30px;height:800px">'
        '<div style="position:absolute;left:880px;right:80px;top:50px">'
        '<h2 style="font-size:46px;margin:0 0 10px">Lagoa do Mato (MA), escolhido por '
        "ter muita mudança</h2>"
        '<div class=num style="font-size:130px">17,4 mil ha</div>'
        '<p style="font-size:34px">16,6% da vegetação do mapa da FBDS de 2013 têm perda '
        "registrada no PRODES/INPE de 2014 a 2025, em manchas de 1 ha ou mais.</p>"
        '<p style="font-size:27px;color:#6b5a43">Não sabemos se o Sicar usa este mapa. O PRODES '
        "não retira polígono onde a vegetação voltou. Consulta de 23/12/2026.</p>"
        '<p style="font-size:27px;color:#6b5a43">Só como indícios a conferir: o radar acrescenta '
        "187 manchas, 672 ha, fora do PRODES e do DETER consultados. Sem precisão medida; rodado "
        "sobre a máscara do MapBiomas 2024.</p>"
        '<p style="font-size:27px;color:#6b5a43">O mapa também mostra PRODES 2026 (preliminar'
        "), DETER e radar, fora dos 17,4 mil ha.</p></div>",
    )

    # 7. medida do radar
    _pagina(
        "radar.html",
        '<div class=faixa></div><div style="position:absolute;left:120px;right:120px;top:70px">'
        '<h2 style="font-size:52px">Medida do radar (não é medida da ponte)</h2>'
        '<div style="display:flex;gap:60px;margin:30px 0">'
        "<div class=col><div class=kpil>Precisão</div><div class=num>0,75</div></div>"
        "<div class=col><div class=kpil>Revocação</div><div class=num>0,74</div></div></div>"
        '<p style="font-size:36px">Teste 2024 x 2025 contra o PRODES 2025, do INPE, numa metade '
        "do município não usada no ajuste.</p>"
        '<p style="font-size:36px">Manchas menores que 5 ha: revocação 0,35.</p></div>',
    )

    # 8. testes: página pública do GitHub, capturada agora
    if not (QUADROS / "actions.png").exists():
        from capturar_actions import capturar

        capturar(QUADROS / "actions.png")
    _pagina(
        "testes.html",
        '<div class=faixa></div><h2 style="position:absolute;left:100px;top:30px;font-size:46px;'
        'margin:0">Código público, testes automáticos</h2>'
        '<img src="actions.png" style="position:absolute;left:230px;top:120px;width:1460px;'
        'border-radius:8px;box-shadow:0 4px 14px rgba(0,0,0,.3)">'
        '<div style="position:absolute;left:230px;top:790px;font-size:28px;color:#6b5a43">Página '
        "real do repositório no GitHub (Actions).</div>",
    )

    # 9. fecho
    _pagina(
        "fecho.html",
        '<div class=faixa></div><div class=area style="top:60px;bottom:auto;height:600px">'
        "<h1>Radar de Mapa Desatualizado</h1><p class=sub>Desafio 2, InovaCAR</p>"
        "<p>Código aberto, licença Apache 2.0</p><p>github.com/beraymundo/inovacar-radar</p></div>"
        '<div style="position:absolute;left:120px;right:120px;top:680px;font-size:28px;'
        'line-height:1.4;color:#6b5a43;border-top:2px solid #cdbf9f;padding-top:14px">Contém '
        "dados modificados do Copernicus Sentinel-2 (2018-2026) | PRODES e DETER/INPE (CC BY-SA "
        "4.0) | Mapa de referência: FBDS; no ES, IJSN | MapBiomas Coleção 10 (CC BY-SA 4.0) | "
        "Limites: IBGE | Validador: Dataprev (GPL-3.0, programa à parte) | Voz sintética: Piper "
        "(pt_BR-faber-medium)</div>",
    )

    # 6. vetor antes e depois (usa as versões criadas em `centro`)
    v0, v1 = (PASTA / "versoes" / v / "base.gpkg" for v in ("v0000", "v0001"))
    if not v1.exists():
        print("sem v0001 ainda: rode `centro` e depois `quadros` de novo")
        return
    janela = box(esq, topo - lado, esq + lado, topo)
    fig, eixos = plt.subplots(1, 2, figsize=(18, 8.7), dpi=100)
    for ax, caminho, titulo in zip(eixos, (v0, v1), ("Antes (v0000)", "Depois (v0001)"),
                                   strict=True):  # fmt: skip
        for camada, cor in ((pe.CAMADA_VEGETACAO, "#2e7d46"), (pe.CAMADA_ANTROPIZADA, "#d9b36c")):
            g = gpd.read_file(caminho, layer=camada).to_crs(31983)
            g = g[g.intersects(janela)]
            gpd.GeoSeries(g.geometry.clip_by_rect(*janela.bounds)).plot(
                ax=ax, color=cor, edgecolor="#333", linewidth=0.15
            )
        ax.set_xlim(esq, esq + lado)
        ax.set_ylim(topo - lado, topo)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_xlabel("")
        ax.set_ylabel("")
        ax.set_title(titulo, fontsize=30)
    fig.legend(
        handles=[
            Patch(color="#2e7d46", label="vegetação (VEGETACAO_ATUAL)"),
            Patch(color="#d9b36c", label="área antropizada (AREA_ANTROPIZADA)"),
        ],
        loc="lower center",
        ncol=2,
        fontsize=26,
        frameon=False,
    )
    fig.subplots_adjust(left=0.01, right=0.99, top=0.93, bottom=0.1, wspace=0.03)
    fig.savefig(QUADROS / "vetor.png")
    plt.close(fig)
    _pagina(
        "vetor.html",
        "<div class=faixa></div>"
        '<img src="vetor.png" style="position:absolute;left:60px;top:40px;width:1800px">',
    )


# --- trecho contínuo ---------------------------------------------------------------------

ESTILO = """
code{visibility:hidden}
figure{max-width:436px!important}
.topo{padding-top:44px!important}
#faixa-demo{position:fixed;top:7px;left:50%;transform:translateX(-50%);background:#a8412b;
 color:#fff;font:700 18px "Segoe UI",sans-serif;padding:5px 18px;border-radius:6px;z-index:9999;
 white-space:nowrap}
#legenda{position:fixed;left:0;right:0;bottom:0;height:112px;display:flex;align-items:center;
 justify-content:center;padding:0 90px;background:#14201a;color:#fff;
 font:25px/1.3 "Segoe UI",sans-serif;text-align:center;z-index:9999}
#ponteiro{position:fixed;width:22px;height:22px;margin:-11px;border-radius:50%;z-index:10000;
 background:rgba(11,98,214,.55);border:2px solid #fff;pointer-events:none;left:-50px;top:-50px}
#ponteiro.clique{background:rgba(255,190,0,.9);transform:scale(1.7)}
"""
PREPARO = """([css, faixa]) => {
  const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s);
  for (const [id, t] of [['faixa-demo', faixa], ['legenda', ''], ['ponteiro', '']]) {
    const d = document.createElement('div'); d.id = id; d.textContent = t;
    document.body.appendChild(d);
  }
  const p = document.getElementById('ponteiro');
  addEventListener('mousemove', e => { p.style.left = e.clientX + 'px';
                                       p.style.top = e.clientY + 'px'; });
  addEventListener('mousedown', () => p.classList.add('clique'), true);
  addEventListener('mouseup', () => setTimeout(() => p.classList.remove('clique'), 250), true);
  dispatchEvent(new Event('resize'));
}"""


class Gravador:
    """Quadros do Chrome (screencast) com o instante de cada um, e as falas na linha do tempo."""

    def __init__(self, pagina, pasta: Path):
        self.pg, self.pasta = pagina, pasta
        self.quadros: list[tuple[float, Path]] = []
        self.trechos: list[tuple[float, float, Path]] = []  # (inicio, fim, quadro) por duração
        self.falas: list[tuple[float, Path]] = []
        self.vozes: dict[str, Path] = {}
        self.tempo = 0.0  # duração já fechada
        self.cdp = pagina.context.new_cdp_session(pagina)
        self.cdp.on("Page.screencastFrame", self._quadro)
        self.inicio = None
        self.mouse = (760.0, 500.0)

    def _quadro(self, ev):
        f = self.pasta / f"q{len(self.quadros):05d}.jpg"
        f.write_bytes(base64.b64decode(ev["data"]))
        self.quadros.append((time.time(), f))
        with contextlib.suppress(Exception):
            self.cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})

    def ligar(self):
        self.primeiro = len(self.quadros)
        self.inicio = time.time()
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92,
                                               "maxWidth": 1920, "maxHeight": 1080})  # fmt: skip

    def desligar(self):
        fim = time.time()
        self.cdp.send("Page.stopScreencast")
        meus = self.quadros[self.primeiro :]
        marcas = [self.inicio] + [t for t, _ in meus[1:]] + [fim]
        for (_, f), a, b in zip(meus, marcas, marcas[1:], strict=False):
            self.trechos.append((a, max(b - a, 0.001), f))
        self.tempo += fim - self.inicio
        self.inicio = None

    def agora(self) -> float:
        return self.tempo + (time.time() - self.inicio)

    def esperar(self, s: float):
        self.pg.wait_for_timeout(max(1, int(s * 1000)))

    def sintetizar_antes(self, textos: list[str]):
        """Gera as vozes antes de gravar, para não deixar tempo morto na tela."""
        for i, texto in enumerate(textos):
            self.vozes[texto] = sintetizar(texto, self.pasta / f"voz{i}.wav")

    def fala(self, texto: str, acoes=None, folga: float = 0.35):
        wav = self.vozes[texto]
        dur = duracao_wav(wav)
        t0 = self.agora()
        self.falas.append((t0, wav))
        self.pg.evaluate("t => document.getElementById('legenda').textContent = t", texto)
        if acoes:
            acoes()
        self.esperar(max(dur + folga - (self.agora() - t0), 0.05))

    def ir(self, seletor: str, passos: int = 22):
        caixa = self.pg.locator(seletor).bounding_box()
        x, y = caixa["x"] + caixa["width"] / 2, caixa["y"] + caixa["height"] / 2
        x0, y0 = self.mouse
        for i in range(1, passos + 1):
            k = i / passos
            k = k * k * (3 - 2 * k)
            self.pg.mouse.move(x0 + (x - x0) * k, y0 + (y - y0) * k)
            self.pg.wait_for_timeout(16)
        self.mouse = (x, y)

    def clicar(self, seletor: str):
        self.ir(seletor)
        self.pg.wait_for_timeout(200)
        self.pg.mouse.down()
        self.pg.wait_for_timeout(90)
        self.pg.mouse.up()

    def rolar(self, ident: str):
        self.pg.evaluate(
            """i => { const c = document.querySelector(`[data-id="${i}"]`);
              const t = document.querySelector('.topo').offsetHeight;
              scrollTo({top: c.getBoundingClientRect().top + scrollY - t - 8,
                        behavior: 'smooth'}); }""",
            ident,
        )
        self.pg.wait_for_timeout(800)

    def montar(self, saida: Path):
        import imageio_ffmpeg

        lista = self.pasta / "lista.txt"
        linhas = []
        for _, dur, f in self.trechos:
            linhas += [f"file '{f.as_posix()}'", f"duration {dur:.4f}"]
        linhas.append(f"file '{self.trechos[-1][2].as_posix()}'")
        lista.write_text("\n".join(linhas), "utf-8")
        with wave.open(str(self.falas[0][1])) as w:
            taxa = w.getframerate()
        audio = np.zeros(int(self.tempo * taxa) + 1, np.int16)
        for t, wav in self.falas:
            with wave.open(str(wav)) as w:
                pcm = np.frombuffer(w.readframes(w.getnframes()), np.int16)
            i = int(t * taxa)
            audio[i : i + len(pcm)] = pcm[: len(audio) - i]
        trilha = self.pasta / "trilha.wav"
        with wave.open(str(trilha), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(taxa)
            w.writeframes(audio.tobytes())
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
               "-f", "concat", "-safe", "0", "-i", lista, "-i", trilha,
               "-af", "aresample=44100,apad", "-t", f"{self.tempo:.3f}",
               "-vf", f"scale={gv.L}:{gv.A}:flags=lanczos,format=yuv420p,fps=25",
               "-c:v", "libx264", "-preset", "medium", "-crf", "20",
               "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", saida]  # fmt: skip
        subprocess.run([str(c) for c in cmd], check=True)


def centro() -> None:
    from playwright.sync_api import sync_playwright

    if not Path(VALIDADOR).is_file():
        raise SystemExit("Defina INOVACAR_VALIDADOR com o caminho do validator.py oficial.")
    if (PASTA / "versoes").exists():
        raise SystemExit("A pasta de gravação já tem versões: comece de uma cópia nova.")
    QUADROS.mkdir(parents=True, exist_ok=True)
    base_args = ["--config", CONFIG, "--pasta", _rel(PASTA)]
    with (
        tempfile.TemporaryDirectory(dir=QUADROS, ignore_cleanup_errors=True) as tmp,
        sync_playwright() as p,
    ):
        tmp = Path(tmp)
        ctx = p.chromium.launch_persistent_context(
            tmp / "perfil", channel="chrome", headless=True, accept_downloads=True,
            viewport={"width": 1536, "height": 864}, device_scale_factor=1.25,
        )  # fmt: skip
        pg = ctx.new_page()
        pg.goto((PASTA / "revisao.html").as_uri())
        pg.evaluate(PREPARO, [ESTILO, FAIXA])
        g = Gravador(pg, tmp)
        cartao = '[data-id="{}"] '.format

        falas = [
            "Esta é a página de revisão, sem servidor. Cada proposta traz fonte e data. "
            "As maiores têm imagens. Escolhemos três casos.",
            "Aqui há um aviso: o PRODES de 2026 é preliminar. Sem o contorno, a imagem fica "
            "limpa: havia vegetação; agora, a vegetação densa já não aparece. A analista aceita.",
            "Esta perda é de 2020, por isso o antes é de 2019: a vegetação estava de pé. Em "
            "2026, o terreno está aberto. A analista aceita.",
            "Nesta, também antiga, a área aparece coberta de vegetação.",
            "A analista recusa e registra o motivo.",
            "As decisões saem em uma planilha.",
            "No terminal, a planilha é importada.",
            "Aplicar gera uma nova versão: a área aceita sai da vegetação e passa a "
            "antropizada. O validador da Dataprev aprova as duas camadas. Para o conjunto "
            "completo, faltam as outras camadas do estado.",
            "E desfazer volta à versão anterior, sem apagar as decisões.",
        ]
        g.sintetizar_antes(falas)

        g.ligar()
        g.fala(
            falas[0],
            lambda: (g.esperar(1.5), g.rolar(PRELIMINAR), preencher_responsavel(g)),
            folga=1.0,
        )
        g.fala(
            falas[1],
            lambda: (
                g.ir(cartao(PRELIMINAR) + ".avisos"),
                g.esperar(1.6),
                pg.keyboard.press("c"),  # esconde o contorno
                g.esperar(2.8),
                pg.keyboard.press("c"),
                g.esperar(0.8),
                g.clicar(cartao(PRELIMINAR) + ".aceitar"),
            ),  # fmt: skip
            folga=1.2,
        )
        g.fala(
            falas[2],
            lambda: (
                g.rolar(ANTIGA),
                g.ir(cartao(ANTIGA) + ".avisos"),
                g.esperar(1.6),
                pg.keyboard.press("c"),
                g.esperar(2.6),
                pg.keyboard.press("c"),
                g.esperar(0.8),
                g.clicar(cartao(ANTIGA) + ".aceitar"),
            ),  # fmt: skip
            folga=1.0,
        )
        g.fala(
            falas[3],
            lambda: (g.rolar(VOLTOU), g.ir(cartao(VOLTOU) + ".avisos")),
            folga=1.2,
        )
        g.fala(
            falas[4],
            lambda: (
                g.clicar(cartao(VOLTOU) + ".recusar"),
                g.esperar(0.6),
                g.clicar(cartao(VOLTOU) + '[data-motivo="vegetacao_voltou"]'),
            ),  # fmt: skip
            folga=1.0,
        )
        csv = PASTA / "decisoes.csv"

        def exportar():
            with pg.expect_download() as baixado:
                g.clicar("#exportar")
            baixado.value.save_as(csv)

        g.fala(falas[5], exportar, folga=1.2)
        g.desligar()

        # comandos reais, fora da gravação (a espera é cortada e avisada na tela)
        a_imp = ["ponte", "revisar", *base_args, "--decisoes", _rel(csv)]
        imp, _ = rodar(a_imp)
        conferir_responsavel(csv, PASTA)
        with trava():
            a_apl = ["ponte", "aplicar", *base_args, "--validador", VALIDADOR]
            apl, seg = rodar(a_apl)
        a_des = ["ponte", "desfazer", *base_args]
        des, _ = rodar(a_des)
        manifesto = json.loads((PASTA / "versoes" / "v0001" / "manifesto.json").read_text("utf-8"))
        _guardar("comandos.json", {"importar": imp, "aplicar": apl, "aplicar_s": seg,
                                   "desfazer": des, "validador": manifesto.get("validador"),
                                   "conjunto": manifesto.get("conjunto")})  # fmt: skip

        curto = f"inovacar ponte {{}} {' '.join(base_args)}"
        blocos = [
            _bloco(curto.format("revisar") + " --decisoes ...\\decisoes.csv", imp, ("Aceitas:",)),
            _bloco(
                curto.format("aplicar") + " --validador validator.py",
                [ln for ln in apl if not ln.startswith(("Aviso:", "Base nova:"))],
                ("Versão", "Validador"),
            ),
            _bloco(
                curto.format("desfazer"),
                [ln for ln in des if not ln.startswith("Base:")],
                ("Versão atual:",),
            ),  # fmt: skip
        ]
        aviso_base = (
            '<span style="display:inline-block;background:#e9d9a8;color:#2b2a26;font-weight:700;'
            'padding:4px 16px;border-radius:6px">Base parcial (só 2 camadas): as duas passam no '
            "validador; como conjunto completo, reprova.</span>"
        )
        for n in (1, 2, 3):
            nota = aviso_base if n > 1 else ""
            corte = f" Espera de {seg:.0f} s do aplicar cortada." if n > 1 else ""
            _pagina(
                f"term{n}.html",
                _terminal("Terminal: saída real dos comandos." + corte, blocos[:n], nota),
                "escuro",
            )
        pg.set_viewport_size({"width": 1920, "height": 1080})  # os quadros são 1920x1080
        for n, texto in enumerate(falas[6:], start=1):
            pg.goto((QUADROS / f"term{n}.html").as_uri())
            pg.evaluate(PREPARO, [ESTILO + "#legenda{height:170px;font-size:32px}", FAIXA])
            # o terminal já traz o título no alto: a faixa vai para o canto direito
            pg.evaluate(
                "() => { const f = document.getElementById('faixa-demo'); f.style.left='auto';"
                "f.style.right='60px'; f.style.transform='none'; f.style.top='10px'; }"
            )
            pg.evaluate("t => document.getElementById('legenda').textContent = t", texto)
            g.ligar()
            pg.evaluate("() => { document.body.style.opacity = 0.99; }")  # força um quadro
            g.fala(texto, folga=1.0 if n < 3 else 1.6)
            g.desligar()
        g.montar(QUADROS / "centro.mp4")
        print(f"centro.mp4: {g.tempo:.1f} s, {len(g.quadros)} quadros")
        print("\n".join(imp + apl + des))
        ctx.close()


if __name__ == "__main__":
    exigir_manchas()
    {"preparar": preparar, "quadros": quadros, "centro": centro}[sys.argv[1]]()
