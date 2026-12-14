# Models

The full description, with every assumption and its source, is in the
[README](https://github.com/hongselectronics/pinz#model-hierarchy-and-chapter-4).
This page is a summary.

```
SMA ref. plane --C_launch--L_launch--[lossy 50-ohm feed]-- VDD pad (board)
  VDD pad --C_pin--R_pin--L_pin-- vdd_die     (one branch per VDD pin; K between same-net pins)
  vdd_die -- n-well junction + clamp + C_int + leak + I/O cells + gates -- vss_die
  vss_die --L_pin--R_pin-- VSS pads --L_gnd_return-- fixture ground
```

| Level | What | Where |
|---|---|---|
| 1st order | lumped die (C_die, R_die, R_leak), every supply pin with mutual coupling, fixture launch and feed | `analytic.py` (closed form), `netlists.first_order` (ngspice); they agree to 1e-6 (KAT-1) |
| 2nd order | bias-dependent n-well and ESD junctions, input/output cells, transistor-level gates, swept over V_DD × logic state | `netlists.second_order` with generic level-1, GF180MCU 6 V, SKY130 5 V, or custom models |
| Fixture | SMA launch, GCPW feed with conductor (√f) and dielectric (tan δ) loss | `analytic.line_abcd_lossy`, checked against scikit-rf (KAT-15) |
| Bias tee | not in the DUT model: the calibration removes it. Only the residual error from a different DC-port termination at cal and measurement is modelled | `fixture.biastee_residual` |

ngspice runs at the pad plane on a dense grid (4000 points/decade) and is
interpolated in log f onto the VNA grid. Python then adds the lossy feed and launch.

## Device model sets

| Set | Transistors | Junction diodes (n-well, n+ clamp, p+ clamp) | V_DD limit | Source |
|---|---|---|---|---|
| `generic` | level-1, per process family (74HC, CD4000B, 74LVC) | level-1 `dnw`, `dnp`, `dpn` | family range | ASSUMED values in `params.py` |
| `gf180` | `nmos_6p0`, `pmos_6p0` | `nwp_6p0`, `np_6p0`, `pn_6p0` | 6.6 V | GF180MCU PDK, bundled, Apache-2.0 |
| `sky130` | `sky130_fd_pr__nfet_g5v0d10v5`, `pfet_g5v0d10v5` (5 V oxide) | `parasitic__diode_ps2nw`, `diode_pw2nd_05v5`, `diode_pd2nw_05v5` | 5.5 V | SKY130 PDK typical corner, bundled subset, Apache-2.0 |
| `custom` | your files | your files | set in the dialog | *Measure > Custom device models* |

**SKY130 conventions.** The PDK's own library sets `.option scale=1.0u`, but
ngspice versions handle that option differently: 42 reset it on an `option`
command and applied it twice in a second analysis, while 45–47 scale differently
again. pinz's index file (`pinz_sky130.lib.spice`) therefore leaves the scale out.
Transistor geometry is written in metres, as for GF180. That is safe because the
subcircuit expressions that use `l` and `w` are switched off in the typical corner.
Diodes take area in µm² and perimeter in µm, which pairs with their per-µm²
parameters. KAT-10s compares SKY130 junction capacitance with a hand calculation
from the model files, KAT-16 checks every device's logic levels, and KAT-10r checks
that the AC result is the same with or without a preceding operating point.

**Which set to use.** None of them describes a 74HC part. The open PDKs give
physically consistent transistors and junctions from real processes; the
generic set is easy to tune. Comparing the sets shows how much a conclusion
depends on the device models: at 5 V a 74HC00's C_eff is 21 / 23 / 17 pF
(generic / GF180 / SKY130), while the logic-state contrasts (pin referencing
≈ +3 pF, internal state ≈ 0.2–0.3 pF) agree across all three.
