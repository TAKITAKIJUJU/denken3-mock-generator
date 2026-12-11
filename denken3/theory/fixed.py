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
from .skills import assembly_profile, demand, predictable_positions, quality_flags, repeated_operations
from .knowledge_formats import make as make_knowledge

A = ("capacitor-energy", "plate-gap", "induction-turns", "magnetic-force", "loaded-divider", "ac-branch",
     "three-phase-delta", "rc-half-time", "meter-series", "meter-shunt", "semiconductor-carriers",
     "diode-direction", "logic-gate", "opamp-gain")
B_REQUIRED = ("three-phase-star", "meter-dual-range")
B_CHOICE = ("dielectric-insertion", "opamp-inverting")
ORDER = (*A, *B_REQUIRED, *B_CHOICE)
SESSION = "2025-08-31"
RULES = FixedRules(id="theory-r7-upper", title="理論 令和7年度上期形式",
                   mandatory=[*A, *B_REQUIRED], select_one=list(B_CHOICE), total_points=100)
A2 = ("capacitor-energy", "charge-sharing-loss", "magnetic-force", "coupled-ramp-heat",
      "loaded-source-inference", "bridge-rebalanced", "ac-compensation", "asymmetric-delta-line",
      "rc-polarity-switch", "voltmeter-loading-error", "semiconductor-carriers", "diode-direction",
      "logic-gate", "opamp-saturation-criterion")
B2_REQUIRED = ("floating-star-fault", "separate-meter-adapters")
B2_CHOICE = ("dielectric-two-boundaries", "opamp-inverting")
RULES_V2 = FixedRules(id="theory-r7-upper-r2", title="理論 令和7年度上期形式 改訂候補",
                      mandatory=[*A2, *B2_REQUIRED], select_one=list(B2_CHOICE), total_points=100)
A3 = ("charge-sharing-loss", "symbolic-gap-ratio", "magnetic-force", "coupled-ramp-heat",
      "loaded-divider", "bridge-rebalanced", "pulse-resistor-power", "asymmetric-delta-line",
      "rlc-frequency-change", "rc-trace-comparison", "carrier-completion", "diode-bias-transfer",
      "transistor-load-line", "ideal-circuit-statements")
B3_REQUIRED = ("delta-identify-reconnect", "meter-calibration-load")
B3_CHOICE = ("capacitor-reconnection", "summing-amplifier-limit")
RULES_V3 = FixedRules(id="theory-r7-upper-r3", title="理論 令和7年度上期形式 改訂候補",
                      mandatory=[*A3, *B3_REQUIRED], select_one=list(B3_CHOICE), total_points=100)
RULES_V4 = FixedRules(id="theory-r7-upper-r4", title="理論 令和7年度上期形式 revision 4",
                      mandatory=["capacitor-energy", *A3[1:], *B3_REQUIRED],
                      select_one=list(B3_CHOICE), total_points=100)
ACTIVE_REVISION = 4
BLUEPRINTS = {1: RULES, 2: RULES_V2, 3: RULES_V3, 4: RULES_V4}


def rules_for(revision):
    if revision not in BLUEPRINTS:
        raise ValueError("unsupported fixed campaign revision")
    return BLUEPRINTS[revision]


def order_for(rules):
    return (*rules.mandatory, *rules.select_one)


AST = TypeAdapter(Expression)


def check_blueprint(rules, entries):
    """Check the official scoring shape independently of the generic fixed assembler."""
    if rules not in BLUEPRINTS.values() or set(entries) != set(order_for(rules)):
        raise ValueError("fixed set differs from the registered official blueprint")
    expected_revision = next(revision for revision, profile in BLUEPRINTS.items() if rules == profile)
    if expected_revision >= 4 and repeated_operations(rules.model_dump(), {k:v.item for k,v in entries.items()}):
        raise ValueError("graded route repeats a substantive operation")
    for item_id, entry in entries.items():
        section = "A" if item_id in rules.mandatory[:14] else "B"
        if entry.item.revision != expected_revision:
            raise ValueError("problem revision differs from the fixed blueprint")
        if (entry.item.subject != "theory" or entry.item.section != section
                or len(entry.item.parts) != (1 if section == "A" else 2)
                or any(part.points != 5 for part in entry.item.parts)):
            raise ValueError("question type or subpart allocation conflicts with the official blueprint")


def _plan(seed, revision):
    blueprint = rules_for(revision)
    rules = blueprint.model_dump()
    for attempt in range(128):
        items = {name: generate(name, (seed + attempt*97 + slot*17) % 2**32, revision=revision)
                 for slot, name in enumerate(order_for(blueprint))}
        entries = {name: VerifiedItem(item, {}) for name, item in items.items()}
        if answer_position_warnings(rules, entries):
            continue
        if revision >= 3 and (predictable_positions(rules, items)
                                            or any(quality_flags(item)["far-outlier"] for item in items.values())):
            continue
        return items, attempt
    raise ValueError("answer-position editorial budget exhausted")


def _scope(signature):
    if not signature.numbers:
        return [AST.validate_python({"op": "truth", "value": "TRUE"})]
    return [AST.validate_python({
        "op": "gt", "left": {"kind": "variable", "name": key},
        "right": {"kind": "quantity", "value": "0", "unit": unit},
    }) for key, unit in signature.numbers.items()]


