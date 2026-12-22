import numpy as np
import rasterio

from inovacar.mosaico import (
    blocos,
    grade_alinhada,
    gravar_cog,
    ler_mosaico,
    mascara_scl,
    mediana_mascarada,
    reflectancia,
)


def test_grade_alinhada_multiplos_de_10():
    t, w, h = grade_alinhada((500003.0, 8999005.0, 500995.0, 9000001.0), 10)
    assert t.c % 10 == 0 and t.f % 10 == 0
    assert t.c <= 500003 and t.f >= 9000001
    assert t.c + w * 10 >= 500995 and t.f - h * 10 <= 8999005


def test_blocos_cobrem_tudo():
    area = sum((r1 - r0) * (c1 - c0) for r0, r1, c0, c1 in blocos(130, 70, 50))
    assert area == 130 * 70


def test_blocos_com_fase_cobrem_tudo_sem_repetir():
    for fase in ((0, 0), (30, 7), (64, 100), (99, 1)):
        cont = np.zeros((130, 90), int)
        for r0, r1, c0, c1 in blocos(130, 90, 64, fase):
            assert r1 > r0 and c1 > c0
            cont[r0:r1, c0:c1] += 1
        assert (cont == 1).all()
    cortes = {r0 for r0, *_ in blocos(130, 90, 64, (30, 7))}
    assert cortes == {0, 30, 94}


def test_mascara_scl():
    scl = np.array([0, 1, 3, 4, 5, 6, 8, 9, 10, 11, 7])
    assert mascara_scl(scl).tolist() == [False, False, False, True, True, True, False, False,
                                          False, False, True]  # fmt: skip


def test_mediana_ignora_nuvem():
    bandas = np.zeros((3, 3, 2, 2), np.float32)
    bandas[0] = 0.1
    bandas[1] = 0.2
    bandas[2] = 0.9  # cena nublada, valor absurdo
    scl = np.full((3, 2, 2), 4, np.uint8)
    scl[2] = 9  # nuvem
    scl[0, 0, 0] = 0  # sem dado em uma cena
    mediana, n = mediana_mascarada(bandas, scl)
    assert mediana[0, 1, 1] == np.float32(0.15)
    assert n[1, 1] == 2 and n[0, 0] == 1


def test_mediana_sem_cena_valida_vira_nan():
    bandas = np.full((2, 3, 1, 1), 0.3, np.float32)
    scl = np.full((2, 1, 1), 9, np.uint8)
    mediana, n = mediana_mascarada(bandas, scl)
    assert np.isnan(mediana).all() and n[0, 0] == 0


def test_reflectancia_dn_zero_nan():
    r = reflectancia(np.array([0, 1000, 3000], np.uint16))
    assert np.isnan(r[0]) and np.isclose(r[1], 0.0) and np.isclose(r[2], 0.2)


def test_cog_ida_e_volta(tmp_path):
    t = rasterio.transform.from_origin(500000, 9000000, 10, 10)
    dados = np.random.default_rng(0).uniform(0, 0.5, (3, 40, 40)).astype(np.float32)
    dados[:, 0, 0] = np.nan
    destino = tmp_path / "m.tif"
    gravar_cog(destino, dados, t, "EPSG:31983")
    lido, t2, crs = ler_mosaico(destino)
    so_uma, _, _ = ler_mosaico(destino, [1])
    np.testing.assert_array_equal(so_uma, lido[:1])
    assert t2 == t and crs.to_epsg() == 31983
    assert np.isnan(lido[:, 0, 0]).all()
    assert np.allclose(lido[:, 1:, 1:], dados[:, 1:, 1:], atol=1e-4)
    with rasterio.open(destino) as src:
        assert src.profile["driver"] == "GTiff" and src.profile["tiled"]


# ---------------------------------------------------------------- mosaico por blocos (offline)


class _CenaFalsa:
    """Cena sintetica: valores determinados pela posicao global (igual em qualquer bloco)."""

    def __init__(self, item, crs, transform, largura, altura, bandas=("red", "nir", "swir22")):
        self.id = item
        self.k = int(item.split("_")[1])
        self.h, self.w = altura, largura

    def _campos(self):
        rng = np.random.default_rng(100 + self.k)
        dn = rng.integers(1, 6000, (3, self.h, self.w)).astype(np.uint16)
        dn[:, rng.random((self.h, self.w)) < 0.03] = 0  # sem dado
        scl = rng.choice([4, 5, 6, 8, 9, 3], (self.h, self.w), p=[0.4, 0.2, 0.1, 0.1, 0.1, 0.1])
        return dn, scl.astype(np.uint8)

    def ler(self, janela):
        r0, r1, c0, c1 = janela
        dn, scl = self._campos()
        return dn[:, r0:r1, c0:c1], scl[r0:r1, c0:c1], [(0.0001, 0.0)] * 3

    def fechar(self):
        pass


