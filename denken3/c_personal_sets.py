"""Offline owner-study intake for complete, independently reviewed C sittings.

Never import this into a browser or a public/guest handler. The isolated operator
supplies an out-of-band digest of a NEW use review, not a claim in the candidate.
An old HOLD is neither overwritten nor interpreted as a release authorization.
"""
import argparse
import re
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from .c_producer import _json, _raw, _save, _sha, _text, assemble
from .c_source import _frame as official_frame, _paper_evidence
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


def _iso(value):
    if not isinstance(value, str):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _content(pkg):
    """Ignore labels, identifiers, solutions and option order for duplicate screening."""
    def choice(c):
        return {k: c[k] for k in ("text", "math", "cells") if k in c}
    return digest([
        [item["row"].get("stem"), item["row"].get("figure"),
         [[p["prompt"], p.get("formula"), sorted(digest(choice(c)) for c in p["choices"])]
          for p in item["row"]["parts"]]] for item in pkg["items"]
    ])


def _check_generic_law(source, pkg, d, frame, revoked):
    day, target = pkg["sourceDay"], pkg["rules"]["profile"]["legal_reference_day"]
    require(_iso(day) and _iso(target) and day == frame["source_cutoff"]
            and target in frame["targets"] and d["reviewed"] >= target, "LAW_CUTOFF")
    policy = frame["targets"][target]
    pin = d["assessmentSha"]
    evidence = source / "law-evidence"
    require(not evidence.is_symlink(), "EVIDENCE_REQUIRED")
    require(pin not in revoked, "REVOKED")
    assessment = _json(_read(evidence / pin, pin))
    require(assessment["schema"] == "owner-c-law-reviewed-v2"
            and assessment["packageSha"] == digest(pkg) and assessment["sourceDay"] == day
            and assessment["targetDay"] == target and assessment["reviewed"] == d["reviewed"]
            and _text(assessment["author"]) and _text(assessment["reviewer"])
            and assessment["author"] != assessment["reviewer"]
            and assessment["policySha"] == policy["policySha"] and assessment["guideSha"] == policy["guideSha"]
            and assessment["use"] == "owner-isolated-C", "LAW_CUTOFF")
    findings = assessment["findings"]
    require(set(findings) == {str(i["row"]["number"]) for i in pkg["items"]}, "LAW_COVERAGE")
    refs = {policy["policySha"], policy["guideSha"]}
    for item in pkg["items"]:
        record = findings[str(item["row"]["number"])]
        parts = item["row"]["parts"]
        require(record["itemSha"] == digest(item) and item["day"] == target
                and all(_text(record.get(k)) for k in ("basis", "transition", "applicability", "exceptions"))
                and isinstance(record["refs"], list) and record["refs"]
                and all(_sha(h) for h in record["refs"])
                and len(record["options"]) == len(record["verdicts"]) == len(parts), "LAW_FINDING")
        refs.update(record["refs"])
        for part, reasons, verdict in zip(parts, record["options"], record["verdicts"], strict=True):
            require(part["teaching"]["referenceDay"] == target and _text(part["teaching"]["basis"])
                    and isinstance(reasons, list) and len(reasons) == 5 and all(map(_text, reasons))
                    and canonical(verdict) == canonical([j == part["correct"] for j in range(1, 6)]),
                    "LAW_OPTIONS")
    for h in refs:
        require(h not in revoked, "REVOKED")
        _read(evidence / h, h)
    return dict(sourceDay=day, targetDay=target, assessmentSha=pin,
                policySha=policy["policySha"], guideSha=policy["guideSha"])


