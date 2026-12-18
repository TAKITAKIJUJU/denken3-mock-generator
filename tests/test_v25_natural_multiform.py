"""All stock is synthetic metadata; no genuine questions, answers, or symbols."""
from dataclasses import replace

import pytest

from denken3.engine_foundation.natural_multiform import Signature, Stock, Target, shortfall, solve


def target(subject="power", b="CCC", *, a_c=4, name="S1"):
    return Target(name, {"C": a_c, "K": 14-a_c},
                  {k:b.count(k) for k in ("C","M","K","U")}, tuple(b) if subject=="theory" else None)


def synthetic(subject, pre="x", b="CCC", a_c=4):
    td = ("electrostatics", "magnetism", "dc", "ac", "three_phase", "electronics", "measurement")
    pd = ("hydro", "thermal", "substation", "transmission", "distribution", "protection")
    domains = td if subject=="theory" else pd
    out = []
    for i in range(14+len(b)):
        pos = (i%5+1,) if i<14 else tuple((14+2*(i-14)+j)%5+1 for j in (0,1))
        k = ("C" if i<a_c else "K") if i<14 else b[i-14]
        domain = domains[i%len(domains)]
        out.append(Stock(f"{pre}-{i}", f"{pre}-{i}", "A" if i<14 else "B", k, domain, pos))
    return out


def test_both_elective_routes_no_double_count():
    workers = synthetic("theory", b="CCCM")
    r = solve("theory", workers, [target("theory", b="CCCM")])
    assert r["state"]=="FEASIBLE" and len(r["forms"][0]["keys"]) == 18
    assert r["forms"][0]["scored_routes"] == {
        k:{"scored_majors":17,"score_fields":20,"points":100,"time_minutes":90} for k in ("17","18")}
    assert r["forms"][0]["keys"][-1]=="x-17" and r["approval"] is False
    assert solve("theory", workers, [target("theory", b="CCMC")])["forms"][0]["keys"][-2]=="x-17"
    assert solve("theory", workers, [target("theory", b="CCCC")])["state"] == "INFEASIBLE"


def test_fixed_power_frames_global_and_family_distinct():
    a,b = synthetic("power","x"),synthetic("power","y")
    r = solve("power", a+b, [target(),target(name="S2")])
    assert r["state"]=="FEASIBLE" and len(set(sum((w["keys"] for w in r["forms"]),[])))==34
    assert r["forms"][0]["scored_routes"]["fixed"] == {
        "scored_majors":17,"score_fields":20,"points":100,"time_minutes":90}
    b[0] = replace(b[0],family=a[0].family)
    q = solve("power",a+b,[target(),target()])
    assert q["state"]=="INFEASIBLE" and q["lower_bound_extra_families"]==1 and not q["forms"]


def test_global_search_not_greedy_with_cross_type_family():
    # X and Y are alternate original variants in the same structural family:
    # X fits C; Y is the only extra K outside the 19 shared. The single reusable
    # family must be spent on K for the second form, not on C for the first.
    a,b = synthetic("power","x"), synthetic("power","y")
    o = replace(a[0], key="sharedC", family=b[4].family)
    assert solve("power",[o,*a[1:]], [target()])["state"]=="FEASIBLE"
    choices = [o,*a,*b]
    r = solve("power", choices, [target(),target(name="S2")])
    used = [k for form in r["forms"] for k in form["keys"]]
    assert r["state"] == "FEASIBLE" and "sharedC" not in used and b[4].key in used
    assert solve("power", choices, [target(),target()], conflicts=[("x-0","y-0")])["state"]=="INFEASIBLE"


def test_minimum_hypothetical_coherent_not_approved():
    a=synthetic("power","x")
    result=shortfall("power",a,[target(),target()], extras_cap=17, max_seconds=20)
    assert result["state"] == "MINIMUM_PROVED" and result["minimum"]==17
    assert result["hypothetical"] and not result["approval"] and "forms" not in result
    assert shortfall("power",a,[target(),target()],extras_cap=16)["state"]=="INFEASIBLE_WITHIN_BOUND"
    sigs=tuple(x.signature for x in a)
    assert shortfall("power",a[:-1],[target()], extras_cap=1, signatures=sigs)["minimum"]==1
    assert shortfall("power",a[:-1],[target()], extras_cap=1,signatures=[Signature("A","C","hydro",(1,))])[
        "state"] == "INFEASIBLE_WITHIN_BOUND"


def test_infeasible_due_to_answer_positions_even_when_counts_fit():
    a=[replace(x, field_positions=(1,)*len(x.field_positions)) for x in synthetic("power")]
    result = solve("power",a,[target()])
    assert result["state"] == "INFEASIBLE" and result["lower_bound_extra_families"]==0
    assert shortfall("power",a,[target()],extras_cap=0)["state"] == "INFEASIBLE_WITHIN_BOUND"


def test_unknown_and_unresolved_are_not_numeric():
    a=synthetic("power")
    assert solve("power",a,[target()],max_seconds=0)["state"]=="UNKNOWN"
    assert shortfall("power",a,[target()],max_seconds=0)["minimum"] is None
    assert solve("power",a,[None])["state"]=="PROFILE_UNRESOLVED"
    t=target("theory",b="CCCU")
    assert shortfall("theory",synthetic("theory",b="CCCC"),[t])["state"]=="PROFILE_UNRESOLVED"
    with pytest.raises(ValueError,match="duplicate"):
        solve("power",a+[a[0]],[target()])
    with pytest.raises(ValueError,match="incompatibility"):
        shortfall("power",a,[target()],conflicts=[("x-0","unknown")])


def test_sparse_lu_is_a_per_form_constraint_not_a_claim_about_hypotheticals():
    a,b = synthetic("power","x"),synthetic("power","y")
    a[2] = replace(a[2],sparse_verified=True)
    assert solve("power",a,[target()],require_power_sparse=True)["state"]=="FEASIBLE"
    assert solve("power",b,[target()],require_power_sparse=True)["state"]=="INFEASIBLE"
    r=solve("power",a+b,[target(),target()],require_power_sparse=True)
    assert r["state"]=="INFEASIBLE" and r["lower_bound_extra_families"]==0
    lower=shortfall("power",a+b,[target(),target()],extras_cap=1,require_power_sparse=True)
    assert lower["minimum"]==1 and lower["hypothetical"] and not lower["approval"]
    assert any(extra["assumes_sparse_lu"] for form in lower["hypothetical_plan"] for extra in form["extra_signatures"])
    explicit=shortfall("power",b,[target()], extras_cap=1, require_power_sparse=True,
                       signatures=[Signature("A","C","hydro",(1,))])
    assert explicit["state"] == "INFEASIBLE_WITHIN_BOUND"

def test_hypothetical_sparse_lu_is_never_assigned_to_knowledge_only():
    stock=synthetic("power","x")
    result=shortfall("power",stock,[target()],extras_cap=2,require_power_sparse=True)
    assert result["state"]=="MINIMUM_PROVED"
    sparse=[r for form in result["hypothetical_plan"] for r in form["extra_signatures"] if r["assumes_sparse_lu"]]
    assert sum(r["count"] for r in sparse)==1
    assert all(r["kind"] in {"C","M"} for r in sparse)
