"""pinz graphical interface (PySide6).

    python -m pinz gui        or        pinz-gui

Left: device, package and model set; every parameter with its unit, source and
the measurement that should calibrate it; per-pin R/L/C (editable, or from a
vendor IBIS file). Centre: |Z|, phase and |S11|, updated live for the first-
order model. Right: second-order V_DD x state sweeps (ngspice, background
thread), loading a measured .s1p, de-embedding and fitting.
"""
import datetime
import os
import sys
import traceback

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

import json

from .. import __version__, devices, fit, fixture, library, measure, netlists, packages, params, spice, workflows
from ..project import Project, default_workdir

import matplotlib  # noqa: E402,F401

from .. import plotstyle as ps  # noqa: E402
from . import dialogs, report  # noqa: E402
from .panels import DataPanel, MarkerPanel, SliderPanel  # noqa: E402
from .plots import MODES, PlotPanel  # noqa: E402

ROLE_TXT = {"vdd": "VDD", "vss": "VSS", "in": "input", "out": "output", "nc": "-"}

# Themes: one entry sets both the Qt palette ("ui") and the plot colours ("plot").
# "light" with ui=None keeps the platform's native look. Solarized colours are
# Ethan Schoonover's published values; Darcula follows the JetBrains IDE scheme.
# Series colours: Okabe-Ito (colour-blind safe) for Light/Dark; the scheme's own
# accents for Solarized and Darcula (generic vs GF180 curves also differ by dash).
_SOL = dict(base03="#002B36", base02="#073642", base01="#586E75", base00="#657B83", base0="#839496",
            base1="#93A1A1", base2="#EEE8D5", base3="#FDF6E3", yellow="#B58900", orange="#CB4B16",
            red="#DC322F", magenta="#D33682", violet="#6C71C4", blue="#268BD2", cyan="#2AA198",
            green="#859900")
_SOL_SERIES = [_SOL[k] for k in ("blue", "orange", "cyan", "magenta", "yellow", "violet", "green", "red")]

THEMES = {
    "light": dict(label="&Light", dark=False, ui=None,
                  plot=dict(fig="#FFFFFF", ax="#FFFFFF", fg="#000000", grid="#B0B0B0", grid_minor="#E0E0E0",
                            first="#000000", meas="#8A8A8A",
                            series=[ps.BLUE, ps.VERMIL, ps.GREEN, ps.PURPLE, "#B36B00", "#6A3D9A", "#8E6C00",
                                    "#555555"])),       # all >= 3:1 on white
    "dark": dict(label="&Dark", dark=True,
                 ui=dict(window="#2B2D30", base="#1E1F22", text="#E6E6E6", button="#2B2D30",
                         highlight="#2F65CA", highlight_text="#FFFFFF", link="#56B4E9", disabled="#7A7A7A",
                         light="#3C3F44", mid="#26282B", dark="#151618"),
                 plot=dict(fig="#1E1F22", ax="#1E1F22", fg="#E6E6E6", grid="#5A5D63", grid_minor="#34363B",
                           first="#F2F2F2", meas="#9C9C9C",
                           series=[ps.SKY, ps.ORANGE, ps.GREEN, ps.PURPLE, ps.YELLOW, ps.VERMIL, "#4A9FE0",
                                   "#BBBBBB"])),
    "solarized_dark": dict(label="Solarized D&ark", dark=True,
                           ui=dict(window=_SOL["base02"], base=_SOL["base03"], text=_SOL["base1"],
                                   button=_SOL["base02"], highlight=_SOL["blue"], highlight_text=_SOL["base3"],
                                   link=_SOL["cyan"], disabled=_SOL["base01"], light="#0B4552",
                                   mid="#03303B", dark="#00212A"),
                           plot=dict(fig=_SOL["base03"], ax=_SOL["base03"], fg=_SOL["base1"], grid=_SOL["base01"],
                                     grid_minor=_SOL["base02"], first=_SOL["base2"], meas=_SOL["base00"],
                                     series=_SOL_SERIES)),
    "solarized_light": dict(label="Solarized Li&ght", dark=False,
                            ui=dict(window=_SOL["base2"], base=_SOL["base3"], text=_SOL["base01"],
                                    button=_SOL["base2"], highlight=_SOL["blue"], highlight_text=_SOL["base3"],
                                    link=_SOL["blue"], disabled=_SOL["base1"], light="#FFFBF0",
                                    mid="#DDD6C1", dark="#C9C2AD"),
                            plot=dict(fig=_SOL["base3"], ax=_SOL["base3"], fg=_SOL["base01"], grid=_SOL["base1"],
                                      grid_minor=_SOL["base2"], first=_SOL["base02"], meas=_SOL["base00"],
                                      series=_SOL_SERIES)),
    "darcula": dict(label="Dar&cula", dark=True,
                    ui=dict(window="#3C3F41", base="#2B2B2B", text="#A9B7C6", button="#3C3F41",
                            highlight="#214283", highlight_text="#FFFFFF", link="#287BDE", disabled="#6E6E6E",
                            light="#4E5254", mid="#313335", dark="#1E1F21"),
                    plot=dict(fig="#2B2B2B", ax="#2B2B2B", fg="#A9B7C6", grid="#555555", grid_minor="#3A3A3A",
                              first="#E8E8E8", meas="#808080",
                              series=["#6897BB", "#CC7832", "#8FB573", "#9876AA", "#FFC66D", "#56A8F5",
                                      "#D25252", "#BBB529"])),
}


def make_palette(u):
    """QPalette from a theme's ui colours (used with the Fusion style)."""
    c = QtGui.QColor
    P = QtGui.QPalette
    p = P()
    for role, key in ((P.Window, "window"), (P.WindowText, "text"), (P.Base, "base"),
                      (P.AlternateBase, "window"), (P.ToolTipBase, "window"), (P.ToolTipText, "text"),
                      (P.PlaceholderText, "disabled"), (P.Text, "text"), (P.Button, "button"),
                      (P.ButtonText, "text"), (P.Link, "link"), (P.Highlight, "highlight"),
                      (P.HighlightedText, "highlight_text"), (P.Light, "light"), (P.Midlight, "light"),
                      (P.Mid, "mid"), (P.Dark, "dark")):
        p.setColor(role, c(u[key]))
    p.setColor(P.BrightText, c("#FF6B6B"))
    p.setColor(P.Shadow, c("#000000"))
    for role in (P.Text, P.ButtonText, P.WindowText):
        p.setColor(P.Disabled, role, c(u["disabled"]))
    p.setColor(P.Disabled, P.Base, c(u["mid"]))
    p.setColor(P.Disabled, P.Button, c(u["mid"]))
    return p


# ------------------------------------------------------------------ worker --
class Worker(QtCore.QObject):
    """Runs a callable in a QThread; forwards log lines and progress."""
    log = QtCore.Signal(str)
    progress = QtCore.Signal(int, int, str)
    done = QtCore.Signal(object)
    failed = QtCore.Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.cancel = False

    @QtCore.Slot()
    def run(self):  # runs in the worker thread
        try:
            self.done.emit(self.fn(self))
        except Exception:                                   # noqa: BLE001
            self.failed.emit(traceback.format_exc())


