# pinz

<p align="center"><img src="img/pinz_128.png" width="96" alt="pinz icon"></p>

**pinz** models the impedance a vector network analyzer sees when it drives the
**VDD supply pin** of a CMOS IC through a bias tee and a test fixture, and
compares those models with measurements. It was written for impedance-spectroscopy
screening of stressed, reclaimed and counterfeit logic ICs (74HC, CD4000B,
74LVC), and runs on Linux, macOS and Windows under the MIT License.

!!! warning "Status"
    Every model output is **SIMULATED with assumed parameters** until fixture
    (TP-1) and pilot-device (TP-2) measurements calibrate them. The known-answer
    tests show the code computes what it claims; they do not show that the
    parameter values describe a real part.

![Main window](img/gui_main.png)

## What it does

- **Models.** A 1st-order lumped model (fixture launch and feed line, every VDD and VSS
  pin with mutual coupling, lumped die) that updates as you type, and a
  2nd-order transistor-level model in ngspice: bias-dependent n-well and ESD
  junctions, I/O cells and the gates of the chosen device, swept over V_DD and
  logic state.
- **Packages.** DIP, SOIC, SSOP, TSSOP, SOT-23, QFN with exposed pad and wire-bond BGA, with
  per-pin R/L/C. Edit any pin, import pins from a vendor IBIS file, or add your
  own package as a YAML file.
- **Measured data.** Load many `.s1p` files named by the test-plan convention,
  group them by family, manufacturer, lot, state and V_DD, show device-level means with
  their spread, compare two groups against the measurement uncertainty, and
  batch-fit the 1st-order model with confidence intervals.
- **Instruments.** Acquire directly from a Copper Mountain S5085 or a
  LibreVNA (and read I_DDQ from a Joulescope JS220), with files named and
  checked against the calibration settings.
- **Reproducibility.** Every output carries the pinz version, git commit,
  ngspice version and hashes of the model files and project.

Start with [Install](install.md), then [The GUI](gui.md).
