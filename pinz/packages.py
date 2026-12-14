"""Package library: per-pin R, L, C for common IC packages, and an IBIS [Pin] /
[Package] reader to replace them with vendor data.

All built-in values are TYPICAL ranges for logic-IC packages (lead frame + bond
wire), NOT data for any specific part. Replace them with the vendor IBIS file
of the part you measure (File > Import IBIS in the GUI, or Package.from_ibis()).

Per-pin values vary with position: on dual-row and quad packages the corner
pins have the longest lead-frame fingers. A pin's value is interpolated between
`center` and `corner` by its normalised distance from the middle of its side,
squared. Same-net pins (several VDD or VSS balls) are combined in parallel with
a pairwise mutual-coupling factor k; for N equal pins L_eff = L (1 + (N-1) k) / N.
"""
import copy
import math
import re
from dataclasses import dataclass, field


@dataclass
class RLC:
    r: float
    l: float
    c: float


@dataclass
class Package:
    name: str
    layout: str              # "dual" (DIP/SOIC/TSSOP), "quad" (QFN), "sot", "array" (BGA)
    n_pins: int
    center: RLC
    corner: RLC
    k_mutual: float = 0.0    # coupling between same-net pins
    epad: RLC = None         # exposed pad (QFN), used as an extra VSS connection
    n_supply: int = 1        # VDD and VSS pins each, for illustrative pin maps (BGA)
    source: str = "TYPICAL"
    note: str = ""
    pins: dict = field(default_factory=dict)   # pin number -> RLC overrides (IBIS / user)
    signals: dict = field(default_factory=dict)  # pin number -> IBIS signal name

    def _pos(self, pin):
        """0 at the middle of a side, 1 at a corner."""
        if self.layout in ("dual", "quad"):
            sides = 2 if self.layout == "dual" else 4
            per = self.n_pins // sides
            if per < 2:
                return 0.0
            j = (pin - 1) % per
            mid = (per - 1) / 2
            return abs(j - mid) / mid
        return 0.0

    def pin(self, n):
        if n in self.pins:
            return self.pins[n]
        if n == "EP":
            return self.epad
        d = self._pos(n) ** 2
        f = lambda a, b: a + (b - a) * d  # noqa: E731
        return RLC(f(self.center.r, self.corner.r), f(self.center.l, self.corner.l),
                   f(self.center.c, self.corner.c))

    def lmatrix(self, pins):
        """Inductance matrix of same-net pins: L_i on the diagonal, k sqrt(L_i L_j) off it
        (the exposed pad is not coupled)."""
        import numpy as np
        v = [self.pin(p) for p in pins]
        lv = np.array([x.l for x in v])
        m = self.k_mutual * np.sqrt(np.outer(lv, lv))
        for i, p in enumerate(pins):
            if p == "EP":
                m[i, :] = 0
                m[:, i] = 0
        np.fill_diagonal(m, lv)
        return np.array([x.r for x in v]), m

    def z_net(self, pins, f):
        """Exact impedance of same-net pin branches in parallel, with mutual coupling:
        Z = 1 / (1^T (R + j w M)^-1 1), per frequency."""
        import numpy as np
        r, m = self.lmatrix(pins)
        jw = 2j * np.pi * np.asarray(f, float)
        zb = np.diag(r)[None, :, :] + jw[:, None, None] * m[None, :, :]
        one = np.ones(len(r))
        return 1 / np.einsum("i,fij,j->f", one, np.linalg.inv(zb), one)

    def net(self, pins):
        """Summary (R_eff, L_eff, C_total) of same-net pins in parallel. L_eff = 1/(1^T M^-1 1);
        R_eff = 1/sum(1/R). Exact for equal pins; z_net() is exact for any."""
        import numpy as np
        r, m = self.lmatrix(pins)
        one = np.ones(len(r))
        l_ = 1 / (one @ np.linalg.inv(m) @ one)
        return RLC(float(1 / np.sum(1 / r)), float(l_), sum(self.pin(p).c for p in pins))

    def copy(self):
        return copy.deepcopy(self)

    def to_dict(self):
        d = {k: getattr(self, k) for k in ("name", "layout", "n_pins", "k_mutual", "n_supply",
                                           "source", "note")}
        for k in ("center", "corner", "epad"):
            v = getattr(self, k)
            d[k] = None if v is None else [v.r, v.l, v.c]
        d["pins"] = {str(k): [v.r, v.l, v.c] for k, v in self.pins.items()}
        d["signals"] = {str(k): v for k, v in self.signals.items()}
        return d

    @classmethod
    def from_dict(cls, d):
        d = dict(d)
        for k in ("center", "corner", "epad"):
            d[k] = None if d.get(k) is None else RLC(*d[k])
        d["pins"] = {_pinkey(k): RLC(*v) for k, v in d.get("pins", {}).items()}
        d["signals"] = {_pinkey(k): v for k, v in d.get("signals", {}).items()}
        return cls(**d)


