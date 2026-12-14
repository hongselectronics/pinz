<p align="center"><img src="pinz/data/icons/pinz_256.png" width="128" alt="pinz icon"></p>

# pinz: supply-pin impedance models of CMOS ICs

[![tests](https://github.com/hongselectronics/pinz/actions/workflows/tests.yml/badge.svg)](https://github.com/hongselectronics/pinz/actions/workflows/tests.yml)

**Status: version 0.2.0, 2026-12-13. Every model output here is SIMULATED with
assumed parameters. Nothing has been compared with a measurement yet.** The
known-answer tests pass (48 checks and 5 diagnostics; see [results/kat/kat_report.md](results/kat/kat_report.md)),
which shows the code computes what it says it computes. It does not show that
the parameter values describe a real 74HC00. TP-1 and TP-2 data must calibrate
them (see [What needs measurement](#what-needs-measurement)).

`pinz` models the impedance a VNA sees at the SMA reference plane when the
port drives the **VDD supply pin** of an unpowered or powered CMOS IC (VSS to
fixture ground; DC supply through the bias tee). It is a Python package with a
command line and a PySide6 GUI, for Linux, macOS and Windows, released under
the MIT License. It uses ngspice for the transistor-level model and scikit-rf
for Touchstone I/O, de-embedding and calibration.

- **1st order** (closed form and ngspice): fixture launch + lossy 50-ohm feed, the
  package's VDD/VSS pins (any number, with mutual coupling), and a lumped die
  (C_die + ESR, leakage). Updates live in the GUI.
- **2nd order** (ngspice): bias-dependent n-well and ESD junctions, I/O cells
  and transistor-level gates for 74HC00, 74HC02, 74HC04, 74HC08, 74HC86,
  CD4001B, CD4011B, CD4069UB and 74LVC1G00, swept over V_DD and logic state.
  There are three device-model sets: a self-contained generic level-1 set per
  process family; the open **GF180MCU 6 V** devices (`nmos_6p0`, `pmos_6p0`,
  `nwp_6p0`, `np_6p0`, `pn_6p0`, Apache-2.0, bundled); and **custom** models
  from your own SPICE files.
- **Packages**: DIP-14, SOIC-14, SSOP-14, TSSOP-14, SOT-23-5, QFN-16 (exposed
  pad) and a generic wire-bond BGA, each with per-pin R/L/C that depends on pin
  position. You can edit every pin, or load the pins (and the input C_comp) from a vendor **IBIS** file.
  Devices, packages and process families can be added as **YAML** files.
- **Measured data**: load many files named by the test-plan convention, group
  them, show device-level means and spread (n = devices), compare two groups
  against the measurement uncertainty, batch-fit the first-order model with
  confidence intervals, and check verification standards. De-embed with the
  fixture model or with on-board SOL coupons.
- **Instruments**: acquire from a Copper Mountain S5085 or a LibreVNA over
  SCPI (and I_DDQ from a Joulescope JS220), with test-plan file names and a
  settings check against the calibration. Untested on hardware so far.
- **Reproducibility**: every output records the pinz version, git commit,
  ngspice version, model-file hashes and project hash.

Full documentation: [`docs/`](docs/index.md) (build with `mkdocs serve`).
A worked example with SIMULATED data: [`examples/quickstart.ipynb`](examples/quickstart.ipynb).

## Install

You need Python 3.9 or newer. ngspice 38 or newer is needed for the 2nd-order
model and the full test suite; it was developed with ngspice 42. Without
ngspice, the 1st-order model, fitting and the GUI still work.

**Linux (incl. WSL Ubuntu 24.04)**

```bash
sudo apt install ngspice python3-venv git
git clone https://github.com/hongselectronics/pinz.git
cd pinz
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[gui,test]"
python -m pinz kat
```

Expected last line: `ALL PASS -> .../pinz/results/kat/kat_report.md`.
On WSL the GUI needs WSLg (Windows 11). Running it natively on Windows is simpler.

**Windows (PowerShell), native**

1. Download the ngspice Windows 64-bit zip from <https://ngspice.sourceforge.io/download.html>
   and unzip it so that `C:\Spice64\bin\ngspice_con.exe` exists. pinz looks there
   automatically; otherwise set the path in the GUI under *Help > Set ngspice path*,
   or with `$env:PINZ_NGSPICE`.
2. Clone, create the environment and install:

```powershell
git clone https://github.com/hongselectronics/pinz.git
cd pinz
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[gui,test]"
python -m pinz kat
```

Expected last line: `ALL PASS -> ...\pinz\results\kat\kat_report.md`.
If `Activate.ps1` is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

**macOS**: `brew install ngspice`, then the Linux steps from the `python3 -m venv` line on.

**Desktop builds and PyPI.** Once a version is released, zipped desktop apps
for Windows, macOS and Linux are attached to the GitHub release, and
`pip install "pinz[gui]"` installs from PyPI. Neither bundles ngspice. See
[docs/releasing.md](docs/releasing.md) for how releases are made.

## Use

```
pinz-gui                       # or: python -m pinz gui
python -m pinz kat             # known-answer tests: run first, after every change
python -m pinz all             # kat, 1st order, 2nd-order sweep, bias tee, fit demo -> results/
python -m pinz first  --package DIP-14 --set c_die=20p l_gnd_return=0.3n
python -m pinz second --device 74HC04 --models gf180 --vdd 2 3.3 5
python -m pinz fit measured.s1p --fmax auto              # model de-embedding, fit, plots
python -m pinz fit dut.s1p --deembed coupons --open o.s1p --short s.s1p --load l.s1p
python -m pinz first --ibis sn74hc00.ibs --package SOIC-14   # pin R/L/C from the vendor IBIS
python -m pinz batch data/ --uncertainty tp1_sigma.csv       # fit every measured file -> batch_fit.csv
python -m pinz compare --a data/L01 --b data/L02 --k 2       # group B vs A, +-2 sigma -> CSV + figure
```

Every run saves `project.json` (device, package, pin edits, parameter
overrides), so a GUI session can be reproduced from the command line with
`--project project.json`. The GUI's *File > Save project* writes the same file.

The GUI (described in full in [docs/gui.md](docs/gui.md)):

![pinz main window](docs/img/gui_main.png)

- **Left:** device, package and model set; one tab per parameter group with
  unit, source and the test that should calibrate each value (changed values
  bold, implausible values orange); a search box and a *changed only* filter;
  the per-pin R/L/C table; a parameter slider that redraws live or draws a
  family of curves.
- **Centre:** |Z|/phase/|S11|, Smith chart, series R/C/L, admittance G/B, or a
  group comparison, at the SMA plane or the VDD pad. Click to place markers
  M1–M4 (readout table, M2−M1, snap to resonances), hold a reference trace,
  and show a Monte Carlo envelope over assumed tolerances.
- **Right:** the 2nd-order sweep (background, cancellable), single-file fit,
  and the **Data** tab for grouped measured files, comparisons and batch fits.
- **Menus:** undo/redo, autosave and recent projects, HTML/PDF report
  export, instruments, coupons, verification standards, uncertainty file,
  custom device models, and the YAML library.
- **Themes:** System, Light, Dark, Solarized Light/Dark and Darcula
  (*Ctrl+Shift+D* toggles Light/Dark, *Ctrl+G* the grid). Themes change only
  the screen. Every figure meant for print (exported figures, the report, and
  everything in `results/`) is drawn in the Light theme, white, at 300 dpi.

## Model hierarchy and Chapter 4

| Ch. 4 level | Here | Status |
|---|---|---|
| 1. Lumped equivalent circuit (Fig. `fig:model:lumped`: R_pkg, L_pkg, C_die(s), R_loss) | 1st order: `analytic.py`, `netlists.first_order`; fit in `fit.py` | Done. Adds the fixture launch/feed, a separate VSS path and the VDD-pin shunt C, which Ch. 4's figure leaves out |
| 2. Package and fixture parasitics (IBIS, field solver, measurement) | `packages.py` library + IBIS reader; fixture launch/feed model; coupon SOL cal; ±20 % sensitivity table | Values are TYPICAL until vendor IBIS files and TP-1 coupon data replace them |
| 3. Transistor-level primitives (Ch. 4 plans Cadence/Spectre with SKY180/NCSU/TSMC) | 2nd order: ngspice with generic level-1 or GF180MCU 6 V devices | An open stand-in, not the dissertation's PDK. The same netlist structure can take any PDK's models |

The model topology follows the chip / package / board split of the LECCS
models of Iokibe et al. [1], [2]: Z_IC between Vdd and Vss, measured one-port
at the pads, with the package L split between the Vdd and Vss halves. The
two-port shunt-through export follows the low-impedance PDN measurement
practice of Goral et al. [3], [4].

```
SMA ref. plane --C_launch--L_launch--[50 ohm feed, td]-- VDD pad (board)
  VDD pad --C_pin--R_pin--L_pin-- vdd_die     (one branch per VDD pin; K between same-net pins)
  vdd_die -- n-well junction + clamp + C_int + leak + I/O cells + gates -- vss_die
  vss_die --L_pin--R_pin-- VSS pads --L_gnd_return-- fixture ground
  input pins: lead R/L/C -- header strap to board VDD (H) or ground (L)
  output pins: lead R/L/C, open on the fixture
```

The port is an ideal source `Vport port 0 dc=VDD ac=1`, so Z = V/I is the
impedance at the calibrated reference plane. The **bias tee is not in the DUT
model**: the calibration at the SMA end of the cable, downstream of the bias
tee (Test_Plan 6.1 step 4), removes it. Its effect is modeled separately as the
error left when the DC-port termination differs between calibration and
measurement (`fixture.biastee_residual`).

## What was wrong with the first attempt

The first attempt (kept unchanged in the author's working folder, not in this
repository) had three faults:

1. **The 2nd-order die was shorted.** Its package nodes `a1` (between Rvdd and
   Lvdd) and `b1` (between Rvss and Lvss) had the same names as gate 1's inputs
   `a1` and `b1`. The 1-ohm input-tie resistors therefore connected the package
   nodes across the die: |Z| ≈ 1.1 ohm at 100 kHz, 2.5 A of DC at 5 V, a
   negative C and no V_DD dependence. Every gate and I/O cell is now a
   `.subckt` with local nodes.
2. **The 10 uH bias-tee choke sat at the reference plane.** The calibration
   removes the bias tee, so the choke does not belong in the DUT model. It
   created a Q ≈ 1200 parallel resonance at 9.46 MHz with the DUT C. That was
   the "resonance stuck at 10 MHz".
3. **The known-answer check failed because of interpolation, not SPICE.** On
   ngspice's own frequency grid, ngspice and the closed form agreed to
   1×10⁻⁷. The 96 % error came from linear interpolation of the dec-200 grid
   across that Q ≈ 1200 resonance (DIAG-1 in the KAT report reproduces it).
   The T-line and `wrdata` parsing were correct. The dense grid is now 4000
   points/decade, chosen because 1000 failed KAT-2 at a 1.5 GHz anti-resonance.

## Known-answer tests (AI_Usage_Workflow V2/V3)

`python -m pinz kat` (or `pytest`) runs 48 checks and 5 diagnostics in about
10 s and writes `kat_report.md`/`.csv`. `pytest` adds offscreen GUI tests.
They cover:

- **ngspice vs closed form**, for all 6 packages: multi-pin BGA with mutual K,
  and QFN with unequal pin and exposed-pad branches. Errors are ≤1.2×10⁻⁶ in Γ
  at the SMA plane and ≤8×10⁻⁷ relative at the pad.
- **Interpolation** from the native grid onto the 1601-point VNA grid: 3.2×10⁻⁴.
- **Simulated I_DD at the operating point** = V/R_leak, the JS220 known-resistor analogue.
- **Touchstone round trip** through scikit-rf.
- **scikit-rf embedding of an ngspice pad-plane Z** = ngspice with the fixture.
  This checks two independent codes against each other (V3) at the transistor level.
- **De-embedding round trip** with 10 and 25 ohm, short, open and DUT loads.
- **Coupon SOL second-tier calibration**: exact with correct standard definitions.
  With the coupon parasitics ignored, the error is 39 % above 1 GHz (diagnostic).
- **Fit recovery**:
  - Noisy synthetic data: within 0.84 standard errors, reduced χ² = 1.00.
  - Identifiable series totals of the full model, for SOIC and BGA.
- **Junction capacitance**: ngspice vs a hand calculation element by element
  (two devices, two packages, three V_DD values): 1×10⁻⁵ relative.
- **Junction-law fit**: recovers C_fix, C_j0, V_j and m.
- **Bias-tee residual**: zero when the cal and measurement terminations match.
- **Shunt-through**: Z = 25 S21/(1−S21), with and without the fixture.
- **IBIS parser** including C_comp: on a synthetic file with known values.
- **Lossy feed line** vs scikit-rf's `DefinedGammaZ0`: 5×10⁻¹⁶ (KAT-15).
- **DC truth tables** of every device with both built-in model sets: 248 outputs, 0 wrong (KAT-16).
- **Custom models**: GF180 declared as a custom set reproduces the built-in results exactly (KAT-17).
- **Measured-data tools**: file-name parser, device-level statistics,
  Γ-domain averaging (a Z average is 5× worse near an open port, KAT-19b),
  comparison, verification gate, batch fit, and fit robustness on 30 noisy
  sweeps (KAT-22b/c; KAT-22c fails on the earlier initial guess, which took a
  noise dip for the resonance), Monte Carlo.
- **Instruments**: S5085 and LibreVNA drivers against scripted SCPI servers,
  and simulated acquisition → test-plan files → parser (KAT-24–26).

## Initial results (SIMULATED, 74HC00 in SOIC-14, assumed parameters)

The files are in `results/`. Treat each point as a hypothesis for TP-1/TP-2,
not as a finding.

1. **One main series resonance.** It sits at 404 MHz, |Z| = 2.18 ohm, with
   C_eff(1 MHz) = 17.7 pF in the 1st order (fig1). Version 0.1 had a lossless
   feed and gave 2.05 ohm; the assumed feed loss (0.05 dB at 1 GHz) adds
   0.13 ohm and changes nothing else in this list. In the ±20 % sensitivity
   study (fig2):

   | Parameter changed by ±20 % | Resonance shift |
   |---|---|
   | C_die | −8.7 / +11.7 % |
   | VDD+VSS pin L | −5.6 / +6.8 % |
   | 10 mm feed length | −3.1 / +3.4 % |
   | ground-return L | ±0.5 % |
   | launch C, pin C, R | < 0.05 % |

   The feed matters as much as either package lead, so de-embedding (or
   identical boards) is not optional.
2. **C falls with V_DD, as the n-well junction does.** From 0 to 6 V, C_eff goes
   from 30 to 20 pF (generic set) and from 32 to 22 pF (GF180), and the first
   resonance rises from 290–310 MHz to 365–390 MHz (fig3, fig4). Above 1.5 V,
   C(V) = C_fix + C_j0/(1+V/V_j)^m fits with V_j ≈ 0.62 V, m ≈ 0.34 (generic)
   and V_j ≈ 0.52 V, m ≈ 0.29 (GF180). Those are close to each set's n-well
   diode parameters, so the bias dependence above threshold is n-well
   dominated. TP-1 1h (0.5 V steps) tests this directly.
3. **The MOS gate capacitance switches on near threshold.** C_eff rises between
   0.5 and 1 V in every state and in both model sets (fig4a). A finer V_DD step
   below 1.5 V in TP-1 1h would show whether real parts do this.
4. **Most of the "logic-state" signal comes from the pins, not the gates.** At
   5 V, state 11 vs 00 changes C_eff by +3.2 to +3.3 pF (≈12 % in |Z| below
   100 MHz, fig5a), split as (generic to GF180):

   | Contribution | Change in C_eff |
   |---|---|
   | 8 input pins switching from VSS- to VDD-referenced (pad, lead and ESD diode C) | +5.9 to +6.2 pF |
   | 4 output pins going low | −2.8 to −2.9 pF |
   | **Total, 11 vs 00** | **+3.2 to +3.3 pF** |

   States 01 and 10 have the same pin ties, so their difference isolates the
   die's internal state: 0.17–0.27 pF, about 1 % in |Z| (fig5b,
   `state_decomposition.csv`). This answers the Ch. 4 \ponder only within
   these assumed values. If it holds, H1's logic-state part is mostly a
   pin-referencing effect, and the 01-vs-10 contrast is the probe of internal
   state, about 1 % against the TP-1 remount repeatability.
5. **More resonances above the first.** Input-tie straps and output pins add
   resonances near 1.0–1.8 GHz. The single-resonance lumped model fits a
   transistor-level pseudo-measurement only below the second resonance:

   | Fit band | Reduced χ² |
   |---|---|
   | up to 747 MHz (`--fmax auto`) | 2.9 |
   | full band | 2550 |

   The fitted values are *effective*: C_p = 3.8 pF absorbs the pin networks,
   against a VDD-pin C of 0.4 pF. The fit band must be pre-registered after
   TP-2, as the AI workflow 6.1 requires.
6. **The generic level-1 set misbehaves in state 01.** C(V) has a kink near 3 V
   (`junction_fit.csv` flags it: `law_fits = NO`). The NOR2's series PMOS stack
   leaves an internal node floating, and level-1 MOSFETs have no subthreshold
   conduction, so junction leakage sets that node's voltage. GF180 (BSIM4)
   does not show it. Use GF180 for state effects. The physics remains a
   hypothesis: floating stack-node bias depends on leakage ratios, which may
   differ between manufacturers.
7. **Bias tee (Lotus BT50M8G0P3A16V).** Fig7 shows two things:
   - *Termination mismatch dominates the low band.* If the cal is done with the
     supply open and the DUT is measured through the JS220 on its 18 uA range
     (1111 ohm), the supply path sits uncorrected in parallel with the DUT: the
     error is ≈100 % below 10 MHz and up to 65 % from 10 to 50 MHz. With the
     same DC-port termination at cal and measurement, the error is zero.
   - *The planned band starts below the tee's rating.* The tee is rated
     50 MHz–8.2 GHz, so 100 kHz–50 MHz (2.7 decades) is outside it. The error
     box stays invertible with the assumed values (−5.8 dB round trip at
     100 kHz), but the datasheet gives no L or C values, so a TP-1 measurement
     must settle this.
   See [Flags for the test plan](#flags-for-the-test-plan).
8. **Below about 1 MHz the impedance is poorly determined.** The DUT is tens of
   kΩ there, so Γ ≈ 1. With the ACM2509's 36 dB directivity below 1 MHz, the
   pseudo-measurement scatters widely (fig6). The shunt-through two-port
   (`*_SHUNT.s2p`, TP-1 1k) is the better low-frequency check.

## Flags for the test plan

None of these edits are made; Test_Plan and Dissertation_Latex were left untouched.

- **TP-1, calibrate with the measurement's DC-port termination.** Connect the
  ADP5470 with its output enabled at 0 V, and lock the JS220 on the same range
  as for the measurement, during the ACM2509 cal. 0 V is within the ACM's
  10 V DC limit, and the script's "rail off during cal" rule then becomes
  "rail at 0 V during cal". Alternatively, add a series isolation element at
  the DC port and characterize it. Otherwise the low band measures the supply
  path, not the DUT.
- **TP-1, measure the bias tee itself.** Take its two-port S from 100 kHz with
  the DC port terminated as in the measurement (fills the `bt_*` parameters),
  and decide the lowest usable frequency. If the low band is needed, consider a
  bias tee rated down to ~100 kHz.
- **TP-1 1l, define the coupon standards.** The open, short and load coupons
  need defined parasitics (field solver or design), or the coupon calibration
  is wrong by tens of % above 1 GHz (KAT-7b).
- **TP-2, consider adding states.** Add inputs-tied-but-unpowered, or the same
  ties with the device removed (strap-only board), to separate the pin/tie
  capacitance from die state. Pre-register the lumped-fit band.
- **Ch. 3 citation.** Ch. 3 cites the Mini-Circuits ZX85-12G-S+
  (`minicircuits_zx85`). That unit was damaged; the bench now uses the Lotus
  BT50M8G0P3A16V, so the citation and the uncertainty discussion should change.
- **Ch. 4 PDK.** Ch. 4 names SKY180/NCSU/TSMC under Cadence. The open GF180
  models here are a stand-in for prototyping. Record the PDK and version with
  every result, as TP-4 asks.

## What needs measurement

| Parameter(s) | Measurement |
|---|---|
| `c_launch`, `l_launch`, `tl_len`, `tl_eeff`, `l_gnd_return` | TP-1 1l: empty-fixture, 0-ohm short at the footprint, known capacitor; through-coupon delay |
| VDD/VSS/I/O pin R, L, C | Vendor IBIS `[Pin]` (`--ibis`), then TP-2 unpowered fits (TP-4) |
| `c_die`, `r_die` (1st order), `c_int`, `r_int`, `r_nwell` | TP-2 fits per device, band pre-registered |
| `die_area`, `nwell_fraction`, `nwell_perim_factor` | TP-1 1h / TP-2 C(V) fit; die photo for any decapped subset |
| `a_clamp`, `a_esd_io`, `c_pad` | IBIS clamp curves and C_comp; datasheet C_I |
| `r_leak`, `r_leak2` | JS220 I_DDQ per device (R = V_DD / I_DDQ) |
| `bt_*`, `sup_*` | TP-1 two-port S of the BT50M8G0P3A16V with the DC port terminated as in measurement; ADP5470 output impedance on and off |
| Gate topology and transistor sizes | Not observable directly. Constrained by the state contrasts of TP-2/TP-3 (01 vs 10, 00 vs 11), the C(V) shape, and decap where available |
| `sigma_gamma` (fit weights) | TP-1 GUM budget (variance components 1a–1d). The current weights are the ACM2509/S5085 specification bounds |

## Assumptions and parameter sources

Source tags: **ASSUMED** = engineering estimate with no document behind it;
**TYPICAL** = typical range for the part class, still needing a source;
**DOC:** = taken from the named document; **PDK:gf180** = GF180MCU model file;
**KAT-2** = set by a known-answer test. The table is generated from
`pinz/params.py`, and the GUI shows the same table.

| Parameter | Value | Unit | Group | Source | Calibrate with | Note |
|---|---|---|---|---|---|---|
| `f_start` | 1e+05 | Hz | sweep | DOC:Test_Plan 6.4 | frozen in TP-1 | planned VNA start; ACM2509 >= 20 kHz |
| `f_stop` | 3e+09 | Hz | sweep | DOC:Test_Plan 6.4 | frozen in TP-1 |  |
| `n_points` | 1601 | - | sweep | DOC:Test_Plan 5.1.1 | frozen in TP-1 | matches ACM2509 characterization points; log spacing assumed |
| `spice_ppd` | 4000 | pts/dec | sweep | KAT-2 | - | dense native ngspice grid (1000 failed KAT-2 at a 1.5 GHz anti-resonance); interpolated to the VNA grid |
| `c_launch` | 1e-13 | F | fixture | ASSUMED | TP-1 1l (open/short coupons) | excess shunt C of the SMA edge launch; 0.05-0.2 pF is usual |
| `l_launch` | 1e-10 | H | fixture | ASSUMED | TP-1 1l | excess series L of the launch pin |
| `tl_z0` | 50 | ohm | fixture | DOC:Ch.3 sec:method:fixture | TP-1 1l (TDR or through coupon) | 50-ohm GCPW feed per the fixture design principles |
| `tl_len` | 0.01 | m | fixture | ASSUMED | fixture layout (Eagle/KiCad) | launch-to-VDD-pad trace length |
| `tl_eeff` | 3.3 | - | fixture | TYPICAL | TP-1 1l (through coupon delay) | effective permittivity of GCPW on FR-4 |
| `tl_tand` | 0.02 | - | fixture | TYPICAL | TP-1 1l (through-coupon loss); laminate data sheet | effective dielectric loss tangent (FR-4 ~0.015-0.025); 0 = lossless |
| `tl_r_1ghz` | 15 | ohm/m | fixture | ASSUMED | TP-1 1l (through-coupon loss) | conductor resistance per metre at 1 GHz, scaled as sqrt(f) (skin effect); 0 = lossless |
| `l_gnd_return` | 5e-10 | H | fixture | ASSUMED | TP-1 1l (0-ohm short at the footprint) | VSS pad(s) -> vias -> plane -> launch ground. On SOIC-14 pins 7 and 14 are at opposite corners, so this loop is not small |
| `c_decap` | 0 | F | fixture | DOC:Ch.3 ponder | - | on-board decoupling on the measured VDD net; 0 = none (recommended, Ch. 3) |
| `temp_c` | 27 | degC | fixture | ASSUMED | logged bench / heater-block temperature (TP-1 1g) | device temperature for ngspice (.temp); ngspice and PDK nominal = 27 |
| `l_strap_h` | 2e-09 | H | fixture | ASSUMED | fixture layout | header strap: input pin -> board VDD net (input = H) |
| `l_strap_l` | 1e-09 | H | fixture | ASSUMED | fixture layout | header strap: input pin -> board ground (input = L) |
| `c_die` | 1.6e-11 | F | die1 | ASSUMED | TP-2 fit (per device) | total VDD-VSS die C at 5 V; matches the 2nd-order generic model within ~10% |
| `r_die` | 2 | ohm | die1 | ASSUMED | TP-2 fit | ESR: on-die grid + n-well/substrate spreading resistance |
| `r_leak` | 5e+08 | ohm | die1 | ASSUMED | JS220 I_DDQ per device (R = VDD/I_DDQ) | 5 V / 10 nA; healthy 74HC leak nA (Test_Plan 5.4) |
| `die_area` | 8e-07 | m^2 | die2 | ASSUMED | die photo / decap (TP-8 subset) or C(V) fit | active die area; scales the n-well junction |
| `nwell_fraction` | 0.15 | - | die2 | ASSUMED | TP-1 1h / TP-2 C(V) fit | fraction of die area that is n-well (dominant bias-dependent C) |
| `nwell_perim_factor` | 4.33 | - | die2 | ASSUMED | - | well perimeter / (4 sqrt(area)); >1 because wells are fragmented |
| `w_scale` | 1 | - | die2 | ASSUMED | - | multiplies every transistor width |
| `r_nwell` | 3 | ohm | die2 | ASSUMED | TP-2 fit (ESR at resonance) | series spreading resistance of the well junction |
| `a_clamp` | 2e-09 | m^2 | die2 | ASSUMED | IBIS [POWER Clamp]/[GND Clamp] | VDD-VSS ESD diode (n+/p-sub) |
| `a_esd_io` | 3e-10 | m^2 | die2 | ASSUMED | IBIS C_comp, datasheet C_I | each I/O protection diode, both polarities |
| `r_in` | 150 | ohm | die2 | ASSUMED | - | input ESD series resistor (poly) |
| `c_pad` | 4e-13 | F | die2 | ASSUMED | IBIS C_comp | bond pad to substrate |
| `c_int` | 3e-12 | F | die2 | ASSUMED | TP-2 fit | linear on-die VDD-VSS C (metal overlap, poly) |
| `r_int` | 2 | ohm | die2 | ASSUMED | TP-2 fit |  |
| `r_leak2` | 5e+08 | ohm | die2 | ASSUMED | JS220 I_DDQ | explicit leak path |
| `l_mos_gf180` | 7e-07 | m | die2 | PDK:gf180 | - | 6 V device minimum-ish length |
| `w_out_n` | 6e-05 | m | die2 | ASSUMED | - | output stage, ~20 mA sat at 4.5 V (generic) |
| `w_out_p` | 0.00012 | m | die2 | ASSUMED | - |  |
| `w_mid_n` | 1e-05 | m | die2 | ASSUMED | - | NOR2 stage |
| `w_mid_p` | 4e-05 | m | die2 | ASSUMED | - | series PMOS |
| `w_in_n` | 5e-06 | m | die2 | ASSUMED | - | input inverter |
| `w_in_p` | 1e-05 | m | die2 | ASSUMED | - |  |
| `l_diff` | 2.5e-06 | m | die2 | ASSUMED | - | drain/source diffusion length for AD/PD |
| `bt_c_block` | 1e-08 | F | biastee | ASSUMED (Lotus BT50M8G0P3A16V topology) | TP-1: 2-port S of the bias tee from 100 kHz | X_C < 0.4 ohm at 50 MHz; the 100 kHz-50 MHz band is below the rated range |
| `bt_l_choke` | 1e-06 | H | biastee | ASSUMED (Lotus BT50M8G0P3A16V topology) | TP-1: 2-port S of the bias tee from 100 kHz | X_L ~ 6 Z0 at 50 MHz |
| `bt_r_choke` | 0.5 | ohm | biastee | ASSUMED | TP-1 |  |
| `bt_c_choke` | 3e-13 | F | biastee | ASSUMED | TP-1 | choke self-capacitance |
| `sup_r_cal` | 1e+06 | ohm | biastee | ASSUMED | TP-1 | DC-port termination during cal (ADP5470 output off: treated as open; its real off-state Z is unknown) |
| `sup_r_meas` | 1111 | ohm | biastee | DOC:JS220 datasheet (via Test_Plan 5.4) | TP-1 | JS220 18 uA range shunt (1111 ohm) + ADP5470 output |
| `sup_l_meas` | 3e-07 | H | biastee | ASSUMED | TP-1 | supply leads |
| `cable_td` | 0 | s | biastee | ASSUMED | - | bias tee -> reference plane cable delay; 0 = lumped at the plane (first pass) |

**Package library** (`pinz/packages.py`, all TYPICAL). Values are interpolated
between side centre and corner by (distance from centre)². For N same-net
pins, the effective L is 1/(1ᵀM⁻¹1); for equal pins that is
L(1+(N−1)k)/N. The ngspice netlists use K elements, and KAT-1 checks them
against the closed form.

| Package | Layout | Pins | R / L / C at side centre | R / L / C at corner | k mutual | Note |
|---|---|---|---|---|---|---|
| DIP-14 | dual | 14 | 40 mohm / 3 nH / 600 fF | 60 mohm / 6 nH / 1 pF | 0 | through-hole; long corner leads |
| SOIC-14 | dual | 14 | 50 mohm / 1.8 nH / 350 fF | 70 mohm / 3 nH / 400 fF | 0 | 1.27 mm pitch, 8.65 x 3.9 mm body |
| TSSOP-14 | dual | 14 | 60 mohm / 1.2 nH / 250 fF | 80 mohm / 2 nH / 300 fF | 0 | 0.65 mm pitch |
| SOT-23-5 | sot | 5 | 50 mohm / 1.2 nH / 250 fF | 50 mohm / 1.2 nH / 250 fF | 0 | single-gate logic (74LVC1G) |
| QFN-16 | quad | 16 | 40 mohm / 600 pH / 150 fF | 50 mohm / 800 pH / 180 fF | 0 | 3 x 3 mm; exposed pad tied to VSS; exposed pad 5 mohm / 100 pH / 0 F |
| BGA-64 | array | 64 | 80 mohm / 1 nH / 400 fF | 80 mohm / 1 nH / 400 fF | 0.3 | wire-bond BGA, 0.8 mm pitch; several VDD/VSS balls in parallel |
| SSOP-14 | dual | 14 | 60 mohm / 1.3 nH / 280 fF | 80 mohm / 2.2 nH / 330 fF | 0 | 0.65 mm pitch, 6.2 x 5.3 mm body |

SSOP-14 is loaded from `pinz/data/library/packages/SSOP-14.yaml`.

**Devices** (`pinz/devices.py`). The 14-pin and SOT-23-5 pinouts are from the
data sheets. For QFN-16 and BGA the pin map is generated and marked
ILLUSTRATIVE in netlists, Touchstone comments and the GUI. Gate topologies
(internal stage counts) are assumptions to test against TP-2/TP-3 state data.

| Device | Family (V_DD) | Gate topology | Pinouts defined | Die overrides | Note |
|---|---|---|---|---|---|
| 74HC00 | 74HC (2-6 V) | `nand2_inv_nor` | 14-pin | - | quad 2-input NAND; TI lists 'buffered inputs' (SCLS181H) |
| 74HC04 | 74HC (2-6 V) | `inv_buf3` | 14-pin | - | hex inverter |
| CD4011B | CD4000B (3-15 V) | `nand2_out2` | 14-pin | {'die_area': 1.5e-06} | quad 2-input NAND, B-series buffered output |
| 74LVC1G00 | 74LVC (1.65-5.5 V) | `nand2_unbuf` | 5-pin | {'die_area': 1.5e-07, 'w_scale': 1.5} | single 2-input NAND; inputs on pins 1, 2 (A/B order differs by vendor), GND=3, Y=4, VCC=5 |
| 74HC02 | 74HC (2-6 V) | `nor2_inv_nand` | 14-pin | - | quad 2-input NOR |
| 74HC08 | 74HC (2-6 V) | `and2` | 14-pin | - | quad 2-input AND |
| 74HC86 | 74HC (2-6 V) | `xor2` | 14-pin | - | quad 2-input XOR |
| CD4001B | CD4000B (3-15 V) | `nor2_out2` | 14-pin | {'die_area': 1.5e-06} | quad 2-input NOR, B-series buffered output |
| CD4069UB | CD4000B (3-15 V) | `inv_unbuf` | 14-pin | {'die_area': 1.2e-06} | hex inverter, unbuffered |

The last five rows are loaded from `pinz/data/library/devices/*.yaml`.

**Generic level-1 process families** (ASSUMED). Other level-1 values are
γ = 0.5–0.6, φ = 0.7, λ = 0.03–0.04 and Meyer overlap C 3e-10 F/m. Junctions:
n+/p-sub 3e-4 F/m², p+/n-well 5e-4 F/m², n-well/p-sub 1.5e-4 F/m² +
5.9e-10 F/m sidewall (near GF180 `nwp_6p0`).

| Family | Generic L | V_tn / V_tp | k'_n / k'_p | t_ox | Note |
|---|---|---|---|---|---|
| 74HC | 1.2 um | 0.75 / -0.8 V | 60 / 25 uA/V^2 | 25 nm | high-speed CMOS, ~1-2 um class process (ASSUMED) |
| CD4000B | 3 um | 1.5 / -1.5 V | 25 / 10 uA/V^2 | 60 nm | metal/si-gate 4000B series, thick oxide (ASSUMED) |
| 74LVC | 0.5 um | 0.5 / -0.55 V | 120 / 50 uA/V^2 | 10 nm | low-voltage CMOS, sub-micron (ASSUMED) |

Further assumptions:

- **Fixture and lines.** The feed is a TEM line with conductor loss ∝ √f
  (`tl_r_1ghz`) and dielectric loss (`tl_tand`), both ASSUMED; no dispersion. There is no on-board decoupling on the
  measured net (Ch. 3 \ponder; `c_decap` = 0, editable). Header straps are
  single inductors. Output pins are unloaded.
- **Coupling.** There is no mutual inductance between the VDD and VSS pins (on
  SOIC-14 they are at opposite corners), and none between signal pins. The
  substrate is a single node (VSS), with no substrate resistance network.
- **Device models.** Temperature is 27 °C by default (`temp_c`, passed to
  ngspice `.temp`; GF180 typical corner). The GF180 devices are a 180 nm, 6 V process, not the ~1–2 µm
  process of legacy 74HC/4000 parts. Their junction and oxide capacitances per
  area differ (the bundled models are commit 9f992d5, 2023-05-31). GF180 runs
  are blocked above 6.6 V (CD4000B at 10–15 V uses the generic set).
- **Uncertainty weights.** The fit weights (`fit.sigma_gamma`) treat the ACM2509
  effective-system-data and S5085 trace-noise specification bounds as 1σ.
- **Platforms.** Verified on Linux (Ubuntu 24.04, ngspice 42, Python 3.13,
  PySide6 6.12 offscreen), including a PyInstaller build that passes the
  KAT suite, and earlier on Python 3.10 in WSL. Not yet run on native Windows or macOS. The
  ngspice discovery and run-folder handling were written for them (paths with
  spaces never enter a netlist), and a GitHub Actions matrix is set up in
  `.github/workflows/tests.yml`.

## Repository layout

```
pinz/            package: params, packages, devices, library (YAML), netlists, spice,
                 analytic, fixture, fit, measure, instruments, provenance, project,
                 workflows, kat, cli
pinz/gui/        app.py (main window), plots.py (plot modes, markers), panels.py
                 (markers, data, slider), dialogs.py, report.py
pinz/data/gf180mcu_ngspice/   GF180MCU ngspice models + Apache-2.0 LICENSE
pinz/data/library/            shipped device and package YAML files
pinz/data/icons/  app icon: pinz.ico (Windows), pinz.icns (macOS), PNGs 16-1024 px
tests/           pytest: known-answer tests, project round trip, offscreen GUI
docs/            mkdocs site (mkdocs.yml); docs/gen.py regenerates the tables
examples/        quickstart.ipynb (SIMULATED data, executed)
packaging/       PyInstaller spec and launcher
.github/workflows/  tests (3 OS x 2 Python), release (desktop builds, draft
                 release), pypi (Trusted Publishing on a published release)
results/         reference run of `python -m pinz all` (74HC00, SOIC-14):
  kat/             known-answer report
  first_order/     .s1p (SMA, pad), shunt-through .s2p, sensitivity, fig1-2, netlists in spice/
  second_order/    generic/ and gf180/ .s1p per state and V_DD, .s2p at 5 V,
                   summary.csv, state_decomposition.csv, junction_fit.csv, fig3-5, netlists
  biastee/         fig7 and table
  fit_demo/        SIMULATED pseudo-measurement, fit JSON, fig6
  each folder:     project.json and provenance.json
CHANGELOG.md, CONTRIBUTING.md, LICENSE (MIT)
```

Large ngspice raw outputs (`*.dat`, `*.log`) are not kept; rerun to recreate them.

## What is not tested yet

- The S5085, LibreVNA and JS220 code has not been run against the real
  instruments, only against scripted servers. Check the first acquired files
  against the instrument's own export.
- Native Windows and macOS runs, and the desktop builds for them: the
  workflows exist but have not run, because nothing has been pushed to GitHub.
- Nothing is published on PyPI; the workflow uploads only when you publish a GitHub release.
- Every parameter value is still an assumption until TP-1/TP-2.

## AI use

Written with Claude (Anthropic, Claude Opus 5.5) on 2026-12-13, following
`..\AI_Usage\AI_Usage_Workflow.md`. The sessions are logged as AI-20261213-02
(v0.1) and AI-20261213-03 (v0.2) in `ai_usage_log.csv`. V2 (known-answer tests) and V3 (two-code and hand-calculation
cross-checks) are done. V1, a line-by-line review by JH, is pending. No
measured data were used. Commit trailer for this code:
`AI-assisted: Claude (Opus 5.5), reviewed by JH`.

## References

1. K. Iokibe, T. Amano, K. Okamoto, Y. Toyota, "Equivalent circuit modeling of
   cryptographic integrated circuit for information security design," *IEEE
   Trans. Electromagn. Compat.*, vol. 55, no. 3, pp. 581–, Jun. 2013,
   doi:10.1109/TEMC.2013.2250505.
2. K. Iokibe, T. Amano, K. Okamoto, Y. Toyota, T. Watanabe, "Improvement of
   linear equivalent circuit model to identify simultaneous switching noise
   current in cryptographic integrated circuits" (Body_of_knowledge copy).
3. B. Goral, C. Gautier, A. Amedeo, "Evaluation and comparison of mounted
   inductance for decoupling capacitor" (Body_of_knowledge copy).
4. B. Goral, C. Gautier, A. Amedeo, "Power delivery network simulation
   methodology including integrated circuit behavior" (Body_of_knowledge copy).
5. A. Tsukioka et al., "A fast side-channel leakage simulation technique based
   on IC chip power modeling," *IEEE Lett. Electromagn. Compat. Pract. Appl.*,
   vol. 1, no. 4, Dec. 2019.
6. K. Iokibe et al., "Modeling of cryptographic module with SoC FPGA for
   side-channel leakage simulation," EMC Europe 2025,
   doi:10.1109/EMCEurope61644.2025.11176297.
7. Texas Instruments, SN74HC00 data sheet, SCLS181H (Aug. 2021).
8. Lotus Communication Systems, BT50M8G0P3A16V broadband bias-T data sheet, Rev. A.
9. GF180MCU device models, google/globalfoundries-pdk-libs-gf180mcu_fd_pr,
   Apache-2.0.
10. scikit-rf (BSD-3) and ngspice (modified BSD).
