"""Confere se os arquivos que um YAML aponta sao mesmo do municipio dele.

Sem isso, um YAML copiado de outro municipio (so com nome e codigo trocados) reaproveitaria o
limite, a base e o PRODES do primeiro e geraria uma proposta do municipio errado, sem erro.
So le; quem chama roda antes de baixar ou gravar. Levanta ValueError.
"""

from __future__ import annotations

from pathlib import Path

import pyogrio
import yaml
from pyproj import CRS, Transformer

from inovacar import ponte_esquema as pe
from inovacar.configuracao import Configuracao, carregar

FOLGA_GRAUS = 0.01  # cerca de 1 km
AJUDA = "Para outro município, parta de config/modelo_ponte.yaml (ver docs/ponte.md)."


def _codigo(valor) -> str:
    texto = str(valor if valor is not None else "").strip()
    return str(int(texto)) if texto.isdigit() and int(texto) else ""


def _codigo_do_limite(limite: Path) -> str:
    """Codigo do IBGE gravado no arquivo de limite ('' se o arquivo nao o traz)."""
    campos = [str(c) for c in pyogrio.read_info(limite)["fields"]]
    if "codigo_ibge" not in campos:
        return ""
    tabela = pyogrio.read_dataframe(limite, columns=["codigo_ibge"], read_geometry=False)
    return _codigo(tabela["codigo_ibge"].iloc[0]) if len(tabela) else ""


def _arquivos(cfg: Configuracao, ponte: dict) -> dict[str, Path]:
    return {
        "limite": Path(cfg.limite),
        "base": ponte.get("arquivo"),
        "prodes": ponte.get("prodes") or cfg.prodes,
    }


def _outro_yaml_usa(config: Path, cfg: Configuracao, meus: dict[str, Path]) -> None:
    """Outro YAML da mesma pasta, de outro municipio, grava nos mesmos arquivos?

    Quem tem o nome do proprio YAML no caminho e o dono: uma copia mal feita nao trava o
    arquivo original.
    """
    for outro in sorted(config.parent.glob("*.yaml")):
        if outro.resolve() == config.resolve():
            continue
        try:
            o = carregar(outro, raiz=cfg.raiz)
            deles = _arquivos(o, pe.ler_config_ponte(outro, raiz=cfg.raiz))
        except (ValueError, TypeError, KeyError, AttributeError, OSError, yaml.YAMLError):
            continue  # YAML incompleto (o modelo, por exemplo) nao disputa arquivo
        codigo = _codigo(o.codigo_ibge)
        if not codigo or codigo == _codigo(cfg.codigo_ibge):
            continue
        usados = {p.resolve() for p in deles.values() if p}
        for caminho in meus.values():
            if not caminho or caminho.resolve() not in usados:
                continue
            if cfg.slug in (caminho.parent.name, caminho.stem):
                continue
            raise ValueError(
                f"{config.name} (município {_codigo(cfg.codigo_ibge)}) aponta para "
                f"{_curto(caminho, cfg.raiz)}, que é o arquivo de {outro.name} (município "
                f"{codigo}). Troque os caminhos do YAML, ou apague essas linhas para usar o "
                f"padrão com o nome do YAML. {AJUDA}"
            )


def _curto(caminho: Path, raiz: Path) -> str:
    try:
        return Path(caminho).resolve().relative_to(Path(raiz).resolve()).as_posix()
    except ValueError:
        return str(caminho)


def _caixa(arquivo: Path, camada: str | None = None) -> tuple | None:
    info = pyogrio.read_info(arquivo, layer=camada, force_total_bounds=True)
    if not info.get("crs") or info.get("total_bounds") is None:
        return None
    para_graus = Transformer.from_crs(CRS.from_user_input(info["crs"]), pe.CRS_PONTE,
                                      always_xy=True)  # fmt: skip
    return para_graus.transform_bounds(*info["total_bounds"])


def _cabe(dentro: tuple, fora: tuple) -> bool:
    f = FOLGA_GRAUS
    return (
        dentro[0] >= fora[0] - f and dentro[1] >= fora[1] - f
        and dentro[2] <= fora[2] + f and dentro[3] <= fora[3] + f
    )  # fmt: skip


def _base_do_municipio(base: Path, limite: Path, raiz: Path) -> None:
    """A base recortada cabe no limite; um mapa maior (o do estado) contem o limite."""
    try:
        camada = pe.nome_camada(base, pe.CAMADA_VEGETACAO)
        if camada is None:
            return
        caixa_base, caixa_limite = _caixa(base, camada), _caixa(limite)
    except (ValueError, OSError, pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError):
        return  # arquivo ilegivel: quem le a base depois explica
    if caixa_base is None or caixa_limite is None:
        return
    if not (_cabe(caixa_base, caixa_limite) or _cabe(caixa_limite, caixa_base)):
        raise ValueError(
            f"A base {_curto(base, raiz)} não é do município do limite {_curto(limite, raiz)}: "
            f"ela cai fora dele. Confira os caminhos do YAML. {AJUDA}"
        )


def conferir_area(
    config: Path,
    cfg: Configuracao,
    ponte: dict,
    base_do_usuario: bool = False,
    prodes_do_usuario: bool = False,
    base_sera_refeita: bool = False,
) -> None:
    """Para se os arquivos do YAML forem de outro municipio.

    `base_do_usuario` e `prodes_do_usuario`: vieram pela linha de comando, nao se conferem.
    """
    meus = _arquivos(cfg, ponte)
    if base_do_usuario:
        meus.pop("base")
    if prodes_do_usuario:
        meus.pop("prodes")
    limite, pedido = meus["limite"], _codigo(cfg.codigo_ibge)
    if limite.exists() and pedido:
        try:
            gravado = _codigo_do_limite(limite)
        except (OSError, pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError):
            gravado = ""
        if gravado and gravado != pedido:
            raise ValueError(
                f"O limite {_curto(limite, cfg.raiz)} é do município {gravado}, mas "
                f"{Path(config).name} pede o {pedido}. Os caminhos do YAML são de outro "
                f"município. {AJUDA}"
            )
    _outro_yaml_usa(Path(config), cfg, meus)
    base = meus.get("base")
    if base and not base_sera_refeita and base.exists() and limite.exists():
        _base_do_municipio(base, limite, cfg.raiz)
