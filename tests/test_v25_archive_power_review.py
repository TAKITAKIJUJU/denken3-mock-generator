from pathlib import Path
import hashlib
import pytest
from tools.v25_power_archive_admission import checked_bytes, family_key, reason

def test_immutable_source(tmp_path):
    p=tmp_path/'x'; p.write_bytes(b'original')
    pin=hashlib.sha256(p.read_bytes()).hexdigest()
    assert checked_bytes(p,pin)==b'original'
    p.write_bytes(b'changed')
    with pytest.raises(ValueError,match='pin'):checked_bytes(p,pin)

@pytest.mark.parametrize('new,old', [('pw_qbank','facility_bank_size'),('pw_sub_copper','pw_sub_copper')])
def test_other_modes_reserve_even_without_wording_overlap(new,old):
    assert reason(new,{old},4,5)=='HOLD_FAMILY_ALREADY_USED'

def test_different_learning_objective_not_whole_domain_ban():
    assert family_key('pw_relay_ratio')!=family_key('pw_sub_ct')
    assert reason('pw_relay_ratio',{'pw_sub_ct'},20,30)=='ELIGIBLE_ISOLATED_ORIGINAL_ONLY'

@pytest.mark.parametrize('past,peer',[(85,0),(0,92)])
def test_similarity_on_boundary_holds(past,peer):
    assert reason('x',{},past,peer)=='HOLD_SIMILAR'
