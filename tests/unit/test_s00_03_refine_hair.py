"""Unit test cho hàm thuần của tools/s00_03_refine_hair.py (không gọi Photoshop)."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

TOOLS_DIR = Path(__file__).resolve().parents[2] / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import s00_03_refine_hair as s3


class TestS0003(unittest.TestCase):
    def test_soft_ratio(self) -> None:
        m = np.array([0.0, 0.01, 0.5, 0.99, 1.0, 0.3], np.float32)
        self.assertAlmostEqual(s3.soft_ratio(m), 2 / 6)
        with self.assertRaises(ValueError):
            s3.soft_ratio(np.zeros(0, np.float32))

    def test_hair_metrics(self) -> None:
        m = np.zeros((10, 10), np.float32)
        m[0:2, 0:2] = 0.5
        r = s3.hair_metrics(m, (0, 4, 0, 4))
        self.assertAlmostEqual(r["hair_soft_ratio"], 0.25)
        self.assertEqual(r["hair_unique_levels"], 2)

    def test_side_by_side(self) -> None:
        a = np.ones((4, 3), np.float32)
        out = s3.side_by_side([a, np.zeros((4, 2), np.float32)], gap=1)
        self.assertEqual(out.shape, (4, 6))
        self.assertEqual(out.dtype, np.uint8)
        self.assertEqual(out[0].tolist(), [255, 255, 255, 255, 0, 0])
        with self.assertRaises(ValueError):
            s3.side_by_side([a, np.zeros((5, 2), np.float32)])
        with self.assertRaises(ValueError):
            s3.side_by_side([])

    def test_make_params_variants_or_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "v"
            p = s3.make_params(Path(tmp) / "in.tif", out, 10, 20, [])
            self.assertEqual(len(p["nonce"]), 32)
            self.assertEqual(p["variants"], s3.VARIANTS)
            self.assertTrue(out.is_dir())
            q = s3.make_params(Path(tmp) / "in.tif", out, 10, 20, ["refineHair"])
            self.assertEqual(q["variants"], [])
            self.assertNotEqual(p["nonce"], q["nonce"])

    def test_crashed_step(self) -> None:
        raw = '{"nonce": "n1", "current": "sbw_r0", "ok": false}'
        self.assertEqual(s3.crashed_step(raw, "n1", 1), "sbw_r0")
        self.assertEqual(s3.crashed_step(raw, "n1", 0), "")
        self.assertEqual(s3.crashed_step(raw, "khac", 1), "")
        self.assertEqual(s3.crashed_step(None, "n1", 1), "")
        self.assertEqual(s3.crashed_step("{hỏng", "n1", 1), "")

    def test_jsx_static_rules(self) -> None:
        src = s3.JSX.read_text(encoding="utf-8")
        code = "\n".join(ln for ln in src.splitlines() if not ln.strip().startswith("//"))
        self.assertNotIn("eval(", code)
        self.assertNotRegex(code, r"\.(copy|paste)\(")
        self.assertIsNone(re.search(r"=\s*app\.activeDocument|app\.activeDocument\.", code))
        for needle in ("DialogModes.NO", "DONOTSAVECHANGES", ".rename(", "imageProcessingModeDevice",
                       "smartBrushDecontaminate\"), false"):
            self.assertIn(needle, code)


if __name__ == "__main__":
    unittest.main()
