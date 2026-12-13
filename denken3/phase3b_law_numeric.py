"""Two additional compulsory B families per synthetic paper, with blind readback.

12: independent measurements; 13: a linked pair, one fictional rule applies
to (b) only. These synthetic training rules are NOT electrical safety limits.
"""
from fractions import Fraction as F
from math import ceil
from random import Random
import re

from .choices import normalized, numeric_issue, shown_number
from .circuits import SVG, validate_markup
from .models import Choice, Item, Part, digest
from .phase3_law import _require

# Bookkeeping in W, not a claim about any real law. Wording is scoped to
# this exercise, never injected into a production legal-evidence channel.
REG = {
    "C": "【架空規定・実法令ではない】予備契約表甲：基準日2099年4月1日。"
         "一般契約では3時間平均の1.5倍以上を整数Wで契約する。仮契約は適用外。"
         "他の例外・経過措置なし。今回は一般契約である。",
    "D": "【架空規定・実法令ではない】余力計算表乙：基準日2099年4月1日。"
         "連系運転だけを対象とし、どの1台が停止しても供給できる電力の80 %以下を一般負荷とする。"
         "その範囲内で固定負荷分を先に差し引く。非常用は適用外。"
         "他の例外・経過措置なし。今回は非常用でない連系運転である。",
}
HEAD = {
    ("C", 12): "【合成】直流配線の二つの独立した試験で、他の分岐はない。"
              "試験Ⅰは負荷端{} V、負荷電力{} W。試験Ⅱは電源端{} V、負荷端{} V、電流{} A。",
    ("D", 12): "【合成】変換器と他負荷の有効電力を二つの独立した試験で調べた。"
               "運転時の変換効率は出力÷入力。待機時は出力ゼロ。切替時間と配線損失は無視する。"
               "試験Ⅰは40分間、出力{} W、効率{} %で運転し、残る20分間は入力{} Wで待機する。"
               "試験Ⅱは他負荷{} Wが常時あり、変換器は20分間、効率{} %で一定出力運転し、"
               "残る10分間は入力{} Wで待機する。合計の30分平均受電電力は{} W以下とする。",
    ("C", 13): "受電電力は連続する最初の2 hが{} W、次の1 hが{} Wで、それぞれ一定である。",
    ("D", 13): "独立3台の定格出力は順に{} W、{} W、{} W。1台目だけ定格の{} %までに出力を制限する。"
               "残り2台は定格まで出せる。全機とも運転可能範囲で連続調整でき、損失は無視する。"
               "固定負荷{} Wのほか、1台{} Wの同じ負荷を整数台追加する。台数の制約は電力の上限だけである。",
}
READ = {
    ("C", 12): r"【合成】直流配線の二つの独立した試験で、他の分岐はない。試験Ⅰは負荷端(\d+) V、負荷電力(\d+) W。試験Ⅱは電源端(\d+) V、負荷端(\d+) V、電流(\d+) A。",
    ("D", 12): (r"【合成】変換器と他負荷の有効電力を二つの独立した試験で調べた。"
                r"運転時の変換効率は出力÷入力。待機時は出力ゼロ。切替時間と配線損失は無視する。"
                r"試験Ⅰは40分間、出力(\d+) W、効率(\d+) %で運転し、残る20分間は入力(\d+) Wで待機する。"
                r"試験Ⅱは他負荷(\d+) Wが常時あり、変換器は20分間、効率(\d+) %で一定出力運転し、"
                r"残る10分間は入力(\d+) Wで待機する。合計の30分平均受電電力は(\d+) W以下とする。"),
    ("C", 13): r"受電電力は連続する最初の2 hが(\d+) W、次の1 hが(\d+) Wで、それぞれ一定である。",
    ("D", 13): (r"独立3台の定格出力は順に(\d+) W、(\d+) W、(\d+) W。1台目だけ定格の(\d+) %までに出力を制限する。"
                r"残り2台は定格まで出せる。全機とも運転可能範囲で連続調整でき、損失は無視する。"
                r"固定負荷(\d+) Wのほか、1台(\d+) Wの同じ負荷を整数台追加する。台数の制約は電力の上限だけである。"),
}


