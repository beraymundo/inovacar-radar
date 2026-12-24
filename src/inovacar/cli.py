"""Linha de comando do InovaCAR."""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import time
from pathlib import Path

import geopandas as gpd
from shapely.geometry import box

from inovacar import __version__
from inovacar import acuracia as ac
from inovacar import amostragem as am
from inovacar import autorizacoes as au
from inovacar import base_atualizada as ba
from inovacar import cruzamento as cz
from inovacar import deteccao as dt
from inovacar import execucao as ex
from inovacar import fontes as fn
from inovacar import mapa as mp
from inovacar import mosaico as ms
from inovacar import relatorio as rl
from inovacar import uniao as un
from inovacar.configuracao import EPOCA_PRODUTO, Configuracao, carregar

SUBCOMANDOS = (
    "mosaico", "detectar", "cruzar", "acuracia", "mapa", "base", "relatorio", "executar", "rgb",
    "amostrar", "acuracia-pontos", "unir", "autorizacoes",
)  # fmt: skip


def _epoca(cfg: Configuracao, nome: str):
    if nome not in cfg.epocas:
        raise SystemExit(f"Epoca '{nome}' nao existe na configuracao ({list(cfg.epocas)}).")
    return cfg.epocas[nome]


def _gravar_json(caminho: Path, dados: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


def _exigir(cfg: Configuracao, *arquivos: Path | None) -> None:
    """Sai com uma linha clara (sem traceback) se faltar arquivo de dados da area."""
    faltam = [a for a in arquivos if a is not None and not Path(a).exists()]
    if faltam:
        nomes = ", ".join(Path(a).name for a in faltam)
        raise SystemExit(
            f"faltam os dados de {cfg.slug} ({nomes}): rode python -m inovacar.fontes "
            f"--codigo-ibge {cfg.codigo_ibge or '<codigo IBGE>'} --uf {cfg.uf or '<UF>'} "
            f"--bioma <bioma> --saida dados/{cfg.slug} (ver README, 'Baixar os dados')"
        )


def _rel(caminho: Path, raiz: Path) -> str:
    """Caminho relativo a raiz do projeto (sem expor pasta de usuario); so o nome se fora dela."""
    try:
        return Path(caminho).resolve().relative_to(Path(raiz).resolve()).as_posix()
    except ValueError:
        return Path(caminho).name


def _limites(cfg: Configuracao, janela_km: float | None):
    _exigir(cfg, cfg.limite)
    limite = gpd.read_file(cfg.limite).to_crs(cfg.epsg)
    xmin, ymin, xmax, ymax = limite.total_bounds
    if janela_km:
        cx, cy = limite.geometry.union_all().representative_point().coords[0]
        r = janela_km * 500
        xmin, ymin, xmax, ymax = cx - r, cy - r, cx + r, cy + r
    return (xmin, ymin, xmax, ymax)


def cmd_mosaico(cfg: Configuracao, epoca: str, args) -> None:
    ep = _epoca(cfg, epoca)
    saida = cfg.saida(epoca)
    limites = _limites(cfg, args.janela_km)
    for rotulo, (ini, fim) in (("base", ep.base), ("final", ep.final)):
        destino = saida / f"mosaico_{rotulo}.tif"
        print(f"Mosaico {rotulo} ({ini} a {fim})...")
        rel = ms.montar_mosaico(
            limites, f"EPSG:{cfg.epsg}", ini, fim, destino, cfg.resolucao,
            nuvem_max=args.nuvem_max, max_cenas=args.max_cenas,
            tamanho_bloco=args.bloco_px,
        )  # fmt: skip
        print(f"  {rel['n_cenas_usadas']} cenas, {rel['pct_pixels_sem_dado']}% sem dado, "
              f"{rel['tempo_s']} s")  # fmt: skip


def cmd_rgb(cfg: Configuracao, epoca: str, args) -> None:
    """Cor natural (base e final) para o mapa, com o mesmo estiramento nas duas epocas."""
    ep = _epoca(cfg, epoca)
    saida = cfg.saida(epoca)
    limites = _limites(cfg, args.janela_km)
    estir = None
    for rotulo, (ini, fim) in (("base", ep.base), ("final", ep.final)):
        print(f"RGB {rotulo} ({ini} a {fim}), {args.resolucao_rgb:g} m...")
        rel = ms.montar_rgb(
            limites, f"EPSG:{cfg.epsg}", ini, fim, saida / f"rgb_{rotulo}.tif",
            args.resolucao_rgb, nuvem_max=args.nuvem_max, max_cenas=args.max_cenas,
            estiramento=estir,
        )  # fmt: skip
        estir = tuple(rel["estiramento_reflectancia"])
        print(f"  {rel['n_cenas_usadas']} cenas, {rel['pct_pixels_sem_dado']}% sem dado")


def _limite_se_janela(cfg: Configuracao):
    _exigir(cfg, cfg.limite)
    return gpd.read_file(cfg.limite)


def _entradas(cfg: Configuracao, saida: Path):
    """Mosaicos, vegetacao da base (sem o que o PRODES de anos anteriores ja marcou) e PRODES."""
    _exigir(cfg, cfg.cobertura)
    prodes = gpd.read_file(cfg.prodes) if cfg.prodes is not None and cfg.prodes.exists() else None
    excluir = ac.anteriores(prodes, cfg.prodes_ano) if prodes is not None else None
    ent = dt.preparar_entradas(
        saida / "mosaico_base.tif", saida / "mosaico_final.tif", cfg.cobertura,
        cfg.classes_nativas, _limite_se_janela(cfg), excluir,
    )  # fmt: skip
    return ent, prodes


def _ler_limiares(caminho: Path) -> dt.Limiares:
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    chaves = {f.name for f in dataclasses.fields(dt.Limiares)}
    return dt.Limiares(**{k: v for k, v in dados.items() if k in chaves})


def _limiares_para_usar(args, saida: Path, raiz: Path | None = None) -> tuple[dt.Limiares, str]:
    """Ordem: --limiares arquivo; padrao se --limiares-padrao; senao os desta pasta; senao padrao.

    Os limiares NAO sao recalibrados aqui: calibrar so com o comando 'acuracia' (ou
    'executar --calibrar').
    """
    if args.limiares:
        return _ler_limiares(args.limiares), f"arquivo {_rel(args.limiares, raiz or Path.cwd())}"
    arq = saida / "limiares.json"
    if arq.exists() and not args.limiares_padrao:
        return _ler_limiares(arq), f"calibrados nesta pasta ({_rel(arq, raiz or Path.cwd())})"
    return dt.Limiares(args.queda_ndvi, args.ndvi_final), "padrao da linha de comando"


def _ajuste_controle(ent: dict, prodes, limiar_queda: float) -> dict:
    """Deslocamento mediano de NDVI da vegetacao estavel (fora do PRODES e de quedas grandes)."""
    excluir = None
    if prodes is not None and len(prodes):
        excluir = ac._mascara_poligonos(
            prodes.to_crs(ent["crs"]).geometry, ent["transform"], ent["crs"],
            ent["ndvi_base"].shape,
        )  # fmt: skip
    res = dt.deslocamento_controle(
        ent["ndvi_base"], ent["ndvi_final"], ent["vegetacao"], excluir,
        limiar_queda + dt.MARGEM_QUEDA_CONTROLE,
    )  # fmt: skip
    print(f"Ajuste por controle: deslocamento {res['deslocamento']:+.4f} "
          f"({res['n_pixels']} pixels de controle)")  # fmt: skip
    if res["aviso"]:
        print(f"AVISO: {res['aviso']}")
    return res


def cmd_detectar(cfg: Configuracao, epoca: str, args) -> None:
    saida = cfg.saida(epoca)
    ent, prodes = _entradas(cfg, saida)
    lim, origem = _limiares_para_usar(args, saida, cfg.raiz)
    print(f"Limiares ({origem}): {lim}")
    ajuste = None
    desl = 0.0
    if getattr(args, "ajuste_controle", False):
        ajuste = _ajuste_controle(ent, prodes, lim.queda_ndvi)
        desl = ajuste["deslocamento"]
    mascara = dt.detectar_perda(
        ent["ndvi_base"], ent["ndvi_final"], ent["vegetacao"], lim,
        ent["nbr_base"], ent["nbr_final"], area_min_ha=args.area_min_ha, resolucao=cfg.resolucao,
        deslocamento_ndvi=desl,
    )  # fmt: skip
    gdf = dt.vetorizar(mascara, ent["transform"], ent["crs"], args.area_min_ha)
    gdf.to_file(saida / "perda.gpkg", layer="perda", driver="GPKG")
    dt.gravar_mascara(saida / "perda.tif", mascara, ent["transform"], ent["crs"])
    extra = {"ajuste_controle": ajuste} if ajuste is not None else {}
    _gravar_json(saida / "limiares_usados.json", {**lim.dict(), "origem": origem, **extra})
    print(f"Perda: {len(gdf)} poligonos, {gdf['area_ha'].sum():.1f} ha")


def _area_analisada(cfg: Configuracao, janela_km: float | None):
    """Geometria (CRS metrico) da area analisada: a janela ou o municipio todo."""
    limite = gpd.read_file(cfg.limite).to_crs(cfg.epsg)
    if not janela_km:
        return limite.geometry.union_all()
    return box(*_limites(cfg, janela_km))


def cmd_cruzar(cfg: Configuracao, epoca: str, args) -> None:
    saida = cfg.saida(epoca)
    perda = gpd.read_file(saida / "perda.gpkg")
    _exigir(cfg, cfg.imoveis)
    imoveis = gpd.read_file(cfg.imoveis)
    resultado, resumo = cz.cruzar(
        perda, imoveis, cfg.epsg, area_analisada=_area_analisada(cfg, args.janela_km)
    )
    csv, gpkg = cz.gravar(resultado, saida)
    usados = saida / "limiares_usados.json"
    resumo["limiares"] = (
        json.loads(usados.read_text(encoding="utf-8")) if usados.exists() else "nao registrados"
    )
    if isinstance(resumo["limiares"], dict) and "ajuste_controle" in resumo["limiares"]:
        resumo["ajuste_controle"] = resumo["limiares"]["ajuste_controle"]
    _gravar_json(saida / "resumo.json", resumo)
    print(f"{resumo['n_imoveis_com_perda']} imoveis com perda; tabela em {csv}")


def _texto_concordancia(rel: dict) -> str:
    """Linha de concordancia; sem metade de teste (janela pequena), avisa e usa a area toda."""
    t = rel.get("teste_resumo")
    aviso = ""
    if not t or t.get("f1") is None:
        t = (rel.get("area_toda") or {}).get("geral") or {}
        aviso = (
            "AVISO: janela pequena: sem metade de validacao; numeros abaixo sao da area toda, "
            "usada na calibracao.\n"
        )
    return (
        f"{aviso}Concordancia: precisao {t.get('precisao')}, revocacao {t.get('revocacao')}, "
        f"F1 {t.get('f1')}"
    )


def cmd_acuracia(cfg: Configuracao, epoca: str, args) -> None:
    if cfg.prodes is None or not cfg.prodes.exists():
        raise SystemExit("Sem PRODES (config 'prodes'): nao ha como medir a acuracia.")
    saida = cfg.saida(epoca)
    ent, prodes = _entradas(cfg, saida)
    ref_gdf = ac.filtrar_ano(prodes, cfg.prodes_ano)
    ajuste = None
    if getattr(args, "ajuste_controle", False):
        ajuste = _ajuste_controle(ent, prodes, dt.Limiares(args.queda_ndvi).queda_ndvi)
        ent["ndvi_final"] = ent["ndvi_final"] - ajuste["deslocamento"]  # NDVI "de ano normal"
    ref = ac.rasterizar_referencia(
        prodes, ent["transform"], ent["crs"], ent["ndvi_base"].shape, cfg.prodes_ano
    )
    dados = dict(
        resolucao=cfg.resolucao, bloco_m=args.bloco_m, dentro=ent["dentro"], prodes_ref=ref_gdf,
        crs=ent["crs"], nbr_base=ent["nbr_base"], nbr_final=ent["nbr_final"],
        area_min_ha=args.area_min_ha, camada_nbr=not args.sem_camada_nbr,
    )  # fmt: skip
    if args.limiares:
        lim, rel, _ = ac.avaliar(
            ent["ndvi_base"], ent["ndvi_final"], ent["vegetacao"], ref, ent["transform"],
            limiares=_ler_limiares(args.limiares), **dados,
        )  # fmt: skip
        if ajuste is not None:
            rel["ajuste_controle"] = ajuste
        _gravar_json(saida / "acuracia_sem_recalibrar.json", rel)
    else:
        lim, rel, _ = ac.avaliar(
            ent["ndvi_base"], ent["ndvi_final"], ent["vegetacao"], ref, ent["transform"], **dados
        )  # fmt: skip
        if ajuste is not None:
            rel["ajuste_controle"] = ajuste
        _gravar_json(saida / "limiares.json", lim.dict())
        _gravar_json(saida / "acuracia.json", rel)
        print("Limiares gravados em limiares.json; rode 'detectar' de novo para usa-los.")
    print(_texto_concordancia(rel))


def cmd_mapa(cfg: Configuracao, epoca: str, args) -> None:
    saida = cfg.saida(epoca)
    limite = gpd.read_file(cfg.limite).to_crs(cfg.epsg)
    perda = gpd.read_file(saida / "perda.gpkg")
    imoveis = gpd.read_file(saida / "imoveis_prioridade.gpkg")
    if getattr(args, "com_autorizacoes", False):
        if not (saida / "perda_autorizacao.gpkg").exists():
            raise SystemExit("Falta perda_autorizacao.gpkg: rode 'autorizacoes' antes.")
        perda = gpd.read_file(saida / "perda_autorizacao.gpkg")
    else:  # sem a flag o mapa nao muda, mesmo que a fila ja tenha as colunas de autorizacao
        imoveis = imoveis.drop(columns=au.colunas_autorizacao(imoveis), errors="ignore")
    extras = {}
    for chave, nome in (("base_atualizada", "base_atualizada.tif"), ("rgb_antes", "rgb_base.tif"),
                        ("rgb_depois", "rgb_final.tif")):  # fmt: skip
        if (saida / nome).exists():
            extras[chave] = saida / nome
        elif epoca == EPOCA_PRODUTO and (cfg.saida("atual") / nome).exists():
            extras[chave] = cfg.saida("atual") / nome  # RGB da epoca atual (2024 x 2026)
    nome = "mapa_anonimo.html" if args.anonimizar else "mapa.html"
    mp.mapa_html(limite, perda, imoveis, saida / nome, anonimizar=args.anonimizar, **extras)
    if args.anonimizar:  # a figura anonima nao desenha imoveis e nao sobrescreve mapa.png
        mp.figura_png(limite, perda, imoveis, saida / "mapa_anonimo.png", anonimizar=True)
    else:
        mp.figura_png(limite, perda, imoveis, saida / "mapa.png")
    print(f"Mapa em {saida / nome}")


def cmd_base(cfg: Configuracao, epoca: str, args) -> None:
    saida = cfg.saida(epoca)
    resumo = ba.gerar_base_atualizada(
        cfg.cobertura, saida / "perda.tif", cfg.classes_nativas, saida / "base_atualizada.tif"
    )
    resumo["fonte_base"] = cfg.cobertura_fonte
    _gravar_json(saida / "base_atualizada.json", resumo)
    print(f"Indice de defasagem: {resumo['indice_defasagem_pct']}% da vegetacao nativa da base")


def _herdar_limiares(cfg: Configuracao, nomes: list[str], destino: Path) -> None:
    """Produto herda limiares_usados.json das origens; se diferirem, registra os dois."""
    lidos = {}
    for n in nomes:
        arq = cfg.saida(n) / "limiares_usados.json"
        if arq.exists():
            lidos[cfg.rotulo_epoca(n)] = json.loads(arq.read_text(encoding="utf-8"))
    if not lidos:
        return
    sem_origem = [{k: v for k, v in d.items() if k != "origem"} for d in lidos.values()]
    if all(d == sem_origem[0] for d in sem_origem):
        _gravar_json(destino / "limiares_usados.json", {
            **sem_origem[0], "origem": "iguais nas epocas de origem: " + ", ".join(lidos)
        })  # fmt: skip
    else:
        _gravar_json(destino / "limiares_usados.json", {"por_epoca": lidos})


def cmd_unir(cfg: Configuracao, epoca: str, args) -> None:
    """Une (OU) as perdas de varias epocas num produto, com o atributo epoca_deteccao."""
    nomes = args.epocas or ["validacao", "atual"]
    destino = args.saida_epoca or EPOCA_PRODUTO
    caminhos = {}
    for nome in nomes:
        _epoca(cfg, nome)
        tif = cfg.saida(nome) / "perda.tif"
        if not tif.exists():
            raise SystemExit(f"Falta {tif}: rode 'detectar' na epoca '{nome}' antes de unir.")
        caminhos[cfg.rotulo_epoca(nome)] = tif
    try:
        res = un.unir(caminhos, cfg.saida(destino), args.area_min_ha, cfg.resolucao)
    except ValueError as erro:
        raise SystemExit(f"Nao foi possivel unir: {erro}") from erro
    res["epocas_origem"] = nomes
    _herdar_limiares(cfg, nomes, cfg.saida(destino))
    _gravar_json(cfg.saida(destino) / "uniao.json", res)
    print(f"Produto '{destino}': {res['n_poligonos']} poligonos, {res['area_ha']} ha")
    for r, v in res["por_epoca_deteccao"].items():
        print(f"  {r}: {v['n_poligonos']} poligonos, {v['area_ha']} ha")


def cmd_relatorio(cfg: Configuracao, epoca: str, args) -> None:
    if epoca == EPOCA_PRODUTO:
        epocas = "uniao das deteccoes " + " e ".join(
            f"{cfg.epocas[n].base[0]} a {cfg.epocas[n].base[1]} contra "
            f"{cfg.epocas[n].final[0]} a {cfg.epocas[n].final[1]}"
            for n in ("validacao", "atual") if n in cfg.epocas
        )  # fmt: skip
    else:
        ep = _epoca(cfg, epoca)
        epocas = f"{ep.base[0]} a {ep.base[1]} contra {ep.final[0]} a {ep.final[1]}"
    caminho = rl.gerar_relatorio(
        cfg.saida(epoca), cfg.nome, epocas, cfg.cobertura_fonte or "base de cobertura da area",
        anonimizar=args.anonimizar, com_autorizacoes=getattr(args, "com_autorizacoes", False),
    )  # fmt: skip
    print(f"Relatorio em {caminho}")


def cmd_amostrar(cfg: Configuracao, epoca: str, args) -> None:
    """Sorteia pontos estratificados e gera os PNGs antes/depois para rotulagem manual."""
    saida = cfg.saida(epoca)
    if not (saida / "perda.tif").exists():
        raise SystemExit("Falta perda.tif: rode 'detectar' antes.")
    estavel = args.estavel
    if estavel is None and (saida / "base_atualizada.tif").exists():
        estavel = saida / "estavel.tif"
        ba.gerar_estavel(saida / "base_atualizada.tif", estavel)
    elif estavel is None:
        print("Sem base_atualizada.tif: estrato 'estavel' ficara vazio (rode 'base' antes).")
    limite = gpd.read_file(cfg.limite)
    pontos, info = am.sortear_pontos(
        saida / "perda.tif", estavel, limite,
        tamanhos={"perda": args.n_perda, "estavel": args.n_estavel, "outros": args.n_outros},
        semente=args.semente,
    )  # fmt: skip
    am.exportar_pontos(pontos, saida / "amostra" / "pontos", info)
    antes = next(
        (p for p in (saida / "rgb_base.tif", saida / "mosaico_base.tif") if p.exists()), None
    )
    depois = next(
        (p for p in (saida / "rgb_final.tif", saida / "mosaico_final.tif") if p.exists()), None
    )
    if antes and depois:
        am.gerar_pngs(
            pontos, antes, depois, saida / "amostra" / "png",
            falsa_cor=not antes.name.startswith("rgb"),
        )  # fmt: skip
    else:
        print("Sem imagens (rgb ou mosaico): PNGs nao gerados.")
    print(f"{len(pontos)} pontos em {saida / 'amostra'}; preencha a coluna 'rotulo' do CSV.")


def cmd_acuracia_pontos(cfg: Configuracao, epoca: str, args) -> None:
    """Acuracia ajustada por area a partir do CSV de pontos rotulados."""
    if args.rotulos is None:
        raise SystemExit("Informe --rotulos <csv com a coluna 'rotulo' preenchida>.")
    saida = cfg.saida(epoca)
    res = am.acuracia_de_arquivos(
        args.rotulos, saida / "amostra" / "pontos.csv", saida / "amostra" / "pontos_estratos.json"
    )
    _gravar_json(saida / "acuracia_pontos.json", res)
    print(f"Acuracia por pontos em {saida / 'acuracia_pontos.json'}")


def cmd_autorizacoes(cfg: Configuracao, epoca: str, args) -> None:
    """Cruza os indicios de perda com as autorizacoes de supressao do Sinaflor (Ibama)."""
    saida = cfg.saida(epoca)
    if not (saida / "perda.gpkg").exists():
        raise SystemExit("Falta perda.gpkg: rode 'detectar' (ou 'unir') antes.")
    caminho = args.autorizacoes or cfg.autorizacoes
    if args.baixar_autorizacoes or not Path(caminho).exists():
        _exigir(cfg, cfg.limite)
        print("Baixando autorizacoes do Sinaflor (WFS do Ibama; pode demorar)...")
        fn.baixar_autorizacoes(fn.bbox_do_limite(cfg.limite), Path(caminho))
    aut_bruta = gpd.read_file(caminho)
    meta_arq = Path(str(caminho) + ".json")
    meta = json.loads(meta_arq.read_text(encoding="utf-8")) if meta_arq.exists() else {}
    aut, cont = au.preparar_autorizacoes(aut_bruta, cfg.epsg)
    perda = gpd.read_file(saida / "perda.gpkg")
    perda_cls = au.cruzar_perda_autorizacoes(perda, aut, cfg, epoca)
    perda_cls.to_file(saida / "perda_autorizacao.gpkg", layer="perda_autorizacao", driver="GPKG")
    resumo = {
        "fonte": meta.get("fonte"), "data_consulta": meta.get("data_consulta"),
        "n_esperado_servidor": meta.get("n_esperado_servidor"),
        "n_baixado": meta.get("n_baixado"), "download_completo": meta.get("completo"),
        "limiares_classe": {"com": au.LIMIAR_COM, "sem_abaixo_de": au.LIMIAR_SEM},
        "autorizacoes": cont, **au.resumir_classes(perda_cls), "limitacao": au.FRASE_LIMITACAO,
    }  # fmt: skip
    resumo["n_poligonos_com_parte_fora_da_validade"] = int(
        (perda_cls["frac_fora_da_validade"] >= au.LIMIAR_SEM).sum()
    )
    fila_gpkg = saida / "imoveis_prioridade.gpkg"
    if fila_gpkg.exists():
        fila = au.hectares_por_imovel(gpd.read_file(fila_gpkg), perda_cls)
        au.gravar_fila(saida / "imoveis_prioridade.csv", fila_gpkg, fila)
        resumo["imoveis"] = au.resumir_imoveis(fila)
    _gravar_json(saida / "autorizacoes_resumo.json", resumo)
    for c, v in resumo["por_classe"].items():
        print(f"  {c}: {v['n_poligonos']} poligonos, {v['area_ha']} ha")
    print(f"Resumo em {saida / 'autorizacoes_resumo.json'}")


def cmd_executar(cfg: Configuracao, epoca: str, args) -> None:
    cmd_mosaico(cfg, epoca, args)
    if args.com_rgb:
        cmd_rgb(cfg, epoca, args)
    if args.calibrar:
        cmd_acuracia(cfg, epoca, args)
    elif args.limiares and cfg.prodes is not None and cfg.prodes.exists() and epoca == "validacao":
        cmd_acuracia(cfg, epoca, args)
    cmd_detectar(cfg, epoca, args)
    cmd_cruzar(cfg, epoca, args)
    if args.com_autorizacoes:
        cmd_autorizacoes(cfg, epoca, args)
    cmd_mapa(cfg, epoca, args)
    cmd_base(cfg, epoca, args)
    cmd_relatorio(cfg, epoca, args)


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="inovacar",
        description="Radar de mapa desatualizado para o CAR.",
        epilog="ponte: leva os alertas ao mapa de referência (ver 'inovacar ponte --help').",
    )
    p.add_argument("--version", action="version", version=f"inovacar {__version__}")
    sub = p.add_subparsers(dest="comando")
    for nome in SUBCOMANDOS:
        s = sub.add_parser(nome, help=f"Etapa '{nome}'")
        s.add_argument("--config", required=True, type=Path, help="config\\<area>.yaml")
        s.add_argument("--epoca", default="validacao", help="validacao ou atual")
        s.add_argument("--janela-km", type=float, default=None, help="recorta NxN km no centro")
        s.add_argument("--nuvem-max", type=float, default=60.0)
        s.add_argument("--max-cenas", type=int, default=40)
        s.add_argument(
            "--bloco-px", type=int, default=1024,
            help="lado (px) do bloco do mosaico; a RAM cresce com cenas x bloco^2, nao com a area",
        )
        s.add_argument("--queda-ndvi", type=float, default=0.25)
        s.add_argument("--ndvi-final", type=float, default=0.55)
        s.add_argument("--area-min-ha", type=float, default=1.0)
        s.add_argument("--bloco-m", type=float, default=5000.0, help="lado do bloco do xadrez")
        s.add_argument("--limiares-padrao", action="store_true", help="ignora limiares.json")
        s.add_argument(
            "--limiares",
            type=Path,
            default=None,
            help="limiares.json calibrado em outra area/epoca (nao recalibra)",
        )
        s.add_argument(
            "--sem-camada-nbr",
            action="store_true",
            help="na calibracao, nao testa a camada de manchas grandes pelo NBR",
        )
        s.add_argument(
            "--anonimizar", action="store_true", help="relatorio e mapa sem codigo de imovel"
        )
        s.add_argument(
            "--ajuste-controle",
            action="store_true",
            help="'detectar'/'acuracia': corrige a queda pelo deslocamento mediano de NDVI da "
            "vegetacao estavel (ano seco ou atipico); padrao desligado",
        )
        s.add_argument("--epocas", nargs="+", default=None, help="'unir': epocas a unir")
        s.add_argument("--saida-epoca", default=None, help="'unir': pasta de saida (produto)")
        s.add_argument("--n-perda", type=int, default=50, help="comando 'amostrar'")
        s.add_argument("--n-estavel", type=int, default=30, help="comando 'amostrar'")
        s.add_argument("--n-outros", type=int, default=20, help="comando 'amostrar'")
        s.add_argument("--semente", type=int, default=42, help="comando 'amostrar'")
        s.add_argument("--estavel", type=Path, default=None, help="raster 0/1 de vegetacao estavel")
        s.add_argument("--rotulos", type=Path, default=None, help="'acuracia-pontos': CSV rotulado")
        s.add_argument(
            "--com-autorizacoes", action="store_true",
            help="'executar', 'mapa' e 'relatorio': inclui o cruzamento com autorizacoes",
        )
        s.add_argument(
            "--baixar-autorizacoes", action="store_true",
            help="'autorizacoes': baixa de novo do Sinaflor mesmo se o arquivo ja existir",
        )
        s.add_argument(
            "--autorizacoes", type=Path, default=None,
            help="'autorizacoes': gpkg das autorizacoes (padrao dados/<area>/autorizacoes.gpkg)",
        )
        s.add_argument("--com-rgb", action="store_true", help="em 'executar': gera tambem o RGB")
        s.add_argument("--resolucao-rgb", type=float, default=20.0, help="metros, comando 'rgb'")
        s.add_argument(
            "--calibrar",
            action="store_true",
            help="em 'executar': calibra os limiares (so na validacao de Lagoa do Mato)",
        )
    return p


