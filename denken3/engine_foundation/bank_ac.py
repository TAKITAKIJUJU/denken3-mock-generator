"""Original single-phase sinusoidal exercises; exact SI values, RMS, exp(+jωt).

The author sums branch currents. The separate verifier starts from a Lcapy
node graph and obtains a driving-point impedance. Neither accepts a text
expression, arbitrary netlist, original exam key, or stored answer.
"""
from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
import re
import sympy as sp

from . import theory_circuit as tc
from .bank_engineering import format_given, format_choice
from .practical_working import number


TARGETS = {
    "parallel_rlc": ("z_ohm", "p_w", "pf"),
    "series_rl_parallel_c": ("i_rms_a", "q_var", "z_ohm"),
    "series_rc_parallel_l": ("q_var", "pf", "i_rms_a"),
    "parallel_resonance": ("f0_hz", "z_ohm", "i_rms_a"),
}
# The public generator samples only the targets given above. All ordinary
# topologies can additionally solve any of these five quantities.
ORDINARY = ("z_ohm", "i_rms_a", "p_w", "q_var", "pf")
_BASE = {"r_ohm", "l_h", "c_f", "v_rms"}


def make_case(kind, rng, index):
    if kind not in TARGETS or type(index) is not int or index < 0:
        raise ValueError("unknown kind or invalid index")
    r = rng.choice([10, 12, 15, 18, 20, 24, 30, 33, 36, 40, 48, 60])
    v = rng.choice([12, 18, 24, 30, 36, 48, 60, 72, 90, 100, 120])
    w = rng.choice([200, 250, 400, 500, 600, 800, 1000])
    for _ in range(16):
        l = sp.Rational(rng.choice([15, 20, 24, 30, 40, 50, 60, 75, 80, 100, 120]), 1000)
        c = sp.Rational(rng.choice([20, 25, 40, 50, 60, 80, 100, 125, 150, 200, 250]), 10**6)
        # Resonant cancellation is intentional only in the resonance prompts.
        xl, xc = w*l, 1/(w*c)
        if kind == "parallel_resonance" or (
                xl != xc and xl*xc != r*r + xl*xl and xl*xc != r*r + xc*xc):
            break
    else:
        raise ValueError("HOLD: reactive degeneracy in sampled parameters")
    params = {"r_ohm": r, "l_h": str(l), "c_f": str(c), "v_rms": v}
    if kind != "parallel_resonance":
        params["omega_rad_s"] = w
    return {"kind": kind, "params": params, "target": TARGETS[kind][index % 3]}


def _inputs(case):
    k, p, t = case["kind"], case["params"], case["target"]
    if k not in TARGETS or type(p) is not dict or set(p) != (_BASE if k == "parallel_resonance" else _BASE | {"omega_rad_s"}):
        raise ValueError("HOLD: incomplete or unsupported AC conditions")
    if t not in (TARGETS[k] if k == "parallel_resonance" else ORDINARY):
        raise ValueError("HOLD: unsupported AC target")
    def fraction(x):
        if type(x) is int and 0 < x <= 10**18:
            return sp.Integer(x)
        if type(x) is str and re.fullmatch(r"[1-9][0-9]{0,17}(?:/[1-9][0-9]{0,17})?", x):
            return sp.Rational(x)
        raise ValueError("HOLD: expected positive exact SI scalar")
    return k, t, {key: fraction(val) for key, val in p.items()}


def _pretty(x):
    return str(sp.simplify(x)).replace("sqrt", "√").replace("pi", "π").replace("I", "j").replace("*", "·")


def _measure(z, v, target):
    """Project an assumed impedance into a measurement (used by mutations)."""
    if target == "z_ohm":
        return sp.expand_complex(z).simplify()
    y = 1/z
    if target == "i_rms_a":
        return sp.simplify(v*abs(y))
    s = sp.expand_complex(v*v*sp.conjugate(y))
    return sp.simplify({"p_w": sp.re(s), "q_var": sp.im(s),
                        "pf": sp.re(s)/abs(s)}[target])


