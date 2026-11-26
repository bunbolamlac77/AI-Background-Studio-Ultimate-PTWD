"""Unit tests cho M0-01G (tách đặc/mảnh, điểm âm tránh đạo cụ lân cận, ghép lai S∪D\\P không lấp lỗ, bit-exact E/F)."""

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
    PROP_MASK_SOURCE_SAM,
    compute_m0_01e_work_maps,
    estimate_person_and_props_mask,
)
from poc_sam_props import (
    build_hybrid_sam_prompts,
    build_sam_auto_prompts,
    compose_hybrid_prop_binary_work,
    compose_sam_prop_alpha,
    resolve_prop_mask_with_source,
    split_prop_solid_and_thin_parts,
)


def _make_synthetic_studio_with_prop_and_stem(
    h: int = 420,
    w: int = 340,
) -> tuple[np.ndarray, np.ndarray]:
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
    alpha_person[80:370, 175:255] = 1.0
    img[alpha_person > 0.5] = np.array([0.80, 0.50, 0.54], dtype=np.float32)

    checker = (((xx // 2) + (yy // 2)) % 2).astype(np.float32)
    # Khối đôn đặc bên trái chạm người
    stool = np.zeros((h, w), dtype=bool)
    stool[210:355, 75:175] = True
    img[stool, 0] = 0.28 + 0.12 * checker[stool]
    img[stool, 1] = 0.17 + 0.08 * checker[stool]
    img[stool, 2] = 0.10 + 0.05 * checker[stool]

    # Cành/hoa mảnh rộng 5 px cắm phía trên khối đôn (dài 60 px -> diện tích 300 px >= 150 px)
    stem = np.zeros((h, w), dtype=bool)
    stem[145:210, 118:123] = True
    img[stem, 0] = 0.20 + 0.15 * checker[stem]
    img[stem, 1] = 0.52 + 0.18 * checker[stem]
    img[stem, 2] = 0.22 + 0.10 * checker[stem]

    return img, alpha_person


class TestM001GHybridProps(unittest.TestCase):
    def test_split_solid_and_thin_parts_and_min_area_filter(self) -> None:
        wh, ww = 360, 280
        comp = np.zeros((wh, ww), dtype=bool)
        # Hình chữ nhật đặc 60x100 = 6000 px
        comp[180:280, 80:140] = True
        # Nét mảnh 3 px dính phía trên, dài 70 px -> 210 px >= max(150, 0.01 * 6240 = 62.4)
        comp[110:180, 108:111] = True
        # Mảnh thừa rất nhỏ 3x10 = 30 px dính bên cạnh (< 150 px) -> không được sinh gợi ý SAM
        comp[220:223, 140:150] = True

        parts = split_prop_solid_and_thin_parts(comp, solid_open_px=15)
        solid_parts = [p for p in parts if p["part_type"] == "solid"]
        thin_parts = [p for p in parts if p["part_type"] == "thin"]

        self.assertEqual(len(solid_parts), 1)
        self.assertEqual(len(thin_parts), 1)
        self.assertGreater(solid_parts[0]["area_px"], 5000)
        self.assertGreaterEqual(thin_parts[0]["area_px"], 150)
        self.assertLess(thin_parts[0]["area_px"], 300)
        # Mảnh nhỏ 30 px ở x=140..149 không xuất hiện trong bất kỳ đối tượng gợi ý nào
        for p in parts:
            self.assertFalse(bool(p["mask"][221, 146]))

    def test_negative_points_never_land_inside_any_m0_01e_prop_component(self) -> None:
        wh, ww = 320, 300
        alpha_person = np.zeros((wh, ww), dtype=np.float32)
        alpha_prop = np.zeros((wh, ww), dtype=np.float32)
        # Khối đặc bên dưới + cụm mảnh sát ngay bên trên (nằm lọt trong bbox nới 2% của nhau)
        alpha_prop[150:270, 80:180] = 1.0
        alpha_prop[90:150, 125:130] = 1.0
        # Một đạo cụ E thứ hai nằm sát cạnh phải (x=181..210) chồng vào khung nới 2% của khối đầu
        alpha_prop[160:260, 181:215] = 1.0

        # Giả lập trường hợp xấu: floor_or_bg_mask bật True khắp nơi (kể cả đè lên vật kề bên)
        floor_or_bg = np.ones((wh, ww), dtype=bool)

        prompts, counts = build_hybrid_sam_prompts(
            alpha_prop_work=alpha_prop,
            alpha_person_work=alpha_person,
            floor_or_bg_mask=floor_or_bg,
            solid_open_px=15,
        )
        self.assertGreaterEqual(counts["num_solid_objects"], 2)
        self.assertEqual(counts["num_thin_objects"], 1)

        all_props_e = alpha_prop > 0.5
        for p in prompts:
            self.assertIn(p["part_type"], ("solid", "thin"))
            for nx, ny in p["negative_points_xy"]:
                ix, iy = round(nx), round(ny)
                self.assertFalse(
                    bool(all_props_e[iy, ix]),
                    f"Điểm âm ({nx}, {ny}) của obj#{p['object_index']} rơi vào thành phần đạo cụ E",
                )

    def test_hybrid_binary_composition_adds_near_detail_drops_far_floor_and_flat_bg_without_hole_fill(
        self,
    ) -> None:
        wh, ww = 300, 260
        person_bin = np.zeros((wh, ww), dtype=bool)

        # Mặt nạ SAM S: khung đôn rỗng [100:250, 60:160] có lỗ kín lớn ở giữa [140:210, 85:135]
        sam_union = np.zeros((wh, ww), dtype=bool)
        sam_union[100:250, 60:160] = True
        sam_union[140:210, 85:135] = False  # Lỗ kín trong S (khe chân đôn)
        # Thêm một mảng phông trắng phẳng P bị SAM nuốt nhầm ngay trên đợt đôn [210:222, 85:135]
        sam_union[210:222, 85:135] = True

        # Đạo cụ E chứa:
        # (1) Cành hoa mảnh có vân tex >= 9 dính/sát phía trên S (y=55..100, x=105..113) -> PHẢI ĐƯỢC THÊM
        # (2) Mảnh nhiễu có vân tex >= 9 nằm xa S (> 12 px, không nối S) tại (y=30..50, x=200..220) -> BỊ LOẠI
        # (3) Mảnh sàn có vân tex >= 9 nằm sát chân S nhưng trong dải chân chạm sàn 45 px cuối (y=230..249, x=160..172) -> KHÔNG ĐƯỢC THÊM
        prop_e_bin = sam_union.copy()
        prop_e_bin[210:222, 85:135] = False
        prop_e_bin[55:100, 105:113] = True  # (1) cành nối vào S (vươn xa > 12 px nhưng liên thông chạm S)
        prop_e_bin[90:98, 164:170] = True  # (1b) nụ nhỏ cách S 4 px (<= 12 px), ngoài dải sàn -> ĐƯỢC THÊM
        prop_e_bin[30:50, 200:220] = True  # (2) xa S, không chạm S -> BỊ LOẠI
        prop_e_bin[230:249, 160:172] = True  # (3) trong dải 45 px đáy (205..249) -> KHÔNG ĐƯỢC THÊM

        tex = np.full((wh, ww), 2.0, dtype=np.float32)
        sat_wb = np.full((wh, ww), 0.02, dtype=np.float32)
        luma_ratio = np.full((wh, ww), 0.35, dtype=np.float32)

        # Đánh dấu vân cao cho (1), (1b), (2), (3) và cho thân đôn
        tex[sam_union] = 14.0
        tex[55:100, 105:113] = 16.0
        tex[90:98, 164:170] = 15.0
        tex[30:50, 200:220] = 18.0
        tex[230:249, 160:172] = 15.0

        # Vùng phông phẳng sáng P lọt trong S tại [210:222, 85:135] + lỗ kín [140:210, 85:135]
        luma_ratio[140:222, 85:135] = 0.92
        sat_wb[140:222, 85:135] = 0.01
        tex[140:222, 85:135] = 1.2

        solid_bboxes = [(60, 100, 159, 249)]  # Chạm sàn tại y1 = 249 -> dải sàn 45 px là y in [205..249]
        g_bin, comp_meta = compose_hybrid_prop_binary_work(
            sam_union_bin=sam_union,
            prop_e_bin=prop_e_bin,
            person_bin=person_bin,
            tex=tex,
            sat_wb=sat_wb,
            luma_ratio=luma_ratio,
            solid_bboxes_xyxy=solid_bboxes,
            global_prop_y_max=249,
        )

        # (1) Cành nối chạm S (kể cả phần ngọn y=60..75 cách S > 25 px) và (1b) nụ cách S 4 px được giữ
        self.assertGreater(float(g_bin[60:98, 106:112].mean()), 0.95)
        self.assertGreater(float(g_bin[91:97, 165:169].mean()), 0.90)
        # (2) Mảnh có vân xa S không nối S bị loại hoàn toàn
        self.assertEqual(int(g_bin[30:50, 200:220].sum()), 0)
        # (3) Mảnh có vân trong dải chân chạm sàn 45 px không được thêm
        self.assertEqual(int(g_bin[230:249, 161:172].sum()), 0)
        # (4) Vùng phông phẳng sáng P [210:222, 85:135] bị xoá sạch khỏi S
        self.assertEqual(int(g_bin[212:220, 88:132].sum()), 0)
        # (5) KHÔNG lấp lỗ: lỗ kín [140:210, 85:135] bên trong khung đôn S vẫn hoàn toàn trống
        self.assertEqual(int(g_bin[145:205, 90:130].sum()), 0)
        self.assertGreater(comp_meta["added_detail_px"], 200)
        self.assertGreater(comp_meta["removed_flat_bg_px"], 400)

    def test_heuristic_and_sam_modes_remain_bit_exact_with_m0_01e_and_m0_01f(self) -> None:
        img, alpha_person = _make_synthetic_studio_with_prop_and_stem()

        # 1) heuristic == bit-exact M0-01E
        af_e, ap_e, sm_e, info_e = estimate_person_and_props_mask(img, alpha_person)
        res_heur = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_HEURISTIC,
        )
        np.testing.assert_array_equal(res_heur["alpha_final"], af_e)
        np.testing.assert_array_equal(res_heur["alpha_prop"], ap_e)
        np.testing.assert_array_equal(res_heur["shadow_map"], sm_e)
        self.assertEqual(res_heur["prop_info"], info_e)

        # 2) sam == bit-exact M0-01F (với mock SAM trả đúng logits như M0-01F)
        work = compute_m0_01e_work_maps(img, alpha_person)
        prompts_f = build_sam_auto_prompts(
            alpha_prop_work=work["alpha_prop_work"],
            alpha_person_work=work["a_person_work"],
            floor_or_bg_mask=work["floor_or_bg_mask"],
        )
        wh, ww = work["small_rgb"].shape[:2]
        fake_logits = np.full((wh, ww), -5.0, dtype=np.float32)
        fake_logits[210:355, 75:175] = 5.0
        af_f_expected, ap_f_expected = compose_sam_prop_alpha(
            [fake_logits for _ in prompts_f], img, alpha_person
        )

        def _mock_sam_runner(
            rgb_u8: np.ndarray, prompts: list[dict[str, object]], model_dir: Path
        ) -> tuple[list[np.ndarray], dict[str, object]]:
            # Chế độ sam phải nhận đúng danh sách gợi ý của M0-01F (không tách đặc/mảnh)
            self.assertEqual(len(prompts), len(prompts_f))
            for p_got, p_exp in zip(prompts, prompts_f, strict=True):
                self.assertEqual(p_got["bbox_xyxy"], p_exp["bbox_xyxy"])
            return [fake_logits.copy() for _ in prompts], {
                "status": "OK",
                "device": "mps",
                "dtype": "fp32",
                "load_s": 0.1,
                "infer_s": 0.2,
                "objects": [{"chosen_index": 0, "chosen_iou": 0.9, "warning": None} for _ in prompts],
                "warnings": [],
            }

        res_sam = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_SAM,
            sam_runner=_mock_sam_runner,
        )
        np.testing.assert_array_equal(res_sam["alpha_final"], af_f_expected)
        np.testing.assert_array_equal(res_sam["alpha_prop"], ap_f_expected)

        # 3) hybrid với cùng mock SAM (khối đặc [210:355, 75:175]) phải giữ được cả cành mảnh [145:210, 118:123]
        def _mock_hybrid_runner(
            rgb_u8: np.ndarray, prompts: list[dict[str, object]], model_dir: Path
        ) -> tuple[list[np.ndarray], dict[str, object]]:
            self.assertGreaterEqual(len(prompts), 2)
            out_l: list[np.ndarray] = []
            for _ in prompts:
                # Giả lập SAM vẫn bỏ sót cành mảnh -> bước ghép lai D vẫn phải cứu lại cành mảnh!
                out_l.append(fake_logits.copy())
            return out_l, {
                "status": "OK",
                "device": "mps",
                "dtype": "fp32",
                "load_s": 0.1,
                "infer_s": 0.2,
                "objects": [{"chosen_index": 0, "chosen_iou": 0.9, "warning": None} for _ in prompts],
                "warnings": [],
            }

        res_hyb = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_HYBRID,
            sam_runner=_mock_hybrid_runner,
        )
        self.assertGreater(float((res_hyb["alpha_prop"][155:205, 119:122] > 0.5).mean()), 0.85)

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
