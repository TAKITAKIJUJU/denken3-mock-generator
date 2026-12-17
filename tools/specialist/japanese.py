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
