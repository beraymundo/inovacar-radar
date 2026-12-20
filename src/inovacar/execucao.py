"""Registro de execucao por etapa (execucao.json), sem dependencia nova."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from inovacar import __version__


def pico_memoria_mb() -> float | None:
    """Pico de memoria residente do processo, em MB, desde que ele comecou (None se nao der).

    Windows: PeakWorkingSetSize via ctypes. Linux/macOS: resource.getrusage.
    """
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class _Contadores(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                ]  # fmt: skip

            c = _Contadores()
            c.cb = ctypes.sizeof(c)
            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi = ctypes.windll.psapi
            psapi.GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE, ctypes.POINTER(_Contadores), wintypes.DWORD,
            ]  # fmt: skip
            if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
                return None
            return round(c.PeakWorkingSetSize / 1024**2, 1)
        import resource

        pico = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(pico / (1024**2 if sys.platform == "darwin" else 1024), 1)
    except Exception:
        return None


def commit_git(pasta: Path | None = None) -> str | None:
    """Hash curto do commit atual, se houver git e repositorio; senao None."""
    try:
        pasta = pasta or Path(__file__).resolve().parent
        r = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=pasta, capture_output=True,
            text=True, timeout=5, check=False,
        )  # fmt: skip
        return r.stdout.strip() or None if r.returncode == 0 else None
    except Exception:
        return None


def n_cenas(pasta: Path) -> dict:
    """Cenas usadas, lidas dos JSON dos mosaicos (mosaico_*.json e rgb_*.json) da pasta."""
    res = {}
    for arq in sorted(pasta.glob("mosaico_*.json")) + sorted(pasta.glob("rgb_*.json")):
        try:
            n = json.loads(arq.read_text(encoding="utf-8")).get("n_cenas_usadas")
        except (OSError, ValueError):
            continue
        if isinstance(n, int):
            res[arq.stem] = n
    return res


def _jsonavel(v):
    return str(v) if isinstance(v, Path) else v


def argumentos(args) -> dict:
    return {k: _jsonavel(v) for k, v in sorted(vars(args).items())}


def _ler(caminho: Path) -> dict:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        if isinstance(dados, dict) and isinstance(dados.get("etapas"), list):
            return dados
    except (OSError, ValueError):
        pass
    return {"etapas": []}


def registrar(pasta: Path, etapa: dict) -> Path:
    """Acrescenta a etapa a pasta/execucao.json (le de novo e grava, para nao perder as outras)."""
    caminho = pasta / "execucao.json"
    dados = _ler(caminho)
    dados["etapas"].append(etapa)
    pasta.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(caminho)
    return caminho


@contextmanager
def etapa(nome: str, pasta: Path, args=None, area_km2: float | None = None):
    """Mede a etapa e a grava em execucao.json, mesmo se ela falhar (status 'erro')."""
    inicio = datetime.now().astimezone()
    t0 = time.perf_counter()
    status = "erro"
    try:
        yield
        status = "ok"
    finally:
        fim = datetime.now().astimezone()
        try:
            registrar(pasta, {
                "etapa": nome,
                "status": status,
                "inicio": inicio.isoformat(timespec="seconds"),
                "fim": fim.isoformat(timespec="seconds"),
                "duracao_s": round(time.perf_counter() - t0, 2),
                "pico_memoria_mb": pico_memoria_mb(),
                "pico_memoria_nota": "pico do processo desde o inicio ate o fim da etapa",
                "area_km2": None if area_km2 is None else round(area_km2, 2),
                "n_cenas": n_cenas(pasta),
                "versao": __version__,
                "commit": commit_git(),
                "argumentos": argumentos(args) if args is not None else {},
            })  # fmt: skip
        except OSError as erro:
            print(f"Aviso: nao gravei execucao.json ({erro})", file=sys.stderr)
