"""Batch 2 implementation: TH_3PH_DY_LOAD_B, PW_CABLE_SHEATH_ERR_A, LW_TECH_GROUND_ABCD_A (HOLD)."""

from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Tuple

from .core import (
    VERSION_NEXT12,
    GenerationRejected,
    check_statement_lengths,
    digest_next12_v1,
    labels_with_margin,
    make_law_hold_meta,
)
from .svg_diagrams import render_3ph_dy_cap_svg


# ---------------------------------------------------------------------------
# 1. TH_3PH_DY_LOAD_B (理論・三相交流 Y-Δ混在負荷＋Δコンデンサ力率1補償)
# ---------------------------------------------------------------------------
_RY_XY_PAIRS = [
    (6.0, 8.0),
    (3.0, 4.0),
    (12.0, 16.0),
    (8.0, 6.0),
    (9.0, 12.0),
    (5.0, 12.0),
]


def generate_th_3ph_dy_load_b(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"TH_3PH_DY_LOAD_B:{seed}")

    for attempt in range(60):
        if seed == 20262 and attempt == 0:
            Vl, f, Ry, Xy, Rd = 200, 50, 6.0, 8.0, 30.0
        else:
            Vl = rng.choice([200, 400])
            f = rng.choice([50, 60])
            Ry, Xy = rng.choice(_RY_XY_PAIRS)
            # Rd is a multiple of 3 so Y-equivalent Rd/3 is exact
            Rd = float(rng.choice([15, 18, 24, 30, 36, 45, 48, 60]))

        # Validity: Xy/Ry >= 0.5 and scalar sum vs vector sum >= 8%
        if Xy / Ry < 0.5:
            continue

        Vp = Vl / math.sqrt(3.0)
        R_dy = Rd / 3.0
        Z_y = complex(Ry, Xy)
        Y_y = 1.0 / Z_y
        Y_d = 1.0 / R_dy
        Y_tot = Y_y + Y_d

        I_y = Vp * abs(Y_y)
        I_d = Vp * abs(Y_d)
        I_l = Vp * abs(Y_tot)
        I_scalar = I_y + I_d

        if (I_scalar - I_l) / I_l < 0.08:
            continue

        # Primary (b): Q from total admittance -> C_delta = Q / (3 * w * Vl^2)
        w = 2.0 * math.pi * f
        Q_tot = 3.0 * (Vp ** 2) * (-Y_tot.imag)
        C_d_uF = (Q_tot / (3.0 * w * (Vl ** 2))) * 1e6

        # Independent verification path: active/reactive power summation P1+P2, Q1 -> S -> I_l, C_d
        P1 = 3.0 * (I_y ** 2) * Ry
        Q1 = 3.0 * (I_y ** 2) * Xy
        P2 = 3.0 * (Vl ** 2) / Rd
        S_ind = math.hypot(P1 + P2, Q1)
        I_l_ind = S_ind / (math.sqrt(3.0) * Vl)
        C_d_ind_uF = (Q1 / (3.0 * w * (Vl ** 2))) * 1e6

        if abs(I_l - I_l_ind) > 1e-9 or abs(C_d_uF - C_d_ind_uF) > 1e-7:
            raise GenerationRejected("Primary admittance vs power-triangle solver mismatch")
        if not (I_l < I_scalar):
            raise GenerationRejected("Triangle inequality violation")

        # Misconception distractors (a)
        Y_no_div3 = Y_y + (1.0 / Rd)
        I_no_div3 = Vp * abs(Y_no_div3)
        distractors_a = [
            ("M_3PH_FORGET_DY_DIV3", I_no_div3, "Δ-Y変換の1/3倍を忘れR_ΔをそのままY負荷と並列合成した誤り。"),
            ("M_3PH_SCALAR_SUM", I_scalar, "位相差を無視してY負荷電流とΔ負荷電流をスカラ和した誤り。"),
            ("M_3PH_SQRT3_MUL", I_l * math.sqrt(3.0), "相電圧ではなく線間電圧を用いて√3倍となった誤り。"),
            ("M_3PH_Y_ONLY", I_y, "Δ負荷電流を見落としY負荷のみの線電流を回答した誤り。"),
            ("M_3PH_SQRT3_DIV", I_l / math.sqrt(3.0), "√3で余分に割った誤り。"),
        ]

        # Misconception distractors (b)
        distractors_b = [
            ("M_3PH_Y_CAP_CONFUSION", C_d_uF * 3.0, "Δ結線ではなくY結線コンデンサ1相容量（3倍）を算出した誤り。"),
            ("M_3PH_CAP_SQRT3_MUL", C_d_uF * math.sqrt(3.0), "線間・相変換で√3倍の係数を誤った誤り。"),
            ("M_3PH_CAP_DIV3_EXTRA", C_d_uF / 3.0, "1相あたり容量をさらに1/3倍した誤り。"),
            ("M_3PH_CAP_HALF", C_d_uF * 0.5, "係数1/2の誤り。"),
            ("M_3PH_CAP_NO_2PI", C_d_uF * 2.0 * math.pi, "角周波数ω=2πfの2πを忘れた誤り。"),
        ]

        try:
            res_a = labels_with_margin(
                exact_value=I_l,
                distractors=distractors_a,
                unit="A",
                decimals=1,
                rng=rng,
                min_rel_gap=0.07,
                min_abs_gap=0.8,
            )
            res_b = labels_with_margin(
                exact_value=C_d_uF,
                distractors=distractors_b,
                unit="μF",
                decimals=1,
                rng=rng,
                min_rel_gap=0.10,
                min_abs_gap=2.0,
            )
        except GenerationRejected:
            continue

        svg = render_3ph_dy_cap_svg(Vl, f, Ry, Xy, Rd)
        prompt = (
            f"図のように、線間電圧 {Vl} V、周波数 {f} Hz の対称三相交流電源に、"
            f"1 相あたり抵抗 R_Y = {Ry:g} Ω と誘導性リアクタンス X_Y = {Xy:g} Ω の直列回路からなる平衡 Y 負荷と、"
            f"1 相あたり抵抗 R_Δ = {Rd:g} Ω の平衡 Δ 負荷が並列に接続されている。\n"
            f"(a) 電源の線電流 I_l [A] として、最も近いものを次の(1)〜(5)のうちから一つ選べ。\n"
            f"(b) この合成負荷の電源側力率を 1 に改善するため、電源端に静電容量 C_Δ [μF] のコンデンサ 3 個を Δ 結線して並列接続した。"
            f"必要な 1 相あたりの静電容量 C_Δ [μF] として、最も近いものを次の(1)〜(5)のうちから一つ選べ。"
        )
        inputs = {"Vl": Vl, "f": f, "Ry": Ry, "Xy": Xy, "Rd": Rd}
        choice_order = {"a": res_a["choice_order"], "b": res_b["choice_order"]}
        audit_hash = digest_next12_v1(
            version=VERSION_NEXT12,
            family_id="TH_3PH_DY_LOAD_B",
            seed=seed,
            inputs=inputs,
            prompt=prompt,
            figure=svg,
            choice_order=choice_order,
        )
        return {
            "version": VERSION_NEXT12,
            "family_id": "TH_3PH_DY_LOAD_B",
            "subject": "理論",
            "topic": "三相交流",
            "format": "B",
            "subquestion_count": 2,
            "seed": seed,
            "law_dependency": "NONE",
            "law_status": "NOT_APPLICABLE",
            "structural_variant": f"Vl{Vl}_f{f}",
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
                f"(a) Δ負荷をY変換するとR_Δ/3={R_dy:g} Ω。1相合成アドミタンスより I_l={I_l:.2f} A → ({res_a['correct_index']})。\n"
                f"(b) 遅れ無効電力 Q={Q_tot:.1f} var を補償するΔコンデンサは C_Δ={C_d_uF:.2f} μF → ({res_b['correct_index']})。"
            ),
            "distractor_reasons": {"a": res_a["distractor_reasons"], "b": res_b["distractor_reasons"]},
            "independent_check": {
                "Il_primary_A": round(I_l, 6),
                "Il_power_path_A": round(I_l_ind, 6),
                "Cd_primary_uF": round(C_d_uF, 6),
                "Cd_power_path_uF": round(C_d_ind_uF, 6),
                "scalar_vs_vector_gap_pct": round((I_scalar - I_l) / I_l * 100.0, 2),
            },
        }
    raise GenerationRejected("Failed to generate TH_3PH_DY_LOAD_B")


