"""Gera os quadros do vídeo do protótipo a partir dos mosaicos reais da janela de 10 km.

Lê (só leitura) saidas/lagoa_do_mato/validacao_janela10km/*.tif e grava PNGs em
video/saida/quadros_prototipo/. Os mosaicos têm 3 bandas (vermelho, infravermelho próximo e
SWIR); não há azul nem verde, então a "cor" é falsa-cor (SWIR, infravermelho, vermelho) e o NDVI.
Uma cena isolada com nuvem (cena 3) é lida do catálogo público Earth Search (sem chave); se não
houver internet, o quadro é pulado.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

RAIZ = Path(__file__).resolve().parents[1]
JANELA = RAIZ / "saidas" / "lagoa_do_mato" / "validacao_janela10km"
SAIDA = RAIZ / "video" / "saida" / "quadros_prototipo"
sys.path.insert(0, str(RAIZ / "src"))


def falsa_cor(b: np.ndarray, lim=(200, 4200)) -> np.ndarray:
    """b: (red, nir, swir) em reflectância x 10000. Composição R=swir, G=nir, B=red."""
    rgb = np.stack([b[2], b[1], b[0]]).astype("float32")
    rgb = np.clip((rgb - lim[0]) / (lim[1] - lim[0]), 0, 1) ** 0.8
    rgb = np.where(np.isfinite(rgb), rgb, 0)
    return (rgb.transpose(1, 2, 0) * 255).astype("uint8")


def ndvi(b: np.ndarray) -> np.ndarray:
    r, n = b[0].astype("float32"), b[1].astype("float32")
    return (n - r) / np.maximum(n + r, 1)


def cor_ndvi(v: np.ndarray) -> np.ndarray:
    paradas = [(-0.1, (140, 110, 70)), (0.2, (222, 200, 140)), (0.4, (190, 210, 110)),
               (0.6, (80, 160, 70)), (0.85, (20, 90, 40))]
    xs = [p[0] for p in paradas]
    out = np.zeros(v.shape + (3,), "float32")
    for c in range(3):
        out[..., c] = np.interp(v, xs, [p[1][c] for p in paradas])
    return out.astype("uint8")


def salvar(arr: np.ndarray, nome: str) -> None:
    Image.fromarray(arr).save(SAIDA / nome)
    print("ok", nome)


def cena_nublada(janela_transform, crs, largura, altura) -> np.ndarray | None:
    """Lê uma cena isolada de 2025 (a de mais nuvem entre as usadas no mosaico) na mesma grade."""
    import json

    from rasterio.warp import transform_bounds

    from inovacar import mosaico as ms

    info = json.loads((JANELA / "mosaico_final.json").read_text(encoding="utf-8"))
    xmin, ymax = janela_transform.c, janela_transform.f
    caixa = (xmin, ymax - altura * 10, xmin + largura * 10, ymax)
    wgs = transform_bounds(crs, "EPSG:4326", *caixa)
    itens = ms.buscar_cenas(wgs, *info["periodo"], nuvem_max=60.0, max_cenas=40)
    itens = [i for i in itens if i.id in info["cenas"]]
    itens.sort(key=lambda i: -i.properties.get("eo:cloud_cover", 0))
    for item in itens[:4]:
        c = ms._Cena(item, crs, janela_transform, largura, altura)
        try:
            b, scl = c.ler((0, altura, 0, largura))
        finally:
            c.fechar()
        frac = float(np.mean(~ms.mascara_scl(scl)))
        nuvem = item.properties.get("eo:cloud_cover")
        print("cena", item.id, "nuvem", nuvem, "inválido", round(frac, 2))
        if frac > 0.12:
            return falsa_cor((b * 10000).astype("float32"))
    return None


def main() -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    with rasterio.open(JANELA / "mosaico_base.tif") as r:
        base = r.read().astype("float32")
        tr, crs, w, h = r.transform, r.crs, r.width, r.height
    with rasterio.open(JANELA / "mosaico_final.tif") as r:
        final = r.read().astype("float32")
    with rasterio.open(JANELA / "perda.tif") as r:
        perda = r.read(1) > 0
    base[base <= 0] = np.nan
    final[final <= 0] = np.nan
    fb, ff = falsa_cor(base), falsa_cor(final)
    salvar(fb, "falsa_2024.png")
    salvar(ff, "falsa_2025.png")
    salvar(cor_ndvi(ndvi(base)), "ndvi_2024.png")
    salvar(cor_ndvi(ndvi(final)), "ndvi_2025.png")
    sobre = ff.copy()
    # contorno vermelho nas áreas de indício de perda (dilatadas para aparecer em tela cheia)
    from scipy.ndimage import binary_dilation

    anel = binary_dilation(perda, iterations=4)
    sobre[anel] = (0.35 * sobre[anel] + 0.65 * np.array([230, 30, 20])).astype("uint8")
    sobre[perda] = (230, 30, 20)
    salvar(sobre, "perda_sobre_2025.png")
    try:
        c = cena_nublada(tr, crs, w, h)
        if c is not None:
            salvar(c, "cena_isolada_2025.png")
        else:
            print("nenhuma cena nublada achada")
    except Exception as e:  # sem internet etc.
        print("cena isolada pulada:", e)


if __name__ == "__main__":
    main()


# ---- mapa derivado: cópia do mapa.html com a etiqueta provisória e funções de navegação ----
def mapa_derivado(sufixo: str = "", inicio: str = "estado(0); vai(-6.0,-43.487,12,0);") -> Path:
    """Grava video/saida/mapa_prototipo.html (o original fica intacto) com a etiqueta
    provisória e as funções usadas por js_passos: base de satélite, camadas e zoom."""
    html = (JANELA / "mapa.html").read_text(encoding="utf-8")
    extra = """
<style>.provq{position:fixed;top:18px;left:60px;background:rgba(168,65,43,.88);color:#fff;
font:600 22px 'Segoe UI',Arial;padding:5px 16px;border-radius:6px;z-index:99998}
.leaflet-control-layers,.leaflet-control-zoom{display:none!important}</style>
<div class=provq>[PROVISÓRIO: janela de 10 km]</div>
<script>
var M=map_9b8523833d9ab80bfabe066194d766f0, OSM=tile_layer_19c93ffb0ec235004c628bdfe2365d29,
 SAT=tile_layer_756e8489a28bda11138414eadbd8ca11, LIM=geo_json_f8126a73be99c79d793ac7ef0361eeac,
 IMO=geo_json_15751f2f8b3737d697dfafbcd847c2ea, PER=geo_json_12a720a6791acf5005714993983b18b0;
function vai(lat,lon,z,dy){M.setView([lat,lon],z,{animate:false});if(dy){M.panBy([0,dy],{animate:false})}}
function estado(n){ // 0 satélite+limite, 1 +imóveis, 2 +perda
 M.removeLayer(OSM); if(!M.hasLayer(SAT)){SAT.addTo(M)}
 [IMO,PER].forEach(l=>M.removeLayer(l)); if(n>=1){IMO.addTo(M)} if(n>=2){PER.addTo(M)}
}
""" + inicio + """
</script>"""
    saida = RAIZ / "video" / "saida" / f"mapa_prototipo{sufixo}.html"
    saida.write_text(html.replace("</html>", extra + "\n</html>"), encoding="utf-8")
    print("ok", saida.name)
    return saida


if __name__ == "__main__":
    mapa_derivado()  # cena 4: começa em satélite + limite do município
    mapa_derivado("_b", "estado(2); vai(-5.987,-43.4828,14,0);")  # cena 5b: perda e imóveis
