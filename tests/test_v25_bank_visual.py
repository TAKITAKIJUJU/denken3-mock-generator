"""No corpus data or answer key is required for the display regression."""
from fractions import Fraction
import importlib.util
from pathlib import Path
from xml.etree import ElementTree as ET
import pytest
from denken3.engine_foundation.bank_svg import TITLES, REQUIRED, render_preview, render_svg

VALUES={"vin":"0.5","rin":"10000","rf":"40000","rail":"12","vcc":"12","vbe":"0.7",
    "rb":"470000","rc":"1000","re":"200","r1":"12000","r2":"3900","beta":"100","vs":"15",
    "vz":"5.1","rs":"470","rl":"2200","pmax":"0.3","r_ohm":"15","l_h":"1/20",
    "c_f":"1/10000","v_rms":"8","omega_rad_s":"100"}
def sample(kind):
    keys=REQUIRED[kind].split()
    target=("gain" if kind.startswith("opamp") else "vce" if kind.startswith("npn") else
            "iz" if kind=="zener" else "f0_hz" if kind=="parallel_resonance" else "z_ohm")
    return {"id":kind,"kind":kind,"target":target,"params":{k:VALUES[k] for k in keys},
        "stem":"合成表示試験。回路の条件は図中に示す。",
        "choices":[{"id":i,"text":str(i)+" Ω"} for i in range(1,6)]}

@pytest.mark.parametrize("kind",tuple(TITLES))
def test_diagram_values_are_bound_and_visible(kind):
    c=sample(kind); s=render_svg(c); tree=ET.fromstring(s)
    params={el.get("data-quantity"):el for el in tree.iter() if "data-quantity" in el.attrib}
    assert set(params)==set(c["params"])
    assert all(ET.QName(el.tag).text.endswith("text") and el.text and el.get("data-si")==str(Fraction(c["params"][k]))
               for k,el in params.items())
    k=next(iter(c["params"]))
    new={**c,"params":{**c["params"],k:str(Fraction(c["params"][k])*2)}}
    assert render_svg(new)!=s
    with pytest.raises(ValueError):render_preview(new,s)
    assert render_svg(c)==s
    assert "<math " in render_preview(c,s) and render_preview(c,s).count("<button ")==5

def test_invalid_params_and_html_escaping():
    c=sample("opamp_inv"); c["stem"]='<<script>>'; c["choices"][0]["text"]='<svg onload=alert(1)>'
    doc=render_preview(c,render_svg(c))
    assert '&lt;&lt;script&gt;&gt;' in doc and '&lt;svg onload=alert(1)&gt;' in doc and '<svg onload' not in doc
    c["params"].pop("rf")
    with pytest.raises(ValueError):render_svg(c)

def test_bank_360x780_all_topologies(tmp_path):
    path=Path(__file__).resolve().parents[1]/"tools/render_theory_bank.py"
    spec=importlib.util.spec_from_file_location("_bank_renderer",path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    records=mod.capture([sample(k) for k in TITLES],tmp_path)
    failures=[{k:v for k,v in m.items() if k not in ("labels","reachable","browser")}
              for m in records if not m["pass"]]
    assert failures==[]
