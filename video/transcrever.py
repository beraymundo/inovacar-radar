"""Confere o áudio de um mp4 por transcrição local (faster-whisper, base, pt).

Uso: transcrever.py arquivo.mp4
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("HF_HOME", str(Path(__file__).resolve().parents[1] / "ferramentas" / "hf"))
import imageio_ffmpeg
import numpy as np


def main(mp4: str) -> None:
    from faster_whisper import WhisperModel

    with tempfile.TemporaryDirectory() as t:
        wav = Path(t) / "a.wav"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-i", mp4,
                        "-ar", "16000", "-ac", "1", str(wav)], check=True)
        import wave
        with wave.open(str(wav)) as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype("float32") / 32768
    modelo = WhisperModel("base", device="cpu", compute_type="int8")
    seg, _ = modelo.transcribe(audio, language="pt")
    for s in seg:
        print(f"[{s.start:6.1f}] {s.text.strip()}")


if __name__ == "__main__":
    main(sys.argv[1])
