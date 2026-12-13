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
         "連系運転だけを対象とし、最大の1台を除いた出力合計の80 %までを一般負荷とする。"
         "その範囲内で固定負荷分を先に差し引く。非常用は適用外。"
         "他の例外・経過措置なし。今回は非常用でない連系運転である。",
}
HEAD = {
    ("C", 12): "【合成】直流配線の二つの独立した試験で、他の分岐はない。"
              "試験Ⅰは負荷端{} V、負荷電力{} W。試験Ⅱは電源端{} V、負荷端{} V、電流{} A。",
    ("D", 12): "【合成】交流変換器を二つの独立条件で測定した。"
              "試験Ⅰは入力{} W、変換効率{} %。試験Ⅱは有効出力{} W、変換損失{} W。",
    ("C", 13): "受電電力は連続する最初の2 hが{} W、次の1 hが{} Wで、それぞれ一定である。",
    ("D", 13): "運転可能な独立3台の定格出力は{} W、{} W、{} W。固定負荷は{} Wである。",
}
READ = {
    ("C", 12): r"【合成】直流配線の二つの独立した試験で、他の分岐はない。試験Ⅰは負荷端(\d+) V、負荷電力(\d+) W。試験Ⅱは電源端(\d+) V、負荷端(\d+) V、電流(\d+) A。",
    ("D", 12): r"【合成】交流変換器を二つの独立条件で測定した。試験Ⅰは入力(\d+) W、変換効率(\d+) %。試験Ⅱは有効出力(\d+) W、変換損失(\d+) W。",
    ("C", 13): r"受電電力は連続する最初の2 hが(\d+) W、次の1 hが(\d+) Wで、それぞれ一定である。",
    ("D", 13): r"運転可能な独立3台の定格出力は(\d+) W、(\d+) W、(\d+) W。固定負荷は(\d+) Wである。",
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
    p, eff = 1000 + i*100, 85
    out, loss = 640 + 20*i, 80
    q = p*eff//100
    return (p, eff, out, loss), [
        ("試験Ⅰの有効出力", "W",
         ["効率は出力を入力で割った割合。百分率は100で割ってから入力に掛ける。",
          f"{p}×({eff}÷100)＝{q} W。残りの{p-q} Wは損失。"],
         [(q, "入力のうち出力になった分。"), (p-q, "出力と損失が逆。"),
          (p, "効率を100 %とした。"), (p+loss, "別試験の損失を加算。"),
          (q*10, "百分率を10で割った。")]),
        ("試験Ⅱだけで求める必要入力電力", "W",
         ["出力を得る前に熱などになる損失も入力から供給する。入力＝出力＋損失。",
          f"{out}＋{loss}＝{out+loss} W。試験Ⅰの効率を仮定しない。"],
         [(out+loss, "出力と内部損失を合わせる。"), (out-loss, "損失の向きが逆。"),
          (out, "損失を無視した。"), (out+loss*2, "損失を二重に加えた。"),
          (loss, "損失だけを入力にした。")])]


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
    x, y, z, fixed = 800, 500 + 20*i, 400, 180
    firm = y+z
    usable = firm*4//5 - fixed
    return (x, y, z, fixed), [
        ("最大の1台を除いた2台の出力合計", "W",
         ["大きい1台が使えないとき、残すのは小さい方の2台。",
          f"{x} Wを除くので、{y}＋{z}＝{firm} W。"],
         [(firm, "小さい2台の合計。"), (x+y, "最小の1台を除いた。"),
          (x+z, "中間の1台を除いた。"), (x, "除く機器だけを残した。"),
          (x+y+z, "停止する分を引かなかった。")]),
        ("(a)と表乙から、固定負荷に追加できる一般負荷の最大電力", "W",
         ["固定負荷も上限枠を使う。先に運転できる出力の80 %を計算し、後で固定分を引く。",
          f"80 %＝4/5。{firm}×4÷5−{fixed}＝{usable} W。"],
         [(usable, "上限から先取り分を引いた値。"), (firm*4//5, "固定負荷を引かなかった。"),
          (firm-fixed, "上限を100 %とした。"), ((firm-fixed)*4//5, "先に固定負荷を差し引いた。"),
          (firm*4//5+fixed, "固定分の効果を逆にした。")])]


AUTHORS = {("C", 12): _feeder, ("D", 12): _converter, ("C", 13): _contract, ("D", 13): _reserve}
OBJECTIVES = {("C", 12): "直流の二つの試験の電力収支", ("D", 12): "変換器の効率と内部損失",
              ("C", 13): "平均需要・丸め前の契約境界", ("D", 13): "単一停止と供給余力の条件付き上限"}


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
                recipe_version="law-numeric-2", seed=seed)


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
        pin, eta, pout, loss = values
        _require(eta < 100, "non-physical efficiency")
        efficiency = F(pout, pout+loss)
        return pin-F(pin*(100-eta), 100), F(pout, efficiency)
    if mode == "C":
        p, q = values
        avg = p - F(p-q, 3)
        # Verify minimal *integer* satisfying the bound by rearranging, rather
        # than reusing the nearest displayed answer to part (a).
        lower = ceil(F(3, 2)*avg)
        _require(2*(lower-1) < 2*p+q <= 2*lower, "integer threshold")
        return avg, lower
    x, y, z, base = values
    _require(len({x,y,z}) == 3 and min(x,y,z) > 0, "non-unique largest")
    worst = min(x+y, x+z, y+z)
    extra = worst - F(worst, 5) - base
    _require(extra > 0 and 5*(extra+base) == 4*worst, "wrong allowance")
    return worst, extra


def diagram(mode, values):
    # Q12: paired flow diagrams distinguish the two independent trials.
    if mode == "C":
        voltage, power, sending, load, current = values
        first = ("負荷端", f"{voltage} V", "負荷", f"{power} W")
        second = ("電源端", f"{sending} V", "負荷端", f"{load} V")
        label = f"電流 {current} A"
    else:
        pin, eff, out, lost = values
        first = ("入力", f"{pin} W", "変換効率", f"{eff} %")
        second = ("内部損失", f"{lost} W", "出力", f"{out} W")
        label = "別条件"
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
