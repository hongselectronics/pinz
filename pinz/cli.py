"""Command line:  python -m pinz <command> [options]

  kat       run the known-answer tests (do this first)
  first     first-order model -> Touchstone, sensitivity, figures
  second    second-order V_DD x state sweep -> Touchstone, tables, figures
  fit       de-embed + fit a measured/simulated .s1p and plot model vs data
  demo      make a SIMULATED pseudo-measurement and fit it (no hardware needed)
  biastee   bias-tee residual-error study
  all       kat, first, second, biastee, demo
  batch     fit the 1st-order model to many measured files -> batch_fit.csv
  compare   group A vs group B (device-level means, +-k sigma) -> CSV + figure
  gui       start the graphical interface
"""
import argparse
import os
import sys

from . import __version__, devices, packages, spice, workflows
from .project import Project


def _project(a):
    pr = Project.load(a.project) if a.project else Project()
    if a.device:
        pr.device = a.device
    if a.package:
        pr.package = packages.get(a.package)
    if a.ibis:
        pr.package, _ = packages.package_from_ibis(a.ibis, base=a.package or "SOIC-14")
    for kv in a.set or []:
        k, v = kv.split("=", 1)
        pr.set(k, packages.parse_eng(v))
    return pr


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pinz", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"pinz {__version__}")
    sub = ap.add_subparsers(dest="cmd")
    for c in ("kat", "first", "second", "fit", "demo", "biastee", "all", "batch", "compare", "gui"):
        s = sub.add_parser(c)
        s.add_argument("--out", default=os.path.join("results"), help="output folder")
        s.add_argument("--project", help="project JSON (from the GUI or a previous run)")
        s.add_argument("--device", choices=list(devices.DEVICES))
        s.add_argument("--package", choices=list(packages.LIBRARY))
        s.add_argument("--ibis", help="vendor IBIS file for the package pin R/L/C")
        s.add_argument("--set", nargs="*", metavar="NAME=VALUE", help="parameter overrides, e.g. c_die=18p")
        s.add_argument("--ngspice", help="path to ngspice / ngspice_con.exe")
        if c in ("second", "all"):
            s.add_argument("--models", nargs="+", default=["generic", "gf180"],
                           choices=["generic", "gf180", "sky130"], help="device model sets (default: generic gf180)")
            s.add_argument("--vdd", nargs="+", type=float)
            s.add_argument("--states", nargs="+")
        if c == "fit":
            s.add_argument("dut", help=".s1p at the SMA reference plane (or a shunt-through .s2p)")
            s.add_argument("--deembed", choices=["model", "coupons", "none"], default="model")
            s.add_argument("--open"), s.add_argument("--short"), s.add_argument("--load")
            s.add_argument("--fmin", type=float)
            s.add_argument("--fmax", default="auto", help="Hz, 'auto' (below 2nd resonance) or 'none'")
            s.add_argument("--model-file")
        if c in ("batch", "compare"):
            s.add_argument("--uncertainty", help="TP-1 CSV: f_Hz + sigma_gamma or sigma_absz_pct")
            s.add_argument("--deembed", choices=["model", "coupons", "none"], default="model" if c == "batch"
                           else "none", help="for compare, 'none' compares at the SMA plane")
            s.add_argument("--open"), s.add_argument("--short"), s.add_argument("--load")
        if c == "batch":
            s.add_argument("files", nargs="+", help=".s1p files or folders (searched recursively)")
            s.add_argument("--fmax", default="auto")
        if c == "compare":
            s.add_argument("--a", nargs="+", required=True, help="group A (reference): files or folders")
            s.add_argument("--b", nargs="+", required=True, help="group B: files or folders")
            s.add_argument("--k", type=float, default=2.0, help="band half-width in sigma")
    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 0
    if a.ngspice:
        spice.set_ngspice(a.ngspice)
    if a.cmd == "gui":
        from .gui.app import main as gui_main
        return gui_main()
    pr = _project(a)
    out = os.path.abspath(a.out)
    rc = 0
    if a.cmd in ("kat", "all"):
        from . import kat
        rc = 1 if kat.run_all(os.path.join(out, "kat")).n_fail else 0
        if rc and a.cmd == "all":
            print("known-answer tests failed: stopping")
            return rc
    if a.cmd in ("first", "all"):
        workflows.first_order(pr, os.path.join(out, "first_order"))
    if a.cmd in ("second", "all"):
        workflows.second_order(pr, os.path.join(out, "second_order"), vdds=a.vdd, states=a.states,
                               models=tuple(a.models))
    if a.cmd in ("biastee", "all"):
        workflows.biastee(pr, os.path.join(out, "biastee"))
    if a.cmd in ("demo", "all"):
        d = os.path.join(out, "fit_demo")
        path = workflows.demo_pseudo_measurement(pr, d)
        workflows.fit_compare(pr, path, d, label="SIMULATED pseudo-measurement")
    if a.cmd in ("batch", "compare"):
        return _measured(a, pr, out)
    if a.cmd == "fit":
        coupons = {k: getattr(a, k) for k in ("open", "short", "load")} if a.deembed == "coupons" else None
        workflows.fit_compare(pr, a.dut, os.path.join(out, "fit"), deembed=a.deembed, coupons=coupons,
                              fmin=a.fmin, fmax=None if a.fmax == "none" else
                              (a.fmax if a.fmax == "auto" else float(a.fmax)), model_path=a.model_file)
    return rc


