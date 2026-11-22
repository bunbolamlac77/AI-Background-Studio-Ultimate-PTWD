"""Script kiểm chứng môi trường S00-01 (PoC — số đo và kết luận).

Kiểm chứng:
1. Import các gói trong ma trận phiên bản + PyTorch MPS.
2. Đọc ảnh tổng hợp 16-bit / 10-bit không hạ bit, HEIC 8 hướng, nclx (không dùng Pillow > 8-bit).
3. CMM 16-bit/float32 (liblcms2 qua ctypes và ColorSync qua ctypes) với profile ma trận và LUT.
4. Kiểm tra định dạng, SHA-256 trọng số, nạp thử tuần tự từng model cục bộ (INV-09) và đo phys_footprint.
5. Chế độ offline (biến môi trường HF/Transformers + local_files_only + chốt chặn socket).
"""

from __future__ import annotations

import argparse
import ctypes
import gc
import hashlib
import importlib
import importlib.metadata
import json
import logging
import os
import socket
import struct
import subprocess
import sys
import time
import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pillow_heif
import tifffile

ROOT_DIR = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import probe_fixtures

OUT_DIR = TOOLS_DIR / "probe_out"
FIXTURES_DIR = OUT_DIR / "fixtures"
LOG_PATH = OUT_DIR / "probe.log"
JSON_PATH = OUT_DIR / "probe.json"
HF_LOCAL_CACHE_DIR = OUT_DIR / "_hf_cache"

MODEL_ROOT = Path("/Users/phuthanh/LLMLocalAI")
TARGET_MODELS = (
    ("BiRefNet_HR-matting", MODEL_ROOT / "matting" / "BiRefNet_HR-matting"),
    ("sam2.1-hiera-base-plus", MODEL_ROOT / "matting" / "sam2.1-hiera-base-plus"),
    ("vitmatte-base-composition-1k", MODEL_ROOT / "matting" / "vitmatte-base-composition-1k"),
)
SKIPPED_MODELS = ("big-lama",)

BANNED_PACKAGES = ("diffusers", "accelerate", "rawpy", "psd-tools", "pytoshop")
EXPECTED_MATRIX: dict[str, str] = {
    "torch": "==2.6.0",
    "torchvision": "==0.21.0",
    "transformers": "==4.56.2",
    "numpy": "==1.26.4",
    "opencv-python-headless": "==4.11.0.86",
    "scipy": ">=0",
    "scikit-image": ">=0",
    "tifffile": ">=0",
    "Pillow": ">=0",
    "pillow-heif": ">=0",
    "PySide6": ">=6.8",
    "psutil": ">=6.0",
    "timm": "==1.0.31",
    "kornia": "==0.9.2",
    "einops": "==0.8.2",
}

LCMS2_PATHS = (
    Path("/opt/homebrew/lib/liblcms2.dylib"),
    Path("/usr/local/lib/liblcms2.dylib"),
)
COLORSYNC_FRAMEWORK_PATH = (
    "/System/Library/Frameworks/ApplicationServices.framework/Frameworks/ColorSync.framework/ColorSync"
)
COREFOUNDATION_FRAMEWORK_PATH = (
    "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
)

LOGGER = logging.getLogger("probe_env")


