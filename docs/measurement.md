# Measured data

## File names

pinz groups files by their names, following the test plan:

```
<DeviceID>_<BoardID>_<State>_<Vdd>_<Instr>_<YYYYMMDDThhmmss>_<sweep>.s1p
DeviceID = <family>-<mfr>-<lot>-<serial>      e.g. HC00-TI-L01-007
State    = S00 / S01 / S10 / S11 (or UNP)     Vdd = 5V0, 3V3, 0V0
```

Files with other names still load; they go into an "ungrouped" group.

## The Data tab

![Data tab](img/gui_data.png)

1. **Add files** or **Add folder** (searched recursively). Files on a different
   frequency grid are interpolated (in log f) onto the first file's grid.
2. **Group by** family/mfr/state/V_DD, with lot, by device, or by state/V_DD.
   Each group shows its number of devices and sweeps. **n counts devices**: repeated
   sweeps of one IC are averaged first and are not extra samples.
3. Tick a group to show its **device-level mean**, with a shaded ±1 SD band of
   ln|Z| across devices. Tick single files to see them individually.
4. **±2σ measurement band**: the uncertainty of one measurement. Until a TP-1
   uncertainty file is loaded, this is a placeholder from the ACM2509 and S5085
   specifications. The file is a CSV with `f_Hz` and either `sigma_gamma` (rms
   |ΔΓ|) or `sigma_absz_pct`.

!!! note "Averaging"
    Sweeps and devices are averaged in Γ, where VNA noise adds, and the result is converted
    to Z. Near an open port (low frequency, |Z| ≫ 50 Ω) a plain average of Z is
    dominated by the noisiest sweep; KAT-19b demonstrates the difference.

## Comparing groups

Pick A (reference) and B and press **Compare**. The plot switches to *Compare A
vs B*: the % change in |Z| with the ±kσ band of a difference of two
measurements (√2 × one measurement's σ). Frequency bands where at least three
consecutive points fall outside are listed. Single crossings are counted and
ignored, since about 5 % of points cross a 2σ band by chance.

![Compare](img/gui_compare.png)

Below about 1 MHz the band is very wide. That is real: a ~16 pF supply pin
is ~100 kΩ at 100 kHz, and a 50 Ω VNA resolves that poorly.

## Batch fit

*Measure > Batch-fit loaded files* fits the 1st-order model (C, L_s, R_s, C_p)
to every file at the pad plane and writes `batch_fit.csv`: the file's name fields,
the fitted values, relative standard errors, reduced χ², the fit band and any
poorly identified parameters. The fit band is "auto" by default: up to the
geometric mean of the first two clear series resonances, where the lumped model
stops being valid.

## On-board coupons and verification standards

- **Coupons** (*Measure > On-board coupons*): open, short and load `.s1p` files measured
  at the SMA plane, plus the standards' own parasitics (from a field solver).
  The pad-plane data are then corrected with a second-tier SOL calibration
  (KAT-7a). Ignoring the parasitics gives 39 % error above 1 GHz (KAT-7b).
- **Verification** (*Measure > Verification standards*): check standards that
  were not used in the calibration (e.g. the 10 Ω and 25 Ω loads, an offset
  short) against their ideal response. The limits default to the TP-1
  proposal of ±0.05 dB and ±0.5°.

## Command line

```bash
pinz batch data/ --uncertainty tp1_sigma.csv --out results/batch
pinz compare --a data/lot_L01 --b data/lot_L02 --k 2 --out results/cmp
```

`compare` writes `compare.csv` (per frequency), `compare_bands.csv` and a white
`compare.png`/`.pdf`. It compares at the SMA plane unless you pass `--deembed model`.
