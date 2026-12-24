"""Testes do contrato da ponte (ponte_esquema)."""

import json
import sqlite3

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely
from shapely.geometry import GeometryCollection, LineString, Polygon

from inovacar import configuracao
from inovacar import ponte_esquema as pe
from tests import ponte_dados as pd_
from tests.ponte_dados import CRS, caixa


def test_config_ponte(tmp_path):
    proj = pd_.criar_projeto(tmp_path)
    ponte = pe.ler_config_ponte(proj["config"])
    assert ponte["arquivo"] == proj["base"]
    assert ponte["ano_imagem"] == 2020
    assert ponte["prodes"] is None
    assert ponte["prodes_preliminar_desde"] == 2026
    # a secao nova nao atrapalha a configuracao atual
    assert configuracao.carregar(proj["config"]).epsg == pd_.EPSG


def test_config_sem_secao_e_invalida(tmp_path):
    arq = tmp_path / "a.yaml"
    arq.write_text("epsg: 31983\n", encoding="utf-8")
    ponte = pe.ler_config_ponte(arq)
    assert ponte["arquivo"] is None and ponte["ano_imagem"] is None
    assert ponte["licenca"] == "não encontrada"
    arq.write_text("base_referencia:\n  ano_imagem: dois mil\n", encoding="utf-8")
    with pytest.raises(ValueError, match="ano_imagem"):
        pe.ler_config_ponte(arq)


def test_proposta_lida_de_volta_igual(tmp_path):
    original = pd_.proposta_sintetica()
    caminho = pe.gravar_proposta(original, tmp_path)
    assert caminho == tmp_path / pe.ARQ_PROPOSTA and caminho.exists()
    lida = pe.ler_proposta(tmp_path)
    assert list(lida.columns) == [*pe.COLUNAS, "geometry"]
    assert lida.crs == pe.CRS_PONTE
    assert set(lida.geom_type) == {"MultiPolygon"}
    pd.testing.assert_frame_equal(
        pd.DataFrame(lida.drop(columns="geometry")),
        pd.DataFrame(original.drop(columns="geometry")),
    )
    assert pe.hash_conteudo(lida) == pe.hash_conteudo(original)
    assert not list(tmp_path.glob("*.tmp-*"))


def test_campos_vazios_ficam_nulos(tmp_path):
    g = pd_.proposta_sintetica()
    g.loc[0, "motivo"] = "nan"
    g["responsavel"] = np.nan
    pe.gravar_proposta(g, tmp_path)
    with sqlite3.connect(tmp_path / pe.ARQ_PROPOSTA) as con:
        linha = con.execute(
            "select motivo, responsavel, deter_data_inicio, prodes_ano, decidido_em "
            "from propostas where fonte_principal = 'RADAR'"
        ).fetchone()
        textos = con.execute("select * from propostas").fetchall()
    con.close()
    assert linha == (None,) * 5
    assert not any(isinstance(v, str) and v.lower() == "nan" for t in textos for v in t)
    lida = pe.ler_proposta(tmp_path)
    assert lida["motivo"].tolist() == [None] * 4
    assert lida["prodes_ano"].isna().sum() == 2


def test_proposta_fora_do_contrato(tmp_path):
    g = pd_.proposta_sintetica()
    with pytest.raises(ValueError, match="Faltam"):
        pe.gravar_proposta(g.drop(columns="ano"), tmp_path)
    with pytest.raises(ValueError, match="fora do contrato"):
        pe.gravar_proposta(g.assign(extra=1), tmp_path)
    with pytest.raises(ValueError, match="Situação"):
        pe.gravar_proposta(g.assign(situacao="talvez"), tmp_path)
    with pytest.raises(ValueError, match="repetido"):
        pe.gravar_proposta(g.assign(id_mancha="P2025-0"), tmp_path)
    assert not (tmp_path / pe.ARQ_PROPOSTA).exists()
    with pytest.raises(ValueError, match="propor"):
        pe.ler_proposta(tmp_path)


def test_proposta_vazia_nao_grava_camada(tmp_path):
    g = pd_.proposta_sintetica()
    pe.gravar_proposta(g, tmp_path)
    assert not pe.gravar_proposta(g.iloc[:0], tmp_path).exists()
    assert len(pe.montar_proposta([])) == 0


def test_id_mancha_estavel():
    geom = caixa(100, 100, 400, 400)
    ident = pe.id_mancha("PRODES", 2025, geom)
    assert ident.startswith("P2025-") and len(ident) == 16
    # ordem dos vertices, ruido de menos de 1 m, Z e Polygon x MultiPolygon nao mudam o id
    invertido = Polygon(list(geom.exterior.coords)[::-1])
    ruido = shapely.transform(geom, lambda c: c + 0.2)
    com_z = shapely.force_3d(geom, 5.0)
    for outro in (invertido, ruido, com_z, pe.multipoligono(geom)):
        assert pe.id_mancha("PRODES", 2025, outro) == ident
    assert pe.id_mancha("DETER", 2025, geom).split("-")[1] != ident.split("-")[1]
    assert pe.id_mancha("PRODES", 2024, geom) != ident
    with pytest.raises(ValueError):
        pe.id_mancha("PRODES", 2025, LineString([(0, 0), (1, 1)]))