def _references(k, p):
    r, l, c, v, w = (p[x] for x in ("r_ohm", "l_h", "c_f", "v_rms", "omega_rad_s"))
    if k in tc.TYPES:
        a = tc.solve_reference(tc.ACCase(k, r, l, c, w, v))
        return {t: (abs(a.i_rms_a) if t == "i_rms_a" else getattr(a, t)) for t in ORDINARY}
    # (R−jXc) branch admittance (R+jXc)/(R²+Xc²); independent inductor
    # branch current −jV/XL. Preserve dimensions before conversion to SymPy.
    Q = tc._si().Quantity
    def qty(n, u):
        return Q(Fraction(int(n.p), int(n.q)), u)
    vv, rr = qty(v, "volt"), qty(r, "ohm")
    ww = qty(w, "radian/second")
    xl = (ww*qty(l, "henry")).to("ohm")
    xc = (1/(ww*qty(c, "farad"))).to("ohm")
    a2 = rr**2 + xc**2
    def val(a, u):
        return sp.Rational(a.to(u).magnitude)
    ir, ii = val(vv*rr/a2, "ampere"), val(vv*xc/a2 - vv/xl, "ampere")
    real = val(vv**2*rr/a2, "watt")
    reactive = val(vv**2/xl-vv**2*xc/a2, "volt*ampere")
    ii_complex = ir + sp.I*ii
    return {"z_ohm": sp.expand_complex(v/ii_complex).simplify(),
            "i_rms_a": abs(ii_complex), "p_w": real, "q_var": reactive,
            "pf": sp.simplify(real/sp.sqrt(real**2+reactive**2))}


def _dedup(right, items):
    """Skip physically equivalent misconception paths before selecting options.

    Presentation precision / independent, post-render uniqueness still have
    to be checked by the bank gate.
    """
    out = []
    seen = {sp.expand_complex(right).simplify()}
    for name, value in items:
        value = sp.expand_complex(value).simplify()
        if not value.is_finite or value in seen:
            continue
        seen.add(value)
        out.append((name, value))
    if len(out) < 4:
        raise ValueError("HOLD: fewer than four distinct AC misconceptions")
    return out


def _resonance_author(p, t):
    r, l, c, v = (p[x] for x in ("r_ohm", "l_h", "c_f", "v_rms"))
    Q = tc._si().Quantity
    (Q(Fraction(l), "henry")*Q(Fraction(c), "farad")).to("second**2")
    (Q(Fraction(v), "volt")/Q(Fraction(r), "ohm")).to("ampere")
    w0 = 1/sp.sqrt(l*c)
    f0, x = w0/(2*sp.pi), w0*l
    answer = {"f0_hz": f0, "z_ohm": r, "i_rms_a": v/r}[t]
    wrong_impedances = [
        ("共振を枝単体のリアクタンスと取り違えた", x),
        ("抵抗とコイルを直列とみなした", sp.sqrt(r*r+x*x)),
        ("L枝・C枝の逆向き電流を同相として合計した", 1/(1/r+2/x)),
        ("抵抗枝と片方のリアクタンス枝だけを並列合成した", 1/sp.sqrt(1/r**2+1/x**2)),
        ("三つの枝のインピーダンスの大きさを直列加算した", r+2*x),
    ]
    if t == "f0_hz":
        wrong = [("角周波数のままHzとした", w0),
                 ("半周期を一周期とした", 2*f0),
                 ("RCの折点周波数と取り違えた", 1/(2*sp.pi*r*c)),
                 ("RLの折点周波数と取り違えた", r/(2*sp.pi*l)),
                 ("周波数変換の2πを二重に適用した", f0/(2*sp.pi))]
    elif t == "z_ohm":
        wrong = wrong_impedances + [("直列LC共振の零インピーダンスと混同した", sp.S.Zero)]
    else:
        wrong = [(name, v/z) for name, z in wrong_impedances] + [
            ("波高値を実効値として答えた", sp.sqrt(2)*v/r)]
    steps = [f"各枝の電圧は等しい。入力アドミタンスは Y=1/R+j(ωC−1/(ωL))。共振では虚部が零になる。",
             f"ω₀²=1/(LC) に L={format_given(l,'H')}、C={format_given(c,'F')} を入れると ω₀ は約 {float(w0):.4g} rad/s。周波数は f₀=ω₀/(2π)。",
             {"f0_hz":f"したがって f₀ は約 {format_choice(f0,'f0_hz')}。並列の抵抗はサセプタンスに寄与しない。",
              "z_ohm":f"L枝・C枝の電流は相殺するので Y=1/R。端子から見た Z=R={_pretty(r)} Ω。",
              "i_rms_a":f"内部のLC枝には電流が流れても、その合計は零。電源電流の実効値は V/R={_pretty(v)}/{_pretty(r)}={_pretty(v/r)} A。"}[t]]
    return sp.simplify(answer), _dedup(answer, wrong), steps


