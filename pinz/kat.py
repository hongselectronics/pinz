"""Known-answer tests (AI_Usage_Workflow V2) and cross-checks (V3).

    python -m pinz kat [--out DIR]

Every model output must pass these before it is trusted. Results go to
<out>/kat_report.md and kat_report.csv. SMA-plane comparisons use |dGamma|
(what the VNA measures); pad-plane ones use max relative error in Z, because
relative error is meaningless at a series resonance where |Z| -> 0.
"""
import csv
import glob
import os
import tempfile

import numpy as np

from . import analytic, devices, fit, fixture, measure, packages, spice
from .project import Project

# ngspice's T element is lossless, so every ngspice-vs-closed-form comparison runs
# with the feed loss off; the lossy feed is checked separately (KAT-15).
LOSSLESS = {"tl_tand": 0.0, "tl_r_1ghz": 0.0}


def _pr(**kw):
    return Project(overrides=dict(LOSSLESS), **kw)


class Report:
    def __init__(self, echo=print):
        self.rows, self.echo = [], echo

    def check(self, tid, what, value, tol, kind="max rel. error", note=""):
        ok = bool(value <= tol)
        self.rows.append([tid, what, kind, f"{value:.3e}", f"{tol:.1e}", "PASS" if ok else "FAIL", note])
        self.echo(f"{'PASS' if ok else 'FAIL'}  {tid:8s} {what}: {value:.2e} (tol {tol:.0e})")
        return ok

    def info(self, tid, what, value, note=""):
        self.rows.append([tid, what, "diagnostic", f"{value:.3e}", "-", "INFO", note])
        self.echo(f"INFO  {tid:8s} {what}: {value:.3e}  {note}")

    @property
    def n_fail(self):
        return sum(r[5] == "FAIL" for r in self.rows)


class _FakeVNA:
    """Scripted SCPI server that answers like an S5085 (S2VNA) or a LibreVNA-GUI."""

    def __init__(self, kind, f, g, p):
        import socket
        import threading
        self.kind, self.f, self.g, self.p = kind, f, g, p
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        self.alive = True
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def _answer(self, c):
        f, g, p = self.f, self.g, self.p
        u = c.upper()
        if u == "*IDN?":
            return "FAKE," + self.kind
        if u == "*OPC?":
            return "1"
        if self.kind == "S5085":
            table = {":SENS1:FREQ:STAR?": f"{p['f_start']}", ":SENS1:FREQ:STOP?": f"{p['f_stop']}",
                     ":SENS1:SWE:POIN?": f"{len(f)}", ":SENS1:BWID?": "1000", ":SOUR1:POW?": "-20",
                     ":SENS1:SWE:TYPE?": "LOG", ":SENS1:FREQ:DATA?": ",".join(f"{x:.12e}" for x in f),
                     ":CALC1:DATA:SDAT?": ",".join(f"{x.real:.15e},{x.imag:.15e}" for x in g)}
        else:
            table = {":DEV:CONN?": "FAKE-SN", ":VNA:ACQ:FIN?": "TRUE", ":VNA:FREQ:START?": f"{p['f_start']}",
                     ":VNA:FREQ:STOP?": f"{p['f_stop']}", ":VNA:ACQ:POINTS?": f"{len(f)}", ":VNA:ACQ:IFBW?": "1000",
                     ":VNA:TRACE:DATA? S11": ",".join(f"[{a:.12e},{b.real:.15e},{b.imag:.15e}]" for a, b in zip(f, g))}
        return table.get(u) if u.endswith("?") or "? " in u else None

    def _run(self):
        self.srv.settimeout(10)
        try:
            conn, _ = self.srv.accept()
        except OSError:
            return
        buf = b""
        with conn:
            while self.alive:
                try:
                    chunk = conn.recv(65536)
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    a = self._answer(line.decode().strip())
                    if a is not None:
                        conn.sendall(a.encode() + b"\n")

    def stop(self):
        self.alive = False
        self.srv.close()


def rel(a, b):
    return float(np.max(np.abs(np.asarray(a) - np.asarray(b)) / np.abs(np.asarray(b))))


def dgam(a, b):
    return float(np.max(np.abs(fixture.z_to_gamma(np.asarray(a)) - fixture.z_to_gamma(np.asarray(b)))))


