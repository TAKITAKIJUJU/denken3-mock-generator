"""Local-only Phase 2 evidence. Never reads a registry, signs, or promotes content.

python -m denken3.phase2_review [--keep-private]
Only the scoring shape is from the recorded sitting. C sources are synthetic;
D is a fresh, unapproved instantiation of the existing revision-4 blueprint.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
from itertools import groupby
import json
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from .audit import audit_key
from .exam import ROOT, VerifiedItem, answer_position_warnings, blind_review, check_fixed
from .exam_session import THEORY
from .job import save_json
from .knowledge.workflow import artifact, recipe_sha256
from .models import Item, canonical, digest
from .schema2_release import project_question, schema2_versions
from .session_ledger import Sitting
from .theory import fixed
from .theory.generate import generate
from .theory.release import load_items
from .theory.similarity import compare
from .theory.skills import assembly_profile, demand, predictable_positions
from .verify import require_current_result, verify


SITTING = Sitting(year=2025, term="first", profile=THEORY)
# Independent synthetic references; no assertion that an actual exam slot
# contains this recipe. Unmodelled positions deliberately have no fallback.
# Values: implementation, original seed, changed-condition seed.
CASES = {
    "A1": ("capacitor-energy", 1, 2),
    "A5": ("loaded-divider", 1, 2),
    "A12": ("diode-direction", 1, 5),
    "B15": ("rl-loop-b", 1, 3),
    "B16": ("meter-calibration-load", 1, 2),
    "B17": ("capacitor-reconnection", 1, 2),
    "B18": ("summing-amplifier-limit", 1, 3),
}
FIXED_SEED = 20261213


def _position(slot):
    return slot["section"] + slot["number"]


def _verify(item, rules, slot, *, svg=None):
    Item.model_validate(item.model_dump())
    if (item.subject != THEORY.subject or item.section != slot["section"]
            or [p.points for p in item.parts] != slot["points"]):
        raise ValueError("slot_shape")
    result = verify(item, rules, supplied_svg=svg)
    if (result["status"] != "audit_pending" or not any(
            row["checker"] == "independent-solver" and row["status"] == "pass"
            for row in result["verification"])):
        raise ValueError("verification_failed")
    require_current_result(item, rules, result)
    return VerifiedItem(item, result)


@dataclass(frozen=True)
class Variant:
    origin: dict
    method: str
    changes: tuple[str, ...]
    item: Item
    question: dict


def _reference(position):
    if position not in CASES:
        raise ValueError("unmodelled_slot")
    name, seed, _ = CASES[position]
    rules = SITTING.rules()
    slot = next(slot for slot in rules["slots"] if _position(slot) == position)
    item = generate(name, seed, revision=4)
    original = project_question(_verify(item, rules, slot), slot)
    origin = {
        "kind": "modified", "status": "synthetic-match", "sitting": rules["sitting"],
        "position": position, "item": f"synthetic:{rules['sitting']}:{position}",
        "sourceVersion": digest([rules, slot, item.model_dump(mode="json"), original]),
        "recipeVersion": digest([name, item.recipe_version, item.revision, recipe_sha256(name)]),
    }
    return slot, item, original, origin


def _changes(source, item):
    if source.kind == "knowledge":
        return "case", ("stem",) if source.stem != item.stem else ()
    return "parameters", tuple(sorted(k for k in source.parameters
                                      if source.parameters[k] != item.parameters[k]))


def stage_variant(position, *, seed=None):
    """Generate a proposed variant, not an acceptance record."""
    slot, source, _, origin = _reference(position)
    name, _, example = CASES[position]
    item = generate(name, example if seed is None else seed, revision=4)
    method, changes = _changes(source, item)
    question = project_question(_verify(item, SITTING.rules(), slot), slot)
    return Variant(origin, method, changes, item, question)


def _shape(q):
    # Legacy MNA recipes use the target and measurement contract rather
    # than the editorial skill catalogue. Never infer empirical difficulty.
    return (q.topic, q.family, q.objective, q.kind, q.revision,
            [(p.id, p.prompt, p.depends_on, p.unit, p.metric, p.measurement) for p in q.parts])


def verify_variant(position, candidate):
    """Reconstruct the pinned source; independently check the submitted item and rendered bytes."""
    slot, source, original, origin = _reference(position)
    if canonical(candidate.origin) != canonical(origin):
        raise ValueError("origin_mismatch")
    item = candidate.item
    rules = SITTING.rules()
    entry = _verify(item, rules, slot, svg=candidate.question.get("figure"))
    # Also pin legacy MNA input, distractors and teaching to the correct generator.
    name, _, _ = CASES[position]
    if item != generate(name, item.seed, revision=4):
        raise ValueError("recipe_mismatch")
    if _shape(source) != _shape(item):
        raise ValueError("skill_or_structure_mismatch")
    question = project_question(entry, slot)
    if canonical(question) != canonical(candidate.question):
        raise ValueError("projection_mismatch")
    method, changes = _changes(source, item)
    if (not changes or (method, changes) != (candidate.method, candidate.changes)
            or compare(source, item)["class"] != "variant"
            or (original["stem"], original["figure"]) == (question["stem"], question["figure"])):
        raise ValueError("condition_change_missing")
    # Not just a different seed or shuffle. An answer *number* may be unchanged.
    for before, after in zip(original["parts"], question["parts"], strict=True):
        if (before["choices"][before["correct"]-1]["text"] == after["choices"][after["correct"]-1]["text"]
                or not after["lines"] or len(after["rationales"]) != 5 or not all(after["rationales"])
                or (item.kind == "numeric" and (not after["formula"] or before["lines"] == after["lines"]))):
            raise ValueError("unchanged_value_or_incomplete_explanation")
    skills = [item.objective] if item.circuit else list(demand(name).skills)
    return {"origin": origin, "method": method, "changes": list(changes), "seed": item.seed,
            "topic": item.topic, "skills": skills, "localHashes": entry.result["hashes"],
            "components": schema2_versions(question, rules), "audit": audit_key(entry.result["hashes"])}


def check_representatives(candidates):
    """Keys are destination slots, never inferred from a candidate's origin."""
    if not candidates.keys() <= CASES.keys():
        raise ValueError("unmodelled_slot")
    slots = [_position(slot) for slot in SITTING.rules()["slots"]]
    evidence = {key: verify_variant(key, candidates[key]) for key in slots if key in candidates}
    missing = [key for key in slots if key not in evidence]
    summary = {"type": "synthetic", "profile": SITTING.rules()["sitting"],
               "validated": len(evidence), "total": len(slots), "missing": missing,
               "fullSyntheticSitting": not missing, "realSourceCoverage": "not_measured",
               "realDelivery": "HOLD"}
    return summary, evidence


