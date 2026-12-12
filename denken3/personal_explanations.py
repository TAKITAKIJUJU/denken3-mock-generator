"""Attach an explanation patch only to its independently audited personal-practice instance."""

import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from pathlib import Path, PurePosixPath
from zipfile import ZipFile
import io
import json
import math
import os
import re
import unicodedata

from .catalog.checkpoint import _decode_json
from .choices import numeric_issue, shown_number
from .circuits import SVG
from .exam import trusted
from .models import canonical, digest
from .paper_two import readback
from .personal_build import _part, _question
from .personal_intake import read_json
from .personal_web import offline_page
from .practice_assembly import LABELS, PracticeBank
from .practice_state import read_seal
from .theory.similarity import compare

TIERS = {"ready": "patch-normal", "practice_only": "patch-basic"}
BLIND_ROUTE = "追加ブラインド監査"
REUSED_ROUTE = "既存監査を再利用・既知指摘維持"
HOLD_ROUTE = "HOLD・修訂後に再監査"
NO_LAW = "直接の条文依存なし"


def _digest_bytes(data):
    return sha256(data).hexdigest()


def _archive(raw):
    with ZipFile(io.BytesIO(raw)) as bundle:
        files = bundle.infolist()
        if not 0 < len(files) <= 32 or sum(f.file_size for f in files) > 12_000_000:
            raise ValueError("unexpected explanation archive size")
        result = {}
        for info in files:
            name = info.filename
            if (PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts
                    or "\\" in name or name in result or info.is_dir() or info.external_attr >> 28 not in {0, 8}):
                raise ValueError("unsafe explanation archive member")
            result[name] = bundle.read(info)  # ZipFile checks CRC on read.
    return result


def _json(files, name):
    return _decode_json(files[name])


def _verify(files, manifest, *, exempt=()):
    if set(files) != set(manifest) | set(exempt) or not manifest:
        raise ValueError("explanation archive has unexpected or missing files")
    for name, meta in manifest.items():
        if meta.get("sha256") != _digest_bytes(files[name]) or meta.get("bytes") != len(files[name]):
            raise ValueError("explanation archive hash or size differs")


def _index(rows, key):
    result = {key(row): row for row in rows}
    if len(result) != len(rows):
        raise ValueError("duplicate explanation audit entry")
    return result


