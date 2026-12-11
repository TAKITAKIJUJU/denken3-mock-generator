from collections import Counter
from pathlib import Path
import re
import shutil

from playwright.sync_api import sync_playwright
import pytest

from denken3.exam_session import POWER
from denken3.power import FAMILIES, SLOTS
from denken3.subject_candidates import generate, verify_candidate
from denken3.verify import verify

GEOMETRY = (Path(__file__).parent / "browser/svg_geometry.js").read_text()


@pytest.mark.parametrize("seed", [20250831, 731, 2671])
def test_power_locally_verifies_scoring_knowledge_and_figures(seed):
    rules = POWER.model_dump(mode="json")
    entries = {}
    for index, (name, points) in enumerate(SLOTS):
        family = FAMILIES[name]
        item = generate("power", name, family, seed + index*17, points)
        entry = verify_candidate(item, family, points, rules)
        assert generate("power", name, family, seed + index*17, points) == item
        assert verify(item, rules)["status"] != "audit_pending"
        entries[name] = entry
    assert Counter(e.item.section for e in entries.values()) == {"A": 14, "B": 3}
    assert sum(p.points for e in entries.values() for p in e.item.parts) == 100
    assert sum(len(e.item.parts) for e in entries.values()) == POWER.graded_targets == 20
    assert len({e.item.topic for e in entries.values()}) == 9
    from denken3.exam import ENV, public_item
    view = [public_item(entry) | {"number": f"Q{n}", "hash": "a"*64}
            for n, entry in enumerate(entries.values(), 1)]
    html = ENV.get_template("blind.html.j2").render(questions=view)
    assert not re.search(r"<script|exam-data|rationale", html)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 320, "height": 810})
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        page.set_content(html)
        assert page.locator("li").count() == 100 and page.locator("svg").count() == 2
        assert page.evaluate(GEOMETRY) == []
        assert page.locator("html").evaluate("(root) => root.scrollWidth") <= 320
        assert not requests
    contaminated = entries["transmission-phase-loss"].item.model_copy(update={"stem": "fixture mutation"})
    with pytest.raises(ValueError, match="differs"):
        verify_candidate(contaminated, FAMILIES[contaminated.id], (5,), rules)


def test_power_small_domain_disagreement_is_rejected():
    from dataclasses import replace
    family = replace(FAMILIES["hydro-net-head"], independent=lambda **params: (0,))
    with pytest.raises(ValueError, match="independent calculation mismatch"):
        generate("power", "hydro-net-head", family, 731, (5,))
