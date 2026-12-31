"""Revisao da proposta pela analista: pagina local, CSV modelo e importacao das decisoes.

A pagina e um arquivo HTML unico, sem rede nem servidor. Todo texto vindo dos dados passa por
`html.escape` e nenhum dado e escrito dentro de <script>. O CSV e o contrato de volta:
`importar_decisoes` valida tudo antes de gravar qualquer coisa. Nao imprime nem encerra o
programa: devolve valores e levanta ValueError com mensagem clara.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import re
from datetime import date, datetime
from html import escape
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from PIL import Image
from rasterio.enums import Resampling
from rasterio.windows import from_bounds

from inovacar import ponte_esquema as pe
from inovacar.amostragem import _para_rgb

LIMITE_PADRAO = 100
JANELA_MIN_M = 600.0
MARGEM = 1.30
LADO_PX = 360
MAX_TEXTO = 200
DIR_RECORTES = "recortes"  # gravada por scripts/imagens_ponte.py, dentro da pasta da ponte
CABECALHO_LOG = (
    "importado_em", "id_mancha", "situacao_anterior", "situacao", "motivo", "responsavel",
    "decidido_em", "modo_decisao",
)  # fmt: skip
NOMES_FONTE = {pe.FONTE_PRODES: "PRODES", pe.FONTE_DETER: "DETER", pe.FONTE_RADAR: "Radar"}
NOMES_SITUACAO = {pe.PENDENTE: "Pendente", pe.ACEITA: "Aceita", pe.RECUSADA: "Recusada"}
RODAPE = (
    "Indício de perda de vegetação para conferência. Não indica irregularidade. "
    "A decisão é do órgão ambiental."
)

_FORMULA = ("=", "+", "-", "@", "\t", "\r")
_PESSOAIS = (
    ("um CPF", re.compile(r"(?<!\d)\d{3}[.\s]?\d{3}[.\s]?\d{3}[-.\s]?\d{2}(?!\d)")),
    ("um CNPJ", re.compile(r"(?<!\d)\d{2}[.\s]?\d{3}[.\s]?\d{3}[/\s]?\d{4}[-.\s]?\d{2}(?!\d)")),
    ("um e-mail", re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")),
    (
        "um código de imóvel do CAR",
        re.compile(r"[A-Za-z]{2}-?\d{7}-?[0-9A-Fa-f.\-\s]{32,}|[0-9A-Fa-f]{32}"),
    ),
)
_ID = re.compile(r"[PDR]\d{4}-[0-9a-f]{10}")


# --- CSV --------------------------------------------------------------------------------


def _proteger(valor) -> str:
    """Texto de celula sem risco de virar formula na planilha."""
    texto = "" if valor is None or (not isinstance(valor, str) and pd.isna(valor)) else str(valor)
    return "'" + texto if texto.startswith(_FORMULA) else texto


def _desproteger(texto: str) -> str:
    return texto[1:] if texto.startswith("'") and texto[1:].startswith(_FORMULA) else texto


def _texto_csv(cabecalho, linhas, separador: str = ",") -> str:
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=separador, lineterminator="\r\n")
    escritor.writerow(cabecalho)
    for linha in linhas:
        escritor.writerow([_proteger(v) for v in linha])
    return saida.getvalue()


def _ler_csv(caminho: Path) -> list[tuple[int, dict]]:
    """Linhas (numero, campos) do CSV; aceita `,` ou `;`, com ou sem BOM."""
    try:
        bruto = Path(caminho).read_bytes()
    except OSError:
        raise ValueError(f"Não consegui ler o arquivo de decisões: {caminho}") from None
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252", errors="replace")  # planilha salva no padrao do Windows
    primeira = texto.split("\n", 1)[0]
    separador = ";" if primeira.count(";") > primeira.count(",") else ","
    leitor = csv.reader(io.StringIO(texto, newline=""), delimiter=separador, strict=True)
    try:
        registros = list(leitor)
    except csv.Error:
        raise ValueError(
            f"Importação cancelada: o CSV está malformado perto da linha {leitor.line_num} "
            "(aspas sem fechar ou campo grande demais)."
        ) from None
    if not registros:
        raise ValueError("O CSV de decisões está vazio.")
    nomes = [n.strip().lower() for n in registros[0]]
    repetidas = sorted({n for n in nomes if n and nomes.count(n) > 1})
    if repetidas:
        raise ValueError(f"Importação cancelada: coluna repetida no CSV: {', '.join(repetidas)}")
    faltam = [c for c in pe.CABECALHO_CSV if c not in nomes]
    if faltam:
        raise ValueError(f"Faltam colunas no CSV: {', '.join(faltam)}")
    linhas = []
    for numero, valores in enumerate(registros[1:], start=2):
        if not any(v.strip() for v in valores):
            continue
        if any("\n" in v or "\r" in v for v in valores):
            raise ValueError(
                f"Importação cancelada: o registro {numero} tem um campo com quebra de linha "
                "(provável aspas sem fechar)."
            )
        if any(v.strip() for v in valores[len(nomes):]):
            raise ValueError(
                f"Importação cancelada: o registro {numero} tem mais campos que o cabeçalho "
                "(texto com vírgula ou ponto e vírgula precisa de aspas)."
            )
        campos = dict(zip(nomes, valores, strict=False))
        linhas.append(
            (numero, {c: _desproteger(campos.get(c, "").strip()) for c in pe.CABECALHO_CSV})
        )
    return linhas


def _data_iso(texto: str) -> str | None:
    """Data e hora com fuso a partir de ISO ou do formato brasileiro (planilha); None se ruim."""
    try:
        quando = datetime.fromisoformat(texto)
    except ValueError:
        quando = None
        for formato in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
            try:
                quando = datetime.strptime(texto, formato)
                break
            except ValueError:
                continue
    if quando is None or quando.year < 2000:
        return None
    try:
        if quando.tzinfo is None:
            quando = quando.astimezone()
    except (OSError, OverflowError, ValueError):
        return None
    return quando.isoformat(timespec="seconds")


def _validar(linhas, ids: set[str]) -> list[dict]:
    """Confere todas as linhas; qualquer problema cancela tudo (os valores nao sao repetidos)."""
    erros, vistos, boas = [], set(), []
    for numero, c in linhas:
        problemas = []
        ident = c["id_mancha"]
        if ident not in ids:
            qual = f" {ident}" if _ID.fullmatch(ident) else ""
            junto = " (linha inteira numa coluna só?)" if re.search("[,;]", ident) else ""
            problemas.append(f"id_mancha{qual} não existe na proposta{junto}")
        elif ident in vistos:
            problemas.append(f"id_mancha {ident} repetido no arquivo")
        vistos.add(ident)
        situacao = c["situacao"].lower()
        if situacao not in pe.SITUACOES:
            problemas.append(f"situação inválida (use {', '.join(pe.SITUACOES)})")
        if situacao == pe.RECUSADA and c["motivo"].lower() in ("", "outro", "outro:"):
            problemas.append("recusa sem motivo (em 'outro', escreva 'outro: ...')")
        for campo in ("responsavel", "motivo"):
            if len(c[campo]) > MAX_TEXTO:
                problemas.append(f"{campo} com mais de {MAX_TEXTO} caracteres")
            for nome, padrao in _PESSOAIS:
                if padrao.search(c[campo]):
                    problemas.append(f"{campo} parece conter {nome}; retire antes de importar")
                    break
        modo = c["modo_decisao"].lower()
        if modo and modo not in pe.MODOS_DECISAO:
            problemas.append(f"modo_decisao inválido (use {', '.join(pe.MODOS_DECISAO)})")
        quando = _data_iso(c["decidido_em"]) if c["decidido_em"] else ""
        if quando is None:
            problemas.append("decidido_em não é uma data (use AAAA-MM-DDTHH:MM:SS)")
        erros += [f"linha {numero}: {p}" for p in problemas]
        boas.append({**c, "situacao": situacao, "modo_decisao": modo, "decidido_em": quando})
    if erros:
        resto = f"\n(e mais {len(erros) - 20})" if len(erros) > 20 else ""
        raise ValueError(
            "Importação cancelada, nada foi alterado:\n" + "\n".join(erros[:20]) + resto
        )
    return boas


def importar_decisoes(pasta: Path, csv: Path, reabrir: bool = False) -> dict:  # noqa: A002
    """Valida o CSV, grava as decisoes em `proposta.gpkg` e acrescenta ao log.

    Linha `pendente` de mancha ja decidida cancela tudo, salvo com `reabrir`: uma planilha
    antiga traz todas como pendentes e desfaria as decisoes sem ninguem notar.
    """
    pasta = Path(pasta)
    proposta = pe.ler_proposta(pasta)
    linhas = _validar(_ler_csv(csv), set(proposta["id_mancha"]))
    posicao = {i: n for n, i in enumerate(proposta["id_mancha"])}
    nova = proposta.copy()
    agora = pe.agora_iso()
    registro, reabertas = [], []
    antigas_em_lote = 0  # a pagina nao deixa; um CSV feito a mao deixa

    def _atual(n: int, coluna: str) -> str:
        v = proposta[coluna].iat[n]
        return "" if v is None or pd.isna(v) else str(v)

    for c in linhas:
        n = posicao[c["id_mancha"]]
        antes = _atual(n, "situacao")
        if c["situacao"] == pe.PENDENTE:
            if antes == pe.PENDENTE:
                continue
            reabertas.append(c["id_mancha"])
            valores = dict.fromkeys(pe.COLUNAS_DECISAO)
            valores["situacao"] = pe.PENDENTE
        else:
            motivo = c["motivo"] if c["situacao"] == pe.RECUSADA else ""
            igual = (
                antes == c["situacao"]
                and _atual(n, "motivo") == motivo
                and _atual(n, "responsavel") == c["responsavel"]
                and c["decidido_em"] in ("", _atual(n, "decidido_em"))
            )
            if igual:
                continue
            valores = {
                "situacao": c["situacao"],
                "decidido_em": c["decidido_em"] or agora,
                "responsavel": c["responsavel"] or None,
                "motivo": motivo or None,
                "modo_decisao": c["modo_decisao"] or "individual",
            }
            antigas_em_lote += (
                c["situacao"] == pe.ACEITA
                and valores["modo_decisao"] == "lote"
                and "pode_ter_voltado" in _atual(n, "a_conferir")
            )
        for coluna, valor in valores.items():
            nova.iat[n, nova.columns.get_loc(coluna)] = valor
        registro.append(
            (
                agora,
                c["id_mancha"],
                antes,
                c["situacao"],
                valores["motivo"],
                c["responsavel"],
                valores["decidido_em"],
                valores["modo_decisao"],
            )  # fmt: skip
        )

    if reabertas and not reabrir:
        quais = ", ".join(reabertas[:5]) + (" ..." if len(reabertas) > 5 else "")
        raise ValueError(
            f"Importação cancelada, nada foi alterado: {len(reabertas)} mancha(s) já decidida(s) "
            f"voltariam a pendente ({quais}). Se o arquivo é antigo, gere a página de novo e use "
            "o novo. Se é isso mesmo que você quer, repita com --reabrir."
        )
    log = pasta / pe.ARQ_DECISOES_LOG
    if registro:
        texto = _texto_csv(CABECALHO_LOG, registro)
        if log.exists():
            anterior = log.read_bytes().decode("utf-8-sig")
            texto = anterior + texto.split("\r\n", 1)[1]
        pe.gravar_proposta(nova, pasta)
        try:
            pe.gravar_texto_atomico(log, "\ufeff" + texto)
        except (OSError, ValueError):
            pe.gravar_proposta(proposta, pasta)  # sem log, a decisao nao fica
            raise
    contagem = nova["situacao"].value_counts()
    return {
        "linhas": len(linhas),
        "alteradas": len(registro),
        "reabertas": len(reabertas),
        "antigas_em_lote": antigas_em_lote,
        "aceitas": int(contagem.get(pe.ACEITA, 0)),
        "recusadas": int(contagem.get(pe.RECUSADA, 0)),
        "pendentes": int(contagem.get(pe.PENDENTE, 0)),
        "log": log,
    }


# --- imagens ----------------------------------------------------------------------------


def _periodo(tif: Path) -> tuple[str, date | None]:
    """Periodo real do mosaico, lido do JSON ao lado dele: (texto, data final)."""
    nomes = [tif.with_suffix(".json"), tif.with_name(tif.stem.replace("rgb", "mosaico") + ".json")]
    for arq in nomes:
        try:
            ini, fim = json.loads(arq.read_text(encoding="utf-8"))["periodo"]
            d0, d1 = date.fromisoformat(str(ini)[:10]), date.fromisoformat(str(fim)[:10])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        return f"{d0:%d/%m/%Y} a {d1:%d/%m/%Y}", d1
    return "período não informado", None


def _achar_imagens(pasta_atual: Path) -> dict | None:
    """Par de rasters antes/depois: cor natural se houver, senao mosaicos em falsa cor."""
    for prefixo, falsa in (("rgb", False), ("mosaico", True)):
        antes, depois = pasta_atual / f"{prefixo}_base.tif", pasta_atual / f"{prefixo}_final.tif"
        if antes.exists() and depois.exists():
            return {"antes": antes, "depois": depois, "falsa_cor": falsa}
    return None


def _janela(geom) -> tuple[float, float, float]:
    """(esquerda, topo, lado) de uma janela quadrada: caixa da mancha + 30%, minimo 600 m."""
    x0, y0, x1, y1 = geom.bounds
    lado = max(max(x1 - x0, y1 - y0) * MARGEM, JANELA_MIN_M)
    return (x0 + x1 - lado) / 2, (y0 + y1 + lado) / 2, lado


def _jpeg(src, esq: float, topo: float, lado: float, falsa_cor: bool) -> str | None:
    """Recorte lido por janela, como data URI JPEG; None se a area nao tem imagem."""
    jan = from_bounds(esq, topo - lado, esq + lado, topo, src.transform)
    jan = jan.round_offsets().round_lengths()
    nativo = max(int(jan.width), int(jan.height), 1)
    lido = min(nativo, LADO_PX)
    dados = src.read(
        window=jan, boundless=True, fill_value=0, out_shape=(src.count, lido, lido),
        resampling=Resampling.average if nativo > LADO_PX else Resampling.nearest,
    )  # fmt: skip
    if not dados.any():
        return None
    rgb = (_para_rgb(dados, falsa_cor) * 255).round().astype(np.uint8)
    img = Image.fromarray(rgb, "RGB")
    if lido < LADO_PX:
        img = img.resize((LADO_PX, LADO_PX), Image.Resampling.BICUBIC)
    saida = io.BytesIO()
    img.save(saida, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(saida.getvalue()).decode("ascii")


def _contorno(geom, esq: float, topo: float, lado: float) -> str:
    """Caminho SVG (0 a 1000) dos aneis da mancha dentro da janela."""
    partes = getattr(geom, "geoms", [geom])
    trechos = []
    for poligono in partes:
        for anel in (poligono.exterior, *poligono.interiors):
            xy = np.asarray(anel.coords)[:, :2]
            px = np.round((xy[:, 0] - esq) / lado * 1000, 1)
            py = np.round((topo - xy[:, 1]) / lado * 1000, 1)
            trechos.append(
                "M" + "L".join(f"{a:g} {b:g}" for a, b in zip(px, py, strict=True)) + "Z"
            )
    return "".join(trechos)


def _lista_datas(datas: list[date]) -> str:
    """ "02/07/2024", ou "02/07/2024 e 12/07/2024" quando mais de uma cena entrou."""
    br = [f"{d:%d/%m/%Y}" for d in datas]
    return br[0] if len(br) == 1 else ", ".join(br[:-1]) + " e " + br[-1]


def _recorte_pronto(pasta: Path, ident: str, epoca: str, geom_crs) -> dict | None:
    """Recorte de uma mancha baixado por `scripts/imagens_ponte.py`, se houver e estiver inteiro.

    `geom_crs(epsg)` devolve a geometria da mancha na projecao do recorte.
    """
    try:
        registro = json.loads((pasta / f"{ident}.json").read_text(encoding="utf-8"))
        feito = registro[epoca]
        esq, topo, lado = (float(v) for v in registro["janela"])
        datas = sorted(date.fromisoformat(d) for d in feito["datas"])
        with rasterio.open(pasta / Path(feito["arquivo"]).name) as src:
            uri = _jpeg(src, esq, topo, lado, False)
        nuvem = float(feito.get("pct_nuvem", 0))
        caminho = _contorno(geom_crs(int(registro["epsg"])), esq, topo, lado)
    except (OSError, ValueError, KeyError, TypeError, IndexError):  # RasterioIOError e OSError
        return None
    if not uri or not datas:
        return None
    return {
        "uri": uri, "caminho": caminho, "periodo": _lista_datas(datas), "fim": datas[-1],
        "lado": lado, "nuvem": nuvem,
    }  # fmt: skip


# --- pagina -----------------------------------------------------------------------------


def _numero(v: float, casas: int = 1) -> str:
    return f"{v:,.{casas}f}".replace(",", "#").replace(".", ",").replace("#", ".")


def _data_br(v) -> str:
    try:
        return f"{date.fromisoformat(str(v)[:10]):%d/%m/%Y}"
    except ValueError:
        return str(v)


def _tem(v) -> bool:
    return v is not None and not pd.isna(v) and str(v) != ""


def _datas_evidencia(p) -> list[date]:
    """Datas das fontes oficiais; sem elas, o fim da janela do radar."""

    def _datas(*valores):
        saida = []
        for v in valores:
            try:
                saida.append(date.fromisoformat(str(v)[:10]))
            except ValueError:
                continue
        return saida

    return _datas(p.prodes_data_imagem, p.deter_data_inicio) or _datas(p.radar_fim)


def _posterior(p, fim: date) -> bool:
    """A primeira evidencia da perda e de depois do fim da imagem?

    Vale a data mais antiga entre a imagem do PRODES e o primeiro alerta do DETER; so com
    radar, o fim da janela de deteccao.
    """

    datas = _datas_evidencia(p)
    return min(datas) > fim if datas else int(p.ano) > pe.ano_ciclo(fim)


def _antes_posterior(p, fim: date) -> bool:
    """A imagem "antes" (que termina em `fim`) pode ser posterior à perda?

    Vale a primeira evidência da perda (imagem do PRODES, alerta do DETER ou, só com radar,
    o fim da janela); sem data nenhuma, o ano da perda.
    """
    datas = _datas_evidencia(p)
    return min(datas) <= fim if datas else int(p.ano) < pe.ano_ciclo(fim)


def _pergunta_html(tem_antes: bool, tem_depois: bool, duas: bool) -> str:
    """A pergunta do cartão: o que há hoje dentro do contorno, e não "mudou?"."""
    if tem_depois:
        pergunta = "Na imagem mais recente, a vegetação natural sumiu dentro do contorno?"
    else:
        falta = "Falta a imagem mais recente." if tem_antes else "Sem imagem aqui."
        pergunta = (
            f"{falta} A vegetação natural sumiu dentro do contorno? "
            "Confira em outra fonte antes de decidir."
        )
    nota = ""
    if duas:
        nota = (
            '<span class="duas">As duas imagens podem ser posteriores à perda. Se a área está '
            "aberta nas duas, a perda se confirma.</span>"
        )
    como = "<span>Sim: aceitar. Não: recusar.</span>"
    return f'<p class="pergunta"><b>{pergunta}</b> {como}{nota}</p>'


def _fontes_html(p) -> str:
    itens = []
    fontes = str(p.fontes or p.fonte_principal).split("+")
    for f in fontes:
        if f == pe.FONTE_PRODES:
            texto = f"ano {int(p.prodes_ano)}" if _tem(p.prodes_ano) else "sem ano"
            if _tem(p.prodes_data_imagem):
                texto += f", imagem de {_data_br(p.prodes_data_imagem)}"
        elif f == pe.FONTE_DETER:
            datas = [_data_br(d) for d in (p.deter_data_inicio, p.deter_data_fim) if _tem(d)]
            texto = " a ".join(dict.fromkeys(datas)) if datas else "sem data"
        else:
            epoca = str(p.radar_epoca) if _tem(p.radar_epoca) else ""
            varias = " e " in epoca
            texto = f"indício nas épocas {epoca}" if varias else f"época {epoca}"
            if not epoca:
                texto = "sem época"
            if _tem(p.radar_inicio) and _tem(p.radar_fim):
                rotulo = "primeira janela comparada" if varias else "janela comparada"
                texto += f"; {rotulo}: {_data_br(p.radar_inicio)} a {_data_br(p.radar_fim)}"
        itens.append(f"<dt>{escape(NOMES_FONTE.get(f, f))}</dt><dd>{escape(texto)}</dd>")
    return "<dl>" + "".join(itens) + "</dl>"


def _figura(rotulo: str, periodo: str, uri: str | None, caminho: str, nota: str) -> str:
    if uri:
        miolo = (
            f'<img src="{uri}" alt="Imagem {rotulo.lower()}" loading="lazy">'
            '<svg viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true">'
            f'<path class="halo" d="{caminho}"/><path class="linha" d="{caminho}"/></svg>'
        )
    else:
        miolo = '<p class="sem">sem imagem</p>'
    aviso = f'<span class="nota">{escape(nota)}</span>' if nota else ""
    return (
        f"<figure><figcaption><b>{rotulo}</b> <span>{escape(periodo)}</span></figcaption>"
        f'<div class="quadro">{miolo}</div>{aviso}</figure>'
    )


def _cartao(
    p, n: int, total: int, figuras: str, escala: str, tem: tuple, antes_posterior: bool
) -> str:
    avisos = pe.lista_avisos(p.a_conferir)
    # a confirmação da recusa só faz sentido quando há as duas imagens para olhar
    duas = all(tem) and (antes_posterior or "pode_ter_voltado" in avisos)
    lista = "".join(f"<li>{escape(pe.AVISOS.get(a, a))}</li>" for a in avisos)
    bloco_avisos = f'<ul class="avisos">{lista}</ul>' if lista else ""
    motivo = p.motivo if _tem(p.motivo) else ""
    quando = p.decidido_em if _tem(p.decidido_em) else ""
    modo = p.modo_decisao if _tem(p.modo_decisao) else ""
    motivos = "".join(
        f'<button type="button" class="motivo" data-motivo="{k}">'
        f"<kbd>{i}</kbd> {escape(v)}</button>"
        for i, (k, v) in enumerate(pe.MOTIVOS.items(), start=1)
    )
    ident = escape(p.id_mancha)
    return f"""<article class="cartao" tabindex="-1" data-id="{ident}" data-ha="{p.area_ha:.4f}"
 data-fonte="{escape(p.fonte_principal)}" data-voltou="{int("pode_ter_voltado" in avisos)}"
 data-duas="{int(duas)}"
 data-situacao="{escape(p.situacao)}" data-motivo="{escape(motivo)}"
 data-quando="{escape(quando)}" data-modo="{escape(modo)}" aria-label="Mancha {ident}">