# ---------------------------------------------------------------------------
# 2. PW_CABLE_SHEATH_ERR_A (電力・地中送電 CV/CVTケーブル誤り文選択)
# ---------------------------------------------------------------------------
_CABLE_TRUE_POOL = [
    (
        "C_T1_DIELECTRIC",
        "誘電体損は交流電圧の 2 乗、周波数、静電容量及び誘電正接 tanδ に比例し、絶縁体の劣化が進むと tanδ が増大して誘電体損が増加する。",
        "W_d = ωCV²tanδ および劣化に伴う tanδ 増加は正しい。",
    ),
    (
        "C_T2_CROSSBOND",
        "単心ケーブルの金属シースを普通両端接地するとシース循環電流によるシース回路損が生じるため、長距離線路ではクロスボンド接地方式によりこれを低減する。",
        "クロスボンド接地によるシース回路損低減は正しい。",
    ),
    (
        "C_T3_CVT_AMPACITY",
        "単心 CV ケーブル 3 条を撚り合わせた CVT ケーブルは、3 心共通シース形 CV ケーブルに比べて放熱性が良く、同一導体断面積あたりの許容電流を大きくとれる。",
        "CVTケーブルの放熱性・許容電流の優位性は正しい。",
    ),
    (
        "C_T4_WATER_TREE",
        "CV ケーブルの絶縁体内部に水分と電界が共存すると、樹枝状の微細な劣化痕（水トリー）が進展し、絶縁性能の低下や絶縁破壊の原因となることがある。",
        "水トリー劣化の進展条件と影響は正しい。",
    ),
    (
        "C_T5_CHARGING",
        "地中ケーブルは架空送電線に比べて導体間距離が小さく絶縁体の比誘電率も高いため、単位長さあたりの静電容量が大きく、軽負荷時の充電電流が大きくなる。",
        "地中ケーブルの静電容量・充電電流の特性は正しい。",
    ),
]

