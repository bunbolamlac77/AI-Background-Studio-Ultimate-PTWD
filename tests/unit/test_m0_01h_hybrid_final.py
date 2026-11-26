"""Unit tests cho M0-01H (chạm sàn L1, bỏ thin fallback / cắt solid fallback L2, D_h cánh hoa mịn L4, phông thông ra ngoài + chốt 15% L3, lấp lỗ hoa, bit-exact E/F/G, quét AST)."""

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
    PROP_MASK_SOURCE_HEURISTIC,
    PROP_MASK_SOURCE_HYBRID,
    PROP_MASK_SOURCE_HYBRID_H,
    PROP_MASK_SOURCE_SAM,
    compute_m0_01e_work_maps,
    estimate_person_and_props_mask,
)
from poc_sam_props import (
    HYBRID_H_HOLE_MAX_PX,
    HYBRID_H_OUTSIDE_BG_MAX_RATIO,
    HYBRID_H_SOLID_FALLBACK_PAD,
    build_hybrid_sam_prompts,
    build_sam_auto_prompts,
    compose_hybrid_h_prop_binary_work,
    compose_hybrid_prop_alpha,
    compose_hybrid_prop_binary_work,
    compose_sam_prop_alpha,
    evaluate_solid_floor_contact,
    filter_sam_objects_hybrid_h,
    resolve_prop_mask_with_source,
)


