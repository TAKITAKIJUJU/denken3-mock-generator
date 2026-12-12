"""Batch 4 implementation: TH_ELEC_HALL_B, PW_DIST_1PH3W_UNBAL_A, LW_TECH_OVERHEAD_CLEAR_A (HOLD)."""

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
from .svg_diagrams import render_1ph3w_svg, render_hall_3d_svg


# ---------------------------------------------------------------------------
# 1. TH_ELEC_HALL_B (理論・電子理論 ホール効果 極性判定＋ホール電圧)
# ---------------------------------------------------------------------------
_E_CHARGE = 1.6e-19


def generate_th_elec_hall_b(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"TH_ELEC_HALL_B:{seed}")

    for attempt in range(60):
        if seed == 20262 and attempt == 0:
            carrier_type = "n"
            I_mA, B_T, d_mm, w_mm = 20.0, 0.50, 0.50, 4.0
            n_coeff, n_exp = 5.0, 21
        else:
            carrier_type = rng.choice(["n", "p"])
            I_mA = float(rng.choice([10, 15, 20, 25, 30, 40, 50]))
            B_T = rng.choice([0.20, 0.25, 0.40, 0.50, 0.60, 0.80, 1.00])
            d_mm = rng.choice([0.20, 0.25, 0.40, 0.50, 0.80, 1.00])
            w_mm = rng.choice([2.0, 3.0, 4.0, 5.0, 6.0, 8.0])
            n_coeff = rng.choice([2.0, 2.5, 4.0, 5.0, 8.0])
            n_exp = rng.choice([21, 22])

        # Validity: w / d >= 3.0 to cleanly separate d vs w misconception
        if w_mm / d_mm < 3.0:
            continue

        n_m3 = n_coeff * (10.0 ** n_exp)
        I_A = I_mA * 1e-3
        d_m = d_mm * 1e-3
        w_m = w_mm * 1e-3

        # Primary solver (b): V_H = I*B / (q*n*d)
        Vh_V = (I_A * B_T) / (_E_CHARGE * n_m3 * d_m)
        Vh_mV = Vh_V * 1e3

        # Independent verification path: drift velocity v_d -> Hall E_H = v_d*B -> V_H = E_H*w
        v_d = I_A / (_E_CHARGE * n_m3 * d_m * w_m)
        E_H = v_d * B_T
        Vh_ind_mV = (E_H * w_m) * 1e3
        if abs(Vh_mV - Vh_ind_mV) > 1e-9:
            raise GenerationRejected("Primary vs drift-velocity Hall solver mismatch")
        if not (1.0 <= Vh_mV <= 200.0):
            continue

        # (a) Polarity logic (I along +x, B along +z => I x B along -y = Q side)
        # Both electrons (moving -x, q<0 => (-e)(-x)x(+z) = -y) and holes (moving +x, q>0 => (+e)(+x)x(+z) = -y)
        # deflect toward Q (-y side)!
        # For n-type: negative electrons accumulate at Q -> P is higher potential.
        # For p-type: positive holes accumulate at Q -> Q is higher potential.
        if carrier_type == "n":
            carrier_jp = "電子"
            correct_a_id = "Q_DEFLECT_P_HIGH"
            correct_a_text = "偏る側：Q側（−y側）、高電位：電極P"
            dist_a_list = [
                ("Q_DEFLECT_Q_HIGH", "偏る側：Q側（−y側）、高電位：電極Q", "負電荷である電子が集まるQ側を高電位と取り違えた誤り。"),
                ("P_DEFLECT_P_HIGH", "偏る側：P側（+y側）、高電位：電極P", "ローレンツ力の向きを反転した誤り。"),
                ("P_DEFLECT_Q_HIGH", "偏る側：P側（+y側）、高電位：電極Q", "電子の偏向方向を反転した誤り。"),
                ("NO_DEFLECT", "偏る側：偏らない、高電位：同電位", "電流と磁界が直交しているにもかかわらずローレンツ力を0と誤認した誤り。"),
            ]
        else:
            carrier_jp = "正孔"
            correct_a_id = "Q_DEFLECT_Q_HIGH"
            correct_a_text = "偏る側：Q側（−y側）、高電位：電極Q"
            dist_a_list = [
                ("Q_DEFLECT_P_HIGH", "偏る側：Q側（−y側）、高電位：電極P", "正電荷である正孔が集まるQ側を低電位と取り違えた誤り。"),
                ("P_DEFLECT_Q_HIGH", "偏る側：P側（+y側）、高電位：電極Q", "ローレンツ力の向きを反転した誤り。"),
                ("P_DEFLECT_P_HIGH", "偏る側：P側（+y側）、高電位：電極P", "正孔の偏向方向を反転した誤り。"),
                ("NO_DEFLECT", "偏る側：偏らない、高電位：同電位", "電流と磁界が直交しているにもかかわらずローレンツ力を0と誤認した誤り。"),
            ]

        entries_a = [(correct_a_id, correct_a_text, True, "正答")] + [
            (cid, txt, False, rsn) for cid, txt, rsn in dist_a_list
        ]
        rng.shuffle(entries_a)
        choices_a = [e[1] for e in entries_a]
        choice_order_a = [e[0] for e in entries_a]
        correct_idx_a = next(i + 1 for i, e in enumerate(entries_a) if e[2])
        reasons_a = {str(i + 1): e[3] for i, e in enumerate(entries_a) if not e[2]}

        # (b) Misconception distractors
        Vh_use_w = ((I_A * B_T) / (_E_CHARGE * n_m3 * w_m)) * 1e3
        distractors_b = [
            ("M_HALL_SWAP_DW", Vh_use_w, "磁界方向の厚さdではなく電極間幅wで割った誤り。"),
            ("M_HALL_FACTOR_HALF", Vh_mV * 0.5, "不要な係数1/2を掛けた誤り。"),
            ("M_HALL_FACTOR_2", Vh_mV * 2.0, "不要な係数2を掛けた誤り。"),
            ("M_HALL_QUARTER", Vh_mV * 0.25, "寸法換算や係数を1/4倍誤った誤り。"),
            ("M_HALL_RATIO_WD", Vh_mV * (d_mm / w_mm) * 2.0, "幅と厚さの取り違えに係数誤りが重なった誤り。"),
        ]

        dec_b = 1 if Vh_mV >= 10.0 else 2
        try:
            res_b = labels_with_margin(
                exact_value=Vh_mV,
                distractors=distractors_b,
                unit="mV",
                decimals=dec_b,
                rng=rng,
                min_rel_gap=0.12,
                min_abs_gap=0.5,
            )
        except GenerationRejected:
            continue

        exp_sup = "²¹" if n_exp == 21 else "²²"
        n_str = f"{n_coeff:.1f}×10{exp_sup}"
        svg = render_hall_3d_svg(w_mm, d_mm, I_mA, B_T, carrier_type)
        prompt = (
            f"図のように、幅 w = {w_mm:.1f} mm、厚さ d = {d_mm:.2f} mm の直方体 {carrier_type} 形半導体に、"
            f"x 軸の正方向へ直流電流 I = {I_mA:g} mA を流し、厚さ方向（z 軸の正方向）に一様な磁束密度 B = {B_T:.2f} T を加えた。\n"
            f"(a) 多数キャリア（{carrier_jp}）がローレンツ力によって偏る側と、定常状態で高電位となる電極の組合せとして、"
            f"正しいものを次の(1)〜(5)のうちから一つ選べ。\n"
            f"(b) この半導体の多数キャリア密度が n = {n_str} m⁻³ であるとき、電極 P-Q 間に生じるホール電圧の大きさ V_H [mV] として、"
            f"最も近いものを次の(1)〜(5)のうちから一つ選べ。ただし、電気素量は e = 1.6×10⁻¹⁹ C とする。"
        )
        inputs = {
            "carrier_type": carrier_type,
            "I_mA": I_mA,
            "B_T": B_T,
            "d_mm": d_mm,
            "w_mm": w_mm,
            "n_m3": n_m3,
        }
        choice_order = {"a": choice_order_a, "b": res_b["choice_order"]}
        audit_hash = digest_next12_v1(
            version=VERSION_NEXT12,
            family_id="TH_ELEC_HALL_B",
            seed=seed,
            inputs=inputs,
            prompt=prompt,
            figure=svg,
            choice_order=choice_order,
        )
        return {
            "version": VERSION_NEXT12,
            "family_id": "TH_ELEC_HALL_B",
            "subject": "理論",
            "topic": "電子理論",
            "format": "B",
            "subquestion_count": 2,
            "seed": seed,
            "law_dependency": "NONE",
            "law_status": "NOT_APPLICABLE",
            "structural_variant": f"type_{carrier_type}",
            "inputs": inputs,
            "prompt": prompt,
            "figure_svg": svg,
            "choices_table": None,
            "choices": {"a": choices_a, "b": res_b["choices"]},
            "choice_order": choice_order,
            "audit_input_hash": audit_hash,
            "answer": [correct_idx_a, res_b["correct_index"]],
            "correct_indices": {"a": correct_idx_a, "b": res_b["correct_index"]},
            "solution": (
                f"(a) 電流I(+x)と磁束密度B(+z)により多数キャリア（{carrier_jp}）はQ側(−y側)へ偏る。"
                f"よって{correct_a_text} → ({correct_idx_a})。\n"
                f"(b) V_H = IB/(end) = {Vh_mV:.3f} mV → ({res_b['correct_index']})。"
            ),
            "distractor_reasons": {"a": reasons_a, "b": res_b["distractor_reasons"]},
            "independent_check": {
                "Vh_primary_mV": round(Vh_mV, 6),
                "Vh_drift_path_mV": round(Vh_ind_mV, 6),
                "w_over_d": round(w_mm / d_mm, 2),
                "min_gap_pct_b": res_b["min_pairwise_rel_gap_pct"],
            },
        }
    raise GenerationRejected("Failed to generate TH_ELEC_HALL_B")


