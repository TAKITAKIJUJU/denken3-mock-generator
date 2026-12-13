"""Private, synthetic theory-D probes. Never edit or approve the registered R4.

One structure each for the three least represented topics in the 48-recipe
inventory. A parameter change, seed or choice order is not another structure.
"""
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from math import ceil, floor
from pathlib import Path
from random import Random
import re

from latex2mathml.converter import convert
import sympy as sp

from . import phase2_review, phase3_d as prior
from .choices import normalized, numeric_issue, shown_number
from .display_choices import numeric_draft
from .circuits import MATH, SVG, validate_markup
from .models import Item, digest, hashes
from .paper_two_theory import EXTRAS
from .power import target
from .recipes import decimal_string
from .subject_candidates import NumericFamily, _numeric, generate as make_extra
from .theory import fixed, skills
from .theory.figures import Canvas
from .theory.generate import HISTORICAL_ONLY, IMPLEMENTATIONS, generate
from .theory.similarity import compare

CORE = "synthetic-split-magnetic-path"
DRIFT = "synthetic-drift-cross-section"
STEP = "synthetic-rl-two-windows"
REVISION = "synthetic-d-expanded-1"
LIMIT = 12

# mWb times kA/Wb gives A. A turn is dimensionless.
def _turns(c, a, b, f, i):
    return (F(f*(c*(a+b)+a*b), b*i),)


def _ampere_turns(c, a, b, f, i):
    parallel = 1 / (F(1, a)+F(1, b))
    total = F(a*f, parallel)
    return (total*(c+parallel)/i,)


def _drift(n, p, u, w, s):
    return (F(16*s*(n*u+p*w), 1000),)


def _crossing(n, p, u, w, s):
    # In 1 ms, the swept volume is speed × area × 10^-3 s.
    return (F(16, 10**20) * (n*u+p*w)*10**20*s*F(1, 10**9)*10**6,)


def _decay(v, r, m):
    return (m*F(m*r, v)**2,)


def _ratio_check(v, r, m):
    return (F(v, r)*F(r*m, v)**3,)


FAMILIES = {
    CORE: NumericFamily("electromagnetism", "分岐磁路の磁位差と共通部の磁束から起磁力を逆算",
        "図は直流励磁した鉄心の磁束経路を模式的に描いたもの。磁気抵抗は共通部 {c} kA/Wb、"
        "戻り磁路 A が {a} kA/Wb、B が {b} kA/Wb で、線形とする。漏れ磁束は無視できる。"
        "共通部だけに巻いたコイルに {i} A の電流を流すと、A を通る磁束は {f} mWb になった。", {},
        (target("required-turns", "turn", "コイルの巻数",
                "A と B は同じ二点を結ぶ。等しいのは磁束ではなく、磁気抵抗と磁束の積である磁位差。",
                (("共通部にも A だけの磁束が通るとした。合流する B の分が抜けた。",
                  lambda d, _: F(d["f"]*(d["c"]+d["a"]), d["i"])),
                 ("分岐間の磁位差だけを全起磁力と置いた。共通部の磁位差が要る。",
                  lambda d, _: F(d["a"]*d["f"], d["i"])),
                 ("磁束を磁気抵抗に比例させた。同じ磁位差なら反比例する。",
                  lambda d, _: F(d["f"], d["i"])*(d["a"]+d["c"]*(1+F(d["b"], d["a"])))),
                 ("A、B、共通部を全て直列とした。A と B を同じ磁束が順に通るわけではない。",
                  lambda d, _: F(d["f"]*(d["a"]+d["b"]+d["c"]), d["i"])))),),
        _turns, _ampere_turns),
    DRIFT: NumericFamily("semiconductor", "電子と正孔の移動方向を通常の電流方向に換え断面を合算",
        "断面積 {s} mm² の一様な半導体棒で、電子密度は {n}×10²⁰ m⁻³、正孔密度は {p}×10²⁰ m⁻³。"
        "図のように電子は左へ {u} m/s、正孔は右へ {w} m/s の平均ドリフト速度で棒の軸に沿って動く。"
        "定常状態とし、拡散電流は無視する。電気素量は 1.60×10⁻¹⁹ C とする。", {},
        (target("drift-current", "mA", "断面を右向きに流れる電流",
                "電流の向きは正の電荷が進む向き。電子は負なので、左に動けば右向きの電流になる。",
                (("電子だけで計算した。正孔の寄与は指定条件では無視できない。",
                  lambda d, _: F(16*d["s"]*d["n"]*d["u"], 1000)),
                 ("粒子の移動が逆なので電流も逆だとした。電子は電荷の符号も逆。",
                  lambda d, _: F(16*d["s"]*(d["n"]*d["u"]-d["p"]*d["w"]), 1000)),
                 ("電子と正孔の速度を取り違えた。粒子ごとに数密度と速度を対応させる。",
                  lambda d, _: F(16*d["s"]*(d["n"]*d["w"]+d["p"]*d["u"]), 1000)),
                 ("両方を電子と同じ速さにした。電界が同じでも移動度は異なり得る。",
                  lambda d, _: F(16*d["s"]*(d["n"]+d["p"])*d["u"], 1000)))),),
        _drift, _crossing),
    STEP: NumericFamily("transient", "RL 自然応答を観測して減衰率を同定し抵抗の変化に移す",
        "一定の自己インダクタンス L の理想コイルと抵抗 R＝{r} Ω の直列回路に、直流 {v} V を"
        "十分長く加えた。時刻 0 に電源だけを短絡線に置き換え、時刻 T に抵抗を 2R に切り替えた。"
        "どちらも瞬時に閉路を保って切り替え、他の抵抗は無視する。T は正で、時刻 T のコイル電流は"
        " {m} A だった。図は電源を除いた後の抵抗の推移を示す。", {},
        (target("later-current", "A", "時刻 2T におけるコイル電流の大きさ",
                "電源のない直列 RL では、同じ長さの時間ごとに定まった比率で電流が残る。"
                "その比率は抵抗が変わると変わる。電流は切替の瞬間には跳ばない。",
                (("後半も最初の抵抗のまま減衰させた。抵抗が倍なら時定数は半分。",
                  lambda d, _: F(d["m"]**2*d["r"], d["v"])),
                 ("初めから全期間の抵抗が 2R だったとしている。前半は R。",
                  lambda d, _: d["m"]*F(d["m"]*d["r"], d["v"])**3),
                 ("前半と同じ電流の差を引いた。一定抵抗でも直線的には減らない。",
                  lambda d, _: 2*d["m"]-F(d["v"], d["r"])),
                 ("切替の瞬間の電流をそのまま答えた。求める時刻までにはさらに T 経過する。",
                  lambda d, _: d["m"]))),),
        _decay, _ratio_check),
}

