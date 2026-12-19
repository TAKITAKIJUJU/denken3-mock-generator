"""Regression: sealed all-original editions stay intact beside a mixed suffix."""
from collections import Counter
from dataclasses import replace

import pytest

from denken3.engine_foundation import unified_item as ui
from test_v25_mixed_assembly import _evidence, _solve, _stock


@pytest.mark.parametrize("subject,n", [
    ("theory", 3), ("power", 3), ("theory", 5), ("power", 5),
])
def test_all_original_sealed_prefix_keeps_order_and_version(subject, n):
    rows, notes, targets = _stock(n, subject)
    width = 18 if subject == "theory" else 17
    require_sparse = subject == "power"
    for i, row in enumerate(rows):
        if i < 2 * width:
            row = replace(row, mode=ui.ORIGINAL, source_id=None, source_version=None,
                          route=(), native_status=ui.NATIVE_STATUS[ui.ORIGINAL])
        if require_sparse and i % width == 14:
            row = replace(row, stock=replace(row.stock, sparse_verified=True))
        rows[i] = row
        notes[i]["binding_sha256"] = row.binding_sha256

    evidence = _evidence(rows, notes, targets)
    for form in evidence["plan"]["forms"]:
        form["origins"] = {mode: form["origins"].get(mode, 0) for mode in ui.MODES}

    result = _solve(rows, targets, evidence, require_power_sparse=require_sparse,
                    max_seconds=20)
    assert result["state"] == "FEASIBLE"
    assert result["approval"] is False and result["fixed_forms_preserved"] == 2
    assert len(result["forms"]) == n

    for actual, sealed in zip(result["forms"][:2], evidence["fixed"]["forms"], strict=True):
        assert (actual["sitting"], actual["version"]) == (sealed["sitting"], sealed["version"])
        assert actual["fixed"] is True and actual["bindings"] == sealed["fixed"]
        assert actual["keys"] == [ref["key"] for ref in sealed["fixed"]]
        assert actual["origins"] == {ui.PAST: 0, ui.ANNUAL: 0, ui.ORIGINAL: width}

    origin = {row.stock.key: row.mode for row in rows}
    for actual, spec in zip(result["forms"][2:], evidence["plan"]["forms"][2:], strict=True):
        assert actual["fixed"] is False
        assert Counter(origin[key] for key in actual["keys"]) == spec["origins"]
        assert all(actual["origins"][mode] > 0 for mode in ui.MODES)
    if require_sparse:
        assert all(frame["verified_sparse_lu_majors"] >= 1 for frame in result["forms"])
