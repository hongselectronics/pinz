# Parameters

Generated from `pinz/params.py` by `docs/gen.py`. *Source* says where a
value comes from (ASSUMED, TYPICAL, a document); *Calibrate with* names the measurement that should
replace it. *Range* is the plausibility range used for the orange highlight in the GUI.

## Sweep

| Parameter | Default | Unit | Range | Source | Calibrate with | Note |
|---|---|---|---|---|---|---|
| `f_start` | 100 k | Hz | 9 k - 1 G | DOC:Test_Plan 6.4 | frozen in TP-1 | planned VNA start; ACM2509 >= 20 kHz |
| `f_stop` | 3 G | Hz | 1 M - 20 G | DOC:Test_Plan 6.4 | frozen in TP-1 |  |
| `n_points` | 1601 | - | 11 - 200001 | DOC:Test_Plan 5.1.1 | frozen in TP-1 | matches ACM2509 characterization points; log spacing assumed |
| `spice_ppd` | 4000 | pts/dec | 100 - 20000 | KAT-2 | - | dense native ngspice grid (1000 failed KAT-2 at a 1.5 GHz anti-resonance); interpolated to the VNA grid |

## Fixture

| Parameter | Default | Unit | Range | Source | Calibrate with | Note |
|---|---|---|---|---|---|---|
| `c_launch` | 100 f | F | 0 - 2 p | ASSUMED | TP-1 1l (open/short coupons) | excess shunt C of the SMA edge launch; 0.05-0.2 pF is usual |
| `l_launch` | 100 p | H | 0 - 2 n | ASSUMED | TP-1 1l | excess series L of the launch pin |
| `tl_z0` | 50 | ohm | 20 - 120 | DOC:Ch.3 sec:method:fixture | TP-1 1l (TDR or through coupon) | 50-ohm GCPW feed per the fixture design principles |
| `tl_len` | 10 m | m | 0 - 200 m | ASSUMED | fixture layout (Eagle/KiCad) | launch-to-VDD-pad trace length |
| `tl_eeff` | 3.3 | - | 1 - 12 | TYPICAL | TP-1 1l (through coupon delay) | effective permittivity of GCPW on FR-4 |
| `tl_tand` | 0.02 | - | 0 - 0.05 | TYPICAL | TP-1 1l (through-coupon loss); laminate data sheet | effective dielectric loss tangent (FR-4 ~0.015-0.025); 0 = lossless |
| `tl_r_1ghz` | 15 | ohm/m | 0 - 200 | ASSUMED | TP-1 1l (through-coupon loss) | conductor resistance per metre at 1 GHz, scaled as sqrt(f) (skin effect); 0 = lossless |
| `l_gnd_return` | 500 p | H | 0 - 10 n | ASSUMED | TP-1 1l (0-ohm short at the footprint) | VSS pad(s) -> vias -> plane -> launch ground. On SOIC-14 pins 7 and 14 are at opposite corners, so this loop is not small |
| `c_decap` | 0 | F | 0 - 10 u | DOC:Ch.3 ponder | - | on-board decoupling on the measured VDD net; 0 = none (recommended, Ch. 3) |
| `temp_c` | 27 | degC | -55 - 150 | ASSUMED | logged bench / heater-block temperature (TP-1 1g) | device temperature for ngspice (.temp); ngspice and PDK nominal = 27 |
| `l_strap_h` | 2 n | H | 0 - 20 n | ASSUMED | fixture layout | header strap: input pin -> board VDD net (input = H) |
| `l_strap_l` | 1 n | H | 0 - 20 n | ASSUMED | fixture layout | header strap: input pin -> board ground (input = L) |

## Die, 1st order

| Parameter | Default | Unit | Range | Source | Calibrate with | Note |
|---|---|---|---|---|---|---|
| `c_die` | 16 p | F | 100 f - 5 n | ASSUMED | TP-2 fit (per device) | total VDD-VSS die C at 5 V; matches the 2nd-order generic model within ~10% |
| `r_die` | 2 | ohm | 10 m - 100 | ASSUMED | TP-2 fit | ESR: on-die grid + n-well/substrate spreading resistance |
| `r_leak` | 500 M | ohm | 1 k - 10 T | ASSUMED | JS220 I_DDQ per device (R = VDD/I_DDQ) | 5 V / 10 nA; healthy 74HC leak nA (Test_Plan 5.4) |