# Explicit joint domains avoid impossible meter readings, fractional turns
# and coincident misconceptions. Exhaustive tests are over THESE lists only.
DOMAIN = {
    CORE: tuple(dict(c=c, a=a, b=b, f=f, i=i)
                for c, a, b in ((40, 80, 40), (60, 120, 40), (40, 120, 60), (60, 180, 60))
                for f, i in ((2, 1), (3, 2), (4, 1))),
    DRIFT: tuple(dict(n=n, p=p, u=u, w=w, s=s)
                 for n, p, u, w in ((4, 2, 100, 40), (5, 2, 80, 40), (6, 3, 120, 50), (8, 3, 100, 40))
                 for s in (1, 2, 3)),
    STEP: tuple(dict(r=r, v=i*r, m=m)
                for i, m in ((6, 4), (4, 3), (5, 4), (5, 3)) for r in (4, 6, 8)),
}
LATEX = {
    CORE: r"N=\frac{\mathcal R_c(\Phi_A+\Phi_B)+\mathcal R_A\Phi_A}{I}",
    DRIFT: r"I=q S (n |v_n| + p |v_p|)",
    STEP: r"i(2T)=i(T)\left(\frac{i(T)}{i(0)}\right)^2",
}


def _arrow(sheet, x0, x1, y):
    sign = 1 if x0 < x1 else -1
    sheet.path((x0, y), (x1, y))
    sheet.path((x1-sign*7, y-4), (x1, y), (x1-sign*7, y+4))


def _figure(name, d, solution=False):
    c = Canvas(300, 172)
    if name == CORE:
        for y, label, v in ((36, "A", d["a"]), (88, "共通", d["c"]), (140, "B", d["b"])):
            x0, x1 = (24, 276) if y == 88 else (276, 24)
            _arrow(c, x0, x1, y)
            c.text(66, y-12, f"{label}　{v} kA/Wb")
        for x in (24, 276):
            c.path((x, 36), (x, 140))
            c.dot((x, 88))
        c.text(49, 163, "共通部の磁束＝A と B の和" if solution else "矢印：磁束の向き（模式図）")
    elif name == DRIFT:
        c.path((14, 28), (286, 28), (286, 132), (14, 132), (14, 28))
        for y, tag, v in ((68, "電子", d["u"]), (116, "正孔", d["w"])):
            x0, x1 = (260, 40) if y == 68 and not solution else (40, 260)
            _arrow(c, x0, x1, y)
            c.text(55, y-11, tag+("による電流" if solution else f"　{v} m/s"))
        c.text(49, 156, "各粒子が作る電流の向き" if solution else "粒子の移動方向（長さは任意）")
    else:
        c.text(8, 19, "抵抗" if not solution else "減衰の指数の大きさ／時間")
        c.path((47, 28), (47, 133), (286, 133))
        c.path((47, 90), (156, 90), (156, 47), (265, 47), color="#075985")
        c.text(9, 94, "R/L" if solution else "R")
        c.text(9, 51, "2R/L" if solution else "2R")
        c.text(44, 151, "0")
        c.text(152, 151, "T")
        c.text(256, 151, "2T")
        c.text(175, 169, "時刻")
    return c.svg()


