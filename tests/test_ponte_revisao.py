"""Testes da revisao da ponte: pagina local e importacao das decisoes (sem internet)."""

import base64
import csv
import io
import json
import os
import re
import subprocess
import time
from html import unescape
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from inovacar import ponte_esquema as pe
from inovacar import ponte_revisao as pr
from inovacar.configuracao import carregar
from tests import ponte_dados as pd_


@pytest.fixture
def projeto(tmp_path):
    proj = pd_.criar_projeto(tmp_path)
    pe.gravar_proposta(pd_.proposta_sintetica(), proj["pasta"])
    proj["cfg"] = carregar(proj["config"])
    return proj


def _ids(projeto):
    return list(pe.ler_proposta(projeto["pasta"])["id_mancha"])


def _csv(projeto, linhas, separador=",", codificacao="utf-8-sig"):
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=separador, lineterminator="\r\n")
    escritor.writerow(pe.CABECALHO_CSV)
    for linha in linhas:
        escritor.writerow(list(linha) + [""] * (len(pe.CABECALHO_CSV) - len(linha)))
    caminho = projeto["raiz"] / "decisoes.csv"
    caminho.write_bytes(saida.getvalue().encode(codificacao))
    return caminho


def _log(projeto):
    texto = (projeto["pasta"] / pe.ARQ_DECISOES_LOG).read_bytes().decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(texto, newline="")))


def _rasters(projeto, prefixo="rgb"):
    pasta = projeto["cfg"].saida("atual")
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, ano, valor in (("base", 2024, 60), ("final", 2026, 180)):
        dtype = "uint8" if prefixo == "rgb" else "uint16"
        dados = np.full((3, 150, 150), valor if prefixo == "rgb" else valor * 10, dtype)
        with rasterio.open(
            pasta / f"{prefixo}_{nome}.tif", "w", driver="GTiff", width=150, height=150, count=3,
            dtype=dtype, crs=pd_.CRS, transform=from_origin(pd_.X0, pd_.Y0 + 3000, 20, 20),
        ) as dst:  # fmt: skip
            dst.write(dados)
        (pasta / f"{prefixo}_{nome}.json").write_text(
            json.dumps({"periodo": [f"{ano}-06-01", f"{ano}-08-31"]}), encoding="utf-8"
        )


def test_pagina_sem_raster_e_sem_rede(projeto):
    pagina = pr.gerar_pagina(projeto["cfg"], projeto["pasta"])
    html = pagina.read_text(encoding="utf-8")
    assert pagina.name == pe.ARQ_REVISAO
    assert not re.search(r"(src|href)\s*=\s*[\"']?\s*(https?:)?//", html)
    assert html.count('<article class="cartao"') == 4
    assert "sem imagem" in html
    assert pr.RODAPE in html and "CC BY-SA 4.0" in html and "mapa sintetico" in html
    assert "ilegal" not in html.lower()
    # da maior para a menor
    areas = [float(v) for v in re.findall(r'data-ha="([\d.]+)"', html)]
    assert areas == sorted(areas, reverse=True)
    modelo = (projeto["pasta"] / pe.ARQ_DECISOES_MODELO).read_bytes()
    assert modelo.startswith(b"\xef\xbb\xbf" + ";".join(pe.CABECALHO_CSV).encode())


@pytest.mark.parametrize("prefixo", ["rgb", "mosaico"])
def test_pagina_com_imagens(projeto, prefixo):
    _rasters(projeto, prefixo)
    html = pr.gerar_pagina(projeto["cfg"], projeto["pasta"]).read_text(encoding="utf-8")
    assert html.count('src="data:image/jpeg;base64,') == 8
    assert html.count('class="linha" d="M') == 8
    assert "01/06/2024 a 31/08/2024" in html and "01/06/2026 a 31/08/2026" in html
    assert "A perda pode ser anterior a esta imagem." in html  # PRODES 2022
    assert ("falsa cor" in html) == (prefixo == "mosaico")


