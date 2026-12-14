"""Plain-matplotlib figure style (no external helpers): page-width figures for
the dissertation (7.2 in), three text sizes (9/8/7 pt), open frame, colour-
blind-safe colours that are never the only cue (markers / dashes too)."""
import sys

import matplotlib

# Off-screen rendering for the CLI and for the GUI's worker threads (an interactive
# backend there can crash). Inside Jupyter/IPython the user's backend is kept.
if "IPython" not in sys.modules:
    matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.ticker import EngFormatter  # noqa: E402

PAGE_W = 7.2                       # in, full page width
COL_W = 3.5                        # in, one column
# Okabe-Ito
BLUE, ORANGE, GREEN, VERMIL, PURPLE, SKY, YELLOW, GREY = (
    "#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#6B6B6B")
STATE_STYLE = {"00": (BLUE, "-", "o"), "01": (ORANGE, "--", "s"),
               "10": (GREEN, "-.", "^"), "11": (PURPLE, ":", "D")}
MODEL_STYLE = {"generic": ("-", "o"), "gf180": ("--", "s"), "sky130": (":", "D"), "custom": ("-.", "^")}


def apply():
    plt.rcParams.update({
        "font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9,
        "legend.fontsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
        "axes.titlelocation": "left", "axes.titleweight": "regular",
        "axes.spines.top": False, "axes.spines.right": False,
        "xtick.direction": "out", "ytick.direction": "out",
        "legend.frameon": False, "lines.linewidth": 1.2,
        "savefig.dpi": 300, "savefig.bbox": "tight", "savefig.pad_inches": 0.03,
        "pdf.fonttype": 42, "ps.fonttype": 42, "axes.grid": False,
    })


def hz_axis(ax, log=True):
    if log:
        ax.set_xscale("log")
    ax.xaxis.set_major_formatter(EngFormatter(unit="Hz", sep=" "))


def ramp(n, cmap="viridis", lo=0.0, hi=0.85):
    return [plt.get_cmap(cmap)(x) for x in np.linspace(lo, hi, n)]


def panel_letter(ax, letter, dx=-0.12, dy=1.04):
    ax.text(dx, dy, letter, transform=ax.transAxes, fontsize=10, fontweight="bold",
            va="bottom", ha="left")


def stamp(fig, text="SIMULATED, assumed parameters (initial pass)"):
    """Grey provenance line under everything else in the figure."""
    fig.canvas.draw()
    bb = fig.get_tightbbox(fig.canvas.get_renderer())          # inches
    y = (bb.y0 - 0.04) / fig.get_figheight()
    fig.text(0.995, y, text, ha="right", va="top", fontsize=7, color=GREY)
