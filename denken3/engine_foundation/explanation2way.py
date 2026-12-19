"""Validate post-submission, structured explanations. No input text enters errors.

This local gate detects missing, copied, ambiguous or malformed evidence; it
does not check an engineering result or a legal assertion. Those require the
independent upstream solver/source review. A successful gate is not approval
for a different use or evidence of improved learning. Never send this object
to a pre-submission question or score-only projection.
"""
from __future__ import annotations

import re
import unicodedata

VERSION = "explanation-2way/v1"
KINDS = ("calculation", "knowledge")
FAST = ("look", "steps", "shortcut", "conditions", "pitfalls")
_FORBIDDEN = ("微積分", "微分", "積分", "積和公式", "非負", "偶関数")
_PLACEHOLDERS = frozenset(("tbd", "todo", "none", "null", "未記入", "未確認", "省略",
                           "同上", "略", "なし", "n/a", "未作成", "該当なし", "dummy"))
_TAG = re.compile(r"<\s*(?:/?[a-zA-Z][a-zA-Z0-9:-]*(?:\s+[^<>]*?)?/?|![^<>]*)\s*>")
_NUMBER = re.compile(r"(?<![\w.])(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?")
_OPERATION = re.compile(r"[+×÷*/^√²³−–-]|(?:sqrt|sin|cos|tan)\s*\(")
_EQUAL = re.compile(r"=|≈|≒")


def _need(condition, code):
    if not condition:
        raise ValueError(code)


def _keys(obj, required, optional=()):
    return (type(obj) is dict and set(required) <= obj.keys()
            and obj.keys() <= set(required) | set(optional))


def _array(val, minimum, maximum, reason):
    _need(type(val) is list and minimum <= len(val) <= maximum, reason)
    return val


def _key(text):
    # Used only for prose copying/uniqueness, not to compare mathematical values.
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold()
                   if c.isalnum() or unicodedata.category(c).startswith("S"))


_PLACEHOLDER_KEYS = frozenset(_key(x) for x in _PLACEHOLDERS)


def _text(value):
    _need(type(value) is str and 1 <= len(value) <= 2048, "invalid-text")
    s = unicodedata.normalize("NFKC", value)
    _need(not any(unicodedata.category(c) in {"Cf", "Cs"}
                  or (unicodedata.category(c) == "Cc" and c not in "\t\n\r") for c in s),
          "invalid-control")
    key = _key(s)
    _need(any(c.isalnum() for c in key)
          and key not in _PLACEHOLDER_KEYS, "missing-explanation-text")
    _need(not _TAG.search(s), "plain-text-required")
    for word in _FORBIDDEN:
        _need(word not in key, "unexplained-advanced-term")
    return value


def _unique(strings, reason):
    _need(len({_key(s) for s in strings}) == len(strings), reason)


def _math(row):
    s = unicodedata.normalize("NFKC", row)
    portions = _EQUAL.split(s)
    # Chain equality is fine, but "=", "x=", "x==3" and sign-only tokens aren't equations.
    return (len(portions) >= 2 and
            all(any(c.isalnum() for c in p) for p in portions))


def _substitution(s):
    # Syntax witness only, not a numeric solver.  Ignore digits inside variable
    # names (R1, R2); do not invent a numeric trace from a symbolic equation.
    s = unicodedata.normalize("NFKC", s)
    return any(len(_NUMBER.findall(side)) >= 2 and _OPERATION.search(side)
               for side in _EQUAL.split(s))


def validate_explanation2way(value, *, expected_kind=None, correct_index=None):
    """Return the original validated object, otherwise raise ValueError(code).

    Always supply the independently known kind and current (zero-based) key
    when validating knowledge in context. Without them this checks the
    document internally only. An ordered choice index is never a proof of its
    statement's truth.
    """
    head = ("schema", "kind", "fast", "detailed")
    _need(_keys(value, head, ("choices", "select")), "invalid-explanation-shape")
    kind = value["kind"]
    _need(value["schema"] == VERSION and kind in KINDS, "unknown-schema-or-kind")
    _need(expected_kind is None or expected_kind == kind, "kind-mismatch")
    _need(correct_index is None or type(correct_index) is int and 0 <= correct_index <= 4,
          "invalid-answer-index")
    f, d = value["fast"], value["detailed"]
    _need(_keys(f, FAST) and _keys(d, ("intuition", "symbols", "steps")), "missing-tab-fields")
    fast_text = [_text(f[k]) for k in ("look", "shortcut", "conditions", "pitfalls")]
    fast_steps = [_text(t) for t in _array(f["steps"], 1, 5, "invalid-fast-steps")]
    _unique(fast_steps, "repeated-fast-step")
    intuition = _text(d["intuition"])
    symbols = _array(d["symbols"], int(kind == "calculation"), 32, "missing-symbol-glossary")
    for item in symbols:
        _need(_keys(item, ("symbol", "meaning")), "invalid-symbol-gloss")
        sig, gloss = _text(item["symbol"]), _text(item["meaning"])
        _need(_key(sig) != _key(gloss), "unexplained-symbol")
    _unique([item["symbol"] for item in symbols], "duplicate-symbol")
    detail_text, equations = [], []
    for step in _array(d["steps"], 2 if kind == "calculation" else 1, 40, "invalid-detailed-steps"):
        _need(_keys(step, ("text",), ("math",)), "invalid-detailed-step")
        detail_text.append(_text(step["text"]))
        if "math" in step:
            equations.append(_text(step["math"]))
    _unique(detail_text, "repeated-detailed-step")
    # Catch copy/paste even when the longer path merely nests or splits the
    # entire shortest route, with spacing, punctuation or width changed.
    dkeys = [_key(t) for t in [intuition, *detail_text]]
    skeys = [_key(t) for t in fast_steps]
    fj = "".join(skeys)
    dj = "".join(dkeys)
    _need(fj not in dj and not any(_key(t) in dkeys for t in (*fast_text, *fast_steps))
          and not all(len(t) >= 8 and t in dj for t in skeys),
          "duplicated-tabs")
    if kind == "calculation":
        _need("choices" not in value and "select" not in value, "unexpected-choice-judgments")
        _need(len(equations) >= 2 and all(_math(eq) for eq in equations), "intermediate-equations-required")
        _need(len({"".join(unicodedata.normalize("NFKC", eq).split()) for eq in equations})
              == len(equations), "repeated-equation")
        _need(any(_substitution(eq) for eq in equations), "numeric-substitution-required")
    else:
        choices = _array(value.get("choices"), 5, 5, "five-choice-judgments-required")
        _need(value.get("select") in ("true", "false"), "missing-selection-polarity")
        target = value["select"] == "true"
        selected, reasons = [], []
        for i, choice in enumerate(choices):
            _need(_keys(choice, ("index", "correct", "reason", "correction")), "invalid-choice-judgment")
            _need(type(choice["index"]) is int and choice["index"] == i, "choice-order-mismatch")
            _need(type(choice["correct"]) is bool, "invalid-choice-truth")
            reason = _text(choice["reason"])
            reasons.append(reason)
            if choice["correct"]:
                _need(choice["correction"] is None, "unexpected-correction")
            else:
                fix = _text(choice["correction"])
                _need(_key(reason) != _key(fix), "missing-corrected-statement")
            if choice["correct"] is target:
                selected.append(i)
        _need(len(selected) == 1 and (correct_index is None or selected == [correct_index]),
              "answer-key-mismatch")
        _unique(reasons, "repeated-choice-reason")
        # Two false alternatives can legitimately be fixed to the same
        # statement; their independently supplied *reasons* must differ.
    return value
