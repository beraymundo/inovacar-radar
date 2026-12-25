"""Prova da ponte dentro do contêiner, com o município inventado dos testes (sem internet).

Uso: python -m tests.prova_docker <imagem>
Monta config/, dados/ e saidas/ como o README ensina e roda propor, revisar, aplicar e desfazer.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from inovacar import ponte_esquema as pe
from tests import ponte_dados as pdd


def main(imagem: str) -> None:
    raiz = Path(tempfile.mkdtemp(prefix="prova_docker_"))
    proj = pdd.criar_projeto(raiz)
    pasta = proj["pasta"]
    # o usuário do contêiner (uid 1000) pode não ser o dono das pastas
    for p in [raiz, *raiz.rglob("*")]:
        p.chmod(0o777 if p.is_dir() else 0o666)

    def ponte(acao, *opcoes):
        comando = [
            "docker", "run", "--rm", "--network", "none",
            "-v", f"{raiz / 'config'}:/trabalho/config:ro",
            "-v", f"{raiz / 'dados'}:/trabalho/dados",
            "-v", f"{raiz / 'saidas'}:/trabalho/saidas",
            imagem, "ponte", acao, "--config", f"/trabalho/config/{pdd.AREA}.yaml", *opcoes,
        ]  # fmt: skip
        print(f"\n== ponte {acao} {' '.join(opcoes)}", flush=True)
        subprocess.run(comando, check=True)

    def versao_atual():
        texto = (pasta / pe.ARQ_HISTORICO).read_text(encoding="utf-8")
        return json.loads(texto)["versao_atual"]

    def exigir(condicao, mensagem):
        if not condicao:
            raise SystemExit(f"Falhou: {mensagem}")

    ponte("propor")
    ids = pe.ler_proposta(pasta)["id_mancha"].tolist()
    exigir(len(ids) >= 3, "a proposta deveria ter pelo menos 3 manchas")
    ponte("revisar")
    exigir((pasta / pe.ARQ_REVISAO).exists(), "a página de revisão não foi gravada")

    linhas = [",".join(pe.CABECALHO_CSV)]
    linhas += [f"{i},aceita,,analista-1,," for i in ids[:2]]
    linhas += [f"{ids[2]},recusada,limite_errado,analista-1,,"]
    csv = raiz / "saidas" / "decisoes.csv"
    csv.write_text("\n".join(linhas) + "\n", encoding="utf-8-sig")
    csv.chmod(0o666)
    ponte("revisar", "--decisoes", "/trabalho/saidas/decisoes.csv")

    ponte("aplicar")
    exigir(versao_atual() == "v0001", "aplicar deveria criar a v0001")
    exigir(
        (pasta / pe.DIR_VERSOES / "v0001" / pe.ARQ_BASE_VERSAO).exists(),
        "o mapa da v0001 não foi gravado",
    )
    medidas = json.loads((pasta / pe.ARQ_MEDIDAS).read_text(encoding="utf-8"))
    exigir(medidas["aplicada"]["v0001"]["area_removida_ha"] > 0, "nenhuma área foi retirada")
    ponte("desfazer")
    exigir(versao_atual() == "v0000", "desfazer deveria voltar à v0000")
    print("\nPonte completa dentro do contêiner: ok")


if __name__ == "__main__":
    main(sys.argv[1])
