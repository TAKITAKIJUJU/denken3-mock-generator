"""Batch 1 implementation: TH_TRANS_SW_RC_A, PW_TRANS_PZ_SHORT_B, LW_TECH_INS_RES_TABLE_A (HOLD)."""

from __future__ import annotations

import math
import random
from fractions import Fraction
from typing import Any, Dict, List, Tuple

from .core import (
    VERSION_NEXT12,
    GenerationRejected,
    check_cloze_matrix,
    digest_next12_v1,
    labels_with_margin,
    make_law_hold_meta,
)
from .svg_diagrams import render_rc_switch_svg, render_short_circuit_sld_svg


# ---------------------------------------------------------------------------
# 1. TH_TRANS_SW_RC_A (理論・過渡現象)
# ---------------------------------------------------------------------------
_EXP_HINTS = {
    0.5: ("e⁻⁰·⁵ ≒ 0.607", math.exp(-0.5)),
    1.0: ("e⁻¹ ≒ 0.368", math.exp(-1.0)),
    2.0: ("e⁻² ≒ 0.135", math.exp(-2.0)),
}


def generate_th_trans_sw_rc_a(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"TH_TRANS_SW_RC_A:{seed}")

    for attempt in range(50):
        if seed == 20262 and attempt == 0:
            E, R1_k, R2_k, C_uF, ratio = 60, 2.0, 4.0, 5.0, 1.0
        else:
            E = rng.choice([30, 40, 50, 60, 80, 90, 100, 120])
            R1_k = rng.choice([1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0])
            R2_k = rng.choice([2.0, 3.0, 4.0, 5.0, 6.0, 8.0])
            C_uF = rng.choice([2.0, 4.0, 5.0, 6.0, 8.0, 10.0])
            ratio = rng.choice([0.5, 1.0, 2.0])

        # Validity constraint: R1/R2 >= 0.4 so v0 is clearly separated from E
        if R1_k / R2_k < 0.4:
            continue

        tau_ms = R2_k * C_uF
        t_ms = ratio * tau_ms
        if abs(t_ms - round(t_ms, 1)) > 1e-9:
            continue

        # Primary solver: voltage divider v0 -> exponential decay
        v0 = E * R2_k / (R1_k + R2_k)
        v_t = v0 * math.exp(-t_ms / tau_ms)

        # Independent verification path: discharge current i(0+)=v0/R2 -> i(t) -> vC=R2*i(t)
        i0_mA = v0 / R2_k
        i_t_mA = i0_mA * math.exp(-t_ms / tau_ms)
        v_t_ind = R2_k * i_t_mA
        if abs(v_t - v_t_ind) > 1e-9:
            raise GenerationRejected("Independent current-path solver mismatch")
        if not (0 < v_t < v0 < E):
            raise GenerationRejected("Boundary violation: 0 < v_C(t) < v0 < E")

        # Misconception distractors
        tau_sum = (R1_k + R2_k) * C_uF
        tau_par = (R1_k * R2_k / (R1_k + R2_k)) * C_uF
        distractors = [
            ("M_TR_V0_EQUALS_E", E * math.exp(-t_ms / tau_ms), "初期電圧v_C(0-)をR1分圧せず電源電圧Eそのままとして計算した誤り。"),
            ("M_TR_TAU_SUM", v0 * math.exp(-t_ms / tau_sum), "スイッチ開放後の時定数を(R1+R2)Cと誤認した誤り。"),
            ("M_TR_CHARGE_FORMULA", v0 * (1.0 - math.exp(-t_ms / tau_ms)), "放電回路に充電式 1−e^(−t/τ) を誤適用した誤り。"),
            ("M_TR_TAU_PARALLEL", v0 * math.exp(-t_ms / tau_par), "充電時のテブナン時定数(R1//R2)Cを放電時にも流用した誤り。"),
            ("M_TR_TAU_R1_ONLY", v0 * math.exp(-t_ms / (R1_k * C_uF)), "放電抵抗をR2ではなくR1と取り違えた誤り。"),
        ]

        dec = 1 if v_t >= 10.0 else 2
        try:
            res = labels_with_margin(
                exact_value=v_t,
                distractors=distractors,
                unit="V",
                decimals=dec,
                rng=rng,
                min_rel_gap=0.06,
                min_abs_gap=0.4,
            )
        except GenerationRejected:
            continue

        exp_hint_str, _ = _EXP_HINTS[ratio]
        svg = render_rc_switch_svg(E, R1_k, R2_k, C_uF)
        prompt = (
            f"図の回路において、スイッチ S を閉じて十分時間が経過し、定常状態に達している。"
            f"時刻 t = 0 でスイッチ S を開いたとき、t = {t_ms:g} ms におけるコンデンサの端子電圧 v_C [V] として、"
            f"最も近いものを次の(1)〜(5)のうちから一つ選べ。"
            f"ただし、E = {E} V、R₁ = {R1_k:g} kΩ、R₂ = {R2_k:g} kΩ、C = {C_uF:g} μF、{exp_hint_str} とする。"
        )
        inputs = {
            "E": E,
            "R1_k": R1_k,
            "R2_k": R2_k,
            "C_uF": C_uF,
            "t_ms": t_ms,
            "t_ratio_tau": ratio,
        }
        audit_hash = digest_next12_v1(
            version=VERSION_NEXT12,
            family_id="TH_TRANS_SW_RC_A",
            seed=seed,
            inputs=inputs,
            prompt=prompt,
            figure=svg,
            choice_order=res["choice_order"],
        )
        return {
            "version": VERSION_NEXT12,
            "family_id": "TH_TRANS_SW_RC_A",
            "subject": "理論",
            "topic": "過渡現象",
            "format": "A",
            "subquestion_count": 1,
            "seed": seed,
            "law_dependency": "NONE",
            "law_status": "NOT_APPLICABLE",
            "structural_variant": f"ratio_{ratio:g}",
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
                f"t<0定常状態でv_C(0-)={v0:.3f} V。t>=0でS開放により放電時定数τ=R₂C={tau_ms:g} ms。"
                f"よってv_C({t_ms:g} ms)={v_t:.3f} V → ({res['correct_index']})。"
            ),
            "distractor_reasons": res["distractor_reasons"],
            "independent_check": {
                "v0_V": round(v0, 6),
                "tau_ms": tau_ms,
                "v_t_primary_V": round(v_t, 6),
                "v_t_current_path_V": round(v_t_ind, 6),
                "min_gap_pct": res["min_pairwise_rel_gap_pct"],
            },
        }
    raise GenerationRejected("Failed to generate TH_TRANS_SW_RC_A")


