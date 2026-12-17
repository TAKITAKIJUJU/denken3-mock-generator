"""Offline AC smoke models. Passive current convention, exp(+jωt), RMS phasors.

The netlist and branch-equation paths intentionally do not share circuit equations.
Positive, finite R/L/C and angular frequency only; no arbitrary user netlist parsing.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from typing import Literal

import sympy as sp

Topology = Literal["parallel_rlc", "series_rl_parallel_c"]
TYPES = ("parallel_rlc", "series_rl_parallel_c")


def _rational(x):
    if type(x) not in (int, Fraction) and not isinstance(x, sp.Rational):
        raise ValueError("positive exact SI input required (int or rational)")
    n = sp.Rational(x)
    if n <= 0:
        raise ValueError("R, L, C, omega and RMS voltage must be positive")
    return n


@dataclass(frozen=True)
class ACCase:
    topology: Topology
    r_ohm: sp.Rational
    l_h: sp.Rational
    c_f: sp.Rational
    omega_rad_s: sp.Rational
    v_rms: sp.Rational

    def __post_init__(self):
        if self.topology not in TYPES:
            raise ValueError("unsupported topology")
        for name in ("r_ohm", "l_h", "c_f", "omega_rad_s", "v_rms"):
            object.__setattr__(self, name, _rational(getattr(self, name)))


@dataclass(frozen=True)
class ACResult:
    z_ohm: sp.Expr
    i_rms_a: sp.Expr
    p_w: sp.Expr
    pf: sp.Expr
    q_var: sp.Expr
    phase: Literal["lagging", "leading", "unity"]


def _phase(q):
    return "lagging" if q > 0 else "leading" if q < 0 else "unity"


@lru_cache(maxsize=2)
def _netlist_z(topology: Topology):
    # Build a distinct symbolic node graph. No numeric hand formula is supplied
    # to Lcapy. Its s-domain driving-point impedance is computed by nodal analysis.
    from lcapy import Circuit
    from sympy.physics.units import ohm
    lines = {
        "parallel_rlc": ("R1 1 0", "L1 1 0", "C1 1 0"),
        "series_rl_parallel_c": ("R1 1 2", "L1 2 0", "C1 1 0"),
    }
    z = Circuit("\n".join(lines[topology])).impedance(1, 0)
    if z.units != ohm:
        raise ValueError("unexpected Lcapy impedance unit")
    out = z.sympy
    # Use Lcapy's actual SymPy symbols, including its assumptions.
    symbols = {s.name: s for s in out.free_symbols}
    if set(symbols) != {"R1", "L1", "C1", "s"}:
        raise ValueError("unexpected Lcapy symbolic impedance contract")
    return out, symbols


def _from_z(v, z):
    i = sp.expand_complex(v / z).simplify()
    s = sp.expand_complex(v * sp.conjugate(i))
    p, q = map(sp.simplify, s.as_real_imag())
    return ACResult(sp.expand_complex(z).simplify(), i, p,
                    sp.simplify(p / sp.Abs(s)), q, _phase(q))


def solve_netlist(case: ACCase) -> ACResult:
    """Lcapy port impedance → exact RMS current and complex power."""
    z_s, sym = _netlist_z(case.topology)
    z = z_s.subs({sym["R1"]: case.r_ohm, sym["L1"]: case.l_h,
                  sym["C1"]: case.c_f, sym["s"]: sp.I * case.omega_rad_s})
    return _from_z(case.v_rms, z)


@lru_cache(maxsize=1)
def _si():
    # Fraction registry avoids floating conversion factors in the reference path.
    from pint import UnitRegistry
    return UnitRegistry(non_int_type=Fraction)


def solve_reference(case: ACCase) -> ACResult:
    """Branch-current KCL; independent copper loss and reactive energy terms.

    All component operations before complex reconstruction carry Pint dimensions.
    Numerical inputs are in SI, not e.g. hertz or peak voltage.
    """
    Q = _si().Quantity
    def q(x, u):
        return Q(Fraction(int(x.p), int(x.q)), u)
    def exact(quantity, unit):
        return sp.Rational(quantity.to(unit).magnitude)
    v, r = q(case.v_rms, "volt"), q(case.r_ohm, "ohm")
    omega = q(case.omega_rad_s, "radian/second")
    xl = (omega * q(case.l_h, "henry")).to("ohm")
    xc = (1 / (omega * q(case.c_f, "farad"))).to("ohm")
    if case.topology == "parallel_rlc":
        ia = v/r
        ib = v/xc - v/xl
        p = r * ia**2
        reactive = v**2/xl - v**2/xc
    else:
        mag2 = r**2 + xl**2
        ia = v*r/mag2
        ib = v/xc - v*xl/mag2
        p = (v**2/mag2)*r
        reactive = (v**2/mag2)*xl - v**2/xc
    i = exact(ia, "ampere") + sp.I * exact(ib, "ampere")
    p_w, q_var = exact(p, "watt"), exact(reactive, "volt*ampere")
    # (W, var) are physically distinct though dimensionally compatible.
    pf = sp.simplify(p_w / sp.sqrt(p_w**2 + q_var**2))
    return ACResult(sp.expand_complex(case.v_rms / i).simplify(), i, p_w,
                    pf, q_var, _phase(q_var))


@dataclass(frozen=True)
class MutationEvidence:
    correct: sp.Expr
    accepted: dict[str, sp.Expr]
    rejected: dict[str, str]


def _display_key(x, decimals):
    pair = tuple(map(sp.simplify, sp.expand_complex(x).as_real_imag()))
    if decimals is None:
        return pair
    # Common decimal display: round-half-away-from-zero separately per component.
    return tuple(sp.sign(v) * sp.floor(abs(v)*10**decimals + sp.S.Half) for v in pair)


def audit_ac_mutations(case: ACCase, target: str = "z_ohm", decimals=None) -> MutationEvidence:
    """Apply three *different operations*; collisions are rejected, not relabelled.

    The reciprocal-form error wrongly treats the *number* in siemens as ohms;
    it is a learner mistake, not a dimensionally valid circuit derivation.
    Do not silently pad a degenerate stem to a desired number of choices.
    """
    if target not in ("z_ohm", "i_rms_a", "p_w", "q_var", "pf"):
        raise ValueError("unknown requested quantity")
    if decimals is not None and (type(decimals) is not int or not 0 <= decimals <= 8):
        raise ValueError("decimals must be an integer from 0 to 8, or None")
    ref = solve_reference(case)
    right = getattr(ref, target)
    r, xl, xc = case.r_ohm, case.omega_rad_s*case.l_h, 1/(case.omega_rad_s*case.c_f)
    def compose(a, b):
        if case.topology == "parallel_rlc":
            return 1 / (1/r + 1/(sp.I*a) + 1/(-sp.I*b))
        return 1 / (1/(r + sp.I*a) + 1/(-sp.I*b))
    variants = {
        "j_sign": sp.conjugate(ref.z_ohm),
        "parallel_sum_product": 1/ref.z_ohm,
        "reactance_swap": compose(xc, xl),
    }
    seen = {_display_key(right, decimals): "correct"}
    accepted, rejected = {}, {}
    for name, z in variants.items():
        value = getattr(_from_z(case.v_rms, z), target)
        key = _display_key(value, decimals)
        if key in seen:
            rejected[name] = "collides_with:" + seen[key]
        else:
            seen[key] = name
            accepted[name] = value
    return MutationEvidence(right, accepted, rejected)


def ac_mutations(case: ACCase, target: str = "z_ohm", decimals=None) -> dict[str, sp.Expr]:
    return audit_ac_mutations(case, target, decimals).accepted


def rc_step_smoke():
    """Zero-charge RC with a 5 V step. Compare complete responses for t>0."""
    from lcapy import Circuit
    t = sp.Symbol("t", positive=True)
    z = Circuit("V1 1 0 step 5\nR1 1 2 10\nC1 2 0 {1/10} 0")
    raw = z.C1.v.sympy
    sampled = raw.subs({s: t for s in raw.free_symbols if s.name == "t"}).simplify()
    tau = (_si().Quantity(10, "ohm") * _si().Quantity(Fraction(1,10), "farad")).to("second")
    ref = 5 * (1 - sp.exp(-t / sp.Rational(tau.magnitude)))
    return {"lcapy": sampled, "reference": ref,
            "initial": sp.limit(sampled,t,0,dir="+"), "final": sp.limit(sampled,t,sp.oo),
            "tau_s": sp.Rational(tau.magnitude)}