def _steps(name, d, answer):
    show = prior._show
    if name == CORE:
        a, b, c, f, i = (d[k] for k in ("a", "b", "c", "f", "i"))
        other = F(a*f, b)
        return [
            f"A の磁位差は {a}×{f}＝{a*f} A。k は千倍、m は千分の一だから掛けて消える。",
            f"B の磁気抵抗×磁束も {a*f} A。両辺を {b} で割り、B の磁束は {show(other)} mWb。",
            f"共通部は戻った磁束の和。共通部の磁位差は {c}×({f}＋{show(other)})＝{show(c*(f+other))} A。",
            f"一周には共通部と A が一度ずつ入る。巻数×電流＝{show(c*(f+other))}＋{a*f} A。"
            f"両辺を {i} A で割り {show(answer)} 回。B を通る一周でも同じになる。"]
    if name == DRIFT:
        n, p, u, w, s = (d[k] for k in ("n", "p", "u", "w", "s"))
        return [
            "1 秒に断面を通る粒子数は、断面積×速さという体積に、単位体積当たりの個数を掛けたもの。",
            f"一辺を m にするたび千分の一。断面積は {s} mm²＝{s}×10⁻⁶ m²。"
            f"数密度の共通の 10²⁰ をくくると、電子と正孔の寄与は {n}×{u}＋{p}×{w}＝{n*u+p*w}。",
            f"1 個分の電荷を掛け、A から mA へ千倍。10 の指数は −19＋20−6＋3＝−2 なので、"
            f"1.60×10⁻²×{s}×{n*u+p*w}＝{show(answer)} mA。電子だけの場合より必ず大きい。"]
    v, r, m = (d[k] for k in ("v", "r", "m"))
    initial = F(v, r)
    a = F(m, initial)
    return [
        f"切替前は直流定常でコイルの電圧はゼロ。始めの電流は {v}÷{r}＝{show(initial)} A。",
        f"前半で残る割合は a＝exp(−RT/L)＝{m}÷{show(initial)}＝{show(a)}。"
        "電流が何倍になったかを測れば L や T は別々に求めなくてよい。",
        "後半も長さは T。指数だけが 2 倍なので exp(−2RT/L)＝a×a。"
        "割合そのものを 2 倍にするのではない。",
        f"後半の出発点は {m} A。したがって {m}×{show(a)}²＝{show(answer)} A。"
        "抵抗が増えた後半は、前半よりも小さい割合しか残らない。"]


def _assemble(name, d, seed):
    family = FAMILIES[name]
    item = _numeric("theory", name, family, seed, [5], d)
    item.recipe_version = REVISION
    part, = item.parts
    correct, = family.forward(**d)
    part.explanation.extend(_steps(name, d, correct))
    part.interval = [decimal_string(sp.Rational(side(correct*10**8), 10**8)) for side in (floor, ceil)]
    part.margin, part.min_rel_gap = "0.00001", "0.05"
    if err := numeric_issue(part):
        raise ValueError(err)
    if skills.quality_flags(item):
        raise ValueError("editorial_outlier")
    return prior.Probe(numeric_draft(item), _figure(name, d), _figure(name, d, True), (convert(LATEX[name]),))


def build_probe(name, seed):
    if name not in FAMILIES or type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("unsupported recipe or seed")
    return _assemble(name, Random(f"{REVISION}:{name}:{seed}").choice(DOMAIN[name]), seed)

# Reader is given an exam-only projection. Rules below do not use the generator,
# the solution, stored parameters, hidden option IDs or answer labels.
def _observe(name, blind):
    family = FAMILIES[name]
    if (len(blind["parts"]) != 1 or blind["parts"][0]["prompt"] != family.targets[0].prompt
            or len(blind["parts"][0]["choices"]) != 5):
        raise ValueError("missing target or changed objective")
    pattern = re.sub(r"\\\{([a-z])\\\}", r"(?P<\1>[1-9][0-9]{0,2})", re.escape(family.stem))
    row = re.fullmatch(pattern, blind["stem"])
    if not row:
        raise ValueError("displayed quantity, unit, sign or assumption")
    d = {k: int(v) for k, v in row.groupdict().items()}
    if d not in DOMAIN[name]:
        raise ValueError("outside reviewed joint domain")
    return d


