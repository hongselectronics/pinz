"""Live instrument link: Copper Mountain S5085 (S2VNA socket server), LibreVNA
(LibreVNA-GUI SCPI server), Joulescope JS220 (I_DDQ), and a simulator.

Command sets (checked against vendor material, NOT yet on the bench):
  S5085  S2VNA socket server, default port 5025. Corrected trace data
         CALC1:DATA:SDAT? (re,im pairs), stimulus SENS1:FREQ:DATA?, single sweep
         TRIG:SOUR BUS + TRIG:SING + *OPC? (Copper Mountain S2VNA help, "remote only").
  LibreVNA  LibreVNA-GUI SCPI server, default port 19542. :VNA:ACQ:SINGLE 1,
         :VNA:ACQ:RUN, poll :VNA:ACQ:FIN?, data :VNA:TRACE:DATA? S11 as [f,re,im],...
         (LibreVNA repository, Documentation/UserManual/SCPI_Examples).
  JS220  `joulescope` Python package (pip install joulescope); optional.

Test-plan rules built in (Test_Plan 5.5, 6.1):
  * the frequency list must be the one used at calibration, so by default the
    drivers only READ and CHECK the settings; apply_settings() is a separate,
    explicit call meant for before calibration;
  * pinz never switches the DC supply: V_DD stays under your control.
"""
import json
import os
import socket
import time

import numpy as np

from . import fixture
from .measure import parse_name


