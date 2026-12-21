# NB08A: Track A clarification pilot (20 cases)

This is a standalone rehearsal, not a publication pipeline. It never edits NB08,
NB09, the engine's answers, the live site, or the original journal. Do not run
this in the same Colab runtime as NB08. Wait for NB08 to finish if sharing quota.

## Start
1. Use a **new** A100 40 GB Colab runtime. Open `nb08a_track_a_v2_compare.ipynb`.
   A first pass with `DRY_RUN = True` can run on CPU, uses synthetic fixtures,
   and does not need Drive or a model.
2. In the independent user-owned folder `MyDrive/denken3_v4_colab_outputs/
   nb08a_track_a_v2_compare/`, keep the issued `inputs.json` (20 exact replay
   rows), `legacy_track_a.json` (selected old journal entries in their original
   identity and hash), `witnesses.json`, `pins.json`, and verification/compare
   scripts. These are separate from the old notebook's files. The private
   inputs, witness and old drafts must not be committed, pasted into a public
   notebook, or logged.
3. Change `DRY_RUN = False`, keep `MODEL_KEY = "qwen38_27b_q8"`, and run all
   cells. Alternative presets are in the config cell. A run is batch size 1
   with a 6,144 token context. Only cases tagged complex, linked-B, or prior
   HOLD can retry with thinking enabled; thinking is never persisted.
4. Keep the same packet bytes, code and model for a restart. Per-row snapshots
   are written atomically. Changing pins for an existing run is rejected rather
   than mixing results. Use a separate preset for a different model.

## What a gate result means
- **PASSED**: exact, scalar source-bound numeric and unit checks; incorrect
  option math must reproduce its actual displayed label at the frozen
  precision. Steps and option reasoning in an accepted draft come from the
  independently authored evidence plus the checked claims, not arbitrary model
  prose. This is not blanket editorial approval.
- **HUMAN_REVIEW_ONLY**: schema-compatible draft for blind editorial review, not
  eligible for the merge preview. Unsupported complex/symbolic quantities and
  source rows without an applicable witness are not coerced into a scalar.
- **HOLD**: incomplete, conflicting or otherwise unsafe to use. It is not a
  replacement. The intentionally excluded zero-input route stays excluded.

## Compare without exposing model identity
Run the comparison scripts in the same private environment. Substitute the
private file paths below; never display their contents in notebook outputs.

```sh
python nb08a_compare.py prepare \
  --source inputs.json --legacy legacy_track_a.json \
  --candidates runs/qwen38_27b_q8/candidates.json --gates runs/qwen38_27b_q8/gates.json \
  --blind review.blind.json --mapping review.mapping.PRIVATE.json
```

The reviewer should only get the blind file, not the mapping, candidate journal
or a filename with a model name. Follow its rubric; record judgments in a new
private ballot. The source facts in the blind packet are for verification,
not for releasing to outsiders. A single-sided case (including an old HOLD)
can be inspected but is not a comparative win. Before previewing, obtain the
ballot's SHA-256 and pass it explicitly:

```sh
python nb08a_compare.py merge-preview \
  --source inputs.json --legacy legacy_track_a.json \
  --candidates runs/qwen38_27b_q8/candidates.json --gates runs/qwen38_27b_q8/gates.json \
  --blind review.blind.json --mapping review.mapping.PRIVATE.json \
  --review ballot.PRIVATE.json --review-sha256 "<approved ballot SHA-256>" \
  --output merge-preview.PRIVATE.json
```

This creates a separate, non-publishable review artifact. A tie, an unchecked
case, or weak factual evidence keeps the old version. Do not replace the old
journal with the preview or wire it to the live site.