def _read_package(package):
    outer = _archive(package.read_bytes())
    _verify(outer, _json(outer, "manifest.json")["members"], exempt=("manifest.json",))
    patch = _archive(outer["01_explanation_patch.zip"])
    audit = _archive(outer["02_audit_reference_pack.zip"])
    for bundle in (patch, audit):
        _verify(bundle, _json(bundle, "manifest.json")["members"], exempt=("manifest.json",))

    locked = _archive(audit["01_stage1_locked.zip"])
    reviewed = _archive(audit["02_stage2_review.zip"])
    private = _archive(audit["03_private_reference.zip"])
    blind = _archive(audit["05_blind_input.zip"])
    lock = _json(locked, "sha256_lock_manifest.json")
    review = _json(reviewed, "sha256_stage2_manifest.json")
    _verify(locked, lock["locked_outputs"], exempt=("sha256_lock_manifest.json", "SHA256SUMS.txt"))
    _verify(reviewed, review["stage2_outputs"], exempt=("sha256_stage2_manifest.json", "SHA256SUMS.txt"))
    _verify(blind, _json(blind, "manifest.json")["members"], exempt=("manifest.json",))
    _verify({k: v for k, v in blind.items() if k != "manifest.json"}, lock["verified_inputs"])
    if (lock["encrypted_stage2_archive_opened"] is not False
            or lock["encrypted_stage2_archive_sha256"] != _digest_bytes(blind["02_after_lock/照合・解説レビュー.zip.gpg"])
            or not review["stage1_locked_files_unchanged"]
            or review["stage1_zip_sha256"] != _digest_bytes(audit["01_stage1_locked.zip"])
            or review["decrypted_source_sha256"] != {k: _digest_bytes(v) for k, v in private.items()}
            or _json(audit, "04_audit_scope.json") != _json(blind, "01_blind/監査範囲.json")):
        raise ValueError("locked audit, scope or decrypted reference differs")
    scope = _index(_json(audit, "04_audit_scope.json"), lambda row: row["id"])
    reference = _index(_json(private, "answer_and_explanation_review.json"), lambda row: row["id"])
    proofs = _index([row for s in LABELS for row in _json(locked, f"{s}.json")], lambda row: row["question"])
    patches = _index(_json(patch, "explanation_patch.json"), lambda row: row["id"])
    reconcile = _index(_json(reviewed, "reconciliation.json")["items"], lambda row: row["question"])
    explanation_review = _json(reviewed, "explanations.json")
    reviewed_drafts = _index(explanation_review["items"], lambda row: row["question"])
    prior = _index(_json(patch, "existing62_inventory.json"), lambda row: row["id"])
    numeric = _index(_json(patch, "verification.json")["numeric_recalculation_log"],
                     lambda row: (row["id"], row["part"]))
    reviewed_ids = {k for k, row in scope.items() if row["route"] == BLIND_ROUTE}
    if (len(scope) != 96 or set(scope) != set(reference) or len(prior) != 62
            or set(prior) != {k for k, row in scope.items() if row["route"] == REUSED_ROUTE}
            or set(patches) != reviewed_ids or set(proofs) != reviewed_ids or set(reconcile) != reviewed_ids
            or set(reviewed_drafts) != reviewed_ids or explanation_review["stage1_independent_answers_modified"]
            or explanation_review["source_file_sha256"] != _digest_bytes(private["answer_and_explanation_review.json"])
            or any(scope[k] != {f: row[f] for f in scope[k]} for k, row in prior.items())):
        raise ValueError("explanation scope and audit coverage differ")
    for key, verdict in reviewed_drafts.items():
        if (verdict["reconciliation_match"] is not True or verdict["audit_input_hash"] != reference[key]["input_hash"]
                or verdict["subject"] != scope[key]["subject"]
                or verdict["explanation_revision_sha256"] != reference[key]["explanation_revision_sha256"]):
            raise ValueError("pre-patch explanation review differs from its frozen reference")
    return scope, reference, proofs, reconcile, patches, numeric


def _positions(item):
    return [next(i for i, c in enumerate(p.choices, 1) if c.id == p.answer) for p in item.parts]


def _draft(item, view):
    return [{"part": shown["number"] or "(単問)", "points": p.points, "lines": p.explanation,
             "choice_reasons": [c.rationale for c in p.choices]}
            for p, shown in zip(item.parts, view["parts"], strict=True)]


def _content_hash(view):
    return digest([view["stem"], str(view["figure"]), [
        (p["prompt"], p["columns"], sorted(digest([str(c["text"]), c["cells"], str(c["math"] or "")])
                                           for c in p["choices"])) for p in view["parts"]
    ]])


def _answers(value):
    values = value if isinstance(value, list) else [value]
    if not values or any(type(x) is not int or not 1 <= x <= 5 for x in values):
        raise ValueError("invalid independent option index")
    return values


def _valid_lines(lines):
    return (isinstance(lines, list) and bool(lines) and all(
        isinstance(s, str) and s.strip() and not re.search(r"<[!/A-Za-z][^>]*>|\\[A-Za-z]+", s)
        and all(unicodedata.category(c) not in {"Cc", "Cf", "Cs"} for c in s) for s in lines))


