from fractions import Fraction as F
from math import ceil

import pytest

from denken3.phase3_law import Hold
from denken3.phase3b_law_numeric import AUTHORS, check_numeric, diagram, numeric, read_parameters


@pytest.mark.parametrize("mode,n", AUTHORS)
def test_every_new_law_numeric_bucket_including_synthetic_source(mode, n):
    for i in range(4 + (mode == "C")):
        item = numeric(mode, n, i, source=i == 4)
        svg = diagram(mode, read_parameters(mode, n, item)) if n == 12 else ""
        checked = check_numeric(mode, n, item, svg)
        assert checked["dependency"] == (None if n == 12 else "a")
        assert checked["legal_influence"][0] == "none"
        assert (checked["legal_influence"][1] != "none") == (n == 13)
        assert all(len(d["choices"]) == 5 and F(d["distance_margin"]) > 0 for d in checked["independent"])
        if mode == "C" and n == 13:
            raw, lower = [F(e["exact"]) for e in checked["independent"]]
            assert ceil(round(raw) * F(3,2)) != lower == ceil(raw * F(3,2))


def test_distorted_svg_and_b_propagation_rejected():
    item = numeric("C", 12, 0)
    svg = diagram("C", read_parameters("C", 12, item))
    with pytest.raises(Hold, match="diagram"):
        check_numeric("C", 12, item, svg.replace("電源端", "負荷端"))
    item.parts[1].depends_on = "a"
    with pytest.raises(Hold, match="dependence"):
        check_numeric("C", 12, item, svg)
    item = numeric("C", 13, 0)
    item.parts[0].interval = ["0", "1"]
    with pytest.raises(Hold, match="precision"):
        check_numeric("C", 13, item, "")
    item = numeric("C", 13, 0)
    b = item.parts[1]
    b.expected = str(int(b.expected)+1)
    b.answer = next(c.id for c in b.choices if c.value == b.expected)
    with pytest.raises(Hold, match="wrong"):
        check_numeric("C", 13, item, "")


def test_law_numeric_exception_and_unknown_value_rejected():
    d = numeric("D", 13, 0)
    d.stem = d.stem.replace("非常用は適用外", "非常用も対象")
    with pytest.raises(Hold, match="exception"):
        check_numeric("D", 13, d, "")
    c = numeric("C", 12, 0)
    c.stem = c.stem.replace(" V", " mV")
    with pytest.raises(Hold, match="units"):
        check_numeric("C", 12, c, "")
