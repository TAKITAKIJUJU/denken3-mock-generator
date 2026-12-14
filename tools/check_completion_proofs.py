"""Run in an isolated frozen checkout: PYTHONPATH=. python -B tools/check_completion_proofs.py

Compare the per-candidate Z3 allocation change with a new context per proof.
This operator-only assay uses the archived synthetic replay inputs. It does
not touch a live DB, write packets, authorize materials or measure Worker CPU.
"""
from contextlib import nullcontext
from hashlib import sha256
import json
from time import monotonic, process_time
from unittest.mock import patch

from denken3 import completion_runner as runner
from denken3.knowledge import logic


def measure(work, isolated):
    counts = {"fresh_solvers": 0, "checks": 0}
    old_init, old_check = logic._Solver.__init__, logic._Solver.check

    def init(solver, *args, **kwargs):
        counts["fresh_solvers"] += 1
        old_init(solver, *args, **kwargs)

    def check(solver, *args):
        counts["checks"] += 1
        return old_check(solver, *args)

    arena = logic.isolated_proof_arena if isolated else nullcontext
    wall, cpu = monotonic(), process_time()
    with (patch.object(logic, "isolated_proof_arena", arena),
          patch.object(logic._Solver, "__init__", init), patch.object(logic._Solver, "check", check)):
        artifacts, outcome = runner._render(work)
    elapsed, seconds = monotonic() - wall, process_time() - cpu
    summary = {**counts, "outcome": outcome, "outputs_sha256": runner.digest(
        {name: sha256(value).hexdigest() for name, value in artifacts.items()})}
    print(json.dumps({"runner": work.code, "subject": work.subject, "arena": isolated,
                      "elapsed_s": round(elapsed, 3), "cpu_s": round(seconds, 3), **summary}), flush=True)
    return summary


def main():
    version = runner.version()
    for subject, seed, solvers in [("power", 92990985, 480), ("law", 1818412114, 310)]:
        work = runner.Work(job="f600e8b9-4f16-47ac-a6dd-07c7dd0dba80", subject=subject, seed=seed,
                           kind="variant", catalog="1"*64, code=version)
        control = measure(work, False)
        candidate = measure(work, True)
        if (control != candidate or candidate["fresh_solvers"] != solvers or
                version != runner.version()):
            raise SystemExit("review comparison mismatch")


if __name__ == "__main__":
    main()