# ---------------------------------------------------------------------------
# 2. PW_TRANS_PZ_SHORT_B (電力・送電 %Z短絡＋限流リアクトル)
# ---------------------------------------------------------------------------
_PZ_CONFIGS = [
    # (Sbase_MVA, Vn_kV, pZ_sys, S_trf_MVA, pZ_trf_own, X_line_ohm, I_cb_kA)
    (10.0, 6.6, 2.0, 5.0, 6.0, 0.26, 3.0),
    (10.0, 6.6, 2.5, 5.0, 7.0, 0.22, 2.8),
    (10.0, 6.6, 1.8, 4.0, 5.0, 0.30, 2.5),
    (10.0, 6.6, 3.0, 5.0, 6.5, 0.20, 3.0),
    (20.0, 6.6, 3.5, 10.0, 7.5, 0.18, 4.0),
    (100.0, 66.0, 4.0, 50.0, 8.0, 2.4, 2.5),
    (100.0, 66.0, 3.0, 40.0, 7.2, 2.8, 2.2),
    (100.0, 66.0, 5.0, 50.0, 9.0, 2.0, 2.4),
    (50.0, 22.0, 2.5, 25.0, 7.0, 0.85, 3.5),
    (50.0, 22.0, 3.0, 20.0, 6.4, 0.70, 3.2),
]