_CABLE_FALSE_POOL = [
    (
        "C_F1_EDDY_SWAP",
        "クロスボンド接地方式は、シースの循環電流を相殺することでシース渦電流損を完全に零にする対策であり、シース回路損の低減には寄与しない。",
        "誤り：クロスボンド接地が低減するのは循環電流によるシース回路損であり、シース渦電流損を零にするものではない。",
        "C_T2_CROSSBOND",
    ),
    (
        "C_F2_VOLTAGE_LINEAR",
        "CV ケーブルの誘電体損は交流電圧の 1 乗、周波数、静電容量及び誘電正接 tanδ に比例し、電圧を 2 倍にすると誘電体損も 2 倍に増加する。",
        "誤り：誘電体損は交流電圧の2乗に比例するため、電圧を2倍にすると4倍となる。",
        "C_T1_DIELECTRIC",
    ),
    (
        "C_F3_CVT_WORSE_HEAT",
        "単心 CV ケーブル 3 条を撚り合わせた CVT ケーブルは、3 心共通シース形 CV ケーブルに比べて放熱性が劣るため、同一導体断面積あたりの許容電流が小さくなる。",
        "誤り：CVTケーブルは3心共通シース形より放熱性が良く、許容電流を大きくとれる。",
        "C_T3_CVT_AMPACITY",
    ),
]


