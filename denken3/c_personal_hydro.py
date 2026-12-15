"""Resolve the hydro compound-choice advisory, not an admission or a rights check.

Scope: the two previously reviewed table forms only. First solve the blind
projection; then bind each opened explanation and each alternative to that
solution. A change in wording or in units needs review, never a silent waiver.
"""
from fractions import Fraction as F
from hashlib import sha256
import re

from .c_mutation_engine import verify_visible
from .models import canonical


# Pins of reviewed sentence skeletons (ASCII decimal literals replaced by '#').
# Digits are *not* trusted: their positions, units, operators and every operand
# are checked below. No private text, answer positions or production IDs here.
_PINS = {
    "head": "5d7e5b5808db9dec1b595dd105b974db2b6b2eaeb98fe767c6d584c5df375297",
    "inverse": "f2b087198b450f56e45a30960b730a136acacdf1ce5c074f93b52853908884d0",
    "MW": "46db327e12172fcdef9cc3a37b09a915465ac265e8d5912a702862321f2ee015",
    "kW": "206dc5e09c53c41c8005d9c604aa240ce740556341c34faf2e445dc29edc3655",
    "devices": "1e2c1575fe026c25ff09066bbc083f4bb8e4cb26459a8e4916d6c8b11c0841ec",
    "inputMW": "96026913efc80f621bf8f77ad9929197c6c8be8bf41c822a70497e1151f9d36d",
    "outputMW": "a2c59ef09a754057bfc6102cfd951ebdd4cf9cf9fe6b5f73a82e634ba0707e2a",
    "inputkW": "84aba7479c3539b64d465fb0fc8887e2d8bc0c396b461d590e154e1c34b87285",
    "outputkW": "754b1e4155113aacaff690a4b987990a2e9ec605b0af61280235859edfa36bcb",
    "duration": "4dc475b701336a82f38d8127bbac0452ec6e6ec9a36e78d3dd710b52360f9739",
    "balance": "6b9a70f92e9a283de90d5344a095824c559e59c20b2aef92532a07f13c56af10",
    "valid": "26b7c7c8a7d1b9191141da568a72ec9f88a2d9730981bc9087fd314dea9524c0",
    "ignore": "8400b05c22f370f02b289ccfaab64b3a60cd181fa3125ab76cc9c9478bed4247",
    "sign": "3323da47e7f5d7413395a668fd446423ad6b36f963d575447edf1fa62102242d",
    "machine": "445aa10f8b6563c92da9c80ce0e95b8e816828726870de8a927504fee7075c76",
    "omit-up": "34834e7359ba66082e31f5a2826c2c2e319a4241ca8fca11a3af44744e9cfadb",
    "omit-down": "8e4d070c18f416e72e0100067b97fd92f0bb45b11c63c05e7d2505138f45f40c",
    "effective-only": "1451afe21f382badb79998bb102fa96d423d795767e007e4a7bbf0e6dbee0063",
    "effective-both": "ad116dff8b9cbad870b17bc4f1fe69c97910ac8f5053681b09452edd9fc73506",
    "no-up-inverse": "bb052be966898a784f25f8764302797556ec4502c03477041f1d4694326450ef",
    "loss-basis": "8b2fdb602347e920628124574c406e01ee5e817f319e49be8c5319ee25e18864",
    "ratio": "ad3eed1b7b5b30279216b5519c23759591864d66e70a2b854fb2545b447380d3",
    "no-water-loss": "a44506d35f0a823f4f644fb76ef71354b5be6299b5d270e358711de37e85bbcd",
}
_NUM = re.compile(r"[0-9]+(?:\.[0-9]+)?")


def _require(ok):
    if not ok:
        raise ValueError("hydro-combination-hold")


def _check_line(text, label, values):
    _require(isinstance(text, str) and 0 < len(text) <= 256)
    _require(sha256(_NUM.sub("#", text).encode()).hexdigest() == _PINS[label])
    _require(list(map(F, _NUM.findall(text))) == values)


def _printed(x):
    _require(x > 0 and (10*x).denominator != 2)
    return F(round(10*x), 10)


