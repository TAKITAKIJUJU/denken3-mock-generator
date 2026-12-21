"""Owner-only prospective Theory B models. No catalog, public questions or keys.

All inputs are numerical values parsed from learner-visible axes/table. Domains
are deliberately bounded to ideal, nonsaturating and nonthreshold cases. No
learned item difficulty or live-course registration is implied.
"""
from fractions import Fraction as F
from itertools import combinations



MODELS = {
    "integrating_converter_return": ("electronics", "C", ("ramp_excursion", "return_clock_count"), "C2/C2"),
    "bipolar_waveform_thermal_design": ("ac", "C", ("effective_current", "thermal_resistance_limit"), "C2/C2"),
    "regenerative_threshold_trace": ("electronics", "M", ("threshold_span", "stable_output_sequence"), "C2/K2"),
}


def checked_model(kind, vals):
    """Independent derivation; position/order of quantities follows figure legend.

    Inputs: (ms,V,kOhm,nF,reverse-V,kHz); (ms,ms,A,A,W);
    or (positive rail V, feedback kOhm, ground kOhm, first/second input V).
    Output of regenerative model is the ordered pair of rail signs.
    """
    import sympy as sp
    if kind not in MODELS or len(vals) != (6 if kind=="integrating_converter_return" else 5):
        raise ValueError("HOLD: unknown model or missing figure reading")
    if any(type(x) not in (F,int) or abs(x)>10**6 for x in vals):
        raise ValueError("HOLD: bounded exact readings required")
    q=tuple(map(sp.Rational,vals))
    if kind=="integrating_converter_return":
        ms,v,r,c,ref,f=q
        if min(q)<=0: raise ValueError("HOLD: invalid ramp or clock")
        # Ideal summing node: i_C + i_R=0 in each switch position.
        # Compute the capacitor slopes from each switch position. The
        # excursion accumulated in the input interval must be removed
        # by the opposite slope before counting any clock intervals.
        conductance = 1 / (1000 * r)
        capacitance = c * sp.Rational(1, 10**9)
        input_slope = -v * conductance / capacitance
        reverse_slope = ref * conductance / capacitance
        excursion = -input_slope * ms / 1000
        n = (excursion / reverse_slope) * f * 1000
        if n.is_Integer is not True: raise ValueError("HOLD: partial clock interval")
        return excursion,n
    if kind=="bipolar_waveform_thermal_design":
        t1,period,i,j,watts=q
        if not 0<t1<period or not j<0<i or watts<=0: raise ValueError("HOLD: invalid waveform")
        # The squared signal is constant on each of two exact intervals.
        # Sum their rectangle areas and solve P = R * mean(i²) by division;
        # neither a generic piecewise integral nor symbolic solving is needed.
        areas = (t1 * i**2, (period - t1) * j**2)
        avg = sum(areas) / period
        return sp.sqrt(avg), watts / avg
    rail,rf,rg,u1,u2=q
    if min(q[:3])<=0: raise ValueError("HOLD: invalid comparator network")
    # Solve node currents at *both* possible output rails, then propagate
    # stable equilibria at each sample. Monotone interpolation is required.
    v=sp.symbols("v")
    thresholds={s:sp.solve((v-s*rail)/rf + v/rg,v)[0] for s in (1,-1)}
    state=1;states=[]
    for sample in (sp.S.Zero,u1,u2):
        if sample in thresholds.values(): raise ValueError("HOLD: equality at ideal threshold")
        stable=[s for s,node in thresholds.items() if s*(node-sample)>0]
        if state not in stable:
            if len(stable)!=1: raise ValueError("HOLD: cannot determine state")
            state=stable[0]
        states.append(state)
    return thresholds[1]-thresholds[-1],tuple(states[1:])


def pick_visible(rows, value, unit_target):
    """Unique canonical 3-digit answer, zero rounded or 2%-near collisions."""
    from .bank_engineering import format_choice, parse_choice, too_close
    if type(rows) is not list or len(rows)!=5 or any(type(r) is not dict or
            set(r)!={"id","text"} or type(r["id"]) is not str or type(r["text"]) is not str
            for r in rows) or {r["id"] for r in rows}!=set("12345"):
        raise ValueError("HOLD: malformed five choices")
    labels=[r["text"] for r in rows]
    if any(format_choice(parse_choice(x,unit_target),unit_target)!=x for x in labels) or any(
            too_close(a,b,unit_target) for a,b in combinations(labels,2)):
        raise ValueError("HOLD: noncanonical or crowded choices")
    hits=[r["id"] for r in rows if r["text"]==format_choice(value,unit_target)]
    if len(hits)!=1: raise ValueError("HOLD: no unique visible choice")
    return hits[0]


def rehearsal_code(group):
    """Extend workload only for these owner-side models and their actual part order."""
    from .workload_calibration import _code
    k=group["kind"]
    if k not in MODELS:
        return _code(group)
    dom,kind,targets,bands=MODELS[k]
    if (group.get("section")!="B" or group.get("domain")!=dom or
            len(group.get("parts",[]))!=2 or
            any(p.get("kind")!=k or p.get("domain")!=dom or p.get("points")!=5 or
                p.get("target")!=target for p,target in zip(group["parts"],targets))):
        raise ValueError("HOLD: mismatched experimental workload/target")
    return bands


def rehearsal_compare(doc):
    from .workload_calibration import _compare_with_code
    if doc.get("evidence",{}).get("scope") != "REHEARSAL_ONLY_14_A_1_B_REUSED_NOT_SECOND_FORM":
        raise ValueError("HOLD: not a local route-layout rehearsal")
    return _compare_with_code("theory",doc,rehearsal_code)
