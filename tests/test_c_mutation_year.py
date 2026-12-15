"""Year bridge boundaries with fabricated data; no formal authorization."""
import pytest
from denken3 import c_mutation_year as year
from test_c_mutation_batch import batch


def test_real_lookup_is_not_required_for_synthetic_gate(batch, monkeypatch):
    _, ledger, _ = batch.data
    monkeypatch.setattr(year.c_source, "candidates", lambda *a: {
        "sitting": ledger["sitting"], "candidates": ledger["slots"][0]["candidates"],
        "counts": {"unlocated_subject_or_term": 2}})
    monkeypatch.setattr(year.mapping, "suggest", lambda *a: {"state": "proposed", "spec": {"poison":True}})
    with year.c_source.readonly(batch.db) as db:
        unframed, jobs = year.plan(db, "power", 2030, "first", numbers=(1,))
        assert not jobs and unframed["counts"] == {"source-hold": 1}
        proposal, jobs = year.plan(db, "power", 2030, "first", ledger=ledger, numbers=(1,))
        assert not jobs and proposal["counts"] == {"proposal-review": 1}
        bad = dict(batch.job, source_sha256="0"*64)
        refused, jobs = year.plan(db,"power",2030,"first",ledger=ledger,jobs=[bad],numbers=(1,))
        assert not jobs and refused["counts"] == {"source-hold": 1}
        approved, jobs = year.plan(db, "power", 2030, "first", ledger=ledger, jobs=[batch.job],
                                   numbers=(1,),seeds=(45, 46), modes=("numeric","inverse"))
        assert approved["counts"] == {"ready": 1} and approved["wholeSet"] == "HOLD"
        assert jobs[0]["spec"] == batch.job["spec"]
        assert jobs[0]["seeds"] == [45, 46] and jobs[0]["modes"] == ["numeric"]
        assert year.mut.run(year.mut.canonical(jobs),batch.db,batch.root)["mechanical"]["verified"] == 2
        with pytest.raises(ValueError):
            year.plan(db,"power",2030,"first",ledger=ledger,jobs=[batch.job,batch.job])
