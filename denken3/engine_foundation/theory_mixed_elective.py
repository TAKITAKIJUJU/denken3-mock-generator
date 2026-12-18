"""Isolated original elective pair: compute a current margin, then judge a regime.

One family, not a claim that alternate seeds are distinct question families.
No default route, registration, official text, corpus path or publication key.
"""
from fractions import Fraction
import random
import re

from . import bank_electronics
from .bank_blind import _dc as _independent_visible_dc
from .bank_corpus import max_similarity
from .bank_engineering import format_choice, format_given, parse_given, parse_choice, too_close
from .bank_svg import render_learner_svg
from .theory_bank import _format_learner_five

FAMILY = "shunt_regulator_load_transition"
_MODEL = ("出力と接地の間に負荷抵抗とツェナーダイオードを並列に接続し、"
          "カソードを出力側とする。ダイオードは理想化し、逆方向降伏時の端子電圧は一定、"
          "降伏前の逆電流はゼロとする。")
_SETUP = ("直流電源 VS＝{} から直列抵抗 RS＝{} を介して出力端子に給電する。"
          "負荷抵抗 RL＝{}、降伏電圧 VZ＝{}、許容損失 Pmax＝{} とする。")
_FIELDS = ("vs", "rs", "rl", "vz", "pmax")
_UNITS = ("V", "Ω", "Ω", "V", "W")
_ASK_A = ("図は負荷を追加する前を示す。出力からさらに電流を取り出してもダイオードの逆電流を"
          " {} 以上に保ちたい。元の負荷抵抗を残して追加できる負荷電流の最大値はいくらか。")
_ASK_B = ("次に負荷抵抗を残したまま、出力から接地へ {} の一定電流を流す負荷を並列に加えた。"
          "出力の定電圧動作と (a) の逆電流下限について正しいものはどれか。")
_LABELS = (
    "出力は降伏電圧に保たれるが、正の逆電流は設計下限を下回る。",
    "出力は降伏電圧を下回り、逆電流はゼロになる。",
    "出力は降伏電圧に保たれ、逆電流も設計下限以上である。",
    "出力は降伏電圧を下回るが、正の逆電流が流れ続ける。",
    "出力は降伏電圧を上回り、逆電流はゼロになる。",
)
_Q = r"([0-9A-Za-zµμΩ./ -]{1,60})"
def _grammar(template):
    return re.compile(_Q.join(map(re.escape, template.split("{}"))))

def _visible_case(common):
    if not isinstance(common, str) or not common.endswith(_MODEL):
        raise ValueError("HOLD: missing diode model")
    m = _grammar(_SETUP).fullmatch(common[:-len(_MODEL)])
    if not m:
        raise ValueError("HOLD: invalid printed conditions")
    p = {k: str(parse_given(v, u)) for k, v, u in zip(_FIELDS, m.groups(), _UNITS)}
    if any(Fraction(v) <= 0 for v in p.values()):
        raise ValueError("HOLD: nonpositive printed condition")
    return {"kind": "zener", "target": "iz", "params": p}

def solve_visible(common, part_a, part_b):
    """Only the literal shared conditions + printed questions/options reach this path."""
    case = _visible_case(common)
    for part in (part_a, part_b):
        if type(part) is not dict or set(part) != {"stem", "choices"}:
            raise ValueError("HOLD: not a learner-only projection")
    minimum = _grammar(_ASK_A).fullmatch(part_a["stem"])
    if not minimum:
        raise ValueError("HOLD: changed measurement")
    import sympy as sp
    floor = parse_given(minimum[1],"A")
    # This path solves the established simultaneous equations, not the author's
    # scalar formulas. Only learner-visible units and values are parsed.
    initial = _independent_visible_dc("zener", "iz", {k:sp.Rational(v) for k,v in case["params"].items()})
    if not 0 < floor < initial:
        raise ValueError("HOLD: no positive load allowance")
    opts = part_a["choices"]
    if (not isinstance(opts, list) or len(opts) != 5 or
        any(not isinstance(r,dict) or set(r) != {"id","text"} for r in opts) or
        {r["id"] for r in opts} != set("12345")):
        raise ValueError("HOLD: malformed numerical choices")
    labels = [r["text"] for r in opts]
    for i,label in enumerate(labels):
        if (format_choice(parse_choice(label,"iz"),"iz") != label or
            any(too_close(label,other,"iz") for other in labels[:i])):
            raise ValueError("HOLD: numerical choices too close or not canonical")
    hits = [r["id"] for r in opts if r["text"] == format_choice(initial-floor,"iz")]
    if len(hits) != 1:
        raise ValueError("HOLD: no unique displayed additional current")
    a_id = hits[0]
    match = _grammar(_ASK_B).fullmatch(part_b["stem"])
    if not match:
        raise ValueError("HOLD: unrecognized load")
    current = Fraction(parse_given(match[1], "A"))
    vs, rs, rl, vz, pm = [Fraction(case["params"][k]) for k in _FIELDS]
    if current <= 0:
        raise ValueError("HOLD: nonpositive extra load")
    # Independent of the author's margin test: solve the open-diode network.
    # Positive node voltage is necessary for the assumed sink/diode direction.
    open_voltage = (vs/rs - current)/(1/rs + 1/rl)
    if open_voltage <= 0 or open_voltage == vz:
        raise ValueError("HOLD: boundary or invalid operating region")
    actually_clamped = open_voltage > vz
    if actually_clamped:
        # Derive diode current from Thevenin resistance at the output port.
        diode_i = (open_voltage-vz)*(1/rl + 1/rs)
        if not (0 < vz*diode_i < pm):
            raise ValueError("HOLD: unsafe diode operation")
    rows = part_b["choices"]
    if (not isinstance(rows, list) or len(rows) != 5 or
        any(not isinstance(r, dict) or set(r) != {"id","text"} for r in rows) or
        {r["id"] for r in rows} != set("12345") or
        {r["text"] for r in rows} != set(_LABELS)):
        raise ValueError("HOLD: ambiguous or unsupported assertions")
    key = (_LABELS[2] if diode_i >= floor else _LABELS[0]) if actually_clamped else _LABELS[1]
    return (a_id, next(r["id"] for r in rows if r["text"] == key))

