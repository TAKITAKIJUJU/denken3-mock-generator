"""Offline synthetic tests only. No archived questions, raw explanations or live pack."""
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import sys
import types
from unittest.mock import patch

import pytest

CLI = Path(__file__).resolve().parents[1]/"tools"/"owner_past.py"
COUNTS = {"theory":306,"power":153,"law":91}
sha = lambda b: hashlib.sha256(b).hexdigest()


def setup(tmp, monkeypatch):
    monkeypatch.chdir(tmp)
    (tmp/"corpus").mkdir()
    (tmp/"data/past_exams").mkdir(parents=True)
    links = [dict(source_id=str(i),instrument_refs=["I"] if i<119 else []) for i in range(253)]
    (tmp/"links.jsonl").write_text("".join(json.dumps(x)+"\n" for x in links))
    (tmp/"active.json").write_text('[{"pin":"demo","p":{"subject":"test"},"year":2019,"term":"annual"}]')
    (tmp/"launch.json").write_text("[]")
    for sub in COUNTS:
        (tmp/"data/past_exams"/(sub+".jsonl")).write_text("")
    def row(n,y=2019,num=1):
        return dict(year=y,period="annual",question_no=n,section="A" if n<15 else "B",has_figure=False,
            stem="synthetic",choices=[],catalog_source_id="none",parts=[
                dict(answer=2,prompt="fixture",choices=list("ABCDE"),explanation="PRIVATE_RAW_MOCK",
                     reasons="PRIVATE_REASON_MOCK") for _ in range(num)])
    (tmp/"data/past_exams/theory.jsonl").write_text("".join(json.dumps(x)+"\n" for x in
        [row(1),row(2),row(16,num=2),row(1,2001)]))
    data = {"assets_manifest":{},"law_svg_figures":{}}
    for sub,n in COUNTS.items():
        rows=[{"subject":sub,"id":str(i),"year":""} for i in range(n)]
        if sub=="theory":
            for i,(y,answer) in enumerate([("R1-A1",[["", [2]]]),("R1-B16",[["a",[2]]])]):
                rows[i].update(year=y,answers=answer,tabs={"easy_html":"<p>demo X</p>",
                      "tactical_html":"<p>demo Y</p>", "pdf_solution_html":"PRIVATE_PDF_MOCK"})
        data[sub+"_explanations"]={"problems":rows}
    # Isolate optional PDF dependencies; no figure or legal math is mocked into a pass.
    stubs = {k:types.ModuleType(k) for k in ["pymupdf","PIL","tools.law_math"]}
    stubs["PIL"].Image = object()
    stubs["tools.law_math"].dictionary = lambda *_: []
    stubs["tools.law_math"].resolve = lambda *_: pytest.fail("unexpected fixture math")
    for name,module in stubs.items():
        monkeypatch.setitem(sys.modules,name,module)
    return data


def write_export(tmp,docs):
    files=[]
    for name, value in docs.items():
        b=json.dumps(value).encode()
        files.append({"file":name+".json","bytes":len(b),"sha256":sha(b)})
        (tmp/(name+".json.gz")).write_bytes(gzip.compress(b,mtime=0))
    data={"total_problems":550,"subjects":{s:{"file":s+"_explanations.json","problems":n}
                     for s,n in COUNTS.items()},"files":files}
    raw=json.dumps(data).encode()
    (tmp/"manifest.json").write_bytes(raw)
    return sha(raw)


def execute(tmp,pin=None,*extra):
    args=[str(CLI),str(tmp),str(tmp/"corpus"),str(tmp/"links.jsonl"),*extra]
    if pin is not None:
        args+=["--html-explanations-only","--html-export-manifest-sha256",pin]
    with patch.object(sys,"argv",args):
        runpy.run_path(str(CLI),run_name="__main__")


def rows_at(root,name="papers"):
    records=json.loads((root/(name+".json")).read_text())
    return [(m,json.loads(gzip.decompress((root/"owner"/(m["archive"]+".gz")).read_bytes()))) for m in records]


def test_legacy_rich_default_and_strict_has_no_fallback(tmp_path,monkeypatch):
    docs=setup(tmp_path,monkeypatch)
    pin=write_export(tmp_path,docs)
    execute(tmp_path)  # DEFAULT OFF: the original archive still has its raw DB explanation.
    frozen=(tmp_path/"papers.json").read_bytes()
    legacy=rows_at(tmp_path)[0][1]
    assert legacy[1]["parts"][0]["lines"]==["PRIVATE_RAW_MOCK"]
    execute(tmp_path,pin)
    strict=rows_at(tmp_path/"html-only-15")[0][1]
    assert frozen==(tmp_path/"papers.json").read_bytes()
    assert strict[0]["parts"][0]["imported"]==["<p>demo X</p>","<p>demo Y</p>"]
    assert strict[1]["parts"][0]["imported"] is None
    assert all(p["imported"] is None for p in strict[2]["parts"])  # shared prose cannot leak held sibling
    assert not any(s in json.dumps(strict) for s in ["PRIVATE_RAW_MOCK","PRIVATE_REASON_MOCK","PRIVATE_PDF_MOCK"])
    for before,after in zip(legacy,strict):
        assert [before[k] for k in ("number","stem","figure")]==[after[k] for k in ("number","stem","figure")]
        for a,b in zip(before["parts"],after["parts"]):
            assert {k:b[k] for k in ("correct","choices","points","prompt","number")}=={k:a[k] for k in ("correct","choices","points","prompt","number")}
            assert (b["lines"],b["formula"],b["conclusion"],b["rationales"])==([],"","",[])
    with pytest.raises(FileExistsError):
        execute(tmp_path,pin)


