"""Bounded parameter design and independent physical models for theory questions."""

from dataclasses import dataclass
from random import Random
from typing import Callable
from xml.etree.ElementTree import Element, SubElement, tostring

import sympy as sp


@dataclass(frozen=True)
class Part:
    target: str
    prompt: str
    unit: str
    formula: str
    walkthrough: str
    mutations: tuple[tuple[str, str, Callable], ...]


@dataclass(frozen=True)
class Recipe:
    topic: str
    method: str
    stem: str
    pool: dict[str, tuple[int, ...]]
    forward: Callable
    parts: tuple[Part, ...]
    figure: str = ""


def mistake(key, reason, value):
    return key, reason, value


def pick(start, stop, step=1):
    return tuple(range(start, stop + 1, step))


def parameters(recipe, seed, attempt):
    rng = Random(f"{seed}:{attempt}")
    return {name: str(rng.choice(options)) for name, options in recipe.pool.items()}


def values(recipe, params):
    if params.keys() != recipe.pool.keys() or any(
        value not in {str(option) for option in recipe.pool[name]} for name, value in params.items()
    ):
        raise ValueError("parameters are outside the recipe domain")
    return {name: sp.Integer(value) for name, value in params.items()}


NUMERIC = {
    "capacitor-energy": Recipe("electrostatics", "stored-energy",
        "静電容量 {c} μF のコンデンサを {v} V まで充電し、電源を取り外した。漏れは無視する。",
        {"c": pick(10, 40, 2), "v": pick(6, 24, 2)},
        lambda c, v: (c*v*v/2,),
        (Part("energy", "電源を取り外した直後に蓄えられているエネルギーはどれか。", "uJ",
              r"E=\frac{1}{2}CV^2",
              "電荷を少しずつ追加すると端子電圧は0から最終電圧まで直線的に上がる。平均の電圧は最終値の半分である。",
              (mistake("final-voltage", "充電の最初から最終電圧がかかるとみなした値。", lambda p, x: 2*x),
               mistake("double-half", "電圧の平均化を二度行った値。", lambda p, x: x/2),
               mistake("charge-only", "電荷の数値をそのままエネルギーとして扱った値。", lambda p, x: p["c"]*p["v"]),
               mistake("linear-voltage", "電圧を一度だけ掛けてから半分にした値。", lambda p, x: p["c"]*p["v"]/2))),)),
    "plate-gap": Recipe("electrostatics", "reverse-geometry",
        "平行板コンデンサの対向面積は {s} m²、誘電体の誘電率は {e} pF/m、静電容量は {c} pF である。端効果を無視する。",
        {"s": pick(1, 4), "e": (9, 12, 15), "c": (300, 450, 600, 750, 900)},
        lambda s, e, c: (1000*s*e/c,),
        (Part("gap", "極板間隔に最も近い値はどれか。", "mm", r"d=\frac{\varepsilon S}{C}",
              "極板を離すと同じ電圧で保持できる電荷が減る。容量と間隔の反比例関係を間隔について解き、mをmmに換算する。",
              (mistake("area-omitted", "対向面積を1 m²とみなした値。", lambda p, x: x/p["s"]),
               mistake("add-second-plate", "2枚の面積を足した値。", lambda p, x: 2*x),
               mistake("millimeter-factor", "mからmmへの換算倍率を10分の1にした値。", lambda p, x: x/10),
               mistake("dielectric-omitted", "誘電率の数値を1として扱った値。", lambda p, x: x/p["e"]))),)),
    "induction-turns": Recipe("electromagnetism", "invert-flux-rate",
        "コイルの全巻線を鎖交する1巻当たりの磁束が {f} mWb だけ一定の割合で減った。変化に要した時間は {t} ms で、誘導起電力の大きさは {v} V だった。",
        {"f": (2, 4, 5), "t": pick(10, 30, 5), "v": (8, 12, 16, 20)},
        lambda f, t, v: (v*t/f,),
        (Part("turns", "コイルの巻数に最も近いものはどれか。", "turn", r"N=\frac{|e|\Delta t}{|\Delta\Phi|}",
              "1巻の磁束変化率を求める。コイル全体の起電力は1巻の値を巻数分だけ加えたものになる。",
              (mistake("peak-factor", "一定変化に波形の実効値換算を持ち込んだ値。", lambda p, x: x*sp.sqrt(2)),
               mistake("rate-inverted", "磁束変化率の代わりに時間と磁束の比を用いた値。", lambda p, x: p["v"]*p["f"]/p["t"]),
               mistake("seconds-factor", "msからsへの換算で磁束との倍率差を一桁残した値。", lambda p, x: x/10),
               mistake("drop-duration", "変化時間を掛け忘れた値。", lambda p, x: x/p["t"]))),)),
    "magnetic-force": Recipe("electromagnetism", "decompose-perpendicular",
        "一様な磁束密度 {b} T の磁界内に電流 {i} A の直線導体がある。磁界と電流のなす角は30°、磁界内の導体長は {l} cm である。",
        {"b": (1, 2, 3), "i": pick(2, 12, 2), "l": pick(10, 40, 5)},
        lambda b, i, l: (b*i*l/200,),
        (Part("force", "導体が受ける磁気力の大きさに最も近い値はどれか。", "N", r"F=B I l\sin\theta",
              "力に寄与するのは磁界に垂直な成分である。長さをmに直し、磁界に対する垂直成分を使う。",
              (mistake("full-length", "磁界と導体が直角とみなした値。", lambda p, x: 2*x),
               mistake("parallel-component", "磁界に平行な成分を使った値。", lambda p, x: sp.sqrt(3)*x),
               mistake("omit-centimeter", "cmの数値をmとして使った値。", lambda p, x: 100*x),
               mistake("angle-fraction", "正弦の代わりに直角に対する角度の比を使った値。", lambda p, x: 2*x/3))),)),
    "loaded-divider": Recipe("dc", "load-changes-topology",
        "理想直流電源 {v} V に上側抵抗 {r} Ω と下側抵抗 {s} Ω の分圧回路をつないだ。負荷 {l} Ω は下側抵抗と並列に接続する。",
        {"v": pick(12, 36, 6), "r": (2, 3, 4, 6), "s": (4, 6, 8), "l": (3, 5, 9)},
        lambda v, r, s, l: (v/(1+r/s+r/l),),
        (Part("output", "負荷の端子電圧に最も近い値はどれか。", "V", r"R_{\mathrm{eq}}=\frac{R_2R_L}{R_2+R_L}",
              "分岐へ流れ込む電流は負荷電流と下側抵抗の電流の和になる。並列部を一つの抵抗に置き換え、電圧の配分を求める。",
              (mistake("no-load", "負荷を外したときの値。", lambda p, x: p["v"]*p["s"]/(p["r"]+p["s"])),
               mistake("series-load", "下側抵抗と負荷を直列として負荷だけの電圧を求めた値。", lambda p, x: p["v"]*p["l"]/sum(p[k] for k in "rsl")),
               mistake("series-block", "並列部の抵抗を抵抗値の和で置いた値。", lambda p, x: p["v"]*(p["s"]+p["l"])/sum(p[k] for k in "rsl")),
               mistake("upper-drop", "上側抵抗の電圧降下を答えた値。", lambda p, x: p["v"]-x))),), "divider"),
    "ac-branch": Recipe("ac", "phasor-branch-sum",
        "実効値 {v} V の正弦波電源に抵抗 {r} Ω と、誘導性リアクタンス {x} Ω の理想コイルを並列に接続した。",
        {"v": pick(24, 60, 12), "r": (3, 4, 6), "x": (8, 9, 12)},
        lambda v, r, x: (v*sp.sqrt(1/r**2+1/x**2),),
        (Part("line-current", "電源から流れ出す電流の実効値に最も近い値はどれか。", "A",
              r"I=\sqrt{(V/R)^2+(V/X_L)^2}",
              "抵抗枝の電流は電圧と同相、コイル枝の電流は90°遅れである。枝電流を複素平面で直交する成分として合成する。",
              (mistake("scalar-sum", "位相差を無視して枝電流を足した値。", lambda p, x: p["v"]/p["r"]+p["v"]/p["x"]),
               mistake("scalar-difference", "枝電流が反対向きとみなした値。", lambda p, x: abs(p["v"]/p["r"]-p["v"]/p["x"])),
               mistake("series-impedance", "素子を直列にしたときの値。", lambda p, x: p["v"]/sp.sqrt(p["r"]**2+p["x"]**2)),
               mistake("resistor-only", "抵抗枝だけの電流を用いた値。", lambda p, x: p["v"]/p["r"]))),)),
    "three-phase-delta": Recipe("three-phase", "line-versus-phase",
        "線間電圧 {v} V の平衡三相電源に、各相 {r} Ω の抵抗で構成した平衡Δ負荷を接続した。電圧と電流は実効値とする。",
        {"v": pick(120, 240, 30), "r": (10, 12, 15, 20)},
        lambda v, r: (sp.sqrt(3)*v/r,),
        (Part("line-current", "線電流の大きさに最も近い値はどれか。", "A", r"I_L=\sqrt{3}\frac{V_L}{R}",
              "Δ結線の枝には線間電圧が加わる。線電流は合流点で120°異なる枝電流の差となる。",
              (mistake("phase-only", "枝電流の大きさをそのまま答えた値。", lambda p, x: p["v"]/p["r"]),
               mistake("star-load", "Y結線の線電流を計算した値。", lambda p, x: x/3),
               mistake("arithmetic-difference", "2枝の電流の大きさをそのまま加えた値。", lambda p, x: 2*p["v"]/p["r"]),
               mistake("sum-three", "3枝の電流の大きさを合計した値。", lambda p, x: 3*p["v"]/p["r"]))),)),
    "rc-half-time": Recipe("transient", "inverse-exponential-decay",
        "初期電圧 {v} V のコンデンサを、時刻0から {r} kΩ の抵抗だけで放電する。静電容量は {c} μF である。ln 2 = 0.693 としてよい。",
        {"v": (6, 10, 12), "r": (2, 3, 4, 5), "c": (10, 12, 15, 20)},
        lambda v, r, c: (sp.Rational(693, 1000)*r*c,),
        (Part("time", "端子電圧が初期値の半分になる時刻に最も近い値はどれか。", "ms", r"t=RC\ln 2",
              "放電中は電圧が指数関数で減る。残った割合を1/2と置き、対数を取って時刻を求める。",
              (mistake("linear-half", "時定数の半分を使い、直線減少とみなした値。", lambda p, x: p["r"]*p["c"]/2),
               mistake("one-time-constant", "時定数そのものを半減時間とみなした値。", lambda p, x: p["r"]*p["c"]),
               mistake("invert-log", "対数を掛けずに割った値。", lambda p, x: p["r"]*p["c"]/sp.Rational(693, 1000)),
               mistake("wrong-prefix", "kΩとμFの積を秒とみなした値。", lambda p, x: 1000*x))),)),
    "meter-series": Recipe("measurement", "design-series-multiplier",
        "最大目盛が {i} mA、内部抵抗が {r} Ω の直流電流計を、{v} V で最大目盛になる電圧計に改造する。直列に抵抗を1個追加する。",
        {"i": (2, 4, 5), "r": (10, 20, 30, 40), "v": (2, 3, 4, 5)},
        lambda i, r, v: (1000*v/i-r,),
        (Part("multiplier", "追加する抵抗値に最も近い値はどれか。", "ohm", r"R_s=\frac{V}{I_m}-R_m",
              "最大目盛の電流が流れたとき、計器内部でも電圧が落ちる。残りの電圧を追加抵抗で負担させる。",
              (mistake("total-resistance", "計器と追加抵抗を合わせた値。", lambda p, x: x+p["r"]),
               mistake("add-internal", "合成抵抗に内部抵抗を加えた値。", lambda p, x: x+2*p["r"]),
               mistake("reverse-ratio", "拡大する電圧比を2倍とみなした値。", lambda p, x: p["r"]),
               mistake("voltage-half", "目標レンジを半分にした値。", lambda p, x: 500*p["v"]/p["i"]-p["r"]))),)),
    "meter-shunt": Recipe("measurement", "design-parallel-shunt",
        "内部抵抗 {r} Ω、最大目盛 {i} mA の直流電流計に分流器を並列に接続し、全電流 {m} mA で最大目盛を示すようにする。",
        {"r": (10, 20, 30, 40), "i": (2, 4, 5), "m": (20, 50, 100)},
        lambda r, i, m: (r*i/(m-i),),
        (Part("shunt", "分流器の抵抗値に最も近い値はどれか。", "ohm", r"R_s=R_m\frac{I_m}{I-I_m}",
              "並列の両枝の電圧は等しい。分流器を流れる電流は目標の全電流から計器電流を引いた値になる。",
              (mistake("use-full-current", "全電流がそのまま分流器に流れるとした値。", lambda p, x: p["r"]*p["i"]/p["m"]),
               mistake("invert-current", "計器電流と分流電流の比を逆にした値。", lambda p, x: p["r"]**2/x),
               mistake("more-current", "枝電流を差の代わりに和で求めた値。", lambda p, x: p["r"]*p["i"]/(p["m"]+p["i"])),
               mistake("share-voltage", "両枝の電圧が計器電圧の半分ずつとみなした値。", lambda p, x: x/2))),)),
    "opamp-gain": Recipe("electronics", "noninverting-feedback",
        "理想演算増幅器の非反転入力に直流 {v} V を加える。反転入力は {g} kΩ を介して接地し、{f} kΩ を介して出力へ接続する。負帰還が成立し、飽和しない。",
        {"v": (1, 2, 3), "g": (2, 3, 4), "f": (6, 8, 10)},
        lambda v, g, f: (v*(1+f/g),),
        (Part("output", "出力電圧に最も近い値はどれか。", "V", r"V_o=\left(1+\frac{R_f}{R_g}\right)V_i",
              "負帰還により両入力端子の電位差はゼロとみなせる。反転端子は出力を分圧した電圧になるので、分圧式を出力について解く。",
              (mistake("inverting-gain", "反転増幅回路の利得を使った値。", lambda p, x: -p["v"]*p["f"]/p["g"]),
               mistake("missing-one", "帰還抵抗による増加分だけを用いた値。", lambda p, x: x-p["v"]),
               mistake("unity", "電圧フォロワとして扱った値。", lambda p, x: p["v"]),
               mistake("swap-resistors", "帰還抵抗と接地側抵抗を入れ替えた値。", lambda p, x: p["v"]*(1+p["g"]/p["f"])))),)),
    "three-phase-star": Recipe("three-phase", "transform-connection",
        "理想平衡三相電源の線間電圧は {v} V（実効値）である。各相 {r} Ω の等しい抵抗をY結線とし、続いて同じ抵抗をΔ結線に変更する。電源電圧は一定とする。",
        {"v": (120, 180, 240), "r": (12, 15, 18, 24)},
        lambda v, r: (v*v/r, 3*v*v/r),
        (Part("star-power", "Y結線時の三相全体の有効電力に最も近い値はどれか。", "W", r"P_Y=3\frac{(V_L/\sqrt{3})^2}{R}",
              "Y結線では各抵抗に相電圧がかかる。各相の有効電力を求め、三相分を加える。",
              (mistake("one-phase", "一相分だけを求めた値。", lambda p, x: x/3),
               mistake("line-across-branch", "Y結線の各相に線間電圧がかかるとした値。", lambda p, x: 3*x),
               mistake("one-sqrt", "電圧の二乗のうち片方だけを相電圧に換算した値。", lambda p, x: sp.sqrt(3)*x),
               mistake("peak-basis", "実効値を波高値にして二乗した値。", lambda p, x: 2*x))),
         Part("delta-power", "Δ結線に変更した後の三相全体の有効電力に最も近い値はどれか。", "W", r"P_{\Delta}=3\frac{V_L^2}{R}",
              "Δの各抵抗は線間に接続される。相電圧がY結線時の√3倍になるため、抵抗の電力は三倍になる。",
              (mistake("unchanged", "結線変更の影響を考慮しなかった値。", lambda p, x: x/3),
               mistake("one-sqrt", "電力も電圧と同じ√3倍になるとした値。", lambda p, x: x/sp.sqrt(3)),
               mistake("peak-basis", "波高値を二乗した値。", lambda p, x: 2*x),
               mistake("double-count", "線端子の両側から同じ抵抗の電力を二度加えた値。", lambda p, x: 2*x/3))))),
    "opamp-inverting": Recipe("electronics", "virtual-ground-and-load",
        "理想演算増幅器の非反転入力を接地し、入力電圧 {v} V を抵抗 {g} kΩ を介して反転入力へ加える。帰還抵抗は {f} kΩ、出力から接地までの負荷抵抗は {r} kΩ。負帰還が成立し、飽和しない。",
        {"v": (1, 2, 3), "g": (2, 3, 4), "f": (6, 8, 10), "r": (5, 7, 9)},
        lambda v, g, f, r: (-v*f/g, v*f/(g*r)),
        (Part("output", "接地に対する出力電圧に最も近い値はどれか。", "V", r"V_o=-\frac{R_f}{R_i}V_i",
              "反転入力は仮想接地である。入力端子に電流が流れ込まないので、入力抵抗と帰還抵抗の電流を同じ向きにたどる。",
              (mistake("lost-sign", "反転による負号を省いた値。", lambda p, x: -x),
               mistake("noninverting", "非反転回路の利得を用いた値。", lambda p, x: p["v"]-x),
               mistake("unity", "反転利得を1とした値。", lambda p, x: -p["v"]),
               mistake("load-divider", "帰還抵抗と負荷による受動分圧を使った値。", lambda p, x: p["v"]*p["r"]/(p["r"]+p["f"])))),
         Part("load-current", "負荷抵抗を流れる電流の大きさに最も近い値はどれか。", "mA", r"|I_L|=\frac{|V_o|}{R_L}",
              "負荷端子の電圧は出力と接地との差である。大きさを負荷抵抗で割ると、VとkΩの組合せでmAになる。",
              (mistake("feedback-current", "負荷電流ではなく帰還電流を求めた値。", lambda p, x: p["v"]/p["g"]),
               mistake("input-voltage", "負荷に入力電圧が加わるとした値。", lambda p, x: p["v"]/p["r"]),
               mistake("output-current", "帰還と負荷の両枝へ流れる電流を合計した値。", lambda p, x: x+p["v"]/p["g"]),
               mistake("series-load", "負荷と帰還抵抗が直列とみなした値。", lambda p, x: x*p["r"]/(p["r"]+p["f"]))))), "inverting"),
    "meter-dual-range": Recipe("measurement", "design-two-instrument-modes",
        "最大目盛が {i} mA、内部抵抗が {r} Ω の可動コイル形計器に、追加抵抗を1個だけつなぐ。"
        "電圧を測る場合は直列接続で {v} V を、電流を測る場合は並列接続で {m} mA を最大目盛に対応させる。",
        {"i": (2, 3, 5), "r": (20, 30, 40, 50), "v": (2, 3, 5), "m": (30, 50, 100)},
        lambda i, r, v, m: (1000*v/i-r, r*i/(m-i)),
        (Part("series", "直列モードで追加する抵抗値に最も近い値はどれか。", "ohm",
              r"R_s=\frac{V}{I_m}-R_m",
              "コイルと追加抵抗の電流は等しい。入力電圧からコイルの電圧降下を引いた残りを追加抵抗が受け持つ。",
              (mistake("combined", "計器の内部抵抗を含めた値。", lambda p, x: x+p["r"]),
               mistake("wrong-sign", "内部抵抗を引かずに加えた値。", lambda p, x: x+2*p["r"]),
               mistake("half-range", "目標レンジの半分に合わせた値。", lambda p, x: 500*p["v"]/p["i"]-p["r"]),
               mistake("wrong-unit", "mAへの換算を一桁だけ誤った値。", lambda p, x: x*10))),
         Part("parallel", "並列モードで追加する抵抗値に最も近い値はどれか。", "ohm",
              r"R_p=\frac{R_m I_m}{I-I_m}",
              "コイルと分流器の端子間電圧が等しい。コイルに流れない分を分流器が負担する。",
              (mistake("full-input", "全電流を分流器の電流とした値。", lambda p, x: p["r"]*p["i"]/p["m"]),
               mistake("current-add", "コイル電流を全電流に足した値。", lambda p, x: p["r"]*p["i"]/(p["m"]+p["i"])),
               mistake("swapped-branches", "分流器側とコイル側の電流を取り違えた値。", lambda p, x: p["r"]**2/x),
               mistake("half-voltage", "並列の二つの抵抗で電圧が半分ずつに分かれるとした値。", lambda p, x: x/2))))),
    "dielectric-insertion": Recipe("electrostatics", "change-constraint-at-isolation",
        "容量 {c} μF の平行板コンデンサを直流 {v} V で充電し、両端を電源から切り離した。"
        "切離し後に極板の隙間全体を比誘電率 {k} の絶縁物で満たす。漏れ電流と端効果は無視する。",
        {"c": (12, 16, 20, 24), "v": (10, 12, 18, 24), "k": (2, 3, 4, 5)},
        lambda c, v, k: (v/k, c*v**2/(2*k)),
        (Part("final-voltage", "絶縁物を入れた後の端子電圧に最も近い値はどれか。", "V",
              r"V'=\frac{Q}{\varepsilon_r C}",
              "電源から切り離しているので極板の自由電荷は変わらない。容量だけが比誘電率倍になる。",
              (mistake("voltage-held", "切離し後も電源が端子電圧を保つとした値。", lambda p, x: p["v"]),
               mistake("wrong-dependence", "電圧が容量に比例するとした値。", lambda p, x: p["v"]*p["k"]),
               mistake("twice-dielectric", "両極板に対し比誘電率を二度適用した値。", lambda p, x: x/p["k"]),
               mistake("vacuum-added", "真空分と比誘電率分を和にした値。", lambda p, x: p["v"]/(1+p["k"])))),
         Part("final-energy", "絶縁物を入れた後の静電エネルギーに最も近い値はどれか。", "uJ",
              r"E'=\frac{Q^2}{2\varepsilon_r C}",
              "蓄積エネルギーは同じ自由電荷の状態で比較する。電圧が低下するので、電荷と電圧の積の半分も小さくなる。",
              (mistake("voltage-source", "接続したまま容量だけを増やした場合の値。", lambda p, x: x*p["k"]**2),
               mistake("old-energy", "充電直後の静電エネルギーを答えた値。", lambda p, x: x*p["k"]),
               mistake("unmodified-capacitance", "変化後の電圧と古い容量を組み合わせた値。", lambda p, x: x/p["k"]),
               mistake("missing-half", "充電の間の電圧変化を無視して2倍にした値。", lambda p, x: 2*x))))),
}