# -------------------------------------------------------------- plot panel --
# ---------------------------------------------------------- parameter table -
class ParamTable(QtWidgets.QTableWidget):
    edited = QtCore.Signal()
    COLS = ["Parameter", "Value", "Unit", "Source", "Calibrate with"]

    def __init__(self, win, group):
        super().__init__(0, len(self.COLS))
        self.win, self.group = win, group
        self.setHorizontalHeaderLabels(self.COLS)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setStretchLastSection(True)
        self.setEditTriggers(QtWidgets.QAbstractItemView.DoubleClicked
                             | QtWidgets.QAbstractItemView.EditKeyPressed
                             | QtWidgets.QAbstractItemView.AnyKeyPressed)
        self.keys = [k for k, p in params.P.items() if p.group == group]
        self.setRowCount(len(self.keys))
        self._busy = False
        self.itemChanged.connect(self._changed)
        self.refresh()
        self.resizeColumnsToContents()

    def refresh(self):
        self._busy = True
        v = self.win.project.values()
        rng = params.out_of_range(v)
        bold = QtGui.QFont()
        bold.setBold(True)
        for i, k in enumerate(self.keys):
            p = params.P[k]
            cells = [k, packages.eng(v[k]) if p.unit not in ("-", "pts/dec") else f"{v[k]:g}", p.unit,
                     p.source, p.calibrate]
            for j, txt in enumerate(cells):
                it = QtWidgets.QTableWidgetItem(txt)
                if j != 1:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                tip = f"{k}: {p.note}\nsource: {p.source}\ncalibrate with: {p.calibrate}"
                it.setToolTip(tip)
                if j == 1 and k in self.win.project.overrides:
                    it.setFont(bold)
                if j == 1 and k in rng:
                    it.setBackground(QtGui.QColor(230, 159, 0, 110))
                    it.setToolTip(tip + f"\nOUTSIDE the plausible range {packages.eng(rng[k][1])} - "
                                        f"{packages.eng(rng[k][2])}")
                self.setItem(i, j, it)
        self._busy = False
        self.apply_filter(*self.win.filter_state())

    def apply_filter(self, text="", changed_only=False):
        t = text.strip().lower()
        for i, k in enumerate(self.keys):
            p = params.P[k]
            hay = " ".join([k, p.note, p.source, p.calibrate, p.unit]).lower()
            hide = (t and t not in hay) or (changed_only and k not in self.win.project.overrides)
            self.setRowHidden(i, bool(hide))

    def _changed(self, item):
        if self._busy or item.column() != 1:
            return
        k = self.keys[item.row()]
        try:
            val = packages.parse_eng(item.text())
            if k in ("n_points", "spice_ppd") and val < 2:
                raise ValueError("too small")
            self.win.snapshot()
            self.win.project.set(k, val)
            lo_hi = params.RANGES.get(k)
            if lo_hi and not lo_hi[0] <= val <= lo_hi[1]:
                self.win.log(f"warning: {k} = {val:g} is outside the plausible range {lo_hi[0]:g} - {lo_hi[1]:g}")
            self.win.log(f"set {k} = {packages.eng(val, params.P[k].unit if params.P[k].unit not in ('-',) else '')}")
        except (ValueError, KeyError) as e:
            self.win.log(f"cannot use {item.text()!r} for {k}: {e}")
        self.refresh()
        self.edited.emit()


class PinTable(QtWidgets.QTableWidget):
    edited = QtCore.Signal()
    COLS = ["Pin", "Role", "IBIS signal", "R (ohm)", "L (H)", "C (F)"]

    def __init__(self, win):
        super().__init__(0, len(self.COLS))
        self.win = win
        self.setHorizontalHeaderLabels(self.COLS)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setStretchLastSection(True)
        self._busy = False
        self.itemChanged.connect(self._changed)

    def refresh(self):
        self._busy = True
        pr = self.win.project
        pkg, m = pr.package, pr.pinmap()
        role = {}
        for q in m["vdd"]:
            role[q] = "vdd"
        for q in m["vss"]:
            role[q] = "vss"
        for ins, out in m["gates"]:
            for q in ins:
                role[q] = "in"
            role[out] = "out"
        pins = list(range(1, pkg.n_pins + 1)) + (["EP"] if pkg.epad is not None else [])
        self.setRowCount(len(pins))
        self.pins = pins
        bold = QtGui.QFont()
        bold.setBold(True)
        for i, q in enumerate(pins):
            x = pkg.pin(q)
            cells = [str(q), ROLE_TXT[role.get(q, "nc")], pkg.signals.get(q, ""),
                     f"{x.r:.4g}", packages.eng(x.l), packages.eng(x.c)]
            for j, txt in enumerate(cells):
                it = QtWidgets.QTableWidgetItem(txt)
                if j < 3:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                elif q in pkg.pins:
                    it.setFont(bold)
                self.setItem(i, j, it)
        self.resizeColumnsToContents()
        self._busy = False

    def _changed(self, item):
        if self._busy or item.column() < 3:
            return
        q = self.pins[item.row()]
        self.win.snapshot()
        pkg = self.win.project.package
        x = pkg.pin(q)
        try:
            val = packages.parse_eng(item.text())
            r, l_, c = x.r, x.l, x.c
            if item.column() == 3:
                r = val
            elif item.column() == 4:
                l_ = val
            else:
                c = val
            pkg.pins[q] = packages.RLC(r, l_, c)
            self.win.log(f"pin {q}: R={r:.4g} ohm, L={packages.eng(l_, 'H')}, C={packages.eng(c, 'F')}")
        except ValueError as e:
            self.win.log(f"cannot use {item.text()!r}: {e}")
        self.refresh()
        self.edited.emit()