def _feeder(i):
    v, a = 100, 12 + i
    s, t, amp = 112 + i, 106, 9
    p = v*a
    loss = (s-t)*amp
    return (v, p, s, t, amp), [
        ("試験Ⅰの負荷電流", "A",
         ["直流の負荷電力は負荷端電圧と電流の積。電源端の値ではない。",
          f"{v}×I＝{p} の両辺を{v}で割ると I＝{p}÷{v}＝{a} A。"],
         [(a, "電圧と電力を同じ場所で使う。"), (2*a, "往復で電流を足してしまった。"),
          (a*10, "電圧を一桁小さく読んだ。"), (amp, "別の試験の測定値。"),
          (a+amp, "同時に流れる二負荷として加算した。")]),
        ("試験Ⅱだけで求める配線全体の損失電力", "W",
         ["分岐がないので両端で電流は共通。入力と負荷電力の差だけが配線で失われる。",
          f"({s}−{t}) V×{amp} A＝{loss} W。試験Ⅰの電流は使わない。"],
         [(loss, "電圧降下に同じ試験の電流を掛ける。"), (s*amp, "電源端の電力。"),
          (t*amp, "負荷端の電力。"), (2*loss, "全降下を往復で二重計上した。"),
          ((s-t)*a, "試験Ⅰの電流を流用した。")])]


