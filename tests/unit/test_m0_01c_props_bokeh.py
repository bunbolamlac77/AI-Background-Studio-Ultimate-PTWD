"""Unit tests cho M0-01C (mask người + đạo cụ không flood-fill, phân loại cỡ cảnh, bokeh nền)."""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from poc_common import (
    FRAMING_CLOSEUP,
    FRAMING_FULL,
    FRAMING_HALF,
    FRAMING_THREE_QUARTER,
    classify_framing,
    estimate_person_and_props_mask,
    make_disk_kernel,
    prepare_bokeh_background,
    render_person_props_overlay,
)


def _make_white_gradient_bg(h: int, w: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return np.stack(
        [
            0.95 - 0.04 * (xx / w) - 0.03 * (yy / h),
            0.95 - 0.03 * (xx / w) - 0.03 * (yy / h),
            0.94 - 0.03 * (xx / w) - 0.02 * (yy / h),
        ],
        axis=-1,
    ).astype(np.float32)


class TestM001CPropsAndBokeh(unittest.TestCase):
    def test_enclosed_white_pocket_removed_and_dark_vase_kept(self) -> None:
        h, w = 400, 400
        img = _make_white_gradient_bg(h, w)
        alpha_person = np.zeros((h, w), dtype=np.float32)

        # Khối người chạm đáy bên trái + cánh tay vươn sang nối bình → tạo mảng trắng bị bao kín
        alpha_person[80:h, 60:180] = 1.0
        alpha_person[160:190, 175:260] = 1.0  # cánh tay nối qua bình
        img[alpha_person > 0.5] = np.array([0.82, 0.56, 0.58], dtype=np.float32)

        # Bình tối + đôn chạm đáy bên phải (không nằm trong alpha_person)
        vase_gt = np.zeros((h, w), dtype=bool)
        vase_gt[170:h, 255:345] = True
        img[vase_gt] = np.array([0.14, 0.12, 0.11], dtype=np.float32)

        # Mảng trắng bị bao kín hoàn toàn nằm ở y=195..395, x=185..250 (không chạm viền ngoài vì đáy nối bàn?)
        # Đóng luôn đáy bằng thanh ngang tối để bao kín 4 phía
        bar = np.zeros((h, w), dtype=bool)
        bar[370:h, 175:260] = True
        vase_gt |= bar
        img[bar] = np.array([0.16, 0.14, 0.13], dtype=np.float32)

        pocket_mask = np.zeros((h, w), dtype=bool)
        pocket_mask[200:360, 190:245] = True

        alpha_final, alpha_prop, _, info = estimate_person_and_props_mask(img, alpha_person)

        # α_final >= α_person mọi pixel
        self.assertTrue(bool((alpha_final >= alpha_person - 1e-6).all()))

        # Mảng trắng bị bao kín phải bị bỏ sạch
        self.assertLess(float((alpha_final[pocket_mask] > 0.5).mean()), 0.01)

        # Bình tối phải được giữ với IoU >= 0.95
        pred_vase = (alpha_prop > 0.5) & (alpha_person < 0.5)
        vase_outside = vase_gt & (alpha_person < 0.5)
        inter = float(np.logical_and(pred_vase, vase_outside).sum())
        union = float(np.logical_or(pred_vase, vase_outside).sum())
        iou = inter / max(union, 1.0)
        self.assertGreaterEqual(iou, 0.95, f"IoU bình tối={iou:.4f} < 0.95")
        self.assertGreaterEqual(info["kept_prop_components"], 1)

    def test_light_gray_shadow_on_bg_is_treated_as_background(self) -> None:
        h, w = 320, 320
        img = _make_white_gradient_bg(h, w)
        alpha_person = np.zeros((h, w), dtype=np.float32)
        alpha_person[50:290, 110:210] = 1.0
        img[alpha_person > 0.5] = np.array([0.78, 0.45, 0.48], dtype=np.float32)

        # Bóng xám nhạt chạm sát người: luma / W ≈ 0.70 (>= 0.55), sat ≈ 0 (< 0.08)
        shadow = np.zeros((h, w), dtype=bool)
        shadow[120:280, 40:110] = True
        img[shadow] = img[shadow] * 0.70

        alpha_final, alpha_prop, _, info = estimate_person_and_props_mask(img, alpha_person)
        self.assertTrue(bool((alpha_final >= alpha_person - 1e-6).all()))
        self.assertEqual(info["kept_prop_components"], 0)
        self.assertLess(float((alpha_prop[shadow] > 0.5).mean()), 0.01)

    def test_floating_prop_dropped_while_bottom_touching_prop_kept(self) -> None:
        h, w = 400, 400
        img = _make_white_gradient_bg(h, w)
        alpha_person = np.zeros((h, w), dtype=np.float32)
        alpha_person[80:350, 150:250] = 1.0
        img[alpha_person > 0.5] = np.array([0.8, 0.5, 0.52], dtype=np.float32)

        # Khối màu rời trên góc trái (diện tích > 0.3% nhưng không chạm người, không chạm đáy)
        floating = np.zeros((h, w), dtype=bool)
        floating[30:90, 20:80] = True
        img[floating] = np.array([0.85, 0.2, 0.2], dtype=np.float32)

        # Khối chạm đáy bên phải (không chạm người nhưng chạm đáy, diện tích > 0.3%)
        bottom_prop = np.zeros((h, w), dtype=bool)
        bottom_prop[320:h, 310:380] = True
        img[bottom_prop] = np.array([0.2, 0.15, 0.12], dtype=np.float32)

        alpha_final, _, _, info = estimate_person_and_props_mask(img, alpha_person)
        self.assertTrue(bool((alpha_final >= alpha_person - 1e-6).all()))
        # Khối rời phải bị bỏ
        self.assertLess(float((alpha_final[floating] > 0.5).mean()), 0.01)
        # Khối chạm đáy phải được giữ
        self.assertGreater(float((alpha_final[bottom_prop] > 0.5).mean()), 0.95)
        self.assertEqual(info["kept_prop_components"], 1)
        self.assertGreaterEqual(info["dropped_prop_components"], 1)

    def test_classify_framing_synthetic(self) -> None:
        h, w = 500, 350

        # Không chạm đáy → full
        a_full = np.zeros((h, w), dtype=np.float32)
        a_full[80:460, 120:230] = 1.0
        res_full = classify_framing(a_full)
        self.assertEqual(res_full["framing"], FRAMING_FULL)

        # Ba phần tư: đầu mảnh ở trên (y=50..115, cao 65/500 = 0.13 < 0.17), vai mở rộng >= 1.6x ở y=115
        a_tq = np.zeros((h, w), dtype=np.float32)
        a_tq[50:115, 145:205] = 1.0  # rộng 60
        a_tq[115:h, 100:250] = 1.0  # rộng 150 (> 1.6*60=96)
        res_tq = classify_framing(a_tq)
        self.assertEqual(res_tq["framing"], FRAMING_THREE_QUARTER)
        self.assertIsNotNone(res_tq["head_ratio"])
        self.assertLess(float(res_tq["head_ratio"]), 0.17)

        # Bán thân: đầu cao 110/500 = 0.22 ∈ [0.17, 0.26)
        a_half = np.zeros((h, w), dtype=np.float32)
        a_half[40:150, 130:220] = 1.0  # rộng 90
        a_half[150:h, 60:290] = 1.0  # rộng 230 (> 1.6*90=144)
        res_half = classify_framing(a_half)
        self.assertEqual(res_half["framing"], FRAMING_HALF)

        # Cận mặt: đầu to, vai ở y=220 (cao 190/500 = 0.38 >= 0.26)
        a_close = np.zeros((h, w), dtype=np.float32)
        a_close[30:220, 105:245] = 1.0  # rộng 140
        a_close[220:h, 0:w] = 1.0  # rộng 350 (> 1.6*140=224)
        res_close = classify_framing(a_close)
        self.assertEqual(res_close["framing"], FRAMING_CLOSEUP)

        # Ép tay --framing
        res_override = classify_framing(a_close, override=FRAMING_HALF)
        self.assertEqual(res_override["framing"], FRAMING_HALF)
        self.assertEqual(res_override["detected_framing"], FRAMING_CLOSEUP)

    def test_bokeh_background_identity_disk_kernel_and_constant_invariance(self) -> None:
        rng = np.random.default_rng(7)
        bg = rng.uniform(0.05, 0.95, size=(120, 90, 3)).astype(np.float32)

        # z=1, r=0 trả đúng nền gốc (sai số <= 1e-6)
        out_id = prepare_bokeh_background(bg, zoom=1.0, blur_radius_px=0.0)
        np.testing.assert_allclose(out_id, bg, atol=1e-6)

        # Nhân disk tổng = 1 và đối xứng tròn
        k = make_disk_kernel(6.5)
        self.assertAlmostEqual(float(k.sum()), 1.0, places=6)
        self.assertEqual(k.shape[0], k.shape[1])
        np.testing.assert_allclose(k, k[::-1, ::-1], atol=1e-7)

        # Ảnh hằng sau phóng + làm mờ vẫn hằng
        const_img = np.full((120, 90, 3), 0.37, dtype=np.float32)
        out_const = prepare_bokeh_background(const_img, zoom=1.5, blur_radius_px=8.0)
        np.testing.assert_allclose(out_const, 0.37, atol=1e-5)

        # Điểm sáng đơn lẻ trên nền đen tạo đốm tròn bán kính r
        impulse = np.zeros((61, 61, 3), dtype=np.float32)
        impulse[30, 30, :] = 1.0
        bokeh_imp = prepare_bokeh_background(impulse, zoom=1.0, blur_radius_px=5.0)
        self.assertGreater(float(bokeh_imp[30, 34, 0]), 0.0)
        self.assertAlmostEqual(float(bokeh_imp[30, 37, 0]), 0.0, places=6)

        # Overlay người + đạo cụ chạy ổn
        ov = render_person_props_overlay(bg, np.zeros((120, 90), np.float32), np.ones((120, 90), np.float32), 120)
        self.assertEqual(ov.shape, (120, 90, 3))

    def test_static_gate_no_shell_true_or_disk_scan(self) -> None:
        forbidden_disk_cmds = {"df", "du", "diskutil"}
        forbidden_attrs = {"disk_usage", "statvfs"}
        checked_files = list(TOOLS_DIR.glob("*.py")) + list((ROOT_DIR / "tests").rglob("*.py"))
        for py_file in checked_files:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    for kw in node.keywords:
                        if (
                            kw.arg == "shell"
                            and isinstance(kw.value, ast.Constant)
                            and kw.value.value is True
                        ):
                            self.fail(f"Phát hiện shell=True trong {py_file}:{node.lineno}")
                    if isinstance(node.func, ast.Attribute) and node.func.attr in forbidden_attrs:
                        self.fail(
                            f"Phát hiện lời gọi cấm .{node.func.attr}() tại {py_file}:{node.lineno}"
                        )
                    if node.args and isinstance(node.args[0], (ast.List, ast.Tuple)):
                        first = node.args[0].elts[0] if node.args[0].elts else None
                        if (
                            isinstance(first, ast.Constant)
                            and isinstance(first.value, str)
                            and first.value in forbidden_disk_cmds
                        ):
                            self.fail(
                                f"Phát hiện lệnh quét đĩa {first.value} tại {py_file}:{node.lineno}"
                            )


if __name__ == "__main__":
    unittest.main()
