"""Optional private supplement for one pinned R5e paper and production 2-tab validator."""
import base64, json, re
from pathlib import Path
from .japanese import (
    jaccard_similarity,
    lint,
    lint_easy_jargon,
    lint_knowledge,
    normalize_reason,
)


def supplement(path):
    src = Path(path).read_text()
    if src.lstrip().startswith('{'):
        return json.loads(src)
    # A delivered offline file is also the private source for repeat builds.
    payload = json.loads(re.search(r'id="offline">(.*?)</script>', src, re.S)[1])
    keys = json.loads(base64.b64decode(payload['courses'][0]['packed']))
    return {slot: v['tabs'] for slot, v in keys.items()}


def validate_sections(key, t):
    easy, combat = t['easy'], t['tactical']
    reasons = easy['choice_reason']
    expected = [normalize_reason(s) for s in key['rationales']]
    if reasons != ([] if key['formula'] else expected) or (reasons and len(reasons) != 5):
        raise ValueError('choice evidence')
    if reasons:
        lint_knowledge(key['correct'], easy['conclusion'], reasons)
    a = [easy['goal'], easy['originalHint'], easy['conclusion'], *easy['checks'], *reasons]
    if not easy['checks'] or not easy['steps']:
        raise ValueError('missing working')
    for step in easy['steps']:
        a.append(step['idea'])
        if not reasons:
            a.append(step['math'])
    risk = combat['conditions_and_risks']
    b = [
        combat['priority'],
        *combat['first_glance_cues'],
        risk['valid_conditions'],
        risk['error_risks'],
        combat['transfer_to_unseen'],
        *combat['what_you_can_ignore'],
    ]
    if combat['fallback_if_blocked']:
        b.append(combat['fallback_if_blocked'])
    if not combat['first_glance_cues'] or len(combat['combat_steps']) < 2:
        raise ValueError('missing strategy')
    for i, step in enumerate(combat['combat_steps'], 1):
        if step['step'] != i:
            raise ValueError('step order')
        b.append(step['action'])
    if set(a) & set(b):
        raise ValueError('duplicated explanation')
    for s in a:
        if not s.strip():
            raise ValueError('empty field')
        lint(s)
        lint_easy_jargon(s)
    for s in b:
        if not s.strip():
            raise ValueError('empty field')
        lint(s)
    joined_a = ''.join(a)
    joined_b = ''.join(b)
    if len(joined_a) >= 25 and len(joined_b) >= 25 and jaccard_similarity(joined_a, joined_b) >= 0.55:
        raise ValueError('duplicated explanation similarity')


def validate_all_topics_parity(key, t):
    """Strict 2-tab parity check for ALL 22 topics and knowledge/memorization questions."""
    validate_sections(key, t)
    easy = t['easy']
    reasons = easy['choice_reason']
    if not key.get('formula'):
        # Knowledge / memorization / law questions MUST explain every choice AND correct false statements
        if len(reasons) != 5:
            raise ValueError('knowledge requires all 5 choice reasons')
        false_reasons = [r for r in reasons if r.startswith('誤り')]
        if not all(
            re.search(r'正しくは|ではなく|正しい表現|が正しい', r) for r in false_reasons
        ):
            raise ValueError('knowledge false choices require explicit correction')


def attach(keys, notes):
    if set(keys) != set(notes) or len(keys) != 20:
        raise ValueError('pilot coverage')
    for slot, t in notes.items():
        a, b = t['easy'], t['tactical']
        if isinstance(a, dict):
            if not keys[slot]['formula']:
                # Derive the label from the scoring key, never from display prose.
                number = keys[slot]['correct']
                if type(number) is not int or number not in range(1, 6):
                    raise ValueError('invalid key')
                a = dict(
                    a,
                    conclusion='正答は' + '①②③④⑤'[number - 1] + 'です。各肢の根拠を順に確認しましょう。',
                    choice_reason=[normalize_reason(s) for s in a['choice_reason']],
                )
                t = dict(t, easy=a)
            validate_sections(keys[slot], t)
            keys[slot]['tabs'] = t
            continue
        if not a or len(b) != 3 or set(a) & set(b):
            raise ValueError('review content')
        for s in a + b:
            if not s.strip():
                raise ValueError('blank')
            lint(s)
        keys[slot]['tabs'] = t


def install(page, script):
    root = Path(__file__).parent
    anchor = '  const notes = review.teaching;'
    if script.count(anchor) != 1:
        raise ValueError('review hook')
    script = script.replace(
        anchor,
        '''  if (review.tabs) details = pilotPanels(details, review);
''' + anchor,
    )
    script = script.replace(
        'const details = element("details", undefined, target);',
        'let details = element("details", undefined, target);',
    )
    script = script.replace(
        'safeMarkup(review.formula, details);',
        'if (!review.tabs) safeMarkup(review.formula, details);',
    )
    script += '\n' + (root / 'review_tabs.js').read_text()
    return page.replace('</style>', (root / 'review_tabs.css').read_text() + '</style>'), script
