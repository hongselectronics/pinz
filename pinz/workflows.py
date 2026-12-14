"""Batch workflows shared by the CLI and the GUI. Each takes a Project and an
output folder and writes Touchstone files, CSV tables and PNG figures."""
import csv
import json
import os
import re

import numpy as np

from . import analytic, fit, fixture, netlists, plotstyle as ps, provenance, spice

VDDS_74HC = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.3, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0]


def tag(pr, models=None):
    s = f"{pr.device}-{pr.package.name.split(' ')[0]}" + (f"-{models}" if models else "")
    return re.sub(r"[^A-Za-z0-9_.-]", "", s)


def vtag(v):
    return f"{v:.1f}".replace(".", "V")


def _w(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{x:.6g}" if isinstance(x, float) else x) for k, x in r.items()})


def _save(fig, path, pr):
    fig.savefig(path, metadata=provenance.png_metadata(pr))


def _start(pr, out):
    os.makedirs(out, exist_ok=True)
    pr.save(os.path.join(out, "project.json"))
    provenance.write(out, pr)
    return provenance.stamp(pr)


def _note(pr, extra=""):
    ill = " ILLUSTRATIVE pin map;" if pr.pinmap()["illustrative"] else ""
    return (f"SIMULATED (pinz) {pr.device} in {pr.package.name};{ill} assumed parameters "
            f"(see project JSON / README){extra}")


# --------------------------------------------------------------- 1st order --
def first_order(pr, out, vdd=5.0, use_spice=True, echo=print):
    st = _start(pr, out)
    p = pr.values()
    fg = spice.vna_grid(p)
    t = tag(pr)
    if use_spice and spice.find_ngspice()[0]:
        fg, z_sma, z_pad, _ = pr.z_first_spice(os.path.join(out, "spice"), f"fo_{t}_PAD", vdd, fg)
        src = "ngspice + feed"
    else:
        _, z_sma = pr.z_first_order(fg, "sma")
        _, z_pad = pr.z_first_order(fg, "pad")
        src = "closed form"
    note = _note(pr, f"; first-order lumped model, VDD = {vdd} V, {src}")
    fixture.write_s1p(os.path.join(out, f"SIM-{t}-fo_SMA"), fg, z_sma, note + "; SMA plane", st)
    fixture.write_s1p(os.path.join(out, f"SIM-{t}-fo_PAD"), fg, z_pad, note + "; VDD pad plane", st)
    s2 = fixture.shunt_through(fg, z_pad, p)
    s2.comments = note + "; two-port shunt-through, DUT shunt at the VDD pad\nprovenance: " + st
    s2.write_touchstone(os.path.join(out, f"SIM-{t}-fo_SHUNT"), form="ri", skrf_comment=False)
    res = fit.find_resonances(fg, z_sma)
    echo(f"1st order ({src}): C_eff(1 MHz) = {fit.c_eff(fg, z_sma) * 1e12:.2f} pF; resonances "
         + ", ".join(f"{r['f'] / 1e6:.1f} MHz ({r['absZ']:.2f} ohm)" for r in res))

    # sensitivity of the first series resonance to +-20 % (Ch. 4)
    base = fit.find_resonances(fg, analytic.z_port_first_order(fg, p, pr.package, pr.dev))[0]
    rows = []
    for k in ["c_die", "r_die", "pin_L", "pin_R", "pin_C", "l_gnd_return", "c_launch", "l_launch", "tl_len"]:
        row = {"parameter": k}
        for s in (0.8, 1.2):
            q, pk = dict(p), pr.package.copy()
            if k.startswith("pin_"):
                attr = k[-1].lower()
                for n in list(pr.pinmap()["vdd"]) + list(pr.pinmap()["vss"]):
                    x = pk.pin(n)
                    pk.pins[n] = fixture_rlc(x, attr, s)
            else:
                q[k] = p[k] * s
            r = fit.find_resonances(fg, analytic.z_port_first_order(fg, q, pk, pr.dev))[0]
            row[f"df_res_pct_{'-' if s < 1 else '+'}20"] = 100 * (r["f"] / base["f"] - 1)
            row[f"dZmin_pct_{'-' if s < 1 else '+'}20"] = 100 * (r["absZ"] / base["absZ"] - 1)
        rows.append(row)
    _w(os.path.join(out, "sensitivity.csv"), rows)

    ps.apply()
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(3, 1, figsize=(ps.COL_W * 1.25, 5.6), sharex=True)
    for zz, lab, col, ls in ((z_sma, "SMA reference plane", ps.BLUE, "-"),
                             (z_pad, "VDD pad (de-embedded target)", ps.ORANGE, "--")):
        ax[0].plot(fg, np.abs(zz), color=col, ls=ls, label=lab)
        ax[1].plot(fg, np.degrees(np.angle(zz)), color=col, ls=ls)
        ax[2].plot(fg, 20 * np.log10(np.abs(fixture.z_to_gamma(zz))), color=col, ls=ls)
    ax[0].set_yscale("log")
    ax[0].set_ylabel("|Z| (ohm)")
    ax[1].set_ylabel("Phase of Z (deg)")
    ax[1].set_yticks([-90, -45, 0, 45, 90])
    ax[2].set_ylabel("|S11| (dB)")
    ax[2].set_xlabel("Frequency")
    ps.hz_axis(ax[2])
    ax[0].legend(loc="lower left")
    ax[0].set_title(f"{pr.device} {pr.package.name.split(' ')[0]}, 1st order: lead L with die C")
    if res:
        ax[0].annotate(f"{res[0]['f'] / 1e6:.0f} MHz, {res[0]['absZ']:.1f} ohm", (res[0]["f"], res[0]["absZ"]),
                       xytext=(0.52, 0.72), textcoords="axes fraction", fontsize=8,
                       arrowprops=dict(arrowstyle="-", lw=0.6, color=ps.GREY))
    for a, l in zip(ax, "abc"):
        ps.panel_letter(a, l, dx=-0.16)
        a.margins(x=0)
    fig.align_ylabels(ax)
    ps.stamp(fig)
    _save(fig, os.path.join(out, "fig1_first_order.png"), pr)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(ps.COL_W, 2.9))
    yy = np.arange(len(rows))[::-1]
    ax.barh(yy + 0.18, [r["df_res_pct_+20"] for r in rows], 0.36, color=ps.BLUE, label="+20 %")
    ax.barh(yy - 0.18, [r["df_res_pct_-20"] for r in rows], 0.36, color=ps.SKY, hatch="///",
            edgecolor="white", lw=0, label="-20 %")
    ax.axvline(0, color="black", lw=0.6)
    for y, r in zip(yy, rows):
        if max(abs(r["df_res_pct_-20"]), abs(r["df_res_pct_+20"])) < 0.05:
            ax.text(0.25, y, "~0 (< 0.05 %)", va="center", fontsize=7, color=ps.GREY)
    ax.set_yticks(yy)
    ax.set_yticklabels([r["parameter"] for r in rows])
    ax.set_xlabel("Shift of first series resonance (%)")
    ax.set_title("Die C, pin L and feed length move the resonance")
    ax.legend(loc="lower right")
    ps.stamp(fig, "SIMULATED, first-order model; pin_* = all VDD/VSS pins")
    _save(fig, os.path.join(out, "fig2_sensitivity.png"), pr)
    plt.close(fig)
    return {"f": fg, "z_sma": z_sma, "z_pad": z_pad, "resonances": res, "sensitivity": rows}


