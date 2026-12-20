"""Gera os quadros do vídeo do protótipo a partir dos mosaicos reais da janela de 10 km.

Lê (só leitura) saidas/lagoa_do_mato/validacao_janela10km/*.tif e grava PNGs em
video/saida/quadros_prototipo/. Os mosaicos têm 3 bandas (vermelho, infravermelho próximo e
SWIR); não há azul nem verde, então a "cor" é falsa-cor (SWIR, infravermelho, vermelho) e o NDVI.
Uma cena isolada com nuvem (cena 3) é lida do catálogo público Earth Search (sem chave); se não
houver internet, o quadro é pulado.
"""
from __future__ import annotations

import argparse
import re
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


def rgb_natural(nome: str, largura: int, altura: int) -> np.ndarray | None:
    """Lê rgb_base/rgb_final (.png ou .tif) da pasta de origem, em cor natural, na grade do
    mosaico. Devolve None se não existir (aí vale a falsa-cor)."""
    png, tif = JANELA / f"{nome}.png", JANELA / f"{nome}.tif"
    if png.exists():
        img = Image.open(png).convert("RGB")
    elif tif.exists():
        with rasterio.open(tif) as r:
            img = Image.fromarray(r.read([1, 2, 3]).transpose(1, 2, 0).astype("uint8"))
    else:
        return None
    if img.size != (largura, altura):
        img = img.resize((largura, altura), Image.BILINEAR)
    return np.asarray(img)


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
    nb, nf = rgb_natural("rgb_base", w, h), rgb_natural("rgb_final", w, h)
    if nb is not None and nf is not None:
        print("usando cor natural (rgb_base/rgb_final)")
        salvar(nb, "cor_2024.png")
        salvar(nf, "cor_2025.png")
        fb, ff = nb, nf  # os quadros "falsa_*" passam a ser em cor natural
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



# ---- mapa derivado: cópia do mapa.html com a etiqueta provisória e funções de navegação ----
# Os nomes de variáveis do folium (map_<hash>, tile_layer_<hash>...) mudam a cada geração; por
# isso são descobertos por regex no HTML. As camadas de sobreposição são achadas pelo nome que
# src/inovacar/mapa.py dá a elas (dicionário "overlays" do controle de camadas).
ETIQUETA_PADRAO = "[PROVISÓRIO: janela de 10 km]"
# palavra-chave (minúscula, sem acento) do nome da camada -> chave interna; a ordem importa
_CAMADAS = (
    ("cor natural antes", "rgb_antes"), ("cor natural depois", "rgb_depois"),
    ("base atualizada", "atual"), ("vegetacao nativa", "base"),
    ("limite municipal", "lim"), ("imoveis", "imo"), ("perda detectada", "per"),
)


def _sem_acento(t: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))


def descobrir_variaveis(html: str) -> dict:
    """Acha no HTML do folium: mapa, tiles (osm, sat) e camadas (lim, imo, per, base, atual,
    rgb_antes, rgb_depois). Camadas ausentes ficam fora do dicionário. Levanta ValueError se
    não achar o mapa."""
    m = re.search(r"var (map_[0-9a-f]+)\s*=\s*L\.map\(", html)
    if not m:
        raise ValueError("variável do mapa (map_<hash>) não encontrada no HTML")
    v: dict = {"mapa": m.group(1)}
    for nome, url in re.findall(r'var (tile_layer_[0-9a-f]+)\s*=\s*L\.tileLayer\(\s*"([^"]+)"', html):
        u = url.lower()
        if "openstreetmap" in u:
            v.setdefault("osm", nome)
        elif "arcgisonline" in u or "world_imagery" in u or "satellite" in u:
            v.setdefault("sat", nome)
    ov = re.search(r"overlays\s*:\s*\{(.*?)\}", html, re.S)
    if ov:
        for rotulo, var in re.findall(r'"([^"]+)"\s*:\s*([A-Za-z_][\w]*)', ov.group(1)):
            r = _sem_acento(rotulo)
            for palavra, chave in _CAMADAS:
                if palavra in r:
                    v.setdefault(chave, var)
                    break
    if "sat" not in v:
        raise ValueError("camada de satélite (tile_layer_<hash>) não encontrada no HTML")
    return v


