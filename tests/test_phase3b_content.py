"""Recompute new finite D demands; use no original papers or answer tables."""
from fractions import Fraction as F

import pytest

from denken3 import phase3b_law_numeric as law
from denken3 import phase3b_power_knowledge as knowledge
from denken3 import phase3b_power_numeric as power
from denken3.choices import shown_number
from denken3.phase3_law import Hold


def _read(part, exact):
    assert F(part.expected) == exact
    errors = sorted((abs(F(shown_number(c, part.places, part.significant))-exact), c.id)
                    for c in part.choices)
    assert errors[0][0] < errors[1][0] and errors[0][1] == part.answer


def test_conversion_window_and_single_outage_integer_boundary():
    boundaries = set()
    for seed in range(4):
        control = law.numeric("D", 12, seed)
        p, eff, standby, other, eta, idle, demand = law.read_parameters("D", 12, control)
        first = ([F(100*p, eff)]*40 + [standby]*20)
        _read(control.parts[0], sum(first)/60)
        def satisfies(out):
            return sum([other+F(out*100, eta)]*20 + [other+idle]*10) <= 30*demand
        # Recover the upper bound by admissible choices and challenge it
        # with a positive increment, not the authored (a) or (b) formula.
        best = max(F(c.value) for c in control.parts[1].choices if satisfies(F(c.value)))
        assert not satisfies(best+F(1,1000))
        _read(control.parts[1], best)
        rule = law.numeric("D", 13, seed)
        x,y,z,r,base,step = law.read_parameters("D", 13, rule)
        limits = [F(x*r,100), y, z]
        assert max(limits) != limits[0] and x > y > z
        capacities = [sum(limits)-q for q in limits]
        _read(rule.parts[0], min(capacities))
        count = 0
        while all(5*(base+(count+1)*step) <= 4*c for c in capacities):
            count += 1
        boundaries.add(5*(base+count*step) == 4*min(capacities))
        _read(rule.parts[1], count*step)
    assert boundaries == {False, True}
    control.stem = control.stem.replace("20分間", "25分間")
    with pytest.raises(Hold):
        law.read_parameters("D", 12, control)
    rule.stem = rule.stem.replace("80 %以下", "80 %未満")
    with pytest.raises(Hold):
        law.read_parameters("D", 13, rule)


def test_two_duty_cycles_and_parallel_loss_equality():
    for seed, old in [(0, True), (0, False), (1, False)]:
        thermal, _ = power.make("steam-net",seed,old)
        m, h, fuel, eff, aux, fixed = map(int, thermal.parameters.values())
        def output(scale):
            # kg in each hour; convert the mixed MJ to J before averaging.
            kg = scale*m*3600
            energy = (kg/3*h*1000 + 2*kg/3*fuel*1000000) * F(eff,100)
            return energy/3600
        gross = [output(F(1))]*3 + [output(F(1,2))]
        _read(thermal.parts[0], gross[0])
        _read(thermal.parts[1], sum(q-q*aux/100-fixed for q in gross)/4)
        transformer, _ = power.make("loss-budget",seed,old)
        core, rated, cu = map(int, transformer.parameters.values())
        def loss(i):
            return core + cu*F(i,rated)**2
        daily = sum([loss(rated//2)]*6 + [loss(rated)]*18)
        _read(transformer.parts[0], daily/24)
        threshold, = [i for i in range(1, rated+1) if loss(i) == 2*loss(F(i,2))]
        _read(transformer.parts[1], threshold)
        assert loss(threshold-1) < 2*loss(F(threshold-1,2))
        assert loss(threshold+1) > 2*loss(F(threshold+1,2))


def test_wire_choices_are_comparable_and_require_two_consistent_quantities():
    for seed in range(4):
        item, svg = knowledge.make("wire-materials", seed)
        part, = item.parts
        assert len(part.choice_columns) == 2
        options = [tuple(map(F, c.text.split("｜"))) for c in part.choices]
        assert len(set(options)) == 5
        chosen = next(c for c in part.choices if c.id == part.answer)
        area, mass = chosen.text.split("｜")
        assert any(a == F(area) and b != F(mass) for a,b in options)
        chosen.text = area+"｜99"
        with pytest.raises(ValueError, match="wrong material"):
            knowledge.check("wire-materials",item,svg)
