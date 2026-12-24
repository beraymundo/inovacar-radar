"""Testes das partes puras do gerador de vídeo (sem internet, sem Chrome, sem Piper)."""
import sys
import wave
from pathlib import Path

import pytest

VIDEO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VIDEO))

import gerar_video as gv  # noqa: E402
import narrar  # noqa: E402


def test_pronuncia_basica():
    dic = {"CAR": "car", "Sicar": "sicár", "NDVI": "ene dê vê í"}
    assert narrar.aplicar_pronuncia("O CAR e o Sicar usam NDVI.", dic) == \
        "O car e o sicár usam ene dê vê í."


def test_pronuncia_palavra_inteira_e_maiusculas():
    dic = {"CAR": "car"}
    assert narrar.aplicar_pronuncia("CARRO e car", dic) == "CARRO e car"


def test_pronuncia_chave_mais_longa_primeiro():
    dic = {"Sentinel": "sentinel", "Sentinel-2": "sentinel dois"}
    assert narrar.aplicar_pronuncia("Imagens do Sentinel-2.", dic) == "Imagens do sentinel dois."


def test_pronuncia_arquivo_padrao():
    dic = narrar.carregar_pronuncia()
    assert dic["MapBiomas"] == "mépi baiômas"
    assert narrar.aplicar_pronuncia("PRODES", dic) == "pródes"


def test_pronuncia_arquivo_inexistente(tmp_path):
    assert narrar.carregar_pronuncia(tmp_path / "nao.yaml") == {}


def test_comando_piper_nao_importa_biblioteca():
    cmd = narrar.comando_piper(Path("m.onnx"), Path("s.wav"))
    assert cmd[1:3] == ["-m", "piper"] and "m.onnx" in cmd
    assert "piper" not in sys.modules


def test_duracao_wav(tmp_path):
    f = tmp_path / "a.wav"
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 16000)
    assert narrar.duracao_wav(f) == pytest.approx(2.0)


def test_duracao_cena():
    assert gv.duracao_cena(3.0, {}) == pytest.approx(3.6)
    assert gv.duracao_cena(3.0, {"pausa": 1}) == pytest.approx(4.0)


def test_ler_roteiro(tmp_path):
    r = tmp_path / "r.yaml"
    r.write_text("cenas:\n  - html: a.html\n    texto: Oi\n", encoding="utf-8")
    assert gv.ler_roteiro(r)["cenas"][0]["texto"] == "Oi"
    r.write_text("cenas:\n  - html: a.html\n", encoding="utf-8")
    with pytest.raises(ValueError):
        gv.ler_roteiro(r)
    r.write_text("titulo: x\n", encoding="utf-8")
    with pytest.raises(ValueError):
        gv.ler_roteiro(r)


def test_roteiros_do_repositorio_validos():
    for nome in ("roteiro_demo.yaml", "roteiro_mapa.yaml"):
        assert gv.ler_roteiro(VIDEO / nome)["cenas"]


def test_url_da_cena(tmp_path):
    assert gv.url_da_cena("https://x.org/a", tmp_path) == "https://x.org/a"
    assert gv.url_da_cena("a.html", tmp_path).startswith("file:///")


def test_descobrir_variaveis_do_mapa():
    import gerar_quadros_prototipo as gq

    html = """
    var map_ab12 = L.map("map_ab12", {});
    var tile_layer_01 = L.tileLayer(
        "https://tile.openstreetmap.org/{z}/{x}/{y}.png", {});
    var tile_layer_02 = L.tileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/{z}/{y}/{x}", {});
    var layer_control_x_layers = {
        base_layers : { "openstreetmap" : tile_layer_01, "Imagem de satelite" : tile_layer_02, },
        overlays :  {
            "Vegetacao nativa da base" : image_overlay_a1,
            "Base atualizada (verde = mantida, vermelho = perda)" : image_overlay_a2,
            "Cor natural antes" : image_overlay_a3,
            "Cor natural depois" : image_overlay_a4,
            "Limite municipal" : geo_json_b1,
            "Imoveis com perda (prioridade)" : geo_json_b2,
            "Perda detectada" : geo_json_b3,
        },
    };
    """
    v = gq.descobrir_variaveis(html)
    assert v == {"mapa": "map_ab12", "osm": "tile_layer_01", "sat": "tile_layer_02",
                 "base": "image_overlay_a1", "atual": "image_overlay_a2",
                 "rgb_antes": "image_overlay_a3", "rgb_depois": "image_overlay_a4",
                 "lim": "geo_json_b1", "imo": "geo_json_b2", "per": "geo_json_b3"}
    js = gq._js(v, "estado(0);")
    assert "M=map_ab12" in js and "IMO=geo_json_b2" in js


