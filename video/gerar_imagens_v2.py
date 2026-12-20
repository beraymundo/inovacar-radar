"""Imagens do vídeo v2 (Lagoa do Mato): base de referência, base atualizada e mapa do município.

Só leitura de saidas/lagoa_do_mato (atual, validacao, produto) e dados/lagoa_do_mato/limite.gpkg.
Sem contorno de imóvel. Grava PNGs em video/saida/imgs_v2/.
"""
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
S = RAIZ / "saidas" / "lagoa_do_mato"
OUT = RAIZ / "video" / "saida" / "imgs_v2"
H = 1000
VERDE, VERM, CINZA = (46, 139, 60), (230, 30, 30), (200, 196, 186)


def classes_indicio(p2025: np.ndarray, p2026: np.ndarray) -> np.ndarray:
    """1 = indício só em 2025, 2 = em 2025 e 2026, 3 = só em 2026 (0 = nada)."""
    a, b = p2025 > 0, p2026 > 0
    c = np.zeros(a.shape, "uint8")
    c[a & ~b] = 1
    c[a & b] = 2
    c[~a & b] = 3
    return c


def pintar(rgb: np.ndarray, mascara: np.ndarray, cor, alfa: float) -> np.ndarray:
    """Mistura a cor sobre o RGB onde a máscara (float 0..1) vale."""
    m = (mascara * alfa)[..., None]
    return (rgb.astype("float32") * (1 - m) + np.array(cor, "float32") * m).astype("uint8")


def redimensionar(arr: np.ndarray, resample, h: int = H) -> "np.ndarray":
    from PIL import Image

    w = round(arr.shape[1] * h / arr.shape[0])
    return np.asarray(Image.fromarray(arr).resize((w, h), resample))


def imagens_base():
    import rasterio
    from PIL import Image

    with rasterio.open(S / "produto" / "base_atualizada.tif") as r:
        base = r.read(1)
    with rasterio.open(S / "atual" / "rgb_base.tif") as r:
        rgb = np.moveaxis(r.read()[:3], 0, -1)
    rgb = redimensionar(rgb, Image.LANCZOS)
    veg = redimensionar(((base > 0) * 255).astype("uint8"), Image.BILINEAR) / 255.0
    rem = redimensionar(((base == 2) * 255).astype("uint8"), Image.BILINEAR) / 255.0
    # base 2024 sobre o RGB de 2024: verde = vegetação nativa no mapa de referência
    Image.fromarray(pintar(rgb, veg, VERDE, 0.45)).save(OUT / "base_sobre_rgb_2024.png")
    # base de referência (antes) e base atualizada (depois), só as classes
    def classes(rem_vermelho: bool):
        img = np.zeros(veg.shape + (3,), "uint8")
        img[:] = CINZA
        img[veg > 0.5] = VERDE
        if rem_vermelho:
            img[rem > 0.5] = VERM
        return img

    Image.fromarray(classes(False)).save(OUT / "base_2024.png")
    Image.fromarray(classes(True)).save(OUT / "base_atualizada.png")


def mapa_municipio():
    import geopandas as gpd
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import rasterio
    from matplotlib.patches import Patch

    with rasterio.open(S / "validacao" / "perda.tif") as r:
        p25, tr, crs = r.read(1), r.transform, r.crs
    with rasterio.open(S / "atual" / "perda.tif") as r:
        p26 = r.read(1)
    c = classes_indicio(p25, p26)
    lim = gpd.read_file(RAIZ / "dados" / "lagoa_do_mato" / "limite.gpkg").to_crs(crs)
    cores = {1: "#d7191c", 2: "#7b2d9b", 3: "#2c7bb6"}
    img = np.ones(c.shape + (4,), "float32")
    img[...] = 0
    for k, hexa in cores.items():
        rgb = matplotlib.colors.to_rgba(hexa)
        img[c == k] = rgb
    esq, t = tr.c, tr.f
    ext = (esq, esq + c.shape[1] * tr.a, t + c.shape[0] * tr.e, t)
    fig, ax = plt.subplots(figsize=(9.6, 12.4), dpi=100)
    lim.plot(ax=ax, facecolor="#f4f4f0", edgecolor="#333", linewidth=1.5)
    ax.imshow(img, extent=ext, interpolation="nearest", zorder=3)
    ax.set_axis_off()
    ax.set_title("Indício de perda de vegetação nativa", fontsize=26, pad=14)
    leg = [Patch(color=cores[1], label="Indício em 2025"),
           Patch(color=cores[2], label="Indício em 2025 e 2026"),
           Patch(color=cores[3], label="Indício em 2026")]
    ax.legend(handles=leg, loc="upper right", fontsize=22, frameon=True, borderpad=0.8)
    fig.tight_layout()
    fig.savefig(OUT / "mapa_municipio.png", facecolor="white")
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    imagens_base()
    mapa_municipio()
    print("ok", OUT)


if __name__ == "__main__":
    main()
