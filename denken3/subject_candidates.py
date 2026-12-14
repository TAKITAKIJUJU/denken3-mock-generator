"""Build held subject review candidates with the existing displays and local checks."""

from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from itertools import combinations
from fractions import Fraction
import json
from pathlib import Path
from random import Random
import sqlite3
import sympy as sp
from typing import Callable

from .audit import audit_key
from .choices import numeric_issue, shown_number
from .circuits import SVG, validate_markup
from .exam import ENV, VerifiedItem, answer_position_warnings, public_item
from .job import save_json, write_atomic
from .knowledge.logic import (
    Bindings, Compare, ProofUnavailable, Quantity, Signature, Variable,
    isolated_proof_arena, prove,
)
from .models import Choice, Item, Part, digest, hashes
from .recipes import decimal_string
from .theory.similarity import compare, lexical_similarity


@dataclass(frozen=True)
class Target:
    id: str
    unit: str
    prompt: str
    reasoning: str
    errors: tuple[tuple[str, Callable], ...]


@dataclass(frozen=True)
class NumericFamily:
    topic: str
    objective: str
    stem: str
    pools: dict[str, tuple[int, ...]]
    targets: tuple[Target, ...]
    forward: Callable
    independent: Callable
    propagated: Callable | None = None
    figure: Callable | None = None


@dataclass(frozen=True)
class KnowledgeFamily:
    topic: str
    objective: str
    stem: str
    premise: str
    property: str
    expected: int
    claims: tuple[tuple[int, str, str], ...]

    def truths(self):
        signature = Signature(numbers={self.property: "1"})
        bindings = Bindings(numbers={self.property: str(self.expected)})
        truths = []
        replayed = False
        with isolated_proof_arena():
            for code, _, _ in self.claims:
                claim = Compare(op="eq", left=Variable(kind="variable", name=self.property),
                                right=Quantity(kind="quantity", unit="1", value=str(code)))
                result = prove(signature, [], claim, bindings)
                # Same cutoffs; a brief wall-clock cancellation may get one
                # fresh solver per fixed option set. Do not retry resource,
                # inconsistent or unsupported input, or infer its truth.
                if result.diagnostic == "timeout" and not replayed:
                    replayed = True
                    with isolated_proof_arena():
                        result = prove(signature, [], claim, bindings)
                if (result.truth, result.diagnostic) not in (
                        ("TRUE", "entailed"), ("FALSE", "refuted")):
                    raise ProofUnavailable(result.diagnostic)
                truths.append(result.truth)
        return truths


def _number(value):
    return decimal_string(sp.Rational(value))


def _item(subject, name, family, seed, points, stem, parts, params):
    return Item(id=name, subject=subject, kind="numeric" if isinstance(family, NumericFamily) else "knowledge",
                topic=family.topic, family=name, objective=family.objective, stem=stem, seed=seed,
                section="A" if len(points) == 1 else "B", recipe=name, recipe_version=f"{subject}-candidate-1",
                parameters={key: str(value) for key, value in params.items()},
                source_refs=["根拠照合待ちの作問候補"], parts=parts)


def _numeric(subject, name, family, seed, points, params):
    if len(points) != len(family.targets) or (len(points) == 2 and family.propagated is None):
        raise ValueError("target allocation or B dependency is invalid")
    exact = family.forward(**params)
    independent = family.independent(**params)
    if tuple(map(Fraction, exact)) != tuple(map(Fraction, independent)):
        raise ValueError("independent calculation mismatch")
    parts = []
    for index, (target, value, award) in enumerate(zip(family.targets, exact, points, strict=True)):
        choices = [Choice(id="correct", value=_number(value), unit=target.unit,
                          rationale="適用条件を満たして求めた値。")]
        for number, (reason, transform) in enumerate(target.errors, 1):
            ident = f"model-{number}"
            choices.append(Choice(id=ident, model_id=ident, unit=target.unit,
                                  value=_number(transform(params, Fraction(value))), rationale=reason))
        Random(f"{name}:{seed}:{index}").shuffle(choices)
        part = Part(id=target.id, prompt=target.prompt, choices=choices, answer="correct", points=award, unit=target.unit,
                    significant=3, mode="nearest", expected=_number(value), explanation=[target.reasoning],
                    depends_on=family.targets[0].id if index else None)
        if error := numeric_issue(part):
            raise ValueError(error)
        parts.append(part)
    if family.propagated:
        first = parts[0]
        displayed = Fraction(shown_number(next(c for c in first.choices if c.id == first.answer),
                                          first.places, first.significant))
        if numeric_issue(parts[1].model_copy(update={"expected": _number(family.propagated(displayed, **params))})):
            raise ValueError("displayed intermediate value changes B result")
    return _item(subject, name, family, seed, points, family.stem.format(**params), parts, params)


def generate(subject, name, family, seed, points):
    if isinstance(family, KnowledgeFamily):
        if len(points) != 1 or len({code for code, _, _ in family.claims}) != 5:
            raise ValueError("knowledge claims require five distinct predicates")
        truths = family.truths()
        if truths.count("TRUE") != 1:
            raise ValueError("the model does not identify a unique correct statement")
        choices = [Choice(id=f"statement-{n}", text=text, rationale=reason)
                   for n, (_, text, reason) in enumerate(family.claims)]
        answer = choices[truths.index("TRUE")].id
        Random(f"{name}:{seed}").shuffle(choices)
        part = Part(id="statement", prompt="最も適切な記述はどれか。", choices=choices,
                    answer=answer, points=points[0], explanation=[family.premise])
        return _item(subject, name, family, seed, points, family.stem, [part], {})
    for attempt in range(32):
        rng = Random(f"{name}:{seed}:{attempt}")
        params = {label: rng.choice(pool) for label, pool in family.pools.items()}
        try:
            return _numeric(subject, name, family, seed, points, params)
        except ValueError as exc:
            if not str(exc).startswith("E_DIST_"):
                raise
    raise ValueError("candidate parameter search exhausted")


