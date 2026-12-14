"""scikit-rf helpers: Touchstone I/O, fixture embedding/de-embedding, on-board
coupon (SOL) calibration, two-port shunt-through, and the bias-tee residual."""
import numpy as np
import skrf as rf

from .analytic import fixture_abcd

Z0 = 50.0


def freq(f):
    return rf.Frequency.from_f(np.asarray(f, float), unit="Hz")


def z_to_gamma(z, z0=Z0):
    return (z - z0) / (z + z0)


def gamma_to_z(g, z0=Z0):
    return z0 * (1 + g) / (1 - g)


def oneport(f, z, name="dut", comments=""):
    n = rf.Network(frequency=freq(f), s=z_to_gamma(np.asarray(z))[:, None, None], z0=Z0, name=name)
    n.comments = comments
    return n


def z_of(net):
    """Port impedance of a one-port Network."""
    return gamma_to_z(net.s[:, 0, 0], net.z0[:, 0].real)


def write_s1p(path_no_ext, f, z, comment, stamp=None):
    if stamp:
        comment = f"{comment}\nprovenance: {stamp}"
    net = oneport(f, z, name="model", comments=comment)
    net.write_touchstone(path_no_ext, form="ri", skrf_comment=False)
    return path_no_ext + ".s1p"


def abcd_net(f, abcd, name="twoport"):
    return rf.Network(frequency=freq(f), s=rf.network.a2s(abcd), z0=Z0, name=name)


def fixture_net(f, p):
    """Two-port from the SMA reference plane (port 1) to the VDD pad (port 2)."""
    return abcd_net(f, fixture_abcd(np.asarray(f), p), "fixture")


def embed(fix, dut):
    return fix ** dut


def deembed(fix, meas):
    """meas = fix ** dut  ->  dut = fix.inv ** meas."""
    return fix.inv ** meas


# --------------------------------------------- on-board SOL coupons --------
def coupon_ideals(f, c_open=0.0, l_short=0.0, r_load=50.0, l_load=0.0):
    """Ideal responses of the on-board open/short/load coupons AT THE PAD PLANE.
    Their parasitics (c_open, l_short, l_load) must come from a field solver or
    the coupon design; they set the accuracy of the second-tier calibration."""
    jw = 2j * np.pi * np.asarray(f)
    zo = 1 / (jw * c_open) if c_open > 0 else np.full(len(f), 1e15 + 0j)
    zs = jw * l_short + 1e-9
    zl = r_load + jw * l_load
    return [oneport(f, zo, "open"), oneport(f, zs, "short"), oneport(f, zl, "load")]


def coupon_cal(measured, ideals):
    """measured, ideals: [open, short, load] one-port Networks. Returns a skrf
    OnePort calibration that moves the reference plane from the SMA to the pad."""
    cal = rf.calibration.OnePort(measured=measured, ideals=ideals)
    cal.run()
    return cal


# ------------------------------------------------ shunt-through 2-port -----
def shunt_through(f, z_pad, p):
    """S-parameters of the two-port shunt-through fixture: port 1 launch+feed to
    the VDD pad, the DUT shunt at the pad, an identical feed to port 2."""
    f = np.asarray(f)
    n = len(f)
    sh = np.zeros((n, 2, 2), complex)
    sh[:, 0, 0] = sh[:, 1, 1] = 1
    sh[:, 1, 0] = 1 / np.asarray(z_pad)
    fx = fixture_net(f, p)
    return fx ** abcd_net(f, sh, "shunt") ** fx.flipped()


def z_from_shunt_s21(s21, z0=Z0):
    """Ideal shunt-through relation (no fixture): Z = (Z0/2) S21 / (1 - S21)."""
    return 0.5 * z0 * s21 / (1 - s21)


# ------------------------------------------------- bias-tee residual -------
def biastee_errorbox(f, p, z_sup):
    """VNA port -> bias tee (series DC block, shunt choke to the DC port, DC port
    terminated by z_sup) -> lumped/short cable -> SMA reference plane."""
    f = np.asarray(f)
    jw = 2j * np.pi * f
    n = len(f)

    def series(z):
        a = np.zeros((n, 2, 2), complex)
        a[:, 0, 0] = a[:, 1, 1] = 1
        a[:, 0, 1] = z
        return a

    def shunt(y):
        a = np.zeros((n, 2, 2), complex)
        a[:, 0, 0] = a[:, 1, 1] = 1
        a[:, 1, 0] = y
        return a

    z_choke = 1 / (1 / (p["bt_r_choke"] + jw * p["bt_l_choke"]) + jw * p["bt_c_choke"])
    abcd = series(1 / (jw * p["bt_c_block"])) @ shunt(1 / (z_choke + z_sup))
    if p["cable_td"] > 0:
        from .analytic import line_abcd
        abcd = abcd @ line_abcd(f, Z0, p["cable_td"])
    return abcd_net(f, abcd, "biastee")


def biastee_residual(f, z_dut, p):
    """Z that the corrected VNA reports when it was calibrated with the DC port
    terminated by sup_r_cal and the DUT is measured with the supply on
    (sup_r_meas + j w sup_l_meas). Returns the corrected Z (equals z_dut when
    the two terminations are the same)."""
    jw = 2j * np.pi * np.asarray(f)
    e_cal = biastee_errorbox(f, p, p["sup_r_cal"] + 0 * jw)
    e_meas = biastee_errorbox(f, p, p["sup_r_meas"] + jw * p["sup_l_meas"])
    raw = e_meas ** oneport(f, z_dut)
    return z_of(e_cal.inv ** raw)
