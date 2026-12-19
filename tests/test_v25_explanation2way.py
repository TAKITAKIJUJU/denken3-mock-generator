"""Synthetic contracts only: use no private corpus or worked examples from source material."""
from copy import deepcopy
import json
from pathlib import Path

from hypothesis import given, strategies as st
import pytest

from denken3.engine_foundation.explanation2way import VERSION, validate_explanation2way as check


def calculation():
    return {
        "schema": VERSION, "kind": "calculation",
        "fast": {"look": "まず目盛の両端を比べる。", "steps": ["差を間隔の個数で割る。"],
                 "shortcut": "目盛ひとつ分を先に読む。", "conditions": "同じ幅で並ぶ目盛に限る。",
                 "pitfalls": "線と線の間を数える。"},
        "detailed": {"intuition": "等しい間隔に分けると、一つ分だけ増える量が見える。",
                     "symbols": [{"symbol": "d", "meaning": "一つの間隔の長さ"}],
                     "steps": [{"text": "全長を間隔の個数で分ける式を書く。", "math": "d = L ÷ n"},
                               {"text": "例の長さと個数を入れて割る。", "math": "d = 12 ÷ 3 = 4"}]}}


def knowledge(negative=False):
    v = calculation()
    v.update(kind="knowledge", select="false" if negative else "true")
    v["detailed"]["symbols"] = []
    v["detailed"]["steps"] = [{"text": "二つの条件を順に照らし合わせる。"}]
    reasons = ["区間の数が一致する。", "最初の印を含めてはならない。",
               "単位は途中で変わらない。", "観察の向きが逆になっている。",
               "端点と区間を区別する。"]
    v["choices"] = []
    for i, r in enumerate(reasons):
        truth = (i == 2) != negative
        v["choices"].append(dict(index=i, correct=truth, reason=r, correction=None if truth else "基準となる端点から区間を数える。"))
    return v


def put(v, path, replacement):
    for k in path[:-1]:
        v = v[k]
    v[path[-1]] = replacement


def test_schema_shape_and_python_version_do_not_drift():
    doc = json.loads((Path(__file__).resolve().parents[1] / "schemas" / "explanation-2way.v1.json").read_text())
    assert doc["properties"]["schema"]["const"] == VERSION
    assert set(doc["properties"]["kind"]["enum"]) == {"calculation", "knowledge"}
    assert doc["properties"]["choices"]["minItems"] == doc["properties"]["choices"]["maxItems"] == 5


def test_valid_no_mutation():
    obj = calculation(); snapshot = deepcopy(obj)
    assert check(obj, expected_kind="calculation") is obj and obj == snapshot


@pytest.mark.parametrize("negative", [False, True])
def test_positive_and_negative_knowledge_prompts(negative):
    v = knowledge(negative)
    assert check(v, expected_kind="knowledge", correct_index=2) is v


@pytest.mark.parametrize("k", ["schema", "kind", "fast", "detailed"])
def test_missing_top_level(k):
    v = calculation(); del v[k]
    with pytest.raises(ValueError): check(v)


@pytest.mark.parametrize("path,value", [
    (("schema",), "v0"), (("kind",), "mixed"), (("fast","conditions"), "　 "),
    (("fast","steps"), []), (("detailed","steps"), [{"text":"一行にまとめる。"}]),
    (("detailed","symbols"), []), (("detailed","symbols",0,"meaning"), "ｄ"),
    (("fast","shortcut"), "Ｔ．Ｂ．Ｄ．"), (("fast","pitfalls"), "偶 関 数を用いる。"),
    (("fast","conditions"), "微分して求める。"), (("detailed","intuition"), "積分する。"),
    (("fast","look"), "非負の値とする。"), (("detailed","steps",1,"text"), "積和公式を使う。"),
    (("detailed","symbols",0,"meaning"), "<em>説明</em>"),
    (("fast","conditions"), "見\u200b分ける。"), (("detailed","steps",0,"math"), "= ="),
    (("detailed","steps",1,"math"), "d = R1÷R2"), (("detailed","steps",1,"math"), "d = L ÷ n"),
    (("detailed","steps",1,"math"), "d = 4"), (("detailed","steps",1,"math"), "4"),
    (("detailed","steps",0,"math"), "x == 2"), (("fast","steps"), ["差を取る。","差 を 取る"]),
    (("detailed","steps",0,"text"), "差を間隔の個数で割る！"),
])
def test_block_incomplete_or_duplicate_calculation(path,value):
    v = calculation(); put(v,path,value)
    with pytest.raises(ValueError): check(v)


@pytest.mark.parametrize("path", [("fast","look"), ("fast","steps"), ("fast","shortcut"),
                                  ("fast","conditions"), ("fast","pitfalls"), ("detailed","intuition")])
def test_absent_tab_component(path):
    v = calculation(); del v[path[0]][path[1]]
    with pytest.raises(ValueError): check(v)


def test_split_or_padded_copy_blocked():
    v = calculation()
    v["fast"]["steps"] = ["全長を間隔の個数で分ける式を書く。", "例の長さと個数を入れて割る。"]
    v["detailed"]["steps"][0]["text"] = "確認してから、全長を間隔の個数で分ける式を書く。"
    v["detailed"]["steps"][1]["text"] = "続いて、例の長さと個数を入れて割る。"
    with pytest.raises(ValueError,match="duplicated-tabs"): check(v)


@pytest.mark.parametrize("path,value", [
    (("select",), True), (("choices",), []), (("choices",0,"index"), False),
    (("choices",1,"index"), 0), (("choices",0,"correct"), 0),
    (("choices",0,"correct"), True), (("choices",2,"correct"), False),
    (("choices",0,"reason"), "省略"), (("choices",0,"reason"), "単位は途中で変わらない。"),
    (("choices",0,"correction"), None), (("choices",0,"correction"), "区間の数が一致する。"),
    (("choices",2,"correction"), "訂正は不要。"), (("choices",0,"correction"), "非負とする。")
])
def test_reject_damaged_knowledge_or_wrong_polarity(path,value):
    v=knowledge(); put(v,path,value)
    with pytest.raises(ValueError): check(v, correct_index=2)


@pytest.mark.parametrize("index", [-1,5,True,2.0,"2",1])
def test_externally_bound_answer_key(index):
    with pytest.raises(ValueError): check(knowledge(True),expected_kind="knowledge",correct_index=index)


def test_foreign_keys_or_kind_rejected_and_no_input_leaks():
    v=calculation(); v["select"]="true"
    with pytest.raises(ValueError): check(v)
    with pytest.raises(ValueError, match="kind-mismatch"): check(knowledge(),expected_kind="calculation")
    v=calculation()
    v["private-field"] = "sensitive-marker"
    with pytest.raises(ValueError) as err: check(v)
    assert 'sensitive-marker' not in str(err.value)


@given(st.integers(min_value=1,max_value=99999),st.integers(min_value=1,max_value=99999))
def test_numeric_values_not_variable_subscripts(a,b):
    v=calculation()
    v["detailed"]["steps"][1]["math"]=f"d = {a} + {b} = {a+b}"
    check(v)
    v["detailed"]["steps"][1]["math"]=f"d = R{a} + R{b}"
    with pytest.raises(ValueError,match="numeric-substitution-required"): check(v)


@given(st.permutations(range(5)))
def test_select_is_bound_to_order(p):
    v=knowledge(); v["choices"]=[v["choices"][i] for i in p]
    if tuple(p)==tuple(range(5)):
        check(v,correct_index=2)
    else:
        with pytest.raises(ValueError): check(v,correct_index=2)
