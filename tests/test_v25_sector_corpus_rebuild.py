"""Synthetic-only tests; no licensed examples, answers, or registry committed."""
import hashlib

import pytest

from tools.rebuild_sector_corpora import official, verified


def test_project_two_part_content_but_not_list_of_choices():
    header = "問 7　共通の測定条件を用いる架空の点検問題。"
    page = header+"\n(a) 最初の測定で用いる量を選んでください。\n(1) FIRST_DISPLAY_CHOICE\n(b) 次の測定に使う量を選んでください。\n(1) SECOND_DISPLAY_CHOICE"
    stem,prompts=official({"question_no":7,"source_pages":[1],"parts":[{},{}]},[page])
    assert len(prompts)==2 and not any("DISPLAY_CHOICE" in x for x in [stem,*prompts])
    assert "(a)" in prompts[0] and "(b)" in prompts[1]


@pytest.mark.parametrize("pages,body", [
    ([0],"問7 unique-looking but bad page"), ([2],"問7 single valid page only"),
    ([1],"問70 wrong heading must not be taken as question seven"),
    ([1],"問7 two possible headings cannot be resolved\n問7 repeated"),
    ([1],"問7 sufficiently long shared instruction\n(a) first subprompt but no second"),
])
def test_bad_or_ambiguous_official_page_rejected(pages, body):
    with pytest.raises(ValueError, match="HOLD"):
        official({"question_no":7,"source_pages":pages,"parts":[{},{}]},[body])


def test_changed_source_bytes_held(tmp_path):
    p=tmp_path/"fixture";p.write_bytes(b"baseline")
    digest=hashlib.sha256(b"baseline").hexdigest()
    assert verified(p,digest)==b"baseline"
    p.write_bytes(b"updated")
    with pytest.raises(ValueError,match="input byte pin"):
        verified(p,digest)