def make_candidate(seed, corpus):
    """Return an isolated pair. Caller must supply the verified 579-row theory corpus."""
    if type(seed) is not int or not isinstance(corpus, tuple) or len(corpus) != 579:
        raise ValueError("HOLD: missing original theory corpus/seed")
    rng = random.Random(seed)
    case = {"kind":"zener", "target":"iz",
            "params":dict(vs=str(rng.choice((12,15))), rs=str(rng.choice((300,400))),
                          vz="6", rl=str(rng.choice((1000,2000))), pmax="1/2")}
    p = case["params"]
    initial, wrong, steps_a = bank_electronics.author(case)
    if bank_electronics.verify(case) != initial:
        raise ValueError("HOLD: initial diode current disagrees with netlist")
    import sympy as sp
    floor = sp.Rational(1,500)  # design requirement distinct from physical dropout
    max_extra = initial-floor
    wrong = [("逆電流の下限を差し引かない",initial),
             ("設計用の逆電流を加算する",initial+floor)] + wrong
    opts, ix, reasons_a, _ = _format_learner_five(max_extra, wrong, rng, "iz")
    margin = Fraction(initial)
    # Both options violate the *design* allowance; only one actually loses
    # regulation. Identifying these two thresholds is the point of the pair.
    extra = margin + Fraction(floor)*rng.choice((Fraction(-1,2),Fraction(1,2)))
    headroom = margin-extra
    correct_b = _LABELS[0] if headroom > 0 else _LABELS[1]
    labels = list(_LABELS)
    rng.shuffle(labels)
    common = _SETUP.format(*(format_given(p[k], u) for k,u in zip(_FIELDS,_UNITS))) + _MODEL
    a = {"stem": _ASK_A.format(format_given(str(floor),"A")), "choices": opts}
    b = {"stem": _ASK_B.format(format_given(str(extra),"A")),
         "choices": [{"id": str(i), "text": v} for i,v in enumerate(labels,1)]}
    expected = (str(ix+1), str(labels.index(correct_b)+1))
    if solve_visible(common, a, b) != expected:
        raise ValueError("HOLD: visible and author results disagree")
    # Check both the complete question and local prose: a long common stem
    # must not dilute a borrowed dependent subquestion.
    scores = [max_similarity(t,corpus) for t in (common,a["stem"],b["stem"],
                                                   common+a["stem"],common+b["stem"])]
    if max(scores) >= 85:
        raise ValueError("HOLD: near an official occurrence")
    added = format_given(str(extra),"A")
    margin_label = format_given(str(margin),"A")
    steps_a += [f"設計で残す逆電流 {format_given(str(floor),'A')} を差し引く。追加可能な負荷電流の上限は {format_choice(max_extra,'iz')}。"]
    step_b = [f"負荷追加前は、電源側から流れ込む電流のうち {margin_label} がダイオードに流れる。",
              f"まず出力電圧が変わらないと仮定すると、追加負荷はこの電流から {added} を受け取る。",
              ("設計上の下限は割るが正の逆電流は残る。定電圧動作は続く。" if headroom > 0 else
               "追加分を賄えず、定電圧の仮定は成立しない。ダイオードは遮断され、出力電圧は下がる。")]
    explanations = {
        _LABELS[0]: "定電圧を仮定して逆電流が正になるかを先に調べる。負ならこの動作状態は成立しない。",
        _LABELS[1]: "設計上の下限を割るだけでは遮断しない。逆電流の余裕を使い切るかを確かめる。",
        _LABELS[2]: "設計で許容する追加電流は (a) の値までで、今回の追加分はその範囲を超える。",
        _LABELS[3]: "理想モデルでは降伏電圧未満の逆電流をゼロとした。",
        _LABELS[4]: "電流を取り出す負荷を増やしても出力は上がらない。また降伏電圧を超えたまま遮断とはならない。",
    }
    reasons_b = {row["id"]:explanations[row["text"]] for row in b["choices"] if row["id"] != expected[1]}
    return {"scope":"isolated_candidate", "family":FAMILY, "type":"mixed", "points":[5,5],
            "common":common, "svg":render_learner_svg(case), "a":a, "b":b,
            "distractor_reasons":[reasons_a,reasons_b],"answer_ids":expected, "explanation":[steps_a, step_b],
            "official_max":round(max(scores),4)}
