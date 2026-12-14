"""Device, package and process-family library in YAML files.

Two places are read, in order (a later file with the same name replaces an
earlier one):
  1. pinz/data/library/{devices,packages,families}/*.yaml   (shipped with pinz)
  2. the user library: $PINZ_LIBRARY, else ~/.pinz/library/{devices,packages,families}/

Values may use engineering notation ("1.3n", "0.28p"). See the shipped files for
the schema; `write_device()` / `write_package()` save any template as a starting
point. A file that fails to load is reported and skipped, never fatal.
"""
import os

from . import devices, packages
from .packages import RLC, parse_eng

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
BUILTIN = os.path.join(PKG_DIR, "data", "library")
ERRORS = []          # (path, message) from the last load_all()
LOADED = []          # (kind, name, path)


def user_dir():
    return os.environ.get("PINZ_LIBRARY") or os.path.join(os.path.expanduser("~"), ".pinz", "library")


def _num(x):
    return parse_eng(x) if isinstance(x, str) else float(x)


def _rlc(d):
    return RLC(_num(d["r"]), _num(d["l"]), _num(d["c"]))


def device_from_dict(d):
    if d["gate"] not in devices.GATE_LOGIC:
        raise ValueError(f"unknown gate topology {d['gate']!r}; one of {devices.TOPOLOGIES}")
    if d["family"] not in devices.FAMILIES:
        raise ValueError(f"unknown family {d['family']!r}; one of {list(devices.FAMILIES)}")
    pin = {}
    for n, m in d["pinouts"].items():
        gates = [(tuple(g["in"]), g["out"]) for g in m["gates"]]
        if any(len(i) != int(d["inputs_per_gate"]) for i, _ in gates):
            raise ValueError("every gate needs inputs_per_gate inputs")
        pin[int(n)] = {"vdd": list(m["vdd"]), "vss": list(m["vss"]), "gates": gates}
    return devices.Device(d["name"], d["family"], d["gate"], int(d["inputs_per_gate"]), pin,
                          die={k: _num(v) for k, v in (d.get("die") or {}).items()}, note=d.get("note", ""))


def package_from_dict(d):
    return packages.Package(d["name"], d["layout"], int(d["n_pins"]), _rlc(d["center"]), _rlc(d["corner"]),
                            k_mutual=float(d.get("k_mutual", 0)), epad=_rlc(d["epad"]) if d.get("epad") else None,
                            n_supply=int(d.get("n_supply", 1)), source=d.get("source", "TYPICAL"),
                            note=d.get("note", ""))


def family_from_dict(d):
    return devices.Family(d["name"], _num(d["vdd_min"]), _num(d["vdd_max"]), _num(d["l_mos"]), _num(d["vto_n"]),
                          _num(d["vto_p"]), _num(d["kp_n"]), _num(d["kp_p"]), _num(d["tox"]), d.get("note", ""))


def _files(kind):
    for root in (BUILTIN, user_dir()):
        d = os.path.join(root, kind)
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if f.lower().endswith((".yaml", ".yml")):
                    yield os.path.join(d, f)


def load_all():
    """(Re)load every library file into devices.DEVICES / FAMILIES and packages.LIBRARY."""
    ERRORS.clear()
    LOADED.clear()
    try:
        import yaml
    except ImportError:
        ERRORS.append(("-", "PyYAML is not installed: pip install pyyaml"))
        return
    for kind, build, target in (("families", family_from_dict, devices.FAMILIES),
                                ("packages", package_from_dict, packages.LIBRARY),
                                ("devices", device_from_dict, devices.DEVICES)):
        for path in _files(kind):
            try:
                with open(path) as fh:
                    obj = build(yaml.safe_load(fh))
                target[obj.name] = obj
                LOADED.append((kind, obj.name, path))
            except Exception as e:                                  # noqa: BLE001
                ERRORS.append((path, f"{type(e).__name__}: {e}"))


def _eng(x):
    return packages.eng(x).replace(" ", "")


def write_device(dev, path):
    import yaml
    d = {"name": dev.name, "family": dev.family, "gate": dev.gate, "inputs_per_gate": dev.inputs_per_gate,
         "note": dev.note, "die": dict(dev.die),
         "pinouts": {int(n): {"vdd": list(m["vdd"]), "vss": list(m["vss"]),
                              "gates": [{"in": list(i), "out": o} for i, o in m["gates"]]}
                     for n, m in dev.pinouts.items()}}
    with open(path, "w") as fh:
        fh.write(f"# pinz device template (topologies: {', '.join(devices.TOPOLOGIES)})\n")
        yaml.safe_dump(d, fh, sort_keys=False)


def write_package(pkg, path):
    import yaml
    r = lambda x: {"r": float(x.r), "l": _eng(x.l), "c": _eng(x.c)}  # noqa: E731
    d = {"name": pkg.name.split(" ")[0], "layout": pkg.layout, "n_pins": pkg.n_pins, "center": r(pkg.center),
         "corner": r(pkg.corner), "k_mutual": pkg.k_mutual, "n_supply": pkg.n_supply, "note": pkg.note}
    if pkg.epad:
        d["epad"] = r(pkg.epad)
    with open(path, "w") as fh:
        fh.write("# pinz package (layouts: dual, quad, sot, array)\n")
        yaml.safe_dump(d, fh, sort_keys=False)