def generate_pw_trans_pz_short_b(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"PW_TRANS_PZ_SHORT_B:{seed}")

    for attempt in range(50):
        if seed == 20262 and attempt == 0:
            Sbase, Vn, pZ_sys, Strf, pZ_trf, X_line, I_cb = _PZ_CONFIGS[0]
        else:
            base_cfg = rng.choice(_PZ_CONFIGS)
            Sbase, Vn, pZ_sys, Strf, pZ_trf, X_line, I_cb = base_cfg
            # Mildly perturb parameters on non-fixed seeds for rich input diversity
            if attempt > 0 or seed != 20262:
                pZ_sys = round(pZ_sys + rng.choice([-0.4, -0.2, 0.0, 0.2, 0.4]), 1)
                X_line = round(X_line * rng.choice([0.9, 1.0, 1.1]), 2)
                if pZ_sys <= 0.5:
                    continue

        # Primary solver: %Z base conversion on Sbase
        pZ_trf_base = pZ_trf * (Sbase / Strf)
        pZ_line_base = 100.0 * X_line * Sbase / (Vn * Vn)
        pZ_tot = pZ_sys + pZ_trf_base + pZ_line_base
        Ps_MVA = Sbase * 100.0 / pZ_tot
        Is_kA = Ps_MVA / (math.sqrt(3.0) * Vn)

        if I_cb >= 0.85 * Is_kA or I_cb <= 0.40 * Is_kA:
            I_cb = round(Is_kA * rng.choice([0.62, 0.68, 0.72]), 1)
        if not (0.40 * Is_kA < I_cb < 0.85 * Is_kA):
            continue

        X_tot_ohm = (pZ_tot / 100.0) * (Vn * Vn) / Sbase
        X_req_ohm = (Vn / math.sqrt(3.0)) / I_cb
        X_r_ohm = X_req_ohm - X_tot_ohm
        if X_r_ohm <= 0.05:
            continue

        # Independent verification path: direct Ohm conversion on secondary Vn base
        X_sys_ohm = (pZ_sys / 100.0) * (Vn * Vn) / Sbase
        X_trf_ohm = (pZ_trf / 100.0) * (Vn * Vn) / Strf
        X_tot_ind = X_sys_ohm + X_trf_ohm + X_line
        Is_ind_kA = (Vn / math.sqrt(3.0)) / X_tot_ind
        X_r_ind = (Vn / math.sqrt(3.0)) / I_cb - X_tot_ind
        if abs(Is_kA - Is_ind_kA) > 1e-9 or abs(X_r_ohm - X_r_ind) > 1e-9:
            raise GenerationRejected("Primary %Z vs direct-Ohm solver mismatch")

        # Misconception distractors (a)
        pZ_no_conv = pZ_sys + pZ_trf + pZ_line_base
        Is_no_conv = (Sbase * 100.0 / pZ_no_conv) / (math.sqrt(3.0) * Vn)
        Is_sqrt3_mul = Is_kA * math.sqrt(3.0)
        Is_sqrt3_div = Is_kA / math.sqrt(3.0)
        pZ_no_line = pZ_sys + pZ_trf_base
        Is_no_line = (Sbase * 100.0 / pZ_no_line) / (math.sqrt(3.0) * Vn)
        Is_no_conv_no_line = (Sbase * 100.0 / (pZ_sys + pZ_trf)) / (math.sqrt(3.0) * Vn)

        distractors_a = [
            ("M_PZ_FORGET_BASE_CONV", Is_no_conv, "変圧器%Zの基準容量換算を忘れてそのまま加算した誤り。"),
            ("M_PZ_SQRT3_MUL", Is_sqrt3_mul, "三相短絡電流算出で√3を掛け誤った誤り。"),
            ("M_PZ_SQRT3_DIV", Is_sqrt3_div, "三相短絡電流算出で√3を余分に割った誤り。"),
            ("M_PZ_OMIT_LINE", Is_no_line, "線路リアクタンスの加算を見落とした誤り。"),
            ("M_PZ_NO_CONV_NO_LINE", Is_no_conv_no_line, "基準容量換算と線路リアクタンスの両方を見落とした誤り。"),
        ]

        # Misconception distractors (b)
        distractors_b = [
            ("M_PZ_FORGET_SUBTRACT_XTOT", X_req_ohm, "既設系統リアクタンスX_totを引かず必要総値X_reqをそのまま回答した誤り。"),
            ("M_PZ_USE_XTOT", X_tot_ohm, "挿入リアクトルではなく既設系統リアクタンスX_totを回答した誤り。"),
            ("M_PZ_XR_SQRT3_MUL", X_r_ohm * math.sqrt(3.0), "相電圧ではなく線間電圧Vnを用いて√3倍となった誤り。"),
            ("M_PZ_XR_SQRT3_DIV", X_r_ohm / math.sqrt(3.0), "√3で余分に割った誤り。"),
            ("M_PZ_XR_NO_CONV", X_req_ohm - (pZ_no_conv / 100.0) * (Vn * Vn) / Sbase, "(a)で変圧器基準容量換算を忘れたX_totを用いた誤り。"),
        ]

        try:
            res_a = labels_with_margin(
                exact_value=Is_kA,
                distractors=distractors_a,
                unit="kA",
                decimals=2,
                rng=rng,
                min_rel_gap=0.08,
                min_abs_gap=0.2,
            )
            res_b = labels_with_margin(
                exact_value=X_r_ohm,
                distractors=distractors_b,
                unit="Ω",
                decimals=2,
                rng=rng,
                min_rel_gap=0.08,
                min_abs_gap=0.08,
            )
        except GenerationRejected:
            continue

        svg = render_short_circuit_sld_svg(Sbase, pZ_sys, Strf, pZ_trf, Vn, X_line)
        prompt = (
            f"図の単線結線図に示す三相系統において、上位系統の百分率リアクタンスは基準容量 {Sbase:g} MVA 基準で {pZ_sys:g} %、"
            f"変圧器は定格容量 {Strf:g} MVA・自己容量基準で {pZ_trf:g} %、"
            f"二次側（線間電圧 {Vn:g} kV）の線路リアクタンスは 1 線あたり {X_line:g} Ω である。抵抗分は無視するものとする。\n"
            f"(a) 故障点 F で三相短絡が発生したときの三相短絡電流 I_s [kA] として、最も近いものを次の(1)〜(5)のうちから一つ選べ。\n"
            f"(b) 故障点 F の三相短絡電流を遮断器の定格遮断電流 {I_cb:g} kA 以下に抑えるため、二次側母線に直列に限流リアクトルを挿入したい。"
            f"必要な 1 相あたりのリアクタンス最小値 X_r [Ω] として、最も近いものを次の(1)〜(5)のうちから一つ選べ。"
        )
        inputs = {
            "Sbase_MVA": Sbase,
            "Vn_kV": Vn,
            "pZ_sys_base": pZ_sys,
            "S_trf_MVA": Strf,
            "pZ_trf_own": pZ_trf,
            "X_line_ohm": X_line,
            "I_cb_kA": I_cb,
        }
        choice_order = {"a": res_a["choice_order"], "b": res_b["choice_order"]}
        audit_hash = digest_next12_v1(
            version=VERSION_NEXT12,
            family_id="PW_TRANS_PZ_SHORT_B",
            seed=seed,
            inputs=inputs,
            prompt=prompt,
            figure=svg,
            choice_order=choice_order,
        )
        return {
            "version": VERSION_NEXT12,
            "family_id": "PW_TRANS_PZ_SHORT_B",
            "subject": "電力",
            "topic": "送電",
            "format": "B",
            "subquestion_count": 2,
            "seed": seed,
            "law_dependency": "NONE",
            "law_status": "NOT_APPLICABLE",
            "structural_variant": f"Vn{Vn:g}_Sbase{Sbase:g}",
            "inputs": inputs,
            "prompt": prompt,
            "figure_svg": svg,
            "choices_table": None,
            "choices": {"a": res_a["choices"], "b": res_b["choices"]},
            "choice_order": choice_order,
            "audit_input_hash": audit_hash,
            "answer": [res_a["correct_index"], res_b["correct_index"]],
            "correct_indices": {"a": res_a["correct_index"], "b": res_b["correct_index"]},
            "solution": (
                f"(a) {Sbase:g} MVA基準合成%X={pZ_tot:.2f}%より I_s={Is_kA:.3f} kA → ({res_a['correct_index']})。\n"
                f"(b) 既設X_tot={X_tot_ohm:.3f} Ω、必要総X_req={X_req_ohm:.3f} Ωより X_r={X_r_ohm:.3f} Ω → ({res_b['correct_index']})。"
            ),
            "distractor_reasons": {"a": res_a["distractor_reasons"], "b": res_b["distractor_reasons"]},
            "independent_check": {
                "Is_primary_kA": round(Is_kA, 6),
                "Is_ohm_path_kA": round(Is_ind_kA, 6),
                "Xr_primary_ohm": round(X_r_ohm, 6),
                "Xr_ohm_path_ohm": round(X_r_ind, 6),
                "min_gap_pct_a": res_a["min_pairwise_rel_gap_pct"],
                "min_gap_pct_b": res_b["min_pairwise_rel_gap_pct"],
            },
        }
    raise GenerationRejected("Failed to generate PW_TRANS_PZ_SHORT_B")


