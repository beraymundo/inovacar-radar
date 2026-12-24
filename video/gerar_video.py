"""Gera mp4 narrado (1080p, H.264 + AAC) a partir de um roteiro YAML.

Uso:  python video/gerar_video.py video/roteiro_demo.yaml [-o saida.mp4] [--legenda]
      [--motor piper|sapi]

Roteiro:
  titulo: Demo
  cenas:
    - html: slides/s1.html      # arquivo (relativo ao roteiro) ou URL http(s)
      texto: "Texto narrado."
      js_passos: ["map.setZoom(10)"]   # opcional: JS entre capturas (ex.: navegar no mapa)
      pausa: 0.6                       # opcional: silêncio ao fim da cena (s)
    - clipe: ../saida/centro.mp4       # ou um trecho já pronto (1080p, com o próprio áudio)
"""
import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import imageio_ffmpeg
import yaml

sys.path.insert(0, str(Path(__file__).parent))
from narrar import duracao_wav, sintetizar

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
L, A = 1920, 1080
CSS_LEGENDA = (
    "position:fixed;left:6%;right:6%;bottom:4%;padding:14px 24px;background:rgba(0,0,0,.72);"
    "color:#fff;font:34px/1.3 Segoe UI,Arial,sans-serif;text-align:center;"
    "border-radius:10px;z-index:99999"
)


def url_da_cena(html: str, base: Path) -> str:
    if re.match(r"^https?://", html):
        return html
    return (base / html).resolve().as_uri()


def capturar(cena: dict, base: Path, destino: Path, legenda: bool) -> list[Path]:
    """Captura 1 imagem (ou 1 por passo de js_passos) da cena com o Chrome instalado."""
    from playwright.sync_api import sync_playwright
    imgs = []
    with sync_playwright() as p, tempfile.TemporaryDirectory(dir=destino) as perfil:
        ctx = p.chromium.launch_persistent_context(perfil, channel="chrome", headless=True,
                                                   viewport={"width": L, "height": A})
        pg = ctx.new_page()
        espera = "networkidle" if cena["html"].startswith("http") else "load"
        pg.goto(url_da_cena(cena["html"], base), wait_until=espera)
        pg.wait_for_timeout(int(cena.get("espera_ms", 800)))
        if legenda:
            js_legenda = ("([t,c])=>{const d=document.createElement('div');"
                          "d.style.cssText=c;d.textContent=t;document.body.appendChild(d)}")
            pg.evaluate(js_legenda, [cena["texto"], CSS_LEGENDA])
        passos = [None] + list(cena.get("js_passos", []))
        for i, js in enumerate(passos):
            if js:
                pg.evaluate(js)
                pg.wait_for_timeout(int(cena.get("espera_ms", 800)))
            f = destino / f"quadro_{i}.png"
            pg.screenshot(path=str(f))
            imgs.append(f)
        ctx.close()
    return imgs


def duracao_cena(dur_voz: float, cena: dict) -> float:
    """Duração da cena: narração mais pausa final (padrão 0,6 s)."""
    return dur_voz + float(cena.get("pausa", 0.6))


def ler_roteiro(roteiro: Path) -> dict:
    """Lê o roteiro YAML e confere que cada cena tem html e texto."""
    cfg = yaml.safe_load(roteiro.read_text(encoding="utf-8"))
    if not cfg or not cfg.get("cenas"):
        raise ValueError("roteiro sem cenas")
    for n, cena in enumerate(cfg["cenas"], 1):
        for campo in () if cena.get("clipe") else ("html", "texto"):
            if not cena.get(campo):
                raise ValueError(f"cena {n} sem o campo '{campo}'")
    return cfg


# Toda cena sai com a mesma faixa de cor, matriz e proporção: a junção copia os trechos, e uma
# troca no meio do arquivo pode mudar as cores ou travar a imagem em alguns aparelhos.
FILTRO_VIDEO = (
    f"scale={L}:{A}:out_range=tv:out_color_matrix=bt709,setsar=1,format=yuv420p,fps=25,"
    "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709"
)


def ffmpeg(*args):
    r = subprocess.run([FFMPEG, "-y", "-loglevel", "error", *map(str, args)])
    if r.returncode:
        raise RuntimeError("ffmpeg falhou")


def montar_cena(imgs, wav, dur, saida: Path):
    """Imagens divididas igualmente na duração; áudio AAC com silêncio até completar."""
    lista = saida.with_suffix(".txt")
    por = dur / len(imgs)
    linhas = []
    for im in imgs:
        linhas += [f"file '{im.as_posix()}'", f"duration {por:.3f}"]
    linhas.append(f"file '{imgs[-1].as_posix()}'")
    lista.write_text("\n".join(linhas), encoding="utf-8")
    ffmpeg("-f", "concat", "-safe", "0", "-i", lista, "-i", wav,
           "-af", "aresample=44100,apad", "-t", f"{dur:.3f}",
           "-vf", FILTRO_VIDEO,
           "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", saida)


def gerar(roteiro: Path, saida: Path, legenda=False, motor="piper"):
    cfg = ler_roteiro(roteiro)
    base = roteiro.parent
    saida.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=saida.parent) as tmp:
        tmp = Path(tmp)
        clipes = []
        for n, cena in enumerate(cfg["cenas"], 1):
            d = tmp / f"c{n}"
            d.mkdir()
            clipe = tmp / f"cena{n}.mp4"
            if cena.get("clipe"):
                # mesmos parâmetros das outras cenas, para juntar sem recodificar
                ffmpeg("-i", base / cena["clipe"], "-af", "aresample=44100",
                       "-vf", FILTRO_VIDEO, "-c:v", "libx264",
                       "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
                       "-ar", "44100", "-ac", "2", clipe)
                clipes.append(clipe)
                print(f"cena {n}: {cena['clipe']}")
                continue
            wav = sintetizar(cena["texto"], d / "voz.wav", motor)
            dur = duracao_cena(duracao_wav(wav), cena)
            imgs = capturar(cena, base, d, legenda)
            montar_cena(imgs, wav, dur, clipe)
            clipes.append(clipe)
            print(f"cena {n}: {dur:.1f}s")
        lista = tmp / "todas.txt"
        lista.write_text("\n".join(f"file '{c.as_posix()}'" for c in clipes), encoding="utf-8")
        ffmpeg("-f", "concat", "-safe", "0", "-i", lista, "-c", "copy",
               "-movflags", "+faststart", saida)
    print("gerado:", saida)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("roteiro", type=Path)
    ap.add_argument("-o", "--saida", type=Path, default=Path("video/saida/demo.mp4"))
    ap.add_argument("--legenda", action="store_true", help="queima legenda na imagem")
    ap.add_argument("--motor", default="piper", choices=["piper", "sapi"])
    a = ap.parse_args()
    gerar(a.roteiro.resolve(), a.saida.resolve(), a.legenda, a.motor)
