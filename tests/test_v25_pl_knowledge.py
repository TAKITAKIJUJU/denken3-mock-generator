"""Isolated intake / blind truth evaluation with public, invented fixtures only."""
from pathlib import Path
import pytest
from denken3.engine_foundation import pl_knowledge as k


def fixture(monkeypatch, tmp_path):
    kind="ungrounded_insulation_minimum"
    # Intentionally tiny synthetic table; never cite this as a source. No actual question.
    xml=('<Law><MainProvision><Article Num="58"><Paragraph Num="1">三百ボルト以下'
         '非接地式電路においては電線間の電圧 〇・一メガオーム 〇・二メガオーム '
         '〇・四メガオーム</Paragraph></Article></MainProvision></Law>').encode()
    stem="試験用：交流500 V（線間）"
    choices=[dict(id=str(i),text=t+" MΩ") for i,t in enumerate(["0.025","0.100","0.200","0.400","0.800"])]
    monkeypatch.setitem(k.STEMS,k._fp(stem),(kind,k._fp("\n".join(sorted(c["text"] for c in choices)))))
    monkeypatch.setitem(k.PINS,k.ORD,k._sha(xml))
    (tmp_path/k.ORD).write_bytes(xml)
    return dict(stem=stem,choices=choices)


def test_only_primary_and_visible_suffice(monkeypatch,tmp_path):
    row=fixture(monkeypatch,tmp_path)
    for n in range(5):
        row['choices']=row['choices'][1:]+row['choices'][:1]
        for i,choice in enumerate(row['choices']):
            choice["id"]=f"{n}:{i}"
        answer=k.solve_blind(row,tmp_path)
        assert next(c['text'] for c in row['choices'] if c['id']==answer)=="0.400 MΩ"


@pytest.mark.parametrize('mutation',["scope","duplicate","extra","answer_key","missing","tamper","no_source"])
def test_blind_holds_on_unsupported_and_corrupt(monkeypatch,tmp_path,mutation):
    row=fixture(monkeypatch,tmp_path)
    if mutation=="scope": row["stem"]+="ではない"
    elif mutation=="duplicate": row["choices"][3]['text']=row["choices"][1]['text']
    elif mutation=="extra": row["choices"][0]['reason']="hidden"
    elif mutation=="answer_key": row["answer_id"]="1"
    elif mutation=="missing": row["choices"].pop()
    elif mutation=="tamper": (tmp_path/k.ORD).write_bytes(b"changed")
    else: (tmp_path/k.ORD).unlink()
    with pytest.raises(ValueError,match="HOLD"): k.solve_blind(row,tmp_path)


@pytest.mark.parametrize(("text","want"),[("1.0倍","1.00倍"),("0.2 MΩ","0.200 MΩ"),("0.125倍","0.125倍"),("水車","水車")])
def test_knowledge_display(text,want):
    assert k._format(text)==want


@pytest.mark.parametrize("n,subject",[(309,"law"),(310,"power"),(539,"unknown")])
def test_incomplete_corpus_holds(n,subject,tmp_path):
    with pytest.raises(ValueError,match="HOLD"): k.groups(subject,("synthetic",)*n,3,tmp_path)
