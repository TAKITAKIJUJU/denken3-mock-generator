"""Two-state readings. Exact quantities are reconstructed from the printed table."""
import sympy as sp

from .numeric import comparison, display, exact

SERIES = {"theory": ("transient", "coil_energy", "capacitor_charge"),
          "power": ("sending", "hydro_output", "copper_loss")}
# domain, column labels, output unit, stem, quantity, fast cue, applicability, pitfall
TABLES = {
    "coil_energy": ("magnetism", "L [mH]", "I [A]", "mJ",
        "表の各条件でコイルに蓄えられる磁気エネルギー [mJ] の組合せを選べ。磁気飽和は無視する。",
        "磁気エネルギー", "電流の比を二乗してからインダクタンスの比を掛ける。",
        "電流によらず自己インダクタンスが一定である。", "電流の変化を一次の比で扱わない。"),
    "capacitor_charge": ("electrostatics", "C [μF]", "V [V]", "μC",
        "未充電の静電容量 C と 24 μF のコンデンサを直列に接続して全体に電圧 V を加えた。表の各条件で蓄えられる電荷の大きさ [μC] の組合せを選べ。",
        "電荷", "容量の積を和で割ってから全電圧を掛ける。",
        "中間導体に正味の電荷がない直列接続である。", "エネルギーの式と混同して電圧を二乗しない。"),
    "hydro_output": ("hydro", "H [m]", "Q [m³/s]", "kW",
        "水力発電所の有効落差と使用水量を表に示す。総合効率は両条件とも80 %、水の密度は1000 kg/m³、重力加速度は9.8 m/s²とする。発電出力 [kW] の組合せを選べ。",
        "発電出力", "共通係数を先に作り、落差と流量の積に掛ける。",
        "表は損失水頭を引いた有効落差を示す。", "効率で割ると入力を逆算することになる。"),
    "copper_loss": ("substation", "Pₙ [W]", "負荷率 [%]", "W",
        "変圧器の定格銅損と、定格電流に対する負荷電流の百分率を表に示す。巻線抵抗が変わらないとき、各運転点の銅損 [W] の組合せを選べ。",
        "銅損", "電流の百分率を小数に直し、その二乗を定格銅損に掛ける。",
        "巻線抵抗が一定で漂遊負荷損を含めない。", "鉄損を加えたり、負荷率をそのまま掛けたりしない。"),
}


def readings(kind, k):
    return {
        "coil_energy": ((10+k, 6), (20+k, 3)),
        "capacitor_charge": ((10*k, 12), (30*k, 6)),
        "hydro_output": ((40+k, 6), (60+k, 3)),
        "copper_loss": ((300+10*k, 80), (500+10*k, 40)),
    }[kind]


def derive(kind, state):
    a, b = map(exact, state)
    # Return an intermediate, its downstream map, a separate physical
    # derivation and the substitution used for the learner.
    if kind == "coil_energy":
        i = sp.Symbol("i")
        return b**2, lambda t: a*t/2, sp.integrate(a*i, (i, 0, b)), f"{a} × {b}² / 2"
    if kind == "capacitor_charge":
        return 24*a/(a+24), lambda t: t*b, b/(1/a+sp.Rational(1,24)), f"24 × {a} / ({a} + 24) × {b}"
    if kind == "hydro_output":
        return 49*a*b/5, lambda t: 4*t/5, (1000*b)*a*sp.Rational(98, 10)*80/100/1000, f"9.8 × {a} × {b} × 0.8"
    if kind == "copper_loss":
        return b/100, lambda t: a*t**2, a*b**2/10000, f"{a} × ({b} / 100)²"
    raise ValueError("unknown comparison")


def states(x):
    return [(x["a"], x["b"]), (x["c"], x["d"])]


def make_pair(kind, x, seed):
    def solve(state):
        mid, convert, _, _ = derive(kind, state)
        return convert(mid)

    rows = states(x)
    pair = comparison(rows, solve, lambda s: derive(kind, s)[2], seed)
    # The rounded intermediate must select the same unique printed pair.
    rounded = []
    for state in rows:
        mid, convert, _, _ = derive(kind, state)
        rounded.append(exact(convert(sp.Rational(display(mid)))))
    require_stable(pair, rounded)
    return pair


def require_stable(pair, values):
    if len(values) != 2 or len(pair["choices"]) != 5:
        raise ValueError("invalid pair")
    labels = [c["text"].removeprefix("（ア）").split("　（イ）") for c in pair["choices"]]
    for axis, value in enumerate(values):
        target = sp.Rational(labels[pair["answer_index"]][axis])
        if any(abs(value - sp.Rational(v)) <= abs(value-target)
               for v in {row[axis] for row in labels} if sp.Rational(v) != target):
            raise ValueError("unstable rounded comparison")


def explain(kind, x, part):
    from .explanations import _attach
    _, left, right, unit, _, name, cue, conditions, pitfalls = TABLES[kind]
    rows = [derive(kind, s) for s in states(x)]
    result = tuple(r[2] for r in rows)
    reference = make_pair(kind, x, 0)
    if sorted(c["text"] for c in reference["choices"]) != sorted(c["text"] for c in part["choices"]):
        raise ValueError("invalid comparison alternatives")
    law = {
        "coil_energy": "電流を零から増やすときの磁束鎖交数と電流のグラフの三角形の面積が蓄積エネルギーになる。",
        "capacitor_charge": "二つに等量の電荷が蓄えられ、各電圧の和が電源電圧になるので、電荷を全電圧で割った合成容量は容量の逆数の和の逆数になる。",
        "hydro_output": "毎秒通過する水の質量に重力加速度と落差を掛けると水の仕事率が得られ、その一部が電気出力になる。",
        "copper_loss": "巻線で消費する電力は抵抗と電流の二乗の積なので、定格時との比を取ると抵抗が消える。",
    }[kind]
    return _attach(part, result=result, unit=unit, look=f"表の二行で{name}を決める量の変化に着目する。",
        steps=[cue], shortcut="片方の値を求め、倍率からもう一方の候補を絞る。",
        conditions=conditions, pitfalls=pitfalls, intuition=law,
        symbols=[(left, "表の中央列"), (right, "表の右列")], pair_anchor=name,
        working=[(f"条件（{letter}）の行から二量を取り出して{name}を求める。",
                  f"X_{letter} = {expr} ≈ {display(value)} {unit}")
                 for letter, (_, _, value, expr) in zip("アイ", rows)])
