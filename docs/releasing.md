# Releasing

1. Update `version` in `pyproject.toml` and `pinz/__init__.py`, and `CHANGELOG.md`.
2. `python -m pinz kat` and `pytest` must pass.
3. Tag and push: `git tag v0.2.0`, `git push origin v0.2.0`. The `release`
   workflow builds Windows, macOS and Linux apps with PyInstaller, smoke-tests
   each, and attaches the zips to a **draft** GitHub release.
4. Review the draft and publish it yourself. Publishing triggers the `pypi`
   workflow, which builds the sdist and wheel, runs `twine check` and
   uploads with Trusted Publishing.

One-time PyPI setup: on pypi.org, *Account > Publishing > Add a pending
publisher* (owner `hongselectronics`, repository `pinz`, workflow `pypi.yml`,
environment `pypi`). In GitHub, *Settings > Environments > pypi* can require
your approval before each upload.

Local check without publishing:

```bash
pip install build twine
python -m build
python -m twine check dist/*
```
