# v2.5 theory candidate bank (isolated, not a release)

This opt-in CLI emits synthetic review candidates, including answers and HOLD
records. Never feed the output to a student endpoint, a release manifest, or
the public repository. Do not run it against production data/bindings. No
FSRS or history updates are involved.

Use Linux CPython 3.12 with the pinned theory environment described in
[v2.5 theory setup](v25-theory-foundation.md).

```sh
python -m denken3.engine_foundation.theory_bank \
  --seed 20261218 --count 27 \
  --corpus /private/theory-corpus.jsonl \
  --corpus-sha256 <expected-sha256> \
  --private-output /private/new-theory-bank.json
V25_REQUIRE_ALL=1 python -m pytest -q tests/test_v25_*.py
(cd online && npm test)
```

The corpus is restricted input, not generated output. Each line contains
a unique active exam-position ID, a restored stem and optionally subprompts.
Use a reviewed reconstruction of all 579 active Theory positions. The
comparison digest is included in evidence but does not replace a provenance
review. The loader refuses incomplete corpora. Re-use phrases from actual
exams are **never** written into generated output.

* Authoring uses exact parameter ratios with SI units and separate, constrained
  circuit topologies. Lcapy validates sampled circuit models. The blind solver
  receives only the published topology, conditions and five options; it checks
  that the visible givens and typed assertion agree before solving branch and
  node equations again. It never receives the key, formulas or explanation.
* Option labels are exact six-significant-digit half-even display projections.
  Coincident wrong candidates are discarded before composing five choices.
  If there are fewer than four distinct wrong labels, the question is HOLD.
* Similarity thresholds are explicit (85 against the prior corpus; 92 against
  already accepted candidates). Both compare normalized learner prose, not
  just the changed numerical givens. Originality, semantics and exact circuit
  isomorphism are separate decisions. HOLD counts are not excluded from the
  generated total. The all-pairs score includes both held and accepted items.
* CP-SAT compiles five accepted candidates per domain or returns no complete
  set. It constrains repetition, topology and requested quantity coverage,
  and answer positions. No production catalog or exam attempt is touched.
* Browser layout tests inspect actual vector diagrams and selectable HTML
  choices; Chromium 360×780 is not an Android device certification.
