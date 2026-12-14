# Reproducibility

Every run that writes files also writes:

- `project.json`: device, package, pin edits, parameter overrides, model set,
  custom-model configuration and settings. `--project project.json` reproduces the run.
- `provenance.json`: pinz version, git commit (if run from a clone, with a
  "dirty" flag), Python, NumPy, SciPy, scikit-rf and ngspice versions, SHA-256
  of every bundled or custom model file, and a hash of the project.

A one-line version of the same goes into every Touchstone header, into PNG
metadata, and under each figure. The GUI's report (*File > Export report*)
starts with it.
