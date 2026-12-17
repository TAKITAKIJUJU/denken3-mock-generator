"""Learner prose has to carry all independent inputs, never an answer side channel."""
from fractions import Fraction
import random

import pytest

from denken3.engine_foundation import bank_ac, bank_electronics
from denken3.engine_foundation.bank_learner import read_learner, render_learner


@pytest.mark.parametrize("kind", [*bank_electronics.SCHEMA, *bank_ac.TARGETS])
def test_all_models_and_sampled_targets_roundtrip_without_hidden_input(kind):
    dc = kind in bank_electronics.SCHEMA
    engine = bank_electronics if dc else bank_ac
    n = len(bank_electronics.SCHEMA[kind][1].split()) if dc else len(bank_ac.TARGETS[kind])
    for i in range(n):
        case = engine.make_case(kind, random.Random(45+i), i)
        stem = render_learner(case)
        assert len(stem) <= 220 and stem.count("\n") == 1
        assert not any(x in stem for x in ("回路型:", "問い:", "条件:", "v_rms", "rf=", "c_f", "_", "[F]"))
        assert read_learner(stem) == {
            "kind": kind, "target": case["target"],
            "params": {k: str(Fraction(v)) for k,v in case["params"].items()}}
        assert render_learner(dict(case, answer="redacted", seed=-20)) == stem


def test_changed_print_changes_decoded_physical_input():
    case = {"kind":"opamp_inv", "target":"iin", "params":{"vin":"-1/4", "rail":"12", "rin":"3000", "rf":"12000"}}
    stem = render_learner(case)
    assert "入力電圧源から増幅回路へ流れる向きを正" in stem
    assert read_learner(stem.replace("-250 mV", "-125 mV"))["params"]["vin"] == "-1/8"
    assert read_learner(stem.replace("3 kΩ","3000 Ω"))["params"]["rin"] == "3000"
    for damaged in (stem.replace("3 kΩ", "3 kV"), stem.replace(" ±12 V",""),
                    stem.replace("＋入力を接地", "－入力を接地"), stem.replace("3 kΩ", "0 Ω"),
                    stem + "\n条件: vin=1/4", stem.replace("Iin はいくらか", "利得はいくらか")):
        with pytest.raises(ValueError):
            read_learner(damaged)


def test_resonance_not_ordinary_frequency_and_no_solver_conditions_guessed():
    case = bank_ac.make_case("parallel_resonance",random.Random(5),1)
    stem = render_learner(case)
    assert "共振したとき" in stem and "ω＝" not in stem
    with pytest.raises(ValueError):
        read_learner(stem.replace("共振したとき、",""))
    with pytest.raises(ValueError):
        render_learner({**case, "params": {**case["params"],"omega_rad_s":1000}})
    with pytest.raises(ValueError):
        render_learner({**case, "target":"q_var"})
