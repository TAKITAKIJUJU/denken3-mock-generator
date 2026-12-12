"""Blind audit ZIP exporter (14 changed/new families ONLY) and examinee-safe HTML renderer."""

from __future__ import annotations

import hashlib
import html
import json
import os
import zipfile
from typing import Any, Dict, List, Sequence, Tuple

from .adapter import CHANGED_AND_NEW_14_IDS, generate_any_24
from .presentation import joint_svg

from .core import FROZEN_PILOT_THEORY_ID, project_blind_audit, project_examinee

_COMMON_CSS = """
body {
  font-family: "Noto Sans JP", "Hiragino Kaku Gothic ProN", "Yu Gothic", sans-serif;
  color: #111827;
  background: #f9fafb;
  margin: 0;
  padding: 12px;
  line-height: 1.65;
  font-size: 16px;
}
.container {
  max-width: 820px;
  margin: 0 auto;
}
.page-header {
  background: #1e293b;
  color: #ffffff;
  padding: 14px 18px;
  border-radius: 8px;
  margin-bottom: 16px;
}
.page-header h1 {
  margin: 0 0 4px 0;
  font-size: 1.15rem;
}
.page-header p {
  margin: 0;
  font-size: 0.85rem;
  color: #cbd5e1;
}
.q-card {
  background: #ffffff;
  border: 1px solid #d1d5db;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 18px;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
}
.q-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 0.78rem;
  color: #475569;
  margin-bottom: 10px;
  padding-bottom: 8px;
  border-bottom: 1px solid #e2e8f0;
}
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-weight: 600;
  background: #e2e8f0;
  color: #1e293b;
}
.badge-hold {
  background: #fef3c7;
  color: #92400e;
  border: 1px solid #f59e0b;
}
.q-title {
  font-size: 1.05rem;
  font-weight: 700;
  margin: 0 0 10px 0;
}
.q-prompt {
  white-space: pre-wrap;
  margin: 0 0 12px 0;
}
.fig-wrap {
  margin: 12px 0;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}
.fig-wrap svg {
  max-width: 100%;
  height: auto;
  display: block;
  margin: 0 auto;
}
.table-wrap {
  width: 100%;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
  margin: 12px 0;
}
table.choice-table {
  width: 100%;
  min-width: 440px;
  border-collapse: collapse;
  font-size: 0.92rem;
}
table.choice-table th,
table.choice-table td {
  border: 1px solid #cbd5e1;
  padding: 8px 10px;
  text-align: center;
  word-break: keep-all;
}
table.choice-table th {
  background: #f1f5f9;
  font-weight: 700;
}
table.choice-table th:first-child,
table.choice-table td:first-child {
  width: 52px;
  min-width: 48px;
  font-weight: 700;
  background: #f8fafc;
}
ol.choices-list {
  list-style: none;
  padding-left: 0;
  margin: 10px 0 0 0;
}
ol.choices-list li {
  padding: 7px 10px;
  margin-bottom: 6px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
}
.sub-label {
  font-weight: 700;
  margin: 12px 0 6px 0;
  color: #1e3a8a;
}
"""


def _render_choices_block(item: Dict[str, Any]) -> str:
    if "parts" in item:
        blocks = []
        for part in item["parts"]:
            heading = f'<p>{html.escape(part["prompt"])}</p>'
            choices = part["choices"]
            if part["columns"]:
                table = {"headers": ["番号", *part["columns"]],
                         "rows": [[i, *choice["cells"]] for i, choice in enumerate(choices, 1)]}
                blocks.append(heading + _render_choices_block({"choices_table": table}))
            else:
                blocks.append(heading + _render_choices_block({"choices": [c["text"] for c in choices]}))
        return "\n".join(blocks)
    if item.get("choices_table"):
        tbl = item["choices_table"]
        ths = "".join(f"<th>{html.escape(str(h))}</th>" for h in tbl["headers"])
        trs = []
        for row in tbl["rows"]:
            tds = "".join(f"<td>{html.escape(str(cell))}</td>" for cell in row)
            trs.append(f"<tr>{tds}</tr>")
        return (
            '<div class="table-wrap">'
            f'<table class="choice-table"><thead><tr>{ths}</tr></thead>'
            f'<tbody>{"".join(trs)}</tbody></table>'
            '</div>'
        )
    ch = item["choices"]
    if isinstance(ch, dict):
        parts = []
        for sub_key in ("a", "b"):
            items_li = "".join(
                f"<li>({i+1}) {html.escape(str(c))}</li>"
                for i, c in enumerate(ch[sub_key])
            )
            parts.append(f'<div class="sub-label">小問 ({sub_key}) の選択肢</div>')
            parts.append(f'<ol class="choices-list">{items_li}</ol>')
        return "\n".join(parts)
    items_li = "".join(
        f"<li>({i+1}) {html.escape(str(c))}</li>" for i, c in enumerate(ch)
    )
    return f'<ol class="choices-list">{items_li}</ol>'


