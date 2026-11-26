"""Unit tests cho M0-01B (phát hiện cạnh cắt, neo cạnh cắt, lọc đạo cụ, quét mã tĩnh)."""

from __future__ import annotations

import ast
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from poc_birefnet_mask import compute_mask_iou, preprocess_birefnet
from poc_common import (
    EDGE_BOTTOM,
    EDGE_LEFT,
    EDGE_RIGHT,
    EDGE_TOP,
    build_panel_sheet,
    compute_poc_placement,
    detect_cut_edges,
    filter_props_connected_to_head,
    load_alpha_float,
    render_cutout_checkerboard,
    render_mask_overlay,
    save_alpha_uint16,
    warp_subject_to_canvas,
)


class TestM001BMaskAndPlacement(unittest.TestCase):
    def test_detect_cut_edges_cases(self) -> None:
        h, w = 400, 300

        # Hình nằm giữa → không cạnh nào bị cắt
        a_center = np.zeros((h, w), dtype=np.float32)
        a_center[80:320, 80:220] = 1.0
        edges_center, _ = detect_cut_edges(a_center)
        self.assertEqual(edges_center, ())

        # Chạm đáy (>= 2% chiều rộng) → chỉ dưới
        a_bottom = np.zeros((h, w), dtype=np.float32)
        a_bottom[100:h, 90:210] = 1.0
        edges_bottom, _ = detect_cut_edges(a_bottom)
        self.assertEqual(edges_bottom, (EDGE_BOTTOM,))

        # Chạm đáy + trái → dưới, trái
        a_bl = np.zeros((h, w), dtype=np.float32)
        a_bl[100:h, 0:180] = 1.0
        edges_bl, _ = detect_cut_edges(a_bl)
        self.assertEqual(set(edges_bl), {EDGE_BOTTOM, EDGE_LEFT})

        # Chạm cả 4 cạnh
        a_all = np.ones((h, w), dtype=np.float32)
        edges_all, _ = detect_cut_edges(a_all)
        self.assertEqual(set(edges_all), {EDGE_TOP, EDGE_BOTTOM, EDGE_LEFT, EDGE_RIGHT})

        # Chạm nhỏ hơn 2% ở đáy (3 px / 300 px = 1%) → không tính cắt
        a_tiny = np.zeros((h, w), dtype=np.float32)
        a_tiny[80:320, 80:220] = 1.0
        a_tiny[h - 3 : h, 148:151] = 1.0
        edges_tiny, _ = detect_cut_edges(a_tiny)
        self.assertEqual(edges_tiny, ())

    def test_uncut_subject_matches_m0_01_placement(self) -> None:
        # Số liệu tỷ lệ tương đương PWD09579 (ngồi, không chạm đáy)
        subj_h, subj_w = 1000, 667
        bg_h, bg_w = 2048, 1365
        alpha = np.zeros((subj_h, subj_w), dtype=np.float32)
        alpha[180:980, 180:500] = 1.0

        pl_old = compute_poc_placement(
            subj_h, subj_w, alpha, bg_h, bg_w, anchor_cut_edges=False
        )
        pl_new = compute_poc_placement(
            subj_h, subj_w, alpha, bg_h, bg_w, anchor_cut_edges=True
        )
        self.assertEqual(pl_new.cut_edges, ())
        self.assertEqual(pl_new.rule_branch, "p3_horizon")
        self.assertAlmostEqual(pl_new.scale, pl_old.scale, places=7)
        self.assertAlmostEqual(pl_new.v_foot_bg, pl_old.v_foot_bg, places=5)
        self.assertAlmostEqual(pl_new.x_center, pl_old.x_center, places=5)
        self.assertAlmostEqual(pl_new.tx, pl_old.tx, places=5)
        self.assertAlmostEqual(pl_new.ty, pl_old.ty, places=5)

    def test_half_body_bottom_cut_anchors_bottom_and_head_10pct(self) -> None:
        subj_h, subj_w = 1000, 667
        bg_h, bg_w = 2048, 1365
        alpha = np.zeros((subj_h, subj_w), dtype=np.float32)
        alpha[200:subj_h, 150:520] = 1.0

        pl = compute_poc_placement(subj_h, subj_w, alpha, bg_h, bg_w, anchor_cut_edges=True)
        self.assertEqual(pl.cut_edges, (EDGE_BOTTOM,))
        self.assertEqual(pl.rule_branch, "cut_anchor_bottom")
        y_top_bg, _, y_bot_bg, _ = pl.mapped_bbox_yxyx
        self.assertGreaterEqual(y_bot_bg, float(bg_h))
        self.assertAlmostEqual(pl.head_margin_pct, 10.0, delta=0.5)
        self.assertAlmostEqual(y_top_bg / bg_h * 100.0, 10.0, delta=0.5)
        self.assertAlmostEqual(pl.x_center, bg_w / 2.0, places=3)

        # Kiểm warp thật không để hở hàng đáy khung
        warped = warp_subject_to_canvas(alpha, pl, bg_w, bg_h)
        self.assertGreater(float((warped[-1, :] > 0.5).sum()), 50)

    def test_bottom_left_cut_anchors_both_edges(self) -> None:
        subj_h, subj_w = 1000, 667
        bg_h, bg_w = 2048, 1365
        alpha = np.zeros((subj_h, subj_w), dtype=np.float32)
        alpha[180:subj_h, 0:460] = 1.0

        pl = compute_poc_placement(subj_h, subj_w, alpha, bg_h, bg_w, anchor_cut_edges=True)
        self.assertEqual(set(pl.cut_edges), {EDGE_BOTTOM, EDGE_LEFT})
        self.assertEqual(pl.rule_branch, "cut_anchor_bottom_left")
        y_top_bg, x_left_bg, y_bot_bg, _ = pl.mapped_bbox_yxyx
        self.assertLessEqual(x_left_bg, 0.0)
        self.assertGreaterEqual(y_bot_bg, float(bg_h))
        self.assertAlmostEqual(pl.head_margin_pct, 10.0, delta=0.5)
        self.assertAlmostEqual(y_top_bg / bg_h * 100.0, 10.0, delta=0.5)

    def test_bottom_left_right_cut_covers_both_side_edges(self) -> None:
        subj_h, subj_w = 1000, 667
        bg_h, bg_w = 2048, 1365
        alpha = np.zeros((subj_h, subj_w), dtype=np.float32)
        # Cắt đáy, trái và phải (khối người rộng kín ngang)
        alpha[300:subj_h, 0:subj_w] = 1.0

        pl = compute_poc_placement(subj_h, subj_w, alpha, bg_h, bg_w, anchor_cut_edges=True)
        self.assertEqual(set(pl.cut_edges), {EDGE_BOTTOM, EDGE_LEFT, EDGE_RIGHT})
        self.assertEqual(pl.rule_branch, "cut_anchor_bottom_lr")
        self.assertGreaterEqual(pl.scale, bg_w / float(subj_w))
        y_top_bg, x_left_bg, y_bot_bg, x_right_bg = pl.mapped_bbox_yxyx
        self.assertLessEqual(x_left_bg, 0.0)
        self.assertGreaterEqual(x_right_bg, float(bg_w))
        self.assertGreaterEqual(y_bot_bg, float(bg_h))
        self.assertGreaterEqual(y_top_bg / bg_h * 100.0, 3.0 - 1e-6)

        # Kiểm nhánh ép khoảng hở tối thiểu 3% khi scale ngang lớn hơn nhiều scale dọc
        alpha_wide = np.zeros((1000, 400), dtype=np.float32)
        alpha_wide[200:1000, 0:400] = 1.0
        pl_wide = compute_poc_placement(1000, 400, alpha_wide, 2048, 1365, anchor_cut_edges=True)
        wy_top, wx_left, wy_bot, wx_right = pl_wide.mapped_bbox_yxyx
        self.assertLessEqual(wx_left, 0.0)
        self.assertGreaterEqual(wx_right, 1365.0)
        self.assertGreaterEqual(wy_bot, 2048.0)
        self.assertGreaterEqual(wy_top / 2048.0 * 100.0, 3.0 - 1e-6)

    def test_filter_props_separated_vs_connected(self) -> None:
        h, w = 300, 300
        # 2 khối rời: người ở giữa-trái, bình hoa ở phải
        a_sep = np.zeros((h, w), dtype=np.float32)
        a_sep[40:280, 50:150] = 1.0  # người (diện tích lớn hơn)
        a_sep[38:40, 50:150] = 0.35  # viền tóc mờ quanh đầu người
        a_sep[110:280, 210:275] = 1.0  # bình hoa rời bên phải

        filtered, info = filter_props_connected_to_head(a_sep, enable=True)
        self.assertEqual(info["num_components"], 2)
        self.assertEqual(info["dropped_components"], 1)
        self.assertTrue(info["separated"])
        self.assertGreater(info["dropped_area_pct"], 20.0)
        # Giữ nguyên người và viền mờ quanh người; xoá bình hoa
        self.assertGreater(float(filtered[120, 100]), 0.9)
        self.assertAlmostEqual(float(filtered[39, 100]), 0.35, places=4)
        self.assertEqual(float(filtered[200, 240]), 0.0)

        # Cờ tắt lọc → trả nguyên vẹn
        raw_pass, info_off = filter_props_connected_to_head(a_sep, enable=False)
        np.testing.assert_allclose(raw_pass, a_sep)
        self.assertFalse(info_off["enabled"])

        # 2 khối dính nhau bằng cầu nối → báo "không tách được"
        a_conn = a_sep.copy()
        a_conn[180:210, 145:215] = 1.0
        filtered_c, info_c = filter_props_connected_to_head(a_conn, enable=True)
        self.assertEqual(info_c["num_components"], 1)
        self.assertFalse(info_c["separated"])
        self.assertEqual(info_c["dropped_area_pct"], 0.0)
        self.assertIn("không tách được", info_c["note"])
        np.testing.assert_allclose(filtered_c, a_conn)

    def test_preprocess_forbids_2048_and_helpers_roundtrip(self) -> None:
        img = np.full((120, 80, 3), 0.5, dtype=np.float32)
        with self.assertRaises(ValueError):
            preprocess_birefnet(img, size=2048)

        x = preprocess_birefnet(img, size=1024)
        self.assertEqual(x.shape, (1, 3, 1024, 1024))
        self.assertEqual(x.dtype, np.float32)

        alpha = np.linspace(0.0, 1.0, 120 * 80, dtype=np.float32).reshape(120, 80)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a16.png"
            save_alpha_uint16(p, alpha)
            loaded = load_alpha_float(p)
            np.testing.assert_allclose(loaded, alpha, atol=1e-4)

        ov = render_mask_overlay(img, alpha, long_edge=120)
        co = render_cutout_checkerboard(img, alpha, long_edge=120)
        self.assertEqual(ov.shape, (120, 80, 3))
        self.assertEqual(co.shape, (120, 80, 3))

        sheet = build_panel_sheet((ov, img, img, co), ("Mask", "I_pre", "I_lbm", "Quotient"), 120)
        self.assertEqual(sheet.shape[0], 120 + 44)
        self.assertAlmostEqual(compute_mask_iou(alpha, alpha), 1.0, places=6)

    def test_static_gate_no_shell_true_disk_scan_or_bin_weights(self) -> None:
        forbidden_disk_cmds = {"df", "du", "diskutil"}
        forbidden_attrs = {"disk_usage", "statvfs"}
        checked_files = list(TOOLS_DIR.glob("*.py")) + list((ROOT_DIR / "tests").rglob("*.py"))
        self.assertGreaterEqual(len(checked_files), 4)

        for py_file in checked_files:
            src = py_file.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(py_file))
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
                    # Không gọi torch.load (nạp .bin/.pth pickle) trong tools/
                    if (
                        py_file.parent == TOOLS_DIR
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "load"
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "torch"
                    ):
                        self.fail(f"Phát hiện torch.load() tại {py_file}:{node.lineno}")
                    # Không dùng *.bin trong allow_patterns
                    for kw in node.keywords:
                        if kw.arg == "allow_patterns" and isinstance(kw.value, (ast.List, ast.Tuple)):
                            for elt in kw.value.elts:
                                if (
                                    isinstance(elt, ast.Constant)
                                    and isinstance(elt.value, str)
                                    and any(ext in elt.value for ext in (".bin", ".pth", ".pt"))
                                ):
                                    self.fail(
                                        f"Phát hiện tải trọng số cấm {elt.value} tại {py_file}:{node.lineno}"
                                    )

        # Kiểm kho BiRefNet không có file .bin/.pth/.pt
        birefnet_dir = Path("/Users/phuthanh/LLMLocalAI/matting/BiRefNet_HR-matting")
        if birefnet_dir.exists():
            bad_weights = [
                p.name
                for p in birefnet_dir.rglob("*")
                if p.is_file() and p.suffix.lower() in (".bin", ".pth", ".pt")
            ]
            self.assertEqual(bad_weights, [], f"Phát hiện trọng số cấm trong kho: {bad_weights}")


if __name__ == "__main__":
    unittest.main()