def admit_generic(source, d, frame, revoked=()):
    """C v2: frame from an independent, operator-pinned source index, not from d."""
    name, subject = d["sitting"], d["subject"]
    require(subject in SUBJECTS and re.fullmatch(subject + r":[12][0-9]{3}:(annual|first|second)", name)
            and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", d["set_id"])
            and type(d["revision"]) is int and 0 < d["revision"] < 2**53, "SET_BINDING")
    require(d["schema"] == "personal-c-use-v2" and d["scope"] == USE and d["uses"] == ["C"]
            and d["state"] == "active" and d["difficulty"] == "uncalibrated"
            and d["terms"] == TERMS and d["rights"] == RIGHTS and d["assets"] == "own-text-and-diagrams"
            and d["errata"] == "checked" and _text(d["notes"]),
            "SCOPE_OR_WITHDRAWAL")
    require(_iso(d.get("reviewed")), "REVIEW_DATE")
    if subject == "law":
        require(_iso(frame.get("source_cutoff")), "LAW_CUTOFF")
    ledger_pin, packet_pin = frame["ledgerSha"], frame["packetSha"]
    require(all(_sha(p) for p in (ledger_pin, packet_pin, d["packageSha"])), "SOURCE_PIN")
    require(not ({ledger_pin, packet_pin, d["packageSha"], digest(d)} & set(revoked)), "REVOKED")
    bundle = source / "bundle"
    require(not any(p.is_symlink() for p in (source, bundle, bundle / "pending", bundle / "evidence")), "EVIDENCE_REQUIRED")
    evidence = bundle / "evidence"
    packet = _json(_read(evidence / packet_pin, packet_pin))
    ledger = _json(_read(evidence / ledger_pin, ledger_pin))
    sitting, _ = official_frame(packet)
    original = sitting.rules()
    paper, answers = packet["paper_sha256"], packet["answer_sha256"]
    require(name == original["sitting"] == ledger["sitting"] and subject == sitting.profile.subject
            and ledger["packet_hash"] == packet_pin and ledger["rules_hash"] == digest(original)
            and ledger["rules"] == original and ledger["paper_sha256"] == paper
            and ledger["answer_sha256"] == answers and frame["source_cutoff"] == packet["source_cutoff"]
            and d["paperSha"] == paper and d["answersSha"] == answers, "SOURCE_BINDING")
    require(not ({paper, answers} & set(revoked)), "REVOKED")
    # Predictable local CAS paths only; never follow URL/filename supplied in the candidate.
    originals = source / "originals"
    require(not originals.is_symlink(), "EVIDENCE_REQUIRED")
    _read(originals / paper, paper)
    _read(originals / answers, answers)
    _paper_evidence(packet, originals / paper, originals / answers)
    ident = digest([name, d["set_id"], d["revision"]])
    pkg = _json(_read(bundle / "pending" / ident, d["packageSha"]))
    if subject == "law":
        require(_iso(pkg.get("sourceDay")), "LAW_CUTOFF")
    require(pkg["schema"] == "c-sitting-v2" and digest(pkg) == d["packageSha"]
            and pkg["set_id"] == d["set_id"] and pkg["revision"] == d["revision"]
            and pkg["sourceDay"] == frame["source_cutoff"], "SET_BINDING")
    expected = deepcopy(original)
    if subject == "law":
        target = pkg["rules"]["profile"].get("legal_reference_day")
        require(_iso(target), "LAW_CUTOFF")
        expected["profile"]["legal_reference_day"] = target
    require(pkg["rules"] == expected and pkg["frameSha"] == digest(expected)
            and len(pkg["items"]) == len(expected["slots"]), "INCOMPLETE_FRAME")
    for i, slot in zip(pkg["items"], expected["slots"], strict=True):
        require(str(i["row"]["number"]) == slot["number"] and [p["points"] for p in i["row"]["parts"]] == slot["points"]
                and i["source_paper"] == paper and i["subject"] == subject and i["sitting"] == name, "SOURCE_BINDING")
        proof = _json(_read(evidence / i["evidence"], i["evidence"]))
        require(proof["pins"][name] == ledger_pin and proof["pins"][name + ".packet"] == packet_pin, "SOURCE_PIN")
    require(_replay(bundle, pkg, revoked) == answers, "TRANSCRIPT_BINDING")
    diagnostics = position_review([p["correct"] for i in pkg["items"] for p in i["row"]["parts"]])["warnings"]
    require(diagnostics == d["reviewedWarnings"] and set(diagnostics) <= {"W_ANSWER_POSITION_RUN"},
            "UNRESOLVED_WARNING")
    term = {"annual": "", "first": "上期", "second": "下期"}[sitting.term]
    a = dict(policy=POLICY, version=2, state="active", scope=USE, uses=["C"], subject=subject,
             sitting=name, packageSha=digest(pkg), evidenceSha=digest(d), reviewed=d["reviewed"],
             rights=RIGHTS, difficulty="uncalibrated", set_id=pkg["set_id"], revision=pkg["revision"],
             answersSha=answers, paperSha=paper, diagnostics=diagnostics,
             source=dict(ledgerSha=ledger_pin, packetSha=packet_pin, frameSha=digest(original)),
             attribution=f"出典：電気技術者試験センター {sitting.year}年度{term} 第三種電気主任技術者試験（筆記）{SUBJECTS[subject][0]}を改変")
    if subject == "law":
        a["law"] = _check_generic_law(source, pkg, d, frame, revoked)
    require(digest(a) not in revoked, "REVOKED")
    return dict(pkg=pkg, approval=a)


