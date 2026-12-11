import pytest

from denken3.assembly import AssemblyUnavailable, Slot, propose, select_pattern
from denken3.exam_session import POWER, THEORY
from denken3.knowledge.workflow import Registry
from denken3.theory.generate import generate


def test_seeded_assembly_checks_sources_and_reports_infeasibility():
    families = ("capacitor-energy", "magnetic-force", "coupled-ramp-heat", "meter-calibration-load")
    bank = {name: generate(name, 731, revision=4) for name in families}
    slots = [Slot("A", (5,), "electrostatics"), Slot("A", (5,), "electromagnetism"), Slot("B", (5, 5))]
    chosen = select_pattern(bank, slots, seed=8, enemies=[("capacitor-energy", "magnetic-force")])
    assert chosen == select_pattern(bank, slots, seed=8, enemies=[("capacitor-energy", "magnetic-force")])
    assert chosen == ("capacitor-energy", "coupled-ramp-heat", "meter-calibration-load")
    with pytest.raises(AssemblyUnavailable, match="empty topic"):
        select_pattern(bank, slots, seed=8, used={"capacitor-energy"})
    with pytest.raises(AssemblyUnavailable, match="combined constraints"):
        select_pattern(bank, slots, seed=8, enemies=[("capacitor-energy", kind) for kind in families[1:]])
    with pytest.raises(AssemblyUnavailable, match="search budget"):
        select_pattern(bank, slots, seed=8, budget=1)


def test_real_registry_empty_state_and_provisional_rules_stop(tmp_path):
    registry = Registry(tmp_path / "registry.sqlite3")
    theory_slots = [Slot("A", (points,)) for points in THEORY.a] + [
        Slot("B", points) for points in (*THEORY.required_b, *THEORY.optional_b)
    ]
    with pytest.raises(AssemblyUnavailable, match="insufficient unused families"):
        propose(registry, {}, THEORY, theory_slots, seed=8)
    with pytest.raises(AssemblyUnavailable, match="no confirmed"):
        propose(registry, {}, POWER, [], seed=8)
