from collections import Counter
import json
import subprocess

import pytest
from sympy import Rational

from denken3.engine_foundation.v26 import comparisons, diagrams, route, trends
from test_v26_engine import DATE, samples
from test_v26_release_projection import _fixture_corrections


def test_comparison_rounding_and_bounds():
    images = set()
    for subject, families in comparisons.SERIES.items():
        for kind in families[1:]:
            for seed in range(60):
                part = diagrams.reading(subject, kind, seed)["parts"][0]
                images.add(part["svg"])
                assert len(part["distractor_reasons"]) == 4
                if seed == 0:
                    choices = [dict(v) for v in part["choices"]]
                    choices[(part["answer_index"]+1)%5]["text"] = "invalid"
                    with pytest.raises(ValueError, match="invalid comparison"):
                        comparisons.explain(kind, diagrams._values(part["svg"]), dict(part,choices=choices))
                with pytest.raises(ValueError, match="unstable"):
                    comparisons.require_stable(part, [Rational(0), Rational(0)])
    from playwright.sync_api import sync_playwright
    import shutil
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width":360,"height":780})
        assert len(images) == 28
        assert page.evaluate("""images => images.every(image=>{
          document.body.innerHTML=image;
          const boxes=[...document.querySelectorAll('text')].map(t=>t.getBBox());
          return boxes.length===9 && boxes.every(({x,y,width:w,height:h},i)=>{
            const c=i%3,r=Math.floor(i/3);
            return x>[10,86,192][c] && x+w<[86,192,310][c] && y>16+44*r && y+h<60+44*r;
          });
        })""",list(images))
        browser.close()


def project(forms):
    script = """
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {buildV26OwnerPack} from './online/v26-personal-build.mjs';
const ownerBytes=Buffer.from(JSON.stringify({schema:2,personal:{purpose:'denken3-owner-only-v1'},
 courses:[JSON.parse(readFileSync('online/theory-shape.json')),JSON.parse(readFileSync('online/completion-shapes.json')).power].map(rules=>({mode:'D',rules}))}));
const hash=b=>createHash('sha256').update(b).digest('hex');
const source=readFileSync(0);
await buildV26OwnerPack({source,ownerBytes,catalog:hash(ownerBytes),until:4102444800,
  review:{scope:'owner-personal-only',sourceSha256:hash(source)}});
"""
    result = subprocess.run(["node","--input-type=module","-e",script],
                            input=json.dumps(forms).encode(), capture_output=True)
    assert result.returncode == 0


def test_three_disjoint_theory_forms():
    # Pinned workload categories, synthetic diagram indicators. No actual past content.
    marks = {("theory", day, n): n % 2 == 0 for day in ("20260322","20260830") for n in range(1,19)}
    split = trends.summarize(trends.written_rows(marks), {2026})
    assert split.calibration == trends.summarize(trends.written_rows(
        {k:v for k,v in marks.items() if k[1]=="20260322"})).calibration
    forms = route.generate_series("theory", count=3, seed=20261221, as_of=DATE, registry={}, trends=split)
    all_groups = [g for f in forms for g in f["majors"]]
    assert len({g["family"] for g in all_groups}) == 54
    assert not route.legacy._candidate_conflicts(all_groups)
    for form, family in zip(forms, comparisons.SERIES["theory"], strict=True):
        assert trends.evaluate_holdout(form, split)["all"]["reference_count"] == 18
        majors = form["majors"]
        assert family in {g["family"] for g in majors[:14]}
        levels = [g["difficulty"] for g in majors]
        assert levels[:3] == ["basic"]*3 and "basic" in levels[11:14]
        assert "stretch" in levels[3:11] and levels[3:11].count("basic") < 4
        for path in form["scored_routes"]:
            assert 68 <= path["estimated_minutes"] <= 85 and path["points"] == 100
            keys = [p["answer_index"] for n in path["numbers"] for p in majors[n-1]["parts"]]
            assert all(3 <= Counter(keys)[k] <= 5 for k in range(5))
            assert all(len(set(keys[i:i+3])) > 1 for i in range(18))
    project({"theory": forms})
    from tools.v26_extend_theory import extend
    batch = {"theory":forms[:1], "power":[{}], "law":[{}]}
    extended = extend(batch, {day:[n%2==0 for n in range(1,19)]
                              for day in ("20260322","20260830")}, 20261221)
    assert extended["theory"][0] is forms[0]
    assert len(extended["theory"]) == 3
    project({"theory":extended["theory"]})


def test_power_comparison_rotation():
    registry, drafts = samples("power")
    candidates = route.legacy._build_power_candidates(20261221, route.legacy._offline_corpus("power",539), False, variants=1)
    previous = ["sending"]
    for family in comparisons.SERIES["power"][1:]:
        form = route.generate("power",seed=20261221,as_of=DATE,registry=registry,drafts=drafts,
                              knowledge_corrections=_fixture_corrections(registry),
                              calculations=candidates, previous=previous)
        assert family in {g["family"] for g in form["majors"][:14]}
        project({"power":[form]})
        previous.append(family)


def test_original_batch_raw_pins_and_flags():
    from hashlib import sha256
    from tools.v26_extend_theory import checked_batch, extend

    batch = {s: [dict(schema="natural-mock/v2.6", subject=s, as_of=DATE, majors=[{}]*n)]
             for s, n in (("law", 13), ("power", 17), ("theory", 18))}
    raw = json.dumps(batch).encode()
    config = dict(schema="denken3-v26-personal-release-v1", zipSha256=sha256(raw).hexdigest(),
                  releases={s: {"forms": 1} for s in batch})
    releases = json.dumps(config).encode()
    pin = sha256(releases).hexdigest()
    assert checked_batch(raw, releases, pin) == batch
    for args in ((raw+b" ", releases, pin), (raw, releases+b" ", pin), (raw, releases, "0"*64)):
        with pytest.raises(ValueError, match="HOLD"):
            checked_batch(*args)
    for flags in ([False]*17, [0]*18):
        with pytest.raises(ValueError, match="flags"):
            extend(batch, {"20260322": flags, "20260830": [True]*18}, 1)
