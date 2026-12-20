"""Testes do cruzamento com autorizacoes do Sinaflor: offline, geometrias sinteticas."""

import json
from types import SimpleNamespace

import geopandas as gpd
import pandas as pd
import pytest
import yaml
from shapely.geometry import Point, box

from inovacar import autorizacoes as au
from inovacar import cli, fontes

EPSG = 31983
X0, Y0 = 500000.0, 9000000.0


def quadrado(x, y, lado=100.0):
    return box(X0 + x, Y0 + y, X0 + x + lado, Y0 + y + lado)  # 100 x 100 m = 1 ha


def cfg_falsa():
    """Epocas: validacao 2024-08-31 -> 2025-08-31; atual 2024-08-31 -> 2026-08-31."""
    eps = {
        "validacao": SimpleNamespace(base=("2024-06-01", "2024-08-31"),
                                     final=("2025-06-01", "2025-08-31")),
        "atual": SimpleNamespace(base=("2024-06-01", "2024-08-31"),
                                 final=("2026-06-01", "2026-08-31")),
    }
    return SimpleNamespace(
        epocas=eps, rotulo_epoca=lambda n: eps[n].final[1][:4], epsg=EPSG
    )


def autorizacao(geom, ini="2025-01-01", fim="2026-01-01", tipo="Uso Alternativo do Solo",
                status="Autorização Emitida", oid=1):
    return {"objectid": oid, "tipo_atividade": tipo, "status_autorizacao": status,
            "dt_valid_inicio": ini, "dt_valid_fim": fim, "geometry": geom}


def gdf_aut(linhas):
    return gpd.GeoDataFrame(linhas, geometry="geometry", crs=f"EPSG:{EPSG}")


# ------------------------------------------------------------------ regras simples


def test_tipo_e_status():
    assert au.eh_supressao("Uso Alternativo do Solo")
    assert au.eh_supressao("Autorização de Supressão de Vegetação")
    assert au.eh_supressao("ASV")
    assert not au.eh_supressao("Plano de Manejo Florestal Sustentável")
    assert not au.eh_supressao(None)
    assert au.esta_ativa("Autorização Emitida")
    assert not au.esta_ativa("Cancelada")
    assert not au.esta_ativa("Suspensão")


@pytest.mark.parametrize(
    "vig,sem,esperado",
    [
        (0.80, 0.0, au.CLASSE_COM), (0.79, 0.0, au.CLASSE_PARCIAL),
        (0.10, 0.0, au.CLASSE_PARCIAL), (0.099, 0.0, au.CLASSE_SEM),
        (0.0, 0.0, au.CLASSE_SEM), (0.0, 0.5, au.CLASSE_PARCIAL),
        (0.05, 0.05, au.CLASSE_PARCIAL),
    ],
)  # fmt: skip
def test_classificar_fracao(vig, sem, esperado):
    assert au.classificar_fracao(vig, sem) == esperado


def test_janela_deteccao():
    cfg = cfg_falsa()
    ini, fim = au.janela_deteccao(cfg, "2025 e 2026", "produto")
    assert (ini.isoformat(), fim.isoformat()) == ("2024-08-31", "2025-08-31")
    assert au.janela_deteccao(cfg, "2026", "produto")[1].isoformat() == "2026-08-31"
    assert au.janela_deteccao(cfg, None, "atual")[1].isoformat() == "2026-08-31"
    assert au.janela_deteccao(cfg, None, "produto")[1].isoformat() == "2026-08-31"


# ------------------------------------------------------------------ cruzamento


def test_cruzar_classes_e_datas():
    cfg = cfg_falsa()
    perda = gpd.GeoDataFrame(
        {"id_perda": [1, 2, 3, 4, 5, 6], "area_ha": [1.0] * 6,
         "epoca_deteccao": ["2025", "2025", "2025", "2025", "2026", "2025"]},
        geometry=[quadrado(0, 0), quadrado(1000, 0), quadrado(2000, 0), quadrado(3000, 0),
                  quadrado(4000, 0), quadrado(5000, 0)],
        crs=f"EPSG:{EPSG}",
    )  # fmt: skip
    aut = gdf_aut([
        autorizacao(quadrado(-10, -10, 200), oid=1),                       # cobre 100% (vigente)
        autorizacao(quadrado(1000, 0, 50), oid=2),                          # cobre 25%
        autorizacao(quadrado(2000, 0), ini="2020-01-01", fim="2021-01-01", oid=3),  # vencida
        autorizacao(quadrado(3000, 0), ini=None, fim=None, oid=4),         # sem data
        autorizacao(quadrado(4000, 0), ini="2025-12-01", fim="2026-12-01", oid=5),  # vale em 2026
        autorizacao(quadrado(5000, 0), tipo="Manejo Florestal", oid=6),     # tipo ignorado
    ])  # fmt: skip
    prep, cont = au.preparar_autorizacoes(
        aut.to_crs(4674), EPSG
    )
    assert cont["n_outros_tipos_ignorados"] == 1
    assert cont["n_sem_data_de_validade"] == 1
    res = au.cruzar_perda_autorizacoes(perda, prep, cfg, "produto")
    classes = list(res["classe_autorizacao"])
    assert classes == [au.CLASSE_COM, au.CLASSE_PARCIAL, au.CLASSE_SEM, au.CLASSE_PARCIAL,
                       au.CLASSE_COM, au.CLASSE_SEM]  # fmt: skip
    assert res.loc[0, "frac_vigente"] == pytest.approx(1.0, abs=1e-3)
    assert res.loc[1, "frac_vigente"] == pytest.approx(0.25, abs=1e-2)
    assert res.loc[2, "frac_fora_da_validade"] == pytest.approx(1.0, abs=1e-3)
    assert res.loc[3, "frac_data_a_conferir"] == pytest.approx(1.0, abs=1e-3)
    assert "nu_car_imovel" not in res.columns
    resumo = au.resumir_classes(res)
    assert resumo["por_classe"][au.CLASSE_COM]["n_poligonos"] == 2
    assert resumo["perda_total_ha"] == 6.0


