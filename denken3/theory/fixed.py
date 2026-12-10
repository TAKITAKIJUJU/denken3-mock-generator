"""Fixed theory candidate workflow for the first printed 2025 session."""

from collections import Counter
from datetime import date
from itertools import combinations
from pathlib import Path

from pydantic import TypeAdapter

from ..audit import audit_key
from ..exam import VerifiedItem, answer_position_warnings, blind_review
from ..job import save_json, write_atomic
from ..knowledge.logic import Expression, Signature
from ..knowledge.models import Atom, Citation, Evidence, Period, Recipe, Ref
from ..knowledge.workflow import Registry, artifact, recipe_sha256
from ..models import FixedRules, digest
from ..verify import verify
from .generate import CONCEPTS, NUMERIC, generate, method_for, signature_for
from .similarity import compare
from .source import ANSWER, PAPER, Analyzer

A = ("capacitor-energy", "plate-gap", "induction-turns", "magnetic-force", "loaded-divider", "ac-branch",
     "three-phase-delta", "rc-half-time", "meter-series", "meter-shunt", "semiconductor-carriers",
     "diode-direction", "logic-gate", "opamp-gain")
B_REQUIRED = ("three-phase-star", "meter-dual-range")
B_CHOICE = ("dielectric-insertion", "opamp-inverting")
ORDER = (*A, *B_REQUIRED, *B_CHOICE)
SESSION = "2025-08-31"
RULES = FixedRules(id="theory-r7-upper", title="理論 令和7年度上期形式",
                   mandatory=[*A, *B_REQUIRED], select_one=list(B_CHOICE), total_points=100)
AST = TypeAdapter(Expression)


def check_blueprint(rules, entries):
    """Check the official scoring shape independently of the generic fixed assembler."""
    if rules != RULES or set(entries) != set(ORDER):
        raise ValueError("fixed set differs from the registered official blueprint")
    for item_id, entry in entries.items():
        section = "A" if item_id in A else "B"
        if (entry.item.subject != "theory" or entry.item.section != section
                or len(entry.item.parts) != (1 if section == "A" else 2)
                or any(part.points != 5 for part in entry.item.parts)):
            raise ValueError("question type or subpart allocation conflicts with the official blueprint")


def _plan(seed):
    rules = RULES.model_dump()
    for attempt in range(128):
        items = {name: generate(name, (seed + attempt*97 + slot*17) % 2**32)
                 for slot, name in enumerate(ORDER)}
        entries = {name: VerifiedItem(item, {}) for name, item in items.items()}
        if not answer_position_warnings(rules, entries):
            return items, attempt
    raise ValueError("answer-position editorial budget exhausted")


def _scope(signature):
    if not signature.numbers:
        return [AST.validate_python({"op": "truth", "value": "TRUE"})]
    return [AST.validate_python({
        "op": "gt", "left": {"kind": "variable", "name": key},
        "right": {"kind": "quantity", "value": "0", "unit": unit},
    }) for key, unit in signature.numbers.items()]


def _register(registry, item, lead, revision, *, day):
    name = item.id
    atom_ref = Ref(id=f"atom-{name}", revision=revision)
    source_ref = Ref(id=f"source-{name}", revision=revision)
    recipe_ref = Ref(id=f"recipe-{name}", revision=revision)
    artifact_refs = [Ref(id=key, revision=revision) for key in ("exam-html", "quality-gates", "logic-verifier")]
    for ref in artifact_refs:
        registry.register_artifact(ref, artifact(ref.id))
    registry.register_evidence(source_ref, Evidence(
        origin="catalog", title=f"理論分野索引 {lead.code}", sha256=lead.pointer.input_sha256, catalog=lead.pointer))
    signature = Signature(numbers=signature_for(name))
    scope = _scope(signature)
    description = (" ".join(part.walkthrough for part in NUMERIC[name].parts)
                   if name in NUMERIC else CONCEPTS[name].explanation)
    registry.register_atom(atom_ref, Atom(
        origin="ai_analysis", author="Wave 1/2 candidate preparation", effective=Period(start=day),
        citations=[Citation(evidence=source_ref, locator=f"{lead.code} 分野・条件の確認候補")],
        signature=signature, conditions=scope, exception_status="unverified",
        # Linear Wave 0 atoms can store the scope. The generated physical equation
        # or Boolean model is evaluated by its attached specialist verifier.
        rule={"type": "numeric_rule" if name in NUMERIC else "attribute_comparison",
              **({} if name in NUMERIC else {"left_attribute": "condition", "right_attribute": "outcome"}),
              "description": description, "proposition": {"op": "truth", "value": "UNKNOWN"}},
    ))
    registry.register_recipe(recipe_ref, Recipe(
        implementation=name, implementation_sha256=recipe_sha256(name),
        author="Wave 1/2 candidate preparation", scope=method_for(name), signature=signature,
        input_constraints=scope, knowledge=[atom_ref], template=artifact_refs[0], verifiers=artifact_refs[1:],
    ))
    candidate_ref = Ref(id=f"candidate-{name}", revision=revision)
    report, saved = registry.generate(candidate_ref, recipe_ref, seed=item.seed, knowledge_date=day, rules=RULES)
    if saved != item:
        raise ValueError("registered recipe generated a different presentation")
    return candidate_ref, report["verdict"]