def _montar_falso(monkeypatch, destino, bloco, n_cenas=5):
    from inovacar import mosaico as ms

    monkeypatch.setattr(ms, "buscar_cenas", lambda *a, **k: [f"S2_{i}" for i in range(n_cenas)])
    monkeypatch.setattr(ms, "_Cena", _CenaFalsa)
    # 130 x 90 px de 10 m: nenhum tamanho de bloco testado divide a grade
    limites = (500000.0, 8999100.0, 500900.0, 9000400.0)
    return ms.montar_mosaico(
        limites, "EPSG:31983", "2024-06-01", "2024-08-31", destino, 10.0, tamanho_bloco=bloco
    )


def _referencia_antiga(n_cenas, h, w):
    """Calculo da versao anterior: area inteira de uma vez, quantizacao e gravacao em COG."""
    cenas = [_CenaFalsa(f"S2_{i}", None, None, w, h) for i in range(n_cenas)]
    partes = [c.ler((0, h, 0, w)) for c in cenas]
    b = np.stack([reflectancia(p[0], 0.0001, 0.0) for p in partes])
    s = np.stack([p[1] for p in partes])
    m, n = mediana_mascarada(b, s)
    from inovacar.mosaico import percentil_indices

    return np.concatenate([m, percentil_indices(b, s)]), n


def test_mosaico_por_blocos_identico_ao_calculo_inteiro(tmp_path, monkeypatch):
    from inovacar.mosaico import quantizar

    h, w = 130, 90
    esperado, n = _referencia_antiga(5, h, w)
    esperado = quantizar(esperado)
    for bloco in (32, 50, 4096):  # varios blocos, bloco que nao divide a grade, bloco unico
        destino = tmp_path / f"m{bloco}.tif"
        rel = _montar_falso(monkeypatch, destino, bloco)
        assert rel["grade"]["altura"] == h and rel["grade"]["largura"] == w
        with rasterio.open(destino) as src:
            assert src.count == 5 and src.dtypes[0] == "int16" and src.nodata == -32768
            assert src.profile["tiled"]
            assert src.descriptions[0] == "red" and src.descriptions[4] == "nbr_p"
            assert np.array_equal(src.read(), esperado)  # identico bit a bit
        assert rel["pct_pixels_sem_dado"] == round(float(np.mean(n == 0) * 100), 3)
        assert rel["mediana_cenas_validas_por_pixel"] == float(np.median(n[n > 0]))
        assert not (tmp_path / f"m{bloco}.tmp.tif").exists()


def test_gravador_cog_igual_a_gravar_cog(tmp_path):
    from inovacar.mosaico import GravadorCOG

    t = rasterio.transform.from_origin(500000, 9000000, 10, 10)
    dados = np.random.default_rng(1).uniform(-0.2, 3.9, (3, 70, 50)).astype(np.float32)
    dados[:, 3, 3] = np.nan
    gravar_cog(tmp_path / "a.tif", dados, t, "EPSG:31983")
    with GravadorCOG(tmp_path / "b.tif", 3, 70, 50, t, "EPSG:31983") as g:
        for r0 in range(0, 70, 25):
            g.escrever((r0, min(r0 + 25, 70), 0, 50), dados[:, r0 : r0 + 25])
    with rasterio.open(tmp_path / "a.tif") as a, rasterio.open(tmp_path / "b.tif") as b:
        assert np.array_equal(a.read(), b.read())
        assert (a.read(1)[3, 3]) == -32768 and (a.read() == 32767).sum() == 0


def test_gravador_cog_com_erro_apaga_temporario(tmp_path):
    from inovacar.mosaico import GravadorCOG

    t = rasterio.transform.from_origin(0, 100, 10, 10)
    try:
        with GravadorCOG(tmp_path / "x.tif", 1, 10, 10, t, "EPSG:31983", ("red",)):
            raise ValueError("falha simulada")
    except ValueError:
        pass
    assert not (tmp_path / "x.tif").exists() and not (tmp_path / "x.tmp.tif").exists()


def test_contagem_cenas_acumulada_igual_a_direta():
    from inovacar.mosaico import ContagemCenas

    rng = np.random.default_rng(3)
    for n_cenas in (4, 5):  # numero par e impar de contagens positivas
        c = rng.integers(0, n_cenas + 1, (17, 23)).astype(np.uint16)
        c[0, 0] = 1
        acc = ContagemCenas()
        for r in range(0, 17, 5):
            acc.somar(c[r : r + 5])
        assert acc.pct_sem_dado == float(np.mean(c == 0) * 100)
        assert acc.mediana_positiva == float(np.median(c[c > 0]))
    vazio = ContagemCenas()
    vazio.somar(np.zeros((2, 2), np.uint16))
    assert vazio.mediana_positiva == 0.0 and vazio.pct_sem_dado == 100.0


