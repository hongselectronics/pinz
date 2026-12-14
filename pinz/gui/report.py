"""One-click report (HTML or PDF): plot in print style, provenance, changed
parameters with plausibility flags, fit results, markers, loaded data."""
import base64
import html
import os
import tempfile

from PySide6 import QtCore, QtGui

from .. import params, packages, provenance

CSS = ("body{font-family:Helvetica,Arial,sans-serif;font-size:10pt;color:#111}"
       "h1{font-size:15pt;margin:0 0 4px 0}h2{font-size:11.5pt;margin:14px 0 4px 0}"
       "table{border-collapse:collapse}td,th{border:1px solid #bbb;padding:2px 6px;font-size:9pt}"
       "th{background:#eee}.warn{background:#ffe3b3}.note{color:#555;font-size:9pt}")


def _table(header, rows, warn_rows=()):
    h = "<table><tr>" + "".join(f"<th>{html.escape(x)}</th>" for x in header) + "</tr>"
    for i, r in enumerate(rows):
        cls = " class='warn'" if i in warn_rows else ""
        h += f"<tr{cls}>" + "".join(f"<td>{html.escape(str(x))}</td>" for x in r) + "</tr>"
    return h + "</table>"


def build_html(win, img_src):
    pr = win.project
    p = pr.values()
    rng = params.out_of_range(p)
    rows, warn = [], []
    for i, k in enumerate(sorted(pr.overrides)):
        q = params.P[k]
        if k in rng:
            warn.append(len(rows))
        rows.append([k, packages.eng(p[k], q.unit if q.unit not in ("-",) else ""), q.source, q.calibrate,
                     f"outside {packages.eng(rng[k][1])}-{packages.eng(rng[k][2])}" if k in rng else ""])
    pins = [[str(n), packages.eng(x.r, "ohm"), packages.eng(x.l, "H"), packages.eng(x.c, "F")]
            for n, x in sorted(pr.package.pins.items(), key=lambda t: str(t[0]))]
    out = [f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>",
           f"<h1>pinz report: {html.escape(pr.device)} in {html.escape(pr.package.name)}</h1>",
           f"<p class='note'>{html.escape(provenance.stamp(pr))}</p>",
           "<p><b>All model curves are SIMULATED from the parameter values below. Built-in values are "
           "assumptions (ASSUMED/TYPICAL) until calibrated with measurements.</b></p>",
           f"<p><img src='{img_src}' width='640'></p>",
           f"<h2>Model</h2><p>Device {html.escape(pr.device)} ({html.escape(pr.dev.gate)}, family "
           f"{html.escape(pr.dev.family)}); package {html.escape(pr.package.name)}; 2nd-order model set "
           f"{html.escape(pr.models)}; plane shown: {html.escape(win.plane())}.</p>"]
    out.append("<h2>Parameters changed from the defaults</h2>"
               + (_table(["Parameter", "Value", "Source", "Calibrate with", "Plausibility"], rows, warn)
                  if rows else "<p>None.</p>"))
    if pins:
        out.append("<h2>Package pins edited or imported</h2>" + _table(["Pin", "R", "L", "C"], pins))
    if win.fit_res is not None:
        r = win.fit_res
        units = {"C": "F", "L_s": "H", "R_s": "ohm", "C_p": "F"}
        fr = [[k, packages.eng(r["x"][k], units[k]), f"{100 * r['rel_se'][k]:.2g} %",
               f"{packages.eng(r['ci95'][k][0])} - {packages.eng(r['ci95'][k][1], units[k])}"] for k in r["names"]]
        out.append("<h2>First-order fit</h2>" + _table(["Parameter", "Value", "Rel. SE", "95 % interval"], fr)
                   + f"<p>Reduced chi-square {r['chi2_red']:.3g}; poorly identified: "
                   f"{', '.join(r['poorly_identified']) or 'none'}.</p>")
    mk = win.markers.markers()
    if mk:
        out.append("<h2>Markers</h2>" + _table(["", "f", "|Z| (ohm)", "phase (deg)"],
                                              [[m["name"], packages.eng(m["f"], "Hz"), f"{abs(m['z']):.4g}",
                                                f"{__import__('numpy').degrees(__import__('numpy').angle(m['z'])):.3g}"]
                                               for m in mk]) + f"<p class='note'>on: {html.escape(win.markers.cb.currentText())}</p>")
    d = win.data
    if d.records:
        out.append("<h2>Measured data</h2>" + _table(["Group", "Devices", "Sweeps"],
                                                     [[d.group_name(k), len(__import__('pinz').measure.device_means(v)),
                                                       len(v)] for k, v in d.groups.items()])
                   + f"<p class='note'>Uncertainty: {html.escape(d.sigma_path or 'ACM2509/S5085 specification placeholder')}</p>")
    if getattr(win, "compare_result", None):
        c = win.compare_result
        bands = ", ".join(f"{packages.eng(a, 'Hz')}-{packages.eng(b, 'Hz')}" for a, b in c["bands"]) or "none"
        out.append(f"<h2>Comparison</h2><p>{html.escape(c['b'])} vs {html.escape(c['a'])}: outside +-{c['k']:g} sigma "
                   f"in {html.escape(bands)}.</p>")
    out.append("</body></html>")
    return "".join(out)


def export(win, path):
    """Write an HTML (image embedded) or PDF report, depending on the extension."""
    tmp = os.path.join(tempfile.mkdtemp(prefix="pinz_rep_"), "plot.png")
    win.save_print(tmp)
    if path.lower().endswith(".pdf"):
        doc = QtGui.QTextDocument()
        doc.addResource(QtGui.QTextDocument.ImageResource, QtCore.QUrl("plot.png"), QtGui.QImage(tmp))
        doc.setHtml(build_html(win, "plot.png"))
        w = QtGui.QPdfWriter(path)
        w.setPageSize(QtGui.QPageSize(QtGui.QPageSize.Letter))
        w.setPageMargins(QtCore.QMarginsF(15, 15, 15, 15), QtGui.QPageLayout.Millimeter)
        w.setResolution(150)
        doc.setPageSize(QtCore.QSizeF(w.width(), w.height()))
        doc.setTextWidth(w.width())
        doc.print_(w) if hasattr(doc, "print_") else doc.print(w)
    else:
        with open(tmp, "rb") as fh:
            src = "data:image/png;base64," + base64.b64encode(fh.read()).decode()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(build_html(win, src))
    return path