def _diagram_check(name, svg, d, *, solution):
    root = validate_markup(svg, SVG, "svg")
    if root.get("viewBox") != "0 0 300 172":
        raise ValueError("diagram viewport")
    paths = [tuple(tuple(F(a) for a in point.split(",")) for point in line.get("points").split())
             for line in root.findall("{*}polyline")]
    labels = [t.text for t in root.findall("{*}text")]
    if name == STEP:
        if len(paths) != 2 or len(paths[1]) != 4:
            raise ValueError("timing chart")
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = paths[1]
        baseline = paths[0][-1][1]
        if not (x0 < x1 == x2 < x3 and x1-x0 == x3-x2 and y0 == y1 and y2 == y3
                and baseline-y2 == 2*(baseline-y0) > 0 and labels[3:6] == ["0", "T", "2T"]
                and labels[1:3] == (["R/L", "2R/L"] if solution else ["R", "2R"])):
            raise ValueError("step magnitudes or time windows")
        return
    # Read the arrowheads, rather than treating a wire's point order as polarity.
    if name == CORE:
        if (len(paths) != 8 or paths[-2:] != [((24, 36), (24, 140)), ((276, 36), (276, 140))]
                or [(int(dot.get("cx")), int(dot.get("cy"))) for dot in root.findall("{*}circle")]
                != [(24, 88), (276, 88)] or labels[:3] != [
                    f"A　{d['a']} kA/Wb", f"共通　{d['c']} kA/Wb", f"B　{d['b']} kA/Wb"]):
            raise ValueError("return-path connectivity or labels")
        directed = [(276, 24, 36), (24, 276, 88), (276, 24, 140)]
        paths = paths[:-2]
    else:
        if len(paths) != 5 or labels[:2] != (["電子による電流", "正孔による電流"] if solution else
                                           [f"電子　{d['u']} m/s", f"正孔　{d['w']} m/s"]):
            raise ValueError("carrier labels")
        paths = paths[1:]
        directed = [(40, 260, 68) if solution else (260, 40, 68), (40, 260, 116)]
    for (a, b, y), body, tip in zip(directed, paths[::2], paths[1::2], strict=True):
        if not (body == ((a, y), (b, y)) and len(tip) == 3 and tip[1] == (b, y)
                and tip[0][1] < y < tip[2][1] and all((b-x)*(b-a) > 0 for x, _ in tip[::2])):
            raise ValueError("arrow polarity or terminal")


def _independent(name, d):
    if name == CORE:
        c, a, b, f, i = (d[k] for k in ("c", "a", "b", "f", "i"))
        # Loop equations with common flux x, return flux y, winding N:
        # c*x + b*y - N*i = 0, c*x + a*f - N*i = 0, x-y = f.
        x, y, n = sp.Matrix([[c, b, -i], [c, 0, -i], [1, -1, 0]]).LUsolve(
            sp.Matrix([0, -a*f, f]))
        if not (n.is_Integer and n > 0 and x > f and y > 0 and y*b == a*f):
            raise ValueError("magnetic balance")
        return tuple(map(F, (n, n-c*y/i, n-c*x/i, (c*(f+F(f*b, a))+a*f)/i, F(f*(a+b+c), i))))
    if name == DRIFT:
        n, p, u, w, s = (d[k] for k in ("n", "p", "u", "w", "s"))
        # Left-moving negative charge, right-moving positive charge (SI).
        area = F(s, 10**6)
        e = F(16, 10**20)
        def current(density, speed, charge):
            amps = density*10**20*speed*charge*area
            return normalized(amps, "A", "mA")
        electron = current(n, -u, -e)
        hole = current(p, w, e)
        return (electron+hole, electron, electron-hole,
                current(n, -w, -e)+current(p, u, e), electron+current(p, u, e))
    v, r, m = (d[k] for k in ("v", "r", "m"))
    # Integrate d(log i) = -R(t)dt/L over both intervals. T/L is
    # eliminated from the observed logarithmic change, not estimated.
    initial = sp.Rational(v, r)
    if not 0 < m < initial:
        raise ValueError("nondecaying transient")
    time_over_l = sp.log(initial/m)/r
    values = tuple(F(initial*sp.exp(-k*r*time_over_l)) for k in (3, 2, 4))
    if not 0 < values[2] < values[0] < values[1] < m:
        raise ValueError("RL ordering")
    return (*values, F(2*m-initial), F(m))


