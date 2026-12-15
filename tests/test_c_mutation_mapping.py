"""Only synthetic authoring metadata and toy clauses, no real source or answers."""
from contextlib import closing
import json
import sqlite3

import pytest

from denken3 import c_mutation_mapping as mm
from denken3.models import canonical


def line(stem, hints=None):
    return mm.propose("power:配電", "A", "三相3線 線路損失は変わらなかった 端子電圧は変わらない " + stem,
                      [], [], hints or {})


def test_analysis_is_ten_untrusted_pointers_not_a_calculation_language(tmp_path):
    path = tmp_path / "not-run"
    secret = "UNSAFE_PRIVATE_VALUE"
    leads = mm.analyze({
        "modifiable_parameters": ["電圧", "電圧は変更できない"],
        "physical_constraints_on_modification": {secret: "流量は不明"},
        "required_thought_process": f"open('{path}','w')",
        "non_numerical_transformations": "抵抗の変更は禁止",
        "reverse_problem_conversion": "電力比を逆算",
        "typical_error_causes": ["逆数", "符号"],
        "validity_conditions_and_constraints": [[[["流量"]]]],
        "old_answer": secret,
    })
    assert not path.exists() and secret not in str(leads) and str(path) not in str(leads)
    assert set(leads) == set(mm.AUTHORING_FIELDS)
    assert leads["modifiable_parameters"]["state"] == "conflict"
    assert leads["physical_constraints_on_modification"]["state"] == "uncertain"
    assert leads["non_numerical_transformations"]["state"] == "negation-review"
    assert leads["core_knowledge_tested"]["state"] == "missing"
    assert leads["validity_conditions_and_constraints"]["state"] == "ambiguous"
    assert {x["category"] for x in leads["typical_error_causes"]["cues"]} == {"polarity", "reciprocal"}
    assert {x["category"] for x in leads["reverse_problem_conversion"]["cues"]} >= {"inversion"}
    review = mm.analyze({"typical_error_causes": "熱落差の平方根"})
    assert {x["category"] for x in review["typical_error_causes"]["cues"]} == {"heat-drop", "square-root"}


def test_normalized_units_ratio_order_and_repeated_or_missing_fields():
    partial = line("力率cosφ1=0.63(遅れ) P2がP1の0.4倍であった")
    assert partial["missing"] == ["p1_over_p2"]
    assert partial["offers"]["pf1_pct"][0]["value"] == 63
    assert partial["delivery"] == "HOLD"
    assert "pf1_pct" not in line("力率cosφ1=0.63%(遅れ)")["offers"]
    full = line("力率 ６３％、W_1 の値 力率 83%、W_2 と W_2 は W_1 の何倍")
    assert full["state"] == "proposed" and full["delivery"] == "HOLD"
    assert mm.compare(full, {"pf1_pct": 63.0, "pf2_pct": 63})["mismatch"] == ["pf2_pct"]
    conflict = line("力率 63%、W_1 力率 99%、W_1 力率 83%、W_2")
    assert mm.compare(conflict, {"pf1_pct": 63})["ambiguous"] == ["pf1_pct"]
    equal = line("力率 63%、W_1 力率 63%、W_2")
    assert "repeated-number-check-roles" in equal["notes"]
    untrusted = line("力率 □ %、W_1 図", {"modifiable_parameters": "力率 56%、W_1"})
    assert not untrusted["offers"]
    assert {"ocr-review", "check-missing-figure"} <= set(untrusted["notes"])


def test_dc_side_labels_not_component_ids_and_graph_conflicts_are_held():
    roles = [("L", "左上抵抗", "Ω", "am"), ("M", "中央縦抵抗", "Ω", "mb"),
             ("R", "右上抵抗", "Ω", "mc"), ("E", "左側直流電源", "V", "ab"),
             ("F", "右側直流電源（上正極）", "V", "cb")]
    rows, components = [], []
    for i, (key, meaning, unit, edge) in enumerate(roles, 1):
        rows.append(dict(symbol=key, meaning=meaning, unit=unit, value=i))
        components.append(dict(symbol=key, connected_nodes=list(edge), unit=unit, value=i,
                               type="resistor" if i < 4 else "dc_voltage_source",
                               polarity_reference=f"{edge[0]}(+) / {edge[1]}(-)"))
    chart = [{"evidence": dict(components=components[:3], sources=components[3:])}]

    def dc():
        return mm.propose("theory:直流回路", "A", "図 抵抗 端子間電圧", rows, chart, {})

    assert dc()["offers"]["center_ohm"][0]["value"] == 2
    assert dc()["offers"]["right_positive_top"][0]["value"] is True
    assert mm.compare(dc(), {"right_positive_top": 1})["mismatch"] == ["right_positive_top"]
    components[4]["polarity_reference"] = "b(+) / c(-)"
    assert "right_positive_top" in dc()["ambiguous"]
    components[0]["value"] = 8
    assert "figure-mismatch" in dc()["notes"]
    components[1]["connected_nodes"] = ["b", "c"]
    assert "missing-or-malformed-structure" in dc()["notes"]
    rows[0]["unit"] = "mΩ"
    assert "unit-mismatch" in dc()["notes"]
    chart.clear()
    assert "missing-or-ambiguous-figure" in dc()["notes"]


def test_steam_outlier_is_not_rescaled_and_non_numeric_does_not_enter():
    source = "蒸気タービン入口比エンタルピーが5500kJ/kg 使用蒸気量が12kg/h"
    d = mm.propose("power:汽力発電", "A", source, [], [], {})
    assert "review-enthalpy-scale" in d["notes"] and "flow_th" not in d["offers"]
    assert d["offers"]["inlet_kjkg"][0]["value"] == 5500
    assert mm.propose("power:汽力発電", "B", source, [], [], {})["state"] == "unsupported"
    assert not mm.propose("power:水力発電", "A", "揚水 総落差-480m", [], [], {})["offers"]


def test_selected_projection_pins_occurrence_and_never_exports_old_answers():
    body = dict(ai_analysis={"original_question_generation": {"old_answer": "NO_COPY"}},
                category="A", stem="揚水 総落差300m", conditions=[], circuits=[],
                independent_calculation="NO_COPY", answer="NO_COPY", solution="NO_COPY")
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE current_items(id,revision,content_hash,document,body);
            CREATE TABLE documents(id,subject,topic);
            CREATE TABLE occurrences(item,revision,ordinal,year,session,original_number);
            CREATE TABLE targets(item,revision);
            INSERT INTO documents VALUES(1,'power','水力発電');
            INSERT INTO occurrences VALUES('i',2,1,2000,'annual',1),('i',2,2,2001,'annual',2);
            INSERT INTO targets VALUES('i',2);
        """)
        db.execute("INSERT INTO current_items VALUES('i',2,'pin',1,?)", (json.dumps(body),))
        ref = dict(item="i", revision=2, hash="pin", ordinal=2)
        proposal = mm.suggest(db, ref)
        assert proposal["delivery"] == "HOLD" and b"NO_COPY" not in canonical(proposal)
        for changed in (dict(hash="old"), dict(revision=1), dict(ordinal=3)):
            with pytest.raises(ValueError):
                mm.suggest(db, {**ref, **changed})
        report = mm.survey(db, ["hydro"])
        assert report["items"] == report["targets"] == len(report["selected"]) == 1
        assert report["occurrences"] == len(report["selected"][0]["occurrences"]) == 2
        assert b"NO_COPY" not in canonical(report)