# --------------------------------------------------------------- main window -
class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"pinz {__version__}: CMOS supply-pin impedance models")
        self.setWindowIcon(app_icon())
        self.settings = QtCore.QSettings("pinz", "pinz")
        if self.settings.value("ngspice"):
            spice.set_ngspice(self.settings.value("ngspice"))
        self.project = Project()
        self.project_path = None
        self.outdir = self.settings.value("outdir") or default_workdir()
        self.so_curves = {}          # (models, state, vdd) -> (f, z)
        self.meas = None             # dict(path, f, z_sma)
        self.fit_res = None
        self.thread = None
        self.undo_stack, self.redo_stack = [], []
        self.held = []               # (label, f, z) frozen reference traces
        self.live = None             # (label, f, z) last instrument preview
        self.compare_result = None
        self.mc_tol, self.mc_n, self._mc_cache = dict(measure.DEFAULT_TOL), 200, (None, None)
        self._build()
        self._base_style = QtWidgets.QApplication.style().name()
        self._base_palette = QtWidgets.QApplication.palette()
        self.apply_theme(self.settings.value("theme", "system"))
        hints = QtGui.QGuiApplication.styleHints()
        if hasattr(hints, "colorSchemeChanged"):                # Qt >= 6.5
            hints.colorSchemeChanged.connect(lambda *_: self.theme_mode == "system" and
                                             self.apply_theme("system"))
        self._redraw_timer = QtCore.QTimer(self, singleShot=True, interval=120)
        self._redraw_timer.timeout.connect(self.redraw)
        self.refresh_all()
        self._check_ngspice()
        self._autosave_last = None
        self.autosave_timer = QtCore.QTimer(self, interval=60000)
        self.autosave_timer.timeout.connect(self.autosave)
        self.autosave_timer.start()
        if library.ERRORS:
            for p, msg in library.ERRORS:
                self.log(f"library: {p}: {msg}")

    # ---- layout ------------------------------------------------------------
    def _build(self):
        self.plot = PlotPanel()
        self.plot.export_hook = self.export_figure
        self.setCentralWidget(self.plot)

        # left: model definition
        left = QtWidgets.QWidget()
        ll = QtWidgets.QVBoxLayout(left)
        form = QtWidgets.QFormLayout()
        self.cb_dev = QtWidgets.QComboBox()
        self.cb_dev.addItems(list(devices.DEVICES))
        self.cb_pkg = QtWidgets.QComboBox()
        self.cb_pkg.addItems(list(packages.LIBRARY))
        self.cb_models = QtWidgets.QComboBox()
        self.cb_models.addItems(["generic", "gf180", "sky130", "custom"])
        self.cb_models.setToolTip("Device models for the 2nd order: generic level-1 (family-dependent); "
                                  "open-PDK stand-ins GF180MCU 6 V (to 6.6 V) or SkyWater SKY130 5 V "
                                  "(to 5.5 V), both Apache-2.0 and bundled; or your own model files")
        form.addRow("Device", self.cb_dev)
        form.addRow("Package", self.cb_pkg)
        form.addRow("2nd-order devices", self.cb_models)
        ll.addLayout(form)
        self.lbl_dev = QtWidgets.QLabel()
        self.lbl_dev.setWordWrap(True)
        ll.addWidget(self.lbl_dev)
        sr = QtWidgets.QHBoxLayout()
        self.ed_search = QtWidgets.QLineEdit()
        self.ed_search.setPlaceholderText("Search parameters (name, note, source)...")
        self.ed_search.setClearButtonEnabled(True)
        self.ck_changed = QtWidgets.QCheckBox("changed only")
        sr.addWidget(self.ed_search, 1)
        sr.addWidget(self.ck_changed)
        ll.addLayout(sr)
        self.tabs = QtWidgets.QTabWidget()
        self.ptables = {}
        for g, title in params.GROUPS.items():
            t = ParamTable(self, g)
            t.edited.connect(self.schedule_redraw)
            self.ptables[g] = t
            self.tabs.addTab(t, title)
        pinw = QtWidgets.QWidget()
        pl = QtWidgets.QVBoxLayout(pinw)
        row = QtWidgets.QHBoxLayout()
        self.sp_k = QtWidgets.QDoubleSpinBox(decimals=2, minimum=0, maximum=0.95, singleStep=0.05)
        self.sp_k.setToolTip("mutual coupling between same-net pins (VDD-VDD, VSS-VSS)")
        self.sp_ns = QtWidgets.QSpinBox(minimum=1, maximum=64)
        self.sp_ns.setToolTip("VDD and VSS pins each, for generated (illustrative) pin maps")
        self.sp_np = QtWidgets.QSpinBox(minimum=3, maximum=2000)
        row.addWidget(QtWidgets.QLabel("pins"))
        row.addWidget(self.sp_np)
        row.addWidget(QtWidgets.QLabel("supply pins each"))
        row.addWidget(self.sp_ns)
        row.addWidget(QtWidgets.QLabel("k mutual"))
        row.addWidget(self.sp_k)
        pl.addLayout(row)
        self.pins = PinTable(self)
        self.pins.edited.connect(self.schedule_redraw)
        pl.addWidget(self.pins)
        b = QtWidgets.QHBoxLayout()
        bi = QtWidgets.QPushButton("Import IBIS...")
        bi.clicked.connect(self.import_ibis)
        br = QtWidgets.QPushButton("Reset pins to library")
        br.clicked.connect(self.reset_pins)
        b.addWidget(bi)
        b.addWidget(br)
        pl.addLayout(b)
        self.tabs.insertTab(1, pinw, "Package pins")
        ll.addWidget(self.tabs, 1)
        self.slider = SliderPanel(self)
        self.slider.changed.connect(self.schedule_redraw)
        ll.addWidget(self.slider)
        brst = QtWidgets.QPushButton("Reset all parameters to defaults")
        brst.clicked.connect(self.reset_params)
        ll.addWidget(brst)
        dl = QtWidgets.QDockWidget("Model", self)
        dl.setObjectName("dock_model")
        dl.setWidget(left)
        dl.setFeatures(QtWidgets.QDockWidget.DockWidgetMovable | QtWidgets.QDockWidget.DockWidgetFloatable)
        self.addDockWidget(Qt.LeftDockWidgetArea, dl)

        # right: analysis
        right = QtWidgets.QWidget()
        rl = QtWidgets.QVBoxLayout(right)
        gv = QtWidgets.QGroupBox("View")
        gvl = QtWidgets.QVBoxLayout(gv)
        self.rb_sma = QtWidgets.QRadioButton("SMA reference plane (what the VNA sees)")
        self.rb_pad = QtWidgets.QRadioButton("VDD pad (fixture de-embedded)")
        self.rb_sma.setChecked(True)
        self.ck_fo = QtWidgets.QCheckBox("1st-order model (live)")
        self.ck_fo.setChecked(True)
        self.cb_mode = QtWidgets.QComboBox()
        self.cb_mode.addItems(MODES)
        self.cb_mode.currentTextChanged.connect(self._mode)
        gvl.addWidget(self.cb_mode)
        for w in (self.rb_sma, self.rb_pad, self.ck_fo):
            gvl.addWidget(w)
            w.toggled.connect(self.schedule_redraw)
        mh = QtWidgets.QHBoxLayout()
        self.ck_mc = QtWidgets.QCheckBox("Monte Carlo envelope (5-95 %)")
        self.ck_mc.toggled.connect(self.schedule_redraw)
        bt = QtWidgets.QPushButton("Tolerances...")
        bt.clicked.connect(self.mc_settings)
        mh.addWidget(self.ck_mc)
        mh.addWidget(bt)
        gvl.addLayout(mh)
        hh = QtWidgets.QHBoxLayout()
        bh = QtWidgets.QPushButton("Hold 1st-order trace")
        bh.setToolTip("freeze the current 1st-order curve as a reference")
        bh.clicked.connect(self.hold)
        bcl = QtWidgets.QPushButton("Clear held")
        bcl.clicked.connect(self.clear_held)
        hh.addWidget(bh)
        hh.addWidget(bcl)
        gvl.addLayout(hh)
        self.lbl_sum = QtWidgets.QLabel()
        self.lbl_sum.setWordWrap(True)
        self.lbl_sum.setTextInteractionFlags(Qt.TextSelectableByMouse)
        gvl.addWidget(self.lbl_sum)
        rl.addWidget(gv)
        gk = QtWidgets.QGroupBox("Markers")
        gkl = QtWidgets.QVBoxLayout(gk)
        self.markers = MarkerPanel()
        self.markers.changed.connect(self.schedule_redraw)
        gkl.addWidget(self.markers)
        rl.addWidget(gk)
        self.plot.marker_clicked.connect(self.markers.add)

        g2 = QtWidgets.QGroupBox("2nd order (ngspice)")
        f2 = QtWidgets.QFormLayout(g2)
        self.ed_vdd = QtWidgets.QLineEdit("0 2 3.3 5")
        self.ed_vdd.setToolTip("V_DD values in volts, separated by spaces")
        f2.addRow("V_DD (V)", self.ed_vdd)
        self.state_box = QtWidgets.QHBoxLayout()
        self.state_checks = []
        sw = QtWidgets.QWidget()
        sw.setLayout(self.state_box)
        f2.addRow("Input states", sw)
        self.ck_gen = QtWidgets.QCheckBox("generic")
        self.ck_gen.setChecked(True)
        self.ck_gf = QtWidgets.QCheckBox("GF180MCU")
        self.ck_sky = QtWidgets.QCheckBox("SKY130")
        self.ck_sky.setToolTip("SkyWater SKY130 5 V devices; V_DD above 5.5 V is skipped")
        mw = QtWidgets.QWidget()
        mh = QtWidgets.QHBoxLayout(mw)
        mh.setContentsMargins(0, 0, 0, 0)
        self.ck_cu = QtWidgets.QCheckBox("custom")
        self.ck_cu.setToolTip("your own model files: Measure > Custom device models")
        mh.addWidget(self.ck_gen)
        mh.addWidget(self.ck_gf)
        mh.addWidget(self.ck_sky)
        mh.addWidget(self.ck_cu)
        f2.addRow("Model sets", mw)
        hb = QtWidgets.QHBoxLayout()
        self.bt_run = QtWidgets.QPushButton("Run sweep")
        self.bt_run.clicked.connect(self.run_second)
        self.bt_cancel = QtWidgets.QPushButton("Cancel")
        self.bt_cancel.setEnabled(False)
        self.bt_cancel.clicked.connect(self.cancel)
        hb.addWidget(self.bt_run)
        hb.addWidget(self.bt_cancel)
        f2.addRow(hb)
        self.prog = QtWidgets.QProgressBar()
        f2.addRow(self.prog)
        self.lst = QtWidgets.QListWidget()
        self.lst.setToolTip("tick results to plot them")
        self.lst.itemChanged.connect(self.schedule_redraw)
        f2.addRow(self.lst)
        rl.addWidget(g2)

        gm = QtWidgets.QGroupBox("Measurement: load, de-embed, fit")
        fm = QtWidgets.QFormLayout(gm)
        bl = QtWidgets.QPushButton("Load .s1p / .s2p...")
        bl.clicked.connect(self.load_measured)
        bd = QtWidgets.QPushButton("Make SIMULATED pseudo-measurement")
        bd.setToolTip("2nd-order model + noise at the placeholder VNA sigma, to try the fit without hardware")
        bd.clicked.connect(self.pseudo)
        fm.addRow(bl)
        fm.addRow(bd)
        self.lbl_meas = QtWidgets.QLabel("no file loaded")
        self.lbl_meas.setWordWrap(True)
        fm.addRow(self.lbl_meas)
        self.cb_deemb = QtWidgets.QComboBox()
        self.cb_deemb.addItems(["model", "coupons", "none"])
        self.cb_deemb.currentTextChanged.connect(self.schedule_redraw)
        self.cb_deemb.setToolTip("model: de-embed launch + feed with the Fixture parameters\n"
                                 "none: fit at the SMA plane (fixture inside the fit)")
        fm.addRow("De-embed", self.cb_deemb)
        self.ed_fmax = QtWidgets.QLineEdit("auto")
        self.ed_fmax.setToolTip("upper fit frequency: auto (below the 2nd resonance), none, or a value like 600M")
        fm.addRow("Fit up to", self.ed_fmax)
        bf = QtWidgets.QPushButton("Fit 1st-order model")
        bf.clicked.connect(self.do_fit)
        fm.addRow(bf)
        self.fit_tbl = QtWidgets.QTableWidget(0, 3)
        self.fit_tbl.setHorizontalHeaderLabels(["Parameter", "Value", "95 % interval"])
        self.fit_tbl.verticalHeader().setVisible(False)
        self.fit_tbl.horizontalHeader().setStretchLastSection(True)
        self.fit_tbl.setMaximumHeight(140)
        fm.addRow(self.fit_tbl)
        rl.addWidget(gm)
        rl.addStretch(1)
        dr = QtWidgets.QDockWidget("Analysis", self)
        dr.setObjectName("dock_analysis")
        sa = QtWidgets.QScrollArea()
        sa.setWidget(right)
        sa.setWidgetResizable(True)
        dr.setWidget(sa)
        dr.setFeatures(QtWidgets.QDockWidget.DockWidgetMovable | QtWidgets.QDockWidget.DockWidgetFloatable)
        self.addDockWidget(Qt.RightDockWidgetArea, dr)
        self.data = DataPanel(self)
        self.data.changed.connect(self.schedule_redraw)
        self.data.compare_requested.connect(self.do_compare)
        self.data.batch_requested.connect(self.batch_fit)
        dd = QtWidgets.QDockWidget("Data", self)
        dd.setObjectName("dock_data")
        dd.setWidget(self.data)
        dd.setFeatures(QtWidgets.QDockWidget.DockWidgetMovable | QtWidgets.QDockWidget.DockWidgetFloatable)
        self.addDockWidget(Qt.RightDockWidgetArea, dd)
        self.tabifyDockWidget(dr, dd)
        dr.raise_()

        # bottom: log
        self.logw = QtWidgets.QPlainTextEdit(readOnly=True)
        self.logw.setMaximumBlockCount(5000)
        db = QtWidgets.QDockWidget("Log", self)
        db.setObjectName("dock_log")
        db.setWidget(self.logw)
        self.addDockWidget(Qt.BottomDockWidgetArea, db)

        self.cb_dev.currentTextChanged.connect(self.set_device)
        self.cb_pkg.currentTextChanged.connect(self.set_package)
        self.cb_models.currentTextChanged.connect(self._models_changed)
        self.ed_search.textChanged.connect(self._filter)
        self.ck_changed.toggled.connect(self._filter)
        self.sp_k.valueChanged.connect(self._pkg_numbers)
        self.sp_ns.valueChanged.connect(self._pkg_numbers)
        self.sp_np.valueChanged.connect(self._pkg_numbers)
        self._menus()
        self.statusBar()
        self.resize(1500, 950)

    def _menus(self):
        mb = self.menuBar()

        def act(menu, text, fn, key=None):
            a = QtGui.QAction(text, self)
            if key:
                a.setShortcut(QtGui.QKeySequence(key))
            a.triggered.connect(fn)
            menu.addAction(a)
            return a
        m = mb.addMenu("&File")
        act(m, "&New project", self.new_project, "Ctrl+N")
        act(m, "&Open project...", self.open_project, "Ctrl+O")
        self.recent_menu = m.addMenu("Open &recent")
        self._rebuild_recent()
        act(m, "Restore &autosave", self.restore_autosave)
        act(m, "&Save project", self.save_project, "Ctrl+S")
        act(m, "Save project &as...", lambda: self.save_project(True))
        m.addSeparator()
        act(m, "Import &IBIS...", self.import_ibis)
        act(m, "&Load measured .s1p...", self.load_measured, "Ctrl+L")
        act(m, "&Export 1st-order Touchstone...", self.export_touchstone, "Ctrl+E")
        act(m, "Export &figure (white, print-ready)...", self.export_figure)
        act(m, "Export &report (HTML or PDF)...", self.export_report, "Ctrl+R")
        act(m, "Set &output folder...", self.set_outdir)
        m.addSeparator()
        act(m, "&Quit", self.close, "Ctrl+Q")
        e = mb.addMenu("&Edit")
        act(e, "&Undo", self.undo, "Ctrl+Z")
        act(e, "&Redo", self.redo, "Ctrl+Shift+Z")
        act(e, "Redo (alt)", self.redo, "Ctrl+Y")
        v = mb.addMenu("&View")
        tm = v.addMenu("&Theme")
        self.theme_group = QtGui.QActionGroup(self)
        self.theme_actions = {}
        for key, label in [("system", "&System (light/dark)")] + [(k, t["label"]) for k, t in THEMES.items()]:
            a = QtGui.QAction(label, self, checkable=True)
            a.triggered.connect(lambda _=False, k=key: self.apply_theme(k))
            self.theme_group.addAction(a)
            tm.addAction(a)
            self.theme_actions[key] = a
        a = QtGui.QAction("Toggle &dark mode", self)
        a.setShortcut(QtGui.QKeySequence("Ctrl+Shift+D"))
        a.triggered.connect(lambda: self.apply_theme("light" if self._is_dark() else "dark"))
        a.setToolTip("switch between Light and Dark")
        v.addAction(a)
        v.addSeparator()
        self.act_grid = QtGui.QAction("&Grid", self, checkable=True)
        self.act_grid.setShortcut(QtGui.QKeySequence("Ctrl+G"))
        self.act_minor = QtGui.QAction("&Minor grid lines", self, checkable=True)
        self.act_grid.setChecked(self.settings.value("grid", "true") == "true")
        self.act_minor.setChecked(self.settings.value("minor_grid", "true") == "true")
        self.act_minor.setEnabled(self.act_grid.isChecked())
        self.act_grid.toggled.connect(self._grid_changed)
        self.act_minor.toggled.connect(self._grid_changed)
        v.addAction(self.act_grid)
        v.addAction(self.act_minor)
        lm = v.addMenu("&Legend")
        self.legend_group = QtGui.QActionGroup(self)
        cur = self.settings.value("legend", "bottom")
        cur = cur if cur in PlotPanel.LEGEND_POS else "bottom"
        self.plot.legend_pos = cur
        for key, label in PlotPanel.LEGEND_POS.items():
            a = QtGui.QAction(label, self, checkable=True)
            a.setChecked(key == cur)
            a.triggered.connect(lambda _=False, k=key: self._legend_changed(k))
            self.legend_group.addAction(a)
            lm.addAction(a)
        ms = mb.addMenu("&Measure")
        act(ms, "&Instruments (S5085, LibreVNA, simulator)...", self.instruments)
        act(ms, "On-board &coupons...", self.coupons)
        act(ms, "&Verification standards...", self.verification)
        act(ms, "Load &uncertainty (TP-1) CSV...", lambda: self.data.load_unc())
        act(ms, "&Batch-fit loaded files...", self.batch_fit)
        ms.addSeparator()
        act(ms, "Custom device &models...", self.custom_models_dialog)
        lb = mb.addMenu("&Library")
        act(lb, "&Open library folder", self.open_library)
        act(lb, "&Reload library", self.reload_library)
        act(lb, "Save current &device as YAML...", lambda: self.save_library("device"))
        act(lb, "Save current &package as YAML...", lambda: self.save_library("package"))
        r = mb.addMenu("&Run")
        act(r, "&Known-answer tests", self.run_kat, "F5")
        act(r, "&1st order to files (Touchstone, sensitivity, figures)", self.run_first)
        act(r, "&2nd-order sweep", self.run_second, "F6")
        act(r, "&Bias-tee residual study", self.run_biastee)
        h = mb.addMenu("&Help")
        act(h, "Set &ngspice path...", self.set_ngspice)
        act(h, "Open output folder", lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(self.outdir)))
        act(h, "&About", self.about)

    # ---- theme and grid ----------------------------------------------------
    def _system_dark(self):
        hints = QtGui.QGuiApplication.styleHints()
        return hasattr(hints, "colorScheme") and hints.colorScheme() == Qt.ColorScheme.Dark

    def _resolved(self):
        """The theme in effect: 'system' resolves to 'dark' or 'light' from the OS."""
        if self.theme_mode == "system":
            return "dark" if self._system_dark() else "light"
        return self.theme_mode

    def _is_dark(self):
        return THEMES[self._resolved()]["dark"]

    def apply_theme(self, mode):
        """mode: 'system' (follow the OS, Qt >= 6.5) or a key of THEMES."""
        self.theme_mode = mode if mode == "system" or mode in THEMES else "system"
        self.settings.setValue("theme", self.theme_mode)
        self.theme_actions[self.theme_mode].setChecked(True)
        th = THEMES[self._resolved()]
        app = QtWidgets.QApplication.instance()
        if th["ui"] is not None:
            app.setStyle("Fusion")
            app.setPalette(make_palette(th["ui"]))
        elif self._system_dark():                               # Light chosen on a dark OS
            app.setStyle("Fusion")
            app.setPalette(app.style().standardPalette())
        else:                                                   # native light look
            app.setStyle(self._base_style)
            app.setPalette(self._base_palette)
        self.plot.theme = th["plot"]
        # the new palette reaches child widgets on the next event-loop turn
        QtCore.QTimer.singleShot(0, self.plot.rebuild_toolbar)
        if hasattr(self, "_redraw_timer"):          # not yet created during __init__
            self.schedule_redraw()

    def _legend_changed(self, key):
        self.plot.legend_pos = key
        self.settings.setValue("legend", key)
        self.schedule_redraw()

    def _grid_changed(self, *_):
        self.act_minor.setEnabled(self.act_grid.isChecked())
        self.settings.setValue("grid", "true" if self.act_grid.isChecked() else "false")
        self.settings.setValue("minor_grid", "true" if self.act_minor.isChecked() else "false")
        self.schedule_redraw()

    # ---- helpers -----------------------------------------------------------
    def log(self, msg):
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        for line in str(msg).splitlines():
            self.logw.appendPlainText(f"{stamp}  {line}")

    def schedule_redraw(self, *_):
        self._redraw_timer.start()

    def _check_ngspice(self):
        exe, ver = spice.find_ngspice()
        if exe:
            self.statusBar().showMessage(f"ngspice {ver}: {exe}    output: {self.outdir}")
        else:
            self.statusBar().showMessage("ngspice NOT found: 1st order works; set Help > ngspice path for the 2nd order")
            self.log("ngspice not found. Linux/WSL: sudo apt install ngspice | macOS: brew install ngspice | "
                     "Windows: unzip ngspice to C:\\Spice64, or Help > Set ngspice path")
        return exe

    def refresh_all(self):
        pr = self.project
        for cb, val in ((self.cb_dev, pr.device), (self.cb_models, pr.models)):
            cb.blockSignals(True)
            cb.setCurrentText(val)
            cb.blockSignals(False)
        base = pr.package.name.split(" ")[0]
        self.cb_pkg.blockSignals(True)
        if base in packages.LIBRARY:
            self.cb_pkg.setCurrentText(base)
        self.cb_pkg.blockSignals(False)
        for w, v in ((self.sp_k, pr.package.k_mutual), (self.sp_ns, pr.package.n_supply),
                     (self.sp_np, pr.package.n_pins)):
            w.blockSignals(True)
            w.setValue(v)
            w.blockSignals(False)
        self.sp_np.setEnabled(pr.package.layout == "array")
        self.sp_ns.setEnabled(pr.package.layout == "array")
        for t in self.ptables.values():
            t.refresh()
        self.pins.refresh()
        fam = pr.family
        try:
            m = pr.pinmap()
            ill = ("<br><b style='color:#D55E00'>Pin map is ILLUSTRATIVE</b> (no real pinout for this "
                   "device in this package)") if m["illustrative"] else ""
        except ValueError as e:
            ill = f"<br><b style='color:#D55E00'>{e}</b>"
        self.lbl_dev.setText(f"{pr.dev.note}. Family {fam.name}: V_DD {fam.vdd_min:g}-{fam.vdd_max:g} V; "
                             f"gate topology <i>{pr.dev.gate}</i>. Package: {pr.package.note}{ill}")
        for c in self.state_checks:
            c.setParent(None)
        self.state_checks = []
        for s in pr.dev.states():
            c = QtWidgets.QCheckBox(s)
            c.setChecked(True)
            self.state_box.addWidget(c)
            self.state_checks.append(c)
        self.schedule_redraw()

    # ---- model edits -------------------------------------------------------
    def set_device(self, name):
        self.snapshot()
        self.project.device = name
        if self.project.package.n_pins == 14 and name == "74LVC1G00":
            self.project.package = packages.get("SOT-23-5")
        elif self.project.package.name.startswith("SOT") and name != "74LVC1G00":
            self.project.package = packages.get("SOIC-14")
        fam = self.project.family
        self.ed_vdd.setText(" ".join(f"{v:g}" for v in (0, fam.vdd_min, (fam.vdd_min + fam.vdd_max) / 2, fam.vdd_max)))
        self.so_curves.clear()
        self.lst.clear()
        self.log(f"device {name}")
        self.refresh_all()

    def _models_changed(self, t):
        if t == "custom" and not self.project.custom_models and not getattr(self, "_refreshing", False):
            if not self.custom_models_dialog():
                self.cb_models.setCurrentText(self.project.models)
                return
        self.project.models = t

    def custom_models_dialog(self):
        d = dialogs.CustomModelDialog(self, self.project.custom_models)
        if d.exec() and d.result_cfg:
            self.snapshot()
            self.project.custom_models = d.result_cfg
            self.log(f"custom models: {d.result_cfg['name'] or d.result_cfg['model_dir']}")
            return True
        return False

    def set_package(self, name):
        self.snapshot()
        self.project.package = packages.get(name)
        self.so_curves.clear()
        self.lst.clear()
        self.log(f"package {name}")
        self.refresh_all()

    def _pkg_numbers(self, *_):
        if getattr(self, "_refreshing", False):
            return
        self.snapshot()
        pkg = self.project.package
        pkg.k_mutual = self.sp_k.value()
        if pkg.layout == "array":
            pkg.n_supply = self.sp_ns.value()
            pkg.n_pins = self.sp_np.value()
        self.refresh_all()

    def reset_pins(self):
        self.snapshot()
        base = self.project.package.name.split(" ")[0]
        self.project.package = packages.get(base if base in packages.LIBRARY else "SOIC-14")
        self.refresh_all()

    def reset_params(self):
        self.snapshot()
        self.project.reset()
        self.refresh_all()

    def import_ibis(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Vendor IBIS file", "", "IBIS (*.ibs *.IBS);;All (*)")
        if not path:
            return
        try:
            base = self.project.package.name.split(" ")[0]
            pkg, ib = packages.package_from_ibis(path, base=base if base in packages.LIBRARY else "SOIC-14")
            self.snapshot()
            self.project.package = pkg
            self.log(f"IBIS {os.path.basename(path)}: component {ib['component']}, {len(ib['pins'])} pins, "
                     f"[Package] {ib['package']}")
            cc = packages.input_c_comp(ib)
            if cc:
                ans = QtWidgets.QMessageBox.question(
                    self, "IBIS C_comp", f"The IBIS input model gives C_comp = {packages.eng(cc, 'F')}.\n"
                    "Set the 2nd-order input pad capacitance c_pad from it (C_comp minus the modelled ESD "
                    "diode capacitance)?")
                if ans == QtWidgets.QMessageBox.Yes:
                    c_pad = self.project.apply_ibis_c_comp(cc)
                    self.log(f"c_pad = {packages.eng(c_pad, 'F')} from IBIS C_comp {packages.eng(cc, 'F')}")
                else:
                    self.log(f"IBIS C_comp {packages.eng(cc, 'F')} not applied")
            self.refresh_all()
        except Exception as e:                                  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "IBIS", f"Could not read {path}:\n{e}")

    # ---- plotting ----------------------------------------------------------
    def plane(self):
        return "sma" if self.rb_sma.isChecked() else "pad"

    def _to_plane(self, f, z_sma, measured=False):
        """SMA-plane Z to the plane shown. Measured data use the chosen de-embedding
        (model or on-board coupons); model curves always use the fixture model."""
        if self.plane() == "sma":
            return z_sma
        if measured and self.cb_deemb.currentText() == "coupons" and self.project.settings.get("coupons"):
            try:
                return measure.coupon_deembed(f, z_sma, self.project.settings["coupons"],
                                              self.project.settings.get("coupon_parasitics"))
            except Exception as e:                              # noqa: BLE001
                self.log(f"coupon de-embedding failed ({e}); using the fixture model")
        if measured and self.cb_deemb.currentText() == "none":
            return z_sma
        return fixture.z_of(fixture.deembed(fixture.fixture_net(f, self.project.values()), fixture.oneport(f, z_sma)))

    def _mode(self, m):
        self.plot.mode = m
        self.schedule_redraw()

    def _band(self, f, z, color, label):
        s = measure.rel_sigma_absz(f, z, self.data.sigma_fn)
        return dict(f=f, lo=np.abs(z) * np.clip(1 - 2 * s, 1e-3, None), hi=np.abs(z) * (1 + 2 * s), color=color,
                    alpha=0.15, label=label)

    def redraw(self):
        pr = self.project
        curves, bands, lines = [], [], []
        th = self.plot.theme
        ser = th["series"]
        self.plot.grid, self.plot.minor = self.act_grid.isChecked(), self.act_minor.isChecked()
        pl = self.plane()
        try:
            f, z = pr.z_first_order(plane=pl)
            if self.ck_fo.isChecked():
                curves.append(dict(f=f, z=z, label="1st order (live)", color=th["first"], lw=1.6))
            res = fit.find_resonances(f, z)
            lines.append(f"<b>1st order</b> ({'SMA' if pl == 'sma' else 'pad'}): "
                         f"C_eff(1 MHz) = {fit.c_eff(f, z) * 1e12:.2f} pF; series resonances: "
                         + (", ".join(f"{r['f'] / 1e6:.0f} MHz ({r['absZ']:.2f} ohm)" for r in res) or "none in band"))
            rng = params.out_of_range(pr.values())
            if rng:
                lines.append("<b style='color:#D55E00'>Outside plausible range:</b> " + ", ".join(rng))
        except Exception as e:                                  # noqa: BLE001
            self.log(f"1st-order model failed: {e}")
        if self.ck_mc.isChecked():
            key = (json.dumps(pr.to_dict(), sort_keys=True, default=str), pl, self.mc_n,
                   json.dumps(self.mc_tol, sort_keys=True))
            if self._mc_cache[0] != key:
                self._mc_cache = (key, measure.monte_carlo(pr, n=self.mc_n, tol=self.mc_tol, plane=pl))
            mc = self._mc_cache[1]
            bands.append(dict(f=mc["f"], lo=mc["p05"], hi=mc["p95"], color=th["first"], alpha=0.12,
                              label=f"Monte Carlo 5-95 % (n={mc['n']})"))
        for lab, q in self.slider.family_curves:
            ff, zz = q.z_first_order(plane=pl)
            curves.append(dict(f=ff, z=zz, label=lab, color=th["first"], lw=0.8, alpha=0.55, ls=":"))
        for i, (lab, ff, zz) in enumerate(self.held):
            curves.append(dict(f=ff, z=self._to_plane(ff, zz), label=lab, color=th["first"], lw=1.0, ls="--",
                               alpha=0.8))
        k = 0
        for i in range(self.lst.count()):
            it = self.lst.item(i)
            if it.checkState() == Qt.Checked:
                key = it.data(Qt.UserRole)
                fz, zz = self.so_curves[key]
                curves.append(dict(f=fz, z=self._to_plane(fz, zz), label=it.text(), color=ser[k % len(ser)],
                                   ls=ps.MODEL_STYLE.get(key[0], ("-",))[0], lw=1.0))
                k += 1
        show_band = self.data.ck_band.isChecked()
        for kind, lab, obj in self.data.shown():
            col = ser[k % len(ser)]
            k += 1
            if kind == "group":
                zz = self._to_plane(obj["f"], obj["z_mean"], measured=True)
                curves.append(dict(f=obj["f"], z=zz, label=f"{lab} (mean, n={obj['n_devices']})", color=col, lw=1.6))
                if pl == "sma" or self.cb_deemb.currentText() == "none":
                    bands.append(dict(f=obj["f"], lo=obj["absz_lo"], hi=obj["absz_hi"], color=col, alpha=0.18,
                                      label=f"{lab} +-1 SD across devices"))
                if show_band:
                    bands.append(self._band(obj["f"], zz, col, f"{lab} +-2 sigma (measurement)"))
            else:
                zz = self._to_plane(obj.f, obj.z, measured=True)
                curves.append(dict(f=obj.f, z=zz, label=lab, color=col, lw=0.9, alpha=0.8))
                if show_band:
                    bands.append(self._band(obj.f, zz, col, f"{lab} +-2 sigma"))
        if self.meas:
            fm = self.meas["f"]
            zm = self._to_plane(fm, self.meas["z"], measured=True)
            curves.append(dict(f=fm, z=zm, label=self.meas["label"], color=th["meas"], lw=2.4, alpha=0.7))
            if show_band:
                bands.append(self._band(fm, zm, th["meas"], "measurement +-2 sigma"))
        if self.live:
            lab, fl, zl = self.live
            curves.append(dict(f=fl, z=self._to_plane(fl, zl, measured=True), label=lab, color=ser[1], lw=1.4))
        if self.fit_res is not None and pl == "pad":
            curves.append(dict(f=self.fit_res["f"], z=self.fit_res["z_fit"], label="1st-order fit",
                               color=ps.VERMIL, lw=1.0))
        self.markers.set_traces(curves)
        mk = self.markers.markers()
        self.lbl_sum.setText("<br>".join(lines))
        title = f"{pr.device} in {pr.package.name}  |  {'SMA plane' if pl == 'sma' else 'VDD pad'}"
        self.plot.draw(curves, title, bands=bands, markers=mk, compare=self.compare_result)

    # ---- undo / redo / autosave / recent ----------------------------------
    def snapshot(self):
        """Call BEFORE changing the project: pushes the current state for undo."""
        self.undo_stack.append(json.dumps(self.project.to_dict(), default=str))
        del self.undo_stack[:-100]
        self.redo_stack.clear()

    def _restore(self, blob):
        self.project = Project.from_dict(json.loads(blob))
        self.refresh_all()

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(json.dumps(self.project.to_dict(), default=str))
            self._restore(self.undo_stack.pop())
            self.log("undo")

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(json.dumps(self.project.to_dict(), default=str))
            self._restore(self.redo_stack.pop())
            self.log("redo")

    def _autosave_path(self):
        d = os.path.join(os.path.expanduser("~"), ".pinz")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "autosave.json")

    def autosave(self):
        blob = json.dumps(self.project.to_dict(), sort_keys=True, default=str)
        if blob != self._autosave_last:
            try:
                self.project.save(self._autosave_path())
                self._autosave_last = blob
            except OSError as e:
                self.log(f"autosave failed: {e}")

    def restore_autosave(self):
        p = self._autosave_path()
        if not os.path.exists(p):
            QtWidgets.QMessageBox.information(self, "Autosave", "No autosave yet.")
            return
        self.snapshot()
        self.project = Project.load(p)
        self.refresh_all()
        self.log(f"restored autosave from {p}")

    def _add_recent(self, path):
        lst = [x for x in (self.settings.value("recent") or []) if x != path]
        self.settings.setValue("recent", [path] + lst[:7])
        self._rebuild_recent()

    def _rebuild_recent(self):
        self.recent_menu.clear()
        for p in self.settings.value("recent") or []:
            a = QtGui.QAction(p, self)
            a.triggered.connect(lambda _=False, q=p: self._open_path(q))
            self.recent_menu.addAction(a)
        if not self.recent_menu.actions():
            a = QtGui.QAction("(none)", self)
            a.setEnabled(False)
            self.recent_menu.addAction(a)

    def filter_state(self):
        if not hasattr(self, "ed_search"):
            return "", False
        return self.ed_search.text(), self.ck_changed.isChecked()

    def _filter(self, *_):
        for t in self.ptables.values():
            t.apply_filter(*self.filter_state())

    def refresh_tables(self):
        for t in self.ptables.values():
            t.refresh()
        self.pins.refresh()

    # ---- held traces, Monte Carlo, comparison, batch fit -------------------
    def hold(self):
        f, z = self.project.z_first_order(plane="sma")
        self.held.append((f"held {len(self.held) + 1}: {self.project.device} {datetime.datetime.now():%H:%M:%S}", f, z))
        self.schedule_redraw()

    def clear_held(self):
        self.held = []
        self.schedule_redraw()

    def mc_settings(self):
        d = dialogs.ToleranceDialog(self, self.mc_tol, self.mc_n)
        if d.exec():
            self.mc_tol, self.mc_n = d.values()
            self.ck_mc.setChecked(True)
            self.schedule_redraw()

    def do_compare(self):
        a, b = self.data.cb_a.currentText(), self.data.cb_b.currentText()
        ra, rb = self.data.group_by_name(a), self.data.group_by_name(b)
        if not ra or not rb or a == b:
            QtWidgets.QMessageBox.information(self, "Compare", "Load data and pick two different groups.")
            return
        sa, sb = measure.summary(ra), measure.summary(rb)
        za = self._to_plane(sa["f"], sa["z_mean"], measured=True)
        zb = self._to_plane(sb["f"], sb["z_mean"], measured=True)
        c = measure.compare(sa["f"], za, zb, self.data.sigma_fn, k=self.data.k.value())
        c.update(a=a, b=b, k=self.data.k.value())
        self.compare_result = c
        wide = sorted(c["bands"], key=lambda b: b[1] / b[0], reverse=True)[:4]
        bands = ", ".join(f"{packages.eng(x, 'Hz')}-{packages.eng(y, 'Hz')}" for x, y in sorted(wide)) or "none"
        self.data.lbl_cmp.setText(f"B vs A outside +-{c['k']:g} sigma (>= 3 points): {len(c['bands'])} band(s); "
                                  f"widest: {bands}. {c['n_isolated']} isolated crossings ignored. "
                                  f"n = {sa['n_devices']} vs {sb['n_devices']} devices.")
        self.cb_mode.setCurrentText(MODES[4])
        self.log(f"compare {b} vs {a}: {len(c['bands'])} frequency band(s) outside +-{c['k']:g} sigma")

    def batch_fit(self):
        recs = self.data.records
        if not recs:
            QtWidgets.QMessageBox.information(self, "Batch fit", "Load files in the Data panel first.")
            return
        t = self.ed_fmax.text().strip().lower()
        fmax = "auto" if t == "auto" else None if t in ("none", "") else packages.parse_eng(self.ed_fmax.text())
        pr = Project.from_dict(self.project.to_dict())
        dm, sig = self.cb_deemb.currentText(), self.data.sigma_fn
        st = pr.settings

        def job(w):
            return measure.batch_fit(recs, pr, deembed=dm, fmax=fmax, sigma_fn=sig, coupons=st.get("coupons"),
                                     coupon_parasitics=st.get("coupon_parasitics"))

        def done(rows):
            out = self._run_dir("batch_fit")
            measure.write_rows(os.path.join(out, "batch_fit.csv"), rows)
            self.log(f"batch fit: {len(rows)} files -> {out}")
            dialogs.TableDialog(self, "Batch fit (1st order, pad plane)", rows,
                                f"De-embedding: {dm}; fit band: {fmax}; saved to {out}").exec()
        self._start(job, done, "Batch fit")

    # ---- measurement dialogs ------------------------------------------------
    def coupons(self):
        d = dialogs.CouponDialog(self, self.project.settings)
        if d.exec() and d.result_settings:
            self.snapshot()
            self.project.settings.update(d.result_settings)
            self.cb_deemb.setCurrentText("coupons")
            self.log("on-board coupons set; de-embedding = coupons")
            self.schedule_redraw()

    def verification(self):
        dialogs.VerificationDialog(self).exec()

    def instruments(self):
        if getattr(self, "_instr", None) is None:
            self._instr = dialogs.InstrumentDialog(self)
            self._instr.preview.connect(self._live)
            self._instr.acquired.connect(self.data.add_paths)
            self._instr.finished.connect(lambda *_: setattr(self, "_instr", None))
        self._instr.show()
        self._instr.raise_()

    def _live(self, f, z, label):
        self.live = (label, f, z)
        self.schedule_redraw()

    def export_report(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export report", "pinz_report.html",
                                                        "HTML (*.html);;PDF (*.pdf)")
        if path:
            try:
                report.export(self, path)
                self.log(f"wrote report {path}")
            except Exception as e:                              # noqa: BLE001
                self.log(traceback.format_exc())
                QtWidgets.QMessageBox.warning(self, "Report", str(e))

    # ---- library ------------------------------------------------------------
    def open_library(self):
        d = library.user_dir()
        for sub in ("devices", "packages", "families"):
            os.makedirs(os.path.join(d, sub), exist_ok=True)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(d))
        self.log(f"user library: {d} (YAML files; Library > Reload after editing)")

    def reload_library(self):
        library.load_all()
        for p, msg in library.ERRORS:
            self.log(f"library: {p}: {msg}")
        for cb, items in ((self.cb_dev, devices.DEVICES), (self.cb_pkg, packages.LIBRARY)):
            cb.blockSignals(True)
            cur = cb.currentText()
            cb.clear()
            cb.addItems(list(items))
            cb.setCurrentText(cur)
            cb.blockSignals(False)
        self.log(f"library reloaded: {len(devices.DEVICES)} devices, {len(packages.LIBRARY)} packages")
        self.refresh_all()

    def save_library(self, kind):
        d = os.path.join(library.user_dir(), kind + "s")
        os.makedirs(d, exist_ok=True)
        name = self.project.device if kind == "device" else self.project.package.name.split(" ")[0]
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, f"Save {kind} as YAML",
                                                        os.path.join(d, f"{name}_custom.yaml"), "YAML (*.yaml)")
        if path:
            if kind == "device":
                library.write_device(self.project.dev, path)
            else:
                library.write_package(self.project.package, path)
            self.log(f"wrote {path}: rename the 'name' inside it, edit, then Library > Reload")

    # ---- threads -----------------------------------------------------------
    def _start(self, fn, on_done, label):
        if self.thread is not None:
            QtWidgets.QMessageBox.information(self, "Busy", "A run is already in progress.")
            return
        self._on_done, self._label = on_done, label
        self.thread = QtCore.QThread(self)
        self.worker = Worker(fn)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        # bound slots of this (GUI-thread) object -> queued connections
        self.worker.log.connect(self.log)
        self.worker.progress.connect(self._worker_progress)
        self.worker.done.connect(self._worker_done)
        self.worker.failed.connect(self._worker_failed)
        self.bt_run.setEnabled(False)
        self.bt_cancel.setEnabled(True)
        self.prog.setValue(0)
        self.log(f"{label} started")
        self.thread.start()

    @QtCore.Slot(int, int, str)
    def _worker_progress(self, i, n, s):
        self.prog.setMaximum(n)
        self.prog.setValue(i)
        self.statusBar().showMessage(f"{self._label}: {i}/{n} {s}")

    @QtCore.Slot(object)
    def _worker_done(self, result):
        self._finish()
        try:
            self._on_done(result)
        except Exception:                                       # noqa: BLE001
            self.log(traceback.format_exc())

    @QtCore.Slot(str)
    def _worker_failed(self, tb):
        self._finish()
        self.log(tb)
        QtWidgets.QMessageBox.warning(self, self._label, tb.strip().splitlines()[-1])

    def _finish(self):
        self.thread.quit()
        self.thread.wait()
        self.thread = None
        self.bt_run.setEnabled(True)
        self.bt_cancel.setEnabled(False)
        self._check_ngspice()

    def cancel(self):
        if self.thread is not None:
            self.worker.cancel = True
            self.log("cancelling after the current bias point...")

    def _run_dir(self, what):
        d = os.path.join(self.outdir, datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + what)
        os.makedirs(d, exist_ok=True)
        return d

    def run_kat(self):
        out = self._run_dir("kat")
        from .. import kat

        def job(w):
            return kat.run_all(out, echo=w.log.emit)
        self._start(job, lambda R: QtWidgets.QMessageBox.information(
            self, "Known-answer tests",
            f"{sum(r[5] == 'PASS' for r in R.rows)} passed, {R.n_fail} failed.\nReport: {out}"), "Known-answer tests")

    def run_first(self):
        out = self._run_dir("first_order")
        pr = Project.from_dict(self.project.to_dict())
        self._start(lambda w: workflows.first_order(pr, out, echo=w.log.emit),
                    lambda r: self.log(f"1st order written to {out}"), "1st order")

    def run_second(self):
        if not self._check_ngspice():
            QtWidgets.QMessageBox.warning(self, "ngspice", "ngspice was not found. Use Help > Set ngspice path.")
            return
        try:
            vdds = [packages.parse_eng(x) for x in self.ed_vdd.text().replace(",", " ").split()]
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "V_DD", str(e))
            return
        states = [c.text() for c in self.state_checks if c.isChecked()]
        models = tuple(m for m, c in (("generic", self.ck_gen), ("gf180", self.ck_gf), ("sky130", self.ck_sky),
                                      ("custom", self.ck_cu)) if c.isChecked())
        if "custom" in models and not self.project.custom_models and not self.custom_models_dialog():
            models = tuple(m for m in models if m != "custom")
        fam = self.project.family
        if any(v > fam.vdd_max * 1.1 for v in vdds):
            self.log(f"warning: V_DD above the {fam.name} range ({fam.vdd_max:g} V)")
        for m, vmax in netlists.VDD_MAX.items():
            if m in models and any(v > vmax for v in vdds):
                self.log(f"{m} devices skipped above {vmax:g} V")
        if not (vdds and states and models):
            return
        out = self._run_dir("second_order")
        pr = Project.from_dict(self.project.to_dict())

        def job(w):
            rows = workflows.second_order(pr, out, vdds=vdds, states=states, models=models, echo=w.log.emit,
                                          progress=lambda i, n, s: w.progress.emit(i, n, s),
                                          cancelled=lambda: w.cancel)
            curves = {}
            for r in rows:
                t = workflows.tag(pr, r["models"])
                path = os.path.join(out, r["models"], f"SIM-{t}_S{r['state']}_{workflows.vtag(r['vdd_V'])}.s1p")
                n = fixture.rf.Network(path)
                curves[(r["models"], r["state"], r["vdd_V"])] = (n.f, fixture.z_of(n))
            return rows, curves, out

        def done(res):
            rows, curves, out_ = res
            for key, val in curves.items():
                self.so_curves[key] = val
                it = QtWidgets.QListWidgetItem(f"{key[0]} S{key[1]} {key[2]:g} V")
                it.setData(Qt.UserRole, key)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if key[2] == max(k[2] for k in curves) else Qt.Unchecked)
                self.lst.addItem(it)
            for r in rows:
                self.log(f"{r['models']:7s} S{r['state']} {r['vdd_V']:4.1f} V: C_eff {r['c_eff_1MHz_pF']:.2f} pF, "
                         f"f_res1 {r['f_res1_MHz']:.0f} MHz, I_DD {r['idd_op_nA']:.2f} nA")
            self.log(f"files and figures: {out_}")
            self.schedule_redraw()
        self._start(job, done, "2nd-order sweep")

    def run_biastee(self):
        out = self._run_dir("biastee")
        pr = Project.from_dict(self.project.to_dict())
        self._start(lambda w: workflows.biastee(pr, out, echo=w.log.emit),
                    lambda r: self.log(f"bias-tee study written to {out}"), "Bias-tee study")

    # ---- measurement -------------------------------------------------------
    def _load(self, path, label=None):
        f, z, n = workflows.load_oneport(path)
        self.meas = dict(path=path, f=f, z=z, label=label or os.path.basename(path))
        self.fit_res = None
        self.lbl_meas.setText(f"{os.path.basename(path)}: {n.nports}-port, {len(f)} points, "
                              f"{f[0] / 1e6:.3g} MHz-{f[-1] / 1e9:.3g} GHz"
                              + (" (Z from S21, shunt-through)" if n.nports == 2 else ""))
        self.log(f"loaded {path}")
        self.schedule_redraw()

    def load_measured(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Touchstone file", self.settings.value("lastdir", ""),
                                                        "Touchstone (*.s1p *.s2p *.S1P *.S2P)")
        if path:
            self.settings.setValue("lastdir", os.path.dirname(path))
            try:
                self._load(path)
            except Exception as e:                              # noqa: BLE001
                QtWidgets.QMessageBox.warning(self, "Touchstone", f"Could not read {path}:\n{e}")

    def pseudo(self):
        if not self._check_ngspice():
            return
        out = self._run_dir("pseudo")
        pr = Project.from_dict(self.project.to_dict())
        mdl = "gf180" if self.ck_gf.isChecked() else "generic"
        self._start(lambda w: workflows.demo_pseudo_measurement(pr, out, models=mdl),
                    lambda path: self._load(path, "SIMULATED pseudo-measurement"), "Pseudo-measurement")

    def do_fit(self):
        if not self.meas:
            QtWidgets.QMessageBox.information(self, "Fit", "Load a .s1p first.")
            return
        t = self.ed_fmax.text().strip().lower()
        try:
            fmax = "auto" if t == "auto" else None if t in ("none", "") else packages.parse_eng(self.ed_fmax.text())
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Fit", str(e))
            return
        out = self._run_dir("fit")
        try:
            dm = self.cb_deemb.currentText()
            st = self.project.settings
            if dm == "coupons" and not st.get("coupons"):
                raise ValueError("De-embedding 'coupons' needs the coupon files: Measure > On-board coupons")
            r, f, z_pad = workflows.fit_compare(self.project, self.meas["path"], out, deembed=dm,
                                                coupons=st.get("coupons") if dm == "coupons" else None,
                                                coupon_parasitics=st.get("coupon_parasitics"),
                                                fmax=fmax, label=self.meas["label"], echo=self.log)
        except Exception as e:                                  # noqa: BLE001
            self.log(traceback.format_exc())
            QtWidgets.QMessageBox.warning(self, "Fit", str(e))
            return
        self.fit_res = r
        units = {"C": "F", "L_s": "H", "R_s": "ohm", "C_p": "F"}
        self.fit_tbl.setRowCount(len(r["names"]))
        for i, k in enumerate(r["names"]):
            lo, hi = r["ci95"][k]
            for j, txt in enumerate([k + (" (poorly identified)" if k in r["poorly_identified"] else ""),
                                     packages.eng(r["x"][k], units[k]),
                                     f"{packages.eng(lo)} - {packages.eng(hi, units[k])}"]):
                self.fit_tbl.setItem(i, j, QtWidgets.QTableWidgetItem(txt))
        self.fit_tbl.resizeColumnsToContents()
        self.log(f"reduced chi-square {r['chi2_red']:.3g}; files in {out}")
        self.rb_pad.setChecked(True)
        self.schedule_redraw()

    # ---- files -------------------------------------------------------------
    def new_project(self):
        self.project = Project()
        self.project_path = None
        self.so_curves.clear()
        self.lst.clear()
        self.meas = self.fit_res = None
        self.refresh_all()

    def open_project(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Open project", "", "pinz project (*.json)")
        self._open_path(path)

    def _open_path(self, path):
        if path:
            try:
                self.snapshot()
                self.project = Project.load(path)
                self.project_path = path
                self._add_recent(path)
                self.log(f"opened {path}")
                self.refresh_all()
            except Exception as e:                              # noqa: BLE001
                QtWidgets.QMessageBox.warning(self, "Open", str(e))

    def save_project(self, ask=False):
        path = self.project_path
        if ask or not path:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save project", "pinz_project.json",
                                                            "pinz project (*.json)")
        if path:
            self.project.save(path)
            self.project_path = path
            self._add_recent(path)
            self.log(f"saved {path}")

    def export_touchstone(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export 1st-order model", "model.s1p", "Touchstone (*.s1p)")
        if path:
            f, z = self.project.z_first_order(plane=self.plane())
            fixture.write_s1p(os.path.splitext(path)[0], f, z,
                              f"SIMULATED (pinz {__version__}) 1st-order model, {self.project.device} in "
                              f"{self.project.package.name}, {self.plane()} plane, assumed parameters")
            self.log(f"wrote {path}")

    def export_figure(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export figure (white, print-ready)", "pinz_plot.png",
                                                        "PNG (*.png);;SVG (*.svg);;PDF (*.pdf)")
        if path:
            self.save_print(path)

    def save_print(self, path):
        """Save the current plot for print: white Light theme at 300 dpi and full page
        width (7.2 in), whatever theme is on screen and however big the window is. The
        screen is redrawn in its own theme and size afterwards."""
        screen = self.plot.theme
        fig = self.plot.fig
        size = fig.get_size_inches().copy()
        # a fixed print size (full page width), independent of the window: the screen
        # pane's size would otherwise decide the figure's width, layout and legend
        h_in = {MODES[0]: 5.4, MODES[1]: 6.2, MODES[2]: 5.4, MODES[3]: 4.2, MODES[4]: 3.4}.get(self.plot.mode, 5.0)
        try:
            self.plot.theme = THEMES["light"]["plot"]
            fig.set_size_inches(ps.PAGE_W, h_in, forward=False)
            self.redraw()
            fig.savefig(path, dpi=300, facecolor="white", edgecolor="white")
            self.log(f"wrote {path} (white, print-ready, {ps.PAGE_W:g} x {h_in:g} in)")
        finally:
            self.plot.theme = screen
            fig.set_size_inches(*size, forward=False)
            self.redraw()

    def set_outdir(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Output folder", self.outdir)
        if d:
            self.outdir = d
            self.settings.setValue("outdir", d)
            self._check_ngspice()

    def set_ngspice(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "ngspice executable (ngspice_con.exe on Windows)")
        if path:
            spice.set_ngspice(path)
            self.settings.setValue("ngspice", path)
            if not self._check_ngspice():
                QtWidgets.QMessageBox.warning(self, "ngspice", f"{path} did not answer 'ngspice -v'.")

    def about(self):
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("About pinz")
        box.setIconPixmap(app_icon().pixmap(96, 96))
        box.setText(f"<b>pinz {__version__}</b><br>Supply-pin impedance models of CMOS ICs "
                    "(fixture, package, die), ngspice + scikit-rf.<br>MIT License, (c) 2026 Jeremy Hong."
                    "<br>GF180MCU device models: Apache-2.0, GlobalFoundries PDK Authors."
                    "<br>SKY130 device models: Apache-2.0, The SkyWater PDK Authors."
                    "<br><br>All built-in parameter values are assumptions until calibrated "
                    "with measurements; see the README.")
        box.exec()

    def closeEvent(self, ev):
        if self.thread is not None:
            self.worker.cancel = True
            self.thread.quit()
            self.thread.wait(3000)
        ev.accept()


ICON_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "icons")


def app_icon():
    """The pinz icon at every size shipped, so Qt picks a sharp one for each use
    (16 px title bar, 32-48 px taskbar, 256+ px dock and About box)."""
    icon = QtGui.QIcon()
    for n in (16, 24, 32, 48, 64, 128, 256, 512, 1024):
        p = os.path.join(ICON_DIR, f"pinz_{n}.png")
        if os.path.exists(p):
            icon.addFile(p, QtCore.QSize(n, n))
    return icon


def main():
    if sys.platform == "win32":
        # Own taskbar identity, so Windows shows the pinz icon rather than python.exe's.
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("hongselectronics.pinz")
        except (AttributeError, OSError):
            pass
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    app.setApplicationName("pinz")
    app.setWindowIcon(app_icon())
    w = MainWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
