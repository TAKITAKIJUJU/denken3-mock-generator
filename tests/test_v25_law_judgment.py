"""No prior exams or owner-only questions/keys in these regression fixtures."""
from copy import deepcopy
from collections import Counter

import pytest

from denken3.engine_foundation import law_judgment as j
from denken3.engine_foundation import workload_calibration as w

# Equivalent to a synthetic stripped XML test double; real pins separately
# authenticate the public e-Gov bytes before these fragments are inspected.
def stub_clause_48(monkeypatch,*,variation=None):
    text = b'''<Law><MainProvision><Article Num="48">
    <Paragraph Num="2">BOUNDARY-TEXT</Paragraph>
    <Paragraph Num="3">EXCEPTION-TEXT</Paragraph></Article></MainProvision></Law>'''
    text=text.decode().replace("BOUNDARY-TEXT","その届出が受理された日から三十日を経過した後"
              if not variation else variation).replace("EXCEPTION-TEXT","前項に規定する期間を短縮することができる")
    monkeypatch.setattr(j, "_bytes", lambda *args: text.encode())

def test_boundary_uses_parsed_primary_rule_no_hardcoded_choice_id(monkeypatch):
    stub_clause_48(monkeypatch)
    for a,b,index in ((29,29,3),(30,29,0),(30,30,2),(29,30,1)):
        stem=f"Aは受理から{a}日が完全に経過 Bは受理から{b}日が完全に経過 期間短縮を受けていない"
        assert j._primary_flags("lj_notice_start",stem,None)==(index,0)

@pytest.mark.parametrize("variation",[
    "発送された日から三十日を経過した後", "受理された日から三十時間を経過した後",
    "その届出が受理された日から一万日を経過した後"])
def test_missing_clause_wording_fail_closed(monkeypatch,variation):
    stub_clause_48(monkeypatch,variation=variation)
    with pytest.raises(j.Hold,match="HOLD"):
        j._primary_flags("lj_notice_start","Aは受理から31日が完全に経過 Bは受理から29日が完全に経過 期間短縮を受けていない",None)

@pytest.mark.parametrize("stem",["Aは受理から31日が完全に経過 Bは受理から29日が完全に経過 期間短縮を受けた",
                                 "Aは受理から29日が完全に経過 期間短縮を受けていない"])
def test_missing_scope_or_duration_hold(monkeypatch,stem):
    stub_clause_48(monkeypatch)
    with pytest.raises(j.Hold,match="HOLD"):
        j._primary_flags("lj_notice_start",stem,None)

def test_blind_reorders_opaque_ids_and_checks_five_full_traces(monkeypatch):
    stub_clause_48(monkeypatch)
    kind="lj_notice_start"
    stem="Aは受理から30日が完全に経過 Bは受理から29日が完全に経過 期間短縮を受けていない"
    columns=(("r0","r1","r2","r3"),("d0","d1","d2"))
    choices=[dict(text=text,id=i) for text,i in [
            ("r0／d1","alpha"),("r2／d0","bravo"),("r0／d0","charlie"),("r3／d0","delta"),("r1／d0","echo")]]
    monkeypatch.setitem(j.COLUMNS,kind,tuple(tuple(j._digest(v) for v in c) for c in columns))
    monkeypatch.setitem(j.PROJECTIONS,j._digest(stem),(kind,j._digest("\n".join(sorted(c["text"] for c in choices)))))
    visible={"stem":stem,"choices":list(reversed(choices))}
    assert j.applies(stem) and not j.applies(stem+"?")
    correct,traces=j.blind_result(visible,None)
    assert correct=="charlie" and len(traces)==5 and Counter(map(all,traces))=={True:1,False:4}
    mutant=deepcopy(visible);mutant["choices"][0]["text"]="r0／d0"
    with pytest.raises(j.Hold,match="HOLD"):j.solve_blind(mutant,None)
    mutant=deepcopy(visible);mutant["answer_id"]="charlie"
    with pytest.raises(j.Hold,match="HOLD"):j.solve_blind(mutant,None)
    mutant=deepcopy(visible);mutant["stem"]=stem.replace("30日","31日")
    with pytest.raises(j.Hold,match="HOLD"):j.solve_blind(mutant,None)

def test_missing_or_replaced_author_pack_hold(tmp_path):
    corpus=tuple("synthetic" for _ in range(310))
    ok,holds=j.groups(corpus,0,tmp_path)
    assert not ok and len(holds)==len(j.UNSUPPORTED)+1
    (tmp_path/"law-judgment-pack.json").write_text("{}")
    ok,holds=j.groups(corpus,0,tmp_path)
    assert not ok and any("changed" in h["reason"] for h in holds)

def test_all_reviewed_scopes_are_tagged_but_not_approved():
    assert len(j.SCOPES)==8 and len(j.PROJECTIONS)==8
    assert set(j.SCOPES)==set(j.COLUMNS)==set(j.WORK_CODES)
    assert all(w.A_CODES[k].startswith("K") for k in j.SCOPES)
    assert set(j.UNSUPPORTED).isdisjoint(j.SCOPES)


@pytest.mark.parametrize("bad", [None, [], {"stem":True,"choices":[]},
                            {"stem":"probe","choices":[None]*5},
                            {"stem":"probe","choices":[{"id":"","text":""}]*5}])
def test_malformed_blind_shape_fails_closed(bad):
    with pytest.raises(j.Hold,match="HOLD"):
        j.solve_blind(bad,None)
