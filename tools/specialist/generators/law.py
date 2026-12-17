"""SymPy-verified Law (法規) generator covering BOTH 電気施設管理 (calculation) and 法令・技術基準 (knowledge/memorization).

All generated items carry mandatory `unverified_law: True` and `現行法令未確認（改正注意）`
labels for staged personal rollout without touching `法規119件HOLD`.
"""
from __future__ import annotations

import random
import sympy as sp

from ..tab_builder import build_calculation_tabs, build_knowledge_tabs

UNVERIFIED_LAW_LABEL = '現行法令未確認（改正注意）'


def _format_num(val: float, digits: int = 1) -> str:
    rounded = round(val, digits)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(int(round(rounded)))
    return f'{rounded:.{digits}f}'.rstrip('0').rstrip('.')


def _make_numeric_choices(ans: float, distractors: list[float], unit: str, digits: int = 1) -> tuple[list[dict], int]:
    pool = [round(ans, digits)]
    for d in distractors:
        rd = round(d, digits)
        if rd > 0 and all(abs(rd - x) > 10 ** (-digits - 1) for x in pool):
            pool.append(rd)
        if len(pool) == 5:
            break
    step = max(round(ans * 0.15, digits), 1.0)
    k = 1
    while len(pool) < 5:
        cand = round(ans + step * k, digits)
        if all(abs(cand - x) > 10 ** (-digits - 1) for x in pool):
            pool.append(cand)
        k += 1
    pool.sort()
    correct_idx = pool.index(round(ans, digits)) + 1
    choices = [{'text': f'{_format_num(v, digits)} {unit}', 'math': ''} for v in pool]
    return choices, correct_idx


def _gen_demand_diversity(rng: random.Random) -> dict:
    """電気施設管理：需要率・不等率・総合最大電力（SymPy検算）"""
    p1 = rng.choice([80, 100, 120, 150])
    p2 = rng.choice([60, 90, 120, 140])
    d1 = rng.choice([0.6, 0.7, 0.75, 0.8])
    d2 = rng.choice([0.5, 0.6, 0.7, 0.8])
    div = rng.choice([1.2, 1.25, 1.4, 1.5])

    P1, P2, D1, D2, F = sp.symbols('P1 P2 D1 D2 F', positive=True)
    expr_m1 = P1 * D1
    expr_m2 = P2 * D2
    expr_total = (expr_m1 + expr_m2) / F

    subs = {P1: sp.Rational(str(p1)), P2: sp.Rational(str(p2)), D1: sp.Rational(str(d1)), D2: sp.Rational(str(d2)), F: sp.Rational(str(div))}
    m1 = float(expr_m1.subs(subs))
    m2 = float(expr_m2.subs(subs))
    ans = float(expr_total.subs(subs))

    choices, correct = _make_numeric_choices(
        ans,
        [(m1 + m2) * div, m1 + m2, (p1 + p2) / div, (m1 + m2) / (div + 0.3)],
        'kW',
        digits=1,
    )
    ans_s = _format_num(ans, 1)
    m1_s, m2_s, sum_s = _format_num(m1, 1), _format_num(m2, 1), _format_num(m1 + m2, 1)
    sym = '①②③④⑤'[correct - 1]

    tabs = build_calculation_tabs(
        correct=correct,
        formula='P_max = (P1*D1 + P2*D2) / F',
        goal='2系統をまとめた変圧器の総合最大電力 [kW] を求めます。',
        original_hint='各系統の最大電力を「設備容量×需要率」で出してから、最後に不等率で割る2段構えです。',
        steps=[
            {'idea': '系統Aと系統Bそれぞれの最大需要電力を求めます。', 'math': f'A: {p1} × {d1} = {m1_s} kW、B: {p2} × {d2} = {m2_s} kW'},
            {'idea': '各系統の最大電力の和を求めます。', 'math': f'{m1_s} + {m2_s} = {sum_s} kW'},
            {'idea': 'ピーク時刻のズレを表す不等率で割り、総合最大電力を算出します。', 'math': f'{sum_s} ÷ {div} = {ans_s} kW'},
        ],
        conclusion=f'総合最大電力は {ans_s} kW となるため、正答は{sym}です。',
        checks=[f'不等率 {div} は1より大きいため、総合最大電力 {ans_s} kW は単純和 {sum_s} kW より必ず小さくなります。'],
        priority='ROI: 高 / 難易度: 易 / 目安: 2分',
        first_glance_cues=['設備容量・需要率・不等率の3語が揃ったら「掛けて足して不等率で割る」の1本道です。'],
        combat_steps=[
            {'step': 1, 'action': f'2系統の最大電力を暗算して足す（{m1_s} + {m2_s} = {sum_s}）。'},
            {'step': 2, 'action': f'不等率 {div} で割って {ans_s} kW を選び、単純和より小さいことを即確認する。'},
        ],
        valid_conditions='各需要家の最大電力発生時刻がずれる配電・受電設備の容量算定に適用できます。',
        error_risks='不等率を「掛ける」逆算ミスと、需要率を掛け忘れるミスが最頻出です。',
        transfer_to_unseen='3系統以上に増えても「各(容量×需要率)の合計 ÷ 不等率」の構造は完全に同じです。',
        what_you_can_ignore=['需要家の個別力率が与えられていない本問では、すべて有効電力 [kW] のまま扱えます。'],
    )
    return {
        'id': f'law.calc.demand_diversity.{p1}_{p2}',
        'subject': 'law',
        'topic': '電気施設管理（需要率・不等率）',
        'question_type': 'calculation',
        'unverified_law': True,
        'basis': f'{UNVERIFIED_LAW_LABEL}｜電気施設管理（需要率・不等率の定義）',
        'stem': f'設備容量 {p1} kW・需要率 {int(d1*100)} % の負荷Aと、設備容量 {p2} kW・需要率 {int(d2*100)} % の負荷Bが同一の変圧器から供給されている。両負荷間の不等率が {div} であるとき、この変圧器の総合最大電力の値 [kW] として最も近いものを選べ。',
        'choices': choices,
        'correct': correct,
        'formula': 'P_max = (P1*D1 + P2*D2) / F',
        'rationales': [],
        'sympy_expected': {'answer_value': round(ans, 1), 'intermediate_values': [round(m1, 1), round(m2, 1), round(m1 + m2, 1)]},
        'tabs': tabs,
    }


