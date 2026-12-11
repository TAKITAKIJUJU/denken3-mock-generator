from fractions import Fraction

import pytest

from denken3 import law_fixed, power_revision2
from denken3.subject_candidates import generate, verify_candidate


@pytest.mark.parametrize("seed", (20250831,731,2671))
@pytest.mark.parametrize("module,subject,question_count,target_count", (
    (power_revision2,"power",17,20), (law_fixed,"law",13,16),
))
def test_candidate_scoring_and_independent_models(module,subject,question_count,target_count,seed):
    parts = []
    for index, (name, points) in enumerate(module.SLOTS):
        family = module.FAMILIES[name]
        item = generate(subject,name,family,seed+17*index,points)
        verify_candidate(item,family,points,{"subject":subject})
        parts.extend(item.parts)
    assert len(module.SLOTS) == question_count
    assert len(parts) == target_count
    assert sum(p.points for p in parts) == 100
    if subject == "law":
        assert [p.points for p in parts] == [6]*10 + [6,7,6,7,7,7]
        assert {sum(p.points for i,p in enumerate(parts) if i!=j) for j in range(len(parts))} == {93,94}


def test_power_revised_energy_and_signed_export():
    hydro = power_revision2.FAMILIES["hydro-pumped-cycle"]
    assert hydro.forward(p=160000,eta=80,back=90,factor=160,aux=6000) == (128000,66000)
    export = power_revision2.FAMILIES["substation-export-limit"]
    assert export.independent(p=1800,q=1000,k=20,added=150,available=100) == (640,670)