def _make_synthetic_studio_scene(h: int = 420, w: int = 340) -> tuple[np.ndarray, np.ndarray]:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    bg = np.stack(
        [
            0.95 - 0.03 * (xx / w) - 0.03 * (yy / h),
            0.95 - 0.03 * (xx / w) - 0.03 * (yy / h),
            0.94 - 0.02 * (xx / w) - 0.03 * (yy / h),
        ],
        axis=-1,
    ).astype(np.float32)
    img = bg.copy()

    alpha_person = np.zeros((h, w), dtype=np.float32)
    alpha_person[80:370, 185:260] = 1.0
    img[alpha_person > 0.5] = np.array([0.80, 0.50, 0.54], dtype=np.float32)

    checker = (((xx // 2) + (yy // 2)) % 2).astype(np.float32)
    stool = np.zeros((h, w), dtype=bool)
    stool[220:365, 75:175] = True
    img[stool, 0] = 0.28 + 0.12 * checker[stool]
    img[stool, 1] = 0.17 + 0.08 * checker[stool]
    img[stool, 2] = 0.10 + 0.05 * checker[stool]

    stem = np.zeros((h, w), dtype=bool)
    stem[150:220, 118:123] = True
    img[stem, 0] = 0.20 + 0.15 * checker[stem]
    img[stem, 1] = 0.52 + 0.18 * checker[stem]
    img[stem, 2] = 0.22 + 0.10 * checker[stem]
    return img, alpha_person


class TestM001HHybridFinal(unittest.TestCase):
    def test_l1_floor_contact_standing_vs_bottom_cut_vs_floating(self) -> None:
        wh, ww = 300, 260
        person_bin = np.zeros((wh, ww), dtype=bool)
        floor_or_bg = np.zeros((wh, ww), dtype=bool)

        # (1) Vật đứng trên sàn: bbox=[20, 150, 80, 260], sy1=260 < 296, dưới đáy [261..270] có sàn >= 30%
        floor_or_bg[261:275, 20:81] = True
        # (2) Vật bị khung ảnh cắt ở mép dưới: bbox=[95, 140, 155, 298], sy1=298 >= wh-4 (296) -> không dải
        floor_or_bg[299:300, 95:156] = True
        # (3) Vật lơ lửng không có sàn/phông >= 30% dưới đáy: bbox=[170, 150, 230, 250], dưới đáy chỉ 10% (<30%)
        floor_or_bg[251:252, 170:231] = True  # 1/10 hàng = 10% < 30%
        # (4) Bông hoa lơ lửng cao trên tường trắng: bbox=[170, 40, 220, 90] (sy1=90 ở nửa trên ảnh) -> không dải
        floor_or_bg[91:105, 170:221] = True

        solid_boxes = [
            [20, 150, 80, 260],
            [95, 140, 155, 298],
            [170, 150, 230, 250],
            [170, 40, 220, 90],
        ]
        band, fc_box_mask, reports = evaluate_solid_floor_contact(
            solid_bboxes_xyxy=solid_boxes,
            floor_or_bg_mask=floor_or_bg,
            person_bin=person_bin,
        )
        self.assertEqual(len(reports), 4)
        self.assertTrue(reports[0]["floor_contact"])
        self.assertGreaterEqual(reports[0]["floor_probe_ratio"], 0.30)
        self.assertFalse(reports[1]["floor_contact"])
        self.assertFalse(reports[2]["floor_contact"])
        self.assertLess(reports[2]["floor_probe_ratio"], 0.30)
        self.assertFalse(reports[3]["floor_contact"])

        # Dải chân chỉ xuất hiện quanh vật #0, không xuất hiện ở vật bị cắt đáy #1 hay vật #2, #3
        self.assertTrue(bool(band[240, 50]))
        self.assertFalse(bool(band[280, 125]))
        self.assertFalse(bool(band[240, 200]))
        self.assertTrue(bool(fc_box_mask[200, 50]))
        self.assertFalse(bool(fc_box_mask[200, 125]))

    def test_l2_thin_fallback_dropped_and_solid_fallback_clipped_pad8(self) -> None:
        wh, ww = 200, 200
        prompts = [
            {
                "object_index": 0,
                "part_type": "thin",
                "component_area_px": 200,
                "component_bbox_xyxy": [40, 40, 50, 60],
            },
            {
                "object_index": 1,
                "part_type": "solid",
                "component_area_px": 1200,
                "component_bbox_xyxy": [100, 80, 140, 120],
            },
        ]
        # Mảnh #0 nở 4.5x -> area_constraint_satisfied = False -> phải bị bỏ hoàn toàn
        lg_thin = np.full((wh, ww), -4.0, dtype=np.float32)
        lg_thin[20:80, 30:60] = 4.0
        # Đặc #1 fallback tràn khắp khung [50:160, 70:180] -> phải bị cắt gọn trong bbox nới 8 px [72..128, 92..148]
        lg_solid = np.full((wh, ww), -4.0, dtype=np.float32)
        lg_solid[50:160, 70:180] = 4.0

        reports_in = [
            {
                "object_index": 0,
                "chosen_index": 1,
                "chosen_iou": 0.62,
                "chosen_area_px": 900,
                "area_ratio": 4.5,
                "area_constraint_satisfied": False,
                "warning": "Thin fallback",
            },
            {
                "object_index": 1,
                "chosen_index": 0,
                "chosen_iou": 0.71,
                "chosen_area_px": 12100,
                "area_ratio": 10.08,
                "area_constraint_satisfied": False,
                "warning": "Solid fallback",
            },
        ]

        kept_masks, updated_reports, warnings_out, n_dropped_thin = filter_sam_objects_hybrid_h(
            prompts=prompts,
            chosen_logits=[lg_thin, lg_solid],
            obj_reports=reports_in,
            wh=wh,
            ww=ww,
            solid_fallback_pad_px=HYBRID_H_SOLID_FALLBACK_PAD,
        )
        self.assertEqual(n_dropped_thin, 1)
        self.assertTrue(updated_reports[0]["dropped_thin_fallback"])
        self.assertFalse(updated_reports[1].get("dropped_thin_fallback", False))
        self.assertTrue(updated_reports[1]["solid_fallback_clipped"])
        self.assertEqual(len(kept_masks), 1)
        self.assertGreaterEqual(len(warnings_out), 2)

        solid_clipped = kept_masks[0]
        # Trong bbox nới 8 px [72..128, 92..148] giữ nguyên True
        self.assertTrue(bool(solid_clipped[72, 92]))
        self.assertTrue(bool(solid_clipped[128, 148]))
        # Ngoài bbox nới 8 px bị cắt sạch về False
        self.assertFalse(bool(solid_clipped[71, 92]))
        self.assertFalse(bool(solid_clipped[129, 148]))
        self.assertFalse(bool(solid_clipped[100, 91]))
        self.assertFalse(bool(solid_clipped[100, 149]))
        # Vùng mảnh #0 không còn trong mặt nạ SAM giữ lại
        self.assertEqual(int(solid_clipped[20:80, 30:60].sum()), 0)

    def test_l4_dh_adds_smooth_nonshadow_petal_rejects_smooth_shadow_and_floor_band(self) -> None:
        wh, ww = 260, 240
        person_bin = np.zeros((wh, ww), dtype=bool)
        is_bg = np.zeros((wh, ww), dtype=bool)
        flat_floor = np.zeros((wh, ww), dtype=bool)
        is_shadow = np.zeros((wh, ww), dtype=bool)

        # Khối đôn đặc S chạm sàn ở y1 = 230
        s_mask = np.zeros((wh, ww), dtype=bool)
        s_mask[110:231, 70:150] = True
        is_bg[231:250, 60:160] = True  # sàn/phông dưới đáy đôn để thoả chạm sàn

        tex = np.full((wh, ww), 2.5, dtype=np.float32)  # mặc định mịn (< 9)
        sat_wb = np.full((wh, ww), 0.09, dtype=np.float32)  # mặc định nhạt (< 0.12) nhưng >= 0.08
        luma_ratio = np.full((wh, ww), 0.65, dtype=np.float32)
        tex[s_mask] = 15.0
        luma_ratio[s_mask] = 0.30

        prop_e = s_mask.copy()
        # (a) Cánh hoa mịn, nhạt (tex=2.5 < 9, sat_wb=0.09 < 0.12), ~is_shadow, sát S [75:110, 100:120] -> ĐƯỢC THÊM
        prop_e[75:110, 100:120] = True
        # (b) Vùng bóng mịn is_shadow (tex=2.5 < 9, sat_wb=0.04 < 0.12) sát S [120:150, 150:168] -> KHÔNG THÊM
        prop_e[120:150, 150:168] = True
        is_shadow[120:150, 150:168] = True
        sat_wb[120:150, 150:168] = 0.04
        luma_ratio[120:150, 150:168] = 0.40
        # (c) Chi tiết mịn ~is_shadow nhưng nằm trong dải chân chạm sàn 45 px [200:228, 150:166] -> KHÔNG THÊM
        prop_e[200:228, 150:166] = True

        h_bin, meta = compose_hybrid_h_prop_binary_work(
            sam_union_bin=s_mask,
            sam_object_masks=[s_mask],
            prop_e_bin=prop_e,
            person_bin=person_bin,
            is_bg=is_bg,
            is_shadow=is_shadow,
            flat_floor=flat_floor,
            tex=tex,
            sat_wb=sat_wb,
            luma_ratio=luma_ratio,
            solid_bboxes_xyxy=[[70, 110, 149, 230]],
        )
        # Cánh hoa mịn sát S được khôi phục
        self.assertGreater(float(h_bin[78:108, 102:118].mean()), 0.95)
        # Vùng is_shadow mịn sát S bị từ chối
        self.assertEqual(int(h_bin[122:148, 152:166].sum()), 0)
        # Vùng trong dải chân 45 px của vật chạm sàn bị từ chối
        self.assertEqual(int(h_bin[202:226, 152:164].sum()), 0)
        self.assertTrue(meta["floor_contact_reports"][0]["floor_contact"])

    def test_l3_outside_connected_bg_removed_enclosed_glint_kept_and_15pct_safety_cap(self) -> None:
        wh, ww = 240, 260
        person_bin = np.zeros((wh, ww), dtype=bool)
        is_shadow = np.zeros((wh, ww), dtype=bool)
        flat_floor = np.zeros((wh, ww), dtype=bool)

        # Khối đặc #0 diện tích 80x80 = 6400 px (lơ lửng không chạm sàn để kiểm riêng L3)
        s0 = np.zeros((wh, ww), dtype=bool)
        s0[40:120, 30:110] = True
        # Khối đặc #1 diện tích 40x50 = 2000 px để thử chốt an toàn 15% (> 300 px)
        s1 = np.zeros((wh, ww), dtype=bool)
        s1[40:90, 160:200] = True
        s_union = s0 | s1

        tex = np.full((wh, ww), 16.0, dtype=np.float32)  # tex cao ở khắp biên gỗ!
        sat_wb = np.full((wh, ww), 0.20, dtype=np.float32)
        luma_ratio = np.full((wh, ww), 0.30, dtype=np.float32)

        # Phông trắng bên ngoài bao quanh hai vật
        is_bg = ~s_union.copy()
        sat_wb[is_bg] = 0.02
        luma_ratio[is_bg] = 0.90

        # (1) Dải trắng 6x40 = 240 px (3.75% <= 15% của s0) trên mép s0 nối liền ra phông ngoài,
        # dù tex = 22.0 (>= 4.5, không lọt P!) -> PHẢI BỊ BỎ
        strip_leak = np.zeros((wh, ww), dtype=bool)
        strip_leak[40:46, 45:85] = True
        is_bg[strip_leak] = True
        sat_wb[strip_leak] = 0.03
        luma_ratio[strip_leak] = 0.86
        tex[strip_leak] = 22.0

        # (2) Đốm sáng phản chiếu nằm kín sâu trong gỗ s0 [75:87, 65:77] (144 px, is_bg=True, tex=18 -> ~P),
        # không thông ra ngoài -> PHẢI GIỮ NGUYÊN
        enclosed_glint = np.zeros((wh, ww), dtype=bool)
        enclosed_glint[75:87, 65:77] = True
        is_bg[enclosed_glint] = True
        sat_wb[enclosed_glint] = 0.03
        luma_ratio[enclosed_glint] = 0.88
        tex[enclosed_glint] = 18.0

        # (3) Mảng gỗ bóng sáng 20x25 = 500 px (25% > 15% của s1=2000 px) trên mép s1 nối ra phông ngoài ->
        # CHỐT AN TOÀN 15% HOẠT ĐỘNG: KHÔNG BỎ + GHI CẢNH BÁO
        big_glossy = np.zeros((wh, ww), dtype=bool)
        big_glossy[40:60, 165:190] = True
        is_bg[big_glossy] = True
        sat_wb[big_glossy] = 0.04
        luma_ratio[big_glossy] = 0.84
        tex[big_glossy] = 15.0

        h_bin, meta = compose_hybrid_h_prop_binary_work(
            sam_union_bin=s_union,
            sam_object_masks=[s0, s1],
            prop_e_bin=s_union & (~is_bg),
            person_bin=person_bin,
            is_bg=is_bg,
            is_shadow=is_shadow,
            flat_floor=flat_floor,
            tex=tex,
            sat_wb=sat_wb,
            luma_ratio=luma_ratio,
            solid_bboxes_xyxy=[[30, 40, 109, 119], [160, 40, 199, 89]],
            outside_bg_max_ratio=HYBRID_H_OUTSIDE_BG_MAX_RATIO,
        )
        # (1) Dải trắng thông ra ngoài bị bỏ sạch
        self.assertEqual(int(h_bin[40:45, 47:83].sum()), 0)
        self.assertGreaterEqual(meta["removed_outside_bg_px"], 200)
        # (2) Đốm sáng kín trong gỗ vẫn giữ nguyên
        self.assertEqual(int(h_bin[76:86, 66:76].sum()), 100)
        # (3) Mảng > 15% diện tích s1 được chốt an toàn giữ lại + sinh cảnh báo
        self.assertGreater(float(h_bin[42:58, 167:188].mean()), 0.95)
        self.assertGreaterEqual(len(meta["outside_bg_safety_warnings"]), 1)

    def test_step6_hole_filling_fills_flower_hole_keeps_high_bg_and_floor_contact_holes(
        self,
    ) -> None:
        wh, ww = 280, 280
        person_bin = np.zeros((wh, ww), dtype=bool)
        is_bg = np.zeros((wh, ww), dtype=bool)
        is_shadow = np.zeros((wh, ww), dtype=bool)
        flat_floor = np.zeros((wh, ww), dtype=bool)
        tex = np.full((wh, ww), 14.0, dtype=np.float32)
        sat_wb = np.full((wh, ww), 0.22, dtype=np.float32)
        luma_ratio = np.full((wh, ww), 0.45, dtype=np.float32)

        # Cụm hoa không chạm sàn [30:130, 30:240]
        flower = np.zeros((wh, ww), dtype=bool)
        flower[30:130, 30:240] = True
        # Lỗ A: 10x10 = 100 px (< 400 px), 0% is_bg, ~P, ngoài vật chạm sàn -> PHẢI LẤP
        flower[55:65, 55:65] = False
        # Lỗ B: 10x10 = 100 px nhưng có 50% pixel is_bg (> 10%) -> GIỮ TRỐNG
        flower[55:65, 130:140] = False
        is_bg[55:60, 130:140] = True

        # Đôn đặc chạm sàn [160:260, 60:180] (dưới đáy [261..270] là sàn is_bg)
        stool = np.zeros((wh, ww), dtype=bool)
        stool[160:260, 60:180] = True
        is_bg[260:275, 55:185] = True
        # Lỗ C: 10x10 = 100 px, 0% is_bg, nhưng nằm trong bbox của đôn chạm sàn -> GIỮ TRỐNG
        stool[195:205, 110:120] = False

        s_union = flower | stool
        h_bin, meta = compose_hybrid_h_prop_binary_work(
            sam_union_bin=s_union,
            sam_object_masks=[flower, stool],
            prop_e_bin=s_union,
            person_bin=person_bin,
            is_bg=is_bg,
            is_shadow=is_shadow,
            flat_floor=flat_floor,
            tex=tex,
            sat_wb=sat_wb,
            luma_ratio=luma_ratio,
            solid_bboxes_xyxy=[[30, 30, 239, 129], [60, 160, 179, 259]],
            hole_max_px=HYBRID_H_HOLE_MAX_PX,
        )
        # Lỗ A được lấp đầy
        self.assertEqual(int(h_bin[55:65, 55:65].sum()), 100)
        self.assertEqual(meta["filled_flower_holes_count"], 1)
        self.assertEqual(meta["filled_flower_holes_px"], 100)
        # Lỗ B (is_bg > 10%) vẫn trống
        self.assertEqual(int(h_bin[56:64, 131:139].sum()), 0)
        # Lỗ C (trong bbox vật chạm sàn) vẫn trống
        self.assertEqual(int(h_bin[196:204, 111:119].sum()), 0)

    def test_heuristic_sam_hybrid_modes_remain_bit_exact_e_f_g(self) -> None:
        img, alpha_person = _make_synthetic_studio_scene()

        # 1) heuristic == bit-exact M0-01E
        af_e, ap_e, sm_e, info_e = estimate_person_and_props_mask(img, alpha_person)
        res_e = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_HEURISTIC,
        )
        np.testing.assert_array_equal(res_e["alpha_final"], af_e)
        np.testing.assert_array_equal(res_e["alpha_prop"], ap_e)
        np.testing.assert_array_equal(res_e["shadow_map"], sm_e)
        self.assertEqual(res_e["prop_info"], info_e)

        # 2) sam == bit-exact M0-01F
        work = compute_m0_01e_work_maps(img, alpha_person)
        prompts_f = build_sam_auto_prompts(
            alpha_prop_work=work["alpha_prop_work"],
            alpha_person_work=work["a_person_work"],
            floor_or_bg_mask=work["floor_or_bg_mask"],
        )
        wh, ww = work["small_rgb"].shape[:2]
        fake_logits = np.full((wh, ww), -5.0, dtype=np.float32)
        fake_logits[220:365, 75:175] = 5.0
        af_f_exp, ap_f_exp = compose_sam_prop_alpha(
            [fake_logits for _ in prompts_f], img, alpha_person
        )

        def _mock_f(
            rgb_u8: np.ndarray, prompts: list[dict[str, object]], model_dir: Path
        ) -> tuple[list[np.ndarray], dict[str, object]]:
            return [fake_logits.copy() for _ in prompts], {
                "status": "OK",
                "device": "mps",
                "dtype": "fp32",
                "load_s": 0.1,
                "infer_s": 0.1,
                "objects": [
                    {
                        "chosen_index": 0,
                        "chosen_iou": 0.9,
                        "area_constraint_satisfied": True,
                        "warning": None,
                    }
                    for _ in prompts
                ],
                "warnings": [],
            }

        res_f = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_SAM,
            sam_runner=_mock_f,
        )
        np.testing.assert_array_equal(res_f["alpha_final"], af_f_exp)
        np.testing.assert_array_equal(res_f["alpha_prop"], ap_f_exp)

        # 3) hybrid == bit-exact M0-01G
        prompts_g, _ = build_hybrid_sam_prompts(
            alpha_prop_work=work["alpha_prop_work"],
            alpha_person_work=work["a_person_work"],
            floor_or_bg_mask=work["floor_or_bg_mask"],
            solid_open_px=15,
        )
        solid_boxes_g = [
            list(p["component_bbox_xyxy"]) for p in prompts_g if p.get("part_type") == "solid"
        ]
        person_bin_w = work["a_person_work"] > 0.5
        prop_e_bin_w = (work["alpha_prop_work"] > 0.5) & (~person_bin_w)
        sam_union_g = fake_logits > 0.0
        global_y_max = int(np.nonzero(prop_e_bin_w)[0].max())
        g_bin_exp, _ = compose_hybrid_prop_binary_work(
            sam_union_bin=sam_union_g,
            prop_e_bin=prop_e_bin_w,
            person_bin=person_bin_w,
            tex=work["tex"],
            sat_wb=work["sat_wb"],
            luma_ratio=work["luma_ratio"],
            solid_bboxes_xyxy=solid_boxes_g,
            global_prop_y_max=global_y_max,
        )
        af_g_exp, ap_g_exp = compose_hybrid_prop_alpha(g_bin_exp, img, alpha_person)

        res_g = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_HYBRID,
            sam_runner=_mock_f,
        )
        np.testing.assert_array_equal(res_g["alpha_final"], af_g_exp)
        np.testing.assert_array_equal(res_g["alpha_prop"], ap_g_exp)

        # 4) hybrid_h hoạt động đầy đủ qua resolve_prop_mask_with_source
        res_h = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_HYBRID_H,
            sam_runner=_mock_f,
        )
        self.assertEqual(res_h["prop_mask_source"], PROP_MASK_SOURCE_HYBRID_H)
        self.assertIsNotNone(res_h["e_f_g_h"])
        self.assertGreater(float((res_h["alpha_prop"][160:215, 119:122] > 0.5).mean()), 0.85)

    def test_static_gate_no_shell_true_or_disk_scan_or_pil_open(self) -> None:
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
                    if (
                        py_file.parent == TOOLS_DIR
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "open"
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "Image"
                    ):
                        self.fail(f"Phát hiện Image.open bị cấm tại {py_file}:{node.lineno}")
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
