"""Side panels: markers, measured data (groups, comparison, batch fit), parameter slider."""
import glob
import os

import numpy as np
from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Qt

from .. import fit, measure, packages, params
from .plots import MARKER_COLORS, series_rcl


# ------------------------------------------------------------------ markers --
class MarkerPanel(QtWidgets.QWidget):
    changed = QtCore.Signal()
    COLS = ["", "f", "|Z| (ohm)", "phase (deg)", "R (ohm)", "X (ohm)", "C or L"]

    def __init__(self):
        super().__init__()
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        h = QtWidgets.QHBoxLayout()
        h.addWidget(QtWidgets.QLabel("Markers on"))
        self.cb = QtWidgets.QComboBox()
        self.cb.setToolTip("the trace the markers read; click a plot to place M1-M4 (no zoom/pan tool active)")
        self.cb.currentTextChanged.connect(lambda *_: self.changed.emit())
        h.addWidget(self.cb, 1)
        v.addLayout(h)
        self.t = QtWidgets.QTableWidget(0, len(self.COLS))
        self.t.setHorizontalHeaderLabels(self.COLS)
        self.t.verticalHeader().setVisible(False)
        self.t.setMaximumHeight(150)
        v.addWidget(self.t)
        h2 = QtWidgets.QHBoxLayout()
        b1 = QtWidgets.QPushButton("Snap to resonances")
        b1.clicked.connect(self.snap)
        b2 = QtWidgets.QPushButton("Clear")
        b2.clicked.connect(self.clear)
        h2.addWidget(b1)
        h2.addWidget(b2)
        v.addLayout(h2)
        self.freqs = []
        self.curves = {}

    def set_traces(self, curves):
        self.curves = {c["label"]: c for c in curves}
        cur = self.cb.currentText()
        self.cb.blockSignals(True)
        self.cb.clear()
        self.cb.addItems(list(self.curves))
        if cur in self.curves:
            self.cb.setCurrentText(cur)
        self.cb.blockSignals(False)

    def add(self, f):
        if len(self.freqs) >= 4:
            self.freqs.pop(0)
        self.freqs.append(f)
        self.changed.emit()

    def clear(self):
        self.freqs = []
        self.changed.emit()

    def snap(self):
        c = self.curves.get(self.cb.currentText())
        if c is None:
            return
        res = fit.main_resonances(c["f"], c["z"])
        self.freqs = [r["f"] for r in res]
        self.changed.emit()

    def markers(self):
        c = self.curves.get(self.cb.currentText())
        if c is None:
            return []
        f, z = np.asarray(c["f"]), np.asarray(c["z"])
        out = []
        for i, fm in enumerate(self.freqs):
            if not f.min() <= fm <= f.max():
                continue
            lf = np.log(fm)
            zm = np.interp(lf, np.log(f), z.real) + 1j * np.interp(lf, np.log(f), z.imag)
            out.append({"f": fm, "z": zm, "name": f"M{i + 1}", "color": MARKER_COLORS[i % 4]})
        self._table(out)
        return out

    def _table(self, mk):
        rows = list(mk)
        if len(mk) >= 2:
            rows.append({"name": "M2-M1", "f": mk[1]["f"] - mk[0]["f"], "z": mk[1]["z"] - mk[0]["z"], "delta": True})
        self.t.setRowCount(len(rows))
        for i, m in enumerate(rows):
            z = m["z"]
            if m.get("delta"):
                cells = [m["name"], packages.eng(m["f"], "Hz"), f"{abs(mk[1]['z']) - abs(mk[0]['z']):+.4g}",
                         f"{np.degrees(np.angle(mk[1]['z']) - np.angle(mk[0]['z'])):+.3g}",
                         f"{z.real:+.4g}", f"{z.imag:+.4g}", ""]
            else:
                r, c, ll = series_rcl(np.array([m["f"]]), np.array([z]))
                cl = packages.eng(c[0], "F") if np.isfinite(c[0]) else packages.eng(ll[0], "H")
                cells = [m["name"], packages.eng(m["f"], "Hz"), f"{abs(z):.4g}", f"{np.degrees(np.angle(z)):.3g}",
                         f"{z.real:.4g}", f"{z.imag:.4g}", cl]
            for j, txt in enumerate(cells):
                self.t.setItem(i, j, QtWidgets.QTableWidgetItem(txt))
        self.t.resizeColumnsToContents()