def generate_pw_cable_sheath_err_a(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"PW_CABLE_SHEATH_ERR_A:{seed}")

    if seed == 20262:
        false_item = _CABLE_FALSE_POOL[0]
        # Match design example: C_T1, C_T2, C_T3, C_T4 + C_F1 (note C_F1 & C_T2 coexist nicely as in design)
        true_items = _CABLE_TRUE_POOL[:4]
    else:
        false_item = rng.choice(_CABLE_FALSE_POOL)
        # Exclude directly contradicting true atom if same topic (except C_F1/C_T2 which intentionally contrast)
        avail_true = [t for t in _CABLE_TRUE_POOL if t[0] != false_item[3] or false_item[0] == "C_F1_EDDY_SWAP"]
        if len(avail_true) > 4:
            true_items = rng.sample(avail_true, 4)
        else:
            true_items = list(avail_true[:4])

    entries = [(false_item[0], false_item[1], False, false_item[2])]
    for tid, stmt, reason in true_items:
        entries.append((tid, stmt, True, reason))

    rng.shuffle(entries)
    choices = [e[1] for e in entries]
    choice_order = [e[0] for e in entries]
    correct_index = next(i + 1 for i, e in enumerate(entries) if not e[2])
    len_ratio = check_statement_lengths(choices, max_ratio=1.45)

    prompt = (
        "高圧又は特別高圧の地中電線路に使用される CV ケーブル（架橋ポリエチレン絶縁ビニルシースケーブル）"
        "及び CVT ケーブルの特性・損失に関する記述として、誤っているものを次の(1)〜(5)のうちから一つ選べ。"
    )
    inputs = {"false_atom": false_item[0], "true_atoms": sorted(t[0] for t in true_items)}
    audit_hash = digest_next12_v1(
        version=VERSION_NEXT12,
        family_id="PW_CABLE_SHEATH_ERR_A",
        seed=seed,
        inputs=inputs,
        prompt=prompt,
        figure=None,
        choice_order=choice_order,
    )
    distractor_reasons = {
        str(i + 1): e[3] for i, e in enumerate(entries) if e[2]
    }
    return {
        "version": VERSION_NEXT12,
        "family_id": "PW_CABLE_SHEATH_ERR_A",
        "subject": "電力",
        "topic": "地中送電",
        "format": "A",
        "subquestion_count": 1,
        "seed": seed,
        "law_dependency": "NONE",
        "law_status": "NOT_APPLICABLE",
        "structural_variant": false_item[0],
        "inputs": inputs,
        "prompt": prompt,
        "figure_svg": None,
        "choices_table": None,
        "choices": choices,
        "choice_order": choice_order,
        "audit_input_hash": audit_hash,
        "answer": [correct_index],
        "correct_index": correct_index,
        "solution": f"({correct_index})が誤り。{false_item[2]}",
        "distractor_reasons": distractor_reasons,
        "independent_check": {
            "false_count": 1,
            "statement_length_ratio": len_ratio,
        },
    }


# ---------------------------------------------------------------------------
# 3. LW_TECH_GROUND_ABCD_A (法規・技術基準 A〜D種接地工事 HOLD)
# ---------------------------------------------------------------------------
_GND_TRUE_POOL = [
    (
        "G_T1_A_10OHM",
        "A 種接地工事の接地抵抗値は、原則として 10 Ω 以下とし、接地線には直径 2.6 mm 以上の軟銅線又は同等以上の強さ・太さのものを使用する。",
        "A種接地工事の10 Ω以下・直径2.6 mm以上は正しい（電技解釈第17条第1項）。",
    ),
    (
        "G_T2_C_RELAX",
        "C 種接地工事の接地抵抗値は原則 10 Ω 以下であるが、低圧電路において地絡時に 0.5 秒以内に自動遮断する装置を施設するときは 500 Ω 以下とすることができる。",
        "C種接地工事の10 Ω以下・0.5秒遮断500 Ω以下緩和は正しい（電技解釈第17条第3項）。",
    ),
    (
        "G_T3_D_RELAX",
        "D 種接地工事の接地抵抗値は原則 100 Ω 以下であるが、低圧電路において地絡時に 0.5 秒以内に自動遮断する装置を施設するときは 500 Ω 以下とすることができる。",
        "D種接地工事の100 Ω以下・0.5秒遮断500 Ω以下緩和は正しい（電技解釈第17条第4項）。",
    ),
    (
        "G_T4_B_600",
        "B 種接地工事の接地抵抗値は、1 線地絡電流を I_g [A] として原則 150/I_g Ω 以下であるが、混触時に 1 秒以内に高圧電路を自動遮断する装置を施設する場合は 600/I_g Ω 以下とすることができる。",
        "B種接地工事の150/Ig Ω以下・1秒以内600/Ig Ω以下は正しい（電技解釈第17条第2項）。",
    ),
    (
        "G_T5_B_300",
        "B 種接地工事において、高圧電路と低圧電路の混触時に 1 秒を超え 2 秒以内に自動的に高圧電路を遮断する装置を施設する場合は、接地抵抗値を 300/I_g Ω 以下とすることができる。",
        "B種接地工事の1秒超2秒以内遮断300/Ig Ω以下は正しい（電技解釈第17条第2項）。",
    ),
]

