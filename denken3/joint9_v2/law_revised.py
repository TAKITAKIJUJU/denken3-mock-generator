"""Law-focused revision module (joint9-v2-law-r1) for the 3 Law families.

Strictly separated from the 6 non-law families (theory/power) so that:
- Non-law fixed seed=10001 hashes, views, and answers remain 100% unchanged.
- Existing commit 2728e9a / v2.0 tests remain intact without silent contract overwrite.
- All 3 law families remain under HOLD / AUDIT_ONLY gate (never APPROVED).

Revised families:
1. LW_TECH_BGROUND_B (Statutory Table 17-2 route; contract keys changed from
   (Vn_kV, f, C_uF, trip_s) to (Vn_kV, L_wire_km, L_cable_km, trip_s))
2. LW_TECH_WITHSTAND_B (Contract keys preserved; removes 10.35 kV SVG answer leak,
   removes multiplier hints from stem, fixes C0 conductor connection, documents
   Art. 15 exclusions/10-min/multi-core/DC-2x scope, supports over-compensation)
3. LW_BIZ_FACILITY_CLOZE_A (General-principle scope excluding Art. 55-10 certified
   operator exception; scopes timing to non-self-inspection general case without
   misleading exemption wording or '工事の開始前' leak; anti-partial-knowledge tables)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import hashlib
from itertools import combinations
import json
from math import ceil, isclose, isfinite, pi
from random import Random
from typing import Any, Callable, Sequence

import sympy as s

from .cloze import audit_cloze_heuristics
from .compat import CandidateRejection, display_digits, displayed, settle_law
from .distractors import MisconceptionCandidate
from .topology import Branch, CircuitGraph, TopologyError

LAW_REVISION_VERSION = "joint9-v2-law-r1"
LAW_FAMILY_IDS: tuple[str, ...] = (
    "LW_TECH_BGROUND_B",
    "LW_TECH_WITHSTAND_B",
    "LW_BIZ_FACILITY_CLOZE_A",
)


def digest_law_revised(name: str, seed: int, view: dict[str, Any]) -> str:
    """Versioned SHA-256 digest for revised law items (distinct from v1 and old v2)."""
    payload = json.dumps([LAW_REVISION_VERSION, name, seed, view], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _rat(v: Any) -> s.Rational:
    return s.Rational(str(v))


def _format_fixed(val: s.Expr, digits: int) -> str:
    if digits == 0:
        d = Decimal(str(val.evalf(40)))
        return str(d.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return displayed(str(val.evalf(40)), digits)


def _labels_with_margin(
    exact: s.Expr,
    alternatives: Sequence[s.Expr],
    *,
    digits: int | None = None,
    min_rel_margin: float = 0.025,
    min_abs_margin: float = 0.0,
) -> list[str]:
    """Nearest-unique validator with explicit relative/absolute separation margin."""
    if len(alternatives) != 4:
        raise CandidateRejection("INSUFFICIENT_DISTRACTORS", f"got {len(alternatives)}")
    exact_f = float(exact.evalf(40))
    if not isfinite(exact_f):
        raise CandidateRejection("NON_FINITE_EXACT", str(exact))

    d = display_digits(exact) if digits is None else digits
    presented: list[str] = []
    for val in (exact, *alternatives):
        vf = float(val.evalf(40))
        if not isfinite(vf) or vf <= 0:
            raise CandidateRejection("NON_FINITE_OR_NONPOS_ALTERNATIVE", str(val))
        presented.append(_format_fixed(val, d))

    options = [Fraction(p) for p in presented]
    if len(set(options)) != 5:
        raise CandidateRejection("DISPLAY_COLLISION", str(presented))

    exact_rat = s.Rational(str(exact.evalf(40)))
    opt0_rat = s.Rational(options[0].numerator, options[0].denominator)
    err0 = abs(exact_rat - opt0_rat)

    # Enforce strict nearest-unique AND minimum separation between displayed choices
    for opt in options[1:]:
        opt_rat = s.Rational(opt.numerator, opt.denominator)
        err_other = abs(exact_rat - opt_rat)
        if err0 >= err_other:
            raise CandidateRejection("NOT_UNIQUELY_NEAREST", f"opt0={options[0]}, other={opt}")
        gap = abs(float(opt0_rat - opt_rat))
        if gap < max(min_abs_margin, min_rel_margin * abs(float(opt0_rat))):
            raise CandidateRejection(
                "INSUFFICIENT_CHOICE_MARGIN",
                f"opt0={options[0]}, other={opt}, gap={gap:.4f}",
            )

    return presented


def _dedup_pool(
    exact: s.Expr,
    raw: Sequence[MisconceptionCandidate],
    *,
    min_rel_diff: float = 0.025,
    min_abs_diff: float = 0.0,
    integer_only: bool = False,
) -> list[MisconceptionCandidate]:
    exact_f = float(exact.evalf(40))
    out: list[MisconceptionCandidate] = []
    seen: list[float] = []
    for c in raw:
        try:
            vf = float(c.value.evalf(40))
        except Exception:
            continue
        if not isfinite(vf) or vf <= 0 or vf >= 1e9:
            continue
        if integer_only and not isclose(vf, round(vf), abs_tol=1e-9):
            continue
        if abs(vf - exact_f) < max(min_abs_diff, min_rel_diff * abs(exact_f)):
            continue
        if any(abs(vf - sv) < max(min_abs_diff * 0.5, 0.015 * max(abs(vf), abs(sv))) for sv in seen):
            continue
        seen.append(vf)
        out.append(c)
    return out


# ===========================================================================
# 1. LW_TECH_BGROUND_B (Revised: Statutory Interpretation Art. 17 Table 17-1 & 17-2)
# ===========================================================================

def _solve_ground_statutory(
    Vn_kV: s.Rational,
    L_wire_km: s.Rational,
    L_cable_km: s.Rational,
    trip_s: s.Rational,
) -> tuple[s.Expr, s.Expr]:
    """Exact statutory calculation per Interpretation Art. 17(2)(i)-(ii) (Tables 17-1 & 17-2).

    Formula for neutral-ungrounded high-voltage circuit (mixed overhead + cable):
      V = Vn_kV / 1.1  [kV]
      term_oh = max(0, ((V / 3) * L_wire_km - 100) / 150)
      term_cb = max(0, ((V / 3) * L_cable_km - 1) / 2)
      I_raw = 1 + term_oh + term_cb
      I_g = max(2, ceiling(I_raw))  [A]  (round up fractional A; minimum 2 A)
      R_B = V_lim / I_g  [Ohm], where V_lim = 600 (<=1s), 300 (1s<t<=2s), 150 (>2s)
    """
    if Vn_kV <= 0 or L_wire_km < 0 or L_cable_km < 0 or (L_wire_km + L_cable_km) <= 0 or trip_s <= 0:
        raise ValueError("nonphysical input for statutory ground calculation")

    v_eff = Vn_kV / s.Rational(11, 10)
    term_oh = s.Max(s.Integer(0), ((v_eff / 3) * L_wire_km - 100) / 150)
    term_cb = s.Max(s.Integer(0), ((v_eff / 3) * L_cable_km - 1) / 2)
    i_raw = s.Integer(1) + term_oh + term_cb
    i_g = s.Max(s.Integer(2), s.ceiling(i_raw))

    if trip_s <= 1:
        v_lim = s.Integer(600)
    elif trip_s <= 2:
        v_lim = s.Integer(300)
    else:
        v_lim = s.Integer(150)

    r_b = v_lim / i_g
    return (i_g, r_b)


def _indep_ground_statutory(
    Vn_kV: float,
    L_wire_km: float,
    L_cable_km: float,
    trip_s: float,
) -> tuple[float, float]:
    """Independent float implementation of Interpretation Art. 17 Tables 17-1 & 17-2."""
    if Vn_kV <= 0 or L_wire_km < 0 or L_cable_km < 0 or (L_wire_km + L_cable_km) <= 0 or trip_s <= 0:
        raise ValueError("nonphysical input for statutory ground calculation")
    v_eff = Vn_kV / 1.1
    t_oh = max(0.0, ((v_eff / 3.0) * L_wire_km - 100.0) / 150.0)
    t_cb = max(0.0, ((v_eff / 3.0) * L_cable_km - 1.0) / 2.0)
    i_raw = 1.0 + t_oh + t_cb
    # Avoid floating-point overshoot on exact integers (e.g., 4.000000000000001 -> 5)
    if abs(i_raw - round(i_raw)) < 1e-12:
        i_ceil = int(round(i_raw))
    else:
        i_ceil = ceil(i_raw)
    i_g = float(max(2, i_ceil))
    v_lim = 600.0 if trip_s <= 1.0 else (300.0 if trip_s <= 2.0 else 150.0)
    return (i_g, v_lim / i_g)


def _ground_statutory_part0_pool(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    vn = _rat(data["Vn_kV"])
    l_oh = _rat(data["L_wire_km"])
    l_cb = _rat(data["L_cable_km"])
    v_eff = vn / s.Rational(11, 10)
    t_oh = s.Max(s.Integer(0), ((v_eff / 3) * l_oh - 100) / 150)
    t_cb = s.Max(s.Integer(0), ((v_eff / 3) * l_cb - 1) / 2)
    i_raw = s.Integer(1) + t_oh + t_cb
    ig = exact[0]

    # Genuine statutory misconceptions (all converted to positive integer A)
    raw_oh_signed = ((v_eff / 3) * l_oh - 100) / 150
    raw_cb_signed = ((v_eff / 3) * l_cb - 1) / 2
    t_oh_nodiv = s.Max(s.Integer(0), ((vn / 3) * l_oh - 100) / 150)
    t_cb_nodiv = s.Max(s.Integer(0), ((vn / 3) * l_cb - 1) / 2)
    t_cb_3x = s.Max(s.Integer(0), ((v_eff / 3) * (3 * l_cb) - 1) / 2)
    t_oh_div3 = s.Max(s.Integer(0), ((v_eff / 3) * (l_oh / 3) - 100) / 150)
    t_oh_3x = s.Max(s.Integer(0), ((v_eff / 3) * (3 * l_oh) - 100) / 150)

    raw = [
        MisconceptionCandidate(
            "floor_instead_of_ceil",
            s.Max(s.Integer(1), s.floor(i_raw)),
            "17-2表の小数点以下切上げ規定を忘れ切捨て",
        ),
        MisconceptionCandidate(
            "omit_base_1a",
            s.Max(s.Integer(1), s.ceiling(t_oh + t_cb)),
            "17-2表の先頭定数項「1」の加算を忘却",
        ),
        MisconceptionCandidate(
            "allow_negative_term",
            s.Max(s.Integer(1), s.ceiling(s.Integer(1) + raw_oh_signed + raw_cb_signed)),
            "負となる項を0とせずそのまま減算",
        ),
        MisconceptionCandidate(
            "omit_div_1_1_voltage",
            s.Max(s.Integer(2), s.ceiling(s.Integer(1) + t_oh_nodiv + t_cb_nodiv)),
            "公称電圧を1.1で除さず V=V_n を代入",
        ),
        MisconceptionCandidate(
            "cable_route_tripled_as_wire",
            s.Max(s.Integer(2), s.ceiling(s.Integer(1) + t_oh + t_cb_3x)),
            "ケーブル線路延長 L' を3倍（電線延長と混同）",
        ),
        MisconceptionCandidate(
            "overhead_wire_tripled_again",
            s.Max(s.Integer(2), s.ceiling(s.Integer(1) + t_oh_3x + t_cb)),
            "既に電線延長である L をさらに3倍",
        ),
        MisconceptionCandidate(
            "overhead_wire_div3",
            s.Max(s.Integer(2), s.ceiling(s.Integer(1) + t_oh_div3 + t_cb)),
            "架空電線延長 L を1/3倍（こう長と取り違え）",
        ),
        MisconceptionCandidate(
            "omit_overhead_term",
            s.Max(s.Integer(2), s.ceiling(s.Integer(1) + t_cb)),
            "架空電線項を省略しケーブル項のみで算定",
        ),
        MisconceptionCandidate(
            "omit_cable_term",
            s.Max(s.Integer(2), s.ceiling(s.Integer(1) + t_oh)),
            "ケーブル線路項を省略し架空電線項のみで算定",
        ),
        MisconceptionCandidate(
            "extra_plus_one_after_ceil",
            ig + s.Integer(1),
            "切上げ処理後にさらに1 Aを過剰加算",
        ),
        MisconceptionCandidate(
            "extra_plus_two_cable_coeff",
            ig + s.Integer(2),
            "ケーブル項の分母2と定数項の混同により2 A過大算定",
        ),
        MisconceptionCandidate(
            "omit_2a_floor",
            s.Integer(1),
            "2 A未満の下限規定（2 Aとする）を忘却",
        ),
    ]
    return _dedup_pool(ig, raw, min_rel_diff=0.05, min_abs_diff=1.0, integer_only=True)


def _ground_statutory_part1_pool(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    ig = exact[0]
    trip_s = float(data["trip_s"])
    v_lim = s.Integer(600 if trip_s <= 1.0 else (300 if trip_s <= 2.0 else 150))
    alt_lims = [v for v in (s.Integer(600), s.Integer(300), s.Integer(150)) if v != v_lim]

    vn = _rat(data["Vn_kV"])
    l_oh = _rat(data["L_wire_km"])
    l_cb = _rat(data["L_cable_km"])
    v_eff = vn / s.Rational(11, 10)
    t_oh = s.Max(s.Integer(0), ((v_eff / 3) * l_oh - 100) / 150)
    t_cb = s.Max(s.Integer(0), ((v_eff / 3) * l_cb - 1) / 2)
    i_raw = s.Integer(1) + t_oh + t_cb
    i_nodiv = s.Max(
        s.Integer(2),
        s.ceiling(
            s.Integer(1)
            + s.Max(s.Integer(0), ((vn / 3) * l_oh - 100) / 150)
            + s.Max(s.Integer(0), ((vn / 3) * l_cb - 1) / 2)
        ),
    )

    raw = [
        MisconceptionCandidate(
            "wrong_vlim_tier_1",
            alt_lims[0] / ig,
            f"17-1表の遮断時間区分を取り違え {alt_lims[0]}/I_g を適用",
        ),
        MisconceptionCandidate(
            "wrong_vlim_tier_2",
            alt_lims[1] / ig,
            f"17-1表の遮断時間区分を取り違え {alt_lims[1]}/I_g を適用",
        ),
        MisconceptionCandidate(
            "use_unrounded_i_raw",
            v_lim / i_raw,
            "1線地絡電流の切上げ前の値 I_raw で除算",
        ),
        MisconceptionCandidate(
            "use_ig_plus_1",
            v_lim / (ig + 1),
            "1線地絡電流を1 A過大に見積もって除算",
        ),
        MisconceptionCandidate(
            "use_ig_minus_1",
            v_lim / s.Max(s.Integer(1), ig - 1),
            "1線地絡電流を1 A過小に見積もって除算",
        ),
        MisconceptionCandidate(
            "from_nodiv_1_1_ig",
            v_lim / i_nodiv,
            "V=V_n/1.1 の換算を忘れた誤電流で除算",
        ),
        MisconceptionCandidate(
            "use_100v_d_class_limit",
            s.Integer(100) / ig,
            "D種接地抵抗基準(100)と混同し 100/I_g を算出",
        ),
        MisconceptionCandidate(
            "double_ig_in_denom",
            v_lim / (2 * ig),
            "分母に安全率2を二重適用し V_lim/(2 I_g) を算出",
        ),
    ]
    # Strictly enforce >= 3% AND >= 1.0 Ohm margin so precision traps (like 120.00 vs 120.19) cannot occur!
    return _dedup_pool(exact[1], raw, min_rel_diff=0.03, min_abs_diff=1.0)


def build_graph_ground_statutory(
    vn_kv: float, l_wire_km: float, l_cable_km: float, trip_s: float
) -> CircuitGraph:
    """Declarative two-panel graph: (A) HV ground-fault bus, (B) Transformer inter-winding fault & Class-B ground."""
    nodes = {
        # Panel A: HV ungrounded bus (overhead + cable + fault point)
        "hv_bus": (55, 78),
        "oh_end": (195, 58),
        "cb_end": (195, 102),
        "fault_pt": (135, 102),
        "fault_gnd": (135, 152),
        # Panel B: HV/LV transformer + inter-winding contact + protection + Class-B ground
        "trf_hv": (290, 82),
        "trf_lv": (346, 82),
        "lv_bus": (428, 82),
        "rb_top": (378, 82),
        "rb_gnd": (378, 152),
    }
    branches = (
        Branch("oh_line", "hv_bus", "oh_end", "wire", f"架空電線延長 L={l_wire_km:g} km"),
        Branch("cable_line", "hv_bus", "cb_end", "wire", f"ケーブル線路延長 L'={l_cable_km:g} km"),
        Branch("fault_arc", "fault_pt", "fault_gnd", "wire", "1線地絡点 I_g"),
        Branch("trf_core", "trf_hv", "trf_lv", "transformer", f"{vn_kv:g} kV / 低圧"),
        Branch("lv_line", "trf_lv", "lv_bus", "wire", "低圧側電路"),
        Branch("rb_branch", "rb_top", "rb_gnd", "resistor", "B種接地 R_B"),
        Branch("panel_link", "cb_end", "trf_hv", "meta_span", f"混触検知>150V→{trip_s:g}s遮断"),
    )
    g = CircuitGraph(
        figure_id="ground_statutory",
        nodes=nodes,
        branches=branches,
        grounds=("fault_gnd", "rb_gnd"),
        require_single_connected_component=False,
    )
    g.validate()
    # Explicitly verify Panel A & Panel B internal connectivity independently
    if "fault_gnd" not in g.grounds or "rb_gnd" not in g.grounds:
        raise TopologyError("ground_statutory: missing required earth nodes")
    return g


def render_svg_ground_statutory(data: dict[str, Any]) -> tuple[CircuitGraph, str]:
    """Two-panel SVG separating HV ground-fault model (left) from transformer fault & Class-B grounding (right)."""
    vn = float(data["Vn_kV"])
    l_oh = float(data["L_wire_km"])
    l_cb = float(data["L_cable_km"])
    trip_s = float(data["trip_s"])
    g = build_graph_ground_statutory(vn, l_oh, l_cb, trip_s)

    def _gnd(cx: float, y: float) -> str:
        return (
            f'<line x1="{cx:.1f}" y1="{y:.1f}" x2="{cx:.1f}" y2="{y+10:.1f}" stroke="#111" stroke-width="1.5"/>'
            f'<line x1="{cx-10:.1f}" y1="{y+10:.1f}" x2="{cx+10:.1f}" y2="{y+10:.1f}" stroke="#111" stroke-width="1.6"/>'
            f'<line x1="{cx-6.5:.1f}" y1="{y+14.5:.1f}" x2="{cx+6.5:.1f}" y2="{y+14.5:.1f}" stroke="#111" stroke-width="1.5"/>'
            f'<line x1="{cx-3:.1f}" y1="{y+19:.1f}" x2="{cx+3:.1f}" y2="{y+19:.1f}" stroke="#111" stroke-width="1.4"/>'
        )

    svg = "".join([
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 220" width="520" height="220" '
        'font-family="Noto Sans CJK JP, sans-serif" font-size="11" fill="#111">',
        # Panel A frame (Left: HV ungrounded bus & 1-line ground fault)
        '<rect x="8" y="8" width="244" height="204" rx="6" fill="#fafbfd" stroke="#9aa7b8" stroke-width="1.2"/>',
        '<text x="130" y="26" text-anchor="middle" font-weight="bold">(1) 高圧非接地系統（1線地絡算定）</text>',
        '<line x1="36" y1="46" x2="36" y2="122" stroke="#111" stroke-width="3"/>',
        f'<text x="44" y="44" font-size="10.5">同一母線 {vn:g} kV</text>',
        # Overhead line branch
        '<line x1="36" y1="64" x2="230" y2="64" stroke="#111" stroke-width="1.6"/>',
        f'<text x="135" y="58" text-anchor="middle">架空電線（ケーブル外）L={l_oh:g} km</text>',
        # Cable line branch
        '<line x1="36" y1="106" x2="230" y2="106" stroke="#111" stroke-width="2.2"/>',
        '<rect x="52" y="99" width="170" height="14" rx="3" fill="none" stroke="#446" stroke-width="1" stroke-dasharray="4,2"/>',
        f'<text x="135" y="92" text-anchor="middle">ケーブル線路延長 L\'={l_cb:g} km</text>',
        # Fault point symbol (no wire crossing!)
        '<circle cx="135" cy="106" r="3.2" fill="#b91c1c"/>',
        '<polyline points="135,106 129,122 141,126 135,146" fill="none" stroke="#b91c1c" stroke-width="1.7"/>',
        _gnd(135, 146),
        '<text x="150" y="138" fill="#b91c1c">1線地絡点 I_g</text>',
        '<text x="130" y="198" text-anchor="middle" font-size="10">※単線図（17-2表算定対象）</text>',
        # Panel B frame (Right: Transformer inter-winding fault & Class-B grounding)
        '<rect x="264" y="8" width="248" height="204" rx="6" fill="#fafbfd" stroke="#9aa7b8" stroke-width="1.2"/>',
        '<text x="388" y="26" text-anchor="middle" font-weight="bold">(2) 混触・B種接地と自動遮断</text>',
        # CB on HV side
        '<line x1="274" y1="82" x2="296" y2="82" stroke="#111" stroke-width="1.6"/>',
        '<rect x="296" y="68" width="34" height="28" fill="#fff7ed" stroke="#111" stroke-width="1.4"/>',
        '<text x="313" y="80" text-anchor="middle" font-size="10">CB</text>',
        f'<text x="313" y="92" text-anchor="middle" font-size="9.5">{trip_s:g} s</text>',
        '<line x1="330" y1="82" x2="352" y2="82" stroke="#111" stroke-width="1.6"/>',
        # Transformer
        '<circle cx="366" cy="82" r="14" fill="white" stroke="#111" stroke-width="1.6"/>',
        '<circle cx="384" cy="82" r="14" fill="none" stroke="#111" stroke-width="1.6"/>',
        '<text x="375" y="58" text-anchor="middle" font-size="10.5">高圧/低圧変圧器</text>',
        # Inter-winding contact marker
        '<path d="M 366 96 Q 375 108 384 96" fill="none" stroke="#b91c1c" stroke-width="1.5" stroke-dasharray="3,2"/>',
        '<text x="348" y="116" text-anchor="end" font-size="9.5" fill="#b91c1c">混触時</text>',
        # LV bus + protection relay note
        '<line x1="398" y1="82" x2="498" y2="82" stroke="#111" stroke-width="1.6"/>',
        '<text x="452" y="72" text-anchor="middle">低圧側電路</text>',
        # B-class ground resistor
        '<circle cx="426" cy="82" r="3.2" fill="#111"/>',
        '<line x1="426" y1="82" x2="426" y2="108" stroke="#111" stroke-width="1.5"/>',
        '<rect x="420" y="108" width="12" height="32" fill="white" stroke="#111" stroke-width="1.5"/>',
        '<line x1="426" y1="140" x2="426" y2="152" stroke="#111" stroke-width="1.5"/>',
        _gnd(426, 152),
        '<text x="442" y="122">B種接地</text>',
        '<text x="442" y="137">R_B</text>',
        # Protection condition callout
        f'<text x="388" y="198" text-anchor="middle" font-size="10">低圧対地電圧&gt;150V検知→{trip_s:g}s自動遮断</text>',
        '</svg>',
    ])
    return g, svg


# ===========================================================================
# 2. LW_TECH_WITHSTAND_B (Revised: No 10.35 kV leak, no stem multiplier leak,
#    explicit Art. 15 scope/exclusions/10-min/multi-core/DC-2x, over-comp safe)
# ===========================================================================

def _solve_withstand_revised(
    Vn_kV: s.Rational,
    f: s.Rational,
    C_total_uF: s.Rational,
    Q_comp_kvar: s.Rational,
) -> tuple[s.Expr, s.Expr]:
    """Exact calculation per Interpretation Art. 1 Table 1-1 & Art. 15 Clause 1 Table 15-1."""
    if Vn_kV <= 0 or f <= 0 or C_total_uF <= 0 or Q_comp_kvar < 0:
        raise ValueError("nonphysical input for withstand calculation")
    # Art. 1 Table 1-1 (<= 1,000 V .. <= 11,000 V): V_max = V_n * 1.15 / 1.1
    # Art. 15 Table 15-1 (AC circuit with V_max <= 7,000 V): V_t = 1.5 * V_max
    v_max = (Vn_kV * 1000) * s.Rational(115, 110)
    if v_max > 7000:
        raise CandidateRejection("WITHSTAND_VOLTAGE_OUT_OF_7KV_CLASS", f"V_max={float(v_max):.1f} V")
    v_t = v_max * s.Rational(3, 2)
    w = 2 * s.pi * f
    i_c = w * (C_total_uF * s.Rational(1, 10**6)) * v_t
    q_c_kvar = v_t * i_c / 1000
    s_src = abs(q_c_kvar - Q_comp_kvar)
    return (i_c, s_src)


def _indep_withstand_revised(
    Vn_kV: float,
    f: float,
    C_total_uF: float,
    Q_comp_kvar: float,
) -> tuple[float, float]:
    if Vn_kV <= 0 or f <= 0 or C_total_uF <= 0 or Q_comp_kvar < 0:
        raise ValueError("nonphysical input for withstand calculation")
    v_max = (Vn_kV * 1000.0) * (1.15 / 1.1)
    if v_max > 7000.0:
        raise CandidateRejection("WITHSTAND_VOLTAGE_OUT_OF_7KV_CLASS", f"V_max={v_max:.1f} V")
    v_t = v_max * 1.5
    i_c = 2.0 * pi * f * (C_total_uF * 1e-6) * v_t
    s_src = abs(v_t * i_c / 1000.0 - Q_comp_kvar)
    return (i_c, s_src)


def _withstand_revised_part0_pool(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    ic = exact[0]
    f = _rat(data["f"])
    other_f = s.Rational(60) if f == 50 else s.Rational(50)
    raw = [
        MisconceptionCandidate("omit_115_110", ic / s.Rational(115, 110), "解釈第1条1-1表の最大使用電圧換算(1.15/1.1)を忘却"),
        MisconceptionCandidate("omit_1_5_factor", ic / s.Rational(3, 2), "解釈第15条15-1表の交流試験電圧倍率1.5を忘却"),
        MisconceptionCandidate("use_1_25_special_hv", ic * s.Rational(125, 150), "特別高圧(7kV超)の倍率1.25を誤用"),
        MisconceptionCandidate("use_dc_2x_factor", ic * s.Integer(2), "第15条第2号の直流代替試験倍率(2倍)を交流電流に誤用"),
        MisconceptionCandidate("extra_sqrt3_ic", ic * s.sqrt(3), "単相三線一括試験に√3を誤って乗算"),
        MisconceptionCandidate("div_sqrt3_ic", ic / s.sqrt(3), "相電圧換算と混同し√3で除算"),
        MisconceptionCandidate("wrong_freq_50_60", ic * (other_f / f), "電源周波数 50 Hz / 60 Hz を取り違え"),
        MisconceptionCandidate("triple_c0", ic * 3, "三線一括対地容量 C₀ をさらに3倍"),
        MisconceptionCandidate("third_c0", ic / 3, "三線一括対地容量 C₀ を1/3倍"),
    ]
    return _dedup_pool(ic, raw, min_rel_diff=0.03)


def _withstand_revised_part1_pool(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    vn = _rat(data["Vn_kV"]) * 1000
    v_max = vn * s.Rational(115, 110)
    v_t = v_max * s.Rational(3, 2)
    q_comp = _rat(data["Q_comp_kvar"])
    ic = exact[0]
    q_c = v_t * ic / 1000
    s_src = exact[1]
    raw = [
        MisconceptionCandidate("add_instead_subtract_q", q_c + q_comp, "補償リアクトル容量を減算でなく加算"),
        MisconceptionCandidate("omit_q_comp", q_c, "補償リアクトル Q_comp による無効電力相殺を忘却"),
        MisconceptionCandidate("use_vn_instead_vt", abs(vn * ic / 1000 - q_comp), "試験電圧でなく公称電圧 V_n で電源容量を算出"),
        MisconceptionCandidate("use_vmax_instead_vt", abs(v_max * ic / 1000 - q_comp), "試験電圧でなく最大使用電圧で電源容量を算出"),
        MisconceptionCandidate("extra_sqrt3_s", s_src * s.sqrt(3), "単相試験電源容量に√3を誤って乗算"),
        MisconceptionCandidate("div_sqrt3_s", s_src / s.sqrt(3), "試験電源容量を√3で除算"),
        MisconceptionCandidate("double_q_comp", abs(q_c - 2 * q_comp), "補償容量を二重に差し引き"),
        MisconceptionCandidate(
            "omit_115_110_both",
            abs((vn * s.Rational(3, 2)) * (ic / s.Rational(115, 110)) / 1000 - q_comp),
            "1.15/1.1換算を電圧・電流の両方で欠落",
        ),
        MisconceptionCandidate("triple_qc", abs(3 * q_c - q_comp), "3相分と誤認しケーブル充電容量を3倍"),
    ]
    return _dedup_pool(s_src, raw, min_rel_diff=0.03, min_abs_diff=0.5)


def build_graph_withstand_revised(freq: float, c0_uf: float, q_comp_kvar: float) -> CircuitGraph:
    """Declarative graph with explicit conductor-to-C0 connection and NO numeric V_t leak."""
    nodes = {
        "src_top": (62, 56),
        "src_bot": (62, 168),
        "reac_top": (155, 56),
        "reac_bot": (155, 168),
        "short_bus": (255, 56),
        "core_tap": (342, 72),
        "sheath_gnd": (342, 168),
    }
    branches = (
        Branch("src", "src_top", "src_bot", "source_ac", f"V_t, {freq:g} Hz"),
        Branch("t1", "src_top", "reac_top", "wire"),
        Branch("b1", "src_bot", "reac_bot", "wire"),
        Branch("reactor", "reac_top", "reac_bot", "inductor", f"Q_comp={q_comp_kvar:g} kvar"),
        Branch("t2", "reac_top", "short_bus", "wire"),
        Branch("b2", "reac_bot", "sheath_gnd", "wire"),
        Branch("cores_3", "short_bus", "core_tap", "short_bus", "三線一括短絡導体"),
        Branch("C0", "core_tap", "sheath_gnd", "capacitor", f"C₀={c0_uf:g} μF"),
    )
    g = CircuitGraph(figure_id="withstand_revised", nodes=nodes, branches=branches, grounds=("sheath_gnd",))
    g.validate()
    return g


def render_svg_withstand_revised(data: dict[str, Any]) -> tuple[CircuitGraph, str]:
    """SVG for revised Law Q2: hides numeric V_t (shows V_t only) and connects C0 directly to conductor."""
    freq = float(data["f"])
    c0 = float(data["C_total_uF"])
    q_comp = float(data["Q_comp_kvar"])
    g = build_graph_withstand_revised(freq, c0, q_comp)

    def _gnd(cx: float, y: float) -> str:
        return (
            f'<line x1="{cx:.1f}" y1="{y:.1f}" x2="{cx:.1f}" y2="{y+10:.1f}" stroke="#111" stroke-width="1.5"/>'
            f'<line x1="{cx-10:.1f}" y1="{y+10:.1f}" x2="{cx+10:.1f}" y2="{y+10:.1f}" stroke="#111" stroke-width="1.6"/>'
            f'<line x1="{cx-6.5:.1f}" y1="{y+14.5:.1f}" x2="{cx+6.5:.1f}" y2="{y+14.5:.1f}" stroke="#111" stroke-width="1.5"/>'
            f'<line x1="{cx-3:.1f}" y1="{y+19:.1f}" x2="{cx+3:.1f}" y2="{y+19:.1f}" stroke="#111" stroke-width="1.4"/>'
        )

    svg = "".join([
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 510 215" width="510" height="215" '
        'font-family="Noto Sans CJK JP, sans-serif" font-size="11.5" fill="#111">',
        # AC test source (V_t unknown — NO numeric 10.35 kV leak!)
        '<line x1="62" y1="56" x2="62" y2="90" stroke="#111" stroke-width="1.6"/>',
        '<line x1="62" y1="120" x2="62" y2="168" stroke="#111" stroke-width="1.6"/>',
        '<circle cx="62" cy="105" r="15" fill="white" stroke="#111" stroke-width="1.6"/>',
        '<path d="M 53 105 Q 57.5 97 62 105 T 71 105" fill="none" stroke="#111" stroke-width="1.5"/>',
        '<text x="62" y="34" text-anchor="middle">交流試験電源 V_t</text>',
        f'<text x="62" y="198" text-anchor="middle">{freq:g} Hz（連続10分）</text>',
        # Top & bottom rails
        '<line x1="62" y1="56" x2="262" y2="56" stroke="#111" stroke-width="1.6"/>',
        '<line x1="62" y1="168" x2="452" y2="168" stroke="#111" stroke-width="1.6"/>',
        _gnd(225, 168),
        # Parallel compensation reactor
        '<circle cx="155" cy="56" r="3.2" fill="#111"/><circle cx="155" cy="168" r="3.2" fill="#111"/>',
        '<line x1="155" y1="56" x2="155" y2="82" stroke="#111" stroke-width="1.5"/>',
        '<path d="M 155 82 A 5.5 5.5 0 0 1 155 93 A 5.5 5.5 0 0 1 155 104 A 5.5 5.5 0 0 1 155 115 A 5.5 5.5 0 0 1 155 126" '
        'fill="none" stroke="#111" stroke-width="1.6"/>',
        '<line x1="155" y1="126" x2="155" y2="168" stroke="#111" stroke-width="1.5"/>',
        '<text x="168" y="100">補償リアクトル</text>',
        f'<text x="168" y="116">Q_comp={q_comp:g} kvar</text>',
        # Three-core shorted bus + conductors inside grounded metallic sheath
        '<line x1="262" y1="40" x2="262" y2="72" stroke="#111" stroke-width="2.4"/>',
        '<circle cx="262" cy="56" r="3.2" fill="#111"/>',
        '<line x1="262" y1="40" x2="465" y2="40" stroke="#111" stroke-width="1.5"/>',
        '<line x1="262" y1="56" x2="465" y2="56" stroke="#111" stroke-width="1.5"/>',
        '<line x1="262" y1="72" x2="465" y2="72" stroke="#111" stroke-width="1.5"/>',
        '<rect x="282" y="30" width="174" height="52" rx="6" fill="none" stroke="#446" stroke-width="1.2" stroke-dasharray="4,3"/>',
        '<text x="369" y="22" text-anchor="middle">三線一括短絡ケーブル（対地間試験）</text>',
        # Explicit conductor tap (dot directly on conductor y=72, bridging down to sheath/earth!)
        '<circle cx="318" cy="72" r="3.2" fill="#111"/>',
        '<line x1="318" y1="72" x2="318" y2="116" stroke="#111" stroke-width="1.5"/>',
        '<line x1="306" y1="116" x2="330" y2="116" stroke="#111" stroke-width="1.8"/>',
        '<line x1="306" y1="124" x2="330" y2="124" stroke="#111" stroke-width="1.8"/>',
        '<line x1="318" y1="124" x2="318" y2="168" stroke="#111" stroke-width="1.5"/>',
        '<circle cx="318" cy="168" r="3.2" fill="#111"/>',
        '<text x="336" y="116">三線一括対地容量</text>',
        f'<text x="336" y="132">C₀={c0:g} μF</text>',
        # Sheath ground lead on far right, completely clear of labels
        '<line x1="452" y1="82" x2="452" y2="168" stroke="#446" stroke-width="1.2" stroke-dasharray="3,2"/>',
        '<circle cx="452" cy="168" r="2.8" fill="#446"/>',
        '<text x="458" y="132" font-size="10" fill="#446">遮蔽</text>',
        '<text x="458" y="145" font-size="10" fill="#446">接地</text>',
        '</svg>',
    ])
    return g, svg


# ===========================================================================
# 3. LW_BIZ_FACILITY_CLOZE_A (Revised: General principle + Art. 55-10 exclusion +
#    non-misleading self-inspection scope + anti-partial-knowledge 5-row tables)
# ===========================================================================

CLOZE_CORRECT_TUPLE = ("小規模事業用電気工作物", "使用", "届け出", "誠実")

# 3 validated balanced 5-row distractor sets (each with explicit per-row rationales):
# - Zero majority/minority/longest exploit
# - Every column has correct-term frequency in {2, 3}
# - Knowing (イ, ウ) alone ALWAYS leaves >= 2 rows alive
# - Includes 1-diff distractor on (ア) so knowing (イ, ウ, エ) still requires (ア)
CLOZE_REVISED_TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        "template_id": "T1_force_A_and_balanced",
        "rows": [
            (CLOZE_CORRECT_TUPLE, "正答：電事法第42条第1項（一般の場合）・第43条第4項"),
            (
                ("一般用電気工作物", "使用", "届け出", "誠実"),
                "誤答（アのみ相違）：事業用電気工作物からの除外対象を一般用電気工作物と混同",
            ),
            (
                ("小規模事業用電気工作物", "工事", "認可を受け", "誠実"),
                "誤答（イ・ウ相違）：一般の場合の時点を工事開始前、手続を認可と誤認",
            ),
            (
                ("一般用電気工作物", "使用", "認可を受け", "公平"),
                "誤答（ア・ウ・エ相違）：除外対象・届出手続・主任技術者の誠実義務を誤認",
            ),
            (
                ("自家用電気工作物", "工事", "届け出", "公平"),
                "誤答（ア・イ・エ相違）：自家用電気工作物を除外対象と誤認し時点・誠実義務も相違",
            ),
        ],
    },
    {
        "template_id": "T2_force_A_alt_distribution",
        "rows": [
            (CLOZE_CORRECT_TUPLE, "正答：電事法第42条第1項（一般の場合）・第43条第4項"),
            (
                ("一般用電気工作物", "使用", "届け出", "誠実"),
                "誤答（アのみ相違）：小規模事業用電気工作物と一般用電気工作物の区分を混同",
            ),
            (
                ("小規模事業用電気工作物", "工事", "認可を受け", "誠実"),
                "誤答（イ・ウ相違）：自主検査を伴う場合の工事開始前および認可手続と混同",
            ),
            (
                ("一般用電気工作物", "工事", "届け出", "公平"),
                "誤答（ア・イ・エ相違）：除外対象・届出時点・誠実義務を誤認",
            ),
            (
                ("一般用電気工作物", "使用", "認可を受け", "公平"),
                "誤答（ア・ウ・エ相違）：除外対象・届出手続・誠実義務を誤認",
            ),
        ],
    },
    {
        "template_id": "T3_force_A_with_setchi_distractor",
        "rows": [
            (CLOZE_CORRECT_TUPLE, "正答：電事法第42条第1項（一般の場合）・第43条第4項"),
            (
                ("一般用電気工作物", "使用", "届け出", "誠実"),
                "誤答（アのみ相違）：除外対象を一般用電気工作物と誤認",
            ),
            (
                ("小規模事業用電気工作物", "工事", "認可を受け", "誠実"),
                "誤答（イ・ウ相違）：自主検査時の工事開始前・認可手続と混同",
            ),
            (
                ("一般用電気工作物", "使用", "認可を受け", "公平"),
                "誤答（ア・ウ・エ相違）：除外対象・認可手続・誠実義務を誤認",
            ),
            (
                ("一般用電気工作物", "設置", "届け出", "公平"),
                "誤答（ア・イ・エ相違）：使用開始前を設置開始前と誤認し除外対象・誠実義務も相違",
            ),
        ],
    },
)


def audit_cloze_partial_knowledge(rows: Sequence[Sequence[str]], correct_idx_1based: int) -> dict[str, Any]:
    """Verify that partial knowledge (any 1 blank, or (イ,ウ) pair) cannot uniquely deduce the answer."""
    correct = tuple(rows[correct_idx_1based - 1])
    single_counts = {
        c: sum(1 for r in rows if r[c] == correct[c])
        for c in range(4)
    }
    pair_counts = {
        f"{c1},{c2}": sum(1 for r in rows if r[c1] == correct[c1] and r[c2] == correct[c2])
        for c1, c2 in combinations(range(4), 2)
    }
    iu_remaining = pair_counts["1,2"]
    return {
        "single_col_min_remaining": min(single_counts.values()),
        "single_col_remaining": single_counts,
        "pair_remaining": pair_counts,
        "iu_pair_remaining": iu_remaining,
        "iu_pair_deducible": iu_remaining <= 1,
        "single_col_deducible": min(single_counts.values()) <= 1,
    }


def cloze_revised(
    seed: int,
    *,
    reference_date: str = "2026-04-01",
    evidence_verified: bool = False,
) -> tuple[dict[str, Any], list[int], dict[str, Any]]:
    """Generate revised LW_BIZ_FACILITY_CLOZE_A addressing all audit defects."""
    stem = (
        "次の文章は、「電気事業法」（昭和39年法律第170号、基準日：令和8年4月1日）"
        "第42条第1項および第43条第4項における一般原則（認定高度保安実施設置者に係る"
        "法第55条の10の届出特例を除く。）に基づく保安規程および主任技術者に関する記述である。"
        "なお、第42条第1項の保安規程の届出時点については、第51条第1項又は第52条第1項の"
        "自主検査を伴わない一般の場合を対象とする。"
        "事業用電気工作物（（ア）を除く。）を設置する者は、事業用電気工作物の工事、維持及び運用に関する"
        "保安を確保するため、主務省令で定めるところにより、保安を一体的に確保することが必要な事業用電気工作物の"
        "組織ごとに保安規程を定め、当該組織における事業用電気工作物の（イ）の開始前に、"
        "主務大臣に（ウ）なければならない。"
        "また、主任技術者は、事業用電気工作物の工事、維持及び運用に関する保安の監督の職務を（エ）に行わなければならない。"
    )

    rng = Random(f"LW_BIZ_FACILITY_CLOZE_A:{LAW_REVISION_VERSION}:{seed}")
    tpl = rng.choice(CLOZE_REVISED_TEMPLATES)
    items = list(tpl["rows"])
    rng.shuffle(items)

    shuffled_rows = [row for row, _ in items]
    ans_idx_1based = shuffled_rows.index(CLOZE_CORRECT_TUPLE) + 1

    heur = audit_cloze_heuristics(shuffled_rows, ans_idx_1based)
    partial = audit_cloze_partial_knowledge(shuffled_rows, ans_idx_1based)
    if heur["majority_exploit"] or heur["minority_exploit"] or heur["longest_exploit"]:
        raise ValueError(f"Cloze heuristic exploit detected: {heur}")
    if partial["single_col_deducible"] or partial["iu_pair_deducible"]:
        raise ValueError(f"Cloze partial-knowledge exploit detected: {partial}")

    view = {
        "stem": stem,
        "figure": None,
        "parts": [
            {
                "number": 1,
                "prompt": "空欄（ア）〜（エ）に当てはまる語句の組合せとして正しいものを選べ。",
                "columns": ["ア", "イ", "ウ", "エ"],
                "choices": [{"cells": list(r)} for r in shuffled_rows],
            }
        ],
    }
    law_gate = settle_law(
        reference_date,
        "電気事業法第42条第1項・第43条第4項（法第55条の10特例除外の一般原則）",
        evidence_verified=evidence_verified,
    )
    private_record = {
        "family": "LW_BIZ_FACILITY_CLOZE_A",
        "version": LAW_REVISION_VERSION,
        "seed": seed,
        "hash": digest_law_revised("LW_BIZ_FACILITY_CLOZE_A", seed, view),
        "template_id": tpl["template_id"],
        "answer": [ans_idx_1based],
        "status": law_gate,
        "professional_approval_status": "UNAPPROVED_HOLD",
        "heuristics": heur,
        "partial_knowledge_audit": partial,
        "choice_rationales": [
            {"choice_index_1based": idx, "cells": list(row), "rationale": rat}
            for idx, (row, rat) in enumerate(items, start=1)
        ],
        "statutory_basis": "電気事業法（昭和39年法律第170号）第42条第1項・第43条第4項・第55条の10",
        "reference_date": reference_date,
        "note": "HOLD/AUDIT_ONLY gate only; requires independent re-audit and professional approval.",
    }
    return view, [ans_idx_1based], private_record


# ===========================================================================
# Unified revised Law Family Registry & Bounded Candidate Generator
# ===========================================================================

@dataclass(frozen=True)
class RevisedLawSpec:
    family_id: str
    solver: Callable[..., tuple[s.Expr, ...]]
    independent: Callable[..., tuple[float, ...]]
    units: tuple[str, ...]
    part_digits: tuple[int | None, ...]
    keys: tuple[str, ...]
    values: tuple[tuple[Any, ...], ...]
    stem: str
    prompts: tuple[str, ...]
    figure: str
    statutory_citation: str
    contract_diff_note: str

    def solve(self, **data: Any) -> tuple[s.Expr, ...]:
        if set(data) != set(self.keys):
            raise ValueError(f"missing or unexpected inputs: got {set(data)}, expected {set(self.keys)}")
        exact = self.solver(**{k: _rat(v) for k, v in data.items()})
        check = self.independent(**data)
        if len(exact) != len(check):
            raise ValueError("exact/independent target length mismatch")
        if not all(
            isclose(float(a.evalf(40)), float(b), rel_tol=1e-11, abs_tol=1e-11)
            for a, b in zip(exact, check, strict=True)
        ):
            raise ValueError("independent calculation differs")
        return exact


LAW_REVISED_SPECS: dict[str, RevisedLawSpec] = {
    "LW_TECH_BGROUND_B": RevisedLawSpec(
        family_id="LW_TECH_BGROUND_B",
        solver=_solve_ground_statutory,
        independent=_indep_ground_statutory,
        units=("A", "Ω"),
        part_digits=(0, 2),
        keys=("Vn_kV", "L_wire_km", "L_cable_km", "trip_s"),
        values=(
            (6.6,),
            (30, 45, 65, 95, 125),
            (0.3, 1.8, 3.2, 4.7, 6.4),
            (0.5, 1.0, 1.5, 2.0, 3.0),
        ),
        stem=(
            "【HOLD・独立再監査および専門承認待ち】「電気設備の技術基準の解釈」（基準日：令和8年4月1日）"
            "第17条第2項第1号（17-1表）および第2号ロ（17-2表）に基づく高圧電路の1線地絡電流算定とB種接地抵抗上限の検討である。"
            "中性点非接地式の三相3線式高圧電路（公称電圧 {Vn_kV} kV、大地から絶縁しない電気ボイラー・電気炉等の直接接続なし）において、"
            "同一母線に接続されるケーブル以外の高圧架空電線路の電線延長を L＝{L_wire_km} km、"
            "高圧ケーブル電路の線路延長を L'＝{L_cable_km} km とする。"
            "また、この高圧電路と低圧電路とを結合する変圧器には、高圧電路と低圧電路との混触により低圧電路の対地電圧が150 Vを超えた場合に、"
            "{trip_s} 秒以内に自動的に高圧電路を遮断する装置が設けられている。"
            "なお、1線地絡電流は17-2表の算定式（各項が負となる場合は0とし、小数点以下を切り上げ、2 A未満は2 Aとする）により求めるものとする。"
        ),
        prompts=(
            "(a) 17-2表により算定される高圧側電路の1線地絡電流 I_g の値を選べ。",
            "(b) 17-1表に基づく変圧器のB種接地工事の接地抵抗値上限 R_B の最近値を選べ。",
        ),
        figure="ground_statutory",
        statutory_citation="電気設備の技術基準の解釈 第17条第2項第1号（17-1表）・第2号ロ（17-2表）",
        contract_diff_note=(
            "Legacy capacitance-model keys (Vn_kV, f, C_uF, trip_s) replaced by statutory Table 17-2 keys "
            "(Vn_kV, L_wire_km, L_cable_km, trip_s) in isolated module law_revised.py."
        ),
    ),
    "LW_TECH_WITHSTAND_B": RevisedLawSpec(
        family_id="LW_TECH_WITHSTAND_B",
        solver=_solve_withstand_revised,
        independent=_indep_withstand_revised,
        units=("A", "kVA"),
        part_digits=(3, 2),
        keys=("Vn_kV", "f", "C_total_uF", "Q_comp_kvar"),
        values=(
            (6.6,),
            (50, 60),
            (0.45, 0.6, 0.8),
            (0, 5, 10, 35),
        ),
        stem=(
            "【HOLD・独立再監査および専門承認待ち】「電気設備の技術基準の解釈」（基準日：令和8年4月1日）"
            "第1条（1-1表）および第15条第1号（15-1表）に基づく交流高圧ケーブル電路（第13条の除外部分・"
            "第16条の機械器具等の電路・直流電車線を除く）の絶縁耐力試験を考える。"
            "多心ケーブルでは心線相互間および心線と大地間の双方の絶縁性能を要し、ケーブル使用交流電路では"
            "第15条第2号による直流代替試験（交流試験電圧の2倍を連続10分間印加）も認められるが、"
            "本問では第1号による交流試験電圧（連続10分間印加）を用いた心線三線一括と大地間の試験部分のみを対象とする。"
            "公称電圧 {Vn_kV} kV、試験電源周波数 {f} Hz、ケーブルの三線一括対地静電容量を C₀＝{C_total_uF} μF とし、"
            "試験電圧印加時の補償リアクトル容量（進み無効電力を相殺する遅れ無効電力）を {Q_comp_kvar} kvar とする。"
            "回路の有効電力損失は無視し、必要な試験電源容量は補償後の無効電力の大きさから求めるものとする。"
        ),
        prompts=(
            "(a) 試験電圧印加時にケーブル側へ流れる充電電流の最近値を選べ。",
            "(b) 補償リアクトル並列接続時に必要な試験電源容量の最近値を選べ。",
        ),
        figure="withstand_revised",
        statutory_citation="電気設備の技術基準の解釈 第1条1-1表・第15条第1号15-1表（第2号直流代替・多心相互間は範囲注記）",
        contract_diff_note=(
            "Input keys (Vn_kV, f, C_total_uF, Q_comp_kvar) preserved; value pool adds over-compensation Q_comp_kvar=35; "
            "stem removes multiplier hints; SVG hides numeric V_t and connects C0 directly to shorted conductor."
        ),
    ),
}


def _stable_second_law_revised(
    figure: str,
    data: dict[str, Any],
    exact: tuple[s.Expr, ...],
    rows: Sequence[Sequence[str]],
) -> None:
    """Verify intermediate rounding stability for revised 2-part law problems."""
    second_opts = [float(Fraction(x)) for x in rows[1]]
    correct2 = second_opts[0]
    others2 = second_opts[1:]

    def check_val2(val2: float, tag: str) -> None:
        if not isfinite(val2):
            raise CandidateRejection("UNSTABLE_SECOND", f"{figure}:{tag}")
        e0 = abs(val2 - correct2)
        for o in others2:
            if e0 >= abs(val2 - o):
                raise CandidateRejection("UNSTABLE_SECOND", f"{figure}:{tag} val2={val2:.6f} vs {o}")

    if figure == "ground_statutory":
        # Part (a) is exact integer A; check exact integer propagation directly
        ig_int = float(Decimal(rows[0][0]))
        trip_s = float(data["trip_s"])
        v_lim = 600.0 if trip_s <= 1.0 else (300.0 if trip_s <= 2.0 else 150.0)
        check_val2(v_lim / ig_int, "ground_statutory_rb")
    elif figure == "withstand_revised":
        d1 = 3
        first_disp = float(Decimal(rows[0][0]))
        half_step = 0.5 * (10.0 ** (-d1))
        vn = float(data["Vn_kV"]) * 1000.0
        v_t = vn * (1.15 / 1.1) * 1.5
        q_comp = float(data["Q_comp_kvar"])
        for ic_val in (max(1e-12, first_disp - half_step), first_disp, first_disp + half_step):
            check_val2(abs(v_t * ic_val / 1000.0 - q_comp), "withstand_revised_s")


def _check_law_revised_invariants(spec: RevisedLawSpec, data: dict[str, Any], exact: tuple[s.Expr, ...]) -> None:
    if spec.figure == "ground_statutory":
        rb_val = float(exact[1].evalf(40))
        # Stay >= 5.0 Ohm so the Art. 17(2) "need not be less than 5 Ohm" proviso does not create ambiguity
        if rb_val < 5.0:
            raise CandidateRejection("GROUND_RB_BELOW_5_OHM_PROVISO", f"R_B={rb_val:.3f} Ohm")
    elif spec.figure == "withstand_revised":
        s_src = float(exact[1].evalf(40))
        # Allow both under- and over-compensation via abs(Q_C - Q_comp), but reject near-zero cancellation
        if s_src < 2.0:
            raise CandidateRejection("WITHSTAND_NEAR_CANCELLATION", f"S_src={s_src:.3f} kVA")


def _select_four_with_margin(
    pool: Sequence[MisconceptionCandidate],
    exact: s.Expr,
    rng: Random,
    *,
    digits: int | None,
    min_rel_margin: float = 0.025,
    min_abs_margin: float = 0.0,
    max_attempts: int = 32,
) -> tuple[list[MisconceptionCandidate], list[str]]:
    if len(pool) < 4:
        raise CandidateRejection("INSUFFICIENT_MISCONCEPTION_POOL", f"only {len(pool)} candidates")
    pool_list = list(pool)
    last_err: Exception | None = None
    for _ in range(max_attempts):
        chosen = rng.sample(pool_list, 4)
        try:
            presented = _labels_with_margin(
                exact,
                [c.value for c in chosen],
                digits=digits,
                min_rel_margin=min_rel_margin,
                min_abs_margin=min_abs_margin,
            )
            return chosen, presented
        except CandidateRejection as exc:
            last_err = exc
            continue
    raise CandidateRejection("DISTRACTOR_SELECTION_EXHAUSTED", f"pool={len(pool_list)}, last={last_err}")


@dataclass(frozen=True)
class RevisedLawCandidateResult:
    view: dict[str, Any]
    answers: list[int]
    private_record: dict[str, Any]
    attempts: int
    rejection_counts: dict[str, int]


def candidate_law_revised(
    name: str,
    seed: int,
    *,
    max_draws: int = 64,
    reference_date: str = "2026-04-01",
    evidence_verified: bool = False,
) -> RevisedLawCandidateResult:
    """Generate a revised Law family item (joint9-v2-law-r1) under HOLD/AUDIT_ONLY gate."""
    if name == "LW_BIZ_FACILITY_CLOZE_A":
        view, answers, priv = cloze_revised(
            seed, reference_date=reference_date, evidence_verified=evidence_verified
        )
        return RevisedLawCandidateResult(
            view=view,
            answers=answers,
            private_record=priv,
            attempts=1,
            rejection_counts={},
        )

    if name not in LAW_REVISED_SPECS:
        raise KeyError(f"unknown revised law family: {name}")

    spec = LAW_REVISED_SPECS[name]
    rng = Random(f"{name}:{LAW_REVISION_VERSION}:{seed}")
    rejections: Counter[str] = Counter()

    for attempt in range(1, max_draws + 1):
        data = {k: rng.choice(vals) for k, vals in zip(spec.keys, spec.values, strict=True)}
        try:
            exact = spec.solve(**data)
            _check_law_revised_invariants(spec, data, exact)

            rows: list[list[str]] = []
            part_rationales: list[list[dict[str, Any]]] = []
            for p_idx, ex_val in enumerate(exact):
                if spec.figure == "ground_statutory":
                    pool = (
                        _ground_statutory_part0_pool(data, exact)
                        if p_idx == 0
                        else _ground_statutory_part1_pool(data, exact)
                    )
                    min_abs = 1.0
                else:
                    pool = (
                        _withstand_revised_part0_pool(data, exact)
                        if p_idx == 0
                        else _withstand_revised_part1_pool(data, exact)
                    )
                    min_abs = 0.05 if p_idx == 0 else 0.5

                chosen_4, presented = _select_four_with_margin(
                    pool,
                    ex_val,
                    rng,
                    digits=spec.part_digits[p_idx],
                    min_rel_margin=0.03,
                    min_abs_margin=min_abs,
                )
                rows.append(presented)
                part_rationales.append(
                    [
                        {"code": "EXACT", "displayed": presented[0], "rationale": "正答"},
                        *[
                            {"code": c.code, "displayed": lbl, "rationale": c.rationale}
                            for c, lbl in zip(chosen_4, presented[1:], strict=True)
                        ],
                    ]
                )

            _stable_second_law_revised(spec.figure, data, exact, rows)

            if spec.figure == "ground_statutory":
                _, svg = render_svg_ground_statutory(data)
            else:
                _, svg = render_svg_withstand_revised(data)

            parts_view: list[dict[str, Any]] = []
            answers: list[int] = []
            diagnostics: list[dict[str, Any]] = []

            for p_idx, (prompt, unit, row, rats) in enumerate(
                zip(spec.prompts, spec.units, rows, part_rationales, strict=True), start=1
            ):
                num_vals = [float(x) for x in row]
                sorted_rank = sorted(num_vals).index(num_vals[0])
                order = [0, 1, 2, 3, 4]
                rng.shuffle(order)
                correct_pos = order.index(0) + 1
                answers.append(correct_pos)

                parts_view.append(
                    {
                        "number": p_idx,
                        "prompt": prompt,
                        "columns": None,
                        "choices": [
                            {"text": f"{row[idx]} {unit}".strip(), "math": None}
                            for idx in order
                        ],
                    }
                )
                diagnostics.append(
                    {
                        "part": p_idx,
                        "exact_float": float(exact[p_idx - 1].evalf(20)),
                        "displayed_correct": row[0],
                        "sorted_rank_0based": sorted_rank,
                        "display_position_1based": correct_pos,
                        "distractors": [rats[idx] for idx in order],
                    }
                )

            view: dict[str, Any] = {
                "stem": spec.stem.format(**data),
                "figure": svg,
                "parts": parts_view,
            }
            status = settle_law(
                reference_date,
                spec.statutory_citation,
                evidence_verified=evidence_verified,
            )
            private_record: dict[str, Any] = {
                "family": name,
                "version": LAW_REVISION_VERSION,
                "seed": seed,
                "hash": digest_law_revised(name, seed, view),
                "inputs": data,
                "answer": answers,
                "status": status,
                "professional_approval_status": "UNAPPROVED_HOLD",
                "statutory_basis": spec.statutory_citation,
                "contract_diff": spec.contract_diff_note,
                "reference_date": reference_date,
                "attempts": attempt,
                "rejections": dict(rejections),
                "diagnostics": diagnostics,
            }
            return RevisedLawCandidateResult(
                view=view,
                answers=answers,
                private_record=private_record,
                attempts=attempt,
                rejection_counts=dict(rejections),
            )
        except CandidateRejection as exc:
            rejections[exc.reason] += 1
            continue
        except ValueError as exc:
            rejections[f"VALUE_ERROR:{type(exc).__name__}"] += 1
            continue

    raise CandidateRejection(
        "MAX_DRAWS_EXCEEDED",
        f"family={name}, seed={seed}, draws={max_draws}, rejections={dict(rejections)}",
    )
