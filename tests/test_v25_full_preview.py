"""No fixture stems or keys are needed from any past exam."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("v25fullpreview", Path(__file__).resolve().parents[1] / "tools/render_theory_full_preview.py")
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)


def fixture():
    return {"items": [{"number": n, "domain": d, "shared_stem": "", "parts": [{
        "id": f"sample-{n}", "domain": d, "stem": f"独立サンプル {n}。", "svg": "",
        "choices": [{"id": str(i), "text": f"{i}.00 V"} for i in range(1,6)],
        "answer_id": "2", "steps": ["<private-review-only>"], "untrusted": "<script>equals(1)</script>",
    }]} for n,d in enumerate(preview.DOMAINS,1)]}


def test_only_selected_questions_student_projection_and_explicit_review():
    exam=fixture()
    selected=preview.select(exam)
    assert len(selected)==5 and [x[0]["number"] for x in selected]==[1,2,3,4,5]
    doc=preview.student_html(*selected[0])
    assert doc.count('type="radio"')==5
    assert "<script>" not in doc and "private-review-only" not in doc and "answer_id" not in doc
    review=preview.review_fragment(selected[0], doc, b"example-only")
    assert "&lt;private-review-only&gt;" in review and "<private-review-only>" not in review
    assert "<details>" in review and "正答（2）" in review


def test_untrusted_svg_nonunique_choices_and_missing_domain_rejected():
    exam=fixture()
    row=preview.select(exam)[0]
    part=row[2]
    part["svg"]='<svg xmlns="http://www.w3.org/2000/svg"><image href="http://example.invalid/a"/></svg>'
    with pytest.raises(ValueError): preview.student_html(*row)
    part["svg"]=""
    part["choices"][2]=part["choices"][1]
    with pytest.raises(ValueError): preview.student_html(*row)
    with pytest.raises(ValueError): preview.select({"items":exam["items"][:-1]})

def test_ten_schemdraw_sketches_against_existing_shell_and_geometry():
    """360 px native SVG: glyph clipping, labels crossing wires, element bounds."""
    import shutil
    from playwright.sync_api import sync_playwright
    from denken3.engine_foundation.full_family_svg import sketch
    families={
        "electrostatics": ["cap_series_voltage","cap_share_voltage"],
        "magnetism": ["flux_ramp_emf","motional_emf"],
        "dc": ["loaded_divider","match_power"],
        "three_phase": ["delta_active_power","star_line_current"],
        "measurement": ["ammeter_shunt","voltmeter_multiplier"],
    }
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which("chromium"),args=["--disable-dev-shm-usage"])
        try:
            page=browser.new_page(viewport={"width":360,"height":780},device_scale_factor=1,is_mobile=True)
            for major in fixture()["items"]:
                for kind in families[major["domain"]]:
                    part=major["parts"][0];part["svg"]=sketch(kind)
                    page.set_content(preview.student_html(major,0,part));page.evaluate("document.fonts.ready")
                    metrics=preview._metrics(page)
                    assert metrics["svgWidth"]>=300 and metrics["fontMin"]>=12 and metrics["strokeMin"]>=1, kind
                    assert not any(metrics[k] for k in ("clipped","overlap","crossings","small")), (kind,metrics)
        finally: browser.close()
