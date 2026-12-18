"""Opt-in packaging only. Synthetic archive metadata, no credentials or I/O."""
import base64
import hashlib
import json
import re

import pytest

from tools.production_cbt import build


def _record(digest):
    return dict(catalog="a"*64, index=10001, kind="past", subject="theory",
                year=2024, term="first", title="Fixture", archive=digest*64,
                numbers=["1"], choices=[], count=1, partCounts=[1], maximum=5,
                listed=1, graded=1, seconds=5400, optional=0)


def _tuple(entry, keys):
    prefix = f"const [{keys}]="
    line = next(line for line in entry.splitlines() if line.startswith(prefix))
    return json.loads(line[len(prefix):-1])


def _check_csp(page, csp):
    script = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
    sha = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"'sha256-{sha}'" in csp


def test_integrated_owner_preserves_legacy_shell_and_resume_map():
    active, old = _record("b"), _record("c")
    default = build([active], [old])
    integrated = build([active], [old], integrated=True)
    assert "integrated-entry.mjs" not in default
    assert "integrated-entry.mjs" in integrated
    legacy, legacy_csp, records, resume = _tuple(default["entry.mjs"], "page,csp,records,resumeOnly")
    guest, guest_csp, owner, owner_csp, merged, retained = _tuple(
        integrated["entry.mjs"], "page,csp,ownerPage,ownerCsp,records,resumeOnly")
    assert (legacy, legacy_csp) == (guest, guest_csp)
    assert not re.search(r"<main[^>]*\bdata-cbt-formal-modes\b", guest)
    assert re.search(r"<main[^>]*\bdata-cbt-formal-modes\b", owner)
    _check_csp(guest, guest_csp)
    _check_csp(owner, owner_csp)
    assert merged == records == [active]
    assert retained == resume == [old]
    assert integrated["publication.mjs"] == default["publication.mjs"]


@pytest.mark.parametrize("records, previous", [([], []), ([_record("b")], [])])
def test_integrated_requires_forward_and_compat_inputs(records, previous):
    with pytest.raises(ValueError, match="current and previous"):
        build(records, previous, integrated=True)
