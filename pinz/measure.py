"""Measured-data analysis: test-plan file names, grouping, device-level statistics,
uncertainty bands, group comparison, verification standards, batch fitting and
Monte Carlo model envelopes.

Test-plan rules built in (Test_Plan sec. 4.2 and 9):
  * file names  <DeviceID>_<BoardID>_<State>_<Vdd>_<Instr>_<YYYYMMDDThhmmss>_<sweep>.s1p
  * repeated sweeps of one IC are NOT extra samples: statistics average the sweeps
    of each device first, then describe the spread ACROSS devices (n = devices).
"""
import csv
import datetime
import os
import re
from dataclasses import dataclass, field

import numpy as np

from . import analytic, fit, fixture, packages, spice

Z0 = 50.0
NAME_RE = re.compile(r"^(?P<dev>[A-Za-z0-9]+(?:-[A-Za-z0-9]+){1,3})_(?P<board>[^_]+)_(?P<state>[^_]+)_"
                     r"(?P<vdd>[^_]+)_(?P<instr>[^_]+)_(?P<ts>\d{8}T\d{6})_(?P<sweep>\d+)$")


def parse_vdd(s):
    """'5V0' -> 5.0, '3V3' -> 3.3, '5.0V' -> 5.0, '0V' -> 0.0, 'UNP' -> 0.0; None if unreadable."""
    t = s.strip().upper()
    if t in ("UNP", "UNPOWERED", "OFF"):
        return 0.0
    m = re.match(r"^(\d+)V(\d*)$", t)
    if m:
        return float(f"{m.group(1)}.{m.group(2) or 0}")
    m = re.match(r"^(\d+(?:\.\d+)?)V?$", t)
    return float(m.group(1)) if m else None


def parse_name(path):
    """Metadata from a test-plan file name; meta['ok'] is False when the name does not follow it."""
    stem = os.path.splitext(os.path.basename(path))[0]
    m = NAME_RE.match(stem)
    meta = {"file": os.path.basename(path), "ok": bool(m)}
    if not m:
        return meta
    dev = m.group("dev")
    parts = dev.split("-")
    meta.update(device_id=dev, board=m.group("board"), instr=m.group("instr"), sweep=int(m.group("sweep")),
                timestamp=datetime.datetime.strptime(m.group("ts"), "%Y%m%dT%H%M%S"),
                vdd=parse_vdd(m.group("vdd")),
                state=m.group("state")[1:] if re.match(r"^S[01]+$", m.group("state")) else m.group("state"))
    if parts[0].upper() == "SUR":
        meta.update(family="SUR", mfr=None, lot=parts[1] if len(parts) > 2 else None, serial=parts[-1])
    else:
        meta.update(family=parts[0], mfr=parts[1] if len(parts) > 2 else None,
                    lot=parts[2] if len(parts) > 3 else None, serial=parts[-1])
    return meta


@dataclass
class Record:
    path: str
    f: np.ndarray
    z: np.ndarray                    # at the SMA reference plane
    meta: dict = field(default_factory=dict)

    @property
    def label(self):
        m = self.meta
        if m.get("ok"):
            return f"{m['device_id']} S{m['state']} {m['vdd']:g}V #{m['sweep']}"
        return m.get("file", os.path.basename(self.path))


def load(paths, grid=None):
    """Load Touchstone files onto one frequency grid (the first file's, or `grid`).
    A file on a different grid is interpolated in log f; one that does not cover
    the grid is rejected with a message."""
    recs, problems = [], []
    for p in paths:
        try:
            f, z, _ = _load_one(p)
        except Exception as e:                                   # noqa: BLE001
            problems.append((p, str(e)))
            continue
        if grid is None:
            grid = f
        if len(f) != len(grid) or np.max(np.abs(f / grid - 1)) > 1e-9:
            if f.min() > grid.min() * (1 + 1e-9) or f.max() < grid.max() * (1 - 1e-9):
                problems.append((p, "frequency range does not cover the common grid"))
                continue
            z = spice.to_grid(f, z, grid)
        recs.append(Record(p, np.asarray(grid), z, parse_name(p)))
    return recs, problems