def select_generic(sources, index, frames):
    records, status = [], {}
    revoked = index["revoked"]
    prior = frames["editions"]
    require(isinstance(prior, list) and all(_sha(e["contentSha"]) and _sha(e["paperSha"])
            and type(e["revision"]) is int and e["revision"] > 0
            and type(e["withdrawn"]) is bool for e in prior), "PRIOR_INDEX")
    seen = {(e["sitting"], e["set_id"]): e for e in sorted(prior, key=lambda e: e["revision"])}
    active = {(e["sitting"], e["set_id"], e["revision"]): e for e in prior}
    for n, (source, d) in enumerate(zip(sources, index["decisions"], strict=True)):
        key = str(n)
        try:
            record = admit_generic(source, d, frames["frames"][d["sitting"]], revoked)
            pkg, a = record["pkg"], record["approval"]
            identity = (a["sitting"], a["set_id"])
            prev = seen.get(identity)
            require(not any(e["withdrawn"] for k, e in active.items() if k[:2] == identity), "REVOKED")
            require(not prev or (a["revision"] > prev["revision"] and prev["paperSha"] == a["paperSha"]), "STALE_OR_SOURCE_CHANGED")
            ch = _content(pkg)
            require(not any(k[0] == identity[0] and k[1] != identity[1] and e["contentSha"] == ch
                            for k, e in active.items()), "DUPLICATE_CONTENT")
            entry = dict(sitting=identity[0], set_id=identity[1], revision=a["revision"],
                         paperSha=a["paperSha"], contentSha=ch, withdrawn=False)
            active[(*identity, a["revision"])] = seen[identity] = entry
            records.append(record)
        except Hold as exc:
            status[key] = {"state": "HOLD", "reason": str(exc)}
        except (ValueError, KeyError, TypeError, AttributeError, OSError, IndexError, OverflowError):
            status[key] = {"state": "HOLD", "reason": "INCOMPLETE_OR_INVALID_EVIDENCE"}
        else:
            status[key] = dict(state=POLICY, sitting=a["sitting"], set_id=a["set_id"],
                               revision=a["revision"], majors=len(pkg["items"]), evidenceSha=a["evidenceSha"])
    return records, status



def verifier_sha(legacy=False):
    """Legacy v1 pins continue to identify the unchanged v1 checks."""
    files = {name: _raw(Path(__file__).with_name(name).read_bytes())
             for name in ("c_personal_sets.py", "c_producer.py", "display_choices.py",
                          "session_ledger.py", "models.py")}
    if legacy:
        # C28 c_personal_sets.py, before the additive C29 branch.
        files["c_personal_sets.py"] = "46a7884cb4fc98e17d7fdff841ed6d983fe3af0dc6b1931774d8ab23749e461f"
    else:
        for name in ("exam_session.py", "c_source.py"):
            files[name] = _raw(Path(__file__).with_name(name).read_bytes())
    return digest(files)



def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for subject in SUBJECTS:
        ap.add_argument("--" + subject, type=Path)
    for flag in ("review", "out"):
        ap.add_argument("--" + flag, required=True, type=Path)
    ap.add_argument("--trusted-review-sha", required=True)
    ap.add_argument("--source", type=Path, action="append", default=[])
    ap.add_argument("--frames", type=Path)
    ap.add_argument("--trusted-frames-sha")
    args = ap.parse_args()
    index = _json(_read(args.review, args.trusted_review_sha))
    valid_verifiers = {verifier_sha()}
    if not args.source:
        valid_verifiers.add(verifier_sha(legacy=True))
    require(index["verifierSha"] in valid_verifiers, "VERIFIER_CHANGED")
    require(isinstance(index["revoked"], list) and all(_sha(v) for v in index["revoked"]), "REVOCATIONS")
    # A delta may be issued independently of the earlier unchanged admissions.
    sources = {s: getattr(args, s) for s in SUBJECTS if getattr(args, s)}
    if args.source:
        require(not sources and args.frames is not None and args.trusted_frames_sha != args.trusted_review_sha
                and index["schema"] == "personal-c-review-index-v2", "V2_TRUST_REQUIRED")
        frames = _json(_read(args.frames, args.trusted_frames_sha))
        require(frames["schema"] == "personal-c-source-index-v2", "V2_TRUST_REQUIRED")
        records, status = select_generic(args.source, index, frames)
    else:
        require(sources and not args.frames and not args.trusted_frames_sha, "NO_SUBJECT")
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
