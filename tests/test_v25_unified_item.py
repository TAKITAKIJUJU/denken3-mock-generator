"""Offline synthetic contract probes; no exam text, answer data, or private receipts."""
from dataclasses import replace
from hashlib import sha256
import json

import pytest

from denken3.engine_foundation.natural_multiform import Stock, Target
from denken3.engine_foundation.solution_fingerprint import Trace
from denken3.engine_foundation.unified_item import (
    ANNUAL, ORIGINAL, PAST, UnifiedItem, project, solve_items,
)


def _bytes(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def _sha(raw):
    return sha256(raw).hexdigest()


def _item(i=0, mode=ORIGINAL):
    a = i < 14
    pos = (i % 5 + 1,) if a else tuple((14 + 2 * (i - 14) + j) % 5 + 1 for j in (0, 1))
    key = f"fixture-{i}"
    stock = Stock(key, f"family-{i}", "A" if a else "B",
                  "C" if i < 4 or not a else "K",
                  ("hydro", "thermal", "substation", "transmission", "distribution", "protection")[i % 6],
                  pos)
    traces = tuple(
        Trace(("fixture-principle",), (f"fixture-stage-{i}-{j}",),
              f"fixture-result-{i}-{j}", () if not j else (1,)) for j in range(len(pos))
    )
    return UnifiedItem(mode=mode, subject="power", item_id=key, version="fixture-v1",
                       content_sha256=_sha(f"fixture content {i}".encode()),
                       source_id=None if mode == ORIGINAL else f"source-{i}",
                       source_version=None if mode == ORIGINAL else "source-v1",
                       route=("numerical-change",) if mode == ANNUAL else (),
                       traces=traces, stock=stock)


def _row(item, **changes):
    return {"mode": item.mode, "subject": item.subject, "item_id": item.item_id,
            "version": item.version, "binding_sha256": item.binding_sha256,
            "status": "APPROVED", **changes}


def _grant(rows, **changes):
    raw = _bytes({"schema": "unified-item-use/v1", "scope": "isolated-assembly",
                  "rows": rows, **changes})
    return {"receipt_bytes": raw, "receipt_sha256": _sha(raw)}


def _scope(*items, mode=ORIGINAL, **receipt):
    return project(items, mode=mode, subject="power", **receipt)


@pytest.mark.parametrize("mode", [PAST, ANNUAL, ORIGINAL])
def test_each_mode_can_enter_same_optimizer_independently(mode):
    # A complete fixed-B form, not a mock solver call or an approval assertion.
    rows = tuple(_item(i, mode) for i in range(17))
    pins = _grant(list(map(_row, rows)))
    projected = _scope(*rows, mode=mode, **pins)
    assert tuple(projected.items) == rows
    assert tuple(projected.stock) == tuple(item.stock for item in rows)
    assert not projected.conflicts
    result = solve_items(rows, [Target("synthetic", {"C": 4, "K": 10}, {"C": 3}, None)],
                         mode=mode, subject="power", **pins)
    assert result["state"] == "FEASIBLE"
    assert result["approval"] is False
    assert set(result["forms"][0]["keys"]) == {item.stock.key for item in rows}


def test_two_approved_origins_cannot_enter_same_mode():
    a, b = _item(1), _item(2, ANNUAL)
    with pytest.raises(ValueError):
        _scope(a, b, **_grant([_row(a), _row(b)]))


@pytest.mark.parametrize("mutation", [
    {"status": "HOLD"}, {"status": "REVIEW"}, {"status": True},
    {"version": "other-v2"}, {"subject": "theory"}, {"mode": ANNUAL},
    {"binding_sha256": "0" * 64},
])
def test_held_or_wrong_scope_row_never_grants_use(mutation):
    item = _item()
    with pytest.raises(ValueError):
        _scope(item, **_grant([_row(item, **mutation)]))


def test_receipt_pin_is_independent_of_embedded_approval():
    item = _item()
    denial = _grant([_row(item, status="HOLD")])
    forged = _grant([_row(item)])
    assert forged["receipt_sha256"] != denial["receipt_sha256"]
    with pytest.raises(ValueError):
        _scope(item, receipt_bytes=forged["receipt_bytes"], receipt_sha256=denial["receipt_sha256"])


@pytest.mark.parametrize("rows", ["none", "duplicate", "contradiction"])
def test_missing_or_ambiguous_receipt_rows_do_not_grant_use(rows):
    item = _item()
    records = ([] if rows == "none" else
               [_row(item), _row(item, status="HOLD" if rows == "contradiction" else "APPROVED")])
    with pytest.raises(ValueError):
        _scope(item, **_grant(records))


def test_unrelated_scope_cannot_be_reused_as_isolated_approval():
    item = _item()
    with pytest.raises(ValueError):
        _scope(item, **_grant([_row(item)], scope="unrelated"))


@pytest.mark.parametrize("what", ["source", "source-version", "route", "version", "bytes", "family", "traces"])
def test_old_approval_cannot_follow_changed_provenance_or_semantics(what):
    row = _item(3, ANNUAL)
    changes = {"source": {"source_id": "other-source"}, "source-version": {"source_version": "v2"},
               "route": {"route": ("different-change",)}, "version": {"version": "new-v2"},
               "bytes": {"content_sha256": _sha(b"revised content")},
               "family": {"stock": replace(row.stock, family="different-family")},
               "traces": {"traces": _item(4).traces}}[what]
    with pytest.raises(ValueError):
        _scope(replace(row, **changes), mode=ANNUAL, **_grant([_row(row)]))


@pytest.mark.parametrize("change", ["missing", "reversed", "dependent-first", "duplicate-stock-key"])
def test_invalid_or_unpinned_part_order_rejects_before_assembly(change):
    row = _item(14)
    approved = _grant([_row(row)])
    with pytest.raises(ValueError):
        if change == "missing":
            _scope(replace(row, traces=row.traces[:1]), **approved)
        elif change == "reversed":
            _scope(replace(row, traces=row.traces[::-1]), **approved)
        elif change == "dependent-first":
            wrong = replace(row, traces=(replace(row.traces[0], dependencies=(2,)), row.traces[1]))
            _scope(wrong, **_grant([_row(wrong)]))
        else:
            _scope(row, row, **approved)


def test_exact_or_intermediate_b_subpart_conflicts_survive_optimizer_projection():
    standalone, b, other = _item(), _item(14), _item(4)
    step = standalone.traces[0]
    b = replace(b, traces=(replace(b.traces[0], checkpoints=(step,)),
                           replace(other.traces[0], dependencies=(1,))))
    supplied = standalone, b, other
    out = _scope(*supplied, **_grant(list(map(_row, supplied))))
    assert {frozenset(pair) for pair in out.conflicts} == {
        frozenset((standalone.stock.key, b.stock.key)), frozenset((other.stock.key, b.stock.key))}


@pytest.mark.parametrize(("mode", "change"), [
    (ORIGINAL, {"source_id": "forged-source", "source_version": "v1"}),
    (ORIGINAL, {"route": ("purported-mutation",)}),
    (PAST, {"source_id": None}),
    (PAST, {"source_version": None}),
    (PAST, {"route": ("purported-mutation",)}),
    (ANNUAL, {"source_id": None}),
    (ANNUAL, {"source_version": None}),
    (ANNUAL, {"route": ()}),
    (ORIGINAL, {"traces": (None,)}),
])
def test_even_a_grant_cannot_override_invalid_provenance_or_unannotated_part(mode, change):
    with pytest.raises(ValueError):
        row = replace(_item(mode=mode), **change)
        _scope(row, mode=mode, **_grant([_row(row)]))


def test_solver_cannot_select_b_checkpoint_and_standalone_when_both_required():
    # Stock family names remain different. A projector-only check would miss a
    # regression that forgot to pass the incompatibility edges into CP-SAT.
    stock = [_item(i) for i in range(17)]
    target = Target("synthetic", {"C": 4, "K": 10}, {"C": 3}, None)
    b = stock[-1]
    stock[-1] = replace(b, traces=(b.traces[0],
                                  replace(b.traces[1], checkpoints=(stock[4].traces[0],))))
    outcome = solve_items(stock, [target], mode=ORIGINAL, subject="power",
                          **_grant(list(map(_row, stock))))
    assert outcome["state"] == "INFEASIBLE"
    assert not outcome["forms"]


def test_orphaned_denial_does_not_block_separate_approved_item():
    approved, denied = _item(1), _item(2)
    pins = _grant([_row(approved), _row(denied, status="HOLD")])
    p = _scope(approved, **pins)
    assert len(p.admissions) == 1
    assert p.admissions[0].scope == "isolated-assembly"
    assert p.admissions[0].binding_sha256 == approved.binding_sha256
    assert p.admissions[0].identity == approved.identity
    assert p.admissions[0].status == "APPROVED"
    with pytest.raises(ValueError):
        _scope(approved, denied, **pins)


def _source_record():
    # Mirrors owner_past's emitted gzip + manifest. No private source is read.
    from gzip import compress
    base = _item(14)
    number = 15
    item = {"number": str(number), "stem": "fixture", "figure": "", "solution_figure": "",
            "parts": [{"number": part_name, "correct": p, "points": 5,
                       "choices": [{"text": f"fixture-{k}", "math": "", "cells": []} for k in range(5)]}
                      for part_name, p in zip(("(a)", "(b)"), base.stock.field_positions, strict=True)]}
    blob = compress(_bytes([item]), mtime=0)
    manifest = {"kind": "past", "subject": "power", "year": 2024, "term": "first",
                "catalog": _sha(b"synthetic catalogue"), "archive": _sha(blob),
                "count": 1, "numbers": [str(number)], "partCounts": [2]}
    stock = replace(base.stock, key=f"power:2024:first:{number}")
    return manifest, blob, number, {"stock": stock, "traces": base.traces}


def _original_record():
    base = _item(0)
    stock = base.stock
    choices = [{"id": f"opt-{n}", "text": f"fixture-{n}"} for n in range(5)]
    p = {"id": "part-fixture", "status": "candidate", "gates_passed": True, "points": 5,
         "answer_index": 0, "answer_id": choices[0]["id"], "choices": choices}
    major = {"number": 1, "id": stock.key, "kind": stock.family, "family": stock.family,
             "section": "A", "source_type": "calculation", "domain": stock.domain, "parts": [p]}
    package = {"schema": "v25-sector-set/1", "mode": "original", "subject": "power",
               "presentation": "learner", "approval": "isolated_only", "items": [major]}
    return package, 1, {"stock": stock, "traces": base.traces}


def test_native_original_candidate_is_observed_but_not_self_approved():
    from denken3.engine_foundation.unified_adapters import adapt_original
    frame, number, notes = _original_record()
    before = _bytes(frame)
    row = adapt_original(frame, number, **notes)
    assert _bytes(frame) == before
    assert (row.mode, row.source_id, row.source_version, row.route) == (ORIGINAL, None, None, ())
    assert row.native_status == "isolated-candidate"
    with pytest.raises(ValueError, match="native approval"):
        replace(row, native_status="past-mode-approved")
    assert row.stock == notes["stock"] and row.traces == notes["traces"]
    with pytest.raises(ValueError):
        _scope(row, **_grant([]))
    assert _scope(row, **_grant([_row(row)])).items == (row,)
    frame["items"][0]["parts"][0]["gates_passed"] = False
    with pytest.raises(ValueError):
        adapt_original(frame, number, **notes)


def test_native_past_does_not_relabel_archive_edition_or_reorder_parts():
    from denken3.engine_foundation.unified_adapters import adapt_past
    manifest, blob, number, notes = _source_record()
    snapshot = _bytes(manifest)
    row = adapt_past(manifest, blob, number, **notes)
    assert _bytes(manifest) == snapshot
    assert row.mode == PAST and row.source_id and row.source_version and not row.route
    assert _scope(row, mode=PAST, **_grant([_row(row)])).admissions[0].status == "APPROVED"
    with pytest.raises(ValueError):
        adapt_past({**manifest, "archive": "0" * 64}, blob, number, **notes)
    from gzip import compress, decompress
    swapped = json.loads(decompress(blob))
    swapped[0]["parts"].reverse()
    new_blob = compress(_bytes(swapped), mtime=0)
    with pytest.raises(ValueError):
        adapt_past({**manifest, "archive": _sha(new_blob)}, new_blob, number, **notes)


def test_native_annual_carries_source_and_route_and_honors_withdrawal(tmp_path, monkeypatch):
    from denken3 import c_personal_sets as ps
    from denken3.engine_foundation.unified_adapters import adapt_annual
    from test_c_personal_sets import synthetic
    root, decision, _ = synthetic(tmp_path, monkeypatch, "power")
    record = ps.admit("power", root, decision)
    number, base = 15, _item(14)
    native = record["pkg"]["items"][number - 1]
    observed = tuple(p["correct"] for p in native["row"]["parts"])
    stock = replace(base.stock, key=native["id"], field_positions=observed)
    notes = {"stock": stock, "traces": base.traces}
    before = _bytes(record)
    row = adapt_annual(record, number, **notes)
    assert _bytes(record) == before
    assert row.mode == ANNUAL and row.route and row.source_id and row.source_version
    assert len(row.parts) == 2 and row.traces[1].dependencies == (1,)
    assert _scope(row, mode=ANNUAL, **_grant([_row(row)])).items == (row,)
    record["approval"]["state"] = "withdrawn"
    with pytest.raises(ValueError):
        adapt_annual(record, number, **notes)


def test_different_keys_cannot_hide_byte_identical_content():
    a, b = _item(0), _item(3)
    b = replace(b, content_sha256=a.content_sha256)
    with pytest.raises(ValueError):
        _scope(a, b, **_grant([_row(a), _row(b)]))


def test_native_withdrawn_past_subpart_overrides_current_manifest():
    from gzip import compress, decompress
    from denken3.engine_foundation.unified_adapters import adapt_past
    manifest, blob, number, notes = _source_record()
    rows = json.loads(decompress(blob))
    rows[0]["parts"][1]["withdrawn"] = True
    withdrawn = compress(_bytes(rows), mtime=0)
    with pytest.raises(ValueError):
        adapt_past({**manifest, "archive": _sha(withdrawn)}, withdrawn, number, **notes)


def test_native_original_cannot_smuggle_source_lineage_as_candidate():
    from denken3.engine_foundation.unified_adapters import adapt_original
    frame, number, notes = _original_record()
    frame["items"][0]["parts"][0]["source_id"] = "fixture-claimed-official"
    with pytest.raises(ValueError):
        adapt_original(frame, number, **notes)


def _fixed_source_record():
    # Mirrors the independent fixed-slot catalog + immutable object layout.
    # The fallback key is deliberately not consulted as the material body.
    from denken3.engine_foundation.unified_item import digest_json
    base = _item(0)
    sitting = "power:2026:first"
    rules = {"sitting": sitting, "year": 2026, "term": "first",
             "profile": {"subject": "power"},
             "slots": [{"number": "1", "section": "A", "points": [5]}]}
    row = {"number": "1", "stem": "synthetic fixture", "figure": "", "solution_figure": "",
           "parts": [{"number": "", "correct": 1, "points": 5,
                      "choices": [{"text": f"synthetic-{k}", "math": "", "cells": []} for k in range(5)]}]}
    fixture_id = "fixture-fixed-power-1"
    binding = {"object": digest_json(row), "rules": digest_json(rules), "slot": "1",
               "meta": {"revision": 1, "id": fixture_id,
                        "origin": {"item": fixture_id, "kind": "source", "position": "A1",
                                   "sitting": sitting, "status": "official-written"}}}
    key = digest_json(binding)
    catalog = {"schema": 2, "courses": [{"mode": "A", "keys": [key], "rules": rules}],
               "members": {key: {"binding": binding, "state": "owner-personal",
                                 "scope": "official-written-educational",
                                 "rights": "not_granted", "specialist": "not_granted"}}}
    manifest = {"kind": "past", "catalog": digest_json(catalog), "status": "approved", "hold": False,
                "subject": "power", "year": 2026, "term": "first",
                "keys": [key], "slots": {"1.1": {"correct": 1, "fallback": "official"}}}
    return manifest, catalog, row, {"stock": replace(base.stock, key=sitting + ":1"), "traces": base.traces}


def _canonical_bytes(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def test_fixed_catalog_past_uses_observed_material_and_separate_approval():
    from denken3.engine_foundation.unified_adapters import adapt_past_fixed
    manifest, catalog, row, args = _fixed_source_record()
    before = _bytes(manifest)
    item = adapt_past_fixed(manifest, _canonical_bytes(catalog), _canonical_bytes(row), 1, **args)
    assert _bytes(manifest) == before
    assert (item.mode, item.source_id, item.version, item.source_version) == (
        PAST, "power:2026:first:1", manifest["keys"][0], "catalog:" + manifest["catalog"])
    with pytest.raises(ValueError):
        _scope(item, mode=PAST, **_grant([]))
    assert _scope(item, mode=PAST, **_grant([_row(item)])).items == (item,)


@pytest.mark.parametrize("mismatch", ["catalog-bytes", "member-binding", "slot-key", "material-bytes"])
def test_fixed_catalog_cannot_assemble_mismatched_source_or_position(mismatch):
    from denken3.engine_foundation.unified_adapters import adapt_past_fixed
    from denken3.engine_foundation.unified_item import digest_json
    manifest, catalog, row, args = _fixed_source_record()
    if mismatch == "catalog-bytes":
        catalog["broken"] = True
    elif mismatch == "member-binding":
        catalog["members"][manifest["keys"][0]]["binding"]["meta"]["revision"] = 2
        # Re-pin the outer object alone; the old key must not attest to modified content.
        manifest["catalog"] = digest_json(catalog)
    elif mismatch == "slot-key":
        manifest["slots"]["1.1"]["correct"] = 2
    else:
        row["parts"][0]["choices"][0]["text"] = "tampered"
    with pytest.raises(ValueError):
        adapt_past_fixed(manifest, _canonical_bytes(catalog), _canonical_bytes(row), 1, **args)
