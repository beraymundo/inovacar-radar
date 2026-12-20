from inovacar import __version__
from inovacar.cli import main


def test_versao_definida():
    assert __version__


def test_cli_sem_argumentos_retorna_zero():
    assert main([]) == 0


def test_main_reconfigura_saida_para_utf8(monkeypatch):
    """A CLI pede UTF-8 ao stdout/stderr (acentos corretos em pipe no Windows)."""
    import io

    class Fluxo(io.TextIOWrapper):
        pass

    buf = io.BytesIO()
    fluxo = Fluxo(buf, encoding="cp1252")
    monkeypatch.setattr("sys.stdout", fluxo)
    main([])  # sem subcomando: imprime a ajuda e sai
    assert fluxo.encoding == "utf-8"
