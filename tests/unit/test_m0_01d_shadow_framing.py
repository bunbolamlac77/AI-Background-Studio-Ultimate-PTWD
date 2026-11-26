"""Unit tests cho M0-01D (lớp bóng riêng, chặn mép trên/mép bên, cỡ cảnh theo mặt Haar)."""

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


class TestM001DShadowAndFraming(unittest.TestCase):
    def test_floor_shadow_isolated_and_black_vase_kept_as_prop(self) -> None:
        h, w = 400, 400
        img = _make_white_gradient_bg(h, w)
        alpha_person = np.zeros((h, w), dtype=np.float32)
        alpha_person[80:360, 160:260] = 1.0
        img[alpha_person > 0.5] = np.array([0.82, 0.55, 0.58], dtype=np.float32)

        # Bóng sàn trung tính cạnh chân: luma/W = 0.40 (nằm trong [0.20, 0.55)), chạm người
        shadow_gt = np.zeros((h, w), dtype=bool)
        shadow_gt[300:360, 90:160] = True
        img[shadow_gt] = img[shadow_gt] * 0.40

        # Vật đen bên phải: luma/W = 0.10 (< 0.20), chạm người → phải giữ làm đạo cụ
        black_vase = np.zeros((h, w), dtype=bool)
        black_vase[220:360, 260:320] = True
        img[black_vase] = img[black_vase] * 0.10

        alpha_final, alpha_prop, shadow_map, info = estimate_person_and_props_mask(img, alpha_person)

        self.assertGreaterEqual(float(shadow_map.min()), 0.0)
        self.assertLessEqual(float(shadow_map.max()), 1.0)
        self.assertGreater(float(shadow_map[315:345, 105:145].mean()), 0.45)
        self.assertLess(float((alpha_final[315:345, 105:145] > 0.5).mean()), 0.01)

        # Ngoài vùng bóng (xa ranh giới feather ở góc trên-trái) shadow_map == 0
        np.testing.assert_allclose(shadow_map[:40, :40], 0.0, atol=1e-6)
        # Trên vật đen không phải lớp bóng
        self.assertLess(float(shadow_map[240:340, 270:310].mean()), 0.01)
        # Vật đen vẫn được giữ làm đạo cụ
        self.assertGreater(float((alpha_prop[235:345, 270:310] > 0.5).mean()), 0.95)
        self.assertEqual(info["kept_prop_components"], 1)
        self.assertGreater(info["shadow_area_pct"], 0.5)

        # Overlay 3 màu: đỏ = người, xanh lá = đạo cụ, xanh dương = bóng
        ov = render_person_props_overlay(
            img, alpha_person, alpha_final, long_edge=400, shadow_map=shadow_map
        )
        self.assertEqual(ov.shape, (400, 400, 3))
        shadow_px = ov[330, 125]
        prop_px = ov[280, 290]
        person_px = ov[200, 210]
        self.assertGreater(float(shadow_px[2]), float(shadow_px[0]) + 0.15)
        self.assertGreater(float(prop_px[1]), float(prop_px[0]) + 0.15)
        self.assertGreater(float(person_px[0]), float(person_px[1]) + 0.10)

    def test_top_edge_prop_dropped_unless_person_touches_top(self) -> None:
        h, w = 400, 400
        img = _make_white_gradient_bg(h, w)
        # Khối tối ngang chạm mép trên (thanh cuộn phông), kéo xuống chạm khối người
        bar = np.zeros((h, w), dtype=bool)
        bar[0:100, 140:260] = True
        img[bar] = np.array([0.08, 0.08, 0.08], dtype=np.float32)

        # Trường hợp 1: người không chạm mép trên → khối chạm mép trên phải bị bỏ
        a_person_low = np.zeros((h, w), dtype=np.float32)
        a_person_low[95:360, 160:240] = 1.0
        img_low = img.copy()
        img_low[a_person_low > 0.5] = np.array([0.75, 0.45, 0.48], dtype=np.float32)
        a_fin1, a_prop1, _, info1 = estimate_person_and_props_mask(img_low, a_person_low)
        self.assertGreaterEqual(info1["dropped_top_edge_components"], 1)
        self.assertFalse(info1["person_touches_top"])
        self.assertLess(float((a_prop1[0:80, 145:255] > 0.5).mean()), 0.01)
        self.assertLess(float((a_fin1[0:80, 145:255] > 0.5).mean()), 0.01)

        # Trường hợp 2: người chạm mép trên → đạo cụ chạm mép trên vẫn giữ nếu đủ điều kiện
        a_person_top = np.zeros((h, w), dtype=np.float32)
        a_person_top[0:360, 250:320] = 1.0
        img_top = img.copy()
        img_top[a_person_top > 0.5] = np.array([0.75, 0.45, 0.48], dtype=np.float32)
        _, a_prop2, _, info2 = estimate_person_and_props_mask(img_top, a_person_top)
        self.assertTrue(info2["person_touches_top"])
        self.assertEqual(info2["dropped_top_edge_components"], 0)
        self.assertGreater(float((a_prop2[10:85, 145:245] > 0.5).mean()), 0.90)

    def test_tall_side_prop_rule_drops_wall_strip_when_enabled(self) -> None:
        h, w = 400, 400
        img = _make_white_gradient_bg(h, w)
        alpha_person = np.zeros((h, w), dtype=np.float32)
        alpha_person[80:360, 260:370] = 1.0
        img[alpha_person > 0.5] = np.array([0.80, 0.50, 0.52], dtype=np.float32)

        # Cột sát mép phải cao 75% ảnh mẫu (y=60..360, chạm cạnh phải và chạm người)
        wall_strip = np.zeros((h, w), dtype=bool)
        wall_strip[60:360, 365:w] = True
        img[wall_strip] = np.array([0.55, 0.42, 0.35], dtype=np.float32)

        _, a_prop_off, _, info_off = estimate_person_and_props_mask(
            img, alpha_person, drop_tall_side_props=False
        )
        self.assertEqual(info_off["dropped_side_edge_components"], 0)
        self.assertGreater(float((a_prop_off[70:350, 372:w] > 0.5).mean()), 0.90)

        _, a_prop_on, _, info_on = estimate_person_and_props_mask(
            img, alpha_person, drop_tall_side_props=True
        )
        self.assertGreaterEqual(info_on["dropped_side_edge_components"], 1)
        self.assertLess(float((a_prop_on[70:350, 372:w] > 0.5).mean()), 0.01)

    def test_classify_framing_face_ratio_fallback_and_no_bottom_cut(self) -> None:
        h, w = 400, 300
        # Mask cắt đáy nhưng tạo ảnh trắng không có mặt → phải rơi về head_ratio
        a_cut = np.zeros((h, w), dtype=np.float32)
        a_cut[40:120, 110:190] = 1.0  # rộng 80
        a_cut[120:h, 50:250] = 1.0  # rộng 200 (> 1.6*80), head_ratio = 80/400 = 0.20 (half)
        blank_rgb = np.full((h, w, 3), 0.9, dtype=np.float32)

        for ratio, expected in (
            (0.05, FRAMING_FULL),
            (0.15, FRAMING_THREE_QUARTER),
            (0.21, FRAMING_HALF),
            (0.28, FRAMING_CLOSEUP),
        ):
            res = classify_framing(a_cut, face_ratio_override=ratio)
            self.assertEqual(res["framing"], expected)
            self.assertEqual(res["framing_source"], "face_ratio_override")
            self.assertAlmostEqual(float(res["face_ratio"]), ratio, places=4)

        # Không thấy mặt trên ảnh không có khuôn mặt → quay về head_ratio
        res_fallback = classify_framing(a_cut, rgb_srgb=blank_rgb)
        self.assertEqual(res_fallback["framing"], FRAMING_HALF)
        self.assertEqual(res_fallback["framing_source"], "head_ratio")
        self.assertIsNone(res_fallback["face_ratio"])

        # Không cắt đáy → luôn full dù face_ratio lớn
        a_full = np.zeros((h, w), dtype=np.float32)
        a_full[40:360, 100:200] = 1.0
        res_full = classify_framing(a_full, face_ratio_override=0.35)
        self.assertEqual(res_full["framing"], FRAMING_FULL)
        self.assertEqual(res_full["framing_source"], "no_bottom_cut")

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