## Die, 2nd order

| Parameter | Default | Unit | Range | Source | Calibrate with | Note |
|---|---|---|---|---|---|---|
| `die_area` | 800 n | m^2 | 10 n - 100 u | ASSUMED | die photo / decap (TP-8 subset) or C(V) fit | active die area; scales the n-well junction |
| `nwell_fraction` | 0.15 | - | 0.01 - 0.8 | ASSUMED | TP-1 1h / TP-2 C(V) fit | fraction of die area that is n-well (dominant bias-dependent C) |
| `nwell_perim_factor` | 4.33 | - | 1 - 20 | ASSUMED | - | well perimeter / (4 sqrt(area)); >1 because wells are fragmented |
| `w_scale` | 1 | - | 0.05 - 20 | ASSUMED | - | multiplies every transistor width |
| `r_nwell` | 3 | ohm | 0 - 100 | ASSUMED | TP-2 fit (ESR at resonance) | series spreading resistance of the well junction |
| `a_clamp` | 2 n | m^2 | 0 - 100 n | ASSUMED | IBIS [POWER Clamp]/[GND Clamp] | VDD-VSS ESD diode (n+/p-sub) |
| `a_esd_io` | 300 p | m^2 | 0 - 10 n | ASSUMED | IBIS C_comp, datasheet C_I | each I/O protection diode, both polarities |
| `r_in` | 150 | ohm | 0 - 5 k | ASSUMED | - | input ESD series resistor (poly) |
| `c_pad` | 400 f | F | 0 - 5 p | ASSUMED | IBIS C_comp | bond pad to substrate |
| `c_int` | 3 p | F | 0 - 1 n | ASSUMED | TP-2 fit | linear on-die VDD-VSS C (metal overlap, poly) |
| `r_int` | 2 | ohm | 0 - 100 | ASSUMED | TP-2 fit |  |
| `r_leak2` | 500 M | ohm | 1 k - 10 T | ASSUMED | JS220 I_DDQ | explicit leak path |
| `l_mos_gf180` | 700 n | m | 500 n - 50 u | PDK:gf180 | - | 6 V device minimum-ish length |
| `l_mos_sky130` | 500 n | m | 500 n - 20 u | PDK:sky130 | - | 5 V device (g5v0d10v5) minimum length |
| `w_out_n` | 60 u | m |  | ASSUMED | - | output stage, ~20 mA sat at 4.5 V (generic) |
| `w_out_p` | 120 u | m |  | ASSUMED | - |  |
| `w_mid_n` | 10 u | m |  | ASSUMED | - | NOR2 stage |
| `w_mid_p` | 40 u | m |  | ASSUMED | - | series PMOS |
| `w_in_n` | 5 u | m |  | ASSUMED | - | input inverter |
| `w_in_p` | 10 u | m |  | ASSUMED | - |  |
| `l_diff` | 2.5 u | m | 200 n - 20 u | ASSUMED | - | drain/source diffusion length for AD/PD |

## Bias tee (residual only)

| Parameter | Default | Unit | Range | Source | Calibrate with | Note |
|---|---|---|---|---|---|---|
| `bt_c_block` | 10 n | F | 1 p - 10 u | ASSUMED (Lotus BT50M8G0P3A16V topology) | TP-1: 2-port S of the bias tee from 100 kHz | X_C < 0.4 ohm at 50 MHz; the 100 kHz-50 MHz band is below the rated range |
| `bt_l_choke` | 1 u | H | 1 n - 1 m | ASSUMED (Lotus BT50M8G0P3A16V topology) | TP-1: 2-port S of the bias tee from 100 kHz | X_L ~ 6 Z0 at 50 MHz |
| `bt_r_choke` | 500 m | ohm |  | ASSUMED | TP-1 |  |
| `bt_c_choke` | 300 f | F |  | ASSUMED | TP-1 | choke self-capacitance |
| `sup_r_cal` | 1 M | ohm | 0 - 1 T | ASSUMED | TP-1 | DC-port termination during cal (ADP5470 output off: treated as open; its real off-state Z is unknown) |
| `sup_r_meas` | 1.111 k | ohm | 0 - 1 G | DOC:JS220 datasheet (via Test_Plan 5.4) | TP-1 | JS220 18 uA range shunt (1111 ohm) + ADP5470 output |
| `sup_l_meas` | 300 n | H |  | ASSUMED | TP-1 | supply leads |
| `cable_td` | 0 | s |  | ASSUMED | - | bias tee -> reference plane cable delay; 0 = lumped at the plane (first pass) |