def _bind_patch(row, ref, audit, reconciliation, candidate, view, check_log):
    item = candidate.item
    old = _draft(item, view)
    if (row["input_hash"] != ref["input_hash"] or ref["input_hash"] != audit["audit_input_hash"]
            or view["hash"] != row["input_hash"] or item.subject != audit["subject"]
            or reconciliation["subject"] != item.subject or reconciliation["audit_input_hash"] != view["hash"]
            or reconciliation["reference_input_hash"] != view["hash"]
            or row["previous_explanation_revision_sha256"] != digest(old)
            or ref["explanation_revision_sha256"] != digest(old)
            or reconciliation["explanation_revision_sha256"] != digest(old)
            or reconciliation["subquestion_order_match"] is not True
            or reconciliation["matched_targets"] != len(old)
            or len(old) != audit["target_count"] or len(old) != reconciliation["target_count"]):
        raise ValueError("patch or audit revision differs")
    positions = _positions(item)
    if any(_answers(answer) != positions for answer in (
            audit["independent_answer"], ref["selected_numbers"], reconciliation["stage1_independent_answer"],
            reconciliation["stage2_reference_answer"])):
        raise ValueError("audited choice positions differ")

    category = row["status"]
    if category == "hold_question":
        if row["draft"] is not None:
            raise ValueError("held patch includes a draft")
        return None
    if category not in TIERS or ref["law_reference_state"] != "no-direct-statutory-basis" or ref["legal_evidence"]:
        raise ValueError("patch lacks a personal practice disposition")
    if audit["verdict"] != "pass":
        raise ValueError("personal practice requires a matching independent pass")
    parts = []
    for p, shown, previous, updated, pos in zip(
        item.parts, view["parts"], old, row["draft"], positions, strict=True,
    ):
        if (updated["part"] != previous["part"] or updated["points"] != previous["points"]
                or not _valid_lines(updated["lines"]) or not _valid_lines(updated["choice_reasons"])
                or len(updated["choice_reasons"]) != 5):
            raise ValueError("explanation part or format differs")
        log = check_log.get((row["id"], updated["part"]))
        if p.expected is not None:
            closest = float(Fraction(shown_number(p.choices[pos - 1], p.places, p.significant)))
            if (numeric_issue(p) or log is None or log["expected_1based_choice"] != pos
                    or log["matches_reference_key"] is not True
                    or not math.isclose(closest, log["closest_option_value"], rel_tol=1e-8, abs_tol=1e-10)
                    or not math.isclose(float(Fraction(p.expected)), log["recalculated_value"], rel_tol=1e-4, abs_tol=1e-9)):
                raise ValueError("worked calculation differs from verified target")
        elif log is not None:
            raise ValueError("unexpected numeric evidence on a knowledge target")
        parts.append(_part(shown, p.points, pos, updated["lines"], updated["choice_reasons"]))
    return _question(view | {"solution_figure": trusted(candidate.result["solution_figure"], SVG, "svg")},
                     view["hash"], TIERS[category], parts)


def _load_candidates(frozen, latest, scope, references):
    matched = {}
    for edition, root in (("frozen", frozen), ("latest", latest)):
        for subject in LABELS:
            try:
                entries, views = readback(root / f"new-{subject}", subject)
            except (ValueError, OSError, KeyError, TypeError):
                # No candidate in this campaign can be tied to the audited
                # render until the frozen workspace is consistent.
                continue
            available = {v["hash"]: (e, v) for e, v in zip(entries.values(), views, strict=True)}
            expected = {k for k, row in scope.items() if (row["edition"], row["subject"]) == (edition, subject)}
            for k in expected:
                key = references[k]["input_hash"]
                if key in available:
                    matched[k] = available[key]
    return matched


def _reference_matches(ref, scope, candidate, view):
    item = candidate.item
    return (ref["edition"] == scope["edition"] and ref["original_question"] == view["number"]
            and view["hash"] == ref["input_hash"] and ref["selected_numbers"] == _positions(item)
            and ref["content_hash_ignoring_choice_order"] == _content_hash(view)
            and ref["draft"] == _draft(item, view) and ref["explanation_revision_sha256"] == digest(ref["draft"])
            and bool(ref["legal_evidence"]) == (scope["legal_status"] != NO_LAW))


