import sys
import tempfile
from pathlib import Path
import unittest
from .verify import run

class Runner(unittest.TestCase):
    def test_noop_and_skip_do_not_pass(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for command, expected in [
                (None,"NOT_RUN"),
                ([sys.executable,"-c","pass"],"HOLD"),
                ([sys.executable,"-c","print('Ran 5 tests in 1s\\nOK (skipped=1)')"],"HOLD"),
                ([sys.executable,"-c","raise SystemExit(4)"],"FAIL"),
            ]:
                a=run("production",command,root,3)
                self.assertEqual(a["status"],expected)
                self.assertIs(a["mayApprove"],False)

    def test_timeout_and_output_cap(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            a=run("production",[sys.executable,"-c","import time; time.sleep(20)"],root,1)
            self.assertEqual(a["reason"],"deadline")
            b=run("production",[sys.executable,"-c","print('x'*3000000)"],root,4)
            self.assertEqual(b["reason"],"output_limit")
            self.assertNotIn("output",b)
if __name__=="__main__":unittest.main()
