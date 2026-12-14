"""Find and run ngspice on Linux, macOS and Windows, and read its output.

Discovery order: PINZ_NGSPICE env var, then set_ngspice(), then PATH
(ngspice_con / ngspice), then the usual install locations:
  Windows  C:\\Spice64\\bin\\ngspice_con.exe, %ProgramFiles%\\Spice64\\bin\\...
  macOS    /opt/homebrew/bin/ngspice, /usr/local/bin/ngspice
  Linux    /usr/bin/ngspice, /usr/local/bin/ngspice
On Windows the console build ngspice_con.exe is preferred: ngspice.exe opens a
window. ngspice 38 or newer is expected (developed and tested with 42).

Each run happens in its own folder, with ngspice's working directory set to
it. The netlist uses only relative paths (results file, `_pdk/` models), so
spaces or non-ASCII characters in the user's path never reach ngspice.

Z = v(port) / (-i(vport)): ngspice's i(vport) flows through the source from +
to -, so the current delivered into the circuit is -i(vport).
"""
import os
import platform
import re
import shutil
import subprocess

import numpy as np

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
GF180_DIR = os.path.join(PKG_DIR, "data", "gf180mcu_ngspice")
SKY130_DIR = os.path.join(PKG_DIR, "data", "sky130_ngspice")
_override = None


def set_ngspice(path):
    global _override
    _override = path or None


def _candidates():
    env = os.environ.get("PINZ_NGSPICE") or os.environ.get("NGSPICE")
    if env:
        yield env
    if _override:
        yield _override
    for n in ("ngspice_con", "ngspice"):
        w = shutil.which(n)
        if w:
            yield w
    sysname = platform.system()
    if sysname == "Windows":
        roots = [r"C:\Spice64", os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Spice64"),
                 os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "ngspice"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "ngspice")]
        for r in roots:
            for exe in ("ngspice_con.exe", "ngspice.exe"):
                yield os.path.join(r, "bin", exe)
    elif sysname == "Darwin":
        yield from ("/opt/homebrew/bin/ngspice", "/usr/local/bin/ngspice", "/opt/local/bin/ngspice")
    else:
        yield from ("/usr/bin/ngspice", "/usr/local/bin/ngspice", "/snap/bin/ngspice")


def find_ngspice():
    """(path, version) of the first working ngspice, or (None, None)."""
    for c in _candidates():
        if c and os.path.isfile(c):
            try:
                out = subprocess.run([c, "-v"], capture_output=True, text=True, timeout=20,
                                     **_no_window()).stdout
            except (OSError, subprocess.SubprocessError):
                continue
            m = re.search(r"ngspice-(\d+)", out)
            return c, (m.group(1) if m else "?")
    return None, None


def check_ngspice():
    exe, ver = find_ngspice()
    if exe is None:
        raise RuntimeError(
            "ngspice not found. Install it and/or set its path:\n"
            "  Linux/WSL: sudo apt install ngspice\n"
            "  macOS:     brew install ngspice\n"
            "  Windows:   unzip ngspice-XX_64.7z from ngspice.sourceforge.io to C:\\Spice64\n"
            "  or set PINZ_NGSPICE=<full path to ngspice / ngspice_con.exe>")
    return exe, ver


def _no_window():
    if platform.system() == "Windows":
        return {"creationflags": 0x08000000}     # CREATE_NO_WINDOW
    return {}


def _link_pdk(run_dir):
    """Bundled model folders appear in each run folder under short relative names, so
    no absolute path (which may contain spaces) ever enters a netlist."""
    for name, src in (("_pdk", GF180_DIR), ("_sky130", SKY130_DIR)):
        dst = os.path.join(run_dir, name)
        if os.path.isdir(dst) or not os.path.isdir(src):
            continue
        try:
            os.symlink(src, dst, target_is_directory=True)
        except (OSError, NotImplementedError):          # Windows without symlink rights
            shutil.copytree(src, dst)


def read_wrdata(path):
    with open(path) as fh:
        header = fh.readline().split()
    data = np.loadtxt(path, skiprows=1, ndmin=2)
    if not header or header[0] != "frequency":
        raise ValueError(f"{path}: first column is not 'frequency'")
    cols, i = {}, 1
    while i < len(header):
        name = header[i]
        if i + 1 >= len(header) or header[i + 1] != name:
            raise ValueError(f"{path}: expected a re/im column pair for {name!r}")
        cols[name] = data[:, i] + 1j * data[:, i + 1]
        i += 2
    return data[:, 0], cols


def run(netlist, name, run_dir):
    """Run one netlist in run_dir. Returns (f, Z, info); info has 'idd_op_A',
    'netlist' and 'log'. The netlist and its .dat/.log stay in run_dir."""
    if not re.match(r"^[A-Za-z0-9_.-]+$", name):
        raise ValueError(f"run name must be plain ASCII without spaces: {name!r}")
    os.makedirs(run_dir, exist_ok=True)
    if "_pdk/" in netlist or "_sky130/" in netlist:
        _link_pdk(run_dir)
    for m in re.finditer(r"^\* pinz-modeldir (\S+) (.+)$", netlist, re.M):   # custom model files
        tag, src = m.group(1), m.group(2).strip()
        dst = os.path.join(run_dir, tag)
        if not os.path.isdir(dst):
            if not os.path.isdir(src):
                raise RuntimeError(f"custom model folder not found: {src}")
            shutil.copytree(src, dst)
    cir = os.path.join(run_dir, name + ".cir")
    dat = os.path.join(run_dir, name + ".dat")
    with open(cir, "w", newline="\n") as fh:
        fh.write(netlist)
    if os.path.exists(dat):
        os.remove(dat)
    exe, _ = check_ngspice()
    r = subprocess.run([exe, "-b", name + ".cir"], cwd=run_dir, capture_output=True, text=True,
                       **_no_window())
    log = r.stdout + r.stderr
    with open(os.path.join(run_dir, name + ".log"), "w") as fh:
        fh.write(log)
    bad = [ln for ln in log.splitlines()
           if re.search(r"\b(error|singular|timestep too small|no convergence)\b", ln, re.I)
           and "warning" not in ln.lower()]
    if r.returncode != 0 or not os.path.exists(dat) or bad:
        raise RuntimeError(f"ngspice failed for {name}:\n" + "\n".join(bad[:10]) + "\n" + log[-1500:])
    f, cols = read_wrdata(dat)
    z = cols["v(port)"] / (-cols["i(vport)"])
    m = re.search(r"IDD_OP\s+([-+0-9.eE]+)", log)
    vout = {k: float(v) for k, v in re.findall(r"VOUT\s+(\S+)\s+([-+0-9.eE]+)", log)}
    return f, z, {"idd_op_A": float(m.group(1)) if m else float("nan"), "netlist": cir, "log": log,
                  "vout": vout}


def vna_grid(p):
    return np.logspace(np.log10(p["f_start"]), np.log10(p["f_stop"]), int(p["n_points"]))


def to_grid(f, z, fg):
    """Interpolate complex Z from the dense native grid to fg, linear in log f.
    Valid only when the native grid resolves every resonance (KAT-2)."""
    if fg.min() < f.min() * (1 - 1e-9) or fg.max() > f.max() * (1 + 1e-9):
        raise ValueError("target grid outside the simulated range")
    lf, lg = np.log(f), np.log(fg)
    return np.interp(lg, lf, z.real) + 1j * np.interp(lg, lf, z.imag)
