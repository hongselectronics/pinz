# Contributing

Thanks for helping. pinz is research software: a change counts as correct only when a test
shows it computes what it claims.

## Set up

```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[gui,test,docs]"
python -m pinz kat && pytest -q
```

ngspice (38+) is needed for the full suite; checks that need it are skipped without it.

## Rules

- **Every new model, parser or numerical routine gets a known-answer check** in `pinz/kat.py`. The
  check compares against an independent answer: a closed form, a hand calculation, another library
  (scikit-rf), or synthetic data with known parameters. Make the check fail on the bug it guards
  against before you trust it.
- **Label assumptions.** Every parameter in `params.py` has a source (ASSUMED, TYPICAL, or a document)
  and the measurement that should calibrate it. Do not present simulated output as measured.
- **New devices or packages** go in as YAML under `pinz/data/library/` with the data-sheet source in
  a comment. KAT-16 checks every device's truth table automatically.
- **Instrument code** must never switch a DC supply or change VNA settings after calibration without
  an explicit user action.
- Figures for print are white (Light theme, 300 dpi), whatever the screen theme.
- Regenerate the docs tables with `python docs/gen.py` after changing parameters, packages,
  devices or the CLI.

## Pull requests

Describe what changed, which KAT covers it, and paste the last line of `python -m pinz kat`.
By contributing you agree that your work is released under the MIT License.
