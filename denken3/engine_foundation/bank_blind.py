"""Blind, display-only solver for the explicitly supported synthetic circuits.

No answer index, seed, distractor metadata, explanations or author netlist enter
this interface. The solver reconstructs a linear circuit from the *printed*
topology and SI givens. Unknown prose/markup fails closed rather than guessing.
"""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
import re

import sympy as s

from .bank_display import choice_text, render_stem


_SPEC = {
    "opamp_inv": ("vin rin rf rail", "gain vout iin"),
    "opamp_noninv": ("vin rin rf rail", "gain vout iin"),
    "npn_fixed": ("vcc vbe rb rc beta", "ib ic vce"),
    "npn_divider": ("vcc vbe r1 r2 rc re beta", "ib ic vce"),
    "zener": ("vs vz rs rl pmax", "iz il is pz"),
    "parallel_rlc": ("r_ohm l_h c_f v_rms omega_rad_s", "z_ohm i_rms_a p_w q_var pf"),
    "series_rl_parallel_c": ("r_ohm l_h c_f v_rms omega_rad_s", "z_ohm i_rms_a p_w q_var pf"),
    "series_rc_parallel_l": ("r_ohm l_h c_f v_rms omega_rad_s", "z_ohm i_rms_a p_w q_var pf"),
    "parallel_resonance": ("r_ohm l_h c_f v_rms", "f0_hz z_ohm i_rms_a p_w q_var pf"),
}
_UNIT = {
    **dict.fromkeys("vin rail vcc vbe vs vz".split(), "V"),
    **dict.fromkeys("rin rf rb rc r1 r2 re rs rl r_ohm".split(), "Ω"),
    "beta": "1", "pmax": "W", "l_h": "H", "c_f": "F",
    "omega_rad_s": "rad/s", "v_rms": "V",
}
_TARGET_UNIT = {
    **dict.fromkeys("iin ib ic iz il is i_rms_a".split(), "A"),
    "gain": "1", "vout": "V", "vce": "V", "pz": "W", "z_ohm": "Ω",
    "p_w": "W", "q_var": "var", "pf": "1", "f0_hz": "Hz",
}
_GIVEN_NUM = r"-?(?:0|[1-9]\d*)(?:\.\d+|/[1-9]\d*)?"
_CHOICE_NUM = r"-?(?:0|[1-9]\d*)(?:\.\d+)?"
_BLIND_KEYS = {"kind", "params", "target", "stem", "choices"}


def _hold(cause):
    raise ValueError(f"BLIND_HOLD:{cause}")


def _projection(public):
    if type(public) is not dict or set(public) != _BLIND_KEYS:
        _hold("blind_contract")
    stem = public["stem"]
    if not isinstance(stem, str) or not 1 <= len(stem) <= 4096:
        _hold("stem")
    # The typed metadata is a consistency assertion only; all numerical inputs
    # are parsed from the rendered text after the comparison.
    parts = stem.rsplit("\n", 3)
    if (len(parts) != 4 or not parts[1].startswith("回路型: ")
            or not parts[2].startswith("問い: ") or not parts[3].startswith("条件: ")):
        _hold("display_structure")
    kind = parts[1].removeprefix("回路型: ")
    match = re.fullmatch(r"問い: ([a-z_0-9]+) \[([^\]]+)\]", parts[2])
    if kind not in _SPEC or not match:
        _hold("display_scope")
    target, unit = match.groups()
    keys, targets = _SPEC[kind]
    if (target not in targets.split() or unit != _TARGET_UNIT[target]
            or kind != public["kind"] or target != public["target"]):
        _hold("target_mismatch")
    visible = {}
    for entry in parts[3].removeprefix("条件: ").split("; "):
        m = re.fullmatch(rf"([a-z0-9_]+)=({_GIVEN_NUM}) \[([^\]]+)\]", entry)
        if not m:
            _hold("bad_given")
        key, n, unit = m.groups()
        if key in visible or len(n) > 60 or unit != _UNIT.get(key):
            _hold("given_unit_or_duplicate")
        visible[key] = n
    metadata = public["params"]
    if (set(visible) != set(keys.split()) or type(metadata) is not dict
            or any(type(v) not in (int, str) for v in metadata.values())
            or visible != {k: str(v) for k,v in metadata.items()}):
        _hold("given_mismatch")
    case = {"kind": kind, "target": target, "params": visible}
    if render_stem(case) != stem:
        _hold("unrecognized_or_conflicting_prose")
    ratios = {k: Fraction(v) for k, v in visible.items()}
    values = {k: s.Rational(v.numerator, v.denominator) for k, v in ratios.items()}
    if any(v <= 0 for k, v in values.items() if k != "vin"):
        _hold("nonpositive_parameter")
    return kind, target, values


def _linear(constraints, unknowns):
    """Exact simultaneous equations, with singular or non-unique cases held."""
    solutions = list(s.linsolve(constraints, unknowns))
    if len(solutions) != 1 or any(x.free_symbols for x in solutions[0]):
        _hold("underdetermined_or_inconsistent")
    return tuple(solutions[0])


