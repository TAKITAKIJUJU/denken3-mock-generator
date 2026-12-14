"""Signed theory regression: typed solver stop, not a different revision."""
import pytest

from denken3.knowledge import logic
from denken3.theory.fixed import RULES_V4
from denken3.theory.generate import generate
from denken3.verify import require_current_result, verify


RULES = RULES_V4.model_dump()
RECIPE = "ideal-circuit-statements"


@pytest.mark.parametrize(("reason", "expected"), [
    ("timeout", 2), ("resource_limit", 1), ("insufficient", 1),
    ("contradiction", 1), ("unsupported", 1),
])
def test_unresolved_proof_cannot_be_signed(monkeypatch, reason, expected):
    item = generate(RECIPE, 17, revision=4)
    contexts = []

    def fail(self, *args):
        contexts.append(self.context)
        raise logic._SolverStopped(reason)

    monkeypatch.setattr(logic._Solver, "check", fail)
    result = verify(item, RULES)
    assert result["status"] == "hold"
    assert result["verification"][0]["status"] == "hold"
    assert len(contexts) == len(set(map(id, contexts))) == expected
    with pytest.raises(logic.ProofUnavailable, match=f"theory HOLD: {reason}") as exc:
        require_current_result(item, RULES, result)
    assert exc.value.diagnostic == reason


@pytest.mark.parametrize("name", [RECIPE, "carrier-completion", "logic-gate"])
def test_timeout_only_one_retry_still_requires_valid_answer_and_all_proofs(monkeypatch, name):
    item = generate(name, 17, revision=4)
    original = logic._Solver.__init__
    baseline = verify(item, RULES)
    solvers = []

    def observe(self, signature, timeout_ms, resource_limit):
        assert (timeout_ms, resource_limit) == (250, 100_000)
        original(self, signature, timeout_ms, resource_limit)
        solvers.append(self)
        if len(solvers) == 1:
            def stopped(*assumptions):
                raise logic._SolverStopped("timeout")
            self.check = stopped

    monkeypatch.setattr(logic._Solver, "__init__", observe)
    current = verify(item, RULES)
    assert current == baseline
    assert current["status"] == "audit_pending"
    assert len(solvers) == 11  # 5 generated, 5 rechecked, plus fresh replay
    assert solvers[0].context is not solvers[1].context
    assert len({id(s.solver) for s in solvers}) == 11
    item.parts[0].answer = next(c.id for c in item.parts[0].choices if c.id != item.parts[0].answer)
    solvers.clear()
    assert verify(item, RULES)["status"] == "rejected"


def test_cannot_repeatedly_extend_option_set_budget(monkeypatch):
    item = generate(RECIPE, 17, revision=4)
    original = logic._Solver.__init__
    calls = []

    def interrupt(self, *args):
        original(self, *args)
        calls.append(self)
        if len(calls) in (1, 3):
            def stopped(*assumptions):
                raise logic._SolverStopped("timeout")
            self.check = stopped

    monkeypatch.setattr(logic._Solver, "__init__", interrupt)
    assert verify(item, RULES)["status"] == "hold"
    assert len(calls) == 3