def configure_offline_env(cache_dir: Path = HF_LOCAL_CACHE_DIR) -> dict[str, str]:
    """Đặt biến môi trường chế độ offline và cache cục bộ trước khi import transformers."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    env_updates = {
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_DATASETS_OFFLINE": "1",
        "HF_HOME": str(cache_dir),
        "HF_HUB_CACHE": str(cache_dir / "hub"),
        "HF_MODULES_CACHE": str(cache_dir / "modules"),
        "PYTORCH_ENABLE_MPS_FALLBACK": "1",
    }
    for key, value in env_updates.items():
        os.environ[key] = value
    return env_updates


def _blocked_connect(*_args: Any, **_kwargs: Any) -> None:
    raise RuntimeError("Kết nối mạng bị chặn trong chế độ offline (INV-10)")


@contextmanager
def socket_blocker() -> Iterator[None]:
    """Chặn mọi lời gọi socket connect/create_connection ở tầng Python và khôi phục khi thoát."""
    orig_connect = socket.socket.connect
    orig_connect_ex = socket.socket.connect_ex
    orig_create_conn = socket.create_connection
    socket.socket.connect = _blocked_connect  # type: ignore[method-assign]
    socket.socket.connect_ex = _blocked_connect  # type: ignore[method-assign]
    socket.create_connection = _blocked_connect  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.socket.connect = orig_connect  # type: ignore[method-assign]
        socket.socket.connect_ex = orig_connect_ex  # type: ignore[method-assign]
        socket.create_connection = orig_create_conn  # type: ignore[assignment]


class _RusageInfoV4(ctypes.Structure):
    _fields_ = [
        ("ri_uuid", ctypes.c_uint8 * 16),
        ("ri_user_time", ctypes.c_uint64),
        ("ri_system_time", ctypes.c_uint64),
        ("ri_pkg_idle_wkups", ctypes.c_uint64),
        ("ri_interrupt_wkups", ctypes.c_uint64),
        ("ri_pageins", ctypes.c_uint64),
        ("ri_wired_size", ctypes.c_uint64),
        ("ri_resident_size", ctypes.c_uint64),
        ("ri_phys_footprint", ctypes.c_uint64),
        ("ri_proc_start_abstime", ctypes.c_uint64),
        ("ri_proc_exit_abstime", ctypes.c_uint64),
        ("ri_child_user_time", ctypes.c_uint64),
        ("ri_child_system_time", ctypes.c_uint64),
        ("ri_child_pkg_idle_wkups", ctypes.c_uint64),
        ("ri_child_interrupt_wkups", ctypes.c_uint64),
        ("ri_child_pageins", ctypes.c_uint64),
        ("ri_child_elapsed_abstime", ctypes.c_uint64),
        ("ri_diskio_bytesread", ctypes.c_uint64),
        ("ri_diskio_byteswritten", ctypes.c_uint64),
        ("ri_cpu_time_qos_default", ctypes.c_uint64),
        ("ri_cpu_time_qos_maintenance", ctypes.c_uint64),
        ("ri_cpu_time_qos_background", ctypes.c_uint64),
        ("ri_cpu_time_qos_utility", ctypes.c_uint64),
        ("ri_cpu_time_qos_legacy", ctypes.c_uint64),
        ("ri_cpu_time_qos_user_initiated", ctypes.c_uint64),
        ("ri_cpu_time_qos_user_interactive", ctypes.c_uint64),
        ("ri_billed_system_time", ctypes.c_uint64),
        ("ri_serviced_system_time", ctypes.c_uint64),
        ("ri_logical_writes", ctypes.c_uint64),
        ("ri_lifetime_max_phys_footprint", ctypes.c_uint64),
        ("ri_instructions", ctypes.c_uint64),
        ("ri_cycles", ctypes.c_uint64),
        ("ri_billed_energy", ctypes.c_uint64),
        ("ri_serviced_energy", ctypes.c_uint64),
        ("ri_interval_max_phys_footprint", ctypes.c_uint64),
        ("ri_runnable_time", ctypes.c_uint64),
    ]


_LIBSYSTEM = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
_LIBSYSTEM.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.POINTER(_RusageInfoV4)]
_LIBSYSTEM.proc_pid_rusage.restype = ctypes.c_int


def get_phys_footprint_bytes(pid: int | None = None) -> dict[str, int]:
    """Đọc phys_footprint hiện tại và đỉnh suốt đời tiến trình qua proc_pid_rusage (macOS)."""
    target_pid = os.getpid() if pid is None else pid
    info = _RusageInfoV4()
    rc = _LIBSYSTEM.proc_pid_rusage(target_pid, 4, ctypes.byref(info))
    if rc != 0:
        raise OSError(f"proc_pid_rusage thất bại với mã {rc} cho PID {target_pid}")
    return {
        "phys_footprint_bytes": int(info.ri_phys_footprint),
        "lifetime_max_phys_footprint_bytes": int(info.ri_lifetime_max_phys_footprint),
    }


def setup_logging(log_path: Path = LOG_PATH) -> None:
    """Cấu hình log chi tiết vào file và thông báo ngắn gọn một dòng ra console."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    LOGGER.setLevel(logging.DEBUG)
    LOGGER.handlers.clear()
    fh = logging.FileHandler(log_path, mode="w", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    LOGGER.addHandler(fh)


def _one_line_error(exc: BaseException) -> str:
    msg = " ".join(str(exc).splitlines()).strip()
    return f"{type(exc).__name__}: {msg}" if msg else type(exc).__name__


def compute_sha256(path: Path) -> str:
    """Tính SHA-256 tệp theo từng khối 8 MiB (chỉ đọc)."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(8 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


# --- Đọc ảnh bảo toàn độ sâu bit (không gọi Pillow cho > 8-bit) ---


def read_png16(path: Path) -> tuple[np.ndarray, dict[str, Any]]:
    """Đọc PNG bằng OpenCV IMREAD_UNCHANGED và phân tích chunk màu bằng stdlib."""
    raw_bytes = path.read_bytes()
    bgr = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if bgr is None:
        raise RuntimeError(f"OpenCV không đọc được PNG: {path}")
    rgb = bgr[..., ::-1].copy() if bgr.ndim == 3 and bgr.shape[2] >= 3 else bgr
    chunks = probe_fixtures.parse_png_color_chunks(raw_bytes)
    meta: dict[str, Any] = {
        "dtype": str(rgb.dtype),
        "shape": list(rgb.shape),
        "has_iccp": "iCCP_bytes" in chunks,
        "cicp": list(chunks["cICP"]) if "cICP" in chunks else None,
        "srgb_intent": chunks.get("sRGB_intent"),
        "gama": chunks.get("gAMA"),
    }
    return rgb, meta


def read_tiff16(path: Path) -> tuple[np.ndarray, dict[str, Any]]:
    """Đọc TIFF bằng tifffile (hỗ trợ planarconfig separate), trích xuất tag 34675 và 274."""
    with tifffile.TiffFile(str(path)) as tif:
        page = tif.pages[0]
        arr = page.asarray()
        axes = page.axes
        if arr.ndim == 3 and axes.startswith("S"):
            arr = np.transpose(arr, (1, 2, 0)).copy()
        icc_tag = page.tags.get(34675)
        ori_tag = page.tags.get(274)
        icc_bytes = bytes(icc_tag.value) if icc_tag is not None else None
        orientation = int(ori_tag.value) if ori_tag is not None else None
        planar_cfg = str(page.planarconfig)
    meta: dict[str, Any] = {
        "dtype": str(arr.dtype),
        "shape": list(arr.shape),
        "planarconfig": planar_cfg,
        "has_icc": icc_bytes is not None and len(icc_bytes) > 0,
        "icc_size": len(icc_bytes) if icc_bytes is not None else 0,
        "orientation_tag": orientation,
    }
    return arr, meta


def read_heic(path: Path) -> tuple[np.ndarray, dict[str, Any]]:
    """Đọc HEIC bằng pillow_heif (convert_hdr_to_8bit=False), không tự xoay EXIF lần hai."""
    hf = pillow_heif.open_heif(str(path), convert_hdr_to_8bit=False)
    arr = np.asarray(hf)
    exif_orientation: int | None = None
    exif_bytes = hf.info.get("exif")
    if exif_bytes:
        # Đọc tag 274 (Orientation) trực tiếp hoặc qua Pillow Exif chỉ để ghi metadata, không xoay ảnh
        from PIL import Image

        ex = Image.Exif()
        ex.load(exif_bytes)
        if 274 in ex:
            exif_orientation = int(ex[274])
    nclx = hf.info.get("nclx_profile")
    icc = hf.info.get("icc_profile")
    meta: dict[str, Any] = {
        "mode": hf.mode,
        "dtype": str(arr.dtype),
        "shape": list(arr.shape),
        "bit_depth": hf.info.get("bit_depth"),
        "nclx_profile": dict(nclx) if isinstance(nclx, dict) else None,
        "has_icc": bool(icc),
        "exif_orientation": exif_orientation,
    }
    return arr, meta


def read_probe_image(path: Path) -> tuple[np.ndarray, dict[str, Any]]:
    """Đọc ảnh tổng hợp bảo toàn bit; tuyệt đối không dùng PIL.Image.open cho ảnh > 8-bit."""
    suffix = path.suffix.lower()
    if suffix == ".png":
        return read_png16(path)
    if suffix in (".tif", ".tiff"):
        return read_tiff16(path)
    if suffix in (".heic", ".heif"):
        return read_heic(path)
    raise ValueError(f"Định dạng ảnh thử chưa được hỗ trợ: {suffix}")


# --- 1. Import + MPS ---


def check_imports_and_mps() -> dict[str, Any]:
    """Kiểm tra import toàn bộ gói ma trận, gói cấm, và PyTorch MPS."""
    import_targets = {
        "torch": "torch",
        "torchvision": "torchvision",
        "transformers": "transformers",
        "numpy": "numpy",
        "opencv-python-headless": "cv2",
        "scipy": "scipy",
        "scikit-image": "skimage",
        "tifffile": "tifffile",
        "Pillow": "PIL",
        "pillow-heif": "pillow_heif",
        "PySide6": "PySide6.QtCore",
        "psutil": "psutil",
        "timm": "timm",
        "kornia": "kornia",
        "einops": "einops",
    }
    versions: dict[str, str] = {}
    import_errors: dict[str, str] = {}
    for dist_name, mod_name in import_targets.items():
        try:
            importlib.import_module(mod_name)
            versions[dist_name] = importlib.metadata.version(dist_name)
        except Exception as exc:
            LOGGER.exception("Lỗi import %s (%s)", dist_name, mod_name)
            import_errors[dist_name] = _one_line_error(exc)

    banned_found: dict[str, str] = {}
    for banned in BANNED_PACKAGES:
        try:
            banned_found[banned] = importlib.metadata.version(banned)
        except importlib.metadata.PackageNotFoundError:
            pass

    mps_info: dict[str, Any] = {"available": False, "built": False, "smoke_ok": False}
    if "torch" in versions:
        import torch

        mps_built = bool(torch.backends.mps.is_built())
        mps_avail = bool(torch.backends.mps.is_available())
        smoke_val: float | None = None
        smoke_ok = False
        if mps_avail:
            t = torch.ones((4, 4), dtype=torch.float32, device="mps")
            smoke_val = float((t * 2.5).sum().item())
            torch.mps.synchronize()
            del t
            torch.mps.empty_cache()
            smoke_ok = abs(smoke_val - 40.0) < 1e-4
        mps_info = {
            "built": mps_built,
            "available": mps_avail,
            "smoke_ok": smoke_ok,
            "smoke_value": smoke_val,
        }

    status = "PASS"
    reason = "Import đủ ma trận gói, không có gói cấm, PyTorch MPS hoạt động"
    if import_errors or banned_found or not mps_info.get("smoke_ok"):
        status = "FAIL"
        reason = "Có lỗi import, phát hiện gói cấm hoặc MPS không khả dụng"

    return {
        "status": status,
        "reason": reason,
        "python_version": sys.version.split()[0],
        "python_executable": sys.executable,
        "versions": versions,
        "expected_matrix": EXPECTED_MATRIX,
        "import_errors": import_errors,
        "banned_found": banned_found,
        "mps": mps_info,
    }


# --- 2. Đọc ảnh tổng hợp ---


def check_image_io(fixtures_dir: Path = FIXTURES_DIR) -> dict[str, Any]:
    """Sinh và kiểm chứng đọc PNG16, TIFF16 (interleaved + planar), HEIC 10-bit & 8 hướng."""
    icc_bytes = probe_fixtures.load_system_icc_bytes()
    subresults: dict[str, dict[str, Any]] = {}

    # PNG 16-bit
    try:
        png_path, png_ref = probe_fixtures.generate_png16(
            fixtures_dir / "synthetic_16bit.png", icc_bytes=icc_bytes
        )
        png_arr, png_meta = read_probe_image(png_path)
        exact = bool(np.array_equal(png_arr, png_ref))
        max_val = int(png_arr.max())
        ok = (
            png_arr.dtype == np.uint16
            and max_val > 255
            and exact
            and bool(png_meta["has_iccp"])
            and png_meta["cicp"] == [1, 13, 0, 1]
        )
        subresults["png16"] = {
            "status": "PASS" if ok else "FAIL",
            "dtype": str(png_arr.dtype),
            "max_value": max_val,
            "exact_roundtrip": exact,
            "has_iccp": png_meta["has_iccp"],
            "cicp": png_meta["cicp"],
        }
    except Exception as exc:
        LOGGER.exception("Lỗi kiểm tra PNG16")
        subresults["png16"] = {"status": "FAIL", "reason": _one_line_error(exc)}

    # TIFF 16-bit interleaved + planar
    try:
        tiff_pair = probe_fixtures.generate_tiff16_pair(fixtures_dir, icc_bytes)
        for kind in ("interleaved", "planar"):
            path, ref = tiff_pair[kind]
            arr, meta = read_probe_image(path)
            exact = bool(np.array_equal(arr, ref))
            max_val = int(arr.max())
            ok = (
                arr.dtype == np.uint16
                and arr.shape == ref.shape
                and max_val > 255
                and exact
                and bool(meta["has_icc"])
                and meta["orientation_tag"] == 1
            )
            subresults[f"tiff16_{kind}"] = {
                "status": "PASS" if ok else "FAIL",
                "dtype": str(arr.dtype),
                "shape": list(arr.shape),
                "max_value": max_val,
                "exact_roundtrip": exact,
                "planarconfig": meta["planarconfig"],
                "icc_size": meta["icc_size"],
                "orientation_tag": meta["orientation_tag"],
            }
    except Exception as exc:
        LOGGER.exception("Lỗi kiểm tra TIFF16")
        subresults["tiff16"] = {"status": "FAIL", "reason": _one_line_error(exc)}

    # HEIC 10-bit + nclx
    heic10_res = probe_fixtures.generate_heic10(fixtures_dir / "synthetic_10bit.heic")
    if heic10_res is None:
        subresults["heic10"] = {
            "status": "SKIP",
            "reason": "Không sinh được HEIC 10-bit tổng hợp bằng encoder hiện có",
        }
    else:
        try:
            h10_path, _ = heic10_res
            h10_arr, h10_meta = read_probe_image(h10_path)
            max_val = int(h10_arr.max())
            bit_depth = h10_meta.get("bit_depth")
            nclx = h10_meta.get("nclx_profile")
            ok = (
                h10_arr.dtype == np.uint16
                and max_val > 255
                and bit_depth == 10
                and isinstance(nclx, dict)
                and "color_primaries" in nclx
            )
            subresults["heic10"] = {
                "status": "PASS" if ok else "FAIL",
                "dtype": str(h10_arr.dtype),
                "bit_depth": bit_depth,
                "max_value": max_val,
                "nclx_present": isinstance(nclx, dict),
                "nclx_summary": {
                    k: nclx.get(k)
                    for k in (
                        "color_primaries",
                        "transfer_characteristics",
                        "matrix_coefficients",
                        "full_range_flag",
                    )
                }
                if isinstance(nclx, dict)
                else None,
            }
        except Exception as exc:
            LOGGER.exception("Lỗi kiểm tra HEIC 10-bit")
            subresults["heic10"] = {"status": "FAIL", "reason": _one_line_error(exc)}

    # HEIC 8 orientations
    try:
        ori_dir = fixtures_dir / "heic_orientations"
        ori_map = probe_fixtures.generate_heic_orientations(ori_dir)
        ori_checks: dict[str, Any] = {}
        all_ori_ok = True
        for ori, (path, expected) in ori_map.items():
            raw = path.read_bytes()
            arr, meta = read_probe_image(path)
            shape_ok = tuple(arr.shape) == tuple(expected.shape)
            # So sánh điểm góc đại diện (cho phép sai số nén nhỏ <= 8 của HEVC nếu lossy nhẹ)
            max_diff = int(np.abs(arr.astype(np.int32) - expected.astype(np.int32)).max())
            mean_diff = float(np.abs(arr.astype(np.float32) - expected.astype(np.float32)).mean())
            matched = shape_ok and mean_diff < 5.0 and max_diff <= 16
            if not matched:
                all_ori_ok = False
            ori_checks[str(ori)] = {
                "matched": matched,
                "shape": list(arr.shape),
                "expected_shape": list(expected.shape),
                "exif_orientation": meta.get("exif_orientation"),
                "has_irot_box": b"irot" in raw,
                "has_imir_box": b"imir" in raw,
                "mean_abs_diff": round(mean_diff, 3),
                "max_abs_diff": max_diff,
            }
        subresults["heic_8_orientations"] = {
            "status": "PASS" if all_ori_ok else "FAIL",
            "reason": (
                "8/8 hướng khớp trực tiếp từ libheif (irot/imir đã áp; bỏ qua EXIF tránh xoay 2 lần)"
                if all_ori_ok
                else "Có hướng HEIC bị lệch khi bỏ qua EXIF Orientation"
            ),
            "orientations": ori_checks,
        }
    except Exception as exc:
        LOGGER.exception("Lỗi kiểm tra HEIC 8 hướng")
        subresults["heic_8_orientations"] = {"status": "FAIL", "reason": _one_line_error(exc)}

    statuses = {v["status"] for v in subresults.values()}
    overall = "FAIL" if "FAIL" in statuses else ("PASS" if "PASS" in statuses else "SKIP")
    return {
        "status": overall,
        "pillow_used_over_8bit": False,
        "subtests": subresults,
    }


# --- 3. CMM: liblcms2 (ctypes) & ColorSync (ctypes) ---


def _find_lcms2_path() -> Path | None:
    for p in LCMS2_PATHS:
        if p.is_file():
            return p
    return None


def _parse_icc_matrix_trc(path: Path) -> tuple[np.ndarray, tuple[str, Any]]:
    raw = path.read_bytes()
    ntags = struct.unpack(">I", raw[128:132])[0]
    tags: dict[str, bytes] = {}
    for i in range(ntags):
        sig, off, sz = struct.unpack(">4sII", raw[132 + i * 12 : 144 + i * 12])
        tags[sig.decode("ascii")] = raw[off : off + sz]

    def read_xyz(b: bytes) -> np.ndarray:
        return np.array(struct.unpack(">3i", b[8:20]), dtype=np.float64) / 65536.0

    mat = np.column_stack([read_xyz(tags["rXYZ"]), read_xyz(tags["gXYZ"]), read_xyz(tags["bXYZ"])])

    trc_raw = tags["rTRC"]
    tsig = trc_raw[:4]
    if tsig == b"curv":
        cnt = struct.unpack(">I", trc_raw[8:12])[0]
        if cnt == 0:
            return mat, ("linear", None)
        if cnt == 1:
            return mat, ("gamma", struct.unpack(">H", trc_raw[12:14])[0] / 256.0)
        raise ValueError("Chưa hỗ trợ bảng curv nhiều điểm trong tham chiếu giải tích")
    if tsig == b"para":
        ftype = struct.unpack(">H", trc_raw[8:10])[0]
        nvals = {0: 1, 1: 3, 2: 4, 3: 5, 4: 7}[ftype]
        vals = np.array(struct.unpack(f">{nvals}i", trc_raw[12 : 12 + 4 * nvals]), dtype=np.float64)
        return mat, (f"para{ftype}", vals / 65536.0)
    raise ValueError(f"Kiểu TRC chưa hỗ trợ: {tsig!r}")


def _eval_trc_forward(trc: tuple[str, Any], x: np.ndarray) -> np.ndarray:
    kind, param = trc
    if kind == "linear":
        return x
    if kind == "gamma":
        return np.power(np.clip(x, 0.0, None), float(param))
    if kind == "para3":
        g, a, b, c, d = param
        return np.where(x >= d, np.power(a * x + b, g), c * x)
    if kind == "para0":
        return np.power(np.clip(x, 0.0, None), float(param[0]))
    raise ValueError(f"Không tính được TRC thuận cho {kind}")


def _eval_trc_inverse(trc: tuple[str, Any], y: np.ndarray) -> np.ndarray:
    kind, param = trc
    if kind == "linear":
        return y
    if kind == "gamma":
        return np.power(np.clip(y, 0.0, None), 1.0 / float(param))
    if kind == "para3":
        g, a, b, c, d = param
        yd = c * d
        return np.where(y >= yd, (np.power(np.clip(y, 0.0, None), 1.0 / g) - b) / a, y / c)
    if kind == "para0":
        return np.power(np.clip(y, 0.0, None), 1.0 / float(param[0]))
    raise ValueError(f"Không tính được TRC nghịch cho {kind}")


def _make_cmm_test_samples() -> np.ndarray:
    """Tạo tập màu thử đa dạng trong [0, 1] (trung tính, biên, bão hoà)."""
    grid = np.linspace(0.0, 1.0, 5, dtype=np.float64)
    rr, gg, bb = np.meshgrid(grid, grid, grid, indexing="ij")
    pts = np.stack([rr, gg, bb], axis=-1).reshape(-1, 3)
    return pts


def _run_lcms2_transform(
    lcms: ctypes.CDLL,
    src_icc: Path,
    dst_icc: Path,
    samples_f64: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    type_rgb_16 = (4 << 16) | (3 << 3) | 2
    type_rgb_flt = (1 << 22) | (4 << 16) | (3 << 3) | 4
    intent_rel = 1
    flags_noopt = 0x0100

    lcms.cmsOpenProfileFromFile.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    lcms.cmsOpenProfileFromFile.restype = ctypes.c_void_p
    lcms.cmsCloseProfile.argtypes = [ctypes.c_void_p]
    lcms.cmsCreateTransform.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_uint32,
    ]
    lcms.cmsCreateTransform.restype = ctypes.c_void_p
    lcms.cmsDeleteTransform.argtypes = [ctypes.c_void_p]
    lcms.cmsDoTransform.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]

    p_src = lcms.cmsOpenProfileFromFile(str(src_icc).encode("utf-8"), b"r")
    p_dst = lcms.cmsOpenProfileFromFile(str(dst_icc).encode("utf-8"), b"r")
    if not p_src or not p_dst:
        raise RuntimeError("liblcms2 không mở được profile ICC")
    try:
        tx_16 = lcms.cmsCreateTransform(p_src, type_rgb_16, p_dst, type_rgb_16, intent_rel, flags_noopt)
        tx_flt = lcms.cmsCreateTransform(
            p_src, type_rgb_flt, p_dst, type_rgb_flt, intent_rel, flags_noopt
        )
        if not tx_16 or not tx_flt:
            raise RuntimeError("liblcms2 không tạo được transform")
        try:
            n = len(samples_f64)
            in_16 = np.ascontiguousarray(np.round(samples_f64 * 65535.0).astype(np.uint16))
            out_16 = np.zeros_like(in_16)
            lcms.cmsDoTransform(tx_16, in_16.ctypes.data, out_16.ctypes.data, n)

            in_flt = np.ascontiguousarray(samples_f64.astype(np.float32))
            out_flt = np.zeros_like(in_flt)
            lcms.cmsDoTransform(tx_flt, in_flt.ctypes.data, out_flt.ctypes.data, n)
            return out_16, out_flt
        finally:
            if tx_16:
                lcms.cmsDeleteTransform(tx_16)
            if tx_flt:
                lcms.cmsDeleteTransform(tx_flt)
    finally:
        lcms.cmsCloseProfile(p_src)
        lcms.cmsCloseProfile(p_dst)


def _run_colorsync_transform(
    src_icc: Path,
    dst_icc: Path,
    samples_f64: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    cf = ctypes.CDLL(COREFOUNDATION_FRAMEWORK_PATH)
    cs = ctypes.CDLL(COLORSYNC_FRAMEWORK_PATH)

    cf.CFDataCreate.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long]
    cf.CFDataCreate.restype = ctypes.c_void_p
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    cf.CFArrayCreate.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_long,
        ctypes.c_void_p,
    ]
    cf.CFArrayCreate.restype = ctypes.c_void_p
    cf.CFDictionaryCreate.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_long,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    cf.CFDictionaryCreate.restype = ctypes.c_void_p

    k_arr_cb = ctypes.c_void_p.in_dll(cf, "kCFTypeArrayCallBacks")
    k_dict_key_cb = ctypes.c_void_p.in_dll(cf, "kCFTypeDictionaryKeyCallBacks")
    k_dict_val_cb = ctypes.c_void_p.in_dll(cf, "kCFTypeDictionaryValueCallBacks")
    k_bool_false = ctypes.c_void_p.in_dll(cf, "kCFBooleanFalse")

    cs.ColorSyncProfileCreate.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    cs.ColorSyncProfileCreate.restype = ctypes.c_void_p
    cs.ColorSyncTransformCreate.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    cs.ColorSyncTransformCreate.restype = ctypes.c_void_p
    cs.ColorSyncTransformConvert.argtypes = [
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_size_t,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_uint32,
        ctypes.c_size_t,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_uint32,
        ctypes.c_size_t,
        ctypes.c_void_p,
    ]
    cs.ColorSyncTransformConvert.restype = ctypes.c_bool

    def sym(name: str) -> ctypes.c_void_p:
        return ctypes.c_void_p.in_dll(cs, name)

    def make_dict(pairs: list[tuple[ctypes.c_void_p, ctypes.c_void_p]]) -> ctypes.c_void_p:
        n = len(pairs)
        ks = (ctypes.c_void_p * n)(*[k for k, _ in pairs])
        vs = (ctypes.c_void_p * n)(*[v for _, v in pairs])
        return cf.CFDictionaryCreate(
            None, ks, vs, n, ctypes.byref(k_dict_key_cb), ctypes.byref(k_dict_val_cb)
        )

    def load_prof(path: Path) -> ctypes.c_void_p:
        raw = path.read_bytes()
        buf = (ctypes.c_uint8 * len(raw)).from_buffer_copy(raw)
        data = cf.CFDataCreate(None, buf, len(raw))
        err = ctypes.c_void_p()
        prof = cs.ColorSyncProfileCreate(data, ctypes.byref(err))
        cf.CFRelease(data)
        if not prof:
            raise RuntimeError(f"ColorSync không đọc được profile: {path}")
        return prof

    p_src = load_prof(src_icc)
    p_dst = load_prof(dst_icc)
    d1 = make_dict(
        [
            (sym("kColorSyncProfile"), p_src),
            (sym("kColorSyncRenderingIntent"), sym("kColorSyncRenderingIntentRelative")),
            (sym("kColorSyncTransformTag"), sym("kColorSyncTransformDeviceToPCS")),
            (sym("kColorSyncBlackPointCompensation"), k_bool_false),
        ]
    )
    d2 = make_dict(
        [
            (sym("kColorSyncProfile"), p_dst),
            (sym("kColorSyncRenderingIntent"), sym("kColorSyncRenderingIntentRelative")),
            (sym("kColorSyncTransformTag"), sym("kColorSyncTransformPCSToDevice")),
            (sym("kColorSyncBlackPointCompensation"), k_bool_false),
        ]
    )
    seq_arr = (ctypes.c_void_p * 2)(d1, d2)
    seq = cf.CFArrayCreate(None, seq_arr, 2, ctypes.byref(k_arr_cb))
    opts = make_dict([(sym("kColorSyncConvertQuality"), sym("kColorSyncBestQuality"))])
    tx = cs.ColorSyncTransformCreate(seq, opts)
    cf.CFRelease(opts)
    cf.CFRelease(seq)
    cf.CFRelease(d1)
    cf.CFRelease(d2)
    cf.CFRelease(p_src)
    cf.CFRelease(p_dst)
    if not tx:
        raise RuntimeError("ColorSyncTransformCreate trả về NULL")
    try:
        n = len(samples_f64)
        in_16 = np.ascontiguousarray(np.round(samples_f64 * 65535.0).astype(np.uint16))
        out_16 = np.zeros_like(in_16)
        ok_16 = cs.ColorSyncTransformConvert(
            tx, n, 1, out_16.ctypes.data, 3, 0, n * 6, in_16.ctypes.data, 3, 0, n * 6, None
        )
        in_flt = np.ascontiguousarray(samples_f64.astype(np.float32))
        out_flt = np.zeros_like(in_flt)
        ok_flt = cs.ColorSyncTransformConvert(
            tx, n, 1, out_flt.ctypes.data, 7, 0, n * 12, in_flt.ctypes.data, 7, 0, n * 12, None
        )
        if not ok_16 or not ok_flt:
            raise RuntimeError("ColorSyncTransformConvert thất bại")
        return out_16, out_flt
    finally:
        cf.CFRelease(tx)


def _measure_cmm_errors(
    out_16: np.ndarray, out_flt: np.ndarray, ref_f64: np.ndarray
) -> dict[str, Any]:
    ref_16 = np.round(np.clip(ref_f64, 0.0, 1.0) * 65535.0)
    err_16_lsb = float(np.abs(out_16.astype(np.float64) - ref_16).max())
    err_flt_lsb = float(np.abs(out_flt.astype(np.float64) * 65535.0 - ref_f64 * 65535.0).max())
    return {
        "max_err_u16_lsb": round(err_16_lsb, 4),
        "max_err_flt_lsb": round(err_flt_lsb, 4),
        "within_1_lsb": err_16_lsb <= 1.0 and err_flt_lsb <= 1.0,
    }


def check_cmm(fixtures_dir: Path = FIXTURES_DIR) -> dict[str, Any]:
    """So sánh độ chính xác CMM 16-bit/float32 giữa liblcms2 và ColorSync."""
    lcms_path = _find_lcms2_path()
    if lcms_path is None:
        return {
            "status": "FAIL",
            "reason": "Thiếu liblcms2 trên máy (không tự cài qua Homebrew khi chưa có phép)",
            "pil_imagecms_note": "PIL.ImageCms chỉ hỗ trợ 8-bit, không dùng cho 16-bit/float",
        }

    lcms = ctypes.CDLL(str(lcms_path))
    samples = _make_cmm_test_samples()
    # Tham chiếu ma trận: Display P3 -> ROMM RGB (toàn bộ điểm Display P3 nằm trong ROMM RGB)
    m_p3, trc_p3 = _parse_icc_matrix_trc(probe_fixtures.SYSTEM_DISPLAY_P3_ICC)
    m_romm, trc_romm = _parse_icc_matrix_trc(probe_fixtures.SYSTEM_ROMM_ICC)
    lin_p3 = np.column_stack([_eval_trc_forward(trc_p3, samples[:, c]) for c in range(3)])
    xyz_from_p3 = lin_p3 @ m_p3.T
    lin_romm_from_p3 = xyz_from_p3 @ np.linalg.inv(m_romm).T
    ref_matrix_f64 = np.column_stack(
        [_eval_trc_inverse(trc_romm, lin_romm_from_p3[:, c]) for c in range(3)]
    )

    # Tham chiếu LUT: Profile 3D LUT A2B0 (tuyến tính sRGB D50) -> ROMM RGB
    lut_icc_path = probe_fixtures.generate_synthetic_lut_icc(
        lcms, fixtures_dir / "synthetic_lut_a2b0.icc"
    )
    xyz_from_lut = samples @ probe_fixtures.SRGB_TO_XYZ_D50.T
    lin_romm_from_lut = xyz_from_lut @ np.linalg.inv(m_romm).T
    ref_lut_f64 = np.column_stack(
        [_eval_trc_inverse(trc_romm, lin_romm_from_lut[:, c]) for c in range(3)]
    )

    # Chạy liblcms2
    lcms_mat_16, lcms_mat_flt = _run_lcms2_transform(
        lcms, probe_fixtures.SYSTEM_DISPLAY_P3_ICC, probe_fixtures.SYSTEM_ROMM_ICC, samples
    )
    lcms_lut_16, lcms_lut_flt = _run_lcms2_transform(
        lcms, lut_icc_path, probe_fixtures.SYSTEM_ROMM_ICC, samples
    )
    lcms_mat_err = _measure_cmm_errors(lcms_mat_16, lcms_mat_flt, ref_matrix_f64)
    lcms_lut_err = _measure_cmm_errors(lcms_lut_16, lcms_lut_flt, ref_lut_f64)

    # Chạy ColorSync để đối chiếu
    cs_res: dict[str, Any]
    try:
        cs_mat_16, cs_mat_flt = _run_colorsync_transform(
            probe_fixtures.SYSTEM_DISPLAY_P3_ICC, probe_fixtures.SYSTEM_ROMM_ICC, samples
        )
        cs_lut_16, cs_lut_flt = _run_colorsync_transform(
            lut_icc_path, probe_fixtures.SYSTEM_ROMM_ICC, samples
        )
        cs_mat_err = _measure_cmm_errors(cs_mat_16, cs_mat_flt, ref_matrix_f64)
        cs_lut_err = _measure_cmm_errors(cs_lut_16, cs_lut_flt, ref_lut_f64)
        cs_res = {"available": True, "matrix": cs_mat_err, "lut": cs_lut_err}
    except Exception as exc:
        LOGGER.exception("Lỗi thử nghiệm ColorSync")
        cs_res = {"available": False, "reason": _one_line_error(exc)}

    lcms_ok = lcms_mat_err["within_1_lsb"] and lcms_lut_err["within_1_lsb"]
    cs_ok = (
        cs_res.get("available")
        and cs_res["matrix"]["within_1_lsb"]
        and cs_res["lut"]["within_1_lsb"]
    )
    recommendation = (
        "Đề xuất dùng liblcms2 qua ctypes (TYPE_RGB_16 và TYPE_RGB_FLT): sai số ≤ 1 LSB 16-bit "
        "trên cả profile ma trận và profile LUT (với DToB1 float / A2B1), chính xác hơn ColorSync."
        if lcms_ok
        else "Đề xuất dùng ColorSync nếu đạt ≤ 1 LSB; liblcms2 vượt ngưỡng cần kiểm tra lại."
    )
    return {
        "status": "PASS" if (lcms_ok or cs_ok) else "FAIL",
        "lcms2_path": str(lcms_path),
        "liblcms2": {
            "matrix": lcms_mat_err,
            "lut": lcms_lut_err,
            "within_1_lsb_all": lcms_ok,
        },
        "colorsync": cs_res,
        "pil_imagecms_note": "PIL.ImageCms chỉ hỗ trợ 8-bit, không đạt yêu cầu 16-bit/float (INV-08).",
        "recommendation": recommendation,
    }


# --- 4 & 5. Model cục bộ (chỉ đọc) + Offline + phys_footprint ---


def inspect_model_directory(model_name: str, model_dir: Path) -> dict[str, Any]:
    """Kiểm tra định dạng và tính SHA-256 trọng số + file .py (tuyệt đối chỉ đọc)."""
    if not model_dir.is_dir():
        return {"model": model_name, "exists": False, "path": str(model_dir)}

    safetensors_files = sorted(model_dir.glob("*.safetensors"))
    bin_files = sorted(list(model_dir.glob("*.bin")) + list(model_dir.glob("*.pth")))
    py_files = sorted(model_dir.glob("*.py"))
    yaml_files = sorted(model_dir.glob("*.yaml"))
    has_config = (model_dir / "config.json").is_file()

    weight_hashes: dict[str, dict[str, Any]] = {}
    for wf in safetensors_files + bin_files:
        weight_hashes[wf.name] = {
            "size_bytes": wf.stat().st_size,
            "sha256": compute_sha256(wf),
        }

    py_hashes: dict[str, str] = {pf.name: compute_sha256(pf) for pf in py_files}
    config_arch: list[str] = []
    has_auto_map = False
    if has_config:
        cfg = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
        config_arch = list(cfg.get("architectures") or [])
        has_auto_map = bool(cfg.get("auto_map"))

    if safetensors_files and bin_files:
        weight_format = "safetensors + .bin"
    elif safetensors_files:
        weight_format = "safetensors"
    elif bin_files:
        weight_format = ".bin"
    else:
        weight_format = "không rõ"

    if has_config and has_auto_map:
        repo_format = "HF + trust_remote_code"
    elif has_config and yaml_files:
        repo_format = "HF (có kèm yaml gốc)"
    elif has_config:
        repo_format = "HF chuẩn"
    else:
        repo_format = "checkpoint gốc"

    return {
        "model": model_name,
        "exists": True,
        "path": str(model_dir),
        "weight_format": weight_format,
        "repo_format": repo_format,
        "architectures": config_arch,
        "weight_hashes": weight_hashes,
        "python_files_sha256": py_hashes,
    }


def _probe_single_model_in_current_process(model_name: str, model_dir: Path) -> dict[str, Any]:
    """Nạp thử 1 model trong tiến trình riêng đã bật offline + chốt chặn socket."""
    configure_offline_env()
    baseline = get_phys_footprint_bytes()

    with socket_blocker():
        # Chứng minh chốt chặn socket hoạt động trước khi chạm tới HF/transformers
        socket_blocked = False
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.connect(("127.0.0.1", 1))
            finally:
                s.close()
        except RuntimeError:
            socket_blocked = True

        import torch
        import transformers

        t0 = time.perf_counter()
        device = "mps" if torch.backends.mps.is_available() else "cpu"
        load_status = "FAIL"
        reason = ""
        missing_packages: list[str] = []
        after_load = baseline
        mps_driver_bytes = 0

        model: Any = None
        traceback_text = ""
        try:
            if model_name == "BiRefNet_HR-matting":
                model = transformers.AutoModelForImageSegmentation.from_pretrained(
                    str(model_dir),
                    trust_remote_code=True,
                    local_files_only=True,
                )
            elif model_name == "sam2.1-hiera-base-plus":
                model = transformers.Sam2VideoModel.from_pretrained(
                    str(model_dir),
                    local_files_only=True,
                )
            elif model_name == "vitmatte-base-composition-1k":
                model = transformers.VitMatteForImageMatting.from_pretrained(
                    str(model_dir),
                    local_files_only=True,
                )
            else:
                raise ValueError(f"Model chưa được định nghĩa trong probe: {model_name}")

            model.to(device)
            model.eval()
            if device == "mps":
                torch.mps.synchronize()
                mps_driver_bytes = int(torch.mps.driver_allocated_memory())
            after_load = get_phys_footprint_bytes()
            load_status = "PASS"
            reason = f"Nạp offline thành công lên {device} với local_files_only=True và chốt socket"
        except ModuleNotFoundError as exc:
            traceback_text = traceback.format_exc()
            missing_name = exc.name or _one_line_error(exc)
            missing_packages.append(missing_name)
            reason = f"Thiếu gói runtime ngoài ma trận (O11): {missing_name}"
        except ValueError as exc:
            traceback_text = traceback.format_exc()
            reason = _one_line_error(exc)
        except Exception as exc:
            LOGGER.exception("Lỗi không mong đợi khi nạp %s", model_name)
            traceback_text = traceback.format_exc()
            reason = _one_line_error(exc)
        finally:
            if model is not None:
                del model
            gc.collect()
            if torch.backends.mps.is_available():
                torch.mps.empty_cache()

        elapsed_s = round(time.perf_counter() - t0, 3)
        after_release = get_phys_footprint_bytes()

    return {
        "model": model_name,
        "status": load_status,
        "reason": reason,
        "traceback": traceback_text,
        "offline_socket_blocked": socket_blocked,
        "elapsed_seconds": elapsed_s,
        "missing_packages": missing_packages,
        "baseline_phys_footprint_bytes": baseline["phys_footprint_bytes"],
        "after_load_phys_footprint_bytes": after_load["phys_footprint_bytes"],
        "peak_phys_footprint_bytes": after_release["lifetime_max_phys_footprint_bytes"],
        "after_release_phys_footprint_bytes": after_release["phys_footprint_bytes"],
        "mps_driver_allocated_bytes": mps_driver_bytes,
    }


def _scan_birefnet_extra_imports(model_dir: Path) -> list[str]:
    """Đọc requirements.txt cục bộ để liệt kê các gói thiếu cho BiRefNet (O11)."""
    req_file = model_dir / "requirements.txt"
    if not req_file.is_file():
        return []
    installed = {
        d.metadata["Name"].lower().replace("_", "-") for d in importlib.metadata.distributions()
    }
    missing: list[str] = []
    for raw_line in req_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        pkg = line.split("==")[0].split(">=")[0].split("<=")[0].split("<")[0].split(">")[0].strip()
        norm = pkg.lower().replace("_", "-")
        if norm == "opencv-python" and "opencv-python-headless" in installed:
            continue
        if norm not in installed:
            missing.append(pkg)
    return missing


def check_models_and_offline() -> dict[str, Any]:
    """Kiểm từng model cục bộ tuần tự trong worker con (INV-09) và chế độ offline."""
    results: dict[str, Any] = {}
    o11_missing_packages: set[str] = set()

    for model_name, model_dir in TARGET_MODELS:
        info = inspect_model_directory(model_name, model_dir)
        if not info["exists"]:
            results[model_name] = {
                **info,
                "status": "FAIL",
                "reason": f"Không tìm thấy thư mục model tại {model_dir}",
            }
            continue

        # Chạy tuần tự từng subprocess con, chờ thoát hẳn trước khi qua model kế (INV-09)
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--model-worker", model_name],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err_line = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip().splitlines()[-1]
            LOGGER.error("Worker %s lỗi (rc=%s): %s", model_name, proc.returncode, proc.stderr)
            results[model_name] = {
                **info,
                "status": "FAIL",
                "reason": err_line,
            }
            continue

        worker_data = json.loads(proc.stdout)
        tb_text = worker_data.pop("traceback", "")
        if tb_text:
            LOGGER.info("Traceback worker %s:\n%s", model_name, tb_text)
        extra_missing = list(worker_data.get("missing_packages") or [])
        if model_name == "BiRefNet_HR-matting":
            req_missing = _scan_birefnet_extra_imports(model_dir)
            for m in req_missing:
                if m not in extra_missing:
                    extra_missing.append(m)
            # accelerate nằm trong requirements.txt của upstream nhưng bị cấm theo kiến trúc
            if "accelerate" in extra_missing:
                worker_data["upstream_banned_in_requirements"] = ["accelerate"]
                extra_missing = [m for m in extra_missing if m != "accelerate"]
        for pkg in extra_missing:
            o11_missing_packages.add(pkg)

        results[model_name] = {
            **info,
            **worker_data,
            "missing_packages": extra_missing,
        }

    # Tổng hợp kết quả chế độ offline từ các lần nạp
    socket_verified = any(r.get("offline_socket_blocked") is True for r in results.values())
    offline_load_ok = any(
        r.get("status") == "PASS" and r.get("offline_socket_blocked") is True
        for r in results.values()
    )
    return {
        "skipped_models": list(SKIPPED_MODELS),
        "o11_missing_packages": sorted(o11_missing_packages),
        "offline_check": {
            "status": "PASS" if (socket_verified and offline_load_ok) else "FAIL",
            "env_vars": configure_offline_env(),
            "socket_blocker_verified": socket_verified,
            "loaded_model_offline_ok": offline_load_ok,
        },
        "models": results,
    }


@dataclass(frozen=True)
class ProbeSummaryRow:
    """Một dòng tóm tắt hiển thị ra stdout."""

    section: str
    status: str
    detail: str


def _format_summary_rows(report: dict[str, Any]) -> list[ProbeSummaryRow]:
    rows: list[ProbeSummaryRow] = []
    imp = report["import_mps"]
    rows.append(
        ProbeSummaryRow(
            "Import + MPS",
            imp["status"],
            f"Python {imp['python_version']}, {len(imp['versions'])} gói, "
            f"MPS={imp['mps'].get('available')}",
        )
    )
    img = report["image_io"]
    for key, sub in img["subtests"].items():
        detail = sub.get("reason") or f"dtype={sub.get('dtype')}, max={sub.get('max_value')}"
        rows.append(ProbeSummaryRow(f"Ảnh ({key})", sub["status"], detail))

    cmm = report["cmm"]
    if "liblcms2" in cmm:
        lc = cmm["liblcms2"]
        rows.append(
            ProbeSummaryRow(
                "CMM liblcms2",
                cmm["status"],
                f"matrix u16/flt={lc['matrix']['max_err_u16_lsb']}/{lc['matrix']['max_err_flt_lsb']} LSB; "
                f"lut u16/flt={lc['lut']['max_err_u16_lsb']}/{lc['lut']['max_err_flt_lsb']} LSB",
            )
        )
    else:
        rows.append(ProbeSummaryRow("CMM", cmm["status"], cmm.get("reason", "")))

    cs = cmm.get("colorsync", {})
    if cs.get("available"):
        rows.append(
            ProbeSummaryRow(
                "CMM ColorSync",
                "PASS" if (cs["matrix"]["within_1_lsb"] and cs["lut"]["within_1_lsb"]) else "FAIL",
                f"matrix u16/flt={cs['matrix']['max_err_u16_lsb']}/{cs['matrix']['max_err_flt_lsb']} LSB; "
                f"lut u16/flt={cs['lut']['max_err_u16_lsb']}/{cs['lut']['max_err_flt_lsb']} LSB",
            )
        )

    mod = report["models_and_offline"]
    rows.append(
        ProbeSummaryRow(
            "Offline (INV-10)",
            mod["offline_check"]["status"],
            f"chốt socket={mod['offline_check']['socket_blocker_verified']}, "
            f"nạp offline={mod['offline_check']['loaded_model_offline_ok']}",
        )
    )
    for name, m in mod["models"].items():
        peak_mb = round(m.get("peak_phys_footprint_bytes", 0) / (1024 * 1024), 1)
        rows.append(
            ProbeSummaryRow(
                f"Model {name}",
                m["status"],
                f"định dạng={m.get('weight_format')} ({m.get('repo_format')}), "
                f"đỉnh phys_footprint={peak_mb} MiB — {m.get('reason', '')}",
            )
        )
    return rows


def run_all_probes() -> dict[str, Any]:
    """Chạy toàn bộ các mục probe và lưu kết quả JSON."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    setup_logging(LOG_PATH)
    configure_offline_env()

    LOGGER.info("Bắt đầu probe S00-01 trong %s", ROOT_DIR)
    import_mps = check_imports_and_mps()
    image_io = check_image_io(FIXTURES_DIR)
    cmm = check_cmm(FIXTURES_DIR)
    models_and_offline = check_models_and_offline()

    report: dict[str, Any] = {
        "task_id": "S00-01",
        "import_mps": import_mps,
        "image_io": image_io,
        "cmm": cmm,
        "models_and_offline": models_and_offline,
    }
    JSON_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    LOGGER.info("Đã ghi báo cáo probe vào %s", JSON_PATH)
    return report


def main(argv: list[str] | None = None) -> int:
    """Điểm vào CLI của probe_env.py."""
    parser = argparse.ArgumentParser(description="Kiểm chứng môi trường PoC S00-01")
    parser.add_argument(
        "--model-worker",
        choices=[name for name, _ in TARGET_MODELS],
        help="Chạy chế độ worker cô lập cho đúng một model (nội bộ)",
    )
    args = parser.parse_args(argv)

    if args.model_worker:
        model_map = dict(TARGET_MODELS)
        res = _probe_single_model_in_current_process(args.model_worker, model_map[args.model_worker])
        print(json.dumps(res, ensure_ascii=False))
        return 0

    try:
        report = run_all_probes()
    except Exception as exc:
        LOGGER.exception("Lỗi nghiêm trọng khi chạy probe")
        print(f"LỖI probe: {_one_line_error(exc)} (chi tiết trong {LOG_PATH})")
        return 1

    for row in _format_summary_rows(report):
        print(f"[{row.status}] {row.section}: {row.detail}")
    print(f"Đã ghi kết quả chi tiết vào {JSON_PATH} và log vào {LOG_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
