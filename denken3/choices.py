"""Exact normalization of the five displayed choices and misconception checks."""

from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from itertools import combinations

from pint import UnitRegistry

UNITS = UnitRegistry(non_int_type=Decimal)
SCALES = {unit: UNITS.Quantity(Decimal(1), unit).to_base_units()
          for unit in ("A", "mA", "W", "mW", "ohm", "Hz")}


def normalized(value, unit, base):
    if unit not in SCALES or base not in SCALES:
        raise ValueError("missing unit")
    actual, target = SCALES[unit], SCALES[base]
    if actual.dimensionality != target.dimensionality:
        raise ValueError("incompatible units")
    return Fraction(value) * Fraction(actual.magnitude) / Fraction(target.magnitude)


def displayed(value, places):
    return format(Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP), "f")


def numeric_issue(part):
    if part.expected is None or part.unit is None:
        return "E_SCHEMA_INVALID"
    limits = [Fraction(part.margin), Fraction(part.min_abs_gap), Fraction(part.min_rel_gap)]
    if min(limits) < 0:
        return "E_NUMERIC_TOLERANCE"
    try:
        values = {c.id: normalized(displayed(c.value, part.places), c.unit, part.unit)
                  for c in part.choices}
    except (TypeError, ValueError, ArithmeticError):
        return "E_NUMERIC_UNIT"
    margin, absolute, relative = limits
    for a, b in combinations(values.values(), 2):
        difference = abs(a - b)
        if difference == 0:
            return "E_DIST_DISPLAY_DUP"
        if difference < absolute or difference / max(abs(a), abs(b)) < relative:
            return "E_DIST_GAP"
    correct = values.pop(part.answer)
    exact = Fraction(part.expected)
    if part.mode == "exact":
        if part.interval is not None or margin:
            return "E_NUMERIC_TOLERANCE"
        return None if correct == exact else "E_ANSWER_MISMATCH"
    lo, hi = map(Fraction, part.interval or (part.expected, part.expected))
    if not lo <= exact <= hi:
        return "E_NUMERIC_TOLERANCE"
    if any(abs(x - correct) + margin >= abs(x - other)
           for x in (lo, hi) for other in values.values()):
        return "E_DIST_NEAREST_TIE"
    return None
