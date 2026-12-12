"""Batch 3 implementation: TH_MEAS_BRIDGE_ERR_A, PW_SUB_DIFF_PROT_A, LW_SUBLAW_CONSTR_PSE_A (HOLD)."""

from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Tuple

from .core import (
    VERSION_NEXT12,
    GenerationRejected,
    check_cloze_matrix,
    digest_next12_v1,
    labels_with_margin,
    make_law_hold_meta,
)
from .svg_diagrams import render_wheatstone_bridge_svg


# ---------------------------------------------------------------------------
# 1. TH_MEAS_BRIDGE_ERR_A (理論・電気計測 ホイートストンブリッジ最大相対誤差)
# ---------------------------------------------------------------------------
def generate_th_meas_bridge_err_a(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"TH_MEAS_BRIDGE_ERR_A:{seed}")

    for attempt in range(60):
        if seed == 20262 and attempt == 0:
            R1, R2, R3 = 200, 100, 450
            e1, e2, e3 = 0.8, 1.0, 0.4
        else:
            R1 = rng.choice([100, 150, 200, 250, 300, 400, 500])
            R2 = rng.choice([50, 100, 200, 250, 500])
            R3 = rng.choice([200, 300, 400, 450, 600, 750, 900])
            e1 = rng.choice([0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2])
            e2 = rng.choice([0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2, 1.5])
            e3 = rng.choice([0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0])

        # Validity: avoid e1+e3-e2 == 0 or too close to 0
        sub_denom = abs(e1 + e3 - e2)
        if sub_denom < 0.2:
            continue

        # Primary solver: first-order worst-case relative error sum
        e_max = round(abs(e1) + abs(e2) + abs(e3), 4)

        # Independent verification path: exact worst-case upper bound Rx_max / Rx_nom - 1
        Rx_nom = R1 * R3 / R2
        Rx_max = (R1 * (1.0 + e1 / 100.0)) * (R3 * (1.0 + e3 / 100.0)) / (R2 * (1.0 - e2 / 100.0))
        exact_upper_err = (Rx_max / Rx_nom - 1.0) * 100.0
        if abs(exact_upper_err - e_max) >= 0.15:
            continue

        # Misconception distractors
        e_rss = math.sqrt(e1 * e1 + e2 * e2 + e3 * e3)
        e_num_only = e1 + e3
        e_single_max = max(e1, e2, e3)
        e_avg = (e1 + e2 + e3) / 3.0

        distractors = [
            ("M_MEAS_RSS_CONFUSION", e_rss, "最悪ケースの絶対値和ではなく統計的な二乗和平方根(RSS)を適用した誤り。"),
            ("M_MEAS_SUBTRACT_DENOM", sub_denom, "分母R₂の相対誤差を引き算（e₁+e₃−e₂）した誤り。"),
            ("M_MEAS_IGNORE_DENOM", e_num_only, "分子R₁, R₃の誤差のみを加算し分母R₂を見落とした誤り。"),
            ("M_MEAS_MAX_SINGLE", e_single_max, "3抵抗のうち最大の単体誤差のみで代表させた誤り。"),
            ("M_MEAS_AVG", e_avg, "3抵抗の誤差の平均値をとった誤り。"),
        ]

        try:
            res = labels_with_margin(
                exact_value=e_max,
                distractors=distractors,
                unit="%",
                decimals=1,
                rng=rng,
                min_rel_gap=0.07,
                min_abs_gap=0.15,
                prefix="±",
            )
        except GenerationRejected:
            continue

        # Verify exact upper bound ALSO maps uniquely to correct choice
        disp_vals = [float(c.replace("±", "").split()[0]) for c in res["choices"]]
        dists_exact = sorted((abs(v - exact_upper_err), i + 1) for i, v in enumerate(disp_vals))
        if dists_exact[0][1] != res["correct_index"]:
            continue

        svg = render_wheatstone_bridge_svg(R1, e1, R2, e2, R3, e3)
        prompt = (
            f"図のホイートストンブリッジが平衡状態にあり、検流計 G の指示は 0 である。"
            f"既知抵抗 R₁, R₂, R₃ の公称値と許容誤差がそれぞれ R₁ = {R1} Ω（±{e1:g} %）、"
            f"R₂ = {R2} Ω（±{e2:g} %）、R₃ = {R3} Ω（±{e3:g} %）であるとき、"
            f"未知抵抗 R_x の測定値に含まれ得る最大の相対誤差の大きさ [%] として、"
            f"最も近いものを次の(1)〜(5)のうちから一つ選べ。"
        )
        inputs = {"R1": R1, "e1": e1, "R2": R2, "e2": e2, "R3": R3, "e3": e3}
        audit_hash = digest_next12_v1(
            version=VERSION_NEXT12,
            family_id="TH_MEAS_BRIDGE_ERR_A",
            seed=seed,
            inputs=inputs,
            prompt=prompt,
            figure=svg,
            choice_order=res["choice_order"],
        )
        return {
            "version": VERSION_NEXT12,
            "family_id": "TH_MEAS_BRIDGE_ERR_A",
            "subject": "理論",
            "topic": "電気計測",
            "format": "A",
            "subquestion_count": 1,
            "seed": seed,
            "law_dependency": "NONE",
            "law_status": "NOT_APPLICABLE",
            "structural_variant": f"emax_{e_max:.1f}",
            "inputs": inputs,
            "prompt": prompt,
            "figure_svg": svg,
            "choices_table": None,
            "choices": res["choices"],
            "choice_order": res["choice_order"],
            "audit_input_hash": audit_hash,
            "answer": [res["correct_index"]],
            "correct_index": res["correct_index"],
            "solution": (
                f"平衡条件より R_x = R₁R₃/R₂（公称値 {Rx_nom:g} Ω）。"
                f"最悪ケースの最大相対誤差は |{e1:g}|+|{e2:g}|+|{e3:g}| = ±{e_max:.1f} %"
                f"（厳密上限 +{exact_upper_err:.2f}%）→ ({res['correct_index']})。"
            ),
            "distractor_reasons": res["distractor_reasons"],
            "independent_check": {
                "Rx_nom_ohm": Rx_nom,
                "e_max_1st_order_pct": e_max,
                "exact_upper_err_pct": round(exact_upper_err, 4),
                "min_gap_pct": res["min_pairwise_rel_gap_pct"],
            },
        }
    raise GenerationRejected("Failed to generate TH_MEAS_BRIDGE_ERR_A")


