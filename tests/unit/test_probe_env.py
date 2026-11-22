"""Unit test cho tools/probe_env.py và tools/probe_fixtures.py (S00-01)."""

from __future__ import annotations

import ast
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import probe_env
import probe_fixtures


class TestProbeImagesAndOffline(unittest.TestCase):
    """Kiểm tra đọc ảnh > 8-bit không dùng Pillow, chốt socket, và static gate INV-11."""

    def test_png16_and_tiff16_preserve_values_above_255(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            icc_bytes = probe_fixtures.load_system_icc_bytes()
            png_path, png_ref = probe_fixtures.generate_png16(
                tmp_dir / "test16.png", icc_bytes=icc_bytes
            )
            tiff_pair = probe_fixtures.generate_tiff16_pair(tmp_dir, icc_bytes=icc_bytes)

            with mock.patch("PIL.Image.open", side_effect=AssertionError("Cấm gọi Pillow!")):
                png_arr, png_meta = probe_env.read_probe_image(png_path)
                self.assertEqual(png_arr.dtype, np.uint16)
                self.assertGreater(int(png_arr.max()), 255)
                self.assertTrue(np.array_equal(png_arr, png_ref))
                self.assertTrue(png_meta["has_iccp"])

                for kind in ("interleaved", "planar"):
                    t_path, t_ref = tiff_pair[kind]
                    t_arr, t_meta = probe_env.read_probe_image(t_path)
                    self.assertEqual(t_arr.dtype, np.uint16)
                    self.assertEqual(t_arr.shape, t_ref.shape)
                    self.assertGreater(int(t_arr.max()), 255)
                    self.assertTrue(np.array_equal(t_arr, t_ref))
                    self.assertTrue(t_meta["has_icc"])
                    # Deflate + predictor 2, không LZW (ARCHITECTURE.md 1.1, không cần imagecodecs)
                    import tifffile

                    with tifffile.TiffFile(t_path) as tf:
                        page = tf.pages[0]
                        self.assertEqual(page.compression, tifffile.COMPRESSION.ADOBE_DEFLATE)
                        self.assertEqual(page.predictor, tifffile.PREDICTOR.HORIZONTAL)

    def test_heic_10bit_and_8_orientations_without_pillow_open(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            heic10_res = probe_fixtures.generate_heic10(tmp_dir / "test10.heic")
            ori_map = probe_fixtures.generate_heic_orientations(tmp_dir / "ori")

            with mock.patch("PIL.Image.open", side_effect=AssertionError("Cấm gọi Pillow!")):
                if heic10_res is not None:
                    h10_path, _ = heic10_res
                    h10_arr, h10_meta = probe_env.read_probe_image(h10_path)
                    self.assertEqual(h10_arr.dtype, np.uint16)
                    self.assertEqual(h10_meta["bit_depth"], 10)
                    self.assertGreater(int(h10_arr.max()), 255)
                    self.assertIsInstance(h10_meta["nclx_profile"], dict)

                for ori, (path, expected) in ori_map.items():
                    arr, meta = probe_env.read_probe_image(path)
                    self.assertEqual(arr.shape, expected.shape, f"Sai kích thước ở hướng {ori}")
                    self.assertEqual(meta["exif_orientation"], ori)
                    mean_diff = float(np.abs(arr.astype(np.float32) - expected.astype(np.float32)).mean())
                    self.assertLess(mean_diff, 5.0, f"Xoay sai ở hướng {ori}")

    def test_socket_blocker_blocks_real_connections(self) -> None:
        env = probe_env.configure_offline_env()
        self.assertEqual(env["HF_HUB_OFFLINE"], "1")
        self.assertEqual(env["TRANSFORMERS_OFFLINE"], "1")
        self.assertEqual(env["HF_DATASETS_OFFLINE"], "1")

        with probe_env.socket_blocker():
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                with self.assertRaises(RuntimeError):
                    sock.connect(("127.0.0.1", 1))
                with self.assertRaises(RuntimeError):
                    sock.connect_ex(("127.0.0.1", 1))
            finally:
                sock.close()
            with self.assertRaises(RuntimeError):
                socket.create_connection(("127.0.0.1", 1))

    def test_static_gate_no_forbidden_calls_or_banned_imports(self) -> None:
        forbidden_names = (
            "disk_" + "usage",
            "stat" + "vfs",
            "disk" + "util",
            "get_storage_" + "usage",
        )
        forbidden_bins = ("d" + "f", "d" + "u", "disk" + "util")
        banned_pkgs = ("diffusers", "accelerate", "rawpy", "psd_tools", "pytoshop")

        for py_path in sorted(TOOLS_DIR.glob("*.py")):
            src = py_path.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(py_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertNotIn(top, banned_pkgs, f"Import cấm trong {py_path.name}: {top}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    self.assertNotIn(top, banned_pkgs, f"Import cấm trong {py_path.name}: {top}")
                elif isinstance(node, ast.Attribute):
                    self.assertNotIn(
                        node.attr, forbidden_names, f"Thuộc tính cấm trong {py_path.name}"
                    )
                elif isinstance(node, ast.Name):
                    self.assertNotIn(node.id, forbidden_names, f"Tên cấm trong {py_path.name}")
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    for term in forbidden_names:
                        self.assertNotIn(term, node.value, f"Chuỗi cấm trong {py_path.name}")
                    if node.value.strip() in forbidden_bins:
                        self.fail(f"Lệnh shell cấm trong {py_path.name}: {node.value!r}")

    def test_cmm_liblcms2_matrix_and_lut_precision(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = probe_env.check_cmm(Path(tmp))
            self.assertEqual(res["status"], "PASS")
            self.assertTrue(res["liblcms2"]["within_1_lsb_all"])
            self.assertLessEqual(res["liblcms2"]["matrix"]["max_err_u16_lsb"], 1.0)
            self.assertLessEqual(res["liblcms2"]["matrix"]["max_err_flt_lsb"], 1.0)
            self.assertLessEqual(res["liblcms2"]["lut"]["max_err_u16_lsb"], 1.0)
            self.assertLessEqual(res["liblcms2"]["lut"]["max_err_flt_lsb"], 1.0)


if __name__ == "__main__":
    unittest.main()
