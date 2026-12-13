import json

import pytest

from denken3 import phase3b as b


def fixture_html(scope="power"):
    n = b.SHAPE[scope][0]
    return '<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;">' + '<svg viewBox="0 0 10 10"><path d="M0 0 H10"/></svg>' + "<section>合成</section>" * n


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    path = tmp_path / "review"
    monkeypatch.setattr(b, "_destination", lambda _: path)
    monkeypatch.setattr(b.phase3, "snapshot_dependencies", lambda: {"source.py": "0" * 64})
    monkeypatch.setattr(b, "_payload", lambda q, _: ({"C": fixture_html(), "D": fixture_html()}, {"key": "isolated"}, {"items": 34}))
    return path, b.Request(request="diagnostic", seed=0, scope="power")


def test_private_pack_exact_replay(isolated):
    path, q = isolated
    x = b.prepare(q)
    assert x == b.prepare(q) == b.inspect(path, q)
    assert x["eligibility"] == "HOLD" and x["approval"] == "pending"
    assert not (path / "blind/review.json").exists()
    assert set(p.name for p in (path / "blind").iterdir()) == {"C.html", "D.html"}
    assert "isolated" not in json.dumps(x)


def test_mutated_artifact_and_stale_dep_rejected(isolated, monkeypatch):
    path, q = isolated
    b.prepare(q)
    monkeypatch.setattr(b.phase3, "snapshot_dependencies", lambda: {})
    with pytest.raises(ValueError, match="dependencies"):
        b.inspect(path, q)
    (path / "blind/D.html").write_text("tampered")
    with pytest.raises(ValueError, match="identity"):
        b.inspect(path,q)


def test_invalid_layout(scope="power"):
    with pytest.raises(ValueError, match="incomplete"):
        b.check_html("<section>Only one</section>",scope)


@pytest.mark.parametrize("fragment", ['<script></script>', '<svg><image href="x"/></svg>',
  '<div data-answer="3"></div>', '<style>@import url(x);</style>', '<meta http-equiv="refresh">',
  '<a href="//example.test">x</a>', '<path onclick="noop()"/>'])
def test_blind_active_or_key_input_refused(fragment):
    with pytest.raises(ValueError):
        b.check_html(fixture_html() + fragment, "power")


def test_leak_checker_nested():
    with pytest.raises(ValueError, match="blind_contains_answer"):
        b._assert_no_blind_keys([{"body": {"correct_choice_id": "x"}}])


def test_missing_second_sitting_stays_unpublished(isolated,monkeypatch):
    path,q=isolated
    monkeypatch.setattr(b, "_payload", lambda q,_: ({"C": fixture_html()}, {}, {}))
    with pytest.raises(ValueError, match="exactly"):
        b.prepare(q)
    assert not path.exists()


def test_missing_source_and_basis_change_are_not_replayed(isolated, tmp_path):
    path,q=isolated
    with pytest.raises(ValueError, match="catalog_is_for_theory"):
        b.prepare(q,catalog=tmp_path/"private.db",catalog_sha="a"*64)
    b.prepare(q)
    with pytest.raises(ValueError, match="identity"):
        b.inspect(path, q.model_copy(update={"seed":1}))

def test_independent_component_axes():
    blind = {"C": fixture_html(), "D": fixture_html()}
    old = b._components(blind, {"points": 3, "explanation": "why"}, "power")
    proof = b._components(blind, {"points": 3, "explanation": "after"}, "power")
    score = b._components(blind, {"points": 4, "explanation": "why"}, "power")
    assert [k for k in old if old[k] != proof[k]] == ["explanation"]
    assert [k for k in old if old[k] != score[k]] == ["scoring"]
    shifted = {**blind, "C": blind["C"].replace("H10", "H9")}
    drawing = b._components(shifted, {"points": 3, "explanation": "why"}, "power")
    assert {k for k in old if old[k] != drawing[k]} == {"body", "figures"}


def test_component_digests_do_not_depend_on_readback_key_order():
    before = {"z": {"answer": 2, "explanation": "one"}, "a": {"answer": 4, "explanation": "two"}}
    blind = {"D": fixture_html(), "C": fixture_html()}
    after = json.loads(json.dumps(before, sort_keys=True))
    assert b._components(blind, before, "power") == b._components(blind, after, "power")