def _dc(kind, target, p):
    if kind.startswith("opamp_"):
        vi, vminus, vo, iin, irf = s.symbols("vi vminus vo iin irf", real=True)
        # Solve the *simultaneous* node and feedback constraints; no gain formula.
        if kind == "opamp_inv":
            eqs = [vi-p["vin"], vminus,
                   vi-vminus-iin*p["rin"], vminus-vo-irf*p["rf"], iin-irf]
        else:
            eqs = [vi-p["vin"], vminus-vi, iin, vminus-vo-irf*p["rf"],
                   -vminus/p["rin"]-irf]
        vi, _, vo, iin, _ = _linear(eqs, (vi,vminus,vo,iin,irf))
        if abs(vo) >= p["rail"]:
            _hold("opamp_not_linear")
        if target == "gain" and vi == 0:
            _hold("unspecified_gain_ratio_at_zero")
        return {"gain": vo/vi if vi != 0 else None, "vout": vo, "iin": iin}[target]
    if kind.startswith("npn_"):
        b, c, e, ib, ic, ie = s.symbols("b c e ib ic ie", real=True)
        supply = p["vcc"]
        bias = ([(supply-b)/p["rb"]-ib, e] if kind == "npn_fixed"
                else [(supply-b)/p["r1"]-b/p["r2"]-ib, e-p["re"]*ie])
        eqs = [b-e-p["vbe"], supply-c-p["rc"]*ic, ie-ic-ib, ic-p["beta"]*ib, *bias]
        b,c,e,ib,ic,_ = _linear(eqs,(b,c,e,ib,ic,ie))
        if not (ib > 0 and ic > 0 and c > b and b > e):
            _hold("npn_not_forward_active")
        return {"ib":ib,"ic":ic,"vce":c-e}[target]
    voltage, source_i, load_i, regulation_i = s.symbols("v is_ il iz", real=True)
    eqs = [p["vs"]-voltage-p["rs"]*source_i, voltage-p["rl"]*load_i,
           voltage-p["vz"], source_i-load_i-regulation_i]
    v, si, li, zi = _linear(eqs, (voltage, source_i, load_i, regulation_i))
    if not (zi > 0 and v*zi < p["pmax"]):
        _hold("zener_not_regulating_or_overpower")
    return {"iz":zi,"il":li,"is":si,"pz":v*zi}[target]


def _ac(kind, target, p):
    # Independently assemble real instantaneous sine/cosine coefficients of the
    # constitutive equations v=Ri, v=L di/dt, i=C dv/dt and KCL at each node.
    # No complex admittance/reduction formulas or network solver from the author.
    r,l,c,v = (p[k] for k in ("r_ohm","l_h","c_f","v_rms"))
    if kind == "parallel_resonance":
        # In three parallel branches the L and C quadrature currents must cancel.
        w = s.sqrt(1/(l*c))
        if target == "f0_hz":
            return w/(2*s.pi)
    else:
        w = p["omega_rad_s"]
    vr, vi = s.symbols("vx vy", real=True)
    ir, ii, lr, li, cr, ci = s.symbols("ir ii lr li cr ci", real=True)
    zero = s.Integer(0)
    node = {0:(zero,zero), 1:(v,zero), 2:(vr,vi)}
    if kind == "series_rl_parallel_c":
        wires = [(1,2),(2,0),(1,0)]
    elif kind == "series_rc_parallel_l":
        wires = [(1,2),(1,0),(2,0)]
    else:
        wires = [(1,0)]*3
    currents = [(ir,ii),(lr,li),(cr,ci)]
    drops = [(node[a][0]-node[b][0],node[a][1]-node[b][1]) for a,b in wires]
    (rr,ri), (ll,lj), (cc,cj) = drops
    eqs = [rr-r*ir, ri-r*ii, ll+w*l*li, lj-w*l*lr,
           cr+w*c*cj, ci-w*c*cc]
    unknowns = [ir,ii,lr,li,cr,ci]
    if any(2 in branch for branch in wires):
        for part in (0,1):
            eqs.append(sum((int(a==2)-int(b==2))*i[part] for (a,b),i in zip(wires,currents)))
        unknowns.extend((vr,vi))
    mapping = dict(zip(unknowns,_linear(eqs,unknowns)))
    x,y = [sum(i[part] for (a,_),i in zip(wires,currents) if a==1).subs(mapping)
           for part in (0,1)]
    rms = s.sqrt(x*x+y*y)
    if rms == 0:
        _hold("no_source_current")
    # Real and reactive powers from the passive elements' separate energies.
    watts = r*(ir**2+ii**2)
    var = w*l*(lr**2+li**2)-w*c*(cc**2+cj**2)
    return s.simplify({"i_rms_a": rms, "z_ohm": v/(x+s.I*y), "p_w": watts,
                       "q_var": var, "pf": watts/(v*rms)}[target].subs(mapping))


