# ruff: noqa: E501
"""Testes de amostragem.py com dados sinteticos (sem internet)."""

import math

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from inovacar import amostragem as am

X0, Y0, N = 500000.0, 9000000.0, 100


def _gravar(caminho, arr, dtype="uint8", bandas=1, nodata=None):
    arr = np.asarray(arr)
    if arr.ndim == 2:
        arr = arr[None]
    with rasterio.open(
        caminho,
        "w",
        driver="GTiff",
        height=arr.shape[1],
        width=arr.shape[2],
        count=arr.shape[0],
        dtype=dtype,
        crs="EPSG:31983",
        transform=from_origin(X0, Y0, 10, 10),
        nodata=nodata,
    ) as dst:
        dst.write(arr.astype(dtype))


@pytest.fixture
def rasters(tmp_path):
    perda = np.zeros((N, N), np.uint8)
    perda[10:30, 10:30] = 1  # 400 px
    estavel = np.zeros((N, N), np.uint8)
    estavel[50:90, 50:90] = 1  # 1600 px
    _gravar(tmp_path / "perda.tif", perda)
    _gravar(tmp_path / "estavel.tif", estavel)
    return tmp_path


def test_classificar_estratos():
    perda = np.array([[1, 0, 0, 1]], np.uint8)
    estavel = np.array([[1, 1, 0, 0]], np.uint8)
    valido = np.array([[True, True, True, False]])
    est = am.classificar_estratos(perda, estavel, valido)
    assert est.tolist() == [[1, 2, 3, 0]]


def test_sorteio_tamanhos_semente_e_estratos(rasters):
    pts, info = am.sortear_pontos(
        rasters / "perda.tif", rasters / "estavel.tif", tamanhos={"perda": 15, "estavel": 9, "outros": 6},
        semente=7, tamanho_bloco=32,
    )  # fmt: skip
    assert info["tamanhos"] == {"perda": 15, "estavel": 9, "outros": 6}
    assert info["contagem_pixels"] == {"perda": 400, "estavel": 1600, "outros": 8000}
    assert info["area_pixel_ha"] == pytest.approx(0.01)
    perda = np.zeros((N, N), bool)
    perda[10:30, 10:30] = True
    estavel = np.zeros((N, N), bool)
    estavel[50:90, 50:90] = True
    for _, p in pts.iterrows():
        lin, c = p.linha, p.coluna
        esperado = "perda" if perda[lin, c] else "estavel" if estavel[lin, c] else "outros"
        assert p.estrato == esperado
        assert p.geometry.x == pytest.approx(X0 + c * 10 + 5)
    assert not pts.duplicated(["linha", "coluna"]).any()
    # mesma semente e mesmo bloco: mesmo resultado
    pts2, _ = am.sortear_pontos(
        rasters / "perda.tif", rasters / "estavel.tif", tamanhos={"perda": 15, "estavel": 9, "outros": 6},
        semente=7, tamanho_bloco=32,
    )  # fmt: skip
    assert pts[["linha", "coluna"]].equals(pts2[["linha", "coluna"]])
    pts3, _ = am.sortear_pontos(
        rasters / "perda.tif", rasters / "estavel.tif", tamanhos={"perda": 15, "estavel": 9, "outros": 6},
        semente=8,
    )  # fmt: skip
    assert not pts[["linha", "coluna"]].equals(pts3[["linha", "coluna"]])


def test_sorteio_limite_e_estrato_pequeno(rasters):
    # limite cobre so a metade esquerda: estavel (colunas 50-89) fica fora, perda dentro
    lim = gpd.GeoDataFrame(geometry=[box(X0, Y0 - N * 10, X0 + 400, Y0)], crs="EPSG:31983")
    pts, info = am.sortear_pontos(
        rasters / "perda.tif", rasters / "estavel.tif", limite=lim, tamanhos={"perda": 500}
    )  # fmt: skip
    assert info["contagem_pixels"]["estavel"] == 0
    assert info["tamanhos"]["perda"] == 400  # pediu 500, so ha 400 pixels
    assert info["tamanhos_pedidos"]["perda"] == 500
    assert (pts.coluna < 40).all()


def test_sorteio_grade_diferente_erro(rasters):
    _gravar(rasters / "outra.tif", np.zeros((N - 1, N), np.uint8))
    with pytest.raises(ValueError):
        am.sortear_pontos(rasters / "perda.tif", rasters / "outra.tif")