def _load_one(path):
    from .workflows import load_oneport
    return load_oneport(path)


def group(recs, keys=("family", "mfr", "state", "vdd")):
    """{key tuple: [Record]}; records whose names do not parse go under ('ungrouped',)."""
    out = {}
    for r in recs:
        k = tuple(r.meta.get(x) for x in keys) if r.meta.get("ok") else ("ungrouped",)
        out.setdefault(k, []).append(r)
    return out


def device_means(recs):
    """Average the sweeps of each IC: {device_id or file: Z}. The average is taken in
    Gamma (where VNA noise is additive), then converted to Z: near an open port a plain
    mean of Z is dominated by the noisiest sweep, because Z = Z0(1+G)/(1-G) blows up."""
    by = {}
    for r in recs:
        by.setdefault(r.meta.get("device_id") or r.meta.get("file"), []).append(fixture.z_to_gamma(r.z))
    return {k: fixture.gamma_to_z(np.mean(v, axis=0)) for k, v in by.items()}


def summary(recs):
    """Device-level statistics of |Z| (log scale) and phase: n = distinct devices.
    Returns dict f, n_devices, n_sweeps, z_mean (device means averaged in Gamma),
    absz_gmean, absz_lo, absz_hi (geometric mean x/÷ one SD across devices),
    log_sd (SD of ln|Z| across devices), phase_sd_deg."""
    dm = device_means(recs)
    zs = np.array(list(dm.values()))
    lz = np.log(np.abs(zs))
    mu = lz.mean(axis=0)
    sd = lz.std(axis=0, ddof=1) if len(zs) > 1 else np.zeros_like(mu)
    ph = np.unwrap(np.angle(zs), axis=1)
    z_mean = fixture.gamma_to_z(fixture.z_to_gamma(zs).mean(axis=0))
    return {"f": recs[0].f, "n_devices": len(zs), "n_sweeps": len(recs), "z_mean": z_mean,
            "absz_gmean": np.exp(mu), "absz_lo": np.exp(mu - sd), "absz_hi": np.exp(mu + sd), "log_sd": sd,
            "phase_sd_deg": np.degrees(ph.std(axis=0, ddof=1)) if len(zs) > 1 else np.zeros_like(mu)}


# ---------------------------------------------------------------- uncertainty --
def load_uncertainty(path):
    """TP-1 uncertainty file: CSV with f_Hz and either sigma_gamma (rms |dGamma|) or
    sigma_absz_pct (1-sigma relative |Z| error, %). Returns a function
    sigma_gamma(f, gamma) usable as fit weights and for bands."""
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError(f"{path}: no rows")
    f = np.array([float(r["f_Hz"]) for r in rows])
    order = np.argsort(f)
    if "sigma_gamma" in rows[0]:
        s = np.array([float(r["sigma_gamma"]) for r in rows])[order]
        return lambda ff, g: np.interp(np.log(ff), np.log(f[order]), s)
    if "sigma_absz_pct" in rows[0]:
        s = np.array([float(r["sigma_absz_pct"]) for r in rows])[order] / 100

        def sg(ff, g):
            zz = fixture.gamma_to_z(g)
            rel = np.interp(np.log(ff), np.log(f[order]), s)
            return rel * np.abs(zz) * np.abs(1 - g) ** 2 / (2 * Z0)
        return sg
    raise ValueError(f"{path}: needs a column sigma_gamma or sigma_absz_pct")


def rel_sigma_absz(f, z, sigma_fn=None):
    """1-sigma relative error of |Z| implied by an uncertainty in Gamma:
    |dZ| = 2 Z0 |dGamma| / |1 - Gamma|^2."""
    g = fixture.z_to_gamma(z)
    s = (sigma_fn or fit.sigma_gamma)(f, g)
    return 2 * Z0 * s / (np.abs(1 - g) ** 2 * np.abs(z))


