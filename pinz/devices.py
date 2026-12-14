"""Device templates: pinout, gate topology and process family.

Pinouts are from the vendors' data sheets for the 14-pin and SOT-23-5
packages. For packages a template has no real pinout for (QFN-16, BGA), an
ILLUSTRATIVE map is generated: it keeps the pin count and roles but is not the
pinout of any real part; the GUI and netlists say so.

More devices, packages and families can be added as YAML files without
editing Python (pinz/library.py; built-in ones in pinz/data/library/).

Gate topologies (internal stage count is not published and differs between
vendors; these are assumptions to test against TP-2/TP-3 data):
  nand2_inv_nor   INV(A), INV(B) -> NOR2 -> INV         ("buffered inputs", 74HC00 as assumed here)
  nand2_out2      NAND2 -> INV -> INV                   (B-series CMOS, CD4011B)
  nand2_unbuf     NAND2 sized as the output stage       (74LVC1G00-like)
  inv_buf3        INV -> INV -> INV                     (74HC04)
  inv_unbuf       one INV                               (74HCU04, CD4069UB)
  nor2_inv_nand   INV(A), INV(B) -> NAND2 -> INV         (74HC02 as assumed here)
  nor2_out2       NOR2 -> INV -> INV                    (CD4001B)
  and2            NAND2 -> INV                          (74HC08 as assumed here)
  xor2            4 x NAND2 -> INV -> INV               (74HC86 as assumed here)
"""
from dataclasses import dataclass, field


@dataclass
class Family:
    name: str
    vdd_min: float
    vdd_max: float
    l_mos: float          # generic-model gate length
    vto_n: float
    vto_p: float
    kp_n: float
    kp_p: float
    tox: float
    note: str = ""


FAMILIES = {
    "74HC": Family("74HC", 2.0, 6.0, 1.2e-6, 0.75, -0.8, 60e-6, 25e-6, 25e-9,
                   "high-speed CMOS, ~1-2 um class process (ASSUMED)"),
    "CD4000B": Family("CD4000B", 3.0, 15.0, 3.0e-6, 1.5, -1.5, 25e-6, 10e-6, 60e-9,
                      "metal/si-gate 4000B series, thick oxide (ASSUMED)"),
    "74LVC": Family("74LVC", 1.65, 5.5, 0.5e-6, 0.5, -0.55, 120e-6, 50e-6, 10e-9,
                    "low-voltage CMOS, sub-micron (ASSUMED)"),
}


@dataclass
class Device:
    name: str
    family: str
    gate: str
    inputs_per_gate: int
    pinouts: dict                     # pin count -> {"vdd": [...], "vss": [...], "gates": [((in...), out)]}
    die: dict = field(default_factory=dict)   # default die-parameter overrides
    note: str = ""

    def pinout(self, pkg):
        """Pin map for a Package; generated (illustrative) when not defined."""
        if pkg.n_pins in self.pinouts and pkg.layout != "array":
            m = dict(self.pinouts[pkg.n_pins])
            m["illustrative"] = False
        else:
            m = self._illustrative(pkg)
        if pkg.epad is not None and "EP" not in m["vss"]:
            m = dict(m)
            m["vss"] = list(m["vss"]) + ["EP"]
        return m

    def _illustrative(self, pkg):
        base = next(iter(self.pinouts.values()))
        n_g = len(base["gates"])
        ns = pkg.n_supply
        pins = list(range(1, pkg.n_pins + 1))
        vss, vdd = pins[:ns], pins[ns:2 * ns]
        nxt = 2 * ns
        gates = []
        for _ in range(n_g):
            ins = tuple(pins[nxt:nxt + self.inputs_per_gate])
            out = pins[nxt + self.inputs_per_gate]
            nxt += self.inputs_per_gate + 1
            gates.append((ins, out))
        if nxt > pkg.n_pins:
            raise ValueError(f"{self.name} needs {nxt} pins; {pkg.name} has {pkg.n_pins}")
        return {"vdd": vdd, "vss": vss, "gates": gates, "illustrative": True}

    def logic(self, state):
        """Expected output bit for an input state string, from the gate topology."""
        b = [c == "1" for c in state]
        fn = GATE_LOGIC[self.gate]
        return "1" if fn(*b) else "0"

    def states(self):
        k = self.inputs_per_gate
        return [format(i, f"0{k}b") for i in range(2 ** k)]


GATE_LOGIC = {
    "nand2_inv_nor": lambda a, b: not (a and b), "nand2_out2": lambda a, b: not (a and b),
    "nand2_unbuf": lambda a, b: not (a and b), "nor2_inv_nand": lambda a, b: not (a or b),
    "nor2_out2": lambda a, b: not (a or b), "and2": lambda a, b: a and b, "xor2": lambda a, b: a != b,
    "inv_buf3": lambda a: not a, "inv_unbuf": lambda a: not a,
}
TOPOLOGIES = list(GATE_LOGIC)

QUAD_NAND_14 = {14: {"vdd": [14], "vss": [7],
                     "gates": [((1, 2), 3), ((4, 5), 6), ((9, 10), 8), ((12, 13), 11)]}}
CD4011_14 = {14: {"vdd": [14], "vss": [7],
                  "gates": [((1, 2), 3), ((5, 6), 4), ((8, 9), 10), ((12, 13), 11)]}}
HEX_INV_14 = {14: {"vdd": [14], "vss": [7],
                   "gates": [((1,), 2), ((3,), 4), ((5,), 6), ((9,), 8), ((11,), 10), ((13,), 12)]}}
SINGLE_NAND_5 = {5: {"vdd": [5], "vss": [3], "gates": [((2, 1), 4)]}}

DEVICES = {
    "74HC00": Device("74HC00", "74HC", "nand2_inv_nor", 2, QUAD_NAND_14,
                     note="quad 2-input NAND; TI lists 'buffered inputs' (SCLS181H)"),
    "74HC04": Device("74HC04", "74HC", "inv_buf3", 1, HEX_INV_14, note="hex inverter"),
    "CD4011B": Device("CD4011B", "CD4000B", "nand2_out2", 2, CD4011_14,
                      die={"die_area": 1.5e-6}, note="quad 2-input NAND, B-series buffered output"),
    "74LVC1G00": Device("74LVC1G00", "74LVC", "nand2_unbuf", 2, SINGLE_NAND_5,
                        die={"die_area": 0.15e-6, "w_scale": 1.5},
                        note="single 2-input NAND; inputs on pins 1, 2 (A/B order differs by vendor), GND=3, Y=4, VCC=5"),
}