def verify_candidate(item, family, points, rules):
    if item.seed is None:
        raise ValueError("candidate seed missing")
    expected = generate(item.subject, item.id, family, item.seed, points)
    if item != expected:
        raise ValueError("candidate differs from independently checked recipe inputs")
    svg = family.figure(item.parameters) if isinstance(family, NumericFamily) and family.figure else ""
    if svg:
        validate_markup(svg, SVG, "svg")
    return VerifiedItem(item, {"figure": svg, "solution_figure": "",
                               "hashes": hashes(item, [svg, ""], rules)})


def catalog_refs(catalog, subject, topics, entries, observed_a_floor=None):
    path = Path(catalog).resolve()
    uri = path.as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        rows = db.execute("""
            SELECT d.topic,d.id,d.latest_version,d.latest_input,c.id,c.revision,c.content_hash,
                   c.body,o.code,o.year,o.session
            FROM documents d JOIN current_items c ON c.document=d.id
            JOIN occurrences o ON (c.id,c.revision)=(o.item,o.revision)
            WHERE d.subject=? ORDER BY o.year DESC,o.session,o.code,c.id
        """, (subject,)).fetchall()
    if observed_a_floor and any(row[9] and row[9] < observed_a_floor and "-A" in row[8] for row in rows):
        raise ValueError("old law A outside the catalog observation scope")
    leads = {}
    for name, entry in entries.items():
        item = entry.item
        topic = topics[item.topic]
        best = max((lexical_similarity(item.stem, json.loads(row[7]).get("stem", ""), mask=True)
                    for row in rows), default=0)
        if best >= 0.85:
            raise ValueError("candidate wording too similar to the catalog")
        refer = next((row for row in rows if row[0] == topic and f"-{item.section}" in row[8]), None)
        if refer is None:
            refer = next((row for row in rows if row[0] == topic), None)
        if refer is None:
            raise ValueError(f"no catalog lead for {item.topic}")
        leads[name] = dict(zip(("topic", "document", "document_revision", "input_sha256", "item",
                                "item_revision", "item_content_sha256"), refer[:7], strict=True)) | {
            "occurrence": refer[8], "status": "catalog-lead-unconfirmed", "masked_max": round(best, 4),
        }
    return leads


def candidate_hash(entry, rules):
    return digest(["subject-candidate-v1", audit_key(entry.result["hashes"]), entry.item.revision, rules])


def prepare(directory, *, subject, families, slots, topics, seed, rules, catalog):
    if not 0 <= seed < 2**32 or len(slots) != len(dict(slots)) or any(name not in families for name, _ in slots):
        raise ValueError("invalid candidate plan")
    if rules["subject"] != subject:
        raise ValueError("candidate subject differs from the scoring profile")
    if "a" in rules:
        expected_points = [*((point,) for point in rules["a"]), *map(tuple, rules["required_b"])]
        if [points for _, points in slots] != expected_points or rules["optional_b"]:
            raise ValueError("candidate slots differ from the scoring profile")
    for editorial_attempt in range(32):
        entries = {}
        for index, (name, points) in enumerate(slots):
            family = families[name]
            item_seed = (seed + index * 17 + editorial_attempt * 97) % 2**32
            item = generate(subject, name, family, item_seed, points)
            entries[name] = verify_candidate(item, family, points, rules)
        ids = list(entries)
        # The legacy distribution check takes one optional slot. Treat the final
        # mandatory item as that slot so the complete single path is inspected.
        if not answer_position_warnings({"mandatory": ids[:-1], "select_one": ids[-1:]}, entries):
            break
    else:
        raise ValueError("candidate choice-position budget exhausted")
    if any(compare(a.item, b.item)["class"] in {"exact", "variant"}
           for a, b in combinations(entries.values(), 2)):
        raise ValueError("fixed candidate contains duplicate family")
    leads = catalog_refs(catalog, subject, topics, entries, observed_a_floor=2008 if subject == "law" else None)
    views = []
    for number, entry in enumerate(entries.values(), 1):
        audit_hash = candidate_hash(entry, rules)
        views.append(public_item(entry) | {"number": f"Q{number}", "hash": audit_hash})
    if len({view["hash"] for view in views}) != len(views):
        raise ValueError("duplicate candidate audit hashes")
    directory = Path(directory)
    blind = ENV.get_template("blind.html.j2").render(questions=views)
    summary = {"subject": subject, "seed": seed, "editorial_retries": editorial_attempt, "questions": len(views),
               "targets": sum(len(entry.item.parts) for entry in entries.values()),
               "topic_counts": Counter(entry.item.topic for entry in entries.values()),
               "kind_counts": Counter(entry.item.kind for entry in entries.values()),
               "status": "hold", "implemented_families": len(families),
               "registered_families": 0, "approved": 0}
    for key, entry in entries.items():
        save_json(directory / "staged" / f"{key}.json", entry.item.model_dump(mode="json"), immutable=True)
    save_json(directory / "workspace.json", {
        "summary": summary, "rules": rules, "leads": leads,
        "inputs": [{"question": view["number"], "id": view["id"], "hash": view["hash"]}
                   for view in views],
    }, immutable=True)
    write_atomic(directory / "blind.html", blind.encode(), immutable=True)
    return summary