def test_ambiente_gdal_limita_cache_por_arquivo():
    from inovacar import mosaico as ms

    # o cache de rede e por arquivo aberto (dezenas de COGs): precisa ser pequeno
    assert ms.VSI_CACHE_BYTES <= 4_000_000
    assert ms.GDAL_CACHEMAX_MB <= 512
    with ms._ambiente_gdal() as env:
        assert env.options["VSI_CACHE_SIZE"] == str(ms.VSI_CACHE_BYTES)


def test_mosaico_nao_aloca_proporcional_a_area(tmp_path, monkeypatch):
    """Grade sintetica grande com blocos pequenos: o pico de alocacao nao pode seguir a area."""
    import tracemalloc

    from inovacar import mosaico as ms

    class _CenaLeve:
        def __init__(self, item, crs, transform, largura, altura, bandas=()):
            self.id = item

        def ler(self, janela):
            r0, r1, c0, c1 = janela
            h, w = r1 - r0, c1 - c0
            dn = np.full((3, h, w), 2000, np.uint16)
            return dn, np.full((h, w), 4, np.uint8), [(0.0001, 0.0)] * 3

        def fechar(self):
            pass

    monkeypatch.setattr(ms, "buscar_cenas", lambda *a, **k: ["S2_0", "S2_1", "S2_2"])
    monkeypatch.setattr(ms, "_Cena", _CenaLeve)

    def pico_para(lado_px: int) -> float:
        limites = (500000.0, 9000000.0 - lado_px * 10, 500000.0 + lado_px * 10, 9000000.0)
        tracemalloc.start()
        ms.montar_mosaico(
            limites, "EPSG:31983", "2024-06-01", "2024-08-31", tmp_path / f"g{lado_px}.tif",
            10.0, tamanho_bloco=300, threads=1,
        )  # fmt: skip
        _, pico = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        return pico

    pequeno = pico_para(600)  # 0,36 Mpx
    grande = pico_para(2400)  # 5,8 Mpx (16x): matriz de 5 bandas x 4 bytes seriam 115 MB
    assert grande < pequeno * 1.2 + 2e6, (
        f"pico {pequeno / 1e6:.0f} MB na area pequena e {grande / 1e6:.0f} MB na grande: "
        "algo proporcional a area foi alocado"
    )
    assert grande < 60e6


def test_nanpercentil_vetorizado_igual_ao_numpy():
    from inovacar.mosaico import _nanpercentil_eixo0

    rng = np.random.default_rng(7)
    for n_cenas in (1, 2, 3, 7, 18):
        a = rng.uniform(-1, 1, (n_cenas, 40, 30)).astype(np.float32)
        a[rng.random(a.shape) < 0.4] = np.nan
        a[:, 0, 0] = np.nan  # pixel sem nenhuma cena valida
        for q in (0.0, 10.0, 25.0, 33.3, 50.0, 90.0, 100.0):
            with np.errstate(all="ignore"), __import__("warnings").catch_warnings():
                __import__("warnings").simplefilter("ignore")
                esperado = np.nanpercentile(a, q, axis=0)
            obtido = _nanpercentil_eixo0(a, q)
            assert obtido.dtype == esperado.dtype
            assert np.array_equal(obtido, esperado, equal_nan=True), (n_cenas, q)


def _item_local(pasta, nome, x0, y1, scl_valor=4, lado=40, semente=0):
    """Item STAC falso com COGs locais (red, nir, swir22, scl) de `lado` px de 10 m."""
    from types import SimpleNamespace

    rng = np.random.default_rng(semente)
    t = rasterio.transform.from_origin(x0, y1, 10, 10)
    ativos = {}
    for banda in ("red", "nir", "swir22", "scl"):
        cam = pasta / f"{nome}_{banda}.tif"
        scl = banda == "scl"
        dados = (
            np.full((lado, lado), scl_valor, np.uint8)
            if scl
            else rng.integers(500, 4000, (lado, lado)).astype(np.uint16)
        )
        with rasterio.open(
            cam, "w", driver="GTiff", dtype=dados.dtype, count=1, height=lado, width=lado,
            crs="EPSG:31983", transform=t, nodata=0,
        ) as d:  # fmt: skip
            d.write(dados, 1)
        ativos[banda] = SimpleNamespace(
            href=str(cam),
            extra_fields={"proj:shape": [lado, lado], "proj:transform": list(t)[:6]},
        )
    return SimpleNamespace(
        id=nome, assets=ativos,
        properties={"proj:code": "EPSG:31983", "earthsearch:boa_offset_applied": True},
    )  # fmt: skip