<header><span class="ordem">{n} de {total}</span><span class="ha">{_numero(p.area_ha)} ha</span>
<span class="fontes">{escape(str(p.fontes).replace("RADAR", "Radar").replace("+", " + "))}</span>
<code>{ident}</code><span class="selo"></span></header>
{_pergunta_html(*tem, duas)}
<div class="corpo"><div class="imagens">{figuras}</div>
<div class="painel">{_fontes_html(p)}{bloco_avisos}
<div class="acoes"><button type="button" class="aceitar">Aceitar <kbd>A</kbd></button>
<button type="button" class="recusar">Recusar <kbd>R</kbd></button>
<button type="button" class="limpar">Limpar <kbd>L</kbd></button></div>
<div class="motivos" hidden><p>Motivo da recusa</p>{motivos}
<span class="outro" hidden><input type="text" maxlength="{MAX_TEXTO - 7}"
 placeholder="Descreva em poucas palavras" aria-label="Outro motivo">
<button type="button" class="confirmar">Confirmar</button></span></div>
<div class="confirma" hidden><p>Antes de recusar: o que há dentro do contorno nas imagens?</p>
<button type="button" class="aberta">A área está aberta nas duas (aceitar) <kbd>A</kbd></button>
<button type="button" class="com-vegetacao">Há vegetação nas duas (recusar) <kbd>V</kbd></button>
<button type="button" class="voltar">Voltar <kbd>Esc</kbd></button></div>
<p class="decisao" aria-live="polite"></p><p class="escala">{escape(escala)}</p>
</div></div></article>"""


def _rodape(ponte: dict, anos: list[int], com_imagem: bool) -> str:
    linhas = ["PRODES e DETER: INPE/TerraBrasilis, licença CC BY-SA 4.0."]
    if com_imagem:
        quais = f" ({' e '.join(map(str, anos))})" if anos else ""
        linhas.append(f"Imagens: contém dados Copernicus Sentinel modificados{quais}.")
    else:
        linhas.append("Radar: contém dados Copernicus Sentinel modificados.")
    fonte = ponte.get("fonte") or "não informada"
    licenca = ponte.get("licenca") or "não encontrada"
    linhas.append(f"Base de referência: {fonte} (licença: {licenca}).")
    return escape(" ".join(linhas))


def _config_ponte(cfg, ponte: dict | None) -> dict:
    if ponte is not None:
        return ponte
    arquivo = Path(cfg.raiz) / "config" / f"{cfg.slug}.yaml"
    return pe.ler_config_ponte(arquivo, raiz=cfg.raiz) if arquivo.exists() else {}


def _selecionar(proposta, fonte, situacao, ids, limite) -> gpd.GeoDataFrame:
    sel = proposta
    if fonte:
        fonte = str(fonte).upper()
        if fonte not in pe.FONTES:
            raise ValueError(f"Fonte desconhecida; use uma de: {', '.join(pe.FONTES)}.")
        sel = sel[sel["fonte_principal"] == fonte]
    if situacao:
        if situacao not in pe.SITUACOES:
            raise ValueError(f"Situação inválida; use uma de: {', '.join(pe.SITUACOES)}.")
        sel = sel[sel["situacao"] == situacao]
    if ids:
        ids = [i.strip() for i in ids.split(",")] if isinstance(ids, str) else list(ids)
        faltam = set(ids) - set(proposta["id_mancha"])
        if faltam:
            raise ValueError(f"{len(faltam)} id(s) pedido(s) não existem na proposta.")
        sel = sel[sel["id_mancha"].isin(ids)]
    sel = sel.sort_values(["area_ha", "id_mancha"], ascending=[False, True], kind="stable")
    limite = LIMITE_PADRAO if limite is None else int(limite)
    if limite < 1:
        raise ValueError("O limite de manchas por página precisa ser 1 ou mais.")
    return sel.head(limite)


def gerar_pagina(cfg, pasta: Path, **opcoes) -> Path:
    """Grava `revisao.html` e `decisoes_modelo.csv` e devolve o caminho da pagina.

    Opcoes: limite (100; as maiores primeiro), fonte, situacao, ids (lista ou texto com
    virgulas), titulo, imagens (pasta com os rasters; padrao saidas\\<area>\\atual) e ponte
    (secao base_referencia ja lida; sem ela, le o YAML da area).
    """
    aceitas = {"limite", "fonte", "situacao", "ids", "titulo", "imagens", "ponte"}
    if set(opcoes) - aceitas:
        raise ValueError(f"Opção desconhecida: {', '.join(sorted(set(opcoes) - aceitas))}")
    pasta = Path(pasta)
    proposta = pe.ler_proposta(pasta)
    sel = _selecionar(
        proposta,
        opcoes.get("fonte"),
        opcoes.get("situacao"),
        opcoes.get("ids"),
        opcoes.get("limite"),
    )
    pagina = montar_pagina(
        cfg, pasta, proposta, sel, ponte=opcoes.get("ponte"), titulo=opcoes.get("titulo"),
        imagens=opcoes.get("imagens"),
    )  # fmt: skip
    modelo = _texto_csv(
        pe.CABECALHO_CSV,
        [[getattr(p, c) for c in pe.CABECALHO_CSV] for p in sel.itertuples()],
        ";",  # abre em colunas na planilha em portugues
    )
    pe.gravar_texto_atomico(pasta / pe.ARQ_DECISOES_MODELO, "\ufeff" + modelo)
    return pe.gravar_texto_atomico(pasta / pe.ARQ_REVISAO, pagina)


def montar_pagina(
    cfg, pasta: Path, proposta, sel, *, ponte=None, titulo=None, imagens=None, servidor=None
) -> str:
    """HTML da revisão com as manchas de `sel`, na ordem recebida; não grava nada.

    `proposta` é a proposta inteira (para os totais). `servidor` é None na página local; com
    `inovacar ponte servir`, um dicionário {analista, nota, script}: as decisões vão para o
    servidor em vez de ficar no navegador, e não há exportação.
    """
    pasta = Path(pasta)
    ponte = _config_ponte(cfg, ponte)
    imagens = _achar_imagens(Path(imagens or cfg.saida("atual")))
    periodos = {}
    recortes = None if imagens else pasta / DIR_RECORTES  # mosaico, se houver, vale mais
    anos_recortes: set[int] = set()
    if imagens:
        periodos = {k: _periodo(imagens[k]) for k in ("antes", "depois")}

    cartoes = []
    abertos = {k: rasterio.open(imagens[k]) for k in ("antes", "depois")} if imagens else {}
    try:
        geoms = {}
        for k, src in abertos.items():
            geoms[k] = list(sel.geometry.to_crs(src.crs))
        for n, p in enumerate(sel.itertuples(), start=1):
            figuras, escala, tem, antes_posterior = [], "", [], False
            for k, rotulo in (("antes", "Antes"), ("depois", "Depois")):
                uri, caminho, periodo, nota = None, "", "sem imagem", ""
                if abertos:
                    geom = geoms[k][n - 1]
                    esq, topo, lado = _janela(geom)
                    uri = _jpeg(abertos[k], esq, topo, lado, imagens["falsa_cor"])
                    caminho = _contorno(geom, esq, topo, lado)
                    periodo, fim = periodos[k]
                    escala = f"Cada imagem cobre {_numero(lado / 1000, 2)} km de lado."
                    if k == "antes" and fim and int(p.ano) <= fim.year:
                        nota = "A perda pode ser anterior a esta imagem."
                    elif k == "depois" and fim and _posterior(p, fim):
                        nota = "A perda pode ser posterior a esta imagem."
                elif recortes.is_dir():
                    feito = _recorte_pronto(
                        recortes, p.id_mancha, k,
                        lambda epsg, i=n - 1: sel.geometry.iloc[[i]].to_crs(epsg).iloc[0],
                    )  # fmt: skip
                    if feito:
                        uri, caminho, periodo = feito["uri"], feito["caminho"], feito["periodo"]
                        fim = feito["fim"]
                        anos_recortes.add(fim.year)
                        escala = f"Cada imagem cobre {_numero(feito['lado'] / 1000, 2)} km de lado."
                        if k == "antes" and int(p.ano) <= fim.year:
                            nota = "A perda pode ser anterior a esta imagem."
                        elif k == "depois" and _posterior(p, fim):
                            nota = "A perda pode ser posterior a esta imagem."
                        if feito["nuvem"] > 10:
                            nota = f"{nota} Parte da imagem tem nuvem.".strip()
                tem.append(bool(uri))
                if k == "antes" and uri and fim:
                    antes_posterior = _antes_posterior(p, fim)
                figuras.append(_figura(rotulo, periodo, uri, caminho, nota))
            cartoes.append(
                _cartao(p, n, len(sel), "".join(figuras), escala, tuple(tem), antes_posterior)
            )
    finally:
        for src in abertos.values():
            src.close()

    # estado de TODA a proposta: a pagina precisa dele para as decisoes feitas em outras paginas
    todas = [
        [i, s, q, m, round(float(h), 4)]
        for i, s, q, m, h in zip(
            proposta["id_mancha"],
            proposta["situacao"],
            proposta["decidido_em"].fillna(""),
            proposta["motivo"].fillna(""),
            proposta["area_ha"].fillna(0),
            strict=True,
        )
    ]
    # a chave depende so da pasta: paginas diferentes e a pagina gerada apos importar a mantem
    chave = hashlib.sha256(str(pasta.resolve()).lower().encode()).hexdigest()[:20]

    titulo = titulo or f"Indícios de perda de vegetação: {cfg.nome}"
    anos = sorted({fim.year for _, fim in periodos.values() if fim} | anos_recortes)
    recorte = ""
    if len(sel) < len(proposta):
        recorte = (
            f"Esta página traz {len(sel)} das {len(proposta)} manchas (as maiores primeiro). "
            "Os totais e a exportação valem para a proposta inteira."
        )
    if servidor:
        recorte = servidor["nota"]
    if imagens and imagens["falsa_cor"]:
        recorte += " Imagens em falsa cor."
    contadores = "".join(
        f'<div class="total {s}" data-s="{s}"><span>{nome}</span><b></b><small></small></div>'
        for s, nome in (
            (pe.PENDENTE, "Pendentes"),
            (pe.ACEITA, "Aceitas"),
            (pe.RECUSADA, "Recusadas"),
        )  # fmt: skip
    )
    opcoes_fonte = "".join(
        f'<option value="{f}">{NOMES_FONTE[f]}</option>'
        for f in pe.FONTES
        if f in set(sel["fonte_principal"])
    )
    opcoes_situacao = "".join(
        f'<option value="{s}">{NOMES_SITUACAO[s]}</option>' for s in pe.SITUACOES
    )
    vazio = "Nenhuma mancha neste recorte."
    if servidor:
        vazio = "Você não tem manchas reservadas agora. Use o botão Pegar mais."
    corpo = "".join(cartoes) or f'<p class="vazio">{vazio}</p>'
    rodape = _rodape(ponte, anos, bool(imagens or anos_recortes))
    csp = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'"
    atributos, script, css = "", "", _CSS
    responsavel = (
        f'<label class="resp">Responsável <input id="responsavel" type="text" '
        f'maxlength="{MAX_TEXTO}"\n placeholder="apelido ou setor (sem nome nem CPF)"></label>'
    )
    saida_dados = '<button type="button" id="exportar">Exportar decisões (CSV)</button>'
    if servidor:
        csp += "; connect-src 'self'"
        nome = escape(servidor["analista"])
        atributos = f' data-servidor="1" data-analista="{nome}"'
        responsavel = (
            f'<span class="quem">Analista: <b>{nome}</b></span>'
            f'<input id="responsavel" type="hidden" value="{nome}">'
        )
        saida_dados = (
            '<button type="button" id="mais">Pegar mais</button>'
            '<a href="painel">Painel</a> <a href="./">Trocar de analista</a>'
            '<span id="estado-servidor" role="status">Cada decisão é gravada no servidor.</span>'
        )
        script = f"<script>{servidor['script']}</script>"
        css += servidor["css"]
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy"
 content="{csp}">
<title>{escape(titulo)}</title><style>{css}</style></head>
<body data-chave="{chave}"{atributos}>
<div class="topo">
<div class="linha1"><div class="titulo"><h1>{escape(titulo)}</h1>
<p>Proposta de atualização do mapa de vegetação, para conferência. {escape(recorte)}</p></div>
<div class="totais">{contadores}</div></div>
<div class="linha2">
<label>Fonte principal <select id="f-fonte">
<option value="">Todas</option>{opcoes_fonte}</select></label>
<label>Situação <select id="f-situacao">
<option value="">Todas</option>{opcoes_situacao}</select></label>
{responsavel}
<label class="marca"><input id="ver-contorno" type="checkbox" checked> Contorno <kbd>C</kbd></label>
<button type="button" id="lote">Aceitar as pendentes deste filtro</button>
{saida_dados}
</div>
<p class="ajuda"><span class="dicas"><kbd>J</kbd>/<kbd>K</kbd> próxima e anterior,
<kbd>A</kbd> aceitar, <kbd>R</kbd> recusar e <kbd>1</kbd> a <kbd>{len(pe.MOTIVOS)}</kbd> para o
motivo, <kbd>L</kbd> limpar. As teclas valem para o cartão destacado.</span><span
 id="pendencias"></span>
<span id="recado" role="status"></span></p>
</div>
<div id="proposta" hidden data-todas="{escape(json.dumps(todas, separators=(",", ":")))}"></div>
<main>{corpo}</main>
<footer><p><b>{escape(RODAPE)}</b></p><p>{rodape}</p></footer>
<script>{_JS}</script>{script}
</body></html>
"""


