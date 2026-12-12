"""Assemble a private practice allowlist from frozen inputs and independently matched receipts."""

from collections import Counter
from datetime import date
from hashlib import sha256

from pydantic import TypeAdapter

from .audit import BlindResponse
from .exam import public_item
from .joint_next12_v1 import FROZEN_PILOT_THEORY_ID, JOINT9_FROZEN_IDS, REJECTED_OLD_PILOT_HASHES
from .joint_next12_v1.presentation import joint_svg, normalized_parts
from .knowledge.models import Ref
from .knowledge.workflow import Registry
from .models import Item, canonical
from .personal_intake import SUBJECTS, latest_items, old_items, read_json, verify_manifest
from .personal_practice import validate_courses
from .subject_audit import intake
from .subject_candidates import verify_candidate
from .theory.explanation_review import review_questions
from .theory.release import load_items

LAW_CALCULATIONS = ("facility-feeder-limit", "facility-load-shutdown", "coincident-demand")


def _choice(option):
    return {"text": option.get("text") or "", "cells": option.get("cells") or [],
            "math": str(option.get("math") or "")}


def _question(view, audit_hash, source, parts):
    return {"number": view.get("number", ""), "stem": view["stem"],
            "figure": str(joint_svg(view["figure"])),
            "solution_figure": str(joint_svg(view.get("solution_figure"))),
            "proof": {"digest": audit_hash, "source": source, "status": "ai-pass-personal"},
            "parts": parts}


def _part(shown, points, position, lines, reasons=(), formula=""):
    return {"number": shown["number"], "prompt": shown["prompt"],
            "columns": list(shown["columns"] or []), "choices": [_choice(c) for c in shown["choices"]],
            "points": points, "correct": position, "lines": list(lines),
            "rationales": list(reasons), "formula": str(formula)}


def _describe(item):
    return {"id": item.id, "family": item.family, "subject": item.subject, "topic": item.topic,
            "edition": str(item.revision), "level": "foundation-standard", "section": item.section}


def theory(root, audits, catalog, inventory=None):
    path = root / "integration/r2-readback"
    questions = review_questions(path / "candidate", path / "audit-receipt.json", path / "freeze.json", revised=True)
    review = read_json(audits / "theory-r4-explanation-v2-audit.json")
    lookup = {(r["question"], r["part_number"]): r for r in review}
    if len(questions) != 18 or len(review) != len(lookup) or len(lookup) != 22:
        raise ValueError("theory edition 2 audit is incomplete")
    original = read_json(path / "freeze.json")
    registry_path = path / "registry.sqlite3"
    if not registry_path.is_file():
        raise ValueError("missing fixed theory lineage registry")
    registry = Registry(registry_path, catalog=catalog)
    with registry.transaction(write=False) as db:
        for frozen in original["inputs"]:
            rows = db.execute("""SELECT id, revision FROM records WHERE kind='problem'
                                  AND json_extract(body,'$.input_sha256')=?""",
                              (frozen["input_sha256"],)).fetchall()
            if len(rows) != 1:
                raise ValueError("frozen theory lineage binding is missing or ambiguous")
            ref = Ref(**dict(rows[0]))
            candidate = registry._payload(registry._active(db, ref, kind="problem"))
            if candidate.audit_input_sha256 != frozen["audit_sha256"]:
                raise ValueError("frozen theory lineage hash differs")
            registry._validate_chain(db, ref, date.today(), candidate.legal_context)
    known = load_items(path / "candidate") if inventory is not None else {}
    ready = []
    for q, frozen in zip(questions, original["inputs"], strict=True):
        parts = []
        for p in q["parts"]:
            row = lookup[q["number"], p["number"]]
            if (row["verdict"] != "pass" or row["audit_input_hash"] != q["hash"]
                    or row["explanation_hash"] != p["review_hash"]):
                raise ValueError("theory edition 2 audit does not match")
            parts.append(_part(p, 5, p["answer"], p["lines"], p["rationales"], p["formula"]))
        ready.append(_question(q, frozen["audit_sha256"], "frozen-first", parts))
        if inventory is not None:
            inventory[frozen["audit_sha256"]] = _describe(known[q["id"]])
    return ready


