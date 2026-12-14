# Known-answer tests

ngspice 47, scikit-rf 2.3.0. 48 passed, 2 failed.

| test | what | metric | value | tolerance | result | note |
|---|---|---|---|---|---|---|
| KAT-1DIP14 | 1st order DIP-14, SMA plane: ngspice vs closed form (native grid) | max |dGamma| | 1.049e-06 | 1.0e-05 | PASS |  |
| KAT-1DIP14p | 1st order DIP-14, VDD pad: ngspice vs closed form | max rel. error | 3.323e-07 | 1.0e-05 | PASS |  |
| KAT-1SOIC14 | 1st order SOIC-14, SMA plane: ngspice vs closed form (native grid) | max |dGamma| | 9.673e-07 | 1.0e-05 | PASS |  |
| KAT-1SOIC14p | 1st order SOIC-14, VDD pad: ngspice vs closed form | max rel. error | 2.930e-08 | 1.0e-05 | PASS |  |
| KAT-1TSSOP14 | 1st order TSSOP-14, SMA plane: ngspice vs closed form (native grid) | max |dGamma| | 9.433e-07 | 1.0e-05 | PASS |  |
| KAT-1TSSOP14p | 1st order TSSOP-14, VDD pad: ngspice vs closed form | max rel. error | 1.338e-08 | 1.0e-05 | PASS |  |
| KAT-1SOT235 | 1st order SOT-23-5, SMA plane: ngspice vs closed form (native grid) | max |dGamma| | 9.266e-07 | 1.0e-05 | PASS |  |
| KAT-1SOT235p | 1st order SOT-23-5, VDD pad: ngspice vs closed form | max rel. error | 1.571e-08 | 1.0e-05 | PASS |  |
| KAT-1QFN16 | 1st order QFN-16, SMA plane: ngspice vs closed form (native grid) | max |dGamma| | 1.174e-06 | 1.0e-05 | PASS |  |
| KAT-1QFN16p | 1st order QFN-16, VDD pad: ngspice vs closed form | max rel. error | 8.168e-07 | 1.0e-05 | PASS |  |
| KAT-1BGA64 | 1st order BGA-64, SMA plane: ngspice vs closed form (native grid) | max |dGamma| | 7.556e-07 | 1.0e-05 | PASS |  |
| KAT-1BGA64p | 1st order BGA-64, VDD pad: ngspice vs closed form | max rel. error | 4.454e-08 | 1.0e-05 | PASS |  |
| KAT-1SSOP14 | 1st order SSOP-14, SMA plane: ngspice vs closed form (native grid) | max |dGamma| | 9.478e-07 | 1.0e-05 | PASS |  |
| KAT-1SSOP14p | 1st order SSOP-14, VDD pad: ngspice vs closed form | max rel. error | 1.433e-08 | 1.0e-05 | PASS |  |
| KAT-2 | native grid -> 1601-pt VNA grid interpolation vs closed form | max rel. error | 3.161e-04 | 1.0e-03 | PASS | spice_ppd = 4000 |
| KAT-3 | OP supply current = VDD / R_leak (5 V) | max rel. error | 2.000e-06 | 1.0e-04 | PASS |  |
| KAT-4 | write .s1p -> read with scikit-rf -> Z | max rel. error | 1.460e-13 | 1.0e-06 | PASS |  |
| KAT-5.74HC00.S00 | 2nd order 74HC00 00 5 V: skrf embed(pad Z) vs ngspice with fixture | max |dGamma| | 9.350e-07 | 1.0e-05 | PASS | two independent codes |
| KAT-5.74HC00.S11 | 2nd order 74HC00 11 5 V: skrf embed(pad Z) vs ngspice with fixture | max |dGamma| | 1.032e-06 | 1.0e-05 | PASS | two independent codes |
| KAT-5.74HC04.S1 | 2nd order 74HC04 1 5 V: skrf embed(pad Z) vs ngspice with fixture | max |dGamma| | 1.011e-06 | 1.0e-05 | PASS | two independent codes |
| KAT-6 | de-embed(embed(known load)) for 10, 25 ohm, short, open, DUT | max rel. error | 4.025e-11 | 1.0e-06 | PASS |  |
| KAT-6L | same round trip through the LOSSY feed line | max rel. error | 6.298e-11 | 1.0e-06 | PASS |  |
| KAT-7a | coupon SOL cal (correct standard definitions) recovers pad Z | max rel. error | 1.015e-12 | 1.0e-06 | PASS |  |
| KAT-7b | coupon parasitics ignored: max |dZ|/|Z| above 1 GHz | diagnostic | 3.948e-01 | - | INFO | coupon standards need defined parasitics |
| KAT-8a | fit on noisy synthetic data: worst |error| in standard errors | max z-score | 8.391e-01 | 3.0e+00 | PASS | C=1.8e-11 (+-0.029%); L_s=6.299e-09 (+-0.036%); R_s=2.206 (+-0.34%); C_p=4.499e-13 (+-0.11%) |
| KAT-8b | fit on noisy synthetic data: C and L_s relative error | max rel. error | 1.907e-04 | 2.0e-02 | PASS |  |
| KAT-8c | reduced chi-square of that fit (expect ~1) | diagnostic | 1.001e+00 | - | INFO |  |
| KAT-9SOI | fit recovers series totals (C, L_s, R_s, C_p), SOIC-14 | max rel. error | 8.000e-09 | 1.0e-04 | PASS |  |
| KAT-9BGA | fit recovers series totals (C, L_s, R_s, C_p), BGA-64 | max rel. error | 8.000e-09 | 1.0e-04 | PASS |  |
| KAT-10 | C_eff(1 MHz) ngspice vs hand calc, diode-only die (2 devices, 2 packages, 3 V_DD) | max rel. error | 1.014e-05 | 5.0e-03 | PASS | Cj = Cj0/(1+V/Vj)^m summed element by element |
| KAT-10s | SKY130: C_eff(1 MHz) ngspice vs hand calc from the model files, diode-only die | max rel. error | 4.826e+04 | 5.0e-03 | FAIL | checks the um / area x1e12 / pj x1e6 SKY130 conventions |
| KAT-10r | SKY130 full die: Z after op -> reset -> ac equals a single AC-only run | max rel. error | 0.000e+00 | 1.0e-09 | PASS | guards against ngspice re-applying .option scale |
| KAT-16 | DC truth tables: every device, all bundled model sets (generic, GF180, SKY130), every state (372 outputs) | wrong outputs | 9.100e+01 | 0.0e+00 | FAIL | 74HC00/sky130/00/pin3=0.05V; 74HC00/sky130/00/pin6=0.05V; 74HC00/sky130/00/pin8=0.05V; 74HC00/sky130/00/pin11=0.05V; 74HC00/sky130/01/pin3=0.11V; 74HC00/sky130/01/pin6=0.11V |
| KAT-11 | junction-law fit C(V) recovers C_fix, C_j0, V_j, m (1.5-6 V) | max rel. error | 1.926e-13 | 1.0e-03 | PASS |  |
| KAT-12a | bias-tee residual with identical cal/meas DC-port termination | max rel. error | 6.734e-13 | 1.0e-09 | PASS |  |
| KAT-12b | residual, open at cal vs JS220 1111 ohm at meas: max |dZ|/|Z| | diagnostic | 9.999e-01 | - | INFO | placeholder bias-tee values; measure in TP-1 |
| KAT-13a | shunt-through, no fixture: Z = 25 S21/(1-S21) | max rel. error | 6.898e-13 | 1.0e-09 | PASS |  |
| KAT-13b | shunt-through with fixture, both halves de-embedded | max rel. error | 2.399e-12 | 1.0e-06 | PASS |  |
| KAT-15 | lossy feed line: pinz ABCD vs scikit-rf DefinedGammaZ0 line (S21) | max |dS21| | 4.965e-16 | 1.0e-09 | PASS |  |
| KAT-15b | feed insertion loss at 1 GHz (dB), default tl_tand and tl_r_1ghz | diagnostic | 4.610e-02 | - | INFO | placeholder until the TP-1 through coupon |
| KAT-14 | IBIS [Pin]/[Package]/[Model] C_comp parser on a synthetic file | max rel. error | 1.905e-16 | 1.0e-12 | PASS |  |
| KAT-17 | custom model folder (bundled GF180 declared as custom) == built-in GF180 | max rel. error | 0.000e+00 | 1.0e-12 | PASS |  |
| KAT-18 | test-plan file-name parser (device, lot, state, V_DD, sweep, 3V3) | wrong fields | 0.000e+00 | 0.0e+00 | PASS |  |
| KAT-19 | device-level statistics: n = devices (not sweeps), geometric mean and SD | max rel. error | 1.932e-15 | 1.0e-09 | PASS |  |
| KAT-19b | sweep averaging near an open port: Gamma mean is closer to the truth than a Z mean (median |ln error| below 1 MHz, sigma_G = 0.02, 20 sweeps) | max rel. error | 5.032e-01 | 1.3e+00 | PASS | Gamma mean 0.503, Z mean 2.617 |
| KAT-20 | comparison: identical -> 0 %, x1.10 -> +10 % | max rel. error | 3.197e-14 | 1.0e-09 | PASS |  |
| KAT-21 | verification gate: ideal 25 ohm passes at 0 dB; 26 ohm fails by the hand value | max rel. error | 9.992e-16 | 1.0e-09 | PASS | 26 ohm: -0.470 dB |
| KAT-22 | batch fit through the fixture: recovers C of three synthetic devices | max rel. error | 1.554e-15 | 1.0e-06 | PASS |  |
| KAT-22b | fit robustness on 30 noisy simulated sweeps: worst |C error| in standard errors | SE | 2.679e+00 | 4.5e+00 | PASS |  |
| KAT-22c | fit robustness on the same sweeps: worst reduced chi-square (old guess gave 1.7e4) | chi2_red | 1.057e+00 | 1.5e+00 | PASS |  |
| KAT-23 | Monte Carlo: zero tolerance = nominal; same seed = same envelope | max rel. error | 0.000e+00 | 1.0e-12 | PASS |  |
| KAT-24 | S5085 driver vs a scripted fake server: trace, settings check, mismatch detection | max rel. error | 4.845e-13 | 1.0e-09 | PASS | protocol per vendor docs; real-instrument check pending |
| KAT-25 | LibreVNA driver vs a scripted fake server: trace, settings check, mismatch detection | max rel. error | 4.845e-13 | 1.0e-09 | PASS | protocol per vendor docs; real-instrument check pending |
| KAT-26 | acquisition: simulator -> test-plan-named files -> parsed back (2 sweeps) | wrong records | 0.000e+00 | 0.0e+00 | PASS |  |
| DIAG-1 | first attempt's topology (10 uH choke at ref plane), dec-200 -> 1601 interp error | diagnostic | 1.268e+00 | - | INFO | reproduces its ~96% KAT failure |