_CSS = """
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;background:#eceee9;color:#161a17;font:16px/1.4 "Segoe UI",system-ui,sans-serif}
.topo{position:sticky;top:0;z-index:5;background:#fff;border-bottom:2px solid #2f4a39;
 padding:10px 24px 6px}
.linha1{display:flex;gap:20px;align-items:center;justify-content:space-between;flex-wrap:wrap}
.titulo{flex:1 1 380px}
h1{font-size:22px;margin:0}
.titulo p{margin:2px 0 0;color:#444c46;font-size:14px}
.totais{display:flex;gap:10px}
.total{border:1px solid #c3c9c2;border-left:7px solid #6b736d;border-radius:6px;padding:3px 14px;
 min-width:148px;display:grid;grid-template-columns:auto auto;column-gap:10px;align-items:baseline}
.total span{grid-column:1/3;font-size:13px;color:#444c46}
.total b{font-size:24px}
.total small{font-size:14px;color:#333}
.total.aceita{border-left-color:#1b6b3a}
.total.recusada{border-left-color:#9b2c2c}
.linha2{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;margin-top:8px}
label{font-size:14px;display:flex;align-items:center;gap:6px}
select,input[type=text]{font:inherit;padding:6px 8px;border:1px solid #737b75;border-radius:5px;
 background:#fff;color:inherit}
.resp{flex:1 1 260px}
.resp input{flex:1;min-width:0}
.marca input{width:18px;height:18px}
button{font:inherit;font-weight:600;border:2px solid #2f4a39;background:#fff;color:#1d3527;
 border-radius:6px;padding:7px 14px;cursor:pointer}
button:hover{filter:brightness(.93)}
button:focus-visible,select:focus-visible,input:focus-visible{outline:3px solid #0b62d6;
 outline-offset:2px}
#exportar{background:#1d3527;color:#fff}
.ajuda{margin:5px 0 0;font-size:13px;color:#444c46}
.quem{font-size:14px}
#estado-servidor{font-size:14px;font-weight:700;color:#14522c}
#estado-servidor.ruim{color:#9b2c2c}
#recado,#pendencias{margin-left:14px;font-weight:700;color:#8a3b00}
#pendencias{color:#0a4a9e}
kbd{font:600 12px Consolas,monospace;border:1px solid currentColor;border-radius:4px;
 padding:0 5px;opacity:.85}
main{max-width:1560px;margin:0 auto;padding:14px 24px}
.cartao{background:#fff;border:1px solid #c3c9c2;border-left:9px solid #8b938d;border-radius:8px;
 margin-bottom:18px;padding:10px 16px 14px;scroll-margin-top:var(--topo,180px)}
.cartao.atual{box-shadow:0 0 0 4px #0b62d6}
.cartao.atual header{background:#dceaff;border-radius:4px}
.cartao.atual .ordem::before{content:"Atual: ";font-weight:700;color:#0a4a9e}
.cartao:focus{outline:none}
.cartao[data-situacao=aceita]{border-left-color:#1b6b3a}
.cartao[data-situacao=recusada]{border-left-color:#9b2c2c}
.cartao header{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:baseline;margin-bottom:6px}
.ordem{color:#444c46;font-size:14px}
.ha{font-size:24px;font-weight:700}
.fontes{font-weight:600}
code{font-size:13px;color:#444c46}
.selo{margin-left:auto;font-weight:700;padding:2px 14px;border-radius:20px;background:#e3e6e2}
.cartao[data-situacao=aceita] .selo{background:#1b6b3a;color:#fff}
.cartao[data-situacao=recusada] .selo{background:#9b2c2c;color:#fff}
.corpo{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:18px}
.imagens{display:flex;gap:12px;justify-content:center;align-items:flex-start}
figure{margin:0;flex:1 1 0;min-width:0;
 max-width:max(300px,calc(100vh - var(--topo,180px) - 100px))}
figcaption{font-size:15px;margin-bottom:4px}
figcaption span{color:#444c46;font-size:13px}
.quadro{position:relative;aspect-ratio:1;background:#d5d8d3;border-radius:4px;overflow:hidden}
.quadro img,.quadro svg{position:absolute;inset:0;width:100%;height:100%}
path{fill:none;vector-effect:non-scaling-stroke;stroke-linejoin:round}
.halo{stroke:#000;stroke-width:5px;opacity:.75}
.linha{stroke:#ffe600;stroke-width:2.5px}
body.sem-contorno .quadro svg{display:none}
.sem{position:absolute;inset:0;display:grid;place-items:center;margin:0;color:#333;font-size:18px}
.nota{display:block;font-size:13px;color:#7a3500;font-weight:600;margin-top:3px}
dl{display:grid;grid-template-columns:auto 1fr;gap:3px 10px;margin:0 0 8px;font-size:14px}
dt{font-weight:700}
dd{margin:0}
.avisos{margin:0 0 10px;padding:7px 10px 7px 26px;background:#fff1c9;border:1px solid #b98900;
 border-radius:6px;font-size:14px}
.acoes{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.acoes button{padding:12px 8px;font-size:18px}
.aceitar{border-color:#1b6b3a;color:#14522c}
.recusar{border-color:#9b2c2c;color:#852424}
.limpar{grid-column:1/3;font-size:14px!important;padding:5px!important;border-color:#8b938d;
 color:#333}
.cartao[data-situacao=aceita] .aceitar{background:#1b6b3a;color:#fff}
.cartao[data-situacao=recusada] .recusar{background:#9b2c2c;color:#fff}
.motivos{margin-top:8px;display:flex;flex-direction:column;gap:5px}
.motivos p{margin:0;font-weight:700;font-size:14px}
.motivo{text-align:left;font-weight:500;padding:5px 10px;border-width:1px}
.motivo.escolhido{background:#9b2c2c;color:#fff;border-color:#9b2c2c}
.outro{display:flex;gap:6px}
.outro input{flex:1;min-width:0}
.pergunta{margin:0 0 8px;font-size:17px}
.pergunta span{font-size:14px;color:#444c46}
.pergunta .duas{display:block;margin-top:4px;padding:6px 10px;background:#dceaff;
 border:1px solid #0a4a9e;border-radius:6px;color:#08336b;font-weight:600}
.confirma{margin-top:8px;display:flex;flex-direction:column;gap:6px;padding:8px 10px;
 border:2px solid #0a4a9e;border-radius:6px;background:#dceaff}
.confirma p{margin:0;font-weight:700;font-size:14px}
.confirma .aberta{border-color:#1b6b3a;color:#14522c}
.confirma .com-vegetacao{border-color:#9b2c2c;color:#852424}
.confirma .voltar{border-width:1px;border-color:#8b938d;color:#333;font-weight:500}
.decisao{margin:8px 0 0;font-size:14px;font-weight:600}
.escala{margin:6px 0 0;font-size:13px;color:#444c46}
footer{max-width:1560px;margin:0 auto;padding:6px 24px 30px;font-size:14px;color:#333}
.vazio{font-size:18px}
@media (max-width:1500px),(max-height:850px){
 .topo{padding:6px 16px 4px}h1{font-size:19px}.titulo p{font-size:13px}.total b{font-size:20px}
 .total{min-width:130px}button{padding:5px 11px}.linha2{margin-top:5px}
 main{padding:10px 16px}.corpo{grid-template-columns:minmax(0,1fr) 300px;gap:12px}
 .acoes button{padding:8px 6px;font-size:17px}.motivo{padding:2px 9px;font-size:14px}}
@media (max-width:1000px){.corpo{grid-template-columns:1fr}.topo{position:static}}
@media (max-width:560px){.totais{width:100%;gap:6px}
 .total{flex:1 1 0;min-width:0;padding:3px 8px;grid-template-columns:minmax(0,1fr)}
 .total span{grid-column:auto}
 .topo{padding:6px 10px 4px}main{padding:8px}footer{padding:6px 10px 24px}
 .cartao{padding:8px 8px 12px;border-left-width:6px}
 .linha2{gap:8px}.linha2 label{flex:1 1 100%;min-width:0}
 .linha2 select{flex:1;min-width:0;min-height:44px}
 .resp input{min-height:44px}
 .linha2 button{flex:1 1 100%;min-height:48px}
 .linha2 .marca{min-height:44px}.marca input{width:24px;height:24px}
 kbd,.dicas{display:none}
 .imagens{flex-direction:column;align-items:center}
 figure{flex:none;width:100%;max-width:520px}
 .acoes button{min-height:56px;font-size:19px}
 .acoes .limpar{min-height:44px}
 .motivo,.confirma button,.outro button,.outro input{min-height:48px;font-size:16px}
 code{overflow-wrap:anywhere}}
"""