def test_exportar(rasters):
    pts, info = am.sortear_pontos(
        rasters / "perda.tif", tamanhos={"perda": 3, "estavel": 2, "outros": 2}
    )
    r = am.exportar_pontos(pts, rasters / "saida" / "pontos", info)
    assert r["gpkg"].exists() and r["csv"].exists()
    tab = pd.read_csv(r["csv"])
    assert {"id", "estrato", "x", "y", "lon", "lat", "rotulo"} <= set(tab.columns)
    assert len(gpd.read_file(r["gpkg"])) == len(pts) == 5  # sem estavel_tif, estrato estavel vazio
    assert (rasters / "saida" / "pontos_estratos.json").exists()


def test_pngs_cor_natural_e_falsa_cor(rasters):
    pts, _ = am.sortear_pontos(
        rasters / "perda.tif", tamanhos={"perda": 2, "estavel": 0, "outros": 1}
    )
    rgb = np.full((3, N, N), 120, np.uint8)
    _gravar(rasters / "rgb_base.tif", rgb)
    _gravar(rasters / "rgb_final.tif", rgb)
    saidas = am.gerar_pngs(
        pts, rasters / "rgb_base.tif", rasters / "rgb_final.tif", rasters / "png", 100
    )
    assert len(saidas) == 3 and all(s.exists() and s.stat().st_size > 500 for s in saidas)
    mos = np.full((3, N, N), 1500, np.int16)
    _gravar(rasters / "mosaico_base.tif", mos, "int16")
    _gravar(rasters / "mosaico_final.tif", mos, "int16")
    saidas = am.gerar_pngs(
        pts.head(1), rasters / "mosaico_base.tif", rasters / "mosaico_final.tif", rasters / "png2", 100
    )  # fmt: skip
    assert saidas[0].exists()


def test_pngs_ponto_na_borda(rasters):
    # janela passa da borda do raster: nao pode falhar (leitura boundless)
    pts = gpd.GeoDataFrame(
        {"id": [1], "estrato": ["perda"]}, geometry=gpd.points_from_xy([X0 + 5], [Y0 - 5]), crs="EPSG:31983"
    )  # fmt: skip
    _gravar(rasters / "rgb.tif", np.full((3, N, N), 100, np.uint8))
    assert am.gerar_pngs(pts, rasters / "rgb.tif", rasters / "rgb.tif", rasters / "p", 200)[
        0
    ].exists()


def test_ler_rotulos(tmp_path):
    (tmp_path / "r.csv").write_text("id,rotulo,nota\n1,perda,\n2, Sem_Perda ,x\n3,,\n4,incerto,\n")
    df = am.ler_rotulos(tmp_path / "r.csv")
    assert df["id"].tolist() == [1, 2, 4]
    assert df["rotulo"].tolist() == ["perda", "sem_perda", "incerto"]
    (tmp_path / "ruim.csv").write_text("id,rotulo\n1,talvez\n")
    with pytest.raises(ValueError):
        am.ler_rotulos(tmp_path / "ruim.csv")


def _amostra(estrato, n_perda, n):
    return pd.DataFrame(
        {"estrato": estrato, "rotulo": ["perda"] * n_perda + ["sem_perda"] * (n - n_perda)}
    )


def test_olofsson_conta_manual():
    # pesos 0.1 / 0.3 / 0.6 (100, 300, 600 pixels de 1 ha); 10 pontos por estrato
    df = pd.concat(
        [_amostra("perda", 8, 10), _amostra("estavel", 1, 10), _amostra("outros", 0, 10)]
    )
    r = am.estimar_acuracia(df, {"perda": 100, "estavel": 300, "outros": 600}, 1.0)
    assert r["exatidao_usuario_perda"]["valor"] == pytest.approx(0.8)
    assert r["exatidao_usuario_perda"]["ep"] == pytest.approx(math.sqrt(0.8 * 0.2 / 9), abs=1e-6)
    assert r["exatidao_global"]["valor"] == pytest.approx(0.1 * 0.8 + 0.3 * 0.9 + 0.6)
    prop = 0.1 * 0.8 + 0.3 * 0.1
    assert r["exatidao_produtor_perda"]["valor"] == pytest.approx(0.08 / prop)
    assert r["area_total_ha"] == 1000
    assert r["area_perda_mapa_ha"] == 100
    ep = math.sqrt(0.1**2 * 0.16 / 9 + 0.3**2 * 0.09 / 9)
    assert r["area_perda_estimada_ha"]["valor"] == pytest.approx(prop * 1000)
    assert r["area_perda_estimada_ha"]["ep"] == pytest.approx(ep * 1000, abs=1e-2)
    ic = r["area_perda_estimada_ha"]["ic95"]
    assert ic[0] == pytest.approx((prop - 1.959964 * ep) * 1000, rel=1e-3)
    assert ic[1] == pytest.approx((prop + 1.959964 * ep) * 1000, rel=1e-3)


