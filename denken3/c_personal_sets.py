"""Offline owner-study intake for complete, independently reviewed C sittings.

Never import this into a browser or a public/guest handler. The isolated operator
supplies an out-of-band digest of a NEW use review, not a claim in the candidate.
An old HOLD is neither overwritten nor interpreted as a release authorization.
"""
import argparse
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from .c_producer import _json, _raw, _save, _sha, _text, assemble
from .display_choices import position_review
from .models import canonical, digest

# R5 lower only; the law profile has a separate target-date equivalence gate.
SUBJECTS = {"theory": ("理論", 18, 22, 2), "power": ("電力", 17, 20, 0),
            "law": ("法規", 13, 16, 0)}
LAW_DAYS = ("2023-04-01", "2026-04-01")
LAW_POLICY = "657ad7912b745eeb6336e4f04d9309f9e8bfcc22e64efb5f6babb2f858a63d10"
LAW_GUIDE = "5529eec1439f85748f3dda07877884f8e927d5eac6bb231dd7259c7b43d6b39c"
TERMS = ["https://www.shiken.or.jp/chief/third/qa/",
         "https://www.shiken.or.jp/shiken/faq/faq08/000082.html"]
# Authoritative R5 written originals; no answer values or private content here.
ORIGINALS = {
    "law": "b17d7684a88675689b3d8afdf37ee084570884720f79834e47020f3b594458cd",
    "theory": "91d2dd33d9771c1bc77d731f31a41ae8cb02d36597bbd6ad21302e142e28fbba",
    "power": "a9e4dd73d576c04b63b86973bd57b851b17808f28761bb762594ab2ff0b8ee1e",
}
ANSWER_PDF = "1c0910d14a8b07730fe9d22053f0f463da1a03fa03ac77acdc1d7a9dd65aeb48"
POLICY = "personal_study_approved"
RIGHTS = "official-written-educational"
USE = "owner-isolated"


class Hold(ValueError):
    """Non-sensitive, per-sitting failure code."""


def require(ok, reason):
    if not ok:
        raise Hold(reason)


def _read(path, pin):
    require(_sha(pin) and path.is_file() and not path.is_symlink(), "EVIDENCE_REQUIRED")
    data = path.read_bytes()
    require(_raw(data) == pin, "PIN_MISMATCH")
    return data


def _scope(decision, subject):
    require(subject in SUBJECTS and decision["subject"] == subject, "UNSUPPORTED_SUBJECT")
    require(decision["schema"] == "personal-c-use-v1" and decision["scope"] == USE
            and decision["uses"] == ["C"] and decision["state"] == "active"
            and decision["difficulty"] == "uncalibrated", "SCOPE_OR_WITHDRAWAL")
    require(decision["terms"] == TERMS and decision["rights"] == RIGHTS
            and decision["assets"] == "own-text-and-diagrams" and decision["errata"] == "checked",
            "RIGHTS_OR_CORRECTION")
    require(date.fromisoformat(decision["reviewed"]).isoformat() == decision["reviewed"]
            and isinstance(decision["notes"], str) and decision["notes"].strip(), "USE_REVIEW")
    require(_sha(decision["packageSha"]) and type(decision["revision"]) is int
            and decision["revision"] > 0 and decision["paperSha"] == ORIGINALS[subject]
            and decision["answersSha"] == ANSWER_PDF, "SOURCE_PIN")


def _replay(bundle, pkg, revoked):
    """Use the producer's existing checks on a scratch copy, never writing to prior CAS."""
    name = pkg["rules"]["sitting"]
    proofs = [i["evidence"] for i in pkg["items"]]
    tp = pkg["keyTranscriptSha256"]
    with TemporaryDirectory() as td:
        root = Path(td)
        require(not (bundle / "evidence").is_symlink(), "EVIDENCE_REQUIRED")

        def copy(pin):
            require(_sha(pin), "MISSING_PIN")
            require(pin not in revoked, "REVOKED")
            dest = root / "evidence" / pin
            if not dest.exists():
                _save(dest, _read(bundle / "evidence" / pin, pin))
            return dest.read_bytes()

        for h in proofs:
            for pin in _json(copy(h))["pins"].values():
                copy(pin)
        transcript = copy(tp)
        _save(root / (name.replace(":", "-") + ".transcript.json"), transcript)
        # Includes all five option judgements per field, sealed display, reviewer !=
        # author, opened-stage agreement, dependency indexes, scoring, source pins,
        # diagram hashes, no unresolved slot warnings and full key transcription.
        replay = assemble(root, proofs, pkg["revision"], set_id=pkg["set_id"], transcript=tp)
        require(canonical(replay) == canonical(pkg), "REPLAY_MISMATCH")
        return _json(transcript)["answer_sha256"]


