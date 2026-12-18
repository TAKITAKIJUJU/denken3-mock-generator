"""Local, descriptive written-exam workload gate. This never grants approval."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from .theory_judgment import WORK_CODES as THEORY_WORK_CODES
from .law_judgment import WORK_CODES as LAW_WORK_CODES
from .power_judgment import KINDS as POWER_JUDGMENTS

POLICY = "https://www.shiken.or.jp/ecee-overview/news/upload/R08denkenpolicy.pdf"
# Metadata only: K = decisions about concepts/standards/qualitative behaviour;
# C = a numerical result or derived mathematical expression is required.
# Digits are expert-coded operation bands, not item statistics. Each space is
# a major; slash separates the parts of a B major; see the coding guide.
# Spring 2026 is FY2025 lower term; August is FY2026 upper term.
REFERENCES = {
    "theory": {
        "20260322": ("c83e7c7350d98b65f5d8da0b93e4a2581a19dd250be320fb7fc492c9b34a29c1",
           "C2 C2 C1 C3 C2 C2 C2 C3 C2 K2 K2 C2 K1 C2 C3/C2 C2/C2 C3/C3 K3/K3"),
        "20260830": ("41a80077e524f47b70625d6a51c2203e2075863d4667d96fbb60fdb937d90cec",
           "C2 C3 K2 C2 C3 C2 C2 C3 K2 K2 K2 K2 C2 C3 C2/C3 C2/K2 C3/C3 C3/C3"),
    },
    "power": {
        "20260322": ("9733341a0f293f068c9a665d5a9a90f1aabf3a2db5d79cd530643cdea241f7b7",
           "K2 C1 K2 K1 K2 K2 K2 K2 K2 K2 K2 C2 C3 K2 C2/C3 C3/C3 C2/C3"),
        "20260830": ("bc587eb3b837fd4cadccf54b2d35caf9056a0b3084848efc95a6679c2b25a9cb",
           "K2 C3 K2 K2 K2 K2 K2 K2 K2 K2 K2 C2 C3 K2 C3/C3 C2/C3 C2/C3"),
    },
    "law": {
        "20260322": ("945e325f0fe221645f898efebe0dbcac32e1605a962a6850493895a67df0885e",
           "K2 K2 K2 K2 C3 K2 K3 K2 K2 K2 C3/K2 C2/C3 C2/C3"),
        "20260830": ("bf719af6d3663ede7df107b86c8a68c63fdffdde7d7381c1ab3a76479cbb3776",
           "K2 K2 K2 K2 K2 K2 K2 K2 K2 K2 C2/C3 C3/C2 C3/K3"),
    },
}
FRAMES = {"theory": (14, 90, "01"), "power": (14, 90, "02"), "law": (10, 65, "04")}

def reference_a_knowledge_floor(subject):
    a = FRAMES[subject][0]
    return min(sum(q.startswith("K") for q in row.split()[:a]) for _, row in REFERENCES[subject].values())

# Reviewed synthetic family targets. Values describe learner operations, NOT the
# number of lines in a generated explanation or the size of a solver trace.
A_CODES = {
    **THEORY_WORK_CODES,
    **{k: code for k, (_,code) in POWER_JUDGMENTS.items()},
    **LAW_WORK_CODES,
    "cap_share_voltage":"C2","cap_series_voltage":"C2","motional_emf":"C1",
    "star_line_current":"C2","flux_ramp_emf":"C1","voltmeter_multiplier":"C2",
    "ammeter_shunt":"C2","loaded_divider":"C2","match_power":"C2","delta_active_power":"C2",
    "cap_dielectric_voltage":"C2","cap_series_parallel_v":"C2","cap_charge_current_ramp":"C2",
    "solenoid_inductance":"C2","series_aiding_inductance":"C2","magnetic_circuit_current":"C2",
    "millman_node_voltage":"C2","bridge_input_res":"C2","rc_transient_v":"C2",
    "star_rl_active_power":"C2","delta_rl_line_current":"C2","star_reactive_power":"C2",
    "bridge_balance_rx":"C2","two_wattmeter_pf":"C2","voltmeter_true_res":"C2",
    "coulomb_equilibrium_dist":"C2","plate_cap_voltage_pull":"C2",
    "parallel_wires_current":"C2","mutual_inductance_emf":"C2",
    "thevenin_load_current":"C2","rl_transient_current":"C2",
    "delta_rl_active_power":"C2","star_apparent_power":"C2",
    "ammeter_true_res":"C2","ac_bridge_inductance":"C2",
    "pw_water_net":"C2","pw_hydro_pump":"C2","pw_hydro_cf":"C1","pw_steam_input":"C2",
    "pw_cycle":"C2","pw_sub_copper":"C2","pw_sub_ct":"C1","pw_sub_parallel":"C2",
    "pw_sub_tap":"C1","pw_line_loss":"C1","pw_dist_dc":"C2","pw_dist_demand":"C1",
    "pw_qbank":"C2","pw_relay_ratio":"C2","pw_dist_bal":"C1","pw_dist_daily":"C2",
    "pw_dist_current":"C1","pw_sub_eff_max":"C3","pw_line_drop_pf":"C3","pw_short_circuit_mva":"C3","facility_b_ground":"C2","facility_dielectric":"C2",
    "facility_demand":"C1","facility_diversity":"C2","facility_load":"C1","facility_meter":"C2",
    "facility_bank_voltage":"C2","facility_sag":"C1","facility_capacity":"C2",
    "facility_peak_shift":"C3","facility_bank_size":"C2",
    "voltage_boundary_pair":"K2","ungrounded_insulation_minimum":"K2","maintain_duty":"K1",
    "rules_deadline":"K1","chief_direction":"K1","split_phase_loss":"K2",
    "shunt_upstream_current":"K2","bucket_turbine":"K1","movable_runner":"K1",
}
TARGETS = {
    "opamp_inv":{"gain":"C1","vout":"C2","iin":"C1"},
    "opamp_noninv":{"gain":"C1","vout":"C2","iin":"K1"},
    "npn_fixed":{"ib":"C2","ic":"C2","vce":"C3"},
    "npn_divider":{"ib":"C3","ic":"C3","vce":"C3"},
    "zener":{"iz":"C3","il":"C1","is":"C2","pz":"C3"},
    "parallel_rlc":{"z_ohm":"C3","i_rms_a":"C3","p_w":"C1","pf":"C3","q_var":"C2"},
    "series_rl_parallel_c":{"z_ohm":"C3","i_rms_a":"C3","p_w":"C3","q_var":"C3","pf":"C3"},
    "series_rc_parallel_l":{"z_ohm":"C3","i_rms_a":"C3","p_w":"C3","q_var":"C3","pf":"C3"},
    "parallel_resonance":{"f0_hz":"C1","z_ohm":"K1","i_rms_a":"C2"},
}
B_CODES = {
    "shunt_regulator_load_transition":"C3/K2",
    "opamp_inv":"C1/C1","opamp_noninv":"C1/C1","npn_fixed":"C2/C2","npn_divider":"C3/C2",
    "parallel_rlc":"C3/C1","series_rl_parallel_c":"C3/C1","series_rc_parallel_l":"C3/C1",
    "pw_turbine_pair":"C2/C1","pw_heat_pair":"C2/C1","pw_feeder_pair":"C3/C2",
    "facility_coincidence":"C2/C1","facility_transformer":"C1/C2","facility_compensation":"C1/C2",
    "facility_distribution":"C2/C2",
}

def _expected_targets(kind, section):
    # Refuse a changed learner question masquerading as the reviewed task.
    if kind in THEORY_WORK_CODES or kind in LAW_WORK_CODES or kind in POWER_JUDGMENTS: return (kind,)
    if kind.startswith("pw_"):
        from .power_blueprints import F
        frame = F.get(kind[3:])
        if kind=="pw_turbine_pair": return ("generator_terminal_p","net_export_p")
        if kind=="pw_heat_pair": return ("steam_shaft_p","generator_terminal_p")
        return tuple(row[0] for row in frame.prompts) if frame else ()
    if kind.startswith("facility_"):
        name = kind[9:]
        return (name+"_0",) if section=="A" else (name+"_0", name+"_1")
    if kind in {"voltage_boundary_pair","ungrounded_insulation_minimum","maintain_duty",
                "rules_deadline","chief_direction","split_phase_loss","shunt_upstream_current",
                "bucket_turbine","movable_runner"}:
        return (kind,)
    if section=="B":
        if kind=="shunt_regulator_load_transition": return ("additional_load_limit","regulation_after_load")
        if kind.startswith("opamp"): return ("gain","vout")
        if kind.startswith("npn"): return ("ib","vce")
        if kind in B_CODES: return ("z_ohm","i_rms_a")
    return {"cap_share_voltage":("vout",),"cap_series_voltage":("vout",),
            "motional_emf":("vout",),"star_line_current":("i_rms_a",),
            "flux_ramp_emf":("vout",),"voltmeter_multiplier":("z_ohm",),
            "ammeter_shunt":("z_ohm",),"loaded_divider":("vout",),
            "match_power":("p_w",),"delta_active_power":("p_w",),
            "cap_dielectric_voltage":("vout",),"cap_series_parallel_v":("vout",),
            "cap_charge_current_ramp":("i_rms_a",),"solenoid_inductance":("inductance_h",),
            "series_aiding_inductance":("inductance_h",),"magnetic_circuit_current":("i_rms_a",),
            "millman_node_voltage":("vout",),"bridge_input_res":("z_ohm",),
            "rc_transient_v":("vout",),"star_rl_active_power":("p_w",),
            "delta_rl_line_current":("i_rms_a",),"star_reactive_power":("q_var",),
            "bridge_balance_rx":("z_ohm",),"two_wattmeter_pf":("pf",),
            "voltmeter_true_res":("z_ohm",),
            "coulomb_equilibrium_dist":("length_m",),"plate_cap_voltage_pull":("vout",),
            "parallel_wires_current":("i_rms_a",),"mutual_inductance_emf":("vout",),
            "thevenin_load_current":("i_rms_a",),"rl_transient_current":("i_rms_a",),
            "delta_rl_active_power":("p_w",),"star_apparent_power":("s_va",),
            "ammeter_true_res":("z_ohm",),"ac_bridge_inductance":("inductance_h",)}.get(kind,())


def _fail(msg):
    raise ValueError("HOLD: " + msg)


def _code(g):
    k = g["kind"]
    if g["section"] == "B":
        code = B_CODES.get(k)
    elif k in TARGETS:
        code = TARGETS[k].get(g["parts"][0]["target"])
    else:
        code = A_CODES.get(k)
    if not code or len(code.split("/")) != len(g["parts"]):
        _fail("unreviewed family/target or incorrect part count")
    if (g["section"]=="B" or k not in TARGETS) and tuple(p.get("target") for p in g["parts"])!=_expected_targets(k,g["section"]):
        _fail("unreviewed part target/order")
    if any(p.get("kind") != k for p in g["parts"]):
        _fail("family mismatch")
    return code


def _profile(codes, a):
    if any(p not in {"K1","K2","K3","C1","C2","C3"} for g in codes for p in g.split("/")):
        _fail("unknown work code")
    if any(len(g.split("/")) != (1 if i < a else 2) for i,g in enumerate(codes)):
        _fail("wrong A/B annotation shape")
    xs = [p for g in codes for p in g.split("/")]
    bands = Counter(int(p[1]) for p in xs)
    # Reading/choice scan gets one common work unit per major; B(b) is
    # incremental, not a second reading of B(a)'s introduction.
    return {
        "majors":len(codes), "fields":len(xs),
        "A_qualitative":sum(g.startswith("K") for g in codes[:a]),
        "basic":bands[1],"standard":bands[2],"applied":bands[3],
        "numeric_fields":sum(p.startswith("C") for p in xs),
        "capped_numeric_stages":sum(int(p[1]) for p in xs if p.startswith("C")),
        "work_units":len(codes)+sum(int(p[1]) for p in xs),
    }


def _route(codes, subject, option=None):
    if subject == "theory" and len(codes) == 18 and option in (17,18):
        return codes[:16]+[codes[option-1]]
    if subject != "theory" and option is None and len(codes) == (17 if subject=="power" else 13):
        return codes
    _fail("elective or frame missing")


def workload_penalty_terms(model, groups, variables, subject, fields):
    """Prefer fewer surplus basic / missing applied fields with the same A mix.
    Never grant positive credit to unknown new templates. Synthetic assembly
    contract fixtures, whose solver checks are independent of content, have no
    workload objective; compare() still refuses to evaluate unknown items.
    """
    try:
        code_rows = [_code(row).split("/") for row in groups]
    except (KeyError, IndexError, ValueError):
        return 0
    a = FRAMES[subject][0]
    refs = [_profile(row.split(),a) for _,row in REFERENCES[subject].values()]
    basic = sum(v * sum(code.endswith("1") for code in codes) for codes,v in zip(code_rows,variables))
    applied = sum(v * sum(code.endswith("3") for code in codes) for codes,v in zip(code_rows,variables))
    above = model.new_int_var(0,fields,"basic_surplus")
    below = model.new_int_var(0,fields,"applied_shortfall")
    model.add_max_equality(above,[0,basic-max(r["basic"] for r in refs)])
    model.add_max_equality(below,[0,min(r["applied"] for r in refs)-applied])
    return above + below


def verify_reference_files(folder):
    pins = {}
    for subject, by_day in REFERENCES.items():
        for day,(digest,_) in by_day.items():
            name = day+"-q"+FRAMES[subject][2]+".pdf"
            data = (Path(folder)/name).read_bytes()
            if not data.startswith(b"%PDF-") or sha256(data).hexdigest()!=digest:
                _fail("official paper pin mismatch: "+name)
            pins[name]=digest
    return pins


def compare(subject, doc, *, legacy_17=False):
    """Compute selection-specific envelope; no result implies empirical calibration."""
    return _compare_with_code(subject, doc, _code, legacy_17=legacy_17)


def _compare_with_code(subject, doc, code_for, *, legacy_17=False):
    """Common reference envelopes; supplying a new code never changes defaults."""
    if subject not in FRAMES or doc.get("subject",subject)!=subject or doc.get("mode")!="original":
        _fail("wrong subject or mode")
    items = doc["items"]
    a,minutes,_ = FRAMES[subject]
    if doc.get("duration_minutes")!=minutes or doc.get("max_points")!=100:
        _fail("time or score mismatch")
    legacy = legacy_17 and subject=="theory" and len(items)==17
    expected = (17 if legacy else 18) if subject=="theory" else a+3
    if [g.get("number") for g in items]!=list(range(1,expected+1)) or any(
        g.get("section")!=("A" if i<a else "B") or len(g["parts"])!=(1 if i<a else 2)
        for i,g in enumerate(items)):
        _fail("invalid frame/section")
    routes = {}
    for opt in ((17,) if legacy else (17,18) if subject=="theory" else (None,)):
        chosen = items if legacy else _route(items,subject,opt)
        if sum(p["points"] for g in chosen for p in g["parts"]) != 100:
            _fail("route not 100 points")
        observed = _profile([code_for(g) for g in chosen],a)
        refs = {day:_profile(_route(codes.split(),subject,opt),a)
                for day,(_,codes) in REFERENCES[subject].items()}
        envelope = {k:[min(r[k] for r in refs.values()),max(r[k] for r in refs.values())]
                    for k in observed}
        reasons = []
        # Engineering tolerances (one major, one or two fields). Not official
        # cutoffs and not fitted to achieve acceptance.
        for k,tol in (("A_qualitative",1),("basic",2),("applied",2)):
            lo,hi = envelope[k]
            if not lo-tol <= observed[k] <= hi+tol: reasons.append(k+"_outside_reference")
        units = observed["work_units"]
        lo,hi = envelope["work_units"]
        if not 0.9*lo <= units <= 1.1*hi: reasons.append("workload_outside_reference")
        # Illustrative explicitly rescaled time budget, not observed solving
        # time. The official policy does not specify the reserve or seconds.
        budget = [round(minutes*f*units/u,1) for f,u in ((0.8,hi),(0.95,lo))]
        if budget[1]>=minutes: reasons.append("upper_scenario_reaches_time_limit")
        routes[str(opt or "fixed")] = {
            "estimate":observed,"reference_sessions":refs,"observed_reference_envelope":envelope,
            "planning_minutes_sensitivity":budget,"structural_gate":"HOLD" if reasons else "REVIEW",
            "reasons":reasons,"empirical_status":"NOT_MEASURED",
        }
    return routes


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for s in FRAMES: ap.add_argument("--"+s,type=Path,required=True)
    ap.add_argument("--papers",type=Path,required=True)
    ap.add_argument("--before",action="store_true",help="only for prior 17-major theory frame")
    ap.add_argument("--assert-profile",action="store_true",help="exit 2 on any HOLD")
    args=ap.parse_args()
    result={"model":"ordinal-workload/1","policy":POLICY,"pins":verify_reference_files(args.papers)}
    result["subjects"]={s:compare(s,json.loads(getattr(args,s).read_text()),legacy_17=args.before) for s in FRAMES}
    print(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True))
    return 2 if args.assert_profile and any(route["structural_gate"]=="HOLD"
                    for sub in result["subjects"].values() for route in sub.values()) else 0


if __name__=="__main__":
    raise SystemExit(main())
