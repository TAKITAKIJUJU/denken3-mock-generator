"""Synthetic negative controls. No source/answer text or private identifiers."""
from copy import deepcopy

import pytest

from denken3.engine_foundation import theory_practice_expansion as policy
from denken3.engine_foundation.theory_full_exam import CORPUS_DIGEST


def _row(i, domain):
    return {"id": f"id-{i}", "case_fingerprint": f"fp-{i}", "stem": f"fixture member {i}", "domain": domain}


def inventories():
    i=0; majors=[]
    for n in range(1, 19):
        count=1 if n<=14 else 2
        majors.append({"number":n, "section":"A" if n<=14 else "B",
                       "parts":[_row(j, "dc") for j in range(i,i+count)]})
        i+=count
    exam={"schema":"v25-theory-elective-exam/1", "mode":"original", "presentation":"learner",
          "evidence":{"corpus_sha256":CORPUS_DIGEST}, "items":majors}
    practice={"schema_version":"denken3-theory-bank-review/1", "mode":"practice", "subject":"theory",
              "presentation":"learner", "corpus_sha256":CORPUS_DIGEST,
              "items":[_row(j,"electronics" if j%2 else "ac") for j in range(22,32)]}
    return exam,practice


@pytest.mark.parametrize("defect", ["missing-q18", "missing-b-subitem", "bad-practice", "duplicate-id",
                                    "wrong-corpus", "blank-identity"])
def test_incomplete_or_unpinned_comparators_rejected(defect):
    exam,practice=inventories()
    assert tuple(map(len,policy._active_inventories(exam,practice)))==(22,10)
    if defect=="missing-q18": exam["items"].pop()
    elif defect=="missing-b-subitem": exam["items"][-1]["parts"].pop()
    elif defect=="bad-practice": practice["items"].pop()
    elif defect=="duplicate-id": practice["items"][-1]["id"]=exam["items"][0]["parts"][0]["id"]
    elif defect=="wrong-corpus": practice["corpus_sha256"]="0"*64
    else: practice["items"][0]["stem"]=" "
    with pytest.raises(ValueError,match="HOLD"):
        policy._active_inventories(exam,practice)


def test_refuses_to_claim_standalone_is_crossmode(monkeypatch):
    rows=[dict(_row(i,"dc"),kind=f"f{i}",status="candidate",gates_passed=True,answer_index=i,
               answer_id=f"answer{i}",choices=[]) for i in range(5)]
    monkeypatch.setattr(policy,"make_extension",lambda k,seed,c:deepcopy(rows[int(k[1:])]))
    monkeypatch.setattr(policy,"domain_families",lambda d:tuple(r["kind"] for r in rows))
    monkeypatch.setattr(policy,"_project_choices",lambda groups:set())
    monkeypatch.setattr(policy,"max_similarity",lambda stem,others: 0)
    monkeypatch.setattr(policy,"solve_visible",lambda view:"answer"+view["stem"].split()[-1])
    d=policy.assemble_theory_domain_drill("dc",(),seeds=(1,))
    assert d["evidence"]["cross_mode_guard"]=={"status":"NOT_CHECKED","pairs":0}


def test_one_infeasible_domain_does_not_mask_others(monkeypatch):
    exam,practice=inventories()
    def assemble(domain, corpus, *, seeds, exclude_parts, peer_parts):
        assert len(exclude_parts)==22 and len(peer_parts)>=10
        if domain in ("dc","magnetism"):
            raise ValueError("HOLD: 4/5 eligible families")
        return {"items":[_row(f"{domain}{j}",domain) for j in range(5)],
                "evidence":{"cross_mode_guard":{"status":"PASS","pairs":110}}}
    monkeypatch.setattr(policy,"assemble_theory_domain_drill",assemble)
    out=policy.audit_against_active((),exam,practice)
    assert out["status"]=="HOLD" and out["eligible"]==15
    assert {d for d,r in out["domains"].items() if r["status"]=="HOLD"}=={"dc","magnetism"}
