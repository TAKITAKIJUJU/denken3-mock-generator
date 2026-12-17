"""Validate visible strings, never serialized markup or question IDs."""
import re
from xml.etree import ElementTree as ET

BAD=re.compile(r'[一-龥々]したがって|(?<![\d.])\d{6,}|。。|、、|\{\{|\}\}|\{[a-zA-Z_0-9]+\}')

def lint(text):
    if BAD.search(text):
        raise ValueError('Japanese display lint: '+BAD.search(text)[0])

def check_question(row):
    lint(row['stem'])
    if row['figure']:
        for node in ET.fromstring(row['figure']).itertext():lint(node)
    for p in row['parts']:
        for text in [p['prompt'],*p['lines'],*p['rationales']]:lint(text)
        for choice in p['choices']:
            lint(choice['text'])
            if choice['math']:
                for node in ET.fromstring(choice['math']).itertext():lint(node)

DUPLICATE_VERDICT = re.compile(r'^(正しい|誤り)。(?:\s*(?:正しい|誤り)(?:記述)?。)+')

def normalize_reason(text):
    return DUPLICATE_VERDICT.sub(r'\1。', text)

def lint_knowledge(correct, conclusion, reasons):
    if type(correct) is not int or not 1 <= correct <= 5:
        raise ValueError('invalid key')
    if (re.findall('[①-⑳]', conclusion) != [chr(0x2460 + correct - 1)]
            or re.search(r'合わない[は「]です|[は「]です。|�', conclusion)):
        raise ValueError('knowledge conclusion mismatch')
    for text in reasons:
        if DUPLICATE_VERDICT.match(text):
            raise ValueError('duplicate verdict')
        lint(text)
    lint(conclusion)
