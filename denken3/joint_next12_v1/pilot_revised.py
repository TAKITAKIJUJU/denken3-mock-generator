"""Limited revisions (joint-next3-v1-r2) for PW_NUC_LWR_CLOZE_A and LW_FAC_DEMAND_TRF_B.

Note: TH_DC_THV_MAXP_A is FROZEN in joint_next3_v1 and intentionally NOT modified here.
"""

from __future__ import annotations

import math
import random
from fractions import Fraction
from typing import Any, Dict, List, Tuple

from .core import (
    VERSION_PILOT_R2,
    GenerationRejected,
    check_cloze_matrix,
    digest_next12_v1,
    labels_with_margin,
)
from .svg_diagrams import render_load_curve_svg_r2


# ---------------------------------------------------------------------------
# 1. PW_NUC_LWR_CLOZE_A (joint-next3-v1-r2)
# ---------------------------------------------------------------------------
# Audit improvements:
# - High partial-knowledge resistance (2 close 3/4 distractors, 2 2/4 distractors,
#   0 throwaways, 1-knowledge unique=0, 2-knowledge unique<=1/6, majority trap != answer).
# - Scientific wording precision: bulk boiling suppression during normal operation,
#   pressure controlled within prescribed high-pressure range, activation products
#   (e.g. N-16) and radiation shielding/protection, representative commercial PWR structure.

