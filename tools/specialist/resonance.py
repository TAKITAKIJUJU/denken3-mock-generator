"""Single source, series resonance. Positive frequency, exp(+jwt), SI RMS.
Private authoring inputs only. There is no free expression parser or answer input.
"""
from dataclasses import dataclass
from pathlib import Path
import sys
from math import isqrt

import sympy as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bank-foundation"))
from stage2.production import ir


class Hold(ValueError):
    pass


UNITS = {"U": {"V": 1}, "R": {"Ω": 1}, "r": {"Ω": 1},
         "L": {"H": 1, "mH": s.Rational(1, 1000)}, "W": {"V": 1}}
# W measures the winding (r + jX) at b relative to d. C is unknown.
BRANCHES = (("U", "source", "a", "0"), ("R", "resistor", "a", "b"),
            ("r", "resistor", "b", "c"), ("L", "inductor", "c", "d"),
            ("C", "capacitor", "d", "0"))


@dataclass(frozen=True)
class Solution:
    hz: s.Expr
    current_rms: s.Expr
    reactance: s.Expr
    winding_voltage: s.Expr
    circuit: ir.Circuit


def prepare(data):
    if type(data) is not dict or data.keys() != UNITS.keys() | {"convention"}:
        raise Hold("FIELDS")
    if data["convention"] != "rms:+jwt:a->b:0":
        raise Hold("REFERENCE")
    si = {}
    for symbol, factors in UNITS.items():
        pair = data[symbol]
        if type(pair) is not list or len(pair) != 2 or not all(type(x) is str for x in pair):
            raise Hold("INPUT")
        value, unit = pair
        if unit not in factors:
            raise Hold("UNIT")
        q = dict(symbol=symbol, unit=unit, value=value)
        ir.typed(q, ir.Quantity)
        try:
            ir._decimal(value)
        except ValueError as e:
            raise Hold("DECIMAL") from e
        si[symbol] = s.Rational(value) * factors[unit]
        if si[symbol] < 0 or not si[symbol] and symbol not in {"R", "r"}:
            raise Hold("PHYSICAL")
    if not si["R"] + si["r"]:
        raise Hold("SINGULAR")
    elements = [dict(id=k, kind=kind, quantity=None if k == "C" else k,
                     terminals=[dict(id=k+"+", net=p, role="plus"),
                                dict(id=k+"-", net=n, role="minus")])
                for k, kind, p, n in BRANCHES]
    circuit = dict(nets=["0", "a", "b", "c", "d"], elements=elements, relations=[])
    ir.typed(circuit, ir.Circuit)
    ir._circuit(circuit, set(si))
    return si, circuit


def solve(data):
    q, circuit = prepare(data)
    # MNA with branch currents retained, including zero-ohm branches.
    # At resonance the two reactive impedances sum to zero identically.
    x = s.Symbol("X", positive=True)
    z = {"U": 0, "R": q["R"], "r": q["r"], "L": s.I*x, "C": -s.I*x}
    a, rhs = s.zeros(9), s.zeros(9, 1)
    nodes = {n: i for i, n in enumerate(circuit["nets"][1:])}
    for j, e in enumerate(circuit["elements"], 4):
        for port in e["terminals"]:
            if port["net"] != "0":
                i = nodes[port["net"]]
                a[i, j] = a[j, i] = 1 if port["role"] == "plus" else -1
        a[j, j] = -z[e["id"]]
        if e["kind"] == "source":
            rhs[j] = q["U"]
    v = a.inv() * rhs
    coil = s.expand(v[nodes["b"]] - v[nodes["d"]])
    eq = s.Poly(s.expand(coil * s.conjugate(coil) - q["W"]**2), x)
    if eq.degree() != 2 or eq.nth(1) or eq.nth(0) >= 0 or eq.nth(2) <= 0:
        raise Hold("NO_POSITIVE_ROOT")
    root = s.sqrt(-eq.nth(0) / eq.nth(2))
    if a*v != rhs or s.simplify(s.Abs(coil.subs(x, root)) - q["W"]) != 0:
        raise Hold("RESIDUAL")
    return Solution(root/(2*s.pi*q["L"]), v[5], root, coil.subs(x, root), circuit)


def hundredths_khz(hz):
    # Positive rational multiples of sqrt(rational)/pi only. Bound pi
    # outwards, square the inequalities and compare strictly at both ends.
    square = s.cancel((hz*s.pi/10)**2)
    if not square.is_Rational or square <= 0:
        raise Hold("DOMAIN")
    lo = s.Rational("3.1415926535897932384626433832795028841971")
    hi = lo + s.Rational(1, 10**40)
    ticks = 4*square / lo**2
    k = (isqrt(int(ticks)) + 1) // 2
    if k <= 0 or not ((k-s.S.Half)*hi)**2 < square < ((k+s.S.Half)*lo)**2:
        raise Hold("ROUNDING_UNRESOLVED")
    return f"{k//100}.{k%100:02d}"
