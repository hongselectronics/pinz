"""Parameter registry for the supply-pin (VDD-VSS) impedance models.

Package pin R/L/C live in pinz/packages.py; pinout and gate topology in
pinz/devices.py. This file holds the fixture, die and analysis parameters.

Every value here is an INITIAL ASSUMPTION unless its `source` says otherwise.
Each entry records where the number came from and which measurement in the
test plan (Test_Plan.md) should replace it:

    TP-1 1l  empty-fixture / short / known-C boards and on-board SOL coupons
    TP-1 1h  V_DD sweep in 0.5 V steps
    TP-1 1j  powered vs unpowered
    TP-2     74HC00 pilot (3 manufacturers x 10, states 00/01/10/11, 2.0/3.3/5.0 V)
    IBIS     vendor IBIS file [Package]/[Pin] and clamp sections (data/ibis/)
    JS220    per-device I_DDQ from the Joulescope

Source tags used below:
    ASSUMED     engineering estimate, no document behind it
    TYPICAL     typical range for the part class (see note); still needs a source
    DOC:<ref>   taken from a cited document (README lists the references)
    PDK:gf180   GF180MCU ngspice model file (pinz/data/gf180mcu_ngspice, Apache-2.0)
    PDK:sky130  SkyWater SKY130 ngspice model file (pinz/data/sky130_ngspice, Apache-2.0)
"""
from dataclasses import dataclass, field


@dataclass
class Param:
    value: float
    unit: str
    group: str
    source: str
    calibrate: str
    note: str = ""


P = {}


def _p(name, value, unit, group, source, calibrate, note=""):
    P[name] = Param(value, unit, group, source, calibrate, note)


# ---------------------------------------------------------------- sweep ----
_p("f_start", 100e3, "Hz", "sweep", "DOC:Test_Plan 6.4", "frozen in TP-1",
   "planned VNA start; ACM2509 >= 20 kHz")
_p("f_stop", 3e9, "Hz", "sweep", "DOC:Test_Plan 6.4", "frozen in TP-1")
_p("n_points", 1601, "-", "sweep", "DOC:Test_Plan 5.1.1", "frozen in TP-1",
   "matches ACM2509 characterization points; log spacing assumed")
_p("spice_ppd", 4000, "pts/dec", "sweep", "KAT-2", "-",
   "dense native ngspice grid (1000 failed KAT-2 at a 1.5 GHz anti-resonance); interpolated to the VNA grid")

# -------------------------------------------- fixture (SMA plane -> pad) ----
_p("c_launch", 0.10e-12, "F", "fixture", "ASSUMED", "TP-1 1l (open/short coupons)",
   "excess shunt C of the SMA edge launch; 0.05-0.2 pF is usual")
_p("l_launch", 0.10e-9, "H", "fixture", "ASSUMED", "TP-1 1l",
   "excess series L of the launch pin")
_p("tl_z0", 50.0, "ohm", "fixture", "DOC:Ch.3 sec:method:fixture", "TP-1 1l (TDR or through coupon)",
   "50-ohm GCPW feed per the fixture design principles")
_p("tl_len", 10e-3, "m", "fixture", "ASSUMED", "fixture layout (Eagle/KiCad)",
   "launch-to-VDD-pad trace length")
_p("tl_eeff", 3.3, "-", "fixture", "TYPICAL", "TP-1 1l (through coupon delay)",
   "effective permittivity of GCPW on FR-4")
_p("tl_tand", 0.02, "-", "fixture", "TYPICAL", "TP-1 1l (through-coupon loss); laminate data sheet",
   "effective dielectric loss tangent (FR-4 ~0.015-0.025); 0 = lossless")
_p("tl_r_1ghz", 15.0, "ohm/m", "fixture", "ASSUMED", "TP-1 1l (through-coupon loss)",
   "conductor resistance per metre at 1 GHz, scaled as sqrt(f) (skin effect); 0 = lossless")
_p("l_gnd_return", 0.5e-9, "H", "fixture", "ASSUMED", "TP-1 1l (0-ohm short at the footprint)",
   "VSS pad(s) -> vias -> plane -> launch ground. On SOIC-14 pins 7 and 14 are at "
   "opposite corners, so this loop is not small")
