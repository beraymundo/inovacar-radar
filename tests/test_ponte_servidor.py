"""Testes de `inovacar ponte servir` (só 127.0.0.1, proposta inventada, sem internet)."""

import json
import re
import threading
from http.client import HTTPConnection

import pytest

from inovacar import ponte_cli
from inovacar import ponte_esquema as pe
from inovacar import ponte_revisao as pr
from inovacar import ponte_servidor as ps
from inovacar.configuracao import carregar
from tests import ponte_dados as pd_


class Relogio:
    def __init__(self):
        self.agora = 1000.0

    def __call__(self):
        return self.agora


def _projeto(tmp_path, proposta=None):
    proj = pd_.criar_projeto(tmp_path)
    pe.gravar_proposta(pd_.proposta_sintetica() if proposta is None else proposta, proj["pasta"])
    proj["cfg"] = carregar(proj["config"])
    return proj


@pytest.fixture
def projeto(tmp_path):
    return _projeto(tmp_path)


def _por_area(pasta) -> list[str]:
    p = pe.ler_proposta(pasta).sort_values(["area_ha", "id_mancha"], ascending=[False, True])
    return list(p["id_mancha"])


def _id(pasta, aviso="pode_ter_voltado") -> str:
    p = pe.ler_proposta(pasta)
    return p.loc[p["a_conferir"].fillna("").str.contains(aviso), "id_mancha"].iloc[0]


@pytest.fixture
def abrir(projeto):
    criadas = []

    def _abrir(**opcoes):
        r = ps.Revisao(projeto["pasta"], **opcoes)
        criadas.append(r)
        return r

    yield _abrir
    for r in criadas:
        r.fechar()