def author(case):
    k, t, p = _inputs(case)
    if k == "parallel_resonance":
        return _resonance_author(p, t)
    r, l, c, v, w = (p[x] for x in ("r_ohm", "l_h", "c_f", "v_rms", "omega_rad_s"))
    xl, xc, j = w*l, 1/(w*c), sp.I
    refs = _references(k, p)
    right, z = refs[t], refs["z_ohm"]
    # A branch sign error genuinely changes the observable only for some
    # targets. Equivalences are removed; no random offsets are used as padding.
    assumed = [
        ("複素分数の有理化で虚部の符号を反転した", sp.conjugate(z)),
        ("並列枝をすべて直列に接続したとして計算した", r+j*(xl-xc)),
        ("L枝を無視して抵抗と容量だけを直列として扱った", r-j*xc),
        ("C枝を無視して抵抗と誘導だけを直列として扱った", r+j*xl),
        ("リアクタンスの相殺を無視し、電圧降下を絶対値で加えた", r+j*(xl+xc)),
        ("三素子のアドミタンスをすべて同相で加算した", 1/(1/r+1/xl+1/xc)),
    ]
    if k == "series_rl_parallel_c":
        assumed.insert(1, ("コンデンサも誘導性リアクタンスの向きに置いた", 1/(1/(r+j*xl)+1/(j*xc))))
    elif k == "series_rc_parallel_l":
        assumed.insert(1, ("インダクタも容量性リアクタンスの向きに置いた", 1/(1/(r-j*xc)+1/(-j*xl))))
    else:
        assumed.insert(1, ("L・Cのリアクティブな枝電流を同じ向きに加えた", 1/(1/r+j*(1/xc+1/xl))))
    wrong = [(label, _measure(zz, v, t)) for label, zz in assumed]
    if t == "z_ohm":
        wrong += [("並列で求めたアドミタンスの数値をΩとして答えた", 1/z),
                  ("位相情報を捨ててインピーダンスの絶対値を答えた", abs(z))]
    elif t == "i_rms_a":
        wrong += [("電流の波高値を実効値として答えた", sp.sqrt(2)*right),
                  ("電源電流の同相分だけを答えた", refs["p_w"]/v)]
    elif t == "p_w":
        wrong += [("有効電力ではなく皮相電力を答えた", v*refs["i_rms_a"]),
                  ("電圧・電流を両方波高値へ直し、その積を使用した", 2*right),
                  ("全電流が抵抗を流れるとみなして I²R を使った", refs["i_rms_a"]**2*r)]
    elif t == "q_var":
        wrong += [("無効電力の代わりに皮相電力を答えた", v*refs["i_rms_a"]),
                  ("実効値の代わりに波高値同士の積を使った", 2*right)]
    else:
        wrong += [("力率を同相成分ではなく直交成分の比とした", abs(refs["q_var"])/(v*refs["i_rms_a"])),
                  ("位相の余弦ではなく余弦の二乗を使った", right**2)]
    y = sp.expand_complex(1/z)
    admittance = {"parallel_rlc":"Y=1/R+j(1/XC−1/XL)",
                  "series_rl_parallel_c":"Y=(R−jXL)/(R²+XL²)+j/XC",
                  "series_rc_parallel_l":"Y=(R+jXC)/(R²+XC²)−j/XL"}[k]
    def milli_admittance(z):
        g,b=(v*1000 for v in z.as_real_imag())
        def a(x): return format(float(x),".4g")
        return f"({a(g)} {'−' if b<0 else '+'} j{a(abs(b))}) mS"
    steps = [f"コイルは +jXL、コンデンサは −jXC。XL＝ωL＝{number(xl)} Ω、XC＝1/(ωC)＝{number(xc)} Ω。",
             f"並列の枝はアドミタンスで足す。{admittance}。Y は約 {milli_admittance(y)}。以下は丸め前の値を使う。",
             {"z_ohm":"Y＝G+jB の逆数は分母の共役を使い、Z＝(G−jB)/(G²+B²)。",
              "i_rms_a":"電流は I＝VY。実効値は V√(G²+B²)。V と mS を掛ければ mA になる。",
              "p_w":"複素電力 S＝VI* の実部は P＝V²G。V² と mS の積は mW。",
              "q_var":"Q＝−V²B。V² と mS の積は mvar。正は誘導性、負は容量性。",
              "pf":"力率は P/(V|I|)＝G/√(G²+B²)。G と B は同じ単位で入れる。"}[t]
             +f" 有効数字3桁で {format_choice(right,t)}。"]
    return sp.simplify(right), _dedup(right, wrong), steps


