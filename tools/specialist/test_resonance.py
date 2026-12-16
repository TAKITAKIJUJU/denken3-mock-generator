import pytest
import sympy as s

from resonance import solve, hundredths_khz, Hold


def sample(**changes):
    data = dict(convention="rms:+jwt:a->b:0", R=["5", "Ω"], r=["3", "Ω"],
                U=["8", "V"], L=["20", "mH"], W=["5", "V"])
    return data | changes


def test_measurement_and_units():
    a = solve(sample())
    assert a == solve(sample(L=["0.02", "H"]))
    assert a.current_rms == 1 and a.winding_voltage == 3 + 4*s.I
    assert a.circuit["elements"][-1]["quantity"] is None
    assert s.simplify(2*s.pi*a.hz / 50 - 4) == 0
    assert solve(sample(R=["0", "Ω"], U=["3", "V"])).hz == a.hz
    assert solve(sample(r=["0", "Ω"], U=["5", "V"], W=["4", "V"])).hz == a.hz


@pytest.mark.parametrize("change,reason", [
    (dict(choices=[]), "FIELDS"), (dict(C=["1", "F"]), "FIELDS"),
    (dict(convention="peak:+jwt:a->b:0"), "REFERENCE"),
    (dict(L=["3", "F"]), "UNIT"), (dict(U=[True, "V"]), "INPUT"),
    (dict(R=["1e2", "Ω"]), "DECIMAL"), (dict(L=["0", "H"]), "PHYSICAL"),
    (dict(r=["-1", "Ω"]), "PHYSICAL"),
    (dict(R=["0", "Ω"], r=["0", "Ω"]), "SINGULAR"),
    (dict(W=["3", "V"]), "NO_POSITIVE_ROOT"),
    (dict(W=["2.99", "V"]), "NO_POSITIVE_ROOT")
])
def test_reject(change, reason):
    with pytest.raises(Hold, match=reason):
        solve(sample(**change))


def test_rounding():
    # Certified enclosure must not accept a bound touching the midpoint.
    pi_lo = s.Rational("3.1415926535897932384626433832795028841971")
    midpoint = 15*pi_lo
    with pytest.raises(Hold, match="ROUNDING_UNRESOLVED"):
        hundredths_khz(midpoint/s.pi)
    eps = s.Rational(1, 10**32)
    assert hundredths_khz((midpoint-eps)/s.pi) == "0.01"
    assert hundredths_khz((midpoint+eps)/s.pi) == "0.02"
