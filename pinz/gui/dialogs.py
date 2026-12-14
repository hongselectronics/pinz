"""Dialogs: on-board coupons, verification standards, Monte Carlo tolerances, result
tables, and the live instrument window."""
import os
import time

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .. import instruments, measure, packages


def _file_row(parent, text, filt="Touchstone (*.s1p *.S1P)"):
    w = QtWidgets.QWidget()
    h = QtWidgets.QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    ed = QtWidgets.QLineEdit(text or "")
    b = QtWidgets.QPushButton("...")
    b.setFixedWidth(32)

    def pick():
        p, _ = QtWidgets.QFileDialog.getOpenFileName(parent, "Choose file", os.path.dirname(ed.text()), filt)
        if p:
            ed.setText(p)
    b.clicked.connect(pick)
    h.addWidget(ed, 1)
    h.addWidget(b)
    return w, ed


class CouponDialog(QtWidgets.QDialog):
    """On-board SOL coupons (measured at the SMA plane) and their definitions at the pad."""

    def __init__(self, parent, settings):
        super().__init__(parent)
        self.setWindowTitle("On-board coupons (second-tier calibration to the VDD pad)")
        c = settings.get("coupons", {})
        par = settings.get("coupon_parasitics", {})
        f = QtWidgets.QFormLayout(self)
        f.addRow(QtWidgets.QLabel("Coupon measurements at the SMA reference plane, and the standards' own "
                                  "parasitics at the pad\n(from a field solver or the coupon design; KAT-7b shows "
                                  "the error when they are left at 0)."))
        self.ed = {}
        for k in ("open", "short", "load"):
            w, e = _file_row(self, c.get(k, ""))
            self.ed[k] = e
            f.addRow(f"{k.capitalize()} coupon .s1p", w)
        self.par = {}
        for k, lab, default in (("c_open", "Open fringing C", 0.0), ("l_short", "Short inductance", 0.0),
                                ("r_load", "Load resistance", 50.0), ("l_load", "Load inductance", 0.0)):
            e = QtWidgets.QLineEdit(packages.eng(par.get(k, default)))
            self.par[k] = e
            f.addRow(lab, e)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self.result_settings = None

    def _ok(self):
        try:
            coup = {k: e.text().strip() for k, e in self.ed.items()}
            for k, p in coup.items():
                if not os.path.isfile(p):
                    raise ValueError(f"{k} coupon file not found: {p}")
            par = {k: packages.parse_eng(e.text()) for k, e in self.par.items()}
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Coupons", str(e))
            return
        self.result_settings = {"coupons": coup, "coupon_parasitics": par}
        self.accept()