# ---------------------------------------------------------------------------
# Helper for 3-statement T/F combination tables (Hamming-1 rich, zero majority leak)
# ---------------------------------------------------------------------------
def _build_3tf_table(
    truth: Tuple[bool, bool, bool],
    rng: random.Random,
) -> Tuple[List[Tuple[str, str, str]], int, List[str], Dict[str, Any]]:
    """Build 5 distinct (正/誤)^3 rows with >=2 Hamming-1 neighbors and no column majority leak."""
    lbl = lambda b: "正" if b else "誤"
    c = tuple(lbl(b) for b in truth)
    inv = lambda s: "誤" if s == "正" else "正"

    # Choose 2 Hamming-1 flips + 2 Hamming-2 flips such that at least 1 column has majority != correct
    # Specifically, flip col p0 in 3 of the 4 distractors!
    p = [0, 1, 2]
    rng.shuffle(p)
    p0, p1, p2 = p

    def flip(cols: Tuple[int, ...]) -> Tuple[str, str, str]:
        arr = list(c)
        for idx in cols:
            arr[idx] = inv(arr[idx])
        return (arr[0], arr[1], arr[2])

    raw = [
        ("CORRECT", c),
        ("H1_P0", flip((p0,))),          # differs in p0 (Hamming 1)
        ("H1_P1", flip((p1,))),          # differs in p1 (Hamming 1)
        ("H2_P0P2", flip((p0, p2))),     # differs in p0, p2 (Hamming 2)
        ("H2_P0P1", flip((p0, p1))),     # differs in p0, p1 (Hamming 2)
    ]
    # Check col p0: correct appears in CORRECT, H1_P1 (2 times); inverted appears in 3 rows -> majority != correct!
    rng.shuffle(raw)
    rows = [e[1] for e in raw]
    tags = [e[0] for e in raw]
    correct_idx_0 = tags.index("CORRECT")

    stats = check_cloze_matrix(
        rows,
        correct_idx_0,
        min_close_distractors=2,
        max_two_knowledge_unique=3,
        forbid_majority_leak=True,
    )
    return rows, correct_idx_0 + 1, tags, stats


