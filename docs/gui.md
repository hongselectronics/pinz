# The GUI

Start it with `pinz-gui` or `python -m pinz gui`.

![Main window](img/gui_main.png)

## Left: what is modelled

- **Device, package, 2nd-order device models.** Model sets are *generic* (level-1,
  per family), *gf180* (bundled GF180MCU 6 V devices, to 6.6 V), *sky130*
  (bundled SkyWater SKY130 5 V devices, to 5.5 V) and *custom* (your own model
  files; see below).
- **Parameter tabs.** Every parameter with its unit, source and the measurement that
  should calibrate it. Values you changed are **bold**. Values outside a
  plausible range are shaded orange, with the range in the tooltip. The search box filters
  by name, note or source; *changed only* shows just your edits.
- **Package pins.** Per-pin R/L/C, the mutual-coupling factor k between same-net
  pins, and for BGAs the ball and supply-ball counts.
- **Parameter slider.** Pick a parameter (or "pin L" for all supply pins) and
  drag to see the curve move. *Draw family* overlays five curves across the range.

## Centre: the plot

The *View* box selects the plot:

| Mode | Shows |
|---|---|
| \|Z\|, phase, \|S11\| | the default three panels |
| Smith chart | Γ at the chosen plane |
| Series R, C, L | Re Z, and the series C (or L) from Im Z: C_eff reads off directly |
| Admittance G, B | Re Y and Im Y/ω (parallel C) |
| Compare A vs B | % change between two measured groups with the ±kσ band |

![Plot modes](img/gui_modes.png)

The plot can show either the **SMA reference plane** (what the VNA sees) or
the **VDD pad** (fixture de-embedded: with the model, or with on-board coupons for measured data).

- **Markers**: click the plot (with no zoom/pan tool active) to place M1–M4 on
  the trace chosen in *Markers on*. The table gives f, |Z|, phase, R, X and C
  or L, plus M2−M1. *Snap to resonances* puts markers on the clear series
  resonances.
- **Hold** freezes the current 1st-order curve as a dashed reference.
- **Monte Carlo envelope** draws the 5–95 % band of |Z| when the 1st-order
  parameters vary uniformly within the tolerances you set (*Tolerances...*).

## Right: analysis and data

- **2nd order (ngspice)**: V_DD list, input states and model sets; the sweep runs in
  the background and can be cancelled. Tick results to overlay them.
- **Measurement**: load one `.s1p`, de-embed (*model*, *coupons* or *none*), fit
  the 1st-order model, or make a SIMULATED pseudo-measurement.
- **Data** tab: see [Measured data](measurement.md).

## Menus

| Menu | Items |
|---|---|
| File | new / open / recent / save project, restore autosave, import IBIS, load .s1p, export Touchstone, export figure (white, print-ready), **export report** (HTML or PDF), output folder |
| Edit | undo (Ctrl+Z), redo (Ctrl+Shift+Z or Ctrl+Y) for every parameter, pin, device and package change |
| View | themes (System, Light, Dark, Solarized Light/Dark, Darcula), grid (Ctrl+G), minor grid, legend position (below / right / inside / hidden) |
| Measure | instruments, on-board coupons, verification standards, uncertainty file, batch fit, custom device models |
| Library | open the user library folder, reload, save the current device or package as YAML |
| Run | known-answer tests (F5), 1st order to files, 2nd-order sweep (F6), bias-tee study |

The project is autosaved every minute to `~/.pinz/autosave.json` when it has changed.

![Darcula theme](img/gui_darcula.png)

**Printing.** Themes change only the screen. *Export figure*, the toolbar's save
button, the report and every figure written by the command line are drawn in
the Light theme at 300 dpi on white. Exported figures are always full page
width (7.2 in), however large the window is.

## Dialogs

![Dialogs](img/gui_dialogs.png)

From left: instruments, on-board coupons, custom device models, Monte Carlo
tolerances, verification standards.

**Custom device models** point pinz at your own SPICE files (a foundry PDK or
vendor models). Give the folder, the files to `.include` or `.lib` (with
corner), the NMOS/PMOS and three diode model names (n-well/p-substrate,
n+/p and p+/n clamps), the channel length, an optional maximum finger width
(wider devices are split with `m=`) and the highest V_DD the models are valid for. *Fill with
bundled GF180* shows a working example; KAT-17 checks that the custom path
reproduces the built-in GF180 results exactly.