class TableDialog(QtWidgets.QDialog):
    """Read-only table of dict rows with Save CSV."""

    def __init__(self, parent, title, rows, note=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.rows = rows
        v = QtWidgets.QVBoxLayout(self)
        if note:
            lab = QtWidgets.QLabel(note)
            lab.setWordWrap(True)
            v.addWidget(lab)
        keys = []
        for r in rows:
            keys += [k for k in r if k not in keys and k not in ("f", "ddb", "ddeg")]
        self.keys = keys
        t = QtWidgets.QTableWidget(len(rows), len(keys))
        t.setHorizontalHeaderLabels(keys)
        for i, r in enumerate(rows):
            for j, k in enumerate(keys):
                x = r.get(k, "")
                txt = f"{x:.5g}" if isinstance(x, float) else str(x)
                it = QtWidgets.QTableWidgetItem(txt)
                if k == "pass":
                    it.setBackground(QtGui.QColor(0, 158, 115, 90) if x else QtGui.QColor(213, 94, 0, 110))
                t.setItem(i, j, it)
        t.resizeColumnsToContents()
        v.addWidget(t)
        b = QtWidgets.QHBoxLayout()
        sv = QtWidgets.QPushButton("Save CSV...")
        sv.clicked.connect(self.save)
        cl = QtWidgets.QPushButton("Close")
        cl.clicked.connect(self.accept)
        b.addStretch(1)
        b.addWidget(sv)
        b.addWidget(cl)
        v.addLayout(b)
        self.resize(min(1400, 120 + 110 * len(keys)), min(700, 140 + 28 * len(rows)))

    def save(self):
        p, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save CSV", "results.csv", "CSV (*.csv)")
        if p:
            measure.write_rows(p, [{k: r.get(k) for k in self.keys} for r in self.rows])


class VerificationDialog(QtWidgets.QDialog):
    """Session verification gate (Test_Plan 6.1 step 5): measured standards vs ideal."""
    KINDS = ["load", "offset_short", "open"]

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Verification standards")
        v = QtWidgets.QVBoxLayout(self)
        v.addWidget(QtWidgets.QLabel("Standards measured at the SMA reference plane, NOT used in the calibration. "
                                     "Limits: Test_Plan TP-1 proposal (+-0.05 dB, +-0.5 deg)."))
        self.t = QtWidgets.QTableWidget(3, 5)
        self.t.setHorizontalHeaderLabels(["File (.s1p)", "Type", "Value (ohm) / delay (ps)", "Limit dB", "Limit deg"])
        defaults = [("load", "10"), ("load", "25"), ("offset_short", "30")]
        for i, (k, val) in enumerate(defaults):
            self._row(i, k, val)
        self.t.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        for j in range(1, 5):
            self.t.horizontalHeader().setSectionResizeMode(j, QtWidgets.QHeaderView.ResizeToContents)
        v.addWidget(self.t)
        h = QtWidgets.QHBoxLayout()
        for txt, fn in (("Add row", self.add), ("Browse file for row...", self.browse), ("Check", self.check)):
            b = QtWidgets.QPushButton(txt)
            b.clicked.connect(fn)
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)
        self.resize(900, 300)

    def _row(self, i, kind, val):
        self.t.setItem(i, 0, QtWidgets.QTableWidgetItem(""))
        cb = QtWidgets.QComboBox()
        cb.addItems(self.KINDS)
        cb.setCurrentText(kind)
        self.t.setCellWidget(i, 1, cb)
        for j, x in ((2, val), (3, "0.05"), (4, "0.5")):
            self.t.setItem(i, j, QtWidgets.QTableWidgetItem(x))

    def add(self):
        n = self.t.rowCount()
        self.t.setRowCount(n + 1)
        self._row(n, "load", "50")

    def browse(self):
        r = max(self.t.currentRow(), 0)
        p, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Measured standard", "", "Touchstone (*.s1p *.S1P)")
        if p:
            self.t.setItem(r, 0, QtWidgets.QTableWidgetItem(p))

    def check(self):
        rows = []
        for i in range(self.t.rowCount()):
            path = (self.t.item(i, 0).text() if self.t.item(i, 0) else "").strip()
            if not path:
                continue
            kind = self.t.cellWidget(i, 1).currentText()
            try:
                val = float(self.t.item(i, 2).text())
                ldb, ldeg = float(self.t.item(i, 3).text()), float(self.t.item(i, 4).text())
                kw = {"delay_ps": val} if kind == "offset_short" else {}
                r = measure.verify(path, kind, val if kind == "load" else None, ldb, ldeg, **kw)
            except Exception as e:                                # noqa: BLE001
                r = {"file": os.path.basename(path), "kind": kind, "error": str(e), "pass": False}
            rows.append(r)
        if rows:
            TableDialog(self, "Verification result", rows,
                        "pass = worst |deviation| within both limits across the whole band").exec()


