"""Validate visible strings, never serialized markup or question IDs."""
import re
from xml.etree import ElementTree as ET

BAD = re.compile(r'[一-龥々]したがって|(?<![\d.])\d{6,}|。。|、、|\{\{|\}\}|\{[a-zA-Z_0-9]+\}')

# Past-exam HTML final edition (v4 audit P0/P1) guards
RAW_LATEX = re.compile(
    r'\\(?:frac|sqrt|times|cdot|text|mathrm|mathbf|left|right|sum|int|alpha|beta|gamma|delta|theta|omega|pi|mu|varepsilon|phi|psi|Omega|Delta|Sigma)\b'
    r'|(?<!\\)_{[^{}]+}'
    r'|(?<!\\)\^{[^{}]+}'
    r'|\\\\'
)

INTERNAL_KEY = re.compile(
    r'\b(?:side_by_side|voltage_source|current_source|angle_deg|components|series_divider|parallel_[a-z0-9_]*|distractor_ops|swap_traps|layout_data|panel_spec|raw_json)\b'
)

FORBIDDEN_JARGON_TAB_B = (
    '微積分',
    '微分',
    '積分',
    '積和公式',
    '非負',
    '偶関数',
    '奇関数',
    '直交性',
    'フーリエ級数',
)

GENERIC_FIGURE_BRIDGE = re.compile(
    r'(?:^|[。！？、はを\n\s])(?:下図参照|右図参照|左図参照|図のとおり|上図参照|図を参照)[。．.]?(?:\s|$)'
)


def strip_annotations(text):
    return re.sub(r'<annotation\b[^>]*>.*?</annotation>', ' ', text, flags=re.I | re.S)


def lint(text):
    visible = strip_annotations(text)
    if BAD.search(visible):
        raise ValueError('Japanese display lint: ' + BAD.search(visible)[0])
    if RAW_LATEX.search(visible):
        raise ValueError('Raw LaTeX exposure: ' + RAW_LATEX.search(visible)[0])
    if INTERNAL_KEY.search(visible):
        raise ValueError('Internal key exposure: ' + INTERNAL_KEY.search(visible)[0])


def lint_easy_jargon(text):
    visible = strip_annotations(text)
    for term in FORBIDDEN_JARGON_TAB_B:
        if term in visible:
            raise ValueError('Forbidden Tab B jargon: ' + term)


def lint_figure_bridge(text, has_figure=False):
    if has_figure and GENERIC_FIGURE_BRIDGE.search(text):
        raise ValueError('Generic figure bridge without concrete focus guide')


def check_svg_text_bounds(svg_xml):
    root = ET.fromstring(svg_xml)
    vb = root.attrib.get('viewBox') or root.attrib.get('viewbox')
    if not vb:
        return
    parts = re.split(r'[\s,]+', vb.strip())
    if len(parts) != 4:
        raise ValueError('Invalid SVG viewBox: ' + vb)
    min_x, min_y, width, height = [float(p) for p in parts]
    max_x, max_y = min_x + width, min_y + height
    seen = {}
    for elem in root.iter():
        if elem.tag.split('}')[-1].lower() != 'text':
            continue
        txt = ''.join(elem.itertext()).strip()
        if not txt:
            continue
        x_raw, y_raw = elem.attrib.get('x'), elem.attrib.get('y')
        if x_raw is None or y_raw is None:
            continue
        x = float(re.sub(r'px$', '', x_raw.strip()))
        y = float(re.sub(r'px$', '', y_raw.strip()))
        if x < min_x or x > max_x or y < min_y or y > max_y:
            raise ValueError(f'SVG text out of viewBox: {txt[:20]} ({x},{y})')
        coord = (round(x, 1), round(y, 1))
        if coord in seen and seen[coord] != txt:
            raise ValueError(f'SVG text collision at {coord}: {seen[coord][:12]} / {txt[:12]}')
        seen[coord] = txt


def jaccard_similarity(text_a, text_b):
    norm_a = re.sub(r'\s+', '', text_a)
    norm_b = re.sub(r'\s+', '', text_b)
    if len(norm_a) < 2 or len(norm_b) < 2:
        return 0.0
    ba = {norm_a[i:i + 2] for i in range(len(norm_a) - 1)}
    bb = {norm_b[i:i + 2] for i in range(len(norm_b) - 1)}
    return len(ba & bb) / len(ba | bb)


def check_question(row):
    lint(row['stem'])
    if row['figure']:
        check_svg_text_bounds(row['figure'])
        for node in ET.fromstring(row['figure']).itertext():
            lint(node)
    for p in row['parts']:
        for text in [p['prompt'], *p['lines'], *p['rationales']]:
            lint(text)
            lint_figure_bridge(text, has_figure=bool(row['figure']))
        for choice in p['choices']:
            lint(choice['text'])
            if choice['math']:
                for node in ET.fromstring(choice['math']).itertext():
                    lint(node)


DUPLICATE_VERDICT = re.compile(r'^(正しい|誤り)。(?:\s*(?:正しい|誤り)(?:記述)?。)+')


def normalize_reason(text):
    return DUPLICATE_VERDICT.sub(r'\1。', text)


def lint_knowledge(correct, conclusion, reasons):
    if type(correct) is not int or not 1 <= correct <= 5:
        raise ValueError('invalid key')
    if (re.findall('[①-⑳]', conclusion) != [chr(0x2460 + correct - 1)]
            or re.search(r'合わない[は「]です|[は「]です。|\ufffd', conclusion)):
        raise ValueError('knowledge conclusion mismatch')
    for text in reasons:
        if DUPLICATE_VERDICT.match(text):
            raise ValueError('duplicate verdict')
        lint(text)
    lint(conclusion)
