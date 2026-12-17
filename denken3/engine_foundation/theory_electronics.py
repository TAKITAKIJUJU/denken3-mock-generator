"""Synthetic linear electronics, not a SPICE/device model or a release decision.

Bare arguments are exact SI magnitudes. Pint quantities may use SI prefixes.
Accepted numbers are finite Decimal, Fraction, integers and SymPy rationals;
binary floats/booleans are intentionally rejected instead of rounded.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from types import MappingProxyType
from typing import Mapping

from pint import Quantity, UnitRegistry
from pint.errors import PintError
import sympy as sp


@lru_cache(maxsize=1)
def _units():
    return UnitRegistry(non_int_type=Fraction)


def _frac(x):
    if isinstance(x, sp.Rational):
        return Fraction(int(x.p), int(x.q))
    if type(x) is int or isinstance(x, Fraction):
        return Fraction(x)
    if isinstance(x, Decimal) and x.is_finite():
        return Fraction(x)
    raise ValueError("exact finite scalar required (not bool or binary float)")


def _quantity(x, unit):
    # Convert the user's exact magnitude in the standard SI registry; never
    # use a float-producing scale factor from a default application registry.
    u = _units()
    if not isinstance(x, Quantity):
        return u.Quantity(_frac(x), unit)
    mag = _frac(x.magnitude)
    try:
        return u.Quantity(mag, str(x.units)).to(unit)
    except (PintError, ValueError, TypeError) as exc:
        raise ValueError(f"expected a standard quantity convertible to {unit}") from exc


def _si(x, unit):
    f = _frac(x.to(unit).magnitude)
    return sp.Rational(f.numerator, f.denominator)


@dataclass(frozen=True)
class ElectronicsResult:
    values: Mapping[str, sp.Rational]
    mutations: Mapping[str, sp.Rational]
    discarded: tuple[str, ...]
    target: str
    unit: str


def _finish(values, reference, target, unit, proposed):
    if values.keys() != reference.keys() or any(
        sp.simplify(values[k] - reference[k]) != 0 for k in values
    ):
        raise ArithmeticError("nodal and dimensioned solutions disagree")
    seen = {values[target]}
    keep, drop = {}, []
    for reason, candidate in proposed.items():
        v = sp.cancel(candidate)
        if v in seen:
            drop.append(reason)
        else:
            keep[reason] = v
            seen.add(v)
    return ElectronicsResult(MappingProxyType(values), MappingProxyType(keep), tuple(drop), target, unit)


def inverting_opamp(vin, rin, rf, rail):
    """Ideal op amp: noninverting input grounded, no input current, ±rail.

    Target is signed voltage gain, not its magnitude. At/beyond either output
    rail the linear-model answer is withheld rather than clipped and graded.
    """
    v, ri, rb, supply = (_quantity(x, unit) for x, unit in
                         ((vin, "V"), (rin, "ohm"), (rf, "ohm"), (rail, "V")))
    if min(ri.magnitude, rb.magnitude, supply.magnitude) <= 0:
        raise ValueError("positive resistors and rail magnitude required")
    gain = -(rb / ri)
    vout = gain * v
    if abs(vout) >= supply:
        raise ValueError("outside ideal linear operating region: output rail")
    values = {"gain": _si(gain, ""), "vout_v": _si(vout, "V"),
              "input_current_a": _si(v / ri, "A")}
    vi, r1, r2 = _si(v, "V"), _si(ri, "ohm"), _si(rb, "ohm")
    # Solve the summing node and output for a symbolic stimulus. Extracting
    # gain as a derivative remains valid even when the actual input is zero.
    x, n, o = sp.symbols("stimulus summing_node output", real=True)
    nv, ov = next(iter(sp.linsolve((n, (n-x)/r1 + (n-o)/r2), (n, o))))
    reference = {"gain": sp.diff(ov, x), "vout_v": ov.subs(x, vi),
                 "input_current_a": ((x-nv)/r1).subs(x, vi)}
    return _finish(values, reference, "gain", "dimensionless", {
        "omit_inversion": r2/r1, "noninverting_formula": 1+r2/r1,
        "inverse_resistor_ratio": -r1/r2, "spurious_unity_term": 1-r2/r1,
    })


def npn_bias(vcc, vbe, rb, rc, beta):
    """Fixed-bias common emitter: Vcc→Rb→base, Vcc→Rc→collector, emitter=0.

    Fixed Vbe and positive DC beta are declared assumptions, not an inferred
    device characteristic. Require a reverse-biased C–B junction (Vc > Vb);
    reject cutoff, saturation and the boundary rather than extrapolate.
    """
    v, vb, rbase, rcol, b = (_quantity(x, unit) for x, unit in (
        (vcc, "V"), (vbe, "V"), (rb, "ohm"), (rc, "ohm"), (beta, "")))
    if min(vb.magnitude, rbase.magnitude, rcol.magnitude, b.magnitude) <= 0 or v <= vb:
        raise ValueError("positive gain/resistances and 0 < Vbe < Vcc required")
    base = (v-vb) / rbase
    col = b * base
    vc = v - col*rcol
    if vc <= vb:
        raise ValueError("not forward-active: collector-base junction not reverse-biased")
    values = {"ib_a": _si(base, "A"), "ic_a": _si(col, "A"), "ie_a": _si(col+base, "A"),
              "vce_v": _si(vc, "V"), "vcb_v": _si(vc-vb, "V")}
    v0, u = _si(v, "V"), _si(vb, "V")
    r1, r2, h = _si(rbase, "ohm"), _si(rcol, "ohm"), _si(b, "")
    ib, ic, ie, bc, cc = sp.symbols("ib ic ie base_node collector_node", real=True)
    eqns = (bc-u, (bc-v0)/r1 + ib, (cc-v0)/r2 + ic, ic-h*ib, ie-ib-ic)
    i_b, i_c, i_e, v_b, v_c = next(iter(sp.linsolve(eqns, (ib, ic, ie, bc, cc))))
    reference = {"ib_a": i_b, "ic_a": i_c, "ie_a": i_e, "vce_v": v_c, "vcb_v": v_c-v_b}
    return _finish(values, reference, "vce_v", "V", {
        "omit_base_junction_drop": v0 - h*v0*r2/r1,
        "base_current_in_collector_resistor": v0-i_b*r2,
        "emitter_current_in_collector_resistor": v0-i_e*r2,
        "resistor_drop_instead_of_vce": i_c*r2,
    })