def _grupos(n_por_grupo: int):
    """Proposta com dois grupos (PRODES e DETER de 2026), quadrados de 100 m em fila."""
    linhas = []
    for i in range(n_por_grupo):
        for j, fonte in enumerate(("PRODES", "DETER")):
            x, y = 100 + 120 * (i % 15), 100 + 600 * j + 120 * (i // 15)
            linhas.append(pd_._linha(fonte, 2026, (x, y, x + 100, y + 100)))
    return pe.montar_proposta(linhas, crs=pd_.CRS)


# --- reservas e decisões ------------------------------------------------------------------


def test_dois_analistas_ao_mesmo_tempo_nao_recebem_a_mesma(tmp_path):
    proj = _projeto(tmp_path, _grupos(50))
    r = ps.Revisao(proj["pasta"], lote=5)
    try:
        nomes = [f"setor-{n}" for n in range(8)]
        largada = threading.Barrier(len(nomes))

        def _um(nome):
            largada.wait()
            r.entrar(nome)
            for ident in r.do_analista(nome)[:3]:
                r.decidir(nome, ident, "aceita")
            r.pegar_mais(nome)

        linhas = [threading.Thread(target=_um, args=(n,)) for n in nomes]
        for t in linhas:
            t.start()
        for t in linhas:
            t.join()
        lotes = [set(r.do_analista(n)) for n in nomes]
        juntas = [i for lote in lotes for i in lote]
        assert len(juntas) == len(set(juntas)) and len(juntas) == 7 * len(nomes)
        assert len(r.linhas) == 3 * len(nomes)
        assert len(pr._ler_csv(r.arquivo)) == 3 * len(nomes)
    finally:
        r.fechar()


def test_lote_pelas_maiores_e_reserva_expira(projeto, abrir):
    relogio = Relogio()
    r = abrir(lote=2, reserva_s=100, relogio=relogio)
    ordem = _por_area(projeto["pasta"])
    assert r.entrar("Ana")["novas"] == 2 and r.do_analista("ana") == ordem[:2]
    r.entrar("bia")
    assert r.do_analista("bia") == ordem[2:]
    assert r.entrar("Ana")["novas"] == 0  # já tem pendentes: não acumula
    with pytest.raises(ps.Recusa, match="reservada para outra"):
        r.decidir("bia", ordem[0], "aceita")
    relogio.agora += 101
    assert r.do_analista("ana") == []
    r.decidir("bia", ordem[0], "aceita")  # a reserva venceu e ninguém tinha decidido
    with pytest.raises(ps.Recusa, match="já decidiu"):
        r.decidir("ana", ordem[0], "recusada", "limite_errado")


def test_decidir_renova_a_reserva_e_pegar_mais_tem_teto(projeto, abrir):
    relogio = Relogio()
    r = abrir(lote=1, reserva_s=100, relogio=relogio)
    ordem = _por_area(projeto["pasta"])
    r.entrar("ana")
    for _ in range(2):
        r.pegar_mais("ana")
    with pytest.raises(ps.Recusa, match="muitas manchas pendentes"):
        r.pegar_mais("ana")
    relogio.agora += 90
    r.decidir("ana", ordem[0], "aceita")
    relogio.agora += 90
    assert r.do_analista("ana") == ordem[:3]
    r.pegar_mais("ana")  # a decidida sai do lote e entra a que faltava
    assert r.do_analista("ana") == ordem[1:]
    assert "Não há mais" in r.pegar_mais("bia")["aviso"]


def test_decisao_persiste_e_volta_ao_reiniciar(projeto, abrir):
    a, b, *_ = _por_area(projeto["pasta"])
    r = abrir()
    r.decidir("ana", a, "recusada", "outro: =1+1")
    r.decidir("ana", b, "aceita")
    r.decidir("ana", b, "pendente")  # limpar tira do arquivo
    bruto = r.arquivo.read_bytes().decode("utf-8-sig")
    assert bruto.startswith(";".join(pe.CABECALHO_CSV)) and b not in bruto
    with pytest.raises(ValueError, match="Já há um"):
        ps.Revisao(projeto["pasta"])  # trinco: um servidor por pasta
    r.fechar()
    outro = abrir()
    assert outro.linhas[a]["motivo"] == "outro: =1+1" and outro.linhas[a]["responsavel"] == "ana"
    assert a not in outro.fila() and b in outro.fila()
    # nada foi para a proposta antes da importação
    assert set(pe.ler_proposta(projeto["pasta"])["situacao"]) == {"pendente"}


def test_importacao_pelo_caminho_de_sempre(projeto, abrir):
    a, b, *_ = _por_area(projeto["pasta"])
    r = abrir()
    r.decidir("ana", a, "aceita")
    r.decidir("bia", b, "recusada", "vegetacao_voltou")
    saida = r.importar()
    assert saida["alteradas"] == 2 and not r.arquivo.exists() and r.linhas == {}
    assert (projeto["pasta"] / saida["guardado"]).exists()
    g = pe.ler_proposta(projeto["pasta"]).set_index("id_mancha")
    assert g.loc[a, "situacao"] == "aceita" and g.loc[b, "responsavel"] == "bia"
    assert (projeto["pasta"] / pe.ARQ_DECISOES_LOG).exists()
    with pytest.raises(ps.Recusa, match="já está decidida na proposta"):
        r.decidir("ana", a, "pendente")
    assert r.importar()["alteradas"] == 0


def test_decisao_feita_por_fora_depois_vale_mais(projeto, abrir, tmp_path):
    a, b, *_ = _por_area(projeto["pasta"])
    r = abrir()
    r.decidir("ana", a, "aceita")
    r.decidir("ana", b, "aceita")
    fora = tmp_path / "fora.csv"
    fora.write_text(
        ",".join(pe.CABECALHO_CSV) + f"\n{a},recusada,limite_errado,setor,2030-01-01T10:00:00,\n",
        encoding="utf-8",
    )
    pr.importar_decisoes(projeto["pasta"], fora)
    # a tela e o painel já mostram a decisão mais nova, antes de importar
    assert r.resumo()["situacoes"]["recusada"][0] == 1
    saida = r.importar()
    assert (saida["superadas"], saida["alteradas"]) == (1, 1)
    g = pe.ler_proposta(projeto["pasta"]).set_index("id_mancha")
    assert g.loc[a, "situacao"] == "recusada" and g.loc[b, "situacao"] == "aceita"
    copias = list(projeto["pasta"].glob("decisoes_servidor_antes_*.csv"))
    assert len(copias) == 1 and a in copias[0].read_text("utf-8-sig")


@pytest.mark.parametrize(
    "args, trecho",
    [
        (("talvez",), "Situação"),
        (("recusada",), "Motivo"),
        (("recusada", "outro"), "Motivo"),
        (("recusada", "porque sim"), "Motivo"),
        (("recusada", "outro: a\nb"), "Motivo"),
        (("recusada", "outro: CPF " + "0" * 11), "parece conter"),
        (("recusada", "outro: " + "x" * 200), "200"),
        (("aceita", "", "tudo"), "Modo"),
        (("aceita", "", "lote"), "lote"),  # a mancha é de perda antiga
        (("aceita", None), "tipo errado"),
    ],
)
def test_decisao_invalida_nao_grava(projeto, abrir, args, trecho):
    r = abrir()
    with pytest.raises(ps.Recusa, match=trecho):
        r.decidir("ana", _id(projeto["pasta"]), *args)
    assert r.linhas == {} and not r.arquivo.exists()


@pytest.mark.parametrize(
    "apelido",
    ["", "a", "x" * 31, "<b>", "=soma", "ana@exemplo", "0" * 11, "a;b", 5, None],
)
def test_apelido_recusado(projeto, abrir, apelido):
    with pytest.raises(ps.Recusa):
        abrir().entrar(apelido)


def test_limite_de_analistas(projeto, abrir):
    r = abrir(lote=1)
    for n in range(ps.MAX_ANALISTAS):
        r.entrar(f"setor {n}")
    with pytest.raises(ps.Recusa, match="Limite"):
        r.entrar("mais um")


# --- painel e ordem ------------------------------------------------------------------------


def test_painel_sem_porcentagem_com_pouca_decisao(projeto, abrir):
    a, b, *_ = _por_area(projeto["pasta"])
    r = abrir()
    r.decidir("ana", a, "recusada", "limite_errado")
    r.decidir("ana", b, "aceita")
    resumo = r.resumo()
    assert resumo["situacoes"]["pendente"][0] == 2 and resumo["nao_importadas"] == 2
    assert resumo["analistas"]["ana"]["recusada"] == 1 and resumo["motivos"] == {"limite_errado": 1}
    assert resumo["mediana_s"] is not None and resumo["mediana_s"] < 5
    html = ps.pagina_painel("Area", resumo, "area", coordena=False)
    assert "1 de 1 recusadas (menos de 10 decisões: sem porcentagem)" in html
    assert "%)" not in html and "Importar" not in html
    assert "Importar as decisões agora" in ps.pagina_painel("Area", resumo, "area", coordena=True)
    assert ps.texto_taxa(3, 12) == "3 de 12 recusadas (25%)"


def test_painel_escapa_apelido_vindo_de_fora(projeto, abrir):
    a = _por_area(projeto["pasta"])[0]
    proposta = pe.ler_proposta(projeto["pasta"])
    i = proposta.index[proposta["id_mancha"] == a][0]
    proposta.loc[i, ["situacao", "responsavel", "modo_decisao"]] = [
        "aceita", "<script>x</script>", "individual",
    ]  # fmt: skip
    pe.gravar_proposta(proposta, projeto["pasta"])
    html = ps.pagina_painel("Area", abrir().resumo(), "area", coordena=False)
    assert "<script>x" not in html and "&lt;script&gt;x" in html


def test_ordem_por_aprendizado_so_com_dez_decisoes(tmp_path):
    proj = _projeto(tmp_path, _grupos(12))
    p = pe.ler_proposta(proj["pasta"])
    fonte = dict(zip(p["id_mancha"], p["fonte_principal"], strict=True))
    r = ps.Revisao(proj["pasta"], ordem="aprendizado")
    try:
        por_area = sorted(fonte)  # mesma área: desempata pelo id
        assert r.fila() == por_area
        deter = [i for i in por_area if fonte[i] == "DETER"]
        prodes = [i for i in por_area if fonte[i] == "PRODES"]
        for ident in deter[:9]:
            r.decidir("ana", ident, "aceita")
        assert r.fila() == [i for i in por_area if i not in deter[:9]]  # 9 não bastam
        r.decidir("ana", deter[9], "aceita")
        assert r.fila()[:2] == deter[10:]  # DETER: 0 de 10 recusadas
        for ident in prodes[:10]:
            r.decidir("ana", ident, "recusada", "sem_mudanca_visivel")
        assert r.fila() == deter[10:] + prodes[10:]  # PRODES: 10 de 10, depois
        assert set(r.fila()) == set(deter[10:] + prodes[10:])  # só muda a ordem
    finally:
        r.fechar()
    area = ps.Revisao(proj["pasta"])
    try:
        assert area.fila() == sorted(deter[10:] + prodes[10:])
    finally:
        area.fechar()


# --- rede --------------------------------------------------------------------------------


@pytest.fixture
def site(projeto):
    s = ps.Site(projeto["cfg"], projeto["pasta"], None, "127.0.0.1", 0, lote=2)
    t = threading.Thread(target=s.httpd.serve_forever, kwargs={"poll_interval": 0.05})
    t.start()
    yield s
    s.httpd.shutdown()
    t.join()
    s.fechar()


def _http(site, caminho, corpo=None, cabecalhos=None, metodo=None):
    c = HTTPConnection("127.0.0.1", site.porta, timeout=20)
    cab = dict(cabecalhos or {})
    if corpo is not None and not isinstance(corpo, bytes):
        corpo = json.dumps(corpo).encode()
        cab.setdefault("Content-Type", "application/json")
    c.request(metodo or ("POST" if corpo is not None else "GET"), caminho, corpo, cab)
    r = c.getresponse()
    dados = r.read().decode("utf-8")
    c.close()
    return r.status, dict(r.getheaders()), dados


def test_rotas_e_cabecalhos(site, projeto):
    raiz = f"/{site.codigo}/"
    status, cab, html = _http(site, raiz)
    assert status == 200 and cab["Cache-Control"] == "no-store"
    assert "connect-src 'self'" in cab["Content-Security-Policy"]
    assert _http(site, raiz + "api/entrar", {"apelido": "ana"})[0] == 200
    status, cab, html = _http(site, raiz + "revisar?apelido=ana")
    assert status == 200 and html.count('<article class="cartao"') == 2
    assert 'data-servidor="1"' in html and "connect-src 'self'" in html
    assert 'id="exportar"' not in html and 'id="mais"' in html
    assert ".celular .acoes{position:fixed" in html and "max-width:560px" in html
    assert not re.search(r"(src|href)\s*=\s*[\"']?\s*(https?:)?//", html)
    assert _http(site, raiz + "painel")[0] == 200
    assert _http(site, f"/{site.codigo}")[0] == 302
    assert "Importar as decisões agora" in _http(site, f"/{site.codigo_coordena}/painel")[2]
    for ruim in (
        "/", "/painel", "/errado/", raiz + "proposta.gpkg", raiz + "../proposta.gpkg",
        raiz + "decisoes_servidor.csv", f"/{site.codigo_coordena}/revisar?apelido=ana",
    ):  # fmt: skip
        assert _http(site, ruim)[0] == 404, ruim


def test_links_simples(projeto):
    s = ps.Site(projeto["cfg"], projeto["pasta"], None, "127.0.0.1", 0, links_simples=True)
    t = threading.Thread(target=s.httpd.serve_forever, kwargs={"poll_interval": 0.05})
    t.start()
    try:
        for de, para in (("/", "/analista/"), ("/analista", "/analista/"), ("/painel", "/painel/")):
            status, cab, _ = _http(s, de)
            assert (status, cab["Location"]) == (302, para)
        assert 'id="entrar"' in _http(s, "/analista/")[2]
        assert "Importar as decisões agora" in _http(s, "/painel/")[2]
        assert "Importar as decisões agora" not in _http(s, "/analista/painel")[2]
        assert _http(s, "/analista/api/importar", {})[0] == 404
        assert _http(s, "/painel/api/importar", {})[0] == 200
        assert _http(s, "/outro")[0] == 404
    finally:
        s.httpd.shutdown()
        t.join()
        s.fechar()


def test_decisao_e_importacao_pela_rede(site, projeto):
    raiz = f"/{site.codigo}/"
    a = _por_area(projeto["pasta"])[0]
    pedido = {"apelido": "ana", "id": a, "situacao": "aceita"}
    origem = {"Origin": f"http://127.0.0.1:{site.porta}"}
    assert _http(site, raiz + "api/decidir", pedido, origem)[0] == 200
    status, _, corpo = _http(site, raiz + "api/decidir", {**pedido, "apelido": "bia"})
    assert status == 409 and json.loads(corpo)["atual"]["situacao"] == "aceita"
    # o link dos analistas não importa
    assert _http(site, raiz + "api/importar", {})[0] == 404
    status, _, corpo = _http(site, f"/{site.codigo_coordena}/api/importar", {})
    assert status == 200 and json.loads(corpo)["alteradas"] == 1


@pytest.mark.parametrize(
    "corpo, cabecalhos, esperado",
    [
        (None, {"Origin": "http://outro.exemplo"}, 403),
        (None, {"Origin": "null"}, 403),
        (b"{}", {"Content-Type": "text/plain"}, 415),
        (b"{}", {}, 415),
        (b"nao e json", {"Content-Type": "application/json"}, 400),
        (b"[1]", {"Content-Type": "application/json"}, 400),
        (b"x" * 5000, {"Content-Type": "application/json"}, 413),
        ({"apelido": "ana", "id": "P2000-0000000000", "situacao": "aceita"}, {}, 404),
        ({"apelido": "ana", "id": ["x"], "situacao": "aceita"}, {}, 400),
        ({"apelido": "<img>", "id": "x", "situacao": "aceita"}, {}, 400),
    ],
)
def test_pedidos_rejeitados(site, projeto, corpo, cabecalhos, esperado):
    if corpo is None:
        corpo = {"apelido": "ana", "id": _por_area(projeto["pasta"])[0], "situacao": "aceita"}
    assert _http(site, f"/{site.codigo}/api/decidir", corpo, cabecalhos)[0] == esperado
    assert site.revisao.linhas == {} and not site.revisao.arquivo.exists()


def test_porta_ocupada(site, tmp_path):
    outro = _projeto(tmp_path / "outro")
    with pytest.raises(ValueError, match="Não consegui abrir"):
        ps.Site(outro["cfg"], outro["pasta"], None, "127.0.0.1", site.porta)
    ps.Revisao(outro["pasta"]).fechar()  # o trinco foi solto


def test_pagina_local_nao_muda_com_o_servidor(projeto):
    html = pr.gerar_pagina(projeto["cfg"], projeto["pasta"]).read_text(encoding="utf-8")
    assert "connect-src" not in html and "data-servidor=" not in html
    assert ".celular" not in html
    assert 'id="exportar"' in html and 'id="mais"' not in html and html.count("<script>") == 1


@pytest.mark.parametrize("endereco, avisa", [("127.0.0.1", False), ("0.0.0.0", True)])
def test_comando_avisa_e_importa_no_ctrl_c(projeto, monkeypatch, capsys, endereco, avisa):
    a = _por_area(projeto["pasta"])[0]

    class Falso(ps.Site):
        def __init__(self, cfg, pasta, ponte, _endereco, _porta, **opcoes):
            super().__init__(cfg, pasta, ponte, "127.0.0.1", 0, **opcoes)

            def _serve():
                self.revisao.decidir("ana", a, "aceita")
                raise KeyboardInterrupt

            self.httpd.serve_forever = _serve

    monkeypatch.setattr(ps, "Site", Falso)
    assert ponte_cli.main(
        ["servir", "--config", str(projeto["config"]), "--endereco", endereco]
    ) == 0  # fmt: skip
    saida = capsys.readouterr().out
    assert "Não há senha própria" in saida and "Importadas 1 linhas" in saida
    assert ("atrás do login do órgão" in saida) == avisa
    g = pe.ler_proposta(projeto["pasta"]).set_index("id_mancha")
    assert g.loc[a, "situacao"] == "aceita"
    assert not (projeto["pasta"] / "versoes").exists()  # o site não mexe no mapa


def test_grupo_sem_dados_vem_antes_do_mais_recusado_que_a_media(tmp_path):
    proj = _projeto(tmp_path, _grupos(12))
    p = pe.ler_proposta(proj["pasta"])
    fonte = dict(zip(p["id_mancha"], p["fonte_principal"], strict=True))
    r = ps.Revisao(proj["pasta"], ordem="aprendizado")
    try:
        deter = sorted(i for i in fonte if fonte[i] == "DETER")
        prodes = sorted(i for i in fonte if fonte[i] == "PRODES")
        r.decidir("ana", deter[0], "aceita")
        for ident in prodes[:10]:
            r.decidir("ana", ident, "recusada", "sem_mudanca_visivel")
        assert r.fila() == deter[1:] + prodes[10:]
    finally:
        r.fechar()
