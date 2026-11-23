"""Unit test cho hàm thuần tools/s00_02_get_mask.py và lib/json_es3.jsx (không cần Photoshop)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import s00_02_get_mask as s2

PS = ROOT / "adapters" / "photoshop"


class TestS0002(unittest.TestCase):
    def test_make_params_nonce_unique_and_mode(self) -> None:
        a = s2.make_params("mask", Path("/a"), Path("/b"), Path("/s"), expected_w=3)
        b = s2.make_params("mask", Path("/a"), Path("/b"), Path("/s"))
        self.assertNotEqual(a["nonce"], b["nonce"])
        self.assertEqual(len(a["nonce"]), 32)
        self.assertEqual(a["expected_w"], 3)
        with self.assertRaises(ValueError):
            s2.make_params("x", Path("/a"), Path("/b"), Path("/s"))

    def test_validate_status(self) -> None:
        ok = json.dumps({"nonce": "n1", "ok": True, "code": "ok"})
        self.assertTrue(s2.validate_status(ok, "n1")["ok"])
        for raw, code in [
            (None, "no_status"),
            ("{hỏng", "bad_status"),
            (json.dumps({"nonce": "cu", "ok": True}), "stale_status"),
            (json.dumps({"nonce": "n1", "ok": False, "code": "cloud_mode", "message": "m"}), "cloud_mode"),
        ]:
            with self.assertRaises(s2.PhotoshopError) as cm:
                s2.validate_status(raw, "n1")
            self.assertEqual(cm.exception.code, code)

    def test_check_mask(self) -> None:
        s2.check_mask(np.zeros((4, 3), np.uint16), 3, 4)
        for m, code in [
            (np.zeros((3, 4), np.uint16), "size_mismatch"),
            (np.zeros((4, 3), np.uint8), "bad_mask"),
            (np.zeros((4, 3, 2), np.uint16), "bad_mask"),
        ]:
            with self.assertRaises(s2.PhotoshopError) as cm:
                s2.check_mask(m, 3, 4)
            self.assertEqual(cm.exception.code, code)

    def test_path_variants_nfc_nfd(self) -> None:
        v = s2.path_variants(Path("/x"), "Ảnh thử")
        self.assertNotEqual(str(v["nfc"]), str(v["nfd"]))
        self.assertEqual(unicodedata.normalize("NFC", str(v["nfd"])), str(v["nfc"]))

    def test_ramp_and_mapping(self) -> None:
        r = s2.ramp_u16(4096, 2)
        self.assertEqual(int(r.max()), 65535)
        self.assertEqual(int(r.min()), 0)
        m = s2.ramp_mapping(r, r)
        self.assertEqual(m["max_abs_diff"], 0)
        self.assertTrue(m["within_1_over_32768"])
        q = (np.round(r.astype(np.float64) / 65535 * 32768) / 32768 * 65535).round().astype(np.uint16)
        self.assertTrue(s2.ramp_mapping(r, q)["within_1_over_32768"])

    def test_jsx_rules_static(self) -> None:
        """RULES 3: JSX không eval, không clipboard, không đọc activeDocument; có nonce + rename."""
        for f in PS.rglob("*.jsx"):
            src = re.sub(r"//.*", "", f.read_text(encoding="utf-8"))
            self.assertNotRegex(src, r"\beval\s*\(", f.name)
            self.assertNotRegex(src, r"\b(copy|paste|copyMerged)\s*\(", f.name)
            self.assertNotRegex(src, r"=\s*app\.activeDocument\b|app\.activeDocument\.", f.name)
        gm = (PS / "get_mask.jsx").read_text(encoding="utf-8")
        for needed in ("DialogModes.NO", "nonce", ".rename(", "DONOTSAVECHANGES", "imageProcessingModeDevice"):
            self.assertIn(needed, gm)

    @unittest.skipUnless(shutil.which("node"), "cần node để chạy lib/json_es3.jsx")
    def test_json_es3_roundtrip_with_node(self) -> None:
        lib = (PS / "lib" / "json_es3.jsx").read_text(encoding="utf-8")
        cases = ['{"a":[1,2.5,-3e2,true,false,null],"s":"Ảnh \\"x\\"\\n\\u00e9","o":{}}', "[]", '"x"']
        js = lib + "\nvar out=[];var cs=" + json.dumps(cases) + ";for(var i=0;i<cs.length;i++){out.push(JSONES3.stringify(JSONES3.parse(cs[i])));}\n"
        bad_cases = ["{", "[1,]", '{"a" 1}', "tru", '"\\u12"', "1 2"]
        js += "var bad=0;" + json.dumps(bad_cases) + ".forEach(function(t){try{JSONES3.parse(t);}catch(e){bad++;}});"
        js += "console.log(JSON.stringify({out:out,bad:bad}));"
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True)
        res = json.loads(r.stdout)
        for c, o in zip(cases, res["out"]):
            self.assertEqual(json.loads(o), json.loads(c))
        self.assertEqual(res["bad"], 6)

    def test_preflight_busy_mapping(self) -> None:
        def cp(code: int, err: str) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess([], code, "", err)

        cases = [
            (cp(1, "x.applescript:1:2: execution error: hết thời gian. (-1712)"),
             "Photoshop đang bận, hãy đóng hộp thoại"),
            (subprocess.TimeoutExpired("osascript", 45), "Photoshop đang bận, hãy đóng hộp thoại"),
            (cp(1, "lỗi khác (-600)"), "Photoshop không phản hồi: lỗi khác (-600)"),
        ]
        for effect, msg in cases:
            with (
                mock.patch.object(s2, "run_jsx", side_effect=[effect]),
                self.assertRaises(s2.PhotoshopError) as ctx,
            ):
                s2.preflight()
            self.assertEqual(ctx.exception.code, "busy")
            self.assertEqual(str(ctx.exception), msg)
        with mock.patch.object(s2, "run_jsx", return_value=cp(0, "")):
            self.assertGreaterEqual(s2.preflight(), 0.0)


if __name__ == "__main__":
    unittest.main()
