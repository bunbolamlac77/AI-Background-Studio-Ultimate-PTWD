import json
import plistlib
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BIN = ROOT / "tools/s00_04_out/ABSLauncher.app/Contents/MacOS/ABSLauncher"


class LauncherTest(unittest.TestCase):
    def test_plist_has_automation_usage(self) -> None:
        d = plistlib.loads((ROOT / "native/launcher/Info.plist").read_bytes())
        self.assertTrue(d["NSAppleEventsUsageDescription"])

    def _run(self, script: str) -> dict:
        with tempfile.TemporaryDirectory() as t:
            s, r = Path(t) / "f.applescript", Path(t) / "r.json"
            s.write_text(script, "utf-8")
            subprocess.run([str(BIN), str(r), str(s), "x", "x", "5"], check=False, timeout=30)
            return json.loads(r.read_text("utf-8"))

    @unittest.skipUnless(BIN.exists(), "chưa build launcher (tools/s00_04_build.sh)")
    def test_maps_1743_and_1712(self) -> None:
        r = self._run('on run argv\nerror "x" number -1743\nend run\n')
        self.assertEqual(r["code"], "automation_denied")
        self.assertIn("Tự động hoá", r["message"])
        self.assertEqual(self._run('on run argv\nerror "x" number -1712\nend run\n')["code"], "busy")

    @unittest.skipUnless(BIN.exists(), "chưa build launcher")
    def test_ok(self) -> None:
        r = self._run('on run argv\nreturn "hi"\nend run\n')
        self.assertTrue(r["ok"])
        self.assertEqual(r["stdout"], "hi")


if __name__ == "__main__":
    unittest.main()