_LWR_TEMPLATES: List[Dict[str, Any]] = [
    {
        "variant_id": "LWR_V1_CORE_LOOP",
        "prompt": (
            "代表的な商用発電用軽水炉（沸騰水型原子炉：BWR 及び加圧水型原子炉：PWR）の"
            "構造と運転制御に関する次の文章の空欄（ ア ）〜（ エ ）に当てはまる語句の組合せとして、"
            "最も適切なものを下の(1)〜(5)のうちから一つ選べ。\n\n"
            "BWR では、原子炉圧力容器内で発生した蒸気を直接タービンへ送る直接サイクルを採用している。"
            "この蒸気には放射化生成物（N-16 等）を含む（ ア ）が微量に同伴するため、"
            "タービン建屋等にも放射線遮へい等の放射線防護対策が講じられる。\n"
            "一方、PWR では一次冷却材系統に（ イ ）を設け、一次冷却材の圧力を所定の高圧範囲に制御することで、"
            "通常運転時の炉心内におけるバルク沸騰（全体沸騰）を抑制し、蒸気発生器を介して二次側で蒸気を発生させる。\n"
            "また、代表的な商用 PWR では、制御棒を炉心の（ ウ ）から挿入する構造が採用されており、"
            "燃焼に伴う長期的な反応度変化の補償には一次冷却材中の（ エ ）の調整が併用される。"
        ),
        "correct": ("放射性物質", "加圧器", "上部", "ほう素濃度"),
        "alt": ("不凝縮ガス", "蒸気発生器", "下部", "再循環流量"),
        "explanations": {
            "ア": "BWRの直接蒸気系には放射化生成物（N-16等）を含む放射性物質が同伴するため、タービン系にも放射線遮へい等の放射線防護が必要となる。",
            "イ": "PWRでは加圧器により一次冷却材の圧力を所定の高圧範囲に制御し、通常運転時の炉心内バルク沸騰を抑制する。",
            "ウ": "代表的な商用PWRでは制御棒駆動装置を原子炉容器の上部に配置し、制御棒を上部から挿入する構造をとる。",
            "エ": "PWRでは燃料燃焼に伴う長期反応度変化の補償に、一次冷却材中の可溶性ほう素濃度の調整（ケミカルシム）が用いられる。",
        },
        "sources": [
            "JAEA ATOMICA「BWRの放射線遮へい」(02-03-02-02)",
            "JAEA ATOMICA「原子炉機器（PWR）の原理と構造」(02-04-01-02)",
            "JAEA ATOMICA「加圧水型原子炉（PWR）」(02-01-01-02)",
            "JAEA ATOMICA「PWRの動特性」(02-04-06-02)",
        ],
    },
    {
        "variant_id": "LWR_V2_CONTROL_SAFETY",
        "prompt": (
            "代表的な商用発電用軽水炉（BWR 及び PWR）の出力制御と系統構成に関する次の文章の"
            "空欄（ ア ）〜（ エ ）に当てはまる語句の組合せとして、最も適切なものを下の(1)〜(5)のうちから一つ選べ。\n\n"
            "BWR では、通常運転時の出力調整において、炉心を通過する（ ア ）を増減させて炉心内のボイド率を変化させる"
            "制御方式が併用される。また、原子炉圧力容器の上部に気水分離器・蒸気乾燥器が配置されるため、"
            "代表的な商用 BWR では制御棒を炉心の（ イ ）から挿入する構造が採用されている。\n"
            "一方、PWR では一次冷却材と二次冷却材が（ ウ ）で熱交換を行う間接サイクルであるため、"
            "通常運転時にタービン側へ一次冷却材が直接流入しない。さらに、一次冷却材系統には（ エ ）を接続して"
            "一次系圧力を所定の高圧範囲に制御し、通常運転時の炉心内バルク沸騰を抑制している。"
        ),
        "correct": ("再循環流量", "下部", "蒸気発生器", "加圧器"),
        "alt": ("ほう素濃度", "上部", "復水器", "気水分離器"),
        "explanations": {
            "ア": "BWRでは再循環流量を増減して炉心内ボイド率を変化させ、減速効果の負のボイド係数を利用して出力調整を行う。",
            "イ": "代表的な商用BWRでは上部構造（気水分離器等）の配置もあり、制御棒を炉心の下部から挿入する構造をとる。",
            "ウ": "PWRは一次冷却材の熱を蒸気発生器で二次側へ伝えて蒸気を発生させる間接サイクルを採用している。",
            "エ": "PWRでは加圧器により一次系圧力を高圧に制御し、通常運転時の炉心内バルク沸騰を抑制する。",
        },
        "sources": [
            "JAEA ATOMICA「原子力発電プラント（BWR）の制御」(02-03-06-01)",
            "JAEA ATOMICA「加圧水型原子炉（PWR）」(02-01-01-02)",
            "NRC Unit 3: Nuclear Reactors/Energy Generation",
        ],
    },
    {
        "variant_id": "LWR_V3_MODERATOR_CYCLE",
        "prompt": (
            "代表的な商用発電用軽水炉（BWR 及び PWR）の特徴に関する次の文章の空欄（ ア ）〜（ エ ）に"
            "当てはまる語句の組合せとして、最も適切なものを下の(1)〜(5)のうちから一つ選べ。\n\n"
            "軽水炉では、減速材及び冷却材として（ ア ）が用いられ、核燃料には一般に濃縮度 3〜5 % 程度の"
            "（ イ ）が使用される。PWR は一次系と二次系を分離した（ ウ ）サイクル方式であり、"
            "一次系の高圧維持には加圧器を用いる。燃焼に伴う長期的な反応度変化の補償には、"
            "一次冷却材に溶解させた（ エ ）の調整が用いられる。"
        ),
        "correct": ("軽水", "低濃縮ウラン", "間接", "ほう素濃度"),
        "alt": ("重水", "天然ウラン", "直接", "再循環流量"),
        "explanations": {
            "ア": "軽水炉（BWR・PWR）では減速材および冷却材に軽水（普通の水）を用いる。",
            "イ": "軽水は中性子吸収が比較的大きいため、商用軽水炉では濃縮度3〜5%程度の低濃縮ウラン燃料を用いる。",
            "ウ": "PWRは蒸気発生器で一次系と二次系を分離する間接サイクル方式である。",
            "エ": "PWRの長期反応度補償には可溶性ほう素濃度の調整（ケミカルシム）が用いられる。",
        },
        "sources": [
            "JAEA ATOMICA「加圧水型原子炉（PWR）」(02-01-01-02)",
            "JAEA ATOMICA「PWRの動特性」(02-04-06-02)",
        ],
    },
]


