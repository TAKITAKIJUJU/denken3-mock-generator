"""Optional local POWER/substation drill, never registered, served or approved.

The two synthetic parameterized templates below are original; prior learner
rows and the full peer/corpus snapshots are supplied privately by the operator.
The normal generation routes and the frozen original mock remain unchanged.
"""
from __future__ import annotations

from hashlib import sha256
import itertools
import random
import re

import sympy as sp

from . import sector_assembly as sa
from .bank_corpus import max_similarity
from .bank_engineering import format_choice, too_close
from .power_calc import _ureg, solve_blind as existing_blind
from .theory_bank import PEER_THRESHOLD, _format_learner_five

TOPIC = "power:変電設備"
# Preserve the historical copper-loss drill separately; its required calculation
# also appears inside an occupied two-part efficiency task in another mode.
OLD = frozenset({"pw_sub_parallel", "pw_sub_tap"})
OPEN, DC = "pdr_station_open_delta_va", "pdr_station_dc_charge_balance"
MAG = "pdr_station_excitation_quadrature"
SEMANTICS = {MAG: "magnetizing_current_from_open_circuit_readings", OPEN: "balanced_open_delta_winding_thermal_limit", DC: "station_dc_piecewise_discharge"}
ALL = OLD | SEMANTICS.keys()
# Deliberately no integration into the mock's blueprint selector.
OPEN_TEXT = (
    "変電所の単相変圧器2台をV結線し、平衡三相負荷に給電する。各器の定格は{} kVA、"
    "二次巻線の定格電圧は{} Vで、端子電圧はこの値に等しい。損失と励磁電流を無視する。"
    "各巻線の定格電流を超えない三相負荷の最大皮相電力はいくらか。"
)
MAG_TEXT = (
    "変電所で単相変圧器の無負荷試験を行った。一次電圧は{} V、無負荷電流は{} A、"
    "入力有効電力は{} Wである。電圧と電流は正弦波とし、巻線の電圧降下と銅損を無視する。"
    "無負荷電流のうち電圧と直交する励磁分の実効値を求めよ。"
)
DC_TEXT = (
    "変電所の直流操作電源が停電し、満充電の{} Ahの蓄電池だけで{} h給電する。"
    "使用できる電気量は公称容量の{} %である。制御負荷は全期間一定で、最初の{} minだけ"
    "別の負荷が{} Aを追加消費する。充電、損失、放電率による容量変化を無視し、"
    "使用可能量をちょうど使い切るとき、一定の制御負荷電流は何Aか。"
)


def _need(ok, reason):
    if not ok:
        raise ValueError("HOLD: " + reason)


def _visible_result(stem):
    # Full grammars: do not trust an author family/target tag, nor recover a
    # missing phase balance, parallel load, allowable discharge or time unit.
    from fractions import Fraction
    rational = r"([0-9]{1,4}(?:\.[0-9]{1,3})?)"
    tm = re.fullmatch(
        r"変電所で単相変圧器の無負荷試験を行った。一次電圧は" + rational +
        r" V、無負荷電流は" + rational + r" A、入力有効電力は" + rational +
        r" Wである。電圧と電流は正弦波とし、巻線の電圧降下と銅損を無視する。"
        r"無負荷電流のうち電圧と直交する励磁分の実効値を求めよ。", stem)
    if tm:
        v,i,w = map(sp.Rational, tm.groups())
        _need(v>0 and i>0 and 0<w<v*i,"open-circuit power infeasible")
        # Derive reactive power from the apparent-power triangle, then convert
        # to a quadrature current, independent of the author's current triangle.
        return "iin", sp.sqrt((v*i)**2-w**2)/v
    om = re.fullmatch(
        r"変電所の単相変圧器2台をV結線し、平衡三相負荷に給電する。各器の定格は"
        + rational + r" kVA、二次巻線の定格電圧は" + rational +
        r" Vで、端子電圧はこの値に等しい。損失と励磁電流を無視する。"
        r"各巻線の定格電流を超えない三相負荷の最大皮相電力はいくらか。", stem)
    if om:
        kva, v = map(Fraction, om.groups())
        _need(kva > 0 and v > 0, "nonpositive nameplate")
        # Terminal-line current equals the winding current on either free
        # end. Derive from per-phase voltage, not the author's bank multiplier.
        current = sp.Rational(kva) * 1000 / sp.Rational(v)
        return "s_va", 3 * (sp.Rational(v) / sp.sqrt(3)) * current
    dm = re.fullmatch(
        r"変電所の直流操作電源が停電し、満充電の" + rational + r" Ahの蓄電池だけで" + rational +
        r" h給電する。使用できる電気量は公称容量の" + rational +
        r" %である。制御負荷は全期間一定で、最初の" + rational + r" minだけ別の負荷が" +
        rational + r" Aを追加消費する。充電、損失、放電率による容量変化を無視し、"
        r"使用可能量をちょうど使い切るとき、一定の制御負荷電流は何Aか。", stem)
    if dm:
        cap, h, frac, minutes, extra = map(Fraction, dm.groups())
        _need(cap > 0 and h > 0 and 0 < frac <= 100 and 0 < minutes <= 60*h and extra > 0,
              "invalid discharge intervals")
        # Independently integrate stationary loads in coulombs on two disjoint
        # intervals, then solve the linear charge-conservation equation.
        x = sp.Symbol("base")
        dt1, dt2 = 60*minutes, 3600*h - 60*minutes
        use = dt1*(x+extra) + dt2*x
        value, = sp.solve(use-sp.Rational(cap*frac*36), x)
        _need(value > 0, "no positive stationary current")
        return "il", value
    raise ValueError("HOLD: unknown or incomplete visible station problem")


