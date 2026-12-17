# v2.5: Power/Law knowledge candidate intake

This is an isolated authoring/review interface. It does not register or publish
a question, update a HOLD decision, or use a production binding.

1. Load the decision table (v1) and the knowledge pack (v2) using the local
   bounded JSON loaders. Input is data; no expressions or fetches are executed.
2. From a separate review channel obtain the exact gate/rule digests, dated
   primary document bytes, a source locator, and an evidence receipt. It must
   identify exactly one correct option and reject the other four. Check legal
   scope, effective date and material exceptions before producing the receipt.
   Never generate trust or evidence flags from the same incoming pack. Source
   hashes bind bytes, not authorship, so acquire source bytes independently.
3. Pass the local comparison corpus to `generate_knowledge_candidate`. The
   generator checks normalized stem similarity with RapidFuzz, blocks scores
   at or above 85, projects five separately identified options, and submits
   the typed facts to the decision table. Missing/invalid facts, conflicting
   matches, explicit holds and lexical collisions do not produce a candidate.
   Exhaustive comparison against past exams requires supplying that corpus.
4. Review the result privately. A `candidate` is not an approval. The output
   contains the key and rationale; never use it as a student projection.

The tighter evaluator rejects contradictory intervals and mixed literal kinds
without relying on row order. Source/catalog/receipt data remain outside Git.
The automated candidate gate does **not** prove engineering truth, legal
applicability, correctness of the reviewer, or semantic originality. It must
not be wired to a production intake without an independent release workflow.

Run: `python -m pytest -q tests/test_v25_decision_table*.py tests/test_v25_knowledge.py`
