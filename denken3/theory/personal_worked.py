"""Worked substitutions for already verified numerical theory items."""

import sympy as sp

from ..choices import shown_number
from . import compose
from .advanced import ADVANCED, solve as solve_advanced
from .generate import NUMERIC
from .numeric import independent as solve_base, values

UNITS = {"uJ": "μJ", "uC": "μC", "ohm": "Ω"}


def display(value):
    value = sp.sympify(value)
    if value.is_Integer:
        return str(value)
    if value.is_Rational and value.q in (2, 4, 5, 8, 10, 20, 25, 50, 100, 200):
        return format(float(value), ".8g")
    return f"{value} ≈ {float(value):.4g}" if value.is_Rational else f"約 {float(value):.4g}"


def calculations(item):
    p = {k: sp.Rational(v) for k, v in item.parameters.items()}
    match item.id:
        case "capacitor-energy":
            c, v = (p[k] for k in ("c", "v"))
            return [(c*v**2/2, [f"電荷 Q = CV = {c} × {v} = {c*v} μC。",
                                 f"充電中の平均電圧は {v}/2 V。E = QV/2 に代入すると {c*v} × {v}/2。"])]

        case "magnetic-force":
            b, i, length = (p[k] for k in ("b", "i", "l"))
            return [(b*i*length/200, [f"導体長 {length} cm を {display(length/100)} m に換算する。",
                                      f"垂直成分は sin 30° = 1/2 倍。F = {b} × {i} × {display(length/100)} × 1/2。"])]

        case "coupled-ramp-heat":
            m, d, t, r = (p[k] for k in ("m", "d", "t", "r"))
            e = m*d/t
            return [(e**2*t/r, [f"起電力の大きさ |e| = M ΔI/Δt = {m} × {d}/{t} = {display(e)} V。mH と ms の係数は打ち消し合う。",
                                 f"端点の過渡を無視できる期間中は P = e²/R。{t} ms を掛けるので E = ({e})² × {t}/{r} mJ。"])]

        case "loaded-divider":
            load, upper, lower, v = (p[k] for k in ("l", "r", "s", "v"))
            parallel = lower*load/(lower+load)
            return [(v*parallel/(upper+parallel), [
                f"並列部分の等価抵抗は {lower} × {load}/({lower} + {load}) = {display(parallel)} Ω。",
                f"等価抵抗と上側の {upper} Ω は直列である。負荷の電圧は分圧より {v} × ({parallel})/({upper} + {parallel}) V。"])]

        case "bridge-rebalanced":
            a, b, c, v = (p[k] for k in ("a", "b", "c", "v"))
            adjustable = c*b/a
            return [(v/(c+adjustable), [
                f"左中点と右中点の電位が等しいため、上下の抵抗比をそろえる。{a}/{b} = {c}/Rₓ より Rₓ = {display(adjustable)} Ω。",
                f"検流計への分流はない。右枝の電流は {v}/({c} + {adjustable}) A。"])]

        case "pulse-resistor-power":
            a, b, r = (p[k] for k in ("a", "b", "r"))
            return [((a**2+b**2)/(3*r), [
                f"全周期を等しい長さの3区間に分ける。瞬時電力は v²/R なので各区間で {a}²/{r}、(−{b})²/{r}、0 W。",
                "各区間の長さが等しいので3つの電力を足して3で割る。負電圧でも電力は正。"])]

        case "asymmetric-delta-line":
            a, b, v = (p[k] for k in ("a", "b", "v"))
            first, second = v/a, v/b
            return [(sp.sqrt(first**2+second**2+first*second), [
                f"Δの各枝には線間電圧がかかる。B端子に接続する2枝の電流は {v}/{a} = {display(first)} A と {v}/{b} = {display(second)} A。",
                f"向きをAB、BCと取ると両枝の位相差は120°。B線電流はベクトル差なので、二乗は ({first})² + ({second})² − 2 × {first} × {second} × cos 120°。"])]

        case "rlc-frequency-change":
            r, l, c, i = (p[k] for k in ("r", "l", "c", "i"))
            z1, z2 = sp.sqrt(r**2+(l-c)**2), sp.sqrt(r**2+(2*l-c/2)**2)
            return [(i*z1/z2, [
                f"変更前は |Z₁| = √({r}² + ({l} − {c})²) Ω。電源電圧の実効値は {i}|Z₁| V。",
                f"周波数が2倍になると、誘導性は {2*l} Ω、容量性は {c/2} Ω。変更後は |Z₂| = √({r}² + ({2*l} − {c/2})²) Ω。一定の電源電圧をこの値で割る。"])]

        case "diode-bias-transfer":
            a, b, e, r = (p[k] for k in ("a", "b", "e", "r"))
            if not a < e < b:
                raise ValueError("worked example requires one state on each side of the threshold")
            return [(e-a, [
                f"入力 {a} V は基準 {e} V より低い。遮断時は抵抗に電流が流れないので出力は {a} V。",
                f"入力 {b} V ではダイオードが導通し、出力は {e} V。抵抗電流 ({b} − {e})/{r} mA は正で導通条件と整合する。出力の増分は {e} − {a} V。"])]

        case "transistor-load-line":
            v, r, i, gain = (p[k] for k in ("v", "r", "i", "g"))
            active, saturated = i*gain/1000, (v-sp.Rational(1, 5))/r
            region = "能動領域" if active <= saturated else "飽和領域"
            return [(min(active, saturated), [
                f"能動領域と仮定すると I꜀ = βIʙ = {gain} × {i} μA = {display(active)} mA。",
                f"抵抗と飽和電圧で決まる上限は ({v} − 0.2)/{r} = {display(saturated)} mA。実際の動作は {region} で、両者の小さい方の電流になる。"])]

        case "delta-identify-reconnect":
            power, v = (p[k] for k in ("p", "v"))
            r = 3*v**2/power
            return [(r, [f"Δでは各抵抗に {v} V が加わる。全電力の式 {power} = 3 × {v}²/R を R について解く。"]),
                    (v**2/r, [f"Yでは各抵抗 {display(r)} Ω に加わる電圧が {v}/√3 V。",
                              f"三相の合計は 3 × ({v}/√3)²/({r}) W。線間電圧が一定で、各相の電力はΔ時の1/3になる。"])]

        case "meter-calibration-load":
            m, r, u, v = (p[k] for k in ("m", "r", "u", "v"))
            internal = (v-u)*m/u
            return [(internal, [f"校正時の電流は端子電圧と校正抵抗から {u}/{m} A。",
                                f"電源内部の電圧降下は {v} − {u} V。これを校正電流で割ると内部抵抗が求まる。"]),
                    (v/(internal+r), [f"交換後は内部の {display(internal)} Ω と外部の {r} Ω が直列。",
                                      f"起電力 {v} V は両抵抗にかかるため、電流は {v}/({internal} + {r}) A。"])]

        case "capacitor-reconnection":
            a, b, u = (p[k] for k in ("a", "b", "u"))
            q = a*b*u/(a+b)
            return [(q, [f"直列合成容量は {a} × {b}/({a} + {b}) μF。",
                         f"各コンデンサの電荷の大きさは共通で、合成容量に電源電圧 {u} V を掛けた値になる。"]),
                    (2*q/(a+b), [f"同じ符号の極板同士を結ぶため、保存される電荷は 2 × ({q}) μC。",
                                 f"並列合成容量は {a} + {b} = {a+b} μF。保存電荷を合成容量で割ると定常電圧が求まる。"])]

        case "summing-amplifier-limit":
            a, b, f, limit, u = (p[k] for k in ("a", "b", "f", "l", "u"))
            initial = -u*f/a
            if not -limit < initial < limit:
                raise ValueError("worked example requires initial linear operation")
            return [(initial, [f"負帰還が働く線形範囲で反転端子を0 Vとみなす。入力2は0 Vなので、入力電流 {u}/{a} mA は帰還抵抗に流れる。",
                               f"出力は帰還抵抗に流れる電流から −({u}/{a}) × {f} V。上下限の範囲内で仮定と整合する。"]),
                    ((limit+initial)*b/f, [
                        f"出力は {display(initial)} V から負側の下限 −{limit} V まで低下できる。低下できる幅は {limit} + ({initial}) V。",
                        f"入力2を1 V上げるごとに出力は {f}/{b} V下がる。余裕をこの傾きで割る。"])]

        case _:
            raise ValueError("unsupported theory worked example")


