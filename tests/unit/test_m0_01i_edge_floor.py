"""Unit tests cho M0-01I (edge_bg chạm biên khung I1, gợi ý SAM tránh edge_bg, chốt an toàn edge_bg 30%, bóng/sàn dưới đôn chạm sàn I2 + chốt 15%, đo leaks 2K, bit-exact E/F/G/H, quét AST)."""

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
    PROP_MASK_SOURCE_HYBRID_I,
    PROP_MASK_SOURCE_SAM,
    compute_m0_01e_work_maps,
    estimate_person_and_props_mask,
)
from poc_sam_props import (
    HYBRID_H_SOLID_FALLBACK_PAD,
    HYBRID_I_EDGE_MAX_OBJ_RATIO,
    HYBRID_I_FLOOR_SHADOW_MAX_RATIO,
    build_hybrid_sam_prompts,
    build_sam_auto_prompts,
    compose_hybrid_h_prop_binary_work,
    compose_hybrid_i_prop_binary_work,
    compose_hybrid_prop_alpha,
    compose_hybrid_prop_binary_work,
    compose_sam_prop_alpha,
    compute_edge_bg_mask,
    filter_sam_objects_hybrid_h,
    measure_leak_components_2k,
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


class TestM001IEdgeFloor(unittest.TestCase):
    def test_edge_bg_border_conditions_and_thresholds(self) -> None:
        wh, ww = 200, 200  # 40,000 px -> min_area (0.002) = 80 px
        tex = np.full((wh, ww), 20.0, dtype=np.float32)
        luma_ratio = np.full((wh, ww), 0.20, dtype=np.float32)
        sat_wb = np.full((wh, ww), 0.45, dtype=np.float32)
        alpha_person = np.zeros((wh, ww), dtype=np.float32)

        # (1) Dải mịn xám chạm biên trái (20x40 = 800 px >= 80 px) -> LÀ edge_bg
        tex[40:80, 0:20] = 0.5
        luma_ratio[40:80, 0:20] = 0.85
        sat_wb[40:80, 0:20] = 0.13

        # (2) Cùng dải mịn xám nhưng KHÔNG chạm biên (cách biên > 2 px) -> KHÔNG là edge_bg
        tex[40:80, 60:80] = 0.5
        luma_ratio[40:80, 60:80] = 0.85
        sat_wb[40:80, 60:80] = 0.13

        # (3) Dải mịn xám CHỈ chạm biên dưới -> KHÔNG là edge_bg
        tex[170:200, 80:120] = 0.5
        luma_ratio[170:200, 80:120] = 0.85
        sat_wb[170:200, 80:120] = 0.13

        # (4) Lá sen bão hoà màu chạm biên phải (sat_wb = 0.42 >= 0.26) -> KHÔNG là edge_bg
        tex[40:90, 175:200] = 1.0
        luma_ratio[40:90, 175:200] = 0.65
        sat_wb[40:90, 175:200] = 0.42

        # (5) Gỗ tối mịn chạm biên phải (luma_ratio = 0.22 < 0.40) -> KHÔNG là edge_bg
        tex[110:160, 175:200] = 1.2
        luma_ratio[110:160, 175:200] = 0.22
        sat_wb[110:160, 175:200] = 0.14

        # (6) Vùng mịn xám chạm biên trái nhưng nhỏ hơn ngưỡng diện tích (5x10 = 50 px < 80 px) -> KHÔNG là edge_bg
        tex[130:140, 0:5] = 0.4
        luma_ratio[130:140, 0:5] = 0.85
        sat_wb[130:140, 0:5] = 0.12

        eb = compute_edge_bg_mask(tex, luma_ratio, sat_wb, alpha_person)
        self.assertTrue(bool(eb[50:70, 0:18].all()))
        self.assertEqual(int(eb[40:80, 60:80].sum()), 0)
        self.assertEqual(int(eb[170:200, 80:120].sum()), 0)
        self.assertEqual(int(eb[40:90, 175:200].sum()), 0)
        self.assertEqual(int(eb[110:160, 175:200].sum()), 0)
        self.assertEqual(int(eb[130:140, 0:5].sum()), 0)

    def test_sam_prompts_exclude_edge_bg_and_add_edge_bg_neg_points(self) -> None:
        wh, ww = 300, 260
        alpha_person = np.zeros((wh, ww), dtype=np.float32)
        alpha_prop = np.zeros((wh, ww), dtype=np.float32)
        edge_bg = np.zeros((wh, ww), dtype=bool)
        floor_or_bg = np.zeros((wh, ww), dtype=bool)

        # Phông tối viền ở biên trái x=0..40, y=100..280 dính liền với bàn thật ở x=40..150, y=120..280
        edge_bg[80:290, 0:40] = True
        alpha_prop[100:280, 0:150] = 1.0  # E gộp liền dải phông trái với bàn
        floor_or_bg[:80, :] = True

        prompts, counts = build_hybrid_sam_prompts(
            alpha_prop_work=alpha_prop,
            alpha_person_work=alpha_person,
            floor_or_bg_mask=floor_or_bg,
            solid_open_px=15,
            edge_bg_mask=edge_bg,
        )
        self.assertGreaterEqual(counts["num_solid_objects"], 1)
        solid_prompts = [p for p in prompts if p["part_type"] == "solid"]
        self.assertEqual(len(solid_prompts), 1)
        sp = solid_prompts[0]

        # Thành phần thật phải bắt đầu từ x=40 (không trùm sang x=0..39 của edge_bg)
        cx0, _cy0, _cx1, _cy1 = sp["component_bbox_xyxy"]
        self.assertGreaterEqual(cx0, 40)

        # Không có điểm dương nào rơi vào edge_bg
        self.assertGreater(len(sp["positive_points_xy"]), 0)
        for px, py in sp["positive_points_xy"]:
            self.assertFalse(bool(edge_bg[round(py), round(px)]))

        # Có điểm âm lấy trong edge_bg ∩ box (tối đa 2 điểm)
        eb_negs = sp.get("edge_bg_negative_points_xy", [])
        self.assertGreaterEqual(len(eb_negs), 1)
        self.assertLessEqual(len(eb_negs), 2)
        bx0, by0, bx1, by1 = sp["bbox_xyxy"]
        for nx, ny in eb_negs:
            ix, iy = round(nx), round(ny)
            self.assertTrue(bool(edge_bg[iy, ix]))
            self.assertTrue(bx0 <= ix <= bx1 and by0 <= iy <= by1)
            self.assertIn([nx, ny], sp["negative_points_xy"])

    def test_edge_bg_30pct_safety_cap_protects_object_and_logs_warning(self) -> None:
        wh, ww = 220, 260
        person_bin = np.zeros((wh, ww), dtype=bool)
        is_bg = np.zeros((wh, ww), dtype=bool)
        is_shadow = np.zeros((wh, ww), dtype=bool)
        flat_floor = np.zeros((wh, ww), dtype=bool)
        tex = np.full((wh, ww), 16.0, dtype=np.float32)
        sat_wb = np.full((wh, ww), 0.18, dtype=np.float32)
        luma_ratio = np.full((wh, ww), 0.30, dtype=np.float32)

        # Đối tượng SAM #0 [30:110, 0:60] (4800 px): gần như toàn bộ nằm trong edge_bg (85% > 30%) -> KHÔNG BỎ
        s0 = np.zeros((wh, ww), dtype=bool)
        s0[30:110, 0:60] = True
        # Đối tượng SAM #1 [30:130, 120:220] (10000 px): có dải edge_bg 15x100 = 1500 px (15% <= 30%) -> PHẢI BỎ
        s1 = np.zeros((wh, ww), dtype=bool)
        s1[30:130, 120:220] = True

        edge_bg = np.zeros((wh, ww), dtype=bool)
        edge_bg[20:120, 0:52] = True  # trùm 52*80/4800 = 86.7% của s0 và nối ra ngoài s0
        edge_bg[20:140, 205:260] = True  # trùm 15*100/10000 = 15% của s1 và nối ra ngoài s1

        s_union = s0 | s1
        i_bin, meta = compose_hybrid_i_prop_binary_work(
            sam_union_bin=s_union,
            sam_object_masks=[s0, s1],
            prop_e_bin=s_union,
            person_bin=person_bin,
            is_bg=is_bg,
            is_shadow=is_shadow,
            flat_floor=flat_floor,
            edge_bg=edge_bg,
            tex=tex,
            sat_wb=sat_wb,
            luma_ratio=luma_ratio,
            solid_bboxes_xyxy=[[0, 30, 59, 109], [120, 30, 219, 129]],
            edge_max_obj_ratio=HYBRID_I_EDGE_MAX_OBJ_RATIO,
        )
        # s0 được chốt an toàn 30% bảo vệ + ghi cảnh báo
        self.assertGreater(float(i_bin[35:105, 5:55].mean()), 0.95)
        self.assertGreaterEqual(len(meta["edge_bg_safety_warnings"]), 1)
        self.assertGreater(meta["edge_bg_protected_px"], 3000)
        # Phần edge_bg trên s1 (15% <= 30%) bị bỏ sạch
        self.assertEqual(int(i_bin[35:125, 207:219].sum()), 0)
        self.assertGreater(meta["edge_bg_removed_post_sam_px"], 1000)

    def test_floor_shadow_removal_vs_enclosed_wood_vs_non_floor_and_15pct_cap(self) -> None:
        wh, ww = 300, 320
        person_bin = np.zeros((wh, ww), dtype=bool)
        is_bg = np.zeros((wh, ww), dtype=bool)
        is_shadow = np.zeros((wh, ww), dtype=bool)
        flat_floor = np.zeros((wh, ww), dtype=bool)
        edge_bg = np.zeros((wh, ww), dtype=bool)

        tex = np.full((wh, ww), 14.0, dtype=np.float32)
        sat_wb = np.full((wh, ww), 0.16, dtype=np.float32)
        luma_ratio = np.full((wh, ww), 0.25, dtype=np.float32)

        # (1) Đôn đặc chạm sàn S0 [100:260, 20:120] (sy1=259 < 296, sy1/wh=0.863 >= 0.65)
        # Khung 2 chân + đợt ngang ở y=215..225; phía dưới [260..280] là sàn is_bg
        s0 = np.zeros((wh, ww), dtype=bool)
        s0[100:260, 20:35] = True  # chân trái
        s0[100:260, 105:120] = True  # chân phải
        s0[100:130, 20:120] = True  # mặt trên
        s0[195:225, 20:120] = True  # mặt đợt gỗ tầng dưới
        # Mảnh bóng sàn dưới thanh ngang đợt [225:245, 45:95] (20x50 = 1000 px, ~9.5% <= 15%) thông ra sàn ngoài
        s0[225:245, 45:95] = True
        is_bg[260:285, 15:125] = True
        is_shadow[225:260, 45:95] = True
        luma_ratio[225:260, 45:95] = 0.52
        sat_wb[225:260, 45:95] = 0.04

        # Mặt đợt gỗ tối [198:215, 38:102] có is_shadow=True nhưng luma/W=0.35 (< 0.48) -> PHẢI GIỮ NGUYÊN
        is_shadow[198:215, 38:102] = True
        luma_ratio[198:215, 38:102] = 0.35
        sat_wb[198:215, 38:102] = 0.04
        tex[198:215, 38:102] = 1.5

        # Đốm is_shadow sáng (luma/W=0.52) nằm KÍN hoàn toàn trong gỗ chân trái [230:242, 24:31] -> PHẢI GIỮ
        is_shadow[230:242, 24:31] = True
        luma_ratio[230:242, 24:31] = 0.52
        sat_wb[230:242, 24:31] = 0.04

        # (2) Vật KHÔNG chạm sàn (bị cắt mép dưới, sy1=299 >= wh-4) S1 [140:300, 145:210]
        s1 = np.zeros((wh, ww), dtype=bool)
        s1[140:300, 145:210] = True
        # Có mảnh is_shadow sáng ở nửa dưới nối ra ngoài nhưng S1 cắt đáy -> KHÔNG ÁP DỤNG
        is_shadow[240:270, 155:215] = True
        luma_ratio[240:270, 155:215] = 0.52
        sat_wb[240:270, 155:215] = 0.04

        # (3) Đôn chạm sàn S2 [160:260, 235:305] (7000 px) có mảng sàn lớn 30x60 = 1800 px (25.7% > 15%) -> CHỐT 15% GIỮ LẠI
        s2 = np.zeros((wh, ww), dtype=bool)
        s2[160:260, 235:305] = True
        is_bg[260:285, 230:310] = True
        is_shadow[230:265, 240:300] = True
        luma_ratio[230:265, 240:300] = 0.52
        sat_wb[230:265, 240:300] = 0.04

        s_union = s0 | s1 | s2
        i_bin, meta = compose_hybrid_i_prop_binary_work(
            sam_union_bin=s_union,
            sam_object_masks=[s0, s1, s2],
            prop_e_bin=s_union & (~is_bg),
            person_bin=person_bin,
            is_bg=is_bg,
            is_shadow=is_shadow,
            flat_floor=flat_floor,
            edge_bg=edge_bg,
            tex=tex,
            sat_wb=sat_wb,
            luma_ratio=luma_ratio,
            solid_bboxes_xyxy=[
                [20, 100, 119, 259],
                [145, 140, 209, 299],
                [235, 160, 304, 259],
            ],
            floor_shadow_max_ratio=HYBRID_I_FLOOR_SHADOW_MAX_RATIO,
        )

        # (1a) Mảnh bóng sàn dưới đợt S0 thông ra ngoài bị bỏ sạch
        self.assertEqual(int(i_bin[227:244, 47:93].sum()), 0)
        self.assertGreaterEqual(meta["removed_floor_shadow_px"], 900)
        # (1b) Mặt đợt gỗ tối (is_shadow nhưng luma/W=0.35) vẫn giữ nguyên vẹn
        self.assertGreater(float(i_bin[200:213, 40:100].mean()), 0.98)
        # (1c) Đốm is_shadow kín trong chân gỗ vẫn giữ nguyên
        self.assertGreater(float(i_bin[232:240, 25:30].mean()), 0.95)
        # (2) Vật cắt đáy S1 không áp dụng luật bóng sàn
        self.assertGreater(float(i_bin[242:268, 157:208].mean()), 0.98)
        # (3) S2 vượt chốt an toàn 15% -> giữ lại + có cảnh báo
        self.assertGreater(float(i_bin[232:258, 242:298].mean()), 0.95)
        self.assertGreaterEqual(len(meta["floor_shadow_safety_warnings"]), 1)

    def test_leaks_2k_detects_40x40_and_ignores_under_64px(self) -> None:
        h, w = 200, 200
        alpha_final = np.zeros((h, w), dtype=np.float32)
        alpha_person = np.zeros((h, w), dtype=np.float32)
        is_bg = np.zeros((h, w), dtype=bool)
        is_shadow = np.zeros((h, w), dtype=bool)
        flat_floor = np.zeros((h, w), dtype=bool)
        edge_bg = np.zeros((h, w), dtype=bool)
        p_mask = np.zeros((h, w), dtype=bool)

        alpha_final[20:180, 20:180] = 1.0
        # 1 mảng phông 40x40 (= 1600 px >= 64 px)
        is_bg[30:70, 40:80] = True
        # 1 mảng nhỏ 7x7 (= 49 px < 64 px) -> không ghi
        edge_bg[120:127, 120:127] = True

        res = measure_leak_components_2k(
            alpha_final_2k=alpha_final,
            alpha_person_2k=alpha_person,
            is_bg_2k=is_bg,
            is_shadow_2k=is_shadow,
            flat_floor_2k=flat_floor,
            edge_bg_2k=edge_bg,
            p_mask_2k=p_mask,
            min_area_px=64,
        )
        self.assertEqual(res["num_components"], 1)
        self.assertEqual(res["max_bbox_wh"], [40, 40])
        self.assertEqual(res["max_bbox_str"], "40x40")
        self.assertEqual(res["max_area_px"], 1600)
        self.assertEqual(res["components"][0]["dominant_type"], "is_bg")

    def test_heuristic_sam_hybrid_hybrid_h_remain_bit_exact_and_hybrid_i_works(self) -> None:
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

        work = compute_m0_01e_work_maps(img, alpha_person)
        wh, ww = work["small_rgb"].shape[:2]
        fake_logits = np.full((wh, ww), -5.0, dtype=np.float32)
        fake_logits[220:365, 75:175] = 5.0

        def _mock_sam(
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

        # 2) sam == bit-exact M0-01F
        prompts_f = build_sam_auto_prompts(
            alpha_prop_work=work["alpha_prop_work"],
            alpha_person_work=work["a_person_work"],
            floor_or_bg_mask=work["floor_or_bg_mask"],
        )
        af_f_exp, ap_f_exp = compose_sam_prop_alpha(
            [fake_logits for _ in prompts_f], img, alpha_person
        )
        res_f = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_SAM,
            sam_runner=_mock_sam,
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
            sam_runner=_mock_sam,
        )
        np.testing.assert_array_equal(res_g["alpha_final"], af_g_exp)
        np.testing.assert_array_equal(res_g["alpha_prop"], ap_g_exp)

        # 4) hybrid_h == bit-exact M0-01H
        kept_h, _, _, _ = filter_sam_objects_hybrid_h(
            prompts=prompts_g,
            chosen_logits=[fake_logits.copy() for _ in prompts_g],
            obj_reports=[{"area_constraint_satisfied": True} for _ in prompts_g],
            wh=wh,
            ww=ww,
            solid_fallback_pad_px=HYBRID_H_SOLID_FALLBACK_PAD,
        )
        h_bin_exp, _ = compose_hybrid_h_prop_binary_work(
            sam_union_bin=np.logical_or.reduce(kept_h),
            prop_e_bin=prop_e_bin_w,
            person_bin=person_bin_w,
            is_bg=work["is_bg"],
            is_shadow=work["is_shadow"],
            flat_floor=work["flat_floor"],
            tex=work["tex"],
            sat_wb=work["sat_wb"],
            luma_ratio=work["luma_ratio"],
            solid_bboxes_xyxy=solid_boxes_g,
            sam_object_masks=kept_h,
        )
        af_h_exp, ap_h_exp = compose_hybrid_prop_alpha(h_bin_exp, img, alpha_person)
        res_h = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_HYBRID_H,
            sam_runner=_mock_sam,
        )
        np.testing.assert_array_equal(res_h["alpha_final"], af_h_exp)
        np.testing.assert_array_equal(res_h["alpha_prop"], ap_h_exp)

        # 5) hybrid_i chạy đầy đủ, có e_h_i, edge_bg_work và sy1_over_wh
        res_i = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_HYBRID_I,
            sam_runner=_mock_sam,
        )
        self.assertEqual(res_i["prop_mask_source"], PROP_MASK_SOURCE_HYBRID_I)
        self.assertIsNotNone(res_i["e_h_i"])
        self.assertIsNotNone(res_i["edge_bg_work"])
        self.assertGreater(float((res_i["alpha_prop"][160:215, 119:122] > 0.5).mean()), 0.85)
        for pr in res_i["sam_info"]["prompts"]:
            self.assertIn("sy1_over_wh", pr)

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
