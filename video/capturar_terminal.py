"""Roda comandos curtos da CLI de verdade e grava a saída para a cena do terminal do vídeo.

Só `--version` e `--help` (sem rede, sem dados). A saída é a do programa, sem edição de texto;
o vídeo mostra um trecho (linhas escolhidas por `trecho`) e diz que é trecho.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
EXE = Path(sys.executable).with_name("inovacar.exe")
SAIDA = RAIZ / "video" / "saida" / "terminal_real.js"
# palavras de linha que não entram no trecho (comando ainda em desenvolvimento)
OMITIR = ("autorizacoes", "autorizacoes}", "--com-autorizacoes", "--baixar-autorizacoes")


def rodar(args: list[str]) -> str:
    env = {**os.environ, "PYTHONUTF8": "1", "COLUMNS": "92"}
    r = subprocess.run([str(EXE), *args], capture_output=True, text=True, encoding="utf-8",
                       cwd=RAIZ, env=env)
    return (r.stdout or r.stderr).rstrip()


def sem_omitidas(texto: str) -> list[str]:
    """Linhas do texto, sem as que citam comandos ainda não prontos."""
    return [ln for ln in texto.splitlines() if not any(o in ln for o in OMITIR)]


def main() -> None:
    versao = rodar(["--version"])
    ajuda = sem_omitidas(rodar(["--help"]))
    unir = sem_omitidas(rodar(["unir", "--help"]))
    i = next(k for k, ln in enumerate(ajuda) if ln.startswith("    mosaico"))
    descricao = next(ln for ln in ajuda if ln.startswith("Radar"))
    opcoes = ("-h,", "--config", "--epoca", "--anonimizar")
    saida = {
        "versao": versao.splitlines(),
        "ajuda": [descricao, ""] + ajuda[i:i + 8] + ["    ..."],
        "unir": [ln for ln in unir if ln.strip().startswith(opcoes)] + ["  ..."],
    }
    # listagem real da pasta de saídas (só os arquivos anonimizados e abertos)
    pasta = RAIZ / "saidas" / "lagoa_do_mato" / "produto"
    mostrar = ("base_atualizada.tif", "perda.tif", "perda.gpkg",
               "imoveis_prioridade_anonimizado.csv", "mapa_anonimo.html",
               "relatorio_anonimo.html", "resumo.json")
    saida["dir"] = [f"{max(1, (pasta / n).stat().st_size // 1024):>8} KB  {n}"
                    for n in mostrar if (pasta / n).exists()]
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    corpo = json.dumps(saida, ensure_ascii=False, indent=1)
    SAIDA.write_text("const REAL = " + corpo + ";", encoding="utf-8")
    print(SAIDA.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