class ToleranceDialog(QtWidgets.QDialog):
    def __init__(self, parent, tol, n):
        super().__init__(parent)
        self.setWindowTitle("Monte Carlo tolerances (uniform, +- fraction of nominal)")
        f = QtWidgets.QFormLayout(self)
        lab = QtWidgets.QLabel("Each value is drawn uniformly within +- this fraction of its nominal value\n"
                               "(0.30 = +-30 %). Every VDD and VSS pin's R, L and C is drawn separately.\n"
                               "These widths are guesses until TP-2 gives device-to-device spread.")
        lab.setWordWrap(True)
        f.addRow(lab)
        self.ed = {}
        for k, v in tol.items():
            e = QtWidgets.QDoubleSpinBox(decimals=3, minimum=0, maximum=0.95, singleStep=0.05)
            e.setValue(v)
            self.ed[k] = e
            f.addRow(k, e)
        self.n = QtWidgets.QSpinBox(minimum=10, maximum=5000)
        self.n.setValue(n)
        f.addRow("Draws", self.n)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        return {k: e.value() for k, e in self.ed.items()}, self.n.value()


class InstrumentDialog(QtWidgets.QDialog):
    """Connect to a VNA, preview sweeps, and acquire test-plan-named files."""
    preview = QtCore.Signal(object, object, str)      # f, z (SMA plane), label
    acquired = QtCore.Signal(list)

    def __init__(self, win):
        super().__init__(win)
        self.win, self.vna, self.js = win, None, None
        self.setWindowTitle("Instruments")
        self.setModal(False)
        f = QtWidgets.QFormLayout(self)
        note = QtWidgets.QLabel("pinz never switches the DC supply, and by default never changes VNA settings: "
                                "the frequency list must stay the one used at calibration (Test_Plan 6.1). "
                                "Drivers follow the vendors' documented SCPI; check them on the bench first.")
        note.setWordWrap(True)
        f.addRow(note)
        self.cb = QtWidgets.QComboBox()
        self.cb.addItems(list(instruments.BACKENDS))
        self.cb.currentTextChanged.connect(self._backend)
        self.host = QtWidgets.QLineEdit("127.0.0.1")
        self.port = QtWidgets.QSpinBox(minimum=0, maximum=65535)
        f.addRow("Instrument", self.cb)
        f.addRow("Host", self.host)
        f.addRow("Port", self.port)
        hb = QtWidgets.QHBoxLayout()
        self.bc = QtWidgets.QPushButton("Connect")
        self.bc.clicked.connect(self.connect_)
        self.bs = QtWidgets.QPushButton("Single sweep (preview)")
        self.bs.clicked.connect(self.single)
        self.ck_cont = QtWidgets.QCheckBox("repeat every 2 s")
        self.ck_cont.toggled.connect(self._cont)
        hb.addWidget(self.bc)
        hb.addWidget(self.bs)
        hb.addWidget(self.ck_cont)
        f.addRow(hb)
        self.lbl = QtWidgets.QLabel("not connected")
        self.lbl.setWordWrap(True)
        f.addRow(self.lbl)
        self.dev = QtWidgets.QLineEdit("HC00-TI-L01-001")
        self.board = QtWidgets.QLineEdit("B01")
        self.state = QtWidgets.QLineEdit("00")
        self.vdd = QtWidgets.QLineEdit("5")
        self.nsw = QtWidgets.QSpinBox(minimum=1, maximum=100)
        self.nsw.setValue(5)
        f.addRow("Device ID", self.dev)
        f.addRow("Board ID", self.board)
        f.addRow("Input state", self.state)
        f.addRow("V_DD (V, set on your supply)", self.vdd)
        f.addRow("Sweeps", self.nsw)
        self.ck_js = QtWidgets.QCheckBox("Read I_DDQ from a Joulescope JS220 (10 s mean)")
        f.addRow(self.ck_js)
        ow, self.out = _file_row(self, os.path.join(win.outdir, "acquired"))
        f.addRow("Save to folder", ow)
        ha = QtWidgets.QHBoxLayout()
        self.ba = QtWidgets.QPushButton("Acquire and save")
        self.ba.clicked.connect(self.acquire)
        self.bset = QtWidgets.QPushButton("Apply project sweep settings (before cal only)...")
        self.bset.clicked.connect(self.apply_settings)
        ha.addWidget(self.ba)
        ha.addWidget(self.bset)
        f.addRow(ha)
        self.timer = QtCore.QTimer(self, interval=2000)
        self.timer.timeout.connect(self.single)
        self._backend(self.cb.currentText())

    def _backend(self, name):
        self.port.setValue(instruments.BACKENDS[name].default_port)
        self.host.setEnabled(name != "Simulator")
        self.port.setEnabled(name != "Simulator")

    def connect_(self):
        if self.vna:
            self.vna.close()
            self.vna = None
            self.bc.setText("Connect")
            self.lbl.setText("not connected")
            return
        name = self.cb.currentText()
        try:
            if name == "Simulator":
                self.vna = instruments.Simulator(self.win.project)
            else:
                self.vna = instruments.BACKENDS[name](self.host.text(), self.port.value())
            st = self.vna.settings()
            exp = self._expected()
            bad = instruments.check_settings(st, exp)
            self.lbl.setText(f"{self.vna.idn()}<br>settings: " + ", ".join(f"{k}={v}" for k, v in st.items())
                             + ("<br><b style='color:#D55E00'>Differs from the project sweep: " + "; ".join(bad)
                                + "</b>" if bad else "<br>matches the project sweep"))
            self.bc.setText("Disconnect")
        except Exception as e:                                    # noqa: BLE001
            self.vna = None
            QtWidgets.QMessageBox.warning(self, "Connect", f"{name}: {e}")

    def _expected(self):
        p = self.win.project.values()
        return {"start": p["f_start"], "stop": p["f_stop"], "points": int(p["n_points"])}

    def single(self):
        if not self.vna:
            return
        try:
            f, g = self.vna.sweep()
        except Exception as e:                                    # noqa: BLE001
            self.ck_cont.setChecked(False)
            QtWidgets.QMessageBox.warning(self, "Sweep", str(e))
            return
        from .. import fixture
        self.preview.emit(f, fixture.gamma_to_z(g), f"LIVE {self.vna.name} {time.strftime('%H:%M:%S')}")

    def _cont(self, on):
        self.timer.start() if on else self.timer.stop()

    def apply_settings(self):
        if not self.vna:
            return
        p = self.win.project.values()
        if QtWidgets.QMessageBox.question(
                self, "Apply settings",
                f"Set {self.vna.name} to {p['f_start']:g}-{p['f_stop']:g} Hz, {int(p['n_points'])} points, "
                "1 kHz IF BW, -20 dBm?\n\nDo this only BEFORE calibrating: it invalidates an existing "
                "calibration.") != QtWidgets.QMessageBox.Yes:
            return
        self.vna.apply_settings(p["f_start"], p["f_stop"], int(p["n_points"]), 1e3, -20.0, log=True)
        self.connect_()
        self.connect_()

    def acquire(self):
        if not self.vna:
            QtWidgets.QMessageBox.information(self, "Acquire", "Connect first.")
            return
        try:
            meta = {"device_id": self.dev.text().strip(), "board": self.board.text().strip(),
                    "state": self.state.text().strip(), "vdd": float(self.vdd.text())}
            if self.ck_js.isChecked() and self.js is None:
                self.js = instruments.JS220()
            from .. import provenance
            paths = instruments.acquire(self.vna, meta, self.out.text(), self.nsw.value(),
                                        expected=self._expected(), js=self.js if self.ck_js.isChecked() else None,
                                        stamp=provenance.stamp(self.win.project))
        except Exception as e:                                    # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "Acquire", str(e))
            return
        self.win.log(f"acquired {len(paths)} sweeps -> {self.out.text()}")
        self.acquired.emit(paths)

    def closeEvent(self, ev):
        self.timer.stop()
        if self.vna:
            self.vna.close()
            self.vna = None
        if self.js:
            self.js.close()
            self.js = None
        ev.accept()