def render_blind_subject_html(subject: str, blind_items: Sequence[Dict[str, Any]]) -> str:
    """Render blind-audit HTML for one subject (preserves audit ID/seed/hash, zero answers/code)."""
    cards = []
    for idx, item in enumerate(blind_items, start=1):
        hold_badge = (
            '<span class="badge badge-hold">法規HOLD（正式承認不可・問題成立性のみ監査可）</span>'
            if item.get("law_status") == "HOLD"
            else ""
        )
        fig_html = f'<div class="fig-wrap">{item["figure_svg"]}</div>' if item.get("figure_svg") else ""
        choices_html = _render_choices_block(item)
        cards.append(
            f'<section class="q-card" data-family-id="{html.escape(item["family_id"])}" '
            f'data-audit-hash="{html.escape(item["audit_input_hash"])}">\n'
            f'  <div class="q-meta">\n'
            f'    <span class="badge">Q{idx} ({html.escape(item["format"])})</span>\n'
            f'    <span>ID: <code>{html.escape(item["family_id"])}</code></span>\n'
            f'    <span>ver: <code>{html.escape(item["version"])}</code></span>\n'
            f'    <span>seed: <code>{item["seed"]}</code></span>\n'
            f'    <span>hash: <code>{html.escape(item["audit_input_hash"])}</code></span>\n'
            f'    {hold_badge}\n'
            f'  </div>\n'
            f'  <h2 class="q-title">問 {idx}（{html.escape(item["subject"])}・{html.escape(item["topic"])}）</h2>\n'
            f'  <div class="q-prompt">{html.escape(item["prompt"])}</div>\n'
            f'  {fig_html}\n'
            f'  {choices_html}\n'
            f'</section>'
        )
    return (
        '<!DOCTYPE html>\n<html lang="ja">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f'<title>独立ブラインド監査用問題集 — {html.escape(subject)}</title>\n'
        f'<style>{_COMMON_CSS}</style>\n</head>\n<body>\n<div class="container">\n'
        f'<header class="page-header">\n'
        f'  <h1>独立ブラインド監査用問題集（{html.escape(subject)}）</h1>\n'
        f'  <p>対象：{len(blind_items)}ファミリー（正答・解説・生成コード・旧監査報告は非収録）</p>\n'
        f'</header>\n'
        + "\n".join(cards)
        + "\n</div>\n</body>\n</html>\n"
    )


