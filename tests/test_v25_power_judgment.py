"""Synthetic propositions only. The production review packet is privately replayed."""
from hashlib import sha256
from itertools import permutations
from pathlib import Path

import pytest

from denken3.engine_foundation import power_judgment as j


def test_scope_anchors_must_cooccur_in_a_reviewed_technical_section():
    assert j._matches(("first claim","second clause"),"firstclaim,then:secondclause")
    assert not j._matches(("first claim","second clause"),"firstclaim"+"x"*1000+"secondclause")
    assert not j._matches(("first claim","second clause"),"firstclaimonly")


def test_no_missing_package_becomes_a_candidate(tmp_path):
    rows, holds=j.groups(("unrelated synthetic text",)*539,7,tmp_path)
    assert not rows
    assert {x["kind"] for x in holds}==set(j.KINDS)
    assert all(x["reason"].startswith("HOLD:") for x in holds)
    with pytest.raises(ValueError,match="complete isolated"):
        j.groups(("incomplete",),7,tmp_path)


def test_bytes_pin_does_not_accept_modified_source(tmp_path,monkeypatch):
    data=b"independent proof material"
    p=tmp_path/"p.txt";p.write_bytes(data)
    monkeypatch.setattr(j,"PINS",{p.name:sha256(data).hexdigest()})
    assert j._bytes(tmp_path,p.name)==data
    p.write_bytes(data+b" revised")
    with pytest.raises(ValueError,match="changed Power knowledge"):
        j._bytes(tmp_path,p.name)


def test_no_correctness_tied_to_choice_id_or_position(monkeypatch,tmp_path):
    stem="Visible synthetic contrast in two clauses"
    labels=["a／b","a／c","d／b","d／e","m／b"]
    monkeypatch.setattr(j,"VISIBLE",
                      {j._visible(stem):("example",j._visible("\n".join(sorted(labels))))})
    def source(kind,root):
        assert root==tmp_path/"power-judgment" and kind=="example"
        return ("a","b")
    monkeypatch.setattr(j,"_witness",source)
    monkeypatch.setattr(j,"_project_clauses",lambda labels,*_: [tuple(x.split("／")) for x in labels])
    for seq in permutations(labels):
        choices=[dict(id=f"opaque-v{i}",text=v) for i,v in enumerate(seq)]
        assert j.solve_blind({"stem":stem,"choices":choices},tmp_path)==f"opaque-v{seq.index('a／b')}"
    with pytest.raises(ValueError,match="projection"):
        j.solve_blind({"stem":stem,"choices":choices,"answer_id":"kept out"},tmp_path)
    duplicate=[*choices[:-1],dict(id="new-id",text=choices[-2]["text"])]
    with pytest.raises(ValueError,match="wording"):
        j.solve_blind({"stem":stem,"choices":duplicate},tmp_path)
    fabricated=[*choices[:-1],dict(id="new-id",text="d／x")]
    with pytest.raises(ValueError,match="wording"):
        j.solve_blind({"stem":stem,"choices":fabricated},tmp_path)


def test_nonexistent_primary_truth_is_not_resolved_by_author_metadata(monkeypatch,tmp_path):
    stem="Scoped synthetic stem"
    labels=["a／b","a／c","d／b","d／e","m／b"]
    choices=[dict(id=f"id{i}",text=v) for i,v in enumerate(labels)]
    monkeypatch.setattr(j,"VISIBLE",
                       {j._visible(stem):("example",j._visible("\n".join(sorted(labels))))})
    monkeypatch.setattr(j,"_witness",lambda *_:("a","z"))
    monkeypatch.setattr(j,"_project_clauses",lambda labels,*_: [tuple(x.split("／")) for x in labels])
    with pytest.raises(ValueError,match="unresolved paired"):
        j.solve_blind({"stem":stem,"choices":choices},tmp_path)