def blind(_, view):
    stem = view["stem"]
    if not stem.startswith(("変電所の単相変圧器", "変電所の直流操作電源", "変電所で単相変圧器の無負荷試験")):
        return existing_blind(view)
    target, exact = _visible_result(stem)
    opts = view["choices"]
    _need(len(opts)==5 and len({c["id"] for c in opts})==5, "invalid choice identities")
    for x, y in itertools.combinations(opts, 2):
        _need(not too_close(x["text"], y["text"], target), "duplicate or near printed options")
    matches = [c["id"] for c in opts if c["text"] == format_choice(exact, target)]
    _need(len(matches) == 1, "no unique displayed solution")
    return matches[0]


def create(kind, values, seed):
    """Generate one expressly synthetic, standalone A item. Units are in the stem."""
    _need(kind in SEMANTICS and type(seed) is int, "unknown drill family or seed")
    vals = tuple(map(sp.Rational, map(str, values)))
    U = _ureg()
    if kind == MAG:
        v, i, w = vals
        _need(v>0 and i>0 and 0<w<v*i, "invalid no-load measurements")
        target = "iin"
        iw = w/v
        z = sp.sqrt(i*i-iw*iw)
        iq, vq, wq = float(i)*U.ampere, float(v)*U.volt, float(w)*U.watt
        quantity = ((iq**2-(wq/vq)**2)**0.5).to("ampere").magnitude
        opts=[("鉄損に対応する同相分を答えた。",iw),
              ("無負荷電流全体を励磁分とした。",i),
              ("電流成分を大きさの差で求めた。",i-iw),
              ("電流成分を大きさの和で求めた。",i+iw),
              ("同相分の二乗を差し引かず加えた。",sp.sqrt(i*i+iw*iw))]
        stem=MAG_TEXT.format(*values)
        steps=["無負荷入力の有効電力から、一次電圧と同相の電流分を求める。電圧と直交する分とはフェーザで合成する。",
               f"同相分＝{values[2]} W ÷ {values[0]} V。励磁分＝√[({values[1]} A)² − (同相分)²]。"]
    elif kind == OPEN:
        kva, v = vals
        _need(kva > 0 and v > 0, "invalid plate")
        target = "s_va"
        s = kva * 1000
        z = sp.sqrt(3)*s
        quantity = (float(kva)*U.kilovolt_ampere * 3**.5).to("volt_ampere").magnitude
        opts = [(r, y) for r,y in (("2台の定格を単純に加算。",2*s),("1台分だけを使用。",s),
            ("閉じたΔ結線の3台分を使用。",3*s),("巻線容量を√3で割った。",s/sp.sqrt(3)),
            ("V結線の利用率を1台の定格に掛けた。",s*sp.sqrt(3)/2))]
        stem = OPEN_TEXT.format(*values)
        steps = ["V結線では端の線電流とそこにつながる巻線電流が等しい。巻線電流の上限は1台の定格容量を巻線電圧で割った値。",
                 f"三相負荷の最大皮相電力＝√3 × {values[0]} kVA。"]
    else:
        cap,h,f,m,a=vals
        _need(cap>0 and h>0 and 0<f<=100 and 0<m<=60*h and a>0,"invalid battery conditions")
        target="il"
        charge=cap*f/100; transient=a*m/60
        z=(charge-transient)/h
        _need(z>0, "insufficient capacity for auxiliary discharge")
        quantity=((float(cap)*U.ampere_hour*float(f)/100 - float(a)*U.ampere*float(m)*U.minute)
                  /(float(h)*U.hour)).to("ampere").magnitude
        opts=[("追加負荷を除かなかった。",charge/h),("放電上限を無視した。",(cap-transient)/h),
              ("追加負荷が全時間続くとした。",charge/h-a),("使用可能量を公称容量としたうえ、追加負荷も除かなかった。",cap/h),
              ("追加負荷の電気量を足した。",(charge+transient)/h)]
        opts=[(r,x) for r,x in opts if x>=0]
        stem=DC_TEXT.format(*values)
        steps=["使用可能量から、最初の区間だけ加わる負荷の消費量を引く。残りが全時間一定の制御負荷分。",
               f"制御負荷電流＝({values[0]} × {values[2]}/100 − {values[4]} × {values[3]}/60) Ah ÷ {values[1]} h。"]
    _need(abs(float(z)-quantity)<1e-9*max(1,abs(quantity)),"unit-bearing generator disagreement")
    t2,v2=_visible_result(stem)
    _need(target==t2 and sp.simplify(v2-z)==0,"exact independent solution disagreement")
    rng=random.Random(seed)
    choices,pos,reasons,removed=_format_learner_five(z,opts,rng,target)
    view=dict(stem=stem,choices=choices)
    _need(blind("calculation",view)==choices[pos]["id"],"visible blind disagreement")
    # Identity is independent of choice permutation and seed.
    sig=sha256((kind+":"+str(vals)).encode()).hexdigest()
    p=dict(id="pdr-"+sig[:24],case_fingerprint=sig,kind=kind,domain="substation",target=SEMANTICS[kind],
           unit_target=target,**view,answer_id=choices[pos]["id"],answer_index=pos,
           steps=steps+[f"有効数字3桁で {format_choice(z,target)}。"],
           svg="",past_score=0,peer_score=0,distractor_reasons=reasons,removed_distractors=removed,
           status="candidate",gates_passed=True,gates=dict(zip(sa.STAGES,("exact_separate_balance_and_pint",
           "pairwise_display_2pct","pending_corpus","pending_peer","unique_display_key","text_only"))))
    return dict(id="pdr-g-"+sig[:24],kind=kind,domain="substation",section="A",
                parts=[p],shared_stem="",source_type="calculation")