def compare(f, za, zb, sigma_fn=None, k=2.0, min_run=3):
    """Change of B relative to A in |Z| (%), with a +-k-sigma band for the difference of
    two independent measurements (sqrt(2) x one measurement's sigma). A band is reported
    only where at least min_run consecutive points exceed it (single points cross a
    2-sigma band by chance about 5 % of the time). Returns dict f, delta_pct, band_pct,
    exceeds (bool array), bands [(f_lo, f_hi), ...], n_isolated (shorter runs dropped)."""
    d = 100 * (np.abs(zb) / np.abs(za) - 1)
    s = 100 * np.sqrt(rel_sigma_absz(f, za, sigma_fn) ** 2 + rel_sigma_absz(f, zb, sigma_fn) ** 2)
    band = k * s
    ex = np.abs(d) > band
    runs, start, n_iso = [], None, 0
    for i, e in enumerate(ex):
        if e and start is None:
            start = i
        if (not e or i == len(ex) - 1) and start is not None:
            stop = i if e else i - 1
            if stop - start + 1 >= min_run:
                runs.append((float(f[start]), float(f[stop])))
            else:
                n_iso += 1
            start = None
    return {"f": f, "delta_pct": d, "band_pct": band, "exceeds": ex, "bands": runs, "n_isolated": n_iso}


# ------------------------------------------------------- verification gate --
def verification_ideal(f, kind, value=None, l_ser=0.0, delay_ps=0.0, c_open=0.0):
    """Ideal reflection of a verification standard at the SMA reference plane.
    kind 'load': R = value ohm (+ series l_ser); 'offset_short': -exp(-j 2 w tau);
    'open': C = c_open (0 = ideal open)."""
    f = np.asarray(f, float)
    w = 2 * np.pi * f
    if kind == "load":
        return fixture.z_to_gamma(value + 1j * w * l_ser)
    if kind == "offset_short":
        return -np.exp(-2j * w * delay_ps * 1e-12)
    if kind == "open":
        return np.ones_like(f, complex) if c_open == 0 else fixture.z_to_gamma(1 / (1j * w * c_open))
    raise ValueError(kind)


def verify(path, kind, value=None, limit_db=0.05, limit_deg=0.5, **kw):
    """Compare a measured verification standard with its ideal response (Test_Plan
    6.1 step 5; limits proposed in TP-1). Returns dict with the worst deviations and
    pass/fail."""
    f, z, _ = _load_one(path)
    gm = fixture.z_to_gamma(z)
    gi = verification_ideal(f, kind, value, **kw)
    ddb = 20 * np.log10(np.abs(gm) / np.abs(gi))
    ddeg = np.degrees(np.angle(gm / gi))
    i, j = int(np.argmax(np.abs(ddb))), int(np.argmax(np.abs(ddeg)))
    return {"file": os.path.basename(path), "kind": kind, "value": value,
            "max_ddb": float(ddb[i]), "f_max_ddb": float(f[i]), "max_ddeg": float(ddeg[j]), "f_max_ddeg": float(f[j]),
            "limit_db": limit_db, "limit_deg": limit_deg,
            "pass": bool(abs(ddb[i]) <= limit_db and abs(ddeg[j]) <= limit_deg), "f": f, "ddb": ddb, "ddeg": ddeg}


