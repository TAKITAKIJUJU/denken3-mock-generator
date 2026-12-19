import pytest

from denken3.engine_foundation.solution_fingerprint import Part, Trace, audit


def make(major, operations, figure=1, *, deps=(), lane="original", target="available-output"):
    return Part(lane, major, figure, Trace(("energy-balance",), operations, target, deps))


def test_zero_text_collision_does_not_hide_b_subpart_duplicate():
    from denken3.engine_foundation.bank_corpus import max_similarity
    from denken3.engine_foundation.theory_bank import PEER_THRESHOLD
    standalone = "補機が消費した分を含めない場合，外部に送り出せる有効電力はいくらか。"
    subpart = "先の結果を用いて，自家使用割合を考慮した受電側への供給出力を求めよ。"
    assert max_similarity(standalone, (subpart,)) < PEER_THRESHOLD
    # Different prose still represents the same reviewed local operation.
    a = make("reserve-7", ("subtract-internal-consumption",), lane="practice")
    b1 = make("paper-14", ("derive-input-energy",), target="supplied-energy")
    b2 = make("paper-14", ("subtract-internal-consumption",), 2, deps=(1,))
    result = audit([a, b1, b2], candidates=[a.coordinate])
    assert result["status"] == "HOLD"
    assert result["duplicates"] == [(b2.coordinate, a.coordinate)]
    assert result["unknown"] == []


def test_missing_annotation_and_earlier_subpart_are_never_clean():
    a = Part("original", "paper-4", 1, None)
    b = make("paper-4", ("subtract-internal-consumption",), 2, deps=(1,))
    assert audit([a, b])["unknown"] == [a.coordinate, b.coordinate]
    with pytest.raises(ValueError, match="incomplete major"):
        audit([b])


def test_same_target_suffix_requires_review_not_exact_equivalence():
    a = make("paper-1", ("check-power", "subtract-internal-consumption"))
    b = make("paper-2", ("subtract-internal-consumption",))
    result = audit([a, b])
    assert result["status"] == "HOLD"
    assert result["duplicates"] == []
    assert result["overlap_review"] == [(a.coordinate, b.coordinate)]


def test_order_and_target_remain_meaningful():
    a = make("a", ("scale", "subtract"))
    b = make("b", ("subtract", "scale"))
    c = make("c", ("scale", "subtract"), target="total-input")
    assert audit([a, b, c])["status"] == "PASS"


def test_candidate_scope_and_expected_internal_dependencies():
    a = make("paper", ("scale",))
    b = make("paper", ("scale",), 2, deps=(1,))
    other = make("other", ("scale",))
    new = make("new", ("sum",))
    assert audit([a, b])["status"] == "PASS"
    assert audit([a, b, other])["status"] == "HOLD"
    assert audit([a, b, other, new], candidates=[new.coordinate])["status"] == "PASS"
    with pytest.raises(ValueError, match="unknown or empty"):
        audit([a], candidates=[])


def test_malformed_tokens_and_dependencies_are_rejected():
    with pytest.raises(ValueError, match="canonical"):
        Trace(("energy-balance",), ("casual prose",), "target")
    with pytest.raises(ValueError, match="canonical"):
        Trace(("energy-balance",), ("scale",), "target", (True,))
    with pytest.raises(ValueError, match="dependency"):
        make("a", ("scale",), 2, deps=(2,))


def test_duplicate_positions_are_not_silently_overwritten():
    a = make("same", ("scale",))
    with pytest.raises(ValueError, match="duplicate part"):
        audit([a, a])


def test_standalone_can_repeat_only_the_reviewed_checkpoint_of_b():
    step = Trace(("energy-balance",), ("subtract-internal-consumption",), "available-output")
    candidate = Part("practice", "new-text", 1, step)
    b1 = make("old-paper", ("derive-input",), target="supplied-energy")
    b2 = Part("original", "old-paper", 2, Trace(
        ("energy-balance",), ("subtract-internal-consumption", "scale-by-duration"),
        "daily-output", (1,), (step,)))
    result = audit([b1, b2, candidate], candidates=[candidate.coordinate])
    assert result["status"] == "HOLD" and not result["duplicates"]
    assert result["overlap_review"] == [(b2.coordinate, candidate.coordinate)]


def test_dependency_coverage_is_transitive():
    a = Part("original", "paper", 1, None)
    b = make("paper", ("subtract",), 2, deps=(1,))
    c = make("paper", ("scale",), 3, deps=(2,))
    assert audit([a, b, c])["reviewed"] == 0


def test_replay_binds_review_to_inventory_and_counts_unreviewed_parts(tmp_path):
    import hashlib
    import json
    from tools.v25_solution_audit import replay

    def write(name, obj):
        p = tmp_path / name
        p.write_text(json.dumps(obj), encoding="utf-8")
        return p, hashlib.sha256(p.read_bytes()).hexdigest()

    pkg, pin = write("fixture.json", {
        "items": [{"number": 1, "parts": [{"id": "a"}, {"id": "b"}]}]})
    receipt, rp = write("review.json", {
        "schema": "solution-fingerprint-receipt/v1",
        "inventories": [{"lane": "original", "layout": "grouped",
                         "path": pkg.name, "sha256": pin}],
        "traces": [["original", "1", 1, ["energy-balance"], ["scale"], "output", []]]})
    assert replay(receipt, rp)["unknown"] == [("original", "1", 2)]
    pkg.write_text('{"items":[]}')
    with pytest.raises(ValueError, match="byte mismatch"):
        replay(receipt, rp)


def test_unknown_tokens_and_json_scalar_vectors_fail_closed():
    from tools.v25_solution_audit import _trace

    for bad in ("unknown", "unreviewed", "hold", "tbd", "none"):
        with pytest.raises(ValueError, match="canonical"):
            Trace(("energy-balance",), (bad,), "target")
    with pytest.raises(ValueError, match="malformed"):
        _trace(["energy-balance"], "string", "output", [])


def test_checkpoint_intersection_is_review_not_whole_part_duplicate():
    step = Trace(("energy-balance",), ("scale-shaft-power",), "available-output")
    a = Part("mock", "a", 1, Trace(("energy-balance",), ("calculate-with-loss",),
                                  "net-output", (), (step,)))
    b = Part("drill", "b", 1, Trace(("energy-balance",), ("multiply-by-hours",),
                                   "delivered-energy", (), (step,)))
    report = audit([a, b])
    assert report["status"] == "HOLD" and report["duplicates"] == []
    assert report["overlap_review"] == [(b.coordinate, a.coordinate)]
