"""Entry point for the PyInstaller desktop build (see packaging/pinz.spec)."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) > 1 and sys.argv[1] not in ("gui",):
        from pinz.cli import main as cli_main      # the bundled app also runs the CLI: pinz kat, pinz first ...
        sys.exit(cli_main())
    from pinz.gui.app import main
    sys.exit(main())
