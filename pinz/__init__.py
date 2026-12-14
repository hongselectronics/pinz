"""pinz: supply-pin (VDD-VSS) impedance models of CMOS ICs, from fixture and
package to transistor level, with ngspice and scikit-rf.

Initial pass by Jeremy Hong (Wright State University). MIT License.
"""
__version__ = "0.4.0"

from . import library as _library  # noqa: E402

_library.load_all()     # built-in + user YAML devices, packages, families
