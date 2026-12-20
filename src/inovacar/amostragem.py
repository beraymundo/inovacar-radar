"""Amostra de pontos para conferencia visual e acuracia ajustada por area.

Fluxo: (1) sorteia pontos estratificados dentro do municipio (perda x vegetacao estavel x
outros); (2) gera PNGs antes/depois para a pessoa rotular cada ponto; (3) le o CSV de rotulos
e estima exatidao e area de perda com o estimador de Olofsson et al. (2014, Remote Sensing of
Environment 148:42-57), que corrige pelo peso (area) de cada estrato.

Tudo e lido em blocos; nenhum raster inteiro vai para a memoria.
"""

from __future__ import annotations

import math
from pathlib import Path

import geopandas as gpd
import matplotlib
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import Window, from_bounds
from shapely.geometry import Point

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ESTRATOS = ("perda", "estavel", "outros")
TAMANHOS_PADRAO = {"perda": 50, "estavel": 30, "outros": 20}
ROTULOS = ("perda", "sem_perda", "incerto")
Z95 = 1.959964


# ---------------------------------------------------------------- sorteio


def classificar_estratos(
    perda: np.ndarray, estavel: np.ndarray | None, valido: np.ndarray
) -> np.ndarray:
    """Codigo do estrato por pixel: 0 fora, 1 perda, 2 vegetacao estavel, 3 outros."""
    est = np.full(perda.shape, 3, np.uint8)
    if estavel is not None:
        est[estavel > 0] = 2
    est[perda > 0] = 1  # perda tem prioridade
    est[~valido] = 0
    return est


def _blocos(src, tamanho: int):
    for r in range(0, src.height, tamanho):
        for c in range(0, src.width, tamanho):
            yield Window(c, r, min(tamanho, src.width - c), min(tamanho, src.height - r))


def _estratos_bloco(src_p, src_e, janela, limite_geom) -> np.ndarray:
    perda = src_p.read(1, window=janela)
    valido = np.ones(perda.shape, bool)
    if src_p.nodata is not None:
        valido &= perda != src_p.nodata
    if limite_geom is not None:
        tr = src_p.window_transform(janela)
        valido &= geometry_mask(limite_geom, perda.shape, tr, invert=True)
    estavel = src_e.read(1, window=janela) if src_e is not None else None
    return classificar_estratos(perda, estavel, valido)


def sortear_pontos(
    perda_tif: Path,
    estavel_tif: Path | None = None,
    limite: gpd.GeoDataFrame | None = None,
    tamanhos: dict[str, int] | None = None,
    semente: int = 42,
    tamanho_bloco: int = 1024,
) -> tuple[gpd.GeoDataFrame, dict]:
    """Sorteia pontos estratificados (sem reposicao) no centro de pixels.

    perda_tif: raster com >0 onde ha indicio de perda. estavel_tif: raster na mesma grade com
    >0 onde a vegetacao nativa e estavel (opcional). limite: poligono do municipio.
    Devolve (pontos, info) com info = {contagem_pixels, area_pixel_ha, tamanhos, semente}.
    Se um estrato tem menos pixels que o pedido, sorteia todos (e registra em info).
    """
    tamanhos = {**TAMANHOS_PADRAO, **(tamanhos or {})}
    rng = np.random.default_rng(semente)
    src_e = rasterio.open(estavel_tif) if estavel_tif else None
    try:
        with rasterio.open(perda_tif) as src_p:
            if src_e is not None and (
                src_e.shape != src_p.shape or src_e.transform != src_p.transform
            ):
                raise ValueError("estavel_tif precisa estar na mesma grade de perda_tif")
            geom = None
            if limite is not None:
                geom = list(limite.to_crs(src_p.crs).geometry)
            blocos = list(_blocos(src_p, tamanho_bloco))
            # passo 1: contagem por bloco e estrato
            cont = np.zeros((len(blocos), 3), np.int64)
            for i, jan in enumerate(blocos):
                est = _estratos_bloco(src_p, src_e, jan, geom)
                cont[i] = [(est == k).sum() for k in (1, 2, 3)]
            totais = cont.sum(axis=0)
            acum = np.vstack([np.zeros(3, np.int64), np.cumsum(cont, axis=0)])
            # escolhe posicoes globais (ordem dentro do estrato) sem reposicao
            escolhas = {}
            for k, nome in enumerate(ESTRATOS):
                n = min(int(tamanhos[nome]), int(totais[k]))
                escolhas[nome] = (
                    np.sort(rng.choice(int(totais[k]), size=n, replace=False))
                    if n > 0
                    else np.array([], np.int64)
                )
            # passo 2: localiza as posicoes escolhidas
            linhas = []
            for i, jan in enumerate(blocos):
                if not cont[i].any():
                    continue
                est = None
                for k, nome in enumerate(ESTRATOS):
                    ini, fim = acum[i, k], acum[i + 1, k]
                    esc = escolhas[nome]
                    sel = esc[(esc >= ini) & (esc < fim)] - ini
                    if sel.size == 0:
                        continue
                    if est is None:
                        est = _estratos_bloco(src_p, src_e, jan, geom)
                    rr, cc = np.nonzero(est == k + 1)  # ordem C, igual a da contagem
                    for s in sel:
                        lin, col = int(rr[s]) + int(jan.row_off), int(cc[s]) + int(jan.col_off)
                        x, y = src_p.xy(lin, col)
                        linhas.append((nome, x, y, lin, col))
            crs = src_p.crs
            area_pixel_ha = abs(src_p.transform.a * src_p.transform.e) / 1e4
    finally:
        if src_e is not None:
            src_e.close()
    df = pd.DataFrame(linhas, columns=["estrato", "x", "y", "linha", "coluna"])
    df["_o"] = df["estrato"].map({n: i for i, n in enumerate(ESTRATOS)})
    df = df.sort_values(["_o", "linha", "coluna"]).drop(columns="_o").reset_index(drop=True)
    df.insert(0, "id", np.arange(1, len(df) + 1))
    pontos = gpd.GeoDataFrame(
        df, geometry=[Point(a, b) for a, b in zip(df.x, df.y, strict=True)], crs=crs
    )
    info = {
        "contagem_pixels": {n: int(totais[k]) for k, n in enumerate(ESTRATOS)},
        "area_pixel_ha": area_pixel_ha,
        "tamanhos": {n: int((df.estrato == n).sum()) for n in ESTRATOS},
        "tamanhos_pedidos": {n: int(tamanhos[n]) for n in ESTRATOS},
        "semente": semente,
    }
    return pontos, info