# ----------------------------------------------------------------- batch fit --
def batch_fit(recs, project, deembed="model", fmax="auto", sigma_fn=None, coupons=None, coupon_parasitics=None):
    """Fit the first-order model to every record. Returns rows (meta + fitted values,
    relative SEs, chi2). De-embedding: 'model' (project fixture), 'coupons', 'none'."""
    p = project.values()
    rows = []
    for r in recs:
        f = r.f
        if deembed == "model":
            zp = fixture.z_of(fixture.deembed(fixture.fixture_net(f, p), fixture.oneport(f, r.z)))
        elif deembed == "coupons":
            zp = coupon_deembed(f, r.z, coupons, coupon_parasitics)
        else:
            zp = r.z
        fm = fit.auto_fmax(f, zp) if fmax == "auto" else fmax
        sig = sigma_fn(f, fixture.z_to_gamma(zp)) if sigma_fn else None
        try:
            res = fit.fit_first_order(f, zp, sigma=sig, r_leak=p["r_leak"], fmax=fm)
        except Exception as e:                                    # noqa: BLE001
            rows.append({**_meta_cols(r), "error": str(e)})
            continue
        row = {**_meta_cols(r), "fmax_Hz": fm if fm else "full band", "chi2_red": res["chi2_red"],
               "poorly_identified": " ".join(res["poorly_identified"])}
        for k in res["names"]:
            row[k] = res["x"][k]
            row[f"{k}_rel_se"] = res["rel_se"][k]
        rows.append(row)
    return rows


def _meta_cols(r):
    m = r.meta
    return {"file": m.get("file"), "device_id": m.get("device_id"), "family": m.get("family"), "mfr": m.get("mfr"),
            "lot": m.get("lot"), "board": m.get("board"), "state": m.get("state"), "vdd": m.get("vdd"),
            "instr": m.get("instr"), "sweep": m.get("sweep")}


def coupon_deembed(f, z_sma, coupons, parasitics=None):
    meas = [fixture.rf.Network(coupons[k]).interpolate(fixture.freq(f)) for k in ("open", "short", "load")]
    cal = fixture.coupon_cal(meas, fixture.coupon_ideals(f, **(parasitics or {})))
    return fixture.z_of(cal.apply_cal(fixture.oneport(f, z_sma)))


def write_rows(path, rows):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


# --------------------------------------------------------------- Monte Carlo --
DEFAULT_TOL = {"c_die": 0.30, "r_die": 0.30, "pin_l": 0.20, "pin_r": 0.20, "pin_c": 0.20,
               "l_gnd_return": 0.30, "c_launch": 0.30, "l_launch": 0.30, "tl_len": 0.05}


def monte_carlo(project, n=300, tol=None, seed=0, plane="sma", f=None):
    """Uniform +-tol draws of the first-order parameters (every VDD/VSS pin drawn
    independently). Returns dict f, absz percentiles p05/p50/p95, phase p05/p95 and
    the nominal curve."""
    tol = DEFAULT_TOL if tol is None else tol
    rng = np.random.default_rng(seed)
    p0 = project.values()
    f = project.grid() if f is None else np.asarray(f, float)
    pins = list(project.pinmap()["vdd"]) + list(project.pinmap()["vss"])
    absz, ph = [], []
    fn = analytic.z_port_first_order if plane == "sma" else analytic.z_pad_first_order
    for _ in range(int(n)):
        q = dict(p0)
        for k in ("c_die", "r_die", "l_gnd_return", "c_launch", "l_launch", "tl_len"):
            q[k] = p0[k] * (1 + tol.get(k, 0) * rng.uniform(-1, 1))
        pkg = project.package.copy()
        for pin in pins:
            x = pkg.pin(pin)
            pkg.pins[pin] = packages.RLC(x.r * (1 + tol.get("pin_r", 0) * rng.uniform(-1, 1)),
                                         x.l * (1 + tol.get("pin_l", 0) * rng.uniform(-1, 1)),
                                         x.c * (1 + tol.get("pin_c", 0) * rng.uniform(-1, 1)))
        z = fn(f, q, pkg, project.dev)
        absz.append(np.abs(z))
        ph.append(np.degrees(np.angle(z)))
    absz, ph = np.array(absz), np.array(ph)
    return {"f": f, "nominal": fn(f, p0, project.package, project.dev),
            "p05": np.percentile(absz, 5, axis=0), "p50": np.percentile(absz, 50, axis=0),
            "p95": np.percentile(absz, 95, axis=0),
            "ph05": np.percentile(ph, 5, axis=0), "ph95": np.percentile(ph, 95, axis=0), "n": int(n)}
