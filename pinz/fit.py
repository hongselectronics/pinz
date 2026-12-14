"""Weighted least-squares fit of the first-order lumped model, resonance
detection, and a junction-law fit of C(V_DD).

Identifiability: from a one-port measurement only the totals of series R and
series L are identifiable (R_vdd + R_die + R_vss, L_vdd + L_vss + L_gnd_return),
and R_leak is unobservable above a few kHz (|1/(wC)| << R_leak). The fitted
pad-plane model is therefore

    Z_pad = 1 / ( j w C_p + 1 / ( R_s + j w L_s + 1/(j w C) || R_leak ) )

with R_leak fixed (from the JS220 I_DDQ), as Ch. 4 prescribes: parameters the
data cannot identify are fixed or removed.
"""
import numpy as np
from scipy.optimize import least_squares
from scipy.signal import find_peaks

from .fixture import z_to_gamma

FIT_NAMES = ["C", "L_s", "R_s", "C_p"]


def z_pad_model(f, C, L_s, R_s, C_p, R_leak=500e6):
    jw = 2j * np.pi * f
    z_c = 1 / (jw * C + 1 / R_leak)
    return 1 / (jw * C_p + 1 / (R_s + jw * L_s + z_c))


def sigma_gamma(f, gamma):
    """PLACEHOLDER uncertainty of a corrected reflection, from the ACM2509
    effective system data and S5085 trace noise (Test_Plan 5.1.1). These are
    specification bounds, used as 1-sigma weights until the TP-1 GUM budget
    exists. Returned value is the rms of the complex error |dGamma| (split
    equally between real and imaginary parts in the fit). Residual directivity and tracking dominate for |Gamma| ~ 1."""
    f = np.asarray(f)
    g = np.abs(gamma)
    d_db = np.where(f < 1e6, 36.0, 46.0)
    t_db = np.where(f < 1e6, 0.15, 0.04)
    n_db = np.where(f < 300e3, 0.050, 0.002)
    return np.sqrt(10 ** (-d_db / 10) + (g * (10 ** (t_db / 20) - 1)) ** 2
                   + (g * (10 ** (n_db / 20) - 1)) ** 2)


def initial_guess(f, z):
    y = 1 / z
    band = (f > 1e6) & (f < 10e6)
    C = np.median(np.imag(y[band]) / (2 * np.pi * f[band]))
    r = main_resonances(f, z)       # the clear resonances: noise on measured data makes small minima
    f0 = r[0]["f"] if r else 300e6
    return dict(C=max(C, 1e-13), L_s=1 / ((2 * np.pi * f0) ** 2 * max(C, 1e-13)),
                R_s=max(np.min(np.abs(z)), 0.05), C_p=0.5e-12)


def fit_first_order(f, z_meas, sigma=None, x0=None, r_leak=500e6, fmin=None, fmax=None):
    """Fit C, L_s, R_s, C_p to a pad-plane impedance. Returns a dict with the
    estimates, standard errors, 95% intervals, the correlation matrix, the
    reduced chi-square and the model curve."""
    f = np.asarray(f)
    m = np.ones(len(f), bool)
    if fmin:
        m &= f >= fmin
    if fmax:
        m &= f <= fmax
    fz, zz = f[m], np.asarray(z_meas)[m]
    g_meas = z_to_gamma(zz)
    s = sigma_gamma(fz, g_meas) if sigma is None else np.asarray(sigma)[m]
    x0 = x0 or initial_guess(fz, zz)
    q0 = np.log([x0[k] for k in FIT_NAMES])

    def resid(q):
        g = z_to_gamma(z_pad_model(fz, *np.exp(q), R_leak=r_leak))
        d = (g - g_meas) / (s / np.sqrt(2))      # s is the complex-magnitude rms
        return np.concatenate([d.real, d.imag])

    sol = least_squares(resid, q0, method="trf", x_scale="jac", max_nfev=5000)
    dof = max(2 * len(fz) - len(q0), 1)
    chi2r = float(np.sum(sol.fun ** 2) / dof)
    J = sol.jac
    cov_q = np.linalg.pinv(J.T @ J) * max(chi2r, 1.0)
    se_q = np.sqrt(np.diag(cov_q))
    corr = cov_q / np.outer(se_q, se_q)
    est = np.exp(sol.x)
    out = {"names": FIT_NAMES, "x": dict(zip(FIT_NAMES, est)),
           "rel_se": dict(zip(FIT_NAMES, se_q)),           # log-space SE = relative SE
           "ci95": {k: (v * np.exp(-1.96 * e), v * np.exp(1.96 * e))
                    for k, v, e in zip(FIT_NAMES, est, se_q)},
           "corr": corr, "chi2_red": chi2r, "success": bool(sol.success),
           "f": fz, "z_fit": z_pad_model(fz, *est, R_leak=r_leak)}
    out["poorly_identified"] = [FIT_NAMES[i] for i in range(len(FIT_NAMES))
                                if se_q[i] > 0.2 or np.any(np.abs(np.delete(corr[i], i)) > 0.98)]
    return out


