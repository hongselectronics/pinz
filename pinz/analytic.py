"""Closed-form references (independent of ngspice): the first-order model, the
fixture ABCD, and a hand calculation of the junction capacitance."""
import numpy as np

from .netlists import td_line
from .params import derived


def line_abcd(f, z0, td):
    """Lossless TEM line, ABCD per frequency, shape (n, 2, 2)."""
    bl = 2 * np.pi * f * td
    c, s = np.cos(bl), np.sin(bl)
    a = np.empty((len(f), 2, 2), complex)
    a[:, 0, 0], a[:, 0, 1], a[:, 1, 0], a[:, 1, 1] = c, 1j * z0 * s, 1j * s / z0, c
    return a


def line_abcd_lossy(f, p):
    """Feed line with loss: gamma = alpha_c + alpha_d + j beta, with
    alpha_c = R'(f) / (2 Z0), R'(f) = tl_r_1ghz * sqrt(f / 1 GHz) (skin effect) and
    alpha_d = pi f sqrt(eeff) tan(delta) / c. Low-loss approximation: Z0 stays real.
    Reduces exactly to line_abcd() when tl_tand = tl_r_1ghz = 0."""
    f = np.asarray(f, float)
    z0, ln, ee = p["tl_z0"], p["tl_len"], p["tl_eeff"]
    beta = 2 * np.pi * f * np.sqrt(ee) / 299792458.0
    a_c = p.get("tl_r_1ghz", 0.0) * np.sqrt(f / 1e9) / (2 * z0)
    a_d = np.pi * f * np.sqrt(ee) * p.get("tl_tand", 0.0) / 299792458.0
    gl = (a_c + a_d + 1j * beta) * ln
    ch, sh = np.cosh(gl), np.sinh(gl)
    a = np.empty((len(f), 2, 2), complex)
    a[:, 0, 0], a[:, 0, 1], a[:, 1, 0], a[:, 1, 1] = ch, z0 * sh, sh / z0, ch
    return a


def fixture_abcd(f, p):
    """Reference plane -> VDD pad: shunt C_launch, series L_launch, (lossy) line."""
    f = np.asarray(f, float)
    jw = 2j * np.pi * f
    n = len(f)
    sh = np.zeros((n, 2, 2), complex)
    sh[:, 0, 0] = sh[:, 1, 1] = 1
    sh[:, 1, 0] = jw * p["c_launch"]
    se = np.zeros((n, 2, 2), complex)
    se[:, 0, 0] = se[:, 1, 1] = 1
    se[:, 0, 1] = jw * p["l_launch"]
    return sh @ se @ line_abcd_lossy(f, p)


def zin_abcd(abcd, zl):
    return (abcd[:, 0, 0] * zl + abcd[:, 0, 1]) / (abcd[:, 1, 0] * zl + abcd[:, 1, 1])


def supply_nets(pkg, dev):
    """Effective (R, L, C) of the VDD pins and of the VSS pins (parallel, mutual k)."""
    m = dev.pinout(pkg)
    return pkg.net(m["vdd"]), pkg.net(m["vss"])


def z_pad_first_order(f, p, pkg, dev):
    """Impedance at the board VDD net (pad), first-order model."""
    f = np.asarray(f, float)
    jw = 2j * np.pi * f
    m = dev.pinout(pkg)
    z_die = 1 / (1 / (p["r_die"] + 1 / (jw * p["c_die"])) + 1 / p["r_leak"])
    z_ser = (pkg.z_net(m["vdd"], f) + z_die + pkg.z_net(m["vss"], f) + jw * p["l_gnd_return"])
    y = 1 / z_ser + jw * (pkg.net(m["vdd"]).c + p["c_decap"])
    return 1 / y


def z_port_first_order(f, p, pkg, dev):
    return zin_abcd(fixture_abcd(f, p), z_pad_first_order(f, p, pkg, dev))


def first_order_totals(p, pkg, dev):
    """What a fit of the pad-plane model should return (identifiable totals)."""
    nv, ns = supply_nets(pkg, dev)
    return dict(C=p["c_die"], L_s=nv.l + ns.l + p["l_gnd_return"],
                R_s=nv.r + ns.r + p["r_die"], C_p=nv.c + p["c_decap"])


# ---- hand calculation of the junction capacitance (diode-only variant) ----
def cj(c0, v_rev, vj, m):
    return c0 / (1 + v_rev / vj) ** m


def c_lf_diode_only_generic(p, pkg, dev, vdd, state):
    """Low-frequency VDD-VSS capacitance of the 2nd-order GENERIC die with the
    MOSFETs and output cells removed (with_mos=False, with_outputs=False).
    Mirrors the netlist element by element (README, KAT-10)."""
    m = dev.pinout(pkg)
    c = cj(derived(p)["cj_nw_generic"], vdd, 0.6, 0.33)     # n-well / p-sub
    c += cj(3e-4 * p["a_clamp"], vdd, 0.8, 0.45)            # VDD-VSS clamp
    c += p["c_int"] + pkg.net(m["vdd"]).c + p["c_decap"]    # linear die C, VDD pin C
    for ins, _ in m["gates"]:
        for q, lvl in zip(ins, state):
            if lvl == "1":   # pin at VDD: n+/p-sub diode reversed; pad C and pin C across
                c += cj(3e-4 * p["a_esd_io"], vdd, 0.8, 0.45) + p["c_pad"] + pkg.pin(q).c
            else:            # pin at VSS: p+/n-well diode reversed
                c += cj(5e-4 * p["a_esd_io"], vdd, 0.8, 0.45)
    return c
