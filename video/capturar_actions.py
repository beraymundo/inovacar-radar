"""Captura a página pública de Actions do repositório (só leitura, sem login) para o vídeo."""
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
URL = "https://github.com/beraymundo/inovacar-radar/actions/workflows/ci.yml"


def capturar(destino: Path, url: str = URL) -> Path:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p, tempfile.TemporaryDirectory() as perfil:
        ctx = p.chromium.launch_persistent_context(
            perfil, channel="chrome", headless=True, viewport={"width": 1400, "height": 800},
            device_scale_factor=1.4)
        pg = ctx.new_page()
        pg.goto(url, wait_until="networkidle")
        pg.wait_for_timeout(1500)
        destino.parent.mkdir(parents=True, exist_ok=True)
        # esconde o nome de quem enviou (dado pessoal); o resto da página fica como está
        js = "document.querySelectorAll('a[href=\"/beraymundo\"]')"
        pg.evaluate(js + ".forEach(a=>a.style.visibility='hidden')")
        pg.screenshot(path=str(destino), clip={"x": 340, "y": 200, "width": 1060, "height": 310})
        ctx.close()
    return destino


if __name__ == "__main__":
    padrao = RAIZ / "video" / "saida" / "imgs_v2" / "actions.png"
    d = Path(sys.argv[1]) if len(sys.argv) > 1 else padrao
    print(capturar(d))
