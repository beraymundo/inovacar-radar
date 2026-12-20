"""Narração por voz sintética local: Piper (padrão, como programa separado) ou voz SAPI (Maria).

O Piper (piper-tts 1.9.x) é GPL-3.0-or-later. Para o código deste repositório (Apache 2.0)
não importar a biblioteca, o Piper é chamado só como processo externo (`python -m piper`).
"""
import os
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
# Voz padrão; outra voz (ex.: a do autor, treinada à parte) pela variável INOVACAR_VOZ.
MODELO_PIPER = Path(
    os.environ.get("INOVACAR_VOZ", RAIZ / "ferramentas" / "piper" / "pt_BR-faber-medium.onnx")
)
PRONUNCIA = Path(__file__).resolve().parent / "pronuncia.yaml"


def carregar_pronuncia(caminho: Path = PRONUNCIA) -> dict[str, str]:
    """Lê o dicionário de pronúncia (YAML simples chave -> fala). Vazio se não existir."""
    if not Path(caminho).exists():
        return {}
    dados = yaml.safe_load(Path(caminho).read_text(encoding="utf-8")) or {}
    return {str(k): str(v) for k, v in dados.items()}


def aplicar_pronuncia(texto: str, dic: dict[str, str] | None = None) -> str:
    """Troca siglas pela forma falada (palavra inteira, sensível a maiúsculas)."""
    if dic is None:
        dic = carregar_pronuncia()
    if not dic:
        return texto
    # as mais longas primeiro (Sentinel-2 antes de Sentinel)
    chaves = sorted(dic, key=len, reverse=True)
    padrao = re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, chaves)) + r")(?![\w-])")
    return padrao.sub(lambda m: dic[m.group(1)], texto)


def comando_piper(modelo: Path, saida: Path) -> list[str]:
    """Linha de comando do Piper como programa separado (texto entra pela entrada padrão)."""
    return [sys.executable, "-m", "piper", "-m", str(modelo), "-f", str(saida)]


def sintetizar_piper(texto: str, saida: Path) -> Path:
    """Gera WAV chamando o Piper em outro processo (modelo local, sem internet)."""
    # Força UTF-8 no processo do Piper: sem isso, no Windows ele pode ler a entrada na
    # página de código local e falar "A til libra" no lugar de "ão" (visto no pitch v1).
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run(comando_piper(MODELO_PIPER, saida), input=texto.encode("utf-8"),
                       capture_output=True, env=env)
    if r.returncode or not Path(saida).exists():
        raise RuntimeError("Piper falhou: " + r.stderr.decode("utf-8", "replace")[-500:])
    return saida


def sintetizar_sapi(texto: str, saida: Path, voz: str = "Maria") -> Path:
    """Gera WAV com a voz SAPI do Windows (System.Speech)."""
    with tempfile.TemporaryDirectory(dir=RAIZ / "video" / "saida") as t:
        txt = Path(t) / "t.txt"
        txt.write_text(texto, encoding="utf-8")
        ps = (
            "Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            f"$s.SelectVoice('Microsoft {voz} Desktop');"
            f"$s.SetOutputToWaveFile('{saida}');"
            f"$s.Speak([IO.File]::ReadAllText('{txt}',[Text.Encoding]::UTF8));$s.Dispose()"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    return saida


def sintetizar(texto: str, saida: Path, motor: str = "piper", pronuncia: bool = True) -> Path:
    """Sintetiza a fala; o dicionário de pronúncia vale só para a voz."""
    saida = Path(saida).resolve()
    saida.parent.mkdir(parents=True, exist_ok=True)
    if pronuncia:
        texto = aplicar_pronuncia(texto)
    return sintetizar_piper(texto, saida) if motor == "piper" else sintetizar_sapi(texto, saida)


def duracao_wav(caminho: Path) -> float:
    with wave.open(str(caminho)) as w:
        return w.getnframes() / w.getframerate()


if __name__ == "__main__":
    # Teste de vozes: python narrar.py
    frase = ("O InovaCAR cruza o CAR e o Sicar com o PRODES e o NDVI do Sentinel-2, "
             "para apontar imóveis com perda recente de vegetação.")
    pasta = RAIZ / "video" / "saida" / "teste_voz"
    for motor in ("piper", "sapi"):
        p = sintetizar(frase, pasta / f"{motor}.wav", motor)
        print(motor, f"{duracao_wav(p):.2f}s", p)
