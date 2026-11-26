"""Unit tests cho M0-01 PoC hoà sáng LBM (không nạp model AI)."""

from __future__ import annotations

import ast
import socket
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from lbm.inference.inference import ASPECT_RATIOS as LBM_OFFICIAL_ASPECT_RATIOS
from poc_common import (
    LBM_ASPECT_RATIOS,
    align_ecc_affine,
    apply_quotient_composite,
    check_image_validity,
    compute_lighting_ratio,
    compute_poc_placement,
    estimate_white_bg_mask,
    select_lbm_bucket,
    socket_blocker,
)


class TestM001PocLbm(unittest.TestCase):
    def test_bucket_selection_matches_official_evaluate(self) -> None:
        self.assertEqual(LBM_ASPECT_RATIOS, LBM_OFFICIAL_ASPECT_RATIOS)
        cases = [
            (1365, 2048, (768, 1280)),  # dọc 2:3
            (1024, 1024, (1024, 1024)),  # vuông 1:1
            (1920, 1080, (1280, 768)),  # ngang 16:9
            (896, 1152, (896, 1152)),  # đúng bucket 896x1152
            (2048, 512, (2048, 512)),  # siêu ngang
        ]
        for w, h, expected in cases:
            bw, bh, dist_pct = select_lbm_bucket(w, h)
            # So trực tiếp với logic gốc trong lbm/inference/inference.py::evaluate
            ar = w / h
            closest = min(LBM_OFFICIAL_ASPECT_RATIOS, key=lambda x: abs(float(x) - ar))
            self.assertEqual((bw, bh), LBM_OFFICIAL_ASPECT_RATIOS[closest])
            self.assertEqual((bw, bh), expected)
            self.assertGreaterEqual(dist_pct, 0.0)

    def test_detect_nan_and_black_image(self) -> None:
        normal = np.linspace(0.1, 0.9, 64 * 64 * 3, dtype=np.float32).reshape(64, 64, 3)
        res_ok = check_image_validity(normal)
        self.assertTrue(res_ok["is_finite"])
        self.assertFalse(res_ok["has_nan"])
        self.assertFalse(res_ok["is_black"])

        with_nan = normal.copy()
        with_nan[10, 10, 0] = np.nan
        res_nan = check_image_validity(with_nan)
        self.assertFalse(res_nan["is_finite"])
        self.assertTrue(res_nan["has_nan"])
        self.assertTrue(res_nan["is_black"])

        black = np.zeros((64, 64, 3), dtype=np.float32)
        res_black = check_image_validity(black)
        self.assertTrue(res_black["is_finite"])
        self.assertTrue(res_black["is_black"])

    def test_quotient_with_unit_ratio_preserves_input(self) -> None:
        rng = np.random.default_rng(123)
        bg = rng.uniform(0.1, 0.8, size=(128, 128, 3)).astype(np.float32)
        subj = rng.uniform(0.1, 0.9, size=(128, 128, 3)).astype(np.float32)
        alpha = np.zeros((128, 128), dtype=np.float32)
        alpha[24:104, 32:96] = 1.0
        i_pre = alpha[..., None] * subj + (1.0 - alpha[..., None]) * bg

        # R tính khi I_lbm == I_pre phải == 1.0 tuyệt đối
        r_unit = compute_lighting_ratio(i_pre, i_pre, radius=8)
        np.testing.assert_allclose(r_unit, 1.0, atol=1e-5)

        out = apply_quotient_composite(bg, subj, alpha, r_unit, lambda_light=0.85)
        np.testing.assert_allclose(out, i_pre, atol=1e-5)

    def test_white_bg_mask_synthetic_iou(self) -> None:
        h, w = 256, 256
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        # Phông trắng hơi nghiêng độ sáng nhẹ (mô phỏng phông studio thật)
        bg = np.stack(
            [
                0.96 - 0.03 * (xx / w),
                0.96 - 0.02 * (yy / h),
                0.95 - 0.02 * (xx / w),
            ],
            axis=-1,
        ).astype(np.float32)
        gt = (((xx - 128.0) / 52.0) ** 2 + ((yy - 132.0) / 78.0) ** 2) <= 1.0
        img = bg.copy()
        img[gt] = np.array([0.75, 0.42, 0.48], dtype=np.float32)
        # Thêm mảng sáng nhỏ nằm hoàn toàn bên trong chủ thể để kiểm flood-fill không đục lỗ
        inner_bright = (((xx - 128.0) / 14.0) ** 2 + ((yy - 120.0) / 14.0) ** 2) <= 1.0
        img[inner_bright] = np.array([0.96, 0.96, 0.96], dtype=np.float32)

        alpha = estimate_white_bg_mask(img, feather_sigma=1.0)
        pred = alpha > 0.5
        inter = float(np.logical_and(gt, pred).sum())
        union = float(np.logical_or(gt, pred).sum())
        iou = inter / union
        self.assertGreaterEqual(iou, 0.95, f"IoU={iou:.4f} < 0.95")

    def test_poc_placement_formula(self) -> None:
        # Số liệu giả: ảnh mẫu 1000x600, chủ thể từ y=150..850 (cao 701 px, v_h=500, v_foot=850)
        alpha = np.zeros((1000, 600), dtype=np.float32)
        alpha[150:851, 200:400] = 1.0
        bg_h, bg_w = 2000, 1200
        pl = compute_poc_placement(1000, 600, alpha, bg_h, bg_w, target_height_ratio=0.70)

        expected_s = (0.70 * 2000.0) / 701.0
        expected_v_foot = 1000.0 + expected_s * (850.0 - 500.0)
        self.assertAlmostEqual(pl.scale, expected_s, places=5)
        self.assertAlmostEqual(pl.v_foot_bg_unclamped, expected_v_foot, places=3)
        self.assertAlmostEqual(pl.v_foot_bg, expected_v_foot, places=3)
        self.assertFalse(pl.clamped_bottom)
        self.assertAlmostEqual(pl.x_center, 600.0, places=3)

        # Trường hợp vượt 0.97*H phải bị kẹp đúng 0.97*H
        alpha_low = np.zeros((1000, 600), dtype=np.float32)
        alpha_low[400:951, 200:400] = 1.0  # fg_h=551, v_foot=950 -> unclamped > 2100
        pl_clamped = compute_poc_placement(1000, 600, alpha_low, bg_h, bg_w)
        self.assertTrue(pl_clamped.clamped_bottom)
        self.assertAlmostEqual(pl_clamped.v_foot_bg, 0.97 * bg_h, places=3)

    def test_ecc_recovers_2px_shift(self) -> None:
        h, w = 256, 256
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        # Ảnh tổng hợp có cấu trúc đa tần giàu chi tiết
        pattern = (
            0.5
            + 0.25 * np.sin(xx * 0.09) * np.cos(yy * 0.07)
            + 0.15 * np.sin((xx + yy) * 0.05)
            + 0.10 * np.exp(-(((xx - 128.0) ** 2 + (yy - 128.0) ** 2) / (2.0 * 35.0**2)))
        )
        i_pre = np.stack([pattern, pattern * 0.9, pattern * 0.8], axis=-1).astype(np.float32)
        i_pre = np.clip(i_pre, 0.0, 1.0)

        # Dịch I_lbm đúng (+2.0 px theo X, 0.0 px theo Y)
        m_shift = np.array([[1.0, 0.0, 2.0], [0.0, 1.0, 0.0]], dtype=np.float32)
        i_lbm = cv2.warpAffine(
            i_pre, m_shift, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT
        )
        mask = np.zeros((h, w), dtype=np.float32)
        mask[32:224, 32:224] = 1.0

        ecc = align_ecc_affine(i_lbm, i_pre, subject_mask=mask)
        self.assertTrue(ecc["converged"])
        self.assertLessEqual(abs(ecc["shift_mean_px"] - 2.0), 0.2)
        self.assertLessEqual(abs(abs(ecc["tx_px"]) - 2.0), 0.2)
        self.assertLessEqual(abs(ecc["ty_px"]), 0.2)

    def test_socket_blocker_blocks_external_connect(self) -> None:
        with socket_blocker(), self.assertRaises(RuntimeError):
            socket.create_connection(("1.1.1.1", 443), timeout=1.0)

    def test_static_gate_no_shell_true_or_disk_scan_or_pillow_open(self) -> None:
        forbidden_disk_cmds = {"df", "du", "diskutil"}
        forbidden_attrs = {"disk_usage", "statvfs"}
        checked_files = list(TOOLS_DIR.glob("*.py")) + list((ROOT_DIR / "tests").rglob("*.py"))
        self.assertGreaterEqual(len(checked_files), 3)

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
                    # Không gọi subprocess tới df/du/diskutil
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
                    # Không gọi Image.open trong tools/
                    if (
                        py_file.parent == TOOLS_DIR
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "open"
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "Image"
                    ):
                        self.fail(f"Phát hiện Image.open tại {py_file}:{node.lineno}")


if __name__ == "__main__":
    unittest.main()
