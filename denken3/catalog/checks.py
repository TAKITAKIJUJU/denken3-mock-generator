"""Import findings and deterministic checks of locally authored verification requests."""

from decimal import Decimal
from fractions import Fraction
import re
import unicodedata
from typing import Literal

import sympy

from ..choices import UNITS, displayed
from ..circuits import UnsupportedCircuit, solve
from ..models import Circuit as MNACircuit, Model, Number
from .adapt import AUTHORING_FIELDS, HISTORY_KEYS, literal_answer_code, node_references, target_id
from .schema import Finding

UNIT_NAMES = {
    "A": "ampere", "mA": "milliampere", "uA": "microampere",
    "V": "volt", "mV": "millivolt", "kV": "kilovolt",
    "Ω": "ohm", "ohm": "ohm", "kΩ": "kiloohm",
    "W": "watt", "mW": "milliwatt", "kW": "kilowatt", "MW": "megawatt",
    "J": "joule", "Hz": "hertz", "s": "second", "ms": "millisecond",
    "F": "farad", "µF": "microfarad", "H": "henry", "mH": "millihenry", "1": "dimensionless",
}
SCALES = {key: UNITS.Quantity(Decimal(1), val).to_base_units() for key, val in UNIT_NAMES.items()}


def check_knowledge(target, path, emit):
    if any(not choice.rationale for choice in target.choices):
        emit("choice_rationale_missing", path)
    format_info = target.knowledge
    if format_info is None or format_info.format == "undetermined":
        emit("knowledge_format_unconfirmed", path)
        return
    if format_info.format == "statement_selection":
        if format_info.statement_polarity is None or any(c.truth is None for c in target.choices):
            emit("knowledge_statement_truth_unconfirmed", path)
            return
        desired = format_info.statement_polarity == "true"
        if any(c.answer_match is not None and c.answer_match != (c.truth == desired) for c in target.choices):
            emit("knowledge_truth_and_answer_match_disagree", path)
        selected = {c.number for c in target.choices if c.truth == desired}
    else:
        if any(c.answer_match is None for c in target.choices):
            emit("knowledge_answer_match_unconfirmed", path)
            return
        selected = {c.number for c in target.choices if c.answer_match}
    if len(selected) != 1:
        emit("knowledge_answer_not_unique", path)
    elif any(set(claim) != selected for claim in
             (target.printed_answer, target.explanation_answer, target.suggested_answer) if claim):
        emit("knowledge_selection_disagrees", path)


def findings(problem):
    result = list(problem.findings)

    def emit(code, path, blocking=True):
        result.append(Finding(code=code, path=path, blocking=blocking))

    if not problem.stem.strip():
        emit("missing_stem", "stem")
    if not problem.occurrences:
        emit("missing_occurrence", "occurrences")
    if not problem.answer_pages:
        emit("answer_pages_unspecified", "answer_pages")
    targets = {t.id for t in problem.targets}
    for n, claim in enumerate(problem.independent_calculation):
        path = f"independent_calculation/{n}"
        if target_id(claim.get("target_id", "main")) not in targets:
            emit("calculation_target_unmatched", path)
        code = claim.get("python_code", claim.get("code", claim.get("python_verification_code")))
        if literal_answer_code(code) == "literal_choice":
            emit("literal_choice_in_external_code", path)
        elif literal_answer_code(code) == "unparsed":
            emit("external_code_unparsed", path)
    for circuit in problem.circuits:
        nodes = set(circuit.nodes)
        refs = {(ref.path, ref.reported_node) for ref in circuit.references}
        evidence_refs = {(ref["path"], ref["reported_node"]) for ref in node_references(circuit.evidence)}
        if evidence_refs - refs:
            emit("circuit_reference_omitted", circuit.name)
        for path, node in sorted(refs | evidence_refs):
            if node not in nodes:
                emit("circuit_node_unresolved", f"{circuit.name}{path}")
    ids = [o.code for o in problem.occurrences]
    if len(ids) != len(set(ids)):
        emit("repeated_occurrence_claim", "occurrences")
    for index, o in enumerate(problem.occurrences):
        if o.reported and set(o.reported) != HISTORY_KEYS:
            emit("occurrence_fields_normalized", f"occurrences/{index}", False)
    for t in problem.targets:
        path = f"targets/{t.id}"
        if len(t.choices) != 5:
            emit("choice_count_not_five", path)
        if len({re.sub(r"\s+", "", c.text) for c in t.choices}) != len(t.choices):
            emit("choice_text_duplicate", path)
        answers = (t.printed_answer, t.explanation_answer, t.suggested_answer)
        if any(len(a) > 1 for a in answers):
            emit("multiple_candidate_answers", path)
        if not t.printed_answer:
            emit("printed_answer_unavailable", path)
        if len({frozenset(a) for a in answers if a}) > 1:
            emit("answer_claims_disagree", path)
        if t.kind == "knowledge":
            check_knowledge(t, path, emit)
    analysis = problem.ai_analysis.original_question_generation
    if analysis is None or any(not getattr(analysis, k) for k in AUTHORING_FIELDS):
        emit("authoring_analysis_incomplete", "ai_analysis", False)
    if problem.subject_fields.kind == "law":
        law = problem.subject_fields
        if law.non_applicability_reason:
            if any(target.kind != "numeric" for target in problem.targets):
                emit("law_non_applicability_unconfirmed", "subject_fields")
        else:
            if {b.temporal_role for b in law.bases} != {"as_examined", "current"}:
                emit("law_temporal_bases_incomplete", "subject_fields")
            if law.reported_versions and law.official_exam_cutoff is None:
                emit("law_official_exam_cutoff_unconfirmed", "subject_fields/official_exam_cutoff")
    return result