def _register(registry, item, lead, revision, artifact_refs, *, day, rules):
    name = item.id
    atom_ref = Ref(id=f"atom-{name}", revision=revision)
    source_ref = Ref(id=f"source-{name}", revision=revision)
    recipe_ref = Ref(id=f"recipe-{name}", revision=revision)
    registry.register_evidence(source_ref, Evidence(
        origin="catalog", title=f"理論分野索引 {lead.code}", sha256=lead.pointer.input_sha256, catalog=lead.pointer))
    signature = Signature(numbers=signature_for(name))
    scope = _scope(signature)
    if name in NUMERIC:
        description = " ".join(part.walkthrough for part in NUMERIC[name].parts)
    elif name in CONCEPTS:
        description = CONCEPTS[name].explanation
    else:
        description = make_knowledge(name, item.seed, revision=item.revision)[1][0].explanation[0]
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
    report, saved = registry.generate(candidate_ref, recipe_ref, seed=item.seed, knowledge_date=day, rules=rules,
                                      presentation_revision=item.revision if item.revision != revision else None)
    if saved != item:
        raise ValueError("registered recipe generated a different presentation")
    return candidate_ref, report["verdict"]


def prepare(directory, *, seed=20250831, catalog=None, registry_path=None, revision=1,
            day=date(2026, 12, 10)):
    if (catalog is None) != (registry_path is None):
        raise ValueError("catalog and registry paths must be provided together")
    if registry_path and revision != ACTIVE_REVISION:
        raise ValueError("only the active fixed revision can be registered")
    directory = Path(directory)
    blueprint = rules_for(revision)
    order = order_for(blueprint)
    items, attempt = _plan(seed, revision)
    rules = blueprint.model_dump()
    entries = {name: VerifiedItem(item, verify(item, rules)) for name, item in items.items()}
    check_blueprint(blueprint, entries)
    if any(entry.result["status"] != "audit_pending" for entry in entries.values()):
        raise ValueError("fixed candidate failed local verification")
    pairs = [(a, b, compare(items[a], items[b])) for a, b in combinations(order, 2)]
    if any(scores["class"] in ("exact", "variant") for _, _, scores in pairs):
        raise ValueError("fixed candidate contains a duplicate or numerical variant")

    registry = Registry(registry_path, catalog=catalog) if catalog else None
    analyzer = Analyzer(catalog) if catalog else None
    closest = analyzer.closest_wording(items.values()) if analyzer and revision == ACTIVE_REVISION else {}
    if any(score >= 0.85 for score in closest.values()):
        raise ValueError("candidate wording is too close to an existing catalog question")
    artifact_refs = []
    candidates = {}
    if registry:
        with registry.transaction(write=False) as db:
            candidates = {row["id"]: row for row in db.execute("""
                SELECT r.id,r.revision,json_extract(r.body,'$.rules_sha256') AS rules_sha
                FROM heads h JOIN records r USING (id,revision)
                WHERE r.kind='problem'
            """)}
            prior_artifacts = {row["id"]: row for row in db.execute("""
                SELECT r.id,r.revision,r.sha256 FROM heads h
                JOIN records r USING (id,revision)
                WHERE r.kind IN ('template','verifier')
            """)}
        for key in ("exam-html", "quality-gates", "logic-verifier"):
            value = artifact(key)
            prior = prior_artifacts.get(key)
            number = 1 if not prior else prior["revision"] + (prior["sha256"] != digest(value.model_dump(mode="json")))
            ref = Ref(id=key, revision=number)
            registry.register_artifact(ref, value)
            artifact_refs.append(ref)

    leads, decisions = [], {}
    for slot, name in enumerate(order, 1):
        item = items[name]
        if analyzer:
            official_code = f"R7上-{item.section}{slot}"
            needs = demand(name).skills if revision == ACTIVE_REVISION else ()
            selected = list(analyzer.select(item, preferred=official_code, needs=needs))
            if not selected:
                raise ValueError(f"no original catalog reference for {item.topic}")
            if revision == ACTIVE_REVISION and any(
                    lead.metadata(item)["masked_text_similarity"] >= 0.85 for lead in selected):
                raise ValueError("candidate presentation is too close to the source lead")
            leads.extend(lead.metadata(item) for lead in selected)
            prior = candidates.get(f"candidate-{name}")
            record_revision = 1 if not prior else prior["revision"] + (prior["rules_sha"] != digest(rules))
            ref, status = _register(registry, item, selected[0], record_revision, artifact_refs,
                                    day=day, rules=blueprint)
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
        "replacement_count": sum(name not in ORDER for name in order),
        "source_candidates": len(leads), "review_decisions": Counter(value["status"] for value in decisions.values()),
    }
    if revision >= 3:
        summary["demand_profile"] = assembly_profile(items)
        summary["schematics_and_plots"] = sum(bool(entry.result["figure"]) for entry in entries.values())
        if analyzer:
            summary["catalog_skills"] = analyzer.coverage()
            summary["catalog_masked_max"] = round(max(closest.values()), 4)
    manifest = {"summary": summary, "rules": rules, "sources": leads, "decisions": decisions,
                "inputs": [{"question": f"Q{slot}", "item": name, "revision": item.revision,
                            "audit_sha256": audit_key(entries[name].result["hashes"]),
                            "input_sha256": digest(item.model_dump(mode="json"))}
                           for slot, (name, item) in enumerate(items.items(), 1)]}
    save_json(directory / "review-workspace.json", manifest, immutable=True)
    return summary
