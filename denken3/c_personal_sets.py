"""Offline owner-study intake for complete, independently reviewed C sittings.

Never import this into a browser or a public/guest handler. The isolated operator
supplies an out-of-band digest of a NEW use review, not a claim in the candidate.
An old HOLD is neither overwritten nor interpreted as a release authorization.
"""
import argparse
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from .c_producer import _json, _raw, _save, _sha, assemble
from .display_choices import position_review
from .models import canonical, digest

# This release has no rule for law at a new cutoff, or other exam profiles.
SUBJECTS = {"theory": ("理論", 18, 22, 2), "power": ("電力", 17, 20, 0)}
TERMS = ["https://www.shiken.or.jp/chief/third/qa/",
         "https://www.shiken.or.jp/shiken/faq/faq08/000082.html"]
# Authoritative R5 written originals; no answer values or private content here.
ORIGINALS = {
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
    qfile = "q01.pdf" if subject == "theory" else "q02.pdf"
    require(rules["profile"]["paper_url"] == official + qfile
            and rules["profile"]["answers_url"] == official + "a01.pdf"
            and rules["profile"]["session"] == "2024-03-24", "SOURCE_PROFILE")
    require(len(pkg["items"]) == len(rules["slots"]) == count
            and sum(s["group"] is not None for s in rules["slots"]) == optional
            and rules["profile"]["maximum"] == 100 and rules["profile"]["minutes"] == 90,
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
    for flag in ("theory", "power", "review", "out"):
        ap.add_argument("--" + flag, required=True, type=Path)
    ap.add_argument("--trusted-review-sha", required=True)
    args = ap.parse_args()
    index = _json(_read(args.review, args.trusted_review_sha))
    require(index["verifierSha"] == verifier_sha(), "VERIFIER_CHANGED")
    require(isinstance(index["revoked"], list) and all(_sha(v) for v in index["revoked"]), "REVOCATIONS")
    records, status = select({s: getattr(args, s) for s in SUBJECTS}, index["decisions"], index["revoked"])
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