def solve_blind(name, blind):
    d = _observe(name, blind)
    _diagram_check(name, blind["figure"], d, solution=False)
    exact = _independent(name, d)
    unit = {CORE: "turn", DRIFT: "mA", STEP: "A"}[name]
    digits = []
    for text in blind["parts"][0]["choices"]:
        value, suffix = text.split()
        if suffix != ("回" if unit == "turn" else unit):
            raise ValueError("choice unit")
        digits.append(normalized(value, unit, unit))
    ordered = sorted(range(5), key=lambda j: abs(digits[j]-exact[0]))
    gap = abs(digits[ordered[1]]-exact[0])-abs(digits[ordered[0]]-exact[0])
    if len(set(digits)) != 5 or min(digits) <= 0 or gap <= F(1, 100000):
        raise ValueError("ambiguous displayed answer")
    # Map every shown value to an independently derived error, including
    # choices which were not the nearest. No option labels enter this map.
    matches = [[i for i, m in enumerate(exact) if abs(m-number) <= m/200] for number in digits]
    if sorted(matches) != [[i] for i in range(5)] or matches[ordered[0]] != [0]:
        raise ValueError("displayed misconception")
    return d, exact, ordered[0], matches, gap


def check_probe(probe):
    item = Item.model_validate(probe.item.model_dump())
    if item.id not in FAMILIES or len(probe.formula) != 1:
        raise ValueError("unsupported structure")
    blind = probe.blind()
    d, exact, nearest, matches, gap = solve_blind(item.id, blind)
    _diagram_check(item.id, probe.solution, d, solution=True)
    validate_markup(probe.formula[0], MATH, "math")
    part, = item.parts
    if (part.choices[nearest].id != part.answer or numeric_issue(part) or not part.interval
            or not F(part.interval[0]) <= exact[0] <= F(part.interval[1])
            or F(part.interval[1])-F(part.interval[0]) > F(1, 10**8)):
        raise ValueError("wrong score, enclosure or margin")
    for ix, c in zip(matches, part.choices, strict=True):
        if c.id != ("correct" if ix == [0] else f"model-{ix[0]}") or not c.rationale.strip():
            raise ValueError("erroneous interpretation of a choice")
    if d != {k: int(v) for k, v in item.parameters.items()} or probe != build_probe(item.id, item.seed):
        raise ValueError("changed recipe, teaching, figure or replay")
    pins = hashes(item, [probe.figure, probe.solution], {"schema": REVISION, "points": [5]})
    pins.update({"formula": digest(probe.formula), "blind": digest(blind), "version": REVISION,
                 "verifier": sha256(Path(__file__).read_bytes()).hexdigest()})
    return {"binding": digest(pins), "hashes": pins, "status": "HOLD", "approved": False,
            "exactModels": [str(v) for v in exact], "answerIndex": nearest, "gap": str(gap),
            "difficulty": _difficulty(item)}


# Condition, state/quantity and solution cues, not a proof of difficulty.
STAGES = {
    CORE: ("磁位差の共有", "分流比の逆算", "共通磁束の加算", "一周の起磁力を巻数へ"),
    DRIFT: ("電荷と速度の符号", "断面積の二乗換算", "粒子数から合算", "mAへ換算"),
    STEP: ("直流定常と電流連続", "観測比の同定", "区間ごとの時定数", "二乗した比の伝播"),
}
REQUIRES = {
    CORE: ("model-choice", "circuit-transform", "law:magnetic-loop", "infer-parameter", "visual-read"),
    DRIFT: ("law:drift", "model-choice", "visual-read", "signed-quantity", "area-conversion"),
    STEP: ("state-change", "infer-parameter", "law:first-order", "visual-read"),
}


def _difficulty(item):
    part, = item.parts
    shown = sorted(F(shown_number(c, part.places, part.significant)) for c in part.choices)
    return {"skills": REQUIRES[item.id], "stages": STAGES[item.id],
            "regimes": 3 if item.id == STEP else 1, "diagrams": 2,
            "arithmetic": {CORE: "ratio-and-branch-sum", DRIFT: "signed-powers-of-ten",
                           STEP: "ratio-squared"}[item.id],
            "minRelativeGap": float(min((b-a)/b for a, b in zip(shown, shown[1:]))),
            "possibleCue": {CORE: "整数の巻数だけを候補とした", DRIFT: "電子だけの寄与が下限",
                            STEP: "受動減衰から直前の電流が上限"}[item.id],
            "budgetSeconds": 270, "basis": "90 min / 20 graded units, not measured",
            "actualSeconds": None, "levelMatch": "HOLD"}


def select(name, seed, budget=LIMIT):
    """Inspect distinct parameter tuples, not just differently shuffled options."""
    if (name not in FAMILIES or type(seed) is not int or not 0 <= seed < 2**32
            or type(budget) is not int or not 1 <= budget <= LIMIT):
        raise ValueError("unsupported seed, family or finite search budget")
    seen, candidates, rejected = set(), [], Counter()
    for shift in range(budget):
        q = build_probe(name, (seed + shift) % 2**32)
        # Verification faults are fatal; never bury them as parameter rejects.
        evidence = check_probe(q)
        pin = digest(q.item.parameters)
        if pin in seen:
            rejected["same-conditions"] += 1
            continue
        seen.add(pin)
        candidates.append((q, evidence))
        if len(candidates) == 3:
            break
    result = max(candidates, key=lambda pair: pair[1]["difficulty"]["minRelativeGap"])
    return result, {"attempts": shift+1, "limit": budget, "valid": len(candidates),
                    "comparisonBudgetReached": len(candidates) < 3,
                    "chosenSeed": result[0].item.seed, "rejections": dict(rejected),
                    "reviewOnly": True, "paidApiCalls": 0}


