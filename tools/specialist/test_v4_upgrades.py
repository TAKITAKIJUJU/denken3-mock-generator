"""Comprehensive tests for v4 2-tab explanation upgrades, P0/P1 audit gates, all-topic/knowledge parity, and Law generator."""
import subprocess
from pathlib import Path
import pytest

from tools.production_cbt import validate, validate_slot
from tools.specialist.generators.law import UNVERIFIED_LAW_LABEL, generate_law_batch
from tools.specialist.japanese import (
    check_svg_text_bounds,
    jaccard_similarity,
    lint,
    lint_easy_jargon,
    lint_figure_bridge,
)
from tools.specialist.review_tabs import validate_all_topics_parity, validate_sections
from tools.specialist.tab_builder import build_knowledge_tabs

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('bad', [r'\frac{1}{2}', r'\sqrt{3}', 'V_{ab}', '10^{3}', 'voltage_source', 'side_by_side', 'series_divider'])
def test_p0_raw_latex_and_internal_keys_blocked(bad):
    with pytest.raises(ValueError):
        lint(f'解説本文に {bad} が混入しています。')


def test_annotation_mathml_ignored_by_raw_latex_check():
    clean = '<math><mfrac><mn>1</mn><mn>2</mn></mfrac><annotation encoding="application/x-tex">\\frac{1}{2}</annotation></math>'
    lint(clean)


@pytest.mark.parametrize('jargon', ['微積分', '積和公式', '非負', '偶関数', '奇関数', '直交性', 'フーリエ級数'])
def test_tab_b_forbidden_jargon_blocked(jargon):
    with pytest.raises(ValueError):
        lint_easy_jargon(f'この式は{jargon}の性質から導かれます。')


def test_figure_bridge_requires_concrete_focus_guide():
    with pytest.raises(ValueError):
        lint_figure_bridge('回路の構成は下図参照。', has_figure=True)
    lint_figure_bridge('上図の左ループで電流Iが抵抗R1を通る経路を確認します。', has_figure=True)


def test_svg_text_bounds_and_collision():
    good_svg = '<svg viewBox="0 0 200 100"><text x="20" y="30">R1=10Ω</text><text x="120" y="70">I=2A</text></svg>'
    check_svg_text_bounds(good_svg)
    out_of_bounds = '<svg viewBox="0 0 100 100"><text x="150" y="50">はみ出し</text></svg>'
    with pytest.raises(ValueError):
        check_svg_text_bounds(out_of_bounds)
    collision = '<svg viewBox="0 0 200 100"><text x="50" y="50">A</text><text x="50" y="50">B</text></svg>'
    with pytest.raises(ValueError):
        check_svg_text_bounds(collision)


def test_tab_ab_similarity_blocked():
    dup = '三相誘導電動機のすべりは同期速度と回転速度の差を同期速度で割った値として定義されます。'
    assert jaccard_similarity(dup, dup + '確認。') >= 0.55
    key = {'correct': 1, 'formula': 's=(Ns-N)/Ns', 'rationales': []}
    long_dup = dup + '同期速度1500と回転速度1440の差60を1500で割ると0.04になり、すべり率は4パーセントです。'
    tabs = {
        'easy': {
            'goal': long_dup + 'これを求めます。',
            'originalHint': '同期速度と回転速度の差を確認。',
            'steps': [{'idea': long_dup, 'math': 's = (1500 - 1440) / 1500 = 0.04'}],
            'choice_reason': [],
            'conclusion': '正答は①です。',
            'checks': ['0.04確認。'],
        },
        'tactical': {
            'priority': 'ROI:高',
            'first_glance_cues': [long_dup + 'まず確認。'],
            'combat_steps': [{'step': 1, 'action': long_dup + '計算する。'}, {'step': 2, 'action': '0.04を選ぶ。'}],
            'conditions_and_risks': {'valid_conditions': '定常時。', 'error_risks': '分母ミス。'},
            'transfer_to_unseen': '応用同型。',
            'what_you_can_ignore': [],
            'fallback_if_blocked': '',
        },
    }
    with pytest.raises(ValueError, match='similarity'):
        validate_sections(key, tabs)


def test_non_past_html_topic_knowledge_full_2tab_parity():
    """Verify topics omitted from past-exam HTMLs (e.g., 原子力/新エネ/電子理論) get full 2-tab parity."""
    rationales = ['正しい。条件を満たす。'] * 4 + ['誤り。正しくは条件外。']
    tabs = build_knowledge_tabs(
        correct=5, rationales=rationales, goal='分類する', original_hint='定義を確認',
        steps=[{'idea':'条件と照合'}], checks=['全肢を確認'], priority='標準',
        first_glance_cues=['対象範囲'],
        combat_steps=[{'step':1,'action':'整理'}, {'step':2,'action':'比較'}],
        valid_conditions='明示された範囲', error_risks='逆読み', transfer_to_unseen='分類軸を使う')
    key = {'correct':5, 'formula':'', 'rationales':rationales}
    validate_all_topics_parity(key, tabs)
    rationales[0] = tabs['easy']['choice_reason'][0] = '誤り。訂正なし。'
    with pytest.raises(ValueError, match='correction'):
        validate_slot(dict(key, tabs=tabs))


def test_law_generator_calc_and_knowledge_all_pass_production_gate(monkeypatch):
    if not (ROOT / "data/private_1218.zip").exists():
        # Public checkout: exercise shuffling and verdict alignment on dummy text only.
        fake = dict(id="test", topic="分類", basis=UNVERIFIED_LAW_LABEL, stem="テスト",
                    choices_raw=[(str(i), i != 1, "正しい。確認。" if i != 1 else
                                  "誤り。正しくは対象外。") for i in range(5)],
                    goal="判断", original_hint="方針", steps=[dict(idea="照合")],
                    checks=["確認"], priority="標準", first_glance_cues=["分類"],
                    combat_steps=[dict(step=1, action="整理"), dict(step=2, action="判別")],
                    valid_conditions="範囲", transfer_to_unseen="適用")
        fake["error_risks="] = "逆読み"
        monkeypatch.setattr("tools.specialist.generators.law._private_templates", lambda: [fake])
    batch = generate_law_batch(seed=20270227, calc_count=6, knowledge_count=6)
    assert len(batch) == 12
    for item in batch:
        assert item['subject'] == 'law'
        assert item['unverified_law'] is True
        assert UNVERIFIED_LAW_LABEL in item['basis']
        assert len(item['choices']) == 5
        assert 1 <= item['correct'] <= 5
        validate_slot(item)
        validate_all_topics_parity(item, item['tabs'])


def test_production_cbt_allows_staged_unverified_law_and_keeps_strict_verified():
    item = generate_law_batch(seed=20270227, calc_count=1, knowledge_count=0)[0]
    staged_record = {
        'catalog': 'a' * 64,
        'index': 0,
        'status': 'approved',
        'hold': False,
        'kind': 'topic',
        'topic': item['topic'],
        'subject': 'law',
        'title': '法規 電気施設管理（需要率・不等率）',
        'keys': ['1.1'],
        'current': False,
        'unverified_law': True,
        'referenceDay': '2026-12-17',
        'validThrough': '2027-03-31',
        'slots': {'1.1': item},
    }
    validate([staged_record])
    # Without unverified_law=True, current=False must still be rejected
    strict_record = dict(staged_record, unverified_law=False)
    with pytest.raises(ValueError, match='law review expired'):
        validate([strict_record])


def test_online_mjs_syntax_valid():
    for rel in ('online/worker.mjs', 'online/publication.mjs'):
        r = subprocess.run(['node', '--check', str(ROOT / rel)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
