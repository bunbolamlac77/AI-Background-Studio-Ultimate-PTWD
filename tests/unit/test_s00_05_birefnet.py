"""Unit test cho hàm thuần của tools/s00_05_birefnet_baseline.py (không nạp model)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import tifffile

TOOLS_DIR = Path(__file__).resolve().parents[2] / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import s00_05_birefnet_baseline as s5


class TestS0005(unittest.TestCase):
    def test_orientation_8_cases_invertible_shapes(self) -> None:
        a = np.arange(6).reshape(2, 3)
        for o in range(1, 9):
            r = s5.apply_exif_orientation(a, o)
            self.assertEqual(r.shape, (2, 3) if o <= 4 else (3, 2))
        self.assertTrue(np.array_equal(s5.apply_exif_orientation(a, 6), np.rot90(a, -1)))
        self.assertTrue(np.array_equal(s5.apply_exif_orientation(a, 8), np.rot90(a, 1)))
        with self.assertRaises(ValueError):
            s5.apply_exif_orientation(a, 9)

    def test_preprocess_shape_and_normalization(self) -> None:
        img = np.full((300, 200, 3), 255, np.uint8)
        x = s5.preprocess(img, size=64)
        self.assertEqual(x.shape, (1, 3, 64, 64))
        self.assertEqual(x.dtype, np.float32)
        expect = (1.0 - s5.IMAGENET_MEAN) / s5.IMAGENET_STD
        self.assertTrue(np.allclose(x[0, :, 10, 10], expect, atol=1e-6))
        with self.assertRaises(ValueError):
            s5.preprocess(img.astype(np.uint16), size=64)

    def test_upscale_and_u16_roundtrip_via_tiff_deflate(self) -> None:
        pred = np.linspace(-0.1, 1.1, 64, dtype=np.float32).reshape(8, 8)
        m = s5.upscale_mask(pred, 30, 20)
        self.assertEqual(m.shape, (30, 20))
        self.assertGreaterEqual(float(m.min()), 0.0)
        self.assertLessEqual(float(m.max()), 1.0)
        u16 = s5.mask_to_u16(m)
        self.assertEqual(int(s5.mask_to_u16(np.ones((1, 1)))[0, 0]), 65535)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "m.tif"
            s5.write_tiff16_atomic(p, u16)
            self.assertFalse(p.with_suffix(".tif.tmp").exists())
            with tifffile.TiffFile(p) as tf:
                self.assertEqual(tf.pages[0].compression, tifffile.COMPRESSION.ADOBE_DEFLATE)
                self.assertTrue(np.array_equal(tf.asarray(), u16))

    def test_hair_crop_box_inside_and_near_top(self) -> None:
        mask = np.zeros((1000, 600), np.float32)
        mask[200:900, 250:350] = 1.0
        y0, y1, x0, x1 = s5.hair_crop_box(mask, frac=0.2)
        self.assertEqual(y1 - y0, 120)
        self.assertEqual(x1 - x0, 120)
        self.assertTrue(y0 <= 200 < y1)
        self.assertTrue(x0 <= 300 < x1)
        self.assertTrue(0 <= x0 and x1 <= 600 and 0 <= y0 and y1 <= 1000)
        with self.assertRaises(ValueError):
            s5.hair_crop_box(np.zeros((10, 10), np.float32))

    def test_composite_and_stats(self) -> None:
        rgb = np.full((2, 2, 3), 200, np.uint8)
        mask = np.array([[0.0, 1.0], [0.5, 0.01]], np.float32)
        out = s5.composite_view(rgb, mask, (0, 0, 0))
        self.assertEqual(out[0, 0].tolist(), [0, 0, 0])
        self.assertEqual(out[0, 1].tolist(), [200, 200, 200])
        self.assertEqual(out[1, 0].tolist(), [100, 100, 100])
        st = s5.mask_stats(mask)
        self.assertAlmostEqual(st["foreground_ratio"], 0.5)
        self.assertAlmostEqual(st["soft_ratio"], 0.25)

    def test_compare_masks(self) -> None:
        a = np.zeros((50, 50), np.float32)
        a[10:40, 10:40] = 1.0
        self.assertEqual(s5.compare_masks(a, a)["iou"], 1.0)
        self.assertEqual(s5.compare_masks(a, a)["edge_band_mae"], 0.0)
        b = a.copy()
        b[10:40, 10:25] = 0.0
        r = s5.compare_masks(b, a)
        self.assertAlmostEqual(r["iou"], 0.5, places=3)
        self.assertGreater(r["edge_band_mae"], 0.0)
        with self.assertRaises(ValueError):
            s5.compare_masks(a, a[:10])

    def test_ref_mask_scale(self) -> None:
        self.assertEqual(s5.ref_mask_scale(np.array([0, 32768], np.uint16)), 32768.0)
        self.assertEqual(s5.ref_mask_scale(np.array([0, 65535], np.uint16)), 65535.0)
        self.assertEqual(s5.ref_mask_scale(np.array([0, 200], np.uint8)), 255.0)
        with self.assertRaises(ValueError):
            s5.ref_mask_scale(np.array([0.5], np.float32))

    def test_compare_only_end_to_end_without_model(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            img = t / "A.jpg"
            Image.fromarray(np.full((200, 120, 3), 180, np.uint8)).save(img, quality=95)
            mask = np.zeros((200, 120), np.float32)
            mask[40:190, 30:90] = 1.0
            (t / "out" / "A").mkdir(parents=True)
            s5.write_tiff16_atomic(t / "out" / "A" / "mask_birefnet.tif", s5.mask_to_u16(mask))
            (t / "ps").mkdir()
            tifffile.imwrite(str(t / "ps" / "A.tif"), s5.mask_to_u16(mask))
            rep = s5.compare_only([img, t / "B.jpg"], t / "out", t / "ps")
            self.assertEqual(rep["images"]["A.jpg"]["iou"], 1.0)
            self.assertEqual(rep["images"]["B.jpg"], "Thiếu mask Photoshop")
            self.assertTrue((t / "out" / "A" / "so_sanh_ps_tren_birefnet_duoi.png").is_file())
            self.assertTrue((t / "out" / "compare.json").is_file())

    def test_pick_mask_channel(self) -> None:
        g = np.zeros((4, 4), np.uint16)
        self.assertIs(s5.pick_mask_channel(g, 0), g)
        rgba = np.zeros((4, 4, 4), np.uint16)
        rgba[..., 3] = 7
        self.assertTrue((s5.pick_mask_channel(rgba, 1) == 7).all())
        with self.assertRaises(ValueError):
            s5.pick_mask_channel(np.zeros((4, 4, 3), np.uint16), 0)

    def test_mps_cap_fraction(self) -> None:
        self.assertAlmostEqual(s5.mps_cap_fraction(6, 12), 0.5)
        self.assertEqual(s5.mps_cap_fraction(20, 10), 1.0)
        with self.assertRaises(ValueError):
            s5.mps_cap_fraction(0, 10)


if __name__ == "__main__":
    unittest.main()
