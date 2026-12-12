"""PW_NUC_LWR_CLOZE_A (Power / Nuclear LWR Cloze Table) generator and anti-heuristic auditor.

Fixes the majority-vote exploit present in the original design24 example table
(where all 4 columns had the correct answer as the 3/5 majority), and adds
3 structurally distinct, verified LWR engineering templates with full proposition
evidence, scope conditions, counterexamples, and partial-knowledge resistance checks.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from random import Random
from typing import Any, Sequence

from .core import CandidateRejection, PACKAGE_VERSION, digest_next3_v1


@dataclass(frozen=True)
class ClozeTemplate:
    template_id: str
    title: str
    stem: str
    prompt: str
    columns: tuple[str, str, str, str]
    correct: tuple[str, str, str, str]
    distractor_rows: tuple[tuple[str, str, str, str], ...]
    propositions: tuple[dict[str, Any], ...]
    row_rationales: dict[tuple[str, str, str, str], str]


def audit_cloze_resistance(rows: Sequence[Sequence[str]], correct_idx_1based: int) -> dict[str, Any]:
    """Comprehensive anti-heuristic and partial-knowledge resistance audit for 5x4 cloze tables.

    Checks:
    1. Exactly 5 distinct rows of 4 columns.
    2. Majority-vote exploit: column-wise strict mode == correct tuple -> MUST BE FALSE.
    3. Minority-vote exploit: column-wise strict least-frequent == correct tuple -> MUST BE FALSE.
    4. Length exploits: column-wise strict longest OR strict shortest == correct tuple -> MUST BE FALSE.
    5. Single-column unique elimination: no single column may have correct count == 1.
    6. Two-column partial-knowledge audit: records how many of the C(4,2)=6 column pairs
       uniquely isolate the correct row (we enforce <= 3 so >= 3 pairs leave multiple candidates).
    """
    if len(rows) != 5 or len(set(tuple(r) for r in rows)) != 5:
        raise CandidateRejection("CLOZE_DUPLICATE_OR_BAD_ROW_COUNT", f"rows={len(rows)}")
    correct = tuple(rows[correct_idx_1based - 1])
    num_cols = len(correct)
    if num_cols != 4:
        raise CandidateRejection("CLOZE_BAD_COL_COUNT", f"cols={num_cols}")

    maj_row: list[str] = []
    min_row: list[str] = []
    longest_row: list[str] = []
    shortest_row: list[str] = []
    correct_col_counts: list[int] = []

    for c in range(num_cols):
        counts: dict[str, int] = {}
        for r in rows:
            counts[r[c]] = counts.get(r[c], 0) + 1
        correct_col_counts.append(counts[correct[c]])

        max_c = max(counts.values())
        min_c = min(counts.values())
        maj = [k for k, v in counts.items() if v == max_c]
        mn = [k for k, v in counts.items() if v == min_c]
        maj_row.append(maj[0] if len(maj) == 1 else "__TIE__")
        min_row.append(mn[0] if len(mn) == 1 else "__TIE__")

        max_len = max(len(k) for k in counts)
        min_len = min(len(k) for k in counts)
        longest = [k for k in counts if len(k) == max_len]
        shortest = [k for k in counts if len(k) == min_len]
        longest_row.append(longest[0] if len(longest) == 1 else "__TIE__")
        shortest_row.append(shortest[0] if len(shortest) == 1 else "__TIE__")

    # Single-column elimination check
    single_col_unique = [c for c in range(num_cols) if correct_col_counts[c] < 2]

    # Pairwise partial-knowledge check
    pair_unique: list[tuple[int, int]] = []
    for c1, c2 in combinations(range(num_cols), 2):
        matches = [r for r in rows if r[c1] == correct[c1] and r[c2] == correct[c2]]
        if len(matches) == 1:
            pair_unique.append((c1, c2))

    # Row-level character length bias check (correct row must not be strictly longest or shortest by >30%)
    row_lens = [sum(len(cell) for cell in r) for r in rows]
    correct_len = row_lens[correct_idx_1based - 1]
    mean_other_len = sum(l for i, l in enumerate(row_lens) if i != correct_idx_1based - 1) / 4.0
    length_ratio = correct_len / max(mean_other_len, 1.0)

    return {
        "majority_exploit": tuple(maj_row) == correct,
        "minority_exploit": tuple(min_row) == correct,
        "longest_col_exploit": tuple(longest_row) == correct,
        "shortest_col_exploit": tuple(shortest_row) == correct,
        "single_col_unique_cols": single_col_unique,
        "two_col_unique_pairs": pair_unique,
        "two_col_unique_count": len(pair_unique),
        "correct_col_counts": correct_col_counts,
        "majority_row": maj_row,
        "minority_row": min_row,
        "correct_total_chars": correct_len,
        "mean_other_total_chars": round(mean_other_len, 2),
        "length_ratio": round(length_ratio, 3),
    }


LWR_TEMPLATES: tuple[ClozeTemplate, ...] = (
    # Template 1: Aligned directly with design24 TV1 (BWR/PWR cycle, rod insertion, flow control, Doppler)
    ClozeTemplate(
        template_id="LWR_T1_CYCLE_CONTROL_DOPPLER",
        title="BWR・PWRの蒸気発生方式、制御棒挿入方向、ボイド調整およびドップラー効果",
        stem=(
            "次の文章は、我が国の商用軽水炉（沸騰水形原子炉 BWR 及び加圧水形原子炉 PWR）の特徴に関する記述である。"
            "PWR では、一次冷却材を高圧に加圧して炉心内での沸騰を抑え、（ア）を介して二次冷却材に熱を伝えて蒸気を発生させる間接サイクルを採用している。"
            "一方、BWR は炉心内で直接蒸気を発生させる直接サイクルであり、炉心上部には気水分離器等が配置されるため、制御棒は炉心の（イ）から挿入される。"
            "また、BWR では制御棒操作に加え、炉心内の（ウ）を変化させることで気泡（ボイド）量を調整し、迅速な出力制御を行う。"
            "なお、低濃縮ウラン燃料を用いる両炉型に共通する固有の安全性として、燃料温度が上昇するとウラン238による中性子の共鳴吸収が増加して反応度が低下する（エ）効果がある。"
        ),
        prompt="上記の記述中の空白箇所（ア）〜（エ）に当てはまる語句の組合せとして、正しいものを次の(1)〜(5)のうちから一つ選べ。",
        columns=("ア", "イ", "ウ", "エ"),
        correct=("蒸気発生器", "下部", "再循環流量", "ドップラー"),
        # Anti-heuristic matrix:
        # Col ア: 蒸気発生器(2), 加圧器(2), 復水器(1) -> TIE (not majority, not minority)
        # Col イ: 下部(2), 上部(3)                    -> majority=上部 (WRONG)
        # Col ウ: 再循環流量(3), ほう素濃度(2)         -> majority=再循環流量 (RIGHT), minority=ほう素濃度 (WRONG)
        # Col エ: ドップラー(3), ボイド(2)             -> majority=ドップラー (RIGHT), minority=ボイド (WRONG)
        # Pairs leaving >=2 candidates: (ア,ウ)={R0,R1}, (イ,エ)={R0,R2}, (ウ,エ)={R0,R3} -> 3 pairs non-unique!
        distractor_rows=(
            ("蒸気発生器", "上部", "再循環流量", "ボイド"),
            ("加圧器", "下部", "ほう素濃度", "ドップラー"),
            ("加圧器", "上部", "再循環流量", "ドップラー"),
            ("復水器", "上部", "ほう素濃度", "ボイド"),
        ),
        propositions=(
            {
                "slot": "ア",
                "statement": "PWRは蒸気発生器（SG）を介して一次冷却材の熱を二次冷却材に伝え蒸気を発生させる間接サイクルを採用する。",
                "truth_value": True,
                "evidence": "商用加圧水形原子炉（PWR）の基本系統構成（電気学会・電験三種標準知識）。",
                "conditions": "商用加圧水形原子炉（PWR）の定常運転系統。",
                "counterexample_or_distinction": "加圧器は一次系の圧力を維持して沸騰を抑える機器であり蒸気発生用の熱交換器ではない。復水器はタービン排気蒸気を水に戻す機器。",
            },
            {
                "slot": "イ",
                "statement": "BWRの制御棒は炉心上部に気水分離器・蒸気乾燥器が配置されるため炉心下部から挿入される。",
                "truth_value": True,
                "evidence": "商用沸騰水形原子炉（BWR）の原子炉圧力容器内部構造。",
                "conditions": "商用沸騰水形原子炉（BWR）。",
                "counterexample_or_distinction": "PWRでは炉心上部に気水分離器がなく、制御棒は炉心上部から重力落下も利用して挿入される。",
            },
            {
                "slot": "ウ",
                "statement": "BWRでは再循環流量（炉心流量）を変化させてボイド率を調整し迅速な出力制御を行う。",
                "truth_value": True,
                "evidence": "BWRの出力制御原理（負のボイド反応度係数の応用）。",
                "conditions": "沸騰水形原子炉（BWR）の通常出力運転時。",
                "counterexample_or_distinction": "ほう素濃度調整（ケミカルシム）は主にPWRで長期的な反応度調整（燃焼補償等）に用いられる。",
            },
            {
                "slot": "エ",
                "statement": "燃料温度の上昇に伴いウラン238の中性子共鳴吸収が増加して反応度が低下する現象をドップラー効果という。",
                "truth_value": True,
                "evidence": "原子炉物理における燃料温度係数（ドップラー広がりによる共鳴吸収増加）。",
                "conditions": "親物質ウラン238を多量に含む低濃縮ウラン燃料の軽水炉。",
                "counterexample_or_distinction": "ボイド効果は冷却材（減速材）中の気泡増加による中性子減速能低下であり、燃料温度による共鳴吸収とは別機構。",
            },
        ),
        row_rationales={
            ("蒸気発生器", "下部", "再循環流量", "ドップラー"): "正答：すべての空欄が商用軽水炉の原理・構成と一致する。",
            ("蒸気発生器", "上部", "再循環流量", "ボイド"): "誤答：BWRの制御棒挿入方向（下部）とU-238共鳴吸収（ドップラー効果）を取り違えている。",
            ("加圧器", "下部", "ほう素濃度", "ドップラー"): "誤答：蒸気発生器と加圧器を混同し、BWRのボイド調整にPWRのほう素濃度制御を当てている。",
            ("加圧器", "上部", "再循環流量", "ドップラー"): "誤答：蒸気発生器と加圧器を混同し、BWR制御棒を上部挿入としている。",
            ("復水器", "上部", "ほう素濃度", "ボイド"): "誤答：4空欄ともBWR/PWRの機器・制御方式・フィードバック機構を取り違えている。",
        },
    ),
    # Template 2: Fuel, moderator/coolant, primary pressure, and void effect
    ClozeTemplate(
        template_id="LWR_T2_FUEL_MODERATOR_PRESSURE_VOID",
        title="商用軽水炉の燃料・減速材・一次圧力比較およびボイド効果",
        stem=(
            "次の文章は、商用軽水炉（BWR 及び PWR）の燃料・冷却材および自己制御性に関する記述である。"
            "商用軽水炉では、ウラン235の濃縮度を約 3〜5 ％に高めた（ア）を二酸化ウラン焼結ペレットとして燃料に用いる。"
            "また、軽水は炉心から熱を取り出す冷却材であると同時に、核分裂で生じた高速中性子を熱中性子へ減速させる（イ）としても機能する。"
            "運転圧力を比較すると、炉心内での沸騰を抑制する PWR の一次冷却材圧力（約 15〜16 MPa）は、BWR の原子炉圧力（約 7 MPa）より（ウ）。"
            "さらに BWR では、炉出力が増加して冷却材中の気泡が増えると中性子の減速能が低下し、核分裂反応が抑制される負の（エ）効果が働く。"
        ),
        prompt="上記の記述中の空白箇所（ア）〜（エ）に当てはまる語句の組合せとして、正しいものを次の(1)〜(5)のうちから一つ選べ。",
        columns=("ア", "イ", "ウ", "エ"),
        correct=("低濃縮ウラン", "減速材", "高い", "ボイド"),
        # Col ア: 低濃縮ウラン(2), 天然ウラン(2), 劣化ウラン(1) -> TIE
        # Col イ: 減速材(2), 反射材(3) -> majority=反射材 (WRONG)
        # Col ウ: 高い(3), 低い(2) -> majority=高い (RIGHT), minority=低い (WRONG)
        # Col エ: ボイド(3), ドップラー(2) -> majority=ボイド (RIGHT), minority=ドップラー (WRONG)
        distractor_rows=(
            ("低濃縮ウラン", "反射材", "高い", "ドップラー"),
            ("天然ウラン", "減速材", "低い", "ボイド"),
            ("天然ウラン", "反射材", "高い", "ボイド"),
            ("劣化ウラン", "反射材", "低い", "ドップラー"),
        ),
        propositions=(
            {
                "slot": "ア",
                "statement": "商用軽水炉はウラン235を約3〜5%に濃縮した低濃縮ウラン燃料を用いる。",
                "truth_value": True,
                "evidence": "軽水は重水・黒鉛に比べ中性子吸収断面積が大きいため、天然ウランでは臨界維持が困難であり低濃縮ウランを要する。",
                "conditions": "商用軽水炉（BWR・PWR）の標準ウラン燃料（MOX装荷炉心を除く標準設計）。",
                "counterexample_or_distinction": "天然ウラン（U-235約0.7%）は重水炉（CANDU）や黒鉛減速炉で用いられ、軽水炉では臨界に達しない。劣化ウランは濃縮残渣。",
            },
            {
                "slot": "イ",
                "statement": "軽水炉では軽水が冷却材と減速材を兼ねる。",
                "truth_value": True,
                "evidence": "軽水中の水素原子核（陽子）と高速中性子の弾性散乱による効率的な減速。",
                "conditions": "熱中性子炉である商用軽水炉。",
                "counterexample_or_distinction": "反射材は炉心外へ漏れる中性子を炉心内へ戻す役割であり、高速中性子を熱中性子へ減速する主機能は減速材。",
            },
            {
                "slot": "ウ",
                "statement": "PWRの一次冷却材圧力（約15〜16 MPa）はBWRの原子炉圧力（約7 MPa）より高い。",
                "truth_value": True,
                "evidence": "PWRは炉心出口温度（約320℃前後）でも一次冷却材を沸騰させないよう高圧を維持するため。",
                "conditions": "商用PWRおよびBWRの定格出力運転時。",
                "counterexample_or_distinction": "BWRは約7 MPa（飽和温度約286℃）で炉心内沸騰を許容する。",
            },
            {
                "slot": "エ",
                "statement": "冷却材中の気泡（ボイド）増加により中性子減速能が低下して反応度が下がる現象を負のボイド効果という。",
                "truth_value": True,
                "evidence": "軽水炉の減速不足設計による自己制御性。",
                "conditions": "減速材と冷却材を軽水が兼ねる軽水炉（特に沸騰を伴うBWR）。",
                "counterexample_or_distinction": "ドップラー効果は燃料温度上昇によるU-238の共鳴吸収増加であり、気泡による減速能低下とは別機構。",
            },
        ),
        row_rationales={
            ("低濃縮ウラン", "減速材", "高い", "ボイド"): "正答：商用軽水炉の燃料・減速材・圧力関係・ボイド効果がすべて正しい。",
            ("低濃縮ウラン", "反射材", "高い", "ドップラー"): "誤答：減速材と反射材、ボイド効果とドップラー効果を取り違えている。",
            ("天然ウラン", "減速材", "低い", "ボイド"): "誤答：軽水炉燃料を天然ウランとし、PWRとBWRの圧力高低を逆にしている。",
            ("天然ウラン", "反射材", "高い", "ボイド"): "誤答：軽水炉燃料を天然ウランとし、減速材を反射材と取り違えている。",
            ("劣化ウラン", "反射材", "低い", "ドップラー"): "誤答：4空欄とも商用軽水炉の仕様・原理と一致しない。",
        },
    ),
    # Template 3: PWR pressurizer, rod insertion, boron control, and BWR turbine radiation shielding
    ClozeTemplate(
        template_id="LWR_T3_PWR_SYSTEM_AND_SHIELDING",
        title="PWRの加圧器・制御棒・ほう素濃度制御およびBWRタービン系の放射線管理",
        stem=(
            "次の文章は、商用軽水炉における PWR と BWR の設備構成および運転管理の相違に関する記述である。"
            "BWR では原子炉内で発生した蒸気を直接タービンへ送るため、タービン系にも微量の（ア）が運ばれ、タービン建屋等の放射線遮蔽管理が必要となる。"
            "一方、PWR では一次冷却系に設けた（イ）によって一次冷却材の圧力を一定に保ち、炉心内での沸騰を防止している。"
            "また、PWR では炉心上部に気水分離器がないため、制御棒は炉心の（ウ）から挿入され、さらに一次冷却材中の（エ）を調整することで燃料の燃焼に伴う長期的な反応度変化を補償する。"
        ),
        prompt="上記の記述中の空白箇所（ア）〜（エ）に当てはまる語句の組合せとして、正しいものを次の(1)〜(5)のうちから一つ選べ。",
        columns=("ア", "イ", "ウ", "エ"),
        correct=("放射性物質", "加圧器", "上部", "ほう素濃度"),
        # Col ア: 放射性物質(3), ほう素(2) -> maj=放射性物質(RIGHT), min=ほう素(WRONG)
        # Col イ: 加圧器(2), 蒸気発生器(2), 復水器(1) -> TIE
        # Col ウ: 上部(2), 下部(3) -> maj=下部(WRONG)
        # Col エ: ほう素濃度(3), 再循環流量(2) -> maj=ほう素濃度(RIGHT), min=再循環流量(WRONG)
        distractor_rows=(
            ("放射性物質", "蒸気発生器", "下部", "ほう素濃度"),
            ("放射性物質", "加圧器", "下部", "再循環流量"),
            ("ほう素", "蒸気発生器", "上部", "ほう素濃度"),
            ("ほう素", "復水器", "下部", "再循環流量"),
        ),
        propositions=(
            {
                "slot": "ア",
                "statement": "BWRは直接サイクルのためタービン系に微量の放射性物質（N-16等）を含む蒸気が流れ、タービン系の遮蔽管理を要する。",
                "truth_value": True,
                "evidence": "BWR直接サイクルとPWR間接サイクルの放射線管理範囲の相違。",
                "conditions": "商用BWRの通常運転時。",
                "counterexample_or_distinction": "ほう素はPWR一次系のケミカルシム用吸収材であり、BWRのタービン系へ送られる蒸気中の主要管理対象ではない。",
            },
            {
                "slot": "イ",
                "statement": "PWRでは一次冷却系に設けた加圧器により電熱ヒータとスプレイで圧力を制御し沸騰を防ぐ。",
                "truth_value": True,
                "evidence": "PWR一次冷却系の圧力制御設備（加圧器）。",
                "conditions": "商用PWRの一次冷却系。",
                "counterexample_or_distinction": "蒸気発生器は二次側蒸気を作る熱交換器、復水器はタービン排気を凝縮する機器。",
            },
            {
                "slot": "ウ",
                "statement": "PWRの制御棒は炉心上部から挿入される。",
                "truth_value": True,
                "evidence": "PWR圧力容器上蓋の制御棒駆動装置（CRDM）配置。",
                "conditions": "商用PWR。",
                "counterexample_or_distinction": "BWRは炉心上部に気水分離器があるため炉心下部から挿入される。",
            },
            {
                "slot": "エ",
                "statement": "PWRでは一次冷却材中のほう素濃度（ホウ酸濃度）を調整して長期的な反応度制御（ケミカルシム）を行う。",
                "truth_value": True,
                "evidence": "PWRにおける化学体積制御系（CVCS）による反応度制御。",
                "conditions": "商用PWRの運転サイクルを通じた燃焼補償。",
                "counterexample_or_distinction": "再循環流量制御はBWRのボイド率調整による出力制御方式。",
            },
        ),
        row_rationales={
            ("放射性物質", "加圧器", "上部", "ほう素濃度"): "正答：BWR/PWRの設備と運転管理の特徴がすべて一致する。",
            ("放射性物質", "蒸気発生器", "下部", "ほう素濃度"): "誤答：加圧器と蒸気発生器を混同し、PWR制御棒を下部挿入としている。",
            ("放射性物質", "加圧器", "下部", "再循環流量"): "誤答：PWRの制御棒挿入方向と反応度調整方式をBWRのものと取り違えている。",
            ("ほう素", "蒸気発生器", "上部", "ほう素濃度"): "誤答：BWRタービン系の放射線管理対象とPWR加圧器の役割を取り違えている。",
            ("ほう素", "復水器", "下部", "再循環流量"): "誤答：4空欄ともBWR/PWRの構成・管理方式と一致しない。",
        },
    ),
)


def generate_pw_nuc_lwr_cloze(
    seed: int,
    *,
    template_index: int | None = None,
) -> tuple[dict[str, Any], list[int], dict[str, Any]]:
    """Generate a deterministic, anti-heuristic PW_NUC_LWR_CLOZE_A item."""
    rng = Random(f"PW_NUC_LWR_CLOZE_A:{PACKAGE_VERSION}:{seed}")
    t_idx = (seed % len(LWR_TEMPLATES)) if template_index is None else (template_index % len(LWR_TEMPLATES))
    tpl = LWR_TEMPLATES[t_idx]

    all_rows = [tpl.correct, *tpl.distractor_rows]
    shuffled = list(all_rows)
    rng.shuffle(shuffled)
    ans_idx_1based = shuffled.index(tpl.correct) + 1

    audit = audit_cloze_resistance(shuffled, ans_idx_1based)
    if (
        audit["majority_exploit"]
        or audit["minority_exploit"]
        or audit["longest_col_exploit"]
        or audit["shortest_col_exploit"]
        or audit["single_col_unique_cols"]
        or audit["two_col_unique_count"] > 3
    ):
        raise CandidateRejection("CLOZE_HEURISTIC_EXPLOIT", str(audit))

    view = {
        "stem": tpl.stem,
        "figure": None,
        "parts": [
            {
                "number": 1,
                "prompt": tpl.prompt,
                "columns": list(tpl.columns),
                "choices": [{"cells": list(r)} for r in shuffled],
            }
        ],
    }
    inputs = {
        "template_id": tpl.template_id,
        "template_index": t_idx,
        "correct_tuple": list(tpl.correct),
    }
    audit_hash = digest_next3_v1("PW_NUC_LWR_CLOZE_A", seed, inputs, view)

    private_record = {
        "family": "PW_NUC_LWR_CLOZE_A",
        "subject": "電力",
        "topic": "原子力発電",
        "version": PACKAGE_VERSION,
        "seed": seed,
        "hash": audit_hash,
        "inputs": inputs,
        "answer": [ans_idx_1based],
        "status": "CANDIDATE_READY",
        "law_dependency": "NONE",
        "heuristics": audit,
        "propositions": list(tpl.propositions),
        "choice_rationales": [
            {
                "choice_number": idx + 1,
                "cells": list(r),
                "is_correct": (idx + 1 == ans_idx_1based),
                "rationale": tpl.row_rationales[r],
            }
            for idx, r in enumerate(shuffled)
        ],
    }
    return view, [ans_idx_1based], private_record
