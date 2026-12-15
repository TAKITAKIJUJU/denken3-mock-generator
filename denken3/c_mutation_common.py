"""Small shared primitives for offline C mutators; no release policy."""
from fractions import Fraction
from hashlib import sha256
import time

from .models import canonical


def rounded(value, places=1):
    """Return nearest fixed-point decimal, or None on a half-step."""
    if type(places) is not int or not 0 <= places <= 6:
        raise ValueError("precision")
    val = Fraction(value) * 10**places
    q, rem = divmod(abs(val.numerator), val.denominator)
    if 2 * rem == val.denominator:
        return None
    q += 2 * rem > val.denominator
    sign = "-" if val < 0 and q else ""
    if not places:
        return f"{sign}{q}"
    d = 10**places
    return f"{sign}{q // d}.{q % d:0{places}d}"


def scalar_choices(values, reasons, unit, token, *, places=1):
    """Simple numeric five-choice display with exact collision rejection and monotone order."""
    if len(values) != 5 or len(reasons) != 5:
        raise ValueError("choices")
    labels = [rounded(v, places) for v in values]
    if None in labels or len(set(labels)) != 5:
        return None
    order = sorted(range(5), key=lambda i: Fraction(labels[i]), reverse=bool(token[0] & 1))
    return {"choices": [dict(id=f"c{j}", text=f"{labels[i]} {unit}", math="", cells=[])
                        for j, i in enumerate(order, 1)],
            "correct": order.index(0)+1, "rationales": [reasons[i] for i in order]}


def bounded_search(family, mutation, normalized, seed, max_attempts, deadline, draw, render):
    """Shared deterministic exploration. draw returns valid parameters or None."""
    attempts = physical = 0
    def hold(reason):
        return dict(hold=reason, attempts=attempts, physical=physical)
    if (type(seed) is not int or not 0 <= seed < 2**63 or
            type(max_attempts) is not int or not 0 <= max_attempts <= 1000):
        return hold("invalid-input")
    for n in range(max_attempts):
        if time.monotonic() >= deadline:
            return hold("deadline")
        attempts += 1
        token = sha256(canonical([family, mutation, normalized, seed, n])).digest()
        candidate = draw(normalized, mutation, token)
        if candidate is None:
            continue
        physical += 1
        result = render(candidate, mutation, token)
        if time.monotonic() >= deadline:
            return hold("deadline")
        if result is not None:
            return dict(result, attempts=attempts, physical=physical)
    return hold("search-exhausted" if physical else "physical-exhausted")