def test_descobrir_variaveis_sem_camadas_extras_e_erro():
    import gerar_quadros_prototipo as gq

    html = ('var map_1f = L.map("m");\nvar tile_layer_9 = L.tileLayer(\n"https://x/World_Imagery/{z}");'
            '\noverlays : { "Limite municipal" : geo_json_7, },')
    v = gq.descobrir_variaveis(html)
    assert v["lim"] == "geo_json_7" and "imo" not in v
    assert "IMO=null" in gq._js(v, "")
    with pytest.raises(ValueError):
        gq.descobrir_variaveis("<html></html>")


def test_piper_recebe_utf8(monkeypatch, tmp_path):
    """O processo do Piper tem de rodar em UTF-8 (senão fala "A til libra" no lugar de "ão")."""
    import narrar

    visto = {}

    def falso(cmd, input, capture_output, env):
        visto["env"] = env
        (tmp_path / "v.wav").write_bytes(b"x")

        class R:
            returncode = 0
            stderr = b""

        return R()

    monkeypatch.setattr(narrar.subprocess, "run", falso)
    narrar.sintetizar_piper("não", tmp_path / "v.wav")
    assert visto["env"]["PYTHONUTF8"] == "1"
    assert visto["env"]["PYTHONIOENCODING"] == "utf-8"


def test_classes_indicio():
    import numpy as np
    from gerar_imagens_v2 import classes_indicio

    a = np.array([[1, 1, 0, 0]], "uint8")
    b = np.array([[1, 0, 1, 0]], "uint8")
    assert classes_indicio(a, b).tolist() == [[2, 1, 3, 0]]


def test_pintar_mistura_cor():
    import numpy as np
    from gerar_imagens_v2 import pintar

    rgb = np.zeros((1, 2, 3), "uint8")
    m = np.array([[1.0, 0.0]])
    out = pintar(rgb, m, (200, 100, 0), 0.5)
    assert out[0, 0].tolist() == [100, 50, 0] and out[0, 1].tolist() == [0, 0, 0]


def test_terminal_omite_comandos_em_desenvolvimento():
    from capturar_terminal import sem_omitidas

    texto = "usage: x {mosaico,autorizacoes}\n    mosaico  Etapa\n    autorizacoes  Etapa"
    assert sem_omitidas(texto) == ["    mosaico  Etapa"]


def test_pronuncia_inpe_e_notebook():
    d = narrar.carregar_pronuncia()
    assert narrar.aplicar_pronuncia("O INPE", d) == "O ímpi"
    assert narrar.aplicar_pronuncia("um notebook", d) == "um nôutibuk"


def test_gravacao_para_sem_os_ids_das_manchas(monkeypatch):
    import gravar_ponte as gp

    monkeypatch.setattr(gp, "PRELIMINAR", "x")
    monkeypatch.setattr(gp, "ANTIGA", "")
    monkeypatch.setattr(gp, "RECENTE", "")
    with pytest.raises(SystemExit) as erro:
        gp.exigir_manchas()
    assert "INOVACAR_MANCHA_ANTIGA, INOVACAR_MANCHA_RECENTE" in str(erro.value)
    monkeypatch.setattr(gp, "ANTIGA", "y")
    monkeypatch.setattr(gp, "RECENTE", "z")
    gp.exigir_manchas()


def test_responsavel_conferido_no_csv_e_na_proposta(tmp_path, monkeypatch):
    import gravar_ponte as gp
    import pandas as pd

    from inovacar import ponte_esquema as pe

    csv = tmp_path / "d.csv"
    csv.write_text(f"id_mancha,responsavel\na,{gp.RESPONSAVEL}\n", encoding="utf-8-sig")
    tabela = pd.DataFrame({"id_mancha": ["a"], "responsavel": [gp.RESPONSAVEL]})
    monkeypatch.setattr(pe, "ler_proposta", lambda pasta: tabela)
    assert gp.conferir_responsavel(csv, tmp_path) == 1
    tabela["responsavel"] = None
    with pytest.raises(RuntimeError):
        gp.conferir_responsavel(csv, tmp_path)

