from inovacar import __version__
from inovacar.cli import main


def test_versao_definida():
    assert __version__


def test_cli_sem_argumentos_retorna_zero():
    assert main([]) == 0
