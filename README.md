<h1 align="center"><img src="docs/img/banner.png" width="880" alt="pinz: supply-pin impedance models of CMOS ICs"></h1>

<p align="center"><b>From fixture and package to transistors, for impedance-spectroscopy screening<br>
of counterfeit, reclaimed and stressed parts.</b></p>

<p align="center">
<a href="https://github.com/hongselectronics/pinz/actions/workflows/tests.yml"><img src="https://github.com/hongselectronics/pinz/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
<img src="https://img.shields.io/badge/python-3.9%2B-blue.svg" alt="Python 3.9+">
<img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg" alt="Windows, macOS, Linux">
</p>

A vector network analyzer connected to the **VDD pin** of a CMOS IC sees the
die's capacitance, its junctions and ESD structures, and the package leads, all
through the test fixture. **pinz** models that impedance and helps you compare
the models with measurements. It is a Python package with a command line and a
desktop GUI. It uses [ngspice](https://ngspice.sourceforge.io) for the
transistor-level model and [scikit-rf](https://scikit-rf.org) for Touchstone
files, de-embedding and calibration.

![pinz main window](docs/img/hero.png)

<sub>A 74HC00 in SOIC-14 (solid) against the same part in DIP-14 (dashed): the longer
DIP leads pull the series resonance down. The grey band is a Monte Carlo spread over
the assumed parameter tolerances; the marker sits on the 404 MHz resonance. SIMULATED.</sub>

> [!IMPORTANT]
> **Research software, version 0.4.0.** The model parameters are engineering
> assumptions (each is labelled with its source and the measurement that
> should calibrate it), and **no result has been compared with a measurement
> yet.** The 51 known-answer tests show that the code computes what it claims
> to. They do not show that the default values describe any real part.

## Features

- **Two model levels.**
  - *1st order*, updating as you type: SMA launch and lossy feed line, every
    VDD and VSS pin with mutual coupling, and a lumped die.
  - *2nd order* in ngspice: bias-dependent n-well and ESD junctions, I/O
    cells, and transistor-level gates, swept over V_DD and logic state.
- **Devices.** 74HC00, 74HC02, 74HC04, 74HC08, 74HC86, CD4001B, CD4011B,
  CD4069UB and 74LVC1G00. Their transistors and junctions can come from
  generic level-1 models, two open PDKs bundled with pinz (GlobalFoundries
  GF180MCU 6 V and SkyWater SKY130 5 V devices), or your own SPICE models.
  Add devices as YAML files.
- **Packages.** DIP, SOIC, SSOP, TSSOP, SOT-23, QFN with exposed pad and
  wire-bond BGA, with per-pin R/L/C. DIP, SSOP, QFN and BGA values come from
  TI/National's package application note AN-1205 [3] plus its bond-wire table.
  Edit any pin, or import them from a vendor IBIS file.
- **Measured data.** Group many `.s1p` files, show device-level means and
  spread, compare two groups against the measurement uncertainty, batch-fit
  the 1st-order model with confidence intervals, de-embed with the fixture
  model or on-board open/short/load coupons, and check verification standards.
- **Instruments.** Acquire from a Copper Mountain S5085 or a LibreVNA over
  SCPI, and read quiescent current (I_DDQ) from a Joulescope JS220. Files are
  named and checked against the calibration settings.
- **GUI.** Smith chart and R/C/L, G/B and comparison views; markers with
  snap-to-resonance; a parameter slider; Monte Carlo envelopes; undo/redo;
  HTML/PDF reports. Six themes on screen, and always white, 300 dpi figures
  for print.
- **Reproducible.** Every output records the pinz version, git commit,
  ngspice version, model-file hashes and project settings.

## Install

pinz needs **Python 3.9+**. **ngspice 38+** is needed for the 2nd-order model;
without it, the 1st-order model, measured-data tools, fitting and the GUI still
work.

| | ngspice |
|---|---|
| Windows | Unzip the 64-bit build from [ngspice.sourceforge.io](https://ngspice.sourceforge.io/download.html) so that `C:\Spice64\bin\ngspice_con.exe` exists |
| macOS | `brew install ngspice` |
| Ubuntu / WSL | `sudo apt install ngspice` |

pinz also finds ngspice on `PATH`, in `$PINZ_NGSPICE`, or via *Help > Set ngspice path* in the GUI.

**From PyPI**

```bash
pip install "pinz[gui]"
pinz-gui
```

**From source**

```bash
git clone https://github.com/hongselectronics/pinz.git
cd pinz
python -m venv .venv
. .venv/bin/activate          # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e ".[gui,test]"
python -m pinz kat            # last line: ALL PASS -> .../results/kat/kat_report.md
```

**Desktop builds** for Windows, macOS and Linux are attached to each
[release](https://github.com/hongselectronics/pinz/releases). Unzip the
archive and run `pinz` (GUI) or `pinz-cli` (command line). They are not
code-signed, so Windows and macOS warn on first start, and they do not
include ngspice.

## Quick start

```bash
pinz-gui                                          # the GUI
pinz kat                                          # known-answer tests: run these first
pinz first --package DIP-14 --set c_die=20p       # 1st order -> Touchstone, sensitivity, figures
pinz second --device 74HC04 --models gf180 --vdd 2 3.3 5
pinz fit measured.s1p                             # de-embed, fit, plot model vs data
pinz batch data/ --uncertainty sigma.csv          # fit every file -> batch_fit.csv
pinz compare --a data/lot1 --b data/lot2          # group B vs A with a +-2 sigma band
```

Every run writes a `project.json`, so `--project project.json` reproduces a
GUI session from the command line. For a worked example with simulated
measurements, see [`examples/quickstart.ipynb`](examples/quickstart.ipynb).

## How it works

```
SMA reference plane --C_launch--L_launch--[lossy 50-ohm feed]-- VDD pad
  VDD pad --C_pin--R_pin--L_pin-- die VDD          (one branch per VDD pin, coupled)
  die VDD -- n-well junction + ESD clamp + on-die C + leakage + I/O cells + gates -- die VSS
  die VSS --L_pin--R_pin-- VSS pads --L_return-- fixture ground
```

The VNA is calibrated at the SMA plane, after the bias tee, so the bias tee is
not part of the device model. Its residual error is studied separately. The
model follows the chip/package/board split of the LECCS models of Iokibe et
al. [1], [2]. ngspice runs at the pad on a dense frequency grid; the fixture
is then added in Python and the result interpolated onto the VNA's grid.
Details: [Models](docs/models.md), [Parameters](docs/parameters.md).

## How it is checked

`pinz kat` (or `pytest`) runs 51 known-answer checks in about 20 seconds. Each
compares pinz against an independent answer:

- ngspice against closed forms for every package;
- scikit-rf for embedding, de-embedding, calibration and the lossy line;
- hand calculations of junction capacitance;
- the DC truth tables of every device with every bundled model set (372 outputs);
- SKY130 junction capacitance against a hand calculation from its model files;
- fits of synthetic data with known parameters, including noisy data;
- the instrument drivers against scripted SCPI servers.

CI runs the suite on Windows, macOS and Linux. See
[Verification](docs/verification.md) and the
[latest report](results/kat/kat_report.md).

## What the simulations suggest (not yet measured)

For a 74HC00 in SOIC-14 with the default (assumed) parameters, from the
reference run in [`results/`](results):

- **One main series resonance near 400 MHz** (|Z| ≈ 2 Ω, C_eff ≈ 18 pF). A
  ±20 % change in die capacitance moves it by about 10 %, in supply-pin
  inductance by about 6 %, and in a 10 mm feed line by about 3 %. The fixture
  matters about as much as the package.
- **The capacitance falls with V_DD** (about 30 → 20 pF from 0 to 6 V),
  following the n-well junction.
- **Most of the logic-state signal comes from the pins.** All inputs high
  against all low changes C_eff by about 3 pF. The die's internal state alone
  (01 vs 10) is worth about 0.2 pF, or 1 % in |Z|.
- **The bias tee must be terminated the same way during calibration and
  measurement.** Otherwise the error below 10 MHz is about 100 %.
- **Below about 1 MHz** the pin is ~100 kΩ, and a 50 Ω VNA resolves it poorly.

These are hypotheses to test with measurements. The full analysis is in the
[research notes](docs/research-notes.md).

## Limitations

- Every parameter default is an assumption until fitted to measurements.
- The S5085, LibreVNA and JS220 drivers follow the vendors' documentation but
  have only been tested against simulated servers. Check your first files
  against the instrument's own export.
- The GF180MCU (180 nm, 6 V) and SKY130 (130 nm, 5 V devices) models are
  modern processes standing in for the legacy processes of 74HC and
  4000-series parts. They bracket the result rather than reproduce a real
  part: at 5 V the 74HC00's C_eff is 21 pF (generic), 23 pF (GF180) and 17 pF
  (SKY130). SKY130 runs stop at 5.5 V and GF180 runs at 6.6 V.
- Pin maps for QFN and BGA versions of the logic parts are illustrative, and
  are marked as such in every output.
- SOIC-14 (the default package), TSSOP-14 and SOT-23-5 still use TYPICAL pin
  values: AN-1205 has no matching row. Beside the AN-1205-based SSOP-14 they
  look optimistic. Import the vendor's IBIS file (*File > Import IBIS*) for the
  part you measure.

## Documentation

[Install](docs/install.md) ·
[GUI](docs/gui.md) ·
[Measured data](docs/measurement.md) ·
[Instruments](docs/instruments.md) ·
[Device & package library](docs/library.md) ·
[Models](docs/models.md) ·
[Parameters](docs/parameters.md) ·
[Verification](docs/verification.md) ·
[Reproducibility](docs/reproducibility.md) ·
[Command line](docs/cli.md) ·
[Research notes](docs/research-notes.md)

The same pages build into a site with `pip install -e ".[docs]"` and
`mkdocs serve`.

## Contributing

Issues and pull requests are welcome. Every new model, parser or numerical
routine needs a known-answer check; see [CONTRIBUTING.md](CONTRIBUTING.md).
Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Citing

If pinz helps your work, please cite it with the metadata in
[CITATION.cff](CITATION.cff); GitHub's *Cite this repository* button formats it.

## License and acknowledgements

pinz is released under the [MIT License](LICENSE). The bundled GF180MCU
ngspice models (`pinz/data/gf180mcu_ngspice/`) are Copyright 2022
GlobalFoundries PDK Authors, and the bundled SKY130 subset
(`pinz/data/sky130_ngspice/`, unmodified files from
google/skywater-pdk-libs-sky130_fd_pr) is Copyright 2020 The SkyWater PDK
Authors; both are under the Apache License 2.0 included in each folder.
scikit-rf (BSD-3) and ngspice (modified BSD) are used as libraries and tools.

pinz is developed by Jeremy Hong as part of doctoral research in Electrical
Engineering at Wright State University.

**AI use.** pinz was written with substantial help from an AI assistant
(Anthropic's Claude). Every result is guarded by the known-answer tests above.
The author's line-by-line review is in progress.

## References

1. K. Iokibe, T. Amano, K. Okamoto, Y. Toyota, "Equivalent circuit modeling of
   cryptographic integrated circuit for information security design," *IEEE
   Trans. Electromagn. Compat.*, vol. 55, no. 3, Jun. 2013,
   doi:[10.1109/TEMC.2013.2250505](https://doi.org/10.1109/TEMC.2013.2250505).
2. K. Iokibe, T. Amano, K. Okamoto, Y. Toyota, T. Watanabe, "Improvement of
   linear equivalent circuit model to identify simultaneous switching noise
   current in cryptographic integrated circuits."
3. National Semiconductor / Texas Instruments, "AN-1205 Electrical Performance
   of Packages," application report SNOA405A, May 2004.
   [ti.com/lit/an/snoa405a](https://www.ti.com/lit/an/snoa405a/snoa405a.pdf)

The full reference list is in the [research notes](docs/research-notes.md#references).
