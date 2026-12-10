"""Finite, typed workflow for constructing linked problems from physical transforms."""

from dataclasses import dataclass
from operator import add, mul, sub, truediv

import sympy as sp

from .numeric import Part, Recipe, mistake

OPS = {"add": add, "subtract": sub, "multiply": mul, "divide": truediv,
       "parallel": lambda a, b: a*b/(a+b)}


@dataclass(frozen=True)
class Step:
    output: str
    operation: str
    inputs: tuple[object, object]
    law: str


@dataclass(frozen=True)
class Program:
    inputs: tuple[str, ...]
    stages: tuple[Step, ...]
    targets: tuple[str, ...]

    def __post_init__(self):
        available = set(self.inputs)
        for stage in self.stages:
            if (stage.operation not in OPS or stage.output in available or
                    any(value not in available if isinstance(value, str) else type(value) is not int
                        for value in stage.inputs)):
                raise ValueError("invalid ordered physical model")
            available.add(stage.output)
        if len(set(self.targets)) != len(self.targets) or not set(self.targets) <= available:
            raise ValueError("missing or irregular targets")

    def run(self, **data):
        if data.keys() != set(self.inputs):
            raise ValueError("input symbols do not match the model")
        for stage in self.stages:
            first, second = (data[value] if isinstance(value, str) else sp.Integer(value)
                             for value in stage.inputs)
            data[stage.output] = OPS[stage.operation](first, second)
        return tuple(data[target] for target in self.targets)

    def requires(self, later, earlier):
        """Check whether the earlier output is an ancestor of the later one."""
        edges = {stage.output: stage.inputs for stage in self.stages}
        stack = list(edges.get(later, ()))
        while stack:
            symbol = stack.pop()
            if symbol == earlier:
                return True
            stack.extend(edges.get(symbol, ()))
        return False


def part(target, prompt, unit, formula, walkthrough, wrong):
    return Part(target, prompt, unit, formula, walkthrough,
                tuple(mistake(key, reason, calculate) for key, reason, calculate in wrong))


PROGRAMS = {
    "delta-identify-reconnect": Program(("v", "p"), (
        Step("square", "multiply", ("v", "v"), "joule"),
        Step("three-square", "multiply", (3, "square"), "delta"),
        Step("resistance", "divide", ("three-square", "p"), "infer"),
        Step("star-power", "divide", ("square", "resistance"), "star"),
    ), ("resistance", "star-power")),
    "meter-calibration-load": Program(("v", "u", "m", "r"), (
        Step("drop", "subtract", ("v", "u"), "voltage-balance"),
        Step("ratio", "divide", ("drop", "u"), "measurement"),
        Step("internal", "multiply", ("ratio", "m"), "infer"),
        Step("total", "add", ("internal", "r"), "series"),
        Step("current", "divide", ("v", "total"), "ohm"),
    ), ("internal", "current")),
    "capacitor-reconnection": Program(("u", "a", "b"), (
        Step("equivalent", "parallel", ("a", "b"), "series-capacitance"),
        Step("charge", "multiply", ("u", "equivalent"), "constitutive"),
        Step("retained", "multiply", (2, "charge"), "charge-conservation"),
        Step("capacity", "add", ("a", "b"), "parallel-capacitance"),
        Step("final", "divide", ("retained", "capacity"), "constitutive"),
    ), ("charge", "final")),
    "summing-amplifier-limit": Program(("u", "a", "b", "f", "l"), (
        Step("input-current", "divide", ("u", "a"), "ohm"),
        Step("inverted", "multiply", (-1, "input-current"), "inverting"),
        Step("first-output", "multiply", ("inverted", "f"), "node-balance"),
        Step("headroom", "add", ("l", "first-output"), "linear-region"),
        Step("needed", "divide", ("headroom", "f"), "node-balance"),
        Step("second-input", "multiply", ("needed", "b"), "ohm"),
    ), ("first-output", "second-input")),
}

