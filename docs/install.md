# Install

pinz needs Python 3.9 or newer. **ngspice** (38 or newer; developed with 42) is
needed for the 2nd-order model and for the full known-answer suite. Without it
the 1st-order model, measured-data tools, fitting and the GUI still work.

## From source (all platforms)

```bash
git clone https://github.com/hongselectronics/pinz.git
cd pinz
python -m venv .venv
# Linux/macOS: . .venv/bin/activate      Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e ".[gui,test]"
python -m pinz kat          # expected last line: ALL PASS -> .../results/kat/kat_report.md
pinz-gui
```

Optional extras: `.[joulescope]` for I_DDQ readings, `.[docs]` to build this site.

## ngspice

| Platform | How | Where pinz looks |
|---|---|---|
| Ubuntu / WSL | `sudo apt install ngspice` | `PATH` |
| macOS | `brew install ngspice` | `PATH`, `/opt/homebrew/bin` |
| Windows | Unzip the 64-bit build from ngspice.sourceforge.io so that `C:\Spice64\bin\ngspice_con.exe` exists | `C:\Spice64\bin`, `PATH` |

Anywhere else: set `PINZ_NGSPICE` to the executable, pass `--ngspice` on the
command line, or use *Help > Set ngspice path* in the GUI.

## Desktop builds

Tagged releases attach zipped one-folder builds for Windows, macOS and Linux
(made with PyInstaller by `.github/workflows/release.yml`). They do not include
ngspice. They are not code-signed, so Windows SmartScreen and macOS Gatekeeper
will warn on first start. The folder has two programs: `pinz` (the GUI) and
`pinz-cli` (the command line, with a console): `pinz-cli kat`, `pinz-cli first ...`.