def _table_proof(visible):
    # Existing independent cycle-balance solver enforces grammar, units,
    # ranges, loss conventions, table <-> stem and the whole-row verdict.
    checked = verify_visible(visible)
    row = visible["row"]
    shown, = row["parts"]
    base, up, down, a, b, *rest = map(F, re.findall(r"<td>([0-9.]+)</td>", row["figure"]))
    cycle = len(shown["columns"]) == 4
    inverse = "総落差 [m]" in shown["columns"]
    unit, scale = ("kW", []) if cycle else ("MW", [1000])
    if cycle:
        eu, ed, hours = rest[0]/100, rest[1]/100, rest[2]
    else:
        eu, ed, hours = rest[0]*rest[1]/10000, rest[2]*rest[3]/10000, F(1)
    u, d = 1 + a/100, 1 - b/100
    head = base/d if inverse else base
    hu, hd = head*u, head*d
    refill = hours*down/up
    grav = F(49, 5)
    work = grav*head*down*hours/(1 if cycle else 1000)
    pin, pout = work*u/(refill*eu), work*d*ed/hours
    eta = 100*eu*ed*d/u
    second = head if inverse else pout

    def shown_order(x, y, t=refill, e=eta):
        return [y, x, t, e] if cycle else [x, y]

    # Characterise each *entire* possible misconception in the reviewed family.
    # No generated key, rationale or parameter map has been opened at this point.
    patterns = {"valid": shown_order(pin, second)}
    if inverse:
        patterns["effective-both"] = shown_order(pin*d, hd)
        if cycle:
            patterns["loss-basis"] = shown_order(pin*d*(2-d), hd*(2-d))
        else:
            patterns["no-up-inverse"] = shown_order(pin/u, head)
            patterns["effective-only"] = shown_order(pin, hd)
    else:
        patterns["ignore"] = shown_order(pin/u, pout/d, e=eta*u/d)
        if cycle:
            patterns["omit-down"] = shown_order(pin, pout/d, e=eta/d)
        else:
            patterns["omit-up"] = shown_order(pin/u, pout)
            patterns["sign"] = shown_order(pin*(2-u)/u, pout*(2-d)/d)
    if cycle:
        patterns["ratio"] = shown_order(pin, second, t=hours*hours/refill)
        patterns["no-water-loss"] = shown_order(pin, second, e=eta*u/d)
    else:
        patterns["machine"] = shown_order(pin*eu*eu, second)

    labels, truth = [], []
    for choice in shown["choices"]:
        cells = list(map(F, choice["cells"]))
        matched, = [label for label, vals in patterns.items() if list(map(_printed, vals)) == cells]
        labels.append(matched)
        truth.append([abs(x-y)*20 < 1 for x, y in zip(cells, patterns["valid"], strict=True)])
    _require(set(labels) == set(patterns) and list(map(all, truth)) == checked["option_verdicts"])
    _require(sum(map(all, truth)) == 1 and labels[checked["choice"]-1] == "valid")

    lines = []
    if inverse:
        lines.append(("inverse", [100*d, base, d, head]))
    lines += [("head", [head, 1, u-1, hu, head, 1, 1-d, hd]),
              (unit, [1000, 1000, grav, grav, *scale])]
    if not cycle:
        lines.append(("devices", [rest[0], 100, rest[1], 100, eu, rest[2], 100, rest[3], 100, ed]))
    lines.append(("input"+unit, [grav, up, hu, eu, *scale, _printed(pin)]))
    if not inverse or cycle:
        # A supplementary, non-choice output in an inverse task may be exact.
        value = pout if (10*pout).denominator == 2 else _printed(pout)
        lines.append(("output"+unit, [grav, down, hd, ed, *scale, value]))
    if cycle:
        lines += [("duration", [down, hours, up, _printed(refill)]),
                  ("balance", [hd, hu, ed, eu, 100, _printed(eta)])]
    return checked, truth, labels, lines


def verify_hydro(visible, part):
    """Check a blind item and its opened part. Return private evidence, never an approval."""
    try:
        checked, truth, labels, lines = _table_proof(visible)
        shown, = visible["row"]["parts"]
        _require(set(part) == set(shown) | {"correct", "lines", "rationales"})
        _require(canonical(shown) == canonical({k: part[k] for k in shown}))
        _require(type(part["correct"]) is int and part["correct"] == checked["choice"])
        _require(type(part["lines"]) is list and type(part["rationales"]) is list)
        for text, (label, values) in zip(part["lines"], lines, strict=True):
            _check_line(text, label, values)
        for text, label in zip(part["rationales"], labels, strict=True):
            _check_line(text, label, [])
        return dict(version="hydro-table-v1", cell_verdicts=truth, rows=checked["option_verdicts"],
                    explanation_steps=len(lines), alternatives=len(labels), unique=True,
                    visible_sha256=sha256(canonical(visible)).hexdigest(),
                    part_sha256=sha256(canonical(part)).hexdigest())
    except (ArithmeticError, TypeError, ValueError, IndexError, KeyError, AttributeError):
        raise ValueError("hydro-combination-hold") from None