_p("c_decap", 0.0, "F", "fixture", "DOC:Ch.3 ponder", "-",
   "on-board decoupling on the measured VDD net; 0 = none (recommended, Ch. 3)")
_p("temp_c", 27.0, "degC", "fixture", "ASSUMED", "logged bench / heater-block temperature (TP-1 1g)",
   "device temperature for ngspice (.temp); ngspice and PDK nominal = 27")

_p("l_strap_h", 2.0e-9, "H", "fixture", "ASSUMED", "fixture layout",
   "header strap: input pin -> board VDD net (input = H)")
_p("l_strap_l", 1.0e-9, "H", "fixture", "ASSUMED", "fixture layout",
   "header strap: input pin -> board ground (input = L)")

# ------------------------------------------------ 1st-order lumped die ----
_p("c_die", 16e-12, "F", "die1", "ASSUMED", "TP-2 fit (per device)",
   "total VDD-VSS die C at 5 V; matches the 2nd-order generic model within ~10%")
_p("r_die", 2.0, "ohm", "die1", "ASSUMED", "TP-2 fit",
   "ESR: on-die grid + n-well/substrate spreading resistance")
_p("r_leak", 500e6, "ohm", "die1", "ASSUMED", "JS220 I_DDQ per device (R = VDD/I_DDQ)",
   "5 V / 10 nA; healthy 74HC leak nA (Test_Plan 5.4)")

# ------------------------------------- 2nd-order die (74HC00-class) -------
_p("die_area", 0.8e-6, "m^2", "die2", "ASSUMED", "die photo / decap (TP-8 subset) or C(V) fit",
   "active die area; scales the n-well junction")
_p("nwell_fraction", 0.15, "-", "die2", "ASSUMED", "TP-1 1h / TP-2 C(V) fit",
   "fraction of die area that is n-well (dominant bias-dependent C)")
_p("nwell_perim_factor", 4.33, "-", "die2", "ASSUMED", "-",
   "well perimeter / (4 sqrt(area)); >1 because wells are fragmented")
_p("w_scale", 1.0, "-", "die2", "ASSUMED", "-", "multiplies every transistor width")
_p("r_nwell", 3.0, "ohm", "die2", "ASSUMED", "TP-2 fit (ESR at resonance)",
   "series spreading resistance of the well junction")
_p("a_clamp", 2.0e-9, "m^2", "die2", "ASSUMED", "IBIS [POWER Clamp]/[GND Clamp]",
   "VDD-VSS ESD diode (n+/p-sub)")
_p("a_esd_io", 0.3e-9, "m^2", "die2", "ASSUMED", "IBIS C_comp, datasheet C_I",
   "each I/O protection diode, both polarities")
_p("r_in", 150.0, "ohm", "die2", "ASSUMED", "-", "input ESD series resistor (poly)")
_p("c_pad", 0.4e-12, "F", "die2", "ASSUMED", "IBIS C_comp", "bond pad to substrate")
_p("c_int", 3e-12, "F", "die2", "ASSUMED", "TP-2 fit",
   "linear on-die VDD-VSS C (metal overlap, poly)")
_p("r_int", 2.0, "ohm", "die2", "ASSUMED", "TP-2 fit")
_p("r_leak2", 500e6, "ohm", "die2", "ASSUMED", "JS220 I_DDQ", "explicit leak path")
_p("l_mos_gf180", 0.7e-6, "m", "die2", "PDK:gf180", "-", "6 V device minimum-ish length")
_p("l_mos_sky130", 0.5e-6, "m", "die2", "PDK:sky130", "-", "5 V device (g5v0d10v5) minimum length")
_p("w_out_n", 60e-6, "m", "die2", "ASSUMED", "-", "output stage, ~20 mA sat at 4.5 V (generic)")
_p("w_out_p", 120e-6, "m", "die2", "ASSUMED", "-")
_p("w_mid_n", 10e-6, "m", "die2", "ASSUMED", "-", "NOR2 stage")
_p("w_mid_p", 40e-6, "m", "die2", "ASSUMED", "-", "series PMOS")
_p("w_in_n", 5e-6, "m", "die2", "ASSUMED", "-", "input inverter")
_p("w_in_p", 10e-6, "m", "die2", "ASSUMED", "-")
_p("l_diff", 2.5e-6, "m", "die2", "ASSUMED", "-", "drain/source diffusion length for AD/PD")

