"""Unit test S00-11: tiền xử lý DA-V2 Metric (không nạp model)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import s00_11_depth_poc as s11

from scene import s2_depth
from scene._vendor.depth_anything_v2.util.transform import Resize


class TestS0011(unittest.TestCase):
    def test_net_size_matches_original_resize(self) -> None:
        r = Resize(518, 518, resize_target=False, keep_aspect_ratio=True,
                   ensure_multiple_of=14, resize_method="lower_bound")
        for h, w in [(518, 518), (2000, 3000), (6000, 4000), (777, 5333), (100, 101)]:
            self.assertEqual(s2_depth.net_size(h, w), r.get_size(w, h)[::-1])
            nh, nw = s2_depth.net_size(h, w)
            self.assertEqual((nh % 14, nw % 14), (0, 0))
            self.assertGreaterEqual(min(nh, nw), 518)
        with self.assertRaises(ValueError):
            s2_depth.net_size(0, 10)

    def test_preprocess_normalizes(self) -> None:
        img = np.full((600, 900, 3), 0.5, np.float32)
        x = s2_depth.preprocess(img)
        self.assertEqual(x.shape, (1, 3, *s2_depth.net_size(600, 900)))
        self.assertEqual(x.dtype, np.float32)
        expect = (0.5 - s2_depth.MEAN) / s2_depth.STD
        np.testing.assert_allclose(x[0, :, 10, 10], expect, atol=1e-5)
        with self.assertRaises(ValueError):
            s2_depth.preprocess(np.zeros((10, 10), np.float32))

    def test_model_specs(self) -> None:
        for spec in s2_depth.MODELS.values():
            self.assertRegex(spec["sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(str(spec["path"]).startswith(str(s2_depth.MODEL_ROOT)))

    def test_synthetic_room_range(self) -> None:
        img = s11.synthetic_room(200, 300)
        self.assertEqual(img.shape, (200, 300, 3))
        self.assertTrue(0.0 <= img.min() and img.max() <= 1.0)

    def test_refuses_when_photoshop_running(self) -> None:
        with (
            mock.patch.object(s11, "photoshop_running", return_value=True),
            self.assertRaises(SystemExit),
        ):
            s11.run("small", None, 6.0)


if __name__ == "__main__":
    unittest.main()