def _build_resistant_cloze_rows(
    correct: Tuple[str, str, str, str],
    alt: Tuple[str, str, str, str],
    rng: random.Random,
) -> Tuple[List[Tuple[str, str, str, str]], int, List[str], Dict[str, Any]]:
    """Construct a 5x4 cloze matrix with high partial-knowledge resistance and zero majority leak.

    Pattern in permuted column space (0=correct, 1=alt):
      R0: (0, 0, 0, 0) -> 4/4 (CORRECT)
      R1: (0, 0, 0, 1) -> 3/4 (close distractor differing in col p3)
      R2: (0, 1, 0, 0) -> 3/4 (close distractor differing in col p1)
      R3: (1, 1, 0, 0) -> 2/4 (differs in p0, p1)
      R4: (0, 1, 1, 0) -> 2/4 (differs in p1, p2)
    Notice column p1 has alt 3 times vs correct 2 times, so column majority points to R2 (distractor)!
    """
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

    audit_stats = check_cloze_matrix(
        rows,
        correct_idx_0,
        min_close_distractors=2,
        max_two_knowledge_unique=1,
        forbid_majority_leak=True,
    )
    return rows, correct_idx_0 + 1, tags, audit_stats


def generate_pw_nuc_lwr_cloze_a_r2(seed: int) -> Dict[str, Any]:
    """Generate revised PW_NUC_LWR_CLOZE_A (joint-next3-v1-r2)."""
    rng = random.Random(f"PW_NUC_LWR_CLOZE_A_R2:{seed}")
    # Keep seed=20261 anchored to LWR_V1_CORE_LOOP for clean comparison against old pilot
    if seed == 20261:
        tpl = _LWR_TEMPLATES[0]
    else:
        tpl = rng.choice(_LWR_TEMPLATES)

    rows, correct_index, choice_order, matrix_stats = _build_resistant_cloze_rows(
        tpl["correct"], tpl["alt"], rng
    )
    choices_str = [
        f"(ア) {r[0]} / (イ) {r[1]} / (ウ) {r[2]} / (エ) {r[3]}" for r in rows
    ]
    choices_table = {
        "headers": ["選択肢", "(ア)", "(イ)", "(ウ)", "(エ)"],
        "rows": [[f"({i+1})", r[0], r[1], r[2], r[3]] for i, r in enumerate(rows)],
    }

    inputs = {
        "variant_id": tpl["variant_id"],
        "correct_tuple": list(tpl["correct"]),
        "alt_tuple": list(tpl["alt"]),
    }
    prompt = tpl["prompt"]
    audit_hash = digest_next12_v1(
        version=VERSION_PILOT_R2,
        family_id="PW_NUC_LWR_CLOZE_A",
        seed=seed,
        inputs=inputs,
        prompt=prompt,
        figure=None,
        choice_order=choice_order,
    )

    distractor_reasons: Dict[str, str] = {}
    slots = ["(ア)", "(イ)", "(ウ)", "(エ)"]
    for i, r in enumerate(rows):
        if i + 1 == correct_index:
            continue
        diffs = [f"{slots[c]}が「{r[c]}」（正：{tpl['correct'][c]}）" for c in range(4) if r[c] != tpl["correct"][c]]
        distractor_reasons[str(i + 1)] = "、".join(diffs) + "のため誤り。"

    return {
        "version": VERSION_PILOT_R2,
        "family_id": "PW_NUC_LWR_CLOZE_A",
        "subject": "電力",
        "topic": "原子力発電",
        "format": "A",
        "subquestion_count": 1,
        "seed": seed,
        "law_dependency": "NONE",
        "law_status": "NOT_APPLICABLE",
        "structural_variant": tpl["variant_id"],
        "inputs": inputs,
        "prompt": prompt,
        "figure_svg": None,
        "choices_table": choices_table,
        "choices": choices_str,
        "choice_order": choice_order,
        "audit_input_hash": audit_hash,
        "answer": [correct_index],
        "correct_index": correct_index,
        "solution": (
            f"各空欄は (ア) {tpl['correct'][0]}、(イ) {tpl['correct'][1]}、"
            f"(ウ) {tpl['correct'][2]}、(エ) {tpl['correct'][3]} となり、({correct_index})が正しい。"
        ),
        "explanation": " ".join(f"{k}: {v}" for k, v in tpl["explanations"].items()),
        "distractor_reasons": distractor_reasons,
        "independent_check": {
            "matrix_audit": matrix_stats,
            "sources": tpl["sources"],
        },
    }


