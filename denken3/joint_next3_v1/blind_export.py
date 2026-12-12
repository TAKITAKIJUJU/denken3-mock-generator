"""Spoiler-free blind HTML renderer and independent blind audit ZIP packager for joint_next3_v1.

Strictly excludes:
- answers, explanations, distractor rationales, solver code, private records, and legacy audit data.
"""

from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path
from typing import Any
import zipfile

from .families import CandidateResult, candidate

_BLIND_CSS = (
    "body{max-width:48rem;margin:auto;padding:1rem;font:1rem/1.6 system-ui,'Noto Sans CJK JP',sans-serif;"
    "overflow-wrap:anywhere;color:#111;background:#fff}"
    "svg{max-width:100%;height:auto;display:block;margin:1rem auto}"
    "code{overflow-wrap:anywhere;font-size:.9em}"
    ".hash{font-size:.8em;color:#555}"
    ".table-wrap{overflow-x:auto;max-width:100%;margin:.75rem 0}"
    "table{width:100%;border-collapse:collapse;table-layout:fixed}"
    "th,td{padding:.35rem .4rem;border:1px solid #aaa;text-align:left;overflow-wrap:anywhere}"
    "th:first-child,td:first-child{width:4.2em;text-align:center;white-space:nowrap}"
    "section{border-top:1px solid #aaa;margin:1.5em 0;padding-top:.5em}"
    "ol{padding-left:1.5em}li{margin:.3em 0}"
)


