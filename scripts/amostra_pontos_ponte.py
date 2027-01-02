"""Confere em imagem, por uma pessoa, pontos sorteados no mapa: dentro e fora da área proposta.

Uso, da raiz do projeto, depois de `inovacar ponte propor`:
    python scripts/amostra_pontos_ponte.py sortear --config config/<area>.yaml --pasta <nova pasta>
    python scripts/amostra_pontos_ponte.py sortear-estado --uf MA --bioma cerrado --pasta <pasta>
    python scripts/amostra_pontos_ponte.py servir --pasta <pasta> [--endereco 127.0.0.1]
    python scripts/amostra_pontos_ponte.py medir --pasta <pasta>

`sortear-estado` usa os mapas e as propostas que `lote_ponte.py --estado` deixou no computador e
baixa um recorte de Sentinel-2 por ponto. O município de cada ponto é sorteado pela área.

Os pontos caem só na vegetação do mapa de referência, em dois grupos do mesmo tamanho: dentro das
manchas propostas e no resto. A página mostra a imagem com um alvo no centro e pergunta se há
vegetação natural ali. Ela não diz de que grupo é o ponto nem mostra o contorno da mancha, para
não influenciar a resposta. A ordem é embaralhada: parar antes do fim ainda deixa uma amostra.

`medir` calcula, com a área de cada grupo como peso, quanto da vegetação do mapa aparece como
vegetação na imagem antes e depois de retirar as manchas. Não mede vegetação que falta no mapa.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import geopandas as gpd
import numpy as np
import rasterio
import shapely
from rasterio.io import MemoryFile
from rasterio.warp import transform_bounds

from inovacar import mosaico as mo
from inovacar import ponte_esquema as pe
from inovacar import ponte_imagens as pi
from inovacar import ponte_revisao as pr
from inovacar.configuracao import carregar

RAIZ = Path(__file__).resolve().parents[1]
SEMENTE = 20270101
PROPOSTA, RESTO = "dentro das manchas propostas", "no resto da vegetação do mapa"
RESPOSTAS = ("sim", "nao", "incerto")
ARQ_PONTOS, ARQ_PAGINA = "pontos.json", "pagina.html"
ARQ_RESPOSTAS, ARQ_MEDIDA = "respostas.json", "medida_pontos.json"
PERTO_M, LONGE_M = 1000.0, 3000.0
MAX_CORPO = 100_000


def sortear_em(geoms, n: int, rng, fora_de=None, dentro_de=None) -> list:
    """`n` pontos com chance igual por área nos polígonos, fora de um conjunto e dentro de outro."""
    geoms = np.asarray(geoms, dtype=object)
    area = shapely.area(geoms)
    fora = shapely.STRtree(fora_de) if fora_de is not None and len(fora_de) else None
    dentro = shapely.STRtree(dentro_de) if dentro_de is not None else None
    pontos: list = []
    for _ in range(500 + 200 * n):
        if len(pontos) == n:
            return pontos
        g = geoms[rng.choice(len(geoms), p=area / area.sum())]
        x0, y0, x1, y1 = g.bounds
        while True:  # rejeição dentro do polígono sorteado: uniforme na área dele
            p = shapely.Point(rng.uniform(x0, x1), rng.uniform(y0, y1))
            if g.contains(p):
                break
        if fora is not None and len(fora.query(p, predicate="intersects")):
            continue
        # a mancha pode passar da borda da vegetação: só conta o pedaço de dentro
        if dentro is not None and not len(dentro.query(p, predicate="intersects")):
            continue
        pontos.append(p)
    if len(pontos) == n:
        return pontos
    raise ValueError("Não consegui sortear: quase não há vegetação nesse grupo.")


def sortear_grupos(vegetacao, manchas, quantos: dict[str, int], rng) -> list[dict]:
    lista = []
    if quantos.get(PROPOSTA):
        lista += [(PROPOSTA, p) for p in
                  sortear_em(manchas, quantos[PROPOSTA], rng, dentro_de=vegetacao)]  # fmt: skip
    if quantos.get(RESTO):
        lista += [(RESTO, p) for p in sortear_em(vegetacao, quantos[RESTO], rng, manchas)]
    return [{"grupo": g, "x": p.x, "y": p.y} for g, p in lista]


def embaralhar(pontos: list[dict], rng) -> list[dict]:
    """Nova ordem e nomes que não dizem o grupo."""
    ordem = rng.permutation(len(pontos))
    return [{"id": f"p{i:03d}", **pontos[j]} for i, j in enumerate(ordem, start=1)]


def areas_dos_grupos(vegetacao_ha: float, proposta_ha: float) -> dict[str, float]:
    if not 0 < proposta_ha < vegetacao_ha:
        raise ValueError("A proposta precisa ter manchas e ser menor que a vegetação do mapa.")
    return {PROPOSTA: proposta_ha, RESTO: vegetacao_ha - proposta_ha}


def gravar(pasta: Path, pontos: list[dict], figuras: dict, dados: dict) -> dict:
    """Página e lista de pontos. `figuras`: id -> {perto, longe, antes, periodos}."""
    pasta.mkdir(parents=True, exist_ok=True)
    cartoes = "".join(_cartao(p["id"], figuras[p["id"]]) for p in pontos)
    pe.gravar_texto_atomico(pasta / ARQ_PAGINA, _pagina(cartoes, len(pontos)))
    sem = [p["id"] for p in pontos if not figuras[p["id"]].get("perto")]
    dados = {**dados, "sem_imagem": sem, "pontos": pontos}
    pe.gravar_json_atomico(pasta / ARQ_PONTOS, dados)
    return dados


def pasta_nova(pasta: Path) -> None:
    if (pasta / ARQ_PONTOS).exists():
        raise ValueError(f"Já há uma amostra em {pasta}: use outra pasta.")


def _janela(src, p: dict, lado: float) -> str | None:
    return pr._jpeg(src, p["x"] - lado / 2, p["y"] + lado / 2, lado, False)


def sortear(config: Path, de: Path | None, pasta: Path, por_grupo: int, semente: int) -> dict:
    """Um município, com os mosaicos que já estão em saidas/<area>/atual."""
    cfg = carregar(config)
    ponte = pe.ler_config_ponte(config, raiz=cfg.raiz)
    pasta_nova(pasta)
    imagens = pr._achar_imagens(cfg.saida("atual"))
    if not imagens or imagens["falsa_cor"]:
        raise ValueError("Preciso das imagens em cor natural (rgb_base.tif e rgb_final.tif).")
    proposta = pe.ler_proposta(de or cfg.raiz / "saidas" / cfg.slug / "ponte").to_crs(cfg.epsg)
    veg = gpd.read_file(ponte["arquivo"], layer=pe.CAMADA_VEGETACAO).to_crs(cfg.epsg)
    vegetacao = pe.reparar(veg.geometry.values)
    areas = areas_dos_grupos(
        float(shapely.area(vegetacao).sum()) / 1e4, float(proposta["area_ha"].sum())
    )
    rng = np.random.default_rng(semente)
    quantos = {PROPOSTA: por_grupo, RESTO: por_grupo}
    pontos = embaralhar(
        sortear_grupos(vegetacao, pe.reparar(proposta.geometry.values), quantos, rng), rng
    )
    periodos = {k: pr._periodo(imagens[k])[0] for k in ("antes", "depois")}
    with rasterio.open(imagens["antes"]) as antes, rasterio.open(imagens["depois"]) as depois:
        figuras = {
            p["id"]: {
                "perto": _janela(depois, p, PERTO_M), "longe": _janela(depois, p, LONGE_M),
                "antes": _janela(antes, p, PERTO_M), "periodos": periodos,
            }
            for p in pontos
        }  # fmt: skip
    return gravar(pasta, pontos, figuras, {"semente": semente, "areas_ha": areas, "epsg": cfg.epsg})


def dividir(municipios: dict[str, dict], por_grupo: int, rng) -> tuple[dict, dict]:
    """Quantos pontos de cada grupo em cada município, sorteados pela área, e as áreas somadas."""
    codigos = sorted(municipios)
    veg = np.array([municipios[c]["vegetacao_ha"] for c in codigos], float)
    prop = np.array([municipios[c]["proposta_ha"] for c in codigos], float)
    areas = areas_dos_grupos(float(veg.sum()), float(prop.sum()))
    quantos: dict[str, dict[str, int]] = {}
    for grupo, peso in ((PROPOSTA, prop), (RESTO, np.maximum(veg - prop, 0))):
        sorteio = Counter(rng.choice(len(codigos), size=por_grupo, p=peso / peso.sum()).tolist())
        for i, n in sorteio.items():
            quantos.setdefault(codigos[i], {})[grupo] = n
    return quantos, areas


def _baixar_ponto(p: dict, anos: dict[str, int]) -> dict:
    """Recorte de 3 km nas duas épocas; o de perto é o miolo dele. Falha fica sem imagem."""
    crs = rasterio.crs.CRS.from_epsg(p["epsg"])
    janela = (p["x"] - LONGE_M / 2, p["y"] + LONGE_M / 2, LONGE_M)
    esq, topo, lado = janela
    wgs = tuple(transform_bounds(crs, "EPSG:4326", esq, topo - lado, esq + lado, topo))
    figura: dict = {"periodos": {}}
    with mo._ambiente_gdal(), rasterio.Env(GDAL_HTTP_TIMEOUT=60, GDAL_HTTP_CONNECTTIMEOUT=20):
        for epoca, ano in anos.items():
            leitor, quando = pi.Leitor(), pi.periodo_busca(epoca, ano)

            def ler(leitor=leitor, periodo=quando):
                return pi.recorte_da_mancha(leitor, pi.buscar(wgs, *periodo), crs, janela)

            try:
                img, info = pi._insistir(ler, pi.TENTATIVAS, leitor.fechar)
            except Exception as erro:  # noqa: BLE001 - um ponto sem imagem nao derruba os outros
                p.setdefault("falhas", {})[epoca] = type(erro).__name__
                figura["periodos"][epoca] = "sem imagem"
                continue
            finally:
                leitor.fechar()
            figura["periodos"][epoca] = " e ".join(
                f"{d[8:10]}/{d[5:7]}/{d[:4]}" for d in info["datas"]
            )
            n = img.shape[1]
            with MemoryFile() as mem:
                with mem.open(driver="GTiff", width=n, height=n, count=3, dtype="uint8", crs=crs,
                              transform=info["transform"]) as dst:  # fmt: skip
                    dst.write(img)
                with mem.open() as src:
                    if epoca == "depois":
                        figura["longe"] = _janela(src, p, LONGE_M)
                        figura["perto"] = _janela(src, p, PERTO_M)
                    else:
                        figura["antes"] = _janela(src, p, PERTO_M)
    return figura


def sortear_estado(
    uf: str, bioma: str, pasta: Path, por_grupo: int, semente: int, leituras: int = 6,
    raiz: Path = RAIZ, baixar=_baixar_ponto,
) -> dict:  # fmt: skip
    pasta_nova(pasta)
    dados, lote = raiz / "dados" / f"estado_{uf.lower()}", raiz / "saidas" / f"estado_{uf.lower()}"
    municipios = {}
    for arquivo in sorted(lote.glob("m*/estado.json")):
        e = json.loads(arquivo.read_text("utf-8"))
        if e.get("status") == "ok" and e.get("bioma") == bioma:
            municipios[arquivo.parent.name] = e
    if not municipios:
        raise ValueError(f"Nenhum município de {bioma} terminado em {lote}.")
    rng = np.random.default_rng(semente)
    quantos, areas = dividir(municipios, por_grupo, rng)
    pontos = []
    for slug in sorted(quantos):
        meta = json.loads((lote / slug / "ponte" / "proposta.json").read_text("utf-8"))
        epsg = int(meta["parametros"]["epsg"])
        base = dados / "dados" / "base_referencia" / f"{slug}.gpkg"
        veg = gpd.read_file(base, layer=pe.CAMADA_VEGETACAO).to_crs(epsg)
        manchas = (
            pe.ler_proposta(lote / slug / "ponte").to_crs(epsg).geometry.values
            if municipios[slug]["proposta_ha"] else np.array([], dtype=object)
        )  # fmt: skip
        novos = sortear_grupos(
            pe.reparar(veg.geometry.values),
            pe.reparar(manchas) if len(manchas) else manchas, quantos[slug], rng,
        )  # fmt: skip
        pontos += [{**p, "epsg": epsg, "municipio": slug} for p in novos]
    pontos = embaralhar(pontos, rng)
    print(f"{len(pontos)} pontos em {len(quantos)} de {len(municipios)} municípios; baixando...",
          flush=True)  # fmt: skip
    anos = {"antes": pi.ANO_ANTES_PADRAO, "depois": pi.ano_mais_recente()}
    figuras, t0 = {}, time.time()
    with ThreadPoolExecutor(max_workers=leituras) as pool:
        for i, (p, fig) in enumerate(
            zip(pontos, pool.map(lambda p: baixar(p, anos), pontos), strict=True), start=1
        ):
            figuras[p["id"]] = fig
            if i % 20 == 0 or i == len(pontos):
                print(f"{i} de {len(pontos)} pontos ({time.time() - t0:.0f} s)", flush=True)
    return gravar(pasta, pontos, figuras, {
        "semente": semente, "areas_ha": areas, "uf": uf.upper(), "bioma": bioma,
        "municipios": len(municipios), "municipios_sorteados": len(quantos), "anos": anos,
    })  # fmt: skip


def _cartao(ident: str, figura: dict) -> str:
    imgs = "".join(
        f'<img class="{nome}" alt="" src="{figura[nome]}">' if figura.get(nome)
        else f'<p class="{nome} sem">sem imagem</p>'
        for nome in ("perto", "longe", "antes")
    )  # fmt: skip
    quando = figura.get("periodos") or {}
    return (
        f'<section data-id="{ident}" data-depois="{escape(quando.get("depois", ""))}"'
        f' data-antes="{escape(quando.get("antes", ""))}" hidden>{imgs}</section>'
    )


def _pagina(cartoes: str, total: int) -> str:
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:;
 style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'">
<title>Conferência de pontos</title><style>{_CSS}</style></head><body>
<header><button id="voltar" aria-label="Ponto anterior">&#8249;</button>
<div><b id="onde"></b><small id="estado" role="status"></small></div></header>
<main><p class="pergunta">No alvo, no centro da imagem, há <b>vegetação natural</b> hoje?</p>
<div class="modos"><button data-modo="perto">Hoje</button>
<button data-modo="longe">Hoje, de longe</button>
<button data-modo="antes">2 anos antes</button></div>
<div class="quadro">{cartoes}<i class="alvo"></i></div>
<p class="periodo" id="periodo"></p>
<details><summary>Como responder</summary><p>Mata, cerrado e campo natural contam como vegetação
natural, mesmo ralos ou secos. Lavoura, pasto plantado, solo aberto, estrada e construção não.
Julgue só o que está dentro do alvo, na imagem de hoje. Na dúvida, responda "Não dá para
saber".</p></details></main>
<div id="fim" hidden><h1>Terminou</h1><p>Respostas salvas: <b id="salvas"></b> de {total}.</p></div>
<footer><button data-r="nao">Não</button><button data-r="incerto">Não dá para saber</button>
<button data-r="sim">Sim</button></footer>
<p class="nota">Contém dados Copernicus Sentinel modificados.</p>
<script>{_JS}</script></body></html>
"""