@pytest.mark.parametrize("case",["pin","bad_digest","modified_doc","unknown_owner","count","name","duplicate"])
def test_reject_bad_source(tmp_path,monkeypatch,case):
    docs=setup(tmp_path,monkeypatch)
    if case=="unknown_owner":docs["theory_explanations"]["problems"][8]["subject"]="unknown"
    if case=="count":docs["law_explanations"]["problems"].pop()
    if case=="name":docs["unverified_sidecar"]={}
    if case=="duplicate":docs["power_explanations"]["problems"][1]["id"]="0"
    pin=write_export(tmp_path,docs)
    if case=="pin":pin="0"*64
    if case=="bad_digest":(tmp_path/"manifest.json").write_bytes((tmp_path/"manifest.json").read_bytes()+b" ")
    if case=="modified_doc":(tmp_path/"law_svg_figures.json.gz").write_bytes(gzip.compress(b"[]"))
    with pytest.raises(ValueError):
        execute(tmp_path,pin)
    assert not (tmp_path/"html-only-15").exists()


def test_no_old_manifest_inheritance(tmp_path,monkeypatch):
    docs=setup(tmp_path,monkeypatch)
    pin=write_export(tmp_path,docs)
    (tmp_path/"resolved.json").write_text("UNTRUSTED OLD FALLBACK")
    execute(tmp_path,pin,"--extend31")
    data=rows_at(tmp_path/"html-only-31","all31")
    assert [m["year"] for m,_ in data]==[2019,2001]
    assert all(not p["lines"] for _,rs in data for q in rs for p in q["parts"])


def test_cannot_inherit_unverified_key_only_route(tmp_path,monkeypatch):
    docs=setup(tmp_path,monkeypatch)
    pin=write_export(tmp_path,docs)
    (tmp_path/"launch.json").write_text('[{"kind":"past","subject":"power","year":2026,"term":"first","keys":["z"]}]')
    with pytest.raises(ValueError,match="binding"):
        execute(tmp_path,pin)
    assert not (tmp_path/"html-only-15/papers.json").exists()


def test_legacy_official_route_keeps_grades_never_copies_static_lessons(tmp_path,monkeypatch):
    docs=setup(tmp_path,monkeypatch)
    pin=write_export(tmp_path,docs)
    keys=["synthetic"+str(i) for i in range(17)]
    edition=dict(kind="past",subject="power",year=2026,term="first",keys=keys,index=1,catalog="demo",title="demo")
    (tmp_path/"launch.json").write_text(json.dumps([edition]))
    qs=[dict(number=i,figure="",parts=[dict(number=n,points=5,correct=2) for n in ([""] if i<=14 else ["(a)","(b)"])]) for i in range(1,18)]
    original=dict(day="20260830",subject="power",questions=qs)
    raw=json.dumps(original).encode()
    (tmp_path/"20260830-power.json").write_bytes(raw)
    (tmp_path/"active.json").write_text(json.dumps([dict(pin="demo",year=2026,term="first",index=1,keys=keys,
          p=dict(subject="power",session="2026-08-30"),answers=[[2]*len(q["parts"]) for q in qs])]))
    real=Path.read_text
    def local(self,*args,**kw):
        if self.name=="official-digests.json": return json.dumps({"20260830-power":sha(raw)})
        return real(self,*args,**kw)
    monkeypatch.setattr(Path,"read_text",local)
    execute(tmp_path,pin)
    m,rows=rows_at(tmp_path/"html-only-15")[0]
    assert "keys" not in m and m["archive"] and m["graded"]==20 and m["maximum"]==100
    assert [q["number"] for q in rows]==[str(i) for i in range(1,18)]
    assert all(p["correct"]==2 and p["points"]==5 and not p["lines"] and p["imported"] is None for q in rows for p in q["parts"])


def test_unreviewed_law_source_never_gets_explanation_grading_works(tmp_path,monkeypatch):
    docs=setup(tmp_path,monkeypatch)
    docs["law_explanations"]["problems"][0].update(year="R1-A1",
        subquestions=[dict(key=2,allowed=True,hold=False)],common_blocks={})
    synthetic=json.loads((tmp_path/"data/past_exams/theory.jsonl").read_text().splitlines()[0])
    (tmp_path/"data/past_exams/law.jsonl").write_text(json.dumps(synthetic)+"\n")
    execute(tmp_path,write_export(tmp_path,docs))
    part=next(r for m,r in rows_at(tmp_path/"html-only-15") if m["subject"]=="law")[0]["parts"][0]
    assert part["imported"] is None and part["correct"]==2 and part["points"]==6 and not part["lines"]


@pytest.mark.parametrize("labels,passes", [(["a","b"],True),(["b","a"],False),(["a","a"],False)])
def test_major_wide_html_requires_ordered_and_complete_rubric(tmp_path,monkeypatch,labels,passes):
    docs=setup(tmp_path,monkeypatch)
    docs["theory_explanations"]["problems"][1]["answers"]=[[n,[2]] for n in labels]
    execute(tmp_path,write_export(tmp_path,docs))
    parts=rows_at(tmp_path/"html-only-15")[0][1][-1]["parts"]
    assert [p["imported"] is not None for p in parts]==[passes,passes]


@pytest.mark.parametrize("args",[["--html-explanations-only"],["--html-export-manifest-sha256","a"*64]])
def test_flags_require_pair_not_implicit(tmp_path,monkeypatch,args):
    setup(tmp_path,monkeypatch)
    with pytest.raises(SystemExit):
        execute(tmp_path,None,*args)
    assert not (tmp_path/"owner").exists()
