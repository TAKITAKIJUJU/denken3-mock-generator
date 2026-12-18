"""Structure-only, keyed to no live learner, production store or original text."""
import copy

import pytest

from denken3.engine_foundation import workload_calibration as w


def theory_fixture():
    def major(n, kind, tgts):
        return {"number":n,"kind":kind,"section":"A" if n<=14 else "B",
                "parts":[{"kind":kind,"target":t,"points":5} for t in tgts]}
    rows=[major(i,"motional_emf",["vout"]) for i in range(1,15)]
    rows.extend(major(j,"opamp_inv",["gain","vout"]) for j in (15,16,17))
    rows.append(major(18,"npn_divider",["ib","vce"]))
    return {"subject":"theory","mode":"original","duration_minutes":90,"max_points":100,"items":rows}


@pytest.mark.parametrize("subject,displayed,fields,floor",[
    ("theory",18,20,3),("power",17,20,11),("law",13,16,9)])
def test_reference_frames_and_qualitative_counts(subject,displayed,fields,floor):
    assert w.reference_a_knowledge_floor(subject)==floor
    for digest, codes in w.REFERENCES[subject].values():
        assert len(digest)==64 and len(codes.split())==displayed
        for option in ((17,18) if subject=="theory" else (None,)):
            report=w._profile(w._route(codes.split(),subject,option),w.FRAMES[subject][0])
            assert report["fields"]==fields
            assert report["basic"]+report["standard"]+report["applied"]==fields


def test_both_endings_score_100_and_have_distinct_demand():
    packet=theory_fixture()
    results=w.compare("theory",packet)
    assert set(results)=={"17","18"}
    assert results["17"]["estimate"]["applied"]<results["18"]["estimate"]["applied"]
    assert results["17"]["estimate"]["fields"]==results["18"]["estimate"]["fields"]==20
    for r in results.values():
        assert r["structural_gate"]=="HOLD" and r["empirical_status"]=="NOT_MEASURED"
        assert "basic_outside_reference" in r["reasons"]


@pytest.mark.parametrize("defect", ["missing_choice","zero_points","wrong_time","unknown_kind","bad_slot","bad_target","bad_section","wrong_mode"])
def test_missing_or_stale_metrics_fail_closed(defect):
    packet=theory_fixture()
    if defect=="missing_choice": packet["items"].pop()
    if defect=="zero_points": packet["items"][-1]["parts"][0]["points"]=0
    if defect=="wrong_time": packet["duration_minutes"]=65
    if defect=="unknown_kind":packet["items"][4]["kind"]="new_unmeasured"
    if defect=="bad_slot":packet["items"][6]["number"]=4
    if defect=="bad_target":
        packet["items"][0].update(kind="npn_fixed",parts=[{"target":"new_quantity","points":5,"kind":"npn_fixed"}])
    if defect=="bad_section":packet["items"][-1]["section"]="A"
    if defect=="wrong_mode":packet["mode"]="practice"
    with pytest.raises(ValueError,match="HOLD"):w.compare("theory",packet)


def test_legacy_only_explicit_before_comparison():
    packet=theory_fixture()
    packet["items"].pop()
    assert list(w.compare("theory",packet,legacy_17=True))==["17"]
    with pytest.raises(ValueError,match="HOLD"):
        w.compare("theory",packet)


def test_tampered_reference_stops_before_composition(tmp_path):
    (tmp_path/"20260322-q01.pdf").write_bytes(b"%PDF-another")
    with pytest.raises(ValueError,match="pin mismatch"):w.verify_reference_files(tmp_path)


def test_objective_reduces_direct_substitutions_with_identical_other_constraints():
    cp = pytest.importorskip("ortools.sat.python.cp_model")
    # All three candidates are eligible, exactly one can occupy the same slot.
    # Only the middle one requires multiple modelling operations.
    kinds=["pw_sub_ct","pw_feeder_pair","pw_turbine_pair"]
    targets=[["i_rms_a"],["vout","p_w"],["generator_terminal_p","net_export_p"]]
    groups=[]
    for k,ts in zip(kinds,targets):
        groups.append(dict(kind=k,section="A" if len(ts)==1 else "B",
                           parts=[dict(kind=k,target=t) for t in ts]))
    model=cp.CpModel()
    vs=[model.new_bool_var(str(i)) for i in range(3)]
    model.add(vs[0]==1)
    model.add(vs[1]+vs[2]==1)
    model.minimize(w.workload_penalty_terms(model,groups,vs,"power",20))
    solver=cp.CpSolver()
    # Match the bounded, deterministic production assembler; the default
    # worker fan-out is unnecessary for three Boolean variables.
    solver.parameters.num_search_workers=1
    solver.parameters.random_seed=0
    assert solver.solve(model)==cp.OPTIMAL
    assert solver.value(vs[1])==1


def test_rubric_is_not_fitted_to_explanation_length_or_key():
    doc=theory_fixture()
    before=w.compare("theory",doc)
    for major in doc["items"]:
        for p in major["parts"]:
            p.update(steps=["noise"]*2000,answer_id="any",calibrated=True)
    assert w.compare("theory",doc)==before