def _assess_law(source, pkg, decision, revoked):
    """Recognize only an equivalent, signed-off R5 lower -> R8 study overlay.

    The operator pins the independent findings outside the submission. This
    checks the review's bindings, not legal semantics. A changed legal result
    requires the normal revised content and blind review, never this shortcut.
    """
    day, target = LAW_DAYS
    rules = pkg["rules"]
    p = rules["profile"]
    require(pkg["sourceDay"] == p["legal_reference_day"] == day and
            p["id"] == "law-r5-lower" and p["minutes"] == 65 and
            p["a"] == [6]*10 and p["required_b"] == [[6, 7], [6, 7], [7, 7]] and
            p["optional_b"] == [] and decision["reviewed"] >= target, "LAW_FRAME")
    pin = decision["assessmentSha"]
    require(pin not in revoked, "REVOKED")
    report = _json(_read(source / "cutoff.json", pin))
    require(report["schema"] == "owner-c-law-equivalence-v1" and
            report["packageSha"] == digest(pkg) and report["sourceDay"] == day and
            report["targetDay"] == target and report["policySha"] == LAW_POLICY and
            report["guideSha"] == LAW_GUIDE and report["sourceSha"] == ORIGINALS["law"] and
            report["reviewer"] == "independent" and report["use"] == "owner-isolated-C" and
            report["reviewed"] == decision["reviewed"], "LAW_CUTOFF")
    findings = report["findings"]
    require(set(findings) == {str(k) for k in range(1, 14)}, "LAW_COVERAGE")
    refs = {LAW_POLICY, LAW_GUIDE}
    for i, item in enumerate(pkg["items"], 1):
        record = findings[str(i)]
        require(item["row"]["number"] == i and item["day"] == day and
                record["itemSha"] == digest(item) and record["asOf"] == list(LAW_DAYS) and
                record["status"] == "equivalent" and
                all(_text(record.get(k)) for k in ("basis", "transition", "applicability")) and
                isinstance(record["refs"], list) and record["refs"] and
                all(_sha(h) for h in record["refs"]), "LAW_FINDING")
        refs.update(record["refs"])
        parts = item["row"]["parts"]
        require(len(record["options"]) == len(record["verdicts"]) == len(parts), "LAW_FIELDS")
        for part, reasons, verdict in zip(parts, record["options"], record["verdicts"], strict=True):
            require(part["teaching"]["referenceDay"] == day and _text(part["teaching"]["basis"]) and
                    isinstance(reasons, list) and len(reasons) == 5 and all(map(_text, reasons)) and
                    canonical(verdict) == canonical([j == part["correct"] for j in range(1, 6)]),
                    "LAW_OPTIONS")
    evidence = source / "law-evidence"
    require(not evidence.is_symlink(), "EVIDENCE_REQUIRED")
    for h in refs:
        require(h not in revoked, "REVOKED")
        _read(evidence / h, h)
    # Preserve the historical package verbatim, including its proof pointers.
    # Only study-date annotations change; keys, diagrams and scoring do not.
    out = deepcopy(pkg)
    out["revision"] += 1
    out["rules"]["profile"]["legal_reference_day"] = target
    out["frameSha"] = digest(out["rules"])
    for item in out["items"]:
        item["day"] = target
        for part in item["row"]["parts"]:
            teaching = part["teaching"]
            teaching["referenceDay"] = target
            if teaching["basis"].endswith("2023年4月1日。"):
                teaching["basis"] = teaching["basis"].removesuffix("2023年4月1日。") + (
                    "（原典時点：2023年4月1日。改変教材の適用時点：2026年4月1日。）")
    require(digest(out) not in revoked, "REVOKED")
    return out, dict(sourceDay=day, targetDay=target, priorPackageSha=digest(pkg),
                     assessmentSha=pin, policySha=LAW_POLICY, guideSha=LAW_GUIDE)