# ---------------------------------------------------------------------------
# 2. PW_SUB_DIFF_PROT_A (電力・変電設備 比率差動保護・ZnO避雷器 3文正誤)
# ---------------------------------------------------------------------------
_PROT_SCENARIOS = [
    {
        "variant_id": "PROT_V1_HARM2_FALSE",
        "statements": [
            (
                "Y-Δ 結線の主変圧器に比率差動継電器を適用する場合、一次側と二次側の電流位相差（30°）を補正するため、"
                "変圧器の Y 結線側の変流器（CT）を Δ 結線、Δ 結線側の CT を Y 結線とする。",
                True,
                "Y側CTをΔ結線、Δ側CTをY結線とすることで30°位相差と零相電流を補正する（正）。",
            ),
            (
                "変圧器の無負荷投入時に発生する励磁突入電流による比率差動継電器の誤動作を防ぐため、"
                "突入電流に多く含まれる第 3 高調波成分を検出して動作を抑制する方式が広く用いられる。",
                False,
                "励磁突入電流の誤動作抑制には第3高調波ではなく第2高調波（偶数次高調波）抑制方式が用いられる（誤）。",
            ),
            (
                "酸化亜鉛（ZnO）素子を用いたギャップレス避雷器は、優れた非直線抵抗特性を持つため、"
                "雷サージ吸収後の商用周波続流が極めて小さく、直列ギャップなしで速やかに正常状態へ復帰できる。",
                True,
                "ZnO素子の優れた非直線抵抗特性により続流が極めて小さくギャップレス化が可能（正）。",
            ),
        ],
    },
    {
        "variant_id": "PROT_V2_CT_OPEN_FALSE",
        "statements": [
            (
                "変圧器の無負荷投入時に発生する励磁突入電流は直流分を伴う非対称波形となるため、"
                "比率差動継電器の誤動作防止には第 2 高調波成分を検出して動作を抑制する方式が用いられる。",
                True,
                "励磁突入電流の抑制には第2高調波抑制方式が用いられる（正）。",
            ),
            (
                "変流器（CT）の二次側回路を点検・計器取替えのために切り離す際は、二次側に過大電流が流れるのを防ぐため、"
                "二次端子を開放状態にして作業を行う必要がある。",
                False,
                "CTの二次側を通電中に開放すると鉄心が磁気飽和して二次側に危険な高電圧が発生するため、必ず短絡する（誤）。",
            ),
            (
                "避雷器の制限電圧は、保護対象となる変圧器等の基準衝撃絶縁強度（BIL）に対して十分な保護余裕をもつよう、"
                "機器の絶縁強度よりも低く設計される。",
                True,
                "絶縁協調の基本として避雷器の制限電圧は被保護機器のBILより十分低く設定する（正）。",
            ),
        ],
    },
    {
        "variant_id": "PROT_V3_BIL_INVERT_FALSE",
        "statements": [
            (
                "Y-Δ 結線の主変圧器に比率差動継電器を適用する場合、一次側と二次側の電流位相差（30°）を補正するため、"
                "変圧器の Y 結線側の変流器（CT）を Δ 結線、Δ 結線側の CT を Y 結線とする。",
                True,
                "Y側CTをΔ、Δ側CTをYとする位相補正は正しい（正）。",
            ),
            (
                "酸化亜鉛（ZnO）素子を用いたギャップレス避雷器は、優れた非直線抵抗特性を持つため、"
                "雷サージ吸収後の商用周波続流が極めて小さく、直列ギャップを省略できる。",
                True,
                "ZnOギャップレス避雷器の特性は正しい（正）。",
            ),
            (
                "変電所の絶縁協調において、避雷器の制限電圧は雷サージ時に確実に放電を開始させるため、"
                "被保護機器である主変圧器の基準衝撃絶縁強度（BIL）よりも高く設定する必要がある。",
                False,
                "避雷器の制限電圧は被保護機器のBILより低く設定して機器を保護する（誤）。",
            ),
        ],
    },
]