# Fixed and historical editions continue to use their original definitions.
# This sidecar describes task demand, not whether a B dependency is encoded.
# Each key includes the displayed target sequence to catch shifted intent.
REVIEW = {
    "induction-turns": ("turns", "law:faraday infer-parameter", 2,
        "1巻当たりの変化率を出し、全巻起電力から逆算。mWb と ms は両方を換算。"),
    "ac-branch": ("line-current", "law:phasor circuit-transform", 2,
        "並列の共通電圧で各枝を解き、直交する電流を合成。大きさの和ではない。"),
    "three-phase-delta": ("line-current", "law:phasor circuit-transform", 2,
        "相にかかる電圧と相電流を出し、二枝のベクトル差から線電流へ。"),
    "rc-half-time": ("time", "law:first-order infer-parameter", 3,
        "時定数と残存割合を分け、指数の逆演算で時刻を求める。"),
    "meter-series": ("multiplier", "infer-parameter law:kirchhoff", 2,
        "最大目盛で回路全体の抵抗を設計した後、既存計器の分を差し引く。"),
    "meter-shunt": ("shunt", "circuit-transform law:kirchhoff", 2,
        "余分な電流だけを分流器へ逃がし、計器と両端電圧が等しいことを使う。"),
    "opamp-gain": ("output", "law:feedback model-choice", 2,
        "線形負帰還の成立を確認し、帰還分圧点と非反転入力の等電位から逆算。"),
    "three-phase-star": ("star-power delta-power", "law:energy state-change circuit-transform", 3,
        "固定するのは線間電圧。結線別に相電圧を求めて電力を合算。小問は別解可能。"),
    "opamp-inverting": ("output load-current", "law:feedback part-link law:kirchhoff", 3,
        "仮想接地で反転の符号を定め、出力から負荷電流の大きさへ変換。"),
    "meter-dual-range": ("series parallel", "infer-parameter circuit-transform law:kirchhoff", 3,
        "別々の追加抵抗を設計する意図。旧稿の同一部品と誤読できる表現があり履歴専用。"),
    "dielectric-insertion": ("final-voltage final-energy", "law:charge-conservation law:energy part-link", 3,
        "孤立後の固定量は電荷。挿入で変化した電圧をエネルギーへ利用。履歴専用。"),
    "loaded-source-inference": ("replacement-current", "infer-parameter state-change law:kirchhoff", 3,
        "既知負荷で電圧降下を読み、内部抵抗を同定して別負荷へ適用。"),
    "ac-compensation": ("source-current", "law:phasor state-change signed-quantity", 3,
        "無効分を符号付きで相殺し、皮相電力を電圧で割る。補償後の進み遅れに注意。"),
    "delta-open-branch": ("line-b", "circuit-transform state-change", 2,
        "開放枝を除いて対象線の接続をたどる。平衡用の係数を流用しない。"),
    "voltmeter-loading-error": ("decrease", "law:kirchhoff circuit-transform model-choice", 3,
        "測定前と計器を並列追加した後の分圧を比べる。差の向きにも条件がある。"),
    "floating-star-fault": ("line-current a-power", "state-change circuit-transform law:energy", 3,
        "浮いた中性点により残りは二相間の直列になる。共通電流で一枝の電力を出す。"),
    "separate-meter-adapters": ("series parallel", "infer-parameter law:kirchhoff circuit-transform", 3,
        "まず計器抵抗を復元。同じ最大目盛を直列と分流器の別回路に適用する。"),
    "dielectric-two-boundaries": ("isolated-voltage energy-difference",
        "law:energy law:charge-conservation model-choice state-change", 4,
        "電荷固定と電圧固定を別条件で立式し、最後に指定の向きで差を求める。"),
    "semiconductor-carriers": ("statement", "model-choice statement-judge", 2,
        "完全イオン化・濃度条件を保持し、添加元素と多数キャリアを対応させる。"),
    "logic-gate-b": ("condition-1 condition-2", "statement-judge circuit-transform", 3,
        "同じゲート経路に別入力を適用。後問は前の出力値を入力としない。"),
    "rl-loop-b": ("current power", "law:phasor law:energy visual-read", 3,
        "図から直列インピーダンスを定め、同じ実効電流からジュール損失へ。中間量は共有、"
        "データ上の採点依存指定はない。"),
    "series-parallel-b": ("current power", "circuit-transform visual-read law:energy", 4,
        "図の分岐を縮約し、対象抵抗の電流から消費電力を出す。中間量の共有と採点依存は区別。"),
    "opposing-wire-fields": ("location", "model-choice infer-parameter", 3,
        "磁界の向きを確認し、距離和と距離に反比例する磁界の釣合いを連立。"),
    "feeder-measurement-drop": ("setting", "visual-read law:kirchhoff state-change", 3,
        "図から直列経路を読み、必要な負荷電流の変化から電源側の再設定量を求める。"),
}