_CSS = """
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0 auto;max-width:560px;background:#eceee9;color:#161a17;padding-bottom:96px;
 font:16px/1.35 "Segoe UI",system-ui,sans-serif}
header{display:flex;gap:8px;align-items:center;background:#1d3527;color:#fff;padding:5px 8px}
header div{flex:1;text-align:center;padding-right:46px}small{display:block;font-size:12px}
small.ruim{background:#9b2c2c}
button{font:inherit;font-weight:600;cursor:pointer;border-radius:8px;min-height:44px}
header button{width:46px;background:none;color:#fff;border:1px solid #86a08f;font-size:20px}
main{padding:8px 12px}.pergunta{margin:0 0 8px;font-size:17px}
.modos{display:flex;gap:6px;margin-bottom:6px}
.modos button{flex:1;border:2px solid #2f4a39;background:#fff;color:#1d3527;font-size:14px;
 padding:2px}.modos .ligado{background:#1d3527;color:#fff}
.quadro{position:relative;aspect-ratio:1;margin:0 auto;background:#d5d8d3;overflow:hidden;
 width:clamp(230px,calc(100vh - 330px),100%);border-radius:6px}
.quadro img{display:none;width:100%;height:100%}.quadro p{display:none}
.quadro[data-modo=perto] .perto,.quadro[data-modo=longe] .longe,
.quadro[data-modo=antes] .antes{display:block}
.sem{text-align:center;padding-top:40%}
.alvo{position:absolute;left:50%;top:50%;width:8%;height:8%;transform:translate(-50%,-50%);
 border:3px solid #ffe600;border-radius:50%;box-shadow:0 0 0 2px #000,inset 0 0 0 1.5px #000}
.quadro[data-modo=longe] .alvo{width:4%;height:4%;border-width:2px}
.periodo{text-align:center;font-size:13px;margin:4px 0;color:#444c46}
details{font-size:14px}#fim{padding:40px 20px;text-align:center}
footer{position:fixed;left:0;right:0;bottom:0;display:flex;gap:8px;background:#fff;
 border-top:1px solid #c3c9c2;padding:8px 12px calc(8px + env(safe-area-inset-bottom));
 max-width:560px;margin:0 auto}
footer button{flex:1;min-height:60px;background:#fff;border:2px solid #6b736d;font-size:19px}
footer [data-r=incerto]{font-size:14px}footer [data-r=sim]{border-color:#1b6b3a;color:#14522c}
footer [data-r=nao]{border-color:#9b4a00;color:#7a3500}
footer .dada{background:#1d3527!important;color:#fff!important}
.nota{font-size:12px;text-align:center;color:#444c46}
"""