# --------------------------------------------------------------- data panel --
class DataPanel(QtWidgets.QWidget):
    """Measured files: load many, group by the test-plan name, show group means with
    device-level spread, compare two groups, batch-fit everything."""
    changed = QtCore.Signal()
    compare_requested = QtCore.Signal()
    batch_requested = QtCore.Signal()

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.records = []
        self.groups = {}
        self.sigma_fn = None
        self.sigma_path = ""
        v = QtWidgets.QVBoxLayout(self)
        h = QtWidgets.QHBoxLayout()
        for txt, fn in (("Add files...", self.add_files), ("Add folder...", self.add_folder), ("Clear", self.clear)):
            b = QtWidgets.QPushButton(txt)
            b.clicked.connect(fn)
            h.addWidget(b)
        v.addLayout(h)
        h = QtWidgets.QHBoxLayout()
        h.addWidget(QtWidgets.QLabel("Group by"))
        self.cb_key = QtWidgets.QComboBox()
        self.cb_key.addItems(["family, mfr, state, V_DD", "family, mfr, lot, state, V_DD", "device", "state, V_DD"])
        self.cb_key.currentIndexChanged.connect(self.regroup)
        h.addWidget(self.cb_key, 1)
        v.addLayout(h)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Group / file", "devices", "sweeps"])
        self.tree.itemChanged.connect(lambda *_: self.changed.emit())
        v.addWidget(self.tree, 1)
        self.ck_band = QtWidgets.QCheckBox("Show +-2 sigma measurement band on shown traces")
        self.ck_band.toggled.connect(lambda *_: self.changed.emit())
        v.addWidget(self.ck_band)
        hu = QtWidgets.QHBoxLayout()
        bu = QtWidgets.QPushButton("Load uncertainty (TP-1) CSV...")
        bu.clicked.connect(self.load_unc)
        hu.addWidget(bu)
        self.lbl_unc = QtWidgets.QLabel("sigma: ACM2509/S5085 spec placeholder")
        self.lbl_unc.setWordWrap(True)
        hu.addWidget(self.lbl_unc, 1)
        v.addLayout(hu)
        g = QtWidgets.QGroupBox("Compare two groups")
        fl = QtWidgets.QFormLayout(g)
        self.cb_a, self.cb_b = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        self.k = QtWidgets.QDoubleSpinBox(minimum=0.5, maximum=6, singleStep=0.5)
        self.k.setValue(2.0)
        fl.addRow("A (reference)", self.cb_a)
        fl.addRow("B", self.cb_b)
        fl.addRow("Band (k sigma)", self.k)
        bc = QtWidgets.QPushButton("Compare B vs A")
        bc.clicked.connect(self.compare_requested.emit)
        fl.addRow(bc)
        self.lbl_cmp = QtWidgets.QLabel("")
        self.lbl_cmp.setWordWrap(True)
        fl.addRow(self.lbl_cmp)
        v.addWidget(g)
        bb = QtWidgets.QPushButton("Batch-fit all loaded files (1st order)...")
        bb.clicked.connect(self.batch_requested.emit)
        v.addWidget(bb)

    # ---- loading ----------------------------------------------------------
    def add_files(self):
        ps_, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Measured files", self.win.settings.value("lastdir", ""),
                                                        "Touchstone (*.s1p *.s2p *.S1P *.S2P)")
        self._add(ps_)

    def add_folder(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Folder with .s1p files", self.win.settings.value("lastdir", ""))
        if d:
            fs = sorted(glob.glob(os.path.join(d, "**", "*.s1p"), recursive=True)
                        + glob.glob(os.path.join(d, "**", "*.S1P"), recursive=True))
            self._add(fs)

    def add_paths(self, paths):
        self._add(paths)

    def _add(self, paths):
        if not paths:
            return
        self.win.settings.setValue("lastdir", os.path.dirname(paths[0]))
        grid = self.records[0].f if self.records else None
        recs, probs = measure.load(paths, grid)
        self.records += recs
        for p, msg in probs:
            self.win.log(f"skipped {os.path.basename(p)}: {msg}")
        self.win.log(f"loaded {len(recs)} files ({sum(r.meta.get('ok', False) for r in recs)} with test-plan names)")
        self.regroup()

    def clear(self):
        self.records, self.groups = [], {}
        self.regroup()

    def load_unc(self):
        p, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Uncertainty CSV (f_Hz + sigma_gamma or sigma_absz_pct)",
                                                     "", "CSV (*.csv)")
        if p:
            try:
                self.sigma_fn = measure.load_uncertainty(p)
                self.sigma_path = p
                self.lbl_unc.setText(f"sigma: {os.path.basename(p)}")
                self.win.project.settings["uncertainty_file"] = p
                self.changed.emit()
            except Exception as e:                                # noqa: BLE001
                QtWidgets.QMessageBox.warning(self, "Uncertainty", str(e))

    # ---- grouping ---------------------------------------------------------
    KEYS = [("family", "mfr", "state", "vdd"), ("family", "mfr", "lot", "state", "vdd"), ("device_id",),
            ("state", "vdd")]

    def regroup(self):
        self.groups = measure.group(self.records, self.KEYS[self.cb_key.currentIndex()])
        self.tree.blockSignals(True)
        self.tree.clear()
        names = []
        for k, recs in sorted(self.groups.items(), key=lambda kv: str(kv[0])):
            name = self.group_name(k)
            names.append(name)
            n_dev = len(measure.device_means(recs))
            gi = QtWidgets.QTreeWidgetItem([name, str(n_dev), str(len(recs))])
            gi.setFlags(gi.flags() | Qt.ItemIsUserCheckable)
            gi.setCheckState(0, Qt.Unchecked)
            gi.setData(0, Qt.UserRole, ("group", k))
            for i, r in enumerate(recs):
                ci = QtWidgets.QTreeWidgetItem([r.label, "", ""])
                ci.setFlags(ci.flags() | Qt.ItemIsUserCheckable)
                ci.setCheckState(0, Qt.Unchecked)
                ci.setData(0, Qt.UserRole, ("file", k, i))
                gi.addChild(ci)
            self.tree.addTopLevelItem(gi)
        self.tree.resizeColumnToContents(0)
        self.tree.blockSignals(False)
        for cb in (self.cb_a, self.cb_b):
            cur = cb.currentText()
            cb.clear()
            cb.addItems(names)
            if cur in names:
                cb.setCurrentText(cur)
        if len(names) > 1 and self.cb_b.currentIndex() == 0:
            self.cb_b.setCurrentIndex(1)
        self.changed.emit()

    @staticmethod
    def group_name(k):
        return " ".join("-" if x is None else (f"{x:g}V" if isinstance(x, float) else str(x)) for x in k)

    def group_by_name(self, name):
        for k, recs in self.groups.items():
            if self.group_name(k) == name:
                return recs
        return None

    def shown(self):
        """[(kind, label, payload)]: ('group', name, summary) and ('file', label, Record)."""
        out = []
        for i in range(self.tree.topLevelItemCount()):
            gi = self.tree.topLevelItem(i)
            _, k = gi.data(0, Qt.UserRole)
            recs = self.groups[k]
            if gi.checkState(0) == Qt.Checked:
                out.append(("group", gi.text(0), measure.summary(recs)))
            for j in range(gi.childCount()):
                ci = gi.child(j)
                if ci.checkState(0) == Qt.Checked:
                    out.append(("file", ci.text(0), recs[ci.data(0, Qt.UserRole)[2]]))
        return out

    def check_all_groups(self):
        self.tree.blockSignals(True)
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setCheckState(0, Qt.Checked)
        self.tree.blockSignals(False)
        self.changed.emit()


