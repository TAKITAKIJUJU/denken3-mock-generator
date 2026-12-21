"""NB08a synthetic runner tests. No private problem, transcript or credentials."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tools import nb08a_run as nb


def test_cpu_notebook_all_default_cells():
    root = Path(__file__).resolve().parents[1]
    code = """
import json
from pathlib import Path
n=json.loads(Path('colab/nb08a_track_a_v2_compare.ipynb').read_bytes())
ctx={}
for c in n['cells']:
    if c['cell_type'] == 'code':
        assert c['outputs'] == []
        exec(compile(''.join(c['source']), '<NB08a CPU synthetic>', 'exec'), ctx)
"""
    ran = subprocess.run([sys.executable, "-B", "-c", code], cwd=root, check=True, capture_output=True, timeout=30)
    result = json.loads(ran.stdout)
    assert result == {
        "complete": True, "done": 3, "total": 3, "mode": "DRY_RUN_CPU",
        "counts": {"PASSED": 1, "HUMAN_REVIEW_ONLY": 1, "HOLD": 1},
        "resume": True, "network_filter": True,
    }


@pytest.mark.parametrize("message,finish,thinking", [
    ({"content": "{} <think>private</think>"}, "stop", True),
    ({"content": "{} </think>"}, "stop", True),
    ({"content": "{}", "reasoning_content": "synthetic"}, "stop", False),
    ({"content": "{}"}, "length", True),
    ({"content": "{}", "tool_calls": ["synthetic"]}, "stop", False),
])
def test_no_unseparated_or_partial_final(message, finish, thinking):
    with pytest.raises(nb.Hold, match="UNSEPARATED_OR_INCOMPLETE_FINAL"):
        nb.final_content({"choices": [{"message": message, "finish_reason": finish}]}, thinking)


def test_thinking_is_not_part_of_return_value():
    message = {"content": '{"hold":true}', "reasoning_content": "synthetic only"}
    assert nb.final_content({"choices": [{"message": message, "finish_reason": "stop"}]}, True) == '{"hold":true}'


@pytest.mark.parametrize("config", [[1], {"invalid": ["old_hold"]}, {"synthetic:driver:1": ["easy"]}])
def test_retry_requires_pinned_flag(config):
    row, _, _, _ = nb.synthetic_fixture()
    packet = {"schema": nb.INPUT_SCHEMA, "rows": [row], "flags": config}
    with pytest.raises(nb.Hold, match="RETRY_TAG_SCHEMA"):
        nb.unpack_inputs(packet, None, 1)


def test_existing_hold_not_reopened():
    row, _, _, _ = nb.synthetic_fixture()
    row["id"] = "A:test:opamp_noninv:iin"
    assert nb.decide(row, None, ["old_hold"], lambda *_: pytest.fail("unexpected call")) == (
        "HOLD", ["UNCHANGED_EXISTING_HOLD"], None, 0,
    )


def test_wrong_adjusted_claim_is_only_manual():
    row, witness, claims, draft = nb.synthetic_fixture()
    claims["claims"]["exam"][0]["value"] = "0"
    attempt = []

    def fake(system, _payload, thinking):
        attempt.append(thinking)
        return nb.canonical(draft if system == nb.SYSTEM else claims).decode()

    status, errors, fallback, num = nb.decide(row, witness, [], fake)
    assert status == "HUMAN_REVIEW_ONLY" and errors and fallback and num == 1
    assert attempt == [False, False]
    assert fallback["quality_checks"]["independent_numerical_or_editorial_validation"] is False


def test_dimensionless_and_missing_reference_unit_are_preserved():
    row, witness, _, _ = nb.synthetic_fixture()
    row["reference_unit"] = ""
    witness["reference_unit"] = "1"
    assert nb.witness_projection(witness, row)["output_unit"] == "1"
    row["reference_unit"] = "V"
    with pytest.raises(nb.Hold, match="WITNESS_SOURCE_MISMATCH"):
        nb.witness_projection(witness, row)


def test_pinned_checkpoint_rejects_changed_plan_or_entry(tmp_path):
    row, _, _, draft = nb.synthetic_fixture()
    runtime = {"backend": "synthetic"}
    a = [row], {}, {}, "a" * 64, None, tmp_path
    nb.execute(*a, runtime, lambda *_: nb.canonical(draft).decode())
    no_infer = lambda *_: pytest.fail("unexpected reevaluation")
    with pytest.raises(nb.Hold, match="CHECKPOINT_PLAN_MISMATCH"):
        nb.execute(*a, {"backend": "new"}, no_infer)
    cp = tmp_path / "checkpoint-000.json"
    corrupted = json.loads(cp.read_bytes())
    corrupted["candidate"]["input_sha256"] = "b" * 64
    cp.write_bytes(nb.canonical(corrupted))
    with pytest.raises(nb.Hold, match="CHECKPOINT_CORRUPTED"):
        nb.execute(*a, runtime, no_infer)


def test_no_write_via_redirected_runs(tmp_path):
    src = tmp_path / "clean"
    src.mkdir()
    link = tmp_path / "link"
    link.symlink_to(src, target_is_directory=True)
    with pytest.raises(nb.Hold, match="UNSAFE_DIRECTORY_PATH"):
        nb.execute([], {}, {}, "a" * 64, None, link / "bypass", {}, lambda *_: "")
    assert not list(src.iterdir())


def test_model_switch_only_covers_three_fixed_options():
    assert nb.DEFAULT_MODEL == "qwen38_27b_q8"
    assert {name for name in nb.MODEL_PINS} == {"qwen38_27b_q8", "qwen36_27b_q8", "qwen36_35b_a3b_q4"}
    for repo, rev, filename, sha in nb.MODEL_PINS.values():
        assert repo.startswith("ggml-org/Qwen")
        assert len(rev) == 40 and filename.endswith(".gguf")
        assert nb.SHA.fullmatch(sha)
