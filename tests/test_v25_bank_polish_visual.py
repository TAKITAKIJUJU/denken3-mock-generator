"""Student-only circuit view: public text and 360px instrumented rendering."""
from fractions import Fraction
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from denken3.engine_foundation.bank_engineering import format_choice
from denken3.engine_foundation.bank_learner import render_learner
from denken3.engine_foundation.bank_svg import (
    TITLES, render_learner_svg, render_learner_preview, render_svg,
)


def load(name, path):
    spec = spec_from_file_location(name, path)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_fixtures = load("_bank_fixtures", Path(__file__).with_name("test_v25_bank_visual.py"))
_driver = load("_bank_renderer", Path(__file__).resolve().parents[1] / "tools/render_theory_bank.py")


def case(kind):
    p = _fixtures.sample(kind)
    p["params"] = {k:str(Fraction(v)) for k,v in p["params"].items()}
    p["stem"] = render_learner(p)
    p["choices"] = [format_choice(i,p["target"]) for i in (1,2,3,4,5)]
    p.update(answer_id="private-key-sentinel", steps=["private-step-sentinel"])
    return p


@pytest.mark.parametrize("kind", tuple(TITLES))
def test_public_projection(kind):
    p = case(kind)
    svg = render_learner_svg(p)
    root = ET.fromstring(svg)
    assert root.get("aria-label") == TITLES[kind]
    assert all(not any(k.startswith("data-") for k in e.attrib) for e in root.iter())
    doc = render_learner_preview(p,svg)
    assert '<math ' in doc and doc.count('type="radio"')==5
    assert all(k not in doc for k in ("private-key-sentinel","private-step-sentinel","回路型:","問い:","条件:","c_f=","data-si"))
    with pytest.raises(ValueError):
        render_learner_preview(p, render_svg(p))
    with pytest.raises(ValueError):
        render_learner_preview(dict(p,stem="問い: old internal string"),svg)
    bad = dict(p,choices=["a","a","c","d","e"])
    with pytest.raises(ValueError):
        render_learner_preview(bad,svg)


def test_learner_geometry_all_topologies(tmp_path):
    metrics = _driver.capture([case(k) for k in TITLES],tmp_path,learner=True)
    assert all(m["pass"] and m["initiallyVisibleChoices"] >= 1 for m in metrics), [
        (m["kind"],m["pass"],m["firstChoiceTop"],m["clipped"],m["overlap"],m["small"])
        for m in metrics if not m["pass"] or m["initiallyVisibleChoices"]<1
    ]
