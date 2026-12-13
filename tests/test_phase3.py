import json
import pytest
from denken3 import phase3 as p


def req(**kw):
    return p.DraftRequest(**({"request":"synthetic-job","scope":"theory-d","seed":12}|kw))


def test_hashes_cover_all_four_components_and_all_version_axes():
    h="a"*64
    named={"components":{k:h for k in p.COMPONENTS},"source":h,"rules":h,"recipe":h,"verifier":h,"dependencies":{"law":h}}
    original=p.receipt_binding(**named)
    for k in p.COMPONENTS:
        changed=named["components"]|{k:"b"*64}
        assert p.receipt_binding(**(named|{"components":changed}))!=original
    for k in ("source","rules","recipe","verifier","dependencies"):
        changed=named|{k:({"law":"b"*64} if k=="dependencies" else "b"*64)}
        assert p.receipt_binding(**changed)!=original
    with pytest.raises(ValueError):
        p.receipt_binding(**(named|{"components":{"body":h}}))


@pytest.fixture()
def private(monkeypatch,tmp_path):
    monkeypatch.setattr(p,"ROOT",tmp_path)
    dep={"version":"a"*64}
    calls=[]
    monkeypatch.setattr(p,"snapshot_dependencies",lambda:dict(dep))
    def make(request, stage,catalog):
        calls.append(request.seed)
        p._store(stage/"blind"/"items.json",{"paper":[]})
        p._store(stage/"expert"/"reviews.json",{"proof":[]})
        return {"created":1}
    monkeypatch.setattr(p,"_make_pack",make)
    return dep,calls,tmp_path


def test_idempotent_replay_no_self_approval(private):
    dep,calls,root=private
    a=p.prepare(req());b=p.prepare(req())
    assert a==b and a["eligibility"]=="HOLD" and a["approval"]=="pending" and calls==[12]
    with pytest.raises(ValueError,match="manifest_or_request"):
        p.prepare(req(seed=13))


def test_dependency_change_and_missing_reference_invalidate_resume(private):
    dep,_,root=private
    p.prepare(req())
    dep["version"]="b"*64
    with pytest.raises(ValueError,match="stale_review"):
        p.prepare(req())
    dep["version"]="a"*64
    (p._destination(req().request)/"expert"/"reviews.json").unlink()
    with pytest.raises(ValueError,match="separate_artifacts"):
        p.prepare(req())


def test_tamper_expert_file_and_wrong_source_cannot_resume(private):
    p.prepare(req())
    d=p._destination(req().request)
    with pytest.raises(ValueError,match="manifest_or_request"):
        p.inspect_pack(d,req(),source_sha="b"*64)
    (d/"expert"/"reviews.json").write_text('{"proof":"tampered"}')
    with pytest.raises(ValueError,match="manifest_or_request"):
        p.prepare(req())


@pytest.mark.parametrize("field,value",[("intent","approve"),("scope","real-c"),("seed",True),("seed",-1),("request","../outside")])
def test_request_rejects_authority_escape_and_bad_inputs(field,value):
    with pytest.raises(ValueError):
        req(**{field:value})