def _gen_power_factor_capacitor(rng: random.Random) -> dict:
    """電気施設管理：力率改善用コンデンサ容量（SymPy検算）"""
    p_kw = rng.choice([100, 120, 150, 200, 240])
    # cos1=0.6 (tan1=4/3) -> cos2=0.8 (tan2=3/4) or cos1=0.8 -> cos2=1.0
    pair = rng.choice([(0.6, sp.Rational(4, 3), 0.8, sp.Rational(3, 4)), (0.8, sp.Rational(3, 4), 1.0, sp.Integer(0))])
    c1, t1, c2, t2 = pair
    P, T1, T2 = sp.symbols('P T1 T2', positive=True)
    expr_qc = P * (T1 - T2)
    ans = float(expr_qc.subs({P: p_kw, T1: t1, T2: t2}))

    choices, correct = _make_numeric_choices(
        ans,
        [p_kw * float(t1), p_kw * (c2 - c1), p_kw * (1 / c1 - 1 / c2), ans * 1.5],
        'kvar',
        digits=1,
    )
    ans_s = _format_num(ans, 1)
    t1_s = _format_num(float(t1), 3)
    t2_s = _format_num(float(t2), 3)
    sym = '①②③④⑤'[correct - 1]

    tabs = build_calculation_tabs(
        correct=correct,
        formula='Qc = P * (tan1 - tan2)',
        goal='力率を改善するために並列接続する進相コンデンサ容量 Qc [kvar] を求めます。',
        original_hint='有効電力 P は変えずに、遅れ無効電力 P tanθ の減った分だけをコンデンサで打ち消す考え方です。',
        steps=[
            {'idea': '改善前後の力率 cosθ から、3:4:5 の直角三角形で tanθ を求めます。', 'math': f'改善前 cosθ1 = {c1} → tanθ1 = {t1_s}、改善後 cosθ2 = {c2} → tanθ2 = {t2_s}'},
            {'idea': '減らすべき無効電力の差 P(tanθ1 - tanθ2) を計算します。', 'math': f'Qc = {p_kw} × ({t1_s} - {t2_s}) = {ans_s} kvar'},
        ],
        conclusion=f'必要なコンデンサ容量は {ans_s} kvar となり、正答は{sym}です。',
        checks=[f'改善前の無効電力 { _format_num(p_kw * float(t1), 1) } kvar より小さく、正の値になっているため妥当です。'],
        priority='ROI: 高 / 難易度: 易 / 目安: 2分',
        first_glance_cues=['力率 0.6 と 0.8 を見たら即座に「3:4:5 の三角形（tan は 4/3 と 3/4）」を思い浮かべます。'],
        combat_steps=[
            {'step': 1, 'action': f'tan の差 ({t1_s} - {t2_s}) を分数または小数で先に作る。'},
            {'step': 2, 'action': f'有効電力 {p_kw} kW に掛けて {ans_s} kvar を即決する。'},
        ],
        valid_conditions='負荷の有効電力 P が一定で、進相コンデンサを負荷に並列設置する場合に成立します。',
        error_risks='tanθ ではなく cosθ や sinθ の差を直接掛けてしまうミスに注意してください。',
        transfer_to_unseen='負荷が皮相電力 [kV・A] で与えられた場合は、先に P = S cosθ1 へ直してから同じ式を使います。',
        what_you_can_ignore=['電源周波数や系統電圧が問われていないため、容量 [kvar] だけなら静電容量 C [μF] への換算は不要です。'],
    )
    return {
        'id': f'law.calc.pf_cap.{p_kw}_{int(c1*100)}_{int(c2*100)}',
        'subject': 'law',
        'topic': '電気施設管理（力率改善）',
        'question_type': 'calculation',
        'unverified_law': True,
        'basis': f'{UNVERIFIED_LAW_LABEL}｜電気施設管理（力率改善コンデンサ容量）',
        'stem': f'有効電力 {p_kw} kW、遅れ力率 {int(c1*100)} % の三相負荷がある。この負荷に並列に進相コンデンサを接続して遅れ力率を {int(c2*100)} % に改善するとき、必要なコンデンサ容量 [kvar] として最も近いものを選べ。',
        'choices': choices,
        'correct': correct,
        'formula': 'Qc = P * (tan1 - tan2)',
        'rationales': [],
        'sympy_expected': {'answer_value': round(ans, 1), 'intermediate_values': [round(float(t1), 3)]},
        'tabs': tabs,
    }