def worked_parts(item, parts):
    solver = (compose.independent if item.id in compose.RECIPES else
              solve_advanced if item.id in ADVANCED else solve_base)
    checked = solver(item.id, values(NUMERIC[item.id], item.parameters))
    result = []
    for part, practice, wanted, (value, steps) in zip(item.parts, parts, checked, calculations(item), strict=True):
        if sp.simplify(value - wanted) != 0:
            raise ValueError("worked theory derivation disagrees with independent solver")
        displayed = [sp.Rational(shown_number(c, part.places, part.significant)) for c in part.choices]
        differences = [sp.Abs(x-value) for x in displayed]
        nearest = differences.index(min(differences))
        if differences.count(min(differences)) != 1 or nearest + 1 != practice["correct"]:
            raise ValueError("worked theory derivation disagrees with presentation")
        unit = UNITS.get(part.unit, part.unit)
        approximation = "" if value.is_Integer else "約 "
        value_label = str(value) if value.is_Integer else format(float(value), ".4g")
        final = f"以上より {approximation}{value_label} {unit}。"
        old = [line for line in practice["lines"] if not line.startswith(("指定の単位で計算すると約", "中間量は"))]
        reasons = list(practice["rationales"])
        reasons[nearest] = steps[-1] + " " + final
        result.append({"lines": [*old, *steps, final], "rationales": reasons})
    return result