def subject_paper(root, audits, subject, inventory=None, *, teaching=False):
    if subject == "power":
        from .power_revision2 import FAMILIES, SLOTS
        audit = audits / "power-r7-upper-r2-audit.json"
    else:
        from .law_fixed import FAMILIES, SLOTS
        audit = audits / "law-r7-upper-fixed-audit.json"
    workspace = root / "audit-next" / f"{subject}-fixed-20250831"
    responses = TypeAdapter(list[BlindResponse]).validate_python(read_json(audit))
    matched = intake(workspace, subject, responses)
    rules = read_json(workspace / "workspace.json")["rules"]
    if len(matched) != len(SLOTS):
        raise ValueError("first fixed paper audit is incomplete")
    ready, excluded = [], []
    for index, (name, points) in enumerate(SLOTS, 1):
        number = f"Q{index}"
        report = matched[number]
        response = report["response"]
        if (not report["answer_agrees"] or response["confidence"] == "low"
                or any(not defect.startswith("軽微：") for defect in response["defects"])
                or (subject == "law" and name not in LAW_CALCULATIONS)):
            excluded.append(response["audit_input_hash"])
            continue
        item = Item.model_validate_json((workspace / "staged" / f"{name}.json").read_bytes())
        entry = verify_candidate(item, FAMILIES[name], points, rules)
        view = public_item(entry) | {"number": number}
        enriched = []
        if teaching:
            from .personal_worked_examples import worked
            enriched = worked(item, FAMILIES[name], response["independent_answer"])
        parts = []
        for i, (shown, part, answer) in enumerate(
            zip(view["parts"], item.parts, response["independent_answer"], strict=True)
        ):
            lines, reasons, formula = (enriched[i] if enriched else
                                       (part.explanation, [c.rationale for c in part.choices], ""))
            parts.append(_part(shown, part.points, answer, lines, reasons, formula))
        ready.append(_question(view, response["audit_input_hash"], "frozen-first", parts))
        if inventory is not None:
            inventory[response["audit_input_hash"]] = _describe(item)
    return ready, excluded


def joint_question(family, item, *, teaching=False):
    source = ("joint9-v2" if family in JOINT9_FROZEN_IDS else
              "pilot-frozen" if family == FROZEN_PILOT_THEORY_ID else "next14")
    count = len(item["answer"])
    reasons = item.get("distractor_reasons", {})
    solution = item.get("solution") or item.get("explanation") or ""
    parts = []
    updated = ()
    if teaching:
        from .personal_teaching import explanations
        updated = explanations(family, item)
    for p, correct in zip(normalized_parts(item), item["answer"], strict=True):
        key = chr(96 + p["number"])
        part = p | {"number": f"({key})" if count > 1 else ""}
        explanations = reasons.get(key, {}) if count > 1 else reasons
        part_reasons = [explanations.get(str(i), "") for i in range(1, 6)] if explanations else []
        lines = solution.splitlines() if isinstance(solution, str) else list(solution)
        formula = ""
        if updated:
            lines, part_reasons, formula = updated[p["number"] - 1]
        parts.append(_part(part, 1, correct, lines, part_reasons, formula))
    view = {"stem": item["prompt"], "figure": item["figure_svg"]}
    return _question(view, item["audit_input_hash"], source, parts)


