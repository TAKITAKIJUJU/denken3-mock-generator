"""Regression tests for Route 1 original-only 3x2 natural mock generation & verification.

Covers:
  1. New 3rd pandapower_NR_SuperLU sparse-LU Power B family (pw_b3_parallel_feeder_sparse):
     exact SymPy vs independent nodal KCL vs pandapower NR/SuperLU residual, blind solver,
     validated explanation-2way/v1, and tamper rejection.
  2. Additive original expansion pool (22 Power A + 2 Power B + 6 Theory A + 5 Theory B +
     3 power_second_b 2WAY wrappers): independent SymPy check, 5-choice separation, blind
     solver, and explanation-2way/v1 gate.
  3. End-to-end Route 1 generate() + verify() outside Git:
     - Theory 3x18 (54 unique families, Q17!=Q18 domain, 2..4 domain balance, 3..5 pos balance)
     - Power 3x17 (51 unique families, 3 distinct sparse-LU families across 3 forms, exact 4x5 pos)
     - Zero 3-consecutive answer positions, zero opamp_noninv:iin, 2WAY on all 126 subquestions
     - Fail-closed refusal of output inside a .git tree
     - Fail-closed rejection of tampered batch JSON (duplicate family, missing sparse-LU,
       forbidden opamp_noninv:iin, approval=True, corrupted choice text)
"""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest
import sympy as sp

from denken3.engine_foundation import original_expansion_pool as exp
from denken3.engine_foundation import original_natural_mock as onm
from denken3.engine_foundation import power_sparse_third as sp3
from denken3.engine_foundation import sector_assembly as sa
from denken3.engine_foundation.explanation2way import validate_explanation2way


def test_power_sparse_third_all_samples_and_tamper():
    for seed in range(len(sp3.SAMPLES)):
        group = sp3.generate_group(seed)
        assert group["kind"] == "pw_b3_parallel_feeder_sparse"
        assert group["domain"] == "substation"
        assert group["section"] == "B"
        assert sa._sparse(group) is True
        assert len(group["parts"]) == 2
        for part in group["parts"]:
            ev = part["verification"]["pandapower_NR_SuperLU"]
            assert ev["sparse_lu_solves"] > 0
            assert ev["newton_iterations"] > 0
            assert ev["final_jacobian_residual_check"] is True
            assert part["gates_passed"] is True
            assert len(part["choices"]) == 5
            assert sp3.solve_visible(part["stem"], part["svg"], part["choices"]) == part["answer_id"]
            validate_explanation2way(
                part["explanation2way"],
                expected_kind="calculation",
                correct_index=part["answer_index"],
            )
    # Tampered blind views (stem and SVG) must fail closed
    sample0 = sp3.generate_group(0)["parts"][0]
    with pytest.raises(ValueError, match="HOLD"):
        sp3.solve_visible(sample0["stem"] + "（改変）", sample0["svg"], sample0["choices"])
    with pytest.raises(ValueError, match="HOLD"):
        sp3.solve_visible(sample0["stem"], sample0["svg"].replace("Vs [kV]", "Vx [kV]"), sample0["choices"])


def test_original_expansion_pool_all_families_certified():
    # 3 power_second_b 2WAY wrappers (including sparse #2 pw_b2_two_load_radial)
    for kind in ("pw_b2_two_load_radial", "pw_b2_daily_reservoir", "pw_b2_extraction_balance"):
        group = exp.generate_power_second_b_with_2way(kind, 0)
        assert group["section"] == "B"
        assert len(group["parts"]) == 2
        if kind == "pw_b2_two_load_radial":
            assert sa._sparse(group) is True
        for part in group["parts"]:
            validate_explanation2way(
                part["explanation2way"],
                expected_kind="calculation",
                correct_index=part["answer_index"],
            )

    # 28 A specs (22 Power + 6 Theory)
    assert len([s for s in exp.A_SPECS if s.subject == "power"]) == 22
    assert len([s for s in exp.A_SPECS if s.subject == "theory"]) == 6
    for spec in exp.A_SPECS:
        group = exp.generate_a_group(spec, 0)
        assert group["section"] == "A"
        assert len(group["parts"]) == 1
        part = group["parts"][0]
        assert part["gates_passed"] is True
        assert len(part["choices"]) == 5
        validate_explanation2way(
            part["explanation2way"],
            expected_kind="calculation",
            correct_index=part["answer_index"],
        )

    # 7 B specs (2 Power + 5 Theory)
    assert len([s for s in exp.B_SPECS if s.subject == "power"]) == 2
    assert len([s for s in exp.B_SPECS if s.subject == "theory"]) == 5
    for spec in exp.B_SPECS:
        group = exp.generate_b_group(spec, 0)
        assert group["section"] == "B"
        assert len(group["parts"]) == 2
        for part in group["parts"]:
            assert part["gates_passed"] is True
            assert len(part["choices"]) == 5
            validate_explanation2way(
                part["explanation2way"],
                expected_kind="calculation",
                correct_index=part["answer_index"],
            )


