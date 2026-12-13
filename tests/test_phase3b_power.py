"""Offline-only synthetic second-pass power checks. No answer data in output."""
from collections import Counter
from fractions import Fraction as F
import shutil

import pytest
from playwright.sync_api import sync_playwright

from denken3 import phase3b_power as p
from denken3.knowledge.logic import Result


@pytest.fixture(scope="module")
def frames():
    return {mode:p.power_frame(mode,0) for mode in ("C","D")}


def test_power_shape_compulsory_scoring_and_coverage(frames):
    for mode,f in frames.items():
        assert f.state=="HOLD"
        out=p.verify_power_frame(p.Frame.model_validate_json(f.model_dump_json()))
        assert (out["blocks"],out["targets"],out["minutes"],out["maximum"])==(17,20,90,100)
        assert out["routes"]=={"single":14,"linked":2,"independent":1}
        assert out["required_B"]==3 and out["optional_B"]==0
        assert out["topics"]==9 and set(out["coverage"])==set(p.TOPICS.values())
        assert out["diagrams"] and out["choices_checked"]==100
        assert out["expert_approvals"]==out["released"]==out["official_full_matches"]==0
        if mode=="C":
            assert all(b.basis["relation"]["class"]=="variant" and b.basis["origin"] for b in f.blocks)
        else:
            assert all(b.basis["novelty"]=="needs_independent_comparison" for b in f.blocks)
        for key in (f.blocks[-3],f.blocks[-2]):
            assert key.item.parts[1].depends_on==key.item.parts[0].id
            assert len(key.evidence["detail"][1]["carry_checks"])==3
        assert f.blocks[-1].item.parts[1].depends_on is None
        cells=[next(j for j,c in enumerate(v.choices,1) if c.id==v.answer)
               for row in f.blocks for v in row.item.parts]
        assert p.score(f,cells)==100
        # Wrong/blank (a) never suppresses valid (b), including linked blocks.
        cells[14::2]=[None]*3
        assert p.score(f,cells)==85
        with pytest.raises(ValueError):
            p.score(f,cells[:-1])
    assert all(p.compare(a.item,b.item)["class"] not in ("exact","variant")
               for a in frames["C"].blocks for b in frames["D"].blocks)


def test_power_finite_arithmetic_rows_and_interval_bounds():
    checked=0
    for k in [*p.calc.REUSE,*p.calc.NEW]:
        for seed,old in ((0,True),(0,False),(1,False)):
            item,svg=p.calc.make(k,seed,old)
            proof=p.calc.check(k,item,svg)
            for part,v in zip(item.parts,proof["detail"],strict=True):
                assert len(set(v["display"]))==5
                assert F(v["solved"])>0
                if part.depends_on:
                    bounds=list(map(F,v["carry_checks"]))
                    assert min(bounds)<=F(v["solved"])<=max(bounds)
            checked+=1
    assert checked==54


@pytest.mark.parametrize("mode",["C","D"])
def test_power_complete_frame_rejects_damage_to_each_layer(mode,frames):
    def change(f,name):
        b=f.blocks[-2]
        if name=="front": f.blocks.pop(0)
        if name=="missing-b": f.blocks.pop()
        if name=="replace": f.blocks[-1]=f.blocks[-2]
        if name=="swap": f.blocks[-1],f.blocks[-2]=f.blocks[-2],f.blocks[-1]
        if name=="parts": b.item.parts.reverse()
        if name=="empty": b.item.stem=""
        if name=="points": b.item.parts[1].points=6
        if name=="timing": f.rules["profile"]["minutes"]=65
        if name=="elective": f.rules["slots"][-1]["group"]="B"
        if name=="claim": b.basis["source"]="approved"
        if name=="dependency": b.item.parts[1].depends_on=None
        if name=="link-independent": f.blocks[-1].item.parts[1].depends_on=f.blocks[-1].item.parts[0].id
        if name=="version": f.reference["rules"]="a"*64
        if name=="figure": b.svg=b.svg.replace("polyline","line",1)
        if name=="distractor": b.item.parts[0].choices[-1].rationale="changed"
        if name=="authority": b.evidence["approved"]=True
    for name in ("front","missing-b","replace","swap","parts","empty","points","timing","elective",
                 "claim","dependency","link-independent","version","figure","distractor","authority"):
        changed=frames[mode].model_copy(deep=True)
        change(changed,name)
        with pytest.raises(ValueError):
            p.verify_power_frame(changed)


