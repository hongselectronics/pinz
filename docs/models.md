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
| 2nd order | bias-dependent n-well and ESD junctions, input/output cells, transistor-level gates, swept over V_DD × logic state | `netlists.second_order` with generic level-1, GF180MCU 6 V, or custom models |
| Fixture | SMA launch, GCPW feed with conductor (√f) and dielectric (tan δ) loss | `analytic.line_abcd_lossy`, checked against scikit-rf (KAT-15) |
| Bias tee | not in the DUT model: the calibration removes it. Only the residual error from a different DC-port termination at cal and measurement is modelled | `fixture.biastee_residual` |

ngspice runs at the pad plane on a dense grid (4000 points/decade) and is
interpolated in log f onto the VNA grid. Python then adds the lossy feed and launch.
