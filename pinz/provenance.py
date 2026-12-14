"""Provenance stamps for every output: what produced a number or a curve.

AI_Usage_Workflow 6.2 and 6.5 ask that every result trace back to its code,
data and settings. Each output folder gets provenance.json; Touchstone files,
netlists and PNG figures carry a one-line stamp.
"""
import datetime
import hashlib
import json
import os
import platform
import subprocess
import sys

from . import __version__

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(PKG_DIR)
_cache = {}


def _sha(path, n=12):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:n]


def git_commit():
    """(short hash, dirty flag) of the pinz source tree, or (None, None) outside git."""
    if "git" not in _cache:
        try:
            r = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short=10", "HEAD"], capture_output=True,
                               text=True, timeout=5)
            commit = r.stdout.strip() or None
            dirty = None
            if commit:
                d = subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--untracked-files=no"],
                                   capture_output=True, text=True, timeout=5)
                dirty = bool(d.stdout.strip())
            _cache["git"] = (commit, dirty)
        except (OSError, subprocess.SubprocessError):
            _cache["git"] = (None, None)
    return _cache["git"]


def model_hashes():
    """Short SHA-256 of the bundled device-model files (so a result names its exact models)."""
    if "models" not in _cache:
        out = {}
        for sub, ext in (("gf180mcu_ngspice", ".ngspice"), ("sky130_ngspice", ".spice")):
            d = os.path.join(PKG_DIR, "data", sub)
            if os.path.isdir(d):
                out.update({f: _sha(os.path.join(d, f)) for f in sorted(os.listdir(d)) if f.endswith(ext)})
        _cache["models"] = out
    return _cache["models"]


def project_hash(project):
    if project is None:
        return None
    blob = json.dumps(project.to_dict(), sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()[:12]


def info(project=None):
    from . import spice
    import numpy
    import scipy
    import skrf
    exe, ver = spice.find_ngspice()
    commit, dirty = git_commit()
    return {
        "pinz": __version__, "git_commit": commit, "git_dirty": dirty,
        "created": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "python": sys.version.split()[0], "platform": platform.platform(),
        "numpy": numpy.__version__, "scipy": scipy.__version__, "scikit_rf": skrf.__version__,
        "ngspice": ver, "ngspice_path": exe,
        "model_sha256": model_hashes(),
        "project_sha256": project_hash(project),
    }


def stamp(project=None):
    """One line for file headers."""
    i = info(project)
    g = f"git {i['git_commit']}{'+dirty' if i['git_dirty'] else ''}" if i["git_commit"] else "no git"
    return (f"pinz {i['pinz']} ({g}), ngspice {i['ngspice'] or 'n/a'}, scikit-rf {i['scikit_rf']}, "
            f"project {i['project_sha256'] or '-'}, {i['created']}")


def write(out_dir, project=None, extra=None):
    os.makedirs(out_dir, exist_ok=True)
    d = info(project)
    if extra:
        d.update(extra)
    if project is not None:
        d["project"] = project.to_dict()
    with open(os.path.join(out_dir, "provenance.json"), "w") as fh:
        json.dump(d, fh, indent=2, default=str)
    return d


def png_metadata(project=None):
    return {"Software": stamp(project)}
