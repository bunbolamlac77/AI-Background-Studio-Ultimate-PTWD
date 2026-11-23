"""Test S00-07: P6 giảm SAD α so với α_PS, F hữu hạn trong [0,1], kiểm tra kích thước."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "adapters" / "person"))
import p6_matte
import s00_07_p6_poc as poc


class P6Test(unittest.TestCase):
    def setUp(self) -> None:
        rng = np.random.default_rng(3)
        self.a = poc.make_alpha(rng, 120)
        self.f = poc.make_fg(rng, (0.02, 0.015, 0.01))
        self.b, self.b_est = poc.make_bg("white")

    def test_sad_decreases(self) -> None:
        r = poc.evaluate(self.a, self.f, self.b, self.b_est, poc.alpha_ps_sim(self.a), 0.12, {"s": np.full_like(self.f, 0.5)}, "t")
        self.assertLess(r["sad_alpha_band"]["p6"], r["sad_alpha_band"]["alpha_in"])
        self.assertLess(r["composite"]["s"]["p6"]["dE"]["mean"], r["composite"]["s"]["alpha_in+F_hat"]["dE"]["mean"])

    def test_output_valid(self) -> None:
        img = poc.dec(poc.enc(self.a[..., None] * self.f + (1 - self.a[..., None]) * self.b)).astype(np.float32)
        a, f, _ = p6_matte.solve_matte(img, self.b_est, poc.alpha_ps_sim(self.a))
        self.assertTrue(np.isfinite(a).all() and np.isfinite(f).all())
        self.assertTrue(0 <= a.min() and a.max() <= 1 and 0 <= f.min() and f.max() <= 1)

    def test_shape_mismatch(self) -> None:
        with self.assertRaises(ValueError):
            p6_matte.solve_matte(np.zeros((4, 4, 3), np.float32), np.zeros((4, 5, 3), np.float32), np.zeros((4, 4), np.float32))


if __name__ == "__main__":
    unittest.main()
