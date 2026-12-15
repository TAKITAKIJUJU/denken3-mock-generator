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


@pytest.mark.parametrize(("literal", "expected"), [
    ("２．５×１０⁻³", "1/400"), (r"２\times10^{-3}", "1/500"), ("1/8", "1/8"),
    (r"\frac{7}{8}", "7/8"), ("3E+2", "300"), ("−０．２", "-1/5"),
])
def test_typed_trace_exact_grammar(literal, expected):
    assert str(mm._read_value(literal)) == expected


@pytest.mark.parametrize("invalid", ["1/0", "9e300", "NaN", "sqrt(3)", "2**9", "5k", True, "1+2", "1×10"])
def test_no_algebra_overflow_or_unsourced_conversion(invalid):
    assert mm._read_value(invalid) is None


def test_labeled_steam_conversion_and_nonterminating_ratio_hold():
    p = mm.propose("power:汽力発電", "A", "タービン出力が３．６×１０⁴ kW タービン入口エンタルピー3.6MJ/kg", [], [], {})
    assert p["offers"]["shaft_mw"][0]["value"] == 36
    assert p["offers"]["inlet_kjkg"][0]["value"] == 3600
    assert {q["unit"] for q in p["quantities"]} == {"W", "J/kg"}
    bad = line("力率cosφ1=2/3(遅れ)")
    assert "precision-review" in bad["notes"] and "pf1_pct" not in bad["offers"]


def test_source_conflicts_not_resolved_by_relabeling():
    rows = [dict(symbol="R_1", value="2", unit="kΩ", meaning="左上抵抗"),
            dict(symbol="R1", value="3", unit="kΩ", meaning="右上抵抗")]
    p = mm.propose("theory:直流回路", "A", "電圧は一定ではなく  V[V] の値は", rows, [], {})
    assert {"inconsistent-symbol", "unit-mismatch", "negation-or-conflict"} <= set(p["notes"])
    assert [q["state"] for q in p["quantities"]] == ["ambiguous", "ambiguous", "unknown"]
    assert p["delivery"] == "HOLD" and not p["offers"]


def test_signed_ac_leads_do_not_backfill_unknowns_or_mix_states():
    def ac(rows, diagram):
        return mm.propose("theory:単相交流", "A", "コンデンサと抵抗の直列 周波数を変えて求める", rows, diagram, {})

    rows = [dict(symbol="I_1", value="1/4", unit="A"), dict(symbol="f_1", value="0.2", unit="kHz"),
            dict(symbol="f_2", value="0.4", unit="kHz"), dict(symbol="V", value=8, unit="V", meaning="最大値")]
    g = dict(sources=[dict(type="ac_voltage_source", connected_nodes=["a", "b"])],
             components=[dict(type="capacitor", connected_nodes=["b", "c"]),
                         dict(type="resistor", connected_nodes=["c", "a"], value=500, unit="Ω")])
    p = ac(rows, [{"evidence": g}])
    assert p["offers"]["i_mA"][0]["value"] == 250
    assert p["offers"]["next_hz"][0]["value"] == 400
    assert "r_ohm" not in p["offers"] and "v_rms" not in p["offers"]
    assert "rms-conflict" in p["notes"] and "unsupported-connection" not in p["notes"]
    g["components"][0]["connected_nodes"] = ["a", "b"]
    bad = ac(rows + [dict(symbol="I_2", value=2, unit="A")], [{"evidence": g}])
    assert {"multiple-operating-points", "unsupported-connection"} <= set(bad["notes"])
    assert "i_mA" not in bad["offers"] and bad["delivery"] == "HOLD"


def test_capacitor_ratio_orientation_and_independent_check():
    p = mm.propose("theory:静電気", "A", "充電された静電容量C[F]のコンデンサと充電されていない静電容量"
                   "(2/5)C[F]のコンデンサを並列接続。蓄えられたエネルギー", [], [], {})
    assert p["state"] == "ambiguous" and p["delivery"] == "HOLD"
    assert "verify-capacitance-ratio" in p["notes"]
    result = mm.compare(p, dict(ratio_n=5, ratio_d=2, target="stored", q2_mc=0))
    assert result["mismatch"] == ["ratio_n", "ratio_d"]
    assert p["offers"]["ratio_n"][0]["value"] == 2


def test_capacitor_switch_charge_and_unit_checks():
    p = mm.propose("theory:静電気", "A", "スイッチS 電荷 C_1=0.003F C_2=1mF Q_1=0.2C "
                   "Q_2=0C 消費されるエネルギー", [], [], {})
    gold = dict(c1_mf=3, c2_mf=1, q1_mc=200, q2_mc=0, target="loss")
    assert set(mm.compare(p, gold)["matched"]) == set(gold)
    assert p["state"] == "ambiguous" and "verify-charge-and-switch-state" in p["review"]
