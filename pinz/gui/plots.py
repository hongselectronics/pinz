"""Plot panel: views (|Z| / Smith / series R, C, L / G, B / comparison), bands,
VNA-style markers. Everything is drawn from plain dicts handed in by the window."""
import numpy as np
from PySide6 import QtCore, QtWidgets

import matplotlib
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure

from .. import fixture
from .. import plotstyle as ps

MODES = ["|Z|, phase, |S11|", "Smith chart", "Series R, C, L", "Admittance G, B", "Compare A vs B"]
MARKER_COLORS = ["#D55E00", "#009E73", "#CC79A7", "#E69F00"]


def series_rcl(f, z):
    """Series equivalent: R = Re Z; C = -1/(w X) where X < 0; L = X / w where X > 0."""
    w = 2 * np.pi * np.asarray(f)
    x = np.imag(z)
    c = np.where(x < 0, -1 / (w * np.where(x < 0, x, -1)), np.nan)
    ll = np.where(x > 0, x / w, np.nan)
    return np.real(z), c, ll


class Toolbar(NavigationToolbar2QT):
    """matplotlib toolbar whose Save button uses the white, print-ready export."""

    def __init__(self, canvas, panel):
        super().__init__(canvas, panel)
        self._panel = panel

    def save_figure(self, *args):
        if self._panel.export_hook is not None:
            return self._panel.export_hook()
        return super().save_figure(*args)