def test_olofsson_variancia_do_produtor_contra_eq9_do_artigo():
    """Compara com a eq. 9 de Olofsson et al. (2014), escrita a parte (forma de matriz)."""
    N_i = {"perda": 200.0, "estavel": 3200.0, "outros": 6450.0}  # areas sinteticas (inspiradas no exemplo; nao e a Tabela 8)
    n_i = {"perda": 100, "estavel": 200, "outros": 200}
    n_ij = {"perda": 66, "estavel": 9, "outros": 4}  # amostras com referencia = perda
    df = pd.concat([_amostra(e, n_ij[e], n_i[e]) for e in N_i])
    r = am.estimar_acuracia(df, {k: int(v) for k, v in N_i.items()}, 1.0)
    # eq. 9, com j = perda
    p = {e: n_ij[e] / n_i[e] for e in N_i}
    Nj_hat = sum(N_i[e] * p[e] for e in N_i)
    pa = N_i["perda"] * p["perda"] / Nj_hat
    ua = p["perda"]
    soma = sum(N_i[e] ** 2 * p[e] * (1 - p[e]) / (n_i[e] - 1) for e in ("estavel", "outros"))
    var = (
        N_i["perda"] ** 2 * (1 - pa) ** 2 * ua * (1 - ua) / (n_i["perda"] - 1) + pa**2 * soma
    ) / Nj_hat**2
    assert r["exatidao_produtor_perda"]["valor"] == pytest.approx(pa)
    assert r["exatidao_produtor_perda"]["ep"] == pytest.approx(math.sqrt(var), rel=1e-4)


def test_incerto_excluido_e_estrato_sem_ponto():
    df = pd.concat(
        [_amostra("perda", 2, 4), _amostra("estavel", 0, 4), _amostra("outros", 0, 4)]
    ).reset_index(drop=True)
    df.loc[df.index[0], "rotulo"] = "incerto"
    r = am.estimar_acuracia(df, {"perda": 10, "estavel": 10, "outros": 10}, 1.0)
    assert r["pontos_incertos_excluidos"] == 1
    assert r["pontos_usados"]["perda"] == 3
    with pytest.raises(ValueError):
        am.estimar_acuracia(
            df[df.estrato != "outros"], {"perda": 1, "estavel": 1, "outros": 1}, 1.0
        )


def test_acuracia_de_arquivos(tmp_path):
    pts = pd.DataFrame(
        {"id": range(1, 7), "estrato": ["perda"] * 2 + ["estavel"] * 2 + ["outros"] * 2}
    )
    pts.to_csv(tmp_path / "p.csv", index=False)
    pd.DataFrame(
        {
            "id": [1, 2, 3, 4, 5],
            "rotulo": ["perda", "sem_perda", "sem_perda", "sem_perda", "sem_perda"],
        }
    ).to_csv(tmp_path / "r.csv", index=False)
    (tmp_path / "e.json").write_text(
        '{"contagem_pixels": {"perda": 10, "estavel": 20, "outros": 70}, "area_pixel_ha": 0.01}'
    )
    r = am.acuracia_de_arquivos(tmp_path / "r.csv", tmp_path / "p.csv", tmp_path / "e.json")
    assert r["pontos_sem_rotulo"] == 1
    assert r["exatidao_usuario_perda"]["valor"] == pytest.approx(0.5)


# Olofsson et al. (2014), RSE 148:42-57, secao 5, Tabela 8 (contagens de amostra). Fonte lida
# do PDF aberto (copia em files01.core.ac.uk/download/pdf/84637113.pdf e no repositorio
# da Universidade de Nottingham). Linhas = mapa, colunas = referencia
# (desmatamento, ganho de floresta, floresta estavel, nao-floresta estavel).
_T8 = np.array([[66, 0, 5, 4], [0, 55, 8, 12], [1, 0, 153, 11], [2, 1, 9, 313]])
_T8_PIXELS = np.array([200_000, 150_000, 3_200_000, 6_450_000])  # Am,i da Tabela 8 (pixels 30 m)
_HA_PIXEL = 0.09  # 30 m x 30 m


