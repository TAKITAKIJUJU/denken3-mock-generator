"""Production-schema 2-tab explanation builder for ALL 22 topics (calculation & knowledge equally)."""
from .japanese import normalize_reason
from .review_tabs import validate_all_topics_parity


def build_calculation_tabs(
    *,
    correct: int,
    formula: str,
    goal: str,
    original_hint: str,
    steps: list[dict],
    conclusion: str,
    checks: list[str],
    priority: str,
    first_glance_cues: list[str],
    combat_steps: list[dict],
    valid_conditions: str,
    error_risks: str,
    transfer_to_unseen: str,
    what_you_can_ignore: list[str] | None = None,
    fallback_if_blocked: str = '',
) -> dict:
    """Build and strictly validate 2-tab explanations for calculation problems."""
    tabs = {
        'easy': {
            'goal': goal,
            'originalHint': original_hint,
            'steps': steps,
            'choice_reason': [],
            'conclusion': conclusion,
            'checks': checks,
        },
        'tactical': {
            'priority': priority,
            'first_glance_cues': first_glance_cues,
            'combat_steps': combat_steps,
            'conditions_and_risks': {
                'valid_conditions': valid_conditions,
                'error_risks': error_risks,
            },
            'transfer_to_unseen': transfer_to_unseen,
            'what_you_can_ignore': list(what_you_can_ignore or []),
            'fallback_if_blocked': fallback_if_blocked,
        },
    }
    key = {'correct': correct, 'formula': formula, 'rationales': []}
    validate_all_topics_parity(key, tabs)
    return tabs


def build_knowledge_tabs(
    *,
    correct: int,
    rationales: list[str],
    goal: str,
    original_hint: str,
    steps: list[dict],
    checks: list[str],
    priority: str,
    first_glance_cues: list[str],
    combat_steps: list[dict],
    valid_conditions: str,
    error_risks: str,
    transfer_to_unseen: str,
    what_you_can_ignore: list[str] | None = None,
    fallback_if_blocked: str = '',
    conclusion: str | None = None,
) -> dict:
    """Build and strictly validate 2-tab explanations for knowledge/memorization/law problems.

    Guarantees full parity with calculation problems:
    - Tab A (tactical): rapid cues, elimination steps (>=2), boundary traps, unseen transfer.
    - Tab B (easy): conceptual overview/steps, all 5 choice reasons with false-statement corrections, checks.
    """
    if type(correct) is not int or not 1 <= correct <= 5:
        raise ValueError('invalid correct choice index')
    norm_reasons = [normalize_reason(r) for r in rationales]
    symbol = '①②③④⑤'[correct - 1]
    final_conclusion = conclusion or f'正答は{symbol}です。全5肢の正誤と誤文の直し方を順に確認します。'
    tabs = {
        'easy': {
            'goal': goal,
            'originalHint': original_hint,
            'steps': steps,
            'choice_reason': norm_reasons,
            'conclusion': final_conclusion,
            'checks': checks,
        },
        'tactical': {
            'priority': priority,
            'first_glance_cues': first_glance_cues,
            'combat_steps': combat_steps,
            'conditions_and_risks': {
                'valid_conditions': valid_conditions,
                'error_risks': error_risks,
            },
            'transfer_to_unseen': transfer_to_unseen,
            'what_you_can_ignore': list(what_you_can_ignore or []),
            'fallback_if_blocked': fallback_if_blocked,
        },
    }
    key = {'correct': correct, 'formula': '', 'rationales': norm_reasons}
    validate_all_topics_parity(key, tabs)
    return tabs