_JS = r"""
(function () {
"use strict";
var S = Array.prototype.slice.call(document.querySelectorAll("section"));
var quadro = document.querySelector(".quadro"), estado = document.getElementById("estado");
var periodo = document.getElementById("periodo"), resp = {}, i = 0, timer = null, ultimo = "";
function el(id) { return document.getElementById(id); }
function modo(m) {
  quadro.dataset.modo = m;
  document.querySelectorAll(".modos button").forEach(function (b) {
    b.classList.toggle("ligado", b.dataset.modo === m);
  });
  var d = i < S.length ? S[i].dataset : {};
  periodo.textContent = (m === "antes" ? d.antes : d.depois) || "";
}
function mostrar() {
  S.forEach(function (s, k) { s.hidden = k !== i; });
  var fim = i >= S.length;
  document.querySelector("main").hidden = fim;
  document.querySelector("footer").hidden = fim;
  el("fim").hidden = !fim;
  el("salvas").textContent = Object.keys(resp).length;
  el("voltar").disabled = i === 0;
  el("onde").textContent = fim ? "Fim" : (i + 1) + " de " + S.length;
  var r = fim ? null : resp[S[i].dataset.id];
  document.querySelectorAll("footer button").forEach(function (b) {
    b.classList.toggle("dada", !!r && r.r === b.dataset.r);
  });
  modo("perto");
}
function salvar() {
  window.clearTimeout(timer);
  var s = JSON.stringify(resp);
  if (s === ultimo) { return; }
  fetch("salvar", {method: "POST", headers: {"Content-Type": "application/json"}, body: s})
    .then(function (x) {
      if (!x.ok) { throw new Error(); }
      ultimo = s; estado.className = "";
      estado.textContent = Object.keys(JSON.parse(s)).length + " respostas salvas";
      if (JSON.stringify(resp) !== ultimo) { salvar(); }
    }).catch(function () {
      estado.className = "ruim";
      estado.textContent = "Sem conexão: não feche a página";
      timer = window.setTimeout(salvar, 2000);
    });
}
document.querySelectorAll("footer button").forEach(function (b) {
  b.addEventListener("click", function () {
    resp[S[i].dataset.id] = {r: b.dataset.r, t: new Date().toISOString()};
    i += 1; mostrar(); salvar(); window.scrollTo(0, 0);
  });
});
document.querySelectorAll(".modos button").forEach(function (b) {
  b.addEventListener("click", function () { modo(b.dataset.modo); });
});
el("voltar").addEventListener("click", function () { i = Math.max(0, i - 1); mostrar(); });
fetch("respostas").then(function (x) { return x.json(); }).then(function (d) {
  resp = d; ultimo = JSON.stringify(d);          // continua de onde parou
  while (i < S.length && resp[S[i].dataset.id]) { i += 1; }
  mostrar();
}).catch(function () {
  estado.className = "ruim"; estado.textContent = "Sem conexão com o servidor"; mostrar();
});
})();
"""


