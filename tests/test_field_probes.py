from fractions import Fraction as F
import re

import pytest

from denken3.models import digest
from denken3.theory import field_probes as gap


def test_gap_readback_from_display_and_geometry():
    relations = set()
    for seed in [*range(24), 2187, 2**31-1]:
        b, k = gap.generate_gap(seed)
        assert (b, k) == gap.generate_gap(seed)
        assert set(b) == {"stem", "prompt", "figure", "options"}
        assert k["input"] == digest(b) and k["release"] == "HOLD"
        length, mu, start, end = map(int, re.findall(r'\d+', b["stem"]))
        assert f"{start} → {end} mm" in b["figure"]
        assert f"鉄心 {length} mm" in b["figure"] and f"比透磁率 {mu}" in b["figure"]
        ratio = F(length + start*mu, length + end*mu)
        assert list(map(F, k["ratios"])) == [ratio, ratio*end/start, ratio]
        label = "減少・増加・減少" if end > start else "増加・減少・増加"
        relations.add(label)
        assert b["options"][k["choice"]-1] == label
        assert len(set(b["options"])) == len(k["rationales"]) == 5
    assert len(relations) == 2


def test_gap_rejects_bad_seed_and_broken_independent_check(monkeypatch):
    for seed in [False, -1, 2**31]:
        with pytest.raises(ValueError, match="seed"):
            gap.generate_gap(seed)
    monkeypatch.setattr(gap, "_fields", lambda *args: (1, 1, 1))
    with pytest.raises(ValueError, match="verification"):
        gap.generate_gap(2187)