## Packages

| Package | Layout | Pins | Centre pin R / L / C | Corner pin R / L / C | k | Note |
|---|---|---|---|---|---|---|
| DIP-14 | dual | 14 | 250 mohm / 5.57 nH / 250 fF | 350 mohm / 9.57 nH / 650 fF | 0 | through-hole, 19 x 6.35 mm; AN-1205 MDIP-14 lead + 2.0 mm bond wire (wire length ASSUMED); R is AC at 1 GHz |
| SOIC-14 | dual | 14 | 50 mohm / 1.8 nH / 350 fF | 70 mohm / 3 nH / 400 fF | 0 | 1.27 mm pitch, 8.65 x 3.9 mm body; no AN-1205 row: use the vendor IBIS [Pin] data |
| TSSOP-14 | dual | 14 | 60 mohm / 1.2 nH / 250 fF | 80 mohm / 2 nH / 300 fF | 0 | 0.65 mm pitch; no AN-1205 row: use the vendor IBIS [Pin] data |
| SOT-23-5 | sot | 5 | 50 mohm / 1.2 nH / 250 fF | 50 mohm / 1.2 nH / 250 fF | 0 | single-gate logic (74LVC1G); AN-1205's SC-70 row is a smaller package |
| QFN-16 | quad | 16 | 76 mohm / 558 pH / 30 fF | 76 mohm / 558 pH / 30 fF | 0 | 3 x 3 mm; exposed pad tied to VSS; AN-1205 LLP lead + 0.75 mm bond wire (CSP/LLP column; wire length ASSUMED) |
| BGA-64 | array | 64 | 125 mohm / 1.49 nH / 40 fF | 175 mohm / 2.59 nH / 60 fF | 0.3 | wire-bond BGA, 0.8 mm pitch; several VDD/VSS balls in parallel; AN-1205 FBGA-81 (9 x 9 mm) range + 1.0 mm bond wire (ASSUMED); k between supply balls ASSUMED |
| SSOP-14 | dual | 14 | 350 mohm / 2.39 nH / 80 fF | 380 mohm / 3.36 nH / 150 fF | 0 | 0.65 mm pitch, 6.2 x 5.3 mm body; AN-1205 SSOP-28 + 1.0 mm bond wire, corner scaled to the shorter body |

## Devices

| Device | Family | Gate topology | Note |
|---|---|---|---|
| 74HC00 | 74HC | `nand2_inv_nor` | quad 2-input NAND; TI lists 'buffered inputs' (SCLS181H) |
| 74HC04 | 74HC | `inv_buf3` | hex inverter |
| CD4011B | CD4000B | `nand2_out2` | quad 2-input NAND, B-series buffered output |
| 74LVC1G00 | 74LVC | `nand2_unbuf` | single 2-input NAND; inputs on pins 1, 2 (A/B order differs by vendor), GND=3, Y=4, VCC=5 |
| 74HC02 | 74HC | `nor2_inv_nand` | quad 2-input NOR |
| 74HC08 | 74HC | `and2` | quad 2-input AND |
| 74HC86 | 74HC | `xor2` | quad 2-input XOR |
| CD4001B | CD4000B | `nor2_out2` | quad 2-input NOR, B-series buffered output |
| CD4069UB | CD4000B | `inv_unbuf` | hex inverter, unbuffered |