def build(root, inputs, *, catalog, teaching=False, inventory=None):
    """Use the private validated extracts, along with existing frozen workspace assets."""
    pack = inputs / "pack"
    audits = inputs / "06"
    first_manifest = read_json(audits / "audit-manifest.json")
    verify_manifest(audits, [dict(path=k, size=v["bytes"], sha256=v["sha256"])
                             for k, v in first_manifest["files"].items()], manifest_name="audit-manifest.json")
    thawed, new = latest_items(
        inputs / "blind14", inputs / "08", next(pack.glob("09_*")),
        next((inputs / "01/private_ledger").glob("*.json")),
        inputs / "01/blind_audit/blind_audit_next14.zip", next(pack.glob("08_*")),
    )
    pilot = read_json(inputs / "02/private_ledger/pilot_fixed_private_ledger.json")
    earlier, old = old_items(root / "joint9-v2/accepted-receipt.json",
                             pilot["primary_records"][FROZEN_PILOT_THEORY_ID],
                             next((inputs / "03").glob("01_*")), inputs / "blind3/theory-pilot-blind.html")
    power, power_excluded = subject_paper(root, audits, "power", inventory, teaching=teaching)
    law, law_excluded = subject_paper(root, audits, "law", inventory, teaching=teaching)
    courses = []

    def add(label, note, questions, seconds, *, optional=(), shuffled=False):
        if questions:
            courses.append(dict(label=label, note=note, questions=questions, seconds=seconds,
                                optional=list(optional), shuffled=shuffled))

    add("理論 第1回固定模試", "90分・100点。問17・問18は片方を選択。解説版2。",
        theory(root, audits, catalog, inventory), 90 * 60, optional=(16, 17))
    if not power_excluded and len(power) == 17:
        add("電力 第1回固定模試", "90分・100点。B問題はすべて必須。", power, 90 * 60)
    elif power:
        add("電力 第1回・監査適合問題の演習", "照合が完了した問題を元の配点で採点します。", power, 90 * 60)
    add("法規 第1回・施設管理計算", "令和7年度上期形式から法令に依存しない計算問題を収録。"
        "対象回の法令基準日は未確認です。元の配点を使う部分演習です。", law, 20 * 60)
    counts = {}
    for label, subject in SUBJECTS.items():
        if inventory is not None:
            from .practice_assembly import describe_joint
            for family, item in (earlier | thawed).items():
                if item["subject"] == label:
                    inventory[item["audit_input_hash"]] = describe_joint(family, subject, item)
        drills = [joint_question(f, item, teaching=teaching) for f, item in (earlier | thawed).items() if item["subject"] == label]
        counts[subject] = len(drills)
        add(f"{label} 共同作問シャッフル演習",
            f"監査が一致した固定実体 {len(drills)} 問。各解答欄1点。開始ごとに出題順をシャッフルします。",
            drills, max(10, len(drills) * 4) * 60, shuffled=True)
    old_hashes = {r["family"]: r["audit_input_hash"] for r in read_json(root / "joint9-v2/accepted-receipt.json")}
    new_hashes = {r["family_id"]: r["audit_input_hash"] for r in
                  read_json(inputs / "blind14/audit_targets.json")["targets"]}
    excluded = set(power_excluded + law_excluded) | set(REJECTED_OLD_PILOT_HASHES)
    excluded |= {old_hashes[f] for f in old_hashes if old[f] != "pass"}
    excluded |= {new_hashes[f] for f in new_hashes if new[f] != "pass"}
    document = {"schema": "personal-mvp-v1", "courses": courses, "revoked": sorted(excluded)}
    seal = sha256(canonical(document)).hexdigest()
    validate_courses(document, seal)
    return document, seal, {"latest": dict(Counter(new.values())), "legacy": dict(Counter(old.values())),
                           "drills": counts, "first_law_excluded": len(law_excluded),
                           "first_power_excluded": len(power_excluded)}


def main():
    import argparse
    import json
    import os
    from pathlib import Path

    from .personal_web import offline_page

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("catalog", "private_root", "verified_extract", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--teaching-revision-2", action="store_true")
    args = parser.parse_args()
    if ".catalog-data" not in args.output.resolve().parts:
        parser.error("choose a new output directory below .catalog-data")
    os.umask(0o077)
    document, seal, report = build(args.private_root, args.verified_extract, catalog=args.catalog,
                                   teaching=args.teaching_revision_2)
    page = offline_page(validate_courses(document, seal), seal)
    args.output.mkdir(mode=0o700)
    (args.output / "allowlist.json").write_bytes(canonical(document))
    (args.output / "seal.txt").write_text(seal + "\n")
    (args.output / "personal-practice.html").write_bytes(page)
    (args.output / "intake-summary.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
