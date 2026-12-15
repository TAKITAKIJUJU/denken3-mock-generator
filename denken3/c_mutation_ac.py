"""C: ideal single-loop sinusoidal series RC only, A / one scalar.

Author: RMS complex phasors exp(+jωt), source real at 0 rad; passive sign.
Blind: given only the display, test every rounding cell by independent
P² + Q² = S² residuals in rational arithmetic with bounds on π. No
arbitrary circuit, harmonic, tolerance, transient or release validation.
"""
from fractions import Fraction as F
from itertools import combinations
import math
import re

from . import display_choices
from .c_mutation_common import bounded_search, rounded, scalar_choices

VERSION_DEPS = (display_choices,)
TOPICS = ("theory:単相交流",)
MODES = ("numeric", "condition", "inverse")
_BASE = {"v_rms", "i_mA", "frequency_hz"}
_UNITS = {"I": "A", "V": "V", "R": "Ω", "C": "μF"}
_ASK = {
    "I": "変更後の電流実効値",
    "V": "変更後に必要な電源電圧の実効値",
    "R": "抵抗値 R",
    "C": "静電容量 C",
}
_STEM = ("図の単相正弦波電源に、理想コンデンサと正の抵抗を直列に接続した。"
         "電源左端から矢印方向を電流の正方向とする。すべて定常状態で比較し、R、C は一定とする。")
_END = "を小数第3位で四捨五入した値を選べ。"


def _valid(s):
    if type(s) is not dict or not all(type(x) is int for x in s.values()):
        return False
    if set(s) not in (_BASE | {"r_ohm", "next_hz"}, _BASE | {"cap_uF"}):
        return False
    v, i, f = s["v_rms"], s["i_mA"], s["frequency_hz"]
    if not (2 <= v <= 240 and 20 <= i <= 50000 and 20 <= f <= 3000):
        return False
    if "r_ohm" in s:
        return (1 <= s["r_ohm"] <= 500 and 20 <= s["next_hz"] <= 3000
                and s["next_hz"] != f and s["r_ohm"] * i < 1000 * v)
    return (1 <= s["cap_uF"] <= 500 and
            1e6 / (math.tau * f * s["cap_uF"]) < 1000*v/i)