def build(corpus, witness, active, *, specs, extra=()):
    """Recheck old and new choices; select five different substation competencies.

    active: verified original and extant drill rows; extra: additional occupied
    peer groups (e.g. later admitted original families), not counted as inventory.
    """
    _need(type(corpus) is tuple and len(corpus)==539, "incomplete corpus")
    previous=[g for g in witness if g["kind"] in OLD]
    _need(len(previous)==len(OLD) and {g["kind"] for g in previous}==OLD, "missing audited drill families")
    _need(all(g["domain"]=="substation" and g["section"]=="A" for g in previous),"wrong witness topic/section")
    active=list(active)+list(extra)
    _need(not ({g["kind"] for g in active}&ALL), "occupied family in other mode")
    _need(isinstance(specs,list) and len(specs)==len(SEMANTICS) and
          {x.get("family") for x in specs}==SEMANTICS.keys(),"incomplete external drill specifications")
    rows=previous+[create(x["family"], x["values"], x["seed"]) for x in specs]
    prepared=sa.prepare(rows,corpus,"power",blind)
    _need(not prepared[2] and len(prepared[0])==5, "failed projected candidate")
    pool=sa._distinct_drill_pool(prepared,{"items":active})
    _need(len(pool[0])==5, "active ID, case or text collision")
    packet=sa.assemble(pool,"power","practice","substation")
    other=tuple(p["stem"] for g in active for p in g["parts"])
    _need(other, "missing cross-mode comparators")
    flat=[p for g in packet["items"] for p in g["parts"]]
    for p in flat:
        p['gates']['past_similarity']='verified_against_pinned_539'
        p['gates']['peer_similarity']='verified_members_and_reserved_inventory'
    packet['evidence'].update(canonical_topic=TOPIC,previously_verified=len(OLD),new_families=len(SEMANTICS),
        compared_reserved_slots=len(other),max_vs_reserved=max(max_similarity(p["stem"],other) for p in flat),
        reserved_identity_conflicts=0, reserved_family_conflicts=0)
    return packet