def test_filtros_limite_e_totais_da_proposta_inteira(projeto):
    cfg, pasta = projeto["cfg"], projeto["pasta"]
    html = pr.gerar_pagina(cfg, pasta, limite=1).read_text(encoding="utf-8")
    assert html.count('<article class="cartao"') == 1
    assert "1 das 4 manchas" in html
    html = pr.gerar_pagina(cfg, pasta, fonte="radar").read_text(encoding="utf-8")
    assert html.count('<article class="cartao"') == 1
    html = pr.gerar_pagina(cfg, pasta, ids=",".join(_ids(projeto)[:2])).read_text("utf-8")
    assert html.count('<article class="cartao"') == 2
    with pytest.raises(ValueError):
        pr.gerar_pagina(cfg, pasta, ids=["P2000-0000000000"])
    with pytest.raises(ValueError):
        pr.gerar_pagina(cfg, pasta, fonte="outra")


def test_texto_dos_dados_sai_escapado(projeto):
    ataque = '"><script>alert(1)</script>'
    proposta = pe.ler_proposta(projeto["pasta"])
    proposta.loc[0, ["situacao", "motivo", "radar_epoca", "a_conferir"]] = [
        "recusada", ataque, ataque, ataque,
    ]  # fmt: skip
    proposta.loc[0, "fontes"] = "PRODES+RADAR"
    pe.gravar_proposta(proposta, projeto["pasta"])
    html = pr.gerar_pagina(
        projeto["cfg"], projeto["pasta"], titulo="</title><script>x</script>",
        ponte={"fonte": ataque, "licenca": ataque},
    ).read_text(encoding="utf-8")  # fmt: skip
    assert "<script>alert" not in html and "<script>x" not in html
    assert "&lt;script&gt;alert(1)" in html
    assert html.count("<script>") == 1 and html.count("</script>") == 1


@pytest.mark.parametrize("separador", [",", ";"])
@pytest.mark.parametrize("codificacao", ["utf-8-sig", "utf-8"])
def test_importa_os_formatos(projeto, separador, codificacao):
    a, b, *_ = _ids(projeto)
    arq = _csv(
        projeto,
        [(a, "aceita"), (b, "recusada", "fogo_sem_corte", "analista-1", "", "individual")],
        separador, codificacao,
    )  # fmt: skip
    res = pr.importar_decisoes(projeto["pasta"], arq)
    assert (res["aceitas"], res["recusadas"], res["pendentes"], res["alteradas"]) == (1, 1, 2, 2)
    g = pe.ler_proposta(projeto["pasta"]).set_index("id_mancha")
    assert g.loc[a, "modo_decisao"] == "individual" and g.loc[a, "decidido_em"]
    assert g.loc[b, "motivo"] == "fogo_sem_corte" and g.loc[b, "responsavel"] == "analista-1"


def test_substitui_volta_a_pendente_e_log_guarda_tudo(projeto):
    pasta = projeto["pasta"]
    a = _ids(projeto)[0]
    pr.importar_decisoes(pasta, _csv(projeto, [(a, "aceita")]))
    assert pr.importar_decisoes(pasta, _csv(projeto, [(a, "aceita")]))["alteradas"] == 0
    pr.importar_decisoes(pasta, _csv(projeto, [(a, "recusada", "limite_errado")]))
    volta = _csv(projeto, [(a, "pendente")])
    with pytest.raises(ValueError, match="1 mancha.*voltariam a pendente.*--reabrir"):
        pr.importar_decisoes(pasta, volta)
    assert pe.ler_proposta(pasta).set_index("id_mancha").loc[a, "situacao"] == "recusada"
    assert len(_log(projeto)) == 2
    assert pr.importar_decisoes(pasta, volta, reabrir=True)["reabertas"] == 1
    g = pe.ler_proposta(pasta).set_index("id_mancha")
    assert g.loc[a, "situacao"] == "pendente" and g.loc[a, "motivo"] is None
    assert [r["situacao"] for r in _log(projeto)] == ["aceita", "recusada", "pendente"]
    assert _log(projeto)[2]["situacao_anterior"] == "recusada"


def test_modelo_sem_mexer_nao_muda_nada(projeto):
    pr.gerar_pagina(projeto["cfg"], projeto["pasta"])
    res = pr.importar_decisoes(projeto["pasta"], projeto["pasta"] / pe.ARQ_DECISOES_MODELO)
    assert res["alteradas"] == 0 and res["linhas"] == 4


