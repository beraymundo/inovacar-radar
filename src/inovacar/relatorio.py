"""Relatorio HTML unico e autocontido para a analista estadual (abre offline, sem servidor)."""

from __future__ import annotations

import base64
import csv
import html
import json
from datetime import date
from pathlib import Path

AVISO = (
    "Indicio de perda de vegetacao nao prova irregularidade: pode haver supressao autorizada. "
    "A fila serve para priorizar a conferencia, nao para autuar."
)
METODOLOGIA = [
    "Mosaicos Sentinel-2 (mediana de cenas sem nuvem) da epoca base e da epoca final, em 10 m.",
    "Perda = queda de NDVI entre as epocas em pixel que era vegetacao nativa na base (MapBiomas).",
    "Limiares calibrados em blocos de teste separados e medidos contra o PRODES/INPE.",
    "Poligonos de perda sao cruzados com os imoveis do CAR; a fila ordena por hectares perdidos.",
    "Base atualizada = vegetacao nativa da base menos a perda detectada (indice de defasagem).",
]
METODOLOGIA_PRODUTO = [
    "Produto = uniao (OU) de duas deteccoes que partem da mesma epoca base (2024): base contra "
    "2025 e base contra 2026, na mesma estacao seca, em mosaicos Sentinel-2 de 10 m.",
    "Por que duas: area limpa em 2025 que reverdece (rebrota) em 2026 some da comparacao "
    "2024 x 2026; a uniao a mantem. Cada poligono traz epoca_deteccao (2025, 2026 ou 2025 e 2026).",
    "Perda = queda de NDVI em pixel que era vegetacao nativa na base (MapBiomas), com a mesma "
    "limpeza (abertura e area minima) aplicada a uniao.",
    "Limiares calibrados em Lagoa do Mato (validacao) e aplicados sem recalibrar na epoca atual.",
    "Poligonos sao cruzados com os imoveis do CAR; a fila ordena por hectares perdidos.",
    "Base atualizada = vegetacao nativa da base menos a perda detectada (indice de defasagem).",
]
ATRIBUICAO = (
    "Dados: contem dados modificados do Copernicus Sentinel-2 (via Earth Search); MapBiomas "
    "Project - Collection 10 of the Annual Land Use Land Cover Maps of Brazil (CC BY-SA 4.0); "
    "PRODES/DETER, INPE/TerraBrasilis (CC BY-SA 4.0; Assis et al. 2019, "
    "doi:10.3390/ijgi8110513); ESA WorldCover 2021 (CC BY 4.0; doi:10.5281/zenodo.7254221); "
    "limite municipal: IBGE, Malha Municipal; imoveis: SFB/MGI, Sicar, consulta publica. "
    "Resultado indicativo, nao ato oficial. Codigo: Apache 2.0."
)
COLUNAS = [
    ("ordem", "#"),
    ("cod_imovel", "Imovel"),
    ("area_imovel_ha", "Area (ha)"),
    ("perda_ha", "Perda (ha)"),
    ("perda_pct", "Perda (%)"),
    ("prioridade", "Prioridade"),
    ("epocas", "Epoca de deteccao"),
]
# Colunas do cruzamento com autorizacoes (so entram com com_autorizacoes=True).
COLUNAS_AUTORIZACAO = [
    ("ha_sem_autorizacao", "Ha sem autorizacao encontrada"),
    ("ha_parcial_a_conferir", "Ha parcial / a conferir"),
    ("ha_com_autorizacao", "Ha com autorizacao registrada"),
]


# Colunas do relatorio/CSV anonimizado: sem area do imovel nem perda_pct (que, junto com perda_ha,
# permite recalcular a area do imovel). A area entra so em faixas.
COLUNAS_ANONIMAS = [
    ("ordem", "#"),
    ("cod_imovel", "Imovel"),
    ("faixa_area_ha", "Faixa de area (ha)"),
    ("perda_ha", "Perda (ha)"),
    ("prioridade", "Prioridade"),
    ("epocas", "Epoca de deteccao"),
]
AVISO_ANONIMIZACAO = (
    "Versao anonimizada: sem codigo de imovel, sem contorno de imovel e com a area do imovel em "
    "faixas. Isso reduz, mas nao elimina, o risco de reidentificacao: os poligonos de indicio "
    "de perda sao publicos e podem ser cruzados com o Sicar."
)