SPECS = {
    "delta-identify-reconnect": (
        "three-phase", "infer-and-reconnect",
        "線間電圧が実効値 {v} V の平衡三相電源に、同じ抵抗3個を接続した。図Ⅰの結線で全有効電力は {p} W だった。"
        "電源を切って図Ⅱに結線し直した後、同じ電源に戻す。導線の抵抗は無視する。",
        {"v": (120, 180, 240), "p": (900, 1200, 1800, 2400)},
        (
            part("resistance", "抵抗1個の値として最も近いものはどれか。", "ohm", r"R=3V_L^2/P",
                 "図Ⅰでは各抵抗に線間電圧が加わる。総電力から1個分の抵抗値を逆算する。",
                 (("one-phase", "総電力を1枝分とみなした値。", lambda p,x:x/3),
                  ("voltage-basis", "各枝の電圧に相電圧を使った値。", lambda p,x:x/9),
                  ("twice", "波高値を使って電力換算した値。", lambda p,x:2*x),
                  ("count-twice", "各端子側から抵抗を重複して加えた値。", lambda p,x:x*3/2))),
            part("star-power", "図Ⅱの結線での全有効電力として最も近いものはどれか。", "W", r"P=V_L^2/R",
                 "図Ⅱの各枝の電圧を相電圧に直し、前問の抵抗値から三相の電力を合計する。",
                 (("unchanged", "結線変更前の電力。", lambda p,x:3*x),
                  ("one-branch", "1枝だけの電力。", lambda p,x:x/3),
                  ("peak", "実効値と波高値を混同した値。", lambda p,x:2*x),
                  ("linear-ratio", "電圧比を二乗せず適用した値。", lambda p,x:sp.sqrt(3)*x))),
        ),
    ),
    "meter-calibration-load": (
        "measurement", "instrument-as-test-load",
        "直流の装置を一定電圧源と直列抵抗の等価回路として扱う。装置の開放電圧は {v} V。内部抵抗 {m} Ω の"
        "電圧計だけを接続した図Ⅰでは {u} V を指した。図Ⅱでは電圧計を取り外し、{r} Ω の負荷に替える。",
        {"v": (12, 16, 20), "m": (20, 30, 40), "u": (5, 7, 9), "r": (10, 15, 25)},
        (
            part("internal", "装置の直列内部抵抗として最も近いものはどれか。", "ohm", r"R_i=(V_0-V_m)R_m/V_m",
                 "測定時の計器電流と内部電圧降下を対応させ、装置の内部抵抗を同定する。",
                 (("no-drop", "開放電圧を内部抵抗両端の値とみなした。", lambda p,x:x+p["m"]),
                  ("two-branches", "計器の内部抵抗を逆の比で換算した。", lambda p,x:p["m"]**2/x),
                  ("half-drop", "内部電圧降下を半分にした。", lambda p,x:x/2),
                  ("instrument", "装置と計器の内部抵抗を同一視した。", lambda p,x:p["m"]))),
            part("current", "図Ⅱの負荷電流として最も近いものはどれか。", "A", r"I=V_0/(R_i+R_L)",
                 "等価回路の内部抵抗を残し、計器の代わりに新しい負荷をつなぐ。",
                 (("ideal", "装置の内部抵抗を無視した。", lambda p,x:p["v"]/p["r"]),
                  ("reading", "前の計器の指示電圧を再利用した。", lambda p,x:p["u"]/p["r"]),
                  ("keep-meter", "計器抵抗が直列に残るとした。", lambda p,x:p["v"]/(p["v"]/x+p["m"])),
                  ("old-current", "前の電圧計の電流を使った。", lambda p,x:p["u"]/p["m"]))),
        ),
    ),
    "capacitor-reconnection": (
        "electrostatics", "series-charge-to-parallel-state",
        "容量 {a} μF と {b} μF の二つのコンデンサを、図Ⅰのように直列にして {u} V の直流電源で充電した。"
        "十分時間がたってから電源との接続を両端とも断ち、二つのコンデンサを切り離した。"
        "続いて図Ⅱのように同極性の極板同士を接続した。操作中の漏れは無視し、図Ⅱでも定常状態を考える。",
        {"a": (6, 8, 12), "b": (9, 15, 18), "u": (10, 14, 20)},
        (
            part("charge", "図Ⅰの充電完了時、一方のコンデンサの正極板にある電荷として最も近いものはどれか。", "uC", r"Q=C_{\mathrm{series}}V",
                 "中点の総電荷は0のまま。直列合成容量と電源電圧から両コンデンサに共通する電荷の大きさを求める。",
                 (("only-first", "一方だけが電源電圧を受けるとした。", lambda p,x:p["a"]*p["u"]),
                  ("parallel", "並列合成容量を使った。", lambda p,x:(p["a"]+p["b"])*p["u"]),
                  ("sum-charges", "両方の正極板の電荷を足した。", lambda p,x:2*x),
                  ("half", "共通電荷をさらに二分した。", lambda p,x:x/2))),
            part("final", "図Ⅱの接続後の共通電圧として最も近いものはどれか。", "V", r"V_f=2Q/(C_1+C_2)",
                 "接続する二つの正極板の電荷を足す。接続後は並列容量がその電荷を保持する。",
                 (("retained-one", "一方のコンデンサの電荷だけを残した。", lambda p,x:x/2),
                  ("supply", "電源が電圧を維持するとした。", lambda p,x:p["u"]),
                  ("initial-first", "充電時の一方の電圧をそのまま使った。", lambda p,x:p["u"]*p["b"]/(p["a"]+p["b"])),
                  ("half-input", "容量比にかかわらず電圧を半分にした。", lambda p,x:p["u"]/2))),
        ),
    ),
    "summing-amplifier-limit": (
        "electronics", "node-balance-to-saturation-onset",
        "図の反転加算回路で、入力1は {u} V、入力1側の抵抗は {a} kΩ、入力2側は {b} kΩ、帰還抵抗は {f} kΩ。"
        "入力電圧は接地点を基準とし、非反転入力は接地する。出力の上下限は ±{l} V とし、その間で演算増幅器は理想的に動作する。",
        {"u": (1, 2), "a": (4, 5), "b": (6, 8, 9), "f": (10, 12), "l": (8, 10, 12)},
        (
            part("first-output", "入力2を0 Vとしたときの出力電圧として最も近いものはどれか。", "V", r"V_o=-V_1R_f/R_1",
                 "線形動作域で反転入力は仮想接地にある。加算点で入力電流と帰還電流が釣り合う。",
                 (("sign", "反転の極性を取り違えた。", lambda p,x:-x),
                  ("unity", "利得を1とみなした。", lambda p,x:-p["u"]),
                  ("second-resistor", "入力2の抵抗を使った。", lambda p,x:-p["u"]*p["f"]/p["b"]),
                  ("zero", "加算点の電位を出力とみなした。", lambda p,x:0))),
            part("second-input", "入力2を0 Vから正に上げる。出力が初めて下限に達する入力2の電圧として最も近いものはどれか。",
                 "V", r"V_2=(V_{\mathrm{lim}}+V_o)R_2/R_f",
                 "入力1ですでに使われている出力範囲を差し引く。残りの範囲に対応する入力2を加算点の電流収支から決める。",
                 (("only-second", "入力1による出力を無視した。", lambda p,x:p["l"]*p["b"]/p["f"]),
                  ("wrong-sign", "入力1の寄与を差し引かず加えた。", lambda p,x:2*p["l"]*p["b"]/p["f"]-x),
                  ("resistor-choice", "入力2ではなく入力1の抵抗で換算した。", lambda p,x:x*p["a"]/p["b"]),
                  ("inverse-gain", "入力への換算比を逆にした。", lambda p,x:x*p["f"]**2/p["b"]**2))),
        ),
    ),
}
RECIPES = {name: Recipe(topic, method, stem, pool, PROGRAMS[name].run, parts)
           for name, (topic, method, stem, pool, parts) in SPECS.items()}
