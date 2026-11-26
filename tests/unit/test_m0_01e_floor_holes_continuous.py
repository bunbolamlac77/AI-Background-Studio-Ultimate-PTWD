"""Unit tests cho M0-01E (bỏ sàn sáng phẳng, lấp lỗ đạo cụ, nội suy z/r liên tục, chung cut_edges)."""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from poc_common import (
    DEFAULT_FRAMING_ANCHORS,
    EDGE_BOTTOM,
    FRAMING_CLOSEUP,
    FRAMING_FULL,
    FRAMING_HALF,
    apply_quotient_composite,
    classify_framing,
    compute_ground_shadow_atten,
    compute_poc_placement,
    decontaminate_white_spill_linear,
    detect_cut_edges,
    estimate_person_and_props_mask,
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


class TestM001EFloorHolesContinuous(unittest.TestCase):
    def test_flat_bright_tinted_floor_dropped_while_enclosed_pale_lotus_kept(self) -> None:
        h, w = 420, 420
        bg = _make_white_gradient_bg(h, w)
        img = bg.copy()

        # Người đứng ở giữa nhưng chân dừng tại y=360 (không chạm đáy y=420)
        alpha_person = np.zeros((h, w), dtype=np.float32)
        alpha_person[80:360, 170:250] = 1.0
        img[alpha_person > 0.5] = np.array([0.80, 0.52, 0.55], dtype=np.float32)

        # Sàn studio chuyển độ sáng êm từ phông xuống sàn (y=300..420 về ~0.90*W):
        # hai bên sàn trung tính (is_bg), dưới chân hơi ngả màu (sat_wb=0.10, luma/W=0.90, tex≈0)
        yy_grid, xx_grid = np.mgrid[0:h, 0:w]
        ramp = np.clip(1.0 - 0.097 * np.clip((yy_grid - 300.0) / 55.0, 0.0, 1.0), 0.903, 1.0)
        bg_with_floor = bg * ramp[..., None].astype(np.float32)
        img = bg_with_floor.copy()
        img[alpha_person > 0.5] = np.array([0.80, 0.52, 0.55], dtype=np.float32)

        floor_slab = np.zeros((h, w), dtype=bool)
        floor_slab[355:h, 130:290] = True
        floor_mask_outside = floor_slab & (alpha_person <= 0.5)
        wb_floor = np.array([0.960, 0.890, 0.860], dtype=np.float32)  # luma_wb≈0.903, sat_wb=0.10
        img[floor_mask_outside] = np.clip(bg[floor_mask_outside] * wb_floor, 0.0, 1.0)

        # Cánh sen nhạt bên phải chạm người: lòng phẳng sáng (luma/W ≈ 0.90, sat_wb ≈ 0.10, tex ≈ 0)
        # nhưng được bao kín hoàn toàn bởi vành cánh có vân rõ (tex >> 3.0)
        yy, xx = yy_grid, xx_grid
        dist_lotus = np.hypot(xx - 305.0, yy - 220.0)
        lotus_outer = dist_lotus <= 38.0
        lotus_inner = dist_lotus <= 20.0
        lotus_rim = lotus_outer & (~lotus_inner)

        # Cuống/viền vân nối cánh sen vào người để thành phần đủ điều kiện giữ
        stem = np.zeros((h, w), dtype=bool)
        stem[215:230, 248:272] = True
        img[stem] = np.array([0.22, 0.45, 0.20], dtype=np.float32)

        checker = (((xx // 2) + (yy // 2)) % 2).astype(np.float32)
        rim_vals = 0.62 + 0.22 * checker  # biên độ ~56 mức xám → std 7x7 >> 3.0
        img[lotus_rim, 0] = rim_vals[lotus_rim]
        img[lotus_rim, 1] = rim_vals[lotus_rim] * 0.78
        img[lotus_rim, 2] = rim_vals[lotus_rim] * 0.84
        img[lotus_inner] = np.clip(bg[lotus_inner] * wb_floor, 0.0, 1.0)

        alpha_final, alpha_prop, shadow_map, info = estimate_person_and_props_mask(
            img, alpha_person
        )

        # Sàn sáng phẳng dưới chân phải bị bỏ khỏi mask → chủ thể không chạm đáy
        self.assertGreaterEqual(info["dropped_flat_floor_components"], 1)
        self.assertGreater(info["dropped_flat_floor_area_pct"], 1.0)
        self.assertLess(float((alpha_final[370:415, 145:275] > 0.5).mean()), 0.02)
        cut_edges, _ = detect_cut_edges(alpha_final)
        self.assertNotIn(EDGE_BOTTOM, cut_edges)

        # Sàn phẳng bị bỏ vẫn được lưu clip(1 - luma/W, 0, 1) ≈ 0.10 vào shadow_map
        floor_shadow_mean = float(shadow_map[375:410, 150:270].mean())
        self.assertGreater(floor_shadow_mean, 0.05)
        self.assertLess(floor_shadow_mean, 0.20)

        # Lòng cánh sen phẳng sáng nhưng có viền vân bao quanh phải được giữ
        lotus_core = dist_lotus <= 14.0
        self.assertGreater(float((alpha_prop[lotus_core] > 0.5).mean()), 0.95)
        self.assertGreater(float((alpha_final[lotus_core] > 0.5).mean()), 0.95)

    def test_enclosed_specular_hole_filled_while_bright_bg_frame_hole_kept_transparent(self) -> None:
        h, w = 420, 420
        bg = _make_white_gradient_bg(h, w)
        img = bg.copy()

        alpha_person = np.zeros((h, w), dtype=np.float32)
        alpha_person[80:380, 175:245] = 1.0
        img[alpha_person > 0.5] = np.array([0.78, 0.50, 0.53], dtype=np.float32)

        # 1) Bình đen bên trái chạm người, có đốm phản quang trung tính lớn bên trong (luma/W = 0.40)
        #    Cỡ lỗ 24x24 lớn hơn nhân close 9x9 nên morphology đơn thuần không tự đóng hết.
        vase = np.zeros((h, w), dtype=bool)
        vase[200:380, 85:175] = True
        img[vase] = bg[vase] * 0.08
        glint_hole = np.zeros((h, w), dtype=bool)
        glint_hole[260:290, 115:145] = True
        img[glint_hole] = bg[glint_hole] * 0.40

        # 2) Đôn gỗ dạng khung bên phải chạm người: khoang rỗng bên trong là phông trắng sáng (is_bg)
        stool_outer = np.zeros((h, w), dtype=bool)
        stool_outer[220:380, 245:355] = True
        stool_bg_opening = np.zeros((h, w), dtype=bool)
        stool_bg_opening[250:355, 270:330] = True
        stool_wood = stool_outer & (~stool_bg_opening)
        img[stool_wood] = np.array([0.32, 0.20, 0.12], dtype=np.float32)

        alpha_final, alpha_prop, shadow_map, info = estimate_person_and_props_mask(
            img, alpha_person
        )

        # Lỗ phản quang trên bình đen phải được lấp hoàn toàn và xoá khỏi shadow_map
        self.assertGreaterEqual(info["filled_holes_count"], 1)
        self.assertGreater(info["filled_holes_area_pct"], 0.1)
        self.assertGreater(float((alpha_prop[265:285, 120:140] > 0.5).mean()), 0.99)
        self.assertGreater(float((alpha_final[265:285, 120:140] > 0.5).mean()), 0.99)
        np.testing.assert_allclose(shadow_map[265:285, 120:140], 0.0, atol=1e-6)

        # Khoang phông sáng giữa chân đôn KHÔNG được lấp
        self.assertLess(float((alpha_prop[265:340, 285:315] > 0.5).mean()), 0.01)
        self.assertLess(float((alpha_final[265:340, 285:315] > 0.5).mean()), 0.01)

    def test_continuous_zoom_blur_interpolation_and_fallbacks(self) -> None:
        self.assertEqual(
            tuple(DEFAULT_FRAMING_ANCHORS),
            (
                (0.07, 1.00, 0.000),
                (0.15, 1.15, 0.004),
                (0.23, 1.30, 0.008),
                (0.29, 1.50, 0.014),
            ),
        )

        h, w = 400, 300
        a_cut = np.zeros((h, w), dtype=np.float32)
        a_cut[40:120, 110:190] = 1.0  # rộng 80
        a_cut[120:h, 50:250] = 1.0  # rộng 200 -> head_ratio = 80/400 = 0.20 (half)

        # 1) face_ratio = 0.05 (dưới mốc đầu 0.07) -> chặn về z=1.0, r/H=0.0
        r_low = classify_framing(a_cut, face_ratio_override=0.05)
        self.assertEqual(r_low["framing"], FRAMING_FULL)
        self.assertAlmostEqual(float(r_low["zoom"]), 1.0, places=6)
        self.assertAlmostEqual(float(r_low["blur_ratio"]), 0.0, places=6)

        # 2) face_ratio = 0.19 (giữa 0.15 và 0.23) -> z=1.225, r/H=0.006
        r_mid = classify_framing(a_cut, face_ratio_override=0.19)
        self.assertAlmostEqual(float(r_mid["zoom"]), 1.225, places=6)
        self.assertAlmostEqual(float(r_mid["blur_ratio"]), 0.006, places=6)

        # 3) face_ratio = 0.35 (trên mốc cuối 0.29) -> chặn về z=1.5, r/H=0.014
        r_high = classify_framing(a_cut, face_ratio_override=0.35)
        self.assertEqual(r_high["framing"], FRAMING_CLOSEUP)
        self.assertAlmostEqual(float(r_high["zoom"]), 1.5, places=6)
        self.assertAlmostEqual(float(r_high["blur_ratio"]), 0.014, places=6)

        # 4) Cặp 09667 (0.2344) và 09669 (0.2461) trên nền H=2048: chênh r <= 3 px
        r_667 = classify_framing(a_cut, face_ratio_override=0.2344)
        r_669 = classify_framing(a_cut, face_ratio_override=0.2461)
        self.assertEqual(r_667["framing"], FRAMING_HALF)
        self.assertEqual(r_669["framing"], FRAMING_CLOSEUP)
        blur_667_px = float(r_667["blur_ratio"]) * 2048.0
        blur_669_px = float(r_669["blur_ratio"]) * 2048.0
        self.assertLessEqual(abs(blur_669_px - blur_667_px), 3.0)

        # 5) Không cắt đáy -> luôn z=1.0, r=0.0 dù mặt to
        a_uncut = np.zeros((h, w), dtype=np.float32)
        a_uncut[40:360, 100:200] = 1.0
        r_uncut = classify_framing(a_uncut, face_ratio_override=0.35)
        self.assertEqual(r_uncut["framing"], FRAMING_FULL)
        self.assertEqual(r_uncut["framing_source"], "no_bottom_cut")
        self.assertAlmostEqual(float(r_uncut["zoom"]), 1.0, places=6)
        self.assertAlmostEqual(float(r_uncut["blur_ratio"]), 0.0, places=6)

        # 6) Không thấy mặt -> head_ratio -> bảng nhóm M0-01C (half -> z=1.30, r/H=0.008)
        blank_rgb = np.full((h, w, 3), 0.9, dtype=np.float32)
        r_no_face = classify_framing(a_cut, rgb_srgb=blank_rgb)
        self.assertEqual(r_no_face["framing"], FRAMING_HALF)
        self.assertEqual(r_no_face["framing_source"], "head_ratio")
        self.assertAlmostEqual(float(r_no_face["zoom"]), 1.30, places=6)
        self.assertAlmostEqual(float(r_no_face["blur_ratio"]), 0.008, places=6)

        # 7) Ép nhóm (--framing) hoặc chế độ buckets -> lấy đúng bảng nhóm
        r_forced = classify_framing(a_cut, override=FRAMING_HALF, face_ratio_override=0.28)
        self.assertEqual(r_forced["framing"], FRAMING_HALF)
        self.assertAlmostEqual(float(r_forced["zoom"]), 1.30, places=6)
        self.assertAlmostEqual(float(r_forced["blur_ratio"]), 0.008, places=6)

        r_buckets = classify_framing(
            a_cut, face_ratio_override=0.2461, framing_mode="buckets"
        )
        self.assertEqual(r_buckets["framing"], FRAMING_CLOSEUP)
        self.assertAlmostEqual(float(r_buckets["zoom"]), 1.50, places=6)
        self.assertAlmostEqual(float(r_buckets["blur_ratio"]), 0.014, places=6)

    def test_single_final_mask_shares_cut_edges_between_framing_and_placement(self) -> None:
        subj_h, subj_w = 500, 350
        bg_h, bg_w = 2048, 1365

        # α_person không chạm đáy nhưng α_final có đôn chạm đáy: cả hai bước phải cùng thấy cắt đáy
        alpha_person = np.zeros((subj_h, subj_w), dtype=np.float32)
        alpha_person[80:430, 120:230] = 1.0
        alpha_final_cut = alpha_person.copy()
        alpha_final_cut[420:subj_h, 110:250] = 1.0

        shared_edges, _ = detect_cut_edges(alpha_final_cut)
        fr_cut = classify_framing(
            alpha_final_cut,
            alpha_person=alpha_person,
            cut_edges=shared_edges,
            face_ratio_override=0.15,
        )
        pl_cut = compute_poc_placement(
            subj_h, subj_w, alpha_final_cut, bg_h, bg_w, cut_edges=shared_edges
        )
        self.assertEqual(tuple(fr_cut["cut_edges"]), pl_cut.cut_edges)
        self.assertIn(EDGE_BOTTOM, pl_cut.cut_edges)
        self.assertNotEqual(fr_cut["framing_source"], "no_bottom_cut")
        self.assertEqual(pl_cut.rule_branch, "cut_anchor_bottom")

        # Khi α_final không chạm đáy: cả hai cùng thấy không cắt đáy -> no_bottom_cut & p3_horizon
        alpha_final_uncut = alpha_person.copy()
        alpha_final_uncut[420:475, 110:250] = 1.0
        uncut_edges, _ = detect_cut_edges(alpha_final_uncut)
        fr_uncut = classify_framing(
            alpha_final_uncut,
            alpha_person=alpha_person,
            cut_edges=uncut_edges,
            face_ratio_override=0.15,
        )
        pl_uncut = compute_poc_placement(
            subj_h, subj_w, alpha_final_uncut, bg_h, bg_w, cut_edges=uncut_edges
        )
        self.assertEqual(tuple(fr_uncut["cut_edges"]), pl_uncut.cut_edges)
        self.assertNotIn(EDGE_BOTTOM, pl_uncut.cut_edges)
        self.assertEqual(fr_uncut["framing_source"], "no_bottom_cut")
        self.assertEqual(pl_uncut.rule_branch, "p3_horizon")

    def test_decontaminate_white_spill_removes_hair_halo_and_locks_core(self) -> None:
        h, w = 160, 160
        w_lin = np.full((h, w, 3), 0.85, dtype=np.float32)
        f_true = np.zeros((h, w, 3), dtype=np.float32)
        f_true[:, :] = np.array([0.06, 0.04, 0.03], dtype=np.float32)  # tóc đen nâu

        alpha = np.zeros((h, w), dtype=np.float32)
        alpha[40:120, 50:110] = 1.0  # lõi α >= 0.98
        alpha[40:120, 110:118] = 0.30  # sợi tóc mảnh bán trong suốt trên phông trắng
        alpha[40:120, 118:124] = 0.12  # sợi tóc rất mảnh α < 0.15

        obs_lin = alpha[..., None] * f_true + (1.0 - alpha[..., None]) * w_lin
        # Trước khử trắng, vùng sợi tóc bị pha trắng rất sáng (~0.61)
        self.assertGreater(float(obs_lin[60:100, 112:116].mean()), 0.55)

        clean_lin = decontaminate_white_spill_linear(obs_lin, alpha)
        # Vùng lõi α >= 0.98 giữ nguyên bit-exact (AC-01)
        np.testing.assert_allclose(clean_lin[45:115, 55:105], obs_lin[45:115, 55:105], atol=1e-7)
        # Vùng tóc bán trong suốt được khử ám trắng về sát màu tóc thật
        self.assertLess(float(clean_lin[60:100, 112:116].mean()), 0.14)
        self.assertLess(float(clean_lin[60:100, 119:123].mean()), 0.16)

    def test_veil_enclosed_backdrop_pocket_dropped_and_prop_edge_no_white_bleed(self) -> None:
        h, w = 400, 400
        bg = _make_white_gradient_bg(h, w)
        img = bg.copy()

        # Người + hai dải voan bao kín một hốc phông phẳng hơi ngả hồng ấm (sat_wb≈0.14, luma/W≈0.88)
        alpha_person = np.zeros((h, w), dtype=np.float32)
        alpha_person[80:350, 120:200] = 1.0
        alpha_person[160:190, 200:290] = 1.0
        alpha_person[240:270, 200:290] = 1.0
        alpha_person[185:245, 265:290] = 0.12  # đuôi voan mờ khép kín cạnh phải hốc phông
        img[alpha_person > 0.5] = np.array([0.82, 0.48, 0.54], dtype=np.float32)

        pocket = np.zeros((h, w), dtype=bool)
        pocket[190:240, 200:268] = True
        img[pocket] = np.clip(bg[pocket] * np.array([0.94, 0.85, 0.80], np.float32), 0.0, 1.0)

        # Đạo cụ gỗ tối chạm người bên trái để kiểm biên Guided Filter không tràn ra nền trắng
        stool = np.zeros((h, w), dtype=bool)
        stool[220:350, 60:120] = True
        img[stool] = np.array([0.12, 0.08, 0.06], dtype=np.float32)

        alpha_final, alpha_prop, _, _ = estimate_person_and_props_mask(img, alpha_person)
        # Hốc phông kẹp giữa eo váy và dải voan phải bị loại
        self.assertLess(float((alpha_prop[200:230, 210:255] > 0.5).mean()), 0.02)
        # Cách mép ngoài chân đôn 3 px (x=55, trên phông trắng) alpha_prop không tràn quầng trắng
        self.assertLess(float(alpha_prop[240:330, 55].max()), 0.03)
        self.assertGreater(float((alpha_final[235:335, 70:115] > 0.5).mean()), 0.98)

    def test_ground_shadow_only_on_uncut_full_body_and_light_wrap_locks_core(self) -> None:
        h, w = 240, 160
        warped_alpha = np.zeros((h, w), dtype=np.float32)
        warped_alpha[40:220, 50:110] = 1.0
        warped_shadow = np.zeros((h, w), dtype=np.float32)
        warped_shadow[205:228, 35:125] = 0.35

        # Toàn thân (không cắt đáy): có bóng tiếp xúc dưới chân (y≈215..228), bằng 0 ở trên cao
        atten_full = compute_ground_shadow_atten(
            warped_alpha, warped_shadow, v_foot_bg=219.0, cut_edges=()
        )
        self.assertGreater(float(atten_full[215:226, 55:105].mean()), 0.08)
        np.testing.assert_allclose(atten_full[:120, :], 0.0, atol=1e-6)

        # Ảnh bị cắt đáy: không sinh bóng sàn giả
        atten_cut = compute_ground_shadow_atten(
            warped_alpha, warped_shadow, v_foot_bg=239.0, cut_edges=(EDGE_BOTTOM,)
        )
        np.testing.assert_allclose(atten_cut, 0.0, atol=1e-7)

        # Light wrap làm ấm nhẹ viền bán trong suốt nhưng giữ nguyên vùng lõi α >= 0.98 (AC-01)
        bg_lin = np.full((h, w, 3), 0.70, dtype=np.float32)
        subj_lin = np.full((h, w, 3), 0.20, dtype=np.float32)
        soft_alpha = cv2.GaussianBlur(warped_alpha, (0, 0), sigmaX=1.5)
        ratio_unit = np.ones((h, w, 3), dtype=np.float32)
        comp_wrap = apply_quotient_composite(
            bg_lin, subj_lin, soft_alpha, ratio_unit, lambda_light=0.85, light_wrap_strength=0.12
        )
        np.testing.assert_allclose(comp_wrap[70:190, 65:95], 0.20, atol=1e-6)
        rim_mask = (soft_alpha > 0.3) & (soft_alpha < 0.95)
        plain_rim = soft_alpha[rim_mask][..., None] * 0.20 + (1.0 - soft_alpha[rim_mask][..., None]) * 0.70
        self.assertGreater(float(comp_wrap[rim_mask].mean()), float(plain_rim.mean()) + 0.002)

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
