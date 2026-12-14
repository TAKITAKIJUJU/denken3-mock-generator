# F02–F04: Optional offline solver lab (stage 2)

These are **mechanical test fixtures, not a new production validator**. No real questions, rights, independent educational approvals, Cloudflare connection, GitHub Actions, API keys or billable calls. There is no worker-side import, automatic installation, or dependency change in the existing Python environment.

## What runs

- **Lcapy 1.26**: isolated fixed, synthetic passive netlists (not user-supplied input); orientation of a resistive branch including reversed reference, RC capacitor voltage, RL inductor current, RLC Laplace/time-domain behavior. Assert symbolic equality, electrical quantity units, initial/steady state or exact transfer behavior as applicable. Lcapy uses modified nodal analysis in its own upstream `lcapy/mna.py`; agreement with our MNA is correlated evidence, **not an independent derivation or permission to approve**. The closed-form fixture assertions are only fixture oracles. Do not pass arbitrary external strings or netlists to this tool.
- **OR-Tools 9.14.6206 CP-SAT**: a small fake one-form joint discrete selection / subgroup and score optimization. Real solver outputs for optimality, early stop at a feasible nonoptimal incumbent, conflicting constraints, zero-time unknown, and invalid duplicate hints; solution data read only if available. For maximization the returned best bound is *an upper bound*, not the incumbent. Infeasibility on a fixed fixture does not prove minimality of a conflict set. CPU solver: one thread, toy bounds, not a production deadline. A PASS means feasibility of that model only; never bank approval.
- A coexistence smoke imports previously verified NumPy/SciPy/NetworkX/RapidFuzz and checks a small numeric solve, graph property and exact string matching in the **same** clean environment. It does not repeat all former adapter tests. Previously passing production Python/Node locks, rebuild and regressions are unchanged. This lab runs as a *separate interpreter*, not a global pip overlay. Do not infer compatibility on ARM, actual Android, Windows, macOS, Workers, other Python series, or a combined installation with unrelated production dependencies.

## Reconstruct (CPython 3.12, Linux x86-64 / glibc; no remote jobs)

```sh
cd tools/bank-foundation/stage2/oss
python3.12 rebuild.py --fetch /tmp/denken-stage2-wheelhouse /tmp/denken-stage2-check
# Later from a warm wheelhouse, no network; target must not already exist:
python3.12 rebuild.py /tmp/denken-stage2-wheelhouse /tmp/denken-stage2-clean
python3.12 run-fixtures.py /tmp/denken-stage2-clean/bin/python
python3.12 test-guards.py
MPLBACKEND=Agg OPENBLAS_NUM_THREADS=1 /tmp/denken-stage2-clean/bin/python -I bridge-check.py ../../adapters/adapters.py
```

Initial fetch is from pinned HTTPS PyPI files only. Requires curl, Python venv / ensurepip, and sufficient temporary disk space. The script checks all hashes, uses `pip --isolated --no-index --only-binary=:all: --require-hashes`, and runs `pip check`. Offline wheelhouse is not part of Git. Do not merge the optional lock into production. On missing wheel, unsupported platform, mismatched derived hash, corrupt dependency, failed fixture or changed solver status, stop; never downgrade a HOLD. Delete a previously failed *disposable* target yourself or choose a fresh path.

**Lcapy packaging caveat.** Official wheel metadata unconditionally requires `importlib`. Python's built-in module alone does not satisfy pip metadata. Do not ignore this dependency, replace stdlib or install the Python-2 backport code. The verified [upstream importlib 1.0.4 release](https://pypi.org/project/importlib/1.0.4/) explicitly specifies an empty package list on Python >=3.1. `rebuild.py` builds the **unaltered SHA-pinned release source** using pinned setuptools 80.9.0, wheel 0.45.1, packaging 26.4 in a disposable isolated interpreter with fixed timestamp and no dependency downloads. Its wheel is required to contain **only .dist-info**, and its locally reproduced SHA is checked. Then pip resolves the real dependency, and stdlib origin is verified. The deprecation warning from setup.py is expected. This workaround is release-specific; do not reuse for arbitrary packages.

## Sources, rights and execution boundary

- Official distribution metadata and exact wheel download URLs, hash, bytes, Python metadata and license declaration (may be missing upstream) are in `wheels.json`; full notices are included in upstream wheels. Read upstream notices before any future bundling/redistribution, particularly native transitive libraries. This repository contains only code, hashes and evidence; no vendor binaries or upstream wheel contents.
- [Lcapy release](https://pypi.org/project/lcapy/1.26/), [Lcapy circuit documentation](https://lcapy.readthedocs.io/en/latest/circuits.html), [upstream license](https://github.com/mph-/lcapy/blob/master/LICENCE). Wheel classifier LGPL v2 or later; use isolated/discrete process and retain upstream license and attribution if redistributed. No graphical rendering, TeX installation or GUI required for these fixtures.
- [OR-Tools release](https://pypi.org/project/ortools/9.14.6206/), [CP-SAT status semantics](https://developers.google.com/optimization/cp/cp_solver), [upstream Apache-2.0 license](https://github.com/google/or-tools/blob/stable/LICENSE).
- Required optional adapters' prior licenses: NumPy, SciPy, NetworkX BSD-3-Clause; RapidFuzz MIT. Bundled BLAS/LAPACK/native dependencies carry their own terms; package-level license does not replace those.

## Recorded results / resume

- Single clean offline rebuild: 43 exact upstream wheels (134,346,118 bytes) + 1 exact sdist-derived metadata wheel = 44 runtime-lock entries; baseline four are included, not newly claimed. On-disk disposable venv ~630 MiB; clone neither that directory nor the large wheelhouse. `closure-manifest.json` points to the exact upstream wheel records and local-source provenance. Full second install does not need PyPI.
- The previous provisional Lcapy adapter attempted `float()` on a wrapped impedance, and failed **only when run against the real package**. `stage1-lcapy.patch` adds ohm validation and reads the exact SymPy magnitude prior to numeric conversion. Source hash after fix is pinned in `bridge-check.py`; updating the adapter later requires explicit review. All six existing stage-1 adapters exercised against these real binaries in `bridge-evidence.json`. The selection fixture and graph similarity are mechanics, *not* full assessment.
- `solver-evidence.json`: actual five electrical fixture classes and all five CP statuses; objective + bound only with an available solution. `guard-tests.log`: five negative tests, including fabricated modules/traversal under the expected backport name, wrong source, wrong hash, and fail-closed status mapping. `rebuild-evidence.log`: pinned install results, pip check and repeatable local-wheel hash. `run-fixtures.py --seconds 60` returns HOLD on timeout, not conditional PASS.
- Not tested: arbitrary learner inputs, content admission, Android, other native architectures, external CI, large optimization runs, actual exam difficulty. No remote publish. All fixtures and logs intentionally omit real examination content.