@pytest.mark.parametrize(
    "linha, trecho",
    [
        (("P2000-0000000000", "aceita"), "não existe"),
        (("{a}", "aceita"), "repetido"),
        (("{b}", "talvez"), "situação inválida"),
        (("{b}", "recusada"), "recusa sem motivo"),
        (("{b}", "recusada", "outro"), "recusa sem motivo"),
        (("{b}", "aceita", "", "", "ontem"), "decidido_em"),
        (("{b}", "aceita", "", "x" * 201), "200"),
        (("{b}", "aceita", "", "", "", "tudo"), "modo_decisao"),
    ],
)
def test_uma_linha_ruim_cancela_tudo(projeto, linha, trecho):
    a, b, *_ = _ids(projeto)
    ruim = tuple(v.format(a=a, b=b) for v in linha)
    antes = (projeto["pasta"] / pe.ARQ_PROPOSTA).read_bytes()
    with pytest.raises(ValueError, match=trecho):
        pr.importar_decisoes(projeto["pasta"], _csv(projeto, [(a, "aceita"), ruim]))
    assert (projeto["pasta"] / pe.ARQ_PROPOSTA).read_bytes() == antes
    assert not (projeto["pasta"] / pe.ARQ_DECISOES_LOG).exists()


# valores inventados, montados em partes para o repositorio nao ter nada com cara de dado real
_HEX = "0A1B" * 8


@pytest.mark.parametrize(
    "valor",
    [
        ".".join(["000"] * 3) + "-00",
        "CPF " + "0" * 11,
        "00.000.000" + "/0000-00",
        "alguem" + "@" + "exemplo.org",
        "-".join(["MA", "0" * 7, _HEX]),
        "-".join(["ma", "0" * 7, ".".join(["0a1b"] * 8)]),
    ],
)
@pytest.mark.parametrize("campo", ["motivo", "responsavel"])
def test_dado_pessoal_recusado_sem_repetir(projeto, valor, campo):
    a = _ids(projeto)[0]
    linha = (a, "recusada", valor, "") if campo == "motivo" else (a, "recusada", "outro: x", valor)
    with pytest.raises(ValueError, match="parece conter") as erro:
        pr.importar_decisoes(projeto["pasta"], _csv(projeto, [linha]))
    assert valor not in str(erro.value)


def test_formula_de_planilha(projeto):
    pasta = projeto["pasta"]
    a = _ids(projeto)[0]
    arq = _csv(projeto, [(a, "recusada", "'=1+1", "'-setor")])
    pr.importar_decisoes(pasta, arq)
    g = pe.ler_proposta(pasta).set_index("id_mancha")
    assert g.loc[a, "motivo"] == "=1+1" and g.loc[a, "responsavel"] == "-setor"
    assert _log(projeto)[0]["motivo"] == "'=1+1"
    pr.gerar_pagina(projeto["cfg"], pasta)
    modelo = (pasta / pe.ARQ_DECISOES_MODELO).read_text(encoding="utf-8-sig")
    assert "'=1+1" in modelo and "'-setor" in modelo


def test_data_de_planilha_e_cp1252(projeto):
    a = _ids(projeto)[0]
    arq = _csv(
        projeto, [(a, "recusada", "outro: não há corte", "", "23/12/2026 10:30")], ";", "cp1252"
    )
    pr.importar_decisoes(projeto["pasta"], arq)
    g = pe.ler_proposta(projeto["pasta"]).set_index("id_mancha")
    assert g.loc[a, "decidido_em"].startswith("2026-12-23T10:30:00")
    assert g.loc[a, "motivo"] == "outro: não há corte"


def test_cabecalho_incompleto(projeto):
    arq = projeto["raiz"] / "ruim.csv"
    arq.write_text("id_mancha,situacao\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Faltam colunas"):
        pr.importar_decisoes(projeto["pasta"], arq)


# --- falhas achadas no teste independente (docs\teste_ponte.md) ---------------------------

CHROME = os.environ.get("INOVACAR_CHROME") or (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe"
)