# Sem nenhum dado aqui: a pagina le tudo dos atributos data-* (ja escapados no HTML).
_JS = r"""
(function () {
"use strict";
var cartoes = Array.prototype.slice.call(document.querySelectorAll(".cartao"));
var SERVIDOR = document.body.dataset.servidor === "1";  // entao quem guarda e o servidor
var chave = "inovacar-ponte-" + document.body.dataset.chave;
var resp = document.getElementById("responsavel");
var recado = document.getElementById("recado");
var fFonte = document.getElementById("f-fonte");
var fSit = document.getElementById("f-situacao");
var NOMES = {pendente: "Pendente", aceita: "Aceita", recusada: "Recusada"};
var MOTIVOS = {};
var atual = null;

document.querySelectorAll(".motivo").forEach(function (b) {
  MOTIVOS[b.dataset.motivo] = b.textContent.replace(/^\s*\d+\s*/, "");
});
// proposta inteira: id -> [id, situacao, decidido_em, motivo, ha]
var TODAS = JSON.parse(document.getElementById("proposta").dataset.todas);
var PROP = {};
TODAS.forEach(function (p) { PROP[p[0]] = p; });
var naPagina = {};
cartoes.forEach(function (c) { naPagina[c.dataset.id] = true; });
// decisoes ainda nao importadas, de todas as paginas: id -> {s, m, q, mo, b, t}
var itens = {};

function ler() {
  if (SERVIDOR) { return null; }
  try {
    var d = JSON.parse(localStorage.getItem(chave) || "null");
    if (d && d.itens) { itens = d.itens; }
    return d;
  } catch (e) { return null; /* armazenamento bloqueado ou estragado */ }
}
function gravar() {
  if (SERVIDOR) { return; }
  try {
    localStorage.setItem(chave, JSON.stringify({resp: resp.value, itens: itens}));
  } catch (e) { /* segue sem guardar */ }
}
function assinatura(p) { return p[1] + "|" + p[2]; }
// a decisao guardada ainda vale diante do que a proposta diz hoje?
function vale(id, v) {
  var p = PROP[id];
  if (!p || !v || !NOMES[v.s]) { return false; }
  if (v.s === p[1] && v.m === p[3]) { return false; }          // ja gravada
  if (assinatura(p) === v.b) { return true; }                  // proposta nao mudou
  return !!p[2] && Date.parse(p[2]) < Date.parse(v.t);         // senao, so se for mais nova
}
function recuperar() {
  var d = ler();
  if (d) { resp.value = d.resp || ""; }
  Object.keys(itens).forEach(function (id) {
    if (!vale(id, itens[id])) { delete itens[id]; }
  });
  gravar();
  cartoes.forEach(function (c) {
    var v = itens[c.dataset.id];
    if (!v) { return; }
    c.dataset.situacao = v.s; c.dataset.motivo = v.m; c.dataset.quando = v.q;
    c.dataset.modo = v.mo;
  });
}
function pendencias() {
  if (SERVIDOR) { return; }
  var ids = Object.keys(itens);
  var fora = ids.filter(function (i) { return !naPagina[i]; }).length;
  var texto = "";
  if (ids.length) {
    texto = ids.length + " decisão(ões) ainda não importada(s)";
    if (fora) { texto += ", " + fora + " de manchas fora desta página"; }
    texto += ".";
  }
  document.getElementById("pendencias").textContent = texto;
}
function num(v) {
  return v.toLocaleString("pt-BR", {minimumFractionDigits: 1, maximumFractionDigits: 1});
}
function totais() {
  document.querySelectorAll(".total").forEach(function (t) {
    var n = 0, ha = 0;
    TODAS.forEach(function (p) {
      var s = itens[p[0]] ? itens[p[0]].s : p[1];
      if (s === t.dataset.s) { n += 1; ha += p[4]; }
    });
    t.querySelector("b").textContent = n;
    t.querySelector("small").textContent = num(ha) + " ha";
  });
}
function textoMotivo(m) {
  if (MOTIVOS[m]) { return MOTIVOS[m]; }
  return m.indexOf("outro:") === 0 ? "Outro: " + m.slice(6).trim() : m;
}
function pintar(c) {
  var s = c.dataset.situacao, m = c.dataset.motivo;
  c.querySelector(".selo").textContent = NOMES[s];
  var painel = c.querySelector(".motivos");
  painel.hidden = !(s === "recusada" || c.dataset.pedindo) || !!c.dataset.confirmando;
  c.querySelector(".confirma").hidden = !c.dataset.confirmando;
  painel.querySelectorAll(".motivo").forEach(function (b) {
    var k = b.dataset.motivo;
    b.classList.toggle("escolhido", s === "recusada" && (m === k || m.indexOf(k + ":") === 0));
  });
  var texto = "";
  if (s === "recusada") { texto = "Recusada. Motivo: " + textoMotivo(m); }
  if (s === "aceita") {
    texto = c.dataset.modo === "lote" ? "Aceita em lote." : "Aceita.";
  }
  if (c.dataset.pedindo) { texto = "Escolha o motivo para registrar a recusa."; }
  if (c.dataset.confirmando) { texto = "Nada foi mudado ainda: escolha uma das opções."; }
  c.querySelector(".decisao").textContent = texto;
}
function agora() {
  var d = new Date(), z = -d.getTimezoneOffset(), p = function (n) {
    return String(Math.floor(Math.abs(n))).padStart(2, "0");
  };
  return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + "T" +
    p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds()) +
    (z < 0 ? "-" : "+") + p(z / 60) + ":" + p(z % 60);
}
function decidir(c, situacao, motivo, modo) {
  c.dataset.situacao = situacao;
  c.dataset.motivo = motivo || "";
  c.dataset.quando = situacao === "pendente" ? "" : agora();
  c.dataset.modo = situacao === "pendente" ? "" : (modo || "individual");
  delete c.dataset.pedindo;
  delete c.dataset.confirmando;
  c.querySelector(".outro").hidden = true;
  recado.textContent = "";
  var id = c.dataset.id, p = PROP[id];
  ler();                                  // nao apaga o que outra pagina ou aba guardou
  if (situacao === p[1] && c.dataset.motivo === p[3]) {
    delete itens[id];                     // igual ao que a proposta ja diz
  } else {
    itens[id] = {s: situacao, m: c.dataset.motivo, q: c.dataset.quando, mo: c.dataset.modo,
                 b: assinatura(p), t: agora()};
  }
  gravar();
  pintar(c); totais(); pendencias();
  if (SERVIDOR) { c.dispatchEvent(new CustomEvent("inovacar-decidida", {bubbles: true})); }
}
// desiste do motivo ou da confirmacao, sem decidir nada
function desistir(c) {
  delete c.dataset.pedindo;
  delete c.dataset.confirmando;
  c.querySelector(".outro").hidden = true;
  pintar(c);
  marcar(c, false);
}
function pedirMotivo(c) {
  delete c.dataset.confirmando;
  c.dataset.pedindo = "1";
  pintar(c);
  marcar(c, false);
  c.querySelector(".motivos").scrollIntoView({block: "nearest"});
}
function escolherMotivo(c, k) {
  if (k === "outro") {
    c.dataset.pedindo = "1";
    pintar(c);
    c.querySelector(".outro").hidden = false;
    c.querySelector(".outro input").focus();
    return false;
  }
  if (k === "sem_mudanca_visivel" && c.dataset.duas === "1") {
    // as duas imagens podem ser posteriores a perda: "nao mudou" nao basta para recusar
    c.dataset.pedindo = "1";
    c.dataset.confirmando = "1";
    c.querySelector(".outro").hidden = true;
    pintar(c);
    marcar(c, false);
    c.querySelector(".confirma").scrollIntoView({block: "nearest"});
    return false;
  }
  decidir(c, "recusada", k);
  return true;
}
function confirmarOutro(c) {
  var campo = c.querySelector(".outro input"), t = campo.value.trim();
  if (!t) { campo.focus(); return; }
  decidir(c, "recusada", "outro: " + t);
  marcar(c, false);
}
function visiveis() { return cartoes.filter(function (c) { return !c.hidden; }); }
// parte do cartao que aparece na tela, abaixo do topo fixo (em pixels)
function faixa() {
  var t = document.querySelector(".topo");
  var fixo = getComputedStyle(t).position === "sticky";
  return [fixo ? Math.max(0, t.getBoundingClientRect().bottom) : 0, window.innerHeight];
}
function parte(c) {
  var f = faixa(), r = c.getBoundingClientRect();
  return Math.max(0, Math.min(r.bottom, f[1]) - Math.max(r.top, f[0]));
}
// visto: aparece pelo menos 60% do cartao (ou 60% da tela, se ele for maior que ela)
function visto(c) {
  var f = faixa(), alto = Math.min(c.getBoundingClientRect().height, f[1] - f[0]);
  return alto > 0 && parte(c) >= 0.6 * alto;
}
function destacar(c) {
  if (atual) { atual.classList.remove("atual"); }
  atual = c;
  if (c) { c.classList.add("atual"); }
}
function marcar(c, rolar) {
  destacar(c);
  if (!c) { return; }
  var a = document.activeElement;
  // nao tira o foco de quem esta digitando
  if (!(a && a.type === "text" && a.offsetParent)) { c.focus({preventScroll: true}); }
  if (rolar) { c.scrollIntoView({block: "start"}); }
}
// com a rolagem, o atual passa a ser o cartao que mais aparece
function acompanhar() {
  if (atual && !atual.hidden && visto(atual)) { return; }
  var melhor = null, maior = 0;
  visiveis().forEach(function (c) {
    var p = parte(c);
    if (p > maior) { melhor = c; maior = p; }
  });
  if (!melhor || melhor === atual) { return; }
  destacar(melhor);
  var a = document.activeElement;
  if (!a || a === document.body || a.classList.contains("cartao")) {
    melhor.focus({preventScroll: true});
  }
}
function mover(passo) {
  var v = visiveis(), i = v.indexOf(atual);
  if (!v.length) { return; }
  i = i < 0 ? 0 : Math.min(v.length - 1, Math.max(0, i + passo));
  marcar(v[i], true);
}
function filtrar() {
  cartoes.forEach(function (c) {
    c.hidden = !((!fFonte.value || c.dataset.fonte === fFonte.value) &&
                 (!fSit.value || c.dataset.situacao === fSit.value));
  });
  marcar(visiveis()[0] || null, false);
  window.scrollTo(0, 0);
}
function lote() {
  var pend = visiveis().filter(function (c) { return c.dataset.situacao === "pendente"; });
  var vao = pend.filter(function (c) { return c.dataset.voltou !== "1"; });
  var puladas = pend.length - vao.length;
  if (!vao.length) {
    recado.textContent = puladas ? "As pendentes deste filtro exigem decisão uma a uma."
      : "Não há pendentes neste filtro.";
    return;
  }
  var ha = vao.reduce(function (a, c) { return a + Number(c.dataset.ha); }, 0);
  var msg = "Aceitar " + vao.length + " mancha(s), " + num(ha) + " ha, de uma vez?";
  if (puladas) {
    msg += "\n\n" + puladas + " de perda antiga ficam de fora: precisam ser vistas uma a uma.";
  }
  if (window.confirm(msg)) {
    vao.forEach(function (c) { decidir(c, "aceita", "", "lote"); });
  }
}
function celula(v) {
  v = String(v == null ? "" : v);
  if (/^[=+\-@\t\r]/.test(v)) { v = "'" + v; }
  return '"' + v.replace(/"/g, '""') + '"';
}
function exportar() {
  var linhas = ["id_mancha;situacao;motivo;responsavel;decidido_em;modo_decisao"];
  ler();
  TODAS.forEach(function (p) {
    var v = itens[p[0]];
    if (!v || !vale(p[0], v)) { return; }
    linhas.push([p[0], v.s, v.m, resp.value.trim(), v.q, v.mo].map(celula).join(";"));
  });
  if (linhas.length === 1) {
    recado.textContent = "Nenhuma decisão nova para exportar.";
    return;
  }
  var blob = new Blob(["\ufeff" + linhas.join("\r\n") + "\r\n"], {type: "text/csv;charset=utf-8"});
  var a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "decisoes.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  recado.textContent = (linhas.length - 1) + " decisão(ões) em decisoes.csv (pasta de downloads).";
}

cartoes.forEach(function (c) {
  c.addEventListener("click", function (ev) {
    var b = ev.target.closest("button");
    marcar(c, false);
    if (!b) { return; }
    if (b.classList.contains("aceitar")) { decidir(c, "aceita"); }
    else if (b.classList.contains("recusar")) { pedirMotivo(c); }
    else if (b.classList.contains("limpar")) { decidir(c, "pendente"); }
    else if (b.classList.contains("motivo")) { escolherMotivo(c, b.dataset.motivo); }
    else if (b.classList.contains("confirmar")) { confirmarOutro(c); }
    else if (b.classList.contains("aberta")) { decidir(c, "aceita"); marcar(c, false); }
    else if (b.classList.contains("com-vegetacao")) {
      decidir(c, "recusada", "sem_mudanca_visivel"); marcar(c, false);
    } else if (b.classList.contains("voltar")) { desistir(c); }
  });
  c.querySelector(".outro input").addEventListener("keydown", function (ev) {
    if (ev.key === "Enter") { ev.preventDefault(); confirmarOutro(c); }
    if (ev.key === "Escape") { ev.target.blur(); marcar(c, false); }
  });
  c.addEventListener("focusin", function () { destacar(c); });
});
document.addEventListener("keydown", function (ev) {
  if (ev.ctrlKey || ev.metaKey || ev.altKey) { return; }
  // em campo de texto, selecao ou botao, a tecla e do proprio controle
  if (ev.target.closest("button,select,textarea,input:not([type=checkbox])")) { return; }
  var k = ev.key.toLowerCase();
  if (k === "j" || k === "arrowright") { ev.preventDefault(); mover(1); }
  else if (k === "k" || k === "arrowleft") { ev.preventDefault(); mover(-1); }
  else if (k === "c") { document.getElementById("ver-contorno").click(); }
  else if (!atual || atual.hidden) { return; }
  else if (k === "escape") { desistir(atual); }
  else {
    var numero = /^[1-9]$/.test(k) && !atual.querySelector(".motivos").hidden;
    var vegetacao = k === "v" && !!atual.dataset.confirmando;
    if (!numero && !vegetacao && k !== "a" && k !== "r" && k !== "l") { return; }
    ev.preventDefault();
    if (ev.repeat) { return; }              // tecla presa nao decide em serie
    if (!visto(atual)) {                    // fora da tela: so mostra, sem decidir
      recado.textContent = "O cartão atual estava fora da tela. Confira e aperte de novo.";
      medirTopo();
      marcar(atual, true);
      return;
    }
    recado.textContent = "";
    tecla(k);
  }
});
function tecla(k) {
  if (k === "a") { decidir(atual, "aceita"); mover(1); }
  else if (k === "r") { pedirMotivo(atual); }
  else if (k === "l") { decidir(atual, "pendente"); }
  else if (k === "v") { decidir(atual, "recusada", "sem_mudanca_visivel"); mover(1); }
  else {
    var b = atual.querySelectorAll(".motivo")[Number(k) - 1];
    if (b && escolherMotivo(atual, b.dataset.motivo)) { marcar(atual, false); mover(1); }
  }
}
fFonte.addEventListener("change", filtrar);
fSit.addEventListener("change", filtrar);
resp.addEventListener("input", function () { ler(); gravar(); });
document.getElementById("ver-contorno").addEventListener("change", function (ev) {
  document.body.classList.toggle("sem-contorno", !ev.target.checked);
});
// clique de mouse nos botoes do topo nao deixa o foco preso neles (os atalhos seguem valendo)
[["lote", lote], ["exportar", exportar]].forEach(function (par) {
  var botao = document.getElementById(par[0]);
  if (!botao) { return; }
  botao.addEventListener("click", function (ev) {
    if (ev.detail) { this.blur(); }
    par[1]();
  });
});
function medirTopo() {
  var t = document.querySelector(".topo");
  var h = getComputedStyle(t).position === "sticky" ? t.offsetHeight : 0;
  document.documentElement.style.setProperty("--topo", (h + 8) + "px");
}
// o servidor recusou uma decisao: o cartao volta a mostrar o que ele tem
document.addEventListener("inovacar-estado", function (ev) {
  var c = ev.target, d = ev.detail;
  c.dataset.situacao = d.situacao; c.dataset.motivo = d.motivo;
  itens[c.dataset.id] = {s: d.situacao, m: d.motivo};
  pintar(c); totais();
});
window.addEventListener("resize", function () { medirTopo(); acompanhar(); });
window.addEventListener("scroll", acompanhar, {passive: true});

recuperar();
cartoes.forEach(pintar);
totais();
pendencias();
medirTopo();
marcar(cartoes[0] || null, false);
})();
"""