# ---------------------------------------------------------------------------
# 2. LW_FAC_DEMAND_TRF_B (joint-next3-v1-r2)
# ---------------------------------------------------------------------------
# Audit improvements:
# - Clarify "変圧器が負荷に供給する有効電力（負荷側有効電力）" and operating model
#   (constant rated voltage excitation all day, constant iron loss, copper loss proportional to I^2).
# - Misconception-based distractors for both (a) and (b), including forgetting power factor,
#   using P_avg^2 instead of time-weighted sum of P_i^2, full-load 24h loss, copper-only loss.
# - Higher-readability SVG load curve.
# - Maintain law_dependency = "NONE" (strictly physical/facility management calculation).

_INTERVAL_PATTERNS = [
    [(0, 6), (6, 10), (10, 16), (16, 24)],
    [(0, 8), (8, 12), (12, 18), (18, 24)],
    [(0, 6), (6, 12), (12, 18), (18, 24)],
    [(0, 5), (5, 11), (11, 17), (17, 24)],
]

_TRF_SPECS = [
    # (S_kVA, pf, Pi_kW, Pc_kW, y_max, load_choices)
    (750, 0.90, 2.5, 9.0, 800, [
        (200, 400, 600, 300),
        (150, 350, 600, 250),
        (200, 450, 600, 250),
        (180, 420, 600, 300),
    ]),
    (500, 0.85, 1.8, 6.5, 500, [
        (120, 260, 400, 180),
        (100, 250, 380, 180),
        (140, 280, 400, 200),
    ]),
    (1000, 0.80, 3.2, 12.0, 900, [
        (250, 500, 750, 350),
        (200, 480, 720, 320),
        (240, 520, 760, 360),
    ]),
    (600, 0.85, 2.0, 7.5, 600, [
        (150, 320, 480, 220),
        (120, 300, 450, 210),
    ]),
]


def _solve_lw_fac_independent(
    S_kVA: float,
    pf: float,
    Pi_kW: float,
    Pc_kW: float,
    intervals: List[Tuple[int, int, int]],
) -> Dict[str, Any]:
    """Independent exact rational (Fraction) verification path."""
    S_f = Fraction(str(S_kVA))
    pf_f = Fraction(str(pf))
    Pi_f = Fraction(str(Pi_kW))
    Pc_f = Fraction(str(Pc_kW))
    P_rated_f = S_f * pf_f

    total_hours = sum(t2 - t1 for t1, t2, _ in intervals)
    if total_hours != 24:
        raise GenerationRejected("Total hours must be 24")

    energy_f = sum(Fraction(p) * (t2 - t1) for t1, t2, p in intervals)
    p_max_f = max(Fraction(p) for _, _, p in intervals)
    if p_max_f / pf_f > S_f:
        raise GenerationRejected("Max apparent power exceeds transformer rating")

    lf_pct_f = (energy_f / (24 * p_max_f)) * 100
    sum_p2t_f = sum(Fraction(p * p) * (t2 - t1) for t1, t2, p in intervals)
    copper_kwh_f = Pc_f * sum_p2t_f / (P_rated_f * P_rated_f)
    iron_kwh_f = Pi_f * 24
    total_loss_f = iron_kwh_f + copper_kwh_f

    return {
        "energy_kwh": float(energy_f),
        "p_max_kw": float(p_max_f),
        "lf_pct_exact": float(lf_pct_f),
        "iron_kwh_exact": float(iron_kwh_f),
        "copper_kwh_exact": float(copper_kwh_f),
        "total_loss_exact": float(total_loss_f),
        "max_apparent_kva": float(p_max_f / pf_f),
    }