def _area_km2(cfg: Configuracao, janela_km: float | None) -> float | None:
    """Area processada: a janela (N x N km) ou a do limite; None se nao der para calcular."""
    if janela_km:
        return janela_km * janela_km
    try:
        return float(gpd.read_file(cfg.limite).to_crs(cfg.epsg).area.sum()) / 1e6
    except Exception:
        return None


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):  # acentos corretos em pipe no Windows (cp1252)
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass  # fluxo trocado (ex.: captura do pytest) sem reconfigure
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["ponte"]:  # subcomandos proprios, em ponte_cli
        from inovacar import ponte_cli

        return ponte_cli.main(argv[1:])
    parser = _parser()
    args = parser.parse_args(argv)
    if not args.comando:
        parser.print_help()
        return 0
    if args.anonimizar and getattr(args, "com_autorizacoes", False):
        raise SystemExit("Recusado: classes de autorização não saem em versão anonimizada.")
    try:
        cfg = carregar(args.config)
    except ValueError as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    t0 = time.time()
    with ex.etapa(args.comando, cfg.saida(args.epoca), args, _area_km2(cfg, args.janela_km)):
        globals()[f"cmd_{args.comando.replace('-', '_')}"](cfg, args.epoca, args)
    print(f"Concluido em {time.time() - t0:.0f} s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