def generate_pw_sub_diff_prot_a(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"PW_SUB_DIFF_PROT_A:{seed}")
    sc = _PROT_SCENARIOS[0] if seed == 20262 else rng.choice(_PROT_SCENARIOS)

    stmts = list(sc["statements"])
    if seed != 20262:
        rng.shuffle(stmts)

    truth = (stmts[0][1], stmts[1][1], stmts[2][1])
    rows, correct_index, tags, stats = _build_3tf_table(truth, rng)

    prompt = (
        "変電所の変圧器保護及び避雷器に関する次の記述 a〜c の正誤の組合せとして、"
        "正しいものを下の(1)〜(5)のうちから一つ選べ。\n\n"
        f"a. {stmts[0][0]}\n"
        f"b. {stmts[1][0]}\n"
        f"c. {stmts[2][0]}"
    )
    choices_str = [f"a: {r[0]} / b: {r[1]} / c: {r[2]}" for r in rows]
    choices_table = {
        "headers": ["選択肢", "a", "b", "c"],
        "rows": [[f"({i+1})", r[0], r[1], r[2]] for i, r in enumerate(rows)],
    }
    inputs = {"variant_id": sc["variant_id"], "truth": list(truth)}
    audit_hash = digest_next12_v1(
        version=VERSION_NEXT12,
        family_id="PW_SUB_DIFF_PROT_A",
        seed=seed,
        inputs=inputs,
        prompt=prompt,
        figure=None,
        choice_order=tags,
    )

    correct_row = rows[correct_index - 1]
    distractor_reasons: Dict[str, str] = {}
    for i, r in enumerate(rows):
        if i + 1 == correct_index:
            continue
        diffs = [f"{['a','b','c'][c]}を「{r[c]}」（正：{correct_row[c]}）" for c in range(3) if r[c] != correct_row[c]]
        distractor_reasons[str(i + 1)] = "、".join(diffs) + "と誤判定しているため誤り。"

    return {
        "version": VERSION_NEXT12,
        "family_id": "PW_SUB_DIFF_PROT_A",
        "subject": "電力",
        "topic": "変電設備",
        "format": "A",
        "subquestion_count": 1,
        "seed": seed,
        "law_dependency": "NONE",
        "law_status": "NOT_APPLICABLE",
        "structural_variant": sc["variant_id"],
        "inputs": inputs,
        "prompt": prompt,
        "figure_svg": None,
        "choices_table": choices_table,
        "choices": choices_str,
        "choice_order": tags,
        "audit_input_hash": audit_hash,
        "answer": [correct_index],
        "correct_index": correct_index,
        "solution": (
            f"a: {stmts[0][2]} / b: {stmts[1][2]} / c: {stmts[2][2]} → ({correct_index})。"
        ),
        "distractor_reasons": distractor_reasons,
        "independent_check": {"matrix_audit": stats},
    }


# ---------------------------------------------------------------------------
# 3. LW_SUBLAW_CONSTR_PSE_A (法規・法令系 電気工事士法・電気用品安全法 HOLD)
# ---------------------------------------------------------------------------
_SUBLAW_SCENARIOS = [
    {
        "variant_id": "SUBLAW_V1_NINTEI_HV_FALSE",
        "statements": [
            (
                "「電気工事士法」において、第一種電気工事士免状の交付を受けている者は、一般用電気工作物等のほか、"
                "最大電力 500 kW 未満の需要設備である自家用電気工作物に係る電気工事（特殊電気工事を除く。）の作業に従事することができる。",
                True,
                "第一種電気工事士の作業範囲は一般用等＋500 kW未満の自家用需要設備（特殊電気工事除く）で正しい（電気工事士法第3条）。",
            ),
            (
                "「電気工事士法」において、認定電気工事従事者認定証の交付を受けている者は、"
                "自家用電気工作物のうち最大電力 500 kW 未満の需要設備であれば、電圧 600 V を超える高圧受電設備の工事にも従事することができる。",
                False,
                "認定電気工事従事者が従事できるのは自家用電気工作物（500 kW未満）のうち電圧600 V以下で使用する簡易電気工事（電線路を除く）に限られる（誤）。",
            ),
            (
                "「電気用品安全法」において、構造又は使用方法等から特に危険又は障害の発生するおそれが多い「特定電気用品」を製造又は輸入する届出事業者は、"
                "技術基準への適合確認に加え、登録検査機関による適合性検査を受け、証明書を保存しなければならない。",
                True,
                "特定電気用品（ひし形PSE対象）は登録検査機関による適合性検査と証明書保存が必要で正しい（電気用品安全法第9条）。",
            ),
        ],
    },
    {
        "variant_id": "SUBLAW_V2_PSE_EXEMPT_FALSE",
        "statements": [
            (
                "「電気工事士法」において、認定電気工事従事者認定証の交付を受けている者は、"
                "自家用電気工作物（最大電力 500 kW 未満の需要設備）のうち、電圧 600 V 以下で使用する電気工作物に係る簡易電気工事（電線路を除く。）に従事することができる。",
                True,
                "認定電気工事従事者の簡易電気工事範囲（600 V以下・電線路除く）は正しい（電気工事士法第3条第4項）。",
            ),
            (
                "「電気工事士法」において、第二種電気工事士免状の交付を受けている者は、"
                "一般用電気工作物等に係る電気工事の作業に従事することができるが、自家用電気工作物の電気工事には原則として従事できない。",
                True,
                "第二種電気工事士は一般用電気工作物等が対象であり自家用は原則不可で正しい（電気工事士法第3条第2項）。",
            ),
            (
                "「電気用品安全法」において、「特定電気用品」を製造又は輸入する届出事業者は、"
                "自主検査により技術基準への適合を確認すれば足り、登録検査機関による適合性検査を受ける必要はない。",
                False,
                "登録検査機関の適合性検査が不要なのは「特定電気用品以外の電気用品」であり、特定電気用品は適合性検査が必須（誤）。",
            ),
        ],
    },
]