def find_resonances(f, z, prominence=0.15, fmin=10e6):
    """Series resonances = local minima of |Z| above fmin (ln-|Z| prominence)."""
    f = np.asarray(f)
    m = f >= fmin
    lz = np.log(np.abs(z[m]))
    idx, props = find_peaks(-lz, prominence=prominence)
    out = []
    fm, lf = f[m], np.log(f[m])
    for i, pr in zip(idx, props["prominences"]):
        fr, zr = fm[i], lz[i]
        if 0 < i < len(lz) - 1:           # parabolic refinement in (ln f, ln|Z|)
            x, y = lf[i - 1:i + 2], lz[i - 1:i + 2]
            a, b, c = np.polyfit(x - x[1], y, 2)
            if a > 0:
                dx = -b / (2 * a)
                if abs(dx) <= abs(x[2] - x[0]):
                    fr, zr = np.exp(x[1] + dx), c - b * b / (4 * a)
        out.append({"f": float(fr), "absZ": float(np.exp(zr)), "prominence_ln": float(pr)})
    return out


def main_resonances(f, z, n=4, rel=0.3, **kw):
    """The clear series resonances: minima whose prominence is at least `rel` of the
    largest one (noise on measured data makes many small minima), at most n, by f."""
    res = find_resonances(f, z, **kw)
    if not res:
        return []
    top = max(r["prominence_ln"] for r in res)
    res = [r for r in res if r["prominence_ln"] >= rel * top]
    return sorted(sorted(res, key=lambda r: -r["prominence_ln"])[:n], key=lambda r: r["f"])


def auto_fmax(f, z):
    """Upper fit limit for the lumped model: geometric mean of the first two clear series
    resonances; None (the full band) when there are fewer than two."""
    rs = main_resonances(f, z)
    return float(np.sqrt(rs[0]["f"] * rs[1]["f"])) if len(rs) > 1 else None


def c_eff(f, z, f0=1e6):
    """Effective shunt capacitance Im(Y)/w at f0 (log-interpolated)."""
    y = 1 / np.asarray(z)
    b = np.interp(np.log(f0), np.log(f), np.imag(y))
    return b / (2 * np.pi * f0)


def fit_junction_law(v, c):
    """C(V) = C_fix + C_j0 / (1 + V/V_j)^m, the bias dependence of reverse-biased
    junctions plus a fixed part. Fit only above the MOS threshold (the gate C
    turns on below ~1 V and breaks this law). C_fix and C_j0 trade off against
    V_j and m over a few volts, so the result also carries the Jacobian condition
    number in scaled units; with noisy data, fix m or V_j if it is large.
    Returns (dict, curve function)."""
    v, c = np.asarray(v, float), np.asarray(c, float)

    def model(q, vv):
        cf, cj0, vj, mm = q
        return cf + cj0 / (1 + vv / vj) ** mm

    sc = np.array([c.max(), c.max(), 1.0, 1.0])
    sol = None
    for frac in (0.3, 0.5, 0.1):                        # multi-start: the valley is long
        for vj0, m0 in ((0.6, 0.35), (0.5, 0.3), (1.0, 0.5)):
            q0 = np.array([frac * c.min(), c.max() - frac * c.min(), vj0, m0])
            s = least_squares(lambda q: (model(q * sc, v) - c) / c.max(), q0 / sc,
                              bounds=([0, 0, 0.1, 0.05], [np.inf, np.inf, 3.0, 1.0]),
                              ftol=1e-15, xtol=1e-15, gtol=1e-15, max_nfev=20000)
            if sol is None or s.cost < sol.cost:
                sol = s
    q = sol.x * sc
    out = dict(zip(["C_fix", "C_j0", "V_j", "m"], q))
    out["cond"] = float(np.linalg.cond(sol.jac))
    out["rms_rel"] = float(np.sqrt(np.mean(((model(q, v) - c) / c) ** 2)))
    return out, (lambda vv: model(q, vv))