def fixture_rlc(x, attr, s):
    from .packages import RLC
    return RLC(x.r * (s if attr == "r" else 1), x.l * (s if attr == "l" else 1), x.c * (s if attr == "c" else 1))


# --------------------------------------------------------------- 2nd order --
def second_order(pr, out, vdds=None, states=None, models=("generic",), echo=print,
                 progress=None, cancelled=lambda: False):
    """Sweep V_DD x logic state x device-model set. Returns summary rows."""
    fam = pr.family
    vdds = vdds or [v for v in VDDS_74HC if v <= fam.vdd_max] or [fam.vdd_max]
    states = states or pr.dev.states()
    st_ = _start(pr, out)
    p = pr.values()
    fg = spice.vna_grid(p)
    rows, curves = [], {}
    vmax = dict(netlists.VDD_MAX, custom=(pr.custom_models or {}).get("vdd_max") or 1e9)
    jobs = [(m, s, v) for m in models for s in states for v in vdds if v <= vmax.get(m, 1e9)]
    for k, (mdl, st, v) in enumerate(jobs):
        if cancelled():
            echo("cancelled")
            break
        t = tag(pr, mdl)
        name = f"so_{t}_S{st}_{vtag(v)}"
        _, zg, zpad, inf = pr.z_second(os.path.join(out, "spice", mdl), name, v, st, models=mdl, fg=fg)
        curves[(mdl, st, v)] = zg
        cmt = _note(pr, f"; second order ({mdl} devices, {pr.dev.gate}), inputs {st} on all gates, "
                        f"VDD = {v} V, SMA reference plane")
        os.makedirs(os.path.join(out, mdl), exist_ok=True)
        fixture.write_s1p(os.path.join(out, mdl, f"SIM-{t}_S{st}_{vtag(v)}"), fg, zg, cmt, st_)
        res = fit.find_resonances(fg, zg)
        rows.append(dict(models=mdl, state=st, vdd_V=v, c_eff_1MHz_pF=fit.c_eff(fg, zg, 1e6) * 1e12,
                         idd_op_nA=inf["idd_op_A"] * 1e9, n_res=len(res),
                         f_res1_MHz=res[0]["f"] / 1e6 if res else np.nan,
                         absZ_res1=res[0]["absZ"] if res else np.nan,
                         f_res2_MHz=res[1]["f"] / 1e6 if len(res) > 1 else np.nan,
                         absZ_res2=res[1]["absZ"] if len(res) > 1 else np.nan))
        if abs(v - 5.0) < 1e-9 or (v == vdds[-1] and 5.0 not in vdds):
            s2 = fixture.shunt_through(fg, zpad, p)
            s2.comments = cmt.replace("SMA reference plane", "two-port shunt-through") + "\nprovenance: " + st_
            s2.write_touchstone(os.path.join(out, mdl, f"SIM-{t}_S{st}_{vtag(v)}_SHUNT"),
                                form="ri", skrf_comment=False)
        if progress:
            progress(k + 1, len(jobs), f"{mdl} S{st} {v:g} V")
    if not rows:
        return rows
    _w(os.path.join(out, "summary.csv"), rows)

    # state effect: pins/ties (diode-only die) vs transistors + outputs
    dec = []
    vref = 5.0 if 5.0 in vdds else vdds[-1]
    for mdl in models:
        for st in states:
            if (mdl, st, vref) not in curves:
                continue
            nm = f"so_{tag(pr, mdl)}_S{st}_{vtag(vref)}_dio"
            f, z, _ = pr.run_second(os.path.join(out, "spice", mdl, "decomposition"), nm, vref, st,
                                    models=mdl, with_mos=False, with_outputs=False, with_fixture=False)
            dec.append(dict(models=mdl, vdd_V=vref, state=st,
                            c_full_pF=fit.c_eff(fg, curves[(mdl, st, vref)], 1e6) * 1e12,
                            c_diode_only_pF=fit.c_eff(f, z, 1e6) * 1e12))
    for mdl in models:
        sel = [d for d in dec if d["models"] == mdl]
        if not sel:
            continue
        ref = sel[0]
        for d in sel:
            d["mos_and_outputs_pF"] = d["c_full_pF"] - d["c_diode_only_pF"]
            d["dC_vs_first_state_total_pF"] = d["c_full_pF"] - ref["c_full_pF"]
            d["dC_pins_ties_pF"] = d["c_diode_only_pF"] - ref["c_diode_only_pF"]
            d["dC_transistors_outputs_pF"] = d["dC_vs_first_state_total_pF"] - d["dC_pins_ties_pF"]
    if dec:
        _w(os.path.join(out, "state_decomposition.csv"), dec)

    jrows = []
    for mdl in models:
        for st in states:
            sel = [r for r in rows if r["models"] == mdl and r["state"] == st and r["vdd_V"] >= 1.5]
            if len(sel) >= 5:
                jl, _ = fit.fit_junction_law([r["vdd_V"] for r in sel],
                                             np.array([r["c_eff_1MHz_pF"] for r in sel]) * 1e-12)
                jrows.append(dict(models=mdl, state=st, C_fix_pF=jl["C_fix"] * 1e12, C_j0_pF=jl["C_j0"] * 1e12,
                                  V_j_V=jl["V_j"], m=jl["m"], cond=jl["cond"], rms_rel=jl["rms_rel"],
                                  law_fits="yes" if jl["rms_rel"] < 1e-3 and jl["m"] < 0.99 else
                                  "NO: C(V) is not a single junction law (e.g. a floating stack node)"))
    if jrows:
        _w(os.path.join(out, "junction_fit.csv"), jrows)
    _figures_second(pr, out, fg, rows, curves, models, vdds, states, vref)
    echo(f"2nd order: {len(rows)} bias points -> {out}")
    return rows