def generate_lw_fac_demand_trf_b_r2(seed: int) -> Dict[str, Any]:
    """Generate revised LW_FAC_DEMAND_TRF_B (joint-next3-v1-r2, law_dependency=NONE)."""
    rng = random.Random(f"LW_FAC_DEMAND_TRF_B_R2:{seed}")

    for attempt in range(40):
        if seed == 20261 and attempt == 0:
            S_kVA, pf, Pi_kW, Pc_kW, y_max, load_opts = _TRF_SPECS[0]
            pat = _INTERVAL_PATTERNS[0]
            loads = load_opts[0]
        else:
            S_kVA, pf, Pi_kW, Pc_kW, y_max, load_opts = rng.choice(_TRF_SPECS)
            pat = rng.choice(_INTERVAL_PATTERNS)
            loads = rng.choice(load_opts)

        intervals = [(t1, t2, p) for (t1, t2), p in zip(pat, loads)]
        # Primary float solver
        total_energy = sum(p * (t2 - t1) for t1, t2, p in intervals)
        p_avg = total_energy / 24.0
        p_max = float(max(p for _, _, p in intervals))
        p_rated = S_kVA * pf
        if p_max / pf >= S_kVA * 0.99:
            continue

        lf_pct = (p_avg / p_max) * 100.0
        iron_loss_kwh = Pi_kW * 24.0
        copper_loss_kwh = sum(Pc_kW * ((p / p_rated) ** 2) * (t2 - t1) for t1, t2, p in intervals)
        total_loss_kwh = iron_loss_kwh + copper_loss_kwh

        # Independent exact Fraction solver check
        ind = _solve_lw_fac_independent(S_kVA, pf, Pi_kW, Pc_kW, intervals)
        if abs(ind["lf_pct_exact"] - lf_pct) > 1e-9 or abs(ind["total_loss_exact"] - total_loss_kwh) > 1e-9:
            raise GenerationRejected("Primary vs independent rational solver mismatch")

        # Misconception-based distractors for (a)
        lf_unweighted = (sum(p for _, _, p in intervals) / 4.0) / p_max * 100.0
        lf_denom_prated = (p_avg / p_rated) * 100.0
        lf_denom_s = (p_avg / S_kVA) * 100.0
        lf_complement = 100.0 - lf_pct
        lf_pf_applied = lf_pct * pf
        lf_rms = (math.sqrt(sum(p * p * (t2 - t1) for t1, t2, p in intervals) / 24.0) / p_max) * 100.0

        distractors_a = [
            ("M_LF_DENOM_PRATED", lf_denom_prated, "最大負荷電力ではなく変圧器定格有効電力（S・cosθ）を分母とした誤り。"),
            ("M_LF_DENOM_S", lf_denom_s, "最大負荷電力ではなく変圧器定格容量Sを分母とした誤り。"),
            ("M_LF_UNWEIGHTED", lf_unweighted, "時間幅の重み付けを無視して4区間の負荷電力を単純平均した誤り。"),
            ("M_LF_RMS_OVER_MAX", lf_rms, "平均電力ではなく二乗平均平方根電力を用いて算出した誤り。"),
            ("M_LF_PF_MULT", lf_pf_applied, "日負荷率に不要な力率cosθを掛けた誤り。"),
            ("M_LF_COMPLEMENT", lf_complement, "100%から日負荷率を引いた補数と取り違えた誤り。"),
        ]

        # Misconception-based distractors for (b)
        loss_forget_pf = iron_loss_kwh + sum(Pc_kW * ((p / S_kVA) ** 2) * (t2 - t1) for t1, t2, p in intervals)
        loss_pavg_sq = iron_loss_kwh + Pc_kW * ((p_avg / p_rated) ** 2) * 24.0
        loss_full_24h = (Pi_kW + Pc_kW) * 24.0
        loss_copper_only = copper_loss_kwh
        loss_linear_ratio = iron_loss_kwh + sum(Pc_kW * (p / p_rated) * (t2 - t1) for t1, t2, p in intervals)
        loss_pmax_24h = iron_loss_kwh + Pc_kW * ((p_max / p_rated) ** 2) * 24.0

        distractors_b = [
            ("M_LOSS_FORGET_PF", loss_forget_pf, "力率を考慮せず負荷率をP/Sで計算した誤り。"),
            ("M_LOSS_PAVG_SQ", loss_pavg_sq, "各区間のP²tの和ではなく平均電力の2乗から銅損を求めた誤り。"),
            ("M_LOSS_FULL_24H", loss_full_24h, "終日全負荷運転とみなして(P_i+P_c)×24で計算した誤り。"),
            ("M_LOSS_LINEAR_RATIO", loss_linear_ratio, "銅損を負荷率の2乗ではなく1乗に比例するとして計算した誤り。"),
            ("M_LOSS_COPPER_ONLY", loss_copper_only, "終日発生する鉄損電力量を加算し忘れた誤り。"),
            ("M_LOSS_PMAX_24H", loss_pmax_24h, "最大負荷電力が24時間継続するとして銅損を計算した誤り。"),
        ]

        try:
            res_a = labels_with_margin(
                exact_value=lf_pct,
                distractors=distractors_a,
                unit="%",
                decimals=1,
                rng=rng,
                min_rel_gap=0.05,
                min_abs_gap=3.0,
            )
            res_b = labels_with_margin(
                exact_value=total_loss_kwh,
                distractors=distractors_b,
                unit="kWh",
                decimals=1,
                rng=rng,
                min_rel_gap=0.05,
                min_abs_gap=5.0,
            )
        except GenerationRejected:
            continue

        svg = render_load_curve_svg_r2(intervals, y_max)
        prompt = (
            f"ある高圧需要家に設置された定格容量 {S_kVA} kVA の三相変圧器について、"
            f"変圧器が負荷に供給する有効電力（負荷側有効電力）の 1 日の推移が図の階段状の日負荷曲線で与えられている。"
            f"負荷の力率は終日 {pf:.2f}（遅れ）で一定とする。また、この変圧器は終日定格電圧で励磁されており、"
            f"無負荷損（鉄損）は負荷によらず一定で {Pi_kW:.1f} kW、全負荷銅損は {Pc_kW:.1f} kW であり、"
            f"銅損は負荷電流の 2 乗に比例するものとする。\n"
            f"(a) この需要家の 1 日の日負荷率 [%] として、最も近いものを次の(1)〜(5)のうちから一つ選べ。\n"
            f"(b) この変圧器における 1 日の総損失電力量 [kWh] として、最も近いものを次の(1)〜(5)のうちから一つ選べ。"
        )
        inputs = {
            "S_kVA": S_kVA,
            "pf": pf,
            "Pi_kW": Pi_kW,
            "Pc_kW": Pc_kW,
            "intervals": intervals,
        }
        choice_order = {"a": res_a["choice_order"], "b": res_b["choice_order"]}
        audit_hash = digest_next12_v1(
            version=VERSION_PILOT_R2,
            family_id="LW_FAC_DEMAND_TRF_B",
            seed=seed,
            inputs=inputs,
            prompt=prompt,
            figure=svg,
            choice_order=choice_order,
        )

        return {
            "version": VERSION_PILOT_R2,
            "family_id": "LW_FAC_DEMAND_TRF_B",
            "subject": "法規",
            "topic": "電気施設管理",
            "format": "B",
            "subquestion_count": 2,
            "seed": seed,
            "law_dependency": "NONE",
            "law_status": "NOT_APPLICABLE",
            "law_non_dependency_basis": (
                "日負荷率・鉄損・銅損・皮相電力という物理量と問題所与の運転条件のみで一意に定まり、"
                "特定の法令条文・法定数値・施行日に依存しない（電気施設管理計算問題）。"
            ),
            "structural_variant": f"S{S_kVA}_pf{int(pf*100)}_pat{len(intervals)}",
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
                f"(a) 総電力量={total_energy:.0f} kWh、平均電力={p_avg:.2f} kW、最大電力={p_max:.0f} kWより、"
                f"日負荷率={lf_pct:.2f}% → ({res_a['correct_index']})。\n"
                f"(b) 鉄損電力量={iron_loss_kwh:.2f} kWh、銅損電力量={copper_loss_kwh:.2f} kWhより、"
                f"総損失電力量={total_loss_kwh:.2f} kWh → ({res_b['correct_index']})。"
            ),
            "distractor_reasons": {"a": res_a["distractor_reasons"], "b": res_b["distractor_reasons"]},
            "independent_check": {
                "rational_exact": ind,
                "min_gap_pct_a": res_a["min_pairwise_rel_gap_pct"],
                "min_gap_pct_b": res_b["min_pairwise_rel_gap_pct"],
            },
        }

    raise GenerationRejected("Failed to generate valid LW_FAC_DEMAND_TRF_B r2 within retry budget")
