"""The CP27 explanation overlay must never break other scalar Recipe consumers."""
from denken3.engine_foundation.v26.scalars import Recipe, a, b, c, x, foundations
from denken3.engine_foundation.explanation2way import validate_explanation2way

def test_cp27_foundations_specific_reasons():
    for group in foundations(20261225):
        p = group["parts"][0]
        assert len(p["distractor_reasons"]) == 4
        assert all("問題条件の" in reason for reason in p["distractor_reasons"].values())
        validate_explanation2way(p["explanation2way"], expected_kind="calculation", correct_index=p["answer_index"])

def test_cp27_unrelated_recipe_retains_generic_path():
    recipe = Recipe("test_preserved_three_inputs", "dc", (2, 3, 4),
                    "値を {0}、{1}、{2} とする。", "三つの積", "W", a*b*c,
                    x-a*b*c, "三つの因子を掛ける。", "積を求める条件。", "因子を落とさない。")
    p = recipe.build(15, 0)
    assert p["answer_index"] == 0
    assert p["choices"][0]["text"] == "24.00"
    assert len(p["distractor_reasons"]) == 4
    validate_explanation2way(p["explanation2way"], expected_kind="calculation", correct_index=0)
