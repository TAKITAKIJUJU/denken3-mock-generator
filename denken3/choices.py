"""Exact normalization of the five displayed choices and misconception checks."""

from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from itertools import combinations
from typing import get_args

from pint import UnitRegistry

from .models import Unit

UNITS = UnitRegistry(non_int_type=Decimal)
SCALES = {unit: UNITS.Quantity(Decimal(1), unit).to_base_units()
          for unit in get_args(Unit)}


def normalized(value, unit, base):
    if unit not in SCALES or base not in SCALES:
        raise ValueError("missing unit")
    actual, target = SCALES[unit], SCALES[base]
    if actual.dimensionality != target.dimensionality:
        raise ValueError("incompatible units")
    return Fraction(value) * Fraction(actual.magnitude) / Fraction(target.magnitude)


def displayed(value, places):
    return format(Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP), "f")


def shown_number(choice, places, significant=None):
    if choice.choice_format() != "numeric":
        raise ValueError("expected a numeric choice")
    if significant is not None:
        number = Decimal(choice.value)
        power = number.adjusted() - significant + 1
        rounded = number.quantize(Decimal(1).scaleb(power), rounding=ROUND_HALF_UP)
        return format(rounded, "f")
    return displayed(choice.value, places)


def choice_label(choice, places, *, numeric, significant=None, standard_units=False, normalize_zero=False):
    if numeric:
        units = {"uJ": "μJ", "uC": "μC", "turn": "回"}
        if standard_units or significant:
            units["ohm"] = "Ω"
        quantity = shown_number(choice, places, significant)
        number = Decimal(quantity)
        if normalize_zero and not number:
            quantity = "0"
        if significant and number and (abs(number) >= 10000 or abs(number) < Decimal(".01")):
            exponent = number.adjusted()
            quantity = f"{number.scaleb(-exponent):.{significant-1}f} × 10" + str(exponent).translate(
                str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹"))
        return f"{quantity} {units.get(choice.unit, choice.unit)}"
    if choice.choice_format() != "text":
        raise ValueError("expected a text choice")
    return choice.text


def numeric_issue(part):
    if part.expected is None or part.unit is None:
        return "E_SCHEMA_INVALID"
    try:
        numbers = [shown_number(c, part.places, part.significant) for c in part.choices]
    except (TypeError, ValueError, ArithmeticError):
        return "E_CHOICE_FORMAT"
    ids = {c.id for c in part.choices}
    if len(part.choices) != 5 or len(ids) != 5 or part.answer not in ids:
        return "E_SCHEMA_INVALID"
    limits = [Fraction(part.margin), Fraction(part.min_abs_gap), Fraction(part.min_rel_gap)]
    if min(limits) < 0:
        return "E_NUMERIC_TOLERANCE"
    try:
        values = {c.id: normalized(number, c.unit, part.unit)
                  for c, number in zip(part.choices, numbers, strict=True)}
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