# ---------------------------------------------------------------------------
# 2. PW_DIST_1PH3W_UNBAL_A (電力・配電 単相3線式不平衡負荷)
# ---------------------------------------------------------------------------
def generate_pw_dist_1ph3w_unbal_a(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"PW_DIST_1PH3W_UNBAL_A:{seed}")

    for attempt in range(60):
        if seed == 20262 and attempt == 0:
            Vs, r_line, Ia, Ib = 105.0, 0.30, 30.0, 10.0
        else:
            Vs = rng.choice([105.0, 106.0, 104.0])
            r_line = rng.choice([0.20, 0.25, 0.30, 0.35, 0.40])
            Ia = float(rng.choice([25, 28, 30, 32, 35, 36, 40]))
            Ib = float(rng.choice([5, 6, 8, 10, 12, 14]))

        # Validity: Ia > 2*Ib so Vb > Vs (light-load voltage rise)
        if Ia <= 2.0 * Ib + 4.0:
            continue

        # Primary solver: KVL loop with neutral current In = Ia - Ib (load -> source)
        In = Ia - Ib
        Vb = Vs + In * r_line - Ib * r_line
        Va = Vs - Ia * r_line - In * r_line

        # Independent verification path: node potential method with source neutral = 0 V
        V_load_N = +(Ia - Ib) * r_line
        V_load_B = -Vs + Ib * r_line
        Vb_ind = V_load_N - V_load_B
        if abs(Vb - Vb_ind) > 1e-9:
            raise GenerationRejected("Primary KVL vs node-potential solver mismatch")
        if Vb <= Vs + 1.5:
            continue

        # Misconception distractors
        Vb_ignore_n = Vs - Ib * r_line
        Vb_2wire = Vs - 2.0 * Ib * r_line
        Vb_wrong_sign = Vs - (Ib + In) * r_line
        distractors = [
            ("M_1PH3W_IGNORE_NEUTRAL", Vb_ignore_n, "中性線の電圧降下を無視して V_s − I_B r とした誤り。"),
            ("M_1PH3W_DOUBLE_IB", Vb_2wire, "単相2線式と混同して V_s − 2 I_B r とした誤り。"),
            ("M_1PH3W_WRONG_NEUTRAL_SIGN", Vb_wrong_sign, "中性線電流の向きを逆にして減算した誤り。"),
            ("M_1PH3W_SWAP_VA_VB", Va, "軽負荷側V_Bではなく重負荷側V_Aを回答した誤り。"),
            ("M_1PH3W_ADD_IB", Vs + In * r_line + Ib * r_line, "下側外線の電圧降下まで加算した誤り。"),
        ]

        dec = 1 if abs(Vb - round(Vb)) > 1e-6 else 0
        try:
            res = labels_with_margin(
                exact_value=Vb,
                distractors=distractors,
                unit="V",
                decimals=dec,
                rng=rng,
                min_rel_gap=0.02,
                min_abs_gap=2.0,
            )
        except GenerationRejected:
            continue

        svg = render_1ph3w_svg(Vs, r_line, Ia, Ib)
        prompt = (
            f"図に示す単相 3 線式配電線路において、送電端電圧は上下各相とも {Vs:g} V、"
            f"電線 1 線あたり（中性線を含む）の抵抗は {r_line:.2f} Ω である。"
            f"末端に力率 1 の負荷 A、B が接続され、負荷電流がそれぞれ I_A = {Ia:g} A、I_B = {Ib:g} A であるとき、"
            f"負荷 B の端子電圧 V_B [V] として、最も近いものを次の(1)〜(5)のうちから一つ選べ。"
            f"ただし、線路のリアクタンスは無視する。"
        )
        inputs = {"Vs": Vs, "r_line": r_line, "Ia": Ia, "Ib": Ib}
        audit_hash = digest_next12_v1(
            version=VERSION_NEXT12,
            family_id="PW_DIST_1PH3W_UNBAL_A",
            seed=seed,
            inputs=inputs,
            prompt=prompt,
            figure=svg,
            choice_order=res["choice_order"],
        )
        return {
            "version": VERSION_NEXT12,
            "family_id": "PW_DIST_1PH3W_UNBAL_A",
            "subject": "電力",
            "topic": "配電",
            "format": "A",
            "subquestion_count": 1,
            "seed": seed,
            "law_dependency": "NONE",
            "law_status": "NOT_APPLICABLE",
            "structural_variant": f"Vs{Vs:g}_r{r_line:.2f}",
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
                f"中性線電流は負荷側から電源側へ I_n = I_A − I_B = {In:g} A。"
                f"よって V_B = {Vs:g} + {In:g}×{r_line:.2f} − {Ib:g}×{r_line:.2f} = {Vb:.2f} V → ({res['correct_index']})。"
            ),
            "distractor_reasons": res["distractor_reasons"],
            "independent_check": {
                "In_A": In,
                "Vb_kvl_V": round(Vb, 6),
                "Vb_node_V": round(Vb_ind, 6),
                "Va_V": round(Va, 6),
                "min_gap_pct": res["min_pairwise_rel_gap_pct"],
            },
        }
    raise GenerationRejected("Failed to generate PW_DIST_1PH3W_UNBAL_A")