def _course_groups(ids, adjacency):
    groups = []
    for key in sorted(ids):
        group = next((g for g in groups if len(g) < 6 and all(frozenset((key, v)) not in adjacency for v in g)), None)
        if group is None:
            group = []
            groups.append(group)
        group.append(key)
    return groups


def build(package, baseline, baseline_history_seal, frozen, latest, enemy_groups):
    scope, reference, audits, reconcile, patches, numeric = _read_package(package)
    current = _load_candidates(frozen, latest, scope, reference)
    inventory_seal, allowlist_seal = read_seal(baseline / "seal.json")
    doc = read_json(baseline / "allowlist.json")
    inventory = read_json(baseline / "inventory.json")
    original = PracticeBank(doc, allowlist_seal, inventory, inventory_seal)
    teaching_ledger = read_json(baseline / "teaching-ledger.json")
    seen = set(original.members)
    current_drafts = {q["proof"]["digest"]: q["parts"] for c in doc["courses"] for q in c["questions"]}
    counts = Counter()
    pending = set(doc["revoked"])
    accepted = {}
    statuses = []
    for key in sorted(scope):
        ref = reference[key]
        entry = current.get(key)
        valid_source = entry is not None and _reference_matches(ref, scope[key], *entry)
        status = scope[key]["route"]
        if key not in patches:
            if status == HOLD_ROUTE or scope[key]["legal_status"] != NO_LAW or not valid_source:
                pending.add(ref["input_hash"])
            if status == REUSED_ROUTE:
                counts["unpatched_review_scope"] += 1
                live = current_drafts.get(ref["input_hash"])
                if live is not None:
                    counts["unpatched_already_live"] += 1
                elif valid_source and all(len(p["lines"]) <= 2 for p in ref["draft"]):
                    counts["unpatched_candidate_draft_short"] += 1
                elif not valid_source:
                    counts["unpatched_candidate_unconfirmed"] += 1
            continue
        patch = patches[key]
        try:
            if not valid_source or scope[key]["legal_status"] != NO_LAW:
                raise ValueError("frozen content or legal scope differs")
            if ref["input_hash"] in pending or ref["input_hash"] in seen:
                raise ValueError("patch is revoked or already in the personal bank")
            question = _bind_patch(patch, ref, audits[key], reconcile[key], *entry, numeric)
        except (ValueError, KeyError, TypeError, ArithmeticError):
            status = "isolated"
            pending.add(ref["input_hash"])
        else:
            status = patch["status"]
            if question is None:
                pending.add(ref["input_hash"])
            else:
                accepted[key] = question
        counts[status] += 1
        counts[f"{status}_targets"] += audits[key]["target_count"]
        record = {"id": key, "input_hash": ref["input_hash"], "status": status}
        if key in accepted:
            revised = [{"part": p["number"] or "(単問)", "points": p["points"], "lines": p["lines"],
                        "choice_reasons": p["rationales"]} for p in accepted[key]["parts"]]
            record |= {"previous_explanation_revision_sha256": ref["explanation_revision_sha256"],
                       "explanation_revision_sha256": digest(revised)}
        statuses.append(record)

    adjacency = set()
    for group in enemy_groups:
        if (not isinstance(group, list) or len(group) < 2 or len(set(group)) != len(group)
                or any(key not in patches or patches[key]["status"] != "ready" for key in group)
                or len({scope[key]["subject"] for key in group}) != 1):
            raise ValueError("invalid editorial conflict group")
        adjacency.update(frozenset(pair) for pair in combinations(group, 2))
    for a,b in combinations(accepted, 2):
        if (scope[a]["subject"] == scope[b]["subject"] and compare(current[a][0].item, current[b][0].item)["class"]
                in {"exact", "variant", "review"}):
            adjacency.add(frozenset((a,b)))

    appended = Counter()
    for subject, label in LABELS.items():
        for kind, title in (("ready", "追加通常演習"), ("practice_only", "基礎練習")):
            ids = [key for key in accepted if scope[key]["subject"] == subject and patches[key]["status"] == kind]
            for index, group in enumerate(_course_groups(ids, adjacency), 1):
                courses = [accepted[key] for key in group]
                note = (f"全{len(group)}問の部分演習です。掲載された問題を元の配点で採点します。"
                        if kind == "ready" else "基礎練習専用の部分演習です。通常編成には入りません。")
                if subject == "law":
                    note += "施設管理計算のみを収録しています。"
                doc["courses"].append(dict(label=f"{label} {title} {index}", note=note, seconds=max(10, len(group)*5)*60,
                                           questions=courses, optional=[], shuffled=False))
                appended[subject] += 1

    for key, q in accepted.items():
        item = current[key][0].item
        audit = audits[key]
        scope_level = ("foundation-standard" if patches[key]["status"] == "practice_only"
                       or audit["quality"]["difficulty_1to5"] <= 2 else "standard-applied")
        digest_key = q["proof"]["digest"]
        inventory["members"][digest_key] = {"id": item.id, "family": item.family, "subject": item.subject,
                                            "topic": item.topic, "edition": f"personal-{digest_key[:16]}",
                                            "level": scope_level, "section": item.section}
        for i, p in enumerate(q["parts"], 1):
            teaching_ledger.append({"input": digest_key, "part": i, "edition": 2, "status": "audited-patch",
                                    "sha256": digest({k:p[k] for k in ("lines", "rationales", "formula")})})
    inventory["enemies"].extend(sorted(sorted(accepted[v]["proof"]["digest"] for v in pair)
                                        for pair in adjacency if pair <= accepted.keys()))
    doc["revoked"] = sorted(pending)
    if seen & pending:
        raise ValueError("existing live bank overlaps held data")
    allowlist_seal = digest(doc)
    inventory["allowlist"] = allowlist_seal
    inventory_seal = digest(inventory)
    merged = PracticeBank(doc, allowlist_seal, inventory, inventory_seal)
    seal = {"allowlist": allowlist_seal, "inventory": inventory_seal}
    counts["existing_live_preserved"] = len(seen)
    counts["existing_live_targets_preserved"] = sum(len(p) for p in current_drafts.values())
    counts["held_union"] = len({reference[k]["input_hash"] for k in scope} & pending)
    counts["statutory_held"] = sum(row["legal_status"] != NO_LAW for row in scope.values())
    report = dict(counts) | {"supplemental_courses": dict(appended), "total_courses": len(merged.courses)}
    html = offline_page(merged.courses, allowlist_seal, history_key=baseline_history_seal,
                        assembly=merged.offline_index())
    files = {"allowlist.json": canonical(doc), "inventory.json": canonical(inventory), "seal.json": canonical(seal),
             "teaching-ledger.json": canonical(teaching_ledger), "patch-receipt.json": canonical(statuses),
             "integration-result.json": canonical(report), "personal-practice-r3.html": html}
    return files, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("package", "baseline", "history_seal", "frozen", "latest", "enemy_groups", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if ".catalog-data" not in args.output.resolve().parts:
            raise ValueError("choose a fresh private output under .catalog-data")
        history_seal = args.history_seal.read_text().strip()
        if not re.fullmatch(r"[0-9a-f]{64}", history_seal):
            raise ValueError("invalid previous offline history binding")
        files, report = build(args.package, args.baseline, history_seal, args.frozen, args.latest,
                              read_json(args.enemy_groups))
        args.output.mkdir(mode=0o700)
        for name, data in files.items():
            (args.output / name).write_bytes(data)
    except (ValueError, OSError, KeyError, TypeError, ArithmeticError):
        parser.exit(2, "private explanation integration inputs could not be verified\n")
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