def _routes(rules, entries):
    warnings = answer_position_warnings(rules, entries)
    routes = []
    for optional in rules["select_one"]:
        keys = [*rules["mandatory"], optional]
        parts = [p for key in keys for p in entries[key].item.parts]
        positions = [next(i for i, c in enumerate(p.choices, 1) if c.id == p.answer) for p in parts]
        if len(parts) != THEORY.graded_targets or sum(p.points for p in parts) != THEORY.maximum:
            raise ValueError("route_scoring")
        routes.append({"graded": len(parts), "maximum": sum(p.points for p in parts),
                       "counts": [positions.count(i) for i in range(1, 6)],
                       "longestRun": max(sum(1 for _ in g) for _, g in groupby(positions)),
                       "warnings": warnings.get(optional, [])})
    return routes


def check_fixed_pack(directory):
    """Read staged D back, including both optional routes. This is not an approval."""
    manifest = json.loads((directory / "review-workspace.json").read_text())
    items = load_items(directory)
    rules = fixed.RULES_V4.model_dump()
    profile = SITTING.rules()
    planned, attempt = fixed._plan(FIXED_SEED, 4)
    if (items != planned or manifest["rules"] != rules or manifest["summary"]["seed"] != FIXED_SEED
            or manifest["summary"]["editorial_attempt"] != attempt
            or manifest["summary"]["status"] != "independent-review-pending"
            or manifest["summary"]["rules_sha256"] != digest(rules)):
        raise ValueError("fixed_version")
    entries, components = {}, []
    for (key, item), slot, record in zip(items.items(), profile["slots"], manifest["inputs"], strict=True):
        entry = _verify(item, rules, slot)
        if (record != {"question": "Q"+slot["number"], "item": key, "revision": item.revision,
                       "audit_sha256": audit_key(entry.result["hashes"]),
                       "input_sha256": digest(item.model_dump(mode="json"))}
                or (key in rules["select_one"]) != bool(slot["group"])):
            raise ValueError("fixed_binding")
        entries[key] = entry
        question = project_question(entry, slot)
        if any(not p["lines"] or len(p["rationales"]) != 5 or not all(p["rationales"])
               or (item.kind == "numeric" and not p["formula"]) for p in question["parts"]):
            raise ValueError("incomplete_teaching")
        components.append(schema2_versions(question, profile))
    fixed.check_blueprint(fixed.RULES_V4, entries)
    check_fixed(rules, entries)
    if (directory / "blind.html").read_bytes() != blind_review(rules, entries).encode():
        raise ValueError("blind_projection")
    routes = _routes(rules, entries)
    if any(route["warnings"] for route in routes) or predictable_positions(rules, items):
        raise ValueError("position_review_required")
    return {"profile": profile, "components": components, "routes": routes,
            "demand": assembly_profile(items), "topics": dict(Counter(i.topic for i in items.values()))}


def prepare_review(directory):
    directory = Path(directory)
    summary, evidence = check_representatives({key: stage_variant(key) for key in CASES})
    fixed.prepare(directory, seed=FIXED_SEED, revision=4)
    pack = check_fixed_pack(directory)
    fixed_summary = {"type": "local_candidate", "count": len(pack["components"]),
                     "topics": len(pack["topics"]), "routes": len(pack["routes"]),
                     "gradedPerRoute": THEORY.graded_targets, "minutes": THEORY.minutes,
                     "positionWarnings": sum(len(path["warnings"]) for path in pack["routes"]),
                     "review": "pending", "realDelivery": "HOLD"}
    report = {"C": summary, "D": fixed_summary}
    save_json(directory / "phase2-private-review.json", {
        "report": report, "variants": evidence, "fixed": pack,
        "dependencies": {name: artifact(name).sha256 for name in ("quality-gates", "logic-verifier", "exam-html")},
    }, immutable=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-private", action="store_true", help="retain a new ignored private review directory")
    args = parser.parse_args()
    if args.keep_private:
        base = ROOT / ".catalog-data"
        if base.is_symlink():
            raise ValueError("private_directory_symlink")
        base.mkdir(mode=0o700, exist_ok=True)
        directory = Path(mkdtemp(prefix="phase2-review-", dir=base))
        report = prepare_review(directory)
        report["packId"] = directory.name
    else:
        with TemporaryDirectory() as directory:
            report = prepare_review(directory)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
