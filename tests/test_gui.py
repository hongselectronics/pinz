"""Offscreen GUI smoke tests (skipped when PySide6 is not installed)."""
import glob
import os

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def win(tmp_path_factory):
    os.environ["HOME"] = str(tmp_path_factory.mktemp("home"))
    os.environ["USERPROFILE"] = os.environ["HOME"]
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from pinz.gui import app as A
    w = A.MainWindow()
    w.redraw()
    yield w, A
    w.close()
    app.processEvents()


def test_edit_undo_redo_and_range_flag(win):
    w, A = win
    t = w.ptables["die1"]
    r = t.keys.index("c_die")
    t.item(r, 1).setText("50n")
    assert w.project.values()["c_die"] == pytest.approx(50e-9)
    assert "c_die" in A.params.out_of_range(w.project.values())
    w.undo()
    assert w.project.values()["c_die"] == pytest.approx(16e-12)
    w.redo()
    assert w.project.values()["c_die"] == pytest.approx(50e-9)
    w.undo()


def test_search_filter(win):
    w, _ = win
    w.ed_search.setText("nwell")
    t = w.ptables["die2"]
    shown = [t.keys[i] for i in range(t.rowCount()) if not t.isRowHidden(i)]
    assert shown and all("nwell" in k or "well" in (k + str(t.item(t.keys.index(k), 0).toolTip())).lower()
                         for k in shown)
    w.ed_search.setText("")


def test_plot_modes_markers_mc(win):
    w, A = win
    for m in A.MODES[:4]:
        w.cb_mode.setCurrentText(m)
        w.redraw()
    w.cb_mode.setCurrentText(A.MODES[0])
    w.markers.snap()
    w.redraw()
    mk = w.markers.markers()
    assert len(mk) == 1 and 3.9e8 < mk[0]["f"] < 4.2e8
    w.mc_n = 30
    w.ck_mc.setChecked(True)
    w.redraw()
    w.ck_mc.setChecked(False)


def test_data_compare_report(win, tmp_path):
    w, A = win
    from pinz import instruments
    from pinz.project import Project
    for i, (lot, sc) in enumerate([("L1", 1.0), ("L1", 1.01), ("L2", 1.25), ("L2", 1.24)]):
        q = Project.from_dict(w.project.to_dict())
        q.set("c_die", 16e-12 * sc)
        instruments.acquire(instruments.Simulator(q, seed=i),
                            dict(device_id=f"74HC00-TI-{lot}-{i:02d}", board="B1", state="11", vdd=5.0,
                                 instr="SIM"), str(tmp_path), n_sweeps=2)
    w.data.cb_key.setCurrentIndex(1)
    w.data.add_paths(sorted(glob.glob(str(tmp_path / "*.s1p"))))
    assert len(w.data.groups) == 2
    w.data.check_all_groups()
    w.data.cb_a.setCurrentIndex(0)
    w.data.cb_b.setCurrentIndex(1)
    w.do_compare()
    c = w.compare_result
    mid = (c["f"] > 20e6) & (c["f"] < 200e6)
    assert np.all(c["exceeds"][mid]) and np.median(c["delta_pct"][mid]) < -10
    for ext in ("html", "pdf"):
        p = tmp_path / f"r.{ext}"
        A.report.export(w, str(p))
        assert p.stat().st_size > 10000


def test_print_export_is_white(win, tmp_path):
    w, _ = win
    from PIL import Image
    w.apply_theme("darcula")
    p = tmp_path / "fig.png"
    w.save_print(str(p))
    img = Image.open(p)
    im = np.asarray(img.convert("RGB"))
    assert (im[5, 5] == 255).all()
    # fixed print size: full page width (7.2 in at 300 dpi), whatever the window size
    assert abs(img.size[0] - 2160) <= 30      # tight bounding box trims a few pixels
    # the screen plot is back at its own size afterwards
    c = w.plot.canvas
    assert abs(c.get_renderer().width - c.width() * c.device_pixel_ratio) <= 1
    w.apply_theme("light")


def test_legend_positions(win):
    w, A = win
    w._legend_changed("bottom")
    w.redraw()
    fig, ax0 = w.plot.fig, w.plot.ax[0]
    assert fig.legends and ax0.get_legend() is None          # one figure legend under the plot
    w._legend_changed("off")
    w.redraw()
    assert not w.plot.fig.legends and w.plot.ax[0].get_legend() is None
    w._legend_changed("right")
    w.redraw()
    assert w.plot.ax[0].get_legend() is not None
    assert w.settings.value("legend") == "right"
    w._legend_changed("bottom")


def test_hidpi_plot_fills_canvas(tmp_path):
    """On a 2x (Retina) or 1.5x screen the plot must be rendered at the physical pixel
    size. v0.2.0 reset the figure dpi to 100 on every redraw, which drew the plot at half
    size into the 2x buffer on macOS. QT_SCALE_FACTOR has to be set before Qt starts,
    hence the subprocess."""
    import subprocess
    import sys
    code = """
import os, sys
from PySide6 import QtWidgets, QtCore
app = QtWidgets.QApplication([])
from pinz.gui import app as A
w = A.MainWindow(); w.resize(1000, 700); w.show()
for _ in range(10): app.processEvents()
for th in ("light", "dark"):
    w.apply_theme(th); w.redraw()
    for _ in range(5): app.processEvents()
c = w.plot.canvas; r = c.get_renderer()
print(c.device_pixel_ratio, r.width, c.width() * c.device_pixel_ratio, r.height, c.height() * c.device_pixel_ratio)
"""
    for scale in ("2", "1.5"):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR=scale, HOME=str(tmp_path),
                   USERPROFILE=str(tmp_path))
        out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)
        line = [x for x in out.stdout.splitlines() if x.strip()][-1]
        ratio, rw, ew, rh, eh = map(float, line.split())
        assert ratio == float(scale)
        assert abs(rw - ew) <= 1 and abs(rh - eh) <= 1, f"scale {scale}: rendered {rw}x{rh}, widget {ew}x{eh}"