def conferir_respostas(dados, ids: set[str]) -> dict:
    """Só pontos da amostra e respostas conhecidas; qualquer outra coisa é recusada."""
    if not isinstance(dados, dict):
        raise ValueError("formato inválido")
    for ident, v in dados.items():
        if ident not in ids or not isinstance(v, dict) or v.get("r") not in RESPOSTAS:
            raise ValueError("resposta inválida")
    return {k: {"r": v["r"], "t": str(v.get("t", ""))[:30]} for k, v in dados.items()}


def fazer_servidor(pasta: Path, endereco: str, porta: int) -> HTTPServer:
    """Página na raiz. O arquivo com os grupos e as coordenadas nunca é servido."""
    pagina = (pasta / ARQ_PAGINA).read_bytes()
    ids = {p["id"] for p in json.loads((pasta / ARQ_PONTOS).read_text("utf-8"))["pontos"]}
    arquivo = pasta / ARQ_RESPOSTAS

    class Pedido(BaseHTTPRequestHandler):
        timeout = 30

        def log_message(self, formato, *args):
            pass

        def _dar(self, codigo: int, corpo: bytes, tipo: str = "application/json"):
            self.send_response(codigo)
            self.send_header("Content-Type", f"{tipo}; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(corpo)

        def do_GET(self):
            caminho = urlsplit(self.path).path
            if caminho == "/":
                self._dar(200, pagina, "text/html")
            elif caminho == "/respostas":
                self._dar(200, arquivo.read_bytes() if arquivo.exists() else b"{}")
            else:
                self._dar(404, b"{}")

        def do_POST(self):
            try:
                n = int(self.headers.get("Content-Length", ""))
            except ValueError:
                n = -1
            origem = self.headers.get("Origin")
            if not 0 < n <= MAX_CORPO or self.path != "/salvar":
                return self._dar(400, b"{}")
            corpo = self.rfile.read(n)
            if origem and urlsplit(origem).netloc != self.headers.get("Host"):
                return self._dar(403, b"{}")
            try:
                novas = conferir_respostas(json.loads(corpo), ids)
            except (ValueError, RecursionError):
                return self._dar(400, b"{}")
            pe.gravar_json_atomico(arquivo, novas)
            self._dar(200, b"{}")

    return HTTPServer((endereco, porta), Pedido)


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if not n:
        return None
    p, d = k / n, 1 + z * z / n
    meio = (p + z * z / (2 * n)) / d
    raio = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(meio - raio, 3), round(meio + raio, 3)]


