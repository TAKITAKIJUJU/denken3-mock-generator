# C: offline numeric mutation and display-only checks

A draft producer, not a trust or release service. Does not modify deployed
code, learner data, approved packets, approval keys, D/E/F stock or original
catalog. The scope is a single-part hydropower family. Knowledge/law and
dependent/optional B slots are unsupported and remain on HOLD.

## Run and resume

    python -m denken3.c_mutation DB MANIFEST MANIFEST_SHA256 PRIVATE_OUTPUT --seconds 30 --attempts 64

Use a private 0700 output directory. The manifest is a JSON list. Per entry:
sitting, number, family, modes, seeds, topics, spec and absolute paths source,
ledger, packet, each with a corresponding raw *_sha256 field. Source is a
vetted opened-style source evidence object (or a list with exactly one
matching row) with a typed parameterSpec mapping independently compared with
the official paper. The map is not deduced from OCR or legacy solutions.

The runner checks the official packet/ledger frame, source pins and exact mapped
input. Only whitelisted, structured generation parameters cross into the
generator. The ten AI-authored analysis fields are read from the pinned DB and
reduced to bounded untrusted topic leads and explicit editorial review tasks.
They are never executable constraints or answer evidence. A mention, including
a negated mention, is not a verified fact. Unmatched phrases are not synthesized.

Each immutable result is bound to content and code version. Re-run the same
manifest to reuse intact matching outputs. Increase wall budget to continue
timed-out work; changing generation attempts, source evidence, mapping or seed
changes the relevant identity. The wall deadline is cooperative for bounded
generation, not OS process isolation.

## Integration

1. Read private plan.json, blind.json and machine-check.json. The display solver
   gets only the existing c_producer.projection fields.
2. Review the paired-choice W_NONSINGLE_REVIEW when present. A machine match
   does not clear it. Technical/editorial and rights reviews are still required.
3. An opened.json payload can be given to existing c_workflow.prepare. Keep its
   source packet/ledger and separately transcribed pinned official key. The
   workflow request may set reviewPairedNumeric=true to route the sole
   W_NONSINGLE_REVIEW warning to blind review instead of revise (default
   unchanged). The warning is retained, proof reuse is unchanged, and no
   formal admission is granted by the flag or machine check.
4. Preserve official A/B structure, scoring paths and old edition pointers.
   Do not implicitly merge generated slots into an approved exam.

To expand to the next family, implement a bounded typed planner and generator,
a separate display parser and solver, exact-source cases and injected defect
tests. Keep real inputs and editorial evidence privately out of Git. See the
private handoff for source mapping, measurements, evidence and limits.