class CustomModelDialog(QtWidgets.QDialog):
    """Point pinz at your own SPICE model files (a foundry PDK, vendor models)."""
    FIELDS = [("name", "Name", "my PDK"), ("nmos", "NMOS model", "nfet"), ("pmos", "PMOS model", "pfet"),
              ("d_nw", "n-well/p-sub diode", "dnw"), ("d_np", "n+/p diode (clamp)", "dnp"),
              ("d_pn", "p+/n diode (clamp)", "dpn"), ("l", "Channel length (m)", "0.5u"),
              ("w_max", "Max finger width (m), 0 = none", "0"), ("vdd_max", "Highest V_DD allowed (V)", "5.5")]

    def __init__(self, parent, cfg):
        super().__init__(parent)
        self.setWindowTitle("Custom device models")
        from .. import netlists, packages
        self._eng, self._parse = packages.eng, packages.parse_eng
        cfg = dict(cfg or {})
        f = QtWidgets.QFormLayout(self)
        self.dir = QtWidgets.QLineEdit(str(cfg.get("model_dir", "")))
        b = QtWidgets.QPushButton("Browse...")
        b.clicked.connect(self._browse)
        h = QtWidgets.QHBoxLayout()
        h.addWidget(self.dir, 1)
        h.addWidget(b)
        f.addRow("Model folder", h)
        self.inc = QtWidgets.QLineEdit(" ".join(cfg.get("includes", [])))
        self.inc.setToolTip("files to .include, space separated, relative to the folder")
        f.addRow(".include files", self.inc)
        self.libs = QtWidgets.QLineEdit("; ".join(f"{a} {c}" for a, c in cfg.get("libs", [])))
        self.libs.setToolTip("'.lib file corner' pairs separated by ';', e.g. models.lib tt; models.lib diode_tt")
        f.addRow(".lib file corner", self.libs)
        self.ed = {}
        for k, lab, ph in self.FIELDS:
            v = cfg.get(k, "")
            e = QtWidgets.QLineEdit(v if isinstance(v, str) else self._eng(v))
            e.setPlaceholderText(ph)
            self.ed[k] = e
            f.addRow(lab, e)
        self.pj = QtWidgets.QCheckBox("Diodes take area and perimeter (pj=)")
        self.pj.setChecked(bool(cfg.get("diode_pj", False)))
        f.addRow(self.pj)
        bx = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bg = bx.addButton("Fill with bundled GF180 (example)", QtWidgets.QDialogButtonBox.ResetRole)
        bg.clicked.connect(lambda: self._fill(netlists.gf180_as_custom()))
        bx.accepted.connect(self.accept)
        bx.rejected.connect(self.reject)
        f.addRow(bx)
        self.result_cfg = None

    def _browse(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Model folder", self.dir.text())
        if d:
            self.dir.setText(d)

    def _fill(self, cfg):
        self.dir.setText(cfg["model_dir"])
        self.inc.setText(" ".join(cfg["includes"]))
        self.libs.setText("; ".join(f"{a} {c}" for a, c in cfg["libs"]))
        for k, e in self.ed.items():
            v = cfg.get(k, "")
            e.setText(v if isinstance(v, str) else self._eng(v))
        self.pj.setChecked(bool(cfg.get("diode_pj")))

    def accept(self):
        try:
            cfg = {"model_dir": self.dir.text().strip(), "includes": self.inc.text().split(),
                   "libs": [x.split() for x in self.libs.text().split(";") if x.strip()],
                   "diode_pj": self.pj.isChecked()}
            for k, e in self.ed.items():
                t = e.text().strip()
                cfg[k] = (self._parse(t) if t else 0.0) if k in ("l", "w_max", "vdd_max") else t
            if not os.path.isdir(cfg["model_dir"]):
                raise ValueError("the model folder does not exist")
            if any(len(x) != 2 for x in cfg["libs"]):
                raise ValueError(".lib entries must be 'file corner'")
            for k in ("nmos", "pmos", "d_nw", "d_np", "d_pn"):
                if not cfg[k]:
                    raise ValueError(f"{k} model name is empty")
            if cfg["l"] <= 0:
                raise ValueError("channel length must be > 0")
        except ValueError as ex:
            QtWidgets.QMessageBox.warning(self, "Custom models", str(ex))
            return
        self.result_cfg = cfg
        super().accept()
