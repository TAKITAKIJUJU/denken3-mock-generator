# CP25 past explanations — isolated candidate (not release approval)

Base CP23 `265d39808545aabad57b432d74d895f5d40ec140`. This branch is intentionally separate from `v2.5/engine-foundation`; do not merge or deploy before formal review.

- A01: unequal-maximum sitting history uses 「合格ライン未満」, not an unconditional 60-point label.
- Past-only detail is opt-in through `--past-explanation-pin` on the verified CP23 two-mode owner production frame, with separate independent admission. No pin by default. Never treat the candidate index as approved.
- The immutable content-addressed index and per-major typed explanation payload use private R2 prefix `cbt/private-past-explanations/v1/`. Index identity binds catalog+archive or exact catalog members, actual question and part, points, accepted ordinals, and same payload hash for every part of a major. Only current active records and selected parts can be served. Legacy scoring-retired forms remain answer-only.
- Only the owner-scoped, already committed completed attempt can request the read-only detail API. It does not write D1, grade, snapshot, R2 or history. The normal review keeps its verdict-only fields; the availability flag is added only after submission.
- The browser builds allowlisted HTML/MathML/SVG elements with DOM APIs, not raw HTML. No remote asset, external link, inline script, event handler or CSS from a payload. Raster input is restricted to bounded embedded PNG/JPEG/WebP. SVG marker IDs are scoped. Malformed/missing/hash-mismatched payload fails closed. The existing Track A route stays retired; original mock code unchanged.
- Source extraction, source rights/provenance, recovered figures, per-problem mathematical review, content draft hashes and test evidence are in the separate owner-private CP25 Drive artifact, not in Git. The typed source draft is explicitly `candidate-not-admitted`. Independent specialist review and formal STEP 5B are prerequisites for producing an approved index/payload and pin, not satisfied by the code or these unit tests.

Mandatory before production: actual full Python/Node/API/regression, independent approved fixed candidate, Android actual device, full legacy rollback/sync/passkey, backup/readback and unchanged 23 bindings, no existing R2 overwrites. Never restore old D1 over live D1. No NB09 or original-mock authoring changes.