def test_cruzar_sem_autorizacoes():
    cfg = cfg_falsa()
    perda = gpd.GeoDataFrame({"id_perda": [1], "area_ha": [1.0]},
                             geometry=[quadrado(0, 0)], crs=f"EPSG:{EPSG}")  # fmt: skip
    vazio, _ = au.preparar_autorizacoes(fontes.limpar_autorizacoes(gpd.GeoDataFrame()), EPSG)
    res = au.cruzar_perda_autorizacoes(perda, vazio, cfg, "atual")
    assert list(res["classe_autorizacao"]) == [au.CLASSE_SEM]


def test_hectares_por_imovel():
    perda = gpd.GeoDataFrame(
        {"classe_autorizacao": [au.CLASSE_SEM, au.CLASSE_COM], "area_ha": [1.0, 1.0]},
        geometry=[quadrado(0, 0), quadrado(1000, 0)], crs=f"EPSG:{EPSG}",
    )  # fmt: skip
    imoveis = gpd.GeoDataFrame(
        {"cod_imovel": ["A", "B", "C"]},
        geometry=[quadrado(-50, -50, 300), quadrado(900, -50, 300), quadrado(5000, 5000)],
        crs=f"EPSG:{EPSG}",
    )  # fmt: skip
    r = au.hectares_por_imovel(imoveis, perda)
    assert list(r["classe_autorizacao"]) == [au.CLASSE_SEM, au.CLASSE_COM, ""]
    assert r.loc[0, "ha_sem_autorizacao"] == pytest.approx(1.0, abs=1e-3)
    assert r.loc[1, "ha_com_autorizacao"] == pytest.approx(1.0, abs=1e-3)
    resumo = au.resumir_imoveis(r)
    assert resumo["n_imoveis_com_algum_ha_sem_autorizacao"] == 1


# ------------------------------------------------------------------ download


def test_limpar_descarta_dados_pessoais_e_normaliza_datas():
    bruto = gpd.GeoDataFrame(
        {
            "objectid": [1, 1, 2], "nm_detentor": ["A***", "A***", "B***"],
            "nu_cpf_cnpj": ["12.***.***/****-08"] * 3, "nm_empreendimento": ["Fazenda X"] * 3,
            "nu_art": ["1", "1", "2"], "tipo_atividade": ["Uso Alternativo do Solo"] * 3,
            "dt_valid_inicio": ["28/06/2023 03:00:00", "28/06/2023 03:00:00", None],
            "dt_valid_fim": ["28/06/2025 03:00:00", "28/06/2025 03:00:00", "lixo"],
        },
        geometry=[Point(0, 0), Point(0, 0), Point(1, 1)], crs=4674,
    )  # fmt: skip
    r = fontes.limpar_autorizacoes(bruto)
    assert len(r) == 2
    proibidas = {"nm_detentor", "nu_cpf_cnpj", "nm_empreendimento", "nu_art"}
    assert not proibidas & set(r.columns)
    assert r.loc[0, "dt_valid_inicio"] == "2023-06-28"
    assert r.loc[0, "dt_valid_fim"] == "2025-06-28"
    assert pd.isna(r.loc[1, "dt_valid_inicio"]) and pd.isna(r.loc[1, "dt_valid_fim"])


class RespostaWfs:
    def __init__(self, texto="", dados=None):
        self.text, self._dados = texto, dados

    def json(self):
        return self._dados

    def raise_for_status(self):
        pass