class SCPI:
    """Line-oriented SCPI over a raw TCP socket."""

    def __init__(self, host, port, timeout=10.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.buf = b""

    def write(self, cmd):
        self.sock.sendall(cmd.encode() + b"\n")

    def read(self, timeout=None):
        if timeout:
            self.sock.settimeout(timeout)
        while b"\n" not in self.buf:
            chunk = self.sock.recv(1 << 16)
            if not chunk:
                raise ConnectionError("instrument closed the connection")
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode().strip()

    def query(self, cmd, timeout=None):
        self.write(cmd)
        return self.read(timeout)

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def _floats(s):
    return np.array([float(x) for x in s.replace(";", ",").split(",") if x.strip()])


class S5085:
    name = "S5085"
    default_port = 5025

    def __init__(self, host="127.0.0.1", port=5025, channel=1, timeout=30.0):
        self.io = SCPI(host, port, timeout)
        self.ch = channel

    def idn(self):
        return self.io.query("*IDN?")

    def settings(self):
        c = self.ch
        return {"start": float(self.io.query(f":SENS{c}:FREQ:STAR?")),
                "stop": float(self.io.query(f":SENS{c}:FREQ:STOP?")),
                "points": int(float(self.io.query(f":SENS{c}:SWE:POIN?"))),
                "ifbw": float(self.io.query(f":SENS{c}:BWID?")),
                "power_dbm": float(self.io.query(f":SOUR{c}:POW?")),
                "sweep_type": self.io.query(f":SENS{c}:SWE:TYPE?")}

    def apply_settings(self, start, stop, points, ifbw, power_dbm, log=True):
        """Only BEFORE calibration: changing these afterwards invalidates the cal."""
        c = self.ch
        for cmd in (f":SENS{c}:FREQ:STAR {start:.6g}", f":SENS{c}:FREQ:STOP {stop:.6g}",
                    f":SENS{c}:SWE:POIN {int(points)}", f":SENS{c}:SWE:TYPE {'LOG' if log else 'LIN'}",
                    f":SENS{c}:BWID {ifbw:.6g}", f":SOUR{c}:POW {power_dbm:.4g}", f":CALC{c}:PAR1:DEF S11"):
            self.io.write(cmd)

    def sweep(self, timeout=120.0):
        c = self.ch
        self.io.write(":TRIG:SOUR BUS")
        self.io.write(":TRIG:SING")
        if self.io.query("*OPC?", timeout=timeout) not in ("1", "+1"):
            raise RuntimeError("sweep did not complete (*OPC?)")
        self.io.write(f":CALC{c}:PAR1:SEL")
        f = _floats(self.io.query(f":SENS{c}:FREQ:DATA?"))
        d = _floats(self.io.query(f":CALC{c}:DATA:SDAT?"))
        if len(d) != 2 * len(f):
            raise RuntimeError(f"expected {2 * len(f)} values, got {len(d)}")
        return f, d[0::2] + 1j * d[1::2]

    def close(self):
        self.io.close()


class LibreVNA:
    name = "LibreVNA"
    default_port = 19542

    def __init__(self, host="localhost", port=19542, timeout=30.0):
        self.io = SCPI(host, port, timeout)
        self.io.write(":DEV:CONN")
        if self.io.query(":DEV:CONN?") == "Not connected":
            raise RuntimeError("LibreVNA-GUI is running but no LibreVNA is connected")
        self.io.write(":DEV:MODE VNA")

    def idn(self):
        return self.io.query("*IDN?")

    def settings(self):
        return {"start": float(self.io.query(":VNA:FREQ:START?")), "stop": float(self.io.query(":VNA:FREQ:STOP?")),
                "points": int(float(self.io.query(":VNA:ACQ:POINTS?"))), "ifbw": float(self.io.query(":VNA:ACQ:IFBW?"))}

    def apply_settings(self, start, stop, points, ifbw, power_dbm=None, log=False):
        """Only BEFORE calibration."""
        for cmd in (":VNA:ACQ:STOP", ":VNA:SWEEP FREQUENCY", f":VNA:ACQ:IFBW {ifbw:.6g}",
                    f":VNA:ACQ:POINTS {int(points)}", f":VNA:FREQ:START {start:.6g}", f":VNA:FREQ:STOP {stop:.6g}"):
            self.io.write(cmd)
        if power_dbm is not None:
            self.io.write(f":VNA:STIM:LVL {power_dbm:.4g}")

    def sweep(self, timeout=120.0):
        self.io.write(":VNA:ACQ:SINGLE 1")
        self.io.write(":VNA:ACQ:RUN")
        t0 = time.time()
        while self.io.query(":VNA:ACQ:FIN?") == "FALSE":
            if time.time() - t0 > timeout:
                raise TimeoutError("LibreVNA sweep did not finish")
            time.sleep(0.1)
        d = _floats(self.io.query(":VNA:TRACE:DATA? S11", timeout=timeout).replace("[", "").replace("]", ""))
        if len(d) % 3:
            raise RuntimeError("trace data is not [f, re, im] triples")
        return d[0::3], d[1::3] + 1j * d[2::3]

    def close(self):
        self.io.close()


class Simulator:
    """Stand-in VNA: the project's model (or a Touchstone file) plus noise at the
    placeholder sigma. For testing the acquisition path without hardware."""
    name = "Simulator"
    default_port = 0

    def __init__(self, project=None, path=None, seed=None):
        self.project, self.path = project, path
        self.rng = np.random.default_rng(seed)

    def idn(self):
        return "pinz,Simulator,0,SIMULATED"

    def settings(self):
        p = self.project.values()
        return {"start": p["f_start"], "stop": p["f_stop"], "points": int(p["n_points"]), "ifbw": 1e3,
                "sweep_type": "LOG"}

    def apply_settings(self, *a, **k):
        pass

    def sweep(self, timeout=None):
        from . import fit
        if self.path:
            from .workflows import load_oneport
            f, z, _ = load_oneport(self.path)
        else:
            f, z = self.project.z_first_order(plane="sma")
        g = fixture.z_to_gamma(z)
        s = fit.sigma_gamma(f, g)
        g = g + s * (self.rng.standard_normal(len(f)) + 1j * self.rng.standard_normal(len(f))) / np.sqrt(2)
        return f, g

    def close(self):
        pass


class JS220:
    """I_DDQ from a Joulescope (optional `joulescope` package). UNTESTED on hardware:
    check the range and averaging against the Joulescope UI on first use."""

    def __init__(self, i_range="18 uA"):
        import joulescope                                    # noqa: F401  (pip install joulescope)
        self.js = joulescope.scan_require_one(config="auto")
        self.js.open()
        try:
            self.js.parameter_set("i_range", i_range)        # fixed range for the reading (Test_Plan 5.4)
        except Exception:                                    # noqa: BLE001
            pass

    def mean(self, seconds=10.0):
        """(mean current A, mean voltage V) over a window."""
        data = self.js.read(contiguous_duration=seconds)
        return float(np.mean(data[:, 0])), float(np.mean(data[:, 1]))

    def close(self):
        self.js.close()


BACKENDS = {"S5085": S5085, "LibreVNA": LibreVNA, "Simulator": Simulator}


def check_settings(actual, expected, rtol=1e-6):
    """List of mismatches between the instrument's settings and the expected ones
    (the frequency list must match the calibration's, Test_Plan 6.1)."""
    bad = []
    for k, v in expected.items():
        a = actual.get(k)
        if a is None:
            continue
        if isinstance(v, str):
            if str(a).upper()[:3] != v.upper()[:3]:
                bad.append(f"{k}: instrument {a}, expected {v}")
        elif abs(float(a) - float(v)) > rtol * max(abs(float(v)), 1.0):
            bad.append(f"{k}: instrument {a:g}, expected {v:g}")
    return bad


def test_plan_name(meta, ext=".s1p"):
    """<DeviceID>_<BoardID>_<State>_<Vdd>_<Instr>_<YYYYMMDDThhmmss>_<sweep> (Test_Plan 9)."""
    v = f"{meta['vdd']:.1f}".replace(".", "V")
    ts = time.strftime("%Y%m%dT%H%M%S", time.localtime(meta.get("time", time.time())))
    return f"{meta['device_id']}_{meta['board']}_S{meta['state']}_{v}_{meta['instr']}_{ts}_{int(meta['sweep'])}{ext}"


def acquire(vna, meta, out_dir, n_sweeps=5, expected=None, js=None, js_seconds=10.0, stamp=None, progress=None):
    """Take n sweeps and save each as a Touchstone file named by the test plan, plus a
    JSON metadata record per sweep. meta needs device_id, board, state, vdd; optional
    cal_id, temperature_c, notes. Returns the list of saved paths."""
    os.makedirs(out_dir, exist_ok=True)
    settings = vna.settings()
    if expected:
        bad = check_settings(settings, expected)
        if bad:
            raise RuntimeError("instrument settings differ from the calibration/session settings: " + "; ".join(bad))
    idd = None
    if js is not None:
        idd = js.mean(js_seconds)
    paths = []
    for i in range(1, int(n_sweeps) + 1):
        f, g = vna.sweep()
        m = dict(meta, instr=vna.name, sweep=i, time=time.time())
        name = test_plan_name(m)
        path = os.path.join(out_dir, name)
        note = (f"MEASURED with {vna.name} ({vna.idn()}); device {m['device_id']} board {m['board']} "
                f"state {m['state']} VDD {m['vdd']} V; sweep {i}/{n_sweeps}")
        if vna.name == "Simulator":
            note = "SIMULATED (pinz Simulator, not a measurement); " + note
        fixture.write_s1p(path[:-4], f, fixture.gamma_to_z(g), note, stamp)
        rec = {**{k: v for k, v in m.items() if k != "time"}, "file": name, "instrument": vna.name,
               "idn": vna.idn(), "settings": settings, "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
               "idd_A": idd[0] if idd else None, "vdd_meas_V": idd[1] if idd else None,
               "parsed": {k: str(v) for k, v in parse_name(name).items()}}
        with open(path[:-4] + ".json", "w") as fh:
            json.dump(rec, fh, indent=2, default=str)
        paths.append(path)
        if progress:
            progress(i, n_sweeps)
    return paths
