import pytest

from denken3 import law_insulation_probe as p
from denken3.knowledge.logic import Result


def test_bounds_and_si():
    for u, ue, limit in [(300, 150, 100), (300, 151, 200), (301, 151, 400), (600, 300, 400)]:
        for delta in (-1, 0, 1):
            assert p._fits(u, ue, limit+delta) == (delta >= 0, limit)


def test_false_not_unknown(monkeypatch):
    with pytest.raises(ValueError, match="contradiction"):
        p._fits(601, 200, 399)
    with pytest.raises(ValueError, match="contradiction"):
        p._fits(200, 300, 99)
    with pytest.raises(ValueError, match="missing facts"):
        p._fits(200, None, 100)
    monkeypatch.setattr(p, "prove", lambda *args: Result(diagnostic="timeout"))
    with pytest.raises(ValueError, match="timeout"):
        p._fits(200, 100, 99)


def test_no_source_no_real_law():
    with pytest.raises(ValueError):
        p.generate(b'{"law_info":{"law_id":"409M50000400052"}}', 7)


def test_seeded_recipe_without_network(monkeypatch):
    # Simulated stub only for recipe tests. The genuine snapshot is exercised separately.
    monkeypatch.setattr(p, "basis", lambda data: {"as_of": "2026-04-01"})
    for seed in (0, 8, 57):
        item = p.generate(b"", seed)
        assert item["release"] == "HOLD"
        assert len(item["review"]["rationale"]) == 5
        assert item["review"]["choice"] == 1 + next(
            i for i, msg in enumerate(item["review"]["rationale"]) if msg.endswith("適合。"))
        assert "choice" not in item["paper"]
        assert item["paper_sha256"] == p.digest(item["paper"])
        assert item["review_sha256"] == p.digest(item["review"])
        assert p._rows(seed) == p._rows(seed)
