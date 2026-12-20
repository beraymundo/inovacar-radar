"""Narração por voz sintética local: Piper (padrão) ou voz SAPI do Windows (Maria)."""
import subprocess
import tempfile
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
MODELO_PIPER = RAIZ / "ferramentas" / "piper" / "pt_BR-faber-medium.onnx"
_voz_piper = None


def sintetizar_piper(texto: str, saida: Path) -> Path:
    """Gera WAV com o Piper (modelo local, sem internet)."""
    global _voz_piper
    from piper import PiperVoice
    if _voz_piper is None:
        _voz_piper = PiperVoice.load(str(MODELO_PIPER))
    with wave.open(str(saida), "wb") as w:
        _voz_piper.synthesize_wav(texto, w)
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


def sintetizar(texto: str, saida: Path, motor: str = "piper") -> Path:
    saida = Path(saida).resolve()
    saida.parent.mkdir(parents=True, exist_ok=True)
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
