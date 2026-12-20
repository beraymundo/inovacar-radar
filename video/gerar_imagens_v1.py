"""Imagens do vídeo v1: RGB 2024 e 2026 de Lagoa do Mato com as manchas de indício.

Sem contorno de imóvel. Lê atual/rgb_base.tif e rgb_final.tif (20 m) e produto/perda.tif (10 m,
mesma extensão). Grava PNGs reduzidos em video/saida/imgs_v1/.
"""
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

RAIZ = Path(__file__).resolve().parents[1]
S = RAIZ / "saidas" / "lagoa_do_mato"
OUT = RAIZ / "video" / "saida" / "imgs_v1"
H = 1000


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with rasterio.open(S / "produto" / "perda.tif") as r:
        perda = r.read(1)
    for ano, nome in (("2024", "rgb_base"), ("2026", "rgb_final")):
        with rasterio.open(S / "atual" / f"{nome}.tif") as r:
            rgb = np.moveaxis(r.read()[:3], 0, -1)
        im = Image.fromarray(rgb)
        w = round(im.width * H / im.height)
        im = im.resize((w, H), Image.LANCZOS)
        im.save(OUT / f"rgb_{ano}.png")
        m = Image.fromarray((perda > 0).astype("uint8") * 255).resize((w, H), Image.BILINEAR)
        ma = np.asarray(m).astype("float32") / 255
        a = np.asarray(im).astype("float32")
        verm = np.array([235, 30, 30], "float32")
        out = a * (1 - ma[..., None] * 0.9) + verm * ma[..., None] * 0.9
        Image.fromarray(out.astype("uint8")).save(OUT / f"indicio_sobre_{ano}.png")
    print("ok", w, H)


if __name__ == "__main__":
    main()
