"""Linha de comando do InovaCAR."""

import argparse

from inovacar import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="inovacar",
        description="Radar de mapa desatualizado para o CAR.",
    )
    parser.add_argument("--version", action="version", version=f"inovacar {__version__}")
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
