"""`inovacar ponte <acao>`: linha de comando da ponte entre os alertas e a base de referencia.

So este modulo imprime e decide o codigo de saida; os demais devolvem dicionarios e levantam
ValueError. Codigos: 0 certo (inclusive "nada a aplicar"), 1 erro, 2 opcao errada.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from pathlib import Path

import pyogrio
import shapely
import yaml

from inovacar import execucao as ex
from inovacar import ponte_esquema as pe
from inovacar.configuracao import Configuracao, carregar
from inovacar.ponte_area import conferir_area


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="inovacar ponte",
        description="Dos alertas oficiais (PRODES, DETER) e do radar para uma nova versão do "
        "mapa de referência, com revisão de uma pessoa. Indício de perda não é irregularidade.",
    )
    sub = p.add_subparsers(dest="acao")

    def novo(nome: str, ajuda: str) -> argparse.ArgumentParser:
        s = sub.add_parser(nome, help=ajuda, description=ajuda)
        s.add_argument("--config", required=True, type=Path, help="config\\<area>.yaml")
        s.add_argument("--pasta", type=Path, default=None, help="padrão saidas\\<area>\\ponte")
        return s

    s = novo("propor", "junta as fontes numa lista de manchas sem sobreposição")
    s.add_argument("--base", type=Path, help="GeoPackage do mapa de referência")
    s.add_argument("--prodes", type=Path)
    s.add_argument("--deter", type=Path)
    s.add_argument("--radar", type=Path)
    s.add_argument("--desde", type=int, help="primeiro ano aceito (padrão: ano do mapa + 1)")
    s.add_argument("--area-min-ha", type=float, help=f"padrão {pe.AREA_MIN_HA}")
    s.add_argument("--fontes", nargs="+", type=str.lower, choices=["prodes", "deter", "radar"])
    grupo = s.add_mutually_exclusive_group()
    grupo.add_argument("--refazer", action="store_true", help="descarta proposta sem decisões")
    grupo.add_argument("--atualizar", action="store_true", help="mantém as manchas decididas")

    s = novo("revisar", "gera a página de revisão ou importa as decisões (CSV)")
    s.add_argument("--decisoes", type=Path, help="CSV com as decisões a importar")
    s.add_argument("--reabrir", action="store_true",
                   help="com --decisoes: aceita devolver manchas decididas a pendente")
    s.add_argument("--limite", type=int, help="manchas por página, da maior para a menor")
    s.add_argument("--fonte", type=str.upper, choices=list(pe.FONTES))
    s.add_argument("--situacao", type=str.lower, choices=list(pe.SITUACOES))
    s.add_argument("--ids", nargs="+")
    s.add_argument("--titulo")

    s = novo("servir", "revisão como site interno, para várias pessoas (sem senha)")
    s.add_argument("--endereco", default="127.0.0.1",
                   help="padrão 127.0.0.1 (só este computador)")
    s.add_argument("--porta", type=int, default=8765)
    s.add_argument("--lote", type=int, default=20, help="manchas por vez para cada analista")
    s.add_argument("--reserva-horas", type=float, default=2.0,
                   help="quanto tempo sem uso até a reserva expirar")
    s.add_argument("--ordem", choices=["area", "aprendizado"], default="area",
                   help="aprendizado: primeiro os grupos com menor taxa de recusa")
    s.add_argument("--links-simples", action="store_true",
                   help="usa /analista e /painel, sem código: qualquer pessoa da rede entra")

    s = novo("aplicar", "gera uma nova versão do mapa com as manchas aceitas")
    s.add_argument("--base", type=Path, help="o mesmo GeoPackage usado em 'propor'")
    s.add_argument("--simular", action="store_true", help="calcula e mostra, sem gravar versão")
    s.add_argument("--validador", type=Path, help="validator.py do validador oficial (opcional)")

    s = novo("desfazer", "volta à versão anterior")
    s.add_argument("--para", help="versão de destino, ex.: v0000")
    return p


def _ha(valor: float) -> str:
    return f"{valor:,.2f}".replace(",", " ").replace(".", ",")


def _manchas(n: int) -> str:
    return f"{n} mancha" if n == 1 else f"{n} manchas"


def _propor(cfg: Configuracao, ponte: dict, pasta: Path, args) -> str | None:
    from inovacar.ponte_proposta import propor

    nomes = ("base", "prodes", "deter", "radar", "desde", "area_min_ha", "fontes", "refazer",
             "atualizar")  # fmt: skip
    r = propor(cfg, ponte, pasta, **{n: getattr(args, n) for n in nomes})
    print(f"Proposta: {_manchas(r['n_manchas'])}, {_ha(r['area_proposta_ha'])} ha dentro da "
          "vegetação do mapa.")  # fmt: skip
    for fonte, v in r["por_fonte_principal"].items():
        print(f"  {fonte}: {_manchas(v['n'])}, {_ha(v['area_ha'])} ha")
    c = r.get("prodes_consolidado")
    if c:
        pct = "" if c["pct"] is None else f", {_ha(c['pct'])}% da vegetação do mapa"
        print(f"Só o PRODES consolidado, de {c['desde']} a {c['ate']} (sem o preliminar, o DETER "
              f"e o radar): {_ha(c['area_ha'])} ha{pct}.")  # fmt: skip
    if r["n_decididas_mantidas"]:
        print(f"  Decisões mantidas: {r['n_decididas_mantidas']}")
    for aviso in r["avisos"]:
        print(f"Aviso: {aviso}")
    print(f"Arquivos em {pasta}")
    return "propor"


def _revisar(cfg: Configuracao, ponte: dict, pasta: Path, args) -> str | None:
    from inovacar import ponte_revisao

    if args.decisoes:
        r = ponte_revisao.importar_decisoes(pasta, args.decisoes, args.reabrir)
        print(f"Importadas {r['linhas']} linhas; {r['alteradas']} decisões mudaram.")
        print(f"Aceitas: {r['aceitas']}  Recusadas: {r['recusadas']}  "
              f"Pendentes: {r['pendentes']}")  # fmt: skip
        if r["reabertas"]:
            print(f"Voltaram a pendente: {r['reabertas']}")
        if r["antigas_em_lote"]:
            print(f"Aviso: {r['antigas_em_lote']} de perda antiga vieram aceitas em lote. A "
                  "vegetação pode ter voltado: confira uma a uma antes de aplicar.")  # fmt: skip
        return "revisar_importar" if r["alteradas"] else None
    nomes = ("limite", "fonte", "situacao", "ids", "titulo")
    opcoes = {n: getattr(args, n) for n in nomes if getattr(args, n) is not None}
    pagina = ponte_revisao.gerar_pagina(cfg, pasta, ponte=ponte, **opcoes)
    print(f"Página de revisão: {pagina}")
    print(f"Planilha (alternativa): {pasta / pe.ARQ_DECISOES_MODELO}")
    print("Depois: inovacar ponte revisar --config ... --decisoes <arquivo.csv>")
    return "revisar_pagina"


def _so_local(endereco: str) -> bool:
    if endereco.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(endereco).is_loopback
    except ValueError:
        return False


def _importar_no_fim(revisao) -> None:
    try:
        r = revisao.importar()
    except (ValueError, OSError) as erro:
        print(f"Erro ao importar: {erro}")
        print(f"As decisões continuam em {revisao.arquivo}.")
        return
    print(f"Importadas {r['linhas']} linhas; {r['alteradas']} decisões mudaram na proposta.")
    if r["superadas"]:
        print(f"Aviso: {r['superadas']} decididas por fora depois; ficou a da proposta.")
    if r["guardado"]:
        print(f"Cópia do que foi importado: {revisao.pasta / r['guardado']}")


def _servir(cfg: Configuracao, ponte: dict, pasta: Path, args) -> None:
    from inovacar.ponte_servidor import AVISO_ORDEM, Site

    site = Site(
        cfg, pasta, ponte, args.endereco, args.porta, lote=args.lote,
        reserva_s=args.reserva_horas * 3600, ordem=args.ordem,
        links_simples=args.links_simples,
    )  # fmt: skip
    try:
        local = _so_local(args.endereco)
        host = args.endereco
        if host == "0.0.0.0":  # noqa: S104
            host = "<IP deste computador>"
        base = f"http://{host}:{site.porta}"
        print("Revisão no ar. Não há senha própria: quem tiver o link entra.")
        if args.links_simples:
            print("Aviso: com --links-simples o endereço não tem código. Quem alcançar este "
                  "computador pela rede entra, decide e importa. Use só em teste.")  # fmt: skip
        if not local:
            print(f"Aviso: com --endereco {args.endereco}, qualquer pessoa da rede que tenha o "
                  "link entra e decide, e a conexão não é cifrada. Em produção, o acesso deve "
                  "ficar atrás do login do órgão.")  # fmt: skip
        if args.ordem == "aprendizado":
            print(AVISO_ORDEM)
        print(f"Analistas: {base}/{site.codigo}{'' if args.links_simples else '/'}")
        print(f"Quem coordena (painel e importação; não repasse): "
              f"{base}/{site.codigo_coordena}{'' if args.links_simples else '/painel'}")
        print(f"Decisões gravadas em {site.revisao.arquivo}")
        print("Ctrl+C encerra e importa as decisões. O mapa só muda com 'ponte aplicar'.",
              flush=True)  # fmt: skip
        try:
            site.httpd.serve_forever()
        except KeyboardInterrupt:
            print("Encerrando.")
        _importar_no_fim(site.revisao)
    finally:
        site.fechar()


def _mostrar_validador(r: dict) -> None:
    v = r["validador"]
    motivo = f" ({v['motivo']})" if v.get("motivo") else ""
    print(f"Validador oficial: {v['resultado'].replace('_', ' ')}{motivo}")


def _aplicar(cfg: Configuracao, ponte: dict, pasta: Path, args) -> str | None:
    from inovacar import ponte_versoes

    base = args.base or ponte.get("arquivo")
    if not base:
        raise ValueError("Informe --base ou base_referencia.arquivo no YAML.")
    r = ponte_versoes.aplicar(
        pasta, Path(base), cfg.epsg, simular=args.simular, validador=args.validador
    )
    if r["nada_a_aplicar"]:
        for aviso in r.get("avisos", []):
            print(f"Aviso: {aviso}")
        print(f"Nada a aplicar: as manchas aceitas ({r['n_manchas']}) são as da versão "
              f"{r['versao']}.")  # fmt: skip
        if r.get("validador"):
            _mostrar_validador(r)
        return None
    sem_efeito = [a for a in r["avisos"] if a.endswith(ponte_versoes.SEM_EFEITO)]
    for aviso in r["avisos"]:
        if aviso not in sem_efeito[3:]:
            print(f"Aviso: {aviso}")
    if len(sem_efeito) > 3:
        print(f"Aviso: mais {_manchas(len(sem_efeito) - 3)} na mesma situação.")
    prefixo = "Simulação (nada gravado)" if r["simulado"] else f"Versão {r['versao']} criada"
    n = r["n_manchas"]
    print(f"{prefixo}: {n} {'mancha aceita' if n == 1 else 'manchas aceitas'}.")
    print(f"  Retirada da vegetação: {_ha(r['area_removida_ha'])} ha")
    print(f"  Acrescentada à área antropizada: {_ha(r['area_acrescentada_ha'])} ha")
    print(f"  Já estava como antropizada: {_ha(r['sobreposicao_previa_ha'])} ha")
    if r["simulado"]:
        return "aplicar_simular"
    print(f"Base nova: {r['base']}")
    if args.validador:
        _mostrar_validador(r)
    return "aplicar"


def _desfazer(cfg: Configuracao, ponte: dict, pasta: Path, args) -> str | None:
    from inovacar import ponte_versoes

    r = ponte_versoes.desfazer(pasta, args.para)
    print(f"Versão atual: {r['versao']} (antes: {r['de']}).")
    print(f"Base: {r['base']}")
    print(r["mensagem"])
    return "desfazer"


ACOES = {
    "propor": _propor, "revisar": _revisar, "servir": _servir, "aplicar": _aplicar,
    "desfazer": _desfazer,
}  # fmt: skip


def _guardar_desempenho(pasta: Path, nome: str) -> None:
    """Copia tempo e memoria da ultima etapa de execucao.json para medidas.json."""
    medidas = pasta / pe.ARQ_MEDIDAS
    try:
        dados = json.loads(medidas.read_text(encoding="utf-8"))
        etapa = json.loads((pasta / "execucao.json").read_text(encoding="utf-8"))["etapas"][-1]
        dados.setdefault("desempenho", {})[nome] = {
            "duracao_s": etapa["duracao_s"],
            "pico_memoria_mb": etapa["pico_memoria_mb"],
        }
        pe.gravar_json_atomico(medidas, dados)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        pass  # medida de desempenho nunca derruba o comando


def _area_km2(cfg: Configuracao) -> float | None:
    from inovacar.cli import _area_km2 as area

    return area(cfg, None)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if not args.acao:
        parser.print_help()
        return 0
    try:
        cfg = carregar(args.config)
        ponte = pe.ler_config_ponte(args.config, raiz=cfg.raiz)
        pasta = args.pasta or cfg.raiz / "saidas" / cfg.slug / "ponte"
        if args.acao == "propor":  # antes de gravar qualquer coisa, inclusive execucao.json
            conferir_area(args.config, cfg, ponte, base_do_usuario=args.base is not None,
                          prodes_do_usuario=args.prodes is not None)  # fmt: skip
        nome = f"ponte {args.acao}"
        with ex.etapa(nome, pasta, args, _area_km2(cfg)):
            feito = ACOES[args.acao](cfg, ponte, pasta, args)
        if feito:  # quem nao fez o trabalho nao sobrescreve a medida de quem fez
            _guardar_desempenho(pasta, feito)
    except PermissionError as erro:
        arquivo = Path(erro.filename).name if erro.filename else "o arquivo"
        print(f"Erro: {pe.MSG_ABERTO.format(nome=arquivo)}", file=sys.stderr)
        return 1
    except (
        ValueError, OSError, yaml.YAMLError,
        pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError,
    ) as erro:  # fmt: skip
        if "database is locked" in str(erro):
            erro = "Um GeoPackage está travado: feche o arquivo no QGIS ou no programa que o usa."
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    except shapely.errors.GEOSException as erro:
        print(f"Erro: um contorno não pôde ser processado ({erro}).",
              file=sys.stderr)  # fmt: skip
        return 1
    return 0