def _figures_second(pr, out, fg, rows, curves, models, vdds, states, vref):
    ps.apply()
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    st0 = states[0]
    models = [m for m in models if any(k[0] == m for k in curves)]
    name = {"generic": f"Generic {pr.family.name}", "gf180": "GF180MCU 6 V", "sky130": "SKY130 5 V",
            "custom": (pr.custom_models or {}).get("name") or "Custom"}

    fig, ax = plt.subplots(2, len(models), figsize=(ps.PAGE_W, 4.6), sharex=True, sharey="row", squeeze=False)
    sel_v = [v for v in vdds if any(k == (models[0], st0, v) for k in curves)]
    if len(sel_v) > 6:
        sel_v = [sel_v[int(round(i))] for i in np.linspace(0, len(sel_v) - 1, 6)]
    cols = ps.ramp(len(sel_v))
    for j, mdl in enumerate(models):
        for v, c in zip(sel_v, cols):
            if (mdl, st0, v) not in curves:
                continue
            z = curves[(mdl, st0, v)]
            ax[0, j].plot(fg, np.abs(z), color=c, label=f"{v:g} V")
            ax[1, j].plot(fg, np.degrees(np.angle(z)), color=c)
        ax[0, j].set_yscale("log")
        ax[0, j].set_title(f"{name[mdl]} devices" if len(models) > 1 else
                           f"{name[mdl]} devices: first resonance rises with V_DD")
        ps.hz_axis(ax[1, j])
        if len(models) > 2:                       # narrow columns: label every other decade
            ax[1, j].set_xticks([1e5, 1e7, 1e9])
        ax[1, j].set_xlabel("Frequency")
        ax[1, j].set_yticks([-90, 0, 90])
        for a in ax[:, j]:
            a.margins(x=0)
    ax[0, 0].set_ylabel(f"|Z| at SMA plane (ohm)\ninputs {st0}")
    ax[1, 0].set_ylabel("Phase of Z (deg)")
    ax[0, -1].legend(title="V_DD", loc="lower left", ncol=2, fontsize=7, title_fontsize=7)
    for a, l in zip(ax.flat, "abcdefgh"):
        ps.panel_letter(a, l)
    if len(models) > 1:
        fig.suptitle("The first series resonance rises with V_DD", x=0.02, ha="left", fontsize=9)
    ps.stamp(fig, f"SIMULATED {pr.device} {pr.package.name.split(' ')[0]}, assumed parameters")
    _save(fig, os.path.join(out, "fig3_second_order_vdd_sweep.png"), pr)
    plt.close(fig)

    sty = list(ps.STATE_STYLE.values())
    fig, ax = plt.subplots(1, 2, figsize=(ps.PAGE_W, 2.8))
    for mdl in models:
        ls = ps.MODEL_STYLE[mdl][0]
        for i, st in enumerate(states):
            col, _, mk = sty[i % 4]
            sel = [r for r in rows if r["models"] == mdl and r["state"] == st]
            vv = [r["vdd_V"] for r in sel]
            kw = dict(ls=ls, marker=mk, ms=3.5, color=col, mfc=col if mdl == "generic" else "white")
            ax[0].plot(vv, [r["c_eff_1MHz_pF"] for r in sel], **kw)
            ax[1].plot(vv, [r["f_res1_MHz"] for r in sel], **kw)
    ax[0].set_ylabel("C_eff at 1 MHz (pF)")
    ax[1].set_ylabel("Lowest series resonance (MHz)")
    for a in ax:
        a.set_xlabel("V_DD (V)")
        a.margins(0.04)
    ax[0].set_title("C falls with V_DD; gate C turns on near V_t")
    ax[1].set_title("Lowest resonance tracks C_eff")
    h = [Line2D([], [], color=sty[i % 4][0], marker=sty[i % 4][2], ls="-", ms=4, label=f"inputs {s}")
         for i, s in enumerate(states)]
    h += [Line2D([], [], color="black", ls=ps.MODEL_STYLE[m][0], marker="o", ms=4,
                 mfc="black" if m == "generic" else "white", label=name[m]) for m in models]
    fig.legend(handles=h, loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=6, fontsize=7)
    for a, l in zip(ax, "ab"):
        ps.panel_letter(a, l, dx=-0.16)
    fig.tight_layout()
    ps.stamp(fig, f"SIMULATED {pr.device} {pr.package.name.split(' ')[0]}, assumed parameters")
    _save(fig, os.path.join(out, "fig4_ceff_fres_vs_vdd.png"), pr)
    plt.close(fig)

    if len(states) > 1:
        fig, ax = plt.subplots(1, 2 if len(states) > 2 else 1, figsize=(ps.PAGE_W, 2.7), squeeze=False)
        ax = ax[0]
        for mdl in models:
            ls = ps.MODEL_STYLE[mdl][0]
            z0 = curves.get((mdl, st0, vref))
            if z0 is None:
                continue
            for i, st in enumerate(states[1:], start=1):
                d = 100 * (np.abs(curves[(mdl, st, vref)]) / np.abs(z0) - 1)
                ax[0].plot(fg, np.clip(d, -30, 30), color=sty[i % 4][0], ls=ls, lw=1.0)
            if len(states) > 2:
                d = 100 * (np.abs(curves[(mdl, states[2], vref)]) / np.abs(curves[(mdl, states[1], vref)]) - 1)
                ax[1].plot(fg, np.clip(d, -3, 3), color="black", ls=ls, lw=1.0)
        lo = np.abs([np.abs(curves[(m, states[1], vref)]) / np.abs(curves[(m, st0, vref)]) - 1
                     for m in models])[:, fg < 100e6]
        ax[0].set_title(f"States vs {st0}: {100 * np.median(lo):.0f} % below 100 MHz")
        ax[0].set_ylabel("Change in |Z| (%)")
        if len(states) > 2:
            lo2 = np.abs([np.abs(curves[(m, states[2], vref)]) / np.abs(curves[(m, states[1], vref)]) - 1
                          for m in models])[:, fg < 100e6]
            ax[1].set_title(f"{states[2]} vs {states[1]} (same pin ties): "
                            f"{100 * np.median(lo2):.1f} % below 100 MHz")
        for a, L in zip(ax, (30, 3)):
            a.axhline(0, color=ps.GREY, lw=0.5)
            a.set_ylim(-L * 1.05, L * 1.05)
            ps.hz_axis(a)
            a.set_xlabel("Frequency")
            a.margins(x=0)
        h = [Line2D([], [], color=sty[i % 4][0], label=f"{s} vs {st0}") for i, s in enumerate(states) if i]
        h += [Line2D([], [], color="black", ls=ps.MODEL_STYLE[m][0], label=name[m]) for m in models]
        fig.legend(handles=h, loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=5, fontsize=7)
        for a, l in zip(ax, "ab"):
            ps.panel_letter(a, l, dx=-0.14)
        fig.tight_layout()
        ps.stamp(fig, f"SIMULATED, {vref:g} V, SMA plane; curves clipped at the axis limits near resonances")
        _save(fig, os.path.join(out, "fig5_state_effect.png"), pr)
        plt.close(fig)