def _pinkey(k):
    return int(k) if str(k).isdigit() else str(k)


n_, p_ = 1e-9, 1e-12
# ---------------------------------------------------------------- AN-1205 --
# National Semiconductor / TI, "AN-1205 Electrical Performance of Packages", SNOA405A, 2004.
# Lead-frame and substrate R, L, C exclude bond wires (Tables 2 and 4); bond-wire inductance
# by length is Table 7; wire R at 1 GHz is 0.1 ohm/mm; wire C is negligible. R values are AC
# resistance at 1 GHz, which AN-1205 Table 1 gives as the lumped R above 500 kHz (lead frames).
# PC-board plane 0.5 mm below the seating plane. KAT-27 checks this transcription.
AN1205_LEADS = {       # package: (corner R ohm, L nH, C pF), (center R, L, C), body, leads
    "MDIP-14": ((0.15, 7.0, 0.65), (0.05, 3.0, 0.25), "19 x 6.35 mm"),
    "SSOP-28": ((0.30, 2.9, 0.20), (0.25, 1.3, 0.08), "5.3 x 10.2 mm"),
    "LLP": ((0.001, 0.008, 0.03), (0.001, 0.008, 0.03), "all sizes"),
    "FBGA-81": ((0.075, 1.5, 0.06), (0.025, 0.4, 0.04), "9 x 9 mm; Table 4 range, high end -> corner"),
}
AN1205_WIRE_MM = (0.5, 1.0, 2.0, 3.0, 4.0, 5.0)
AN1205_WIRE_L_NH = {   # Table 7: "csp" for CSPs and LLPs, "lead" (effective, incl. coupling to the lead) otherwise
    "csp": (0.32, 0.78, 1.83, 2.99, 4.22, 5.50),
    "lead": (0.45, 1.09, 2.57, 4.19, 5.91, 7.70),
}


def an1205_wire(mm, kind="lead"):
    """Bond wire of length mm (0.5-5 mm, linear between the Table 7 rows): RLC with
    R = 0.1 ohm/mm (1 GHz) and C = 0."""
    if not AN1205_WIRE_MM[0] <= mm <= AN1205_WIRE_MM[-1]:
        raise ValueError("AN-1205 Table 7 covers 0.5-5 mm wires")
    import numpy as np
    return RLC(0.1 * mm, float(np.interp(mm, AN1205_WIRE_MM, AN1205_WIRE_L_NH[kind])) * n_, 0.0)


def an1205_pin(row, where, wire_mm, kind="lead", scale_to_center=None):
    """Lead (AN-1205 row, 'corner' or 'center') plus a bond wire. scale_to_center=x moves a
    corner value toward the center value by the factor x (for a shorter body than the row's)."""
    corner, center, _ = AN1205_LEADS[row]
    v = corner if where == "corner" else center
    if scale_to_center is not None and where == "corner":
        v = tuple(c0 + (c1 - c0) * scale_to_center for c0, c1 in zip(center, corner))
    w = an1205_wire(wire_mm, kind)
    return RLC(v[0] + w.r, v[1] * n_ + w.l, v[2] * p_)