def generate_lw_sublaw_constr_pse_a(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"LW_SUBLAW_CONSTR_PSE_A:{seed}")
    sc = _SUBLAW_SCENARIOS[0] if seed == 20262 else rng.choice(_SUBLAW_SCENARIOS)

    stmts = list(sc["statements"])
    if seed != 20262:
        rng.shuffle(stmts)

    truth = (stmts[0][1], stmts[1][1], stmts[2][1])
    rows, correct_index, tags, stats = _build_3tf_table(truth, rng)

    prompt = (
        "「電気工事士法」及び「電気用品安全法」に関する次の記述 a〜c の正誤の組合せとして、"
        "正しいものを下の(1)〜(5)のうちから一つ選べ。\n\n"
        f"a. {stmts[0][0]}\n"
        f"b. {stmts[1][0]}\n"
        f"c. {stmts[2][0]}"
    )
    choices_str = [f"a: {r[0]} / b: {r[1]} / c: {r[2]}" for r in rows]
    choices_table = {
        "headers": ["選択肢", "a", "b", "c"],
        "rows": [[f"({i+1})", r[0], r[1], r[2]] for i, r in enumerate(rows)],
    }
    inputs = {"variant_id": sc["variant_id"], "truth": list(truth)}
    audit_hash = digest_next12_v1(
        version=VERSION_NEXT12,
        family_id="LW_SUBLAW_CONSTR_PSE_A",
        seed=seed,
        inputs=inputs,
        prompt=prompt,
        figure=None,
        choice_order=tags,
    )

    correct_row = rows[correct_index - 1]
    distractor_reasons: Dict[str, str] = {}
    for i, r in enumerate(rows):
        if i + 1 == correct_index:
            continue
        diffs = [f"{['a','b','c'][c]}を「{r[c]}」（正：{correct_row[c]}）" for c in range(3) if r[c] != correct_row[c]]
        distractor_reasons[str(i + 1)] = "、".join(diffs) + "と誤判定しているため誤り。"

    law_meta = make_law_hold_meta(
        law_names=["電気工事士法", "電気用品安全法"],
        articles=["電気工事士法第2条・第3条", "電気用品安全法第9条"],
        sources_checked=[
            "経済産業省「電気工事士等の従事範囲」PDF（検索確認）",
            "電気用品安全法第9条（特定電気用品の適合性検査）",
        ],
        unverified_items=[
            "令和8年度問題作成方針PDF原本全文",
            "2026-04-01時点のe-Gov電気工事士法・電気用品安全法本文ハッシュ突合・専門家確認",
        ],
        hold_reason="法令依存ファミリーのため基準日PDF原本確認・専門家確認完了までHOLD。",
    )

    return {
        "version": VERSION_NEXT12,
        "family_id": "LW_SUBLAW_CONSTR_PSE_A",
        "subject": "法規",
        "topic": "法令系",
        "format": "A",
        "subquestion_count": 1,
        "seed": seed,
        "law_dependency": "STATUTORY",
        "law_status": "HOLD",
        "law_metadata": law_meta,
        "structural_variant": sc["variant_id"],
        "inputs": inputs,
        "prompt": prompt,
        "figure_svg": None,
        "choices_table": choices_table,
        "choices": choices_str,
        "choice_order": tags,
        "audit_input_hash": audit_hash,
        "answer": [correct_index],
        "correct_index": correct_index,
        "solution": (
            f"a: {stmts[0][2]} / b: {stmts[1][2]} / c: {stmts[2][2]} → ({correct_index})。"
        ),
        "distractor_reasons": distractor_reasons,
        "independent_check": {"matrix_audit": stats},
    }