def independent(name, p):
    """Construct a physical balance, phasor or state equation from displayed quantities."""
    e = sp.Symbol("answer", real=True)
    match name:
        case "capacitor-energy":
            charge = sp.Symbol("charge")
            return (sp.integrate(charge/p["c"], (charge, 0, p["c"]*p["v"])),)
        case "plate-gap":
            equations = (p["c"]*e - p["e"]*p["s"]*1000,)
        case "induction-turns":
            equations = (p["v"]*p["t"] - e*p["f"],)
        case "magnetic-force":
            length = sp.Matrix([sp.sqrt(3)*p["l"]/200, p["l"]/200, 0])
            field = sp.Matrix([p["b"], 0, 0])
            return ((p["i"]*length.cross(field)).norm(),)
        case "loaded-divider":
            equations = ((p["v"]-e)/p["r"] - e/p["s"] - e/p["l"],)
        case "ac-branch":
            return (abs(sp.simplify(p["v"]/p["r"]+p["v"]/(sp.I*p["x"]))),)
        case "three-phase-delta":
            first = p["v"]/p["r"]
            second = first*(-1-sp.I*sp.sqrt(3))/2
            return (abs(sp.simplify(first-second)),)
        case "rc-half-time":
            # Match the shown approximation for the final comparison only.
            state = sp.Function("state")
            t = sp.Symbol("t", real=True)
            solution = sp.dsolve(sp.diff(state(t), t)+state(t)/(p["r"]*p["c"]),
                                 ics={state(0): p["v"]}).rhs
            roots = sp.solve(solution-p["v"]/2, t)
            if len(roots) != 1 or roots[0].is_positive is not True:
                raise ValueError("discharge does not cross the threshold uniquely")
            return (sp.expand_log(roots[0], force=True).subs(sp.log(2), sp.Rational(693, 1000)),)
        case "meter-series":
            equations = ((e+p["r"])*p["i"]-1000*p["v"],)
        case "meter-shunt":
            equations = (p["i"]*p["r"]-(p["m"]-p["i"])*e,)
        case "opamp-gain":
            equations = ((e-p["v"])/p["f"]-p["v"]/p["g"],)
        case "three-phase-star":
            # Complex power of all phases computed via balanced symmetric phase voltages.
            phase = sp.Matrix([1, (-1+sp.I*sp.sqrt(3))/2, (-1-sp.I*sp.sqrt(3))/2])
            star = phase*p["v"]/sp.sqrt(3)
            delta = sp.Matrix([star[0]-star[1], star[1]-star[2], star[2]-star[0]])
            return tuple(sp.simplify(vector.dot(vector.conjugate())/p["r"]) for vector in (star, delta))
        case "meter-dual-range":
            series, parallel = sp.symbols("series parallel")
            model = sp.linsolve([(series+p["r"])*p["i"]-1000*p["v"],
                                 (p["m"]-p["i"])*parallel-p["r"]*p["i"]], (series, parallel))
            return next(iter(model))
        case "dielectric-insertion":
            v, q = sp.symbols("voltage charge")
            voltage, = next(iter(sp.linsolve([p["c"]*p["k"]*v-p["c"]*p["v"]], v)))
            energy = sp.integrate(q/(p["c"]*p["k"]), (q, 0, p["c"]*p["v"]))
            return voltage, energy
        case "opamp-inverting":
            output = sp.linsolve([p["v"]/p["g"]+e/p["f"]], e)
            voltage, = next(iter(output))
            return voltage, abs(voltage/p["r"])
        case _:
            raise ValueError("missing independent model")
    return tuple(next(iter(sp.linsolve([equation], e)))[0] for equation in equations)


