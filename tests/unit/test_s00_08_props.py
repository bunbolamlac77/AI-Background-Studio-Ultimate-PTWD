import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import s00_08_props as p


def synthetic(h: int = 120, w: int = 90):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    base = 0.6 + 0.2 * (xx / w) - 0.1 * (yy / h)
    B = np.stack([base, base * 0.95, base * 0.9], -1)
    return B.astype(np.float32)


class PropsTest(unittest.TestCase):
    def test_fit_recovers_gradient_with_outlier_prop(self) -> None:
        B = synthetic()
        I = B.copy()
        I[40:70, 30:60] = np.array([0.8, 0.1, 0.1], np.float32)  # đạo cụ đỏ
        valid = np.ones(B.shape[:2], bool)
        est = p.fit_background(I, valid)
        self.assertLess(float(np.abs(est[:30] - B[:30]).max()), 0.01)

    def test_bg_like_shadow_and_prop(self) -> None:
        B = synthetic()
        I = B.copy()
        I[10:20, 10:20] *= 0.6                                  # bóng: cùng sắc độ, k = 0.6
        I[50:60, 50:60] = np.array([0.7, 0.1, 0.1], np.float32)  # đạo cụ đỏ: lệch sắc độ
        isbg, k, _ang = p.bg_like(I, B, 0.15, 6.0)
        self.assertTrue(isbg[10:20, 10:20].all())
        self.assertAlmostEqual(float(k[15, 15]), 0.6, places=2)
        self.assertFalse(isbg[50:60, 50:60].any())

    def test_classify_prop_equipment_and_small(self) -> None:
        h, w = 200, 200
        person = np.zeros((h, w), bool)
        person[50:150, 80:120] = True
        nonbg = np.zeros((h, w), bool)
        nonbg[100:130, 121:140] = True   # cạnh người → đạo cụ
        nonbg[0:20, 0:30] = True         # chạm mép, xa người → thiết bị
        nonbg[180:182, 180:182] = True   # quá nhỏ
        comps, keep = p.classify(nonbg, person)
        classes = sorted(c["class"] for c in comps)
        self.assertEqual(classes, ["Thiết bị (Bỏ)", "Đạo cụ (Giữ)"])
        self.assertTrue(keep[110, 130])
        self.assertFalse(keep[5, 5])

    def test_gt_eval_recall_and_fp(self) -> None:
        h, w = 100, 100
        spec = {"tight": [{"poly": [[10, 10], [30, 10], [30, 30], [10, 30]]}], "zone": []}
        person = np.zeros((h, w), bool)
        keep = np.zeros((h, w), bool)
        keep[10:30, 10:20] = True      # nửa vật đặc → recall ≈ 0.5
        keep[80:90, 80:90] = True      # ngoài zone → FP 100/10000
        r = p.eval_gt(keep, person, spec)
        self.assertAlmostEqual(r["recall_tight"], 0.5, delta=0.05)
        self.assertAlmostEqual(r["fp_frac_canvas"], 0.01, places=4)

    def test_transition_row_found(self) -> None:
        h, w = 200, 60
        prof = np.where(np.arange(h) < 140, 0.5, 0.8).astype(np.float32)  # bậc ở hàng 140
        lin = np.repeat(prof[:, None, None], w, 1).repeat(3, 2)
        valid = np.ones((h, w), bool)
        self.assertAlmostEqual(p.find_transition(lin, valid), 140, delta=6)


if __name__ == "__main__":
    unittest.main()
