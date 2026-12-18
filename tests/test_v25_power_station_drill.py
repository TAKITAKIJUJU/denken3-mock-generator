"""Only synthetic examples; no private question text, author credentials or stored answers."""
from copy import deepcopy
import pytest
from denken3.engine_foundation import power_station_drill as d

@pytest.mark.parametrize("family,data",[(d.DC,(180,5,85,24,30)),(d.DC,(200,6,80,15,45)),
                                         (d.MAG,(300,11,1800)),(d.OPEN,(80,440)),(d.OPEN,(150,660))])
def test_printed_independent_and_order(family,data):
    p=d.create(family,data,9)['parts'][0]
    v={'stem':p['stem'],'choices':list(reversed(p['choices']))}
    assert d.blind('',v)==p['answer_id']
    assert len(set(c['text'] for c in v['choices']))==5
    assert len(p['distractor_reasons'])==4

@pytest.mark.parametrize("family,data,clause",[(d.DC,(180,5,85,24,30),'追加消費'),(d.OPEN,(90,415),'平衡'),(d.MAG,(300,11,1800),'正弦波')])
def test_missing_visible_conditions_or_ambiguous_options(family,data,clause):
    p=d.create(family,data,1)['parts'][0]
    v={k:p[k] for k in ('stem','choices')}
    with pytest.raises(ValueError):
        d.blind('',{**v,'stem':v['stem'].replace(clause,'')})
    bad=deepcopy(v)
    bad['choices'][0]['text']=bad['choices'][1]['text']
    with pytest.raises(ValueError):d.blind('',bad)

@pytest.mark.parametrize("data",[(120,0,80,30,20),(120,4,120,30,20),(120,4,80,241,20),(10,1,10,30,20)])
def test_discharge_outside_physical_envelope(data):
    with pytest.raises(ValueError):d.create(d.DC,data,0)

def test_relabel_or_missing_inventory_is_not_coverage():
    co=('isolated',)*539
    with pytest.raises(ValueError,match='missing audited'):d.build(co,[],[],specs=[])
    ws=[{'kind':k,'domain':'substation','section':'A'} for k in d.OLD]
    with pytest.raises(ValueError,match='occupied family'):
        d.build(co,ws,[{'kind':'pw_sub_parallel'}],specs=[])
    with pytest.raises(ValueError,match='occupied family'):
        d.build(co,ws,[],specs=[],extra=[{'kind':d.OPEN}])
    ws[1]['domain']='transmission'
    with pytest.raises(ValueError,match='wrong witness'):
        d.build(co,ws,[],specs=[])

def test_different_seeds_are_not_new_series():
    g,h=(d.create(d.OPEN,(90,415),s) for s in (0,11))
    assert g['id']==h['id'] and g['parts'][0]['case_fingerprint']==h['parts'][0]['case_fingerprint']

def test_unphysical_no_load_measurements_hold():
    with pytest.raises(ValueError):
        d.create(d.MAG,(200,4,900),1)