LIBRARY = {
    "DIP-14": Package("DIP-14", "dual", 14, an1205_pin("MDIP-14", "center", 2.0), an1205_pin("MDIP-14", "corner", 2.0),
                      source="DOC:AN-1205",
                      note="through-hole, 19 x 6.35 mm; AN-1205 MDIP-14 lead + 2.0 mm bond wire (wire length "
                           "ASSUMED); R is AC at 1 GHz"),
    "SOIC-14": Package("SOIC-14", "dual", 14, RLC(0.05, 1.8 * n_, 0.35 * p_), RLC(0.07, 3.0 * n_, 0.40 * p_),
                       note="1.27 mm pitch, 8.65 x 3.9 mm body; no AN-1205 row: use the vendor IBIS [Pin] data"),
    "TSSOP-14": Package("TSSOP-14", "dual", 14, RLC(0.06, 1.2 * n_, 0.25 * p_), RLC(0.08, 2.0 * n_, 0.30 * p_),
                        note="0.65 mm pitch; no AN-1205 row: use the vendor IBIS [Pin] data"),
    "SOT-23-5": Package("SOT-23-5", "sot", 5, RLC(0.05, 1.2 * n_, 0.25 * p_), RLC(0.05, 1.2 * n_, 0.25 * p_),
                        note="single-gate logic (74LVC1G); AN-1205's SC-70 row is a smaller package"),
    "QFN-16": Package("QFN-16", "quad", 16, an1205_pin("LLP", "center", 0.75, "csp"),
                      an1205_pin("LLP", "corner", 0.75, "csp"),
                      epad=RLC(0.005, 0.1 * n_, 0.0), source="DOC:AN-1205",
                      note="3 x 3 mm; exposed pad tied to VSS; AN-1205 LLP lead + 0.75 mm bond wire (CSP/LLP "
                           "column; wire length ASSUMED)"),
    "BGA-64": Package("BGA-64", "array", 64, an1205_pin("FBGA-81", "center", 1.0), an1205_pin("FBGA-81", "corner", 1.0),
                      k_mutual=0.3, n_supply=4, source="DOC:AN-1205",
                      note="wire-bond BGA, 0.8 mm pitch; several VDD/VSS balls in parallel; AN-1205 FBGA-81 "
                           "(9 x 9 mm) range + 1.0 mm bond wire (ASSUMED); k between supply balls ASSUMED"),
}


def get(name):
    return LIBRARY[name].copy()


# ------------------------------------------------------------------ IBIS ----
_SUF = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "meg": 1e6, "g": 1e9}


def ibis_number(tok):
    """IBIS numbers: 2.36nH, 0.53pF, 81.2m, NA."""
    t = tok.strip().lower()
    if t in ("na", ""):
        return None
    m = re.match(r"^([-+]?[0-9]*\.?[0-9]+(?:e[-+]?\d+)?)(meg|[fpnumkg])?", t)
    if not m:
        raise ValueError(f"not an IBIS number: {tok!r}")
    return float(m.group(1)) * _SUF.get(m.group(2) or "", 1.0)


def read_ibis(path):
    """Return {'package': {'R_pkg': (typ,min,max), ...}, 'pins': {pin: (signal, model, R, L, C)},
    'component': name}. Pin R/L/C are None where the [Pin] table leaves them out."""
    out = {"package": {}, "pins": {}, "component": None, "models": {}}
    section, model = None, None
    with open(path, errors="replace") as fh:
        for raw in fh:
            line = raw.split("|", 1)[0].rstrip()
            if not line.strip():
                continue
            m = re.match(r"^\[(.+?)\]\s*(.*)$", line.strip())
            if m:
                section = m.group(1).strip().lower()
                if section == "component" and out["component"] is None:
                    out["component"] = m.group(2).strip()
                if section == "model":                  # C_comp / Model_type follow [Model] directly
                    model = m.group(2).strip()
                    out["models"][model] = {"type": None, "C_comp": None}
                continue
            tok = line.split()
            if model is not None and section == "model" and tok:
                key = tok[0].lower()
                if key == "model_type" and len(tok) > 1:
                    out["models"][model]["type"] = tok[1]
                elif key == "c_comp" and len(tok) > 1:
                    out["models"][model]["C_comp"] = tuple(ibis_number(x) for x in (tok[1:4] + ["NA"] * 3)[:3])
                continue
            if section == "package" and tok[0].lower() in ("r_pkg", "l_pkg", "c_pkg"):
                out["package"][tok[0]] = tuple(ibis_number(x) for x in (tok[1:4] + ["NA"] * 3)[:3])
            elif section == "pin" and not tok[0].lower().startswith("signal") and len(tok) >= 3:
                if tok[0].lower() == "pin" or tok[1].lower() == "signal_name":
                    continue
                vals = [ibis_number(x) for x in tok[3:6]] + [None] * 3
                out["pins"][_pinkey(tok[0])] = (tok[1], tok[2], *vals[:3])
    return out


