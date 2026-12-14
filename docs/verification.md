# Verification

`python -m pinz kat` (or `pytest`) runs the known-answer tests and writes
`results/kat/kat_report.md` and `.csv`. Run it first, and after every change:
the project's AI-usage workflow requires a passing known-answer test before
any result is trusted.

They check pinz against independent answers: closed forms, hand calculations,
scikit-rf, truth tables, and synthetic data with known parameters. Examples:

- ngspice vs closed form for every package, at both planes (KAT-1);
- grid interpolation (KAT-2); Touchstone, embedding and de-embedding round trips (KAT-4–6);
- coupon calibration (KAT-7); fit recovery with correct confidence intervals (KAT-8, 9);
- junction capacitance vs hand calculation, and the junction-law fit (KAT-10, 11);
- SKY130 junction capacitance vs a hand calculation from its model files, and its
  geometry scaling surviving a second analysis (KAT-10s, KAT-10r);
- lossy line vs scikit-rf (KAT-15); DC truth tables of every device with every
  bundled model set (KAT-16);
- custom models reproduce the built-in GF180 results (KAT-17);
- file-name parsing, device-level statistics, Γ-domain averaging, comparison,
  verification gate, batch fit and Monte Carlo (KAT-18–23);
- S5085 and LibreVNA drivers against scripted SCPI servers, and the acquisition → file → parser loop (KAT-24–26);
- package values transcribed from AN-1205: its bond-wire table and lead + wire sums (KAT-27).

`pytest` also runs offscreen GUI tests when PySide6 is installed. Checks that
need ngspice are skipped when it is missing.