def inventory():
    """A snapshot of known recipes; do not mutate the former skill registry."""
    r4, _ = fixed._plan(phase2_review.FIXED_SEED, revision=4)
    matrix, bank = [], []
    for name in (*IMPLEMENTATIONS, *EXTRAS):
        if name in EXTRAS:
            item = make_extra("theory", name, EXTRAS[name], 1, [5])
        else:
            item = r4.get(name) or generate(name, 1, revision=4)
        actual = [p.id for p in item.parts]
        if name in REVIEW:
            targets, tags, stages, reason = REVIEW[name]
            if targets.split() != actual:
                raise ValueError("skill/target drift")
            required = tags.split()
        else:
            known = skills.demand(name)
            required, stages, reason = list(known.skills), known.stages, known.interpretation
        bank.append(item)
        matrix.append({"name": name, "skills": required, "evidence": reason, "stages": stages,
                       "topic": item.topic, "targets": actual, "section": item.section,
                       "source": "second-pass" if name in REVIEW else "prior",
                       "status": "editorial-only", "historyOnly": name in HISTORICAL_ONLY,
                       "dependsOn": [p.depends_on for p in item.parts],
                       "recipeSamplePin": digest(item.model_dump(mode="json"))})
    if len(matrix) != 48 or len(REVIEW) != 24 or not set(REVIEW) <= {r["name"] for r in matrix}:
        raise ValueError("inventory changed; reassess additional skills")
    return bank, matrix


# Compare conditions and direction as well as values. A missing structural
# contract does not establish novelty, even at low lexical similarity.
ALIASES = {"rl-loop-b": "rl-loop", "series-parallel-b": "series-parallel"}
KNOWN = {ALIASES.get(k, k) for k in (*IMPLEMENTATIONS, *EXTRAS, *prior.FAMILIES, *FAMILIES)}
EXCLUSIONS = prior.ENEMIES + (
    frozenset((STEP, "rc-trace-comparison")),
    frozenset((DRIFT, "semiconductor-carriers")),
    frozenset((CORE, "series-parallel")),
)
CUES = re.compile(r"右へ|左へ|時計回り|反時計回り|除く|逆向き|増加|減少|無視|線形|飽和|一定|直流|交流|十分長く|切り替|閉路|開放|短絡")


def screen(left, right):
    if not any(isinstance(item, Item) and item.recipe in FAMILIES for item in (left, right)):
        return prior.screen(left, right)
    if any(not isinstance(item, Item) or not item.stem.strip() or item.subject != "theory"
           or not item.parts or not item.objective.strip() or item.recipe not in KNOWN
           or any(not part.prompt.strip() or len(part.choices) != 5 for part in item.parts)
           or (item.recipe in {prior.DC, "rl-loop", "series-parallel"} and not item.circuit)
           for item in (left, right)):
        return {"class": "unknown", "hold": True}
    result = compare(left, right)
    label = result["class"]
    same = left.recipe == right.recipe
    enemy = frozenset((left.recipe, right.recipe)) in EXCLUSIONS
    family = left.family == right.family
    cues = [Counter(CUES.findall(item.stem + "".join(p.prompt for p in item.parts))) for item in (left, right)]
    roles = [[(p.id, p.metric, p.measurement, p.unit, p.depends_on) for p in item.parts] for item in (left, right)]
    if label != "exact":
        if enemy or (same and (cues[0] != cues[1] or roles[0] != roles[1] or
                               left.objective != right.objective or result["masked_text"] < .85)):
            label = "review"
        elif same or family:
            label = "variant"
        elif result["masked_text"] >= .70 or result["thinking_path"] or result["topology"]:
            label = "review"
    return result | {"class": label, "enemy": enemy, "sameFamily": family,
                     "conditionCuesDiffer": cues[0] != cues[1], "hold": label != "distinct"}


