"""Official frame and isolated setup; synthetic fixtures, never exam originals."""
from copy import deepcopy
import json

import pytest

from denken3.engine_foundation.theory_elective import _check_new_group, _elective_order, route_metrics, scored_majors
from denken3.engine_foundation.theory_full_exam import DOMAINS, _project_choices, pair_candidates


def fixture():
    groups=[]
    for n in range(1,19):
        field= n-1 if n<=14 else 14+2*((min(n,17))-15)
        parts=[{"id":f"field-{n}-{i}","answer_index":(field+i)%5,"points":5} for i in range(1 if n<=14 else 2)]
        groups.append({"number":n,"id":f"g{n}","kind":f"family-{n}","section":"A" if n<=14 else "B",
            "parts":parts,"domain":DOMAINS[(n-1)%7],"choice_group":None if n<=16 else "B"})
    return groups


@pytest.mark.parametrize("selected", [17,18])
def test_offers_22_but_either_path_scores_20_fields_at_100(selected):
    offered=fixture()
    active=scored_majors(offered,[selected])
    assert [g["number"] for g in active]==[*range(1,17),selected]
    assert len([p for g in offered for p in g["parts"]])==22
    rr=route_metrics(offered,[selected]);assert (rr["scored_fields"],rr["points"])==(20,100)
    assert rr["position_counts"]==[4]*5


@pytest.mark.parametrize("bad", [(),[17,18],[17,17],[18,18],[16],["17"],[17.0],[True],None])
def test_no_implicit_selection_or_double_credit(bad):
    with pytest.raises(ValueError,match="select exactly one"):scored_majors(fixture(),bad)


@pytest.mark.parametrize("bad",["renumber","missing_group","extra_field","unequal_points","wrong_section","moved_group"])
def test_changed_official_frame_fails_closed(bad):
    gs=fixture()
    if bad=="renumber":gs[-1]["number"]=17
    if bad=="missing_group":gs[16].pop("choice_group")
    if bad=="extra_field":gs[16]["parts"].append(dict(gs[16]["parts"][0]))
    if bad=="unequal_points":gs[17]["parts"][0]["points"]=6
    if bad=="wrong_section":gs[14]["section"]="A"
    if bad=="moved_group":gs[15]["choice_group"]="B"
    with pytest.raises(ValueError,match="HOLD"): route_metrics(gs,[18])


def test_alternatives_must_differ_in_domain_and_do_not_mutate_predecessor():
    gs=fixture();source=deepcopy(gs[:-1])
    source[16]["domain"]=gs[-1]["domain"] # same domain is not an acceptable alternate
    before=deepcopy(source)
    result,_,n=_elective_order(source,gs[-1])
    assert n==16 and result[16]["id"]==source[15]["id"]
    assert result[16]["domain"]!=result[17]["domain"]
    assert source==before and [p["id"] for g in result for p in g["parts"]]==list(dict.fromkeys(
        p["id"] for g in result for p in g["parts"]))


def test_no_compatible_domain_holds_instead_of_fabricating_alternative():
    gs=fixture()
    for g in gs[14:]:g["domain"]="ac"
    with pytest.raises(ValueError,match="distinct-domain"):_elective_order(gs[:-1],gs[-1])


def test_existing_real_pair_generator_reports_new_fit_and_rejects_tamper():
    # Validates actual circuit library, independent blind solver, projection,
    # peer/past thresholds and choice separation; not a claim this is a past corpus.
    synthetic=("合成照合用の独立した文章です。",)
    groups,held=pair_candidates(20261218,synthetic,kinds=("npn_fixed",))
    assert len(groups)==1 and not held and not _project_choices(groups)
    g=groups[0]
    _check_new_group(g,[],synthetic)
    assert all(p["points"]==5 for p in g["parts"])
    for mutation in ("wrong_key","copy_params","copy_projection","duplicate_choice","past_clone"):
        bad=deepcopy(g); p=bad["parts"][1];c=synthetic
        if mutation=="wrong_key": p["answer_id"]=p["choices"][(p["answer_index"]+1)%5]["id"]
        if mutation=="copy_params": p["params"]={"invented":1}
        if mutation=="copy_projection": p["case_fingerprint"]=bad["parts"][0]["case_fingerprint"]
        if mutation=="duplicate_choice": p["choices"][1]["text"]=p["choices"][0]["text"]
        if mutation=="past_clone": c=(p["stem"],)
        with pytest.raises(ValueError,match="HOLD"): _check_new_group(bad,[],c)


def test_unknown_or_repeated_family_request_rejected():
    for families in (["inapplicable"],["npn_fixed","npn_fixed"]):
        with pytest.raises(ValueError,match="invalid requested"):pair_candidates(1,(),kinds=families)


def test_rejects_wrong_bytes_before_opening_or_writing_output(tmp_path,monkeypatch):
    from denken3.engine_foundation.theory_elective import main
    import sys
    bad=tmp_path/"base.json";bad.write_text(json.dumps({"mode":"original"}));out=tmp_path/"artifact.json"
    monkeypatch.setattr(sys,"argv",["elective","--base",str(bad),"--corpus",str(tmp_path/"missing"),"--private-output",str(out)])
    with pytest.raises(SystemExit):main()
    assert not out.exists()
