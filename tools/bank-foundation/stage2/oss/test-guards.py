"""Synthetic regression: no downloads or dependencies; no approval."""
from pathlib import Path
import tempfile,unittest,zipfile,json,io
from rebuild import check_no_backport_code,get
from fixtures import cp_contract
class Guards(unittest.TestCase):
    def test_shadow_module_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'fake.whl'
            with zipfile.ZipFile(p,'w') as z:z.writestr('importlib-1.0.4.dist-info/METADATA','');z.writestr('importlib/__init__.py','')
            with self.assertRaises(ValueError):check_no_backport_code(p)
    def test_traversal_from_metadata_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'fake.whl'
            with zipfile.ZipFile(p,'w') as z:z.writestr('importlib-1.0.4.dist-info/../importlib/whatever','')
            with self.assertRaises(ValueError):check_no_backport_code(p)
    def test_foreign_origin_refused(self):
        with self.assertRaises(ValueError):get(Path('.'),'unused.whl','https://example.org/unused.whl','0'*64,False)
    def test_bad_digest_refused_offline(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'corrupt.whl';p.write_bytes(b'not a wheel')
            with self.assertRaises(ValueError):get(Path(d),p.name,'https://files.pythonhosted.org/'+p.name,'0'*64,False)
    def test_no_approval_and_no_read_on_failure(self):
        for state in ('MODEL_INVALID','UNKNOWN','INFEASIBLE',None,'arbitrary'):
            s=cp_contract(state);self.assertFalse(s['mayApprove']);self.assertFalse(s['mayReadSolution'])
        for state in ('FEASIBLE','OPTIMAL'):self.assertFalse(cp_contract(state)['mayApprove'])
if __name__=='__main__':unittest.main(verbosity=2)