def run_all(out_dir=None, echo=print, include_spice=True):
    out_dir = out_dir or os.path.join(tempfile.gettempdir(), "pinz_kat")
    run = os.path.join(out_dir, "runs")
    os.makedirs(run, exist_ok=True)
    R = Report(echo)
    exe, ver = spice.find_ngspice()
    if include_spice and exe is None:
        R.check("KAT-0", "ngspice found", 1.0, 0.0, kind="found", note="install ngspice; see README")
        include_spice = False
    echo(f"ngspice {ver} at {exe}; scikit-rf {fixture.rf.__version__}")
    pr = _pr()
    p = pr.values()
    fg = spice.vna_grid(p)

    if include_spice:
        # KAT-1: ngspice vs closed form, every package (incl. multi-pin + mutual K)
        for pk in packages.LIBRARY:
            q = _pr(device="74LVC1G00" if pk == "SOT-23-5" else "74HC00", package=packages.get(pk))
            tag = pk.replace("-", "")
            f, z, inf = spice.run(q.netlist_first(f"kat1_{tag}"), f"kat1_{tag}", run)
            R.check(f"KAT-1{tag}", f"1st order {pk}, SMA plane: ngspice vs closed form (native grid)",
                    dgam(z, analytic.z_port_first_order(f, p, q.package, q.dev)), 1e-5, kind="max |dGamma|")
            fp, zp, _ = spice.run(q.netlist_first(f"kat1p_{tag}", with_fixture=False), f"kat1p_{tag}", run)
            R.check(f"KAT-1{tag}p", f"1st order {pk}, VDD pad: ngspice vs closed form",
                    rel(zp, analytic.z_pad_first_order(fp, p, q.package, q.dev)), 1e-5)
            if pk == "SOIC-14":
                f_soic, z_soic, inf_soic = f, z, inf

        # KAT-2: interpolation onto the 1601-point VNA grid
        R.check("KAT-2", "native grid -> 1601-pt VNA grid interpolation vs closed form",
                rel(spice.to_grid(f_soic, z_soic, fg), analytic.z_port_first_order(fg, p, pr.package, pr.dev)),
                1e-3, note=f"spice_ppd = {int(p['spice_ppd'])}")
        # KAT-3: OP current = known resistor
        R.check("KAT-3", "OP supply current = VDD / R_leak (5 V)",
                abs(inf_soic["idd_op_A"] - 5.0 / p["r_leak"]) / (5.0 / p["r_leak"]), 1e-4)

    # KAT-4: Touchstone round trip
    zt = analytic.z_port_first_order(fg, p, pr.package, pr.dev)
    path = fixture.write_s1p(os.path.join(out_dir, "kat_roundtrip"), fg, zt, "known-answer round trip")
    R.check("KAT-4", "write .s1p -> read with scikit-rf -> Z", rel(fixture.z_of(fixture.rf.Network(path)), zt), 1e-6)

    if include_spice:
        # KAT-5: skrf embedding of ngspice pad-plane Z == ngspice with fixture (two codes)
        for dname, st in (("74HC00", "00"), ("74HC00", "11"), ("74HC04", "1")):
            q = _pr(device=dname)
            n1, n2 = f"kat5_{dname}_{st}_pad", f"kat5_{dname}_{st}_sma"
            f1, z1, _ = q.run_second(run, n1, 5.0, st, with_fixture=False)
            f2, z2, _ = q.run_second(run, n2, 5.0, st)
            emb = fixture.z_of(fixture.embed(fixture.fixture_net(f1, p), fixture.oneport(f1, z1)))
            R.check(f"KAT-5.{dname}.S{st}", f"2nd order {dname} {st} 5 V: skrf embed(pad Z) vs ngspice with fixture",
                    dgam(emb, z2), 1e-5, kind="max |dGamma|", note="two independent codes")

    # KAT-6: de-embedding round trip with verification-standard-like loads
    jw = 2j * np.pi * fg
    fx = fixture.fixture_net(fg, p)
    loads = [10 + 0 * jw, 25 + 0 * jw, 1e-3 + jw * 0.5e-9, 1 / (jw * 0.2e-12),
             analytic.z_pad_first_order(fg, p, pr.package, pr.dev)]
    R.check("KAT-6", "de-embed(embed(known load)) for 10, 25 ohm, short, open, DUT",
            max(rel(fixture.z_of(fixture.deembed(fx, fixture.embed(fx, fixture.oneport(fg, zl)))), zl)
                for zl in loads), 1e-6)
    fxl = fixture.fixture_net(fg, Project().values())          # default, lossy feed
    R.check("KAT-6L", "same round trip through the LOSSY feed line",
            max(rel(fixture.z_of(fixture.deembed(fxl, fixture.embed(fxl, fixture.oneport(fg, zl)))), zl)
                for zl in loads), 1e-6)

    # KAT-7: on-board SOL coupons as a second-tier calibration
    ideals = fixture.coupon_ideals(fg, c_open=30e-15, l_short=0.2e-9, r_load=50.0, l_load=0.3e-9)
    meas = [fixture.embed(fx, i) for i in ideals]
    zt = analytic.z_pad_first_order(fg, p, pr.package, pr.dev)
    zc = fixture.z_of(fixture.coupon_cal(meas, ideals).apply_cal(fixture.embed(fx, fixture.oneport(fg, zt))))
    R.check("KAT-7a", "coupon SOL cal (correct standard definitions) recovers pad Z", rel(zc, zt), 1e-6)
    zb = fixture.z_of(fixture.coupon_cal(meas, fixture.coupon_ideals(fg)).apply_cal(
        fixture.embed(fx, fixture.oneport(fg, zt))))
    hf = fg > 1e9
    R.info("KAT-7b", "coupon parasitics ignored: max |dZ|/|Z| above 1 GHz",
           float(np.max(np.abs(zb[hf] - zt[hf]) / np.abs(zt[hf]))), "coupon standards need defined parasitics")

    # KAT-8: fitter recovers known parameters from noisy synthetic data
    rng = np.random.default_rng(20261213)
    truth = dict(C=18e-12, L_s=6.3e-9, R_s=2.2, C_p=0.45e-12)
    gt = fixture.z_to_gamma(fit.z_pad_model(fg, **truth))
    sg = fit.sigma_gamma(fg, gt)
    gn = gt + sg * (rng.standard_normal(len(fg)) + 1j * rng.standard_normal(len(fg))) / np.sqrt(2)
    r = fit.fit_first_order(fg, fixture.gamma_to_z(gn), x0={k: v * 1.5 for k, v in truth.items()})
    R.check("KAT-8a", "fit on noisy synthetic data: worst |error| in standard errors",
            max(abs(np.log(r["x"][k] / truth[k])) / r["rel_se"][k] for k in truth), 3.0, kind="max z-score",
            note="; ".join(f"{k}={r['x'][k]:.4g} (+-{100 * r['rel_se'][k]:.2g}%)" for k in truth))
    R.check("KAT-8b", "fit on noisy synthetic data: C and L_s relative error",
            max(abs(r["x"][k] / truth[k] - 1) for k in ("C", "L_s")), 0.02)
    R.info("KAT-8c", "reduced chi-square of that fit (expect ~1)", r["chi2_red"])

    # KAT-9: identifiable totals of the full analytic model (SOIC and BGA)
    for pk in ("SOIC-14", "BGA-64"):
        q = _pr(package=packages.get(pk))
        r = fit.fit_first_order(fg, analytic.z_pad_first_order(fg, p, q.package, q.dev),
                                sigma=np.full(len(fg), 1e-6), r_leak=p["r_leak"])
        tot = analytic.first_order_totals(p, q.package, q.dev)
        R.check(f"KAT-9{pk[:3]}", f"fit recovers series totals (C, L_s, R_s, C_p), {pk}",
                max(abs(r["x"][k] / tot[k] - 1) for k in tot), 1e-4)

    if include_spice:
        # KAT-10: junction C, hand calculation vs ngspice (diode-only die)
        worst = 0.0
        for dname, pk, states in (("74HC00", "SOIC-14", ("00", "01", "11")),
                                  ("74HC04", "SOIC-14", ("0", "1")),
                                  ("74HC00", "BGA-64", ("01",))):
            q = _pr(device=dname, package=packages.get(pk))
            for vdd in (0.0, 2.0, 5.0):
                for st in states:
                    nm = f"kat10_{dname}_{pk[:3]}_{st}_{int(vdd * 10)}"
                    fd, zd, _ = q.run_second(run, nm, vdd, st, with_fixture=False, with_mos=False,
                                             with_outputs=False)
                    worst = max(worst, abs(fit.c_eff(fd, zd, 1e6) /
                                           analytic.c_lf_diode_only_generic(p, q.package, q.dev, vdd, st) - 1))
        R.check("KAT-10", "C_eff(1 MHz) ngspice vs hand calc, diode-only die (2 devices, 2 packages, 3 V_DD)",
                worst, 5e-3, note="Cj = Cj0/(1+V/Vj)^m summed element by element")

        # KAT-10s: the same for the bundled SKY130 diodes. The hand calculation reads cj, mj,
        # pb, cjsw, mjsw, php and the corner multipliers from the model files and works in SI
        # units, so it also checks the um^2 / um units pinz uses for SKY130 diodes.
        worst_s = 0.0
        for dname, pk, states in (("74HC00", "SOIC-14", ("00", "11")), ("74HC04", "SOIC-14", ("0", "1"))):
            q = _pr(device=dname, package=packages.get(pk), models="sky130")
            for vdd in (0.0, 2.0, 5.0):
                for st in states:
                    nm = f"kat10s_{dname}_{st}_{int(vdd * 10)}"
                    fd, zd, _ = q.run_second(run, nm, vdd, st, with_fixture=False, with_mos=False,
                                             with_outputs=False)
                    worst_s = max(worst_s, abs(fit.c_eff(fd, zd, 1e6) /
                                               analytic.c_lf_diode_only_sky130(p, q.package, q.dev, vdd, st) - 1))
        R.check("KAT-10s", "SKY130: C_eff(1 MHz) ngspice vs hand calc from the model files, diode-only die",
                worst_s, 5e-3, note="checks the um^2 / um diode units for SKY130")

        # KAT-10r: the full SKY130 die (transistors too) gives the same Z whether the AC sweep
        # follows an operating point (pinz's op -> reset -> ac) or runs alone; guards against
        # any state carried from the first analysis into the second (as '.option scale' did).
        q = _pr(models="sky130")
        net = q.netlist_second("kat10r_a", 5.0, "01", with_fixture=False)
        i0, i1 = net.index("\nop\n"), net.index("reset\n")
        alone = (net[:i0 + 1] + net[i1 + len("reset\n"):]).replace("kat10r_a.dat", "kat10r_b.dat")
        fa, za, _ = spice.run(net, "kat10r_a", run)
        fb, zb, _ = spice.run(alone, "kat10r_b", run)
        R.check("KAT-10r", "SKY130 full die: Z after op -> reset -> ac equals a single AC-only run",
                rel(za, zb), 1e-9, note="op -> ac state carry-over")

    if include_spice:
        # KAT-16: every device template implements its logic function (DC truth table)
        bad, n = [], 0
        for dname, dev in sorted(devices.DEVICES.items()):
            fam = devices.FAMILIES[dev.family]
            vdd = 5.0 if fam.vdd_min <= 5.0 <= fam.vdd_max else fam.vdd_max
            pkg = packages.get("SOT-23-5") if 5 in dev.pinouts and 14 not in dev.pinouts else packages.get("SOIC-14")
            for mdl in ("generic", "gf180", "sky130"):
                q = _pr(device=dname, package=pkg)
                q.set("spice_ppd", 50)
                for st in dev.states():
                    _, _, inf = q.run_second(run, f"kat16_{dname}_{mdl}_{st}", vdd, st, models=mdl,
                                             with_fixture=False)
                    want = dev.logic(st)
                    for pin, v in inf["vout"].items():
                        n += 1
                        if (want == "1" and v < 0.9 * vdd) or (want == "0" and v > 0.1 * vdd):
                            bad.append(f"{dname}/{mdl}/{st}/pin{pin}={v:.2f}V")
        R.check("KAT-16", f"DC truth tables: every device, all bundled model sets (generic, GF180, SKY130), every state ({n} outputs)",
                float(len(bad)), 0.0, kind="wrong outputs", note="; ".join(bad[:6]))

    # KAT-11: junction-law fit recovers known C(V)
    vv = np.array([1.5, 2, 2.5, 3, 3.3, 4, 4.5, 5, 5.5, 6.0])
    known = dict(C_fix=6e-12, C_j0=20e-12, V_j=0.6, m=0.33)
    jl, _ = fit.fit_junction_law(vv, known["C_fix"] + known["C_j0"] / (1 + vv / known["V_j"]) ** known["m"])
    R.check("KAT-11", "junction-law fit C(V) recovers C_fix, C_j0, V_j, m (1.5-6 V)",
            max(abs(jl[k] / known[k] - 1) for k in known), 1e-3)

    # KAT-12: bias-tee residual
    zt = analytic.z_port_first_order(fg, p, pr.package, pr.dev)
    q = dict(p)
    q["sup_r_meas"], q["sup_l_meas"] = q["sup_r_cal"], 0.0
    R.check("KAT-12a", "bias-tee residual with identical cal/meas DC-port termination",
            rel(fixture.biastee_residual(fg, zt, q), zt), 1e-9)
    R.info("KAT-12b", "residual, open at cal vs JS220 1111 ohm at meas: max |dZ|/|Z|",
           rel(fixture.biastee_residual(fg, zt, p), zt), "placeholder bias-tee values; measure in TP-1")

    # KAT-13: two-port shunt-through
    zt = analytic.z_pad_first_order(fg, p, pr.package, pr.dev)
    q = dict(p)
    q.update(c_launch=0.0, l_launch=0.0, tl_len=0.0)
    s2 = fixture.shunt_through(fg, zt, q)
    R.check("KAT-13a", "shunt-through, no fixture: Z = 25 S21/(1-S21)",
            rel(fixture.z_from_shunt_s21(s2.s[:, 1, 0]), zt), 1e-9)
    s2 = fixture.shunt_through(fg, zt, p)
    core = fx.inv ** s2 ** fx.flipped().inv
    R.check("KAT-13b", "shunt-through with fixture, both halves de-embedded",
            rel(fixture.z_from_shunt_s21(core.s[:, 1, 0]), zt), 1e-6)

    # KAT-15: lossy feed line vs scikit-rf's transmission-line media (two codes)
    pl = Project().values()
    ee, z0, ln = pl["tl_eeff"], pl["tl_z0"], pl["tl_len"]
    gam = (pl["tl_r_1ghz"] * np.sqrt(fg / 1e9) / (2 * z0) + np.pi * fg * np.sqrt(ee) * pl["tl_tand"] / 299792458.0
           + 1j * 2 * np.pi * fg * np.sqrt(ee) / 299792458.0)
    med = fixture.rf.media.DefinedGammaZ0(frequency=fixture.freq(fg), z0=z0, gamma=gam)
    ref = med.line(ln, unit="m")
    ours = fixture.abcd_net(fg, analytic.line_abcd_lossy(fg, pl))
    R.check("KAT-15", "lossy feed line: pinz ABCD vs scikit-rf DefinedGammaZ0 line (S21)",
            float(np.max(np.abs(ours.s[:, 1, 0] - ref.s[:, 1, 0]))), 1e-9, kind="max |dS21|")
    il1g = -20 * np.log10(abs(np.interp(1e9, fg, np.abs(ours.s[:, 1, 0]))))
    R.info("KAT-15b", "feed insertion loss at 1 GHz (dB), default tl_tand and tl_r_1ghz", il1g,
           "placeholder until the TP-1 through coupon")

    # KAT-14: IBIS reader on a synthetic file with known values
    ib = os.path.join(out_dir, "kat_test.ibs")
    with open(ib, "w") as fh:
        fh.write("[IBIS Ver] 5.0\n[Component] KATPART\n[Package]\n| variable typ min max\n"
                 "R_pkg 0.1 0.05 0.2\nL_pkg 2.5nH 2nH 3nH\nC_pkg 0.5pF 0.4pF 0.6pF\n"
                 "[Pin] signal_name model_name R_pin L_pin C_pin\n"
                 "1 A in_model 81.2m 2.36nH 0.53pF\n7 GND GND\n14 VCC POWER 60m 3.1nH 0.61pF\n")
    with open(ib, "a") as fh:
        fh.write("[Model] in_model\nModel_type Input\nPolarity Non-Inverting\nC_comp 3.5pF 3.0pF 4.0pF\n"
                 "[Voltage Range] 5.0 4.5 5.5\n[GND Clamp]\n| V I\n-1.0 -10mA NA NA\n"
                 "[Model] out_model\nModel_type Output\nC_comp 5pF NA NA\n")
    pkg, ibd = packages.package_from_ibis(ib)
    got = [pkg.pin(1).r, pkg.pin(1).l, pkg.pin(1).c, pkg.pin(7).l, pkg.pin(14).l, packages.input_c_comp(ibd)]
    exp = [81.2e-3, 2.36e-9, 0.53e-12, 2.5e-9, 3.1e-9, 3.5e-12]
    # KAT-27: package values from AN-1205 (SNOA405A). Table 7 rows reproduced exactly, and the
    # DIP-14 / QFN-16 pins equal hand sums of the printed lead (Table 2) and wire (Table 7) values.
    t7 = {0.5: (0.32, 0.45), 1.0: (0.78, 1.09), 2.0: (1.83, 2.57), 3.0: (2.99, 4.19), 4.0: (4.22, 5.91),
          5.0: (5.50, 7.70)}
    err = 0.0
    for mm, (l_csp, l_lead) in t7.items():
        for kind, lv in (("csp", l_csp), ("lead", l_lead)):
            w = packages.an1205_wire(mm, kind)
            err = max(err, abs(w.l / (lv * 1e-9) - 1), abs(w.r - 0.1 * mm))
    hand = {("DIP-14", "corner"): (0.15 + 0.2, (7.0 + 2.57) * 1e-9, 0.65e-12),
            ("DIP-14", "center"): (0.05 + 0.2, (3.0 + 2.57) * 1e-9, 0.25e-12),
            ("QFN-16", "corner"): (0.001 + 0.075, (0.008 + (0.32 + 0.78) / 2) * 1e-9, 0.03e-12)}
    for (pk, where), (r_, l_, c_) in hand.items():
        v = getattr(packages.LIBRARY[pk], where)
        err = max(err, abs(v.r / r_ - 1), abs(v.l / l_ - 1), abs(v.c / c_ - 1))
    R.check("KAT-27", "AN-1205 package data: Table 7 wire rows and DIP-14/QFN-16 lead+wire hand sums",
            err, 1e-12)

    R.check("KAT-14", "IBIS [Pin]/[Package]/[Model] C_comp parser on a synthetic file", rel(got, exp), 1e-12)

    if include_spice:
        # KAT-17: custom model files reproduce the bundled GF180 set exactly
        from .netlists import gf180_as_custom
        qa, qb = _pr(models="gf180"), _pr(models="custom", custom_models=gf180_as_custom())
        _, za, _ = qa.run_second(run, "kat17_gf180", 5.0, "01", with_fixture=False)
        _, zb, _ = qb.run_second(run, "kat17_custom", 5.0, "01", with_fixture=False)
        R.check("KAT-17", "custom model folder (bundled GF180 declared as custom) == built-in GF180",
                rel(zb, za), 1e-12)

    # KAT-18..23: measured-data tools on synthetic files with known answers
    scratch = tempfile.mkdtemp(prefix="pinz_kat_")      # synthetic measured files; removed at the end
    dd = os.path.join(scratch, "kat_data")
    os.makedirs(dd, exist_ok=True)
    m = measure.parse_name("HC00-TI-L01-007_B03_S01_5V0_S5085_20270115T143000_2.s1p")
    want = dict(family="HC00", mfr="TI", lot="L01", serial="007", board="B03", state="01", vdd=5.0,
                instr="S5085", sweep=2)
    bad = [x for x in want if m.get(x) != want[x]] + ([] if measure.parse_vdd("3V3") == 3.3 else ["3V3"])
    bad += [] if not measure.parse_name("random_file.s1p")["ok"] else ["non-plan name parsed"]
    R.check("KAT-18", "test-plan file-name parser (device, lot, state, V_DD, sweep, 3V3)", float(len(bad)), 0,
            kind="wrong fields", note=", ".join(bad))

    zt = analytic.z_port_first_order(fg, p, pr.package, pr.dev)
    scales = {"001": 1.00, "002": 1.10, "003": 0.95}               # three devices
    paths = []
    for ser, sc in scales.items():
        for sw in (1, 2):                                          # two sweeps each, +-1 % apart
            path = os.path.join(dd, f"HC00-TI-L01-{ser}_B01_S00_5V0_S5085_20270115T1430{sw:02d}_{sw}")
            fixture.write_s1p(path, fg, zt * sc * (1 + 0.01 * (sw - 1.5)), "KAT synthetic")
            paths.append(path + ".s1p")
    recs, probs = measure.load(paths)
    sm = measure.summary(recs)
    # hand calculation: each device's two sweeps averaged in Gamma, then statistics of ln|Z|
    g2z, z2g = fixture.gamma_to_z, fixture.z_to_gamma
    dev_z = np.array([g2z(0.5 * (z2g(zt * sc * 0.995) + z2g(zt * sc * 1.005))) for sc in scales.values()])
    want_g = np.exp(np.mean(np.log(np.abs(dev_z)), axis=0))
    want_sd = np.std(np.log(np.abs(dev_z)), axis=0, ddof=1).mean()
    R.check("KAT-19", "device-level statistics: n = devices (not sweeps), geometric mean and SD",
            max(rel(sm["absz_gmean"], want_g), abs(sm["log_sd"].mean() / want_sd - 1),
                abs(sm["n_devices"] - 3) + abs(sm["n_sweeps"] - 6) + len(probs)), 1e-9)

    # averaging noisy sweeps of a nearly open port: the Gamma average stays near the true |Z|,
    # a plain Z average does not (Z = Z0 (1+G)/(1-G) blows up as G -> 1)
    rng = np.random.default_rng(3)
    lo = fg < 1e6
    g_true = z2g(zt)
    sw = [g_true + 0.02 * (rng.standard_normal(len(fg)) + 1j * rng.standard_normal(len(fg))) / np.sqrt(2)
          for _ in range(20)]
    for i, g in enumerate(sw):
        fixture.write_s1p(os.path.join(dd, f"HC00-TI-L09-001_B01_S00_5V0_S5085_20270115T1500{i:02d}_{i + 1}"),
                          fg, g2z(g), "KAT noisy open-ish")
    recs_n, _ = measure.load(sorted(glob.glob(os.path.join(dd, "HC00-TI-L09-*.s1p"))))
    zg = measure.summary(recs_n)["z_mean"]
    zz = np.mean([r.z for r in recs_n], axis=0)
    err_g = float(np.median(np.abs(np.log(np.abs(zg[lo]) / np.abs(zt[lo])))))
    err_z = float(np.median(np.abs(np.log(np.abs(zz[lo]) / np.abs(zt[lo])))))
    R.check("KAT-19b", "sweep averaging near an open port: Gamma mean is closer to the truth than a Z mean "
            "(median |ln error| below 1 MHz, sigma_G = 0.02, 20 sweeps)", err_g, 0.5 * err_z,
            note=f"Gamma mean {err_g:.3f}, Z mean {err_z:.3f}")

    c0 = measure.compare(fg, zt, zt)
    c1 = measure.compare(fg, zt, zt * 1.1)
    R.check("KAT-20", "comparison: identical -> 0 %, x1.10 -> +10 %",
            max(float(np.max(np.abs(c0["delta_pct"]))), float(np.max(np.abs(c1["delta_pct"] - 10)))), 1e-9)

    fixture.write_s1p(os.path.join(dd, "ver25"), fg, 25.0 + 0 * fg, "KAT ideal 25 ohm")
    fixture.write_s1p(os.path.join(dd, "ver26"), fg, 26.0 + 0 * fg, "KAT 26 ohm as a 25 ohm standard")
    v_ok = measure.verify(os.path.join(dd, "ver25.s1p"), "load", 25.0)
    v_bad = measure.verify(os.path.join(dd, "ver26.s1p"), "load", 25.0)
    want_db = 20 * np.log10(abs((26 - 50) / 76) / abs((25 - 50) / 75))
    R.check("KAT-21", "verification gate: ideal 25 ohm passes at 0 dB; 26 ohm fails by the hand value",
            abs(v_ok["max_ddb"]) + abs(v_bad["max_ddb"] - want_db) + (0 if v_ok["pass"] and not v_bad["pass"] else 1),
            1e-9, note=f"26 ohm: {v_bad['max_ddb']:.3f} dB")

    truth = [dict(C=c, L_s=6.5e-9, R_s=2.0, C_p=0.4e-12) for c in (15e-12, 18e-12, 21e-12)]
    bpaths = []
    for i, t in enumerate(truth):
        zp = fit.z_pad_model(fg, **t)
        zs = fixture.z_of(fixture.embed(fixture.fixture_net(fg, p), fixture.oneport(fg, zp)))
        path = os.path.join(dd, f"HC00-NX-L02-{i + 1:03d}_B02_S11_5V0_S5085_20270116T090000_1")
        fixture.write_s1p(path, fg, zs, "KAT batch fit")
        bpaths.append(path + ".s1p")
    brecs, _ = measure.load(bpaths)
    rows = measure.batch_fit(brecs, pr, deembed="model", fmax=None, sigma_fn=lambda f_, g_: np.full(len(f_), 1e-6))
    R.check("KAT-22", "batch fit through the fixture: recovers C of three synthetic devices",
            max(abs(r["C"] / t["C"] - 1) for r, t in zip(rows, truth)), 1e-6)

    # robustness: 30 noisy simulated sweeps (placeholder sigma) of one device; a noise dip
    # must not be taken as the series resonance (it once gave L_s = 12 uH and chi2 = 1.7e4)
    from . import instruments
    sim = instruments.Simulator(pr, seed=11)
    worst_c, worst_chi = 0.0, 0.0
    c_true = None
    for _ in range(30):
        f_, g_ = sim.sweep()
        zp_ = fixture.z_of(fixture.deembed(fixture.fixture_net(f_, p), fixture.oneport(f_, fixture.gamma_to_z(g_))))
        rr = fit.fit_first_order(f_, zp_, r_leak=p["r_leak"], fmax=fit.auto_fmax(f_, zp_))
        if c_true is None:
            c_true = fit.fit_first_order(fg, analytic.z_pad_first_order(fg, p, pr.package, pr.dev),
                                         sigma=np.full(len(fg), 1e-6), r_leak=p["r_leak"])["x"]["C"]
        worst_c = max(worst_c, abs(rr["x"]["C"] / c_true - 1) / rr["rel_se"]["C"])
        worst_chi = max(worst_chi, rr["chi2_red"])
    R.check("KAT-22b", "fit robustness on 30 noisy simulated sweeps: worst |C error| in standard errors",
            worst_c, 4.5, kind="SE")
    R.check("KAT-22c", "fit robustness on the same sweeps: worst reduced chi-square (old guess gave 1.7e4)",
            worst_chi, 1.5, kind="chi2_red")

    mc0 = measure.monte_carlo(pr, n=5, tol={}, seed=1)
    mca = measure.monte_carlo(pr, n=50, seed=7)
    mcb = measure.monte_carlo(pr, n=50, seed=7)
    R.check("KAT-23", "Monte Carlo: zero tolerance = nominal; same seed = same envelope",
            max(rel(mc0["p50"], np.abs(mc0["nominal"])), float(np.max(np.abs(mca["p95"] - mcb["p95"])))), 1e-12)

    # KAT-24/25: instrument drivers against scripted fake SCPI servers (protocol only, no hardware)
    from . import instruments
    zt = analytic.z_port_first_order(fg, p, pr.package, pr.dev)
    gt = fixture.z_to_gamma(zt)
    for kind in ("S5085", "LibreVNA"):
        srv = _FakeVNA(kind, fg, gt, p)
        try:
            cls = instruments.BACKENDS[kind]
            vna = cls("127.0.0.1", srv.port, timeout=5)
            fr, gr = vna.sweep(timeout=5)
            st = vna.settings()
            bad = instruments.check_settings(st, {"start": p["f_start"], "stop": p["f_stop"],
                                                  "points": int(p["n_points"])})
            wrong = instruments.check_settings(st, {"start": 1e6})
            ok = (len(bad) == 0) and (len(wrong) == 1)
            vna.close()
            err = max(float(np.max(np.abs(fr - fg) / fg)), float(np.max(np.abs(gr - gt))))
        finally:
            srv.stop()
        R.check(f"KAT-{24 if kind == 'S5085' else 25}", f"{kind} driver vs a scripted fake server: trace, "
                "settings check, mismatch detection", err + (0 if ok else 1), 1e-9,
                note="protocol per vendor docs; real-instrument check pending")
    sim = instruments.Simulator(pr, seed=3)
    paths = instruments.acquire(sim, {"device_id": "HC00-TI-L01-001", "board": "B01", "state": "00", "vdd": 5.0},
                                os.path.join(scratch, "kat_acq"), n_sweeps=2)
    rec2, _ = measure.load(paths)
    R.check("KAT-26", "acquisition: simulator -> test-plan-named files -> parsed back (2 sweeps)",
            float(sum(not r.meta.get("ok") for r in rec2) + abs(len(rec2) - 2)
                  + sum(r.meta.get("device_id") != "HC00-TI-L01-001" for r in rec2)), 0, kind="wrong records")

    # Diagnostic: the first attempt's failure mode
    fd = np.logspace(5, np.log10(3e9), 200 * 4 + 1)

    def with_choke(ff):
        return 1 / (1 / analytic.z_port_first_order(ff, p, pr.package, pr.dev) + 1 / (0.5 + 2j * np.pi * ff * 10e-6))
    R.info("DIAG-1", "first attempt's topology (10 uH choke at ref plane), dec-200 -> 1601 interp error",
           rel(spice.to_grid(fd, with_choke(fd), fg), with_choke(fg)), "reproduces its ~96% KAT failure")

    hdr = ["test", "what", "metric", "value", "tolerance", "result", "note"]
    import shutil
    shutil.rmtree(scratch, ignore_errors=True)
    with open(os.path.join(out_dir, "kat_report.csv"), "w", newline="") as fh:
        csv.writer(fh).writerows([hdr] + R.rows)
    with open(os.path.join(out_dir, "kat_report.md"), "w") as fh:
        fh.write(f"# Known-answer tests\n\nngspice {ver}, scikit-rf {fixture.rf.__version__}. "
                 f"{sum(r[5] == 'PASS' for r in R.rows)} passed, {R.n_fail} failed.\n\n")
        fh.write("| " + " | ".join(hdr) + " |\n|" + "---|" * len(hdr) + "\n")
        for r in R.rows:
            fh.write("| " + " | ".join(r) + " |\n")
    echo(f"{'ALL PASS' if R.n_fail == 0 else f'{R.n_fail} FAILED'} -> {os.path.join(out_dir, 'kat_report.md')}")
    return R
