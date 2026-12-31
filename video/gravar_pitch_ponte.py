"""Grava o material do pitch com a ponte, na página do programa v1.2.1.

Uso:  python video/gravar_ponte_v121.py preparar|centro|quadros   (antes, para a saída real)
      python video/gravar_pitch_ponte.py
      python video/gerar_video.py video/roteiros/pitch_ponte.yaml
              -o video/saida/pitch_v121_r6.mp4 --legenda

Copia a proposta com os recortes para saidas\\lagoa_do_mato\\ponte_gravacao_pitch, grava a cena
da página real (um aceite na mancha preliminar e uma recusa na que a vegetação voltou, ambas
escolhidas) e monta o quadro do validador com a saída real do `aplicar`. Os slides s1 e s4 usam
antes.png, depois.png e mapa_fontes.png de quadros_v121 (passo `quadros`).
"""

from __future__ import annotations

import tempfile
from html import escape
from pathlib import Path

import gravar_ponte_v121 as gp

PASTA = gp.SAIDAS / "ponte_gravacao_pitch"
FALAS = [
    "O INPE já mostra onde houve perda, e nós aproveitamos esse trabalho. "
    "Escolhemos dois casos para mostrar.",
    "O que acrescentamos é o passo seguinte: tratar o mapa como um documento com versões.",
    "Cada mudança tem origem, data e decisão, e pode ser desfeita.",
    "Se a perda é antiga, a tela avisa que a vegetação pode ter voltado. "
    "Aqui, a área aberta em 2018 aparece coberta em 2026.",
    "Indício de perda não prova irregularidade. Quem decide é o órgão ambiental.",
]


def _cor(linha: str) -> str:
    return "ok" if linha.startswith(("Versão", "Validador")) else ""


def quadro_validador() -> None:
    """Quadro com as linhas reais do aplicar (comandos.json) e a página de testes do GitHub."""
    dados = gp._ler("comandos.json")
    linhas = [ln for ln in dados["aplicar"] if not ln.startswith(("Aviso:", "Base nova:"))]
    saida = "\n".join(f'<span class="{_cor(ln)}">{escape(ln)}</span>' for ln in linhas)
    (gp.QUADROS / "pitch_validador.html").write_text(
        "<!doctype html><meta charset=utf-8>"
        '<link rel=stylesheet href="../../slides/pitch/pitch.css">'
        "<style>pre{margin:0;background:#0f0f0f;color:#ddd;border-radius:12px;padding:24px 34px;"
        "font:30px/1.45 Consolas,monospace;white-space:pre-wrap}.ok{color:#6fe0d2}</style>"
        "<div class=faixa></div>"
        '<div style="position:absolute;left:120px;right:120px;top:44px">'
        '<h2 style="font-size:52px;margin:0 0 14px">Funciona de ponta a ponta</h2>'
        '<p style="position:absolute;right:0;top:0;margin:0;font-size:30px;color:#5a4300;'
        'font-weight:700">Saída de outra rodada da demonstração,<br>com 2 manchas aceitas</p>'
        f"<pre>$ inovacar ponte aplicar ... --validador validator.py\n{saida}</pre>"
        '<p style="font-size:30px;margin:12px 0 14px;color:#5b4408;font-weight:700">'
        "2 camadas aprovadas; base parcial. Para o conjunto completo, faltam as outras camadas "
        "do estado.</p>"
        '<img src="actions.png" style="display:block;margin:0 auto;height:320px;border-radius:8px;'
        'box-shadow:0 4px 14px rgba(0,0,0,.3)"></div>',
        "utf-8",
    )


def centro() -> None:
    from playwright.sync_api import sync_playwright

    if PASTA.exists():
        raise SystemExit(f"Já existe {PASTA}: mova antes de gravar de novo.")
    gp.gerar_pagina(PASTA, [gp.PRELIMINAR, gp.VOLTOU])
    with (
        tempfile.TemporaryDirectory(dir=gp.QUADROS, ignore_cleanup_errors=True) as tmp,
        sync_playwright() as p,
    ):
        tmp = Path(tmp)
        ctx = p.chromium.launch_persistent_context(
            tmp / "perfil", channel="chrome", headless=True,
            viewport={"width": 1536, "height": 864}, device_scale_factor=1.25,
            accept_downloads=True,
        )  # fmt: skip
        pg = ctx.new_page()
        pg.goto((PASTA / "revisao.html").as_uri())
        pg.evaluate(gp.PREPARO, [gp.ESTILO, gp.FAIXA])
        g = gp.Gravador(pg, tmp)
        cartao = '[data-id="{}"] '.format
        novo, voltou = cartao(gp.PRELIMINAR), cartao(gp.VOLTOU)
        g.sintetizar_antes(FALAS)

        g.ligar()
        g.fala(
            FALAS[0],
            lambda: (g.esperar(0.5), g.rolar(gp.PRELIMINAR), gp.preencher_responsavel(g)),
        )
        g.fala(
            FALAS[1],
            lambda: (
                pg.keyboard.press("c"),  # esconde o contorno
                g.esperar(3.0),
                pg.keyboard.press("c"),
            ),
        )
        g.fala(
            FALAS[2],
            lambda: (g.ir(novo + ".avisos"), g.esperar(1.0), g.clicar(novo + ".aceitar")),
            folga=1.2,
        )
        g.fala(
            FALAS[3],
            lambda: (
                g.rolar(gp.VOLTOU),
                g.ir(voltou + ".avisos"),
                g.esperar(1.6),
                g.clicar(voltou + ".recusar"),
                g.esperar(0.4),
                g.clicar(voltou + '[data-motivo="vegetacao_voltou"]'),
            ),
            folga=0.8,
        )
        g.fala(FALAS[4], folga=0.8)
        g.desligar()
        # fora da gravação: exporta, importa e confere o responsável
        csv = PASTA / "decisoes.csv"
        with pg.expect_download() as baixado:
            pg.click("#exportar")
        baixado.value.save_as(csv)
        gp.rodar(["ponte", "revisar", "--config", gp.CONFIG, "--pasta", gp._rel(PASTA),
                  "--decisoes", gp._rel(csv)])  # fmt: skip
        gp.conferir_responsavel(csv, PASTA)
        g.montar(gp.QUADROS / "pitch_centro.mp4")
        print(f"pitch_centro.mp4: {g.tempo:.1f} s")
        ctx.close()


if __name__ == "__main__":
    gp.exigir_manchas()
    quadro_validador()
    centro()