def _converter(i):
    # Trial I: invert efficiency. Trial II: integrate the energy allowance.
    output, eta, standby = 810 + 108*i, 90, 90
    other, rate, idle, limit = 420, 80, 60, 1440 + 100*i
    active = output*100//eta
    avg = (2*active+standby)//3
    spare = limit-other
    available = (3*spare-idle)//2
    useful = available*rate//100
    return (output, eta, standby, other, rate, idle, limit), [
        ("試験Ⅰの変換器だけの1時間平均入力電力", "W",
         ["効率は出力÷入力。入力を逆算するので、出力に効率を掛けずに割る。",
          f"運転中の入力は {output}÷({eta}/100)＝{active} W。待機分はそのまま入力。",
          f"1時間のうち運転は2/3、待機は1/3。平均は (2×{active}＋{standby})÷3＝{avg} W。"],
         [(avg, "各入力を継続時間で重み付けしている。"),
          (active, "60分間すべて運転とした。"),
          (2*active//3, "待機入力をゼロとした。"),
          ((active+standby)//2, "二つの時間帯を同じ長さとした。"),
          ((2*output+standby)//3, "運転時の出力をそのまま入力とした。")]),
        ("試験Ⅱの条件だけで求める、運転中の変換器の最大出力電力", "W",
         [f"平均の枠から他負荷を引くと {limit}−{other}＝{spare} W。これは30分間の平均である。",
          f"30分の枠をW・分で計算し、待機10分の分を引く。運転20分に回せる入力は "
          f"({spare}×30−{idle}×10)÷20＝{available} W。",
          f"今度は入力から出力を求めるので {available}×({rate}/100)＝{useful} W。"],
         [(useful, "待機・他負荷・運転時間を考えた上で変換損失を引いている。"),
          (available, "入力の上限を出力としている。"),
          (spare*rate//100, "変換器の30分平均入力が運転中も続くとした。"),
          (spare*3*rate//200, "待機中の入力を数えなかった。"),
          ((3*limit-idle)*rate//200, "他負荷を差し引かなかった。")])]


def _contract(i):
    first, second = 600 + 30*i, 302 + 30*i
    wh = 2*first + second
    rounded, floor = (wh+1)//3, wh//3
    cap = wh//2
    return (first, second), [
        ("3時間の平均受電電力に最も近い値", "W",
         ["電力量は電力と時間の積。まず時間が違う二つの長方形の面積を足す。",
          f"({first}×2＋{second}×1) Wh＝{wh} Wh。{wh}÷3＝{floor}＋2/3 W。"
          f"最も近いのは{rounded} W。次に使うのは丸める前の分数。"],
         [(rounded, "小数部分が1/2より大きい。"), (floor, "整数部で切り捨てた。"),
          ((first+second)//2, "二つの区間を同じ長さとした。"), (first, "最大と平均が逆。"),
          (wh, "電力量の数値を時間で割っていない。")]),
        ("(a)の丸め前の平均から、表甲に従う最小契約電力を求めよ。", "W",
         ["「以上」なので等しい値もよい。先に整数へ丸めると、境界を越えることがある。",
          f"1.5＝3/2。({wh}÷3)×(3÷2) の3を約分すると {wh}÷2＝{cap} W。"],
         [(cap, "表の倍率を丸め前の平均に掛ける。"), (cap+1, "先に(a)の選択値を使い端数を切り上げた。"),
          (floor, "平均を切り捨て、倍率も省いた。"), (3*first//2, "最大値を基準にした。"),
          (rounded, "倍率を掛けず平均をそのまま使った。")])]


def _reserve(i):
    x, y, z, percent, fixed, step = 1000, 850, 500, 55+5*i, 200, 60
    cap = x*percent//100
    firm = cap+z
    room = firm*4//5 - fixed
    extra = room//step*step
    edge = ((room, "余力の端数まで負荷に使っており整数台にならない。") if room%step else
            (extra-step, "上限ぴったりは不可とした。「以下」なので等号も許される。"))
    return (x, y, z, percent, fixed, step), [
        ("出力制限を考慮し、どの1台が停止しても残り2台で供給できる最大電力（表乙の80 %を掛ける前）", "W",
         [f"1台目は {x}×({percent}/100)＝{cap} W。銘板でなく、出せる電力で比べる。",
          f"供給可能な組合せの最小値が保証できる上限。使える電力の合計が最小になるのは {y} W の停止で、"
          f"残りは {cap}＋{z}＝{firm} W。"],
         [(firm, "制限後の大きい1台を差し引いている。"),
          (cap+y, "最小の1台を止めた場合だけを見た。"),
          (y+z, "定格だけで最大の1台を判定した。"),
          (cap+y+z, "停止する機器を除かなかった。"),
          (firm*4//5, "表の負荷制限を先に掛けた。")]),
        ("(a)と表乙から、固定負荷に追加して同時に使用できる負荷の合計電力の最大値", "W",
         [f"固定分も一般負荷。80 %＝4/5 なので、追加分は {firm}×4÷5−{fixed}＝{room} W 以下。",
          f"負荷を分割できないため {room}÷{step} の整数部分 {extra//step} 台、計 {extra} W。"
          f"あと1台では {extra+step} W になり、余力を超える。"],
         [(extra, "規定上限と整数台の条件を両方満たす最大の追加分。"), edge,
          (extra+step, "最大台数からさらに1台を加えると余力を超える。"),
          ((firm-fixed)//step*step, "表の80 %を適用していない。"),
          (((firm+y)*4//5-fixed)//step*step, "停止を考慮せず3台分で判定した。")])]


AUTHORS = {("C", 12): _feeder, ("D", 12): _converter, ("C", 13): _contract, ("D", 13): _reserve}
OBJECTIVES = {("C", 12): "直流の二つの試験の電力収支", ("D", 12): "変換器の待機損失と時間別の最大需要",
              ("C", 13): "平均需要・丸め前の契約境界", ("D", 13): "出力制限下の単一停止・整数台数と負荷限度"}


def numeric(mode, n, seed, source=False):
    _require((mode, n) in AUTHORS and type(seed) is int and 0 <= seed < 2**31
             and type(source) is bool and (mode == "C" or not source), "numeric request")
    params, targets = AUTHORS[mode, n](0 if source else 1 + seed % 4)
    family = f"law-synthetic-{mode.lower()}-{n}"
    ident = family + ("-source" if source else "")
    parts = []
    for j, (prompt, unit, notes, choices) in enumerate(targets):
        opts = [Choice(id="k-"+digest([ident, seed, j, i])[:16], value=str(value), unit=unit,
                       model_id=f"misread-{i}" if i else None, rationale=why)
                for i, (value, why) in enumerate(choices)]
        answer = opts[0].id
        Random(f"{ident}:{seed}:{j}").shuffle(opts)
        rd = mode == "C" and n == 13 and not j
        parts.append(Part(id="ab"[j], prompt=prompt, unit=unit, choices=opts, explanation=notes,
                          expected=f"{choices[1][0]}.66666667" if rd else str(choices[0][0]),
                          mode="nearest" if rd else "exact", answer=answer, places=0,
                          interval=[f"{choices[1][0]}.66666666", f"{choices[1][0]}.66666667"] if rd else None,
                          points=7 if j or n == 13 else 6, depends_on="a" if n == 13 and j else None))
    return Item(id=ident, section="B", subject="law", kind="numeric", topic="b", parts=parts,
                stem=(REG[mode] if n == 13 else "") + HEAD[mode, n].format(*params),
                law_refs=[family] if n == 13 else [], source_refs=["isolated-synthetic"],
                family=family, objective=OBJECTIVES[mode, n], recipe=family,
                recipe_version="law-numeric-3" if mode == "D" else "law-numeric-2", seed=seed)


def read_parameters(mode, n, item):
    prefix = REG[mode] if n == 13 else ""
    _require(item.stem.startswith(prefix) and item.law_refs == ([f"law-synthetic-{mode.lower()}-13"]
             if n == 13 else []), "rule scope, table, exception or version")
    matched = re.fullmatch(READ[mode, n], item.stem[len(prefix):])
    _require(matched, "shared stem, measurements or units")
    vals = tuple(int(v) for v in matched.groups())
    _require(all(0 < value < 100000 for value in vals), "physical domain")
    return vals


def _independent(mode, n, values):
    # Read numbers from the actual stem and solve without consulting answer IDs.
    if n == 12 and mode == "C":
        v, power, supply, load, current = values
        _require(supply > load, "non-positive drop")
        # I² = P / R from equivalent load resistance; KCL at the two ends.
        r = F(v*v, power)
        i = F(power, v)
        _require(i*i*r == power, "energy balance")
        return i, supply*current - load*current
    if n == 12:
        out, eta, standby, other, rate, idle, limit = values
        _require(eta < 100 and rate < 100 and limit > other+idle, "converter domain")
        # (a) Overall average = duty-weighted output + both sources of loss.
        losses = F(out*(100-eta), eta)
        mean = F(2,3)*(out+losses)+F(standby,3)
        # (b) Headroom relative to *constant* input at the limit; credit
        # the unused standby margin during the shorter off-window.
        baseline = limit-other
        active = baseline+F(baseline-idle,2)
        max_out = active - active*F(100-rate,100)
        _require((3*other+idle+2*max_out*100/rate) == 3*limit, "demand cap")
        return mean, max_out
    if mode == "C":
        p, q = values
        avg = p - F(p-q, 3)
        # Verify minimal *integer* satisfying the bound by rearranging, rather
        # than reusing the nearest displayed answer to part (a).
        lower = ceil(F(3, 2)*avg)
        _require(2*(lower-1) < 2*p+q <= 2*lower, "integer threshold")
        return avg, lower
    x, y, z, pct, base, step = values
    cap = F(x*pct,100)
    _require(0 < pct < 100 and len({cap,y,z}) == 3, "derating")
    scenarios = (cap+y, cap+z, y+z)
    worst = min(scenarios)
    # Feasible for every outage, and maximal: try the next whole load too.
    def fits(count):
        return all(5*(base+count*step) <= 4*available for available in scenarios)
    _require(fits(0), "mandatory load exceeds supply")
    lo, hi = 0, int(worst//step)+1
    while lo+1 < hi:
        mid = (lo+hi)//2
        if fits(mid):
            lo = mid
        else:
            hi = mid
    _require(lo > 0 and fits(lo) and not fits(lo+1), "not maximal")
    return worst, lo*step


def diagram(mode, values):
    # Q12: paired flow diagrams distinguish the two independent trials.
    if mode == "C":
        voltage, power, sending, load, current = values
        first = ("負荷端", f"{voltage} V", "負荷", f"{power} W")
        second = ("電源端", f"{sending} V", "負荷端", f"{load} V")
        label = f"電流 {current} A"
    else:
        out, eta, standby, other, rate, idle, limit = values
        first = (f"運転40分・{eta}%", f"出力 {out} W", "待機20分", f"入力 {standby} W")
        second = (f"運転20分・{rate}%", "出力を求める", "待機10分", f"入力 {idle} W")
        label = f"他{other} W・平均≦{limit} W"
    # A bracket joins the readings of one trial; it does not depict a wire.
    parts = [f'<svg xmlns="{SVG}" viewBox="0 0 300 198" width="300" height="198">']
    for i, fields in enumerate((first, second)):
        top = 6+96*i
        prefix = ("試験Ⅰ", f"試験Ⅱ  {label}")[i]
        parts.append(f'<text x="10" y="{top+14}" font-size="15">{prefix}</text>')
        parts.append(f'<rect x="5" y="{top+20}" width="290" height="66" fill="#eef6ff" stroke="#335577"/>')
        for j, field in enumerate(fields):
            parts.append(f'<text x="{76+(j//2)*148}" y="{top+45+(j%2)*26}" text-anchor="middle" '
                         f'font-size="16" fill="#142336">{field}</text>')
    return "".join(parts) + "</svg>"


def check_numeric(mode, n, item, svg):
    values = read_parameters(mode, n, item)
    if n == 12:
        _require(svg == diagram(mode, values), "measurement diagram disagrees")
        validate_markup(svg, SVG, "svg")
    else:
        _require(not svg, "unexpected diagram")
    a, b = item.parts
    _require((a.id, b.id, a.depends_on, b.depends_on) ==
             ("a", "b", None, "a" if n == 13 else None), "B dependence")
    results = []
    for j, (part, exact) in enumerate(zip(item.parts, _independent(mode, n, values), strict=True)):
        unit = "A" if mode == "C" and n == 12 and j == 0 else "W"
        _require(part.unit == unit and not numeric_issue(part), "numeric precision or unit")
        measured = {c.id: normalized(shown_number(c, part.places, part.significant), c.unit, unit)
                    for c in part.choices}
        ordered = sorted((abs(q-exact), key) for key, q in measured.items())
        _require(ordered[0][0] < ordered[1][0] and ordered[0][1] == part.answer, "nonunique or wrong")
        if mode == "C" and n == 13 and j == 0:
            _require(part.mode == "nearest" and part.interval and
                     F(part.interval[0]) <= exact <= F(part.interval[1]), "interval excludes exact demand")
        else:
            _require(part.mode == "exact" and F(part.expected) == exact, "wrong propagated result")
        results.append({"exact": str(exact), "unit": unit, "distance_margin": str(ordered[1][0]-ordered[0][0]),
                        "choices": {k: str(q) for k, q in measured.items()}})
    return {"independent": results, "dependency": b.depends_on,
            "legal_influence": ["none", "fictional-table-only" if n == 13 else "none"],
            "reason": "契約条件は(b)のみ。法定基準値ではない。" if n == 13 else
                      "二つの測定の電力関係だけを扱う。法的適否を判定しない。"}