def _gen_b_grounding_resistance(rng: random.Random) -> dict:
    """電気施設管理：B種接地抵抗上限値（150/I, 300/I, 600/I のSymPy検算）"""
    i_g = rng.choice([5, 6, 10, 12, 15, 20])
    # 遮断時間に応じた係数: 1秒超2秒以内→300, 1秒以内→600, 2秒超→150
    case = rng.choice([
        ('2秒を超える', 150, '原則の150V上限'),
        ('1秒を超え2秒以内', 300, '1〜2秒遮断の300V緩和'),
        ('1秒以内', 600, '1秒以内高速遮断の600V緩和'),
    ])
    time_desc, volt_lim, rule_note = case
    V, I = sp.symbols('V I', positive=True)
    ans = float((V / I).subs({V: volt_lim, I: i_g}))

    choices, correct = _make_numeric_choices(
        ans,
        [150 / i_g if volt_lim != 150 else 300 / i_g, 600 / i_g if volt_lim != 600 else 300 / i_g, ans * 2, ans * 0.5],
        'Ω',
        digits=1,
    )
    ans_s = _format_num(ans, 1)
    sym = '①②③④⑤'[correct - 1]

    tabs = build_calculation_tabs(
        correct=correct,
        formula='R_B = V_limit / I_g',
        goal='高圧・低圧混触時の電位上昇を抑えるB種接地工事の抵抗上限値 [Ω] を求めます。',
        original_hint='オームの法則 R = V ÷ I の形で、分子の許容電圧 V は「自動遮断時間」で150・300・600の3段階に決まります。',
        steps=[
            {'idea': f'自動遮断時間「{time_desc}」に対応する許容接触電圧の上限を確認します（{rule_note}）。', 'math': f'許容電圧上限 = {volt_lim} V'},
            {'idea': '1線地絡電流で割り、B種接地抵抗の上限値を求めます。', 'math': f'R_B = {volt_lim} ÷ {i_g} = {ans_s} Ω'},
        ],
        conclusion=f'B種接地抵抗の上限値は {ans_s} Ω となり、正答は{sym}です。',
        checks=[f'逆算 {ans_s} Ω × {i_g} A = {volt_lim} V となり、許容電圧上限と一致します。'],
        priority='ROI: 高 / 難易度: 易 / 目安: 1分',
        first_glance_cues=['「B種接地抵抗」と「遮断時間」を見たら、150 / 300 / 600 の3択から分子を即決します。'],
        combat_steps=[
            {'step': 1, 'action': f'遮断時間「{time_desc}」から分子 {volt_lim} を引き出す。'},
            {'step': 2, 'action': f'地絡電流 {i_g} A で割って {ans_s} Ω を選ぶ。'},
        ],
        valid_conditions='高圧電路と低圧電路を結合する変圧器（混触防止板なし）のB種接地抵抗算定に適用します。',
        error_risks='1秒以内（600）と2秒以内（300）の取り違え、および150との混同が定番の失点源です。',
        transfer_to_unseen='計算結果が 5 Ω未満になっても、実用上の下限・特例（5Ω以下で可となる条件など）が問われる応用問題へ発展します。',
        what_you_can_ignore=['変圧器の定格容量や負荷力率はB種接地抵抗の上限計算には直接使いません。'],
    )
    return {
        'id': f'law.calc.b_ground.{volt_lim}_{i_g}',
        'subject': 'law',
        'topic': '電気施設管理（B種接地抵抗）',
        'question_type': 'calculation',
        'unverified_law': True,
        'basis': f'{UNVERIFIED_LAW_LABEL}｜電気設備技術基準の解釈（B種接地工事の接地抵抗値）',
        'stem': f'高圧電路と低圧電路を結合する変圧器において、高圧側の1線地絡電流が {i_g} A であり、高圧電路と低圧電路が混触したときに低圧電路の対地電圧が150 Vを超えた場合、{time_desc}に自動的に高圧電路を遮断する装置を設ける。この変圧器に施すB種接地工事の接地抵抗値の上限 [Ω] として最も近いものを選べ。',
        'choices': choices,
        'correct': correct,
        'formula': 'R_B = V_limit / I_g',
        'rationales': [],
        'sympy_expected': {'answer_value': round(ans, 1), 'intermediate_values': [volt_lim]},
        'tabs': tabs,
    }


