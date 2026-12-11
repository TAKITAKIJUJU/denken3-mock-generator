import json
import re

import pytest

from denken3.audit import BlindResponse
from denken3.catalog.checkpoint import sha256_file
from denken3.theory.__main__ import intake
from denken3.theory.explanation_review import review_pack
from denken3.theory.fixed import prepare
from denken3.theory.release import load_items


def test_private_explanation_pack_matches_frozen_inputs(tmp_path):
    candidate = tmp_path / "candidate"
    prepare(candidate, revision=4)
    workspace = json.loads((candidate / "review-workspace.json").read_bytes())
    items = load_items(candidate)
    responses = [BlindResponse(
        question=record["question"], audit_input_hash=record["audit_sha256"],
        independent_answer=[next(n for n, c in enumerate(part.choices, 1) if c.id == part.answer)
                            for part in items[record["item"]].parts],
        reasoning="<script>fixture</script>", confidence="high", defects=[],
    ) for record in workspace["inputs"]]
    receipt = tmp_path / "receipt"
    reports = intake(candidate, responses)
    receipt.write_text(json.dumps(reports))
    freeze = tmp_path / "freeze"
    freeze.write_text(json.dumps({
        "revision": 4, "inputs": workspace["inputs"],
        "html_sha256": sha256_file(candidate / "blind.html"),
        "workspace_sha256": sha256_file(candidate / "review-workspace.json"),
    }))
    html = review_pack(candidate, receipt, freeze)
    assert html.count("現行解説") == 22 and html.count("前回の独立解法") == 18
    assert len(set(re.findall(r"<code>([0-9a-f]{64})</code>", html))) == 40
    assert "<script>" not in html and "&lt;script&gt;fixture" in html
    answer = reports["Q1"]["response"]["independent_answer"][0]
    reports["Q1"]["response"]["independent_answer"][0] = answer % 5 + 1
    receipt.write_text(json.dumps(reports))
    with pytest.raises(ValueError, match="independent response disagrees"):
        review_pack(candidate, receipt, freeze)


def test_revised_explanations_are_separate_from_frozen_answers():
    from denken3.exam import VerifiedItem, explanation
    from denken3.theory.generate import generate
    from denken3.theory.teaching_revision import revise
    from denken3.verify import verify

    targets = {
        "symbolic-gap-ratio": 0, "rc-trace-comparison": 0, "carrier-completion": 0,
        "ideal-circuit-statements": 0, "delta-identify-reconnect": 0, "summing-amplifier-limit": 1,
    }
    for seed in (20250831, 731, 2670):
        for family, index in targets.items():
            item = generate(family, seed, revision=4)
            original = item.model_dump_json()
            entry = VerifiedItem(item, verify(item, {}))
            part = item.parts[index]
            old = explanation(entry, part)
            revised = revise(item, part, old)
            assert item.model_dump_json() == original
            assert old != revised and len(set(revised["rationales"])) > 1
