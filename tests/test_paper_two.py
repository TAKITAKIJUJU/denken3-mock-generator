import json

import pytest

from denken3.audit import BlindResponse
from denken3.paper_two import candidates, projection, readback
from denken3.subject_audit import intake


@pytest.mark.parametrize("subject,expected", [("theory",(18,22)),("power",(17,20)),("law",(13,16))])
def test_second_paper_finite_and_reproducible(subject,expected):
    evidence = {"fixture":{"state":"pending"}} if subject=="law" else None
    for seed in (20261219,731,2671):
        rules, entries, _, retries = candidates(subject,seed,evidence)
        assert (len(entries),sum(len(e.item.parts) for e in entries.values()))==expected
        view,html=projection(entries,rules)
        assert len({q["hash"] for q in view})==expected[0]
        assert html.count("<script")==0 and retries<64
        assert projection(candidates(subject,seed,evidence)[1],rules)[1] == html


def test_second_paper_theory_intake_checks_workspace_and_html(tmp_path):
    rules,entries,_,_=candidates("theory",731)
    view,html=projection(entries,rules)
    (tmp_path/"staged").mkdir()
    for key,entry in entries.items():
        (tmp_path/"staged"/f"{key}.json").write_text(entry.item.model_dump_json())
    (tmp_path/"workspace.json").write_text(json.dumps({"rules":rules,
        "summary":{"subject":"theory","seed":731,"status":"hold"},
        "inputs":[{"question":q["number"],"id":q["id"],"hash":q["hash"]} for q in view]}))
    public=tmp_path/"blind.html"
    public.write_text(html)
    assert len(readback(tmp_path,"theory")[1])==18
    wrong=BlindResponse(question="Q1",audit_input_hash="e"*64,independent_answer=[1],
                        reasoning="fixture",defects=[],confidence="high")
    with pytest.raises(ValueError,match="mismatched"):
        intake(tmp_path,"theory",[wrong])
    public.write_text(html+"\n")
    with pytest.raises(ValueError,match="projection"):
        readback(tmp_path,"theory")