def faixa_area(area_ha) -> str:
    """Faixa da area do imovel: <100, 100-500, 500-1000 ou >1000 ha."""
    try:
        a = float(area_ha)
    except (TypeError, ValueError):
        return ""
    if a < 100:
        return "<100"
    if a < 500:
        return "100-500"
    if a <= 1000:
        return "500-1000"
    return ">1000"


def _ler_tabela(csv_path: Path) -> list[dict]:
    with open(csv_path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def anonimizar_linhas(linhas: list[dict]) -> list[dict]:
    """Troca o codigo do imovel por 'Imovel 01, 02...' (na ordem da fila)."""
    largura = max(2, len(str(len(linhas))))
    saida = []
    for i, linha in enumerate(linhas, start=1):
        nova = dict(linha)
        nova["cod_imovel"] = f"Imovel {i:0{largura}d}"
        if "area_imovel_ha" in nova:
            nova["faixa_area_ha"] = faixa_area(nova["area_imovel_ha"])
        saida.append(nova)
    return saida


def gravar_csv_anonimizado(linhas: list[dict], caminho: Path) -> Path:
    """CSV anonimizado: nunca grava colunas de autorizacao (nao saem em versao anonima)."""
    caminho = Path(caminho)
    colunas = COLUNAS_ANONIMAS
    campos = [c for c, _ in colunas if linhas and c in linhas[0]] or [c for c, _ in colunas]
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(linhas)
    return caminho


def _bloco_acuracia(acuracia: dict | None) -> str:
    if not acuracia:
        return "<p>Concordancia com o PRODES/INPE: nao medida nesta execucao.</p>"
    t = acuracia.get("teste_resumo") or (acuracia.get("area_toda") or {}).get("geral") or {}
    if not t:
        return "<p>Concordancia com o PRODES/INPE: indisponivel no arquivo de acuracia.</p>"
    return (
        "<p>Concordancia com o PRODES/INPE (por area, em blocos de teste): "
        f"precisao {t.get('precisao')}, revocacao {t.get('revocacao')}, F1 {t.get('f1')}.</p>"
    )


def _tabela(linhas: list[dict], limite: int, colunas=COLUNAS) -> str:
    cols = [(c, r) for c, r in colunas if not linhas or c in linhas[0]]
    cab = "".join(f"<th>{html.escape(r)}</th>" for _, r in cols)
    corpo = []
    for linha in linhas[:limite]:
        celulas = "".join(f"<td>{html.escape(str(linha.get(c, '')))}</td>" for c, _ in cols)
        corpo.append(
            f"<tr class='p-{html.escape(str(linha.get('prioridade', '')))}'>{celulas}</tr>"
        )
    resto = len(linhas) - limite
    nota = f"<p>Mostrando os {limite} primeiros de {len(linhas)}.</p>" if resto > 0 else ""
    return f"<table><thead><tr>{cab}</tr></thead><tbody>{''.join(corpo)}</tbody></table>{nota}"


METODO_AUTORIZACOES = (
    "Autorizacoes: poligonos de supressao (uso alternativo do solo e ASV) do Sinaflor/Ibama "
    "(WFS publico). Cada poligono de indicio e comparado com as autorizacoes cuja validade se "
    "sobrepoe ao periodo da deteccao: >= 80% coberto = com autorizacao registrada; entre 10% e "
    "80%, ou com data de validade ausente = parcial / a conferir; < 10% = sem autorizacao "
    "encontrada nas bases consultadas."
)


def _bloco_autorizacoes(pasta: Path) -> str:
    """Secao 'Cruzamento com autorizacoes' a partir de autorizacoes_resumo.json (sem CAR)."""
    arq = pasta / "autorizacoes_resumo.json"
    if not arq.exists():
        return "<p>Cruzamento com autorizacoes: nao executado nesta pasta.</p>"
    r = json.loads(arq.read_text(encoding="utf-8"))
    e = html.escape
    linhas = "".join(
        f"<tr><td>{e(c)}</td><td>{v['n_poligonos']}</td><td>{v['area_ha']}</td></tr>"
        for c, v in r["por_classe"].items()
    )
    imoveis = ""
    if r.get("imoveis"):
        por = r["imoveis"]["n_imoveis_por_classe_predominante"]
        itens = "".join(f"<li>{e(c)}: {n}</li>" for c, n in por.items())
        imoveis = (
            "<p>Imoveis da fila por situacao predominante da perda:</p>"
            f"<ul>{itens}</ul>"
            f"<p>Imoveis com algum hectare sem autorizacao encontrada: "
            f"{r['imoveis']['n_imoveis_com_algum_ha_sem_autorizacao']}.</p>"
        )
    consulta = e(str(r.get("data_consulta") or "data nao registrada"))
    return (
        "<h2>Cruzamento com autorizacoes de supressao</h2>"
        f"<p>Fonte: Sinaflor/Ibama (camada publica do WFS), consulta em {consulta}: "
        f"{r.get('n_baixado')} poligonos baixados de {r.get('n_esperado_servidor')} esperados "
        f"na regiao. Licenca de uso: nao encontrada.</p>"
        "<table><thead><tr><th>Situacao nas bases consultadas</th><th>Poligonos</th>"
        f"<th>Hectares</th></tr></thead><tbody>{linhas}</tbody></table>{imoveis}"
        f'<p class="aviso">{e(r["limitacao"])}</p>'
    )


def _frase_acuracia_temporal(d: dict) -> str:
    """Frase de concordancia do produto (JSON opcional acuracia_temporal.json)."""
    def n(v):
        return str(v).replace(".", ",")

    return (
        f"Concordancia com {d.get('referencia', 'o PRODES/INPE')}, {d.get('escopo', '')}: "
        f"precisao {n(d['precisao'])}, revocacao {n(d['revocacao'])}, F1 {n(d['f1'])}"
        + (f" ({d['nota']})" if d.get("nota") else "")
        + "."
    ).replace(" ,", ",")


def gerar_relatorio(
    pasta: Path,
    municipio: str,
    epocas: str,
    base: str,
    saida_html: Path | None = None,
    anonimizar: bool = False,
    resumo_base: dict | None = None,
    max_linhas: int = 50,
    data: str | None = None,
    com_autorizacoes: bool = False,
) -> Path:
    """Monta relatorio.html a partir dos arquivos da pasta de saida do pipeline.

    A versao anonima grava relatorio_anonimo.html (nao sobrescreve relatorio.html).
    Le imoveis_prioridade.csv (obrigatorio), acuracia.json, mapa.png e
    base_atualizada.json (opcionais). Com anonimizar=True o codigo do imovel vira
    'Imovel NN' e grava imoveis_prioridade_anonimizado.csv ao lado.
    """
    pasta = Path(pasta)
    if anonimizar:  # classes de autorizacao nao saem em versao anonimizada
        com_autorizacoes = False
    nome = "relatorio_anonimo.html" if anonimizar else "relatorio.html"
    saida_html = Path(saida_html) if saida_html else pasta / nome
    linhas = _ler_tabela(pasta / "imoveis_prioridade.csv")
    if anonimizar:
        linhas = anonimizar_linhas(linhas)
        gravar_csv_anonimizado(linhas, pasta / "imoveis_prioridade_anonimizado.csv")
    acuracia = None
    if (pasta / "acuracia.json").exists():
        acuracia = json.loads((pasta / "acuracia.json").read_text(encoding="utf-8"))
    if resumo_base is None and (pasta / "base_atualizada.json").exists():
        resumo_base = json.loads((pasta / "base_atualizada.json").read_text(encoding="utf-8"))

    if resumo_base:
        defasagem = (
            f"<p><b>Indice de defasagem da base: {resumo_base['indice_defasagem_pct']} %</b> "
            f"({resumo_base['vegetacao_removida_ha']} ha de {resumo_base['vegetacao_base_ha']} ha "
            "de vegetacao nativa da base ja nao sao vegetacao).</p>"
        )
    else:
        defasagem = "<p>Indice de defasagem da base: nao calculado nesta execucao.</p>"

    mapa = ""
    # a figura anonima nao desenha imoveis; a normal nunca entra no relatorio anonimo
    png = pasta / ("mapa_anonimo.png" if anonimizar else "mapa.png")
    if png.exists():
        b64 = base64.b64encode(png.read_bytes()).decode("ascii")
        mapa = f"<img alt='Mapa da perda' style='max-width:100%' src='data:image/png;base64,{b64}'>"

    e = html.escape
    uniao = None
    if (pasta / "uniao.json").exists():
        uniao = json.loads((pasta / "uniao.json").read_text(encoding="utf-8"))
    temporal = None
    if uniao and (pasta / "acuracia_temporal.json").exists():
        temporal = json.loads((pasta / "acuracia_temporal.json").read_text(encoding="utf-8"))
        bloco_acuracia = f"<p>{e(_frase_acuracia_temporal(temporal))}</p>"
    else:
        bloco_acuracia = _bloco_acuracia(acuracia)
    itens_metodo = list(METODOLOGIA_PRODUTO if uniao else METODOLOGIA)
    if temporal:
        itens_metodo.insert(3, _frase_acuracia_temporal(temporal))
    metodo = "".join(f"<li>{e(m)}</li>" for m in itens_metodo)
    bloco_epoca = ""
    if uniao:
        itens = "".join(
            f"<li>{e(k)}: {v['n_poligonos']} poligonos, {v['area_ha']} ha</li>"
            for k, v in uniao["por_epoca_deteccao"].items()
        )
        bloco_epoca = f"<h2>Perda por epoca de deteccao</h2><ul>{itens}</ul>"
    colunas = COLUNAS_ANONIMAS if anonimizar else COLUNAS
    bloco_aut = ""
    if com_autorizacoes:
        colunas = colunas + COLUNAS_AUTORIZACAO
        bloco_aut = _bloco_autorizacoes(pasta)
        itens_metodo.append(METODO_AUTORIZACOES)
        metodo = "".join(f"<li>{e(m)}</li>" for m in itens_metodo)
    aviso_anon = f'<p class="aviso">{e(AVISO_ANONIMIZACAO)}</p>' if anonimizar else ""
    doc = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>InovaCAR - {e(municipio)}</title>
<style>body{{font-family:sans-serif;max-width:960px;margin:2em auto;padding:0 1em;color:#222}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ccc;padding:4px 8px;
text-align:left}}.p-alta td{{background:#f4c7c3}}.p-media td{{background:#fce5cd}}
.rodape{{margin-top:2em;border-top:1px solid #ccc;padding-top:.6em;font-size:.8em;color:#555}}
.aviso{{background:#fff3cd;border:1px solid #e0c060;padding:.6em 1em}}</style></head><body>
<h1>Relatorio de perda de vegetacao nativa - {e(municipio)}</h1>
<p>Epocas: {e(epocas)} | Base: {e(base)} | Gerado em {e(data or date.today().isoformat())}</p>
<p class="aviso">{e(AVISO)}</p>
<h2>Base de referencia</h2>{defasagem}{bloco_acuracia}{bloco_epoca}
{bloco_aut}{aviso_anon}<h2>Fila priorizada de imoveis</h2>{_tabela(linhas, max_linhas, colunas)}
<h2>Mapa</h2>{mapa or "<p>Mapa nao disponivel.</p>"}
<h2>Metodologia</h2><ol>{metodo}</ol>
<footer class="rodape">{e(ATRIBUICAO)}</footer>
</body></html>"""
    saida_html.write_text(doc, encoding="utf-8")
    return saida_html