def _files(items):
    import glob
    out = []
    for x in items:
        if os.path.isdir(x):
            out += sorted(glob.glob(os.path.join(x, "**", "*.[sS]1[pP]"), recursive=True))
        else:
            out += sorted(glob.glob(x)) or [x]
    return out


def _measured(a, pr, out):
    from . import measure, provenance
    os.makedirs(out, exist_ok=True)
    sig = measure.load_uncertainty(a.uncertainty) if a.uncertainty else None
    coupons = {k: getattr(a, k) for k in ("open", "short", "load")} if a.deembed == "coupons" else None
    stamp = provenance.stamp(pr)
    if a.cmd == "batch":
        recs, probs = measure.load(_files(a.files))
        for pth, msg in probs:
            print(f"skipped {pth}: {msg}")
        fmax = a.fmax if a.fmax == "auto" else None if a.fmax == "none" else float(a.fmax)
        rows = measure.batch_fit(recs, pr, deembed=a.deembed, fmax=fmax, sigma_fn=sig, coupons=coupons)
        path = os.path.join(out, "batch_fit.csv")
        measure.write_rows(path, rows)
        provenance.write(out, pr)
        print(f"{len(rows)} files fitted -> {path}")
        return 0
    ra, pa = measure.load(_files(a.a))
    rb, pb = measure.load(_files(a.b), grid=ra[0].f if ra else None)
    for pth, msg in pa + pb:
        print(f"skipped {pth}: {msg}")
    if not ra or not rb:
        print("compare needs at least one readable file in each group")
        return 2
    sa, sb = measure.summary(ra), measure.summary(rb)
    f = sa["f"]
    za, zb = sa["z_mean"], sb["z_mean"]
    if a.deembed != "none":
        if a.deembed == "coupons":
            za, zb = (measure.coupon_deembed(f, z, coupons) for z in (za, zb))
        else:
            from . import fixture
            fx = fixture.fixture_net(f, pr.values())
            za, zb = (fixture.z_of(fixture.deembed(fx, fixture.oneport(f, z))) for z in (za, zb))
    c = measure.compare(f, za, zb, sig, k=a.k)
    rows = [{"f_Hz": float(x), "absZ_A": float(abs(p)), "absZ_B": float(abs(q)), "delta_pct": float(d),
             "band_pct": float(b), "outside": bool(e)}
            for x, p, q, d, b, e in zip(f, za, zb, c["delta_pct"], c["band_pct"], c["exceeds"])]
    measure.write_rows(os.path.join(out, "compare.csv"), rows)
    measure.write_rows(os.path.join(out, "compare_bands.csv"),
                       [{"f_lo_Hz": lo, "f_hi_Hz": hi} for lo, hi in c["bands"]])
    from . import plotstyle as ps
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ps.apply()
    fig, ax = plt.subplots(figsize=(ps.COL_W * 1.6, 2.8))
    ax.fill_between(f, -c["band_pct"], c["band_pct"], color="0.85", lw=0, label=f"+-{a.k:g} sigma")
    ax.semilogx(f, c["delta_pct"], color=ps.BLUE, lw=1.0, label=f"B vs A (n = {sb['n_devices']} vs {sa['n_devices']})")
    ok = c["band_pct"] < 50
    lim = 1.4 * max(float(abs(c["delta_pct"][ok]).max()) if ok.any() else 10, 1)
    ax.set_ylim(-lim, lim)
    ax.axhline(0, color="black", lw=0.5)
    ps.hz_axis(ax)
    ax.set_ylabel("Change in |Z| (%)")
    ax.legend(loc="upper left", frameon=False)
    ps.stamp(fig, stamp)
    fig.savefig(os.path.join(out, "compare.png"), dpi=300)
    fig.savefig(os.path.join(out, "compare.pdf"))
    provenance.write(out, pr)
    bands = ", ".join(f"{lo / 1e6:.3g}-{hi / 1e6:.3g} MHz" for lo, hi in c["bands"]) or "none"
    print(f"A: {sa['n_devices']} devices / {sa['n_sweeps']} sweeps; B: {sb['n_devices']} / {sb['n_sweeps']}")
    print(f"outside +-{a.k:g} sigma (runs of >= 3 points): {bands}")
    print(f"-> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
