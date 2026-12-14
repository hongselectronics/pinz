# PyInstaller spec for the pinz desktop app (Windows, macOS, Linux).
#   pip install -e ".[gui]" pyinstaller
#   pyinstaller packaging/pinz.spec --noconfirm
# Output: dist/pinz/ (one folder; zip it) with pinz (GUI) and pinz-cli (command line);
# on macOS also dist/pinz.app.
# ngspice is NOT bundled (separate licence, platform builds): users install it,
# and pinz finds it on PATH, in the usual install folders, or via Help > Set ngspice path.
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ICON_DIR = os.path.join(ROOT, "pinz", "data", "icons")
icon = os.path.join(ICON_DIR, "pinz.ico" if sys.platform == "win32" else "pinz.icns" if sys.platform == "darwin"
                    else "pinz_256.png")

datas = collect_data_files("pinz", include_py_files=False) + collect_data_files("skrf")
hidden = collect_submodules("pinz") + ["yaml", "scipy.optimize", "scipy.signal", "scipy.interpolate"]

a = Analysis([os.path.join(SPECPATH, "pinz_gui_launcher.py")], pathex=[ROOT], datas=datas,
             hiddenimports=hidden, excludes=["tkinter", "IPython", "jupyter", "notebook", "pytest", "pandas", "lxml",
                       "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtNetwork", "PySide6.QtPdf",
                       "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtMultimedia",
                       "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization"],
             noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="pinz", icon=icon, console=False,
          debug=False, strip=False, upx=False)
# Same program with a console, for the command line (a windowed .exe has no stdout on Windows):
#   pinz-cli kat    pinz-cli first --out results    pinz-cli --help
exe_cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="pinz-cli", icon=icon, console=True,
              debug=False, strip=False, upx=False)
coll = COLLECT(exe, exe_cli, a.binaries, a.datas, strip=False, upx=False, name="pinz")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="pinz.app", icon=icon, bundle_identifier="com.hongselectronics.pinz",
                 info_plist={"NSHighResolutionCapable": True})
