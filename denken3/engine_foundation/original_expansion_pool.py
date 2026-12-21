"""Additive original calculation families (A & B) with independent verification and 2WAY.

Strictly additive for Route 1 (original-only 3-form natural mocks). Never alters
existing family registries, phase2a_dot.py, or opamp_noninv:iin HOLD.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from itertools import combinations
import json
import math
import random
import re

import sympy as sp

from . import power_second_b as psb
from .bank_corpus import max_similarity
from .bank_engineering import format_choice, parse_choice, too_close
from .explanation2way import validate_explanation2way
from .practical_working import T, Term
from .theory_bank import PAST_THRESHOLD, PEER_THRESHOLD, _format_learner_five
from .twoway_calculation import Lesson

PI = Term(sp.pi, "π")
RT3 = T(3).root()


def _hash(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _blind_numeric_check(stem, numbers_expected, expected_ans, target, choices):
    """Display-only blind verification: recover exact printed numbers from stem & verify unique choice."""
    found = re.findall(r"[0-9]+(?:\.[0-9]+)?", stem)
    expected_tokens = [str(x) for x in numbers_expected]
    # Verify all parameter tokens appear in order inside the visible stem.
    pos = 0
    for tok in expected_tokens:
        try:
            idx = found.index(tok, pos)
        except ValueError:
            raise ValueError("HOLD: visible stem missing parameter token") from None
        pos = idx + 1
    if len(choices) != 5 or {c["id"] for c in choices} != set("12345"):
        raise ValueError("HOLD: invalid choices shape")
    labels = [c["text"] for c in choices]
    if any(format_choice(parse_choice(t, target), target) != t for t in labels):
        raise ValueError("HOLD: malformed choice label")
    if any(too_close(x, y, target) for x, y in combinations(labels, 2)):
        raise ValueError("HOLD: ambiguous choice separation")
    winners = [c["id"] for c in choices if c["text"] == format_choice(expected_ans, target)]
    if len(winners) != 1:
        raise ValueError("HOLD: nonunique answer choice")
    return winners[0]


# ---------------------------------------------------------------------------
# 1. 2WAY wrappers for existing power_second_b (3 B families, incl. sparse #2)
# ---------------------------------------------------------------------------

PSB_SAMPLES = {
    "pw_b2_two_load_radial": (
        ("6.6", "2", "3", "40", "50"),
        ("6.6", "1.5", "2.5", "36", "48"),
        ("11", "3", "4", "75", "90"),
    ),
    "pw_b2_daily_reservoir": (
        ("8", "12", "18", "400000", "90", "82"),
        ("10", "15", "20", "500000", "110", "85"),
        ("6", "10", "16", "300000", "80", "80"),
    ),
    "pw_b2_extraction_balance": (
        ("40", "3300", "2800", "2300", "500", "23", "96"),
        ("50", "3350", "2850", "2350", "550", "28", "95"),
        ("60", "3400", "2900", "2400", "600", "34", "96"),
    ),
}


def _psb_2way(kind, part_index, raw, expected, answer_index):
    v = [T(x) for x in raw]
    target = psb.SPECS[kind].targets[part_index]
    if kind == "pw_b2_two_load_radial":
        e, r, s, u, w = v
        if part_index == 0:
            l = Lesson(
                "S―M―T の放射状3母線系統で、M点より下流の並列合成抵抗 Zm を求めてから S―M 間の分圧で中間点 M の線間電圧 Vm を出す点を確認する。",
                "下流枝 (s＋w) と負荷 u の並列合成抵抗 Zm ＝ u×(s＋w)÷(u＋s＋w) [Ω] を求め、Vm ＝ Vs × Zm÷(r＋Zm) [kV] を計算する。",
                "抵抗はすべて 1相あたりの Ω/相、電圧は線間実効値 kV のまま分圧比（無次元）を掛けるだけで Vm [kV] が求まる。",
                "平衡三相でリアクタンスを無視し、M・T の負荷が一定抵抗の星形負荷である場合。",
                "①送電端電圧 Vs をそのまま答えたり、末端 T の電圧と取り違えない。②線間電圧を √3 で割った相電圧や、逆に √3 倍した値を選ばない。③電圧降下 ΔV ＝ Vs − Vm だけで止めない。",
                "中間点 M から先を見ると、負荷 M（抵抗 u）と「線路 M―T と負荷 T の直列枝（s＋w）」が並列につながっているため、これらを等価抵抗 Zm にまとめると単純な直列分圧になる。",
            )
            zt = l.line("Zt", "M―T 線路と末端負荷 T の直列抵抗", s + w, "Ω", step_text="線路 M―T と末端負荷 T を直列加算し、下流枝抵抗 Zt [Ω] を求める。")
            zm = l.line("Zm", "中間点 M から見た下流並列合成抵抗", u * zt / (u + zt), "Ω", step_text="負荷 M と下流枝 Zt を並列合成し、等価抵抗 Zm [Ω] を求める。")
            vm = l.line("Vm", "中間点 M の線間実効電圧", e * zm / (r + zm), "kV", step_text="送電端電圧 [kV] に分圧比 Zm÷(r＋Zm) を掛け、中間点線間電圧 Vm [kV] を求める。")
            ex = l.finish(vm, 1000, expected, target)
        else:
            l = Lesson(
                "小問(a)の丸め前の中間点線間電圧 Vm を用い、末端負荷 T だけが消費する「三相合計電力 Pt」を求める点を確認する。",
                "末端負荷の線間電圧 Vt ＝ Vm × w÷(s＋w) [kV] を出し、星形抵抗負荷の三相電力 Pt ＝ Vt² ÷ w [MW]（×1000 で kW）を求める。",
                "(kV)² ÷ Ω ＝ MW となり、1 MW ＝ 1000 kW を掛けると kW 単位の負荷電力になる。",
                "平衡三相の星形純抵抗負荷で、相電圧 Vp ＝ Vt/√3 より 3×Vp²/w ＝ Vt²/w が成り立つ場合。",
                "①1相分の電力 Pt/3 で止めたり、線間電圧の式にさらに 3 倍を重ねない。②中間点負荷 M の電力や線路損を含めた電力と取り違えない。③下流線路 s の電圧降下を無視して Vm²/w にしない。",
                "中間点 M の電圧 Vm が線路 M―T（s）と末端負荷 T（w）に分圧されて Vt が決まり、平衡三相では線間電圧の2乗を1相抵抗で割るだけで3相合計消費電力が得られる。",
            )
            zt = l.line("Zt", "下流枝の直列抵抗 s＋w", s + w, "Ω", step_text="線路 M―T と末端負荷 T の直列抵抗 Zt [Ω] を求める。")
            zm = l.line("Zm", "M点から見た下流合成抵抗", u * zt / (u + zt), "Ω", step_text="負荷 M と Zt の並列合成抵抗 Zm [Ω] を求める。")
            vm = l.line("Vm", "未丸めの中間点線間電圧", e * zm / (r + zm), "kV", step_text="未丸めの分圧式から中間点線間電圧 Vm [kV] を求める。")
            vt = l.line("Vt", "末端負荷 T の線間実効電圧", vm * w / zt, "kV", step_text="Vm を s と w で分圧し、末端線間電圧 Vt [kV] を求める。")
            pmw = l.line("PtMW", "MW単位の末端負荷三相消費電力", vt.sq() / w, "MW", step_text="(kV)² ÷ Ω ＝ MW より Vt² ÷ w を計算し、末端負荷電力 PtMW [MW] を求める。")
            pkw = l.line("Pt", "kWに換算した末端負荷三相消費電力", pmw * T(1000), "kW", step_text="1 MW ＝ 1000 kW より kW 単位の末端負荷電力 Pt を求める。")
            ex = l.finish(pkw, 1000, expected, target)
    elif kind == "pw_b2_daily_reservoir":
        night, qn, qd, area, head, eta = v
        if part_index == 0:
            l = Lesson(
                "夜間は発電を停止しているため、夜間流入量 qn [m³/s] が夜間時間 [h] のあいだ全量調整池に貯留される点を確認する。",
                "夜間の貯留体積 V ＝ qn × 夜間時間 × 3600 [m³] を調整池の水面積 A [m²] で割り、水位上昇 ΔH [m] を求める。",
                "1 h ＝ 3600 s の換算を入れると (m³/s) × s ＝ m³、m³ ÷ m² ＝ m となる。",
                "水面積が一定で、放流・越流・蒸発を無視できる調整池の場合。",
                "①時間 [h] から秒 [s] への 3600 倍換算を落とさない。②昼間の時間や24時間全体、昼間の流入量 qd を誤って使わない。",
                "発電停止中に流れ込んだ水の体積を一定の池水面積で割ると、そのまま水位の上昇高さになる。",
            )
            vol = l.line("V", "夜間に貯留される水の体積", qn * night * T(3600), "m³", step_text="1 h ＝ 3600 s より、夜間流入量に夜間秒数を掛けて貯留体積 V [m³] を求める。")
            dh = l.line("ΔH", "夜間の水位上昇高さ", vol / area, "m", step_text="貯留体積 V [m³] を池の水面積 [m²] で割り、水位上昇 ΔH [m] を求める。")
            ex = l.finish(dh, 1, expected, target)
        else:
            l = Lesson(
                "昼間（24 − 夜間時間）に夜間の貯留分と昼間の流入量をすべて使い切るため、昼間使用流量 Q を出してから発電出力 P を求める点を確認する。",
                "昼間時間 td ＝ 24 − tn [h] として Q ＝ qd ＋ qn×(tn÷td) [m³/s] を求め、P ＝ 9.8 × Q × H × η [kW] を計算する。",
                "9.8 × Q[m³/s] × H[m] × η(小数) がそのまま kW（1000 kW 以上は MW 表示）になる。",
                "1日周期で水位を元に戻し、有効落差と総合効率が一定の場合。",
                "①夜間の貯留分または昼間の流入分を片方落とさない。②効率 η [%] の掛け忘れや、割ってしまう誤りに注意する。③昼間時間 td ではなく 24 h で割って日平均出力と取り違えない。",
                "夜間にためた水を昼間の運転時間 td で均等に放流する分と昼間の自然流入を合わせた流量 Q が、昼間一定出力の原動力になる。",
            )
            td = l.line("td", "昼間の発電運転時間", T(24) - night, "h", step_text="24時間から夜間時間を引き、昼間の運転時間 td [h] を求める。")
            q = l.line("Q", "昼間の一定使用流量", qd + qn * night / td, "m³/s", step_text="昼間流入量に夜間貯留分の時間換算流量を加え、昼間使用流量 Q [m³/s] を求める。")
            etaf = l.line("η", "小数に換算した総合効率", eta / T(100), "", step_text="総合効率 [%] を 100 で割り、小数効率 η に換算する。")
            pkw = l.line("P", "昼間の一定発電出力", T("9.8") * q * head * etaf, "kW", step_text="9.8 × Q × H × η により昼間の発電出力 P [kW]（1000 kW 以上は MW 表示）を求める。")
            ex = l.finish(pkw, 1000, expected, target)
    else:
        m, h0, h1, h2, hd, heat, eta = v
        if part_index == 0:
            l = Lesson(
                "抽気蒸気1 kg がドレンまで冷却される際に放出する熱量 (h1 − hd) [kJ/kg] と熱需要 [MW] から、主蒸気流量に対する抽気率 α を求める点を確認する。",
                "熱需要 Qth [kW]（＝MW×1000）を (h1 − hd) で割って抽気流量 me [kg/s] を出し、主蒸気流量 m で割って比 α ＝ me÷m を求める。",
                "1 MW ＝ 1000 kJ/s、kJ/s ÷ (kJ/kg) ＝ kg/s となり、kg/s ÷ kg/s で無次元の比 α が出る。",
                "放熱損失・漏れを無視し、抽気蒸気がドレン比エンタルピー hd まで冷却される場合。",
                "①百分率 [%] で答えず無次元の比で答える。②残留率 (1 − α) と抽気率 α を取り違えない。③分母にドレン比エンタルピー hd を引き忘れたり、排気点 h2 を使わない。",
                "抽気流量 me と1 kg あたりの放出熱 (h1 − hd) の積が需要家の熱需要に等しいため、me を主蒸気流量 m で割ると抽気率が求まる。",
            )
            dh = l.line("Δhe", "抽気1kgあたりの熱供給量", h1 - hd, "kJ/kg", step_text="抽気点とドレンの比エンタルピー差 Δhe ＝ h1 − hd [kJ/kg] を求める。")
            me = l.line("me", "熱需要を賄う抽気蒸気流量", heat * T(1000) / dh, "kg/s", step_text="熱需要 [MW]×1000 [kJ/s] を Δhe で割り、抽気流量 me [kg/s] を求める。")
            alpha = l.line("α", "主蒸気流量に対する抽気率（比）", me / m, "", step_text="抽気流量 me を主蒸気流量 m で割り、無次元の抽気率 α を求める。")
            ex = l.finish(alpha, 1, expected, target)
        else:
            l = Lesson(
                "高圧段には全主蒸気 m、低圧段には抽気後の残り (1 − α)m が流れる2段タービン仕事に発電機効率 η を掛けて発電端出力を求める点を確認する。",
                "高圧段仕事 Ph ＝ m(h0−h1)、低圧段仕事 Pl ＝ (1−α)m(h1−h2) [kW] を合計し、小数効率 η を掛けて Pg ＝ (Ph＋Pl)×η [kW] を出す。",
                "kg/s × kJ/kg ＝ kW なので、合計軸出力 [kW] に小数効率 η を掛けると発電端出力 [kW]（÷1000 で MW）になる。",
                "機械損失を無視し、高圧段と低圧段の軸仕事を同一の発電機へ伝達する場合。",
                "①抽気分も低圧段へ流して全量 m(h0−h2) にしたり、逆に高圧段から抽気分を引かない。②高圧段だけ・低圧段だけで止めない。③発電機効率 η の掛け忘れに注意する。",
                "全蒸気がまず高圧段で仕事をした後、熱供給へ抜き取られた残りの蒸気だけが低圧段で追加の仕事をするため、両段の和に発電機効率を掛けると発電端出力になる。",
            )
            dh = l.line("Δhe", "抽気1kgあたりの熱供給量", h1 - hd, "kJ/kg", step_text="抽気点とドレンの比エンタルピー差 Δhe [kJ/kg] を確認する。")
            alpha = l.line("α", "未丸めの抽気率", heat * T(1000) / (dh * m), "", step_text="未丸めの抽気率 α を求める。")
            ph = l.line("Ph", "高圧段のタービン軸出力", m * (h0 - h1), "kW", step_text="全主蒸気流量 m に高圧段の比エンタルピー落差 (h0 − h1) を掛け、Ph [kW] を求める。")
            pl = l.line("Pl", "低圧段のタービン軸出力", (T(1) - alpha) * m * (h1 - h2), "kW", step_text="残留流量 (1 − α)m に低圧段の落差 (h1 − h2) を掛け、Pl [kW] を求める。")
            etaf = l.line("η", "小数に換算した発電機効率", eta / T(100), "", step_text="発電機効率 [%] を 100 で割り、小数効率 η に換算する。")
            pg = l.line("Pg", "発電端の有効出力", (ph + pl) * etaf, "kW", step_text="(Ph ＋ Pl) に発電機効率 η を掛け、発電端出力 Pg [kW]（1000 kW 以上は MW 表示）を求める。")
            ex = l.finish(pg, 1000, expected, target)
    validate_explanation2way(ex, expected_kind="calculation", correct_index=answer_index)
    return ex


def generate_power_second_b_with_2way(kind, seed, corpus=()):
    """Generate one certified power_second_b group with validated 2WAY explanation."""
    rng = random.Random(int(_hash(["psb2way", kind, seed])[:16], 16))
    raw = rng.choice(PSB_SAMPLES[kind])
    spec = psb.SPECS[kind]
    p = tuple(sp.Rational(x) for x in raw)
    psb._guard(kind, p)
    svg = psb.figure(spec.headings, raw)
    ans, wrong, working = psb._author(kind, p)
    if any(sp.simplify(x - y) != 0 for x, y in zip(ans, psb._independent(kind, psb._read_table(svg, spec.headings)), strict=True)):
        raise ValueError("HOLD: visible equations disagree")
    cert = {}
    if kind.endswith("radial"):
        check, ev = psb.grid_certificate(raw)
        if not all(math.isclose(float(x), y, rel_tol=2e-9, abs_tol=1e-7) for x, y in zip(ans, check, strict=True)):
            raise ValueError("HOLD: network solve disagrees")
        cert = {"pandapower_NR_SuperLU": ev}
    parts = []
    for i, ask in enumerate(spec.asks):
        t = spec.targets[i]
        z = ans[i]
        stem = spec.common + "\n" + ask
        opts, ix, reasons, removed = _format_learner_five(z, list(wrong[i]), rng, t)
        if psb.solve_visible(stem, svg, opts) != opts[ix]["id"]:
            raise ValueError("HOLD: blind disagrees")
        past = max_similarity(stem, corpus) if corpus else 0.0
        if past >= PAST_THRESHOLD:
            raise ValueError("HOLD: past similarity")
        ex2 = _psb_2way(kind, i, raw, z, ix)
        sig = _hash([kind, i, raw, seed])
        parts.append(
            dict(
                id="b2p-" + sig[:24],
                kind=kind,
                target=spec.skills[i],
                unit_target=t,
                skill=spec.skills[i],
                domain=spec.domain,
                case_fingerprint=sig,
                points=5,
                stem=stem,
                choices=opts,
                answer_id=opts[ix]["id"],
                answer_index=ix,
                exact_answer=str(z),
                steps=["表から使う値と単位を確認する。", working[i], f"有効数字3桁では {format_choice(z, t)}。"],
                explanation2way=ex2,
                svg=svg,
                past_score=past,
                distractor_reasons=reasons,
                removed_distractors=removed,
                verification={"sympy_visible_exact": True, **cert},
                gates=dict(
                    independent="exact_simultaneous" + ("_and_pandapower_nr" if cert else ""),
                    rounded_five="five_separated_3sf",
                    past_similarity="below_threshold" if corpus else "not_applicable_offline",
                    peer_similarity="checked_in_assembly",
                    blind="exactly_one_displayed_choice",
                    svg="table_svg_generated",
                ),
                status="candidate",
                gates_passed=True,
            )
        )
    if max_similarity(parts[0]["stem"], (parts[1]["stem"],)) >= PEER_THRESHOLD:
        raise ValueError("HOLD: intra-B similarity")
    return dict(
        id="b2pow-" + _hash([kind, raw, seed])[:24],
        kind=kind,
        family=kind,
        domain=spec.domain,
        section="B",
        source_type="calculation",
        shared_stem=spec.common,
        dependency={"from": "a", "to": "b", "basis": "exact_unrounded", "verified": True},
        parts=parts,
    )


# ---------------------------------------------------------------------------
# 2. Spec-driven original A families (Power +22, Theory +6) & B pairs (Power +2, Theory +5)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AFamily:
    subject: str
    kind: str
    domain: str
    target: str
    samples: tuple[tuple[str, ...], ...]
    stem_tpl: str
    author_fn: object
    verify_fn: object
    lesson_fn: object


@dataclass(frozen=True)
class BPairFamily:
    subject: str
    kind: str
    domain: str
    targets: tuple[str, str]
    skills: tuple[str, str]
    samples: tuple[tuple[str, ...], ...]
    common_tpl: str
    asks: tuple[str, str]
    author_fn: object
    verify_fn: object
    dep_fn: object
    lesson_fn: object


def _make_a_specs():
    specs = []

    def add(subject, kind, domain, target, samples, stem_tpl, author_fn, verify_fn, lesson_fn):
        specs.append(AFamily(subject, kind, domain, target, samples, stem_tpl, author_fn, verify_fn, lesson_fn))

    # --- POWER A (+22 families across 6 domains) ---

    # hydro (+4)
    add(
        "power", "pwx_hydro_storage_power", "hydro", "p_w",
        (("180000", "80", "85", "4"), ("240000", "100", "82", "5"), ("360000", "75", "80", "6")),
        "有効貯水量 {0} m³ の調整池から、有効落差 {1} m・総合効率 {2} % の水力発電所で {3} 時間にわたり一定流量で全量放流して発電する。水の密度 1000 kg/m³、重力加速度 9.8 m/s² とするとき、この間の平均発電出力はいくらか。",
        lambda p: (
            sp.Rational(9800) * (p[0] / (p[3] * 3600)) * p[1] * (p[2] / 100),
            [
                ("効率を掛け忘れる", sp.Rational(9800) * (p[0] / (p[3] * 3600)) * p[1]),
                ("効率で割ってしまう", sp.Rational(9800) * (p[0] / (p[3] * 3600)) * p[1] / (p[2] / 100)),
                ("時間から秒への換算で 60 倍にする", sp.Rational(9800) * (p[0] / (p[3] * 60)) * p[1] * (p[2] / 100)),
                ("重力加速度 9.8 を落とす", sp.Rational(1000) * (p[0] / (p[3] * 3600)) * p[1] * (p[2] / 100)),
                ("放流時間を半分と誤認する", 2 * sp.Rational(9800) * (p[0] / (p[3] * 3600)) * p[1] * (p[2] / 100)),
            ],
        ),
        lambda p: sp.Rational(98, 10) * 1000 * p[0] * p[1] * p[2] / (100 * p[3] * 3600),
        lambda v: (
            Lesson(
                "有効貯水量 V [m³] を放流時間 t [h] で割って平均使用流量 Q [m³/s] を求め、水力出力式 P ＝ 9.8QHη [kW] へ代入する点を確認する。",
                "Q ＝ V ÷ (t × 3600) [m³/s] を求め、P ＝ 9.8 × Q × H × η [kW]（1000 kW 以上は MW 表示）を計算する。",
                "1 h ＝ 3600 s なので V[m³]÷(t×3600)[s] ＝ Q[m³/s]、9.8×Q×H×η がそのまま kW になる。",
                "有効落差 H と総合効率 η が放流時間中一定で、漏水・蒸発を無視できる場合。",
                "①時間 [h] を秒 [s] へ直す 3600 を 60 と混同しない。②効率 η を掛け忘れたり、逆に割らない。③9.8 の掛け忘れに注意する。",
                "ためた水の総体積を放流秒数で割れば毎秒の流量 Q が決まり、その流量と落差・効率から発電出力が定まる。",
            ),
            lambda l: (
                (q := l.line("Q", "放流中の平均使用流量", v[0] / (v[3] * T(3600)), "m³/s", step_text="1 h ＝ 3600 s より貯水量を放流秒数で割り、平均流量 Q [m³/s] を求める。")),
                (eta := l.line("η", "小数に換算した総合効率", v[2] / T(100), "", step_text="総合効率 [%] を 100 で割り、小数効率 η に直す。")),
                l.line("P", "平均発電出力", T("9.8") * q * v[1] * eta, "kW", step_text="9.8 × Q × H × η により平均発電出力 P [kW]（1000 kW 以上は MW 表示）を求める。"),
            )[-1],
            1000,
        ),
    )

    add(
        "power", "pwx_hydro_generator_eff", "hydro", "pf",
        (("15", "60", "88", "7200"), ("20", "50", "85", "7800"), ("12", "80", "90", "8000")),
        "使用流量 {0} m³/s、有効落差 {1} m、水車効率 {2} % の水力発電所で、発電機出力が {3} kW であった。水の密度 1000 kg/m³、重力加速度 9.8 m/s² とするとき、発電機効率（小数）はいくらか。",
        lambda p: (
            p[3] / (sp.Rational(98, 10) * p[0] * p[1] * (p[2] / 100)),
            [
                ("水車効率を無視して総合効率を答える", p[3] / (sp.Rational(98, 10) * p[0] * p[1])),
                ("分子と分母を逆にする", (sp.Rational(98, 10) * p[0] * p[1] * (p[2] / 100)) / p[3]),
                ("水車効率を二重に割る", p[3] / (sp.Rational(98, 10) * p[0] * p[1] * (p[2] / 100) ** 2)),
                ("損失割合 1−ηg を答える", 1 - p[3] / (sp.Rational(98, 10) * p[0] * p[1] * (p[2] / 100))),
                ("水車効率を掛けてしまう", (p[3] / (sp.Rational(98, 10) * p[0] * p[1])) * (p[2] / 100)),
                ("総合損失割合 1−η を答える", 1 - p[3] / (sp.Rational(98, 10) * p[0] * p[1])),
            ],
        ),
        lambda p: (p[3] * 1000) / (1000 * sp.Rational(98, 10) * p[0] * p[1] * p[2] / 100),
        lambda v: (
            Lesson(
                "総合効率ではなく「発電機効率 ηg（小数）」が問われているため、先に水車軸出力 Pt を求めてから Pg ÷ Pt を計算する点を確認する。",
                "水車軸出力 Pt ＝ 9.8 × Q × H × ηt [kW] を求め、発電機出力 Pg [kW] を Pt で割って ηg ＝ Pg ÷ Pt を出す。",
                "分子・分母とも kW でそろうため、比 ηg は無次元の小数（0 ＜ ηg ≦ 1）になる。",
                "定常運転で水車軸出力がそのまま発電機へ伝わる場合。",
                "①水車効率 ηt を掛けずに総合効率 Pg÷(9.8QH) を答えない。②分母・分子を逆にして 1 を超える値にしない。③損失率 (1 − ηg) と取り違えない。",
                "水の動力に水車効率を掛けたものが水車軸出力 Pt であり、発電機出力 Pg がその何割を占めるかが発電機効率 ηg になる。",
            ),
            lambda l: (
                (et := l.line("ηt", "小数に換算した水車効率", v[2] / T(100), "", step_text="水車効率 [%] を 100 で割り、小数効率 ηt に直す。")),
                (pt := l.line("Pt", "水車軸出力", T("9.8") * v[0] * v[1] * et, "kW", step_text="9.8 × Q × H × ηt により水車軸出力 Pt [kW] を求める。")),
                l.line("ηg", "小数で表した発電機効率", v[3] / pt, "", step_text="発電機出力 [kW] を水車軸出力 Pt [kW] で割り、発電機効率 ηg を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "power", "pwx_hydro_effective_head", "hydro", "length_m",
        (("12", "18", "82"), ("16", "22", "85"), ("9.5", "15", "80")),
        "発電出力 {0} MW、使用流量 {1} m³/s、総合効率 {2} % の水力発電所がある。水の密度 1000 kg/m³、重力加速度 9.8 m/s² とするとき、必要な有効落差 H はいくらか。",
        lambda p: (
            (p[0] * 1000) / (sp.Rational(98, 10) * p[1] * (p[2] / 100)),
            [
                ("効率で割らずに掛けてしまう", (p[0] * 1000) * (p[2] / 100) / (sp.Rational(98, 10) * p[1])),
                ("効率を無視して計算", (p[0] * 1000) / (sp.Rational(98, 10) * p[1])),
                ("MW を kW に換算し忘れる", p[0] / (sp.Rational(98, 10) * p[1] * (p[2] / 100))),
                ("重力加速度 9.8 を忘れる", (p[0] * 1000) / (p[1] * (p[2] / 100))),
                ("有効落差を半分と誤認する", (p[0] * 500) / (sp.Rational(98, 10) * p[1] * (p[2] / 100))),
            ],
        ),
        lambda p: (p[0] * 10**6) / (1000 * sp.Rational(98, 10) * p[1] * p[2] / 100),
        lambda v: (
            Lesson(
                "発電出力 P [MW]・流量 Q [m³/s]・総合効率 η [%] から有効落差 H [m] を逆算する問題であることを確認する。",
                "P [MW] を 1000 倍して kW に直し、H ＝ PkW ÷ (9.8 × Q × η) [m] を計算する。",
                "PkW ＝ 9.8 × Q × H × η の式なので、MW を必ず kW（×1000）へ換算すれば H が m 単位で求まる。",
                "水の密度 1000 kg/m³、重力加速度 9.8 m/s² で定常運転する場合。",
                "①MW を kW に換算し忘れて 1/1000 倍にしない。②効率 η を分母に入れず分子に掛けたり無視したりしない。③9.8 の割り忘れに注意する。",
                "出力式 P ＝ 9.8QHη を有効落差 H について解くと、必要な落差は出力に比例し流量と効率に反比例する。",
            ),
            lambda l: (
                (pkw := l.line("PkW", "kWに換算した発電出力", v[0] * T(1000), "kW", step_text="1 MW ＝ 1000 kW より発電出力を kW 単位の PkW に換算する。")),
                (eta := l.line("η", "小数に換算した総合効率", v[2] / T(100), "", step_text="総合効率 [%] を 100 で割り、小数効率 η に直す。")),
                l.line("H", "必要な有効落差", pkw / (T("9.8") * v[1] * eta), "m", step_text="PkW を 9.8 × Q × η で割り、有効落差 H [m] を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "power", "pwx_hydro_pumped_cycle", "hydro", "p_w",
        (("120", "84", "86"), ("150", "82", "85"), ("90", "80", "85")),
        "揚水発電所で、揚水時に一定入力 {0} MW で運転し、同じ水量・同じ運転時間で発電運転を行う。揚水総合効率を {1} %、発電総合効率を {2} %、揚程差の比を 1 と近似するとき、発電時の一定出力はいくらか。",
        lambda p: (
            p[0] * 10**6 * (p[1] / 100) * (p[2] / 100),
            [
                ("揚水効率のみ適用する", p[0] * 10**6 * (p[1] / 100)),
                ("両効率の積で割ってしまう", p[0] * 10**6 / ((p[1] / 100) * (p[2] / 100))),
                ("効率損失を無視して揚水入力そのままを選ぶ", p[0] * 10**6),
                ("総合損失分 1−ηpηg を掛けてしまう", p[0] * 10**6 * (1 - (p[1] / 100) * (p[2] / 100))),
                ("発電出力を半分に誤認する", p[0] * 10**6 * (p[1] / 100) * (p[2] / 100) / 2),
                ("発電効率で割ってしまう", p[0] * 10**6 / (p[2] / 100)),
            ],
        ),
        lambda p: p[0] * 10**6 * p[1] * p[2] / 10000,
        lambda v: (
            Lesson(
                "揚水から発電まで1サイクルを通した揚水発電総合効率 η ＝ ηp × ηg を用いて発電時出力を求める点を確認する。",
                "揚水効率 ηp と発電効率 ηg を小数にして掛け合わせ、揚水入力 Pp [MW] に掛けて発電出力 Pg ＝ Pp × ηp × ηg [MW] を出す。",
                "効率の積 ηc は無次元なので、Pp [MW] に掛けるとそのまま発電出力 Pg [MW] になる。",
                "揚水時と発電時で水量・運転時間が等しく、揚程差の比を 1 とみなせる場合。",
                "①揚水効率と発電効率の片方だけ掛けたり、平均値を使わない（直列変換なので必ず積 ηp×ηg）。②効率の積で割って入力より大きな出力にしない。",
                "揚水時の電気エネルギーは ηp 倍の位置エネルギーとして蓄えられ、発電時にさらに ηg 倍が電気に戻るため、総合回収率は積 ηp×ηg になる。",
            ),
            lambda l: (
                (ep := l.line("ηp", "小数に換算した揚水効率", v[1] / T(100), "", step_text="揚水効率 [%] を 100 で割り、小数 ηp に直す。")),
                (eg := l.line("ηg", "小数に換算した発電効率", v[2] / T(100), "", step_text="発電効率 [%] を 100 で割り、小数 ηg に直す。")),
                (ec := l.line("ηc", "揚水発電の総合効率", ep * eg, "", step_text="ηp と ηg を掛け、総合効率 ηc を求める。")),
                l.line("Pg", "発電時の一定出力", v[0] * ec, "MW", step_text="揚水入力 [MW] に総合効率 ηc を掛け、発電出力 Pg [MW] を求める。"),
            )[-1],
            10**6,
        ),
    )

    # thermal (+5)
    add(
        "power", "pwx_thermal_net_efficiency", "thermal", "pf",
        (("44", "5"), ("42", "6"), ("48", "4")),
        "汽力発電所の発電端熱効率が {0} %、所内電力率が {1} % である。この発電所の送電端熱効率（小数）はいくらか。",
        lambda p: (
            (p[0] / 100) * (1 - p[1] / 100),
            [
                ("所内電力率をそのまま引き算する", (p[0] - p[1]) / 100),
                ("所内電力率を足してしまう", (p[0] / 100) * (1 + p[1] / 100)),
                ("所内消費分だけを答える", (p[0] / 100) * (p[1] / 100)),
                ("発電端熱効率をそのまま選ぶ", p[0] / 100),
                ("所内電力率を2重に差し引く", (p[0] / 100) * (1 - p[1] / 100) ** 2),
                ("送電端効率を半分と誤認する", (p[0] / 200) * (1 - p[1] / 100)),
            ],
        ),
        lambda p: sp.Rational(p[0], 100) * (1 - sp.Rational(p[1], 100)),
        lambda v: (
            Lesson(
                "発電端熱効率 ηg [%] と所内電力率 L [%] から、小数の「送電端熱効率 ηs」を求める点を確認する。",
                "ηg と L を小数に直し、送電端に残る割合 (1 − L) を ηg に掛けて ηs ＝ ηg × (1 − L) を求める。",
                "いずれも無次元の比なので、小数にそろえて掛けるだけで送電端熱効率（小数）が求まる。",
                "所内電力率が発電端出力に対する割合として定義されている場合。",
                "①ηg − L と単純に引き算しない（L は燃料熱基準ではなく発電端出力基準なので必ず ηg×(1−L)）。②所内消費分 ηg×L や発電端効率 ηg をそのまま選ばない。",
                "燃料熱のうち ηg が発電機端で電気になり、さらにそのうちの (1 − L) 倍だけが所内消費を除いて系統へ送り出される。",
            ),
            lambda l: (
                (eg := l.line("ηg", "小数に換算した発電端熱効率", v[0] / T(100), "", step_text="発電端熱効率 [%] を 100 で割り、小数 ηg に直す。")),
                (ks := l.line("ks", "送電端に残る割合 1−L", T(1) - v[1] / T(100), "", step_text="所内電力率 [%] を小数にして 1 から引き、送電割合 ks を求める。")),
                l.line("ηs", "小数で表した送電端熱効率", eg * ks, "", step_text="ηg に ks を掛け、送電端熱効率 ηs を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "power", "pwx_thermal_boiler_heat", "thermal", "p_w",
        (("25", "28", "88"), ("30", "26", "90"), ("20", "30", "86")),
        "火力発電所のボイラに毎秒 {0} kg/s の割合で低位発熱量 {1} MJ/kg の燃料を供給する。ボイラ効率が {2} % のとき、蒸気が毎秒吸収する熱量（熱出力）はいくらか。",
        lambda p: (
            p[0] * p[1] * 10**6 * (p[2] / 100),
            [
                ("ボイラ効率を掛け忘れる", p[0] * p[1] * 10**6),
                ("ボイラ効率で割ってしまう", p[0] * p[1] * 10**6 / (p[2] / 100)),
                ("ボイラ排熱損失 (1−ηb) を答える", p[0] * p[1] * 10**6 * (1 - p[2] / 100)),
                ("毎分と誤認して 60 で割る", p[0] * p[1] * 10**6 * (p[2] / 100) / 60),
                ("ボイラ効率を二重に掛けてしまう", p[0] * p[1] * 10**6 * (p[2] / 100) ** 2),
                ("吸収熱出力を半分と誤認する", p[0] * p[1] * 10**6 * (p[2] / 100) / 2),
            ],
        ),
        lambda p: p[0] * p[1] * p[2] * 10**4,
        lambda v: (
            Lesson(
                "燃料の毎秒投入熱量 Q ＝ B × Hu [MW] にボイラ効率 ηb を掛け、蒸気が吸収する熱出力 Qs [MW] を求める点を確認する。",
                "Q ＝ B × Hu [MW] を求め、小数に直したボイラ効率 ηb を掛けて Qs ＝ Q × ηb [MW] を出す。",
                "kg/s × MJ/kg ＝ MJ/s ＝ MW なので、そのまま MW 単位で計算できる。",
                "定常運転で低位発熱量基準のボイラ効率を用いる場合。",
                "①ボイラ効率を掛け忘れて投入熱量 Q を選んだり、逆に割らない。②排熱損失 (1 − ηb)Q を答えない。③毎秒を毎分と読み違えて 60 で割らない。",
                "毎秒ボイラへ投入される燃料エネルギー Q のうち、ボイラ効率 ηb の割合だけが蒸気の加熱エネルギー Qs として吸収される。",
            ),
            lambda l: (
                (q := l.line("Q", "毎秒の燃料投入熱量", v[0] * v[1], "MW", step_text="kg/s × MJ/kg ＝ MW より燃料流量と発熱量を掛け、投入熱量 Q [MW] を求める。")),
                (eb := l.line("ηb", "小数に換算したボイラ効率", v[2] / T(100), "", step_text="ボイラ効率 [%] を 100 で割り、小数 ηb に直す。")),
                l.line("Qs", "蒸気が毎秒吸収する熱出力", q * eb, "MW", step_text="投入熱量 Q [MW] にボイラ効率 ηb を掛け、吸収熱出力 Qs [MW] を求める。"),
            )[-1],
            10**6,
        ),
    )

    add(
        "power", "pwx_thermal_turbine_input", "thermal", "p_w",
        (("360", "45", "90"), ("420", "42", "88"), ("300", "40", "85")),
        "発電端出力 {0} MW、発電端熱効率 {1} %、ボイラ効率 {2} % の汽力発電所がある。この運転状態でボイラからタービンへ毎秒供給される蒸気熱入力 Qt はいくらか。",
        lambda p: (
            (p[0] * 10**6 / (p[1] / 100)) * (p[2] / 100),
            [
                ("ボイラ効率を掛けず燃料投入熱量を答える", p[0] * 10**6 / (p[1] / 100)),
                ("ボイラ効率を逆に割ってしまう", p[0] * 10**6 / ((p[1] / 100) * (p[2] / 100))),
                ("発電端熱効率を掛けてしまう", p[0] * 10**6 * (p[1] / 100) * (p[2] / 100)),
                ("発電端出力をそのまま選ぶ", p[0] * 10**6),
                ("ボイラ排熱損失分を答える", (p[0] * 10**6 / (p[1] / 100)) * (1 - p[2] / 100)),
                ("発電端効率だけ掛けてしまう", p[0] * 10**6 * (p[1] / 100)),
            ],
        ),
        lambda p: p[0] * 10**6 * p[2] / p[1],
        lambda v: (
            Lesson(
                "燃料投入熱量 Qf ＝ P ÷ ηg にボイラ効率 ηb を掛けると、タービンへ入る蒸気熱入力 Qt ＝ Qf × ηb が求まる点を確認する。",
                "燃料投入熱量 Qf ＝ P ÷ ηg [MW] を求め、ボイラ効率 ηb を掛けて Qt ＝ Qf × ηb [MW] を計算する。",
                "効率はすべて小数（無次元）なので、P [MW] からそのまま MW 単位で Qt が求まる。",
                "発電端熱効率 ηg ＝ ηb × ηt × ηgen で、ボイラ出力が全量タービンへ入る場合。",
                "①ボイラ効率 ηb を掛けずに燃料投入熱量 Qf をそのまま選ばない。②ηb で割って Qf より大きくしない。③ηg を掛け算と取り違えない。",
                "発電出力 P を発電端効率 ηg で割ると元の燃料熱 Qf が分かり、そのうちボイラで蒸気へ移る割合 ηb を掛けるとタービン入口熱入力 Qt が求まる。",
            ),
            lambda l: (
                (eg := l.line("ηg", "小数に換算した発電端熱効率", v[1] / T(100), "", step_text="発電端熱効率 [%] を 100 で割り、小数 ηg に直す。")),
                (qf := l.line("Qf", "毎秒の燃料投入熱量", v[0] / eg, "MW", step_text="発電端出力 [MW] を ηg で割り、燃料投入熱量 Qf [MW] を求める。")),
                (eb := l.line("ηb", "小数に換算したボイラ効率", v[2] / T(100), "", step_text="ボイラ効率 [%] を 100 で割り、小数 ηb に直す。")),
                l.line("Qt", "タービンへ供給される蒸気熱入力", qf * eb, "MW", step_text="燃料投入熱量 Qf [MW] にボイラ効率 ηb を掛け、タービン熱入力 Qt [MW] を求める。"),
            )[-1],
            10**6,
        ),
    )

    add(
        "power", "pwx_thermal_aux_ratio", "thermal", "pf",
        (("500", "472"), ("400", "376"), ("600", "570")),
        "ある火力発電所で発電端出力が {0} MW、送電端出力が {1} MW であった。この発電所の所内電力率（小数）はいくらか。",
        lambda p: (
            (p[0] - p[1]) / p[0],
            [
                ("送電端出力を分母にしてしまう", (p[0] - p[1]) / p[1]),
                ("送電割合 Ps/Pg を答える", p[1] / p[0]),
                ("逆比 Pg/Ps を答える", p[0] / p[1]),
                ("所内電力率を2倍にしてしまう", 2 * (p[0] - p[1]) / p[0]),
            ],
        ),
        lambda p: (p[0] - p[1]) / p[0],
        lambda v: (
            Lesson(
                "所内電力率は「所内消費電力 Paux ＝ Pg − Ps を発電端出力 Pg で割った比」で定義される点を確認する。",
                "所内電力 Paux ＝ Pg − Ps [MW] を求め、発電端出力 Pg [MW] で割って所内電力率 r ＝ Paux ÷ Pg を出す。",
                "MW ÷ MW なので単位が消え、無次元の小数（0 ＜ r ＜ 1）になる。",
                "定常運転で発電端出力と送電端出力の差がすべて所内電力である場合。",
                "①分母を送電端出力 Ps にしてしまわない（定義は必ず発電端出力 Pg 基準）。②送電割合 Ps÷Pg をそのまま選ばない。",
                "発電機端で生まれた電力 Pg のうち、系統へ出ずに所内補機で消費された分 Paux ＝ Pg − Ps が占める割合が所内電力率である。",
            ),
            lambda l: (
                (paux := l.line("Paux", "所内消費電力 Pg−Ps", v[0] - v[1], "MW", step_text="発電端出力から送電端出力を引き、所内電力 Paux [MW] を求める。")),
                l.line("r", "小数で表した所内電力率", paux / v[0], "", step_text="所内電力 Paux [MW] を発電端出力 [MW] で割り、所内電力率 r を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "power", "pwx_thermal_carnot_eff", "thermal", "pf",
        (("527", "27"), ("627", "27"), ("427", "77")),
        "高熱源温度 {0} ℃、低熱源温度 {1} ℃ の間で動作する理想カルノーサイクルがある。絶対温度への換算を T [K] ＝ t [℃] ＋ 273 とするとき、理論熱効率（小数）はいくらか。",
        lambda p: (
            1 - (p[1] + 273) / (p[0] + 273),
            [
                ("摂氏温度のまま 1−t2/t1 を計算する", 1 - p[1] / p[0]),
                ("絶対温度比 T2/T1 をそのまま答える", (p[1] + 273) / (p[0] + 273)),
                ("分母に低熱源温度 T2 を使う", (p[0] - p[1]) / (p[1] + 273)),
                ("分母に T1+T2 を使ってしまう", (p[0] - p[1]) / (p[0] + p[1] + 546)),
                ("273 を足さず (t1−t2)/(t1+t2) とする", (p[0] - p[1]) / (p[0] + p[1])),
                ("符号を誤り 1＋T2/T1 とする", 1 + (p[1] + 273) / (p[0] + 273)),
            ],
        ),
        lambda p: (p[0] - p[1]) / (p[0] + 273),
        lambda v: (
            Lesson(
                "カルノーサイクルの理論熱効率は摂氏 [℃] ではなく絶対温度 [K]（＋273）を用いて η ＝ 1 − T2/T1 で求める点を確認する。",
                "T1 ＝ t1 ＋ 273 [K]、T2 ＝ t2 ＋ 273 [K] に換算し、η ＝ (T1 − T2) ÷ T1 を計算する。",
                "K ÷ K で単位が消え、理論熱効率 η は無次元の小数（0 ＜ η ＜ 1）になる。",
                "可逆カルノーサイクルで T [K] ＝ t [℃] ＋ 273 とする場合。",
                "①摂氏温度のまま 1 − t2/t1 を計算しない（必ず絶対温度 K に直す）。②排熱比 T2/T1 をそのまま効率として選ばない。③分母を T2 にしない。",
                "絶対温度 T1 で受け取った熱のうち T2/T1 の割合は低熱源へ捨てざるを得ないため、仕事に変えられる上限割合は 1 − T2/T1 となる。",
            ),
            lambda l: (
                (t1 := l.line("T1", "絶対温度に換算した高熱源温度", v[0] + T(273), "K", step_text="高熱源温度 [℃] に 273 を足し、絶対温度 T1 [K] に換算する。")),
                (t2 := l.line("T2", "絶対温度に換算した低熱源温度", v[1] + T(273), "K", step_text="低熱源温度 [℃] に 273 を足し、絶対温度 T2 [K] に換算する。")),
                l.line("ηc", "カルノーサイクルの理論熱効率", (t1 - t2) / t1, "", step_text="(T1 − T2) ÷ T1 により理論熱効率 ηc を求める。"),
            )[-1],
            1,
        ),
    )

    # substation (+3)
    add(
        "power", "pwx_sub_open_delta_va", "substation", "s_va",
        (("100",), ("150",), ("200",), ("75",)),
        "定格容量 {0} kVA の同一の単相変圧器 2 台を V―V 結線（開放デルタ結線）にして平衡三相負荷へ給電する。この V―V 結線変圧器バンクの最大出力（皮相電力）はいくらか。",
        lambda p: (
            sp.sqrt(3) * p[0] * 1000,
            [
                ("2台分の単純和 2×S1 とする", 2 * p[0] * 1000),
                ("Δ―Δ 結線の3台分 3×S1 とする", 3 * p[0] * 1000),
                ("1台分 S1 をそのまま選ぶ", p[0] * 1000),
                ("利用率 0.866 を逆に掛けて S1×√3/2 とする", sp.sqrt(3) / 2 * p[0] * 1000),
            ],
        ),
        lambda p: sp.sqrt(3) * p[0] * 1000,
        lambda v: (
            Lesson(
                "同一単相変圧器2台の V―V 結線では、最大出力が単純合計 2S1 ではなく √3 × S1 になる点を確認する。",
                "単相1台の定格容量 S1 [kVA] に √3 を掛けて最大三相出力 Sv ＝ √3 × S1 [kVA] を求める。",
                "無次元の係数 √3 を掛けるだけなので、単位は kVA のまま求まる。",
                "同一仕様の単相変圧器2台を V―V 結線し、平衡三相負荷へ定格電流まで給電する場合。",
                "①2台の単純合計 2S1 としない（巻線電流と電圧の30°位相差により利用率が √3/2 ≈ 86.6% になるため出力は √3 S1）。②Δ―Δ 3台分の 3S1 や 1台分 S1 と取り違えない。",
                "V―V 結線では各変圧器に線間電圧と線電流が流れるため、1台の定格容量 S1 ＝ VL×IL に対し三相出力は √3 VL IL ＝ √3 S1 となる。",
            ),
            lambda l: (
                (s2 := l.line("S2", "2台分の定格容量単純和", T(2) * v[0], "kVA", step_text="参考として単相変圧器2台の定格容量単純和 S2 ＝ 2×S1 [kVA] を確認する。")),
                l.line("Sv", "V―V結線の最大三相出力", s2 * RT3 / T(2), "kVA", step_text="利用率 √3/2 を掛けて V―V 結線の最大出力 Sv ＝ √3 × S1 [kVA] を求める。"),
            )[-1],
            1000,
        ),
    )

    add(
        "power", "pwx_sub_eff_at_load", "substation", "pf",
        (("100", "0.8", "3.0", "12.0", "50"), ("200", "0.8", "6.0", "24.0", "60"), ("150", "0.8", "4.5", "18.0", "50")),
        "定格容量 {0} kVA、力率 {1}（遅れ）、無負荷損 {2} kW、定格負荷損 {3} kW の変圧器を、負荷率 {4} % で運転している。このときの変圧器効率（小数）はいくらか。",
        lambda p: (
            ((p[4] / 100) * p[0] * p[1]) / ((p[4] / 100) * p[0] * p[1] + p[2] + (p[4] / 100) ** 2 * p[3]),
            [
                ("負荷損に負荷率の2乗でなく1乗を掛ける", ((p[4] / 100) * p[0] * p[1]) / ((p[4] / 100) * p[0] * p[1] + p[2] + (p[4] / 100) * p[3])),
                ("定格負荷損をそのまま足す", ((p[4] / 100) * p[0] * p[1]) / ((p[4] / 100) * p[0] * p[1] + p[2] + p[3])),
                ("負荷率×力率をそのまま効率と誤認する", (p[4] / 100) * p[1]),
                ("損失割合 (1−η) を答える", 1 - ((p[4] / 100) * p[0] * p[1]) / ((p[4] / 100) * p[0] * p[1] + p[2] + (p[4] / 100) ** 2 * p[3])),
                ("全損失を2倍に過大計上する", ((p[4] / 100) * p[0] * p[1]) / ((p[4] / 100) * p[0] * p[1] + 2 * (p[2] + (p[4] / 100) ** 2 * p[3]))),
                ("力率を掛け忘れる", ((p[4] / 100) * p[0]) / ((p[4] / 100) * p[0] + p[2] + (p[4] / 100) ** 2 * p[3])),
            ],
        ),
        lambda p: ((p[4] / 100) * p[0] * p[1]) / ((p[4] / 100) * p[0] * p[1] + p[2] + (p[4] / 100) ** 2 * p[3]),
        lambda v: (
            Lesson(
                "負荷率 m のとき、出力は m×S×cosφ、負荷損は m²×Pc、無負荷損 Pi は一定であることを確認する。",
                "m ＝ 負荷率÷100 として出力 Po ＝ m×S×cosφ [kW] と負荷損 Pcm ＝ m²×Pc [kW] を求め、η ＝ Po ÷ (Po ＋ Pi ＋ Pcm) を計算する。",
                "kVA × 力率 ＝ kW なので分子・分母がすべて kW でそろい、効率 η は無次元の小数になる。",
                "定格電圧・一定力率で運転し、無負荷損が一定・負荷損が負荷率の2乗に比例する場合。",
                "①負荷損に負荷率の2乗（m²）ではなく1乗や定格値そのままを使わない。②無負荷損 Pi にも m² を掛けない。③力率 cosφ の掛け忘れに注意する。",
                "有効出力は電流に比例（m倍）するが、巻線の銅損は電流の2乗に比例（m²倍）し、鉄損 Pi は負荷によらず一定のため、η ＝ Po÷(Po＋Pi＋m²Pc) で表される。",
            ),
            lambda l: (
                (m := l.line("m", "小数に換算した負荷率", v[4] / T(100), "", step_text="負荷率 [%] を 100 で割り、小数 m に直す。")),
                (po := l.line("Po", "この負荷率での有効出力", m * v[0] * v[1], "kW", step_text="m × 定格容量 × 力率により有効出力 Po [kW] を求める。")),
                (pcm := l.line("Pcm", "この負荷率での負荷損", m.sq() * v[3], "kW", step_text="定格負荷損に負荷率の2乗 m² を掛け、負荷損 Pcm [kW] を求める。")),
                (pin := l.line("Pin", "出力と損失の合計入力", po + v[2] + pcm, "kW", step_text="出力 Po に無負荷損と負荷損 Pcm を足し、入力 Pin [kW] を求める。")),
                l.line("η", "変圧器効率（小数）", po / pin, "", step_text="有効出力 Po を入力 Pin で割り、効率 η を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "power", "pwx_sub_impedance_ohm", "substation", "z_ohm",
        (("20", "66", "10"), ("30", "77", "12"), ("15", "33", "8")),
        "定格容量 {0} MVA、定格二次線間電圧 {1} kV、百分率インピーダンス {2} % の三相変圧器がある。二次側に換算した1相あたりのインピーダンス大きさ Z [Ω] はいくらか。",
        lambda p: (
            (p[2] / 100) * (p[1] ** 2) / p[0],
            [
                ("100 で割り忘れる", p[2] * (p[1] ** 2) / p[0]),
                ("電圧を2乗し忘れる", (p[2] / 100) * p[1] / p[0]),
                ("√3 で割ってしまう", (p[2] / 100) * (p[1] ** 2) / (p[0] * sp.sqrt(3))),
                ("3 で割ってしまう", (p[2] / 100) * (p[1] ** 2) / (3 * p[0])),
                ("さらに半分にしてしまう", (p[2] / 200) * (p[1] ** 2) / p[0]),
            ],
        ),
        lambda p: (p[2] / 100) * (p[1] * 1000) ** 2 / (p[0] * 10**6),
        lambda v: (
            Lesson(
                "三相変圧器の定格容量 Sn [MVA]・定格線間電圧 Vn [kV]・%Z [%] から、1相あたりの実インピーダンス Z [Ω] を換算する点を確認する。",
                "基準インピーダンス Zb ＝ Vn² ÷ Sn [Ω] を求め、小数に直した %Z÷100 を掛けて Z ＝ (%Z÷100) × Zb [Ω] を出す。",
                "(kV)² ÷ MVA ＝ 10⁶ ÷ 10⁶ ＝ Ω と10⁶同士が打ち消し合うため、そのまま Ω 単位になる。",
                "三相平衡の定格線間電圧 Vn と三相定格容量 Sn を用いる場合（√3 や 3 の追加係数は不要）。",
                "①%Z を 100 で割り忘れて100倍にしない。②線間電圧を2乗し忘れない。③三相だからと誤って 3 や √3 で割らない（相電圧基準 (Vn/√3)²÷(Sn/3) ＝ Vn²÷Sn で一致する）。",
                "1相の相電圧 Vn/√3 と1相容量 Sn/3 で計算しても (Vn/√3)²÷(Sn/3) ＝ Vn²÷Sn となり、線間電圧の2乗を三相容量で割った基準インピーダンスに %Z/100 を掛ければ実 Ω が出る。",
            ),
            lambda l: (
                (zb := l.line("Zb", "定格基準インピーダンス Vn²÷Sn", v[1].sq() / v[0], "Ω", step_text="(kV)² ÷ MVA ＝ Ω より基準インピーダンス Zb [Ω] を求める。")),
                (zpu := l.line("zpu", "単位法インピーダンス %Z÷100", v[2] / T(100), "", step_text="%Z を 100 で割り、単位法インピーダンス zpu に直す。")),
                l.line("Z", "二次側換算1相インピーダンス", zb * zpu, "Ω", step_text="基準インピーダンス Zb に zpu を掛け、実インピーダンス Z [Ω] を求める。"),
            )[-1],
            1,
        ),
    )

    # transmission (+6)
    add(
        "power", "pwx_tx_sag_length", "transmission", "length_m",
        (("200", "16", "20"), ("240", "15", "18"), ("300", "12", "24")),
        "径間 {0} m の水平な架空送電線で、電線1 m あたりの荷重が {1} N/m、水平張力が {2} kN である。この送電線のたるみ D はいくらか。",
        lambda p: (
            p[1] * p[0] ** 2 / (8 * p[2] * 1000),
            [
                ("係数 8 を 4 に取り違える", p[1] * p[0] ** 2 / (4 * p[2] * 1000)),
                ("係数 8 を 2 に取り違える", p[1] * p[0] ** 2 / (2 * p[2] * 1000)),
                ("径間 S を2乗し忘れる", p[1] * p[0] / (8 * p[2] * 1000)),
                ("水平張力 kN を N に換算し忘れる", p[1] * p[0] ** 2 / (8 * p[2])),
                ("係数 8 を掛け忘れる", p[1] * p[0] ** 2 / (p[2] * 1000)),
            ],
        ),
        lambda p: (p[1] * p[0] ** 2) / (8 * p[2] * 1000),
        lambda v: (
            Lesson(
                "径間 S [m]・電線単位荷重 w [N/m]・水平張力 T [kN] から、架空送電線のたるみ公式 D ＝ wS²÷(8T) を適用する点を確認する。",
                "水平張力 T [kN] を 1000 倍して N にそろえ、D ＝ w × S² ÷ (8 × T) [m] を計算する。",
                "(N/m) × m² ÷ N ＝ m となるため、T を必ず kN→N（×1000）へ換算すれば D が m で求まる。",
                "支持点高さが等しい水平径間で、放物線近似のたるみ公式 D ＝ wS²/(8T) を用いる場合。",
                "①水平張力 kN を N に換算し忘れて1000倍ズレさせない。②分母の係数 8 を 2 や 4 と取り違えない。③径間 S の2乗忘れに注意する。",
                "径間中央では電線半分の重さ (wS/2) が重心位置 S/4 に掛かるモーメント (wS²/8) と水平張力のモーメント T×D が釣り合うため、D ＝ wS²÷(8T) が導かれる。",
            ),
            lambda l: (
                (tn := l.line("TN", "Nに換算した水平張力", v[2] * T(1000), "N", step_text="1 kN ＝ 1000 N より水平張力を N 単位の TN に換算する。")),
                (num := l.line("M", "w × S² の積", v[1] * v[0].sq(), "N·m", step_text="電線単位荷重 w [N/m] に径間の2乗 S² [m²] を掛ける。")),
                l.line("D", "送電線のたるみ", num / (T(8) * tn), "m", step_text="w×S² を 8×TN で割り、たるみ D [m] を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "power", "pwx_tx_charging_current", "transmission", "i_rms_a",
        (("66", "50", "0.012", "40"), ("77", "60", "0.01", "50"), ("154", "50", "0.009", "30")),
        "線間電圧 {0} kV、周波数 {1} Hz の三相3線式架空送電線がある。1線あたりの作用静電容量が {2} µF/km、こう長が {3} km のとき、1線あたりの無負荷充電電流 Ic はいくらか。",
        lambda p: (
            2 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000 / sp.sqrt(3)),
            [
                ("線間電圧を √3 で割り忘れる", 2 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000)),
                ("2π を掛け忘れて f C Vp とする", p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000 / sp.sqrt(3))),
                ("3相分として √3 倍してしまう", 2 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000) * sp.sqrt(3)),
                ("こう長 L を掛け忘れる", 2 * sp.pi * p[1] * (p[2] / 10**6) * (p[0] * 1000 / sp.sqrt(3))),
                ("2回線分と誤認して 2 倍にする", 4 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000 / sp.sqrt(3))),
                ("さらに √3 で割ってしまう", 2 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000 / 3)),
            ],
        ),
        lambda p: 2 * sp.pi * p[1] * p[2] * p[3] * p[0] / (1000 * sp.sqrt(3)),
        lambda v: (
            Lesson(
                "1線あたりの作用静電容量 C [µF/km] とこう長 L [km] から総静電容量 Ctot を求め、相電圧 Vp ＝ V÷√3 を使って1線充電電流 Ic を求める点を確認する。",
                "Ctot ＝ C × L [µF]、相電圧 Vp ＝ V÷√3 [kV] を求め、Ic ＝ 2πf × Ctot × Vp ÷ 1000 [A] を計算する。",
                "kV × µF ＝ 10³ × 10⁻⁶ ＝ 10⁻³ なので、2πf × (C×L [µF]) × (Vp [kV]) ÷ 1000 がそのまま A になる。",
                "対称三相正弦波で線路抵抗と漏れコンダクタンスを無視できる無負荷送電線の場合。",
                "①1線あたりの充電電流なので線間電圧を必ず √3 で割って相電圧 Vp に直す（√3 の割り忘れや掛け誤りに注意）。②2πf の係数 2π やこう長 L を掛け忘れない。",
                "対地静電容量 Ctot に加わる電圧は相電圧 Vp ＝ V/√3 であるため、1線に流れ込む進み充電電流は Ic ＝ ω Ctot Vp ＝ 2πf (CL) (V/√3) となる。",
            ),
            lambda l: (
                (ct := l.line("Ctot", "1線あたりの全作用静電容量", v[2] * v[3], "µF", step_text="単位長静電容量 [µF/km] にこう長 [km] を掛け、全静電容量 Ctot [µF] を求める。")),
                (vp := l.line("Vp", "対地相電圧 V÷√3", v[0] / RT3, "kV", step_text="線間電圧 [kV] を √3 で割り、1相の相電圧 Vp [kV] を求める。")),
                (w := l.line("ω", "角周波数 2πf", T(2) * PI * v[1], "rad/s", step_text="2π に周波数 [Hz] を掛け、角周波数 ω [rad/s] を求める。")),
                l.line("Ic", "1線あたりの無負荷充電電流", w * ct * vp / T(1000), "A", step_text="kV × µF ＝ 10⁻³ より ω × Ctot × Vp ÷ 1000 で充電電流 Ic [A] を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "power", "pwx_tx_charging_var", "transmission", "q_var",
        (("66", "50", "0.012", "40"), ("77", "60", "0.01", "50"), ("154", "50", "0.008", "25")),
        "線間電圧 {0} kV、周波数 {1} Hz の三相3線式架空送電線で、1線あたりの作用静電容量が {2} µF/km、こう長が {3} km である。この送電線の三相合計充電容量 Qc はいくらか。",
        lambda p: (
            2 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000) ** 2,
            [
                ("1相分だけで止めて 1/3 にする", 2 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000) ** 2 / 3),
                ("線間電圧の式にさらに 3 倍を重ねる", 3 * 2 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000) ** 2),
                ("2π を掛け忘れる", p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000) ** 2),
                ("√3 倍を誤って掛ける", sp.sqrt(3) * 2 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000) ** 2),
                ("2回線分と誤認して 2 倍にする", 2 * 2 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000) ** 2),
                ("6倍してしまう", 6 * 2 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * (p[0] * 1000) ** 2),
            ],
        ),
        lambda p: 3 * 2 * sp.pi * p[1] * (p[2] * p[3] / 10**6) * ((p[0] * 1000) / sp.sqrt(3)) ** 2,
        lambda v: (
            Lesson(
                "三相合計の充電容量 Qc は 3 × ωC(V/√3)² ＝ 2πf × Ctot × V²（線間電圧 V の2乗で 3 と √3² が相殺）で求まる点を確認する。",
                "Ctot ＝ C × L [µF] と ω ＝ 2πf [rad/s] を求め、Qc ＝ ω × Ctot × V² [var]（kV²×µF＝var なので ×10⁻⁶ で Mvar）を計算する。",
                "(kV)² × µF ＝ 10⁶ × 10⁻⁶ ＝ 1 なので、ω × Ctot[µF] × V[kV]² がそのまま var（÷10⁶ で Mvar、÷10³ で kvar）になる。",
                "対称三相正弦波で1線あたり作用静電容量 Ctot を用いる無負荷送電線の場合。",
                "①線間電圧 V² を使っているのにさらに 3 倍したり、逆に 1/3（1相分）で止めない。②2π の掛け忘れや V の2乗忘れに注意する。",
                "1相の充電容量は ω Ctot (V/√3)² であり、3相合計すると 3×(1/3) ＝ 1 となって線間電圧の2乗にそのまま比例する ω Ctot V² が得られる。",
            ),
            lambda l: (
                (ct := l.line("Ctot", "1線あたりの全作用静電容量", v[2] * v[3], "µF", step_text="作用静電容量 [µF/km] にこう長 [km] を掛け、全静電容量 Ctot [µF] を求める。")),
                (w := l.line("ω", "角周波数 2πf", T(2) * PI * v[1], "rad/s", step_text="2π に周波数 [Hz] を掛け、角周波数 ω [rad/s] を求める。")),
                (qvar := l.line("Qcvar", "var単位の三相合計充電容量", w * ct * v[0].sq(), "var", step_text="(kV)² × µF ＝ 1 より ω × Ctot × V² がそのまま var 単位の Qcvar になる。")),
                l.line("Qc", "Mvarに換算した三相合計充電容量", qvar / T(10**6), "Mvar", step_text="1 Mvar ＝ 10⁶ var より Qcvar を 10⁶ で割り、Mvar 単位の充電容量 Qc を求める。"),
            )[-1],
            10**6,
        ),
    )

    add(
        "power", "pwx_tx_thermal_limit", "transmission", "p_w",
        (("66", "400", "0.9"), ("77", "500", "0.85"), ("154", "600", "0.95")),
        "公称線間電圧 {0} kV の三相3線式1回線送電線で、電線の許容電流が {1} A である。受電端力率 {2}（遅れ）で送電できる最大有効電力（熱容量限界）はいくらか。",
        lambda p: (
            sp.sqrt(3) * p[0] * 1000 * p[1] * p[2],
            [
                ("√3 を掛け忘れる", p[0] * 1000 * p[1] * p[2]),
                ("3 倍してしまう", 3 * p[0] * 1000 * p[1] * p[2]),
                ("力率を掛け忘れる（皮相電力）", sp.sqrt(3) * p[0] * 1000 * p[1]),
                ("力率で割ってしまう", sp.sqrt(3) * p[0] * 1000 * p[1] / p[2]),
                ("2回線分と誤認して 2 倍にする", 2 * sp.sqrt(3) * p[0] * 1000 * p[1] * p[2]),
            ],
        ),
        lambda p: sp.sqrt(3) * p[0] * p[1] * p[2] * 1000,
        lambda v: (
            Lesson(
                "三相3線式1回線の送電可能有効電力は P ＝ √3 × V × I × cosφ で求まる点を確認する。",
                "√3 × V [kV] × I [A] × cosφ で kW 値を求め、1000 で割って MW 表示にそろえる。",
                "kV × A ＝ kVA、力率を掛けて kW、さらに ÷1000 で MW になる。",
                "平衡三相3線式1回線で、電圧・電流とも実効値を用いる場合。",
                "①三相係数 √3 の掛け忘れや 3 倍への誤認を避ける。②力率 cosφ を掛け忘れて皮相電力 [MVA] を選ばない。",
                "1回線に流せる上限電流 Imax と線間電圧 V・力率 cosφ の積に三相係数 √3 を掛けると、電線の温度上昇限界で決まる最大有効電力が求まる。",
            ),
            lambda l: (
                (skva := l.line("S", "最大三相皮相電力 √3×V×I", RT3 * v[0] * v[1], "kVA", step_text="kV × A ＝ kVA より √3 × V × I で最大皮相電力 S [kVA] を求める。")),
                (pkw := l.line("PkW", "kW単位の最大送電有効電力", skva * v[2], "kW", step_text="皮相電力 S [kVA] に力率 cosφ を掛け、有効電力 PkW [kW] を求める。")),
                l.line("P", "MWに換算した最大送電有効電力", pkw / T(1000), "MW", step_text="1 MW ＝ 1000 kW より PkW を 1000 で割り、最大有効電力 P [MW] を求める。"),
            )[-1],
            10**6,
        ),
    )

    add(
        "power", "pwx_tx_sil_power", "transmission", "p_w",
        (("275", "380"), ("500", "320"), ("154", "400")),
        "公称線間電圧 {0} kV、波動インピーダンス（サージインピーダンス）{1} Ω の無損失三相架空送電線における固有送電容量（自然電力、SIL）はいくらか。",
        lambda p: (
            (p[0] * 1000) ** 2 / p[1],
            [
                ("三相だからと 3 倍してしまう", 3 * (p[0] * 1000) ** 2 / p[1]),
                ("1/3 にしてしまう", (p[0] * 1000) ** 2 / (3 * p[1])),
                ("√3 倍してしまう", sp.sqrt(3) * (p[0] * 1000) ** 2 / p[1]),
                ("電圧を2乗し忘れる", p[0] * 10**6 / p[1]),
                ("√3 で割ってしまう", (p[0] * 1000) ** 2 / (sp.sqrt(3) * p[1])),
                ("半分にしてしまう", (p[0] * 1000) ** 2 / (2 * p[1])),
            ],
        ),
        lambda p: 3 * ((p[0] * 1000 / sp.sqrt(3)) ** 2) / p[1],
        lambda v: (
            Lesson(
                "三相送電線の固有送電容量（SIL）は線間電圧 V [kV] と波動インピーダンス Z0 [Ω] から Pn ＝ V² ÷ Z0 [MW] で求まる点を確認する。",
                "線間電圧 V [kV] を2乗し、波動インピーダンス Z0 [Ω] で割って Pn ＝ V² ÷ Z0 [MW] を求める。",
                "(kV)² ÷ Ω ＝ 10⁶ V² ÷ Ω ＝ MW なので単位換算係数なしでそのまま MW になる。",
                "無損失三相架空送電線の終端に波動インピーダンス Z0 に等しい純抵抗負荷を接続した状態。",
                "①線間電圧の2乗を使っているのにさらに 3 倍・√3 倍・1/3 倍しない（3×(V/√3)²/Z0 ＝ V²/Z0）。②V の2乗忘れに注意する。",
                "1相の相電圧 V/√3 で消費される電力 (V/√3)²/Z0 を3相合計すると 3 と √3² が相殺し、V²/Z0 がそのまま三相固有送電容量になる。",
            ),
            lambda l: (
                (v2 := l.line("V2", "線間電圧の2乗", v[0] * v[0], "kV²", step_text="公称線間電圧 [kV] 同士を掛けて V2 ＝ V × V [kV²] を求める。")),
                l.line("Pn", "三相固有送電容量（SIL）", v2 / v[1], "MW", step_text="(kV)² ÷ Ω ＝ MW より V2 を波動インピーダンス Z0 [Ω] で割り、固有送電容量 Pn [MW] を求める。"),
            )[-1],
            10**6,
        ),
    )

    add(
        "power", "pwx_tx_angle_power", "transmission", "p_w",
        (("154", "150", "40"), ("275", "270", "60"), ("66", "64", "20")),
        "送電端線間電圧 {0} kV、受電端線間電圧 {1} kV、1相あたりの直列リアクタンス {2} Ω の無損失三相送電線で、送受電端間の相差角 δ が 30° で運転している。このときの三相送電有効電力 P はいくらか。",
        lambda p: (
            (p[0] * 1000) * (p[1] * 1000) / p[2] * sp.Rational(1, 2),
            [
                ("sin30°＝0.5 を掛け忘れる（最大電力）", (p[0] * 1000) * (p[1] * 1000) / p[2]),
                ("cos30°＝√3/2 を使ってしまう", (p[0] * 1000) * (p[1] * 1000) / p[2] * sp.sqrt(3) / 2),
                ("3 倍を重ねてしまう", 3 * (p[0] * 1000) * (p[1] * 1000) / p[2] * sp.Rational(1, 2)),
                ("1/3 にしてしまう", (p[0] * 1000) * (p[1] * 1000) / (3 * p[2]) * sp.Rational(1, 2)),
                ("√3 倍を余分に掛ける", sp.sqrt(3) * (p[0] * 1000) * (p[1] * 1000) / p[2] * sp.Rational(1, 2)),
            ],
        ),
        lambda p: 3 * (p[0] * 1000 / sp.sqrt(3)) * (p[1] * 1000 / sp.sqrt(3)) / p[2] * sp.sin(sp.pi / 6),
        lambda v: (
            Lesson(
                "無損失三相送電線の送電電力公式 P ＝ (Vs×Vr÷X) × sinδ（線間電圧 kV ならそのまま MW）と sin30° ＝ 0.5 を適用する点を確認する。",
                "最大送電電力 Pmax ＝ Vs × Vr ÷ X [MW] を求め、sin30° ＝ 0.5 を掛けて P ＝ Pmax × 0.5 [MW] を出す。",
                "kV × kV ÷ Ω ＝ 10⁶ V² ÷ Ω ＝ MW となるため、線間電圧 [kV] のまま MW が出る。",
                "線路抵抗・並列アドミタンスを無視できる無損失平衡三相送電線で相差角 δ ＝ 30° の場合。",
                "①sin30° ＝ 0.5 を掛け忘れて最大電力 Pmax を選ばない。②sin30° と cos30°（√3/2）を取り違えない。③線間電圧式にさらに 3 倍や 1/3 倍を掛けない。",
                "相差角 δ が増えるほど送電電力は正弦波状に増え、δ ＝ 90° の最大電力 VsVr/X に対して δ ＝ 30° ではちょうど半分の電力が送られる。",
            ),
            lambda l: (
                (pmax := l.line("Pmax", "定態安定極限電力 Vs×Vr÷X", v[0] * v[1] / v[2], "MW", step_text="kV×kV÷Ω ＝ MW より、δ＝90° 時の最大送電電力 Pmax [MW] を求める。")),
                l.line("P", "相差角30°時の三相送電有効電力", pmax * T("0.5"), "MW", step_text="sin30° ＝ 0.5 を Pmax に掛け、相差角30°時の送電有効電力 P [MW] を求める。"),
            )[-1],
            10**6,
        ),
    )

    # distribution (+2)
    add(
        "power", "pwx_dist_1ph_loss", "distribution", "p_w",
        (("12", "0.8", "200", "0.3"), ("16", "0.8", "200", "0.25"), ("9.6", "0.8", "200", "0.4")),
        "単相2線式配電線の末端に、有効電力 {0} kW・力率 {1}（遅れ）・受電端電圧 {2} V の負荷が接続されている。電線1線あたりの抵抗が {3} Ω のとき、往復2線合計の線路損失はいくらか。",
        lambda p: (
            2 * p[3] * (p[0] * 1000 / (p[2] * p[1])) ** 2,
            [
                ("片道1線分の損失だけで止める", p[3] * (p[0] * 1000 / (p[2] * p[1])) ** 2),
                ("三相3線式と取り違えて 3 倍する", 3 * p[3] * (p[0] * 1000 / (p[2] * p[1])) ** 2),
                ("力率 cosφ を無視して電流を求める", 2 * p[3] * (p[0] * 1000 / p[2]) ** 2),
                ("電流を2乗し忘れる", 2 * p[3] * (p[0] * 1000 / (p[2] * p[1]))),
                ("片道1線分で電流も2乗し忘れる", p[3] * (p[0] * 1000 / (p[2] * p[1]))),
            ],
        ),
        lambda p: 2 * p[3] * (p[0] * 1000 / (p[2] * p[1])) ** 2,
        lambda v: (
            Lesson(
                "単相2線式配電線なので負荷電流 I ＝ P÷(V×cosφ) を求め、往復2本分の線路損失 Pl ＝ 2 × I² × r を計算する点を確認する。",
                "P [kW] を W（×1000）に直して I ＝ P÷(V×cosφ) [A] を求め、Pl ＝ 2 × r × I² [W]（1000 W 以上は kW 表示）を出す。",
                "W ÷ V ＝ A、さらに Ω × A² ＝ W となり、1 kW ＝ 1000 W で選択肢の単位へ換算できる。",
                "単相2線式で往路・復路とも抵抗 r [Ω] に同じ実効電流 I が流れる場合。",
                "①片道1線分の I²r で止めたり、三相式の 3I²r にしない（単相2線式は必ず 2I²r）。②負荷電流の計算で力率 cosφ で割り忘れない。",
                "単相2線式では往復の2本に同じ負荷電流 I が流れるため、1本分の発熱 I²r を2倍した 2I²r が配電線の合計損失になる。",
            ),
            lambda l: (
                (cur := l.line("I", "単相負荷の実効電流", v[0] * T(1000) / (v[2] * v[1]), "A", step_text="P[kW]×1000 を V×cosφ で割り、負荷電流 I [A] を求める。")),
                (p1 := l.line("P1", "1線あたりの抵抗損失", v[3] * cur.sq(), "W", step_text="1線抵抗 r [Ω] に I² を掛け、1線分の損失 P1 [W] を求める。")),
                l.line("Pl", "往復2線合計の線路損失", T(2) * p1, "W", step_text="単相2線式なので P1 を 2 倍し、合計線路損失 Pl [W]（1000 W 以上は kW 表示）を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "power", "pwx_dist_vdrop_pf1", "distribution", "vout",
        (("600", "6.6", "2.2"), ("900", "6.6", "1.8"), ("1200", "6.6", "1.5")),
        "力率 1 の平衡三相負荷 {0} kW を受電端線間電圧 {1} kV で給電する三相3線式配電線がある。1線あたりの線路抵抗が {2} Ω（リアクタンス無視）のとき、送受電端間の線間電圧降下 ΔV はいくらか。",
        lambda p: (
            (p[0] * 1000) * p[2] / (p[1] * 1000),
            [
                ("√3 倍を重ねてしまう", sp.sqrt(3) * (p[0] * 1000) * p[2] / (p[1] * 1000)),
                ("1相電圧降下だけで止める（√3 忘れ）", (p[0] * 1000) * p[2] / (sp.sqrt(3) * p[1] * 1000)),
                ("単相2線式の係数 2 を掛ける", 2 * (p[0] * 1000) * p[2] / (p[1] * 1000)),
                ("3 倍してしまう", 3 * (p[0] * 1000) * p[2] / (p[1] * 1000)),
                ("2√3 倍を重複して掛ける", 2 * sp.sqrt(3) * (p[0] * 1000) * p[2] / (p[1] * 1000)),
            ],
        ),
        lambda p: sp.sqrt(3) * (p[0] * 1000 / (sp.sqrt(3) * p[1] * 1000)) * p[2],
        lambda v: (
            Lesson(
                "力率 1 の三相配電線では線電流 I ＝ P÷(√3×Vr) と線間降下 ΔV ＝ √3×I×r の √3 同士が相殺し、ΔV ＝ P×r÷Vr [V] になる点を確認する。",
                "線電流 I ＝ P [kW] ÷ (√3 × Vr [kV]) [A] を求め、ΔV ＝ √3 × I × r [V]（＝ P×r÷Vr）を計算する。",
                "kW ÷ kV ＝ A なので、I [A] × r [Ω] × √3 がそのまま V 単位の線間電圧降下になる。",
                "力率 1（cosφ ＝ 1, sinφ ＝ 0）の平衡三相3線式でリアクタンスを無視する場合。",
                "①1相分の降下 I×r で止めて √3 を掛け忘れない。②P×r÷Vr にさらに √3 倍や 2 倍・3 倍を重ねない。",
                "線電流の分母の √3 と線間電圧降下の分子の √3 がちょうど打ち消し合うため、力率 1 では ΔV ＝ P×r÷Vr となる。",
            ),
            lambda l: (
                (cur := l.line("I", "配電線1本の線電流", v[0] / (RT3 * v[1]), "A", step_text="kW ÷ kV ＝ A より P ÷ (√3 × Vr) で線電流 I [A] を求める。")),
                (dv1 := l.line("dV1", "1相あたりの電圧降下", cur * v[2], "V", step_text="線電流 I [A] に1線抵抗 r [Ω] を掛け、1相降下 dV1 [V] を求める。")),
                l.line("ΔV", "三相線間電圧降下", RT3 * dv1, "V", step_text="1相降下 dV1 を √3 倍し、線間電圧降下 ΔV [V] を求める。"),
            )[-1],
            1,
        ),
    )

    # protection (+2)
    add(
        "power", "pwx_prot_pf_cap_kvar", "protection", "q_var",
        (("400", "0.75", "0.3"), ("600", "0.8", "0.35"), ("500", "0.75", "0.25")),
        "有効電力 {0} kW の遅れ負荷で、現在の力率角の正接が tanφ1 ＝ {1} である。電力用コンデンサを並列設置して遅れのまま tanφ2 ＝ {2} へ改善するために必要なコンデンサ容量 Qc はいくらか。",
        lambda p: (
            p[0] * 1000 * (p[1] - p[2]),
            [
                ("改善前の無効電力 P×tanφ1 をそのまま選ぶ", p[0] * 1000 * p[1]),
                ("改善後に残る無効電力 P×tanφ2 を選ぶ", p[0] * 1000 * p[2]),
                ("tanφ1 と tanφ2 を足してしまう", p[0] * 1000 * (p[1] + p[2])),
                ("3 倍してしまう", 3 * p[0] * 1000 * (p[1] - p[2])),
                ("√3 倍を余分に掛けてしまう", sp.sqrt(3) * p[0] * 1000 * (p[1] - p[2])),
            ],
        ),
        lambda p: p[0] * 1000 * p[1] - p[0] * 1000 * p[2],
        lambda v: (
            Lesson(
                "有効電力 P [kW] が一定のまま tanφ1 から tanφ2 へ力率改善するため、減少させる無効電力 Qc ＝ P×(tanφ1 − tanφ2) を求める点を確認する。",
                "改善前の無効電力 Q1 ＝ P×tanφ1 と改善後の目標無効電力 Q2 ＝ P×tanφ2 の差 Qc ＝ Q1 − Q2 [kvar] を計算する。",
                "有効電力 [kW] × tanφ（無次元）＝ 無効電力 [kvar] となる。",
                "コンデンサ設置前後で有効電力 P と端子電圧が一定で、遅れ力率の範囲内で改善する場合。",
                "①tanφ1 と tanφ2 を足し算しない（遅れを減らすので差 tanφ1 − tanφ2）。②改善前の Q1 や残す Q2 そのものを選ばない。",
                "電力用コンデンサは負荷の有効電力 P を変えず、進み無効電力で遅れ無効電力を Q1 から Q2 まで打ち消すため、必要容量はその差になる。",
            ),
            lambda l: (
                (q1 := l.line("Q1", "改善前の遅れ無効電力", v[0] * v[1], "kvar", step_text="有効電力 P [kW] に tanφ1 を掛け、改善前の遅れ無効電力 Q1 [kvar] を求める。")),
                (q2 := l.line("Q2", "改善後に残る遅れ無効電力", v[0] * v[2], "kvar", step_text="有効電力 P [kW] に目標 tanφ2 を掛け、改善後の無効電力 Q2 [kvar] を求める。")),
                l.line("Qc", "必要な電力用コンデンサ容量", q1 - q2, "kvar", step_text="Q1 から Q2 を引き、必要なコンデンサ容量 Qc [kvar] を求める。"),
            )[-1],
            1000,
        ),
    )

    add(
        "power", "pwx_prot_sc_mva", "protection", "s_va",
        (("100", "8"), ("100", "12.5"), ("50", "6.25"), ("200", "16")),
        "基準容量 {0} MVA の電力系統において、ある母線から電源側を見た百分率インピーダンスが {1} % である。この母線で三相短絡が発生したときの三相短絡容量 Ps はいくらか。",
        lambda p: (
            p[0] * 10**6 * 100 / p[1],
            [
                ("100 を掛けずに基準容量を %Z で割る", p[0] * 10**6 / p[1]),
                ("%Z を掛けてしまう", p[0] * 10**6 * (p[1] / 100)),
                ("√3 で割ってしまう", p[0] * 10**6 * 100 / (p[1] * sp.sqrt(3))),
                ("3 で割ってしまう", p[0] * 10**6 * 100 / (p[1] * 3)),
            ],
        ),
        lambda p: p[0] * 10**6 / (p[1] / 100),
        lambda v: (
            Lesson(
                "基準容量 Sb [MVA] と百分率インピーダンス %Z [%] から、三相短絡容量 Ps ＝ (100 ÷ %Z) × Sb [MVA] を求める点を確認する。",
                "%Z を 100 で割って単位法インピーダンス zpu に直し、基準容量 Sb [MVA] を zpu で割って Ps ＝ Sb ÷ zpu [MVA] を出す。",
                "zpu は無次元なので、Sb [MVA] ÷ zpu がそのまま三相短絡容量 [MVA]（1000 MVA 以上は GVA 表示）になる。",
                "故障前電圧が基準電圧（1.0 p.u.）に等しい三相完全短絡の場合。",
                "①%Z を 100 で割り忘れて Sb÷%Z にしない。②割るべきところを掛けて Sb×(%Z/100) にしない。③短絡容量の式に √3 や 3 を余分に掛け割らない。",
                "短絡電流は定格電流の 1/zpu ＝ 100/%Z 倍になるため、三相短絡容量も基準容量のちょうど 100/%Z 倍になる。",
            ),
            lambda l: (
                (zpu := l.line("zpu", "単位法インピーダンス %Z÷100", v[1] / T(100), "", step_text="百分率インピーダンス [%] を 100 で割り、単位法 zpu に換算する。")),
                l.line("Ps", "三相短絡容量", v[0] / zpu, "MVA", step_text="基準容量 Sb [MVA] を zpu で割り、三相短絡容量 Ps [MVA]（1000 MVA 以上は GVA 表示）を求める。"),
            )[-1],
            10**6,
        ),
    )

    # --- THEORY A (+6 families: 3 ac + 3 electronics) ---

    add(
        "theory", "thx_ac_series_rl_z", "ac", "z_ohm",
        (("12", "16", "50"), ("15", "20", "60"), ("24", "32", "50")),
        "抵抗 R＝{0} Ω と自己インダクタンス L＝{1} mH の理想コイルを直列に接続し、周波数 f＝{2} Hz の正弦波交流電源につないだ。この直列回路のインピーダンスの大きさ |Z| はいくらか。",
        lambda p: (
            sp.sqrt(p[0] ** 2 + (2 * sp.pi * p[2] * p[1] / 1000) ** 2),
            [
                ("R と XL を単純加算する", p[0] + 2 * sp.pi * p[2] * p[1] / 1000),
                ("2π を掛け忘れて fL とする", sp.sqrt(p[0] ** 2 + (p[2] * p[1] / 1000) ** 2)),
                ("誘導性リアクタンス XL だけを答える", 2 * sp.pi * p[2] * p[1] / 1000),
                ("L の mH→H 換算を10倍誤る", sp.sqrt(p[0] ** 2 + (2 * sp.pi * p[2] * p[1] / 100) ** 2)),
                ("抵抗 R だけを答える", p[0]),
                ("並列合成のように R//XL としてしまう", (p[0] * (2 * sp.pi * p[2] * p[1] / 1000)) / sp.sqrt(p[0] ** 2 + (2 * sp.pi * p[2] * p[1] / 1000) ** 2)),
            ],
        ),
        lambda p: sp.sqrt(p[0] ** 2 + (2 * sp.pi * p[2] * p[1] / 1000) ** 2),
        lambda v: (
            Lesson(
                "R と L の直列交流回路なので、まず XL ＝ 2πfL [Ω] を求め、R と XL を直角合成して |Z| ＝ √(R²＋XL²) を出す点を確認する。",
                "L [mH] を 1000 で割って H に直し、XL ＝ 2πfL [Ω] を求めた上で |Z| ＝ √(R² ＋ XL²) [Ω] を計算する。",
                "Hz × H ＝ Ω なので、mH を ÷1000 で H に直せば XL が Ω 単位になり R [Ω] とそのまま合成できる。",
                "理想コイルと純抵抗の直列回路に正弦波交流を加える定常状態の場合。",
                "①R ＋ XL と単純加算しない（90°位相差があるため必ず √(R²＋XL²)）。②2πf の 2π や mH→H（÷1000）の換算を落とさない。",
                "抵抗 R の電圧降下とコイル XL の電圧降下は 90° ずれるため、合成インピーダンスの大きさは直角三角形の斜辺 √(R²＋XL²) になる。",
            ),
            lambda l: (
                (lh := l.line("LH", "Hに換算したインダクタンス", v[1] / T(1000), "H", step_text="1 H ＝ 1000 mH より L [mH] を 1000 で割って LH [H] に換算する。")),
                (xl := l.line("XL", "誘導性リアクタンス 2πfL", T(2) * PI * v[2] * lh, "Ω", step_text="2π × f × LH により誘導性リアクタンス XL [Ω] を求める。")),
                l.line("Z", "直列インピーダンスの大きさ", (v[0].sq() + xl.sq()).root(), "Ω", step_text="直交合成 √(R² ＋ XL²) によりインピーダンス大きさ Z [Ω] を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "theory", "thx_ac_series_rc_pf", "ac", "pf",
        (("12", "16"), ("15", "20"), ("24", "18"), ("9", "12")),
        "抵抗 R＝{0} Ω と容量性リアクタンス XC＝{1} Ω を直列に接続した単相交流回路がある。この回路の力率 cosφ の大きさはいくらか。",
        lambda p: (
            p[0] / sp.sqrt(p[0] ** 2 + p[1] ** 2),
            [
                ("sinφ（XC/Z）を答えてしまう", p[1] / sp.sqrt(p[0] ** 2 + p[1] ** 2)),
                ("Z ＝ R＋XC と単純和で割る", p[0] / (p[0] + p[1])),
                ("R ÷ XC（tan 相当の逆数）を選ぶ", p[0] / p[1]),
                ("R² ÷ (R²＋XC²) を答える", p[0] ** 2 / (p[0] ** 2 + p[1] ** 2)),
                ("R² ÷ (R＋XC)² を答える", p[0] ** 2 / (p[0] + p[1]) ** 2),
                ("力率の逆数 Z/R を答える", sp.sqrt(p[0] ** 2 + p[1] ** 2) / p[0]),
            ],
        ),
        lambda p: p[0] / sp.sqrt(p[0] ** 2 + p[1] ** 2),
        lambda v: (
            Lesson(
                "R と XC の直列回路における力率 cosφ は、インピーダンスの大きさ Z ＝ √(R²＋XC²) に対する抵抗 R の比 R÷Z で求まる点を確認する。",
                "インピーダンス大きさ Z ＝ √(R² ＋ XC²) [Ω] を求め、力率 cosφ ＝ R ÷ Z を計算する。",
                "Ω ÷ Ω なので単位が消え、力率 cosφ は無次元の小数（0 ＜ cosφ ＜ 1）になる。",
                "純抵抗 R と理想コンデンサ（容量性リアクタンス XC）の直列交流回路の場合。",
                "①分子に XC を使って無効率 sinφ ＝ XC÷Z を選ばない。②分母を単純和 R＋XC にしない（必ず √(R²＋XC²)）。③R÷Z を2乗しない。",
                "直列回路のインピーダンス三角形では横辺が R、縦辺が XC、斜辺が Z ＝ √(R²＋XC²) となり、力率 cosφ は横辺と斜辺の比 R÷Z である。",
            ),
            lambda l: (
                (z := l.line("Z", "直列インピーダンスの大きさ", (v[0].sq() + v[1].sq()).root(), "Ω", step_text="√(R² ＋ XC²) によりインピーダンス大きさ Z [Ω] を求める。")),
                l.line("cosφ", "回路の力率 R÷Z", v[0] / z, "", step_text="抵抗 R [Ω] をインピーダンス大きさ Z [Ω] で割り、力率 cosφ を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "theory", "thx_ac_series_res_f0", "ac", "f0_hz",
        (("25", "40"), ("40", "10"), ("50", "20"), ("20", "80")),
        "抵抗と自己インダクタンス L＝{0} mH の理想コイル、静電容量 C＝{1} µF の理想コンデンサを直列に接続した RLC 直列回路がある。この回路の直列共振周波数 f0 はいくらか。",
        lambda p: (
            1 / (2 * sp.pi * sp.sqrt((p[0] / 1000) * (p[1] / 10**6))),
            [
                ("2π で割り忘れて角周波数 ω0 を答える", 1 / sp.sqrt((p[0] / 1000) * (p[1] / 10**6))),
                ("2 倍にしてしまう", 2 / (2 * sp.pi * sp.sqrt((p[0] / 1000) * (p[1] / 10**6)))),
                ("半分にしてしまう", sp.Rational(1, 2) / (2 * sp.pi * sp.sqrt((p[0] / 1000) * (p[1] / 10**6)))),
                ("mH×µF の桁を 10 倍誤る", 1 / (2 * sp.pi * sp.sqrt((p[0] / 100) * (p[1] / 10**6)))),
                ("√2 で割ってしまう", 1 / (2 * sp.pi * sp.sqrt(2 * (p[0] / 1000) * (p[1] / 10**6)))),
                ("π のみで割ってしまう（2 忘れ）", 1 / (sp.pi * sp.sqrt((p[0] / 1000) * (p[1] / 10**6)))),
            ],
        ),
        lambda p: 1 / (2 * sp.pi * sp.sqrt(p[0] * p[1] / 10**9)),
        lambda v: (
            Lesson(
                "RLC 直列回路の共振条件 ωL ＝ 1/(ωC) から共振周波数 f0 ＝ 1÷(2π√(LC)) [Hz] を求める点を確認する。",
                "L を mH→H（÷1000）、C を µF→F（÷10⁶）に換算し、ω0 ＝ 1÷√(LC) を 2π で割って f0 [Hz] を求める。",
                "1 mH × 1 µF ＝ 10⁻⁹ s² なので √(LH×CF) の逆数が角周波数 ω0 [rad/s]、さらに ÷(2π) で f0 [Hz] になる。",
                "理想コイル L と理想コンデンサ C を含む RLC 直列回路の共振時（抵抗 R は f0 に影響しない）。",
                "①2π で割り忘れて角周波数 ω0 [rad/s] を Hz として選ばない。②mH（10⁻³）と µF（10⁻⁶）の指数換算を誤らない。",
                "直列共振では誘導性リアクタンス ωL と容量性リアクタンス 1/(ωC) が等しくなって相殺するため、ω0 ＝ 1/√(LC)、f0 ＝ ω0/(2π) で一意に決まる。",
            ),
            lambda l: (
                (lh := l.line("LH", "Hに換算したインダクタンス", v[0] / T(1000), "H", step_text="1 H ＝ 1000 mH より L [mH] を 1000 で割り LH [H] に換算する。")),
                (cf := l.line("CF", "Fに換算した静電容量", v[1] / T(10**6), "F", step_text="1 F ＝ 10⁶ µF より C [µF] を 10⁶ で割り CF [F] に換算する。")),
                (w0 := l.line("ω0", "共振角周波数 1÷√(LC)", T(1) / (lh * cf).root(), "rad/s", step_text="1 ÷ √(LH × CF) により共振角周波数 ω0 [rad/s] を求める。")),
                l.line("f0", "直列共振周波数 ω0÷(2π)", w0 / (T(2) * PI), "Hz", step_text="ω0 を 2π で割り、直列共振周波数 f0 [Hz] を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "theory", "thx_el_ce_hparam_av", "electronics", "gain",
        (("120", "2.4", "3.6"), ("100", "2.0", "4.5"), ("150", "3.0", "2.4")),
        "エミッタ接地小信号増幅回路で、トランジスタの簡易 h パラメータを hfe＝{0}、hie＝{1} kΩ（hre＝0、hoe＝0）とし、交流負荷抵抗 RL＝{2} kΩ を接続した。この増幅回路の電圧利得の大きさ |Av| はいくらか。",
        lambda p: (
            p[0] * p[2] / p[1],
            [
                ("hie と RL の比を逆にする", p[0] * p[1] / p[2]),
                ("hfe のまま選ぶ", p[0]),
                ("RL を無視して hfe/hie とする", p[0] / p[1]),
                ("RL と hie の和で割ってしまう", p[0] * p[2] / (p[1] + p[2])),
            ],
        ),
        lambda p: p[0] * (p[2] * 1000) / (p[1] * 1000),
        lambda v: (
            Lesson(
                "簡易 h パラメータ等価回路（hre ＝ 0, hoe ＝ 0）のエミッタ接地増幅回路では |Av| ＝ hfe × RL ÷ hie で求まる点を確認する。",
                "hie と RL を同じ kΩ 単位のまま比 RL ÷ hie を取り、電流増幅率 hfe を掛けて |Av| を計算する。",
                "kΩ ÷ kΩ で単位が消え、無次元の hfe を掛けるため電圧利得大きさ |Av| は無次元になる。",
                "小信号動作で hre ＝ 0、hoe ＝ 0 と近似できるエミッタ接地増幅回路の場合。",
                "①RL÷hie を逆にして hie÷RL を掛けない。②電流増幅率 hfe をそのまま電圧利得として選ばない。③RL を無視したり分母に RL＋hie を使わない。",
                "入力電圧 vin によりベース電流 ib ＝ vin/hie が流れ、コレクタ電流 ic ＝ hfe×ib が負荷 RL に電圧降下 hfe×(RL/hie)×vin を作るため、|Av| ＝ hfe×RL÷hie となる。",
            ),
            lambda l: (
                (rat := l.line("k", "交流負荷抵抗と入力インピーダンスの比 RL÷hie", v[2] / v[1], "", step_text="同じ kΩ 単位の RL と hie の比 k ＝ RL ÷ hie を求める。")),
                l.line("Av", "電圧利得の大きさ hfe×RL÷hie", v[0] * rat, "", step_text="電流増幅率 hfe に抵抗比 k を掛け、電圧利得の大きさ Av を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "theory", "thx_el_fet_cs_av", "electronics", "gain",
        (("4.5", "3.2"), ("6.0", "2.5"), ("3.5", "4.0")),
        "ソース接地 FET 小信号増幅回路において、FET の相互コンダクタンスが gm＝{0} mS、ドレイン負荷抵抗が RD＝{1} kΩ（ドレイン抵抗 rd は十分大きいとする）である。この増幅回路の電圧利得の大きさ |Av| はいくらか。",
        lambda p: (
            p[0] * p[1],
            [
                ("gm ÷ RD と割ってしまう", p[0] / p[1]),
                ("RD ÷ gm と割ってしまう", p[1] / p[0]),
                ("mS×kΩ を 1000 倍誤る", p[0] * p[1] / 1000),
                ("1 を足して 1＋gmRD とする", 1 + p[0] * p[1]),
                ("利得を半分と誤認する", p[0] * p[1] / 2),
            ],
        ),
        lambda p: (p[0] / 1000) * (p[1] * 1000),
        lambda v: (
            Lesson(
                "ソース接地 FET 増幅回路（rd 十分大）の電圧利得大きさは |Av| ＝ gm × RD で求まる点を確認する。",
                "相互コンダクタンス gm [mS] と負荷抵抗 RD [kΩ] をそのまま掛けて |Av| ＝ gm × RD を求める。",
                "mS × kΩ ＝ 10⁻³ S × 10³ Ω ＝ 1 となり、10⁻³ と 10³ が打ち消し合ってそのまま無次元の利得になる。",
                "小信号動作で出力抵抗 rd ≫ RD のソース接地増幅回路の場合。",
                "①mS×kΩ ＝ 1 なのに誤って 1000 で割ったり掛けたりしない。②掛け算のところを割り算にしない。③1＋gmRD と取り違えない。",
                "入力電圧 vgs に対しドレイン電流 id ＝ gm×vgs が負荷 RD を流れて出力電圧 vout ＝ −gm×RD×vgs を生じるため、利得の大きさは gm×RD になる。",
            ),
            lambda l: (
                (gs := l.line("gmS", "Sに換算した相互コンダクタンス", v[0] / T(1000), "S", step_text="1 S ＝ 1000 mS より gm [mS] を S 単位の gmS に換算する。")),
                (rdo := l.line("RDo", "Ωに換算したドレイン抵抗", v[1] * T(1000), "Ω", step_text="1 kΩ ＝ 1000 Ω より RD [kΩ] を Ω 単位の RDo に換算する。")),
                l.line("Av", "電圧利得の大きさ gm×RD", gs * rdo, "", step_text="gmS [S] と RDo [Ω] を掛け、無次元の電圧利得大きさ Av を求める。"),
            )[-1],
            1,
        ),
    )

    add(
        "theory", "thx_el_neg_feedback_av", "electronics", "gain",
        (("200", "0.04"), ("500", "0.02"), ("100", "0.05")),
        "裸利得（開ループ電圧利得）が A＝{0} の増幅器に、帰還率 β＝{1} の負帰還を施した。この負帰還増幅器の閉ループ電圧利得 Af はいくらか。",
        lambda p: (
            p[0] / (1 + p[0] * p[1]),
            [
                ("正帰還の分母 1−Aβ を使ってしまう", p[0] / abs(1 - p[0] * p[1])),
                ("近似式 1/β だけで答える", 1 / p[1]),
                ("1 を忘れて A×β（ループ利得）を選ぶ", p[0] * p[1]),
                ("分母を 1+β にする", p[0] / (1 + p[1])),
                ("帰還を無視して裸利得 A を選ぶ", p[0]),
            ],
        ),
        lambda p: p[0] / (1 + p[0] * p[1]),
        lambda v: (
            Lesson(
                "負帰還増幅器の厳密な閉ループ利得公式 Af ＝ A ÷ (1 ＋ Aβ) を適用する点を確認する。",
                "ループ利得 L ＝ A × β を求め、1 を足した (1 ＋ Aβ) で裸利得 A を割って Af ＝ A ÷ (1 ＋ Aβ) を計算する。",
                "A・β ともに無次元なので、閉ループ利得 Af も無次元で求まる。",
                "位相反転のない実数利得 A と負帰還率 β で線形動作する負帰還増幅器の場合。",
                "①近似式 1/β（Aβ ≫ 1 の近似）だけで答えず厳密式 A÷(1＋Aβ) を使う。②分母の符号を 1 − Aβ（正帰還）にしたり、分母を 1 ＋ β にしない。",
                "出力の β 倍が入力から差し引かれるため実効入力が 1/(1＋Aβ) 倍になり、全体の利得は裸利得 A を (1 ＋ Aβ) で割った値に安定化する。",
            ),
            lambda l: (
                (lg := l.line("L", "ループ利得 A×β", v[0] * v[1], "", step_text="裸利得 A に帰還率 β を掛け、ループ利得 L ＝ A×β を求める。")),
                (den := l.line("F", "帰還量 1＋Aβ", T(1) + lg, "", step_text="負帰還の分母 F ＝ 1 ＋ L を求める。")),
                l.line("Af", "閉ループ電圧利得 A÷(1＋Aβ)", v[0] / den, "", step_text="裸利得 A を F で割り、閉ループ電圧利得 Af を求める。"),
            )[-1],
            1,
        ),
    )

    return specs


def _make_b_specs():
    specs = []

    def add(*args):
        specs.append(BPairFamily(*args))

    # --- POWER B (+2 families -> total 9 Power B families!) ---
    add(
        "power", "pw_b3_tx_daily_loss_pair", "substation",
        ("p_w", "p_w"), ("tx_partial_copper_loss", "tx_daily_average_loss"),
        (("4.0", "12.0", "50", "8"), ("3.0", "16.0", "50", "12"), ("5.0", "20.0", "60", "10")),
        "無負荷損 Pi＝{0} kW、定格負荷損 Pc＝{1} kW の変圧器を、負荷率 {2} % で1日あたり {3} 時間運転し、残りの時間は無負荷（負荷率 0 %）で運転する。",
        (
            "(a) 負荷率で運転している時間帯の負荷損（銅損）Pcm はいくらか。",
            "(b) 1日24時間を通して見た変圧器の平均全損失（鉄損＋負荷損の1日平均電力）Pavg はいくらか。",
        ),
        lambda p: (
            (
                (p[2] / 100) ** 2 * p[1] * 1000,
                (p[0] + (p[2] / 100) ** 2 * p[1] * (p[3] / 24)) * 1000,
            ),
            (
                [
                    ("負荷率の2乗でなく1乗を掛ける", (p[2] / 100) * p[1] * 1000),
                    ("無負荷損 Pi を足して全損失を答える", (p[0] + (p[2] / 100) ** 2 * p[1]) * 1000),
                    ("定格負荷損 Pc をそのまま選ぶ", p[1] * 1000),
                    ("負荷損を半分と誤認する", (p[2] / 100) ** 2 * p[1] * 500),
                    ("全定格損失 Pi+Pc を選ぶ", (p[0] + p[1]) * 1000),
                ],
                [
                    ("無負荷損にも運転時間比 t/24 を掛けてしまう", (p[0] + (p[2] / 100) ** 2 * p[1]) * (p[3] / 24) * 1000),
                    ("運転時間比 t/24 を掛けず運転時の全損失を答える", (p[0] + (p[2] / 100) ** 2 * p[1]) * 1000),
                    ("負荷損の平均分だけを答える（無負荷損忘れ）", ((p[2] / 100) ** 2 * p[1] * (p[3] / 24)) * 1000),
                    ("無負荷損を1日平均せず2倍してしまう", (2 * p[0] + (p[2] / 100) ** 2 * p[1] * (p[3] / 24)) * 1000),
                    ("無負荷損 Pi だけを選ぶ", p[0] * 1000),
                ],
            ),
        ),
        lambda p: (
            (p[2] / 100) ** 2 * p[1] * 1000,
            (24 * p[0] + p[3] * (p[2] / 100) ** 2 * p[1]) * 1000 / 24,
        ),
        lambda p, a: p[0] * 1000 + a * (p[3] / 24),
        lambda idx, v: (
            (
                Lesson(
                    "小問(a)では無負荷損を含まない「負荷率 m 運転時の負荷損（銅損）Pcm」が問われている点を確認する。",
                    "負荷率を小数 m ＝ 負荷率÷100 に直し、定格負荷損 Pc [kW] に m² を掛けて Pcm ＝ m² × Pc [kW] を求める。",
                    "負荷率 m は無次元なので、Pc [kW] × m² がそのまま kW 単位の負荷損になる。",
                    "定格電圧・一定温度で負荷損が負荷率の2乗に比例する場合。",
                    "①負荷率の1乗 m×Pc にしない（銅損は電流の2乗比例なので必ず m²×Pc）。②この小問で無負荷損 Pi を足さない。",
                    "負荷損は巻線抵抗のジュール熱 I²R なので、負荷率が m 倍になると負荷損は m² 倍になる。",
                ),
                lambda l: (
                    (m := l.line("m", "小数に換算した負荷率", v[2] / T(100), "", step_text="負荷率 [%] を 100 で割り、小数 m に直す。")),
                    l.line("Pcm", "負荷率運転時の負荷損", m.sq() * v[1], "kW", step_text="定格負荷損 Pc [kW] に m² を掛け、負荷損 Pcm [kW] を求める。"),
                )[-1],
                1000,
            )
            if idx == 0
            else (
                Lesson(
                    "小問(b)では24時間常時発生する無負荷損 Pi と、運転時間 t [h] だけ発生する負荷損 Pcm を24時間で平均した「1日平均全損失 Pavg」を求める点を確認する。",
                    "1日の総損失電力量 W ＝ 24×Pi ＋ t×Pcm [kWh] を 24 h で割って平均全損失 Pavg ＝ Pi ＋ Pcm×(t÷24) [kW] を出す。",
                    "kWh ÷ h ＝ kW なので、無負荷損 Pi [kW] に時間按分した負荷損 [kW] を足すだけで kW が求まる。",
                    "変圧器は24時間常時励磁され無負荷損が連続発生し、負荷損のみ負荷運転時間 t [h] に発生する場合。",
                    "①無負荷損 Pi にまで時間比 t/24 を掛けない（無負荷損は24時間常時発生）。②負荷損に時間比 t/24 を掛け忘れない。③無負荷損を足し忘れない。",
                    "鉄損（無負荷損）は電源につないである24時間ずっと発生するため平均でも Pi のまま残り、銅損（負荷損）だけが運転時間の割合 t/24 で平均化される。",
                ),
                lambda l: (
                    (m := l.line("m", "小数に換算した負荷率", v[2] / T(100), "", step_text="負荷率 [%] を 100 で割り、小数 m に直す。")),
                    (pcm := l.line("Pcm", "未丸めの負荷運転時負荷損", m.sq() * v[1], "kW", step_text="未丸めの負荷損 Pcm ＝ m² × Pc [kW] を確認する。")),
                    (pcavg := l.line("Pcavg", "24時間平均に換算した負荷損", pcm * v[3] / T(24), "kW", step_text="負荷損 Pcm に運転時間比 t÷24 を掛け、1日平均負荷損 Pcavg [kW] を求める。")),
                    l.line("Pavg", "1日24時間の平均全損失", v[0] + pcavg, "kW", step_text="常時発生する無負荷損 Pi に平均負荷損 Pcavg を足し、平均全損失 Pavg [kW] を求める。"),
                )[-1],
                1000,
            )
        ),
    )

    add(
        "power", "pw_b3_prot_ct_fault_pair", "protection",
        ("i_rms_a", "i_rms_a"), ("symmetrical_fault_current", "ct_secondary_fault_current"),
        (("100", "66", "10", "600", "5"), ("50", "33", "8", "400", "5"), ("100", "77", "12.5", "800", "5")),
        "基準容量 Sb＝{0} MVA、基準線間電圧 Vn＝{1} kV、短絡点までの合計百分率インピーダンスが %Z＝{2} % の三相系統がある。この線路に変流比 {3} A／{4} A の理想変流器（CT）を設置している。",
        (
            "(a) 短絡点で三相完全短絡が発生したときの一次対称短絡電流の実効値 Is はいくらか。",
            "(b) (a) の三相短絡時に CT 二次側へ流れる電流 I2s はいくらか。",
        ),
        lambda p: (
            (
                (p[0] * 10**6 / (sp.sqrt(3) * p[1] * 1000)) * (100 / p[2]),
                (p[0] * 10**6 / (sp.sqrt(3) * p[1] * 1000)) * (100 / p[2]) * (p[4] / p[3]),
            ),
            (
                [
                    ("三相係数 √3 を掛け忘れる", (p[0] * 10**6 / (p[1] * 1000)) * (100 / p[2])),
                    ("%Z を 100 で割り忘れる", (p[0] * 10**6 / (sp.sqrt(3) * p[1] * 1000)) / p[2]),
                    ("定格基準電流 In のまま選ぶ", p[0] * 10**6 / (sp.sqrt(3) * p[1] * 1000)),
                    ("3 で割ってしまう", (p[0] * 10**6 / (3 * p[1] * 1000)) * (100 / p[2])),
                    ("半分に誤認する", (p[0] * 10**6 / (2 * sp.sqrt(3) * p[1] * 1000)) * (100 / p[2])),
                ],
                [
                    ("変流比を逆に掛けてしまう", (p[0] * 10**6 / (sp.sqrt(3) * p[1] * 1000)) * (100 / p[2]) * (p[3] / p[4])),
                    ("定格二次電流で割って一次換算倍率を誤る", (p[0] * 10**6 / (sp.sqrt(3) * p[1] * 1000)) * (100 / p[2]) / p[3]),
                    ("一次短絡電流ではなく定格電流 In を CT 換算する", (p[0] * 10**6 / (sp.sqrt(3) * p[1] * 1000)) * (p[4] / p[3])),
                    ("三相係数 √3 を落とした一次電流を CT 換算する", (p[0] * 10**6 / (p[1] * 1000)) * (100 / p[2]) * (p[4] / p[3])),
                ],
            ),
        ),
        lambda p: (
            (p[0] * 1000 / (sp.sqrt(3) * p[1])) / (p[2] / 100),
            ((p[0] * 1000 / (sp.sqrt(3) * p[1])) / (p[2] / 100)) * p[4] / p[3],
        ),
        lambda p, a: a * p[4] / p[3],
        lambda idx, v: (
            (
                Lesson(
                    "小問(a)では基準容量 Sb [MVA]・基準線間電圧 Vn [kV]・%Z [%] から三相対称短絡電流 Is を求める点を確認する。",
                    "基準電流 In ＝ Sb ÷ (√3 × Vn) [kA] を求め、小数にした %Z÷100 で割って Is ＝ In ÷ (%Z÷100) [kA] を出す。",
                    "MVA ÷ kV ＝ kA なので、無次元の zpu ＝ %Z÷100 で割るとそのまま短絡電流 [kA] になる。",
                    "故障前電圧が基準電圧 Vn に等しい対称三相完全短絡の場合。",
                    "①三相の係数 √3 を落とさない。②%Z を 100 で割り忘れて 1/100 にしない。③基準電流 In のまま選ばない。",
                    "基準容量での定格電流 In を単位法インピーダンス zpu ＝ %Z/100 で割ると、三相完全短絡時の対称短絡電流実効値 Is が直接求まる。",
                ),
                lambda l: (
                    (i_n := l.line("In", "系統基準電流 Sb÷(√3×Vn)", v[0] / (RT3 * v[1]), "kA", step_text="MVA ÷ kV ＝ kA より基準電流 In [kA] を求める。")),
                    (zpu := l.line("zpu", "単位法インピーダンス %Z÷100", v[2] / T(100), "", step_text="%Z を 100 で割り、単位法インピーダンス zpu に直す。")),
                    l.line("Is", "三相対称短絡電流実効値", i_n / zpu, "kA", step_text="基準電流 In [kA] を zpu で割り、対称短絡電流 Is [kA] を求める。"),
                )[-1],
                1000,
            )
            if idx == 0
            else (
                Lesson(
                    "小問(b)では小問(a)の未丸め一次短絡電流 Is [A] に CT の縮小倍率（二次定格÷一次定格）を掛けて二次電流 I2s を求める点を確認する。",
                    "未丸めの一次短絡電流 Is [A] に CT 縮小比 k ＝ I2n ÷ I1n を掛けて I2s ＝ Is × k [A] を計算する。",
                    "Is [kA] × 1000 ＝ Is [A]、さらに無次元の CT 縮小比を掛けるとそのまま二次電流 [A] になる。",
                    "理想変流器（CT 飽和無視）として定格変流比がそのまま適用できる場合。",
                    "①変流比を逆向きに掛けない。②二次定格電流（5 A）を掛け忘れて 1/I1n だけにしない。③短絡電流ではなく定格電流 In を換算しない。",
                    "理想変流器は一次側の大きな短絡電流を定格比（二次定格÷一次定格）で縮小して保護継電器側へ伝える。",
                ),
                lambda l: (
                    (i_s := l.line("IsA", "A単位の未丸め一次短絡電流", (v[0] * T(1000) / (RT3 * v[1])) / (v[2] / T(100)), "A", step_text="未丸めの一次短絡電流 IsA [A] を確認する。")),
                    (kct := l.line("kct", "CTの二次縮小倍率 I2n÷I1n", v[4] / v[3], "", step_text="定格二次電流を定格一次電流で割り、縮小倍率 kct を求める。")),
                    l.line("I2s", "CT二次側に流れる短絡電流", i_s * kct, "A", step_text="一次短絡電流 IsA [A] に kct を掛け、CT 二次電流 I2s [A] を求める。"),
                )[-1],
                1,
            )
        ),
    )

    # --- THEORY B (+5 families -> total 12 Theory B families!) ---
    add(
        "theory", "thx_b_series_rlc_pair", "ac",
        ("i_rms_a", "p_w"), ("series_rlc_current", "series_rlc_active_power"),
        (("100", "12", "25", "16"), ("120", "16", "28", "16"), ("200", "15", "30", "10")),
        "実効値 V＝{0} V の正弦波交流電源に、抵抗 R＝{1} Ω、誘導性リアクタンス XL＝{2} Ω、容量性リアクタンス XC＝{3} Ω を直列に接続した。",
        (
            "(a) この直列回路を流れる電流の実効値 I はいくらか。",
            "(b) この直列回路全体で消費される有効電力 P はいくらか。",
        ),
        lambda p: (
            (
                p[0] / sp.sqrt(p[1] ** 2 + (p[2] - p[3]) ** 2),
                (p[0] / sp.sqrt(p[1] ** 2 + (p[2] - p[3]) ** 2)) ** 2 * p[1],
            ),
            (
                [
                    ("XL と XC を足してしまう", p[0] / sp.sqrt(p[1] ** 2 + (p[2] + p[3]) ** 2)),
                    ("Z ＝ R＋(XL−XC) と単純加算する", p[0] / (p[1] + abs(p[2] - p[3]))),
                    ("リアクタンスを無視して V/R とする", p[0] / p[1]),
                    ("最大値（√2倍）を答える", sp.sqrt(2) * p[0] / sp.sqrt(p[1] ** 2 + (p[2] - p[3]) ** 2)),
                    ("Z ＝ R＋XL＋XC と全部足す", p[0] / (p[1] + p[2] + p[3])),
                    ("半分に誤認する", p[0] / (2 * sp.sqrt(p[1] ** 2 + (p[2] - p[3]) ** 2))),
                ],
                [
                    ("皮相電力 V×I を有効電力と取り違える", p[0] * (p[0] / sp.sqrt(p[1] ** 2 + (p[2] - p[3]) ** 2))),
                    ("無効電力 I²(XL−XC) を答える", (p[0] / sp.sqrt(p[1] ** 2 + (p[2] - p[3]) ** 2)) ** 2 * abs(p[2] - p[3])),
                    ("リアクタンスを無視して V²/R とする", p[0] ** 2 / p[1]),
                    ("I×R（抵抗電圧降下）を電力と誤認する", (p[0] / sp.sqrt(p[1] ** 2 + (p[2] - p[3]) ** 2)) * p[1]),
                    ("有効電力を半分に誤認する", (p[0] / sp.sqrt(p[1] ** 2 + (p[2] - p[3]) ** 2)) ** 2 * p[1] / 2),
                    ("I²(XL+XC) のように誤って計算する", (p[0] / sp.sqrt(p[1] ** 2 + (p[2] + p[3]) ** 2)) ** 2 * p[1]),
                ],
            ),
        ),
        lambda p: (
            p[0] / sp.sqrt(p[1] ** 2 + (p[2] - p[3]) ** 2),
            p[0] ** 2 * p[1] / (p[1] ** 2 + (p[2] - p[3]) ** 2),
        ),
        lambda p, a: a ** 2 * p[1],
        lambda idx, v: (
            (
                Lesson(
                    "小問(a)では直列 RLC 回路の合成リアクタンス X ＝ XL − XC からインピーダンス大きさ Z ＝ √(R²＋X²) を求め、電流実効値 I ＝ V÷Z を出す点を確認する。",
                    "合成リアクタンス X ＝ XL − XC [Ω] と Z ＝ √(R² ＋ X²) [Ω] を求め、I ＝ V ÷ Z [A] を計算する。",
                    "V ÷ Ω ＝ A でそのまま電流実効値が求まる。",
                    "R・L・C がすべて直列の正弦波定常交流回路の場合。",
                    "①XL と XC は逆位相なので足さずに差 (XL − XC) を取る。②Z ＝ R ＋ |X| と単純和にしない。③実効値に √2 を掛けない。",
                    "直列回路ではコイルとコンデンサのリアクタンスが打ち消し合って正味 X ＝ XL − XC になり、抵抗 R と直角合成した Z で電源電圧を割ると電流が求まる。",
                ),
                lambda l: (
                    (x := l.line("X", "合成リアクタンス XL−XC", v[2] - v[3], "Ω", step_text="誘導性と容量性は逆位相なので XL − XC で合成リアクタンス X [Ω] を求める。")),
                    (z := l.line("Z", "直列インピーダンスの大きさ", (v[1].sq() + x.sq()).root(), "Ω", step_text="√(R² ＋ X²) により直列インピーダンス大きさ Z [Ω] を求める。")),
                    l.line("I", "回路電流の実効値", v[0] / z, "A", step_text="電源電圧 V [V] をインピーダンス大きさ Z [Ω] で割り、電流実効値 I [A] を求める。"),
                )[-1],
                1,
            )
            if idx == 0
            else (
                Lesson(
                    "小問(b)では直列回路で有効電力を消費するのは抵抗 R だけであるため、未丸めの電流実効値 I を用いて P ＝ I² × R を求める点を確認する。",
                    "未丸めの電流 I ＝ V ÷ √(R²＋(XL−XC)²) [A] を2乗し、抵抗 R [Ω] を掛けて有効電力 P ＝ I² × R [W] を計算する。",
                    "A² × Ω ＝ W となり、そのまま有効電力 [W] が求まる。",
                    "理想コイルと理想コンデンサは有効電力を消費せず、抵抗 R のみがジュール熱を消費する場合。",
                    "①皮相電力 V×I や無効電力 I²|XL−XC| と取り違えない。②リアクタンスを無視して V²/R にしない。③小問(a)の3桁丸め値ではなく未丸めの I を使う。",
                    "直列回路では3素子に同じ電流 I が流れるが、有効電力を消費するのは抵抗 R だけなので P ＝ I²R で回路全体の有効電力が決まる。",
                ),
                lambda l: (
                    (x := l.line("X", "合成リアクタンス XL−XC", v[2] - v[3], "Ω", step_text="合成リアクタンス X ＝ XL − XC [Ω] を確認する。")),
                    (z := l.line("Z", "直列インピーダンスの大きさ", (v[1].sq() + x.sq()).root(), "Ω", step_text="直列インピーダンス大きさ Z ＝ √(R² ＋ X²) [Ω] を確認する。")),
                    (cur := l.line("I", "未丸めの回路電流実効値", v[0] / z, "A", step_text="未丸めの電流実効値 I ＝ V ÷ Z [A] を求める。")),
                    l.line("P", "回路の有効電力 I²×R", cur.sq() * v[1], "W", step_text="A² × Ω ＝ W より I² × R で有効電力 P [W] を求める。"),
                )[-1],
                1,
            )
        ),
    )

    add(
        "theory", "thx_b_ac_power_tri_pair", "ac",
        ("s_va", "p_w"), ("single_phase_apparent_s", "single_phase_active_p"),
        (("100", "15", "0.8"), ("200", "12", "0.75"), ("120", "18", "0.85")),
        "単相交流負荷に実効電圧 V＝{0} V を加えたところ、実効電流 I＝{1} A が流れ、遅れ力率は cosφ＝{2} であった。",
        (
            "(a) この負荷の皮相電力 S はいくらか。",
            "(b) この負荷が消費する有効電力 P はいくらか。",
        ),
        lambda p: (
            (p[0] * p[1], p[0] * p[1] * p[2]),
            (
                [
                    ("力率を掛けて有効電力を答える", p[0] * p[1] * p[2]),
                    ("力率で割ってしまう", p[0] * p[1] / p[2]),
                    ("三相係数 √3 を誤って掛ける", sp.sqrt(3) * p[0] * p[1]),
                    ("無効率 sinφ を掛けて無効電力を答える", p[0] * p[1] * sp.sqrt(1 - p[2] ** 2)),
                ],
                [
                    ("皮相電力 V×I のまま答える", p[0] * p[1]),
                    ("力率で割ってしまう", p[0] * p[1] / p[2]),
                    ("sinφ を掛けて無効電力を答える", p[0] * p[1] * sp.sqrt(1 - p[2] ** 2)),
                    ("三相係数 √3 を誤って掛ける", sp.sqrt(3) * p[0] * p[1] * p[2]),
                    ("三相の 3 倍を誤って掛ける", 3 * p[0] * p[1] * p[2]),
                ],
            ),
        ),
        lambda p: (p[0] * p[1], p[0] * p[1] * p[2]),
        lambda p, a: a * p[2],
        lambda idx, v: (
            (
                Lesson(
                    "小問(a)では力率を掛ける前の単相「皮相電力 S ＝ V × I」が問われている点を確認する。",
                    "実効電圧 V [V] と実効電流 I [A] をそのまま掛けて皮相電力 S ＝ V × I [VA]（1000 VA 以上は kVA 表示）を求める。",
                    "実効値の V × A ＝ VA であり、単相なので √3 は不要。",
                    "単相正弦波交流で電圧・電流とも実効値で与えられている場合。",
                    "①力率 cosφ を掛けて有効電力にしない。②単相なのに三相の係数 √3 を掛けない。③sinφ を掛けて無効電力にしない。",
                    "皮相電力 S は電源が負荷へ供給する見かけの電力容量で、単相では実効電圧と実効電流の単純な積 V×I で定義される。",
                ),
                lambda l: (
                    l.line("S", "単相負荷の皮相電力 V×I", v[0] * v[1], "VA", step_text="実効電圧 V [V] と実効電流 I [A] を掛け、皮相電力 S [VA]（1000 VA 以上は kVA 表示）を求める。"),
                    l.line("Sk", "kVAに換算した皮相電力", v[0] * v[1] / T(1000), "kVA", step_text="1 kVA ＝ 1000 VA の単位換算として kVA 表記 Sk を確認する。"),
                )[-1],
                1000,
            )
            if idx == 0
            else (
                Lesson(
                    "小問(b)では皮相電力 S [VA] に力率 cosφ を掛けて「有効電力 P ＝ S × cosφ [W]」を求める点を確認する。",
                    "未丸めの皮相電力 S ＝ V × I [VA] に力率 cosφ を掛けて有効電力 P ＝ S × cosφ [W]（1000 W 以上は kW 表示）を計算する。",
                    "VA × 力率（無次元）＝ W となり、1 kW ＝ 1000 W で換算する。",
                    "単相正弦波交流負荷で実効値と力率 cosφ が与えられている場合。",
                    "①力率を掛け忘れて皮相電力のままにしたり、逆に力率で割らない。②sinφ を使って無効電力と取り違えない。③三相の √3 を掛けない。",
                    "皮相電力 S のうち実際に仕事・熱として消費される割合が力率 cosφ であるため、有効電力は P ＝ S×cosφ となる。",
                ),
                lambda l: (
                    (s_va := l.line("S", "未丸めの皮相電力 V×I", v[0] * v[1], "VA", step_text="未丸めの皮相電力 S ＝ V × I [VA] を求める。")),
                    l.line("P", "単相負荷の有効電力 S×cosφ", s_va * v[2], "W", step_text="皮相電力 S [VA] に力率 cosφ を掛け、有効電力 P [W]（1000 W 以上は kW 表示）を求める。"),
                )[-1],
                1,
            )
        ),
    )

    add(
        "theory", "thx_b_emitter_bias_pair", "electronics",
        ("i_rms_a", "ic"), ("emitter_bias_ie", "emitter_bias_ic"),
        (("2.7", "0.7", "1.0", "99"), ("3.2", "0.7", "1.25", "49"), ("3.7", "0.7", "1.5", "19")),
        "NPN トランジスタのエミッタバイアス回路で、ベース電位が VB＝{0} V に固定され、ベース・エミッタ間電圧 VBE＝{1} V、エミッタ抵抗 RE＝{2} kΩ、直流電流増幅率 β＝{3} で能動領域動作している。",
        (
            "(a) エミッタ抵抗 RE を流れるエミッタ電流 IE はいくらか。",
            "(b) このときのコレクタ電流 IC はいくらか。",
        ),
        lambda p: (
            (
                (p[0] - p[1]) / (p[2] * 1000),
                ((p[0] - p[1]) / (p[2] * 1000)) * p[3] / (p[3] + 1),
            ),
            (
                [
                    ("VBE を引き忘れる", p[0] / (p[2] * 1000)),
                    ("VBE を足してしまう", (p[0] + p[1]) / (p[2] * 1000)),
                    ("ベース電流 IB ＝ IE/(β+1) を答える", (p[0] - p[1]) / (p[2] * 1000 * (p[3] + 1))),
                    ("VBE だけで割ってしまう", p[1] / (p[2] * 1000)),
                ],
                [
                    ("ベース電流 IB ＝ IE/(β+1) を答える", (p[0] - p[1]) / (p[2] * 1000 * (p[3] + 1))),
                    ("VBE を引き忘れて IC を計算する", (p[0] / (p[2] * 1000)) * p[3] / (p[3] + 1)),
                    ("β 倍にして過大な値にする", ((p[0] - p[1]) / (p[2] * 1000)) * p[3]),
                    ("VBE を足して IC を計算する", ((p[0] + p[1]) / (p[2] * 1000)) * p[3] / (p[3] + 1)),
                ],
            ),
        ),
        lambda p: (
            (p[0] - p[1]) / (p[2] * 1000),
            ((p[0] - p[1]) / (p[2] * 1000)) * p[3] / (p[3] + 1),
        ),
        lambda p, a: a * p[3] / (p[3] + 1),
        lambda idx, v: (
            (
                Lesson(
                    "小問(a)では固定ベース電位 VB から VBE を引いたエミッタ電位 VE を求め、RE で割ってエミッタ電流 IE を出す点を確認する。",
                    "エミッタ電位 VE ＝ VB − VBE [V] を求め、RE [kΩ] で割って IE ＝ VE ÷ RE [mA] を計算する。",
                    "V ÷ kΩ ＝ mA となるため、RE が kΩ のまま mA 単位で求まる。",
                    "NPN トランジスタが能動領域で動作し、ベース電位 VB が一定に保たれている場合。",
                    "①VBE を引き忘れて VB÷RE にしたり、逆に VB＋VBE にしない。②ベース電流 IB ＝ IE÷(β＋1) と取り違えない。",
                    "能動領域ではエミッタ電位がベース電位より VBE だけ低くなるため、RE の両端電圧 VE ＝ VB − VBE からエミッタ電流 IE が一意に決まる。",
                ),
                lambda l: (
                    (ve := l.line("VE", "エミッタ電位 VB−VBE", v[0] - v[1], "V", step_text="ベース電位 VB から VBE を引き、エミッタ電位 VE [V] を求める。")),
                    l.line("IE", "mA単位のエミッタ電流", ve / v[2], "mA", step_text="V ÷ kΩ ＝ mA より VE を RE [kΩ] で割り、エミッタ電流 IE [mA] を求める。"),
                )[-1],
                sp.Rational(1, 1000),
            )
            if idx == 0
            else (
                Lesson(
                    "小問(b)ではエミッタ電流 IE とコレクタ電流 IC の関係 IC ＝ α×IE ＝ [β÷(β＋1)]×IE を用いる点を確認する。",
                    "直流ベース接地電流増幅率 α ＝ β ÷ (β ＋ 1) を求め、未丸めの IE [mA] に掛けて IC ＝ α × IE [mA] を計算する。",
                    "α は無次元（1 未満）なので、IE [mA] に掛けるとそのまま mA 単位のコレクタ電流 IC が求まる。",
                    "能動領域で IE ＝ IB ＋ IC ＝ (β＋1)IB かつ IC ＝ βIB が成り立つ場合。",
                    "①IE を IB と取り違えて β 倍しない（IC は IE よりわずかに小さい）。②ベース電流 IB ＝ IE÷(β＋1) を選ばない。③VBE の引き忘れに注意する。",
                    "エミッタ電流 IE はコレクタ電流 IC とベース電流 IB の和であるため、コレクタ側へ抜ける割合は α ＝ β÷(β＋1) となる。",
                ),
                lambda l: (
                    (ve := l.line("VE", "エミッタ電位 VB−VBE", v[0] - v[1], "V", step_text="エミッタ電位 VE ＝ VB − VBE [V] を確認する。")),
                    (ie := l.line("IE", "未丸めのエミッタ電流", ve / v[2], "mA", step_text="未丸めのエミッタ電流 IE ＝ VE ÷ RE [mA] を求める。")),
                    (alpha := l.line("α", "ベース接地電流増幅率 β÷(β＋1)", v[3] / (v[3] + T(1)), "", step_text="β ÷ (β ＋ 1) により電流比率 α を求める。")),
                    l.line("IC", "mA単位のコレクタ電流", ie * alpha, "mA", step_text="エミッタ電流 IE [mA] に α を掛け、コレクタ電流 IC [mA] を求める。"),
                )[-1],
                sp.Rational(1, 1000),
            )
        ),
    )

    add(
        "theory", "thx_b_dc_series_parallel_pair", "dc",
        ("i_rms_a", "vout"), ("dc_ladder_source_i", "dc_ladder_branch_v"),
        (("36", "5", "12", "6"), ("48", "4", "12", "24"), ("60", "5", "15", "10")),
        "直流電源 E＝{0} V に直列抵抗 R1＝{1} Ω をつなぎ、その先に抵抗 R2＝{2} Ω と R3＝{3} Ω の並列回路を接続した。",
        (
            "(a) 電源から回路全体へ流れ出す直流電流 I はいくらか。",
            "(b) 並列回路（R2・R3）の両端に加わる電圧 Vp はいくらか。",
        ),
        lambda p: (
            (
                p[0] / (p[1] + p[2] * p[3] / (p[2] + p[3])),
                p[0] - p[1] * (p[0] / (p[1] + p[2] * p[3] / (p[2] + p[3]))),
            ),
            (
                [
                    ("3抵抗をすべて直列和として計算", p[0] / (p[1] + p[2] + p[3])),
                    ("R1 を無視して並列部だけで割る", p[0] / (p[2] * p[3] / (p[2] + p[3]))),
                    ("R3 を無視して R1+R2 で割る", p[0] / (p[1] + p[2])),
                    ("R1 だけで割る", p[0] / p[1]),
                    ("R2 を無視して R1+R3 で割る", p[0] / (p[1] + p[3])),
                ],
                [
                    ("R1 の電圧降下 I×R1 を選んでしまう", p[1] * (p[0] / (p[1] + p[2] * p[3] / (p[2] + p[3])))),
                    ("電源電圧 E をそのまま選ぶ", p[0]),
                    ("R3 を無視して R2 だけで分圧する", p[0] * p[2] / (p[1] + p[2])),
                    ("R2 を無視して R3 だけで分圧する", p[0] * p[3] / (p[1] + p[3])),
                    ("並列部電圧を半分と誤認する", (p[0] - p[1] * (p[0] / (p[1] + p[2] * p[3] / (p[2] + p[3])))) / 2),
                ],
            ),
        ),
        lambda p: (
            p[0] / (p[1] + p[2] * p[3] / (p[2] + p[3])),
            p[0] * (p[2] * p[3] / (p[2] + p[3])) / (p[1] + p[2] * p[3] / (p[2] + p[3])),
        ),
        lambda p, a: p[0] - a * p[1],
        lambda idx, v: (
            (
                Lesson(
                    "小問(a)では R2・R3 の並列合成抵抗 Rp を出してから R1 と直列加算し、全電流 I ＝ E ÷ Rtot を求める点を確認する。",
                    "並列合成抵抗 Rp ＝ R2×R3÷(R2＋R3) [Ω] に R1 を足して Rtot ＝ R1 ＋ Rp [Ω] を求め、I ＝ E ÷ Rtot [A] を計算する。",
                    "すべて Ω と V でそろっているため、V ÷ Ω ＝ A がそのまま求まる。",
                    "理想直流電圧源と純抵抗3個からなる直並列直流回路の場合。",
                    "①3抵抗を単純直列 R1＋R2＋R3 にしない。②R1 や R3 を無視して合成しない。",
                    "並列の2本を1本の等価抵抗 Rp に置き換えると、電源に対して R1 と Rp の単純な直列回路になり、オームの法則で全電流 I が求まる。",
                ),
                lambda l: (
                    (rp := l.line("Rp", "R2とR3の並列合成抵抗", v[2] * v[3] / (v[2] + v[3]), "Ω", step_text="並列接続の R2 と R3 を積÷和で合成し、Rp [Ω] を求める。")),
                    (rt := l.line("Rtot", "回路全体の合成抵抗 R1＋Rp", v[1] + rp, "Ω", step_text="直列抵抗 R1 に並列合成抵抗 Rp を足し、全合成抵抗 Rtot [Ω] を求める。")),
                    l.line("I", "電源から流れる全直流電流", v[0] / rt, "A", step_text="電源電圧 E [V] を全合成抵抗 Rtot [Ω] で割り、全電流 I [A] を求める。"),
                )[-1],
                1,
            )
            if idx == 0
            else (
                Lesson(
                    "小問(b)では並列部の両端電圧 Vp が E − I×R1（＝ I×Rp）で求まる点を確認する。",
                    "未丸めの全電流 I [A] に R1 を掛けた電圧降下 VR1 ＝ I×R1 [V] を電源電圧 E から引き、並列部電圧 Vp ＝ E − VR1 [V] を求める。",
                    "A × Ω ＝ V なので、そのまま電源電圧 [V] から差し引ける。",
                    "直列抵抗 R1 と並列部 Rp に電源電圧 E が分圧される直流回路の場合。",
                    "①直列抵抗 R1 の電圧降下 VR1 を並列部電圧と取り違えない（必ず E − VR1 ＝ I×Rp）。②片方の並列抵抗を無視して分圧しない。",
                    "電源電圧 E は直列抵抗 R1 での降下 VR1 と並列部の電圧 Vp に分かれるため、E から VR1 を引けば並列部両端の電圧 Vp が求まる。",
                ),
                lambda l: (
                    (rp := l.line("Rp", "R2とR3の並列合成抵抗", v[2] * v[3] / (v[2] + v[3]), "Ω", step_text="並列合成抵抗 Rp [Ω] を確認する。")),
                    (cur := l.line("I", "未丸めの全直流電流", v[0] / (v[1] + rp), "A", step_text="未丸めの全電流 I ＝ E ÷ (R1 ＋ Rp) [A] を求める。")),
                    (vr1 := l.line("VR1", "直列抵抗 R1 の電圧降下", cur * v[1], "V", step_text="全電流 I [A] に R1 [Ω] を掛け、電圧降下 VR1 [V] を求める。")),
                    l.line("Vp", "並列部両端の端子電圧", v[0] - vr1, "V", step_text="電源電圧 E から VR1 を引き、並列部の端子電圧 Vp [V] を求める。"),
                )[-1],
                1,
            )
        ),
    )

    add(
        "theory", "thx_b_star_rl_pair", "three_phase",
        ("i_rms_a", "p_w"), ("star_rl_line_i", "star_rl_total_p"),
        (("200", "12", "16"), ("220", "15", "20"), ("400", "24", "18")),
        "線間実効電圧 V＝{0} V の対称三相交流電源に、1相あたり抵抗 R＝{1} Ω と誘導性リアクタンス XL＝{2} Ω の直列インピーダンスを平衡 Y 結線で接続した。",
        (
            "(a) 電源から負荷へ流れる線電流の実効値 I はいくらか。",
            "(b) この平衡 Y 負荷全体が消費する三相合計の有効電力 P はいくらか。",
        ),
        lambda p: (
            (
                (p[0] / sp.sqrt(3)) / sp.sqrt(p[1] ** 2 + p[2] ** 2),
                3 * ((p[0] / sp.sqrt(3)) / sp.sqrt(p[1] ** 2 + p[2] ** 2)) ** 2 * p[1],
            ),
            (
                [
                    ("線間電圧を √3 で割り忘れる", p[0] / sp.sqrt(p[1] ** 2 + p[2] ** 2)),
                    ("Z ＝ R＋XL と単純加算する", (p[0] / sp.sqrt(3)) / (p[1] + p[2])),
                    ("リアクタンスを無視して Vp/R とする", (p[0] / sp.sqrt(3)) / p[1]),
                    ("Δ 結線と取り違えて √3 倍する", sp.sqrt(3) * p[0] / sp.sqrt(p[1] ** 2 + p[2] ** 2)),
                    ("Δ 結線と取り違えて 3 倍する", 3 * p[0] / sp.sqrt(p[1] ** 2 + p[2] ** 2)),
                ],
                [
                    ("1相分の有効電力だけで止める（3倍忘れ）", ((p[0] / sp.sqrt(3)) / sp.sqrt(p[1] ** 2 + p[2] ** 2)) ** 2 * p[1]),
                    ("Δ 結線と取り違えて 3 倍大きくする", 9 * ((p[0] / sp.sqrt(3)) / sp.sqrt(p[1] ** 2 + p[2] ** 2)) ** 2 * p[1]),
                    ("無効電力を求めてしまう", 3 * ((p[0] / sp.sqrt(3)) / sp.sqrt(p[1] ** 2 + p[2] ** 2)) ** 2 * p[2]),
                    ("皮相電力を求めてしまう", 3 * (p[0] / sp.sqrt(3)) * ((p[0] / sp.sqrt(3)) / sp.sqrt(p[1] ** 2 + p[2] ** 2))),
                    ("リアクタンスを無視して V²/R とする", p[0] ** 2 / p[1]),
                ],
            ),
        ),
        lambda p: (
            p[0] / (sp.sqrt(3) * sp.sqrt(p[1] ** 2 + p[2] ** 2)),
            p[0] ** 2 * p[1] / (p[1] ** 2 + p[2] ** 2),
        ),
        lambda p, a: 3 * a ** 2 * p[1],
        lambda idx, v: (
            (
                Lesson(
                    "小問(a)では平衡 Y 結線なので相電圧 Vp ＝ V÷√3 を1相インピーダンス大きさ Z ＝ √(R²＋XL²) で割って線電流 I を求める点を確認する。",
                    "Z ＝ √(R² ＋ XL²) [Ω] と相電圧 Vp ＝ V ÷ √3 [V] を求め、線電流 I ＝ Vp ÷ Z [A]（Y 結線では線電流＝相電流）を計算する。",
                    "V ÷ Ω ＝ A なので、実効値の線電流 I [A] がそのまま求まる。",
                    "対称三相電源に平衡 Y 結線の RL 直列負荷を接続した場合。",
                    "①線間電圧を √3 で割り忘れない（Y 結線の相電圧は V/√3）。②Z ＝ R＋XL と単純加算したり、XL を無視しない。③Δ 結線と取り違えて √3 倍しない。",
                    "Y 結線の各相には相電圧 V/√3 が加わり、1相インピーダンス Z ＝ √(R²＋XL²) で決まる相電流がそのまま線電流になる。",
                ),
                lambda l: (
                    (z := l.line("Z", "1相のインピーダンス大きさ", (v[1].sq() + v[2].sq()).root(), "Ω", step_text="√(R² ＋ XL²) により1相インピーダンス大きさ Z [Ω] を求める。")),
                    (vp := l.line("Vp", "Y結線の相電圧 V÷√3", v[0] / RT3, "V", step_text="線間電圧 V [V] を √3 で割り、相電圧 Vp [V] を求める。")),
                    l.line("I", "線電流の実効値", vp / z, "A", step_text="相電圧 Vp [V] を Z [Ω] で割り、線電流実効値 I [A] を求める。"),
                )[-1],
                1,
            )
            if idx == 0
            else (
                Lesson(
                    "小問(b)では小問(a)の未丸め線電流 I を用い、3相すべての抵抗で消費される有効電力 P ＝ 3 × I² × R を求める点を確認する。",
                    "1相あたりの有効電力 Pp ＝ I² × R [W] を求め、3相分を合計して P ＝ 3 × Pp [W]（1000 W 以上は kW 表示）を計算する。",
                    "A² × Ω ＝ W なので、3倍してそのまま三相合計の有効電力 [W] が求まる。",
                    "平衡 Y 結線で3相すべての抵抗 R に同じ実効電流 I が流れる場合。",
                    "①1相分の I²R で止めて 3 倍し忘れない。②分子に XL を使って無効電力にしたり、Z を使って皮相電力にしない。③Δ 結線と取り違えてさらに 3 倍しない。",
                    "各相の抵抗 R で発生する有効電力は I²R であり、3相平衡のためちょうど3倍すると三相合計の有効電力になる。",
                ),
                lambda l: (
                    (z := l.line("Z", "1相のインピーダンス大きさ", (v[1].sq() + v[2].sq()).root(), "Ω", step_text="1相インピーダンス大きさ Z [Ω] を確認する。")),
                    (cur := l.line("I", "未丸めの線電流実効値", (v[0] / RT3) / z, "A", step_text="未丸めの線電流実効値 I ＝ (V÷√3) ÷ Z [A] を求める。")),
                    (pp := l.line("Pp", "1相あたりの有効電力", cur.sq() * v[1], "W", step_text="I² × R により1相分の有効電力 Pp [W] を求める。")),
                    l.line("P", "三相合計の有効電力", T(3) * pp, "W", step_text="3相分を合計して三相有効電力 P ＝ 3 × Pp [W]（1000 W 以上は kW 表示）を求める。"),
                )[-1],
                1,
            )
        ),
    )

    return specs


A_SPECS = tuple(_make_a_specs())
B_SPECS = tuple(_make_b_specs())
A_BY_KIND = {s.kind: s for s in A_SPECS}
B_BY_KIND = {s.kind: s for s in B_SPECS}


def generate_a_group(spec: AFamily, seed: int, corpus=()):
    rng = random.Random(int(_hash(["expA", spec.kind, seed])[:16], 16))
    raw = rng.choice(spec.samples)
    p = tuple(sp.Rational(x) for x in raw)
    ans, wrongs = spec.author_fn(p)
    ref = spec.verify_fn(p)
    if sp.simplify(ans - ref) != 0:
        raise ValueError(f"HOLD: independent mismatch on {spec.kind}")
    stem = spec.stem_tpl.format(*raw)
    rng.shuffle(wrongs)
    opts, ix, reasons, removed = _format_learner_five(ans, list(wrongs), rng, spec.target)
    if _blind_numeric_check(stem, raw, ans, spec.target, opts) != opts[ix]["id"]:
        raise ValueError(f"HOLD: blind mismatch on {spec.kind}")
    past = max_similarity(stem, corpus) if corpus else 0.0
    if past >= PAST_THRESHOLD:
        raise ValueError(f"HOLD: past similarity on {spec.kind}")
    lesson, build_result, scale = spec.lesson_fn([T(x) for x in raw])
    res_term = build_result(lesson)
    ex2 = lesson.finish(res_term, scale, ans, spec.target)
    validate_explanation2way(ex2, expected_kind="calculation", correct_index=ix)
    sig = _hash([spec.kind, raw, seed])
    part = dict(
        id=f"expa-{sig[:24]}",
        kind=spec.kind,
        target=spec.target,
        unit_target=spec.target,
        domain=spec.domain,
        case_fingerprint=sig,
        points=5,
        stem=stem,
        params={f"x{i}": x for i, x in enumerate(raw)},
        choices=opts,
        answer_id=opts[ix]["id"],
        answer_index=ix,
        exact_answer=str(ans),
        steps=[
            ex2["fast"]["steps"][0],
            ex2["detailed"]["steps"][-1]["math"],
            f"有効数字3桁では {format_choice(ans, spec.target)}。",
        ],
        explanation2way=ex2,
        past_score=past,
        distractor_reasons=reasons,
        removed_distractors=removed,
        verification={"sympy_visible_exact": True},
        gates=dict(
            independent="sympy_exact_reference",
            rounded_five="five_separated_3sf",
            past_similarity="below_threshold" if corpus else "not_applicable_offline",
            peer_similarity="checked_in_assembly",
            blind="exactly_one_displayed_choice",
            svg="not_required_text_calc",
        ),
        status="candidate",
        gates_passed=True,
    )
    return dict(
        id=f"major-{sig[:20]}",
        kind=spec.kind,
        family=spec.kind,
        domain=spec.domain,
        section="A",
        source_type="calculation",
        shared_stem="",
        parts=[part],
    )


def generate_b_group(spec: BPairFamily, seed: int, corpus=()):
    rng = random.Random(int(_hash(["expB", spec.kind, seed])[:16], 16))
    raw = rng.choice(spec.samples)
    p = tuple(sp.Rational(x) for x in raw)
    ans, wrongs = spec.author_fn(p)
    ref = spec.verify_fn(p)
    if any(sp.simplify(a - b) != 0 for a, b in zip(ans, ref, strict=True)):
        raise ValueError(f"HOLD: independent mismatch on {spec.kind}")
    if sp.simplify(spec.dep_fn(p, ans[0]) - ans[1]) != 0:
        raise ValueError(f"HOLD: unrounded a-to-b dependency mismatch on {spec.kind}")
    common = spec.common_tpl.format(*raw)
    parts = []
    for i, ask in enumerate(spec.asks):
        t = spec.targets[i]
        z = ans[i]
        stem = common + "\n" + ask
        wlist = list(wrongs[i])
        rng.shuffle(wlist)
        opts, ix, reasons, removed = _format_learner_five(z, wlist, rng, t)
        if _blind_numeric_check(stem, raw, z, t, opts) != opts[ix]["id"]:
            raise ValueError(f"HOLD: blind mismatch on {spec.kind}[{i}]")
        past = max_similarity(stem, corpus) if corpus else 0.0
        if past >= PAST_THRESHOLD:
            raise ValueError(f"HOLD: past similarity on {spec.kind}[{i}]")
        lesson, build_result, scale = spec.lesson_fn(i, [T(x) for x in raw])
        res_term = build_result(lesson)
        ex2 = lesson.finish(res_term, scale, z, t)
        validate_explanation2way(ex2, expected_kind="calculation", correct_index=ix)
        sig = _hash([spec.kind, i, raw, seed])
        parts.append(
            dict(
                id=f"expb-{sig[:24]}",
                kind=spec.kind,
                target=spec.skills[i],
                unit_target=t,
                skill=spec.skills[i],
                domain=spec.domain,
                case_fingerprint=sig,
                points=5,
                stem=stem,
                params={f"x{j}": x for j, x in enumerate(raw)},
                choices=opts,
                answer_id=opts[ix]["id"],
                answer_index=ix,
                exact_answer=str(z),
                steps=[
                    ex2["fast"]["steps"][0],
                    ex2["detailed"]["steps"][-1]["math"],
                    f"有効数字3桁では {format_choice(z, t)}。",
                ],
                explanation2way=ex2,
                past_score=past,
                distractor_reasons=reasons,
                removed_distractors=removed,
                verification={"sympy_visible_exact": True},
                gates=dict(
                    independent="sympy_exact_reference_and_unrounded_ab",
                    rounded_five="five_separated_3sf",
                    past_similarity="below_threshold" if corpus else "not_applicable_offline",
                    peer_similarity="checked_in_assembly",
                    blind="exactly_one_displayed_choice",
                    svg="not_required_text_calc",
                ),
                status="candidate",
                gates_passed=True,
            )
        )
    if max_similarity(parts[0]["stem"], (parts[1]["stem"],)) >= PEER_THRESHOLD:
        raise ValueError(f"HOLD: intra-B similarity on {spec.kind}")
    return dict(
        id=f"major-{_hash([spec.kind, raw, seed])[:20]}",
        kind=spec.kind,
        family=spec.kind,
        domain=spec.domain,
        section="B",
        source_type="calculation",
        shared_stem=common,
        dependency={"from": "a", "to": "b", "basis": "exact_unrounded", "verified": True},
        parts=parts,
    )
