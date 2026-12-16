"""Balanced sinusoidal loads in SI. Line voltage, line current and three-phase power.
Positive Q denotes lagging; winding ratio is not a line voltage ratio for Δ–Y.
"""
from dataclasses import dataclass
import sympy as s


def positive(value):
    if type(value) is not int or not 0 < value <= 10**12:
        raise ValueError("positive SI integer required")
    return s.Integer(value)


@dataclass(frozen=True)
class Load:
    watts: s.Expr
    vars: s.Expr
    va: s.Expr
    line_a: s.Expr


def load(*, line_v, watts, pf_percent, direction):
    v, p, k = positive(line_v), positive(watts), positive(pf_percent)/100
    if k > 1 or direction not in ("lead", "lag"):
        raise ValueError("power factor")
    apparent = p/k
    q = s.sqrt(apparent**2 - p**2) * (1 if direction == "lag" else -1)
    return Load(p, q, apparent, apparent/(s.sqrt(3)*v))


def compensation(*, load, rating_va):
    """Minimum capacitive var at fixed real power, without overcompensation."""
    rating = positive(rating_va)
    if load.vars < 0 or load.watts > rating:
        raise ValueError("infeasible domain")
    return max(0, load.vars-s.sqrt(rating**2-load.watts**2))


def line_ratio(*, primary, secondary, n1, n2):
    # Ideal, no load. Voltage magnitudes only, no vector-group phase inference.
    factor = {"Y": s.sqrt(3), "D": 1}
    if primary not in factor or secondary not in factor:
        raise ValueError("connection")
    return positive(n1)/positive(n2)*factor[primary]/factor[secondary]


def efficiency_peak(*, iron_w, full_copper_w):
    """Optimum load fraction at fixed voltage, frequency and power factor."""
    return min(1, s.sqrt(positive(iron_w)/positive(full_copper_w)))
