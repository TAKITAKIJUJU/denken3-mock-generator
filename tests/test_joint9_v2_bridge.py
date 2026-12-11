import pytest

from denken3.audit import BlindResponse
from denken3.joint9_v2_bridge import accept_response, audit_html, checked_svg, held_candidate


@pytest.mark.parametrize("subject", ("theory", "power", "law"))
def test_bridge_projects_only_public_fields(subject):
    html = audit_html(subject, 10001)
    assert html.count("<section>") == 3
    assert all(token not in html for token in ("private_record", "diagnostics", "rationales",
                                                "professional_approval_status", "<script"))
    if subject == "law":
        assert '<th scope="row">' in html


def test_law_stays_held_and_stale_audit_is_rejected():
    family = "LW_TECH_BGROUND_B"
    result = held_candidate(family, 10001)
    assert result.private_record["status"] == "HOLD"
    key = result.private_record["hash"]
    receipt = BlindResponse(question="Q1", audit_input_hash=key, independent_answer=result.answers,
                            reasoning="Synthetic fixture", defects=[], confidence="high")
    status = accept_response(family, "law", 10001, key, 2, receipt, "hold")
    assert status["professional_approval"] == "pending_not_approved"
    with pytest.raises(ValueError, match="disposition"):
        accept_response(family, "law", 10001, key, 2, receipt, "pass")
    with pytest.raises(ValueError, match="stale"):
        accept_response(family, "law", 10001, "0"*64, 2, receipt, "hold")


def test_rounded_svg_does_not_relax_other_svg_checks():
    prefix = '<svg xmlns="http://www.w3.org/2000/svg">'
    assert checked_svg(prefix+'<rect rx="4"/></svg>')
    with pytest.raises(ValueError):
        checked_svg(prefix+'<rect rx="4" onload="bad()"/></svg>')
    with pytest.raises(ValueError):
        checked_svg(prefix+'<rect rx="url(example)"/></svg>')
