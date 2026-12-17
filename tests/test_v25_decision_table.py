import json
from pathlib import Path

import pytest

from denken3.engine_foundation.rules import DecisionTable, MAX_RULE_BYTES, load_decision_table

SAMPLE = Path(__file__).parents[1] / "fixtures/engine_foundation/rules-law.synthetic.json"


def test_example_and_schema():
    table = load_decision_table(SAMPLE)
    assert table.subject == "law" and table.rules[0].conditions[0].value is False
    assert table.rules[0].decision == "hold"
    assert DecisionTable.model_json_schema()["additionalProperties"] is False


def test_power_and_literal_comparison(tmp_path):
    data = json.loads(SAMPLE.read_text())
    data["subject"] = "power"
    data["rules"][0]["conditions"][0] = {"field":"voltage_drop","op":"lt","value":2.4}
    p = tmp_path / "p.json"
    p.write_text(json.dumps(data))
    assert load_decision_table(p).rules[0].conditions[0].value == 2.4


@pytest.mark.parametrize("change", ["duplicate-id", "execution", "approval", "string-order", "wrong-subject"])
def test_invalid_rows_fail_closed(tmp_path, change):
    data = json.loads(SAMPLE.read_text())
    row = data["rules"][0]
    if change == "duplicate-id":
        data["rules"].append(row)
    elif change == "execution":
        row["python"] = "1+1"
    elif change == "approval":
        row["decision"] = "approved"
    elif change == "string-order":
        row["conditions"][0].update(op="lt", value="2")
    else:
        data["subject"] = "theory"
    p = tmp_path / "p.json"
    p.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_decision_table(p)


@pytest.mark.parametrize("data", [b'{"rules":[],"rules":[]}', b'{"value":NaN}', b' '* (MAX_RULE_BYTES+1)])
def test_bad_json_and_size(tmp_path, data):
    p = tmp_path / "p.json"
    p.write_bytes(data)
    with pytest.raises(ValueError):
        load_decision_table(p)