UNITS = {
    "delta-identify-reconnect": {"v": "V", "p": "W"},
    "meter-calibration-load": {"v": "V", "m": "ohm", "u": "V", "r": "ohm"},
    "capacitor-reconnection": {"a": "uF", "b": "uF", "u": "V"},
    "summing-amplifier-limit": {"u": "V", "a": "kOhm", "b": "kOhm", "f": "kOhm", "l": "V"},
}


def independent(name, p):
    """Set up simultaneous equations independently from the execution graph."""
    a, b, c = sp.symbols("a b c", real=True)
    match name:
        case "delta-identify-reconnect":
            conductance, power = _solve([3*p["v"]**2*a-p["p"], b-p["v"]**2*a], a, b)
            return 1/conductance, power
        case "meter-calibration-load":
            resistance, = _solve([(p["v"]-p["u"])*p["m"]-p["u"]*a], a)
            current, = _solve([p["v"]-b*(resistance+p["r"])], b)
            return resistance, current
        case "capacitor-reconnection":
            v_left, v_right = _solve([a+b-p["u"], p["a"]*a-p["b"]*b], a, b)
            charge = p["a"]*v_left
            final, = _solve([p["a"]*(c-v_left)+p["b"]*(c-v_right)], c)
            return charge, final
        case "summing-amplifier-limit":
            output, threshold = _solve([a/p["f"]+p["u"]/p["a"],
                                        p["u"]/p["a"]+b/p["b"]-p["l"]/p["f"]], a, b)
            if not -p["l"] < output < p["l"] or threshold <= 0:
                raise ValueError("first state is outside the linear region")
            return output, threshold
        case "pulse-resistor-power":
            v = sp.Piecewise((p["a"], c < 1), (-p["b"], c < 2), (0, True))
            return (sp.integrate(v**2/p["r"], (c, 0, 3))/3,)
        case "rlc-frequency-change":
            z_first = p["r"] + sp.I*p["l"] - sp.I*p["c"]
            voltage = sp.Abs(z_first * p["i"])
            z_later = p["r"] + sp.I*p["l"]*2 + p["c"]/(2*sp.I)
            return (sp.simplify(sp.Abs(voltage/z_later)),)
        case "diode-bias-transfer":
            outputs = []
            for given in (p["a"], p["b"]):
                conduction, = _solve([(given-p["e"])/p["r"]-a], a)
                open_voltage, = _solve([given-a], a)
                cases = ([p["e"]] if conduction >= 0 else []) + ([open_voltage] if open_voltage <= p["e"] else [])
                if len(set(cases)) != 1:
                    raise ValueError("nonunique ideal diode state")
                outputs.append(cases[0])
            return (outputs[1]-outputs[0],)
        case "transistor-load-line":
            active_current = p["i"]*p["g"]/1000
            active_voltage, = _solve([p["v"]-a-p["r"]*active_current], a)
            saturated_current, = _solve([p["v"]-sp.Rational(1,5)-p["r"]*a], a)
            return (active_current if active_voltage >= sp.Rational(1,5) else saturated_current,)
        case _:
            raise ValueError("unsupported composed problem")


