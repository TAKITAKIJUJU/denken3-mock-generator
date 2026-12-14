import importlib.util
from pathlib import Path
import tempfile
import unittest
spec=importlib.util.spec_from_file_location("register",Path(__file__).with_name("source-register.py"))
register=importlib.util.module_from_spec(spec);spec.loader.exec_module(register)
class SourceRegister(unittest.TestCase):
    def test_identity_not_rights(self):
        with tempfile.TemporaryDirectory() as dir:
            root=Path(dir);(root/"synthetic.pdf").write_bytes(b"fixture")
            item={"kind":"official-written-paper","url":"https://www.shiken.or.jp/fixture.pdf","asset":"synthetic.pdf","as_of":None}
            value=register.register(root,[item])["items"][0]
            self.assertEqual(value["production"],"hold");self.assertEqual(value["rights"],"not-reviewed")
            self.assertNotIn("asset",value);self.assertEqual(value["size"],7)
            for updates in ({"url":"https://www.shiken.or.jp.attacker.invalid/file"},
                            {"asset":"../synthetic.pdf"},{"approved":True},{"as_of":"2026-02-29"}):
                with self.assertRaises(ValueError):register.register(root,[dict(item,**updates)])
            with self.assertRaises(ValueError):register.register(root,[item,item])
if __name__=="__main__":unittest.main()
