"""A1: mede o tempo de um mosaico Sentinel-2 numa quadricula MGRS inteira (sozinho na maquina).

Uso: python scripts/medir_quadricula.py [--quartos] [--teto-gb 4] [--piso-mb 400]
O processo pai amostra a RAM do filho a cada 5 s (pico_ram.csv) e o mata se passar do teto.
Parametros iguais aos da validacao: 10 m, nuvem_max 60, max_cenas 40, threads padrao, epoca 2024-06-01/08-31.
"""
# ruff: noqa: E501, B905
from __future__ import annotations

import argparse
import csv
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import psutil

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

QUADRICULA = "23MPP"
EPSG = "EPSG:32723"
# Limites da quadricula MGRS 23MPP (proj:transform dos COGs de 10 m do Earth Search: 10980 px).
XMIN, YMAX, LADO = 600000.0, 9400000.0, 109800.0
TETO_BYTES = 7 * 1024**3  # mudavel por --teto-gb
PISO_LIVRE_BYTES = 300 * 1024**2  # mudavel por --piso-mb  # aborta tambem se a RAM livre do sistema cair abaixo disso
INTERVALO_S = 5


def limites(parte: int):
    """parte 0 = quadricula inteira; 1..4 = quartos (NO, NE, SO, SE), em pixels inteiros de 10 m."""
    if parte == 0:
        return (XMIN, YMAX - LADO, XMIN + LADO, YMAX)
    meio = 54900.0  # 5490 px
    col, lin = (parte - 1) % 2, (parte - 1) // 2
    x0, y1 = XMIN + col * meio, YMAX - lin * meio
    return (x0, y1 - meio, x0 + meio, y1)


def outros_mosaicos() -> list[str]:
    achados = []
    proprios = {psutil.Process().pid} | {a.pid for a in psutil.Process().parents()}
    proprios |= {c.pid for c in psutil.Process().children(True)}
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        cmd = " ".join(p.info["cmdline"] or [])
        if p.pid in proprios:
            continue
        if "python" in (p.info["name"] or "").lower() and (
            "inovacar.cli" in cmd and ("mosaico" in cmd or "executar" in cmd)
            or "montar_mosaico" in cmd or "medir_quadricula" in cmd
        ):
            achados.append(f"{p.pid}: {cmd[:150]}")
        if "ffmpeg" in (p.info["name"] or "").lower():
            achados.append(f"{p.pid}: ffmpeg")
    return achados


def filho(parte: int, saida: Path) -> None:
    from inovacar.mosaico import montar_mosaico

    rel = montar_mosaico(
        limites(parte), EPSG, "2024-06-01", "2024-08-31",
        saida / ("mosaico_2024.tif" if parte == 0 else f"mosaico_2024_q{parte}.tif"),
        10.0, nuvem_max=60.0, max_cenas=40,
    )
    print(f"{rel['n_cenas_usadas']} cenas, {rel['pct_pixels_sem_dado']}% sem dado, {rel['tempo_s']} s")


def rodar_parte(parte: int, saida: Path, csvw, f, t0: float) -> tuple[int, int, str]:
    proc = subprocess.Popen(
        [sys.executable, "-I", str(Path(__file__)), "--filho", "--parte", str(parte)]
    )
    ps = psutil.Process(proc.pid)
    pico, abortou = 0, ""
    while proc.poll() is None:
        try:
            rss = ps.memory_info().rss + sum(c.memory_info().rss for c in ps.children(True))
        except psutil.Error:
            break
        livre = psutil.virtual_memory().available
        pico = max(pico, rss)
        csvw.writerow([parte, round(time.time() - t0), round(rss / 2**20), round(livre / 2**20)])
        f.flush()
        if rss > TETO_BYTES:
            abortou = f"RSS {rss / 2**30:.2f} GB acima do teto de {TETO_BYTES / 2**30:.1f} GB"
        elif livre < PISO_LIVRE_BYTES:
            abortou = f"RAM livre do sistema {livre / 2**20:.0f} MB abaixo do piso"
        if abortou:
            for c in ps.children(True):
                c.kill()
            proc.kill()
            break
        time.sleep(INTERVALO_S)
    proc.wait()
    return proc.returncode, pico, abortou


