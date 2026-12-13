"""Behavioral checks for reusable composition, display and exam selection."""

import shutil

from playwright.sync_api import sync_playwright
import pytest
import sympy as sp

from denken3.audit import BlindResponse, audit_key
from denken3.choices import choice_label, numeric_issue, shown_number
from denken3.models import Choice
from denken3.theory.__main__ import intake
from denken3.theory.compose import PROGRAMS, RECIPES, Program, Step, independent
from denken3.theory.fixed import RULES_V2, RULES_V3, prepare
from denken3.theory.generate import generate
from denken3.theory.numeric import values
from denken3.theory.release import load_items
from denken3.theory.skills import observe, predictable_positions
from denken3.verify import verify


def test_invalid_model_and_true_b_dependency():
    with pytest.raises(ValueError, match="ordered physical model"):
        Program(("x",),(Step("a","divide",("x","a"),"invalid"),),("a",))
    for name, program in PROGRAMS.items():
        first, second = program.targets
        assert program.requires(second, first)
        item = generate(name, 791, revision=3)
        assert item.parts[1].depends_on == item.parts[0].id
        p = values(RECIPES[name], item.parameters)
        assert all(sp.simplify(x-y) == 0 for x,y in zip(program.run(**p),independent(name,p),strict=True))
        assert verify(item, RULES_V3.model_dump())["status"] == "audit_pending"
        item.parts[1].depends_on = None
        assert verify(item, RULES_V3.model_dump())["status"] == "rejected"


def test_numeric_display_and_nearest_gate_agree():
    example = Choice(id="large", value="12635", unit="ohm", rationale="fixture")
    assert shown_number(example, 2, 3) == "12600"
    assert choice_label(example, 2, numeric=True, significant=3) == "1.26 × 10⁴ Ω"
    assert choice_label(example, 2, numeric=True) == "12635.00 ohm"
    generated = generate("summing-amplifier-limit", 79, revision=3)
    numeric = generated.parts[1]
    assert numeric_issue(numeric) is None
    numeric.choices[0].value = numeric.choices[1].value
    assert numeric_issue(numeric) == "E_DIST_DISPLAY_DUP"


def test_observe_requires_actual_b_subpart_reference():
    spec = {"category":"B","stem":"図の回路はスイッチを閉じる。","circuits":[{}],
            "targets":[{"prompt":"電圧を求めよ。","formulas":["x"]},{"prompt":"前問で求めた電圧を用いよ。"}]}
    assert {"state-change","visual-read","structured-circuit","part-link","equation-evidence"} <= observe(spec)
    spec["targets"][1]["prompt"] = "この回路の電圧を求めよ。"
    assert "part-link" not in observe(spec)


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    root = tmp_path_factory.mktemp("r3-pack")
    output = []
    for seed in (20250831, 731, 2671):
        path = root / str(seed)
        summary = prepare(path, seed=seed, revision=3)
        output.append((path,summary))
    return output


def test_alternate_seeds_keep_plan_and_do_not_accept_old_audit(packs, tmp_path):
    packs_hashes = []
    for directory, summary in packs:
        assert summary["local_outcomes"] == {"audit_pending":18}
        assert summary["schematics_and_plots"] >= 12
        assert summary["demand_profile"]["skills"]["part-link"] == 4
        assert not summary["demand_profile"]["quality_flags"]
        items = load_items(directory)
        assert not predictable_positions(RULES_V3.model_dump(), items)
        packs_hashes.append({audit_key(verify(item,RULES_V3.model_dump())["hashes"]) for item in items.values()})
    assert len({frozenset(fingerprints) for fingerprints in packs_hashes}) == len(packs)
    historical = tmp_path / "r2"
    old = prepare(historical, revision=2)
    assert old["revision"] == 2
    first = next(iter(load_items(historical).values()))
    response = BlindResponse(question="Q1", audit_input_hash=audit_key(verify(first,RULES_V2.model_dump())["hashes"]),
                             independent_answer=[1], reasoning="Historical test", defects=[],confidence="high")
    assert len(intake(historical,[response])) == 1
    with pytest.raises(ValueError, match="mismatched audit"):
        intake(packs[0][0],[response])


def test_blind_pack_svg_and_tables_render_on_small_screens(packs):
    html = (packs[0][0]/"blind.html").read_text()
    assert "<script" not in html and "exam-data" not in html and "solution_figure" not in html
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=shutil.which("chromium"), args=["--no-sandbox"])
        for width in (320, 360, 390, 412):
            page = browser.new_page(viewport={"width":width,"height":810})
            requested = []
            page.on("request", lambda request: requested.append(request.url))
            page.set_content(html)
            if width == 360:
                page.locator("html").evaluate("(root) => root.style.fontSize = '20px'")
            assert not requested
            assert page.locator("section").count() == 18
            assert page.locator("table").count() == 2
            assert page.locator("html").evaluate("(root) => root.scrollWidth") <= width
            assert page.locator("svg").count() >= 12
            errors = page.locator("svg").evaluate_all("""(figures) => figures.flatMap((s, i) => {
              const box = s.viewBox.baseVal;
              return Array.from(s.querySelectorAll('text')).flatMap((t) => {
                const b=t.getBBox();
                if (!t.textContent.trim() || b.x < -1 || b.y < -1 ||
                    (box.width && (b.x+b.width > box.width+1 || b.y+b.height > box.height+1)))
                    return [String(i) + ': invalid label'];
                // Older Chromium expects an SVGPoint; newer engines also
                    // accept it. Keep the identical point and stroke assertion.
                    const center = s.createSVGPoint();
                    center.x = b.x + b.width/2; center.y = b.y + b.height/2;
                if (Array.from(s.querySelectorAll('polyline')).some(wire => wire.isPointInStroke(center)))
                    return [String(i) + ': label center on conductor'];
                if (Array.from(s.querySelectorAll('text')).some(other => {
                    if (other === t) return false;
                    const o=other.getBBox();
                    return Math.min(b.x+b.width,o.x+o.width)-Math.max(b.x,o.x)>2 &&
                           Math.min(b.y+b.height,o.y+o.height)-Math.max(b.y,o.y)>2;
                })) return [String(i) + ': overlapped labels'];
                return [];
              });
            })""")
            assert errors == []
        browser.close()
