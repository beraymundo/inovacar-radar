"""Dados sinteticos pequenos da ponte (sem internet), para todos os testes dela.

Coordenadas em metros a partir de (X0, Y0), em EPSG:31983; `caixa` monta os retangulos.
Municipio: 3000 x 3000 m. Base (gravada em EPSG:4674):
  VEGETACAO_ATUAL: V1 = (0,0,1000,3000) com um buraco em (100,2700,200,2800) e
                   V2 = (1000,0,2000,3000), vizinhas
  AREA_ANTROPIZADA: (2000,0,3000,3000)
Base com ano_imagem 2020, ou seja, desde = 2021.

PRODES (year):     A 2025 (100,100,400,400), 9 ha
                   B 2022 (900,1000,1100,1200), 4 ha, sobre V1 e V2 (antigo)
                   C 2023 (950,1050,1200,1250), sobrepoe B
                   D 2019 (500,2500,600,2600), fora do filtro
                   E 2026 (1500,2500,1700,2700), preliminar
DETER (view_date): F 2026-07-10 (500,500,700,700), corte, so DETER
                   G 2025-05-01 (250,250,500,500), corte, sobrepoe A
                   H 2026-06-01 (1500,1500,1800,1800), fogo (classe fora)
                   I 2020-07-31 (1700,100,1800,200), fora do filtro
                   J 2020-08-01 (1850,100,1950,200), no filtro, 1 ha
Radar (epoca):     K "2026" (1300,1300,1450,1450), so radar, 2,25 ha
                   L "2025" (92,92,408,408), franja de 8 m em volta de A
                   M "2025 e 2026" (500,500,700,700), igual a F
                   N "2026" (2500,100,2650,250), fora da vegetacao
"""

from pathlib import Path

import geopandas as gpd
from shapely.geometry import MultiPolygon, box

from inovacar import ponte_esquema as pe

EPSG = 31983
CRS = f"EPSG:{EPSG}"
X0, Y0 = 600000.0, 9300000.0
AREA = "sintetica"

PRODES = {
    "A": (2025, (100, 100, 400, 400)),
    "B": (2022, (900, 1000, 1100, 1200)),
    "C": (2023, (950, 1050, 1200, 1250)),
    "D": (2019, (500, 2500, 600, 2600)),
    "E": (2026, (1500, 2500, 1700, 2700)),
}
DETER = {
    "F": ("DESMATAMENTO_CR", "2026-07-10", (500, 500, 700, 700)),
    "G": ("DESMATAMENTO_CR", "2025-05-01", (250, 250, 500, 500)),
    "H": ("CICATRIZ_DE_QUEIMADA", "2026-06-01", (1500, 1500, 1800, 1800)),
    "I": ("DESMATAMENTO_CR", "2020-07-31", (1700, 100, 1800, 200)),
    "J": ("DESMATAMENTO_VEG", "2020-08-01", (1850, 100, 1950, 200)),
}
RADAR = {
    "K": ("2026", (1300, 1300, 1450, 1450)),
    "L": ("2025", (92, 92, 408, 408)),
    "M": ("2025 e 2026", (500, 500, 700, 700)),
    "N": ("2026", (2500, 100, 2650, 250)),
}

YAML = """\
nome: Area sintetica
uf: MA
codigo_ibge: 0000000
epsg: {epsg}
dados:
  limite: dados/{area}/limite.gpkg
  prodes: dados/{area}/prodes.gpkg
cobertura:
  fonte: sintetica
  classes_nativas: [3]
epocas:
  validacao:
    antes: ["2024-06-01", "2024-08-31"]
    depois: ["2025-06-01", "2025-08-31"]
  atual:
    antes: ["2024-06-01", "2024-08-31"]
    depois: ["2026-06-01", "2026-08-31"]
base_referencia:
  arquivo: dados/base_referencia/{area}.gpkg
  ano_imagem: 2020
  fonte: mapa sintetico
  licenca: não encontrada
"""


def caixa(x0, y0, x1, y1):
    """Retangulo em metros a partir da origem sintetica (EPSG:31983)."""
    return box(X0 + x0, Y0 + y0, X0 + x1, Y0 + y1)


def _camada(geoms, **colunas) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(dict(colunas), geometry=list(geoms), crs=CRS)


def vegetacao() -> list:
    v1 = caixa(0, 0, 1000, 3000).difference(caixa(100, 2700, 200, 2800))
    return [v1, caixa(1000, 0, 2000, 3000)]


def camadas_base(completa: bool = True) -> dict[str, gpd.GeoDataFrame]:
    """As camadas da base em EPSG:4674 (10 se completa, 2 se parcial)."""
    camadas = {
        pe.CAMADA_VEGETACAO: _camada(vegetacao()),
        pe.CAMADA_ANTROPIZADA: _camada([caixa(2000, 0, 3000, 3000)]),
    }
    if completa:
        camadas["AREA_CONSOLIDADA"] = _camada([caixa(2200, 200, 2800, 800)])
        camadas["VEGETACAO_2008"] = _camada([caixa(0, 0, 2200, 3000)])
        for i, nome in enumerate(pe.CAMADAS_COM_CLASSE):
            y = 100 + 300 * i
            camadas[nome] = _camada([caixa(2850, y, 2950, y + 100)], CLASSE=[1])
    return {
        nome: gpd.GeoDataFrame(
            gdf.drop(columns="geometry"),
            geometry=[MultiPolygon([g]) for g in gdf.geometry],
            crs=CRS,
        ).to_crs(pe.CRS_PONTE)
        for nome, gdf in camadas.items()
    }


