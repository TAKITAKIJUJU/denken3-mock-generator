"""Verify private AI audit receipts for the exact, provisional practice instances."""

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from .audit import BlindResponse
from .joint9_v2_bridge import accept_response
from .joint_next12_v1 import (
    CHANGED_AND_NEW_14_IDS, FROZEN_PILOT_THEORY_ID, JOINT9_FROZEN_IDS,
    generate_any_24, project_blind_audit, render_blind_subject_html, validate_audit_hash,
)
from .joint_next12_v1.core import canonical_json
from .joint_next12_v1.presentation import joint_svg, normalized_parts
from .joint_next3_v1 import candidate as pilot_candidate
from .joint_next3_v1.blind_export import render_blind_html as pilot_blind_html


SUBJECTS = {"理論": "theory", "電力": "power", "法規": "law"}
IDENTITY = ("subject", "family_id", "version", "seed", "subquestion_count", "law_status", "audit_input_hash")
AUDIT_KEY = ("subject", "family_id", "version", "audit_input_hash")


def read_json(path):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate JSON key")
        return result
    return json.loads(Path(path).read_bytes(), object_pairs_hook=unique)


def verify_manifest(folder, files, *, manifest_name):
    for row in files:
        name = row["path"]
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name or name == manifest_name:
            raise ValueError("invalid package manifest member")
        raw = (folder / path).read_bytes()
        if len(raw) != row["size"] or sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError("package manifest differs")
    if len({row["path"] for row in files}) != len(files):
        raise ValueError("duplicate package manifest member")