_GND_FALSE_POOL = [
    (
        "G_F1_A_500_RELAX",
        "A 種接地工事においても、地絡を生じた場合に 0.5 秒以内に当該電路を自動的に遮断する装置を施設するときは、接地抵抗値を 500 Ω 以下とすることができる。",
        "誤り：0.5秒以内自動遮断による500 Ω以下緩和は低圧電路のC種・D種接地工事のみの規定であり、A種には適用されない。",
        "G_T1_A_10OHM",
    ),
    (
        "G_F2_D_50OHM",
        "D 種接地工事の接地抵抗値は、原則として 50 Ω 以下とし、低圧電路において地絡時に 0.5 秒以内に自動遮断する装置を施設するときは 500 Ω 以下とすることができる。",
        "誤り：D種接地工事の原則接地抵抗値は50 Ω以下ではなく100 Ω以下である。",
        "G_T3_D_RELAX",
    ),
    (
        "G_F3_B_2SEC_600",
        "B 種接地工事において、高圧電路と低圧電路の混触時に 1 秒を超え 2 秒以内に自動的に高圧電路を遮断する装置を施設する場合は、接地抵抗値を 600/I_g Ω 以下とすることができる。",
        "誤り：1秒を超え2秒以内の自動遮断の場合は600/Igではなく300/Ig Ω以下である。",
        "G_T5_B_300",
    ),
]


def generate_lw_tech_ground_abcd_a(seed: int) -> Dict[str, Any]:
    rng = random.Random(f"LW_TECH_GROUND_ABCD_A:{seed}")

    if seed == 20262:
        false_item = _GND_FALSE_POOL[0]
        true_items = _GND_TRUE_POOL[:4]
    else:
        false_item = rng.choice(_GND_FALSE_POOL)
        avail_true = [t for t in _GND_TRUE_POOL if t[0] != false_item[3] or false_item[0] == "G_F1_A_500_RELAX"]
        true_items = rng.sample(avail_true, 4) if len(avail_true) > 4 else list(avail_true[:4])

    entries = [(false_item[0], false_item[1], False, false_item[2])]
    for tid, stmt, reason in true_items:
        entries.append((tid, stmt, True, reason))

    rng.shuffle(entries)
    choices = [e[1] for e in entries]
    choice_order = [e[0] for e in entries]
    correct_index = next(i + 1 for i, e in enumerate(entries) if not e[2])
    len_ratio = check_statement_lengths(choices, max_ratio=1.55)

    prompt = (
        "「電気設備の技術基準の解釈」第 17 条に規定する A 種・B 種・C 種・D 種接地工事の接地抵抗値等に関する記述として、"
        "誤っているものを次の(1)〜(5)のうちから一つ選べ。"
    )
    inputs = {"false_atom": false_item[0], "true_atoms": sorted(t[0] for t in true_items)}
    audit_hash = digest_next12_v1(
        version=VERSION_NEXT12,
        family_id="LW_TECH_GROUND_ABCD_A",
        seed=seed,
        inputs=inputs,
        prompt=prompt,
        figure=None,
        choice_order=choice_order,
    )
    distractor_reasons = {str(i + 1): e[3] for i, e in enumerate(entries) if e[2]}
    law_meta = make_law_hold_meta(
        law_names=["電気設備の技術基準の解釈"],
        articles=["電技解釈第17条第1項〜第4項"],
        sources_checked=[
            "経済産業省 電気設備の技術基準の解釈 第17条・同解説（検索確認）",
        ],
        unverified_items=[
            "令和8年度問題作成方針PDF原本全文",
            "2026-04-01時点の施行法令原本ハッシュ突合・専門家確認",
        ],
        hold_reason="法令依存ファミリーのため基準日PDF原本確認・専門家確認完了までHOLD。",
    )

    return {
        "version": VERSION_NEXT12,
        "family_id": "LW_TECH_GROUND_ABCD_A",
        "subject": "法規",
        "topic": "技術基準・解釈系",
        "format": "A",
        "subquestion_count": 1,
        "seed": seed,
        "law_dependency": "STATUTORY",
        "law_status": "HOLD",
        "law_metadata": law_meta,
        "structural_variant": false_item[0],
        "inputs": inputs,
        "prompt": prompt,
        "figure_svg": None,
        "choices_table": None,
        "choices": choices,
        "choice_order": choice_order,
        "audit_input_hash": audit_hash,
        "answer": [correct_index],
        "correct_index": correct_index,
        "solution": f"({correct_index})が誤り。{false_item[2]}",
        "distractor_reasons": distractor_reasons,
        "independent_check": {
            "false_count": 1,
            "statement_length_ratio": len_ratio,
        },
    }