def test_power_display_solver_rejects_mutations_directly(frames,monkeypatch):
    for key in ("radial-split","cable-reactor","substation-transformer-resistance"):
        item,svg=p.calc.make(key,1)
        with pytest.raises(ValueError):
            p.calc.check(key,item,svg.replace("Ω","kΩ").replace("直列等価抵抗","直列等価電圧"))
        with pytest.raises(ValueError):
            p.calc.check(key,item,svg.replace("stroke-width=\"1.4", "stroke-width=\"3.1",1))
        for change in ("unit","quantity","formula","nearest","display","expected","key"):
            f=item.model_copy(deep=True)
            b=f.parts[1]
            if change=="unit": b.unit="Hz"
            if change=="quantity": f.stem="?"+f.stem
            if change=="formula": b.explanation[-1]+="?"
            if change=="nearest": b.choices[0].value=b.choices[1].value
            if change=="display": b.significant=2
            if change=="expected": b.expected="0"
            if change=="key": b.answer=next(c.id for c in b.choices if c.id!=b.answer)
            with pytest.raises(ValueError):
                p.calc.check(key,f,svg)
    original=p.calc._solve
    def bad(key,params):
        exact,notes,carry=original(key,params)
        return exact,notes,lambda first:carry(first)+(10**6 if first!=exact[0] else 0)
    monkeypatch.setattr(p.calc,"_solve",bad)
    with pytest.raises(ValueError,match="rounding envelope"):
        p.calc.check(key,item,svg)


def test_power_truth_is_not_the_polarity_or_approval(monkeypatch):
    for key,model in p.facts.MODELS.items():
        for n in range(5):
            item,svg=p.facts.make(key,max(0,n-1),original=n==0)
            proof=p.facts.check(key,item,svg)
            assert Counter(proof["claims"].values())=={
                "TRUE":4 if model.negative else 1,"FALSE":1 if model.negative else 4}
            assert proof["technical_sources"]=="pending"
            part=item.parts[0]
            part.prompt+="?"
            with pytest.raises(ValueError):
                p.facts.check(key,item,svg)
            part.prompt=part.prompt[:-1]
            part.choices[0].text="?"
            with pytest.raises(ValueError,match="UNKNOWN"):
                p.facts.check(key,item,svg)
    for reason in ("timeout","unsupported","contradiction","insufficient"):
        monkeypatch.setattr(p.facts,"prove",lambda *a:Result(diagnostic=reason))
        item,svg=p.facts.make(key,0)
        with pytest.raises(ValueError,match=reason):
            p.facts.check(key,item,svg)


def test_power_blind_offline_mobile(frames):
    blind,expert=p.power_packs(0)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            for width in (320,390,412):
                page=browser.new_page(viewport={"width":width,"height":800},is_mobile=True,has_touch=True)
                network=[]
                page.on("request",lambda r:network.append(r.url))
                for mode in frames:
                    assert expert[mode]["frame"]==frames[mode].model_dump(mode="json")
                    assert expert[mode]["blind_hash"]==p.digest(blind[mode])
                    assert not any(x in blind[mode] for x in ("answer","rationale","claim-","p-0","source_refs","explanation"))
                    page.set_content(blind[mode])
                    assert page.locator("section").count()==17
                    assert page.locator("section ol, section table").count()==20
                    assert page.locator("section svg").count()>=1
                    assert page.locator("script, iframe, input, [data-answer], [data-correct]").count()==0
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    assert not network
                page.close()
        finally:
            browser.close()