def _js(v: dict, inicio: str) -> str:
    def ref(k):
        return v.get(k, "null")

    return (
        f"var M={v['mapa']}, OSM={ref('osm')}, SAT={ref('sat')}, LIM={ref('lim')}, "
        f"IMO={ref('imo')}, PER={ref('per')}, BAS={ref('base')}, ATU={ref('atual')}, "
        f"RGBA={ref('rgb_antes')}, RGBD={ref('rgb_depois')};\n"
        "function vai(lat,lon,z,dy){M.setView([lat,lon],z,{animate:false});"
        "if(dy){M.panBy([0,dy],{animate:false})}}\n"
        "function rm(l){if(l&&M.hasLayer(l)){M.removeLayer(l)}}\n"
        "function ad(l){if(l&&!M.hasLayer(l)){l.addTo(M)}}\n"
        "// n: 0 satélite+limite, 1 +imóveis, 2 +perda; cor: 'antes'|'depois' liga a cor natural\n"
        "function estado(n,cor){rm(OSM);ad(SAT);[BAS,ATU,RGBA,RGBD,IMO,PER].forEach(rm);ad(LIM);\n"
        " if(cor=='antes'){ad(RGBA)} if(cor=='depois'){ad(RGBD)}\n"
        " if(n>=1){ad(IMO)} if(n>=2){ad(PER)}}\n" + inicio
    )


def mapa_derivado(
    sufixo: str = "",
    inicio: str = "estado(0); vai(-6.0,-43.487,12,0);",
    pasta: Path | str = JANELA,
    etiqueta: str | None = ETIQUETA_PADRAO,
    saida: Path | str | None = None,
) -> Path:
    """Grava uma cópia de <pasta>/mapa.html (o original fica intacto) com a etiqueta provisória
    (etiqueta=None desliga) e as funções usadas por js_passos: vai, estado, rm, ad."""
    html = (Path(pasta) / "mapa.html").read_text(encoding="utf-8")
    v = descobrir_variaveis(html)
    css = ".leaflet-control-layers,.leaflet-control-zoom{display:none!important}"
    div = ""
    if etiqueta:
        css += (".provq{position:fixed;top:18px;left:60px;background:rgba(168,65,43,.88);"
                "color:#fff;font:600 22px 'Segoe UI',Arial;padding:5px 16px;border-radius:6px;"
                "z-index:99998}")
        div = f"<div class=provq>{etiqueta}</div>"
    extra = f"\n<style>{css}</style>\n{div}\n<script>\n{_js(v, inicio)}\n</script>"
    destino = Path(saida) if saida else RAIZ / "video" / "saida" / f"mapa_prototipo{sufixo}.html"
    destino.parent.mkdir(parents=True, exist_ok=True)
    i = html.rfind("</html>")
    html = html[:i] + extra + "\n" + html[i:] if i >= 0 else html + extra
    destino.write_text(html, encoding="utf-8")
    print("ok", destino.name)
    return destino


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--origem", default=str(JANELA), help="pasta com mosaico_*.tif, perda.tif, mapa.html "
                    "(janela de 10 km, ou saidas/<município>/validacao ou atual)")
    ap.add_argument("--saida", default=str(SAIDA), help="pasta dos quadros PNG")
    ap.add_argument("--saida-mapa", default=None, help="pasta do mapa derivado (padrão: video/saida)")
    ap.add_argument("--sem-etiqueta", action="store_true", help="desliga a etiqueta provisória")
    ap.add_argument("--etiqueta", default=ETIQUETA_PADRAO)
    ap.add_argument("--so-mapa", action="store_true", help="não gera os quadros, só o mapa derivado")
    a = ap.parse_args()
    JANELA, SAIDA = Path(a.origem), Path(a.saida)
    et = None if a.sem_etiqueta else a.etiqueta
    if not a.so_mapa:
        main()
    pm = Path(a.saida_mapa) if a.saida_mapa else None
    nome = lambda suf: (pm / f"mapa_prototipo{suf}.html") if pm else None  # noqa: E731
    mapa_derivado(pasta=JANELA, etiqueta=et, saida=nome(""))  # cena 4: satélite + limite
    mapa_derivado("_b", "estado(2); vai(-5.987,-43.4828,14,0);", pasta=JANELA, etiqueta=et,
                  saida=nome("_b"))  # cena 5b: perda e imóveis