def test_pular_cenas_que_nao_cobrem_o_bloco_nao_muda_o_mosaico(tmp_path, monkeypatch):
    """Cenas vizinhas, com sobreposicao parcial e so nuvem: igual a ler todas em todo bloco."""
    from inovacar import mosaico as ms

    x, y = 500000.0, 9000000.0
    itens = [
        _item_local(tmp_path, "a", x, y, semente=1),
        _item_local(tmp_path, "b", x + 200, y - 200, semente=2),  # sobreposicao parcial
        _item_local(tmp_path, "c", x + 600, y - 600, semente=3),  # vizinha, canto oposto
        _item_local(tmp_path, "nuvem", x, y, scl_valor=9, semente=4),
        _item_local(tmp_path, "longe", x + 90000, y, semente=5),
    ]
    monkeypatch.setattr(ms, "buscar_cenas", lambda *a, **k: itens)
    monkeypatch.setattr(ms, "FOLGA_COBERTURA_PX", 2)
    lidos = []
    original = ms._ler_bloco

    def espiar(pool, cenas, janela):
        partes = original(pool, cenas, janela)
        lidos.append(len(partes))
        return partes

    def montar(nome):
        ms.montar_mosaico(
            (x, y - 1000, x + 1000, y), "EPSG:31983", "2024-06-01", "2024-08-31",
            tmp_path / nome, 10.0, tamanho_bloco=16, threads=2,
        )  # fmt: skip
        with rasterio.open(tmp_path / nome) as d:
            return d.read()

    monkeypatch.setattr(ms, "_ler_bloco", espiar)
    novo = montar("novo.tif")
    assert max(lidos) == 2  # a e b; nunca a pilha das 5 cenas

    # comportamento antigo: sem recorte por cobertura e sem descartar cena toda invalida
    def ler_tudo(self, janela):
        r0, r1, c0, c1 = janela
        win = rasterio.windows.Window(c0, r0, c1 - c0, r1 - r0)
        bandas, ajustes = [], []
        for nome in self.bandas:
            _, vrt, escala, desloc = self._vrt(nome)
            bandas.append(vrt.read(1, window=win))
            ajustes.append((escala, desloc))
        return np.stack(bandas), self._vrt("scl")[1].read(1, window=win), ajustes

    monkeypatch.setattr(ms._Cena, "ler", ler_tudo)
    lidos.clear()
    antigo = montar("antigo.tif")
    assert set(lidos) == {5}
    assert np.array_equal(novo, antigo)
    assert (novo != -32768).any() and (novo == -32768).any()


def test_janela_da_cena_outro_fuso_e_sem_metadado(tmp_path):
    from inovacar import mosaico as ms

    item = _item_local(tmp_path, "a", 500000.0, 9000000.0)
    t = rasterio.transform.from_origin(500000.0, 9000000.0, 10, 10)
    f = ms.FOLGA_COBERTURA_PX
    assert ms.janela_da_cena(item, "red", "EPSG:31983", t) == (-f, 40 + f, -f, 40 + f)
    # outro fuso: o retangulo tem de conter a imagem reprojetada
    from rasterio.warp import transform as reproj

    t2 = rasterio.transform.from_origin(-170000.0, 9000000.0, 10, 10)
    l0, l1, k0, k1 = ms.janela_da_cena(item, "red", "EPSG:31984", t2)
    xs, ys = reproj("EPSG:31983", "EPSG:31984", [500000, 500400] * 2, [9000000, 8999600] * 2)
    for px, py in zip(xs, ys, strict=True):
        assert k0 <= (px - t2.c) / 10 <= k1 and l0 <= (t2.f - py) / 10 <= l1
    item.properties.pop("proj:code")
    assert ms.janela_da_cena(item, "red", "EPSG:31983", t) is None


def test_fase_ladrilhos_usa_a_cena_que_mais_cobre():
    from types import SimpleNamespace

    from inovacar import mosaico as ms

    f = ms.FOLGA_COBERTURA_PX
    grande = SimpleNamespace(_cobertura=(-300 - f, 5000 + f, 100 - f, 5000 + f))
    pequena = SimpleNamespace(_cobertura=(-50 - f, 200 + f, -10 - f, 90 + f))
    assert ms._fase_ladrilhos([pequena, grande], 2000, 2000, 1024) == (724, 100)
    assert ms._fase_ladrilhos([SimpleNamespace(_cobertura=None)], 2000, 2000, 1024) == (0, 0)
