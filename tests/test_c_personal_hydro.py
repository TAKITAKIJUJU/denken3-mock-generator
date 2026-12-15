"""Synthetic regressions for compound options. No approval or private data."""
from copy import deepcopy
import json
import re
import time

import pytest

from denken3.c_mutation_engine import generate, verify_visible
from denken3.c_personal_hydro import verify_hydro
from denken3.c_producer import _screen, projection


def _fixture(cycle=True, change="inverse"):
    spec = (dict(gross_m=300, pump_m3s=70, gen_m3s=85, loss_percent=3.5,
                 pump_combined_pct=84, gen_combined_pct=90, gen_hours=6) if cycle else
            dict(gross_m=330, flow_m3s=75, loss_percent=4,
                 generator_pct=96, motor_pct=96, pump_pct=91, turbine_pct=91))
    q = generate("hydro", change, spec, 17, 128, time.monotonic()+30)["row"]
    q["number"] = 4
    part, = q["parts"]
    part["points"] = 5
    v, = json.loads(projection([dict(id="synthetic", subject="power", day=None,
                                     sitting="power:2044:first", row=q)]))
    return v, part


@pytest.mark.parametrize("cycle", [True, False])
@pytest.mark.parametrize("change", ["numeric", "inverse", "condition"])
def test_resolve_but_retain_compound_warning(cycle, change):
    v, part = _fixture(cycle, change)
    before = deepcopy((v, part))
    assert _screen(part, v["row"]["figure"])["warnings"] == ["W_NONSINGLE_REVIEW"]
    proof = verify_hydro(v, part)
    assert proof["rows"] == [all(cells) for cells in proof["cell_verdicts"]]
    assert len(proof["rows"]) == 5 and sum(proof["rows"]) == 1
    assert all(len(cells) == (4 if cycle else 2) for cells in proof["cell_verdicts"])
    assert proof["rows"].index(True)+1 == part["correct"]
    assert proof["alternatives"] == len(part["rationales"]) == 5
    assert proof["explanation_steps"] == len(part["lines"])
    assert (v, part) == before
    assert "approved" not in proof


@pytest.mark.parametrize("defect", ["duplicate", "no-solution", "stale-given", "units", "key",
                                    "wrong-factor", "operator", "reason-order", "missing-line",
                                    "feedback-cell", "hidden-extra", "wrong-distractor"])
def test_detect_bad_proof_or_unexplained_misconception(defect):
    v, part = _fixture()
    row = v["row"]
    shown, = row["parts"]
    key = part["correct"]-1
    bad = (key+1) % 5
    if defect == "duplicate":
        part["choices"][bad]["cells"] = part["choices"][key]["cells"]
    if defect == "no-solution":
        part["choices"][key]["cells"][0] = "0.1"
    if defect == "stale-given":
        row["figure"] = re.sub(r"<td>[0-9.]+</td>", "<td>999</td>", row["figure"], count=1)
    if defect == "units":
        part["columns"][1] = part["columns"][1].replace("kW", "MW")
    if defect == "key":
        part["correct"] = bad+1
    if defect == "wrong-factor":
        part["lines"][0] = re.sub(r"[0-9.]+", "0", part["lines"][0], count=1)
    if defect == "operator":
        part["lines"][-1] = part["lines"][-1].replace("÷", "×")
    if defect == "reason-order":
        part["rationales"] = part["rationales"][1:] + part["rationales"][:1]
    if defect == "missing-line":
        part["lines"].pop()
    if defect == "hidden-extra":
        part["notes"] = "unexpected"
    if defect == "wrong-distractor":
        # A wrong option is still wrong, but its explanation no longer fits.
        part["choices"][bad]["cells"][0] = "0.1"
    shown["choices"] = deepcopy(part["choices"])
    shown["columns"] = deepcopy(part["columns"])
    if defect == "feedback-cell":
        part["choices"][bad]["cells"][0] = "0.1"
    if defect in ("wrong-distractor", "feedback-cell"):
        assert verify_visible(v)["unique"]
    with pytest.raises(ValueError, match="hydro-combination-hold"):
        verify_hydro(v, part)