def medir(dados: dict, respostas: dict) -> dict:
    """Proporção de vegetação por grupo e no mapa, antes e depois de retirar as manchas."""
    grupos = {}
    for g in (PROPOSTA, RESTO):
        r = [respostas[p["id"]]["r"] for p in dados["pontos"]
             if p["grupo"] == g and p["id"] in respostas]  # fmt: skip
        sim, nao = r.count("sim"), r.count("nao")
        n = sim + nao
        grupos[g] = {
            "respondidos": len(r), "sim": sim, "nao": nao, "incerto": r.count("incerto"),
            "com_vegetacao": round(sim / n, 3) if n else None, "ic95": wilson(sim, n),
            "area_ha": round(dados["areas_ha"][g], 1),
        }  # fmt: skip
    a, b = grupos[PROPOSTA], grupos[RESTO]
    saida = {"grupos": grupos, "mapa_antes": None, "mapa_depois": b["com_vegetacao"]}
    if a["com_vegetacao"] is not None and b["com_vegetacao"] is not None:
        peso = a["area_ha"] / (a["area_ha"] + b["area_ha"])
        saida["mapa_antes"] = round(
            peso * a["com_vegetacao"] + (1 - peso) * b["com_vegetacao"], 3
        )
        # a diferença depois - antes é peso * (resto - proposta): o erro vem dos dois grupos
        var = sum(
            g["com_vegetacao"] * (1 - g["com_vegetacao"]) / max(g["sim"] + g["nao"] - 1, 1)
            for g in (a, b)
        )
        dif = peso * (b["com_vegetacao"] - a["com_vegetacao"])
        raio = 1.96 * peso * math.sqrt(var)
        saida["diferenca"] = round(dif, 3)
        saida["diferenca_ic95"] = [round(dif - raio, 3), round(dif + raio, 3)]
    return saida


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    p = argparse.ArgumentParser(description="Conferência de pontos do mapa em imagem.")
    acoes = p.add_subparsers(dest="acao", required=True)
    s = acoes.add_parser("sortear")
    s.add_argument("--config", required=True, type=Path)
    s.add_argument("--de", type=Path, help="pasta da proposta (padrão: saidas/<area>/ponte)")
    e = acoes.add_parser("sortear-estado")
    e.add_argument("--uf", required=True)
    e.add_argument("--bioma", required=True)
    e.add_argument("--leituras", type=int, default=6, help="pontos baixados ao mesmo tempo")
    e.add_argument("--raiz", type=Path, default=RAIZ, help="onde estão dados/ e saidas/ do lote")
    for q in (s, e):
        q.add_argument("--pasta", required=True, type=Path)
        q.add_argument("--por-grupo", type=int, default=60)
        q.add_argument("--semente", type=int, default=SEMENTE)
    s = acoes.add_parser("servir")
    s.add_argument("--pasta", required=True, type=Path)
    s.add_argument("--endereco", default="127.0.0.1")
    s.add_argument("--porta", type=int, default=8766)
    s = acoes.add_parser("medir")
    s.add_argument("--pasta", required=True, type=Path)
    a = p.parse_args(argv)
    try:
        if a.acao.startswith("sortear"):
            if a.acao == "sortear":
                d = sortear(a.config, a.de, a.pasta, a.por_grupo, a.semente)
            else:
                d = sortear_estado(
                    a.uf, a.bioma, a.pasta, a.por_grupo, a.semente, a.leituras, a.raiz
                )
            print(f"{len(d['pontos'])} pontos em {a.pasta}; sem imagem: {len(d['sem_imagem'])}.")
        elif a.acao == "servir":
            servidor = fazer_servidor(a.pasta, a.endereco, a.porta)
            print(f"No ar, sem senha: http://{a.endereco}:{servidor.server_address[1]}/",
                  flush=True)  # fmt: skip
            try:
                servidor.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                servidor.server_close()
        else:
            dados = json.loads((a.pasta / ARQ_PONTOS).read_text("utf-8"))
            respostas = json.loads((a.pasta / ARQ_RESPOSTAS).read_text("utf-8"))
            r = medir(dados, conferir_respostas(respostas, {x["id"] for x in dados["pontos"]}))
            pe.gravar_json_atomico(a.pasta / ARQ_MEDIDA, r)
            print(json.dumps(r, ensure_ascii=False, indent=1))
    except (ValueError, OSError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