class SessaoWfs:
    """Servidor falso: `esperado` aparece em numberMatched; `total` e o que ele realmente tem."""

    def __init__(self, esperado, total):
        self.esperado, self.total, self.chamadas = esperado, total, []

    def get(self, url, params=None, timeout=None, **kw):
        self.chamadas.append(dict(params))
        if params.get("resultType") == "hits":
            return RespostaWfs(texto=f'<x numberMatched="{self.esperado}" numberReturned="0"/>')
        ini, n = params["startIndex"], params["count"]
        feicoes = [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [-43.5, -6.0]},
                "properties": {
                    "objectid": i, "tipo_atividade": "Uso Alternativo do Solo",
                    "nm_detentor": "Fulano", "nu_cpf_cnpj": "123", "nm_empreendimento": "X",
                    "dt_valid_inicio": "01/01/2025 03:00:00",
                    "dt_valid_fim": "01/01/2026 03:00:00",
                },
            }
            for i in range(ini, min(ini + n, self.total))
        ]
        return RespostaWfs(dados={"features": feicoes})


def test_baixar_autorizacoes_paginas_e_contagem(tmp_path):
    sessao = SessaoWfs(esperado=5, total=5)
    saida = fontes.baixar_autorizacoes((-43.7, -6.3, -43.3, -5.7), tmp_path / "a.gpkg",
                                       sessao=sessao, tam_pagina=2)  # fmt: skip
    gdf = gpd.read_file(saida)
    assert len(gdf) == 5
    assert "nm_detentor" not in gdf.columns and "nu_cpf_cnpj" not in gdf.columns
    meta = json.loads((tmp_path / "a.gpkg.json").read_text(encoding="utf-8"))
    assert meta["n_esperado_servidor"] == 5 and meta["n_baixado"] == 5 and meta["completo"]
    # bbox na ordem latitude, longitude (o WFS do Ibama exige)
    assert sessao.chamadas[0]["bbox"] == "-6.3,-43.7,-5.7,-43.3,EPSG:4674"


def test_baixar_autorizacoes_incompleto_registra(tmp_path, capsys):
    sessao = SessaoWfs(esperado=10, total=4)
    fontes.baixar_autorizacoes((-43.7, -6.3, -43.3, -5.7), tmp_path / "a.gpkg",
                               sessao=sessao, tam_pagina=3, rodadas=2)  # fmt: skip
    meta = json.loads((tmp_path / "a.gpkg.json").read_text(encoding="utf-8"))
    assert meta["n_baixado"] == 4 and meta["completo"] is False and meta["rodadas"] == 2
    assert "incompletas" in capsys.readouterr().out


# ------------------------------------------------------------------ CLI de ponta a ponta


@pytest.fixture
def area(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "area.yaml").write_text(
        yaml.safe_dump({
            "nome": "Area Teste", "uf": "MA", "epsg": EPSG,
            "cobertura": {"classes_nativas": [3]},
            "epocas": {
                "validacao": {"antes": ["2024-06-01", "2024-08-31"],
                              "depois": ["2025-06-01", "2025-08-31"]},
                "atual": {"antes": ["2024-06-01", "2024-08-31"],
                          "depois": ["2026-06-01", "2026-08-31"]},
            },
        }), encoding="utf-8")  # fmt: skip
    crs = f"EPSG:{EPSG}"
    dados = tmp_path / "dados" / "area"
    dados.mkdir(parents=True)
    limite = gpd.GeoDataFrame({"a": [1]}, geometry=[quadrado(-500, -500, 6000)], crs=crs)
    limite.to_crs(4674).to_file(dados / "limite.gpkg", driver="GPKG")
    aut = gdf_aut([
        {**autorizacao(quadrado(0, 0), oid=1), "nu_car_imovel": "MA-SEGREDO-123"},
    ])  # fmt: skip
    fontes.limpar_autorizacoes(aut.to_crs(4674)).to_file(dados / "autorizacoes.gpkg",
                                                        driver="GPKG")  # fmt: skip
    pasta = tmp_path / "saidas" / "area" / "atual"
    pasta.mkdir(parents=True)
    perda = gpd.GeoDataFrame(
        {"id_perda": [1, 2], "area_ha": [1.0, 1.0]},
        geometry=[quadrado(0, 0), quadrado(2000, 0)], crs=crs,
    )  # fmt: skip
    perda.to_file(pasta / "perda.gpkg", driver="GPKG")
    fila = gpd.GeoDataFrame(
        {"ordem": [1, 2], "cod_imovel": ["MA-SEGREDO-123", "MA-OUTRO-456"],
         "area_imovel_ha": [50.0, 700.0], "perda_ha": [1.0, 1.0], "perda_pct": [2.0, 0.1],
         "prioridade": ["media", "media"]},
        geometry=[quadrado(-100, -100, 400), quadrado(1900, -100, 400)], crs=crs,
    )  # fmt: skip
    fila.to_file(pasta / "imoveis_prioridade.gpkg", driver="GPKG")
    pd.DataFrame(fila.drop(columns="geometry")).to_csv(pasta / "imoveis_prioridade.csv",
                                                       index=False)  # fmt: skip
    return tmp_path


