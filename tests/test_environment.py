"""Standalone environment checks using generated fixtures."""
import cmath
import shutil
import sqlite3
import xml.etree.ElementTree as ET

import pytest
from hypothesis import given, settings, strategies as st


def test_sqlite_search():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE occurrences (question INTEGER, code TEXT UNIQUE);
        CREATE VIRTUAL TABLE terms USING fts5(body, tokenize='trigram');
    """)
    db.executemany("INSERT INTO occurrences VALUES (?, ?)",
                   [(1, "H22-B15"), (1, "R5上-B15"), (2, "H22-B150")])
    for code in ("H22-B15", "R5上-B15"):
        assert db.execute("SELECT question FROM occurrences WHERE code = ?", (code,)).fetchall() == [(1,)]
    db.executemany("INSERT INTO terms(body) VALUES (?)", [
        ('電気抵抗と滑り インピーダンス H22-B15 R5上-B15 効率100% abc"def a_b a\\b',),
        ("効率1000 aXb abcXdef H22 B15",),
    ])

    def match(word):
        quoted = '"' + word.replace('"', '""') + '"'
        return db.execute("SELECT rowid FROM terms WHERE terms MATCH ?", (quoted,)).fetchall()

    def like(word):
        if not word.strip():
            return []
        escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return db.execute("SELECT rowid FROM terms WHERE body LIKE ? ESCAPE '\\'",
                          ("%" + escaped + "%",)).fetchall()

    for word in ("インピーダンス", "H22-B15", "R5上-B15", 'abc"def'):
        assert match(word) == [(1,)]
    assert match("抵抗") == []
    for word in ("抵抗", "滑り", "100%", "_", "\\", '"'):
        assert like(word) == [(1,)]
    assert like("") == like("  ") == []


def test_sympy_real_and_complex():
    import sympy as sp
    x = sp.Symbol("x")
    assert sp.solve(x * x - 9, x) == [-3, 3]
    measured = sp.simplify(100 / (8 + 6 * sp.I))
    assert measured == 8 - 6 * sp.I
    independent = cmath.rect(10, -cmath.phase(8 + 6j))
    assert complex(measured) == pytest.approx(independent)
    assert abs(measured) == 10


def test_pint():
    from pint import DimensionalityError, UnitRegistry
    units = UnitRegistry()
    assert (100 * units.V / (10 * units.ohm)).to("ampere").magnitude == 10
    assert (250 * units.milliampere).to("ampere").magnitude == pytest.approx(.25)
    with pytest.raises(DimensionalityError):
        (1 * units.henry).to("ohm")


def test_pydantic():
    from pydantic import BaseModel, ConfigDict, Field, ValidationError

    class Fixture(BaseModel):
        model_config = ConfigDict(strict=True, extra="forbid")
        magnitude: int = Field(gt=0)

    assert Fixture.model_validate_json('{"magnitude": 10}').model_dump() == {"magnitude": 10}
    for data in ({"magnitude": 0}, {"magnitude": "10"}, {"magnitude": 10, "extra": 1}):
        with pytest.raises(ValidationError):
            Fixture.model_validate(data)


@settings(max_examples=100, derandomize=True, database=None)
@given(st.integers(min_value=1, max_value=10000), st.integers(min_value=1, max_value=10000))
def test_hypothesis_unit_roundtrip(current, resistance):
    from fractions import Fraction
    voltage = Fraction(current, 1000) * resistance
    assert voltage / resistance * 1000 == current


def test_pymupdf(tmp_path):
    import pymupdf
    path = tmp_path / "audit.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "抵抗とインピーダンス", fontname="japan")
        page.draw_rect(pymupdf.Rect(72, 100, 200, 145), color=(0, 0, 0))
        doc.save(path)
    with pymupdf.open(path) as doc:
        page = doc[0]
        assert doc.page_count == 1
        assert "抵抗とインピーダンス" in page.get_text().replace(" ", "")
        assert page.get_text("blocks")[0][:4] == pytest.approx(page.get_text("words")[0][:4])
        assert len(page.get_drawings()) == 1
        pixmap = page.get_pixmap(clip=pymupdf.Rect(71, 99, 201, 146))
        assert (pixmap.width, pixmap.height) == (130, 47)
        assert len(set(pixmap.samples)) > 1
        assert pixmap.tobytes("png").startswith(b"\x89PNG")


def render_circuit():
    import schemdraw
    import schemdraw.elements as elm
    with schemdraw.Drawing(show=False, canvas="svg") as drawing:
        drawing += elm.SourceSin().up().label("AC", loc="left")
        drawing += elm.Resistor().right().label("R", loc="top")
        drawing += elm.Inductor().down().label("L", loc="right")
        drawing += elm.Line().left()
    return drawing.get_imagedata("svg").decode()


def render_math():
    from latex2mathml.converter import convert
    return convert(r"\frac{a}{b}+\sqrt{c}")


def test_svg():
    root = ET.fromstring(render_circuit())
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert len(root.findall(".//{http://www.w3.org/2000/svg}path")) >= 3
    assert {"AC", "R", "L"}.issubset(set(root.itertext()))


def test_mathml():
    root = ET.fromstring(render_math())
    assert root.tag == "{http://www.w3.org/1998/Math/MathML}math"
    for tag in ("mfrac", "msqrt"):
        assert root.find(f".//{{http://www.w3.org/1998/Math/MathML}}{tag}") is not None


def test_jinja2():
    from jinja2 import Environment, StrictUndefined
    env = Environment(autoescape=True, undefined=StrictUndefined)
    assert env.from_string("<p>{{ value }}</p>").render(value="<em>&") == "<p>&lt;em&gt;&amp;</p>"
    with pytest.raises(Exception, match="value"):
        env.from_string("{{ value }}").render()


@pytest.mark.parametrize("width", [320, 360, 390, 412])
def test_playwright_offline(width):
    from jinja2 import Environment
    from markupsafe import Markup
    from playwright.sync_api import sync_playwright

    url = "https://audit.invalid/fixture"
    template = Environment(autoescape=True).from_string("""<!doctype html>
    <meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>監査</title><style>svg {max-width:100%; height:auto} body {margin:8px}</style>
    <p id="literal">{{ literal }}</p>{{ math }}{{ svg }}
    <label><input type="radio" name="choice">確認</label>
    <button>採点</button><output></output><p hidden>解説</p>
    <script>
    document.querySelector("button").onclick = () => {
        if (document.querySelector("input").checked) {
            document.querySelector("output").textContent = "1 / 1";
            document.querySelector("p[hidden]").hidden = false;
            localStorage.setItem("audit-score", "1");
        }
    };
    if (localStorage.getItem("audit-score") === "1")
        document.querySelector("output").textContent = "1 / 1";
    </script>""")
    literal = "<em>文字列</em>"
    html = template.render(literal=literal, math=Markup(render_math()),
                           svg=Markup(render_circuit()))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        ctx = browser.new_context(offline=True, viewport={"width": width, "height": 750},
                                  is_mobile=True, has_touch=True)
        page = ctx.new_page()
        errors, external, dialogs = [], [], []
        ctx.on("request", lambda request: external.append(request.url)
               if request.url != url and request.url.startswith(("http:", "https:", "ws:", "wss:")) else None)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("dialog", lambda dialog: (dialogs.append(dialog.type), dialog.dismiss()))
        ctx.route(url, lambda route: route.fulfill(body=html, content_type="text/html; charset=utf-8"))
        page.goto(url)
        assert not page.evaluate("navigator.onLine")
        assert page.locator("#literal").inner_text() == literal
        assert page.locator("#literal em").count() == 0
        assert page.locator("mfrac").bounding_box()["height"] > page.locator("mfrac mi").first.bounding_box()["height"]
        assert page.locator("svg").bounding_box()["width"] > 0
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("radio").check()
        page.get_by_role("button", name="採点").click()
        assert page.locator("output").inner_text() == "1 / 1"
        assert page.get_by_text("解説").is_visible()
        page.reload()
        assert page.locator("output").inner_text() == "1 / 1"
        assert not errors and not external and not dialogs
        print(f"{width}px Chromium {browser.version}, HTTP(S)/WS requests: {len(external)}")
        browser.close()
