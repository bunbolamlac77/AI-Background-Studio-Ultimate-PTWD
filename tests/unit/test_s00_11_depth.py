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


    @staticmethod
    def _scene(pitch_deg: float = 0.0, h_cs: float = 1.5, z: float = 4.0, hp: float = 1.7):
        """Cảnh giả: sàn phẳng, người thẳng đứng ở độ sâu z, máy chúi pitch (dương = ngửa lên)."""
        h, w, f = 1200, 800, 900.0
        cx, cy = w / 2, h / 2
        a = np.radians(pitch_deg)
        n = np.array([0.0, -np.cos(a), -np.sin(a)])  # pháp tuyến "lên" trong hệ camera (Y xuống)
        vs, us = np.mgrid[0:h, 0:w].astype(np.float64)
        r = np.stack([(us - cx) / f, (vs - cy) / f, np.ones_like(us)], -1)
        den = r @ n
        depth = np.where(den < -1e-6, h_cs / np.maximum(-den, 1e-6), 20.0)
        depth = np.minimum(depth, 20.0).astype(np.float32)
        cam_down = np.array([0.0, np.cos(a), np.sin(a)])
        fwd = np.array([0.0, -np.sin(a), np.cos(a)])
        foot = cam_down * h_cs + fwd * z
        head = foot + n * hp
        proj = lambda P: (cx + f * P[0] / P[2], cy + f * P[1] / P[2])
        (_, vf), (_, vh) = proj(foot), proj(head)
        mask = np.zeros((h, w), np.float32)
        mask[round(vh):round(vf) + 1, int(cx) - 40:int(cx) + 40] = 1.0
        depth[mask > 0] = float(foot[2])  # người: mặt phẳng song song ảnh tại độ sâu chân
        return depth, mask, f, n, h_cs, hp

    def test_eval_flat_camera(self) -> None:
        depth, mask, f, _, h_cs, hp = self._scene()
        e = s11.eval_image(depth, mask, f, hp)
        self.assertAlmostEqual(e["H_cs_m"], h_cs, delta=0.01)
        self.assertAlmostEqual(e["horizon_v"], 600, delta=2)
        for k in ("pinhole_exif_f", "ray_plane", "g1"):
            self.assertLess(abs(e["rel_err"][k]), 0.02, k)

    def test_eval_pitched_camera_ray_plane(self) -> None:
        depth, mask, f, _, h_cs, hp = self._scene(pitch_deg=-8.0)
        e = s11.eval_image(depth, mask, f, hp)
        self.assertAlmostEqual(e["H_cs_m"], h_cs, delta=0.01)
        self.assertAlmostEqual(e["pitch_deg"], -8.0, delta=0.3)
        self.assertLess(abs(e["rel_err"]["ray_plane"]), 0.02)

    def test_plane_ransac_rejects_outliers(self) -> None:
        rng = np.random.default_rng(1)
        floor = np.c_[rng.uniform(-2, 2, 400), np.full(400, 1.4), rng.uniform(2, 8, 400)]
        junk = rng.uniform(-2, 2, (100, 3)) + [0, 0, 5]
        n, d, inl = s11.fit_plane_ransac(np.r_[floor, junk])
        self.assertAlmostEqual(d, 1.4, delta=0.01)
        self.assertAlmostEqual(abs(n[1]), 1.0, delta=1e-3)
        self.assertGreater(inl, 0.75)

    def test_focal_and_summary(self) -> None:
        self.assertAlmostEqual(s11.focal_px_from_35mm(36.0, 3600, 2400), 3600.0, places=6)
        with self.assertRaises(ValueError):
            s11.focal_px_from_35mm(0, 10, 10)
        s = s11.summarize([0.05, -0.08, 0.25])
        self.assertEqual((s["n"], s["pass_median_10"], s["pass_max_20"]), (3, True, False))


if __name__ == "__main__":
    unittest.main()
