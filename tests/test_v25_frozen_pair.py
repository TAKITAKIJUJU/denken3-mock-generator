"""Only synthetic metadata: the actual exam packets never enter source control."""
from dataclasses import replace
import pytest
from denken3.engine_foundation.natural_multiform import Stock, Target, solve, solve_frozen_pair


def fixture(subj):
    doms = (("electrostatics","magnetism","dc","ac","three_phase","electronics","measurement")
            if subj=="theory" else ("hydro","thermal","substation","transmission","distribution","protection"))
    b = "CCCM" if subj == "theory" else "CCC"
    rows = []
    for prefix in ("first","new"):
        for i in range(14+len(b)):
            pos=(i%5+1,) if i<14 else tuple((14+2*(i-14)+j)%5+1 for j in (0,1))
            rows.append(Stock(f"{prefix}/{i}",f"{prefix}/{i}", "A" if i<14 else "B",
                              ("C" if i<4 else "K") if i<14 else b[i-14],doms[i%len(doms)],
                              pos,subj=="power" and i==14))
    targets=[Target(x,{"C":4,"K":10},{k:b.count(k) for k in "CMK"},tuple(b) if subj=="theory" else None)
             for x in ("previous","second-ref")]
    return rows,targets, [s.key for s in rows[:len(rows)//2]], [(s.key,) for s in rows[len(rows)//2:]]


def go(subj,stock,t,f,s,**kw):
    return solve_frozen_pair(subj,stock,t,frozen_keys=f,second_slot_keys=s,require_power_sparse=subj=="power",**kw)


@pytest.mark.parametrize("subj",["power","theory"])
def test_globals_and_selected_routes_with_first_frozen(subj):
    stock,t,f,s=fixture(subj); s[0]=(s[0][0],s[5][0])
    r=go(subj,stock,t,f,s); assert r["state"]=="FEASIBLE" and not r["approval"]
    first,second=r["forms"]; assert first["keys"]==f
    assert second["keys"]==[row[0] for row in s]
    assert len(set(first["keys"]+second["keys"]))==len(stock)
    assert set(second["scored_routes"])==({"17","18"} if subj=="theory" else {"fixed"})
    for route in second["scored_routes"].values(): assert (route["points"],route["score_fields"])==(100,20)


def test_frozen_means_exact_not_just_disjoint_family_membership():
    stock,t,f,s=fixture("theory")
    f[-1],f[-2]=f[-2],f[-1]  # Moving mixed B into the mandatory calculation slot is NOT allowed
    assert solve("theory",stock,t)["state"]=="FEASIBLE"
    r=go("theory",stock,t,f,s); assert r["state"]=="INFEASIBLE" and not r["forms"]


@pytest.mark.parametrize("case",["family","duplicate","near","empty","off_position","sparse","bad_display"])
def test_no_loose_fallback_or_portfolio_borrowing(case):
    stock,t,f,s=fixture("power"); kw={}
    if case=="family": stock[17]=replace(stock[17],family=stock[0].family)
    if case=="duplicate": s[0]=(f[0],)
    if case=="near": kw["conflicts"]=[(f[4],s[1][0])]
    if case=="empty": s[3]=()
    if case=="off_position": s[14]=(s[4][0],)
    if case=="sparse": stock[31]=replace(stock[31],sparse_verified=False)
    if case=="bad_display": stock[17]=replace(stock[17],field_positions=(4,))
    r=go("power",stock,t,f,s,**kw); assert r["state"]=="INFEASIBLE" and r["forms"]==[]


@pytest.mark.parametrize("case",["bad_frame","bad_count","unordered","unknown","duplicate","typo","ownership"])
def test_reject_malformed_pins(case):
    stock,t,f,s=fixture("power")
    if case=="bad_frame": t=t[:1]
    if case=="bad_count": s=s[:-1]
    if case=="unordered": f=set(f)
    if case=="unknown": f[0]="missing"
    if case=="duplicate": f[1]=f[0]
    if case=="typo": s[0]=s[0][0]
    if case=="ownership": s[0]=["bad"]
    with pytest.raises(ValueError):go("power",stock,t,f,s)
