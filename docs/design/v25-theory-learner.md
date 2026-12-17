# Theory practice: learner projection and isolated verification

The ordinary theory-bank CLI creates the learner projection. The explicit
`--legacy-audit` flag retains the old debug-format replay for audit comparisons.
The review JSON contains solver evidence and the key; **never** serve this whole
file to a learner. An isolated shell adapter must project published data only
and allow the existing scorer to disclose the key and explanation after submit.

- Learner Japanese describes the topology, known conditions, and requested
  physical quantity. Conventional symbols are shared with the Schemdraw
  topology. SVGs do not need duplicated numerical legends or debugging
  attributes; the learner statement owns exact givens once.
- Givens remain exact. Five answer labels use engineering prefixes and
  three significant digits; complex answers use a shared unit with
  `a ± jb`. Both numerical equivalence and near-equivalence are assessed
  after conversion of the displayed quantities back to the target's base unit.
  The near-equivalence rule is a conservative authoring choice, not an
  official 電験三種 rule.
- A blind solver taking only the learner statement and its five public choices
  parses the presented labels and givens. It reconstructs physical equations
  without a key or hidden parameters and matches exactly one displayed choice.
  The author verification path is retained and checked separately.
- Validation uses an owner-only restored corpus; no original question text is
  written to the generated bank or source control. Citation counts indicate
  overlap of language, not calibrated difficulty or semantic originality.
- Perform start, answer, submit, score, and review tests under temporary local
  bindings only. Do not promote a synthetic test approval or fixture, upload
  private R2/D1, deploy a Worker, change sharing, or integrate FSRS.

Reproduce the learner output with the existing v2.5 dependency environment:

```sh
python -m denken3.engine_foundation.theory_bank \
  --seed 20261218 --count 27 \
  --corpus /private/theory-corpus.jsonl \
  --corpus-sha256 <expected-sha256> \
  --private-output /private/learner-theory-bank.json
V25_REQUIRE_ALL=1 python -m pytest -q tests/test_v25_*.py
(cd online && npm test)
```
