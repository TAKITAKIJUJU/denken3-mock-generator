import pytest

from denken3 import subject_candidates as sc
from denken3.knowledge.logic import ProofUnavailable, Result


def family():
    return sc.KnowledgeFamily(
        "topic", "objective", "stem", "premise", "rank", 1,
        tuple((i, str(i), "reason") for i in range(5)),
    )


def test_one_fixed_option_replay_keeps_old_answers(monkeypatch):
    real = sc.prove
    calls = []
    expected = family().truths()

    def once(*args, **kwargs):
        calls.append((args, kwargs))
        return Result(diagnostic="timeout") if len(calls) == 1 else real(*args, **kwargs)

    monkeypatch.setattr(sc, "prove", once)
    assert family().truths() == expected
    assert len(calls) == 6
    assert calls[0] == calls[1]
    assert all(not kwargs for _, kwargs in calls)


@pytest.mark.parametrize("diagnostic,tries", [
    ("timeout", 2), ("resource_limit", 1), ("insufficient", 1),
    ("unsupported", 1), ("contradiction", 1),
])
def test_unknown_never_competes_for_the_scoring_key(monkeypatch, diagnostic, tries):
    calls = []

    def stop(*args, **kwargs):
        calls.append(1)
        return Result(diagnostic=diagnostic)

    monkeypatch.setattr(sc, "prove", stop)
    with pytest.raises(ProofUnavailable) as fail:
        sc.generate("law", "closed-knowledge-recipe", family(), 1, [6])
    assert fail.value.diagnostic == diagnostic
    assert len(calls) == tries