def _solve(equations, *symbols):
    solutions = sp.linsolve(equations, symbols)
    if len(solutions) != 1 or any(value.free_symbols for value in next(iter(solutions))):
        raise ValueError("independent model is underdetermined")
    return tuple(next(iter(solutions)))


def propagated(name, rounded, p):
    match name:
        case "delta-identify-reconnect":
            return p["v"]**2 / rounded
        case "meter-calibration-load":
            return p["v"] / (p["r"] + rounded)
        case "capacitor-reconnection":
            return 2*rounded / (p["a"] + p["b"])
        case "summing-amplifier-limit":
            return (p["l"] + rounded)*p["b"]/p["f"]
    raise ValueError("unknown propagation contract")


def pulse_power(a, b, r):
    return ((a*a+b*b)/(3*r),)


RECIPES["pulse-resistor-power"] = Recipe(
    "ac", "waveform-to-mean-square",
    "図の電圧を {r} Ω の抵抗に加える。区間1〜3は等時間で、図の3区間を一周期とする。切替時の時間は無視する。",
    {"a": (4, 5, 6), "b": (2, 3, 4), "r": (3, 6, 10)},
    pulse_power,
    (part("power", "一周期の平均消費電力として最も近い値はどれか。", "W", r"P=T^{-1}\int_0^T v^2/R\,dt",
          "各区間での瞬時電力を求め、0 Vの区間を含めて時間平均する。",
          (("average-voltage", "符号付き平均電圧を先に求めて二乗した。", lambda p,x:(p["a"]-p["b"])**2/(9*p["r"])),
           ("rectified-average", "絶対値の平均を二乗した。", lambda p,x:(p["a"]+p["b"])**2/(9*p["r"])),
           ("omit-off", "電圧のある区間だけを平均した。", lambda p,x:3*x/2),
           ("peak", "最大の瞬時電力を使った。", lambda p,x:max(p["a"],p["b"])**2/p["r"]))),),
)
UNITS["pulse-resistor-power"] = {"a": "V", "b": "V", "r": "ohm"}