def _draw(s, mode, token):
    # Integer readings avoid silently feeding a hidden exact current to the author.
    p = {}
    for j, k in enumerate(sorted(s)):
        step = max(1, s[k] // 20)
        p[k] = s[k] + step * (token[j] % 13 - 6)
    if not _valid(p) or p["v_rms"] == s["v_rms"] or p["i_mA"] == s["i_mA"]:
        return
    z = 1000*p["v_rms"]/p["i_mA"]
    if "r_ohm" in p:
        r = p["r_ohm"]
        if not 0.4 <= p["next_hz"]/p["frequency_hz"] <= 2.5:
            return
        if abs(p["next_hz"]-p["frequency_hz"]) < 0.1*p["frequency_hz"]:
            return
        if mode == "inverse":
            p["next_mA"] = p["i_mA"] + (1+token[6] % 6)*max(1,p["i_mA"]//20)
        else:
            p["next_v"] = p["v_rms"] + (1+token[5]%4 if mode == "condition" else 0)
    else:
        x = 1e6 / (math.tau*p["frequency_hz"]*p["cap_uF"])
        r = math.sqrt(z*z-x*x)
        if mode == "inverse":
            # R is now a NEW exact setting. Solve anew rather than scoring the
            # pre-rounded capacitance that was used only to seed this search.
            p.pop("cap_uF")
            p["r_ohm"] = round(r)
            r = p["r_ohm"]
        p["peak"] = mode == "condition"
    if 0.25*z < r < 0.94*z and 1 <= r <= 500:
        return p


def _phasor(r, x, v):
    impedance = complex(r, -x)
    current = v / impedance
    power = v * current.conjugate()  # RMS, W + j var; |power| in VA
    phase_rad = math.atan2(current.imag, current.real)
    if not (0 < phase_rad < math.pi/2 and power.imag < 0 and 0 < power.real < abs(power)):
        raise ValueError("degenerate RC")
    return current


def _options(p):
    v, i, f = p["v_rms"], p["i_mA"]/1000, p["frequency_hz"]
    z = v/i
    if "cap_uF" in p:
        x = 1e6 / (math.tau*f*p["cap_uF"])
        r = math.sqrt(z*z - x*x)
    else:
        r = p["r_ohm"]
        x = math.sqrt(z*z - r*r)
    if not math.isclose(abs(_phasor(r,x,v)), i, rel_tol=1e-12):
        raise ValueError("RC calibration")
    lines = ["直列では同じ電流が流れる。抵抗の電圧は電流と同相、コンデンサの電圧は電流より90°遅れる。"
             "したがって電圧の大きさをそのまま足すのではなく、直角三角形を使う。",
             "実効値の電源電圧を位相基準とする。容量性リアクタンスの大きさを X とすると、"
             "Z＝R−jX、|Z|²＝R²＋X²。電流は電源電圧より進む。"]
    if p.get("peak"):
        lines.append(f"正弦波の最大値は実効値の√2倍。{v}√2 Vを√2で割って {v} V に戻す。")
    lines.append(f"電流は {p['i_mA']}÷1000＝{i:g} A。|Z|＝{v}÷{i:g} ≈ {z:.5g} Ω。"
                 "以下は途中で丸めず計算する。")
    if "cap_uF" in p:
        target = "R"
        lines.extend([f"C＝{p['cap_uF']}×10⁻⁶ F。X＝1/(2πfC) に f＝{f} Hz を入れると約 {x:.5g} Ω。",
                      "両辺から X² を引けば R²＝|Z|²−X²。抵抗は正なので正の平方根を取る。"])
        values = [(r, "電圧の直交関係と実効値が両方とも合う。"),
                  (z-x, "大きさの単純な差を使っている。電圧同士には位相差がある。"),
                  (x, "抵抗ではなく容量性リアクタンスの大きさである。"),
                  (z, "全インピーダンスの大きさを抵抗とみなしている。"),
                  (math.hypot(z,x), "斜辺から一辺を求めるときに二乗を足している。"),
                  (math.sqrt(2*z*z-x*x), "電圧だけ最大値で計算し、電流は実効値のままである。"),
                  (math.sqrt(z*z-x*x/4), "周波数を2倍とみなし、リアクタンスを半分にしている。")]
    else:
        lines.append(f"R＝{r} Ω。|Z|² から R² を引き、正の平方根を取ると X＝√(|Z|²−R²) ≈ {x:.5g} Ω。")
        if "next_hz" not in p:
            target = "C"
            lines.append(f"X＝1/(2πfC) の両辺に C を掛け、X で割る。C＝1/(2π×{f}×X) F。"
                         "F から μF に直すには10⁶倍する。")
            k = 1e6/(math.tau*f)
            values = [(k/x, "電圧と電流から求めたリアクタンスと一致する。"),
                      (k/z, "抵抗を無視し |Z| を X としている。"),
                      (k/r, "抵抗値とリアクタンスの大きさを取り違えている。"),
                      (k/(z-r), "位相差を無視して |Z| から抵抗を引いている。"),
                      (2*k/x, "角周波数を πf としている。1周期は2π rad。"),
                      (k/(2*x), "周波数を2倍している。"),
                      (k/math.hypot(z,r), "X² を求めるときに R² を引かずに足している。")]
        else:
            g = p["next_hz"]
            y = x*f/g
            lines.append(f"C が同じなので X＝1/(2πfC) は周波数に反比例する。"
                         f"変更後は X′＝X×{f}/{g} ≈ {y:.5g} Ω。")
            if "next_v" in p:
                target = "I"
                v2 = p["next_v"]
                lines.append(f"変更後の電流の大きさは、電圧の実効値を新しい |Z′| で割って {v2}÷√(R²＋X′²) A。")
                def solve(x2):
                    return abs(_phasor(r,x2,v2))
                add, resist = v2/(r+y), v2/r
            else:
                target = "V"
                i2 = p["next_mA"]/1000
                lines.append(f"変更後の電流は {p['next_mA']}÷1000＝{i2:g} A。"
                             f"これに新しい |Z′| を掛け、必要な電圧は {i2:g}×√(R²＋X′²) V。")
                def solve(x2):
                    return abs(complex(r,-x2) * i2)
                add, resist = i2*(r+y), i2*r
            right = solve(y)
            values = [(right, "周波数に応じて変わるリアクタンスと抵抗を直交合成している。"),
                      (solve(x*g/f), "容量性リアクタンスを周波数に比例させている。"),
                      (solve(x), "周波数の変化を反映していない。"),
                      (add, "抵抗と容量性リアクタンスを普通の数として足している。"),
                      (resist, "抵抗だけでコンデンサの電圧を無視している。"),
                      (right*math.sqrt(2), "実効値ではなく最大値を選んでいる。"),
                      (solve((z-r)*f/g), "最初の X を |Z| と R の単純な差としている。")]
    lines.append(f"最後に小数第3位で四捨五入すると {rounded(values[0][0],2)} {_UNITS[target]}。")
    return target, values, lines


def _diagram(r, c, f, v, i):
    # AC source left terminal positive for the 0-rad reference; no DC polarity.
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 145" role="img" aria-label="単相直列RC">'
            '<g fill="none" stroke="currentColor" stroke-width="2">'
            '<path d="M130 101H28V40H98M106 40H170M218 40H272V101H170M98 25V55M106 25V55"/>'
            '<rect x="170" y="32" width="48" height="16"/>'
            '<circle cx="150" cy="101" r="20"/><path d="M137 101Q143 84 150 101T163 101"/>'
            '<path d="M12 91V60L7 68M12 60L17 68"/></g>'
            '<g fill="currentColor" text-anchor="middle" font-size="14">'
            f'<text x="95" y="18">{c}</text><text x="199" y="18">{r}</text>'
            f'<text x="150" y="72">{i} mA</text><text x="150" y="139">{v} V・{f} Hz</text></g></svg>')


def _render(p, mode, token):
    target, pool, lines = _options(p)
    unit = _UNITS[target]
    ordered = sorted(pool[1:], key=lambda t:token[pool.index(t)+8])
    for subset in combinations(ordered, 4):
        values, reasons = zip(pool[0], *subset, strict=True)
        if (min(values) <= 0.1 or max(values) >= 9999 or
                min(abs(a-b) for a,b in combinations(values,2)) < 0.03 or
                any(abs((v*100)%1-.5) < 1e-7 for v in values)):
            continue
        choices = scalar_choices(values, reasons, unit, token, places=2)
        if choices and not display_choices.inspect_choices(
                [c["text"] for c in choices["choices"]],mode="C",correct=choices["correct"])["warnings"]:
            break
    else:
        return
    v = str(p["v_rms"]) + ("√2" if p.get("peak") else "")
    basis = "最大値" if p.get("peak") else "実効値"
    r = f"{p['r_ohm']} Ω" if "r_ohm" in p else "R"
    c = f"{p['cap_uF']} μF" if "cap_uF" in p else "C"
    f, i = p["frequency_hz"], p["i_mA"]
    stem = _STEM + f"図の初期設定は抵抗 {r}、静電容量 {c}、周波数 {f} Hz、電圧{basis} {v} V、電流実効値 {i} mA である。"
    if "next_hz" in p:
        given = (f"電圧実効値 {p['next_v']} V" if "next_v" in p else f"電流実効値 {p['next_mA']} mA")
        stem += f"次に周波数 {p['next_hz']} Hz、{given} とする。"
    part = dict(number="", columns=[], prompt=f"{_ASK[target]} [{unit}]"+_END,
                formula="", lines=lines, **choices)
    return dict(row=dict(stem=stem,figure=_diagram(r,c,f,v,i),solution_figure="",parts=[part]),
                params=p,unit=unit,target=target,rounding="小数第2位、境界付近を除外")


def generate(family, mutation, spec, seed, max_attempts, deadline):
    if family != "ac" or mutation not in MODES:
        return dict(hold="unsupported", attempts=0, physical=0)
    if not _valid(spec) or type(deadline) not in (int,float) or not math.isfinite(deadline):
        return dict(hold="invalid-input", attempts=0, physical=0)
    return bounded_search(family, mutation, spec, seed, max_attempts, deadline, _draw, _render)


def _check(condition):
    if not condition:
        raise ValueError("display-check-failed")


def _read(visible):
    _check(set(visible)=={"id","sitting","subject","day","row"}
           and visible["subject"]=="theory" and visible["day"] is None)
    row = visible["row"]
    _check(set(row)=={"number","stem","figure","parts"} and len(row["figure"]) < 1400)
    part, = row["parts"]
    _check(set(part)=={"number","points","columns","prompt","formula","choices"}
           and part["number"]==part["formula"]=="" and part["columns"]==[]
           and type(part["points"]) is int and part["points"]==5)
    # Read a single fixed topology from actual wires, plates, terminals, source,
    # arrow, and visible labels. Do not accept hidden or additional elements.
    svg = re.fullmatch(
        r'<svg xmlns="http://www\.w3\.org/2000/svg" viewBox="0 0 300 145" role="img" aria-label="単相直列RC">'
        r'<g fill="none" stroke="currentColor" stroke-width="2">'
        r'<path d="M130 101H28V40H98M106 40H170M218 40H272V101H170M98 25V55M106 25V55"/>'
        r'<rect x="170" y="32" width="48" height="16"/>'
        r'<circle cx="150" cy="101" r="20"/><path d="M137 101Q143 84 150 101T163 101"/>'
        r'<path d="M12 91V60L7 68M12 60L17 68"/></g>'
        r'<g fill="currentColor" text-anchor="middle" font-size="14">'
        r'<text x="95" y="18">(C|[1-9][0-9]{0,2} μF)</text><text x="199" y="18">(R|[1-9][0-9]{0,2} Ω)</text>'
        r'<text x="150" y="72">([1-9][0-9]{1,4}) mA</text><text x="150" y="139">([1-9][0-9]{0,2}(?:√2)?) V・([1-9][0-9]{1,3}) Hz</text></g></svg>',
        row["figure"])
    _check(svg)
    c,r,i,v,f = svg.groups()
    peak = v.endswith("√2")
    basis = "最大値" if peak else "実効値"
    initial = _STEM + f"図の初期設定は抵抗 {r}、静電容量 {c}、周波数 {f} Hz、電圧{basis} {v} V、電流実効値 {i} mA である。"
    _check(row["stem"].startswith(initial))
    rest = row["stem"][len(initial):]
    p = dict(v_rms=int(v.removesuffix("√2")), i_mA=int(i), frequency_hz=int(f))
    _check(2 <= p["v_rms"] <= 240 and 20 <= int(i) <= 50000 and 20 <= int(f) <= 3000)
    if r != "R":
        p["r_ohm"] = int(r.split()[0])
        _check(c=="C" and 1 <= p["r_ohm"] <= 500)
    else:
        _check(c!="C")
        p["cap_uF"] = int(c.split()[0])
        _check(1 <= p["cap_uF"] <= 500)
    if rest:
        _check(not peak and "r_ohm" in p)
        match = re.fullmatch(r"次に周波数 ([1-9][0-9]{1,3}) Hz、(?:電圧実効値 ([1-9][0-9]{0,2}) V|電流実効値 ([1-9][0-9]{1,4}) mA) とする。",rest)
        _check(match)
        g, vn, inn = match.groups()
        p["next_hz"] = int(g)
        _check(20 <= int(g) <= 3000 and F(2,5) <= F(int(g),int(f)) <= F(5,2)
               and abs(int(g)-int(f))*10 >= int(f))
        target = "I" if vn else "V"
        if vn:
            p["next_v"] = int(vn)
            _check(2 <= int(vn) <= 244)
        else:
            p["next_mA"] = int(inn)
            _check(20 <= int(inn) <= 65000)
    else:
        target = "C" if "r_ohm" in p else "R"
        _check(not (target=="C" and peak))
        p["peak"] = peak
    _check(part["prompt"] == f"{_ASK[target]} [{_UNITS[target]}]"+_END)
    return p, target, part


def _solve(visible):
    p, target, part = _read(visible)
    # RMS apparent power S, active power P, and signed Q=-I²/(ωC).
    # Use strict rational bounds; on any uncertain rounding boundary, fail.
    # Peak convention in the only supported peak pattern is n*sqrt(2).
    i = F(p["i_mA"],1000)
    s2 = (p["v_rms"]*i)**2
    f = p["frequency_hz"]
    pis = (F(314159265358979323846,10**20), F(314159265358979323847,10**20))
    if target != "R":
        active = i*i*p["r_ohm"]
        _check(s2/16 < active**2 < s2*F(47,50)**2)
        reactive2 = s2-active**2
    else:
        for pi in pis:
            q = -(i*i*10**6)/(2*pi*f*p["cap_uF"])
            _check(s2/16 < s2-q*q < s2*F(47,50)**2 and i**4 <= s2-q*q <= (500*i*i)**2)

    def imbalance(trial, pi):
        if target in ("I","V"):
            current = trial if target=="I" else F(p["next_mA"],1000)
            voltage = trial if target=="V" else p["next_v"]
            # Q at the second point from the first. S²-P²-Q² changes
            # sign exactly once for positive I (or for positive V).
            real = current**2*p["r_ohm"]
            q_squared = reactive2 * (current/i)**4 * F(f,p["next_hz"])**2
            return (voltage*current)**2-real**2-q_squared
        cap = trial if target=="C" else p["cap_uF"]
        r = trial if target=="R" else p["r_ohm"]
        q = -i**2 * 10**6 / (2*pi*f*cap)
        return s2-(r*i*i)**2-q**2

    choices = part["choices"]
    _check(type(choices) is list and len(choices)==5)
    verdicts, previous = [], set()
    for j, item in enumerate(choices,1):
        _check(set(item)=={"id","text","math","cells"} and item["id"]==f"c{j}"
               and item["cells"]==[] and item["math"]=="")
        mark = re.fullmatch(r"([0-9]{1,4}\.[0-9]{2}) "+_UNITS[target], item["text"])
        _check(mark)
        x = F(mark[1])
        _check(x > F(1,200) and x not in previous)
        previous.add(x)
        signs = []
        for bound in (x-F(1,200),x+F(1,200)):
            low, high = sorted(imbalance(bound,pi) for pi in pis)
            _check(low > 0 or high < 0)
            signs.append(low > 0)
        verdicts.append(signs[0]!=signs[1])
    _check(sum(verdicts)==1)
    return dict(choice=verdicts.index(True)+1, option_verdicts=verdicts, unique=True,
                method="blind: rational P/Q energy balance at every displayed cell boundary",
                judgements=["電力収支が表示精度内で成立" if b else "電力収支から外れる" for b in verdicts],
                unit=_UNITS[target])


def verify_visible(visible):
    try:
        return _solve(visible)
    except (ValueError, KeyError, TypeError, IndexError, ArithmeticError, AttributeError):
        raise ValueError("display-check-failed") from None


def verify_opened(visible, check, part):
    p, target, projected = _read(visible)
    _check(type(part["correct"]) is int and part["correct"]==check["choice"]
           and all(part[k]==projected[k] for k in projected))
    # Only after blind commitment: enforce reproducible explanatory text and
    # distractor bindings, not an independent semantic proof of the prose.
    expected, pool, lines = _options(p)
    _check(target==expected and lines==part["lines"] and len(part["rationales"])==5)
    for j,(entry,why) in enumerate(zip(part["choices"],part["rationales"],strict=True),1):
        _check(any(why==reason and entry["text"]==rounded(v,2)+" "+_UNITS[target]
                   for v,reason in (pool[:1] if j==check["choice"] else pool[1:])))
