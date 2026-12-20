import csv
import json

from inovacar.relatorio import anonimizar_linhas, gerar_relatorio

LINHAS = [
    {"ordem": "1", "cod_imovel": "MA-111-AAA", "area_imovel_ha": "100", "perda_ha": "5",
     "perda_pct": "5", "prioridade": "alta"},
    {"ordem": "2", "cod_imovel": "MA-222-BBB", "area_imovel_ha": "50", "perda_ha": "1",
     "perda_pct": "2", "prioridade": "media"},
]  # fmt: skip


def _pasta(tmp_path):
    with open(tmp_path / "imoveis_prioridade.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(LINHAS[0]))
        w.writeheader()
        w.writerows(LINHAS)
    return tmp_path


def test_anonimizar():
    r = anonimizar_linhas(LINHAS)
    assert [x["cod_imovel"] for x in r] == ["Imovel 01", "Imovel 02"]
    assert LINHAS[0]["cod_imovel"] == "MA-111-AAA"


def test_relatorio_real_e_anonimo(tmp_path):
    p = _pasta(tmp_path)
    (p / "mapa.png").write_bytes(b"\x89PNG\r\n")
    (p / "acuracia.json").write_text(
        json.dumps({"teste_resumo": {"precisao": 0.9, "revocacao": 0.5, "f1": 0.64}}),
        encoding="utf-8",
    )
    resumo = {"indice_defasagem_pct": 5.5, "vegetacao_removida_ha": 1, "vegetacao_base_ha": 18}
    h = gerar_relatorio(p, "Lagoa do Mato", "2024-2025", "MapBiomas 2023",
                        resumo_base=resumo, data="2026-12-19")  # fmt: skip
    txt = h.read_text(encoding="utf-8")
    assert "MA-111-AAA" in txt and "data:image/png;base64" in txt
    assert "5.5 %" in txt and "PRODES/INPE" in txt and "nao prova irregularidade" in txt
    assert not (p / "imoveis_prioridade_anonimizado.csv").exists()
    h = gerar_relatorio(p, "Lagoa do Mato", "2024-2025", "MapBiomas 2023", anonimizar=True)
    txt = h.read_text(encoding="utf-8")
    assert "MA-111-AAA" not in txt and "Imovel 01" in txt
    assert "MA-222-BBB" not in (p / "imoveis_prioridade_anonimizado.csv").read_text(
        encoding="utf-8"
    )


def test_relatorio_sem_opcionais(tmp_path):
    h = gerar_relatorio(_pasta(tmp_path), "X", "e", "b")
    txt = h.read_text(encoding="utf-8")
    assert "nao medida" in txt and "nao calculado" in txt and "Mapa nao disponivel" in txt