# ---------------------------------- bias tee (residual-error model only) ---
# Lotus Communication Systems BT50M8G0P3A16V (datasheet Rev. A): series DC block
# RF -> DC+RF, shunt choke DC+RF -> DC; 50 MHz to 8.2 GHz, 16 V, 300 mA, IL 1.0 dB
# typ. The calibration is done at the SMA end of the cable, downstream of the bias
# tee (Test_Plan 6.1 step 4), so the bias tee is INSIDE the error box and is NOT
# part of the DUT model. These values feed fixture.biastee_residual() (error from a
# DC-port termination that differs between cal and measurement) and the error-box
# transmission (noise amplification) only. The datasheet gives no L or C values:
# the ones below are chosen to be consistent with its 50 MHz lower edge.
_p("bt_c_block", 10e-9, "F", "biastee", "ASSUMED (Lotus BT50M8G0P3A16V topology)",
   "TP-1: 2-port S of the bias tee from 100 kHz",
   "X_C < 0.4 ohm at 50 MHz; the 100 kHz-50 MHz band is below the rated range")
_p("bt_l_choke", 1.0e-6, "H", "biastee", "ASSUMED (Lotus BT50M8G0P3A16V topology)",
   "TP-1: 2-port S of the bias tee from 100 kHz", "X_L ~ 6 Z0 at 50 MHz")
_p("bt_r_choke", 0.5, "ohm", "biastee", "ASSUMED", "TP-1")
_p("bt_c_choke", 0.3e-12, "F", "biastee", "ASSUMED", "TP-1", "choke self-capacitance")
_p("sup_r_cal", 1e6, "ohm", "biastee", "ASSUMED", "TP-1",
   "DC-port termination during cal (ADP5470 output off: treated as open; its real off-state Z is unknown)")
_p("sup_r_meas", 1111.0 + 0.1, "ohm", "biastee", "DOC:JS220 datasheet (via Test_Plan 5.4)",
   "TP-1", "JS220 18 uA range shunt (1111 ohm) + ADP5470 output")
_p("sup_l_meas", 300e-9, "H", "biastee", "ASSUMED", "TP-1", "supply leads")
_p("cable_td", 0.0, "s", "biastee", "ASSUMED", "-",
   "bias tee -> reference plane cable delay; 0 = lumped at the plane (first pass)")

# ---------------------------------------------------------- generic MOS ----
def generic_models(fam, cj_nw):
    """Level-1 MOSFETs and junction diodes for a process family (ASSUMED values).
    Junction diode cjo values are per m^2 and scaled by the instance area, except
    the n-well diode, whose total cjo (area + sidewall) is passed in."""
    return f"""
* Generic {fam.name}-class level-1 MOSFETs and junction diodes (ASSUMED, see README)
.model nhc nmos level=1 vto={fam.vto_n} kp={fam.kp_n:.4g} gamma=0.6 phi=0.7 lambda=0.03 tox={fam.tox:.4g}
+ cj=3e-4 mj=0.45 pb=0.8 cjsw=3e-10 mjsw=0.33 cgso=3e-10 cgdo=3e-10 cgbo=2e-10
.model phc pmos level=1 vto={fam.vto_p} kp={fam.kp_p:.4g} gamma=0.5 phi=0.7 lambda=0.04 tox={fam.tox:.4g}
+ cj=5e-4 mj=0.45 pb=0.8 cjsw=3.5e-10 mjsw=0.33 cgso=3e-10 cgdo=3e-10 cgbo=2e-10
* n-well / p-sub (cj, mj near the GF180 nwp_6p0 values)
.model dnw d level=1 cjo={cj_nw:.5g} vj=0.6 m=0.33 is=1e-14
* n+ / p-sub (clamp, I/O to VSS) and p+ / n-well (I/O to VDD), cjo per m^2
.model dnp d level=1 cjo=3e-4 vj=0.8 m=0.45 is=1e-7
.model dpn d level=1 cjo=5e-4 vj=0.8 m=0.45 is=1e-7
"""