def admit(subject, source, decision, revoked=()):
    """source is a trusted local path, not data in a manifest or API parameter."""
    _scope(decision, subject)
    title, count, fields, optional = SUBJECTS[subject]
    bundle = source / "bundle"
    name = f"{subject}:2023:second"
    package_sha = decision["packageSha"]
    ident = digest([name, decision["set_id"], decision["revision"]])
    require(not bundle.is_symlink() and not (bundle / "pending").is_symlink(), "EVIDENCE_REQUIRED")
    pkg = _json(_read(bundle / "pending" / ident, package_sha))
    rules = pkg["rules"]
    require(pkg["schema"] == "c-sitting-v2" and digest(pkg) == package_sha
            and pkg["set_id"] == decision["set_id"] and pkg["revision"] == decision["revision"]
            and rules["sitting"] == name and rules["profile"]["subject"] == subject, "SET_BINDING")
    official = "https://www.shiken.or.jp/chief/upload/20240324_ch_third_"
    qfile = {"theory": "q01.pdf", "power": "q02.pdf", "law": "q04.pdf"}[subject]
    require(rules["profile"]["paper_url"] == official + qfile
            and rules["profile"]["answers_url"] == official + "a01.pdf"
            and rules["profile"]["session"] == "2024-03-24", "SOURCE_PROFILE")
    require(len(pkg["items"]) == len(rules["slots"]) == count
            and sum(s["group"] is not None for s in rules["slots"]) == optional
            and rules["profile"]["maximum"] == 100 and rules["profile"]["minutes"] == (65 if subject == "law" else 90),
            "INCOMPLETE_FRAME")
    parts = [p for i in pkg["items"] for p in i["row"]["parts"]]
    require(len(parts) == fields and all(i["source_paper"] == decision["paperSha"]
            and i["subject"] == subject and i["sitting"] == name for i in pkg["items"]), "SOURCE_BINDING")
    require(not set(revoked).intersection({package_sha, decision["paperSha"], decision["answersSha"],
            pkg["keyTranscriptSha256"], digest(decision), *(i["evidence"] for i in pkg["items"])}),
            "REVOKED")
    _read(source / qfile, decision["paperSha"])
    _read(source / "a01.pdf", decision["answersSha"])
    require(_replay(bundle, pkg, revoked) == decision["answersSha"], "TRANSCRIPT_BINDING")
    diagnostics = position_review([p["correct"] for p in parts])["warnings"]
    require(diagnostics == decision["reviewedWarnings"] and set(diagnostics) <= {"W_ANSWER_POSITION_RUN"},
            "UNRESOLVED_WARNING")
    approval = dict(policy=POLICY, version=1, state="active", scope=USE, uses=["C"],
                    subject=subject, sitting=name, packageSha=package_sha, evidenceSha=digest(decision),
                    reviewed=decision["reviewed"], rights=RIGHTS, difficulty="uncalibrated",
                    set_id=pkg["set_id"], revision=pkg["revision"], answersSha=decision["answersSha"],
                    paperSha=decision["paperSha"], diagnostics=diagnostics,
                    attribution=f"出典：電気技術者試験センター 令和5年度下期 第三種電気主任技術者試験（筆記）{title}を改変")
    if subject == "law":
        pkg, law = _assess_law(source, pkg, decision, revoked)
        approval.update(law=law, packageSha=digest(pkg), revision=pkg["revision"])
        require(digest(approval) not in revoked, "REVOKED")
    return dict(pkg=pkg, approval=approval)


def select(sources, decisions, revoked=()):
    records, status = [], {}
    for subject, root in sources.items():
        try:
            records.append(admit(subject, root, decisions[subject], revoked))
        except Hold as exc:
            status[subject] = {"state": "HOLD", "reason": str(exc)}
        except (ValueError, KeyError, TypeError, AttributeError, OSError, IndexError, OverflowError):
            status[subject] = {"state": "HOLD", "reason": "INCOMPLETE_OR_INVALID_EVIDENCE"}
        else:
            status[subject] = dict(state=POLICY, majors=len(records[-1]["pkg"]["items"]),
                                   evidenceSha=records[-1]["approval"]["evidenceSha"])
    return records, status


def verifier_sha():
    """A verifier change, even without a data change, needs explicit reassessment."""
    return digest({name: _raw(Path(__file__).with_name(name).read_bytes())
                   for name in ("c_personal_sets.py", "c_producer.py", "display_choices.py",
                                "session_ledger.py", "models.py")})


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for subject in SUBJECTS:
        ap.add_argument("--" + subject, type=Path)
    for flag in ("review", "out"):
        ap.add_argument("--" + flag, required=True, type=Path)
    ap.add_argument("--trusted-review-sha", required=True)
    args = ap.parse_args()
    index = _json(_read(args.review, args.trusted_review_sha))
    require(index["verifierSha"] == verifier_sha(), "VERIFIER_CHANGED")
    require(isinstance(index["revoked"], list) and all(_sha(v) for v in index["revoked"]), "REVOCATIONS")
    # A delta may be issued independently of the earlier unchanged admissions.
    sources = {s: getattr(args, s) for s in SUBJECTS if getattr(args, s)}
    require(sources, "NO_SUBJECT")
    records, status = select(sources, index["decisions"], index["revoked"])
    # Use a fresh output directory for each change; promote only the current
    # out-of-band trust pin, never an older export selected by a learner.
    _save(args.out / "status.json", canonical(status))
    _save(args.out / "sets.json", canonical(records))
    _save(args.out / "sets.sha256", (digest(records) + "\n").encode("ascii"))
    print(canonical(status).decode())
    if not records:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