# ---------------------------------------------------------------------------
# 3. LW_TECH_INS_RES_TABLE_A (法規・技術基準 絶縁抵抗 HOLD)
# ---------------------------------------------------------------------------
_INS_VARIANTS = [
    {
        "variant_id": "INS_V1_STD_4",
        "items": [
            ("単相 3 線式 100/200 V（中性線接地）の 200 V 機器分岐回路の絶縁抵抗", "以上", "0.1 MΩ", "0.2 MΩ"),
            ("三相 3 線式 200 V（1 線接地）の動力分岐回路の絶縁抵抗", "以上", "0.2 MΩ", "0.1 MΩ"),
            ("三相 3 線式 400 V（中性点接地、対地電圧約 230 V）の動力分岐回路の絶縁抵抗", "以上", "0.4 MΩ", "0.2 MΩ"),
            ("絶縁抵抗測定が困難な低圧電路における、使用電圧印加時の漏えい電流", "以下", "1 mA", "15 mA"),
        ],
    },
    {
        "variant_id": "INS_V2_UNGROUNDED_200",
        "items": [
            ("単相 2 線式 100 V（1 線接地）の屋内電灯分岐回路の絶縁抵抗", "以上", "0.1 MΩ", "0.2 MΩ"),
            ("三相 3 線式 200 V（非接地式）の動力分岐回路の絶縁抵抗", "以上", "0.2 MΩ", "0.4 MΩ"),
            ("三相 3 線式 440 V（中性点接地）の低圧動力回路の絶縁抵抗", "以上", "0.4 MΩ", "0.2 MΩ"),
            ("絶縁抵抗測定が困難な低圧電路における、使用電圧印加時の漏えい電流", "以下", "1 mA", "10 mA"),
        ],
    },
]