def _private_templates():
    """Read only literal templates from the owner's patch, never execute its code."""
    import ast
    from pathlib import Path
    from zipfile import ZipFile

    with ZipFile(Path(__file__).resolve().parents[3] / "data/private_1218.zip") as z:
        patch = z.read("v4_1218_ready.patch").decode()
    block = patch.split("+KNOWLEDGE_BANK = [", 1)[1].split("\n+]", 1)[0]
    body = "\n".join(line.removeprefix("+") for line in block.splitlines())
    body = body.replace("f'{UNVERIFIED_LAW_LABEL}", "'" + UNVERIFIED_LAW_LABEL)
    return ast.literal_eval("[" + body + "]")


def generate_law_batch(seed: int = 20270227, calc_count: int = 3, knowledge_count: int = 3, *, knowledge_start: int = 0) -> list[dict]:
    """Generate a balanced Law batch covering BOTH calculation and knowledge/memorization problems."""
    rng = random.Random(seed)
    calc_gens = [_gen_demand_diversity, _gen_power_factor_capacitor, _gen_b_grounding_resistance]
    out: list[dict] = []

    for i in range(calc_count):
        gen = calc_gens[i % len(calc_gens)]
        out.append(gen(rng))

    bank = _private_templates() if knowledge_count else []
    for i in range(knowledge_count):
        tpl = bank[(knowledge_start + i) % len(bank)]
        items = list(tpl['choices_raw'])
        rng.shuffle(items)
        choices = [{'text': txt, 'math': ''} for txt, _, _ in items]
        rationales = [rat for _, _, rat in items]
        correct = next(idx for idx, (_, ok, _) in enumerate(items, 1) if not ok)
        tabs = build_knowledge_tabs(
            correct=correct,
            rationales=rationales,
            goal=tpl['goal'],
            original_hint=tpl['original_hint'],
            steps=tpl['steps'],
            checks=tpl['checks'],
            priority=tpl['priority'],
            first_glance_cues=tpl['first_glance_cues'],
            combat_steps=tpl['combat_steps'],
            valid_conditions=tpl['valid_conditions'],
            error_risks=tpl['error_risks='],
            transfer_to_unseen=tpl['transfer_to_unseen'],
        )
        out.append(
            {
                'id': f"{tpl['id']}.{i+1}",
                'subject': 'law',
                'topic': tpl['topic'],
                'question_type': 'knowledge',
                'unverified_law': True,
                'basis': tpl['basis'],
                'stem': tpl['stem'],
                'choices': choices,
                'correct': correct,
                'formula': '',
                'rationales': rationales,
                'tabs': tabs,
            }
        )
    return out
