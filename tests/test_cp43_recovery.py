from denken3.engine_foundation.v26 import law_sag_cp27, law_pairs_cp27 as law
from tools.v25_theory_cbt_svg import project


def test_sag_readback_and_delivery_projection():
    for seed in range(12):
        g = law_sag_cp27.generate(seed)
        a, b = g["parts"]
        assert a["svg"] == b["svg"]
        assert len(law_sag_cp27.vals(a["svg"])) == 4
        assert "data-" not in project(a["svg"])


def test_facility_no_scientific_calculator_or_ambiguous_fraction():
    for k in range(2, 9):
        for name in (law.STAY, law.DEMAND):
            _, _, _, _, expression = law.solve(name, *law.inputs(name, k))
            assert "arccos" not in expression
            if name == law.STAY:
                assert "/" not in expression


def test_fit_ignores_evaluation_and_rejects_duplicate():
    from denken3.engine_foundation.v26.profile import calibrate
    import pytest

    rows = [
        dict(
            subject="theory",
            year=y,
            period=t,
            split="fit",
            figures=11,
            K_A=4 + (y % 3),
            format={"blank": 3, "combination": 2},
        )
        for y in range(2022, 2026)
        for t in ["first", "second"]
    ]
    p = calibrate("theory", rows, 7)
    assert p == calibrate(
        "theory", rows + [{"subject": "theory", "split": "evaluation"}], 7
    )
    assert p.knowledge == (4, 6)
    with pytest.raises(ValueError):
        calibrate("theory", rows + [rows[0]], 7)


def test_no_key_mutation_or_empty_evidence():
    from denken3.engine_foundation.v26.decisions import combine, verify_combination
    from denken3.engine_foundation.v26.profile import assemble_review_batch
    import pytest

    g = combine(
        dict(family="fixture", source_type="knowledge"),
        "fixture",
        [True, False, False],
        [("no", "yes")] * 3,
        42,
        ["s1", "s2", "s3"],
    )
    verify_combination(g)
    with pytest.raises(ValueError, match="no evidence"):
        assemble_review_batch(
            "law", [g], [{}], seed=1, previous=(), coexist=(), comparisons=None
        )
    p = g["parts"][0]
    p["answer_index"] = (1 + p["answer_index"]) % 5
    with pytest.raises(ValueError):
        verify_combination(g)
