# Changelog

All outputs remain SIMULATED with assumed parameters until TP-1/TP-2 data calibrate them.

## 0.4.0 (2026-12-14)

### Changed
- **Package values from AN-1205** (National/TI SNOA405A, 2004), each pin = lead (Table 2 or 4) + bond wire
  (Table 7, wire length ASSUMED and stated); R is the AC value at 1 GHz:
  - DIP-14: MDIP-14 row + 2.0 mm wire. Corner L 6.0 -> 9.6 nH, R 0.06 -> 0.35 ohm, C 1.0 -> 0.65 pF.
    For a 74HC00 the 1st-order resonance moves 318 -> 263 MHz and |Z| there 2.1 -> 2.7 ohm.
  - QFN-16: LLP row + 0.75 mm wire (CSP/LLP column); BGA-64: FBGA-81 range + 1.0 mm wire.
  - SSOP-14: SSOP-28 row, corner scaled to the shorter 14-lead body (pinz's estimate, labelled
    DERIVED) + 1.0 mm wire.
  - SOIC-14, TSSOP-14, SOT-23-5 unchanged (TYPICAL; no AN-1205 row).
- `packages.an1205_wire()` and `an1205_pin()` build pins from the tables; KAT-27 checks the
  transcription (51 checks).

## 0.3.0 (2026-12-13)

### Added
- **SkyWater SKY130 device models** as a third bundled model set (`sky130`): the 5 V transistors
  (`nfet_g5v0d10v5`, `pfet_g5v0d10v5`) and the n-well, n+ and p+ junction diodes, typical corner. 1.3 MB
  subset of unmodified files from google/skywater-pdk-libs-sky130_fd_pr (Apache-2.0), V_DD up to 5.5 V.
  In the GUI (model set and sweep checkbox) and the CLI (`--models sky130`).
- KAT-10s (SKY130 junction C vs a hand calculation from the model files), KAT-10r (SKY130 geometry
  scaling survives a second analysis); KAT-16 truth tables now cover all three bundled sets (372 outputs).

### Fixed
- ngspice runs now set options as netlist cards and `reset` between the operating point and the AC
  sweep, so nothing carries over from the first analysis. Results for the generic and GF180 sets are
  unchanged.

### Notes
- The SKY130 subset does not use the PDK's `.option scale=1.0u`, whose handling differs between ngspice
  versions (42 vs 45–47): transistor geometry is in metres, diode area in um^2 and perimeter in um.
  Verified with ngspice 42 and 47.
- fig3 (V_DD sweep) is legible with three model sets.

## 0.2.2 (2026-12-13)

### Changed
- Plot legend now sits below the plot by default, in as many columns as fit, so the plot uses the
  full width. *View > Legend* chooses below / right / inside / hidden (remembered). If a long legend
  would take more than a quarter of the height, it goes inside the top panel instead.
- *Export figure* and the report now draw at a fixed print size (7.2 in page width, 300 dpi),
  independent of the window size.
- Requires matplotlib 3.7 or newer.

## 0.2.1 (2026-12-13)

### Fixed
- GUI plot on HiDPI screens (macOS Retina, Windows at 125-200 % scaling): the plot was drawn at a
  fraction of its pane with stale pixels beside it, because every redraw reset the figure dpi to 100
  and undid matplotlib's device-pixel-ratio scaling. New test `test_hidpi_plot_fills_canvas` runs the
  GUI at 2x and 1.5x.

## 0.2.0 (2026-12-13)

### Models
- Lossy fixture feed: conductor loss ∝ √f (`tl_r_1ghz`) and dielectric loss (`tl_tand`), applied in Python
  after the pad-plane ngspice run; checked against scikit-rf (KAT-15).
- Temperature parameter (`temp_c`, passed to ngspice `.temp`).
- Custom device models: point pinz at your own SPICE files (KAT-17 checks the path against the bundled GF180).
- New devices: 74HC02, 74HC08, 74HC86, CD4001B, CD4069UB; new package SSOP-14. DC truth tables of every
  device and model set are checked (KAT-16, 248 outputs).
- IBIS input C_comp can set the 2nd-order pad capacitance.

### Library
- Devices, packages and process families as YAML files, shipped and in a user library
  (`~/.pinz/library` or `$PINZ_LIBRARY`).

### Measured data
- Load many files named by the test-plan convention; group by family, mfr, lot, state, V_DD; device-level
  statistics (n = devices, not sweeps).
- Sweeps and devices are averaged in Γ, not Z (KAT-19b shows why).
- Group comparison against a ±kσ band; bands need ≥ 3 consecutive points.
- TP-1 uncertainty file support; verification-standard gate; on-board coupon de-embedding in the GUI fit.
- Batch fit with an automatic fit band; Monte Carlo envelope over assumed tolerances.
- Fit initial guess and auto band use only clear resonances: a noise dip once gave L_s = 12 µH (KAT-22b/c).

### Instruments
- Copper Mountain S5085 (S2VNA) and LibreVNA SCPI drivers, a simulator, and optional Joulescope JS220
  I_DDQ. pinz checks the sweep settings before each acquisition and never switches the DC supply.
  Drivers are tested only against scripted servers (KAT-24, KAT-25).

### GUI
- Plot modes: |Z|/phase/|S11|, Smith chart, series R/C/L, admittance G/B, compare A vs B.
- Markers M1–M4 with a readout table and snap-to-resonance; hold trace; parameter slider and curve
  families; Monte Carlo envelope.
- Data tab, instrument, coupon, verification, tolerance and custom-model dialogs.
- Undo/redo, autosave, recent projects, parameter search and "changed only" filter, out-of-range
  highlighting, Library menu, HTML/PDF report export.

### Reproducibility and release
- Provenance (version, git commit, ngspice, model hashes, project hash) in every output.
- CLI `batch` and `compare` commands.
- PyInstaller spec and release workflow (draft releases), PyPI Trusted Publishing workflow, mkdocs site,
  quickstart notebook, offscreen GUI tests.

## 0.1.0 (2026-12-13)

First version: 1st- and 2nd-order models, six packages, IBIS reader, fixture de-embedding, coupon
calibration, fit, bias-tee residual study, PySide6 GUI with themes, known-answer tests.
