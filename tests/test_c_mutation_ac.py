"""Synthetic inputs only; official evidence stays private."""
from copy import deepcopy
from time import monotonic
import json
import pytest

from denken3 import c_mutation_ac as ac, c_producer


FREQ = dict(v_rms=120,i_mA=12000,r_ohm=6,frequency_hz=60,next_hz=45)
CAP = dict(v_rms=20,i_mA=220,frequency_hz=800,cap_uF=3)


def make(s, mode="numeric", seed=1):
    g = ac.generate("ac",mode,s,seed,64,monotonic()+5)
    row = g["row"]
    row["number"] = 4
    p, = row["parts"]
    p["points"] = 5
    obj=dict(subject="theory",sitting="theory:2010:annual",day=None,id="test",row=row)
    view,=json.loads(c_producer.projection([obj]))
    return view,p,g


@pytest.mark.parametrize("s",[FREQ,CAP])
@pytest.mark.parametrize("mode",ac.MODES)
def test_consistent(s,mode):
    keys=set()
    for seed in range(30):
        v,p,g=make(s,mode,seed)
        assert g==make(s,mode,seed)[2]
        r=ac.verify_visible(v)
        assert r["choice"]==p["correct"] and r["unit"]==g["unit"]
        ac.verify_opened(v,r,p)
        assert not c_producer._screen(p,v["row"]["figure"])["errors"]
        keys.add(r["choice"])
    assert len(keys)>1


@pytest.mark.parametrize("spec",[dict(FREQ,v_rms=0),dict(FREQ,i_mA=True),dict(CAP,cap_uF=-1),
                                 dict(CAP,i_mA=30000),dict(FREQ,next_hz=60),dict(FREQ,tag="x")])
def test_unsupported_source(spec):
    assert ac.generate("ac","numeric",spec,1,64,monotonic()+1)["hold"]=="invalid-input"


def test_blind_no_author(monkeypatch):
    v,p,_=make(FREQ)
    def forbidden(*args):
        raise AssertionError
    for name in ("_draw","_options","_diagram","_phasor","_valid","generate","_render","rounded"):
        monkeypatch.setattr(ac,name,forbidden)
    assert ac.verify_visible(v)["choice"]==p["correct"]


@pytest.mark.parametrize("fault",["amp","sign","wire","plate","freq","basis","peak","rounding",
                                   "short","unit","cue","changed","opt","duplicate","degenerate","phase"])
def test_display_reject(fault):
    v,p,g=make(CAP,"condition")
    row=v["row"]
    part=row["parts"][0]
    opts=part["choices"]
    if fault in ("amp","sign","wire","plate","freq","basis","peak","short","phase"):
        name,old,new={
            "amp":("figure"," mA"," A"),
            "sign":("figure","M12 91V60","M12 60V91"),
            "wire":("figure","40H170","40H169"),
            "plate":("figure","V55","V35"),
            "freq":("stem"," Hz"," kHz"),
            "basis":("stem","最大値","実効値"),
            "peak":("figure","√2",""),
            "short":("stem","直列","並列"),
            "phase":("stem","単相","三相線間"),
        }[fault]
        assert old in row[name]
        row[name]=row[name].replace(old,new)
    elif fault=="rounding":
        part["prompt"]=part["prompt"].replace("第3位","第2位")
    elif fault=="unit":
        opts[0]["text"]=opts[0]["text"].replace("Ω","V")
    elif fault=="cue":
        part["correct"]=1
    elif fault=="changed":
        opts[p["correct"]-1]["text"]="9999.99 Ω"
    elif fault=="opt":
        opts[p["correct"]%5]["text"]=opts[p["correct"]-1]["text"]
    elif fault=="duplicate":
        opts[3]["text"]=opts[4]["text"]
    elif fault=="degenerate":
        for field in ("stem","figure"):
            row[field]=row[field].replace(str(g["params"]["i_mA"])+" mA","50000 mA")
    with pytest.raises(ValueError):
        ac.verify_visible(v)


@pytest.mark.parametrize("name",["lines","rationales","correct"])
def test_opened(name):
    v,p,_=make(CAP,"inverse")
    r=ac.verify_visible(v)
    bad=deepcopy(p)
    if name=="correct":
        bad[name]=p["correct"]%5+1
    else:
        bad[name][-1]+="!"
    with pytest.raises(ValueError):
        ac.verify_opened(v,r,bad)


def test_rc_lead():
    i=ac._phasor(3,4,10)
    assert i==pytest.approx(1.2+1.6j)
    assert 10*i.conjugate()==pytest.approx(12-16j)


def test_exact_half_cell_and_unique_solution():
    # Synthetic exact impedance magnitudes 5 and 3.75; inverse voltage
    # at 3.004 A lands on a half-hundredth boundary. Neither cell allowed.
    v,_,_=make(FREQ,"inverse")
    row=v["row"]
    row["stem"]=(ac._STEM + "図の初期設定は抵抗 3 Ω、静電容量 C、周波数 45 Hz、"
                 "電圧実効値 15 V、電流実効値 3000 mA である。次に周波数 80 Hz、電流実効値 3004 mA とする。")
    row["figure"]=ac._diagram("3 Ω","C",45,"15",3000)
    for o,x in zip(row["parts"][0]["choices"],("8.70","11.26","11.27","12.00","16.00"),strict=True):
        o["text"]=x+" V"
    with pytest.raises(ValueError):
        ac.verify_visible(v)
    row["stem"]=row["stem"].replace("3004 mA","3200 mA")
    assert ac.verify_visible(v)["choice"]==4
