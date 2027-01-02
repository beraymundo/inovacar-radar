"""Testes de scripts/amostra_pontos_ponte.py (sem internet, geometria inventada)."""

import json
import shutil
import threading
from http.client import HTTPConnection

import numpy as np
import pytest
import shapely

from scripts import amostra_pontos_ponte as ap

VEG = np.array([shapely.box(0, 0, 1000, 1000), shapely.box(2000, 0, 2100, 100)], dtype=object)
MANCHAS = np.array([shapely.box(-300, 0, 400, 500)], dtype=object)


def _sortear(n, semente=1):
    rng = np.random.default_rng(semente)
    return ap.embaralhar(ap.sortear_grupos(VEG, MANCHAS, {ap.PROPOSTA: n, ap.RESTO: n}, rng), rng)


def test_pontos_caem_no_grupo_certo_e_a_pagina_nao_conta():
    pontos = _sortear(30)
    for p in pontos:
        ponto = shapely.Point(p["x"], p["y"])
        assert MANCHAS[0].contains(ponto) == (p["grupo"] == ap.PROPOSTA)
        assert any(v.contains(ponto) for v in VEG)  # a mancha passa da borda; o ponto, não
    assert len({p["grupo"] for p in pontos[:15]}) == 2  # embaralhado
    assert pontos == _sortear(30)
    html = ap._pagina("".join(ap._cartao(p["id"], {}) for p in pontos), 60)
    assert ap.PROPOSTA not in html and ap.RESTO not in html and str(pontos[0]["x"]) not in html


def test_sorteio_impossivel_para():
    with pytest.raises(ValueError, match="manchas"):
        ap.areas_dos_grupos(10, 0)
    with pytest.raises(ValueError, match="sortear"):
        ap.sortear_em(MANCHAS, 2, np.random.default_rng(1), MANCHAS)


def test_divisao_pelo_estado_segue_a_area():
    municipios = {
        "a": {"vegetacao_ha": 1000, "proposta_ha": 0}, "b": {"vegetacao_ha": 100, "proposta_ha": 50}
    }  # fmt: skip
    quantos, areas = ap.dividir(municipios, 200, np.random.default_rng(1))
    assert areas == {ap.PROPOSTA: 50, ap.RESTO: 1050}
    assert quantos["b"][ap.PROPOSTA] == 200 and ap.PROPOSTA not in quantos["a"]
    assert quantos["a"][ap.RESTO] > 180


def test_estado_monta_a_pagina_sem_municipio(tmp_path):
    from inovacar import ponte_esquema as pe
    from tests import ponte_dados as pdd

    proj = pdd.criar_projeto(tmp_path / "origem")
    pe.gravar_proposta(pdd.proposta_sintetica(), proj["pasta"])
    lote = tmp_path / "saidas" / "estado_xx" / "m9999999"
    shutil.copytree(proj["pasta"], lote / "ponte")
    (lote / "ponte" / "proposta.json").write_text(
        json.dumps({"parametros": {"epsg": pdd.EPSG}}), encoding="utf-8"
    )
    base = tmp_path / "dados" / "estado_xx" / "dados" / "base_referencia"
    base.mkdir(parents=True)
    shutil.copyfile(proj["base"], base / "m9999999.gpkg")
    estado = {"status": "ok", "bioma": "cerrado", "vegetacao_ha": 5000, "proposta_ha": 100}
    (lote / "estado.json").write_text(json.dumps(estado), encoding="utf-8")
    d = ap.sortear_estado("XX", "cerrado", tmp_path / "s", 4, 1, 2, tmp_path, lambda p, anos: {})
    assert len(d["pontos"]) == 8 and len(d["sem_imagem"]) == 8
    assert "9999999" not in (tmp_path / "s" / ap.ARQ_PAGINA).read_text("utf-8")
    with pytest.raises(ValueError, match="outra pasta"):
        ap.sortear_estado("XX", "cerrado", tmp_path / "s", 4, 1, 2, tmp_path)
    with pytest.raises(ValueError, match="Nenhum"):
        ap.sortear_estado("XX", "pampa", tmp_path / "t", 4, 1, 2, tmp_path)


def _dados(n=10):
    pontos = [{"id": f"p{i:03d}", "grupo": ap.PROPOSTA if i < n else ap.RESTO, "x": 0, "y": 0}
              for i in range(2 * n)]  # fmt: skip
    return {"pontos": pontos, "areas_ha": {ap.PROPOSTA: 20.0, ap.RESTO: 80.0}}


def test_medida_usa_a_area_como_peso():
    d = _dados()
    # proposta: 2 sim, 7 nao, 1 incerto; resto: 9 sim, 1 nao
    r = ["sim"] * 2 + ["nao"] * 7 + ["incerto"] + ["sim"] * 9 + ["nao"]
    resp = {p["id"]: {"r": v} for p, v in zip(d["pontos"], r, strict=True)}
    m = ap.medir(d, resp)
    assert m["grupos"][ap.PROPOSTA]["com_vegetacao"] == pytest.approx(2 / 9, abs=1e-3)
    assert m["mapa_depois"] == 0.9
    assert m["mapa_antes"] == pytest.approx(0.2 * 2 / 9 + 0.8 * 0.9, abs=1e-3)
    assert m["diferenca"] == pytest.approx(m["mapa_depois"] - m["mapa_antes"], abs=2e-3)
    assert m["diferenca_ic95"][0] < m["diferenca"] < m["diferenca_ic95"][1]
    vazio = ap.medir(d, {})
    assert vazio["mapa_antes"] is None and "diferenca" not in vazio


def test_wilson():
    assert ap.wilson(0, 0) is None
    assert ap.wilson(5, 10) == [0.237, 0.763]


def test_servidor_guarda_retoma_e_recusa(tmp_path):
    d = _dados(2)
    (tmp_path / ap.ARQ_PONTOS).write_text(json.dumps(d), encoding="utf-8")
    (tmp_path / ap.ARQ_PAGINA).write_text("<p>ok</p>", encoding="utf-8")
    s = ap.fazer_servidor(tmp_path, "127.0.0.1", 0)
    t = threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.05})
    t.start()

    def pedir(caminho, corpo=None, cab=None):
        c = HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
        c.request("GET" if corpo is None else "POST", caminho, corpo, cab or {})
        r = c.getresponse()
        saida = r.status, r.read().decode()
        c.close()
        return saida

    try:
        assert pedir("/") == (200, "<p>ok</p>") and pedir("/respostas") == (200, "{}")
        assert pedir("/pontos.json")[0] == 404
        bom = json.dumps({"p001": {"r": "sim", "t": "x"}})
        assert pedir("/salvar", bom)[0] == 200
        assert json.loads(pedir("/respostas")[1])["p001"]["r"] == "sim"
        for ruim in ('{"p999": {"r": "sim"}}', '{"p001": {"r": "talvez"}}', "[]", "x"):
            assert pedir("/salvar", ruim)[0] == 400
        assert pedir("/salvar", bom, {"Origin": "http://outro.exemplo"})[0] == 403
        assert json.loads(pedir("/respostas")[1]).keys() == {"p001"}
    finally:
        s.shutdown()
        t.join()
        s.server_close()
