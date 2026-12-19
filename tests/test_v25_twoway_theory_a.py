"""Synthetic only; compare every explanation family against its separate oracle."""
import pytest
import sympy as s

from denken3.engine_foundation import full_families as fam
from denken3.engine_foundation.explanation2way import validate_explanation2way
from denken3.engine_foundation.practical_working import T
from denken3.engine_foundation.twoway_calculation import Lesson
from denken3.engine_foundation.twoway_theory_a import KINDS, plan


GOLDENS = {
    "cap_dielectric_voltage": (
        (2, 8, 1, 3, 180), s.Rational(720, 7), "a1 = 1 ÷ 2 = 0.500 mm", "V1 = 180 × r ≈ 103 V",
    ),
    "cap_series_parallel_v": (
        (2, 3, 5, 24), s.Rational(24, 5), "Cp = 3 + 5 = 8.00 µF", "Vp = Q ÷ Cp = 4.80 V",
    ),
    "flux_ramp_emf": (
        (80, 6, 16), s.Integer(30), "Ψ = 80 × 6 = 480 mWb", "e = Ψ ÷ 16 = 30.0 V",
    ),
    "motional_emf": (
        (240, 25, 8), s.Rational(12, 25), "ℓm = 25 ÷ 100 = 0.250 m", "e = El × ℓm = 480 mV",
    ),
    "solenoid_inductance": (
        (20, 4, 500, 200), s.pi * s.Rational(2, 125), "Am = 4 ÷ 10000 = 0.000400 m²", "L = 200² ÷ Rm ≈ 0.0503 H",
    ),
    "series_aiding_inductance": (
        (4, 16, 50), s.Rational(7, 250), "M = k × √(4 × 16) = 4.00 mH", "L = Lsum + 2 × M = 28.0 mH",
    ),
    "magnetic_circuit_current": (
        (20, 500, 1, 200, 400), 7 / s.pi, "B = 400 ÷ 1000 = 0.400 T", "I = (Fc + Fg) ÷ 200 ≈ 2.23 A",
    ),
    "coulomb_equilibrium_dist": (
        (2, 3, 20), s.Rational(1, 20), "k = √(18 ÷ 2) = 3.00", "x = 20 ÷ u = 5.00 cm",
    ),
}


def calc(kind, data):
    lesson, z, scale = plan(kind, list(map(T, data)), Lesson)
    key, method = fam._reference(kind, data)
    assert method
    assert s.simplify(z.value * scale - key) == 0
    return validate_explanation2way(lesson.finish(z, scale, key, fam.SPEC[kind][1]), expected_kind="calculation")


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_exact_goldens_and_independent_model(kind):
    data, key, step, final = GOLDENS[kind]
    oracle, _ = fam._reference(kind, data)
    assert s.simplify(key - oracle) == 0
    doc = calc(kind, data)
    detail = [row["math"] for row in doc["detailed"]["steps"]]
    assert step in detail
    assert detail[-1] == final
    assert all(row["text"] not in doc["fast"]["steps"] for row in doc["detailed"]["steps"])


@pytest.mark.parametrize("kind", sorted(KINDS))
@pytest.mark.parametrize("side", [0, -1])
def test_each_independent_oracle_at_original_generator_bounds(kind, side):
    calc(kind, tuple(opts[side] for opts in fam.SPEC[kind][2]))


@pytest.mark.parametrize("kind,data", [
    ("cap_dielectric_voltage", (2, 2, 1, 1, 180)),
    ("magnetic_circuit_current", (20, 200, 1, 200, 400)),  # Equal individual magnetic burdens.
    ("series_aiding_inductance", (4, 16, 0)),  # No magnetic coupling.
    ("series_aiding_inductance", (4, 16, 100)),  # Perfect coupling.
    ("coulomb_equilibrium_dist", (2, 1, 20)),  # Both positive charges equal.
])
def test_legal_symmetries_preserve_exact_physics(kind, data):
    calc(kind, data)


@pytest.mark.parametrize("kind,data", [
    ("cap_dielectric_voltage", (0, 3, 1, 2, 120)),
    ("cap_series_parallel_v", (2, 3, 5)),
    ("flux_ramp_emf", (s.Rational(1, 2), 2, 16)),
    ("flux_ramp_emf", (120, 2, 0)),
    ("motional_emf", (120, 25, -8)),
    ("solenoid_inductance", (0, 5, 400, 200)),
    ("series_aiding_inductance", (4, 16, 101)),
    ("magnetic_circuit_current", (25, 500, 1, 0, 400)),
    ("coulomb_equilibrium_dist", (2, 0, 20)),
])
def test_invalid_inputs_hold_without_rendering(kind, data):
    with pytest.raises(ValueError, match=r"^HOLD:2WAY_PARAMETERS$"):
        plan(kind, list(map(T, data)), Lesson)
