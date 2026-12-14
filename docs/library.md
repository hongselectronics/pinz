# Device and package library

Devices, packages and process families can be added as YAML files without
changing code. pinz reads, in order:

1. `pinz/data/library/{devices,packages,families}/*.yaml` (shipped);
2. the user library: `$PINZ_LIBRARY`, else `~/.pinz/library/{devices,packages,families}/`.

A later file with the same `name` replaces an earlier one. Give each value's origin in
`source` and in comments (see the shipped `SSOP-14.yaml`). A file that fails to load is
reported in the log and skipped. Numbers may use engineering notation (`1.3n`, `0.28p`).
*Library > Save current device/package as YAML* writes a template; edit it, then
*Library > Reload*.

## Device

```yaml
name: 74HC02
family: 74HC                 # 74HC, CD4000B, 74LVC, or one from families/
gate: nor2_inv_nand          # gate topology, see below
inputs_per_gate: 2
note: quad 2-input NOR
die: {die_area: 0.8e-6}      # optional overrides of 2nd-order die parameters
pinouts:
  14:                        # pin count of the package this pinout is for
    vdd: [14]
    vss: [7]
    gates:
      - {in: [2, 3], out: 1}
      - {in: [5, 6], out: 4}
      - {in: [8, 9], out: 10}
      - {in: [11, 12], out: 13}
```

Gate topologies (transistor-level bodies in `netlists.py`):

| Topology | Gate |
|---|---|
| `nand2_inv_nor` | NAND2 with buffered (inverter + NOR) output, 74HC00 style |
| `nand2_out2` | NAND2 with a two-inverter output, CD4011B style |
| `nand2_unbuf` | plain NAND2 (74LVC1G00) |
| `nor2_inv_nand` | NOR2, buffered, 74HC02 style |
| `nor2_out2` | NOR2 with a two-inverter output, CD4001B style |
| `and2` | NAND2 + inverter |
| `xor2` | four NAND2 + input and output inverters |
| `inv_buf3` | three-stage buffered inverter (74HC04) |
| `inv_unbuf` | single inverter (CD4069UB) |

KAT-16 checks the DC truth table of every device, with every model set, in every input state.
A new device therefore gets the same check the next time `pinz kat` runs.

## Package

```yaml
name: SSOP-14
layout: dual                 # dual (DIP/SO), quad (QFN), array (BGA), sot
n_pins: 14
center: {r: 0.35, l: 2.39n, c: 0.08p}   # pin nearest the side centre
corner: {r: 0.38, l: 3.36n, c: 0.15p}   # corner pin; others interpolated
k_mutual: 0                  # coupling between same-net pins
epad: {r: 0.01, l: 0.1n, c: 0.5p}       # optional exposed pad (to VSS)
n_supply: 1                  # BGA: number of VDD (and VSS) balls
source: DERIVED:AN-1205       # TYPICAL, DOC:<document>, DERIVED:<document>, ASSUMED
note: 0.65 mm pitch, 6.2 x 5.3 mm body
```

## Process family

```yaml
name: 74AHC
vdd_min: 2.0
vdd_max: 5.5
l_mos: 0.8u                  # generic level-1 gate length
vto_n: 0.6
vto_p: -0.65
kp_n: 80u
kp_p: 30u
tox: 15n
note: ASSUMED values
```
