"""Third pandapower NR SuperLU sparse-LU verified Power B family (original-only).

Balanced three-phase substation parallel two-circuit feeder supplying a balanced
star resistive load. Independently checked by:
  1. Direct SymPy circuit algebra (authoring route)
  2. Independent SymPy nodal KCL equations from the rendered SVG table
  3. pandapower Newton-Raphson AC load flow with SciPy SuperLU Jacobian residual
  4. Display-only blind solver and explanation-2way/v1 schema validator
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
from itertools import combinations
import json
import math
import random
import xml.etree.ElementTree as ET

import sympy as sp

from .bank_engineering import format_choice, parse_choice, too_close
from .bank_corpus import max_similarity
from .explanation2way import validate_explanation2way
from .practical_working import T
from .theory_bank import _format_learner_five
from .twoway_calculation import Lesson

KIND = "pw_b3_parallel_feeder_sparse"
DOMAIN = "substation"
PAST_THRESHOLD = 85.0
PEER_THRESHOLD = 92.0

HEADINGS = (
    "変電所母線電圧 Vs [kV]",
    "1号線抵抗 R1 [Ω/相]",
    "2号線抵抗 R2 [Ω/相]",
    "星形抵抗負荷 RL [Ω/相]",
)
COMMON = (
    "変電所の送電端母線から受電端母線へ、リアクタンスと並列アドミタンスを無視できる"
    "平衡三相の平行2回線（1号線・2号線）で給電し、受電端には1相あたり一定抵抗の"
    "平衡星形負荷を接続する。各諸元を表に示す。電圧はすべて線間実効値とする。"
)
ASKS = (
    "(a) 受電端母線の線間実効電圧 Vr はいくらか。",
    "(b) 平行2回線全体で消費される三相合計の線路損失 Pl はいくらか。",
)
TARGETS = ("vout", "p_w")
SKILLS = ("parallel_feeder_receiving_v", "parallel_feeder_loss_w")

SAMPLES = (
    ("6.6", "2", "6", "48"),
    ("6.6", "3", "6", "58"),
    ("11", "4", "12", "97"),
    ("22", "6", "12", "196"),
    ("33", "6", "18", "120"),
    ("66", "10", "15", "200"),
)


def _hash(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _figure(headings, values):
    w = 560
    c = w // len(headings)
    r = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 88" width="{w}" height="88" '
        'role="img" aria-label="平行2回線送電諸元表">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<rect x="4" y="4" width="{w-8}" height="80" fill="none" stroke="#1f2937" stroke-width="1.5"/>',
        f'<line x1="4" y1="42" x2="{w-4}" y2="42" stroke="#1f2937" stroke-width="1.2"/>',
    ]
    for i, (h, v) in enumerate(zip(headings, values, strict=True)):
        x = i * c
        if i:
            r.append(f'<line x1="{x}" y1="4" x2="{x}" y2="84" stroke="#cbd5e1" stroke-width="1"/>')
        r.append(
            f'<text x="{x+c//2}" y="27" text-anchor="middle" font-size="11.5" '
            f'font-family="sans-serif" fill="#111827">{h}</text>'
        )
        r.append(
            f'<text x="{x+c//2}" y="68" text-anchor="middle" font-size="14" font-weight="700" '
            f'font-family="sans-serif" fill="#0f172a">{v}</text>'
        )
    return "".join(r) + "</svg>"


def _read_table(svg, headings):
    root = ET.fromstring(svg)
    texts = [
        (el.text or "").strip()
        for el in root.iter()
        if el.tag.endswith("text") and (el.text or "").strip()
    ]
    n = len(headings)
    if len(texts) != 2 * n or tuple(texts[::2]) != headings:
        raise ValueError("HOLD: unreadable SVG table")
    return tuple(sp.Rational(x) for x in texts[1::2])


def _guard(p):
    vs, r1, r2, rl = p
    if any(x <= 0 for x in p) or r1 == r2:
        raise ValueError("HOLD: invalid parallel feeder parameters")
    rp = r1 * r2 / (r1 + r2)
    if not (sp.Rational(1, 50) <= rp / rl <= sp.Rational(1, 4)):
        raise ValueError("HOLD: unrealistic parallel feeder voltage drop ratio")


def _author(p):
    vs_kv, r1, r2, rl = p
    vs = vs_kv * 1000
    rp = r1 * r2 / (r1 + r2)
    vr = vs * rl / (rp + rl)
    ploss = (vs - vr) ** 2 / rp
    # Distinct physically grounded distractors for (a) Vr and (b) Ploss.
    wrong_a = [
        ("直列合成抵抗 R1+R2 で電圧降下を計算", vs * rl / (r1 + r2 + rl)),
        ("1号線のみ運転として計算", vs * rl / (r1 + rl)),
        ("2号線のみ運転として計算", vs * rl / (r2 + rl)),
        ("送電端電圧をそのまま採用", vs),
        ("線間電圧を √3 で割った相電圧を答える", vr / sp.sqrt(3)),
        ("電圧降下 ΔV だけを答える", vs - vr),
    ]
    wrong_b = [
        ("1相分の線路損失だけで止める（3倍忘れ）", ploss / 3),
        ("1号線のみの単独損失として計算", (vs - vs * rl / (r1 + rl)) ** 2 / r1),
        ("直列合成抵抗 R1+R2 を用いて損失を計算", (vs - vs * rl / (r1 + r2 + rl)) ** 2 / (r1 + r2)),
        ("負荷消費電力 Vr²/RL を線路損失と取り違える", vr ** 2 / rl),
        ("線路損失を2回線分で二重に2倍する", 2 * ploss),
        ("送電端電圧を直接 Rp に掛けて計算", vs ** 2 / (rp + rl)),
    ]
    return (vr, ploss), (wrong_a, wrong_b)


def _independent_nodal(p):
    """Independent SymPy nodal KCL at bus R on per-phase equivalent circuit."""
    vs_kv, r1, r2, rl = p
    vs_p = vs_kv * 1000 / sp.sqrt(3)
    vr_p = sp.Symbol("vr_p")
    # KCL at receiving phase node: (vr_p - vs_p)/r1 + (vr_p - vs_p)/r2 + vr_p/rl = 0
    sol_vr_p = next(iter(sp.linsolve([(vr_p - vs_p) / r1 + (vr_p - vs_p) / r2 + vr_p / rl], (vr_p,))))[0]
    i1 = (vs_p - sol_vr_p) / r1
    i2 = (vs_p - sol_vr_p) / r2
    vr_ll = sp.simplify(sol_vr_p * sp.sqrt(3))
    ploss_3ph = sp.simplify(3 * (i1 ** 2 * r1 + i2 ** 2 * r2))
    return vr_ll, ploss_3ph


@lru_cache(maxsize=16)
def grid_certificate(raw):
    """Independent pandapower NR AC load flow + SciPy SuperLU Jacobian residual check."""
    import numpy as np
    import pandapower as pp
    from scipy.sparse import issparse
    from scipy.sparse.linalg import splu

    vs_kv, r1, r2, rl = map(float, raw)
    net = pp.create_empty_network(sn_mva=10.0)
    b0 = pp.create_bus(net, vn_kv=vs_kv)
    b1 = pp.create_bus(net, vn_kv=vs_kv)
    pp.create_ext_grid(net, b0, vm_pu=1.0)
    pp.create_line_from_parameters(
        net, b0, b1, length_km=1.0, r_ohm_per_km=r1, x_ohm_per_km=0.0, c_nf_per_km=0.0, max_i_ka=5.0
    )
    pp.create_line_from_parameters(
        net, b0, b1, length_km=1.0, r_ohm_per_km=r2, x_ohm_per_km=0.0, c_nf_per_km=0.0, max_i_ka=5.0
    )
    pp.create_shunt(net, b1, q_mvar=0.0, p_mw=vs_kv * vs_kv / rl, vn_kv=vs_kv)
    pp.runpp(
        net,
        algorithm="nr",
        numba=False,
        lightsim2grid=False,
        init="flat",
        tolerance_mva=1e-11,
        use_umfpack=False,
        permc_spec="COLAMD",
    )
    J = net._ppc["internal"]["J"]
    n = int(net._ppc["iterations"])
    if not net.converged or n < 1 or not issparse(J) or net._options["use_umfpack"] is not False:
        raise ValueError("HOLD: no independently solved sparse network")
    rhs = np.eye(J.shape[0])
    err = float(np.linalg.norm(J @ splu(J.tocsc()).solve(rhs) - rhs, np.inf))
    if not math.isfinite(err) or err > 1e-9:
        raise ValueError("HOLD: sparse residual")
    vr_v = float(net.res_bus.vm_pu.iloc[1] * vs_kv * 1000.0)
    ploss_w = float(net.res_line.pl_mw.sum() * 1e6)
    return (vr_v, ploss_w), {
        "newton_iterations": n,
        "sparse_lu_solves": n + 1,
        "final_jacobian_residual_check": True,
        "jacobian_shape": list(J.shape),
        "residual_inf": err,
    }


def solve_visible(stem, svg, options):
    for i, ask in enumerate(ASKS):
        if stem != COMMON + "\n" + ask:
            continue
        p = _read_table(svg, HEADINGS)
        _guard(p)
        z = _independent_nodal(p)[i]
        target = TARGETS[i]
        if (
            len(options) != 5
            or any(set(c) != {"id", "text"} for c in options)
            or {x["id"] for x in options} != set("12345")
        ):
            raise ValueError("HOLD: invalid displayed choices")
        labels = [c["text"] for c in options]
        if any(format_choice(parse_choice(t, target), target) != t for t in labels) or any(
            too_close(x, y, target) for x, y in combinations(labels, 2)
        ):
            raise ValueError("HOLD: ambiguous options")
        winners = [c["id"] for c in options if c["text"] == format_choice(z, target)]
        if len(winners) != 1:
            raise ValueError("HOLD: nonunique printed answer")
        return winners[0]
    raise ValueError("HOLD: incomplete displayed conditions")


def build_2way(part_index, raw, expected, answer_index):
    vs_kv, r1, r2, rl = (T(x) for x in raw)
    if part_index == 0:
        lesson = Lesson(
            "平行2回線（1号線 R1・2号線 R2）を並列合成して1回線等価抵抗 Rp にまとめ、星形負荷 RL との分圧で受電端線間電圧 Vr を求める点を確認する。",
            "並列合成抵抗 Rp ＝ R1×R2÷(R1＋R2) [Ω/相] を求め、送電端線間電圧 Vs [kV] に分圧比 RL÷(Rp＋RL) を掛けて Vr [kV] を出す。",
            "抵抗はすべて 1相あたりの Ω/相、電圧は線間実効値 kV のまま分圧比（無次元）を掛けるだけで線間電圧 Vr [kV] が求まる。",
            "リアクタンスと並列アドミタンスを無視できる平衡三相の平行2回線と平衡星形純抵抗負荷の場合。",
            "①平行2回線を直列和 R1＋R2 と取り違えたり、1号線・2号線の片側だけで計算しない（並列合成 Rp ＝ R1R2÷(R1＋R2)）。②線間電圧 Vr をさらに √3 で割って相電圧を答えたり、電圧降下 ΔV だけで止めない。",
            "平行2回線は1相ごとに抵抗 R1 と R2 が並列につながるため等価線路抵抗 Rp は各回線より小さくなり、送電端電圧 Vs が Rp と負荷 RL に直列分圧される。",
        )
        rp = lesson.line("Rp", "平行2回線の1相あたり並列合成抵抗", r1 * r2 / (r1 + r2), "Ω", step_text="平行2回線なので積÷和で1相あたりの並列合成抵抗 Rp [Ω] を求める。")
        rtot = lesson.line("Rtot", "線路と負荷の1相あたり直列合計抵抗", rp + rl, "Ω", step_text="並列合成抵抗 Rp に負荷抵抗 RL を足し、1相の合計抵抗 Rtot [Ω] を求める。")
        vr = lesson.line("Vr", "受電端母線の線間実効電圧", vs_kv * rl / rtot, "kV", step_text="分圧比 RL÷Rtot を送電端線間電圧 Vs [kV] に掛け、受電端線間電圧 Vr [kV] を求める。")
        ex = lesson.finish(vr, 1000, expected, TARGETS[0])
    else:
        lesson = Lesson(
            "小問(a)の丸め前の受電端電圧 Vr を用い、平行2回線全体で発生する「三相合計の線路損失 Pl」を求める点を確認する。",
            "等価線路抵抗 Rp ＝ R1×R2÷(R1＋R2) と線間電圧降下 ΔV ＝ Vs − Vr [kV] から、三相合計損失 Pl ＝ ΔV² ÷ Rp [MW]（×1000 で kW）を求める。",
            "(kV)² ÷ Ω ＝ 10⁶ V² ÷ Ω ＝ MW となり、1 MW ＝ 1000 kW の換算でそのまま kW 表示に直結する。",
            "平衡三相で 1相電圧降下は ΔV/√3 のため、3 × (ΔV/√3)² ÷ Rp ＝ ΔV² ÷ Rp がそのまま三相合計損失になる場合。",
            "①3相分なのに 3 で割って1相分の損失だけで止めたり、2回線だからと等価抵抗 Rp からの損失をさらに2倍しない。②小問(a)の3桁丸め値を再代入せず未丸めの Vr を使う。③負荷消費電力 Vr²/RL と線路損失を取り違えない。",
            "1相あたりの線路損失は (ΔV/√3)²÷Rp なので、3相合計では √3 の2乗と 3 が打ち消し合い、線間電圧降下 ΔV の2乗を等価線路抵抗 Rp で割るだけで2回線合計の三相損失が求まる。",
        )
        rp = lesson.line("Rp", "平行2回線の1相あたり並列合成抵抗", r1 * r2 / (r1 + r2), "Ω", step_text="平行2回線の1相あたり並列合成抵抗 Rp ＝ R1×R2÷(R1＋R2) [Ω] を求める。")
        vr = lesson.line("Vr", "未丸めの受電端線間電圧", vs_kv * rl / (rp + rl), "kV", step_text="未丸めの分圧式により受電端線間電圧 Vr [kV] を確認する。")
        dv = lesson.line("ΔV", "送受電端の線間電圧降下 Vs−Vr", vs_kv - vr, "kV", step_text="送電端電圧 Vs から受電端電圧 Vr を引き、線間電圧降下 ΔV [kV] を求める。")
        pmw = lesson.line("PlMW", "MW単位の平行2回線三相合計線路損失", dv.sq() / rp, "MW", step_text="(kV)² ÷ Ω ＝ MW の関係から ΔV² ÷ Rp を計算し、三相合計損失 PlMW [MW] を求める。")
        pkw = lesson.line("Pl", "kWに換算した平行2回線三相合計線路損失", pmw * T(1000), "kW", step_text="1 MW ＝ 1000 kW より PlMW に 1000 を掛け、kW 単位の線路損失 Pl を求める。")
        ex = lesson.finish(pkw, 1000, expected, TARGETS[1])
    validate_explanation2way(ex, expected_kind="calculation", correct_index=answer_index)
    return ex


def generate_group(seed, corpus=(), *, sample_index=None):
    """Generate one certified B-major group with pandapower NR SuperLU + 2WAY."""
    rng = random.Random(int(_hash([KIND, seed])[:16], 16))
    raw = SAMPLES[sample_index % len(SAMPLES)] if sample_index is not None else rng.choice(SAMPLES)
    p = tuple(sp.Rational(x) for x in raw)
    _guard(p)
    svg = _figure(HEADINGS, raw)
    ans, wrongs = _author(p)
    ind = _independent_nodal(p)
    if any(sp.simplify(a - b) != 0 for a, b in zip(ans, ind, strict=True)):
        raise ValueError("HOLD: nodal solver disagrees")
    # Unrounded a-to-b dependency: Ploss = Vr * (Vs - Vr) / RL
    vs_v = p[0] * 1000
    if sp.simplify(ans[0] * (vs_v - ans[0]) / p[3] - ans[1]) != 0:
        raise ValueError("HOLD: exact a-to-b dependency inconsistent")
    pp_vals, ev = grid_certificate(raw)
    if not all(math.isclose(float(a), b, rel_tol=2e-9, abs_tol=1e-7) for a, b in zip(ans, pp_vals, strict=True)):
        raise ValueError("HOLD: pandapower sparse solve disagrees")

    parts = []
    for i, ask in enumerate(ASKS):
        t = TARGETS[i]
        z = ans[i]
        stem = COMMON + "\n" + ask
        opts, ix, reasons, removed = _format_learner_five(z, list(wrongs[i]), rng, t)
        if solve_visible(stem, svg, opts) != opts[ix]["id"]:
            raise ValueError("HOLD: blind disagrees")
        past = max_similarity(stem, corpus) if corpus else 0.0
        if past >= PAST_THRESHOLD:
            raise ValueError("HOLD: past similarity")
        ex2 = build_2way(i, raw, z, ix)
        sig = _hash([KIND, i, raw, seed])
        parts.append(
            dict(
                id="b3p-" + sig[:24],
                kind=KIND,
                target=SKILLS[i],
                unit_target=t,
                skill=SKILLS[i],
                domain=DOMAIN,
                case_fingerprint=sig,
                points=5,
                stem=stem,
                choices=opts,
                answer_id=opts[ix]["id"],
                answer_index=ix,
                exact_answer=str(z),
                steps=[
                    "表から送電端電圧・平行2回線抵抗・負荷抵抗の諸元を確認する。",
                    ex2["detailed"]["steps"][-1]["math"],
                    f"有効数字3桁では {format_choice(z, t)}。",
                ],
                explanation2way=ex2,
                svg=svg,
                past_score=past,
                distractor_reasons=reasons,
                removed_distractors=removed,
                verification={
                    "sympy_visible_exact": True,
                    "pandapower_NR_SuperLU": ev,
                },
                gates=dict(
                    independent="sympy_nodal_and_pandapower_nr_superlu",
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
        id="b3pow-" + _hash([KIND, raw, seed])[:24],
        kind=KIND,
        family=KIND,
        domain=DOMAIN,
        section="B",
        source_type="calculation",
        shared_stem=COMMON,
        dependency={"from": "a", "to": "b", "basis": "exact_unrounded", "verified": True},
        parts=parts,
    )