def exportar_pontos(pontos: gpd.GeoDataFrame, base: Path, info: dict | None = None) -> dict:
    """Grava `<base>.gpkg` e `<base>.csv` (id, estrato, x, y, lon, lat, rotulo, nota)."""
    base = Path(base)
    base.parent.mkdir(parents=True, exist_ok=True)
    pontos.to_file(base.with_suffix(".gpkg"), driver="GPKG")
    ll = pontos.to_crs(4326)
    tab = pd.DataFrame(pontos.drop(columns="geometry"))
    tab["lon"], tab["lat"] = ll.geometry.x.round(6), ll.geometry.y.round(6)
    tab["rotulo"], tab["nota"] = "", ""
    tab.to_csv(base.with_suffix(".csv"), index=False)
    if info is not None:
        import json

        base.with_name(base.name + "_estratos.json").write_text(
            json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return {"gpkg": base.with_suffix(".gpkg"), "csv": base.with_suffix(".csv")}


# ---------------------------------------------------------------- imagens


def _para_rgb(dados: np.ndarray, falsa_cor: bool) -> np.ndarray:
    """(bandas, h, w) -> (h, w, 3) float 0..1."""
    d = dados.astype(np.float32)
    if falsa_cor:  # mosaico: red, nir, swir22 -> mostra swir22, nir, red
        rgb = d[[2, 1, 0]] / 10000.0
        rgb = np.clip(rgb / 0.4, 0, 1)
    elif dados.dtype == np.uint8:
        rgb = d[:3] / 255.0
    else:  # reflectancia x 10000
        rgb = np.clip(d[:3] / 10000.0 / 0.3, 0, 1)
    return np.moveaxis(rgb, 0, -1)


def _recorte(tif: Path, x: float, y: float, meia: float, falsa_cor: bool) -> np.ndarray:
    with rasterio.open(tif) as src:
        jan = from_bounds(x - meia, y - meia, x + meia, y + meia, src.transform)
        jan = jan.round_offsets().round_lengths()
        dados = src.read(window=jan, boundless=True, fill_value=0)
    return _para_rgb(dados, falsa_cor)


def gerar_pngs(
    pontos: gpd.GeoDataFrame,
    antes: Path,
    depois: Path,
    pasta: Path,
    meia_largura_m: float = 300.0,
    falsa_cor: bool | None = None,
) -> list[Path]:
    """Um PNG por ponto: painel antes e depois com o ponto marcado (cruz vermelha).

    `antes`/`depois`: rgb_base.tif/rgb_final.tif (cor natural) se existirem; senao passe os
    mosaicos (falsa-cor, 3 bandas red/nir/swir22). Se `falsa_cor` for None, deduz pelo nome
    (arquivo que comeca com 'rgb' e cor natural). So le a janela do ponto.
    A figura traz so o id do ponto (nunca codigo de imovel, nome ou CPF).
    """
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    if falsa_cor is None:
        falsa_cor = not Path(antes).name.lower().startswith("rgb")
    saidas = []
    for _, p in pontos.iterrows():
        fig, eixos = plt.subplots(1, 2, figsize=(7, 3.6), dpi=100)
        for ax, tif, tit in ((eixos[0], antes, "antes"), (eixos[1], depois, "depois")):
            img = _recorte(tif, p.geometry.x, p.geometry.y, meia_largura_m, falsa_cor)
            ax.imshow(
                img, extent=(-meia_largura_m, meia_largura_m, -meia_largura_m, meia_largura_m)
            )
            ax.plot([0], [0], marker="+", color="red", markersize=18, mew=2)
            ax.set_title(tit, fontsize=9)
            ax.set_xticks([])
            ax.set_yticks([])
        modo = "falsa-cor" if falsa_cor else "cor natural"
        fig.suptitle(f"ponto {int(p['id']):04d} ({p['estrato']}), {modo}", fontsize=9)
        fig.tight_layout()
        destino = pasta / f"ponto_{int(p['id']):04d}.png"
        fig.savefig(destino)
        plt.close(fig)
        saidas.append(destino)
    return saidas


# ---------------------------------------------------------------- acuracia


def ler_rotulos(csv: Path) -> pd.DataFrame:
    """Le CSV com colunas id e rotulo (perda/sem_perda/incerto). Vazios sao descartados."""
    df = pd.read_csv(csv, dtype={"rotulo": str})
    if not {"id", "rotulo"} <= set(df.columns):
        raise ValueError("o CSV precisa das colunas 'id' e 'rotulo'")
    df["rotulo"] = df["rotulo"].fillna("").str.strip().str.lower()
    invalidos = sorted(set(df["rotulo"]) - set(ROTULOS) - {""})
    if invalidos:
        raise ValueError(f"rotulos invalidos: {invalidos}; use {list(ROTULOS)}")
    return df[df["rotulo"] != ""].copy()


def _razao(num_h, den_h, W, n):
    """Estimador de razao estratificada R = sum W*mean(num)/sum W*mean(den), com variancia
    por delta (Olofsson et al. 2014, eq. 6-9 em forma geral). Listas por estrato."""
    X = sum(w * a.mean() for w, a in zip(W, num_h, strict=True))
    D = sum(w * d.mean() for w, d in zip(W, den_h, strict=True))
    if D == 0:
        return float("nan"), float("nan")
    R = X / D
    var = 0.0
    for w, a, d, nh in zip(W, num_h, den_h, n, strict=True):
        if nh < 2:
            continue
        z = a - R * d
        var += w * w * z.var(ddof=1) / nh
    return R, math.sqrt(var) / D


def _ic(v, ep):
    if np.isnan(v) or np.isnan(ep):
        return [None, None]
    return [round(float(max(0.0, v - Z95 * ep)), 6), round(float(min(1.0, v + Z95 * ep)), 6)]


def estimar_acuracia(
    rotulados: pd.DataFrame, contagem_pixels: dict[str, int], area_pixel_ha: float
) -> dict:
    """Estimador de Olofsson et al. (2014) para dois mapas de classe (perda / sem perda).

    rotulados: colunas estrato (perda/estavel/outros) e rotulo (perda/sem_perda/incerto).
    Mapa: estrato 'perda' = classe perda; 'estavel' e 'outros' = classe sem perda.
    Pontos 'incerto' sao excluidos do calculo (e contados). Peso do estrato = area/area total.
    Devolve exatidao global, do usuario e do produtor (da perda) e area de perda (ha) com IC 95%.
    Com 1 ponto no estrato a variancia do estrato e tratada como 0 (avisa em 'avisos').
    """
    df = rotulados.copy()
    n_incerto = int((df["rotulo"] == "incerto").sum())
    df = df[df["rotulo"].isin(("perda", "sem_perda"))]
    pix = {e: int(contagem_pixels.get(e, 0)) for e in ESTRATOS}
    total_pix = sum(pix.values())
    usados = [e for e in ESTRATOS if pix[e] > 0]
    avisos = []
    amostra = {}
    for e in usados:
        sub = df[df["estrato"] == e]
        amostra[e] = (sub["rotulo"] == "perda").to_numpy().astype(float)
        if len(sub) == 0:
            raise ValueError(f"estrato '{e}' sem pontos rotulados: nao da para estimar")
        if len(sub) < 2:
            avisos.append(f"estrato '{e}' com 1 ponto: variancia nao estimada")
    W = [pix[e] / total_pix for e in usados]
    n = [len(amostra[e]) for e in usados]
    ref = [amostra[e] for e in usados]
    mapa_perda = [1.0 if e == "perda" else 0.0 for e in usados]
    um = [np.ones_like(r) for r in ref]
    zero = [np.zeros_like(r) for r in ref]

    # exatidao global: acerto = (mapa perda e ref perda) ou (mapa sem perda e ref sem perda)
    acerto = [r if m else 1 - r for r, m in zip(ref, mapa_perda, strict=True)]
    glob_, glob_ep = _razao(acerto, um, W, n)
    # exatidao do usuario (perda): P(ref perda | mapa perda)
    ua_n = [r if m else z for r, m, z in zip(ref, mapa_perda, zero, strict=True)]
    ua_d = [o if m else z for o, m, z in zip(um, mapa_perda, zero, strict=True)]
    ua, ua_ep = _razao(ua_n, ua_d, W, n)
    # exatidao do usuario (sem perda)
    ub_n = [z if m else 1 - r for r, m, z in zip(ref, mapa_perda, zero, strict=True)]
    ub_d = [z if m else o for o, m, z in zip(um, mapa_perda, zero, strict=True)]
    ub, ub_ep = _razao(ub_n, ub_d, W, n)
    # exatidao do produtor (perda): P(mapa perda | ref perda)
    pa_n = [r if m else z for r, m, z in zip(ref, mapa_perda, zero, strict=True)]
    pa, pa_ep = _razao(pa_n, ref, W, n)
    # proporcao (e area) de perda de referencia
    prop, prop_ep = _razao(ref, um, W, n)
    area_total_ha = total_pix * area_pixel_ha
    area_mapa_ha = pix["perda"] * area_pixel_ha
    return {
        "metodo": "Olofsson et al. (2014), estratificado por estrato do mapa",
        "pontos_usados": {e: int(len(amostra[e])) for e in usados},
        "pontos_incertos_excluidos": n_incerto,
        "exatidao_global": {
            "valor": round(glob_, 6),
            "ep": round(glob_ep, 6),
            "ic95": _ic(glob_, glob_ep),
        },
        "exatidao_usuario_perda": {
            "valor": round(ua, 6),
            "ep": round(ua_ep, 6),
            "ic95": _ic(ua, ua_ep),
        },
        "exatidao_usuario_sem_perda": {
            "valor": round(ub, 6),
            "ep": round(ub_ep, 6),
            "ic95": _ic(ub, ub_ep),
        },
        "exatidao_produtor_perda": {
            "valor": round(pa, 6),
            "ep": round(pa_ep, 6),
            "ic95": _ic(pa, pa_ep),
        },
        "area_total_ha": round(area_total_ha, 3),
        "area_perda_mapa_ha": round(area_mapa_ha, 3),
        "area_perda_estimada_ha": {
            "valor": round(prop * area_total_ha, 3),
            "ep": round(prop_ep * area_total_ha, 3),
            "ic95": [
                round(max(0.0, (prop - Z95 * prop_ep)) * area_total_ha, 3),
                round((prop + Z95 * prop_ep) * area_total_ha, 3),
            ],
        },
        "avisos": avisos,
    }


def acuracia_de_arquivos(rotulos_csv: Path, pontos_csv: Path, estratos_json: Path) -> dict:
    """Junta rotulos e estratos dos pontos e estima. Le so id/estrato (sem dados pessoais)."""
    import json

    pontos = pd.read_csv(pontos_csv, usecols=["id", "estrato"])
    rot = ler_rotulos(rotulos_csv)[["id", "rotulo"]]
    junto = pontos.merge(rot, on="id", how="inner")
    info = json.loads(Path(estratos_json).read_text(encoding="utf-8"))
    res = estimar_acuracia(junto, info["contagem_pixels"], info["area_pixel_ha"])
    res["pontos_sem_rotulo"] = int(len(pontos) - len(junto))
    return res