def render_examinee_html(subject: str, private_items: Sequence[Dict[str, Any]]) -> str:
    """Render examinee-safe HTML stripping family_id, seed, audit hash, version, and answers."""
    cards = []
    for idx, raw in enumerate(private_items, start=1):
        ex = project_examinee(raw)
        fig_html = f'<div class="fig-wrap">{joint_svg(ex["figure_svg"])}</div>' if ex.get("figure_svg") else ""
        choices_html = _render_choices_block(ex)
        cards.append(
            f'<section class="q-card">\n'
            f'  <h2 class="q-title">問 {idx}（{html.escape(ex["subject"])}）</h2>\n'
            f'  <div class="q-prompt">{html.escape(ex["prompt"])}</div>\n'
            f'  {fig_html}\n'
            f'  {choices_html}\n'
            f'</section>'
        )
    return (
        '<!DOCTYPE html>\n<html lang="ja">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f'<title>受験者用問題表示 — {html.escape(subject)}</title>\n'
        f'<style>{_COMMON_CSS}</style>\n</head>\n<body>\n<div class="container">\n'
        f'<header class="page-header">\n'
        f'  <h1>電験三種 模擬試験（{html.escape(subject)}）</h1>\n'
        f'  <p>受験者用投影（内部識別子・seed・監査ハッシュ・正答情報除去済）</p>\n'
        f'</header>\n'
        + "\n".join(cards)
        + "\n</div>\n</body>\n</html>\n"
    )


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_blind_audit_bundle(
    output_zip_path: str,
    *,
    pilot_r2_seed: int = 20261,
    next12_seed: int = 20262,
) -> Dict[str, Any]:
    """Generate the independent blind audit ZIP containing ONLY the 14 changed/new families."""
    selected_private: List[Dict[str, Any]] = []
    for fid in CHANGED_AND_NEW_14_IDS:
        assert fid != FROZEN_PILOT_THEORY_ID, "Frozen TH_DC_THV_MAXP_A must be excluded from blind audit ZIP"
        seed = pilot_r2_seed if fid in ("PW_NUC_LWR_CLOZE_A", "LW_FAC_DEMAND_TRF_B") else next12_seed
        selected_private.append(generate_any_24(fid, seed, projection="private"))

    by_subject: Dict[str, List[Dict[str, Any]]] = {"理論": [], "電力": [], "法規": []}
    for it in selected_private:
        by_subject[it["subject"]].append(project_blind_audit(it))

    subject_files = {
        "理論": "theory-next4-blind.html",
        "電力": "power-next5-blind.html",
        "法規": "law-next5-blind.html",
    }

    targets_list = []
    total_subq = 0
    for subj, fname in subject_files.items():
        for q_idx, it in enumerate(by_subject[subj], start=1):
            sub_cnt = int(it["subquestion_count"])
            total_subq += sub_cnt
            targets_list.append(
                {
                    "subject": subj,
                    "html_file": fname,
                    "question": f"Q{q_idx}",
                    "family_id": it["family_id"],
                    "version": it["version"],
                    "seed": it["seed"],
                    "subquestion_count": sub_cnt,
                    "law_status": it.get("law_status", "NOT_APPLICABLE"),
                    "audit_input_hash": it["audit_input_hash"],
                }
            )

    audit_targets_doc = {
        "bundle_scope": "changed_pilot_r2_and_new_12_only",
        "excluded_frozen_families": [
            "TH_DC_THV_MAXP_A (frozen pilot theory, PASS 88pt)",
            "joint9_v2 existing 9 families (immutable)",
        ],
        "total_families": len(targets_list),
        "total_subquestions": total_subq,
        "counts_by_subject": {
            subj: {
                "families": len(by_subject[subj]),
                "subquestions": sum(int(x["subquestion_count"]) for x in by_subject[subj]),
            }
            for subj in ("理論", "電力", "法規")
        },
        "targets": targets_list,
        "required_auditor_output_schema": {
            "type": "array",
            "items": {
                "required": [
                    "subject",
                    "family_id",
                    "version",
                    "question",
                    "audit_input_hash",
                    "independent_answer",
                    "defects",
                    "severity",
                    "verdict",
                    "evidence_gaps",
                ],
                "severity_enum": ["critical", "major", "minor", "hold", "none"],
                "verdict_enum": ["pass", "revise", "reject", "hold"],
                "note": "法規HOLD対象4件は問題成立性・条文整合性の監査は可能だが、正式配信承認は不可（verdictはholdまたはrevise）。",
            },
        },
    }

    instructions_txt = (
        "電験三種オリジナル模試 独立ブラインド監査実行指示書\n"
        "対象：改訂先行試作2件（joint-next3-v1-r2）＋新規12件（joint-next12-v1）＝計14ファミリー・18解答対象\n"
        "除外：凍結済み理論先行試作（TH_DC_THV_MAXP_A）及び既存統合9件は変更なしのため本ZIPから除外\n\n"
        "1. 監査方針\n"
        "- 本ZIPには問題HTML、対象一覧（audit_targets.json）、マニフェストのみを収録し、\n"
        "  生成コード・正答キー・解説・私有台帳・旧監査報告は一切含めていません。\n"
        "- 各HTML内の各問について、独立に解法・根拠を構築して解答を求め、欠陥の有無を監査してください。\n"
        "- 法規のうち4件（LW_TECH_INS_RES_TABLE_A / LW_TECH_GROUND_ABCD_A / LW_SUBLAW_CONSTR_PSE_A / LW_TECH_OVERHEAD_CLEAR_A）は\n"
        "  法令依存HOLD対象です。問題として成立する範囲の監査は可能ですが、正式配信承認は不可です。\n"
        "- LW_FAC_DEMAND_TRF_B は法令非依存（電気施設管理計算）として改訂されています。\n\n"
        "2. 提出JSON仕様（audit_targets.json 内の required_auditor_output_schema 準拠）\n"
        "- 各対象ごとに subject, family_id, version, question, audit_input_hash, independent_answer,\n"
        "  defects, severity (critical/major/minor/hold/none), verdict (pass/revise/reject/hold),\n"
        "  evidence_gaps を出力してください。\n"
    )

    files_to_pack: Dict[str, bytes] = {
        "00_独立ブラインド監査実行指示書.txt": instructions_txt.encode("utf-8"),
        "audit_targets.json": json.dumps(audit_targets_doc, ensure_ascii=False, indent=2).encode("utf-8"),
    }
    for subj, fname in subject_files.items():
        files_to_pack[fname] = render_blind_subject_html(subj, by_subject[subj]).encode("utf-8")

    manifest_entries = []
    for fname in sorted(files_to_pack.keys()):
        data = files_to_pack[fname]
        manifest_entries.append(
            {
                "path": fname,
                "size": len(data),
                "sha256": _sha256_bytes(data),
            }
        )
    manifest_doc = {
        "bundle_type": "independent_blind_audit_next14",
        "total_families": len(targets_list),
        "total_subquestions": total_subq,
        "files": manifest_entries,
    }
    files_to_pack["manifest.json"] = json.dumps(manifest_doc, ensure_ascii=False, indent=2).encode("utf-8")

    os.makedirs(os.path.dirname(output_zip_path), exist_ok=True)
    with zipfile.ZipFile(output_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname in sorted(files_to_pack.keys()):
            zf.writestr(fname, files_to_pack[fname])

    return {
        "zip_path": output_zip_path,
        "targets": targets_list,
        "private_items": selected_private,
        "manifest": manifest_doc,
    }
