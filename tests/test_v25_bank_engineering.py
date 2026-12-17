"""Learner notation must survive parsing/round-trip without solving author data."""
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from itertools import combinations

from hypothesis import given, settings, strategies as st
import pytest
import sympy as sp

from denken3.engine_foundation.bank_engineering import (
    format_choice, format_given, parse_choice, parse_given, too_close,
)

Q = sp.Rational


@pytest.mark.parametrize(("exact", "target", "display", "read"), [
    (Q("0.00332649"), "ic", "3.33 mA", Q(333, 100000)),
    (Q("0.0154091"), "iin", "15.4 mA", Q(154, 10000)),
    (Q("129.949"), "f0_hz", "130 Hz", 130),
    (Q("44.1176")+sp.I*Q("26.4706"), "z_ohm", "44.1 + j26.5 Ω", Q("44.1")+sp.I*Q("26.5")),
    (-3300-sp.I*470, "z_ohm", "-3.30 - j0.470 kΩ", -3300-sp.I*470),
    (sp.I*3300, "z_ohm", "0 + j3.30 kΩ", sp.I*3300),
    (Q("999.9"), "z_ohm", "1.00 kΩ", 1000),
    (Q("0.0009995"), "ic", "1.00 mA", Q("0.001")),
    (-Q("0.0000022"), "ib", "-2.20 µA", -Q("0.0000022")),
    (1, "pf", "1.00", 1),
    (-4, "gain", "-4.00", -4),
    (0, "iin", "0 A", 0),
    (Q("1.005"), "vout", "1.00 V", 1),    # exactly halfway, even lower
    (Q("1.015"), "vout", "1.02 V", Q("1.02")),  # exactly halfway, even upper
    (sp.sqrt(7)/sp.pi, "pf", "0.842", Q("0.842")),
])
def test_choice_examples(exact, target, display, read):
    assert format_choice(exact, target) == display
    assert parse_choice(display, target) == read


@pytest.mark.parametrize(("exact", "unit", "display"), [
    ("1/25000", "F", "40 µF"), ("13/20", "V", "650 mV"),
    ("1/3", "A", "1/3 A"), ("-1/3", "1", "-1/3"), (1000, "rad/s", "1000 rad/s"),
    ("1234567/10000000", "V", "123.4567 mV"), ("0", "W", "0 W"),
])
def test_givens_are_exact_not_three_digit_choices(exact, unit, display):
    assert format_given(exact, unit) == display
    assert parse_given(display, unit) == Q(exact)


@pytest.mark.parametrize(("left", "right", "target", "result"), [
    ("3.33 mA", "0.003330 A", "ic", True), ("3.33 mA", "3.28 mA", "ic", True),
    ("0.98 A", "1.00 A", "ic", True), ("0.979 A", "1.00 A", "ic", False),
    ("0 A", "1.00 pA", "ic", False), ("0 A", "0 mA", "ic", True),
    ("10.0 + j1.00 Ω", "10.0 - j1.00 Ω", "z_ohm", False),
    ("1.00 + j0.00100 kΩ", "1000 - j1.00 Ω", "z_ohm", True),
    ("-2.00", "2.00", "gain", False),
])
def test_close_in_real_physical_units(left, right, target, result):
    assert too_close(left, right, target) is result
    assert too_close(right, left, target) is result


@pytest.mark.parametrize(("text", "target"), [
    ("3.33 mV", "ic"), ("3.33", "ic"), ("3.33 A", "gain"), ("1.00 1", "pf"),
    ("NaN A", "ic"), ("0.00333+0j A", "ic"), ("1.00 + j2.00 A", "ic"),
    ("3.33 m A", "ic"), ("3.33 KA", "ic"), ("1.00e3 Ω", "z_ohm"),
    ("3.33 mA trailing", "ic"), ("1/2 A", "ic"),
])
def test_choice_parser_fails_closed(text, target):
    with pytest.raises(ValueError):
        parse_choice(text, target)


def test_no_binary_approximation_or_arbitrary_text():
    for val in (0.001, sp.Float("0.001"), sp.oo, sp.nan, "sqrt(9)", sp.Symbol("x")):
        with pytest.raises(ValueError):
            format_choice(val, "ic")
    with pytest.raises(ValueError):
        format_choice(1+sp.I, "pf")
    with pytest.raises(ValueError):
        parse_given("10 kΩ", "V")
    with pytest.raises(ValueError):
        parse_given("0.5 + j0.1 V", "V")
    assert parse_choice("1.00 μA", "ib") == parse_choice("1.00 µA", "ib")


@settings(max_examples=110, deadline=None)
@given(st.integers(-9999999, 9999999), st.integers(-10, 10))
def test_rational_choice_roundtrip_against_decimal(n, exponent):
    x = n*sp.Integer(10)**exponent
    with localcontext() as ctx:
        ctx.prec = 80
        d = Decimal(n).scaleb(exponent)
        approx = (d.quantize(Decimal(1).scaleb(d.adjusted()-2), rounding=ROUND_HALF_EVEN)
                  if n else Decimal(0))
    expected = Q(str(approx))
    for target in ("ic", "i_rms_a"):
        a = format_choice(x, target)
        assert parse_choice(a, target) == expected
        assert format_choice(expected, target) == a


@settings(max_examples=80, deadline=None)
@given(st.integers(-100000, 100000), st.integers(1, 100000),
       st.sampled_from(["Ω", "V", "F", "H", "rad/s", "1"]))
def test_input_roundtrips_exact_rationals(n, denominator, unit):
    x = Q(n, denominator)
    assert parse_given(format_given(x, unit), unit) == x


@settings(max_examples=80, deadline=None)
@given(st.integers(101, 998), st.integers(-9, 6), st.sampled_from(("ib", "z_ohm")))
def test_all_five_choice_pairs_guarded_even_if_distractors_collide(n, exponent, target):
    scale = sp.Integer(10)**exponent
    raw = [v*scale for v in (10*n, 2*n, n, n+Q(1, 8), 6*n)]
    if target == "z_ohm":
        raw = [v+scale*sp.I for v in raw]
    printed = [format_choice(x, target) for x in raw]
    collisions = [(i, j) for i, j in combinations(range(5), 2)
                  if too_close(printed[i], printed[j], target)]
    assert collisions == [(2, 3)]  # not the key and not a string-only comparison
