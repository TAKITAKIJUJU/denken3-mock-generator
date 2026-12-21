"""Pure CPU, fail-closed NB08A gate for explicitly witnessed scalar problems.

The trusted argument must be assembled independently of the model from a pinned
row and vetted solution/misconception plans. The model supplies numeric claims
only. Public APIs never require prior output, use a network or execute an
expression as code. This is not a general Japanese editor or physics solver.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from difflib import SequenceMatcher
from fractions import Fraction
import re
import unicodedata
from typing import Any


class _Hold(ValueError):
    pass


def _need(condition: bool, code: str) -> None:
    if not condition:
        raise _Hold(code)


def _fields(obj: Any, expected: set[str], error: str) -> None:
    _need(isinstance(obj, Mapping) and set(obj) == expected, error)


def _text(obj: Any, limit: int = 2400) -> str:
    _need(isinstance(obj, str) and 0 < len(obj.strip()) <= limit and "\0" not in obj, "WITNESS_TEXT")
    return obj


def _texts(obj: Any) -> list[str]:
    _need(isinstance(obj, list) and 0 < len(obj) <= 16, "WITNESS_TEXT")
    return [_text(x) for x in obj]


def _nfkc(s: str) -> str:
    return unicodedata.normalize("NFKC", s).replace("−", "-").replace("–", "-")


def _normalized(s: str) -> str:
    return " ".join(_nfkc(s).split())


def _compact(s: str) -> str:
    return "".join(c for c in _nfkc(s).casefold() if c.isalnum())


def _similar(a: str, b: str) -> bool:
    a, b = _compact(a), _compact(b)
    if not a or not b:
        return a == b
    return a == b or (min(len(a), len(b)) >= 12 and
                       SequenceMatcher(None, a, b, autojunk=False).ratio() >= .90)


_ID = re.compile(r"[a-z][a-zA-Z0-9_.-]{0,63}\Z")
_NUM = r"[+-]?(?:(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[0-9]+/[0-9]+)"
_NUM_RE = re.compile(_NUM + r"\Z")


def _name(s: Any, code: str = "WITNESS_ID") -> str:
    _need(isinstance(s, str) and _ID.fullmatch(s) is not None, code)
    return s


def _numeric_text(s: str) -> str:
    return re.sub(r"\s*[×*]\s*10\s*\^\s*", "e", _nfkc(s).strip())


def _parse_value(s: Any, code: str) -> Fraction:
    _need(isinstance(s, str) and len(s) <= 96, code)
    s = _numeric_text(s)
    _need(_NUM_RE.fullmatch(s) is not None, code)
    if "e" in s.lower():
        _need(abs(int(s.lower().split("e", 1)[1])) <= 80, code)
    try:
        return Fraction(s)
    except ValueError:
        raise _Hold(code) from None
    except ZeroDivisionError:
        raise _Hold(code) from None


# SI base dimensions: mass, length, time, current, temperature, angle.
_Dim = tuple[int, int, int, int, int, int]
_ZERO: _Dim = (0, 0, 0, 0, 0, 0)
_UNITS: dict[str, tuple[Fraction, _Dim]] = {
    "1": (Fraction(1), _ZERO),
    "%": (Fraction(1, 100), _ZERO),
    "g": (Fraction(1, 1000), (1, 0, 0, 0, 0, 0)),
    "m": (Fraction(1), (0, 1, 0, 0, 0, 0)),
    "s": (Fraction(1), (0, 0, 1, 0, 0, 0)),
    "min": (Fraction(60), (0, 0, 1, 0, 0, 0)),
    "h": (Fraction(3600), (0, 0, 1, 0, 0, 0)),
    "A": (Fraction(1), (0, 0, 0, 1, 0, 0)),
    "K": (Fraction(1), (0, 0, 0, 0, 1, 0)),
    "rad": (Fraction(1), (0, 0, 0, 0, 0, 1)),
    "Hz": (Fraction(1), (0, 0, -1, 0, 0, 0)),
    "N": (Fraction(1), (1, 1, -2, 0, 0, 0)),
    "Pa": (Fraction(1), (1, -1, -2, 0, 0, 0)),
    "J": (Fraction(1), (1, 2, -2, 0, 0, 0)),
    "Wh": (Fraction(3600), (1, 2, -2, 0, 0, 0)),
    "W": (Fraction(1), (1, 2, -3, 0, 0, 0)),
    "C": (Fraction(1), (0, 0, 1, 1, 0, 0)),
    "V": (Fraction(1), (1, 2, -3, -1, 0, 0)),
    "Ω": (Fraction(1), (1, 2, -3, -2, 0, 0)),
    "F": (Fraction(1), (-1, -2, 4, 2, 0, 0)),
    "H": (Fraction(1), (1, 2, -2, -2, 0, 0)),
    "S": (Fraction(1), (-1, -2, 3, 2, 0, 0)),
    "T": (Fraction(1), (1, 0, -2, -1, 0, 0)),
    "Wb": (Fraction(1), (1, 2, -2, -1, 0, 0)),
}
_PREFIX = {"G": 9, "M": 6, "k": 3, "c": -2, "m": -3, "u": -6, "μ": -6, "n": -9, "p": -12}
_NO_PREFIX = {"1", "%", "min", "h", "rad"}
_SUPER = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
_TERM = re.compile(r"(1|%|[A-Za-zμΩ]{1,6})(?:\^([+-]?[1-9][0-9]?))?\Z")


def _superscripts(s: str) -> str:
    return re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+", lambda m: "^" + m[0].translate(_SUPER), s)


def _unit_text(s: Any) -> str:
    _need(isinstance(s, str) and 0 < len(s.strip()) <= 48, "UNIT_UNSUPPORTED")
    s = _nfkc(_superscripts(s)).strip().replace("·", "*").replace("⋅", "*").replace("×", "*")
    s = re.sub(r"\s*([*/^])\s*", r"\1", s)
    return re.sub(r"\s+", "*", s)


def _parse_unit(s: Any) -> tuple[Fraction, _Dim]:
    # Only a flat numerator and optional flat denominator are supported.
    pieces = _unit_text(s).split("/")
    _need(1 <= len(pieces) <= 2, "UNIT_UNSUPPORTED")
    factor, dims = Fraction(1), [0] * len(_ZERO)
    for sign, piece in zip((1, -1), pieces):
        for part in piece.split("*"):
            match = _TERM.fullmatch(part)
            _need(match is not None, "UNIT_UNSUPPORTED")
            token = match[1]
            if token in _UNITS:
                scale, dim = _UNITS[token]
            else:
                _need(token[0] in _PREFIX and token[1:] in _UNITS and token[1:] not in _NO_PREFIX, "UNIT_UNSUPPORTED")
                scale, dim = _UNITS[token[1:]]
                scale *= Fraction(10) ** _PREFIX[token[0]]
            power = sign * (int(match[2]) if match[2] is not None else 1)
            _need(abs(power) <= 8, "UNIT_EXPONENT")
            factor *= scale ** power
            dims = [x + power * y for x, y in zip(dims, dim)]
    return factor, tuple(dims)


@dataclass(frozen=True)
class _Quantity:
    si: Fraction
    dims: _Dim
    text: str

    def in_unit(self, unit: str) -> Fraction:
        scale, dims = _parse_unit(unit)
        _need(dims == self.dims, "UNIT_DIMENSION")
        return self.si / scale


def _hnum(number: Fraction, unit: str) -> str:
    """Use readable decimals when exact; preserve a fraction otherwise."""
    shown = str(number)
    if number.denominator != 1:
        for places in range(1, 13):
            integer = abs(number) * 10 ** places
            if integer.denominator == 1:
                text = str(integer.numerator).zfill(places + 1)
                shown = ("-" if number < 0 else "") + text[:-places] + "." + text[-places:]
                break
    return shown if unit == "1" else f"{shown} {unit}"


def _quantity(value: Any, unit: Any, code: str = "NUMERIC_WITNESS") -> _Quantity:
    n = _parse_value(value, code)
    scale, dim = _parse_unit(unit)
    return _Quantity(n * scale, dim, _hnum(n, unit))


def _cap(n: Fraction, dim: _Dim) -> None:
    _need(n.numerator.bit_length() <= 2048 and n.denominator.bit_length() <= 2048 and
          all(abs(d) <= 64 for d in dim), "EXPR_LIMIT")


_OP = {"add": (2, "+"), "sub": (2, "−"), "mul": (2, "×"), "div": (2, "÷"),
       "pow": (2, "^"), "neg": (1, "−"), "abs": (1, "|·|")}


def _eval(expr: Any, names: Mapping[str, _Quantity], fps: Mapping[str, Any], depth: int = 0,
          budget: list[int] | None = None) -> tuple[_Quantity, Any]:
    if budget is None:
        budget = [96]
    budget[0] -= 1
    _need(depth <= 12 and budget[0] >= 0, "EXPR_LIMIT")
    if isinstance(expr, str):
        _need(expr in names, "UNBOUND_OPERAND")
        return names[expr], fps[expr]
    _need(isinstance(expr, list) and bool(expr) and isinstance(expr[0], str) and
          expr[0] in _OP, "EXPR_SYNTAX")
    op = expr[0]
    arity, symbol = _OP[op]
    _need(len(expr) == arity + 1, "EXPR_ARITY")
    values = [_eval(v, names, fps, depth + 1, budget) for v in expr[1:]]
    a, da, ta = values[0][0].si, values[0][0].dims, values[0][0].text
    fp = [item[1] for item in values]
    if arity == 1:
        result = -a if op == "neg" else abs(a)
        _cap(result, da)
        return _Quantity(result, da, f"−({ta})" if op == "neg" else f"|{ta}|"), (op, fp[0])
    b, db, tb = values[1][0].si, values[1][0].dims, values[1][0].text
    if op in {"add", "sub"}:
        _need(da == db, "UNIT_DIMENSION")
        result = a + b if op == "add" else a - b
        dims = da
    elif op == "mul":
        result, dims = a * b, tuple(x + y for x, y in zip(da, db))
    elif op == "div":
        _need(b != 0, "ZERO_DIVISION")
        result, dims = a / b, tuple(x - y for x, y in zip(da, db))
    else:
        _need(db == _ZERO and b.denominator == 1 and -8 <= b <= 8, "POWER_DOMAIN")
        _need(a != 0 or b > 0, "POWER_DOMAIN")
        result, dims = a ** int(b), tuple(x * int(b) for x in da)
    _cap(result, dims)
    if op in {"add", "mul"}:
        fp = [term for branch in fp for term in (branch[1:] if branch[0] == op else (branch,))]
        fp.sort(key=repr)
    operation = (op, *fp)
    # Adding zero or multiplying/dividing by dimensionless one is not a
    # different pedagogical route. Collapse these in the copy fingerprint.
    if (op in {"add", "sub"} and b == 0) or (op in {"mul", "div", "pow"} and b == 1 and db == _ZERO):
        operation = values[0][1]
    if (op == "add" and a == 0) or (op == "mul" and a == 1 and da == _ZERO):
        operation = values[1][1]
    return _Quantity(result, dims, f"({ta}) {symbol} ({tb})"), operation


def _choice(s: Any, common_unit: Any) -> _Quantity:
    s = _numeric_text(_superscripts(_text(s, 160)))
    # Prefer fraction notation over interpreting its denominator as a unit.
    match = re.fullmatch(rf"([+-]?[0-9]+/[0-9]+|{_NUM})\s*(.*)", s)
    _need(match is not None, "CHOICE_NONSCALAR")
    suffix = match[2].strip()
    if suffix.startswith("[") and suffix.endswith("]"):
        suffix = suffix[1:-1].strip()
    if not suffix:
        _need(common_unit is not None, "CHOICE_UNIT_UNGROUNDED")
        suffix = common_unit
    return _quantity(match[1], suffix, "CHOICE_NONSCALAR")


def _significant(value: Fraction, digits: int = 3) -> Fraction:
    """Exact ties-to-even projection; does not search for a compatible bin."""
    if value == 0:
        return value
    z = abs(value)
    e = len(str(z.numerator)) - len(str(z.denominator))
    if z < Fraction(10) ** e:
        e -= 1
    _need(abs(e) <= 55, "CHOICE_ROUNDING_RANGE")
    # Fraction round delegates exact quotient/remainder ties-to-even.
    step = Fraction(10) ** (e - digits + 1)
    return round(value / step) * step


def _choice_si(q: _Quantity, mode: str, basis_unit: str) -> Fraction:
    if mode == "exact":
        return q.si
    _need(mode == "engineering_3sig", "CHOICE_PROJECTION")
    factor, _ = _parse_unit(basis_unit)
    return _significant(q.in_unit(basis_unit)) * factor


def _claim(claim: Mapping, q: _Quantity, unit: str, code: str) -> None:
    # The declared step output notation is part of the verified display.
    _need(_unit_text(claim["unit"]) == _unit_text(unit), code + "_UNIT")
    _need(_parse_value(claim["value"], code + "_NUMBER") == q.in_unit(unit), code + "_VALUE")


def _references(expr: Any, depth: int = 0) -> set[str]:
    if isinstance(expr, str):
        return {expr}
    if not isinstance(expr, list) or depth > 12:
        return set()
    return set().union(*(_references(x, depth + 1) for x in expr[1:]))


def _route(route: Any, claims: Any, inputs: Mapping[str, _Quantity],
           base_fps: Mapping[str, Any], minimum: int) -> tuple[list[str], _Quantity, list]:
    _need(isinstance(route, list) and minimum <= len(route) <= 12, "WITNESS_ROUTE")
    _need(isinstance(claims, list) and len(claims) == len(route), "STEP_COUNT")
    names, fps = dict(inputs), dict(base_fps)
    lines, traces = [], []
    dependencies = {}
    last = None
    for step, claim in zip(route, claims):
        _fields(step, {"id", "label", "expr", "unit"}, "WITNESS_STEP")
        key = _name(step["id"])
        _need(key not in names, "STEP_ID_REUSED")
        _fields(claim, {"id", "value", "unit"}, "STEP_SHAPE")
        _need(claim["id"] == key, "STEP_ID")
        q, fp = _eval(step["expr"], names, fps)
        unit = _text(step["unit"], 48)
        value = q.in_unit(unit)
        _claim(claim, q, unit, "STEP")
        label = _text(step["label"], 140)
        output = _hnum(value, unit)
        lines.append(f"{label}：{q.text} = {output}")
        names[key] = _Quantity(q.si, q.dims, output)
        if isinstance(step["expr"], str):
            # An actual unit conversion can be a meaningful pedagogical step.
            previous_unit = q.text.split(" ", 1)[1] if " " in q.text else "1"
            if _unit_text(previous_unit) != _unit_text(unit):
                fp = ("convert", _unit_text(previous_unit), _unit_text(unit), fp)
        fps[key] = fp
        traces.append(fp)
        dependencies[key] = _references(step["expr"]) & dependencies.keys()
        last = q
    ancestry, pending = {key}, [key]
    while pending:
        for dependency in dependencies[pending.pop()] - ancestry:
            ancestry.add(dependency)
            pending.append(dependency)
    _need(ancestry == set(dependencies), "UNUSED_ROUTE_STEP")
    return lines, last, traces


def _verify(candidate: Any, witness: Any) -> dict[str, Any]:
    _need(isinstance(witness, Mapping), "NO_INDEPENDENT_WITNESS")
    _need(witness.get("kind") == "calculation", "UNSUPPORTED_WITNESS_KIND")
    if isinstance(candidate, Mapping) and "editorial" in candidate:
        raise _Hold("EDITORIAL_REVIEW_REQUIRED")
    if not isinstance(candidate, Mapping) or set(candidate) not in (
        {"claims", "distractors"}, {"claims", "distractors", "draft"}
    ):
        raise _Hold("CLAIM_SCHEMA")
    input_data = witness.get("quantities")
    _need(isinstance(input_data, Mapping) and 0 < len(input_data) <= 32, "WITNESS_QUANTITIES")
    inputs = {}
    for key, v in input_data.items():
        _name(key)
        _fields(v, {"value", "unit"}, "WITNESS_QUANTITY")
        inputs[key] = _quantity(v["value"], v["unit"])
    # Use physical values as atomic fingerprints: aliases on equal values are
    # not enough to disguise the same operation route.
    base_fps = {key: ("input", q.si, q.dims) for key, q in inputs.items()}
    _need("reference_unit" in witness, "WITNESS_REFERENCE")
    source_unit, reference_value = witness["reference_unit"], witness.get("reference_value")
    reference_unit = "1" if source_unit in (None, "") else source_unit
    ref = _quantity(reference_value, reference_unit, "WITNESS_REFERENCE")
    actual_choices = witness.get("choices")
    correct = witness.get("answer_index")
    _need(isinstance(actual_choices, list) and len(actual_choices) == 5 and
          type(correct) is int and 0 <= correct < 5, "WITNESS_CHOICES")
    common_unit = witness.get("choice_common_unit", "1" if reference_unit == "1" else None)
    mode = witness.get("choice_projection", "exact")
    _need(mode in ("exact", "engineering_3sig"), "CHOICE_PROJECTION")
    if common_unit is not None:
        _need(_parse_unit(common_unit)[1] == ref.dims, "CHOICE_COMMON_UNIT")
    choices = [_choice(v, common_unit) for v in actual_choices]
    _need(all(x.dims == ref.dims for x in choices), "CHOICE_DIMENSION")
    _need(len({x.si for x in choices}) == len(choices), "CHOICES_NOT_UNIQUE")
    _need(choices[correct].si == _choice_si(ref, mode, reference_unit), "FROZEN_KEY_VALUE")
    plans = witness.get("routes")
    claims = candidate["claims"]
    _fields(plans, {"beginner", "exam"}, "WITNESS_ROUTES")
    _fields(claims, {"beginner", "exam"}, "CLAIM_ROUTES")
    a, a_end, trace_a = _route(plans["beginner"], claims["beginner"], inputs, base_fps, 2)
    b, b_end, trace_b = _route(plans["exam"], claims["exam"], inputs, base_fps, 1)
    _need(a_end.dims == b_end.dims == ref.dims and a_end.si == b_end.si == ref.si, "ROUTE_TARGET")
    _need(len(b) <= len(a), "EXAM_ROUTE_NOT_SHORTER")
    # Text/IDs are not evidence of distinguishable routes. Ignore grouping via
    # step aliases and operand order of commutative arithmetic. A compressed
    # valid route may share its final expression, but fewer meaningful stages.
    _need(len(set(trace_a)) == len(trace_a) and len(set(trace_b)) == len(trace_b), "REPEATED_OPERATION")
    _need(set(trace_a) != set(trace_b), "TAB_SEMANTIC_COPY")
    prose = witness.get("prose")
    _fields(prose, {"why_this_rule", "unit_and_sign_pitfalls", "first_look", "verification",
                    "related_formulas"}, "WITNESS_PROSE")
    why, look, verify = (_text(prose[k]) for k in ("why_this_rule", "first_look", "verification"))
    _need(not _similar(why, look), "TAB_INTRO_COPY")

    plans = witness.get("options")
    claims = candidate["distractors"]
    _need(isinstance(plans, list) and len(plans) == 5, "WITNESS_DISTRACTORS")
    _need(isinstance(claims, list) and len(claims) == 5, "DISTRACTOR_COUNT")
    reasons, misconceptions, options = [], set(), []
    for i, (option, claim) in enumerate(zip(plans, claims)):
        _fields(option, {"index", "misconception", "expr", "reason", "correction"}, "WITNESS_DISTRACTOR")
        _fields(claim, {"index", "misconception", "value", "unit"}, "DISTRACTOR_SHAPE")
        _need(type(option["index"]) is int and option["index"] == i and type(claim["index"]) is int and
              claim["index"] == i, "DISTRACTOR_INDEX")
        good = i == correct
        reason = _text(option["reason"])
        _need(not any(_similar(reason, prior) for prior in reasons), "DISTRACTOR_REUSED_REASON")
        reasons.append(reason)
        _need(claim["misconception"] == option["misconception"], "DISTRACTOR_RULE")
        if good:
            _need(option["misconception"] is None and option["expr"] is None and option["correction"] is None,
                  "WITNESS_CORRECT_OPTION")
            q, correction = ref, None
        else:
            code = _name(option["misconception"], "DISTRACTOR_RULE")
            _need(code not in misconceptions, "DISTRACTOR_REUSED_RULE")
            misconceptions.add(code)
            q, _ = _eval(option["expr"], inputs, base_fps)
            correction = _text(option["correction"])
        _need(q.dims == choices[i].dims and _choice_si(q, mode, reference_unit) == choices[i].si, "DISTRACTOR_REPRODUCTION")
        _claim(claim, q, reference_unit, "DISTRACTOR")
        rendered = _hnum(q.in_unit(reference_unit), reference_unit)
        opts_reason = f"{reason}（{rendered}）" if good else f"{reason}：{q.text} = {rendered}"
        if mode == "engineering_3sig":
            opts_reason += f"（表示：{actual_choices[i]}）"
        options.append({"index": i, "is_correct": good, "reason": opts_reason, "correction": correction})

    out = {
        "tab_a_beginner": {"why_this_rule": why, "steps": a,
                           "unit_and_sign_pitfalls": _texts(prose["unit_and_sign_pitfalls"])},
        "tab_b_exam": {"first_look": look, "fast_steps": b, "verification": verify,
                       "choice_explanations": options},
        "related_formulas": _texts(prose["related_formulas"]),
        "quality_checks": {"natural_japanese": True, "no_skipped_steps": True},
        "source_answer_index": correct, "source_answer_choice": actual_choices[correct],
        "reference_result": reference_value, "reported_unit": source_unit if source_unit else None,
    }
    # Never pass through unchecked model prose or trust invisible sidecars
    # whose purported proof differs from what the learner would see.
    if "draft" in candidate:
        _need(candidate["draft"] == out, "UNBOUND_DRAFT_TEXT")
    return out


def verify_candidate(candidate: Any, trusted: Any) -> dict[str, Any]:
    """Return a legacy compatible output only for supported witnessed claims.

    See the synthetic tests for the data contract. Units/values are exact;
    only an explicit pin enables engineering 3sf for choice projection.
    Complex, affine, symbolic, knowledge/law
    or diagram-dependent claims intentionally HOLD absent another validated
    independent gate. Error codes contain no input excerpts.
    """
    try:
        out = _verify(candidate, trusted)
    except _Hold as error:
        return {"status": "HOLD", "ok": False, "errors": [str(error)], "normalized": None}
    return {"status": "PASSED", "ok": True, "errors": [], "normalized": out}