def experiment():
    """Extend the previous 13 controls. No learner data or sampled ground truth."""
    rows, _ = prior.experiment()
    probes = [build_probe(k, 0).item for k in FAMILIES]
    core, drift, step = probes
    swap = drift.model_copy(update={"stem": drift.stem.replace("電子は左へ", "電子は右へ")})
    boundary = step.model_copy(update={"stem": step.stem.replace("2R", "3R")})
    terminal = core.model_copy(deep=True)
    terminal.parts[0].id = "flux-unknown"
    extension = [
        ("same-copy-drift", drift, drift, "positive"),
        ("velocity-sign", drift, swap, "positive"),
        ("same-formula-different-limit", step, boundary, "positive"),
        ("unknown-port", core, terminal, "positive"),
        ("target-lost", core, core.model_copy(update={"parts": []}), "unknown"),
        ("unsupported", step, step.model_copy(update={"recipe": "unreviewed"}), "unknown"),
        ("flux-vs-transport", core, drift, "negative"),
        ("transport-vs-time", drift, step, "negative"),
        ("same-field-field-law", core, generate("magnetic-force", 1), "negative"),
        ("same-field-diode", drift, generate("diode-direction", 1), "negative"),
        ("shared-method-prime", step, generate("rc-trace-comparison", 1), "positive"),
    ]
    for i in probes:
        other = next(candidate for seed in range(1, 15)
                     if (candidate := build_probe(i.recipe, seed).item).parameters != i.parameters)
        extension.append(("numeric-"+i.topic, i, other, "positive"))
    rows.extend({"case": title, "label": expected, **screen(a, b)}
                for title, a, b, expected in extension)
    truth = Counter(r["label"] for r in rows)
    deferred = Counter(r["label"] for r in rows if r["class"] in ("review", "unknown"))
    misses = sum(r["label"] == "positive" and r["class"] == "distinct" for r in rows)
    false = sum(r["label"] == "negative" and r["class"] in ("exact", "variant") for r in rows)
    return rows, {"syntheticPairs": len(rows), "truth": dict(truth),
                  "prediction": dict(Counter(r["class"] for r in rows)),
                  "falseNegative": misses, "falsePositive": false, "deferred": dict(deferred),
                  "deferredRate": sum(deferred.values())/len(rows),
                  "missRateAllPositives": misses/truth["positive"],
                  "falseAlarmAllNegatives": false/truth["negative"]}


def theory_packs(seed=0, *, catalog=None):
    """Three individually held structures; not another sitting or registry."""
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("invalid trial seed")
    bank, matrix = inventory()
    rows, rates = experiment()
    baseline_topics = Counter(i.topic for i in bank)
    # The two probes from the first pass are also comparison references,
    # not reclassified as part of the 48-recipe inventory.
    others = [prior.build_probe(n, 1).item for n in prior.FAMILIES]
    blind, private, selected, diagnostics = [], [], [], []
    for name in FAMILIES:
        (probe, evidence), log = select(name, seed)
        diagnostics.append(log)
        pairs = [{"with": other.id, **screen(probe.item, other)} for other in (*bank, *others, *selected)]
        if any(row["class"] in ("exact", "variant") for row in pairs):
            log["stop"] = "duplicate"
            continue
        blind.append(probe.blind())
        selected.append(probe.item)
        private.append({"item": probe.item.model_dump(mode="json"), "solutionFigure": probe.solution,
                        "formula": probe.formula, "evidence": evidence, "pairs": pairs})
    corpus, leads = prior._catalog_screen(catalog, selected)
    summary = {
        "status": "HOLD", "approved": 0, "novelty": "HOLD", "realDelivery": "HOLD",
        "candidateStructures": len(FAMILIES), "locallyChecked": len(selected),
        "distinctTopics": len({item.topic for item in selected}), "reviewPending": len(private),
        "missing": len(FAMILIES)-len(selected), "newFixedPapers": 0, "difficultyMeasured": False,
        "inventory": {"recipes": len(bank), "priorSkills": len(bank)-len(REVIEW),
                      "secondPassSkills": len(REVIEW), "historyOnly": len(HISTORICAL_ONLY),
                      "topics": len(baseline_topics), "independentApprovals": 0},
        "attempts": sum(r["attempts"] for r in diagnostics),
        "uniqueAlternatives": sum(r["valid"] for r in diagnostics),
        "rejections": dict(sum((Counter(r["rejections"]) for r in diagnostics), Counter())),
        "bankPairs": dict(Counter(row["class"] for q in private for row in q["pairs"])),
        "experiment": rates, "catalog": corpus,
    }
    return blind, {"summary": summary, "revision": REVISION, "seed": seed, "items": private,
                   "inventory": matrix, "controls": rows, "diagnostics": diagnostics, "leads": leads,
                   "recipeCountsBefore": dict(baseline_topics),
                   "recipeCountsAfter": dict(baseline_topics+Counter(i.topic for i in selected)),
                   "limitations": ["既存R4を変更しない構造比較用の単体候補。過去の同型を全否定しない。",
                                   "履歴専用の旧版は除外を維持。技能は編集上の推定で、個別承認を代替しない。",
                                   "独立者は盲検解を固定後、全肢と図・仮定を照合。実測時間は別工程。"]}


def theory_summary(seed=0, *, catalog=None):
    return theory_packs(seed, catalog=catalog)[1]["summary"]