def test_ids_iguais_com_arquivo_em_ordem_trocada(tmp_path):
    def ids(gdf):
        caminho = tmp_path / "p.gpkg"
        caminho.unlink(missing_ok=True)
        gdf.to_file(caminho, driver="GPKG")
        lido = gpd.read_file(caminho).to_crs(CRS)
        return {pe.id_mancha("PRODES", a, g) for a, g in zip(lido.year, lido.geometry, strict=True)}

    original = pd_.prodes()
    assert ids(original) == ids(original.iloc[::-1])
    assert len(ids(original)) == len(original)


def test_separar_disjuntas():
    geoms = np.array(
        [
            caixa(0, 0, 100, 100),
            caixa(50, 0, 150, 100),  # metade ja coberta
            caixa(10, 10, 90, 90),  # toda coberta
            caixa(150, 0, 200, 100),  # so encosta
            GeometryCollection([caixa(300, 0, 400, 100), LineString([(0, 0), (1, 1)])]),
        ],
        dtype=object,
    )
    saida = pe.separar_disjuntas(geoms)
    assert [g.area for g in saida] == pytest.approx([10_000, 5_000, 0, 5_000, 10_000])
    assert saida[2].is_empty
    assert sum(g.area for g in saida) == pytest.approx(shapely.union_all(geoms[:4]).area + 10_000)
    assert all(g.geom_type in ("Polygon", "MultiPolygon") for g in saida)
    assert len(pe.separar_disjuntas(np.array([], dtype=object))) == 0


def test_ordem_precedencia():
    g = pd_.proposta_sintetica()
    ordem = pe.ordem_precedencia(g.iloc[::-1])
    assert ordem["id_mancha"].tolist() == g["id_mancha"].tolist()


def test_hash_conteudo_nao_muda_ao_regravar(tmp_path):
    gdf = gpd.GeoDataFrame(
        {
            "CLASSE": pd.array([1, None], dtype="Int64"),
            "AREA_HA": [9.0, np.nan],
            "nome": ["ção", None],
            "data": pd.to_datetime(["2025-05-01", None]),
        },
        geometry=[pe.multipoligono(caixa(0, 0, 100, 100)), caixa(200, 0, 300, 100)],
        crs=CRS,
    ).to_crs(4674)
    primeiro = pe.hash_conteudo(gdf)
    atual = gdf
    for i in range(2):
        arq = tmp_path / f"{i}.gpkg"
        atual.to_file(arq, layer="x", driver="GPKG")
        atual = gpd.read_file(arq)
        assert pe.hash_conteudo(atual) == primeiro
    assert pe.hash_conteudo(gdf.iloc[::-1]) == primeiro
    assert pe.hash_conteudo(gdf.assign(AREA_HA=[9.5, np.nan])) != primeiro
    assert pe.hash_conteudo(gdf.translate(1e-7, 0).to_frame("geometry")) != primeiro


def test_gravacao_atomica(tmp_path):
    destino = tmp_path / "a.json"
    pe.gravar_json_atomico(destino, {"n": np.int64(2), "p": tmp_path, "nulo": pd.NA})
    assert json.loads(destino.read_text(encoding="utf-8"))["n"] == 2
    antes = pe.sha256_arquivo(destino)

    def falha(tmp):
        tmp.write_text("pela metade", encoding="utf-8")
        raise RuntimeError("falhou")

    with pytest.raises(RuntimeError):
        pe.gravar_atomico(destino, falha)
    with pytest.raises(ValueError):
        pe.gravar_json_atomico(destino, {"x": float("nan")})
    assert pe.sha256_arquivo(destino) == antes
    assert [p.name for p in tmp_path.iterdir()] == ["a.json"]


def test_arquivo_aberto_vira_mensagem_clara(tmp_path, monkeypatch):
    def negado(*_):
        raise PermissionError

    monkeypatch.setattr(pe.os, "replace", negado)
    with pytest.raises(ValueError, match="QGIS"):
        pe.gravar_texto_atomico(tmp_path / "a.txt", "x")
    assert not list(tmp_path.iterdir())


def test_base_sintetica(tmp_path):
    completa = pd_.criar_base(tmp_path / "c.gpkg")
    parcial = pd_.criar_base(tmp_path / "p.gpkg", completa=False)
    assert all(pe.nome_camada(completa, n.lower()) == n for n in pe.CAMADAS_VALIDADOR)
    assert len(pe.CAMADAS_VALIDADOR) == 10
    assert pe.nome_camada(parcial, "HIDROGRAFIA") is None


def test_utilitarios():
    assert pe.ano_ciclo("2025-07-31") == 2025 and pe.ano_ciclo("2025-08-01") == 2026
    assert pe.lista_avisos("so_radar;pode_ter_voltado") == ["so_radar", "pode_ter_voltado"]
    assert pe.lista_avisos(None) == []


def test_reparar_aguenta_parte_degenerada():
    # caso real do DETER: a primeira parte e um anel com o mesmo ponto repetido
    ponto = shapely.polygons([(20, 20)] * 6)
    ruim = shapely.MultiPolygon([ponto, shapely.box(0, 0, 10, 10)])
    with pytest.raises(shapely.errors.GEOSException):
        shapely.make_valid(ruim)
    assert pe.multipoligono(pe.reparar(ruim)).area == 100
    boa = shapely.box(0, 0, 1, 1)
    vetor = pe.reparar(np.array([boa, ruim, None], dtype=object))
    assert vetor[0].equals_exact(boa) and pe.multipoligono(vetor[1]).area == 100
    assert vetor[2] is None