def prepare(directory, *, seed=20250831, catalog=None, registry_path=None, revision=1,
            day=date(2026, 12, 10)):
    if (catalog is None) != (registry_path is None):
        raise ValueError("catalog and registry paths must be provided together")
    directory = Path(directory)
    items, attempt = _plan(seed)
    if revision != 1:
        items = {name: item.model_copy(update={"revision": revision}) for name, item in items.items()}
    rules = RULES.model_dump()
    entries = {name: VerifiedItem(item, verify(item, rules)) for name, item in items.items()}
    check_blueprint(RULES, entries)
    if any(entry.result["status"] != "audit_pending" for entry in entries.values()):
        raise ValueError("fixed candidate failed local verification")
    pairs = [(a, b, compare(items[a], items[b])) for a, b in combinations(ORDER, 2)]
    if any(scores["class"] in ("exact", "variant") for _, _, scores in pairs):
        raise ValueError("fixed candidate contains a duplicate or numerical variant")

    registry = Registry(registry_path, catalog=catalog) if catalog else None
    analyzer = Analyzer(catalog) if catalog else None
    leads, decisions = [], {}
    for slot, name in enumerate(ORDER, 1):
        item = items[name]
        if analyzer:
            official_code = f"R7上-{item.section}{slot}"
            selected = list(analyzer.select(item, preferred=official_code))
            if not selected:
                raise ValueError(f"no original catalog reference for {item.topic}")
            leads.extend(lead.metadata(item) for lead in selected)
            ref, status = _register(registry, item, selected[0], revision, day=day)
            decisions[name] = {"ref": ref.model_dump(), "status": status}
        save_json(directory / "staged" / f"{name}.json", item.model_dump(mode="json"), immutable=True)

    write_atomic(directory / "blind.html", blind_review(rules, entries).encode(), immutable=True)
    summary = {
        "session": SESSION, "official": {"paper": PAPER, "answers": ANSWER}, "status": "independent-review-pending",
        "shape": {"A": 14, "mandatory_B": 2, "optional_B": 2, "select": 1, "maximum": 100},
        "seed": seed, "editorial_attempt": attempt, "revision": revision, "rules_sha256": digest(rules),
        "topic_counts": Counter(item.topic for item in items.values()),
        "kind_counts": Counter(item.kind for item in items.values()),
        "local_outcomes": Counter(entry.result["status"] for entry in entries.values()),
        "near_pairs": [{"a": a, "b": b, **scores} for a, b, scores in pairs if scores["class"] == "review"],
        "source_candidates": len(leads), "review_decisions": Counter(value["status"] for value in decisions.values()),
    }
    manifest = {"summary": summary, "rules": rules, "sources": leads, "decisions": decisions,
                "inputs": [{"question": f"Q{slot}", "item": name, "revision": item.revision,
                            "audit_sha256": audit_key(entries[name].result["hashes"]),
                            "input_sha256": digest(item.model_dump(mode="json"))}
                           for slot, (name, item) in enumerate(items.items(), 1)]}
    save_json(directory / "review-workspace.json", manifest, immutable=True)
    return summary
