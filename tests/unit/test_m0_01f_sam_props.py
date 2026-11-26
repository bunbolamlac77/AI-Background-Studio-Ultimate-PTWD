"""Unit tests cho M0-01F (mask đạo cụ SAM 2.1 Small: gợi ý tự động, chọn IoU, offline worker, so bit M0-01E)."""

from __future__ import annotations

import ast
import json
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from poc_common import (
    PROP_MASK_SOURCE_HEURISTIC,
    PROP_MASK_SOURCE_SAM,
    compute_m0_01e_work_maps,
    estimate_person_and_props_mask,
)
from poc_sam_props import (
     _run_worker,
    build_sam_auto_prompts,
    compose_sam_prop_alpha,
    compute_e_vs_f_prop_metrics,
    resolve_prop_mask_with_source,
    select_sam_candidate_mask,
)


def _make_studio_scene(h: int = 400, w: int = 320, include_prop: bool = True) -> tuple[np.ndarray, np.ndarray]:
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
    alpha_person[70:360, 150:230] = 1.0
    img[alpha_person > 0.5] = np.array([0.80, 0.50, 0.54], dtype=np.float32)

    if include_prop:
        # Đôn gỗ có vân bên trái chạm người + bóng xám sàn bên dưới
        checker = (((xx // 2) + (yy // 2)) % 2).astype(np.float32)
        stool = np.zeros((h, w), dtype=bool)
        stool[180:340, 70:150] = True
        img[stool, 0] = 0.28 + 0.12 * checker[stool]
        img[stool, 1] = 0.17 + 0.08 * checker[stool]
        img[stool, 2] = 0.10 + 0.05 * checker[stool]

        floor_shadow = np.zeros((h, w), dtype=bool)
        floor_shadow[340:380, 55:165] = True
        img[floor_shadow] = bg[floor_shadow] * 0.42

    return img, alpha_person


class TestM001FSamProps(unittest.TestCase):
    def test_auto_prompt_generation_bbox_pos_and_neg_points(self) -> None:
        wh, ww = 400, 300
        alpha_person = np.zeros((wh, ww), dtype=np.float32)
        alpha_person[60:350, 180:250] = 1.0

        # Thành phần đạo cụ hình chữ nhật: x in [50..149] (bw=100), y in [100..299] (bh=200)
        alpha_prop = np.zeros((wh, ww), dtype=np.float32)
        alpha_prop[100:300, 50:150] = 1.0

        # Phông hai bên/trên + vùng sàn/bóng ngay bên dưới thành phần (y=300..399)
        floor_or_bg = np.zeros((wh, ww), dtype=bool)
        floor_or_bg[300:400, :] = True
        floor_or_bg[:100, :180] = True
        floor_or_bg[100:300, :50] = True
        floor_or_bg[100:300, 150:180] = True

        prompts = build_sam_auto_prompts(
            alpha_prop_work=alpha_prop,
            alpha_person_work=alpha_person,
            floor_or_bg_mask=floor_or_bg,
        )
        self.assertEqual(len(prompts), 1)
        p0 = prompts[0]

        # Bbox gốc [50, 100, 149, 299], bw=100 -> pad_x=2, bh=200 -> pad_y=4 -> [48, 96, 151, 303]
        self.assertEqual(p0["bbox_xyxy"], [48, 96, 151, 303])

        pos_pts = p0["positive_points_xy"]
        neg_pts = p0["negative_points_xy"]
        self.assertGreaterEqual(len(pos_pts), 1)
        self.assertLessEqual(len(pos_pts), 3)
        self.assertGreaterEqual(len(neg_pts), 1)
        self.assertLessEqual(len(neg_pts), 8)

        # Mọi điểm dương nằm đúng trong thành phần và cách nhau >= 5% cạnh dài bbox (0.05 * 200 = 10 px)
        comp_bin = (alpha_prop > 0.5) & (~(alpha_person > 0.5))
        for px, py in pos_pts:
            ix, iy = round(px), round(py)
            self.assertTrue(bool(comp_bin[iy, ix]), f"Điểm dương ({px}, {py}) nằm ngoài thành phần")
        for i in range(len(pos_pts)):
            for j in range(i + 1, len(pos_pts)):
                dist = float(np.hypot(pos_pts[i][0] - pos_pts[j][0], pos_pts[i][1] - pos_pts[j][1]))
                self.assertGreaterEqual(dist, 0.05 * 200.0 - 1e-5)

        # Mọi điểm âm nằm trong khung nới 2% và thuộc vùng sàn/phông, có ít nhất 1 điểm sát đáy khung (sàn dưới chân vật)
        bx0, by0, bx1, by1 = p0["bbox_xyxy"]
        has_bottom_floor_neg = False
        for nx, ny in neg_pts:
            ix, iy = round(nx), round(ny)
            self.assertGreaterEqual(ix, bx0)
            self.assertLessEqual(ix, bx1)
            self.assertGreaterEqual(iy, by0)
            self.assertLessEqual(iy, by1)
            self.assertTrue(bool(floor_or_bg[iy, ix]), f"Điểm âm ({nx}, {ny}) không thuộc sàn/phông")
            self.assertFalse(bool(comp_bin[iy, ix]))
            if iy >= 300:
                has_bottom_floor_neg = True
        self.assertTrue(has_bottom_floor_neg, "Phải có điểm âm ưu tiên vùng sàn sát đáy khung")

    def test_no_prop_components_skips_sam_and_returns_zero_prop_mask(self) -> None:
        img, alpha_person = _make_studio_scene(include_prop=False)
        sam_runner = mock.MagicMock(side_effect=AssertionError("Không được gọi SAM khi không có đạo cụ"))

        res = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_SAM,
            sam_runner=sam_runner,
        )
        sam_runner.assert_not_called()
        np.testing.assert_allclose(res["alpha_prop"], 0.0, atol=1e-7)
        np.testing.assert_array_equal(res["alpha_final"], alpha_person)
        self.assertTrue(bool(res["sam_info"]["skipped"]))
        self.assertEqual(res["sam_info"]["num_objects"], 0)

    def test_select_sam_candidate_mask_area_window_and_fallback_warning(self) -> None:
        h, w = 100, 100
        comp_area = 1000
        logits = np.full((3, h, w), -5.0, dtype=np.float32)
        # Mask 0: diện tích 2500 (2.5x > 1.5x) nhưng IoU cao nhất (0.96) -> phải bị loại khi có mask hợp lệ
        logits[0, 10:60, 10:60] = 4.0
        # Mask 1: diện tích 900 (0.9x thuộc [0.5, 1.5]), IoU = 0.82
        logits[1, 10:40, 10:40] = 4.0
        # Mask 2: diện tích 1200 (1.2x thuộc [0.5, 1.5]), IoU = 0.89 -> phải được chọn
        logits[2, 10:40, 10:50] = 4.0
        ious = np.array([0.96, 0.82, 0.89], dtype=np.float32)

        sel_ok = select_sam_candidate_mask(logits, ious, component_area_px=comp_area)
        self.assertEqual(sel_ok["chosen_index"], 2)
        self.assertAlmostEqual(float(sel_ok["chosen_iou"]), 0.89, places=5)
        self.assertTrue(bool(sel_ok["area_constraint_satisfied"]))
        self.assertIsNone(sel_ok["warning"])

        # Nhánh cảnh báo: không mặt nạ nào nằm trong [0.5, 1.5] * comp_area -> chọn IoU cao nhất + ghi cảnh báo
        logits_bad = np.full((3, h, w), -5.0, dtype=np.float32)
        logits_bad[0, 0:10, 0:20] = 4.0  # 200 px (0.2x), IoU 0.75
        logits_bad[1, 0:50, 0:50] = 4.0  # 2500 px (2.5x), IoU 0.93 -> cao nhất
        logits_bad[2, 0:10, 0:30] = 4.0  # 300 px (0.3x), IoU 0.81
        ious_bad = np.array([0.75, 0.93, 0.81], dtype=np.float32)

        sel_warn = select_sam_candidate_mask(logits_bad, ious_bad, component_area_px=comp_area)
        self.assertEqual(sel_warn["chosen_index"], 1)
        self.assertAlmostEqual(float(sel_warn["chosen_iou"]), 0.93, places=5)
        self.assertFalse(bool(sel_warn["area_constraint_satisfied"]))
        self.assertIsInstance(sel_warn["warning"], str)
        self.assertGreater(len(str(sel_warn["warning"])), 10)

    def test_heuristic_source_is_bit_exact_with_m0_01e(self) -> None:
        img, alpha_person = _make_studio_scene(include_prop=True)
        af_e, ap_e, sm_e, info_e = estimate_person_and_props_mask(img, alpha_person)

        res_h = resolve_prop_mask_with_source(
            rgb_srgb=img,
            alpha_person=alpha_person,
            prop_mask_source=PROP_MASK_SOURCE_HEURISTIC,
        )
        np.testing.assert_array_equal(res_h["alpha_final"], af_e)
        np.testing.assert_array_equal(res_h["alpha_prop"], ap_e)
        np.testing.assert_array_equal(res_h["shadow_map"], sm_e)
        self.assertEqual(res_h["prop_info"], info_e)

    def test_compose_sam_alpha_and_e_vs_f_metrics(self) -> None:
        img, alpha_person = _make_studio_scene(include_prop=True)
        work = compute_m0_01e_work_maps(img, alpha_person)
        wh, ww = work["small_rgb"].shape[:2]

        # Giả lập logits SAM sạch đúng vùng đôn gỗ [180:340, 70:150], không tràn xuống bóng sàn
        sam_logits = np.full((wh, ww), -6.0, dtype=np.float32)
        sam_logits[180:340, 70:150] = 6.0

        af_sam, aprop_sam = compose_sam_prop_alpha([sam_logits], img, alpha_person)
        self.assertEqual(af_sam.shape, alpha_person.shape)
        self.assertEqual(aprop_sam.shape, alpha_person.shape)
        self.assertGreater(float((aprop_sam[190:330, 80:140] > 0.5).mean()), 0.98)
        self.assertLess(float((aprop_sam[348:378, 70:145] > 0.5).mean()), 0.01)

        metrics = compute_e_vs_f_prop_metrics(work, aprop_sam)
        self.assertGreater(metrics["prop_area_pct_f"], 1.0)
        self.assertLessEqual(metrics["detail_loss_pct"], 1.0)
        self.assertEqual(metrics["num_components_f"], 1)

    def test_worker_enables_offline_env_and_socket_blocker_during_model_load(self) -> None:
        observed: dict[str, object] = {}

        class _FakeProcessor:
            @classmethod
            def from_pretrained(cls, model_dir: str, local_files_only: bool = False) -> _FakeProcessor:
                observed["proc_local_only"] = local_files_only
                observed["hf_offline"] = os.environ.get("HF_HUB_OFFLINE")
                observed["tf_offline"] = os.environ.get("TRANSFORMERS_OFFLINE")
                # Kiểm tra socket_blocker thật sự chặn kết nối ra ngoài ngay lúc nạp model
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                try:
                    try:
                        sock.connect(("8.8.8.8", 443))
                        observed["socket_blocked"] = False
                    except RuntimeError:
                        observed["socket_blocked"] = True
                finally:
                    sock.close()
                return cls()

            def __call__(self, **kwargs: object) -> dict[str, object]:
                import torch

                return {
                    "pixel_values": torch.zeros((1, 3, 64, 64), dtype=torch.float32),
                    "input_points": torch.zeros((1, 1, 2, 2), dtype=torch.float32),
                    "input_labels": torch.tensor([[[1, 0]]], dtype=torch.int64),
                    "input_boxes": torch.tensor([[[10.0, 10.0, 50.0, 50.0]]], dtype=torch.float32),
                    "original_sizes": torch.tensor([[64, 64]], dtype=torch.int64),
                    "reshaped_input_sizes": torch.tensor([[64, 64]], dtype=torch.int64),
                }

            def post_process_masks(
                self, masks: object, original_sizes: object, binarize: bool = False
            ) -> list[object]:
                import torch

                out = torch.full((1, 3, 64, 64), -4.0, dtype=torch.float32)
                out[0, 1, 12:48, 12:48] = 4.0
                return [out]

        class _FakeSam2Model:
            @classmethod
            def from_pretrained(cls, model_dir: str, local_files_only: bool = False) -> _FakeSam2Model:
                observed["model_local_only"] = local_files_only
                return cls()

            def to(self, *args: object, **kwargs: object) -> _FakeSam2Model:
                return self

            def eval(self) -> _FakeSam2Model:
                return self

            def __call__(self, **kwargs: object) -> object:
                import torch

                return SimpleNamespace(
                    pred_masks=torch.zeros((1, 1, 3, 16, 16), dtype=torch.float32),
                    iou_scores=torch.tensor([[[0.50, 0.92, 0.61]]], dtype=torch.float32),
                )

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            fake_model_dir = tmp / "fake_sam2"
            fake_model_dir.mkdir()
            (fake_model_dir / "model.safetensors").write_bytes(b"fake")

            in_npy = tmp / "rgb_work.npy"
            out_npy = tmp / "logits_out.npy"
            req_path = tmp / "req.json"
            res_path = tmp / "res.json"
            np.save(str(in_npy), np.full((64, 64, 3), 200, dtype=np.uint8))

            req = {
                "input_npy": str(in_npy),
                "output_npy": str(out_npy),
                "model_dir": str(fake_model_dir),
                "hf_cache_dir": str(tmp / "hf_cache"),
                "skip_size_check": True,
                "prompts": [
                    {
                        "object_index": 0,
                        "component_area_px": 1200,
                        "bbox_xyxy": [10, 10, 50, 50],
                        "positive_points_xy": [[30.0, 30.0]],
                        "negative_points_xy": [[12.0, 49.0]],
                    }
                ],
            }
            req_path.write_text(json.dumps(req), encoding="utf-8")

            with (
                mock.patch("transformers.Sam2Processor", _FakeProcessor),
                mock.patch("transformers.Sam2Model", _FakeSam2Model),
            ):
                rc = _run_worker(req_path, res_path)

            self.assertEqual(rc, 0)
            self.assertEqual(observed.get("hf_offline"), "1")
            self.assertEqual(observed.get("tf_offline"), "1")
            self.assertTrue(bool(observed.get("proc_local_only")))
            self.assertTrue(bool(observed.get("model_local_only")))
            self.assertTrue(bool(observed.get("socket_blocked")))
            res = json.loads(res_path.read_text(encoding="utf-8"))
            self.assertEqual(res["status"], "OK")
            self.assertTrue(out_npy.is_file())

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
