from denken3.engine_foundation.v26 import law_sag_cp27, law_pairs_cp27 as law
from tools.v25_theory_cbt_svg import project


def test_sag_readback_and_delivery_projection():
    for seed in range(12):
        g = law_sag_cp27.generate(seed)
        a,b = g["parts"]
        assert a["svg"] == b["svg"]
        assert len(law_sag_cp27.vals(a["svg"])) == 4
        assert 'data-' not in project(a["svg"])


def test_facility_no_scientific_calculator_or_ambiguous_fraction():
    for k in range(2,9):
        for name in (law.STAY, law.DEMAND):
            _,_,_,_,expression = law.solve(name,*law.inputs(name,k))
            assert "arccos" not in expression
            if name == law.STAY:
                assert "/" not in expression
