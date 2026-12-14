import pytest

from denken3.power_discrete import check, draft


@pytest.mark.parametrize("seed", range(3))
def test_discrete_compensation(seed):
    display, opened = draft(seed)
    assert check(display, opened)["release"] == "HOLD"
    assert set(display) == {"stem","parts"}
    for part in display["parts"]:
        assert set(part) == {"prompt","points","options"}
    opened["units"][0]["rationale"].reverse()
    with pytest.raises(ValueError, match="revision"):
        check(display, opened)


def test_discrete_power_change_invalidates_candidate():
    display, opened = draft(0)
    display["stem"] = display["stem"].replace("320 kvar","395 kvar")
    with pytest.raises(ValueError, match="displayed_answer"):
        check(display, opened)
    display, opened = draft(1)
    opened["units"][1]["choice"] = 0
    with pytest.raises(ValueError, match="displayed_answer"):
        check(display, opened)