def sem_classes(texto: str) -> bool:
    """True se o texto nao traz classe, coluna nem secao do cruzamento com autorizacoes."""
    t = texto.lower()
    marcas = ("ha_sem_autoriza", "ha_parcial", "ha_com_autoriza", "classe_autoriza",
              "sem autorização encontrada", "sem autorizacao encontrada",
              "com autorização registrada", "com autorizacao registrada",
              "cruzamento com autoriza", "parcial / a conferir")  # fmt: skip
    return not any(m in t for m in marcas)


def rodar(area, *args):
    cfg = str(area / "config" / "area.yaml")
    assert cli.main([args[0], "--config", cfg, "--epoca", "atual", *args[1:]]) == 0


def test_cli_autorizacoes_mapa_relatorio(area):
    rodar(area, "autorizacoes")
    pasta = area / "saidas" / "area" / "atual"
    resumo = json.loads((pasta / "autorizacoes_resumo.json").read_text(encoding="utf-8"))
    assert resumo["por_classe"][au.CLASSE_COM]["n_poligonos"] == 1
    assert resumo["por_classe"][au.CLASSE_SEM]["n_poligonos"] == 1
    assert "nu_car_imovel" not in json.dumps(resumo)
    fila = pd.read_csv(pasta / "imoveis_prioridade.csv")
    assert fila.loc[0, "classe_autorizacao"] == au.CLASSE_COM
    assert fila.loc[1, "ha_sem_autorizacao"] == pytest.approx(1.0, abs=1e-2)
    assert "nu_car_imovel" not in fila.columns

    rodar(area, "mapa", "--com-autorizacoes")
    rodar(area, "relatorio", "--com-autorizacoes")
    interno = (pasta / "relatorio.html").read_text(encoding="utf-8")
    assert "sem autorização encontrada nas bases consultadas" in interno

    # versao anonima (sem a flag): nada de autorizacao, mesmo com perda_autorizacao.gpkg na pasta
    rodar(area, "mapa", "--anonimizar")
    rodar(area, "relatorio", "--anonimizar")
    anon = (pasta / "relatorio_anonimo.html").read_text(encoding="utf-8")
    assert "SEGREDO" not in anon and "OUTRO-456" not in anon
    assert sem_classes(anon)
    assert "SEGREDO" not in (pasta / "mapa_anonimo.html").read_text(encoding="utf-8")
    csv_anon = (pasta / "imoveis_prioridade_anonimizado.csv").read_text(encoding="utf-8")
    assert "SEGREDO" not in csv_anon and sem_classes(csv_anon)

    rodar(area, "relatorio")  # sem a flag: nada de autorizacao
    normal = (pasta / "relatorio.html").read_text(encoding="utf-8")
    assert "Cruzamento com autorizacoes" not in normal


def test_cli_recusa_anonimizar_com_autorizacoes(area, capsys):
    pasta = area / "saidas" / "area" / "atual"
    cfg = str(area / "config" / "area.yaml")
    for cmd in ("mapa", "relatorio", "executar"):
        with pytest.raises(SystemExit) as erro:
            cli.main([cmd, "--config", cfg, "--epoca", "atual", "--anonimizar",
                      "--com-autorizacoes"])  # fmt: skip
        assert "não saem em versão anonimizada" in str(erro.value)
    assert not (pasta / "mapa_anonimo.html").exists()
    assert not (pasta / "relatorio_anonimo.html").exists()


def test_funcoes_anonimas_ignoram_autorizacao_por_codigo(area):
    from inovacar import mapa as mp
    from inovacar import relatorio as rl

    pasta = area / "saidas" / "area" / "atual"
    rodar(area, "autorizacoes")
    # relatorio chamado por codigo com as duas opcoes: autorizacao e ignorada
    rl.gerar_relatorio(pasta, "X", "ep", "base", anonimizar=True, com_autorizacoes=True)
    assert sem_classes((pasta / "relatorio_anonimo.html").read_text(encoding="utf-8"))
    assert sem_classes((pasta / "imoveis_prioridade_anonimizado.csv").read_text(encoding="utf-8"))
    # mapa chamado por codigo com perda ja classificada
    perda = gpd.read_file(pasta / "perda_autorizacao.gpkg")
    assert "classe_autorizacao" in perda.columns
    limite = perda.copy()
    imoveis = gpd.read_file(pasta / "imoveis_prioridade.gpkg")
    mp.mapa_html(limite, perda, imoveis, pasta / "m.html", anonimizar=True)
    assert sem_classes((pasta / "m.html").read_text(encoding="utf-8"))