def pai(partes: list[int], continuar: bool = False) -> int:
    saida = RAIZ / "saidas" / "escala" / f"quadricula_{QUADRICULA}"
    saida.mkdir(parents=True, exist_ok=True)
    ocupados = outros_mosaicos()
    if ocupados:
        print("Outro mosaico/video rodando; abortando:", *ocupados, sep="\n  ")
        return 2
    t0 = time.time()
    pico_geral, abortou, codigos = 0, "", {}
    curva = saida / "pico_ram.csv"
    prontas = [
        p for p in partes
        if continuar and p and (saida / f"mosaico_2024_q{p}.json").exists()
        and (saida / f"mosaico_2024_q{p}.tif").exists()
    ]
    emendar = bool(prontas) and curva.exists()
    if emendar:  # pico das partes ja prontas, da curva guardada
        with open(curva, newline="") as f:
            pico_geral = max(
                (int(x["rss_mb"]) * 2**20 for x in csv.DictReader(f) if int(x["parte"]) in prontas),
                default=0,
            )
    with open(curva, "a" if emendar else "w", newline="") as f:
        w = csv.writer(f)
        if not emendar:
            w.writerow(["parte", "t_s", "rss_mb", "livre_sistema_mb"])
        for parte in partes:
            if parte in prontas:
                codigos[parte] = 0
                continue
            cod, pico, abortou = rodar_parte(parte, saida, w, f, t0)
            codigos[parte] = cod
            pico_geral = max(pico_geral, pico)
            if cod != 0:
                break
    total = time.time() - t0
    disco = sum(p.stat().st_size for p in saida.rglob("*") if p.is_file())
    resumo = {
        "quadricula": QUADRICULA, "partes": partes, "relogio_total_s": round(total, 1),
        "pico_rss_mb": round(pico_geral / 2**20), "abortado": abortou or None,
        "codigos_saida": codigos, "bytes_saida": disco,
        "partes_ja_prontas_antes": prontas,  # se houver, relogio_total_s nao as inclui
        "outros_mosaicos_no_inicio": "nenhum",
        "maquina": {
            "so": platform.platform(), "cpus_logicas": psutil.cpu_count(),
            "ram_total_gb": round(psutil.virtual_memory().total / 2**30, 1),
            "python": platform.python_version(), "teto_ram_gb": round(TETO_BYTES / 2**30, 1),
        },
    }
    if len(partes) > 1 and all(c == 0 for c in codigos.values()):
        js = [json.loads((saida / f"mosaico_2024_q{p}.json").read_text(encoding="utf-8")) for p in partes]
        pix = [j["grade"]["largura"] * j["grade"]["altura"] for j in js]
        cenas = sorted({c for j in js for c in j["cenas"]})
        agg = {
            "periodo": js[0]["periodo"], "partes": "4 quartos sequenciais, processos separados",
            "n_cenas_distintas": len(cenas), "n_cenas_somadas_por_parte": [j["n_cenas_usadas"] for j in js],
            "pct_pixels_sem_dado": round(sum(j["pct_pixels_sem_dado"] * n for j, n in zip(js, pix)) / sum(pix), 3),
            "pct_sem_dado_por_parte": [j["pct_pixels_sem_dado"] for j in js],
            "tempo_s": round(sum(j["tempo_s"] for j in js), 1),
            "tempo_s_por_parte": [j["tempo_s"] for j in js],
            "pixels": sum(pix), "area_km2": round(sum(pix) * 100 / 1e6, 1),
        }
        (saida / "mosaico_2024.json").write_text(json.dumps(agg, indent=2, ensure_ascii=False), encoding="utf-8")
    if (saida / "mosaico_2024.json").exists():
        resumo["mosaico"] = {
            k: v for k, v in json.loads((saida / "mosaico_2024.json").read_text(encoding="utf-8")).items()
            if k != "cenas"
        }
        resumo["pico_ram_csv"] = "pico_ram.csv"
    (saida / "medicao.json").write_text(json.dumps(resumo, indent=2, ensure_ascii=False), encoding="utf-8")
    print(resumo)
    return 0 if all(c == 0 for c in codigos.values()) else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--filho", action="store_true")
    ap.add_argument("--parte", type=int, default=0, help="0 inteira; 1..4 quartos")
    ap.add_argument("--quartos", action="store_true", help="4 quartos em sequencia (pouca RAM)")
    ap.add_argument("--continuar", action="store_true", help="pula os quartos ja prontos")
    ap.add_argument("--teto-gb", type=float, default=7.0, help="aborta se o processo passar disso")
    ap.add_argument("--piso-mb", type=float, default=300.0, help="aborta se a RAM livre cair abaixo")
    a = ap.parse_args()
    TETO_BYTES = int(a.teto_gb * 1024**3)
    PISO_LIVRE_BYTES = int(a.piso_mb * 1024**2)
    pasta = RAIZ / "saidas" / "escala" / f"quadricula_{QUADRICULA}"
    if a.filho:
        filho(a.parte, pasta)
    else:
        sys.exit(pai([1, 2, 3, 4] if a.quartos else [0], a.continuar))