def generate_lw_tech_ins_res_table_a(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"LW_TECH_INS_RES_TABLE_A:{seed}")
    var = _INS_VARIANTS[0] if seed == 20262 else rng.choice(_INS_VARIANTS)

    # Shuffle the order of the 4 bullets on non-fixed seeds for structural diversity
    items = list(var["items"])
    if seed != 20262:
        rng.shuffle(items)

    correct = tuple(it[2] for it in items)
    alt = tuple(it[3] for it in items)

    # Same mathematically proven partial-knowledge-resistant matrix pattern
    perm = [0, 1, 2, 3]
    rng.shuffle(perm)
    patterns = [
        ("CORRECT", (0, 0, 0, 0)),
        ("CLOSE_3OF4_A", (0, 0, 0, 1)),
        ("CLOSE_3OF4_B", (0, 1, 0, 0)),
        ("DIST_2OF4_A", (1, 1, 0, 0)),
        ("DIST_2OF4_B", (0, 1, 1, 0)),
    ]
    raw_entries = []
    for tag, pat in patterns:
        row_list = [""] * 4
        for idx_in_pat, col_idx in enumerate(perm):
            row_list[col_idx] = correct[col_idx] if pat[idx_in_pat] == 0 else alt[col_idx]
        raw_entries.append((tag, tuple(row_list)))

    rng.shuffle(raw_entries)
    rows = [e[1] for e in raw_entries]
    tags = [e[0] for e in raw_entries]
    correct_idx_0 = tags.index("CORRECT")
    matrix_stats = check_cloze_matrix(
        rows,
        correct_idx_0,
        min_close_distractors=2,
        max_two_knowledge_unique=1,
        forbid_majority_leak=True,
    )

    slots = ["ア", "イ", "ウ", "エ"]
    bullets = "\n".join(
        f"・{items[i][0]}：（ {slots[i]} ）{items[i][1]}" for i in range(4)
    )
    prompt = (
        "「電気設備に関する技術基準を定める省令」第 58 条及び「電気設備の技術基準の解釈」第 14 条に基づき、"
        "電気使用場所の低圧電路における絶縁性能の法定基準値を考える。"
        "次の(ア)〜(エ)に当てはまる値の組合せとして、正しいものを下の(1)〜(5)のうちから一つ選べ。\n\n"
        f"{bullets}"
    )
    choices_str = [
        f"(ア) {r[0]} / (イ) {r[1]} / (ウ) {r[2]} / (エ) {r[3]}" for r in rows
    ]
    choices_table = {
        "headers": ["選択肢", "(ア)", "(イ)", "(ウ)", "(エ)"],
        "rows": [[f"({i+1})", r[0], r[1], r[2], r[3]] for i, r in enumerate(rows)],
    }
    inputs = {
        "variant_id": var["variant_id"],
        "slot_labels": [it[0] for it in items],
        "correct_tuple": list(correct),
    }
    audit_hash = digest_next12_v1(
        version=VERSION_NEXT12,
        family_id="LW_TECH_INS_RES_TABLE_A",
        seed=seed,
        inputs=inputs,
        prompt=prompt,
        figure=None,
        choice_order=tags,
    )

    distractor_reasons: Dict[str, str] = {}
    for i, r in enumerate(rows):
        if i == correct_idx_0:
            continue
        diffs = [f"({slots[c]})が{r[c]}（正：{correct[c]}）" for c in range(4) if r[c] != correct[c]]
        distractor_reasons[str(i + 1)] = "、".join(diffs) + "のため誤り。"

    law_meta = make_law_hold_meta(
        law_names=["電気設備に関する技術基準を定める省令", "電気設備の技術基準の解釈"],
        articles=["電技省令第58条", "電技解釈第14条第1項"],
        sources_checked=[
            "e-Gov法令検索 電気設備に関する技術基準を定める省令 第58条（検索確認）",
            "経済産業省 電気設備の技術基準の解釈 第14条（令和7年11月改正版参照）",
        ],
        unverified_items=[
            "令和8年度問題作成方針PDF原本全文",
            "2026-04-01時点の施行法令原本ハッシュ突合・専門家確認",
        ],
        hold_reason="法令依存ファミリーのため基準日PDF原本確認・専門家確認完了までHOLD。",
    )

    return {
        "version": VERSION_NEXT12,
        "family_id": "LW_TECH_INS_RES_TABLE_A",
        "subject": "法規",
        "topic": "技術基準・解釈系",
        "format": "A",
        "subquestion_count": 1,
        "seed": seed,
        "law_dependency": "STATUTORY",
        "law_status": "HOLD",
        "law_metadata": law_meta,
        "structural_variant": var["variant_id"],
        "inputs": inputs,
        "prompt": prompt,
        "figure_svg": None,
        "choices_table": choices_table,
        "choices": choices_str,
        "choice_order": tags,
        "audit_input_hash": audit_hash,
        "answer": [correct_idx_0 + 1],
        "correct_index": correct_idx_0 + 1,
        "solution": (
            f"電技省令第58条及び電技解釈第14条より、"
            f"(ア){correct[0]}、(イ){correct[1]}、(ウ){correct[2]}、(エ){correct[3]} → ({correct_idx_0+1})。"
        ),
        "distractor_reasons": distractor_reasons,
        "independent_check": {"matrix_audit": matrix_stats},
    }
