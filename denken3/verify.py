"""Quality gates. Local verification cannot approve an item for learning."""

from fractions import Fraction
from math import isclose
from xml.etree.ElementTree import ParseError

from .choices import choice_label, normalized, numeric_issue, shown_number
from .circuits import SVG, UnsupportedCircuit, diagram, solve, validate_markup
from .models import Item, Verification, hashes
from .theory.generate import CONCEPTS, KNOWLEDGE_B, NUMERIC, VERSION as THEORY_VERSION, verify_presentation
from .recipes import CATALOG, VERSION, circuit_for, decimal_string, prompt_for, recipe_inputs, stem_for

CHECKER_VERSION = "3"


def verify(item, rules, *, supplied_svg=None):
    diagnostics = []
    svg = ""
    solution_svg = ""
    measurements = None
    independent = "not_applicable" if item.kind != "numeric" else "not_run"

    def issue(code, location, evidence, severity="error"):
        diagnostics.append(dict(code=code, location=location, evidence=evidence,
                                severity=severity, checker_version=CHECKER_VERSION))

    if item.kind == "law":
        issue("E_LAW_REF_MISSING", "law_refs", "Official law registry and applicability have not been verified.")
    elif item.law_refs:
        issue("E_LAW_REF_UNEXPECTED", "law_refs", "Only law items can claim legal references.")
    if item.source_refs:
        issue("E_SOURCE_UNVERIFIED", "source_refs", "The prototype accepts original fixtures only.", "hold")
    theory = item.recipe_version == THEORY_VERSION or item.recipe in NUMERIC or item.recipe in (*CONCEPTS, KNOWLEDGE_B)
    if theory:
        svg, independent = verify_presentation(item, issue, supplied_svg)
        if any(d["severity"] == "error" for d in diagnostics):
            independent = "fail"
    elif item.kind == "numeric":
        if item.circuit is None:
            issue("E_SCHEMA_INVALID", "circuit", "Numeric items require a circuit.")
        else:
            try:
                measurements = solve(item.circuit)
                independent = "pass"
            except UnsupportedCircuit as exc:
                independent = "hold"
                issue("E_CIRCUIT_UNSUPPORTED", "circuit", str(exc), "hold")
            except ValueError as exc:
                independent = "fail"
                issue("E_CIRCUIT_INVALID", "circuit", str(exc))
            try:
                svg = diagram(item.circuit)
                solution_svg = diagram(item.circuit, solution=True)
                validate_markup(svg, SVG, "svg")
                validate_markup(solution_svg, SVG, "svg")
                if supplied_svg is not None:
                    validate_markup(supplied_svg, SVG, "svg")
                    if supplied_svg != svg:
                        raise ValueError("figure differs from the structured circuit")
            except (ParseError, ValueError) as exc:
                issue("E_FIGURE_MISMATCH", "figure", str(exc))

        args = None
        try:
            if item.recipe_version != VERSION:
                raise ValueError("recipe version is missing or outdated")
            if item.circuit != circuit_for(item.recipe, item.parameters):
                raise ValueError("circuit or layout differs from the recipe inputs")
            if item.stem != stem_for(item.recipe, item.parameters):
                raise ValueError("stem differs from the generated circuit description")
            args = recipe_inputs(item.recipe, item.parameters)
        except (ArithmeticError, KeyError, TypeError, ValueError) as exc:
            issue("E_CIRCUIT_CONTRACT", "parameters", str(exc))
        checked_parts = {}
        recipe_catalog = CATALOG.get(item.recipe, {})
        for part in item.parts:
            verdict = numeric_issue(part)
            if verdict:
                issue(verdict, part.id, "Five displayed choices fail the numeric contract.")
            if (part.metric not in recipe_catalog or part.measurement != "r1"
                    or part.prompt != prompt_for(item.recipe, part.metric, part.mode == "nearest")):
                issue("E_MEASUREMENT_MISMATCH", part.id, "Measurement or question wording differs.")
            if measurements is not None:
                solved = measurements.get(part.measurement, {}).get(part.metric)
                expected_unit = {"current": "A", "power": "W"}.get(part.metric)
                try:
                    expected = float(normalized(part.expected, part.unit, expected_unit))
                except (TypeError, ValueError, ArithmeticError):
                    expected = None
                if solved is None or expected is None or not isclose(solved, expected, abs_tol=5.1e-9, rel_tol=0):
                    independent = "fail"
                    issue("E_IND_SOLVER_MISMATCH", part.id, "The separate MNA equation disagrees with the staged answer.")
            if args is not None and part.metric in recipe_catalog and not verdict:
                catalog = {model.id: model for model in recipe_catalog[part.metric]}
                for choice in part.choices:
                    if choice.id == part.answer:
                        continue
                    model = catalog.get(choice.model_id)
                    if model and choice.rationale == model.reason:
                        computed = normalized(decimal_string(model.evaluate(*args)),
                                              "A" if part.metric == "current" else "W", choice.unit)
                        if Fraction(choice.value) == computed:
                            continue
                    issue("E_DIST_MODEL_MISMATCH", part.id, f"Misconception evidence differs for {choice.id}.")
            if part.depends_on:
                prior = checked_parts.get(part.depends_on)
                if (not verdict and args is not None and prior is not None
                        and prior.metric == "current" and part.metric == "power"):
                    try:
                        prior_choice = next((c for c in prior.choices if c.id == prior.answer), None)
                        if prior_choice is None:
                            raise ValueError("earlier response has no correct choice")
                        rounded = normalized(shown_number(prior_choice, prior.places), prior_choice.unit, "A")
                        propagated = rounded**2 * Fraction(item.parameters["r"])
                        in_part_unit = propagated / normalized("1", part.unit, "W")
                        adjusted = part.model_copy(update={"interval": None, "expected": str(in_part_unit)})
                        verdict = numeric_issue(adjusted)
                    except (TypeError, ValueError, ArithmeticError):
                        verdict = "E_B_ROUNDING"
                    if verdict:
                        issue("E_B_ROUNDING", part.id, "Using the displayed earlier response changes the accepted result.")
                else:
                    issue("E_B_DEPENDENCY_UNSUPPORTED", part.id, "No supported propagation model.", "hold")
            checked_parts[part.id] = part
    else:
        if item.circuit is not None:
            issue("E_SCHEMA_INVALID", "circuit", "Unexpected circuit on qualitative item.")
        for part in item.parts:
            try:
                texts = {" ".join(choice_label(c, part.places, numeric=False).split()) for c in part.choices}
            except ValueError:
                issue("E_CHOICE_FORMAT", part.id, "Qualitative choices must contain only text.")
                continue
            if len(texts) != 5 or any(not c.rationale.strip() for c in part.choices):
                issue("E_KNOWLEDGE_EVIDENCE", part.id, "Five distinct statements and their rationales are required.")

    # Direct callers can mutate Pydantic objects after loading them.
    try:
        Item.model_validate(item.model_dump())
    except ValueError:
        if not any(d["code"] in ("E_SCHEMA_INVALID", "E_CHOICE_FORMAT") for d in diagnostics):
            issue("E_SCHEMA_INVALID", "item", "Staged item does not conform to the schema.")

    current = hashes(item, [svg, solution_svg], rules)
    original = current["problem_core"]
    verification = [
        Verification(checker="independent-solver", version=CHECKER_VERSION,
                     inputs={"problem_core": original, "figure": current["figure"]},
                     status=independent, evidence=("Independent physical equation or full-option SMT check." if theory else
                                                   "MNA for numeric items; qualitative items require expert review.")),
        Verification(checker="expert-audit", version=CHECKER_VERSION,
                     inputs={k: current[k] for k in ("problem_core", "figure")},
                     status="not_run", evidence="No external expert/blind assessment has been imported."),
        Verification(checker="explanation-audit", version=CHECKER_VERSION,
                     inputs={k: current[k] for k in ("problem_core", "figure", "explanation")},
                     status="not_run", evidence="Explanation adequacy requires editorial review."),
        Verification(checker="scoring", version=CHECKER_VERSION,
                     inputs={k: current[k] for k in ("problem_core", "scoring_rule")},
                     status="not_run", evidence="Exam scoring is checked by the fixed exam builder and E2E tests."),
    ]
    severities = {d["severity"] for d in diagnostics}
    status = "rejected" if "error" in severities else "hold" if "hold" in severities else "audit_pending"
    return dict(status=status, revision=item.revision, checker_version=CHECKER_VERSION, hashes=current,
                diagnostics=diagnostics, figure=svg, solution_figure=solution_svg,
                verification=[v.model_dump() for v in verification], difficulty={"status": "proxy", "steps": (
                    {part.id: 2 + int(bool(part.depends_on)) for part in item.parts} if theory else
                    {"current": 2, "power": 3} if item.kind == "numeric" else None)})


def require_current_result(item, rules, result):
    if result["status"] == "hold":
        for issue in result.get("diagnostics", ()):
            if issue["code"] == "E_THEORY_PROOF_UNAVAILABLE":
                from .knowledge.logic import ProofUnavailable
                raise ProofUnavailable(issue["evidence"], "theory HOLD: ")
    current = hashes(item, [result["figure"], result["solution_figure"]], rules)
    if (result["status"] != "audit_pending" or result["revision"] != item.revision
            or result["checker_version"] != CHECKER_VERSION or result["hashes"] != current):
        raise ValueError("The currently verified item differs from the fixed revision or checker.")
    Item.model_validate(item.model_dump())
    return current