def test_olofsson_exemplo_publicado_tabelas_8_e_9():
    """Alimenta o estimador com a Tabela 8 e confere o que o artigo publica na secao 5.2.

    O estimador do projeto e binario e tem 3 estratos (perda, estavel, outros). Reducao:
    perda = "desmatamento" (mapa); estavel = "floresta estavel"; outros = "ganho de floresta"
    + "nao-floresta estavel" (todas "sem perda" no mapa). Referencia: perda se a referencia
    for desmatamento. Funde-se ganho com nao-floresta num so estrato (o estimador so tem 3),
    o que muda pesos e variancia desse estrato: so os numeros que dependem apenas do estrato
    "desmatamento" saem identicos ao artigo; os demais sao conferidos com tolerancia maior e
    com a diferenca explicada. Exatidao global do artigo (0,95) e de 4 classes e nao tem
    equivalente binario, por isso nao e conferida aqui.
    """
    n_i = _T8.sum(axis=1)
    assert n_i.tolist() == [75, 75, 165, 325] and _T8.sum() == 640  # totais da Tabela 8
    assert _T8_PIXELS.sum() == 10_000_000
    # --- 1) o proprio calculo de 4 classes (eqs. 4 e 9-10 do artigo), a partir da Tabela 8,
    # reproduz os numeros publicados: confere a transcricao da tabela.
    W = _T8_PIXELS / _T8_PIXELS.sum()
    p = W[:, None] * _T8 / n_i[:, None]  # eq. 4: matriz de area estimada (Tabela 9)
    assert p[0, 0] == pytest.approx(0.0176, abs=5e-5)
    assert p[3, 3] == pytest.approx(0.6212, abs=5e-5)
    assert p.sum(axis=0) == pytest.approx([0.0235, 0.0130, 0.3175, 0.6460], abs=5e-5)
    area_ha = p[:, 0].sum() * 10_000_000 * _HA_PIXEL
    assert area_ha == pytest.approx(21_158, abs=1)  # publicado: 21.158 ha
    pij = _T8[:, 0] / n_i
    ep_px = np.sqrt((W**2 * pij * (1 - pij) / (n_i - 1)).sum()) * 10_000_000
    # O artigo imprime EP = 34.097 pixels, mas a margem que ele imprime (68.418 px = 6158 ha)
    # implica 68.418 / 1,96 = 34.907 pixels: 34.097 e erro de digitacao (algarismos trocados).
    assert ep_px == pytest.approx(34_907, abs=1)
    assert 1.96 * ep_px == pytest.approx(68_418, abs=2)  # publicado: 68.418 pixels
    assert 1.96 * ep_px * _HA_PIXEL == pytest.approx(6158, abs=1)  # publicado: +-6158 ha
    assert (p.diagonal() / p.sum(axis=1))[0] == pytest.approx(0.88, abs=5e-3)  # UA desmat.
    assert p.diagonal().sum() == pytest.approx(0.947, abs=1e-3)  # publicado 0,95 +- 0,02

    # --- 2) o estimador do projeto, com a reducao binaria
    def amostra(estrato, n_perda, n):
        return pd.DataFrame(
            {"estrato": estrato, "rotulo": ["perda"] * n_perda + ["sem_perda"] * (n - n_perda)}
        )

    df = pd.concat(
        [
            amostra("perda", 66, 75),  # desmatamento: 66 de 75 eram desmatamento
            amostra("estavel", 1, 165),  # floresta estavel: 1 de 165
            amostra("outros", 0 + 2, 75 + 325),  # ganho (0 de 75) + nao-floresta (2 de 325)
        ]
    )
    pix = {"perda": 200_000, "estavel": 3_200_000, "outros": 150_000 + 6_450_000}
    r = am.estimar_acuracia(df, pix, _HA_PIXEL)
    assert r["area_total_ha"] == pytest.approx(900_000)
    assert r["area_perda_mapa_ha"] == pytest.approx(18_000)  # 200.000 px x 0,09

    # exato, so depende do estrato desmatamento: UA = 0,88 +- 0,07
    ua = r["exatidao_usuario_perda"]
    assert ua["valor"] == pytest.approx(0.88, abs=5e-3)
    assert 1.96 * ua["ep"] == pytest.approx(0.07, abs=5e-3)

    # depende da fusao: area de desmatamento 21.158 +- 6.158 ha (artigo). Fundindo ganho com
    # nao-floresta a proporcao do estrato "outros" passa de 0,0040 (=2/325 x 0,645) para
    # 0,0033, e a area cai ~2,8%; o IC fica ~10% mais estreito. Valores calculados a mao:
    # 0,0176 + 0,32/165 + 0,66 x 2/400 = 0,022839 -> 20.555 ha.
    ar = r["area_perda_estimada_ha"]
    assert ar["valor"] == pytest.approx(20_555, abs=1)
    assert ar["valor"] == pytest.approx(21_158, rel=0.035)
    assert 1.96 * ar["ep"] == pytest.approx(6_158, rel=0.12)
    # exatidao do produtor do desmatamento: artigo 0,75 +- 0,21; fundido 0,77 +- 0,20
    pa = r["exatidao_produtor_perda"]
    assert pa["valor"] == pytest.approx(0.75, abs=0.025)
    assert 1.96 * pa["ep"] == pytest.approx(0.21, abs=0.02)