def figure(recipe, params):
    """Render trusted circuit schematics with input labels and stable node placement."""
    if not recipe.figure:
        return ""
    svg = Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 340 190")

    def line(x1, y1, x2, y2):
        SubElement(svg, "line", x1=str(x1), y1=str(y1), x2=str(x2), y2=str(y2), stroke="black")

    def label(x, y, value):
        SubElement(svg, "text", x=str(x), y=str(y), fill="black").text = value

    def resistor(x1, y1, x2, y2, caption):
        SubElement(svg, "rect", x=str(x1), y=str(y1), width=str(x2-x1), height=str(y2-y1),
                   fill="white", stroke="black")
        label(x2+5, y1+10, caption)

    if recipe.figure == "divider":
        line(60, 20, 60, 44)
        resistor(52, 44, 68, 76, f"{params['r']} Ω")
        line(60, 76, 60, 96)
        line(60, 96, 220, 96)
        line(60, 96, 60, 110)
        line(220, 96, 220, 110)
        resistor(52, 110, 68, 142, f"{params['s']} Ω")
        resistor(212, 110, 228, 142, f"{params['l']} Ω")
        line(60, 142, 60, 158)
        line(220, 142, 220, 158)
        line(60, 158, 220, 158)
        label(28, 17, f"+{params['v']} V")
        label(160, 88, "出力")
        label(48, 178, "接地")
    else:
        line(18, 87, 58, 87)
        resistor(58, 79, 98, 95, "")
        label(60, 71, f"{params['g']} kΩ")
        line(98, 87, 170, 87)
        line(170, 70, 170, 130)
        line(170, 70, 231, 100)
        line(170, 130, 231, 100)
        line(231, 100, 284, 100)
        line(132, 87, 132, 36)
        line(132, 36, 167, 36)
        resistor(167, 28, 213, 44, f"{params['f']} kΩ")
        line(213, 36, 270, 36)
        line(270, 36, 270, 100)
        line(170, 113, 132, 113)
        line(132, 113, 132, 162)
        line(284, 100, 284, 117)
        resistor(276, 117, 292, 147, f"{params['r']} kΩ")
        line(284, 147, 284, 162)
        line(132, 162, 284, 162)
        label(8, 77, f"{params['v']} V")
        label(175, 92, "−")
        label(175, 119, "+")
        label(288, 98, "出力")
        label(180, 182, "接地")
    return tostring(svg, encoding="unicode")
