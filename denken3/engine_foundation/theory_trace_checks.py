"""Local numerical witnesses for readings from displayed characteristic plots.

These functions do not register content or interpret an unbounded free-form
question. Callers must still check wording and all displayed choices blind.
"""
from fractions import Fraction as F


def _q(x):
    if type(x) not in (int, F):
        raise ValueError("HOLD: finite exact diagram readings required")
    return F(x)


def _cross(a, b, value):
    """Linear interpolation on a reviewed piecewise-linear segment."""
    (x0, y0), (x1, y1) = a, b
    if not x0 <= value <= x1 or x0 == x1:
        raise ValueError("HOLD: crossing outside segment")
    return y0 + (value-x0)*(y1-y0)/(x1-x0)


def _strict_trace(points):
    pts = [(_q(x), _q(y)) for x,y in points]
    if len(pts) < 2 or any(x1 <= x0 or y1 <= y0 for (x0,y0),(x1,y1) in zip(pts,pts[1:])):
        raise ValueError("HOLD: one increasing branch required")
    return pts


def _at(points, value):
    # At a vertex either neighboring segment gives the same value.
    for a,b in zip(points, points[1:]):
        if a[0] <= value <= b[0]:
            return _cross(a,b,value)
    raise ValueError("HOLD: requested crossing outside displayed span")


def axis_intercepts(points):
    """Return signed (vertical, horizontal) axis intercepts in axis units.

    Provide the branch sorted by increasing x; do not mix sweep directions.
    """
    p = _strict_trace(points)
    return _at(p,F(0)), _at([(y,x) for x,y in p], F(0))


def load_intersection(characteristic, series_resistance, source_voltage):
    """Unique (V,I) on a monotone piecewise-linear characteristic and KVL."""
    pts = _strict_trace(characteristic)
    r, e = _q(series_resistance), _q(source_voltage)
    if r <= 0:
        raise ValueError("HOLD: positive series resistance required")
    v = _at([(voltage+r*current,voltage) for voltage,current in pts], e)
    return v,_at(pts,v)


def harmonic_rms_ledger(voltage_rms, in_phase_fundamental_rms, harmonics):
    """One pure sine voltage, no DC, RMS currents at distinct harmonic orders.

    Returns exact active power and squared apparent power; avoids approximate
    square roots when assessing changes in true power factor. Condition of
    in-phase *positive* fundamental current is deliberate.
    """
    v,i = _q(voltage_rms), _q(in_phase_fundamental_rms)
    if min(v,i) <= 0 or not isinstance(harmonics,dict):
        raise ValueError("HOLD: positive in-phase fundamental required")
    if any(type(k) is not int or k < 2 or _q(h) < 0 for k,h in harmonics.items()):
        raise ValueError("HOLD: invalid harmonic spectrum")
    return v*i, v*v*(i*i+sum(_q(h)**2 for h in harmonics.values()))


def ac_coupling_gain_squared(frequency, cutoff):
    """First-order high-pass |H(jw)|²; same frequency unit on both axes."""
    f, f0 = _q(frequency), _q(cutoff)
    if f < 0 or f0 <= 0:
        raise ValueError("HOLD: invalid frequency or cutoff")
    return f*f/(f*f + f0*f0)