# ----------------------------------------------------------- fit / compare --
def load_oneport(path):
    n = fixture.rf.Network(path)
    if n.nports == 2:          # shunt-through: Z from S21 (no fixture correction here)
        return n.f, fixture.z_from_shunt_s21(n.s[:, 1, 0]), n
    return n.f, fixture.z_of(n), n


def fit_compare(pr, dut_path, out, deembed="model", coupons=None, coupon_parasitics=None,
                fmin=None, fmax="auto", model_path=None, label=None, echo=print):
    """Load a measured (or simulated) .s1p at the SMA plane, de-embed the fixture
    ('model': the project's launch+feed model; 'coupons': on-board SOL coupon
    files; 'none'), fit the first-order pad-plane model, and plot model vs data."""
    _start(pr, out)
    p = pr.values()
    f, z_meas, _ = load_oneport(dut_path)
    if deembed == "model":
        z_pad = fixture.z_of(fixture.deembed(fixture.fixture_net(f, p), fixture.oneport(f, z_meas)))
    elif deembed == "coupons":
        meas = [fixture.rf.Network(coupons[k]).interpolate(fixture.freq(f)) for k in ("open", "short", "load")]
        ideals = fixture.coupon_ideals(f, **(coupon_parasitics or {}))
        z_pad = fixture.z_of(fixture.coupon_cal(meas, ideals).apply_cal(fixture.oneport(f, z_meas)))
    else:
        z_pad = z_meas
    if fmax == "auto":
        # a lumped single-resonance model cannot follow the pin-network resonances
        # above the first one: fit up to the geometric mean of resonances 1 and 2
        fmax = fit.auto_fmax(f, z_pad)
    r = fit.fit_first_order(f, z_pad, r_leak=p["r_leak"], fmin=fmin, fmax=fmax)
    base = os.path.splitext(os.path.basename(dut_path))[0]
    try:                                   # relative to the output folder: portable between machines
        inp = os.path.relpath(dut_path, out)
    except ValueError:                     # different Windows drives
        inp = dut_path
    res = {"input": inp, "deembed": deembed, "fmin": fmin, "fmax": fmax, "chi2_red": r["chi2_red"],
           "poorly_identified": r["poorly_identified"],
           "params": {k: {"value": r["x"][k], "rel_se": r["rel_se"][k], "ci95": r["ci95"][k]} for k in r["names"]},
           "corr": r["corr"].tolist(), "resonances": fit.find_resonances(f, z_pad)}
    with open(os.path.join(out, f"fit_{base}.json"), "w") as fh:
        json.dump(res, fh, indent=2, default=float)
    echo(f"fit {base} ({'full band' if fmax is None else f'up to {fmax / 1e6:.0f} MHz'}): " + ", ".join(f"{k}={r['x'][k]:.4g} (+-{100 * r['rel_se'][k]:.2g}%)" for k in r["names"])
         + f"; chi2_red={r['chi2_red']:.3g}")
    if r["poorly_identified"]:
        echo(f"  poorly identified: {r['poorly_identified']}")

    ps.apply()
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(3, 1, figsize=(ps.COL_W * 1.3, 5.8), sharex=True,
                           gridspec_kw={"height_ratios": [2, 1.4, 1]})
    lab = label or base
    ax[0].plot(f, np.abs(z_pad), color=ps.GREY, lw=2.2, alpha=0.6, label=f"{lab} (pad plane)")
    ax[0].plot(r["f"], np.abs(r["z_fit"]), color=ps.VERMIL, lw=1.0, label="1st-order fit")
    ax[1].plot(f, np.degrees(np.angle(z_pad)), color=ps.GREY, lw=2.2, alpha=0.6)
    ax[1].plot(r["f"], np.degrees(np.angle(r["z_fit"])), color=ps.VERMIL, lw=1.0)
    if model_path:
        fm, zm, _ = load_oneport(model_path)
        zm = fixture.z_of(fixture.deembed(fixture.fixture_net(fm, p), fixture.oneport(fm, zm)))
        ax[0].plot(fm, np.abs(zm), color=ps.BLUE, ls="--", lw=1.0, label="model file")
    g_meas = fixture.z_to_gamma(np.interp(np.log(r["f"]), np.log(f), z_pad.real)
                                + 1j * np.interp(np.log(r["f"]), np.log(f), z_pad.imag))
    g_fit = fixture.z_to_gamma(r["z_fit"])
    ax[2].plot(r["f"], np.abs(g_fit - g_meas) / fit.sigma_gamma(r["f"], g_meas), color="black", lw=0.8)
    ax[2].axhline(1, color=ps.GREY, lw=0.6, ls=":")
    ax[0].set_yscale("log")
    ax[0].set_ylabel("|Z| (ohm)")
    ax[1].set_ylabel("Phase (deg)")
    ax[1].set_ylim(-185, 185)
    ax[1].set_yticks([-180, -90, 0, 90, 180])
    ax[2].set_ylabel("|dGamma| / sigma")
    ax[2].set_yscale("log")
    ax[2].set_xlabel("Frequency")
    ps.hz_axis(ax[2])
    ax[0].legend(loc="lower left", fontsize=7)
    x = r["x"]
    ax[0].set_title(f"C = {x['C'] * 1e12:.2f} pF, L_s = {x['L_s'] * 1e9:.2f} nH, R_s = {x['R_s']:.2f} ohm")
    for a, l in zip(ax, "abc"):
        ps.panel_letter(a, l, dx=-0.17)
        a.margins(x=0)
    fig.align_ylabels(ax)
    if fmax:
        for a in ax:
            a.axvspan(fmax, f[-1], color=ps.GREY, alpha=0.08, lw=0)
        ax[2].text(fmax * 1.05, 0.9, "not fitted", transform=ax[2].get_xaxis_transform(), fontsize=7,
                   color=ps.GREY, va="top")
    ps.stamp(fig, f"de-embedding: {deembed}; sigma = ACM2509/S5085 spec placeholder")
    _save(fig, os.path.join(out, f"fig6_fit_{base}.png"), pr)
    plt.close(fig)
    return r, f, z_pad