class PlotPanel(QtWidgets.QWidget):
    RC = {"font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "legend.fontsize": 7,
          "xtick.labelsize": 7, "ytick.labelsize": 7}
    marker_clicked = QtCore.Signal(float)          # frequency of a click (no toolbar mode active)

    def __init__(self, parent=None):
        super().__init__(parent)
        ps.apply()
        self.fig = Figure(figsize=(7, 6), dpi=100, constrained_layout=True)
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.lay = QtWidgets.QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.export_hook = None
        self.toolbar = Toolbar(self.canvas, self)
        self.lay.addWidget(self.toolbar)
        self.lay.addWidget(self.canvas)
        self.theme, self.grid, self.minor = None, True, True
        self.legend_pos = "bottom"
        self.mode = MODES[0]
        self.ax = []
        self.canvas.mpl_connect("button_press_event", self._click)

    def rebuild_toolbar(self):
        old = self.toolbar
        self.toolbar = Toolbar(self.canvas, self)
        self.lay.replaceWidget(old, self.toolbar)
        old.deleteLater()

    def _click(self, ev):
        if ev.button != 1 or ev.inaxes is None or ev.xdata is None or self.toolbar.mode != "":
            return
        if self.mode in (MODES[1],):            # Smith: no frequency axis
            return
        self.marker_clicked.emit(float(ev.xdata))

    # ---- drawing ----------------------------------------------------------
    def _grid(self, axes, t):
        for a in axes:
            a.set_axisbelow(True)
            if self.grid:
                a.grid(True, which="major", color=t["grid"], lw=0.6)
                if self.minor:
                    a.minorticks_on()
                    a.grid(True, which="minor", color=t["grid_minor"], lw=0.4)
                else:
                    a.grid(False, which="minor")
            else:
                a.grid(False, which="both")

    def draw(self, curves, title="", bands=(), markers=(), compare=None):
        """curves: dicts f, z, label, color, ls, lw, alpha. bands: dicts f, lo, hi (|Z|),
        color, label. markers: dicts f, z, name, color (values on the active trace).
        compare: dict from measure.compare plus labels a, b."""
        t = self.theme
        rc = dict(self.RC, **{"text.color": t["fg"], "axes.labelcolor": t["fg"], "axes.edgecolor": t["fg"],
                              "xtick.color": t["fg"], "ytick.color": t["fg"], "axes.facecolor": t["ax"],
                              "figure.facecolor": t["fig"], "savefig.facecolor": t["fig"],
                              "legend.labelcolor": t["fg"]})
        with matplotlib.rc_context(rc):
            self.fig.clear()
            # No set_dpi here: on HiDPI/Retina screens the Qt backend scales the figure
            # dpi by the device pixel ratio (100 -> 200 at 2x); resetting it drew the plot
            # at half size into a 2x buffer (test_hidpi_plot_fills_canvas). dpi=100 in the
            # constructor covers the 200-dpi matplotlibrc case.
            self.fig.set_facecolor(t["fig"])
            m = self.mode
            if m == MODES[0]:
                self._draw_z(curves, bands, markers)
            elif m == MODES[1]:
                self._draw_smith(curves, markers, t)
            elif m == MODES[2]:
                self._draw_rcl(curves, markers)
            elif m == MODES[3]:
                self._draw_gb(curves, markers)
            else:
                self._draw_compare(compare, t)
            if m != MODES[1]:
                self._grid(self.ax, t)
            if self.ax:
                self.ax[0].set_title(title)
                self._legend()
            if len(self.ax) > 1:
                self.fig.align_ylabels(self.ax)
        self.canvas.draw_idle()

    LEGEND_POS = {"bottom": "Below the plot", "right": "Right of the plot", "inside": "Inside the plot",
                  "off": "Hidden"}

    def _legend(self):
        """Legend placement (View > Legend). 'bottom' (default) puts one figure-level legend
        under the frequency axis, as many columns as fit the width, so it costs a line or two
        of height instead of a column of width. If it would take more than a quarter of the
        height (many traces in a small pane), it goes inside the top panel instead."""
        h, labels = [], []
        for a in self.ax:          # every panel's labelled artists, each label once
            for hh, ll in zip(*a.get_legend_handles_labels()):
                if ll not in labels:
                    h.append(hh)
                    labels.append(ll)
        pos = self.legend_pos
        if not h or pos == "off":
            return
        if pos == "inside":
            self.ax[0].legend(h, labels, loc="best", framealpha=0.85)
        elif pos == "right":
            self.ax[0].legend(h, labels, loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0)
        else:
            fs = self.RC["legend.fontsize"]
            short = [x if len(x) <= 40 else x[:38] + "\u2026" for x in labels]
            # entry width in points: ~0.55 em per character + handle and padding
            w_pt = self.fig.get_figwidth() * 72 * 0.96
            entry = max(len(x) for x in short) * 0.55 * fs + 34
            ncols = int(max(1, min(len(short), w_pt // entry)))
            rows = -(-len(short) // ncols)
            if rows * (fs * 1.6) + 12 > 0.25 * self.fig.get_figheight() * 72:
                # too tall to sit under the plot without squeezing it: keep the plot size
                self.ax[0].legend(h, short, loc="best", framealpha=0.85)
                return
            self.fig.legend(h, short, loc="outside lower center", ncols=ncols, frameon=False,
                            columnspacing=1.2, handlelength=1.8)

    def _kw(self, c):
        return dict(color=c.get("color"), ls=c.get("ls", "-"), lw=c.get("lw", 1.2), alpha=c.get("alpha", 1.0),
                    label=c["label"])

    def _freq_axes(self, n, ratios):
        self.ax = list(np.atleast_1d(self.fig.subplots(n, 1, sharex=True, gridspec_kw={"height_ratios": ratios})))
        ps.hz_axis(self.ax[-1])
        self.ax[-1].set_xlabel("Frequency")
        for a in self.ax:
            a.margins(x=0)

    def _markers(self, axes_vals, markers):
        """axes_vals: [(axes, fn(z, f) -> y)] ; markers: dicts f, z, name, color."""
        for mk in markers:
            for a, fn in axes_vals:
                a.axvline(mk["f"], color=mk["color"], lw=0.8, ls="--")
                y = fn(np.array([mk["z"]]), np.array([mk["f"]]))[0]
                if np.isfinite(y):
                    a.plot([mk["f"]], [y], marker="v", ms=6, color=mk["color"], ls="none")
            axes_vals[0][0].annotate(mk["name"], (mk["f"], 1.0), xycoords=("data", "axes fraction"),
                                     xytext=(2, -10), textcoords="offset points", color=mk["color"], fontsize=7)

    def _draw_z(self, curves, bands, markers):
        self._freq_axes(3, [2, 1.2, 1])
        a0, a1, a2 = self.ax
        for b in bands:
            a0.fill_between(b["f"], b["lo"], b["hi"], color=b.get("color"), alpha=b.get("alpha", 0.18), lw=0,
                            label=b.get("label"))
        for c in curves:
            kw = self._kw(c)
            a0.plot(c["f"], np.abs(c["z"]), **kw)
            a1.plot(c["f"], np.degrees(np.angle(c["z"])), **kw)
            a2.plot(c["f"], 20 * np.log10(np.abs(fixture.z_to_gamma(c["z"]))), **kw)
        a0.set_yscale("log")
        a0.set_ylabel("|Z| (ohm)")
        a1.set_ylabel("Phase (deg)")
        a1.set_ylim(-185, 185)
        a1.set_yticks([-180, -90, 0, 90, 180])
        a2.set_ylabel("|S11| (dB)")
        self._markers([(a0, lambda z, f: np.abs(z)), (a1, lambda z, f: np.degrees(np.angle(z))),
                       (a2, lambda z, f: 20 * np.log10(np.abs(fixture.z_to_gamma(z))))], markers)

    def _draw_rcl(self, curves, markers):
        self._freq_axes(3, [1, 1, 1])
        a0, a1, a2 = self.ax
        for c in curves:
            r, cc, ll = series_rcl(c["f"], c["z"])
            kw = self._kw(c)
            a0.plot(c["f"], np.abs(r), **kw)
            a1.plot(c["f"], cc * 1e12, **kw)
            a2.plot(c["f"], ll * 1e9, **kw)
        a0.set_yscale("log")
        # C -> infinity and L -> 0 at a series resonance; scale each panel to where the
        # value is meaningful (well below/above resonance), not to the spike.
        cs = np.concatenate([series_rcl(c["f"], c["z"])[1] for c in curves]) * 1e12 if curves else np.array([])
        ls = np.concatenate([series_rcl(c["f"], c["z"])[2] for c in curves]) * 1e9 if curves else np.array([])
        for a, v in ((a1, cs), (a2, ls)):
            v = v[np.isfinite(v) & (v > 0)]
            if v.size > 10:
                a.set_ylim(0, 2.5 * float(np.percentile(v, 50)))
        a0.set_ylabel("Series R (ohm)")
        a1.set_ylabel("Series C (pF)\n(capacitive part)")
        a2.set_ylabel("Series L (nH)\n(inductive part)")
        self._markers([(a0, lambda z, f: np.abs(np.real(z))),
                       (a1, lambda z, f: series_rcl(f, z)[1] * 1e12),
                       (a2, lambda z, f: series_rcl(f, z)[2] * 1e9)], markers)

    def _draw_gb(self, curves, markers):
        self._freq_axes(2, [1, 1])
        a0, a1 = self.ax
        for c in curves:
            y = 1 / np.asarray(c["z"])
            kw = self._kw(c)
            a0.plot(c["f"], np.abs(np.real(y)), **kw)
            a1.plot(c["f"], np.imag(y) / (2 * np.pi * c["f"]) * 1e12, **kw)
        a0.set_yscale("log")
        a0.set_ylabel("Conductance G (S)")
        a1.set_ylabel("B / w = parallel C (pF)")
        self._markers([(a0, lambda z, f: np.abs(np.real(1 / z))),
                       (a1, lambda z, f: np.imag(1 / z) / (2 * np.pi * f) * 1e12)], markers)

    def _draw_smith(self, curves, markers, t):
        a = self.fig.add_subplot(1, 1, 1)
        self.ax = [a]
        th = np.linspace(0, 2 * np.pi, 400)
        a.plot(np.cos(th), np.sin(th), color=t["fg"], lw=0.8)
        if self.grid:
            for r in (0.2, 0.5, 1, 2, 5):                    # constant-resistance circles
                c, rad = r / (1 + r), 1 / (1 + r)
                a.plot(c + rad * np.cos(th), rad * np.sin(th), color=t["grid"], lw=0.5)
            for x in (0.2, 0.5, 1, 2, 5):                    # constant-reactance arcs inside the unit circle
                for s in (1, -1):
                    cx, cy, rad = 1.0, s / x, 1 / x
                    pts = np.c_[cx + rad * np.cos(th), cy + rad * np.sin(th)]
                    pts[np.hypot(*pts.T) > 1.0001] = np.nan
                    a.plot(pts[:, 0], pts[:, 1], color=t["grid"], lw=0.5)
            a.plot([-1, 1], [0, 0], color=t["grid"], lw=0.5)
        for c in curves:
            g = fixture.z_to_gamma(np.asarray(c["z"]))
            a.plot(g.real, g.imag, **self._kw(c))
        for mk in markers:
            g = fixture.z_to_gamma(np.array([mk["z"]]))[0]
            a.plot([g.real], [g.imag], marker="o", ms=6, color=mk["color"], ls="none")
            a.annotate(mk["name"], (g.real, g.imag), xytext=(4, 4), textcoords="offset points", color=mk["color"],
                       fontsize=7)
        a.set_aspect("equal")
        a.set_xlim(-1.08, 1.08)
        a.set_ylim(-1.08, 1.08)
        a.set_xticks([])
        a.set_yticks([])
        for s in a.spines.values():
            s.set_visible(False)

    def _draw_compare(self, cmp, t):
        self._freq_axes(1, [1])
        a = self.ax[0]
        if not cmp:
            a.text(0.5, 0.5, "Load measured files, pick groups A and B in the Data panel, then Compare.",
                   transform=a.transAxes, ha="center", va="center", color=t["fg"])
            return
        f = cmp["f"]
        a.fill_between(f, -cmp["band_pct"], cmp["band_pct"], color=t["grid"], alpha=0.35, lw=0,
                       label=f"+-{cmp['k']:g} sigma (difference of two measurements)")
        a.plot(f, cmp["delta_pct"], color=t["series"][0], lw=1.2, label=f"{cmp['b']} vs {cmp['a']}")
        sel = np.zeros(len(f), bool)
        for lo, hi in cmp["bands"]:
            sel |= (f >= lo) & (f <= hi)
        a.plot(f, np.where(sel, cmp["delta_pct"], np.nan), color=t["series"][1], lw=2.0,
               label="outside the band (runs of >= 3 points)")
        a.axhline(0, color=t["fg"], lw=0.5)
        a.set_ylabel("Change in |Z| (%)")
        # scale to where the measurement can resolve a change (band < 50 %), so the noise
        # of a nearly open port at the low end does not set the range
        bp, dp = cmp["band_pct"], cmp["delta_pct"]
        ok = np.isfinite(bp) & (bp < 50)
        if not ok.any():
            ok = np.isfinite(dp)
        lim = 1.4 * max(float(np.nanpercentile(np.abs(dp[ok]), 99)), float(np.nanmedian(bp[ok])), 1e-3)
        a.set_ylim(-lim, lim)
        a.text(0.01, 0.02, "plotted range: where the +-band is under 50 %", transform=a.transAxes, fontsize=7,
               color=t["fg"], alpha=0.7)