def _index(rows, key):
    indexed = {key(row): row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError("duplicate audit entry")
    return indexed


def _bind(item, target, receipt, ledger, originals):
    family = target["family_id"]
    count = target["subquestion_count"]
    if (any(item[key] != target[key] or receipt[key] != target[key] for key in IDENTITY)
            or not validate_audit_hash(item, target["audit_input_hash"])[0]
            or any(canonical_json(item[key]) != canonical_json(ledger[key]) for key in (
                *IDENTITY, "inputs", "answer", "choice_order", "law_dependency",
                "solution", "distractor_reasons", "independent_check"))
            or len(item["answer"]) != count or len(normalized_parts(item)) != count
            or len(receipt["subquestion_records"]) != count
            or receipt["question"] != target["question"] or receipt["html_file"] != target["html_file"]):
        raise ValueError("frozen audit identity, generation or ledger changed")
    answers, verdicts = [], []
    for index, row in enumerate(receipt["subquestion_records"]):
        suffix = f"({chr(97 + index)})" if count > 1 else ""
        question = target["question"] + suffix
        original = originals[family, question]
        match = re.match(r"^\(([1-5])\)(?:\s|$)", original["independent_answer"])
        if (not match or row["question"] != question
                or any(original[key] != target[key] for key in AUDIT_KEY)
                or row != (original | {"choice_position": int(match[1])})
                or original["severity"] in {"critical", "major"}):
            raise ValueError("audit response identity, severity or choice position differs")
        answers.append(int(match[1]))
        verdicts.append((original["verdict"], original["severity"]))
    hold = item["law_status"] == "HOLD"
    if (answers != item["answer"] or answers != receipt["independent_answer"]
            or receipt["verdict"] != ("hold" if hold else "pass")
            or any(v != receipt["verdict"] or s not in ({"hold"} if hold else {"minor", "none"})
                   for v, s in verdicts)
            or (not hold and item["law_dependency"] != "NONE")):
        raise ValueError("independent answer or HOLD disposition differs")
    joint_svg(item["figure_svg"])
    return "hold" if hold else "pass"


def latest_items(blind, report, receipt_file, ledger_file, blind_zip, audit_zip):
    """Return verified candidates separately from excluded rows; never certifies release."""
    totals = read_json(blind / "audit_targets.json")
    blind_manifest = read_json(blind / "manifest.json")
    verify_manifest(blind, blind_manifest["files"], manifest_name="manifest.json")
    audit_summary = read_json(report / "audit_summary.json")
    verify_manifest(report, audit_summary["files"], manifest_name="audit_summary.json")
    original_file = report / "verified_audit_results.json"
    receipt = read_json(receipt_file)
    if (sha256(audit_zip.read_bytes()).hexdigest() != receipt["source_sha256"]
            or sha256(blind_zip.read_bytes()).hexdigest() != receipt["blind_input_sha256"]):
        raise ValueError("receipt does not refer to the supplied audit artifacts")
    for archive, folder, manifest, manifest_name in (
        (blind_zip, blind, blind_manifest, "manifest.json"),
        (audit_zip, report, audit_summary, "audit_summary.json"),
    ):
        with ZipFile(archive) as bundle:
            names = [manifest_name, *(row["path"] for row in manifest["files"])]
            if (sorted(bundle.namelist()) != sorted(names)
                    or any(bundle.read(name) != (folder / name).read_bytes() for name in names)):
                raise ValueError("extracted audit does not match original archive")
    target_rows = _index(totals["targets"], lambda row: row["family_id"])
    receipts = _index(receipt["records"], lambda row: row["family_id"])
    ledger = _index(read_json(ledger_file)["changed_and_new_14_prototypes"], lambda row: row["family_id"])
    originals = _index(read_json(original_file), lambda row: (row["family_id"], row["question"]))
    expected = set(CHANGED_AND_NEW_14_IDS)
    if (set(target_rows) != expected or set(receipts) != expected or set(ledger) != expected
            or set(originals) != {(r["family_id"], r["question"] + (f"({chr(97+i)})"
                                if r["subquestion_count"] > 1 else "")) for r in target_rows.values()
                                for i in range(r["subquestion_count"])}
            or totals["total_families"] != len(expected) or totals["total_subquestions"] != len(originals)
            or receipt["total_families"] != len(expected) or receipt["total_targets"] != len(originals)
            or audit_summary["total_families"] != len(expected) or audit_summary["total_subquestions"] != len(originals)):
        raise ValueError("audit family and subquestion coverage differs")

    by_subject = defaultdict(list)
    files, accepted, dispositions = {}, {}, {}
    for family, row in target_rows.items():
        items = by_subject[row["subject"]]
        if row["question"] != f"Q{len(items)+1}" or files.setdefault(row["subject"], row["html_file"]) != row["html_file"]:
            raise ValueError("audit question order differs")
        try:
            item = generate_any_24(family, row["seed"])
            items.append((family, item))
            state = _bind(item, row, receipts[family], ledger[family], originals)
            if state == "pass":
                accepted[family] = item
            dispositions[family] = state
        except (ValueError, TypeError, KeyError, IndexError):
            dispositions[family] = "isolated"

    for subject, items in by_subject.items():
        expected_html = render_blind_subject_html(subject, [project_blind_audit(item) for _, item in items])
        if expected_html.encode() != (blind / files[subject]).read_bytes():
            # The exact audited browser view cannot be located for this subject.
            for family, _ in items:
                accepted.pop(family, None)
                dispositions[family] = "isolated"
    return accepted, dispositions


def old_items(receipt_file, frozen_pilot_record, pilot_audit_file, pilot_html):
    receipt = _index(read_json(receipt_file), lambda row: row["family"])
    if receipt.keys() != set(JOINT9_FROZEN_IDS):
        raise ValueError("old joint9 coverage differs")
    accepted, dispositions = {}, {}
    for family, row in receipt.items():
        response = row["response"]
        try:
            proof = accept_response(
                family, row["subject"], row["seed"], row["audit_input_hash"], row["targets"],
                BlindResponse.model_validate({k: response[k] for k in BlindResponse.model_fields}),
                row["ai_verdict"],
            )
            if any(proof[key] != row[key] for key in proof) or response["verdict"] != row["ai_verdict"]:
                raise ValueError("prior receipt differs")
            state = row["ai_verdict"]
            if state == "pass" and response["severity"] not in {"major", "critical", "hold"}:
                accepted[family] = generate_any_24(family, row["seed"])
            elif state == "pass":
                state = "isolated"
            dispositions[family] = state
        except (ValueError, TypeError, KeyError):
            dispositions[family] = "isolated"

    family = FROZEN_PILOT_THEORY_ID
    responses = _index(read_json(pilot_audit_file), lambda row: row["family_id"])
    row = responses[family]
    item = generate_any_24(family, frozen_pilot_record["seed"])
    candidate = pilot_candidate(family, item["seed"])
    if (candidate.private_record == frozen_pilot_record
            and validate_audit_hash(item, row["audit_input_hash"], allow_frozen_pilot_theory=True)[0]
            and row["independent_answer"] == item["answer"] and row["subject"] == item["subject"]
            and row["question"] == "Q1" and row["verdict"] == "pass"
            and row["severity"] in {"minor", "none"}
            and pilot_blind_html(subject_label=row["subject"], title="joint-next3-v1 独立ブラインド監査（理論）",
                                  seed=item["seed"], question_label="Q1", family_id=family, res=candidate).encode()
                == pilot_html.read_bytes()):
        accepted[family] = item
        dispositions[family] = "pass"
    else:
        dispositions[family] = "isolated"
    return accepted, dispositions
