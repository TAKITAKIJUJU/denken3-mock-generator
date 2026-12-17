"""Engineering notation for learner-visible bank data. No evaluation of formula text.

A choice has three significant digits per nonzero Cartesian component and one
shared SI prefix; exact half steps use ties-to-even. Decimal estimates only
locate a candidate bin: exact comparisons must certify both its decade and
rounding interval. A parsed value is the exact *displayed* SI rational (or
Gaussian rational), not an approximation to the hidden author value.

The distractor-spacing policy is editorial, not a physical tolerance: distinct
choices within 2% of the larger displayed Euclidean norm are too near for this
bank. This scale-free pairwise check applies to every pair, not only the key.
"""
from decimal import Decimal, ROUND_HALF_EVEN
from fractions import Fraction
import re

import sympy as sp

from .bank_display import TARGETS, UNITS

_PREFIX = {-24: "y", -21: "z", -18: "a", -15: "f", -12: "p", -9: "n",
           -6: "µ", -3: "m", 0: "", 3: "k", 6: "M", 9: "G", 12: "T",
           15: "P", 18: "E", 21: "Z", 24: "Y"}
_POW = {symbol: e for e, symbol in _PREFIX.items()}
_POW.update({"μ": -6, "u": -6})
_DECI = r"(?:0|[1-9][0-9]{0,59})(?:\.[0-9]{1,60})?"
_CART = re.compile(rf"(-?{_DECI})(?: ([+-]) j({_DECI}))?", re.ASCII)
_LITERAL = re.compile(rf"-?(?:{_DECI}|(?:0|[1-9][0-9]{{0,59}})/[1-9][0-9]{{0,59}})", re.ASCII)
_UNIT_SET = frozenset(UNITS.values()) | frozenset(unit for _, unit in TARGETS.values())


def _unit(target):
    if type(target) is not str or target not in TARGETS:
        raise ValueError("HOLD: unknown quantity")
    return TARGETS[target][1]


def _exact(value):
    if isinstance(value, sp.Expr) and not value.has(sp.Float):
        result = value
    elif type(value) in (int, Fraction):
        result = sp.Rational(value)
    elif isinstance(value, Decimal) and value.is_finite() and abs(value.adjusted()) <= 60:
        result = sp.Rational(str(value))
    elif type(value) is str and _LITERAL.fullmatch(value):
        result = sp.Rational(value)
    else:
        raise ValueError("HOLD: expected an exact numeric expression or decimal")
    if result.is_number is not True or result.is_finite is not True:
        raise ValueError("HOLD: non-finite or non-numeric expression")
    return result


def _decade(z):
    """floor(log10(z)) with a checked certificate for exact, positive z."""
    if z.is_positive is not True:
        raise ValueError("HOLD: magnitude must be certified positive")
    e = Decimal(str(z.evalf(40))).adjusted()
    if abs(e) > 55:
        raise ValueError("HOLD: magnitude outside engineering-display range")
    for k in (e, e-1, e+1):
        if (z >= sp.Integer(10)**k) is sp.true and (z < sp.Integer(10)**(k+1)) is sp.true:
            return k
    raise ValueError("HOLD: uncertified decade")


def _rounded(x):
    """Return the exact representable rational in the nearest 3-digit bin."""
    if x.is_zero is True:
        return sp.S.Zero
    if x.is_real is not True or x.is_finite is not True:
        raise ValueError("HOLD: invalid real or imaginary component")
    z = abs(x)
    step = sp.Integer(10)**(_decade(z)-2)
    y = z/step
    if y.is_Rational:
        n = round(Fraction(int(y.p), int(y.q)))
    else:
        n = int(Decimal(str(y.evalf(55))).to_integral_value(rounding=ROUND_HALF_EVEN))
        lo, hi = n-sp.S.Half, n+sp.S.Half
        if not ((y > lo) is sp.true and (y < hi) is sp.true or
                n % 2 == 0 and (sp.Eq(y, lo) is sp.true or sp.Eq(y, hi) is sp.true)):
            raise ValueError("HOLD: uncertified rounding bin")
    return sp.sign(x)*n*step