def render_blind_html(
    *,
    subject_label: str,
    title: str,
    seed: int,
    question_label: str,
    family_id: str,
    res: CandidateResult,
) -> str:
    """Render a strictly blind, CSP-locked, self-contained HTML page for 1 pilot item."""
    view = res.view
    audit_hash = res.private_record["hash"]

    parts_html: list[str] = []
    for part in view["parts"]:
        parts_html.append(f"<p>{html.escape(part['prompt'])}</p>")
        cols = part.get("columns")
        if cols:
            th = "".join(f"<th>（{html.escape(c)}）</th>" for c in cols)
            rows_html: list[str] = []
            for idx, ch in enumerate(part["choices"], start=1):
                tds = "".join(f"<td>{html.escape(cell)}</td>" for cell in ch["cells"])
                rows_html.append(f"<tr><td>({idx})</td>{tds}</tr>")
            parts_html.append(
                f'<div class="table-wrap"><table><thead><tr><th>選択肢</th>{th}</tr></thead>'
                f"<tbody>{''.join(rows_html)}</tbody></table></div>"
            )
        else:
            lis = "".join(f"<li>{html.escape(ch['text'])}</li>" for ch in part["choices"])
            parts_html.append(f"<ol>{lis}</ol>")

    fig_html = view["figure"] if view["figure"] else ""
    return (
        '<!doctype html><html lang="ja"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
        f"<title>{html.escape(title)}</title>"
        f"<style>{_BLIND_CSS}</style></head><body>"
        f"<h1>{html.escape(subject_label)}：代表試作 独立ブラインド監査（1ファミリー）</h1>"
        f"<p>joint-next3-v1 固定試作（seed={seed}、完成模試ではありません）。</p>"
        f"<section><h2>{html.escape(question_label)} ({html.escape(family_id)})</h2>"
        f'<p class="hash">audit_input_hash: <code>{html.escape(audit_hash)}</code></p>'
        f"<p>{html.escape(view['stem'])}</p>"
        f"{fig_html}"
        f"{''.join(parts_html)}"
        "</section></body></html>"
    )


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def build_blind_audit_zip(
    zip_path: Path,
    *,
    seed: int = 20261,
) -> tuple[dict[str, CandidateResult], dict[str, Any]]:
    """Build the independent blind audit ZIP (3 items only; zero code/answers/explanations)."""
    specs = [
        ("theory-pilot-blind.html", "理論", "joint-next3-v1 独立ブラインド監査（理論）", "Q1", "TH_DC_THV_MAXP_A"),
        ("power-pilot-blind.html", "電力", "joint-next3-v1 独立ブラインド監査（電力）", "Q1", "PW_NUC_LWR_CLOZE_A"),
        ("law-pilot-blind.html", "法規", "joint-next3-v1 独立ブラインド監査（法規）", "Q1", "LW_FAC_DEMAND_TRF_B"),
    ]

    results: dict[str, CandidateResult] = {}
    file_bytes: dict[str, bytes] = {}
    hashes: dict[str, str] = {}

    for fname, subj, title, qlabel, fid in specs:
        res = candidate(fid, seed)
        results[fid] = res
        hashes[fid] = res.private_record["hash"]
        doc = render_blind_html(
            subject_label=subj,
            title=title,
            seed=seed,
            question_label=qlabel,
            family_id=fid,
            res=res,
        )
        file_bytes[fname] = doc.encode("utf-8")

    instructions = (
        "joint-next3-v1 代表3ファミリー 独立ブラインド監査実行指示書\n"
        f"固定seed: {seed}（3科目各1ファミリー、合計4解答対象）\n\n"
        "1. 目的と前提\n"
        "新規未実装15ファミリーのうち先行試作した代表3ファミリー（理論1問・電力1問・法規1問）の実出力を、\n"
        "作成者・元コード・正答・解説・旧監査原本から完全に独立して評価する。\n"
        "本ZIPには問題HTMLと本指示書・マニフェストのみを同梱し、コード・正答・解説・過去監査結果は一切含めない。\n\n"
        "2. 対象内訳\n"
        "- theory-pilot-blind.html : Q1 (TH_DC_THV_MAXP_A / 理論・A問題・1解答対象・回路図SVG付き)\n"
        "- power-pilot-blind.html  : Q1 (PW_NUC_LWR_CLOZE_A / 電力・A問題・1解答対象・4空欄5択組合せ表)\n"
        "- law-pilot-blind.html    : Q1 (LW_FAC_DEMAND_TRF_B / 法規・電気施設管理・B問題・2解答対象・日負荷曲線SVG付き)\n"
        "  ※法規Q1は法令非依存の施設管理物理計算として作成しているが、法令前提の混入有無も独立確認すること。\n\n"
        "3. 検査観点\n"
        "- 全3問（4解答対象）を独立に解き、正答の成立・最近接一意性・物理妥当性・単位整合を確認する。\n"
        "- 知識問題（電力Q1）は事実正確性・適用条件・反例・多数決/長さ/部分知識による推測耐性を検査する。\n"
        "- 図は本文との一致、電源極性・接続・目盛・ラベルの明瞭さ、および解答漏洩の有無を確認する。\n"
        "- 日本語の自然さ、本試験相当の思考負荷、誤答の誘引性を評価する。\n\n"
        "4. 要求する出力形式（JSON）\n"
        "科目別・ファミリー別のJSON配列（計3要素）を出力すること。各要素は以下を必須キーとする：\n"
        "{\n"
        '  "subject": "理論" | "電力" | "法規",\n'
        '  "family_id": "TH_DC_THV_MAXP_A" | "PW_NUC_LWR_CLOZE_A" | "LW_FAC_DEMAND_TRF_B",\n'
        '  "question": "Q1",\n'
        '  "audit_input_hash": "<HTML記載の64文字SHA-256をそのまま転記>",\n'
        '  "independent_answer": [1..5の整数配列（法規Q1は長さ2、理論・電力は長さ1；解答不能時はnull）],\n'
        '  "reasoning": "独立解法の要点",\n'
        '  "defects": ["検出した欠陥の配列（なければ空配列）"],\n'
        '  "confidence": "high" | "medium" | "low",\n'
        '  "verdict": "pass" | "revise" | "hold",\n'
        '  "severity": "none" | "minor" | "major" | "critical" | "hold",\n'
        '  "evidence_gaps": ["公式過去問原本未照合・実機表示未確認など確認不能事項の配列"]\n'
        "}\n\n"
        "5. 厳守事項\n"
        "- 利用者向けチャット本文に問題文・正答・解法を露出しないこと。\n"
        "- 専門家承認や正式配信の代替とはしないこと。\n"
    )
    file_bytes["00_独立ブラインド監査実行指示書.txt"] = instructions.encode("utf-8")

    manifest_files = [
        {"path": name, "bytes": len(raw), "sha256": _sha256_bytes(raw)}
        for name, raw in sorted(file_bytes.items())
    ]
    manifest = {
        "package": "joint-next3-v1-blind-audit-pilot",
        "version": "joint-next3-v1",
        "seed": seed,
        "scope": "3 pilot families (4 answer targets); zero code/answers/explanations/legacy audits",
        "audit_input_hashes": hashes,
        "files": manifest_files,
    }
    file_bytes["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")

    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, raw in sorted(file_bytes.items()):
            zf.writestr(name, raw)

    return results, manifest
