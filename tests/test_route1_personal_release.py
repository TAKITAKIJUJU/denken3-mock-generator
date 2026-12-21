from copy import deepcopy

import pytest

from tools.route1_personal_release import check_summary


def fixture():
    return {"status": "PASS", "approval": False, "subjects": {
        s: {"forms_count": 3, "unique_families_across_3_forms": n,
            "forms": [{"subquestions": count} for _ in range(3)],
            "sparse_lu_families_across_3_forms": [1, 2, 3] if s == "power" else []}
        for s, n, count in (("theory", 54, 22), ("power", 51, 20))
    }}


def test_independent_aggregate():
    value = fixture()
    before = deepcopy(value)
    check_summary(value)
    assert before == value


@pytest.mark.parametrize("path,value", [
    (["status"], "HOLD"), (["approval"], True), (["approval"], 0),
    (["subjects", "power", "forms_count"], 2),
    (["subjects", "power", "sparse_lu_families_across_3_forms"], ["x", "x", "x"]),
    (["subjects", "theory", "unique_families_across_3_forms"], 53),
    (["subjects", "theory", "forms"], [{"subquestions": 20}]*3),
])
def test_aggregate_fails_closed(path, value):
    data = fixture()
    row = data
    for k in path[:-1]:
        row = row[k]
    row[path[-1]] = value
    with pytest.raises(ValueError):
        check_summary(data)
