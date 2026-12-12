"""An offline smoke-test download with synthetic material and its own history."""

import argparse
from hashlib import sha256
from pathlib import Path

from .models import canonical
from .personal_practice import validate_courses
from .personal_web import offline_page

_MARKUP = '<math xmlns="http://www.w3.org/1998/Math/MathML"><mrow><mn>2</mn><mo>+</mo><mn>3</mn></mrow></math>'
_FIGURE = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 250 80" width="250" height="80">'
           '<rect x="10" y="10" width="230" height="60" fill="#ddeaf1" stroke="#174454" />'
           '<text x="38" y="47" font-size="20">操作確認用の図</text></svg>')


def fixture():
    question = {"number": "Q1", "stem": "表示・回答・保存を確認するための合成問題です。",
                "figure": _FIGURE, "solution_figure": "",
                "proof": {"digest": "a" * 64, "status": "ai-pass-personal", "source": "frozen-first"},
                "parts": [{"number": "", "prompt": "選択肢3を選び、保存して一覧へ戻ってください。",
                           "columns": [], "choices": [{"text": str(i), "math": _MARKUP if i == 5 else "", "cells": []}
                                                     for i in range(3, 8)],
                           "points": 1, "correct": 3, "formula": _MARKUP, "lines": ["2に3を加えると5です。"],
                           "rationales": []}]}
    doc = {"schema": "personal-mvp-v1", "revoked": [], "courses": [
        {"label": "操作確認用・合成問題", "note": "本番コースの履歴とは別の領域に保存します。",
         "seconds": 180, "questions": [question], "optional": [], "shuffled": False}
    ]}
    seal = sha256(canonical(doc)).hexdigest()
    return validate_courses(doc, seal), seal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    courses, seal = fixture()
    with args.output.open("xb") as handle:
        handle.write(offline_page(courses, seal))


if __name__ == "__main__":
    main()
