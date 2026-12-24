"""Testes da revisao da ponte: pagina local e importacao das decisoes (sem internet)."""

import csv
import io
import json
import re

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
    assert modelo.startswith(b"\xef\xbb\xbf" + ",".join(pe.CABECALHO_CSV).encode())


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
    assert "1 das 4 manchas" in html and 'data-fora-n="3"' in html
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
    pr.importar_decisoes(pasta, _csv(projeto, [(a, "pendente")]))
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


@pytest.mark.parametrize(
    "valor",
    [
        "111.222.333-44",
        "CPF 11122233344",
        "11.222.333/0001-44",
        "fulano@exemplo.org",
        "MA-2105922-0123456789ABCDEF0123456789ABCDEF",
        "ma-2105922-0123.4567.89AB.CDEF.0123.4567.89AB.CDEF",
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