def _no_navegador(projeto, tmp_path, acoes: str, janela: str = "1366,768") -> dict:
    """Abre a pagina atual no Chrome headless (mesmo perfil), age e devolve o que a tela diz."""
    fim = (
        """
    var csv = "";
    URL.createObjectURL = function (b) {
      b.text().then(function (t) { csv = t; }); return "blob:x"; };
    HTMLAnchorElement.prototype.click = function () {};
    """
        + acoes
        + """
    document.getElementById("exportar").click();
    setTimeout(function () {
      var p = document.createElement("pre"); p.id = "saida";
      p.textContent = btoa(unescape(encodeURIComponent(JSON.stringify({
        csv: csv, aviso: document.getElementById("pendencias").textContent,
        totais: Array.from(document.querySelectorAll(".total b")).map(function (b) {
          return Number(b.textContent); }),
        selos: Array.from(document.querySelectorAll(".selo")).map(function (b) {
          return b.textContent; })}))));
      document.body.appendChild(p); }, 300);
    """
    )
    pagina = projeto["pasta"] / pe.ARQ_REVISAO
    copia = tmp_path / "pagina.html"
    copia.write_text(
        pagina.read_text(encoding="utf-8").replace("</body>", f"<script>{fim}</script></body>"),
        encoding="utf-8",
    )
    saida = subprocess.run(
        [CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
         f"--user-data-dir={tmp_path / 'perfil'}", "--virtual-time-budget=3000", "--dump-dom",
         f"--window-size={janela}",
         copia.as_uri()],
        capture_output=True, timeout=90,
    ).stdout.decode("utf-8", "replace")  # fmt: skip
    achado = re.search(r'<pre id="saida">([^<]+)</pre>', saida)
    assert achado, "o navegador não devolveu a página"
    return json.loads(base64.b64decode(achado.group(1)))


def _clicar(ident: str, classe: str = "aceitar") -> str:
    return f"""document.querySelector('[data-id="{ident}"] .{classe}').click();"""


@pytest.mark.skipif(not Path(CHROME).exists(), reason="sem Chrome para o teste de navegador")
def test_decisoes_sobrevivem_entre_paginas_e_importacao(projeto, tmp_path):
    cfg, pasta = projeto["cfg"], projeto["pasta"]
    ids = pe.ler_proposta(pasta).set_index("fonte_principal")["id_mancha"]
    radar, deter = ids["RADAR"], ids["DETER"]

    pr.gerar_pagina(cfg, pasta)
    _no_navegador(projeto, tmp_path, _clicar(deter))
    pr.gerar_pagina(cfg, pasta, fonte="radar")
    r = _no_navegador(projeto, tmp_path, _clicar(radar))
    assert "2 decisão(ões)" in r["aviso"] and "1 de manchas fora" in r["aviso"]
    assert r["totais"] == [2, 2, 0]
    assert deter in r["csv"] and radar in r["csv"]
    pr.gerar_pagina(cfg, pasta)
    r = _no_navegador(projeto, tmp_path, "")
    assert r["selos"].count("Aceita") == 2 and r["totais"] == [2, 2, 0]

    # importadas: nao voltam como pendencia
    arq = tmp_path / "decisoes.csv"
    arq.write_bytes(("\ufeff" + r["csv"].lstrip("\ufeff")).encode("utf-8"))
    assert pr.importar_decisoes(pasta, arq)["alteradas"] == 2
    pr.gerar_pagina(cfg, pasta)
    r = _no_navegador(projeto, tmp_path, "")
    assert r["aviso"] == "" and r["csv"] == "" and r["totais"] == [2, 2, 0]

    # decisao guardada e nao importada perde para uma mais nova gravada na proposta
    _no_navegador(projeto, tmp_path, _clicar(deter, "limpar"))
    time.sleep(1.1)
    pr.importar_decisoes(pasta, _csv(projeto, [(deter, "recusada", "limite_errado")]))
    pr.gerar_pagina(cfg, pasta)
    r = _no_navegador(projeto, tmp_path, "")
    assert r["aviso"] == "" and r["csv"] == "" and r["totais"] == [2, 1, 1]


