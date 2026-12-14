import tempfile,unittest,subprocess,sys
from pathlib import Path
from unittest.mock import patch
from importlib.metadata import PackageNotFoundError
from adapters import Evidence,Hold,need,solve
from probe import inspect,PINS
class Conditions(unittest.TestCase):
    def test_wrong_version(self):
        with patch('adapters.version', return_value='0'):
            with self.assertRaisesRegex(Hold,'not-pinned'):need('numpy','9')
    def test_missing_fails_closed(self):
        with patch('adapters.version', side_effect=PackageNotFoundError):
            with self.assertRaisesRegex(Hold,'dependency-missing'):need('lcapy','9')
    def test_bad_matrix_before_import(self):
        with self.assertRaisesRegex(Hold,'shape'):solve([[1,2]], [1], 'numpy', {})
    def test_unreviewed_backend(self):
        with self.assertRaisesRegex(Hold,'unknown-engine'):solve([[1]], [1], 'unlisted', {})
    def test_probe_authority(self):
        for name in PINS:
            report=inspect(name)
            self.assertIs(report['mayApprove'],False);self.assertIn(report['state'].split('/')[0],['PASS','HOLD'])
    def test_tampered_or_missing_wheel_stops_before_venv(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);lock=d/'lock';venv=d/'venv';(d/'irrelevant.whl').write_bytes(b'synthetic tamper')
            lock.write_text('fake==1 --hash=sha256:'+'f'*64)
            r=subprocess.run([sys.executable,str(Path(__file__).with_name('rebuild.py')),str(d),str(lock),str(venv),str(d/'result')],capture_output=True)
            self.assertNotEqual(r.returncode,0);self.assertFalse(venv.exists())
    def test_optimised_python_refused(self):
        with tempfile.TemporaryDirectory() as t:
            report=Path(t)/'result'
            r=subprocess.run([sys.executable,'-O',str(Path(__file__).with_name('probe.py')),str(report)],capture_output=True)
            self.assertNotEqual(r.returncode,0);self.assertFalse(report.exists())
if __name__=='__main__':unittest.main()
