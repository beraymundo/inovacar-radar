"""Leitura da configuracao por area (config\\<area>.yaml), tolerante a variacoes de chave."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

# Epoca derivada (sem datas): uniao das deteccoes de varias epocas (comando 'unir').
EPOCA_PRODUTO = "produto"


@dataclass
class Epoca:
    base: tuple[str, str]
    final: tuple[str, str]


@dataclass
class Configuracao:
    nome: str
    epsg: int
    slug: str = ""
    uf: str = ""
    codigo_ibge: str = ""
    limite: Path = Path()
    imoveis: Path = Path()
    prodes: Path | None = None
    cobertura: Path = Path()
    autorizacoes: Path = Path()
    epocas: dict[str, Epoca] = field(default_factory=dict)
    classes_nativas: list[int] = field(default_factory=list)
    prodes_ano: int | None = None
    resolucao: float = 10.0
    cobertura_fonte: str = ""
    raiz: Path = Path()

    def rotulo_epoca(self, epoca: str) -> str:
        """Ano em que a epoca termina (ex.: "2026"); serve de rotulo em epoca_deteccao."""
        return self.epocas[epoca].final[1][:4]

    def saida(self, epoca: str) -> Path:
        return self.raiz / "saidas" / self.slug / epoca


def _par(valor) -> tuple[str, str]:
    if isinstance(valor, dict):
        valor = [valor.get("inicio") or valor.get("ini"), valor.get("fim")]
    inicio, fim = valor
    return str(inicio), str(fim)


def _epoca(valor) -> Epoca:
    if isinstance(valor, dict):
        for a, b in (("base", "final"), ("antes", "depois"), ("anterior", "recente")):
            if a in valor and b in valor:
                return Epoca(_par(valor[a]), _par(valor[b]))
        if "periodos" in valor:
            valor = valor["periodos"]
    if isinstance(valor, list | tuple) and len(valor) == 2:
        return Epoca(_par(valor[0]), _par(valor[1]))
    raise ValueError(f"Formato de epoca nao reconhecido: {valor!r}")


def carregar(caminho: Path, raiz: Path | None = None) -> Configuracao:
    raiz = Path(raiz) if raiz else Path(caminho).resolve().parent.parent
    dados = yaml.safe_load(Path(caminho).read_text(encoding="utf-8"))
    caminhos = dados.get("caminhos") or dados.get("dados") or {}

    def _caminho(chave: str) -> Path | None:
        valor = caminhos.get(chave) or dados.get(chave)
        return (raiz / valor) if isinstance(valor, str) and valor else None

    slug = Path(caminho).stem
    nome = str(dados.get("nome") or slug)
    pasta = raiz / "dados" / slug
    sec_cob = dados.get("cobertura") if isinstance(dados.get("cobertura"), dict) else {}
    classes = (
        dados.get("classes_vegetacao_nativa") or dados.get("classes_nativas")
        or sec_cob.get("classes_nativas") or []
    )  # fmt: skip
    sec_prodes = dados.get("prodes") if isinstance(dados.get("prodes"), dict) else {}
    ano = dados.get("prodes_ano") or sec_prodes.get("ano_referencia")
    return Configuracao(
        nome=nome,
        slug=slug,
        epsg=int(dados["epsg"]),
        uf=str(dados.get("uf", "")),
        codigo_ibge=str(dados.get("codigo_ibge", "")),
        limite=_caminho("limite") or pasta / "limite.gpkg",
        imoveis=_caminho("imoveis") or pasta / "imoveis.gpkg",
        prodes=_caminho("prodes") or (pasta / "prodes.gpkg"),
        cobertura=_caminho("cobertura") or pasta / "cobertura.tif",
        autorizacoes=_caminho("autorizacoes") or pasta / "autorizacoes.gpkg",
        epocas={k: _epoca(v) for k, v in (dados.get("epocas") or {}).items()},
        classes_nativas=[int(c) for c in classes],
        prodes_ano=int(ano) if ano else None,
        resolucao=float(dados.get("resolucao", 10.0)),
        cobertura_fonte=str(sec_cob.get("fonte") or ""),
        raiz=raiz,
    )
