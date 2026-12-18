"""Synthetic, independent witness checks for the metadata optimizer."""

from collections import Counter
from dataclasses import replace
from itertools import groupby

from denken3.engine_foundation.natural_multiform import (
    Stock,
    SUBJECT_DOMAINS,
    Target,
    shortfall,
    solve,
)


def form_stock(subject, name, a_types, b_types):
    """A known witness, with an independent cyclic distribution of answer keys."""
    domains = SUBJECT_DOMAINS[subject]
    stock = []
    next_field = 0
    for i, (section, kind) in enumerate(
        [("A", k) for k in a_types] + [("B", k) for k in b_types]
    ):
        key = f"{name}-{i + 1}"
        # In Theory the alternate effective path only scores one of 17 and 18.
        first = next_field - 2 if i == 17 else next_field
        field_count = 1 if section == "A" else 2
        fields = tuple(1 + (first + offset) % 5 for offset in range(field_count))
        stock.append(Stock(key, key, section, kind, domains[i % len(domains)], fields))
        next_field += field_count
    return stock, Target(name, Counter(a_types), Counter(b_types),
                         tuple(b_types) if subject == "theory" else None)


def verify_witness(subject, result, stock, targets):
    assert result["state"] == "FEASIBLE"
    assert result["approval"] is False
    assert len(result["forms"]) == len(targets)
    by_key = {item.key: item for item in stock}
    consumed = set()
    for output, target in zip(result["forms"], targets, strict=True):
        assert output["sitting"] == target.sitting
        rows = [by_key[key] for key in output["keys"]]
        used = [row.family for row in rows]
        assert len(set(used)) == len(used) and not set(used) & consumed
        consumed.update(used)
        assert len(rows) == (18 if subject == "theory" else 17) == output["offered_majors"]
        assert sum(row.section == "A" for row in rows) == 14
        assert Counter(row.kind for row in rows[:14]) == Counter(target.a)
        b = [row.kind for row in rows[14:]]
        assert Counter(b) == Counter(target.b)
        if subject == "theory":
            assert tuple(b) == target.b_slots
            assert rows[16].domain != rows[17].domain
            routes = {"17": rows[:17], "18": rows[:16] + [rows[17]]}
        else:
            routes = {"fixed": rows}
        assert set(routes) == set(output["scored_routes"])
        for route, scored in routes.items():
            fields = [keypos for row in scored for keypos in row.field_positions]
            counts = Counter(fields)
            assert set(counts) == set(range(1, 6))
            assert max(len(list(ks)) for _, ks in groupby(fields)) <= 2
            assert sum(len(row.field_positions)*5 for row in scored) == 100
            assert output["scored_routes"][route] == {
                "scored_majors": 17, "score_fields": 20, "points": 100, "time_minutes": 90
            }
            if subject == "theory":
                assert all(3 <= x <= 5 for x in counts.values())
            else:
                assert list(counts.values()) == [4] * 5
            coverage = Counter(row.domain for row in scored)
            assert set(coverage) == set(SUBJECT_DOMAINS[subject])
            assert all((2 if subject == "theory" else 1) <= x <= 4 for x in coverage.values())


def test_joint_theory_witness_and_eighteen_offered_count():
    one, a = form_stock("theory", "t-one", "C"*10+"K"*4, "CCCM")
    two, b = form_stock("theory", "t-two", "C"*9+"K"*5, "CMCC")
    targets = [a, b]
    verify_witness("theory", solve("theory", one+two, targets), one+two, targets)
    # Both absent items are the non-default elective: 34 available majors
    # for 34 scored slots is still TWO short of a valid offered collection.
    short = one[:-1]+two[:-1]
    result = solve("theory", short, targets)
    assert result["state"] == "INFEASIBLE"
    assert result["lower_bound_extra_families"] == 2 and result["forms"] == []
    proof = shortfall("theory", short, targets, extras_cap=2,
                      signatures=[one[-1].signature, two[-1].signature])
    assert proof["minimum"] == proof["lower_bound"] == proof["upper_bound"] == 2
    assert proof["state"] == "MINIMUM_PROVED" and proof["hypothetical"]
    assert "forms" not in proof


def test_cross_role_family_hall_bottleneck_despite_adequate_id_and_cell_counts():
    one, a = form_stock("power", "p-one", "C"*3+"K"*11, "CCC")
    two, b = form_stock("power", "p-two", "C"*3+"K"*11, "CCC")
    targets = [a, b]
    verify_witness("power", solve("power", one+two, targets), one+two, targets)
    # A-C and B-C each have six distinct families, but their two pools share
    # one family. The 23rd A-K family hides this shortfall from a grand total.
    bridge_b = replace(one[14], family=one[0].family)
    spare_knowledge = replace(one[4], key="spareK", family="spareK")
    skewed_stock = [*one[:14], bridge_b, *one[15:], *two, spare_knowledge]
    deficient = solve("power", skewed_stock, targets)
    assert deficient["state"] == "INFEASIBLE" and deficient["forms"] == []
    assert deficient["lower_bound_extra_families"] == 0
    blocked = shortfall("power", skewed_stock, targets, extras_cap=1,
                        signatures=[spare_knowledge.signature])
    assert blocked["state"] == "INFEASIBLE_WITHIN_BOUND" and blocked["minimum"] is None
    proved = shortfall("power", skewed_stock, targets, extras_cap=1,
                       signatures=[one[14].signature])
    assert proved["minimum"] == proved["lower_bound"] == proved["upper_bound"] == 1
    assert proved["state"] == "MINIMUM_PROVED" and proved["hypothetical"]
    assert "forms" not in proved
