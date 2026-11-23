import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import s00_06_psd_poc as m

JSX = "\n".join(
    ln for ln in (ROOT / "adapters/photoshop/build_psd.jsx").read_text("utf-8").splitlines()
    if not ln.lstrip().startswith("//")
)


class PsdMathTest(unittest.TestCase):
    def test_jsx_rules(self) -> None:
        for bad in ("eval(", "clipboard", "app.activeDocument;"):  # gán activeDocument = doc của mình thì được
            self.assertNotIn(bad, JSX)
        self.assertIn("status.nonce", JSX)
        self.assertIn("output_exists", JSX)
        self.assertNotIn("final:", JSX)  # từ khoá dành riêng ES3

    def test_gamma_composite_identity_when_not_clamped(self) -> None:
        rng = np.random.default_rng(0)
        T = rng.uniform(0.3, 0.7, (4, 4, 3)).astype(np.float32)
        U = rng.uniform(0.3, 0.7, (4, 4, 3)).astype(np.float32)
        A = np.full((4, 4), 0.9, np.float32)
        d = {"A": A, "P": T}
        r = {"B_g": U, "U_g": U, "T_g": T, "C_g": T, "n": np.zeros_like(T)}
        L = m.psd_layers(d, r)
        a3 = A[..., None]
        back = a3 * L["person_f"] + (1 - a3) * U
        np.testing.assert_allclose(back, T, atol=1e-5)

    def test_small_alpha_is_clamped_flagged(self) -> None:
        T = np.full((2, 2, 3), 0.9, np.float32)
        U = np.full((2, 2, 3), 0.1, np.float32)  # F' = (0.9-0.5*0.1)/0.5 > 1
        A = np.full((2, 2), 0.5, np.float32)
        L = m.psd_layers({"A": A, "P": T}, {"B_g": U, "U_g": U, "T_g": T, "C_g": T, "n": np.zeros_like(T)})
        self.assertGreater(float(L["_clamp_ratio"]), 0.0)
        self.assertLessEqual(float(L["person_f"].max()), 1.0)

    def test_u16_range(self) -> None:
        out = m.u16(np.array([-1.0, 0.0, 1.0, 2.0], np.float32))
        self.assertEqual(out.tolist(), [0, 0, 65535, 65535])


if __name__ == "__main__":
    unittest.main()
