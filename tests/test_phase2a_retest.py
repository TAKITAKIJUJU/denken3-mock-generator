"""Reproducible isolated comparison. No private questions or production receipts."""
from dataclasses import replace
from hashlib import sha256
import random
from time import perf_counter
from unittest.mock import patch

from ortools.sat.python import cp_model
import pytest
import sympy as sp

from denken3.engine_foundation import form_guard, natural_multiform
from denken3.engine_foundation import full_families, power_calc
from denken3.engine_foundation.twoway_calculation import project_calculation_2way
from test_phase2a_mutations import test_hold_cannot_be_released as check_hold
from test_v25_calc_2way import theory, power
from test_v25_mixed_assembly import _stock, _solve, _evidence

SEEDS = (45137931, 45137937, 45137943)


def compare(subject, seed):
    rows, notes, targets = _stock(3, subject)
    rng = random.Random(seed)
    perm = rng.sample(range(1, 6), 5)
    for i, row in enumerate(rows):
        positions = tuple(perm[n-1] for n in row.stock.field_positions)
        rows[i] = replace(row, stock=replace(row.stock, field_positions=positions))
        notes[i]["binding_sha256"] = rows[i].binding_sha256
    evidence = _evidence(rows, notes, targets, fixed=0)
    rng.shuffle(rows)
    by_key = {row.stock.key: row for row in rows}
    original = natural_multiform._run
    fingerprints = []
    times = {}

    def timed_run(model, seconds):
        fingerprints.append(sha256(model.Proto().SerializeToString()).digest())
        if workers == 1:
            return original(model, seconds)
        solver = cp_model.CpSolver()
        solver.parameters.random_seed = 0
        solver.parameters.num_search_workers = workers
        solver.parameters.max_time_in_seconds = seconds
        solver.parameters.linearization_level = 1
        solver.parameters.symmetry_level = 2
        solver.parameters.cp_model_presolve = True
        return solver, solver.status_name(solver.solve(model))

    # Alternate run order to reduce start-up bias. The candidate is benchmark-only.
    for profile in (("before", "trial", "after") if seed % 4 == 3
                    else ("trial", "before", "after")):
        workers = 4 if profile == "trial" else 1
        with patch.object(natural_multiform, "_run", timed_run):
            start = perf_counter()
            result = _solve(rows, targets, evidence, max_seconds=30)
            times[profile] = perf_counter() - start
        assert result["state"] == "FEASIBLE" and result["approval"] is False
        forms = result["forms"]
        assert len(forms) == 3 and not any(f["fixed"] for f in forms)
        keys = [key for f in forms for key in f["keys"]]
        assert len({by_key[k].stock.family for k in keys}) == len(keys)
        audit = result["structure_audit"]
        assert all(a["state"] == "REVIEW" for a in [*audit["forms"], audit["portfolio"]])
        assert all(len(f["keys"]) == form_guard.SUBJECT_SIZE[subject] for f in forms)
        if profile == "before":
            baseline = keys
        if profile == "after":
            assert keys == baseline
    assert len(fingerprints) == 3 and len(set(fingerprints)) == 1
    return times


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("subject", ["theory", "power"])
def test_unseen_profiles(subject, seed):
    times = compare(subject, seed)
    print(f"{subject} {seed} before={times['before']:.4f} trial={times['trial']:.4f} after={times['after']:.4f}")


@pytest.mark.parametrize("seed", SEEDS)
def test_calculations_and_hold(seed):
    rng = random.Random(seed)
    fields = 0
    for kind, (_, _, grid) in full_families.SPEC.items():
        index = rng.choice((0, 1, -1))
        raw = tuple(column[index] for column in grid)
        expected = full_families._reference(kind, raw)[0]
        assert sp.simplify(expected - full_families._author(kind, raw)[0]) == 0
        project_calculation_2way(theory(kind, raw))
        fields += 1
    for kind, family in power_calc.F.items():
        raw = rng.choice(family.samples)
        for i in range(len(family.prompts)):
            part = power(kind, raw, i)
            k, j, _, params = power_calc._parse({name: part[name] for name in ("stem", "choices")})
            expected = power_calc._balance(k, j, params)
            assert sp.simplify(expected - power_calc._author(kind, raw)[0][i]) == 0
            project_calculation_2way(part)
            fields += 1
    check_hold()
    print(f"{seed} calculation_fields={fields} hold_verified=1")
