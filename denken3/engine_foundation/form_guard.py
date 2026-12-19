"""A read-only guard against distributional drift in offered written-paper structure.

The unit is a displayed *major*, not an answer field or a scored elective path:
14 A and all 4/3 offered B majors for Theory/Power. One independently reviewed
primary topic per major. Compare neither learner difficulty nor hidden CBT data.
A REVIEW is permission to *inspect* a plan, never permission to use a question.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from math import isqrt

SCHEMA = "exam-shape/v1"
SUBJECT_SIZE = {"theory": 18, "power": 17}
# Fine primary labels must come from inspection: in particular a transient is
# not necessarily distinguishable in the existing solver's seven Theory bins.
DOMAINS = {
    "theory": frozenset(("electrostatics", "magnetism", "dc", "ac", "three_phase",
                         "transient", "measurement", "electron_theory", "electronics")),
    # protection is a separate engineering-bank diagnostic bin, not a tenth
    # official primary topic. No official domain envelope is asserted for Power.
    "power": frozenset(("hydro", "thermal", "nuclear", "renewable", "substation",
                        "transmission", "underground", "distribution", "materials",
                        "protection")),
}
A_FORMS = frozenset(("numeric_combo", "other_combo", "symbolic", "other_single"))
METRICS = ("numeric_combo", "all_combo", "calc_combo", "symbolic", "dc", "transient")


def _need(ok, reason):
    if not ok:
        raise ValueError("HOLD: " + reason)


@dataclass(frozen=True)
class Shape:
    """A semantic classification, never inferred from the presence of two numbers.

    numeric_combo = choose a single row combining two or more numeric answers;
    other_combo = other multi-column, blanks or coordinated decisions (including
    two independently requested units, not two numbers in one expression);
    symbolic = a *single* symbolic expression (not one formula per column);
    other_single = everything else positively identified as a single choice.
    Multiple quantities inside one complex number, interval, unit, index, or
    expression do not by themselves constitute a combination.
    """
    key: str
    subject: str
    section: str
    kind: str
    domain: str
    choice_form: str

    def __post_init__(self):
        _need(type(self.key) is str and self.key and self.key == self.key.strip()
              and self.key.isprintable(), "missing structural item key")
        _need(type(self.subject) is str and self.subject in SUBJECT_SIZE,
              "unrecognized structural subject")
        _need(type(self.kind) is str and self.kind in ("C", "M", "K"),
              "unresolved question kind")
        _need(type(self.domain) is str and self.domain in DOMAINS[self.subject],
              "unresolved primary domain")
        _need(type(self.choice_form) is str
              and ((self.section == "A" and self.choice_form in A_FORMS)
                   or (self.section == "B" and self.choice_form == "not_applicable")),
              "unresolved or incompatible offered-choice format")


def load_profiles(items, *, raw: bytes, pin: str) -> dict[str, Shape]:
    """Verify an independently pinned shape review against exact UnifiedItem bindings.

    An item cannot approve or label itself. The caller obtains the pin from the
    independent reviewer, not from the same untrusted source as the JSON bytes.
    The fine primary domain is independently reviewed from the material, not
    copied from the coarse Stock.domain: a native DC/AC family can ask about a
    transient. The receipt binds to the broad label as well as to the payload.
    The observation grants no rights; the separate usage gate remains mandatory.
    """
    from .unified_item import UnifiedItem, _unique_object

    _need(type(raw) is bytes and type(pin) is str and sha256(raw).hexdigest() == pin,
          "untrusted structural evidence")
    try:
        manifest = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except (ValueError, RecursionError) as exc:
        raise ValueError("HOLD: malformed or ambiguous structural evidence") from exc
    _need(type(manifest) is dict and set(manifest) == {"schema", "rows"}
          and manifest["schema"] == SCHEMA and type(manifest["rows"]) is list,
          "wrong structural evidence contract")
    stock = {}
    for item in items:
        _need(type(item) is UnifiedItem and item.stock.key not in stock,
              "ambiguous structural inventory")
        stock[item.stock.key] = item
    _need(stock and len(manifest["rows"]) == len(stock), "incomplete structural evidence")
    out = {}
    for row in manifest["rows"]:
        _need(type(row) is dict and set(row) == {"key", "binding_sha256", "status",
                                                 "domain", "choice_form", "kind"}
              and type(row["key"]) is str and row["key"] in stock
              and row["key"] not in out and row["status"] == "REVIEWED",
              "unknown, duplicate or unreviewed structural row")
        item = stock[row["key"]]
        _need(row["binding_sha256"] == item.binding_sha256, "stale structural review")
        # Reviewer independently codes C/M/K. A stale or self-labelled kind must
        # not exempt a numerical/qualitative combination from the calc_combo gate.
        _need(row["kind"] == item.stock.kind, "structural review disagrees on question kind")
        out[row["key"]] = Shape(item.stock.key, item.subject, item.stock.section,
                                item.stock.kind, row["domain"], row["choice_form"])
    return out


def contribution(shape: Shape, metric: str) -> int:
    """Binary coefficients shared by the audit and CP-SAT constraint builder."""
    _need(type(shape) is Shape and metric in METRICS, "unknown structural feature")
    if metric in ("dc", "transient"):
        return int(shape.subject == "theory" and shape.domain == metric)
    if shape.section != "A":
        return 0
    if metric == "all_combo":
        return int(shape.choice_form in ("numeric_combo", "other_combo"))
    if metric == "calc_combo":
        return int(shape.kind in ("C", "M") and
                   shape.choice_form in ("numeric_combo", "other_combo"))
    return int(shape.choice_form == metric)


# Deidentified aggregate measurements, not a guessed distribution of single
# sittings. Reference: R5 lower through R8 upper (6 published written papers
# in each subject), 2026-12-18 reviewed comparison. Format denominators=84;
# Theory primary domains=108 offered majors. For Power calc+mixed conditional
# on a combo is not measured. Missing values are NOT zero.
REFERENCE_TOTALS = {
    "theory": {"numeric_combo": 4, "calc_combo": 12, "symbolic": 12,
               "dc": 20, "transient": 5},
    "power": {"numeric_combo": 3, "all_combo": 24, "symbolic": 3},
}
REFERENCE_FORMS = 6


def limits(subject: str, nforms: int) -> dict[str, tuple[int, int]]:
    """Integer editorial bands over n offered papers (1..6), not observed extrema.

    Each band starts at floor/ceil of n times the historical rate per paper.
    A discretionary ±ceil(sqrt(n)) major tolerance allows heterogeneity but does
    not scale linearly with repeated bias. This is *not* a confidence interval,
    item-response model, measured CBT difficulty, or guarantee of exam parity.
    """
    _need(type(subject) is str and subject in SUBJECT_SIZE,
          "no reviewed structural policy for subject")
    _need(type(nforms) is int and 1 <= nforms <= REFERENCE_FORMS,
          "unsupported number of papers for the written comparison")
    margin = isqrt(nforms - 1) + 1
    out = {}
    for metric, total in REFERENCE_TOTALS[subject].items():
        den = SUBJECT_SIZE[subject] if metric in ("dc", "transient") else 14
        numerator = nforms * total
        low = numerator // REFERENCE_FORMS - margin
        high = (numerator + REFERENCE_FORMS - 1) // REFERENCE_FORMS + margin
        out[metric] = (max(0, low), min(den * nforms, high))
    return out


def _summarize(rows, subject, size):
    a = [p for p in rows if p.section == "A"]
    counts = {metric: sum(contribution(p, metric) for p in rows)
              for metric in METRICS if subject == "theory" or metric not in ("dc", "transient")}
    bounds = limits(subject, size)
    breaches = {metric: {"observed": counts[metric], "low": lo, "high": hi}
                for metric, (lo, hi) in bounds.items() if not lo <= counts[metric] <= hi}
    return {"state": "HOLD" if breaches else "REVIEW",
            "a_majors": len(a), "offered_majors": len(rows), "counts": counts,
            "primary_domains": dict(sorted(Counter(p.domain for p in rows).items())),
            "limits": bounds, "breaches": breaches}


def assess(forms, *, subject):
    """Audit immutable complete forms without selecting or modifying any material.

    Malformed/incomplete frames raise HOLD; a complete auditable frame can
    produce a numerical HOLD even without usage approval. Both the per-form
    guard and the pooled batch guard must pass. REVIEW never changes status.
    """
    frames = tuple(tuple(form) for form in forms)
    limits(subject, len(frames))
    keys = set()
    reports = []
    for form in frames:
        _need(len(form) == SUBJECT_SIZE[subject] and
              all(type(row) is Shape and row.subject == subject and
                  row.section == ("A" if index < 14 else "B")
                  for index, row in enumerate(form)), "incomplete, mixed or unordered offered frame")
        for row in form:
            _need(row.key not in keys, "duplicate item key in offered frames")
            keys.add(row.key)
        reports.append(_summarize(form, subject, 1))
    portfolio = _summarize(tuple(row for form in frames for row in form), subject, len(frames))
    ok = all(report["state"] == "REVIEW" for report in [*reports, portfolio])
    return {"subject": subject, "state": "REVIEW" if ok else "HOLD", "forms": reports,
            "portfolio": portfolio, "difficulty_certified": False, "approval": False}
