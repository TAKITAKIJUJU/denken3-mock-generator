"""No private question text or fingerprints are fixtures."""
import pytest
from tools import v25_natural_original as n


def profile(a, b, elective=True):
    return {"A": n.counts(a), "B": n.counts(b), "positions": tuple(b) if elective else None}


def fixture(subj):
    b = "CCCM" if subj == "theory" else "CCC"
    rows = {s: {"A":n.counts("C"*9+"K"*5), "B": n.counts(b)} for s in n.RECENT}
    ref = {"schema":"written-exam-trend-baseline.v1", "independent_origin_targets":None,
           "subjects":{subj:{"scope": dict(fiscal_year_start=1996,end="2026-first",sittings=35,
                                          active_positions=n.DATA[subj][0]),
                             "two_sittings_era":{"per_sitting":rows}}}}
    pos = {f"theory:{s.replace('-', ':')}:{i}": k for s in n.RECENT for i,k in enumerate(b,15)}
    return ref, {"registered_type_per_position":pos, "recent6_holdout_check":{"missing7_reviewed_separately":{}}}


def test_deterministic_draw_supports_all_observed_sittings_not_unique_mix_values():
    assert n.draw(4,"theory") == n.draw(4,"theory")
    assert {n.draw(i,"power") for i in range(1000)} == set(n.RECENT)
    with pytest.raises(ValueError): n.draw(True,"theory")


@pytest.mark.parametrize("subj",["power","theory"])
def test_shared_target_per_sitting_checked(subj):
    ref,d = fixture(subj)
    assert len(n.profiles(subj,ref,d)) == 9
    del ref["subjects"][subj]["two_sittings_era"]["per_sitting"]["2024-first"]
    with pytest.raises(ValueError): n.profiles(subj,ref,d)


def test_unknown_cannot_be_relabelled():
    assert n.check_section(n.counts("CK"), n.counts("CU")) == "UNRESOLVED"
    assert n.check_section(n.counts("KK"), n.counts("CU")) == "MISMATCH"
    with pytest.raises(ValueError): n.check_section(n.counts("CU"),n.counts("CU"))


def test_both_routes_same_sitting_not_histogram_only():
    a="CCKK"; r=n.profile_gate("theory",a,"CCMC",profile(a,"CCCM"))
    assert r["checks"]["offered_B"] == "MATCH" and r["state"] == "MISMATCH"
    assert n.profile_gate("theory",a,"CCCC",profile(a,"CCCM"))["checks"] == {
        "A":"MATCH","offered_B":"MISMATCH","17":"MATCH","18":"MISMATCH"}


def test_no_marginal_mix_unmeasured_u_or_orphan_position():
    a="CCKK"
    assert n.profile_gate("power",a,"CCC",profile(a,"CCC",False))["state"] == "MATCH"
    assert n.profile_gate("power",a,"CCC",profile(a,"CCM",False))["state"] == "MISMATCH"
    assert n.profile_gate("theory",a,"CCCC",profile(a,"CCCU"))["state"] == "UNRESOLVED"
    ref,d=fixture("theory"); d["registered_type_per_position"].pop("theory:2023:first:17")
    with pytest.raises(ValueError): n.profiles("theory",ref,d)


def test_do_not_overwrite_conflicting_evidence_or_admit_unpinned_artifact(tmp_path):
    ref,d=fixture("theory")
    d["recent6_holdout_check"]["missing7_reviewed_separately"]["theory:2023:first:17"]="K"
    with pytest.raises(ValueError): n.profiles("theory",ref,d)
    p=tmp_path/"mock.json";p.write_text("{}")
    with pytest.raises(ValueError): n.pinned(p, n.DATA["theory"][2])
