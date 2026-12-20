"""Mede o pico de RAM de `montar_mosaico` numa janela de N km (processo filho amostrado).

Uso: python scripts/medir_ram_mosaico.py --config <yaml> --janela-km 5 [--bloco 512]
     [--saida pasta] [--epoca validacao]
Monta so o mosaico "base" da epoca. Usa o codigo da pasta `src` desta copia do projeto.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

import psutil

RAIZ = Path(__file__).resolve().parents[1]

FILHO = """
import sys
sys.path.insert(0, {src!r})
from pathlib import Path
import geopandas as gpd
from inovacar import mosaico as ms
from inovacar.configuracao import carregar
cfg = carregar(Path({cfg!r}), Path({raiz!r}))
lim = gpd.read_file(cfg.limite).to_crs(cfg.epsg)
cx, cy = lim.geometry.union_all().representative_point().coords[0]
r = {km} * 500
ini, fim = cfg.epocas[{epoca!r}].base
kw = {kw}
rel = ms.montar_mosaico((cx-r, cy-r, cx+r, cy+r), f"EPSG:{{cfg.epsg}}", ini, fim,
                        Path({saida!r}) / "mosaico_base.tif", cfg.resolucao, **kw)
print("OK", rel["n_cenas_usadas"], rel["pct_pixels_sem_dado"], rel["tempo_s"])
"""


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True, type=Path)
    p.add_argument("--janela-km", required=True, type=float)
    p.add_argument("--epoca", default="validacao")
    p.add_argument("--bloco", type=int, default=None, help="tamanho do bloco (px), se suportado")
    p.add_argument("--saida", required=True, type=Path)
    p.add_argument("--raiz", type=Path, default=RAIZ, help="raiz com config e dados")
    a = p.parse_args()
    a.saida.mkdir(parents=True, exist_ok=True)
    kw = {"tamanho_bloco": a.bloco} if a.bloco else {}
    codigo = FILHO.format(
        raiz=str(a.raiz), src=str(RAIZ / "src"), cfg=str(a.config), km=a.janela_km,
        epoca=a.epoca, saida=str(a.saida), kw=repr(kw),
    )  # fmt: skip
    t0 = time.time()
    proc = subprocess.Popen([sys.executable, "-c", codigo], stdout=subprocess.PIPE, text=True)
    ps = psutil.Process(proc.pid)
    pico = 0
    while proc.poll() is None:
        try:
            # no Windows o python da venv pode ser um lancador: soma o processo e os filhos
            total = ps.memory_info().rss + sum(c.memory_info().rss for c in ps.children(True))
            pico = max(pico, total)
        except psutil.Error:
            break
        time.sleep(0.5)
    saida = proc.stdout.read().strip()
    print(f"janela {a.janela_km:g} km: pico RSS {pico / 1024**2:.0f} MB, "
          f"{time.time() - t0:.0f} s, retorno {proc.returncode}; {saida}")


if __name__ == "__main__":
    main()