def _eng_exp(components, unit):
    magnitude = max(map(abs, components))
    if magnitude == 0 or unit == "1":
        return 0
    exponent = (_decade(magnitude)//3)*3
    if exponent not in _PREFIX:
        raise ValueError("HOLD: no supported SI prefix")
    return exponent


def _fixed(value, decimals):
    """Render a terminating rational using only integer operations."""
    x = abs(value)*10**decimals
    if not x.is_Integer:
        raise ValueError("HOLD: inexact decimal rendering")
    s = str(int(x)).zfill(decimals+1)
    return ("-" if value < 0 else "") + (s[:-decimals]+"."+s[-decimals:] if decimals else s)


def _three(value):
    return "0" if value == 0 else _fixed(value, max(0, 2-_decade(abs(value))))


def _suffix(unit, exponent):
    return "" if unit == "1" else " "+_PREFIX[exponent]+unit


def format_choice(exact_expr, target):
    """Render an exact SI answer in the target's learner-facing notation."""
    unit = _unit(target)
    r, i = _exact(exact_expr).as_real_imag()
    if target != "z_ohm" and i.is_zero is not True:
        raise ValueError("HOLD: non-real value for real target")
    r, i = _rounded(r), _rounded(i)
    # Choose the prefix *after* rounding: 999.9 Ω is 1.00 kΩ, not 1000 Ω.
    e = _eng_exp((r, i), unit)
    scale = sp.Integer(10)**e
    s = _three(r/scale)
    if i != 0:
        s += (" - j" if i < 0 else " + j") + _three(abs(i)/scale)
    return s + _suffix(unit, e)


def _split_unit(text, unit):
    if not isinstance(text, str) or len(text) > 256 or text != text.strip():
        raise ValueError("HOLD: invalid printed quantity")
    if unit == "1":
        return text, sp.S.One
    fields = text.rsplit(" ", 1)
    if len(fields) != 2 or not fields[1].endswith(unit):
        raise ValueError("HOLD: incorrect or missing unit")
    prefix = fields[1][:-len(unit)]
    if prefix not in _POW:
        raise ValueError("HOLD: incorrect or missing unit")
    return fields[0], sp.Integer(10)**_POW[prefix]


def parse_choice(text, target):
    """Read only learner notation, checking units; return exact SI value."""
    numeric, scale = _split_unit(text, _unit(target))
    match = _CART.fullmatch(numeric)
    if not match:
        raise ValueError("HOLD: malformed printed choice")
    r, sign, i = match.groups()
    if i and target != "z_ohm":
        raise ValueError("HOLD: complex display for real target")
    imag = sp.Rational(i) if i else sp.S.Zero
    return scale*(sp.Rational(r) + (-1 if sign == "-" else 1)*sp.I*imag)


def too_close(a, b, target):
    """Compare normalized printed choices; ≤2% is HOLD (0 has no artificial floor)."""
    x, y = parse_choice(a, target), parse_choice(b, target)
    def norm2(z):
        r, i = z.as_real_imag()
        return r*r + i*i
    return bool(2500*norm2(x-y) <= max(norm2(x), norm2(y)))


def format_given(value, unit):
    """Render exact rational givens without rounding or silent loss of information.

    Nonterminating rationals use an explicit fraction in the original unit;
    ordinary exam quantities use the fewest exact decimal places. rad/s stays
    in base units for conventional reading of angular frequency.
    """
    if unit not in _UNIT_SET:
        raise ValueError("HOLD: unsupported input unit")
    x = _exact(value)
    if not x.is_Rational:
        raise ValueError("HOLD: non-rational given")
    e = 0 if unit == "rad/s" else _eng_exp((x,), unit)
    n = x/sp.Integer(10)**e
    q, a, b = int(n.q), 0, 0
    while q % 2 == 0:
        q //= 2
        a += 1
    while q % 5 == 0:
        q //= 5
        b += 1
    if q != 1:
        return str(x) + _suffix(unit, 0)
    return _fixed(n, max(a, b)) + _suffix(unit, e)


def parse_given(text, unit):
    """Decode a displayed given independently of hidden case parameters."""
    if unit not in _UNIT_SET:
        raise ValueError("HOLD: unsupported input unit")
    raw, scale = _split_unit(text, unit)
    if not _LITERAL.fullmatch(raw):
        raise ValueError("HOLD: malformed printed given")
    return sp.Rational(raw)*scale