# ------------------------------------------------------------ slider panel --
class SliderPanel(QtWidgets.QGroupBox):
    """Scrub one parameter live, or draw a family of curves across its range."""
    changed = QtCore.Signal()
    PIN_L = "pin L (all VDD/VSS pins)"

    def __init__(self, win):
        super().__init__("Parameter slider")
        self.win = win
        f = QtWidgets.QFormLayout(self)
        self.cb = QtWidgets.QComboBox()
        self.cb.addItems([self.PIN_L] + [k for k, p in params.P.items()
                                         if p.group in ("fixture", "die1", "die2") and p.unit not in ("-",)])
        self.cb.setCurrentText("c_die")
        self.cb.currentTextChanged.connect(self._reset_base)
        self.rng = QtWidgets.QSpinBox(minimum=5, maximum=90, suffix=" %")
        self.rng.setValue(50)
        self.sl = QtWidgets.QSlider(Qt.Horizontal)
        self.sl.setRange(-100, 100)
        self.sl.sliderPressed.connect(self._press)
        self.sl.valueChanged.connect(self._move)
        self.sl.sliderReleased.connect(self._release)
        self.lbl = QtWidgets.QLabel("")
        h = QtWidgets.QHBoxLayout()
        bf = QtWidgets.QPushButton("Draw family (5)")
        bf.clicked.connect(self.family)
        bc = QtWidgets.QPushButton("Clear family")
        bc.clicked.connect(self.clear_family)
        h.addWidget(bf)
        h.addWidget(bc)
        f.addRow("Parameter", self.cb)
        f.addRow("Range", self.rng)
        f.addRow(self.sl)
        f.addRow(self.lbl)
        f.addRow(h)
        self.base = None
        self.family_curves = []

    def _value(self):
        pr = self.win.project
        if self.cb.currentText() == self.PIN_L:
            m = pr.pinmap()
            return pr.package.pin(m["vdd"][0]).l
        return pr.values()[self.cb.currentText()]

    def _reset_base(self, *_):
        self.base = None
        self.sl.blockSignals(True)
        self.sl.setValue(0)
        self.sl.blockSignals(False)
        self.lbl.setText("")

    def _press(self):
        self.win.snapshot()
        self.base = self._snapshot_base()

    def _snapshot_base(self):
        pr = self.win.project
        if self.cb.currentText() == self.PIN_L:
            m = pr.pinmap()
            return {q: pr.package.pin(q) for q in list(m["vdd"]) + list(m["vss"])}
        return pr.values()[self.cb.currentText()]

    def _apply(self, scale, base, pr=None):
        pr = pr or self.win.project
        if self.cb.currentText() == self.PIN_L:
            for q, x in base.items():
                pr.package.pins[q] = packages.RLC(x.r, x.l * scale, x.c)
        else:
            pr.set(self.cb.currentText(), base * scale)

    def _move(self, v):
        if self.base is None:
            self.win.snapshot()
            self.base = self._snapshot_base()
        s = 1 + self.rng.value() / 100 * v / 100
        self._apply(s, self.base)
        name = self.cb.currentText()
        self.lbl.setText(f"{name} x {s:.3f}" + ("" if name == self.PIN_L else
                                                  f" = {packages.eng(self.win.project.values()[name], params.P[name].unit)}"))
        self.changed.emit()

    def _release(self):
        self.win.refresh_tables()

    def family(self):
        from ..project import Project
        base_pr = self.win.project
        base = self._snapshot_base()
        self.family_curves = []
        for s in np.linspace(1 - self.rng.value() / 100, 1 + self.rng.value() / 100, 5):
            q = Project.from_dict(base_pr.to_dict())
            self._apply(s, base, q)
            self.family_curves.append((f"{self.cb.currentText()} x {s:.2f}", q))
        self.changed.emit()

    def clear_family(self):
        self.family_curves = []
        self.changed.emit()
