#!/usr/bin/env python3
"""Colab (NB01-NB04) 提案JSONの独立監査ハーネス。

ガバナンス整合の検証、NB01差分要約、要確認項目の集約を行う。
出力はID・スコア・タグ・件数のみ。問題文・選択肢・正答・解説は読まず、出さない。
提案は自動適用しない。ガバナンス不整合時は終了コード 1。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PINNED_SHA = "bcb68debcda3797858cf4e0ec60c865d1ea6d38a"
CORPUS_SHA = "4e2cbeb3739915e265b72a3b0262bce27216be1d1730fb5899089a3c7b8c5ed6"
APPROVAL = "PROPOSED_FOR_INDEPENDENT_AUDIT"
FORBIDDEN_KEYS = {"stem", "choices", "answer", "explanation", "body", "text", "question"}

FILES = {
    "NB01": ["solver_tuning_3forms.json", "natural_mock_weights_theory.json", "natural_mock_weights_power.json"],
    "NB02": ["calc_audit_report.json", "golden_param_ranges.json", "distractor_rules_tuned.json"],
    "NB03": ["semantic_audit_summary.json", "diversity_thresholds.json"],
    "NB04": ["llm_audit_report.json"],
    "COMMON": ["manifest.json"],
}


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def find_governance(doc: Any) -> dict | None:
    if isinstance(doc, dict):
        g = doc.get("governance")
        if isinstance(g, dict):
            return g
        if "auto_apply_prohibited" in doc or "approval_status" in doc:
            return doc
    return None


def check_governance(name: str, doc: Any, pinned: str, corpus: str) -> list[str]:
    errs: list[str] = []
    g = find_governance(doc)
    if g is None:
        return [f"{name}: governance missing"]
    if g.get("approval_status") != APPROVAL:
        errs.append(f"{name}: approval_status != {APPROVAL}")
    if g.get("auto_apply_prohibited") is not True:
        errs.append(f"{name}: auto_apply_prohibited is not true")
    sha = g.get("source_commit_sha") or g.get("pinned_commit_sha") or (doc.get("pinned_commit_sha") if isinstance(doc, dict) else None)
    if sha != pinned:
        errs.append(f"{name}: pinned sha mismatch")
    csha = g.get("corpus_pack_sha256")
    if csha is not None and csha != corpus:
        errs.append(f"{name}: corpus_pack_sha256 mismatch")
    req = g.get("requires_independent_audit_by")
    if req is not None and req != "Codex":
        errs.append(f"{name}: requires_independent_audit_by != Codex")
    return errs


def scalar_diff(new: Any, old: Any, prefix: str = "") -> list[dict]:
    out: list[dict] = []
    if isinstance(new, dict):
        for k in sorted(new):
            if k in ("governance", "items"):
                continue
            ov = old.get(k) if isinstance(old, dict) else None
            out += scalar_diff(new[k], ov, f"{prefix}{k}.")
    elif isinstance(new, (int, float, str, bool)) or new is None:
        if new != old:
            out.append({"path": prefix.rstrip("."), "before": old, "after": new})
    return out


def nb01_diff(root: Path, cur: Path | None) -> dict:
    res: dict = {}
    for fn in FILES["NB01"]:
        p = root / fn
        if not p.exists():
            res[fn] = {"status": "MISSING"}
            continue
        new = load(p)
        old = load(cur / fn) if cur and (cur / fn).exists() else None
        d = scalar_diff(new, old)
        res[fn] = {"status": "COMPARED" if old is not None else "NO_CURRENT_BASELINE",
                   "changed_scalar_count": len(d), "changes": d[:200]}
    return res


def before_after_stub(seeds: list[int]) -> dict:
    return {"status": "NOT_RUN", "reason": "unseen-seed Before/After requires Codex engine run",
            "unseen_seeds": seeds, "metrics_to_compare": [
                "solver_success_rate", "natural_mock_structural_distance", "answer_position_run_violations"]}


def find_ids(obj: Any, key_hint: str) -> list[str]:
    ids: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if key_hint in k and isinstance(v, list):
                ids += [x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in v if isinstance(x, (str, list, dict))]
            else:
                ids += find_ids(v, key_hint)
    elif isinstance(obj, list):
        for v in obj:
            ids += find_ids(v, key_hint)
    return ids


def nb04_review(doc: dict) -> dict:
    items = doc.get("items") or []
    flagged = []
    for it in items:
        sb = it.get("stage_b") or {}
        low = sb.get("distractor_correction_accuracy_score")
        if it.get("flagged_for_review") or (isinstance(low, (int, float)) and low <= 2):
            flagged.append({
                "id": it.get("id"), "route": it.get("route"), "exam_mode": it.get("exam_mode"),
                "subject": it.get("subject"),
                "distractor_correction_accuracy_score": low,
                "defect_categories": sb.get("defect_categories"),
                "improvement_tags": sb.get("improvement_tags")})
    s = doc.get("summary") or {}
    return {
        "audited_items": s.get("audited_items"), "flagged_count": len(flagged), "flagged": flagged,
        "defect_distribution": s.get("defect_distribution"),
        "improvement_tag_distribution": s.get("improvement_tag_distribution"),
        "opamp_noninv_iin_intentional_hold_verified": doc.get("opamp_noninv_iin_intentional_hold_verified")}


def strip_private(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: strip_private(v) for k, v in obj.items() if k not in FORBIDDEN_KEYS}
    if isinstance(obj, list):
        return [strip_private(v) for v in obj]
    return obj


def build(args: argparse.Namespace) -> tuple[dict, bool]:
    root = Path(args.colab_output_dir)
    docs: dict[str, Any] = {}
    errs: list[str] = []
    present: dict[str, list[str]] = {}
    for nb, names in FILES.items():
        present[nb] = []
        for fn in names:
            p = root / fn
            if not p.exists():
                if nb in ("COMMON",) or nb in args.require:
                    errs.append(f"{nb}: {fn} missing")
                continue
            try:
                doc = load(p)
            except ValueError:
                errs.append(f"{nb}: {fn} invalid JSON")
                continue
            docs[fn] = doc
            present[nb].append(fn)
    # governance: everything that carries it must be consistent; manifest and report-type files must have it
    for fn, doc in docs.items():
        if find_governance(doc) is None and fn in ("manifest.json", "llm_audit_report.json",
                                                     "semantic_audit_summary.json", "diversity_thresholds.json"):
            errs.append(f"{fn}: governance missing")
        elif find_governance(doc) is not None:
            errs += check_governance(fn, doc, args.pinned_sha, args.corpus_sha)
    nb03s = docs.get("semantic_audit_summary.json", {})
    nb04 = docs.get("llm_audit_report.json")
    report: dict = {
        "schema": "colab-proposal-audit/v1",
        "governance": {"approval_status": APPROVAL, "auto_apply_prohibited": True,
                       "requires_independent_audit_by": "Codex",
                       "source_commit_sha": args.pinned_sha, "corpus_pack_sha256": args.corpus_sha},
        "files_present": present,
        "governance_errors": errs,
        "governance_ok": not errs,
        "nb01_diff": nb01_diff(root, Path(args.current_config_dir) if args.current_config_dir else None),
        "before_after_unseen_seeds": before_after_stub(args.before_after_seeds),
        "review_items": {
            "nb02": {"golden_param_ranges": strip_private(docs.get("golden_param_ranges.json")),
                     "distractor_rules_tuned": strip_private(docs.get("distractor_rules_tuned.json"))},
            "nb03": {"pair_ids": sorted(set(find_ids(nb03s, "pair") + find_ids(nb03s, "sample_ids"))),
                     "diversity_thresholds": strip_private(docs.get("diversity_thresholds.json"))},
            "nb04": nb04_review(nb04) if isinstance(nb04, dict) else None,
        },
    }
    return report, not errs


def to_markdown(r: dict) -> str:
    L = ["# Colab提案 独立監査サマリ", "",
         f"- approval_status: `{APPROVAL}` / auto_apply_prohibited: `true` / 監査: Codex",
         f"- ガバナンス: **{'OK' if r['governance_ok'] else 'NG'}**"]
    L += [f"  - {e}" for e in r["governance_errors"]]
    L += ["", "## NB01 差分"]
    for fn, v in r["nb01_diff"].items():
        L.append(f"- {fn}: {v.get('status')} 変更 {v.get('changed_scalar_count', '-')}件")
    ba = r["before_after_unseen_seeds"]
    L += ["", f"## Before/After（未見seed）: {ba['status']}", f"- seeds: {ba['unseen_seeds']}"]
    n3 = r["review_items"]["nb03"]
    L += ["", "## NB03 要確認ペアID", f"- {len(n3['pair_ids'])}件: " + ", ".join(n3["pair_ids"][:60])]
    n4 = r["review_items"]["nb04"]
    L += ["", "## NB04 要確認項目"]
    if n4:
        L.append(f"- 監査 {n4['audited_items']}件 / 要確認 {n4['flagged_count']}件 / opamp_noninv:iin HOLD確認: {n4['opamp_noninv_iin_intentional_hold_verified']}")
        for f in n4["flagged"]:
            L.append(f"  - {f['id']} ({f['route']}) score={f['distractor_correction_accuracy_score']} tags={f['improvement_tags']}")
    else:
        L.append("- llm_audit_report.json なし")
    L += ["", "## NB02", "- golden_param_ranges / distractor_rules_tuned は JSON を参照（本文なし）"]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("colab_output_dir")
    ap.add_argument("--pinned-sha", default=PINNED_SHA)
    ap.add_argument("--corpus-sha", default=CORPUS_SHA)
    ap.add_argument("--current-config-dir")
    ap.add_argument("--require", nargs="*", default=[], help="必須NB (例: NB01 NB04)")
    ap.add_argument("--before-after-seeds", type=int, nargs="*", default=[910001, 910002, 910003])
    ap.add_argument("--md-out", default="colab_audit_summary.md")
    ap.add_argument("--json-out", default="colab_audit_summary.json")
    args = ap.parse_args(argv)
    report, ok = build(args)
    Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.md_out).write_text(to_markdown(report), encoding="utf-8")
    print(f"governance_ok={ok} json={args.json_out} md={args.md_out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
