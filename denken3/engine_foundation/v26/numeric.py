"""No evaluation of model strings. All inputs are trusted, exact SymPy quantities."""
from random import Random
import sympy as sp


def exact(value):
    if not isinstance(value, (sp.Expr, int)) or isinstance(value, bool):
        raise ValueError("exact quantity required")
    x = sp.sympify(value)
    if x.has(sp.Float) or x.is_finite is not True or x.is_real is not True or x.free_symbols:
        raise ValueError("non-real or inexact quantity")
    return x


def display(value):
    # Decimal half-up on magnitude, two places. Never use binary floats for grading.
    x = exact(value)
    n = int(sp.floor(abs(x) * 100 + sp.Rational(1, 2)))
    return ("-" if x < 0 and n else "") + f"{n // 100}.{n % 100:02d}"


def nearest(value, labels):
    x = exact(value)
    nums = [sp.Rational(label) for label in labels]
    if len(nums) != 5 or len(set(nums)) != 5:
        raise ValueError("five distinct displayed values required")
    distances = [abs(x - n) for n in nums]
    winner = distances.index(min(distances))
    if not all(bool(distances[winner] < d) for i, d in enumerate(distances) if i != winner):
        raise ValueError("nearest tie")
    return winner


def check_chain(a, displayed_a, transform, b, labels, index):
    if display(a) != displayed_a or sp.simplify(exact(transform(exact(a))) - exact(b)) != 0:
        raise ValueError("chain mismatch")
    rounded_b = exact(transform(sp.Rational(displayed_a)))
    if (nearest(b, labels) != index or nearest(rounded_b, labels) != index
            or labels[index] != display(b)):
        raise ValueError("unstable rounded chain")


def numeric(value, alternatives, seed, *, position=None):
    labels = [display(x) for x in (value, *alternatives)]
    Random(seed).shuffle(labels)
    index = nearest(value, labels)
    if labels[index] != display(value):
        raise ValueError("display mismatch")
    if position is not None:
        labels[position], labels[index] = labels[index], labels[position]
        index = nearest(value, labels)
    return dict(choices=[dict(id=str(i + 1), text=t) for i, t in enumerate(labels)],
                answer_index=index)


def comparison(states, solve, independent, seed):
    """Compare two conditions, retaining one exact and one displayed pair."""
    left, right = states
    x, y = (exact(solve(state)) for state in (left, right))
    for arg, expected in ((left, x), (right, y)):
        if sp.simplify(exact(independent(arg)) - expected) != 0:
            raise ValueError("independent solution mismatch")
    pairs = [(x, y), (y, x), (x, x), (y, y), (y / 2, x / 2)]
    labels = [(display(u), display(v)) for u, v in pairs]
    if len(set(labels)) != 5:
        raise ValueError("pair display collision")
    correct = labels[0]
    Random(seed).shuffle(labels)
    return dict(choices=[dict(id=str(i + 1), text=f"（ア）{u}　（イ）{v}")
                         for i, (u, v) in enumerate(labels)], answer_index=labels.index(correct))