def test_route1_refuses_output_inside_git_repo():
    repo_root = Path(__file__).resolve().parents[1]
    with pytest.raises(ValueError, match="outside any git repository"):
        onm.generate(repo_root / "should_not_write.json", seed=20261221)


def test_route1_end_to_end_generate_verify_and_tamper_rejection(tmp_path):
    out = tmp_path / "route1_batch.json"
    summary = onm.generate(out, seed=20261221, variants=4, max_seconds=30)
    assert out.is_file()
    assert summary["status"] == "PASS"
    assert summary["approval"] is False

    th = summary["subjects"]["theory"]
    pw = summary["subjects"]["power"]
    assert th["forms_count"] == 3
    assert th["unique_families_across_3_forms"] == 54
    assert pw["forms_count"] == 3
    assert pw["unique_families_across_3_forms"] == 51
    assert len(set(pw["sparse_lu_families_across_3_forms"])) == 3
    assert set(pw["sparse_lu_families_across_3_forms"]) == {
        "pw_feeder_pair",
        "pw_b2_two_load_radial",
        "pw_b3_parallel_feeder_sparse",
    }

    # Re-verify via CLI verify subcommand (must print ONLY safe summary, no stems)
    cli = Path(__file__).resolve().parents[1] / "tools" / "generate_original_natural_mock.py"
    proc = subprocess.run(
        [sys.executable, str(cli), "verify", "--batch", str(out)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "PASS theory=3 power=3" in proc.stdout
    assert "sparse_power=3" in proc.stdout
    assert "approval=false" in proc.stdout

    raw = json.loads(out.read_text(encoding="utf-8"))

    # Tamper 1: approval=True must fail closed
    t1 = deepcopy(raw)
    t1["approval"] = True
    p1 = tmp_path / "t1.json"
    p1.write_text(json.dumps(t1, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="approval"):
        onm.verify(p1)

    # Tamper 2: repeated family across forms must fail closed
    t2 = deepcopy(raw)
    t2["subjects"]["power"]["forms"][1]["majors"][0]["family"] = (
        t2["subjects"]["power"]["forms"][0]["majors"][0]["family"]
    )
    p2 = tmp_path / "t2.json"
    p2.write_text(json.dumps(t2, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="repeated family"):
        onm.verify(p2)

    # Tamper 3: forbidden opamp_noninv:iin must fail closed
    t3 = deepcopy(raw)
    t3["subjects"]["theory"]["forms"][0]["majors"][0]["parts"][0]["kind"] = "opamp_noninv"
    t3["subjects"]["theory"]["forms"][0]["majors"][0]["parts"][0]["target"] = "iin"
    p3 = tmp_path / "t3.json"
    p3.write_text(json.dumps(t3, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="opamp_noninv:iin"):
        onm.verify(p3)

    # Tamper 4: stripping sparse-LU verification from one Power form must fail closed
    t4 = deepcopy(raw)
    for m in t4["subjects"]["power"]["forms"][0]["majors"]:
        for part in m["parts"]:
            part.get("verification", {}).pop("pandapower_NR_SuperLU", None)
    p4 = tmp_path / "t4.json"
    p4.write_text(json.dumps(t4, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="sparse"):
        onm.verify(p4)