def input_c_comp(ib):
    """Typical C_comp (F) of the IBIS input / I/O buffer models, or None. C_comp is the
    whole die-side input capacitance (pad + ESD diodes + gate), so pinz's c_pad should
    be C_comp minus the model's own ESD-diode C (see Project.apply_ibis_c_comp)."""
    vals = [m["C_comp"][0] for m in ib.get("models", {}).values()
            if m["C_comp"] and (m["type"] or "").lower() in ("input", "i/o", "io") and m["C_comp"][0]]
    return sum(vals) / len(vals) if vals else None


def package_from_ibis(path, base="SOIC-14"):
    """Copy of a library package with every pin's R/L/C taken from the IBIS file
    ([Pin] columns where given, else the [Package] typical values)."""
    ib = read_ibis(path)
    pkg = get(base) if base in LIBRARY else get("SOIC-14")
    typ = {k: v[0] for k, v in ib["package"].items()}
    for pin, (sig, model, r, l_, c) in ib["pins"].items():
        pkg.pins[pin] = RLC(r if r is not None else typ.get("R_pkg", pkg.center.r),
                            l_ if l_ is not None else typ.get("L_pkg", pkg.center.l),
                            c if c is not None else typ.get("C_pkg", pkg.center.c))
        pkg.signals[pin] = f"{sig} ({model})"
    pkg.n_pins = max([p for p in ib["pins"] if isinstance(p, int)] + [pkg.n_pins])
    pkg.name = f"{pkg.name} [IBIS: {ib['component'] or path}]"
    pkg.source = f"IBIS:{path}"
    return pkg, ib


def eng(x, unit=""):
    """Engineering-notation string: 3e-9 -> '3 n'."""
    if x is None:
        return "-"
    if x == 0:
        return f"0 {unit}".strip()
    e = int(math.floor(math.log10(abs(x)) / 3) * 3)
    e = max(-15, min(12, e))
    pre = {-15: "f", -12: "p", -9: "n", -6: "u", -3: "m", 0: "", 3: "k", 6: "M", 9: "G", 12: "T"}[e]
    return f"{x / 10 ** e:.4g} {pre}{unit}".strip()


def parse_eng(s):
    """'3n', '3 nH', '16p', '500M', '2.2e-9', '1k', '100 ps', '5V' -> float.
    SI prefixes: f p n u/µ m k M/meg G T. Trailing units H F Hz V A s ohm are ignored."""
    t = str(s).strip().replace(" ", "")
    for unit in ("ohm", "Ohm", "OHM", "Ω", "Hz", "H", "F", "V", "A", "s"):
        if t.endswith(unit) and len(t) > len(unit) and (t[-len(unit) - 1].isdigit()
                                                         or t[-len(unit) - 1] in "fpnuµmkKMGTg."):
            t = t[: -len(unit)]
            break
    m = re.match(r"^([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?\d+)?)(meg|MEG|Meg|[fpnuµmkKMGT])?$", t)
    if not m:
        raise ValueError(f"cannot parse {s!r}")
    mult = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3,
            "M": 1e6, "meg": 1e6, "MEG": 1e6, "Meg": 1e6, "G": 1e9, "T": 1e12, None: 1.0}[m.group(2)]
    return float(m.group(1)) * mult