def test_pagina_parcial_leva_a_proposta_inteira_e_mantem_a_chave(projeto):
    cfg, pasta = projeto["cfg"], projeto["pasta"]

    def _partes(**opcoes):
        html = pr.gerar_pagina(cfg, pasta, **opcoes).read_text(encoding="utf-8")
        todas = json.loads(unescape(re.search(r'data-todas="([^"]*)"', html).group(1)))
        return re.search(r'data-chave="(\w+)"', html).group(1), [t[0] for t in todas]

    chave, ids = _partes()
    assert _partes(fonte="radar") == (chave, ids) and len(ids) == 4
    pr.importar_decisoes(pasta, _csv(projeto, [(ids[0], "aceita")]))
    assert _partes(limite=1) == (chave, ids)


def test_nota_de_perda_posterior_a_imagem(projeto):
    _rasters(projeto)
    proposta = pe.ler_proposta(projeto["pasta"])
    deter = proposta.index[proposta["fonte_principal"] == "DETER"][0]
    proposta.loc[deter, ["deter_data_inicio", "deter_data_fim"]] = "2026-10-01"
    pe.gravar_proposta(proposta, projeto["pasta"])
    html = pr.gerar_pagina(projeto["cfg"], projeto["pasta"]).read_text(encoding="utf-8")
    assert html.count("A perda pode ser posterior a esta imagem.") == 1


@pytest.mark.parametrize(
    "corpo, trecho",
    [
        ('{a},aceita,"' + "x" * 140_000 + '",,,\n', "malformado"),
        ('{a},recusada,"aberta,,,\n{b},aceita,,,,\n', "malformado"),
        ('{a},recusada,"aberta,,,\n{b},aceita,fechada",,,\n', "quebra de linha"),
        ("{a},aceita,,,1900-01-01,\n", "decidido_em"),
    ],
)
def test_csv_estragado_cancela_com_mensagem(projeto, corpo, trecho):
    a, b, *_ = _ids(projeto)
    arq = projeto["raiz"] / "ruim.csv"
    texto = ",".join(pe.CABECALHO_CSV) + "\n" + corpo.replace("{a}", a).replace("{b}", b)
    arq.write_text(texto, encoding="utf-8")
    with pytest.raises(ValueError, match=trecho):
        pr.importar_decisoes(projeto["pasta"], arq)
    assert set(pe.ler_proposta(projeto["pasta"])["situacao"]) == {"pendente"}


def test_texto_do_radar_com_duas_epocas(projeto):
    html = pr.gerar_pagina(projeto["cfg"], projeto["pasta"]).read_text(encoding="utf-8")
    assert "indício nas épocas 2025 e 2026; primeira janela comparada: 31/08/2024" in html
    assert "época 2026; janela comparada: 31/08/2024 a 31/08/2026" in html


# --- teclas so no cartao que a pessoa esta vendo ---------------------------------------------

_TECLA = """
    function tecla(k, extra) {
      var alvo = document.activeElement || document.body;
      alvo.dispatchEvent(new KeyboardEvent("keydown",
        Object.assign({key: k, bubbles: true, cancelable: true}, extra || {})));
    }
    var c = document.querySelectorAll(".cartao");
    function ver(i) {
      c[i].scrollIntoView({block: "start"});
      window.dispatchEvent(new Event("scroll"));
    }
    function selos() {
      return Array.from(document.querySelectorAll(".selo")).map(function (b) {
        return b.textContent[0]; }).join("");
    }
    var passos = [];
    function anotar() {
      passos.push(selos() + " " + Array.from(c).findIndex(function (x) {
        return x.classList.contains("atual"); }));
    }
    // cada cartao ocupa uma tela inteira: so um aparece de cada vez
    c.forEach(function (x) { x.style.minHeight = "900px"; });
"""


def _passos(projeto, tmp_path, acoes: str) -> list[str]:
    pr.gerar_pagina(projeto["cfg"], projeto["pasta"])
    fim = 'document.getElementById("pendencias").textContent = passos.join("|");'
    return _no_navegador(projeto, tmp_path, _TECLA + acoes + fim)["aviso"].split("|")


