"""Entirely synthetic fixtures: never publish the private exam texts."""
import hashlib
import json
import os
from importlib.util import find_spec
import pytest
from denken3.engine_foundation.bank_corpus import load_corpus,max_similarity

def write(tmp,rows):
    path=tmp/'examples.jsonl'
    path.write_text("\n".join(json.dumps(q,ensure_ascii=False) for q in rows)+"\n")
    return path

def need_fuzz():
    if find_spec("rapidfuzz") is None and os.getenv("V25_REQUIRE_ALL")!="1":
        pytest.skip("optional v2.5 RapidFuzz profile")

def test_separate_subquestion_and_numeric_variation(tmp_path):
    need_fuzz()
    path=write(tmp_path,[dict(id="alpha",stem="テスト用に長さの異なる棒を比較する。",prompts=["別条件３．５ cmなら必要な長さはいくらか。"])])
    corpus=load_corpus(path,expected_count=1,expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    assert max_similarity("別条件89 cm なら必要な長さはいくらか",corpus)==100.
    assert max_similarity("全く関係のない猫の日記",corpus)<50
    with pytest.raises(ValueError): load_corpus(path,expected_count=1,expected_sha256="0"*64)

def test_duplicate_text_is_not_duplicate_position(tmp_path):
    path=write(tmp_path,[dict(id="first",stem="同じ設問"),dict(id="second",stem="同じ設問")])
    assert len(load_corpus(path,expected_count=2))==2
    with pytest.raises(ValueError):load_corpus(path)

@pytest.mark.parametrize("rows",[
    [dict(id='a',stem="同じ項目"),dict(id='a',stem="別の項目")],
    [dict(id='a',stem='')],[dict(id='a',stem='1.5')],
    [dict(id='a',stem="問題",prompts="誤った型")],
    [dict(id='a',stem="問題",answer="不要な情報")],
    [dict(id='a',stem='区切り\u241e不正')],
])
def test_malformed_corpus_refused(tmp_path,rows):
    with pytest.raises(ValueError):load_corpus(write(tmp_path,rows),expected_count=len(rows))

def test_reworded_and_padded_numeric_clones():
    need_fuzz()
    stem="直線上に置いた基準点を動かさず、三つの測定点で読み取った数値を比べる。測定結果320を図に記録する。"
    assert max_similarity(stem,("前置き。"+stem.replace("320","9")+"条件を追加。",))==100.
    assert max_similarity(stem,())==0.
    with pytest.raises(ValueError):max_similarity(stem,("  ",))