def _number(text):
    if not isinstance(text,str) or len(text)>160:
        _hold("choice_number")
    m = re.fullmatch(rf"({_CHOICE_NUM})(?:([+-])((?:0|[1-9]\d*)(?:\.\d+)?)j)?",text)
    if not m:
        _hold("choice_number")
    real,sign,im = m.groups()
    out = Decimal(real), Decimal((sign or "")+(im or "0"))
    for component in out:
        # Only inspect text digits: Decimal.normalize() is context dependent.
        digits = "".join(map(str, component.as_tuple().digits)).rstrip("0")
        if len(digits) > 6:
            _hold("choice_precision")
    return out


def solve_blind(problem) -> str:
    """Return a unique displayed option ID or raise ValueError (automatic HOLD)."""
    kind,target,values = _projection(problem)
    choices = problem["choices"]
    if not isinstance(choices,list) or len(choices)!=5:
        _hold("five_choices_required")
    parsed = {}
    numbers = set()
    for ch in choices:
        if (type(ch) is not dict or set(ch)!={"id","text"} or
                not isinstance(ch["id"],str) or not ch["id"] or ch["id"] in parsed):
            _hold("choice_contract")
        numeric = _number(ch["text"])
        if numeric in numbers:
            _hold("display_equivalent_choices")
        numbers.add(numeric)
        parsed[ch["id"]] = numeric
    value = (_ac if kind in {"parallel_rlc","series_rl_parallel_c","series_rc_parallel_l","parallel_resonance"} else _dc)(kind,target,values)
    # The shared codec only handles publication precision; it does not solve or
    # select an answer. Match *after* display rounding and demand a single hit.
    correct = _number(choice_text(value))
    hits = [cid for cid,n in parsed.items() if n==correct]
    if len(hits)!=1:
        _hold("no_unique_displayed_choice")
    return hits[0]


def solve_learner_blind(problem) -> str:
    """Independently solve the *visible* Japanese stem and five option labels.

    The interface intentionally has no place for OCR/debug conditions, an
    answer, a netlist, a solution, or a generator family ID. Independent
    simultaneous equations below are shared only with the historical blind
    solver, not the author. The codec specifies how the exam rounds an answer.
    """
    from .bank_learner import read_learner
    from .bank_engineering import format_choice, parse_choice, too_close

    if type(problem) is not dict or set(problem) != {"stem", "choices"}:
        _hold("learner_contract")
    stem = problem["stem"]
    if type(stem) is not str or not 1 <= len(stem) <= 4096:
        _hold("stem")
    try:
        case = read_learner(stem)
    except (ArithmeticError, TypeError, ValueError, KeyError):
        _hold("unrecognized_or_incomplete_stem")
    kind, target, raw = (case[k] for k in ("kind", "target", "params"))
    if kind not in _SPEC:
        _hold("unsupported_topology")
    keys, targets = _SPEC[kind]
    if target not in targets.split() or set(raw) != set(keys.split()):
        _hold("missing_or_unsupported_visible_condition")
    # Use exact, bounded decimal/rational literals; never evaluate prose/code.
    values = {}
    for k, v in raw.items():
        if type(v) is not str or len(v) > 60 or not re.fullmatch(_GIVEN_NUM, v, re.ASCII):
            _hold("invalid_visible_number")
        n = Fraction(v)
        if k != "vin" and n <= 0:
            _hold("nonpositive_parameter")
        values[k] = s.Rational(n.numerator, n.denominator)

    choices = problem["choices"]
    if type(choices) is not list or len(choices) != 5:
        _hold("five_choices_required")
    presented = {}
    for row in choices:
        if type(row) is not dict or set(row) != {"id", "text"}:
            _hold("choice_contract")
        key, label = row["id"], row["text"]
        if (type(key) is not str or not 1 <= len(key) <= 80 or key in presented
                or type(label) is not str or not 1 <= len(label) <= 160):
            _hold("choice_contract")
        try:
            number = parse_choice(label, target)
            # The student-facing answer must be in the same stated exam format;
            # reject noncanonical units, superseded precision or hidden text.
            if format_choice(number, target) != label:
                _hold("noncanonical_display")
            if any(too_close(label, previous, target) for previous, _ in presented.values()):
                _hold("equivalent_or_too_close")
        except (ValueError, TypeError, ArithmeticError) as exc:
            if str(exc).startswith("BLIND_HOLD:"):
                raise
            _hold("invalid_displayed_quantity")
        presented[key] = (label, number)

    method = _ac if kind in {"parallel_rlc", "series_rl_parallel_c",
                             "series_rc_parallel_l", "parallel_resonance"} else _dc
    exact = method(kind, target, values)
    try:
        rounded = parse_choice(format_choice(exact, target), target)
    except (ValueError, TypeError, ArithmeticError):
        _hold("uncertified_answer_rounding")
    hits = [key for key, (_, n) in presented.items() if n == rounded]
    if len(hits) != 1:
        _hold("no_unique_displayed_choice")
    return hits[0]