@pytest.mark.skipif(not Path(CHROME).exists(), reason="sem Chrome para o teste de navegador")
def test_tecla_nao_decide_cartao_fora_da_tela(projeto, tmp_path):
    passos = _passos(
        projeto,
        tmp_path,
        """
    // rolou sem a pagina perceber: a tecla so volta ao atual
    ver(0); window.scrollTo(0, document.body.scrollHeight);
    tecla("a"); anotar();
    tecla("a"); anotar();
    // rolagem: o atual passa a ser o cartao na tela
    ver(2); anotar();
    tecla("a"); anotar();
    // tecla presa nao decide
    tecla("a", {repeat: true}); anotar();
    """,
    )
    assert passos == ["PPPP 0", "APPP 1", "APPP 2", "APAP 3", "APAP 3"]


@pytest.mark.skipif(not Path(CHROME).exists(), reason="sem Chrome para o teste de navegador")
def test_teclas_nao_agem_em_campo_selecao_ou_botao(projeto, tmp_path):
    passos = _passos(
        projeto,
        tmp_path,
        """
    ver(0);
    ["responsavel", "f-fonte", "lote"].forEach(function (i) {
      document.getElementById(i).focus(); tecla("a"); });
    anotar();
    document.activeElement.blur(); ver(1); tecla("r"); anotar();
    // o foco fica no cartao e o numero do motivo vale
    passos.push(document.activeElement === c[1] ? "cartao" : "outro");
    c[2].querySelector(".aceitar").focus(); tecla("a"); anotar();
    // campo "outro": clicar nele nao tira o foco, e digitar "a" nao decide
    ver(3); c[3].focus(); tecla("r"); tecla(String(c[3].querySelectorAll(".motivo").length));
    var campo = c[3].querySelector(".outro input");
    campo.click(); tecla("a"); anotar();
    passos.push(document.activeElement === campo ? "campo" : "outro");
    """,
    )
    assert passos == ["PPPP 0", "PPPP 1", "cartao", "PPPP 2", "PPPP 3", "campo"]


def test_pagina_traz_destaque_e_totais_para_tela_estreita(projeto):
    html = pr.gerar_pagina(projeto["cfg"], projeto["pasta"]).read_text(encoding="utf-8")
    assert ".cartao.atual header" in html and "@media (max-width:560px)" in html
    assert 'addEventListener("scroll", acompanhar' in html


@pytest.mark.parametrize(
    "extra_cab, extra_linha, trecho",
    [(["responsavel"], [""], "coluna repetida"), ([], ["sobra"], "mais campos")],
)
def test_csv_que_perderia_texto_e_recusado(projeto, extra_cab, extra_linha, trecho):
    linha = [_ids(projeto)[0], "aceita", "", "setor-a", "", ""]
    arq = projeto["raiz"] / "d.csv"
    arq.write_text(
        ";".join([*pe.CABECALHO_CSV, *extra_cab]) + "\n" + ";".join(linha + extra_linha) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=trecho):
        pr.importar_decisoes(projeto["pasta"], arq)


def test_modelo_antigo_nao_desfaz_decisoes(projeto):
    pasta = projeto["pasta"]
    pr.gerar_pagina(projeto["cfg"], pasta)
    modelo = pasta / pe.ARQ_DECISOES_MODELO
    assert modelo.read_text(encoding="utf-8-sig").startswith(";".join(pe.CABECALHO_CSV))
    pr.importar_decisoes(pasta, _csv(projeto, [(_ids(projeto)[0], "aceita")]))
    with pytest.raises(ValueError, match="voltariam a pendente"):
        pr.importar_decisoes(pasta, modelo)


# --- a pergunta do cartao e a recusa quando as duas imagens podem ser posteriores -----------


def _cartoes_html(html: str) -> dict[str, str]:
    partes = re.findall(r'<article class="cartao".*?</article>', html, re.S)
    return {re.search(r'data-id="([^"]+)"', p).group(1): p for p in partes}


def test_pergunta_e_nota_das_duas_imagens(projeto):
    cfg, pasta = projeto["cfg"], projeto["pasta"]
    sem = pr.gerar_pagina(cfg, pasta).read_text(encoding="utf-8")
    assert sem.count("Sem imagem aqui. A vegetação natural sumiu") == 4
    assert 'data-duas="1"' not in sem and "As duas imagens podem" not in sem

    _rasters(projeto)  # "antes" termina em 31/08/2024
    html = pr.gerar_pagina(cfg, pasta).read_text(encoding="utf-8")
    assert html.count("Na imagem mais recente, a vegetação natural sumiu") == 4
    fontes = pe.ler_proposta(pasta).set_index("id_mancha")
    marcados = {
        fontes.loc[i, "prodes_data_imagem"]
        for i, c in _cartoes_html(html).items()
        if 'data-duas="1"' in c and "As duas imagens podem" in c
    }
    assert marcados == {"2022-08-01"}  # só a perda anterior à imagem "antes"
    assert html.count('data-duas="1"') == 1


