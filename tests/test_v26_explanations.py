"""Only original synthetic computations/text fixtures; no private release rows."""
import json
from random import Random
from subprocess import run
from shutil import which

import pytest

from denken3.engine_foundation.explanation2way import validate_explanation2way
from denken3.engine_foundation.v26 import diagrams, law_pairs
from denken3.engine_foundation.v26.explanations import knowledge_explanation, reading_explanation
from denken3.engine_foundation.v26.knowledge import Card, compose, validate
from tools.v25_theory_cbt_svg import project

DATE = "2026-04-01"
FORMULA_FIXTURES = {
    k: dict(kind="principle", publication="試験用の数値例", locator=law_pairs.RULES[k].locator if k in law_pairs.RULES else "fixture",
            version=law_pairs.RULES[k].version if k in law_pairs.RULES else "1", as_of=DATE, excerpt=v, scope="合成例", reviewer="fixture", status="verified")
    for k, v in diagrams.FORMULAS.items()
}


@pytest.mark.parametrize("subject,kind", [(s,k) for s, ks in diagrams.A.items() for k in ks])
def test_svg_reading_explanation(subject, kind):
    for seed in range(12):
        group = diagrams.reading(subject, kind, seed)
        [part] = group["parts"]
        view = validate_explanation2way(part["explanation2way"],
                                       expected_kind="calculation", correct_index=part["answer_index"])
        key = part["choices"][part["answer_index"]]["text"]
        assert key in part["rationales"][part["answer_index"]]
        assert len(part["rationales"]) == len(set(part["rationales"])) == 5
        assert len(view["detailed"]["steps"]) >= 2
        tampered = {**part, "answer_index": (part["answer_index"] + 1) % 5}
        with pytest.raises(ValueError, match="printed key"):
            reading_explanation(kind, diagrams._values(part["svg"]), tampered)
        assert key not in view["fast"]["look"]
        assert "data-quantity" not in project(part["svg"])
        assert part["choices"][part["answer_index"]]["id"] == part["answer_id"]
        if kind in ("sending", "transient"):
            assert all(c["text"].startswith("（ア）") and "（イ）" in c["text"] for c in part["choices"])


@pytest.mark.parametrize("kind", list(diagrams.FORMULAS))
def test_law_chain_explanation(kind):
    for seed in range(6):
        for variant in range(5):
            group = diagrams.facility(kind, seed, FORMULA_FIXTURES, DATE, variant=variant)
            assert group["dependency"]["rounded_verified"]
            for part in group["parts"]:
                validate_explanation2way(part["explanation2way"], expected_kind="calculation",
                                         correct_index=part["answer_index"])
                assert "data-quantity" not in project(part["svg"])
                assert part["status"] == "candidate" and part["gates_passed"]
                assert len(part["rationales"]) == 5
                assert part["choices"][part["answer_index"]]["text"] in part["rationales"][part["answer_index"]]


def test_worker_gate_checks_the_same_nine_families():
    if not which("node"):
        pytest.fail("Node is required to verify release schema parity")
    parts = [p for s, ks in diagrams.A.items() for k in ks for p in diagrams.reading(s,k,0)["parts"]]
    parts += [p for kind in FORMULA_FIXTURES for p in diagrams.facility(kind,1,FORMULA_FIXTURES,DATE)["parts"]]
    cmd = ["node", "--input-type=module", "-e", """
        import { requireTwoWay, inspectDisplayLabels } from './online/contracts.mjs';
        import { readFileSync } from 'node:fs';
        for (const p of JSON.parse(readFileSync(0,'utf8'))) {
          requireTwoWay(p.explanation2way,p.answer_index,'calculation');
          const rules = inspectDisplayLabels(p.choices.map(c => c.text), 'D');
          if (rules.errors.length) throw Error('invalid learner display');
        }"""]
    r = run(cmd, input=json.dumps(parts), text=True, capture_output=True)
    assert r.returncode == 0


@pytest.mark.parametrize("mode", ["correct", "incorrect"])
def test_knowledge_corrections_are_explicit_and_bound_to_displayed_facts(mode):
    facts = [
        dict(id=f"x{i}", text=f"合成の文{i}", truth=(i == 0) == (mode == "correct"),
             support="根拠", reason=f"合成の個別理由{i}")
        for i in range(5)
    ]
    card = Card(id="fixture", subject="power", domain="hydro", topic="fixture", mode=mode,
                stems=["正しいものを選べ。"], minutes=3, difficulty="basic", facts=facts,
                source=dict(FORMULA_FIXTURES["loss"], excerpt="根拠"))
    order = [f["id"] for f in facts]
    Random(1).shuffle(order)
    answer = order.index("x0")
    draft = compose(card, dict(stem_index=0, ordered_ids=order, answer_index=answer))
    [part] = validate(draft, {card.id: card}, as_of=DATE)["parts"]
    with pytest.raises(ValueError, match="corrections"):
        knowledge_explanation(card, part, {})
    fixes = {f["id"]: f"合成の訂正文{i}" for i, f in enumerate(facts) if not f["truth"]}
    bad = dict(fixes)
    false = next(f for f in card.facts if not f.truth)
    bad[false.id] = false.text
    with pytest.raises(ValueError, match="corrections"):
        knowledge_explanation(card, part, bad)
    new = knowledge_explanation(card, part, fixes)
    view = validate_explanation2way(new["explanation2way"], expected_kind="knowledge",
                                   correct_index=answer)
    assert view["choices"][answer]["correction"] == fixes.get("x0")
    assert new["answer_id"] == "x0" and len(new["distractor_reasons"]) == 4
    assert [j["correction"] for j in view["choices"]] == [fixes.get(fid) for fid in order]