def criar_base(caminho: Path, completa: bool = True) -> Path:
    """Grava o GeoPackage de referencia sintetico."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    for nome, gdf in camadas_base(completa).items():
        gdf.to_file(caminho, layer=nome, driver="GPKG", geometry_type="MultiPolygon")
    return caminho


def limite() -> gpd.GeoDataFrame:
    return _camada([caixa(0, 0, 3000, 3000)], nome=["x"])


def prodes(letras: str | None = None) -> gpd.GeoDataFrame:
    itens = [PRODES[k] for k in (letras or "".join(PRODES))]
    return _camada(
        [caixa(*c) for _, c in itens],
        year=[a for a, _ in itens],
        image_date=[f"{a}-08-01" for a, _ in itens],
    ).to_crs(pe.CRS_PONTE)


def deter(letras: str | None = None) -> gpd.GeoDataFrame:
    itens = [DETER[k] for k in (letras or "".join(DETER))]
    return _camada(
        [caixa(*c) for _, _, c in itens],
        classname=[n for n, _, _ in itens],
        view_date=[d for _, d, _ in itens],
    ).to_crs(pe.CRS_PONTE)


def radar(letras: str | None = None) -> gpd.GeoDataFrame:
    """Como o produto\\perda.gpkg (CRS metrico)."""
    itens = [RADAR[k] for k in (letras or "".join(RADAR))]
    geoms = [caixa(*c) for _, c in itens]
    return _camada(
        geoms,
        id_perda=list(range(1, len(itens) + 1)),
        area_ha=[g.area / 1e4 for g in geoms],
        epoca_deteccao=[e for e, _ in itens],
    )


def criar_projeto(raiz: Path, completa: bool = True) -> dict:
    """Projeto sintetico inteiro em `raiz`: YAML, base, limite, PRODES, DETER e radar.

    Os arquivos ficam nos caminhos padrao (dados\\sintetica, saidas\\sintetica\\produto).
    """
    raiz = Path(raiz)
    dados = raiz / "dados" / AREA
    produto = raiz / "saidas" / AREA / "produto"
    for pasta in (raiz / "config", dados, produto):
        pasta.mkdir(parents=True, exist_ok=True)
    config = raiz / "config" / f"{AREA}.yaml"
    config.write_text(YAML.format(epsg=EPSG, area=AREA), encoding="utf-8")
    base = criar_base(raiz / "dados" / "base_referencia" / f"{AREA}.gpkg", completa)
    arquivos = {
        "limite": (limite(), dados / "limite.gpkg"),
        "prodes": (prodes(), dados / "prodes.gpkg"),
        "deter": (deter(), dados / "deter.gpkg"),
        "radar": (radar(), produto / "perda.gpkg"),
    }
    for gdf, caminho in arquivos.values():
        gdf.to_file(caminho, driver="GPKG")
    return {
        "raiz": raiz,
        "config": config,
        "base": base,
        "pasta": raiz / "saidas" / AREA / "ponte",
        "epsg": EPSG,
        **{nome: caminho for nome, (_, caminho) in arquivos.items()},
    }


def _linha(fonte: str, ano: int, limites: tuple, **extra) -> dict:
    geom = caixa(*limites)
    ha = round(geom.area / 1e4, 4)
    linha = {
        "id_mancha": pe.id_mancha(fonte, ano, geom),
        "fonte_principal": fonte,
        "fontes": fonte,
        "n_fontes": 1,
        "ano": ano,
        "frac_prodes": 0.0,
        "frac_deter": 0.0,
        "frac_radar": 0.0,
        "area_alerta_ha": ha,
        "area_mancha_ha": ha,
        "area_ha": ha,
        "geometry": geom,
    }
    linha[f"frac_{fonte.lower()}"] = 1.0
    linha.update(extra)
    return linha


def proposta_sintetica() -> gpd.GeoDataFrame:
    """Proposta pronta (4 manchas pendentes, disjuntas, dentro da vegetacao), em EPSG:4674.

    Na ordem: PRODES antigo (B, 4 ha, sobre V1 e V2, pode_ter_voltado), PRODES 2025 (A, 9 ha,
    com DETER e radar), DETER (F, 4 ha, com radar) e radar (K, 2,25 ha).
    """
    return pe.montar_proposta(
        [
            _linha(
                "PRODES", 2022, PRODES["B"][1], prodes_ano=2022, prodes_data_imagem="2022-08-01",
                a_conferir="pode_ter_voltado",
            ),
            _linha(
                "PRODES", 2025, PRODES["A"][1], prodes_ano=2025, prodes_data_imagem="2025-08-01",
                fontes="PRODES+DETER+RADAR", n_fontes=3, frac_deter=0.25, frac_radar=1.0,
                deter_data_inicio="2025-05-01", deter_data_fim="2025-05-01", radar_epoca="2025",
                radar_inicio="2024-08-31", radar_fim="2025-08-31",
            ),
            _linha(
                "DETER", 2026, DETER["F"][2], fontes="DETER+RADAR", n_fontes=2, frac_radar=1.0,
                deter_data_inicio="2026-07-10", deter_data_fim="2026-07-10",
                radar_epoca="2025 e 2026", radar_inicio="2024-08-31", radar_fim="2025-08-31",
                a_conferir="so_deter",
            ),
            _linha(
                "RADAR", 2026, RADAR["K"][1], radar_epoca="2026", radar_inicio="2024-08-31",
                radar_fim="2026-08-31", a_conferir="so_radar",
            ),
        ],
        crs=CRS,
    )  # fmt: skip
