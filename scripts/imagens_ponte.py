"""Baixa so os recortes de imagem das manchas que a pagina de revisao mostra.

Uso, da raiz do projeto, depois de `inovacar ponte propor`:
    python scripts/imagens_ponte.py --config config/lagoa_do_mato.yaml
    inovacar ponte revisar --config config/lagoa_do_mato.yaml

Grava em <pasta da ponte>/recortes. Sem conta e sem API paga (Sentinel-2 publico, Earth Search).
Se parar no meio, rode de novo: continua de onde parou e tenta outra vez o que falhou.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
from pathlib import Path

import yaml

from inovacar import execucao as ex
from inovacar import ponte_imagens as pi
from inovacar import ponte_revisao as pr
from inovacar.configuracao import carregar


def _sair_sem_esperar() -> None:
    """Se uma leitura da internet ficou presa, encerra o processo sem esperar por ela."""
    if any(t.name.startswith(pi.PREFIXO_LEITURA) for t in threading.enumerate()):
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)  # seguro: as gravações já terminaram


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    p = argparse.ArgumentParser(description="Recortes de imagem para a revisão da ponte.")
    p.add_argument("--config", required=True, type=Path, help="config\\<area>.yaml")
    p.add_argument("--pasta", type=Path, help="padrão saidas\\<area>\\ponte")
    p.add_argument("--n", type=int, default=pr.LIMITE_PADRAO, help="as N maiores manchas (100)")
    p.add_argument(
        "--ano-antes", type=int, default=pi.ANO_ANTES_PADRAO,
        help=f"estação seca da imagem 'antes' ({pi.ANO_ANTES_PADRAO})",
    )  # fmt: skip
    p.add_argument(
        "--ano-depois", type=int, help="padrão: o ano mais recente com a estação seca encerrada"
    )
    p.add_argument(
        "--antes-fixo", action="store_true",
        help="usa --ano-antes também nas perdas antigas (padrão: o ano anterior ao da perda)",
    )  # fmt: skip
    p.add_argument("--tentativas", type=int, default=pi.TENTATIVAS, help="por recorte (3)")
    p.add_argument("--leituras", type=int, default=pi.THREADS, help="simultâneas, 1 a 8 (6)")
    a = p.parse_args(argv)
    try:
        cfg = carregar(a.config)
        pasta = a.pasta or cfg.raiz / "saidas" / cfg.slug / "ponte"
        r = pi.gerar_recortes(
            cfg, pasta, n=a.n, ano_antes=a.ano_antes, ano_depois=a.ano_depois,
            antes_fixo=a.antes_fixo, tentativas=a.tentativas, threads=a.leituras,
        )  # fmt: skip
    except KeyboardInterrupt:
        print(
            "Interrompido por Ctrl+C. Os recortes já gravados ficam; rode o mesmo comando "
            "para continuar.",
            file=sys.stderr,
        )
        _sair_sem_esperar()
        return 1
    except (ValueError, OSError, yaml.YAMLError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    print(
        f"{r['recortes_prontos']} de {r['recortes_pedidos']} recortes prontos em {r['tempo_s']} s "
        f"(pico de memória {ex.pico_memoria_mb()} MB)."
    )
    if r["falhas"]:
        print(
            f"{len(r['falhas'])} falharam (o cartão fica 'sem imagem' ou com a imagem "
            f"baixada antes); motivos em {Path(pasta) / pr.DIR_RECORTES / pi.ARQ_RESUMO}. "
            "Rode de novo para tentar outra vez."
        )
    if not r["recortes_prontos"]:
        return 1
    if pr._achar_imagens(cfg.saida("atual")):
        print("Aviso: esta área já tem mosaicos em saidas; a página usa os mosaicos.")
    print("Agora gere a página: inovacar ponte revisar --config ...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