def test_aviso_de_perda_antiga_pede_confirmacao_mesmo_sem_data_anterior(projeto):
    _rasters(projeto)
    proposta = pe.ler_proposta(projeto["pasta"])
    deter = proposta.index[proposta["fonte_principal"] == "DETER"][0]
    proposta.loc[deter, "a_conferir"] = "pode_ter_voltado"
    pe.gravar_proposta(proposta, projeto["pasta"])
    html = pr.gerar_pagina(projeto["cfg"], projeto["pasta"]).read_text(encoding="utf-8")
    assert html.count('data-duas="1"') == 2


@pytest.mark.skipif(not Path(CHROME).exists(), reason="sem Chrome para o teste de navegador")
def test_sem_mudanca_visivel_pede_confirmacao(projeto, tmp_path):
    _rasters(projeto)
    passos = _passos(
        projeto,
        tmp_path,
        """
    var i = Array.from(c).findIndex(function (x) { return x.dataset.duas === "1"; });
    function estado() {
      passos.push(c[i].dataset.situacao + " " + (c[i].dataset.motivo || "-") + " " +
        (c[i].querySelector(".confirma").hidden ? "fechada" : "aberta"));
    }
    ver(i); c[i].focus();
    tecla("r"); tecla("1"); estado();
    tecla("1"); estado();                       // apertar o numero de novo nao decide
    tecla("Escape"); estado();
    ver(i); c[i].focus(); tecla("r"); tecla("1"); tecla("v"); estado();
    c[i].querySelector(".limpar").click(); ver(i); c[i].focus();
    tecla("r"); tecla("1"); tecla("a"); estado();
    c[i].querySelector(".limpar").click();
    c[i].querySelector(".recusar").click();
    c[i].querySelector('[data-motivo="sem_mudanca_visivel"]').click(); estado();
    c[i].querySelector(".aberta").click(); estado();
    c[i].querySelector(".recusar").click();
    c[i].querySelector('[data-motivo="sem_mudanca_visivel"]').click();
    c[i].querySelector(".com-vegetacao").click(); estado();
    """,
    )
    assert passos == [
        "pendente - aberta",
        "pendente - aberta",
        "pendente - fechada",
        "recusada sem_mudanca_visivel fechada",
        "aceita - fechada",
        "pendente - aberta",
        "aceita - fechada",
        "recusada sem_mudanca_visivel fechada",
    ]


@pytest.mark.skipif(not Path(CHROME).exists(), reason="sem Chrome para o teste de navegador")
def test_sem_as_duas_imagens_recusa_direto(projeto, tmp_path):
    passos = _passos(
        projeto,
        tmp_path,
        'ver(0); c[0].focus(); tecla("r"); tecla("1"); passos.push(c[0].dataset.situacao);',
    )
    assert passos == ["recusada"]


def test_importacao_conta_perda_antiga_aceita_em_lote(projeto):
    a, b, c, *_ = _ids(projeto)
    proposta = pe.ler_proposta(projeto["pasta"])
    proposta["a_conferir"] = proposta["a_conferir"].astype(object)
    antigas = proposta["id_mancha"].isin([a, b])
    proposta["a_conferir"] = None
    proposta.loc[antigas, "a_conferir"] = "pode_ter_voltado"
    pe.gravar_proposta(proposta, projeto["pasta"])
    linhas = [(a, "aceita", "", "", "", "lote"), (b, "aceita", "", "", "", "individual"),
              (c, "aceita", "", "", "", "lote")]  # fmt: skip
    r = pr.importar_decisoes(projeto["pasta"], _csv(projeto, linhas))
    assert (r["aceitas"], r["antigas_em_lote"]) == (3, 1)
