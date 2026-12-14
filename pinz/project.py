"""A modeling project: device + package (+ pin edits) + parameter overrides.
Saved as JSON so a GUI session, a CLI run and a dissertation figure can all be
reproduced from the same file."""
import json
import os
from dataclasses import dataclass, field

import numpy as np

from . import __version__, analytic, devices, netlists, packages, params, spice


@dataclass
class Project:
    device: str = "74HC00"
    package: packages.Package = field(default_factory=lambda: packages.get("SOIC-14"))
    overrides: dict = field(default_factory=dict)
    models: str = "generic"
    notes: str = ""
    custom_models: dict = field(default_factory=dict)   # see netlists.gf180_as_custom() for the keys
    settings: dict = field(default_factory=dict)        # coupons, uncertainty file, tolerances, ...

    # ---- resolved views --------------------------------------------------
    @property
    def dev(self):
        return devices.DEVICES[self.device]

    @property
    def family(self):
        return devices.FAMILIES[self.dev.family]

    def values(self):
        v = params.values()
        v.update(self.dev.die)                 # device defaults first
        v.update(self.overrides)               # then the user's edits
        return v

    def set(self, name, value):
        if name not in params.P:
            raise KeyError(name)
        self.overrides[name] = float(value)

    def reset(self, name=None):
        if name is None:
            self.overrides.clear()
        else:
            self.overrides.pop(name, None)

    def pinmap(self):
        return self.dev.pinout(self.package)

    # ---- models ----------------------------------------------------------
    def grid(self):
        return spice.vna_grid(self.values())

    def z_first_order(self, f=None, plane="sma"):
        p = self.values()
        f = self.grid() if f is None else np.asarray(f, float)
        if plane == "sma":
            return f, analytic.z_port_first_order(f, p, self.package, self.dev)
        return f, analytic.z_pad_first_order(f, p, self.package, self.dev)

    def netlist_first(self, name, vdd=5.0, with_fixture=True):
        return netlists.first_order(self.values(), self.package, self.dev, name, vdd, with_fixture)

    def netlist_second(self, name, vdd, state, **kw):
        return netlists.second_order(self.values(), self.package, self.dev, name, vdd, state,
                                     models=kw.pop("models", self.models), custom=self.custom_models or None, **kw)

    def run_second(self, run_dir, name, vdd, state, **kw):
        f, z, info = spice.run(self.netlist_second(name, vdd, state, **kw), name, run_dir)
        return f, z, info

    def z_second(self, run_dir, name, vdd, state, models=None, fg=None):
        """2nd order on the VNA grid: ngspice at the VDD pad, then the (lossy) fixture
        feed applied in Python. Returns (f, z_sma, z_pad, info)."""
        from . import fixture
        fg = self.grid() if fg is None else fg
        f, z, info = self.run_second(run_dir, name, vdd, state, models=models or self.models, with_fixture=False)
        z_pad = spice.to_grid(f, z, fg)
        z_sma = fixture.z_of(fixture.embed(fixture.fixture_net(fg, self.values()), fixture.oneport(fg, z_pad)))
        return fg, z_sma, z_pad, info

    def z_first_spice(self, run_dir, name, vdd=5.0, fg=None):
        """1st order through ngspice at the pad plane + the Python feed."""
        from . import fixture
        fg = self.grid() if fg is None else fg
        f, z, info = spice.run(self.netlist_first(name, vdd, with_fixture=False), name, run_dir)
        z_pad = spice.to_grid(f, z, fg)
        z_sma = fixture.z_of(fixture.embed(fixture.fixture_net(fg, self.values()), fixture.oneport(fg, z_pad)))
        return fg, z_sma, z_pad, info

    def apply_ibis_c_comp(self, c_comp):
        """Set c_pad from an IBIS input C_comp: c_pad = C_comp - the generic ESD diodes'
        zero-bias C (both polarities), floored at 0. Returns the c_pad used."""
        if not c_comp:
            return None
        a = self.values()["a_esd_io"]
        c_pad = max(c_comp - (3e-4 + 5e-4) * a, 0.0)
        self.set("c_pad", c_pad)
        return c_pad

    # ---- persistence -----------------------------------------------------
    def to_dict(self):
        return {"pinz_version": __version__, "device": self.device, "models": self.models,
                "package": self.package.to_dict(), "overrides": self.overrides, "notes": self.notes,
                "custom_models": self.custom_models, "settings": self.settings}

    @classmethod
    def from_dict(cls, d):
        return cls(device=d["device"], package=packages.Package.from_dict(d["package"]),
                   overrides={k: float(v) for k, v in d.get("overrides", {}).items()},
                   models=d.get("models", "generic"), notes=d.get("notes", ""),
                   custom_models=d.get("custom_models", {}) or {}, settings=d.get("settings", {}) or {})

    def save(self, path):
        with open(path, "w") as fh:
            json.dump(self.to_dict(), fh, indent=2)

    @classmethod
    def load(cls, path):
        with open(path) as fh:
            return cls.from_dict(json.load(fh))


def default_workdir():
    return os.path.join(os.path.expanduser("~"), "pinz_runs")
