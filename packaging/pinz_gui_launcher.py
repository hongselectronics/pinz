"""Entry point for the PyInstaller desktop build (see packaging/pinz.spec)."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    import os
    cli_exe = "cli" in os.path.basename(sys.executable).lower()     # pinz-cli / pinz-cli.exe
    if cli_exe or (len(sys.argv) > 1 and sys.argv[1] not in ("gui",)):
        from pinz.cli import main as cli_main      # pinz-cli kat, pinz-cli first ...; no arguments -> help
        sys.exit(cli_main())
    from pinz.gui.app import main
    sys.exit(main())