@lru_cache(maxsize=1)
def _rc_l_netlist():
    from lcapy import Circuit
    from sympy.physics.units import ohm
    expr = Circuit("R1 1 2\nC1 2 0\nL1 1 0").impedance(1, 0)
    if expr.units != ohm:
        raise ValueError("HOLD: port impedance lost its unit")
    zz = expr.sympy
    symbols = {x.name: x for x in zz.free_symbols}
    if symbols.keys() != {"R1", "C1", "L1", "s"}:
        raise ValueError("HOLD: unexpected port symbols")
    return zz, symbols


def verify(case):
    k, t, p = _inputs(case)
    r,l,c,v = (p[x] for x in ("r_ohm","l_h","c_f","v_rms"))
    if k in tc.TYPES:
        a = tc.solve_netlist(tc.ACCase(k,r,l,c,p["omega_rad_s"],v))
        return sp.simplify(abs(a.i_rms_a) if t == "i_rms_a" else getattr(a, t))
    expr, sy = _rc_l_netlist() if k == "series_rc_parallel_l" else tc._netlist_z("parallel_rlc")
    z_s = expr.subs({sy["R1"]:r, sy["L1"]:l, sy["C1"]:c})
    if k == "parallel_resonance":
        omega = sp.Dummy("om", positive=True)
        y_omega = 1/z_s.subs(sy["s"], sp.I*omega)
        freq = sp.solve(sp.im(sp.expand_complex(y_omega)), omega)
        roots = [ww for ww in freq if ww.is_positive is True]
        if len(roots) != 1:
            raise ValueError("HOLD: resonance did not have one positive root")
        w = roots[0]
        if t == "f0_hz":
            return sp.simplify(w/(2*sp.pi))
    else:
        w = p["omega_rad_s"]
    z = sp.expand_complex(z_s.subs(sy["s"],sp.I*w)).simplify()
    # Same final SI quantity definitions as the existing network verifier;
    # no author equation or author solution used in this path.
    out = tc._from_z(v,z)
    return sp.simplify(abs(out.i_rms_a) if t == "i_rms_a" else getattr(out,t))
