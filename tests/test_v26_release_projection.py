"""Public synthetic interoperability tests; no released forms or owner data."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from denken3.engine_foundation.explanation2way import validate_explanation2way
from denken3.engine_foundation.v26 import diagrams, knowledge, route
from test_v26_engine import DATE, samples, source


def _fixture_corrections(registry):
    """Synthetic test-only corrections; the live caller must provide these."""
    return {
        key: {fact["id"]: f"合成試験では、基準欄の「{row['source']['excerpt']}」と一致する。"
              for fact in row["facts"] if not fact["truth"]}
        for key, row in registry.items()
    }


@pytest.fixture(scope="module")
def forms():
    output = {}
    for subject in ("theory", "power", "law"):
        registry, drafts = ({}, []) if subject == "theory" else samples(subject)
        # The inherited assembly fixture uses randomly positioned bare
        # numbers in two law cards. The release display gate correctly rejects
        # unordered numeric options, so use text statements for this fixture.
        if subject == "law":
            for index, draft in enumerate(drafts):
                card = registry[draft["card"]]
                if card["domain"] == "technical_standards":
                    for fact in card["facts"]:
                        fact["text"] = "合成の根拠基準は " + fact["text"] + " とする。"
                    drafts[index] = knowledge.compose(knowledge.Card.model_validate(card), {
                        "stem_index": 0, "ordered_ids": [o["fact"] for o in draft["options"]],
                        "answer_index": draft["answer_index"],
                    })
        kw = {"formulas": {k: source(v) for k, v in diagrams.FORMULAS.items()}} if subject == "law" else {}
        output[subject] = [route.generate(subject, seed=20261221, as_of=DATE, registry=registry,
            drafts=drafts, knowledge_corrections=_fixture_corrections(registry), **kw)]
    return output


def test_required_new_figures_and_2way(forms):
    for subject, rows in forms.items():
        form = rows[0]
        assert form["approval"] is False and form["status"] == "audit_pending"
        assert form["past_similarity"] == "not_certified"
        for major in form["majors"]:
            for part in major["parts"]:
                assert part["gates_passed"] is True
                assert validate_explanation2way(part["explanation2way"],
                    expected_kind=major["source_type"], correct_index=part["answer_index"])
        if subject != "law":
            family = "transient" if subject == "theory" else "sending"
            picked, = [m for m in form["majors"] if m["family"] == family]
            assert picked["parts"][0]["svg"]
            assert all("（ア）" in c["text"] and "（イ）" in c["text"] for c in picked["parts"][0]["choices"])
            with pytest.raises(ValueError, match="INFEASIBLE"):
                route.assemble(subject, form["majors"], previous={family}, required_comparison=family)


def test_knowledge_missing_corrections_holds():
    registry, drafts = samples("law")
    with pytest.raises(ValueError, match="reviewed knowledge corrections"):
        route.generate("law", seed=1, as_of=DATE, registry=registry, drafts=drafts, knowledge_corrections={})


def test_v26_python_to_private_cas(forms):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is needed to check Worker projection")
    script = r"""
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {buildV26OwnerPack} from './online/v26-personal-build.mjs';
const shapes=JSON.parse(await readFile('./online/completion-shapes.json'));
const theory=JSON.parse(await readFile('./online/theory-shape.json'));
const owner={schema:2,personal:{purpose:'denken3-owner-only-v1'},courses:[theory,shapes.power].map(rules=>({mode:'D',rules}))};
const ownerBytes=Buffer.from(JSON.stringify(owner,null,2));
const catalog=createHash("sha256").update(ownerBytes).digest("hex");
const body=[]; for await(const bytes of process.stdin) body.push(bytes);
const source=Buffer.concat(body);
const grant={ownerBytes,catalog,source,until:Math.floor(Date.now()/1000)+300,
  review:{scope:'owner-personal-only',sourceSha256:createHash('sha256').update(source).digest('hex')}};
let outcome;
for(const [subject] of Object.entries(JSON.parse(source))){
  const only=Buffer.from(JSON.stringify({[subject]:JSON.parse(source)[subject]}));
  try {await buildV26OwnerPack({...grant,source:only,review:{...grant.review,sourceSha256:createHash("sha256").update(only).digest("hex")}});}
  catch(error){throw new Error("projection failed: "+subject,{cause:error});}
}
outcome=await buildV26OwnerPack(grant);
const {config,objects}=outcome;
assert.deepEqual(Object.keys(config.releases),['law','power','theory']);
assert.equal(objects.size,18+17+13+6);
await assert.rejects(buildV26OwnerPack({...grant,review:{...grant.review,sourceSha256:'b'.repeat(64)}}));
const copy=JSON.parse(source);
delete copy.law[0].majors[0].parts[0].explanation2way;
const tampered=Buffer.from(JSON.stringify(copy));
await assert.rejects(buildV26OwnerPack({...grant,source:tampered,review:{...grant.review,
  sourceSha256:createHash('sha256').update(tampered).digest('hex')}}));
"""
    completed = subprocess.run([node, "--input-type=module", "-e", script],
        cwd=Path(__file__).resolve().parents[1], input=json.dumps(forms, ensure_ascii=False),
        encoding="utf-8", capture_output=True, check=False,
        env={**os.environ, "PYTHON": sys.executable})
    assert completed.returncode == 0, completed.stderr