def derived(p):
    """Quantities computed from the registry (not edited directly)."""
    import math
    a_nw = p["die_area"] * p["nwell_fraction"]
    return {"a_nwell": a_nw, "p_nwell": p["nwell_perim_factor"] * 4 * math.sqrt(a_nw),
            "cj_nw_generic": 1.5e-4 * a_nw + 5.9e-10 * p["nwell_perim_factor"] * 4 * math.sqrt(a_nw)}


GROUPS = {"sweep": "Sweep", "fixture": "Fixture", "die1": "Die, 1st order",
          "die2": "Die, 2nd order", "biastee": "Bias tee (residual only)"}


# Plausible ranges (lo, hi) for warnings only: a value outside is allowed but
# flagged in the GUI and the CLI. Unlisted parameters are not checked.
RANGES = {
    "f_start": (9e3, 1e9), "f_stop": (1e6, 20e9), "n_points": (11, 200001), "spice_ppd": (100, 20000),
    "c_launch": (0, 2e-12), "l_launch": (0, 2e-9), "tl_z0": (20, 120), "tl_len": (0, 0.2),
    "tl_eeff": (1, 12), "tl_tand": (0, 0.05), "tl_r_1ghz": (0, 200), "l_gnd_return": (0, 10e-9),
    "c_decap": (0, 10e-6), "temp_c": (-55, 150), "l_strap_h": (0, 20e-9), "l_strap_l": (0, 20e-9),
    "c_die": (0.1e-12, 5e-9), "r_die": (0.01, 100), "r_leak": (1e3, 1e13),
    "die_area": (0.01e-6, 100e-6), "nwell_fraction": (0.01, 0.8), "nwell_perim_factor": (1, 20),
    "w_scale": (0.05, 20), "r_nwell": (0, 100), "a_clamp": (0, 1e-7), "a_esd_io": (0, 1e-8),
    "r_in": (0, 5e3), "c_pad": (0, 5e-12), "c_int": (0, 1e-9), "r_int": (0, 100), "r_leak2": (1e3, 1e13),
    "l_mos_gf180": (0.5e-6, 50e-6), "l_mos_sky130": (0.5e-6, 20e-6), "l_diff": (0.2e-6, 20e-6),
    "bt_c_block": (1e-12, 10e-6), "bt_l_choke": (1e-9, 1e-3), "sup_r_cal": (0, 1e12), "sup_r_meas": (0, 1e9),
}


def out_of_range(p):
    """{name: (value, lo, hi)} for values outside their plausible range."""
    return {k: (p[k], lo, hi) for k, (lo, hi) in RANGES.items() if k in p and not lo <= p[k] <= hi}


def values(overrides=None):
    """Plain {name: value} dict, with optional overrides (unknown keys are an error)."""
    v = {k: p.value for k, p in P.items()}
    if overrides:
        unknown = set(overrides) - set(v)
        if unknown:
            raise KeyError(f"unknown parameters: {sorted(unknown)}")
        v.update(overrides)
    return v


def markdown_table(groups=None):
    rows = ["| Parameter | Value | Unit | Group | Source | Calibrate with | Note |",
            "|---|---|---|---|---|---|---|"]
    for k, p in P.items():
        if groups and p.group not in groups:
            continue
        rows.append(f"| `{k}` | {p.value:.4g} | {p.unit} | {p.group} | {p.source} | "
                    f"{p.calibrate} | {p.note} |")
    return "\n".join(rows)


def write_csv(path):
    import csv
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["parameter", "value", "unit", "group", "source", "calibrate", "note"])
        for k, p in P.items():
            w.writerow([k, f"{p.value:.6g}", p.unit, p.group, p.source, p.calibrate, p.note])
