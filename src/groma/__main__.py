"""groma main entrypoint for python -m groma or PyInstaller standalone executable builds."""
from groma.cli import cli

if __name__ == "__main__":
    cli()
