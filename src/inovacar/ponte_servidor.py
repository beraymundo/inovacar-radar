"""`inovacar ponte servir`: a revisão como um site interno, para várias pessoas ao mesmo tempo.

Só a biblioteca padrão atende a rede. Cada analista recebe um lote de manchas reservadas para
ele; cada decisão é gravada na hora em `decisoes_servidor.csv`, no formato que
`ponte revisar --decisoes` já aceita, e a importação usa o mesmo caminho (`importar_decisoes`).
O site nunca altera o mapa: a versão nova continua saindo de `ponte aplicar`.

Não há senha: quem tem o link entra. Em produção, o acesso tem de ficar atrás do login do órgão.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import statistics
import sys
import threading
import time
from datetime import date, datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pandas as pd

from inovacar import ponte_esquema as pe
from inovacar import ponte_revisao as pr

LOTE_PADRAO = 20
RESERVA_HORAS = 2.0
ORDENS = ("area", "aprendizado")
MIN_DECISOES = 10  # menos que isso: sem porcentagem e sem peso na ordem
MAX_ANALISTAS = 30
MAX_APELIDO = 30
MAX_LOTES_ABERTOS = 3  # "pegar mais" para quando a pessoa já tem este tanto pendente
MAX_CORPO = 4096
PAUSA_S = 600  # intervalo maior que este entre duas decisões não conta como tempo de revisão
ARQ_TRAVA = "decisoes_servidor.trava"

_APELIDO = re.compile(rf"\w[\w .\-]{{1,{MAX_APELIDO - 1}}}")
_CONTROLE = re.compile(r"[\x00-\x1f\x7f\u2028\u2029]")
_CSP = (
    "default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
    "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
AVISO_ORDEM = (
    "Ordem por aprendizado: primeiro os grupos (fonte e idade da perda) com menor taxa de "
    f"recusa, entre os que têm {MIN_DECISOES} decisões ou mais. Muda só a ordem: nada é aceito "
    "nem recusado sozinho."
)


class Recusa(ValueError):
    """Pedido que o servidor não atende: vira a resposta HTTP `codigo` com a mensagem."""

    def __init__(self, mensagem: str, codigo: int = 400, atual: dict | None = None):
        super().__init__(mensagem)
        self.codigo, self.atual = codigo, atual


# --- grupos -----------------------------------------------------------------------------


def faixa_idade(ano: int, hoje: date | None = None) -> str:
    idade = pe.ano_ciclo(hoje or date.today()) - int(ano)
    if idade <= 1:
        return "até 1 ano"
    return "2 a 4 anos" if idade <= 4 else "5 anos ou mais"


def faixa_tamanho(ha: float) -> str:
    if ha < 5:
        return "menos de 5 ha"
    return "de 5 a menos de 20 ha" if ha < 20 else "20 ha ou mais"


def validar_apelido(valor) -> str:
    """Apelido ou setor, pela regra do campo Responsável (sem CPF, e-mail e afins)."""
    texto = " ".join(valor.split()) if isinstance(valor, str) else ""
    if not _APELIDO.fullmatch(texto):
        raise Recusa(
            f"Use um apelido ou setor de 2 a {MAX_APELIDO} caracteres (letras, números, espaço, "
            "ponto ou hífen). Não use nome completo nem CPF."
        )
    for nome, padrao in pr._PESSOAIS:
        if padrao.search(texto):
            raise Recusa(f"O apelido parece conter {nome}; use outro.")
    return texto


class _Trava:
    """Trinco entre processos: dois servidores na mesma pasta apagariam decisões um do outro."""

    def __init__(self, caminho: Path):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self._arquivo = open(caminho, "a+b")  # noqa: SIM115 (fica aberto até fechar())
        try:
            self._arquivo.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self._arquivo.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._arquivo.close()
            msg = "Já há um `ponte servir` usando esta pasta. Encerre o outro."
            raise ValueError(msg) from None

    def fechar(self) -> None:
        self._arquivo.close()  # o sistema solta o trinco, inclusive se o programa cair


# --- estado -----------------------------------------------------------------------------


class Revisao:
    """Decisões, reservas e proposta, protegidas por um trinco. Sem nada de HTTP aqui."""

    def __init__(
        self, pasta: Path, lote: int = LOTE_PADRAO, reserva_s: float = RESERVA_HORAS * 3600,
        ordem: str = "area", relogio=time.monotonic,
    ):  # fmt: skip
        if lote < 1:
            raise ValueError("O lote precisa ter 1 mancha ou mais.")
        if reserva_s <= 0:
            raise ValueError("O tempo de reserva precisa ser maior que zero.")
        if ordem not in ORDENS:
            raise ValueError(f"Ordem desconhecida; use uma de: {', '.join(ORDENS)}.")
        self.pasta = Path(pasta)
        self.lote, self.reserva_s, self.ordem, self.relogio = lote, reserva_s, ordem, relogio
        self.arquivo = self.pasta / pe.ARQ_DECISOES_SERVIDOR
        self.trinco = threading.RLock()
        self.analistas: dict[str, str] = {}  # apelido sem caixa -> como foi escrito
        self.reservas: dict[str, tuple[str, float]] = {}  # id -> (analista, expira)
        self.linhas: dict[str, dict] = {}  # decisões ainda não importadas
        self._marca = None
        self._atualizar()  # erra cedo se não há proposta
        self._trava = _Trava(self.pasta / ARQ_TRAVA)
        try:
            if self.arquivo.exists():
                boas = pr._validar(pr._ler_csv(self.arquivo), set(self.manchas))
                self.linhas = {c["id_mancha"]: c for c in boas if c["situacao"] != pe.PENDENTE}
        except ValueError:
            self.fechar()
            raise

    def fechar(self) -> None:
        self._trava.fechar()

    def _atualizar(self) -> None:
        """Relê a proposta se o arquivo mudou (importação ou `propor` por fora)."""
        try:
            estado = (self.pasta / pe.ARQ_PROPOSTA).stat()
            marca = (estado.st_mtime_ns, estado.st_size)
        except OSError:
            marca = None
        if marca is not None and marca == self._marca:
            return
        proposta = pe.ler_proposta(self.pasta)

        def _texto(v) -> str:
            return "" if v is None or pd.isna(v) else str(v)

        self.proposta = proposta
        self.manchas = {
            p.id_mancha: {
                "posicao": n,
                "fonte": p.fonte_principal,
                "ano": int(p.ano),
                "ha": float(p.area_ha),
                "voltou": "pode_ter_voltado" in pe.lista_avisos(p.a_conferir),
                **{c: _texto(getattr(p, c)) for c in pe.COLUNAS_DECISAO},
            }
            for n, p in enumerate(proposta.itertuples())
        }
        self._marca = marca

    def _superada(self, ident: str) -> bool:
        """Decidida por fora (CSV ou página local) depois da decisão do site?"""
        m, linha = self.manchas.get(ident), self.linhas.get(ident)
        if not m or not linha or m["situacao"] == pe.PENDENTE or not m["decidido_em"]:
            return False
        return datetime.fromisoformat(m["decidido_em"]) > datetime.fromisoformat(
            linha["decidido_em"]
        )

    def _atual(self, ident: str) -> dict:
        """A mancha como está agora: o que veio pelo site vale sobre a proposta, salvo se
        ela foi decidida por fora depois."""
        m = self.manchas[ident]
        linha = None if self._superada(ident) else self.linhas.get(ident)
        return {**m, **{c: linha[c] for c in pe.COLUNAS_DECISAO}} if linha else m

    def _vencer(self) -> None:
        agora = self.relogio()
        self.reservas = {
            i: r for i, r in self.reservas.items() if r[1] > agora and i in self.manchas
        }

    def _renovar(self, chave: str) -> None:
        expira = self.relogio() + self.reserva_s
        for ident, (dono, _) in self.reservas.items():
            if dono == chave:
                self.reservas[ident] = (dono, expira)

    def registrar(self, apelido) -> str:
        nome = validar_apelido(apelido)
        chave = nome.casefold()
        with self.trinco:
            if chave not in self.analistas:
                if len(self.analistas) >= MAX_ANALISTAS:
                    raise Recusa(f"Limite de {MAX_ANALISTAS} analistas atingido.", 429)
                self.analistas[chave] = nome
        return chave

    def do_analista(self, chave: str) -> list[str]:
        with self.trinco:
            self._atualizar()
            self._vencer()
            return [i for i, (dono, _) in self.reservas.items() if dono == chave]

    def _pendentes(self, ids) -> int:
        return sum(self._atual(i)["situacao"] == pe.PENDENTE for i in ids)

    def fila(self) -> list[str]:
        """Manchas pendentes e sem reserva, na ordem de entrega."""
        with self.trinco:
            livres = [
                i for i in self.manchas
                if i not in self.reservas and self._atual(i)["situacao"] == pe.PENDENTE
            ]  # fmt: skip
            taxas = {}
            if self.ordem == "aprendizado":
                taxas = self._taxas(lambda m: (m["fonte"], faixa_idade(m["ano"])))
            decididas = sum(t for _, t in taxas.values())
            geral = sum(r for r, _ in taxas.values()) / decididas if decididas else 0.0

            def _chave(ident: str):
                m = self.manchas[ident]
                recusadas, total = taxas.get((m["fonte"], faixa_idade(m["ano"])), (0, 0))
                # grupo sem dados fica na taxa geral: antes dos mais recusados que a média
                taxa = recusadas / total if total >= MIN_DECISOES else geral
                return (taxa, -m["ha"], ident)

            return sorted(livres, key=_chave)

    def _reservar(self, chave: str) -> int:
        novas = self.fila()[: self.lote]
        expira = self.relogio() + self.reserva_s
        for ident in novas:
            self.reservas[ident] = (chave, expira)
        return len(novas)

    def entrar(self, apelido) -> dict:
        """Registra o analista e, se ele não tem nada pendente, reserva um lote."""
        chave = self.registrar(apelido)
        with self.trinco:
            self._renovar(chave)
            meus = self.do_analista(chave)
            novas = 0 if self._pendentes(meus) else self._reservar(chave)
        return {"novas": novas, "apelido": self.analistas[chave]}

    def pegar_mais(self, apelido) -> dict:
        chave = self.registrar(apelido)
        with self.trinco:
            self._renovar(chave)
            meus = self.do_analista(chave)
            if self._pendentes(meus) + self.lote > MAX_LOTES_ABERTOS * self.lote:
                raise Recusa("Você já tem muitas manchas pendentes: decida parte delas antes.", 409)
            for ident in meus:  # as decididas saem da tela e liberam a reserva
                if self._atual(ident)["situacao"] != pe.PENDENTE:
                    del self.reservas[ident]
            novas = self._reservar(chave)
        aviso = "" if novas else "Não há mais manchas pendentes sem reserva."
        return {"novas": novas, "aviso": aviso}

    def decidir(self, apelido, ident, situacao, motivo="", modo="individual") -> dict:
        """Valida e grava uma decisão. A data é a do servidor."""
        if not all(isinstance(v, str) for v in (ident, situacao, motivo, modo)):
            raise Recusa("Pedido incompleto ou com tipo errado.")
        chave = self.registrar(apelido)
        if situacao not in pe.SITUACOES:
            raise Recusa("Situação inválida.")
        if modo not in ("", *pe.MODOS_DECISAO):
            raise Recusa("Modo de decisão inválido.")
        if situacao != pe.RECUSADA:
            motivo = ""
        elif _CONTROLE.search(motivo) or not (
            (motivo in pe.MOTIVOS and motivo != "outro")
            or (motivo.startswith("outro: ") and motivo[7:].strip())
        ):
            raise Recusa("Motivo de recusa inválido (em 'outro', escreva o que foi).")
        with self.trinco:
            self._atualizar()
            self._vencer()
            if ident not in self.manchas:
                raise Recusa("Mancha desconhecida.", 404)
            base, atual = self.manchas[ident], self._atual(ident)
            visto = {"situacao": atual["situacao"], "motivo": atual["motivo"]}
            nome = self.analistas[chave]
            if base["situacao"] != pe.PENDENTE:
                raise Recusa(
                    "Esta mancha já está decidida na proposta. Para mudar, quem coordena usa "
                    "`ponte revisar --decisoes ... --reabrir`.", 409, visto,
                )  # fmt: skip
            if atual["situacao"] != pe.PENDENTE and atual["responsavel"].casefold() != chave:
                raise Recusa("Outra pessoa já decidiu esta mancha.", 409, visto)
            dono = self.reservas.get(ident, (chave,))[0]
            if dono != chave:
                raise Recusa("Esta mancha está reservada para outra pessoa.", 409, visto)
            if modo == "lote" and base["voltou"]:
                raise Recusa("Perda antiga não entra em aceite em lote.", 400, visto)

            novas = dict(self.linhas)
            if situacao == pe.PENDENTE:
                novas.pop(ident, None)
            else:
                linha = {
                    "id_mancha": ident, "situacao": situacao, "motivo": motivo,
                    "responsavel": nome, "decidido_em": pe.agora_iso(),
                    "modo_decisao": modo or "individual",
                }  # fmt: skip
                try:  # a mesma regra da importação, agora, para não descobrir só no fim
                    novas[ident] = pr._validar([(2, linha)], set(self.manchas))[0]
                except ValueError as erro:
                    raise Recusa(str(erro).split("linha 2: ", 1)[-1], 400, visto) from None
            self._gravar(novas)
            self.linhas = novas
            self.reservas[ident] = (chave, self.relogio() + self.reserva_s)
            self._renovar(chave)
        return {"gravada": True}

    def _gravar(self, linhas: dict) -> None:
        texto = pr._texto_csv(
            pe.CABECALHO_CSV, [[c[n] for n in pe.CABECALHO_CSV] for c in linhas.values()], ";"
        )
        pe.gravar_texto_atomico(self.arquivo, "\ufeff" + texto)

    def _copia(self, rotulo: str) -> Path:
        carimbo = f"{datetime.now():%Y%m%d-%H%M%S}"
        destino, n = self.pasta / f"{self.arquivo.stem}_{rotulo}_{carimbo}.csv", 1
        while destino.exists():
            n += 1
            destino = self.pasta / f"{self.arquivo.stem}_{rotulo}_{carimbo}-{n}.csv"
        return destino

    def importar(self) -> dict:
        """Importa o que o site gravou, por `importar_decisoes`, e guarda o arquivo usado."""
        with self.trinco:
            self._atualizar()
            superadas = [i for i in self.linhas if self._superada(i)]
            if superadas:
                shutil.copy2(self.arquivo, self._copia("antes"))
                ficam = {i: c for i, c in self.linhas.items() if i not in superadas}
                self._gravar(ficam)
                self.linhas = ficam
            if not self.linhas:
                return {"linhas": 0, "alteradas": 0, "superadas": len(superadas), "guardado": ""}
            r = pr.importar_decisoes(self.pasta, self.arquivo)
            guardado = self._copia("importado")
            os.replace(self.arquivo, guardado)
            self.linhas = {}
            self._marca = None
            self._atualizar()
        return {
            "linhas": r["linhas"], "alteradas": r["alteradas"], "superadas": len(superadas),
            "guardado": guardado.name,
        }  # fmt: skip

    # --- painel -------------------------------------------------------------------------

    def _taxas(self, grupo) -> dict:
        """grupo -> (recusadas, decididas), só das decisões individuais (lote não é olhar)."""
        saida: dict = {}
        for ident in self.manchas:
            m = self._atual(ident)
            if m["situacao"] == pe.PENDENTE or m["modo_decisao"] == "lote":
                continue
            recusadas, total = saida.get(grupo(m), (0, 0))
            saida[grupo(m)] = (recusadas + (m["situacao"] == pe.RECUSADA), total + 1)
        return saida

    def resumo(self) -> dict:
        with self.trinco:
            self._atualizar()
            todas = [self._atual(i) for i in self.manchas]
            situacoes = {s: [0, 0.0] for s in pe.SITUACOES}
            analistas: dict = {}
            horarios: dict = {}
            motivos: dict = {}
            for m in todas:
                situacoes[m["situacao"]][0] += 1
                situacoes[m["situacao"]][1] += m["ha"]
                if m["situacao"] == pe.PENDENTE:
                    continue
                nome = m["responsavel"] or "(sem apelido)"
                a = analistas.setdefault(nome, {pe.ACEITA: 0, pe.RECUSADA: 0, "ha": 0.0})
                a[m["situacao"]] += 1
                a["ha"] += m["ha"]
                if m["modo_decisao"] != "lote":
                    try:
                        horarios.setdefault(nome, []).append(
                            datetime.fromisoformat(m["decidido_em"]).timestamp()
                        )
                    except ValueError:
                        pass
                if m["situacao"] == pe.RECUSADA:
                    k = "outro" if m["motivo"].startswith("outro") else m["motivo"]
                    motivos[k] = motivos.get(k, 0) + 1
            intervalos = []
            for nome, quando in horarios.items():
                quando.sort()
                meus = [b - a for a, b in zip(quando, quando[1:], strict=False) if b - a <= PAUSA_S]
                analistas[nome]["mediana_s"] = statistics.median(meus) if meus else None
                intervalos += meus
            return {
                "situacoes": situacoes,
                "analistas": analistas,
                "mediana_s": statistics.median(intervalos) if intervalos else None,
                "intervalos": len(intervalos),
                "fonte": self._taxas(lambda m: m["fonte"]),
                "idade": self._taxas(lambda m: faixa_idade(m["ano"])),
                "tamanho": self._taxas(lambda m: faixa_tamanho(m["ha"])),
                "motivos": motivos,
                "nao_importadas": len(self.linhas),
            }


# --- paginas ----------------------------------------------------------------------------


def texto_taxa(recusadas: int, total: int) -> str:
    base = f"{recusadas} de {total} recusadas"
    if total < MIN_DECISOES:
        return f"{base} (menos de {MIN_DECISOES} decisões: sem porcentagem)"
    return f"{base} ({pr._numero(100 * recusadas / total, 0)}%)"


_CSS_SIMPLES = """
*{box-sizing:border-box}
body{margin:0;background:#eceee9;color:#161a17;font:16px/1.45 "Segoe UI",system-ui,sans-serif}
main{max-width:760px;margin:0 auto;padding:14px}
h1{font-size:21px;margin:6px 0}
h2{font-size:17px;margin:20px 0 6px}
table{width:100%;border-collapse:collapse;background:#fff;font-size:14px}
th,td{border:1px solid #c3c9c2;padding:5px 8px;text-align:left;vertical-align:top}
@media(max-width:480px){table{font-size:12px}th,td{padding:4px}}
.rolar{overflow-x:auto}
input{font:inherit;width:100%;padding:12px;border:1px solid #737b75;border-radius:6px}
button{font:inherit;font-weight:600;width:100%;min-height:48px;margin-top:10px;border:0;
 border-radius:6px;background:#1d3527;color:#fff;cursor:pointer}
.nota{font-size:14px;color:#444c46}
.ordem{padding:8px 10px;background:#dceaff;border:1px solid #0a4a9e;border-radius:6px}
#recado{font-weight:700;color:#8a3b00}
"""


def _pagina_simples(titulo: str, corpo: str, script: str = "", atualizar: bool = False) -> str:
    meta = '<meta http-equiv="refresh" content="30">' if atualizar else ""
    js = f"<script>{script}</script>" if script else ""
    return (
        '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"{meta}<title>{escape(titulo)}</title><style>{_CSS_SIMPLES}</style></head>\n"
        f"<body><main><h1>{escape(titulo)}</h1>{corpo}"
        f"<p class=\"nota\"><b>{escape(pr.RODAPE)}</b></p></main>{js}</body></html>\n"
    )


def pagina_entrada(nome: str, ordem: str) -> str:
    aviso = f'<p class="ordem">{escape(AVISO_ORDEM)}</p>' if ordem == "aprendizado" else ""
    corpo = f"""{aviso}<p>Escreva um apelido ou o seu setor. Não use nome completo nem CPF.</p>
<input id="apelido" maxlength="{MAX_APELIDO}" autocomplete="off" aria-label="Apelido ou setor">
<button type="button" id="entrar">Entrar e revisar</button>
<p id="recado" role="status"></p>
<p><a href="painel">Painel</a></p>"""
    return _pagina_simples(f"Revisão dos indícios: {nome}", corpo, _JS_ENTRADA)


def _tabela(cabecalho: tuple, linhas: list) -> str:
    topo = "".join(f"<th>{escape(c)}</th>" for c in cabecalho)
    corpo = "".join(
        "<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in linha) + "</tr>" for linha in linhas
    )
    if not linhas:
        corpo = f'<tr><td colspan="{len(cabecalho)}">Sem decisões ainda.</td></tr>'
    return f'<div class="rolar"><table><tr>{topo}</tr>{corpo}</table></div>'


def _tempo(segundos) -> str:
    return "sem dados" if segundos is None else f"{pr._numero(segundos, 0)} s"


def pagina_painel(nome: str, r: dict, ordem: str, coordena: bool) -> str:
    situacoes = _tabela(
        ("Situação", "Manchas", "Hectares"),
        [(pr.NOMES_SITUACAO[s], n, pr._numero(ha)) for s, (n, ha) in r["situacoes"].items()],
    )
    analistas = _tabela(
        ("Analista", "Aceitas", "Recusadas", "Hectares", "Tempo mediano"),
        [
            (a, v[pe.ACEITA], v[pe.RECUSADA], pr._numero(v["ha"]), _tempo(v.get("mediana_s")))
            for a, v in sorted(r["analistas"].items())
        ],
    )

    def _taxas(rotulo: str, dados: dict, ordem_chaves, nomes=None) -> str:
        return _tabela(
            (rotulo, "Recusas"),
            [((nomes or {}).get(k, k), texto_taxa(*dados[k])) for k in ordem_chaves if k in dados],
        )

    motivos = _tabela(
        ("Motivo", "Recusas"),
        [
            (pe.MOTIVOS.get(k, k), n)
            for k, n in sorted(r["motivos"].items(), key=lambda x: -x[1])
        ],
    )
    aviso = f'<p class="ordem">{escape(AVISO_ORDEM)}</p>' if ordem == "aprendizado" else ""
    botao, script = "", ""
    if coordena:
        botao = (
            f'<h2>Importar</h2><p>Decisões gravadas pelo site e ainda não importadas: '
            f"<b>{r['nao_importadas']}</b>. Importar leva as decisões para a proposta. O mapa só "
            'muda com <code>inovacar ponte aplicar</code>.</p><button type="button" id="importar">'
            'Importar as decisões agora</button><p id="recado" role="status"></p>'
        )
        script = _JS_IMPORTAR
    voltar = "" if coordena else '<p><a href="./">Voltar à entrada</a></p>'
    corpo = f"""{voltar}{aviso}<h2>Andamento</h2>{situacoes}
<p>Tempo mediano por mancha: <b>{_tempo(r['mediana_s'])}</b> ({r['intervalos']} intervalos).</p>
<p class="nota">É o intervalo entre duas decisões seguidas da mesma pessoa, sem o aceite em lote
e sem pausas de mais de {PAUSA_S // 60} minutos.</p>
<h2>Por analista</h2>{analistas}
<h2>O que as decisões ensinam</h2>
<p class="nota">Só decisões tomadas uma a uma. A taxa de recusa mostra onde as pessoas
discordaram do indício; não mede a qualidade do mapa nem da fonte fora desta revisão.</p>
{_taxas("Fonte principal", r["fonte"], pe.FONTES, pr.NOMES_FONTE)}
<h2>Por idade da perda</h2>
{_taxas("Idade", r["idade"], ("até 1 ano", "2 a 4 anos", "5 anos ou mais"))}
<h2>Por tamanho</h2>
{_taxas("Tamanho", r["tamanho"], ("menos de 5 ha", "de 5 a menos de 20 ha", "20 ha ou mais"))}
<h2>Motivos das recusas</h2>{motivos}{botao}"""
    return _pagina_simples(f"Painel: {nome}", corpo, script, atualizar=not coordena)


_JS_PEDIR = r"""
function pedir(rota, corpo) {
  return fetch(rota, {method: "POST", headers: {"Content-Type": "application/json"},
                      body: JSON.stringify(corpo)}).then(function (r) {
    return r.json().then(function (j) { return {ok: r.ok, status: r.status, j: j}; });
  });
}
"""

_JS_ENTRADA = (
    r"""
(function () {
"use strict";
"""
    + _JS_PEDIR
    + r"""
var campo = document.getElementById("apelido"), recado = document.getElementById("recado");
function entrar() {
  pedir("api/entrar", {apelido: campo.value}).then(function (x) {
    if (!x.ok) { recado.textContent = x.j.erro; return; }
    window.location.href = "revisar?apelido=" + encodeURIComponent(x.j.apelido);
  }).catch(function () { recado.textContent = "Sem resposta do servidor."; });
}
document.getElementById("entrar").addEventListener("click", entrar);
campo.addEventListener("keydown", function (ev) { if (ev.key === "Enter") { entrar(); } });
})();
"""
)

_JS_IMPORTAR = (
    r"""
(function () {
"use strict";
"""
    + _JS_PEDIR
    + r"""
var recado = document.getElementById("recado");
document.getElementById("importar").addEventListener("click", function () {
  pedir("api/importar", {}).then(function (x) {
    recado.textContent = x.ok ? "Importadas: " + x.j.alteradas + " decisão(ões) mudaram na " +
      "proposta." : x.j.erro;
  }).catch(function () { recado.textContent = "Sem resposta do servidor."; });
});
})();
"""
)

# acrescentado à página de revisão: manda cada decisão, em ordem, e insiste se a rede falhar
_JS_REVISAO = (
    r"""
(function () {
"use strict";
"""
    + _JS_PEDIR
    + r"""
var apelido = document.body.dataset.analista;
var estado = document.getElementById("estado-servidor");
var fila = [], enviando = false;
function dizer(texto, ruim) {
  estado.textContent = texto;
  estado.classList.toggle("ruim", !!ruim);
}
function enviar() {
  if (enviando || !fila.length) { return; }
  enviando = true;
  var item = fila[0];
  pedir("api/decidir", item.corpo).then(function (x) {
    if (x.status >= 500) { throw new Error(x.j.erro); }
    enviando = false;
    if (x.ok) {
      fila.shift();
      if (!fila.length) { dizer("Tudo gravado no servidor."); }
    } else {
      fila = fila.filter(function (f) { return f.corpo.id !== item.corpo.id; });
      dizer("NÃO gravada (" + item.corpo.id + "): " + x.j.erro, true);
      if (x.j.atual) {
        item.cartao.dispatchEvent(new CustomEvent("inovacar-estado",
          {bubbles: true, detail: x.j.atual}));
      }
      item.cartao.querySelector(".decisao").textContent = "NÃO gravada: " + x.j.erro;
    }
    enviar();
  }).catch(function () {
    enviando = false;
    dizer("Sem resposta do servidor: " + fila.length + " decisão(ões) ainda não gravada(s). " +
      "Não feche a página.", true);
    window.setTimeout(enviar, 3000);
  });
}
document.addEventListener("inovacar-decidida", function (ev) {
  var c = ev.target, d = c.dataset;
  fila.push({cartao: c, corpo: {apelido: apelido, id: d.id, situacao: d.situacao,
    motivo: d.motivo, modo: d.modo || "individual"}});
  dizer("Gravando...");
  enviar();
});
window.addEventListener("beforeunload", function (ev) {
  if (fila.length) { ev.preventDefault(); ev.returnValue = ""; }
});
document.getElementById("mais").addEventListener("click", function () {
  if (fila.length) { dizer("Espere gravar as decisões antes de pegar mais.", true); return; }
  pedir("api/pegar_mais", {apelido: apelido}).then(function (x) {
    if (x.ok && x.j.novas) { window.location.reload(); return; }
    dizer(x.ok ? x.j.aviso : x.j.erro, true);
  }).catch(function () { dizer("Sem resposta do servidor.", true); });
});
})();
"""
)


# --- rede -------------------------------------------------------------------------------


class _Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # no Windows, reusar o endereço deixaria dois programas na mesma porta
    allow_reuse_address = os.name != "nt"


class Site:
    """O servidor: estado, códigos dos links e as rotas. Nenhuma rota abre arquivo pela URL."""

    def __init__(
        self, cfg, pasta: Path, ponte: dict | None = None, endereco: str = "127.0.0.1",
        porta: int = 8765, links_simples: bool = False, **opcoes,
    ):  # fmt: skip
        self.cfg, self.ponte = cfg, ponte
        self.revisao = Revisao(pasta, **opcoes)
        self.links_simples = links_simples  # /analista e /painel: qualquer um na rede entra
        self.codigo = "analista" if links_simples else secrets.token_urlsafe(12)
        self.codigo_coordena = "painel" if links_simples else secrets.token_urlsafe(12)
        self._desenho = threading.Lock()  # uma página de imagens por vez (memória e GDAL)
        try:
            self.httpd = _Servidor((endereco, porta), _fabrica(self))
        except (OSError, OverflowError):
            self.revisao.fechar()
            raise ValueError(
                f"Não consegui abrir {endereco}:{porta}. A porta pode estar em uso, ou o "
                "endereço não é deste computador."
            ) from None

    @property
    def porta(self) -> int:
        return self.httpd.server_address[1]

    def fechar(self) -> None:
        self.httpd.server_close()
        self.revisao.fechar()

    def pagina_revisao(self, apelido) -> str:
        r = self.revisao
        chave = validar_apelido(apelido).casefold()
        nome = r.analistas.get(chave) or validar_apelido(apelido)
        with r.trinco:
            ids = r.do_analista(chave)
            r._renovar(chave)
            proposta = r.proposta.copy()
            for ident in r.linhas:
                if ident in r.manchas:
                    atual = r._atual(ident)
                    for coluna in pe.COLUNAS_DECISAO:
                        posicao = (atual["posicao"], proposta.columns.get_loc(coluna))
                        proposta.iat[posicao] = atual[coluna] or None
            sel = proposta.iloc[[r.manchas[i]["posicao"] for i in ids]]
        nota = (
            f"{len(ids)} manchas reservadas para você, de {len(proposta)}. Os totais valem para "
            "a proposta inteira."
        )
        if r.ordem == "aprendizado":
            nota += " " + AVISO_ORDEM
        with self._desenho:
            return pr.montar_pagina(
                self.cfg, r.pasta, proposta, sel, ponte=self.ponte,
                servidor={"analista": nome, "nota": nota, "script": _JS_REVISAO},
            )  # fmt: skip


def _fabrica(site: Site):
    class Pedido(BaseHTTPRequestHandler):
        timeout = 30
        server_version = "inovacar"
        sys_version = ""

        def log_message(self, formato, *args):  # o log padrão mostraria o código do link
            pass

        def _responder(self, codigo: int, corpo, tipo: str = "application/json", extra=()):
            if not isinstance(corpo, bytes):
                if tipo == "application/json":
                    corpo = json.dumps(corpo, ensure_ascii=False)
                corpo = corpo.encode("utf-8")
            self.send_response(codigo)
            for nome, valor in (
                ("Content-Type", f"{tipo}; charset=utf-8"),
                ("Content-Length", str(len(corpo))),
                ("Cache-Control", "no-store"),
                ("Content-Security-Policy", _CSP),
                ("X-Content-Type-Options", "nosniff"),
                ("X-Frame-Options", "DENY"),
                ("Referrer-Policy", "no-referrer"),
                *extra,
            ):
                self.send_header(nome, valor)
            self.end_headers()
            self.wfile.write(corpo)

        def _rota(self):
            """(é quem coordena, resto do caminho); (None, "") se o código não confere."""
            partes = urlsplit(self.path).path.split("/", 2)
            if len(partes) >= 2 and partes[0] == "":
                codigo = partes[1].encode("utf-8", "replace")
                resto = partes[2] if len(partes) == 3 else None
                for coordena, certo in ((False, site.codigo), (True, site.codigo_coordena)):
                    if secrets.compare_digest(codigo, certo.encode()):
                        return coordena, resto
            return None, ""

        def _atender(self, acao):
            try:
                acao()
            except Recusa as erro:
                self._responder(erro.codigo, {"erro": str(erro), "atual": erro.atual})
            except (ValueError, OSError) as erro:
                if isinstance(erro, ConnectionError):
                    return
                print(f"Erro: {erro}", file=sys.stderr, flush=True)
                self._responder(503, {"erro": "O servidor não conseguiu atender. Avise quem "
                                              "coordena."})  # fmt: skip

        def do_GET(self):
            self._atender(self._get)

        def do_POST(self):
            self._atender(self._post)

        def _get(self):
            coordena, resto = self._rota()
            r = site.revisao
            if site.links_simples and urlsplit(self.path).path == "/":
                self._responder(302, b"", "text/plain", (("Location", "/analista/"),))
                return
            if coordena is None:
                raise Recusa("Endereço não encontrado. Peça o link a quem coordena.", 404)
            if resto is None:
                codigo = site.codigo_coordena if coordena else site.codigo
                com_painel = coordena and not site.links_simples
                destino = f"/{codigo}/painel" if com_painel else f"/{codigo}/"
                self._responder(302, b"", "text/plain", (("Location", destino),))
                return
            if resto == "painel" or (resto == "" and coordena and site.links_simples):
                html = pagina_painel(site.cfg.nome, r.resumo(), r.ordem, coordena)
            elif resto == "" and not coordena:
                html = pagina_entrada(site.cfg.nome, r.ordem)
            elif resto == "revisar" and not coordena:
                apelido = parse_qs(urlsplit(self.path).query).get("apelido", [""])[0]
                html = site.pagina_revisao(apelido)
            else:
                raise Recusa("Endereço não encontrado.", 404)
            self._responder(200, html, "text/html")

        def _post(self):
            try:
                tamanho = int(self.headers.get("Content-Length", ""))
            except ValueError:
                raise Recusa("Pedido sem tamanho.", 411) from None
            if tamanho < 0:
                raise Recusa("Tamanho inválido.")
            # lê antes de recusar (com teto): fechar com dados por ler derruba a resposta
            corpo = self.rfile.read(min(tamanho, 16 * MAX_CORPO))
            if tamanho > MAX_CORPO:
                raise Recusa("Pedido grande demais.", 413)
            coordena, resto = self._rota()
            if coordena is None:
                raise Recusa("Link inválido: peça o link novo a quem coordena.", 404)
            origem = self.headers.get("Origin")
            if origem is not None:
                partes = urlsplit(origem)
                if partes.scheme not in ("http", "https") or partes.netloc != self.headers.get(
                    "Host"
                ):
                    raise Recusa("Origem não permitida.", 403)
            if self.headers.get_content_type() != "application/json":
                raise Recusa("Envie application/json.", 415)
            try:
                dados = json.loads(corpo.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
                raise Recusa("JSON inválido.") from None
            if not isinstance(dados, dict):
                raise Recusa("JSON inválido.")
            r = site.revisao
            if coordena and resto == "api/importar":
                saida = r.importar()
            elif not coordena and resto == "api/entrar":
                saida = r.entrar(dados.get("apelido"))
            elif not coordena and resto == "api/pegar_mais":
                saida = r.pegar_mais(dados.get("apelido"))
            elif not coordena and resto == "api/decidir":
                saida = r.decidir(
                    dados.get("apelido"), dados.get("id"), dados.get("situacao"),
                    dados.get("motivo", ""), dados.get("modo", "individual"),
                )  # fmt: skip
            else:
                raise Recusa("Endereço não encontrado.", 404)
            self._responder(200, saida)

    return Pedido