def demo_pseudo_measurement(pr, out, models="gf180", state=None, vdd=5.0, seed=1):
    """A SIMULATED stand-in for a measurement (2nd-order model + noise at the
    placeholder sigma), to exercise de-embedding and fitting before TP-2 data."""
    state = state or pr.dev.states()[0]
    p = pr.values()
    fg = spice.vna_grid(p)
    st_ = _start(pr, out)
    _, z_sma, _, _ = pr.z_second(os.path.join(out, "spice"), f"pseudo_{tag(pr, models)}", vdd, state,
                                 models=models, fg=fg)
    g = fixture.z_to_gamma(z_sma)
    rng = np.random.default_rng(seed)
    g = g + fit.sigma_gamma(fg, g) * (rng.standard_normal(len(fg)) + 1j * rng.standard_normal(len(fg))) / np.sqrt(2)
    path = fixture.write_s1p(os.path.join(out, f"PSEUDO-{tag(pr, models)}_S{state}_{vtag(vdd)}"), fg,
                             fixture.gamma_to_z(g),
                             f"SIMULATED PSEUDO-MEASUREMENT (not measured): 2nd-order {models}, inputs {state}, "
                             f"VDD = {vdd} V, noise at the placeholder sigma", st_)
    return path


# ------------------------------------------------------- bias-tee residual --
def biastee(pr, out, echo=print):
    """Bias-tee (Lotus BT50M8G0P3A16V topology) study: (a) error left when the DC
    port is terminated differently at calibration and measurement; (b) error-box
    transmission |S21|^2, which divides the raw VNA error in the corrected Gamma."""
    _start(pr, out)
    p = pr.values()
    fg = spice.vna_grid(p)
    _, zt = pr.z_first_order(fg, "sma")
    zm = p["sup_r_meas"] + 2j * np.pi * fg * p["sup_l_meas"]
    cases = [("Cal: supply open; meas: JS220 18 uA range (1111 ohm)", {}),
             ("Cal: supply open; meas: JS220 high range (~0.1 ohm)", {"sup_r_meas": 0.1})]
    ps.apply()
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 1, figsize=(ps.COL_W * 1.3, 4.8), sharex=True)
    rows = []
    bands = {"0.1-10MHz": fg < 10e6, "10-50MHz": (fg >= 10e6) & (fg < 50e6), "0.05-3GHz": fg >= 50e6}
    for (lab, ov), col, ls in zip(cases, (ps.VERMIL, ps.ORANGE), ("-", "--")):
        q = dict(p)
        q.update(ov)
        e = np.abs(fixture.biastee_residual(fg, zt, q) / zt - 1) * 100
        ax[0].plot(fg, np.maximum(e, 1e-6), color=col, ls=ls, label=lab)
        rows.append({"case": lab, **{f"max_err_pct_{k}": float(e[m].max()) for k, m in bands.items()}})
    q = dict(p)
    q["sup_r_cal"] = p["sup_r_meas"]
    q["sup_l_meas"] = 0.0
    q["sup_r_meas"] = p["sup_r_meas"]
    e = np.abs(fixture.biastee_residual(fg, zt, q) / zt - 1) * 100
    rows.append({"case": "Cal and meas with the same DC-port termination",
                 **{f"max_err_pct_{k}": float(e[m].max()) for k, m in bands.items()}})
    ax[0].plot(fg, np.maximum(e, 1e-6), color=ps.BLUE, ls=":", label="Same DC-port termination at cal and meas")
    ax[0].set_yscale("log")
    ax[0].set_ylabel("|Z| error (%)")
    ax[0].set_ylim(1e-6, 300)
    ax[0].set_title("Match the DC-port termination; mind the 50 MHz rating")
    ax[0].legend(loc="lower left", fontsize=7)
    # error-box transmission with the measurement-time termination
    eb = fixture.biastee_errorbox(fg, p, zm)
    t = np.abs(eb.s[:, 1, 0] * eb.s[:, 0, 1])
    ax[1].plot(fg, 10 * np.log10(t), color="black")
    ax[1].axhline(-2.0, color=ps.GREY, lw=0.6, ls=":")
    ax[1].text(60e6, -1.9, "datasheet IL 1.0 dB typ.\n(2 dB round trip), >= 50 MHz",
               fontsize=7, color=ps.GREY, va="bottom")
    ax[1].axvspan(fg[0], 50e6, color=ps.GREY, alpha=0.08, lw=0)
    ax[1].text(3e5, 0.05, "below the rated band", transform=ax[1].get_xaxis_transform(), fontsize=7, color=ps.GREY)
    ax[1].set_ylabel("|S21 S12| of error box (dB)")
    ax[1].set_xlabel("Frequency")
    ps.hz_axis(ax[1])
    for a, l in zip(ax, "ab"):
        a.margins(x=0)
        ps.panel_letter(a, l, dx=-0.17)
    fig.align_ylabels(ax)
    ps.stamp(fig, "Lotus BT50M8G0P3A16V topology; L, C values ASSUMED (not in the datasheet); measure in TP-1")
    _save(fig, os.path.join(out, "fig7_biastee_residual.png"), pr)
    plt.close(fig)
    for k, m in bands.items():
        rows.append({"case": f"error-box |S21 S12| min, {k} (dB)",
                     **{f"max_err_pct_{kk}": float("nan") for kk in bands}, "min_dB": float(10 * np.log10(t[m].min()))})
    for r in rows:
        r.setdefault("min_dB", float("nan"))
    _w(os.path.join(out, "biastee_residual.csv"), rows)
    for r in rows:
        if r["case"].startswith("error-box"):
            echo(f"bias tee: {r['case']}: {r['min_dB']:.1f} dB")
        else:
            echo(f"bias tee: {r['case']}: max |Z| error " + ", ".join(
                f"{k[12:]} {v:.3g} %" for k, v in r.items() if k.startswith("max_err")))
    return rows
