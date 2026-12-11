"""Fixed technical exam and standalone blind-review projection."""

from collections import Counter
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from latex2mathml.converter import convert
from markupsafe import Markup

from .audit import audit_key
from .choices import choice_label
from .circuits import MATH, SVG, validate_markup
from .models import FixedRules, digest
from .verify import CHECKER_VERSION, require_current_result
from .theory.generate import VERSION as THEORY_VERSION, formula as theory_formula

ROOT = Path(__file__).resolve().parents[1]
ENV = Environment(loader=FileSystemLoader(ROOT / "templates"), undefined=StrictUndefined,
                  autoescape=select_autoescape(default=True))


@dataclass(frozen=True)
class VerifiedItem:
    item: object
    result: dict


def trusted(markup, namespace, tag):
    if not markup:
        return ""
    validate_markup(markup, namespace, tag)
    return Markup(markup)


def option_id(item_id, part_id, choice_id):
    return "option-" + digest([item_id, part_id, choice_id])[:24]


def part_number(item, index):
    return ("(a)", "(b)")[index] if item.section == "B" else ""


def public_item(entry):
    item = entry.item
    return {
        "id": item.id, "stem": item.stem, "figure": trusted(entry.result["figure"], SVG, "svg"),
        "parts": [
            {"id": p.id, "number": part_number(item, index), "prompt": p.prompt, "columns": p.choice_columns, "choices": [{
                "id": option_id(item.id, p.id, c.id),
                "text": choice_label(c, p.places, numeric=item.kind == "numeric", significant=p.significant,
                                     standard_units=item.recipe_version == THEORY_VERSION and item.revision >= 3,
                                     normalize_zero=item.recipe_version == THEORY_VERSION and item.revision >= 4),
                "math": trusted(convert(c.math_latex), MATH, "math") if c.math_latex else None,
                "cells": c.text.split("｜") if p.choice_columns else None,
            } for c in p.choices]}
            for index, p in enumerate(item.parts)
        ],
    }


def explanation(entry, part):
    math = ""
    if entry.item.kind == "numeric":
        recipe = entry.item.recipe
        formula = theory_formula(entry.item, part) or (r"P=I^{2}R" if part.metric == "power"
                   else (r"I=\frac{V}{\sqrt{R^{2}+(2\pi f L)^{2}}}" if recipe == "rl-loop"
                         else r"I=\frac{V}{R_{\mathrm{total}}}"))
        math = trusted(convert(formula), MATH, "math")
    return {"lines": part.explanation, "formula": math, "rationales": [c.rationale for c in part.choices]}


def check_fixed(rules, entries):
    mandatory, optional = rules["mandatory"], rules["select_one"]
    order = mandatory + optional
    if (len(optional) < 2 or len(order) != len(set(order)) or set(order) != set(entries)
            or any(key != entry.item.id for key, entry in entries.items())):
        raise ValueError("prototype requires distinct locally verified items and a complete selection group")
    if any(entries[i].item.section != "B" for i in optional):
        raise ValueError("selection candidates must be intact B items")
    if len({e.item.family for e in entries.values()}) != len(entries):
        raise ValueError("duplicate family")
    points = {i: sum(p.points for p in entry.item.parts) for i, entry in entries.items()}
    if any(sum(points[i] for i in mandatory) + points[b] != rules["total_points"] for b in optional):
        raise ValueError("every B selection must give the configured maximum score")
    return order


def build(rules, entries):
    """The legacy technical fixture path has no release authority."""
    if any(entry.item.recipe_version == THEORY_VERSION for entry in entries.values()):
        raise ValueError("Theory candidates require the blind-review or signed release entry point")
    return _build(rules, entries, purpose="technical-only")


def _build(rules, entries, *, purpose):
    rules = FixedRules.model_validate(rules).model_dump()
    order = check_fixed(rules, entries)
    locked = {
        "rules": rules, "purpose": purpose, "checker_version": CHECKER_VERSION,
        "items": [
            {"id": i, "revision": entries[i].item.revision, "hashes": require_current_result(entries[i].item, rules, entries[i].result),
             "choice_order": [[c.id for c in p.choices] for p in entries[i].item.parts]}
            for i in order
        ],
    }
    exam_hash = digest(locked)
    public = [public_item(entries[i]) for i in order]
    payload = {"hash": exam_hash, "mandatory": rules["mandatory"], "optional": rules["select_one"],
               "maximum": rules["total_points"], "items": {}}
    solutions = []
    for item in public:
        entry = entries[item["id"]]
        key = entry.item.id
        payload["items"][key] = {
            p.id: {"answer": option_id(key, p.id, p.answer),
                   "points": p.points} for p in entry.item.parts
        }
        solutions.append({
            "id": key, "figure": trusted(entry.result["solution_figure"], SVG, "svg"),
            "parts": [{"id": part.id, "number": part_number(entry.item, index), **explanation(entry, part)}
                      for index, part in enumerate(entry.item.parts)],
        })

    html = ENV.get_template("exam.html.j2").render(
        title=rules["title"], questions=public, solutions=solutions, payload=payload,
    )
    return locked, html, blind_review(rules, entries)


def blind_review(rules, entries):
    rules = FixedRules.model_validate(rules).model_dump()
    order = check_fixed(rules, entries)
    questions = []
    for number, identifier in enumerate(order, 1):
        entry = entries[identifier]
        require_current_result(entry.item, rules, entry.result)
        projection = public_item(entry)
        questions.append({"number": f"Q{number}", "hash": audit_key(entry.result["hashes"]),
                          **{name: projection[name] for name in ("stem", "figure", "parts")}})
    return ENV.get_template("blind.html.j2").render(questions=questions)


def require_random_availability(approved_count, required_count):
    if approved_count < required_count:
        raise ValueError(f"Approved bank short by {required_count - approved_count} items")
    raise ValueError("Random assembly is deferred to Phase 3")


def answer_position_warnings(rules, entries):
    """Editorial warnings for each actually graded path, without reordering choices."""
    warnings = {}
    for optional in rules["select_one"]:
        positions = [next(i for i, choice in enumerate(part.choices, 1) if choice.id == part.answer)
                     for item_id in [*rules["mandatory"], optional] for part in entries[item_id].item.parts]
        codes = []
        if any(count >= 4 and count * 5 > len(positions) * 2 for count in Counter(positions).values()):
            codes.append("W_ANSWER_POSITION_CONCENTRATION")
        if any(sum(1 for _ in run) >= 3 for _, run in groupby(positions)):
            codes.append("W_ANSWER_POSITION_RUN")
        if codes:
            warnings[optional] = codes
    return warnings