# ---------------------------------------------------------------------------
# 3. LW_TECH_OVERHEAD_CLEAR_A (法規・技術基準 低高圧架空電線の高さ HOLD)
# ---------------------------------------------------------------------------
_OVERHEAD_VARIANTS = [
    {
        "variant_id": "OH_V1_HV_4SLOTS",
        "title_scope": "高圧架空電線",
        "items": [
            ("道路（車両の往来がまれであるもの及び歩行の用にのみ供される部分を除く。）を横断する場合：路面上", "以上", "6 m", "5 m"),
            ("鉄道又は軌道を横断する場合：レール面上", "以上", "5.5 m", "6.5 m"),
            ("高圧架空電線を横断歩道橋の上に施設する場合：横断歩道橋の路面上", "以上", "3.5 m", "3 m"),
            ("上記以外のその他の場合：地表上", "以上", "5 m", "4 m"),
        ],
    },
    {
        "variant_id": "OH_V2_MIXED_LV_HV",
        "title_scope": "低圧又は高圧架空電線",
        "items": [
            ("道路（車両の往来がまれであるもの及び歩行の用にのみ供される部分を除く。）を横断する場合：路面上", "以上", "6 m", "5 m"),
            ("鉄道又は軌道を横断する場合：レール面上", "以上", "5.5 m", "6 m"),
            ("低圧架空電線を横断歩道橋の上に施設する場合：横断歩道橋の路面上", "以上", "3 m", "3.5 m"),
            ("低圧架空電線を道路以外の場所に施設する場合（上記以外）：地表上", "以上", "4 m", "5 m"),
        ],
    },
]


