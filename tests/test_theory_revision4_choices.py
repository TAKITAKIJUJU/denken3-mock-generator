from denken3.theory.knowledge_formats import conflicting_claims, make
from denken3.theory.skills import repeated_operations
from denken3.theory.generate import generate


def test_semantic_comparison_scopes_and_synonyms():
    assert conflicting_claims([("same","a","lt","b"),("same","a","gt","b")])
    assert conflicting_claims([("same","a","lt","b"),("same","b","gt","a")])
    assert not conflicting_claims([("series","a","lt","b"),("parallel","a","gt","b")])
    _, parts = make("ideal-circuit-statements", 17, revision=4)
    assert len({c.id for c in parts[0].choices}) == 5
    assert "voltmeter-rise" not in {c.id for c in parts[0].choices}


def test_operation_overlap_on_either_route_without_tags():
    q = generate("charge-sharing-loss", 17)
    b = generate("capacitor-reconnection", 17)
    b.objective = "different wording"
    y = generate("delta-identify-reconnect", 17)
    rules = {"mandatory":[q.id],"select_one":[b.id,y.id]}
    assert repeated_operations(rules,{i.id:i for i in (q,b,y)})
    base = generate("capacitor-energy", 17)
    rules["mandatory"] = [base.id]
    assert not repeated_operations(rules,{i.id:i for i in (base,b,y)})