RECIPES["rlc-frequency-change"] = Recipe(
    "ac", "transform-reactances-across-frequency",
    "図の直列回路で、周波数 f のときコイルのリアクタンスは {l} Ω、コンデンサのリアクタンスの大きさは {c} Ω、"
    "抵抗は {r} Ω で、電流の実効値は {i} A であった。電源電圧の実効値を一定に保ったまま周波数を2fにする。",
    {"l": (5, 7, 9), "c": (8, 12, 16), "r": (3, 5, 8), "i": (2, 3, 4)},
    lambda l,c,r,i: (i*sp.sqrt(r**2+(l-c)**2)/sp.sqrt(r**2+(2*l-c/2)**2),),
    (part("new-current", "変更後の電源電流の実効値に最も近いものはどれか。", "A", r"I_2=I_1|Z_1|/|Z_2|",
          "初めの電流とインピーダンスから電源電圧を考える。周波数を変えたときに両リアクタンスが変わる方向を区別する。",
          (("reverse-frequency", "両リアクタンスの周波数依存を逆にした。", lambda p,x:p["i"]*sp.sqrt(p["r"]**2+(p["l"]-p["c"])**2)/sp.sqrt(p["r"]**2+(p["l"]/2-2*p["c"])**2)),
           ("fixed-capacitor", "コイルだけ周波数に応じて変えた。", lambda p,x:p["i"]*sp.sqrt(p["r"]**2+(p["l"]-p["c"])**2)/sp.sqrt(p["r"]**2+(2*p["l"]-p["c"])**2)),
           ("same-current", "電源電圧一定なので電流も一定とした。", lambda p,x:p["i"]),
           ("all-resistive", "変更後の回路を純抵抗とした。", lambda p,x:p["i"]*sp.sqrt(p["r"]**2+(p["l"]-p["c"])**2)/p["r"]))),),
)
UNITS["rlc-frequency-change"] = {"r":"ohm", "l":"ohm", "c":"ohm", "i":"A"}

RECIPES["diode-bias-transfer"] = Recipe(
    "semiconductor", "verify-two-complementary-diode-states",
    "図の回路のダイオードは理想素子とし、基準電源の電圧は {e} V、抵抗は {r} kΩ。"
    "入力を {a} V から {b} V に変え、両方の定常状態を比較する。",
    {"e":(4,5,6), "r":(2,3,5), "a":(1,2), "b":(8,9,10)},
    lambda e,r,a,b: (min(e,b)-min(e,a),),
    (part("output-change", "接地基準の出力電圧の増分に最も近いものはどれか。", "V", r"\Delta V_o=V_{o2}-V_{o1}",
          "二つの入力についてダイオードが導通する条件を調べ、定常時の各出力を求めて比較する。",
          (("always-off", "両状態でダイオードが遮断すると仮定した。", lambda p,x:p["b"]-p["a"]),
           ("always-on", "両状態で出力が同じ基準電圧に固定されるとした。", lambda p,x:0),
           ("other-drop", "出力の増加ではなく高入力時の抵抗両端の電圧を求めた。", lambda p,x:p["b"]-p["e"]),
           ("final-only", "差を取らず変更後の電圧を求めた。", lambda p,x:p["e"]))),),
)
UNITS["diode-bias-transfer"] = {"e":"V", "r":"kOhm", "a":"V", "b":"V"}

RECIPES["transistor-load-line"] = Recipe(
    "electronics", "compare-current-gain-with-load-line",
    "図のNPNトランジスタ回路でコレクタ電源は {v} V、コレクタ抵抗は {r} kΩ、"
    "ベース電流は {i} μA、能動領域の直流電流増幅率は {g} とする。"
    "飽和時のコレクタ・エミッタ間電圧は 0.2 V に固定し、漏れ電流を無視する。",
    {"v":(4,5,6), "r":(2,3,4), "i":(10,20,30), "g":(60,80,100)},
    lambda v,r,i,g: (min(i*g/1000, (v-sp.Rational(1,5))/r),),
    (part("collector-current", "コレクタ電流に最も近いものはどれか。", "mA", r"V_{CC}=I_C R_C+V_{CE}",
          "能動領域の電流で生じる抵抗の電圧降下を考え、出力条件が飽和電圧の範囲を越えるか検査する。",
          (("wrong-region", "能動と飽和で成立する条件を逆に選んだ。", lambda p,x:max(p["i"]*p["g"]/1000,(p["v"]-sp.Rational(1,5))/p["r"])),
           ("shorted-output", "出力端子間の電圧を0として負荷電流を決めた。", lambda p,x:p["v"]/p["r"]),
           ("emitter-current", "コレクタ電流にベース電流も加えた。", lambda p,x:x+p["i"]/1000),
           ("twice-drop", "飽和電圧を二重に見込んだ計算をした。", lambda p,x:(p["v"]-sp.Rational(2,5))/p["r"]))),),
)
UNITS["transistor-load-line"] = {"v":"V", "r":"kOhm", "i":"uA", "g":"1"}