def generate_lw_tech_overhead_clear_a(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"LW_TECH_OVERHEAD_CLEAR_A:{seed}")
    var = _OVERHEAD_VARIANTS[0] if seed == 20262 else rng.choice(_OVERHEAD_VARIANTS)

    items = list(var["items"])
    if seed != 20262:
        rng.shuffle(items)

    correct = tuple(it[2] for it in items)
    alt = tuple(it[3] for it in items)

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
        f"・{items[i][0]}（ {slots[i]} ）{items[i][1]}" for i in range(4)
    )
    prompt = (
        f"「電気設備の技術基準の解釈」第 68 条（低高圧架空電線の高さ・68-1表）に基づき、"
        f"{var['title_scope']}の地表上等の最低高さに関する次の(ア)〜(エ)に当てはまる数値の組合せとして、"
        f"正しいものを下の(1)〜(5)のうちから一つ選べ。\n\n"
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
        family_id="LW_TECH_OVERHEAD_CLEAR_A",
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
        law_names=["電気設備の技術基準の解釈"],
        articles=["電技解釈第68条第1項（68-1表）", "関連省令第25条第1項"],
        sources_checked=[
            "経済産業省 電気設備の技術基準の解釈 第68条 68-1表（dengikaishaku.pdf 検索確認）",
        ],
        unverified_items=[
            "令和8年度問題作成方針PDF原本全文",
            "2026-04-01時点の施行法令原本ハッシュ突合・専門家確認",
        ],
        hold_reason="法令依存ファミリーのため基準日PDF原本確認・専門家確認完了までHOLD。",
    )

    return {
        "version": VERSION_NEXT12,
        "family_id": "LW_TECH_OVERHEAD_CLEAR_A",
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
            f"電技解釈第68条68-1表より、(ア){correct[0]}、(イ){correct[1]}、"
            f"(ウ){correct[2]}、(エ){correct[3]} → ({correct_idx_0+1})。"
        ),
        "distractor_reasons": distractor_reasons,
        "independent_check": {"matrix_audit": matrix_stats},
    }