class Arithmetic(Model):
    operation: Literal["ohms_current", "dc_power", "series_resistance", "parallel_resistance", "rms_from_peak"]
    operands: list[Number]


class MNARequest(Model):
    circuit: MNACircuit
    component: str
    quantity: Literal["current", "power"]


def unit_scale(src, dst):
    if src not in SCALES or dst not in SCALES or SCALES[src].dimensionality != SCALES[dst].dimensionality:
        raise ValueError("unit unsupported or dimension mismatch")
    return Fraction(SCALES[src].magnitude) / Fraction(SCALES[dst].magnitude)


def compute_arithmetic(request):
    if not 1 <= len(request.operands) <= 8:
        raise ValueError("unsupported operand count")
    a = [sympy.Rational(v) for v in request.operands]
    if any(v <= 0 for v in a):
        raise ValueError("positive quantities required")
    match request.operation:
        case "ohms_current" if len(a) == 2:
            return a[0] / a[1], "A"
        case "dc_power" if len(a) == 2:
            return a[0] * a[1], "W"
        case "series_resistance":
            return sum(a), "Ω"
        case "parallel_resistance":
            return 1 / sum(1/v for v in a), "Ω"
        case "rms_from_peak" if len(a) == 1:
            return a[0] / sympy.sqrt(2), "V"
    raise ValueError("wrong operand count")


def select_numeric(target, request, *, mode, places, uncertainty="0"):
    """Recompute from a typed request built by a local reviewer, never imported code."""
    if mode not in ("exact", "nearest") or type(places) is not int or not 0 <= places <= 8:
        raise ValueError("invalid choice comparison settings")
    if target.kind != "numeric":
        return {"status": "hold", "reason": "not_numeric"}
    if target.numeric_format not in (None, "scalar"):
        return {"status": "hold", "reason": "non_scalar_choice_format"}
    try:
        radius = Fraction(uncertainty)
        if radius < 0 or (mode == "exact" and radius):
            raise ValueError("invalid uncertainty")
        if isinstance(request, Arithmetic):
            exact, unit = compute_arithmetic(request)
            if not exact.is_Rational:
                if mode == "exact" or not radius:
                    raise ValueError("irrational result requires nonzero nearest interval")
                radius += Fraction(1, 10**30)
            expected = Fraction(int(exact.p), int(exact.q)) if exact.is_Rational else Fraction(str(exact.evalf(40)))
        else:
            if not isinstance(request, MNARequest) or mode == "exact" or not radius:
                raise ValueError("floating-point MNA requires a nonzero nearest interval")
            measured = solve(request.circuit)[request.component][request.quantity]
            expected = Fraction(str(measured))
            unit = "A" if request.quantity == "current" else "W"
        if len(target.choices) != 5:
            raise ValueError("five choices required")
        values = {}
        for c in target.choices:
            shown = Fraction(displayed(c.quantity, places))
            label = unicodedata.normalize("NFKC", c.text).strip()
            suffix = unicodedata.normalize("NFKC", c.unit)
            if not label.endswith(suffix) or Fraction(label[:-len(suffix)].strip()) != shown:
                raise ValueError("displayed text differs from issued quantity and unit")
            values[c.number] = shown * unit_scale(c.unit, unit)
    except (ValueError, TypeError, ArithmeticError, KeyError, UnsupportedCircuit):
        return {"status": "hold", "reason": "unsupported_or_incomplete_calculation"}
    if len(values) != 5 or len(set(values.values())) != len(values):
        return {"status": "hold", "reason": "duplicate_after_display_or_conversion"}
    if mode == "exact":
        matching = [n for n, value in values.items() if value == expected]
        if len(matching) != 1:
            return {"status": "hold", "reason": "no_unique_exact_answer"}
        return {"status": "unique_calculated_choice", "choice": matching[0]}
    winners = []
    for bound in (expected - radius, expected + radius):
        ranked = sorted((abs(bound - v), n) for n, v in values.items())
        if ranked[0][0] == ranked[1][0]:
            return {"status": "hold", "reason": "nearest_tie"}
        winners.append(ranked[0][1])
    if winners[0] != winners[1]:
        return {"status": "hold", "reason": "winner_changes_in_interval"}
    return {"status": "unique_calculated_choice", "choice": winners[0]}
