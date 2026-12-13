"""Checks use local fictional facts exclusively."""
from itertools import product

import pytest

from denken3.knowledge.logic import Bindings, Truth
from denken3.phase3_law import Hold, _verdict
from denken3.phase3b_law_cases import CASES, _atom, authority, check_case, generate_case


@pytest.mark.parametrize("mode", ("C", "D"))
def test_law_card_truth_tables_cover_both_sides_and_exact_boundary(mode):
    for number, case in enumerate(CASES[mode], 2):
        basis = authority(mode, number)
        atom = _atom(case, basis)
        for delta, y, z in product((-1, 0, 1), (False, True), (False, True)):
            x = {"以上": delta != -1, "超": delta == 1,
                 "以下": delta != 1, "未満": delta == -1}[case.comparison]
            verdict = _verdict(atom, Bindings(numbers={"reading": str(case.limit + delta)},
                                               booleans={"first": y, "second": z}))
            assert (verdict == Truth.TRUE) == (4*x + 2*y + z in case.table)
        for seed in range(4):
            item = generate_case(mode, number, seed)
            proof = check_case(item, mode, number, basis)
            assert len(proof["choices"]) == 5
            assert sum(row["answers_prompt"] for row in proof["choices"]) == 1


@pytest.mark.parametrize("bad", [
    {"status": "unknown"}, {"transition": "unknown"}, {"revision": 2},
    {"locator": "another clause"}, {"provision": "ID only"},
])
def test_law_unknown_temporal_authority_and_location_rejected(bad):
    with pytest.raises(Hold, match="authority"):
        check_case(generate_case("C", 2, 3), "C", 2, authority("C", 2).model_copy(update=bad))


def test_law_bad_unit_or_polarity_and_budget_are_not_false():
    case = generate_case("D", 6, 0)
    with pytest.raises(Hold, match="resource_limit|timeout"):
        check_case(case, "D", 6, authority("D", 6), resource_limit=1)
    part, = case.parts
    part.choices[0].text = part.choices[0].text.replace(" ms", " s")
    with pytest.raises(Hold, match="unknown field"):
        check_case(case, "D", 6, authority("D", 6))
    case = generate_case("C", 5, 1)
    case.parts[0].prompt = "正しくない組合せを除いた残りはどれか。"
    with pytest.raises(Hold, match="question"):
        check_case(case, "C", 5, authority("C", 5))
