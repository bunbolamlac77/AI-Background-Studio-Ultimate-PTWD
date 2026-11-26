"""Hàm dùng chung cho PoC M0-01 (đo RAM, offline guard, ảnh, mask, P3, ECC, quotient)."""

from __future__ import annotations

import ctypes
import hashlib
import os
import socket
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import psutil
import tifffile

# Bảng bucket sao y từ lbm/inference/inference.py (ASPECT_RATIOS, dòng 12-24).
# Mỗi cặp là (width, height) theo quy ước PIL.Image.size / resize.
LBM_ASPECT_RATIOS: dict[str, tuple[int, int]] = {
    str(512 / 2048): (512, 2048),
    str(1024 / 1024): (1024, 1024),
    str(2048 / 512): (2048, 512),
    str(896 / 1152): (896, 1152),
    str(1152 / 896): (1152, 896),
    str(512 / 1920): (512, 1920),
    str(640 / 1536): (640, 1536),
    str(768 / 1280): (768, 1280),
    str(1280 / 768): (1280, 768),
    str(1536 / 640): (1536, 640),
    str(1920 / 512): (1920, 512),
}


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
_LIBSYSTEM.sysctlbyname.argtypes = [
    ctypes.c_char_p,
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_size_t),
    ctypes.c_void_p,
    ctypes.c_size_t,
]
_LIBSYSTEM.sysctlbyname.restype = ctypes.c_int


def get_phys_footprint_bytes(pid: int | None = None) -> dict[str, int]:
    """Đọc ri_phys_footprint hiện tại và đỉnh suốt đời tiến trình qua proc_pid_rusage."""
    target_pid = os.getpid() if pid is None else pid
    info = _RusageInfoV4()
    rc = _LIBSYSTEM.proc_pid_rusage(target_pid, 4, ctypes.byref(info))
    if rc != 0:
        raise OSError(f"proc_pid_rusage thất bại (rc={rc}) cho PID {target_pid}")
    return {
        "phys_footprint_bytes": int(info.ri_phys_footprint),
        "lifetime_max_phys_footprint_bytes": int(info.ri_lifetime_max_phys_footprint),
    }


def get_total_ram_bytes() -> int:
    """Đọc tổng RAM vật lý (bytes) qua sysctlbyname('hw.memsize')."""
    val = ctypes.c_uint64(0)
    size = ctypes.c_size_t(ctypes.sizeof(val))
    rc = _LIBSYSTEM.sysctlbyname(b"hw.memsize", ctypes.byref(val), ctypes.byref(size), None, 0)
    if rc != 0:
        return int(psutil.virtual_memory().total)
    return int(val.value)


def get_memory_pressure_level() -> int:
    """Đọc kern.memorystatus_vm_pressure_level (1=NORMAL, 2=WARN, 4=CRITICAL)."""
    val = ctypes.c_int(0)
    size = ctypes.c_size_t(ctypes.sizeof(val))
    rc = _LIBSYSTEM.sysctlbyname(
        b"kern.memorystatus_vm_pressure_level",
        ctypes.byref(val),
        ctypes.byref(size),
        None,
        0,
    )
    if rc != 0:
        return 1
    return int(val.value)


def find_running_photoshop() -> list[tuple[int, str]]:
    """Tìm tiến trình ứng dụng Adobe Photoshop chính (bỏ qua Adobe Crash Processor)."""
    found: list[tuple[int, str]] = []
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        try:
            name = (proc.info.get("name") or "").strip()
            exe = (proc.info.get("exe") or "").strip()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if "crash" in name.lower() or "crash" in exe.lower():
            continue
        if name.startswith("Adobe Photoshop") or "/Contents/MacOS/Adobe Photoshop" in exe:
            found.append((int(proc.info["pid"]), name or exe))
    return found


def assert_photoshop_closed() -> None:
    """Chặn chạy nếu Adobe Photoshop đang mở (INV-04)."""
    procs = find_running_photoshop()
    if procs:
        pids = ", ".join(str(pid) for pid, _ in procs)
        raise RuntimeError(
            f"⛔ Adobe Photoshop đang chạy (PID: {pids}) — hãy đóng Photoshop rồi chạy lại."
        )


def configure_offline_env(cache_dir: Path) -> dict[str, str]:
    """Đặt biến môi trường offline và HF_HOME tạm (INV-05, INV-06)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    updates = {
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_DATASETS_OFFLINE": "1",
        "HF_HOME": str(cache_dir),
        "HF_HUB_CACHE": str(cache_dir / "hub"),
        "HF_MODULES_CACHE": str(cache_dir / "modules"),
        "PYTORCH_ENABLE_MPS_FALLBACK": "1",
    }
    for key, value in updates.items():
        os.environ[key] = value
    return updates


def _is_loopback_address(address: Any) -> bool:
    if isinstance(address, (str, bytes)):
        return True  # Unix domain socket cục bộ
    if isinstance(address, tuple) and len(address) >= 1:
        host = str(address[0]).strip().lower()
        return host in ("127.0.0.1", "::1", "localhost", "::ffff:127.0.0.1")
    return False


@contextmanager
def socket_blocker() -> Iterator[None]:
    """Chặn mọi kết nối socket ngoài loopback trong worker AI (INV-05)."""
    orig_connect = socket.socket.connect
    orig_connect_ex = socket.socket.connect_ex
    orig_create_conn = socket.create_connection

    def _guarded_connect(self: socket.socket, address: Any) -> None:
        if _is_loopback_address(address):
            orig_connect(self, address)
            return
        raise RuntimeError(f"Kết nối mạng ngoài loopback bị chặn trong chế độ offline: {address}")

    def _guarded_connect_ex(self: socket.socket, address: Any) -> int:
        if _is_loopback_address(address):
            return int(orig_connect_ex(self, address))
        raise RuntimeError(f"Kết nối mạng ngoài loopback bị chặn trong chế độ offline: {address}")

    def _guarded_create_conn(address: tuple[str | None, int], *args: Any, **kwargs: Any) -> Any:
        if _is_loopback_address(address):
            return orig_create_conn(address, *args, **kwargs)
        raise RuntimeError(f"Kết nối mạng ngoài loopback bị chặn trong chế độ offline: {address}")

    socket.socket.connect = _guarded_connect  # type: ignore[method-assign]
    socket.socket.connect_ex = _guarded_connect_ex  # type: ignore[method-assign]
    socket.create_connection = _guarded_create_conn  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.socket.connect = orig_connect  # type: ignore[method-assign]
        socket.socket.connect_ex = orig_connect_ex  # type: ignore[method-assign]
        socket.create_connection = orig_create_conn  # type: ignore[assignment]


def compute_sha256(path: Path) -> str:
    """Tính SHA-256 theo khối 8 MiB (chỉ đọc)."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(8 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def load_image_srgb_float(path: Path) -> np.ndarray:
    """Đọc ảnh JPG/PNG/TIFF bảo toàn 8/16-bit (không dùng PIL.Image.open) → sRGB float32 [0, 1]."""
    suffix = path.suffix.lower()
    if suffix in (".tif", ".tiff"):
        arr = tifffile.imread(str(path))
        if arr.ndim == 2:
            arr = np.repeat(arr[..., None], 3, axis=-1)
        elif arr.shape[2] >= 3:
            arr = arr[..., :3]
        if arr.dtype == np.uint16:
            return np.clip(arr.astype(np.float32) / 65535.0, 0.0, 1.0)
        if arr.dtype == np.uint8:
            return np.clip(arr.astype(np.float32) / 255.0, 0.0, 1.0)
        return np.clip(arr.astype(np.float32), 0.0, 1.0)

    # IMREAD_ANYDEPTH | IMREAD_COLOR: bảo toàn 16-bit và áp EXIF Orientation 1 lần.
    bgr = cv2.imread(str(path), cv2.IMREAD_ANYDEPTH | cv2.IMREAD_COLOR)
    if bgr is None:
        raise FileNotFoundError(f"Không đọc được ảnh: {path}")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    if rgb.dtype == np.uint16:
        return np.clip(rgb.astype(np.float32) / 65535.0, 0.0, 1.0)
    return np.clip(rgb.astype(np.float32) / 255.0, 0.0, 1.0)


def save_srgb_uint8(path: Path, rgb_srgb: np.ndarray, jpeg_quality: int = 92) -> None:
    """Lưu mảng sRGB float32 [0, 1] ra PNG hoặc JPG bằng OpenCV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    u8 = np.clip(np.round(np.nan_to_num(rgb_srgb, nan=0.0) * 255.0), 0, 255).astype(np.uint8)
    bgr = cv2.cvtColor(u8, cv2.COLOR_RGB2BGR)
    params = [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality] if path.suffix.lower() in (".jpg", ".jpeg") else []
    ok = cv2.imwrite(str(path), bgr, params)
    if not ok:
        raise OSError(f"Không ghi được ảnh ra {path}")


def save_alpha_uint16(path: Path, alpha: np.ndarray) -> None:
    """Lưu mảng alpha float32 [0, 1] ra PNG xám 16-bit bằng OpenCV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    u16 = np.clip(np.round(np.nan_to_num(alpha, nan=0.0) * 65535.0), 0, 65535).astype(np.uint16)
    ok = cv2.imwrite(str(path), u16)
    if not ok:
        raise OSError(f"Không ghi được mask alpha ra {path}")


def load_alpha_float(path: Path) -> np.ndarray:
    """Đọc mask alpha 8/16-bit (PNG/TIFF) bằng OpenCV/tifffile → float32 [0, 1]."""
    suffix = path.suffix.lower()
    if suffix in (".tif", ".tiff"):
        arr = tifffile.imread(str(path))
    else:
        arr = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if arr is None:
            raise FileNotFoundError(f"Không đọc được mask: {path}")
    if arr.ndim == 3:
        arr = arr[..., -1] if arr.shape[2] == 4 else arr[..., 0]
    if arr.dtype == np.uint16:
        return np.clip(arr.astype(np.float32) / 65535.0, 0.0, 1.0)
    if arr.dtype == np.uint8:
        return np.clip(arr.astype(np.float32) / 255.0, 0.0, 1.0)
    return np.clip(arr.astype(np.float32), 0.0, 1.0)


def resize_long_edge(img: np.ndarray, long_edge: int) -> np.ndarray:
    """Thu/phóng ảnh theo cạnh dài giữ đúng tỉ lệ."""
    h, w = img.shape[:2]
    scale = long_edge / float(max(h, w))
    nw = max(1, round(w * scale))
    nh = max(1, round(h * scale))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
    return cv2.resize(img, (nw, nh), interpolation=interp).astype(np.float32)


def resolve_sample_path(stem: str, data_dir: Path) -> Path:
    """Tìm ảnh mẫu theo stem hoặc đường dẫn tương đối trong data_dir (gồm cả thư mục con)."""
    direct = Path(stem)
    if direct.is_file():
        return direct
    rel = data_dir / stem
    if rel.is_file():
        return rel
    exts = (".jpg", ".JPG", ".jpeg", ".JPEG", ".png", ".PNG", ".tif", ".tiff")
    for ext in exts:
        p = data_dir / f"{stem}{ext}"
        if p.is_file():
            return p
    # Quét thư mục con của data_dir (bỏ qua Nền/)
    clean_stem = Path(stem).stem
    for sub in sorted(data_dir.iterdir()):
        if not sub.is_dir() or sub.name.lower() == "nền":
            continue
        for ext in exts:
            p = sub / f"{clean_stem}{ext}"
            if p.is_file():
                return p
    raise FileNotFoundError(f"Không tìm thấy ảnh mẫu '{stem}' trong {data_dir}")


def render_mask_overlay(
    rgb_srgb: np.ndarray,
    alpha: np.ndarray,
    long_edge: int = 1600,
    red_blend: float = 0.4,
    threshold: float = 0.5,
) -> np.ndarray:
    """Vẽ vùng alpha > threshold tô đỏ 40% lên ảnh gốc thu nhỏ theo cạnh dài."""
    small_rgb = resize_long_edge(np.clip(rgb_srgb.astype(np.float32), 0.0, 1.0), long_edge)
    sh, sw = small_rgb.shape[:2]
    small_a = cv2.resize(
        np.clip(alpha.astype(np.float32), 0.0, 1.0), (sw, sh), interpolation=cv2.INTER_AREA
    )
    out = small_rgb.copy()
    mask = small_a > threshold
    red = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    out[mask] = (1.0 - red_blend) * out[mask] + red_blend * red
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def render_person_props_overlay(
    rgb_srgb: np.ndarray,
    alpha_person: np.ndarray,
    alpha_final: np.ndarray,
    long_edge: int = 1600,
    blend: float = 0.42,
    threshold: float = 0.5,
    shadow_map: np.ndarray | None = None,
    shadow_threshold: float = 0.1,
) -> np.ndarray:
    """Vẽ overlay phân biệt màu: đỏ = người, xanh lá = đạo cụ, xanh dương = bóng."""
    small_rgb = resize_long_edge(np.clip(rgb_srgb.astype(np.float32), 0.0, 1.0), long_edge)
    sh, sw = small_rgb.shape[:2]
    a_p = cv2.resize(
        np.clip(alpha_person.astype(np.float32), 0.0, 1.0), (sw, sh), interpolation=cv2.INTER_AREA
    )
    a_f = cv2.resize(
        np.clip(alpha_final.astype(np.float32), 0.0, 1.0), (sw, sh), interpolation=cv2.INTER_AREA
    )
    out = small_rgb.copy()
    person_mask = a_p > threshold
    prop_only_mask = (a_f > threshold) & (~person_mask)
    red = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    green = np.array([0.0, 0.85, 0.25], dtype=np.float32)
    blue = np.array([0.10, 0.45, 1.0], dtype=np.float32)
    if shadow_map is not None:
        s_small = cv2.resize(
            np.clip(shadow_map.astype(np.float32), 0.0, 1.0), (sw, sh), interpolation=cv2.INTER_AREA
        )
        shadow_mask = (s_small > shadow_threshold) & (~person_mask) & (~prop_only_mask)
        out[shadow_mask] = (1.0 - blend) * out[shadow_mask] + blend * blue
    out[person_mask] = (1.0 - blend) * out[person_mask] + blend * red
    out[prop_only_mask] = (1.0 - blend) * out[prop_only_mask] + blend * green
    return np.clip(out, 0.0, 1.0).astype(np.float32)


PROP_MASK_SOURCE_HEURISTIC = "heuristic"
PROP_MASK_SOURCE_SAM = "sam"
PROP_MASK_SOURCE_HYBRID = "hybrid"
PROP_MASK_SOURCE_HYBRID_H = "hybrid_h"
PROP_MASK_SOURCE_HYBRID_I = "hybrid_i"
PROP_MASK_SOURCES = (
    PROP_MASK_SOURCE_HEURISTIC,
    PROP_MASK_SOURCE_SAM,
    PROP_MASK_SOURCE_HYBRID,
    PROP_MASK_SOURCE_HYBRID_H,
    PROP_MASK_SOURCE_HYBRID_I,
)


def _estimate_person_and_props_impl(
    rgb_srgb: np.ndarray,
    alpha_person: np.ndarray,
    sat_threshold: float = 0.08,
    luma_ratio_threshold: float = 0.55,
    min_prop_area_ratio: float = 0.003,
    person_dilate_px: int = 15,
    feather_sigma: float = 1.5,
    max_work_dim: int = 1024,
    shadow_luma_min: float = 0.20,
    drop_tall_side_props: bool = False,
    tall_side_min_height_ratio: float = 0.60,
    flat_floor_tex_max: float = 4.5,
    flat_floor_ring_ratio_min: float = 0.50,
    flat_floor_luma_min: float = 0.55,
    flat_floor_person_pad_px: int = 3,
    hole_max_bg_ratio: float = 0.15,
    include_work_maps: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, Any]] | dict[str, Any]:
    """Lõi ước lượng mask người + đạo cụ + bản đồ bóng M0-01E (hỗ trợ xuất bản đồ cỡ 1024 cho M0-01F)."""
    h, w = rgb_srgb.shape[:2]
    a_person_full = np.clip(np.nan_to_num(alpha_person.astype(np.float32), nan=0.0), 0.0, 1.0)
    if a_person_full.shape[:2] != (h, w):
        a_person_full = cv2.resize(a_person_full, (w, h), interpolation=cv2.INTER_LINEAR).astype(
            np.float32
        )

    max_dim = max(h, w)
    work_scale = min(1.0, float(max_work_dim) / float(max_dim))
    wh = max(16, round(h * work_scale))
    ww = max(16, round(w * work_scale))
    if work_scale < 1.0:
        small = cv2.resize(rgb_srgb.astype(np.float32), (ww, wh), interpolation=cv2.INTER_AREA)
        a_p_small = cv2.resize(a_person_full, (ww, wh), interpolation=cv2.INTER_AREA)
    else:
        small = rgb_srgb.astype(np.float32)
        a_p_small = a_person_full

    small = np.clip(small, 0.0, 1.0)
    luma = _rgb_to_luma(small)

    # Fit trường trắng bậc 2 trên pixel alpha_person < 0.05 và sáng (>= phân vị 35)
    yy, xx = np.mgrid[0:wh, 0:ww]
    yn = (yy / max(wh - 1, 1) * 2.0 - 1.0).astype(np.float32)
    xn = (xx / max(ww - 1, 1) * 2.0 - 1.0).astype(np.float32)

    bg_pool = a_p_small < 0.05
    if int(bg_pool.sum()) >= 20:
        bright_cut = float(np.percentile(luma[bg_pool], 35))
        fit_mask = bg_pool & (luma >= bright_cut)
        if int(fit_mask.sum()) < 20:
            fit_mask = bg_pool
    else:
        fit_mask = luma >= float(np.percentile(luma, 80))
        if int(fit_mask.sum()) < 20:
            fit_mask = np.ones((wh, ww), dtype=bool)

    xf = xn[fit_mask]
    yf = yn[fit_mask]
    design = np.stack([np.ones_like(xf), xf, yf, xf * xf, xf * yf, yf * yf], axis=-1)
    white_field = np.empty_like(small)
    full_basis = (np.ones_like(xn), xn, yn, xn * xn, xn * yn, yn * yn)
    for c in range(3):
        coeffs, *_ = np.linalg.lstsq(design, small[fit_mask, c], rcond=None)
        plane = sum(float(coeffs[i]) * full_basis[i] for i in range(6))
        white_field[..., c] = np.clip(plane, 0.0, 1.0)

    luma_w = np.maximum(_rgb_to_luma(white_field), 1e-4)
    # Chuẩn hoá theo trường trắng W để ánh sáng đèn studio ngả ấm/lạnh trên phông không bị nhận nhầm là đạo cụ
    wb = small / np.maximum(white_field, 0.05)
    sat = wb.max(axis=-1) - wb.min(axis=-1)
    luma_ratio = luma / luma_w

    person_bin = a_p_small > 0.5
    # Phán theo màu từng pixel (không flood-fill): tách phông sáng và bóng sàn xám trung tính
    neutral = sat < sat_threshold
    is_bg = neutral & (luma_ratio >= luma_ratio_threshold)
    is_shadow = neutral & (luma_ratio >= shadow_luma_min) & (luma_ratio < luma_ratio_threshold)
    cand_raw = ~(is_bg | is_shadow)

    # Bước bỏ sàn sáng phẳng hơi ngả màu (ở độ phân giải làm việc, trước open/close)
    gray_255 = (luma * 255.0).astype(np.float32)
    mean_g = cv2.boxFilter(
        gray_255, cv2.CV_32F, (7, 7), normalize=True, borderType=cv2.BORDER_REFLECT
    )
    mean_gg = cv2.boxFilter(
        gray_255 * gray_255, cv2.CV_32F, (7, 7), normalize=True, borderType=cv2.BORDER_REFLECT
    )
    tex = np.sqrt(np.maximum(mean_gg - mean_g * mean_g, 0.0))

    dropped_flat_floor = np.zeros((wh, ww), dtype=bool)
    dropped_flat_floor_count = 0
    dropped_flat_floor_px = 0
    if flat_floor_tex_max > 0.0:
        flat_cand = (
            cand_raw
            & (~person_bin)
            & (luma_ratio >= flat_floor_luma_min)
            & (tex < flat_floor_tex_max)
        )
        if bool(flat_cand.any()):
            bg_or_flat = is_bg | is_shadow | flat_cand
            k_ring = np.ones((3, 3), dtype=np.uint8)
            if flat_floor_person_pad_px > 0:
                k_p_pad = np.ones(
                    (2 * flat_floor_person_pad_px + 1, 2 * flat_floor_person_pad_px + 1),
                    dtype=np.uint8,
                )
                person_ring_excl = (
                    cv2.dilate((a_p_small > 0.03).astype(np.uint8), k_p_pad) > 0
                ) | person_bin
            else:
                person_ring_excl = person_bin
            n_flat, flat_labels, flat_stats, _ = cv2.connectedComponentsWithStats(
                flat_cand.astype(np.uint8), connectivity=8
            )
            for f_idx in range(1, n_flat):
                fx = int(flat_stats[f_idx, cv2.CC_STAT_LEFT])
                fy = int(flat_stats[f_idx, cv2.CC_STAT_TOP])
                fw = int(flat_stats[f_idx, cv2.CC_STAT_WIDTH])
                fh = int(flat_stats[f_idx, cv2.CC_STAT_HEIGHT])
                f_area = int(flat_stats[f_idx, cv2.CC_STAT_AREA])
                y0 = max(0, fy - 1)
                y1 = min(wh, fy + fh + 1)
                x0 = max(0, fx - 1)
                x1 = min(ww, fx + fw + 1)
                sub_comp = flat_labels[y0:y1, x0:x1] == f_idx
                sub_ring = (cv2.dilate(sub_comp.astype(np.uint8), k_ring) > 0) & (~sub_comp)
                sub_ring_rem = sub_ring & (~person_ring_excl[y0:y1, x0:x1])
                rem_cnt = int(sub_ring_rem.sum())
                drop_this = False
                if rem_cnt > 0:
                    bg_cnt = int((sub_ring_rem & bg_or_flat[y0:y1, x0:x1]).sum())
                    if (float(bg_cnt) / float(rem_cnt)) >= flat_floor_ring_ratio_min:
                        drop_this = True
                elif f_area >= 16:
                    # Hốc phông phẳng sáng bị bao kín hoàn toàn bởi thân váy/dải voan mờ
                    comp_lr_med = float(np.median(luma_ratio[y0:y1, x0:x1][sub_comp]))
                    comp_tex_med = float(np.median(tex[y0:y1, x0:x1][sub_comp]))
                    comp_sat_med = float(np.median(sat[y0:y1, x0:x1][sub_comp]))
                    if comp_lr_med >= 0.70 and comp_tex_med < 2.8 and comp_sat_med < 0.18:
                        drop_this = True
                if drop_this:
                    dropped_flat_floor[y0:y1, x0:x1] |= sub_comp
                    dropped_flat_floor_count += 1
                    dropped_flat_floor_px += f_area

    cand_u8 = (cand_raw & (~dropped_flat_floor)).astype(np.uint8) * 255

    k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    cand_u8 = cv2.morphologyEx(cand_u8, cv2.MORPH_OPEN, k_open)
    cand_u8 = cv2.morphologyEx(cand_u8, cv2.MORPH_CLOSE, k_close)

    strip_h = min(3, wh)
    strip_w = min(3, ww)
    person_touches_top = bool(person_bin[:strip_h, :].any())
    cand_outside = (cand_u8 > 0) & (~person_bin)

    k_dil = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (2 * person_dilate_px + 1, 2 * person_dilate_px + 1)
    )
    person_dilated = cv2.dilate(person_bin.astype(np.uint8), k_dil) > 0

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
        cand_outside.astype(np.uint8), connectivity=8
    )
    total_work_pixels = wh * ww
    min_area_px = max(1, round(min_prop_area_ratio * total_work_pixels))

    kept_prop_bin = np.zeros((wh, ww), dtype=bool)
    kept_count = 0
    dropped_count = 0
    dropped_top_count = 0
    dropped_side_count = 0
    kept_area_px = 0
    dropped_area_px = 0

    for idx in range(1, num_labels):
        area = int(stats[idx, cv2.CC_STAT_AREA])
        comp = labels == idx
        touches_person = bool((comp & person_dilated).any())
        touches_bottom = bool(comp[-strip_h:, :].any())
        if not (area >= min_area_px and (touches_person or touches_bottom)):
            dropped_count += 1
            dropped_area_px += area
            continue

        touches_top = bool(comp[:strip_h, :].any())
        if touches_top and not person_touches_top:
            dropped_count += 1
            dropped_top_count += 1
            dropped_area_px += area
            continue

        if drop_tall_side_props:
            touches_side = bool(comp[:, :strip_w].any() or comp[:, -strip_w:].any())
            comp_h = int(stats[idx, cv2.CC_STAT_HEIGHT])
            if touches_side and comp_h >= tall_side_min_height_ratio * float(wh):
                dropped_count += 1
                dropped_side_count += 1
                dropped_area_px += area
                continue

        # Loại hốc phông sáng phẳng bị kẹp giữa váy/voan còn lọt qua bước pixel (đạo cụ thật có vân tex >> 3)
        if flat_floor_tex_max > 0.0:
            comp_lr_med = float(np.median(luma_ratio[comp]))
            comp_tex_med = float(np.median(tex[comp]))
            if comp_lr_med >= 0.65 and comp_tex_med < 3.0:
                dropped_flat_floor |= comp
                dropped_flat_floor_count += 1
                dropped_flat_floor_px += area
                dropped_count += 1
                dropped_area_px += area
                continue

        kept_prop_bin |= comp
        kept_count += 1
        kept_area_px += area

    # Lấp lỗ kín bên trong từng thành phần đạo cụ giữ nếu tỉ lệ phông sáng trong lỗ < hole_max_bg_ratio
    filled_holes_bin = np.zeros((wh, ww), dtype=bool)
    filled_holes_count = 0
    filled_holes_px = 0
    if kept_count > 0 and hole_max_bg_ratio > 0.0:
        is_bg_for_holes = is_bg | dropped_flat_floor
        n_kept, kept_labels, kept_stats, _ = cv2.connectedComponentsWithStats(
            kept_prop_bin.astype(np.uint8), connectivity=8
        )
        for k_idx in range(1, n_kept):
            kx = int(kept_stats[k_idx, cv2.CC_STAT_LEFT])
            ky = int(kept_stats[k_idx, cv2.CC_STAT_TOP])
            kw = int(kept_stats[k_idx, cv2.CC_STAT_WIDTH])
            kh = int(kept_stats[k_idx, cv2.CC_STAT_HEIGHT])
            comp_sub = kept_labels[ky : ky + kh, kx : kx + kw] == k_idx
            padded = np.zeros((kh + 2, kw + 2), dtype=np.uint8)
            padded[1:-1, 1:-1] = comp_sub.astype(np.uint8)
            inv = (padded == 0).astype(np.uint8)
            n_inv, inv_labels, inv_stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
            ext_label = int(inv_labels[0, 0])
            inner_inv = inv_labels[1:-1, 1:-1]
            bg_sub = is_bg_for_holes[ky : ky + kh, kx : kx + kw]
            person_sub = person_bin[ky : ky + kh, kx : kx + kw]
            for h_idx in range(1, n_inv):
                if h_idx == ext_label:
                    continue
                hole_area = int(inv_stats[h_idx, cv2.CC_STAT_AREA])
                if hole_area <= 0:
                    continue
                hole_sub = inner_inv == h_idx
                bg_cnt = int((hole_sub & bg_sub).sum())
                if (float(bg_cnt) / float(hole_area)) < hole_max_bg_ratio:
                    new_fill = (
                        hole_sub
                        & (~person_sub)
                        & (~kept_prop_bin[ky : ky + kh, kx : kx + kw])
                    )
                    fill_cnt = int(new_fill.sum())
                    if fill_cnt > 0:
                        kept_prop_bin[ky : ky + kh, kx : kx + kw] |= new_fill
                        filled_holes_bin[ky : ky + kh, kx : kx + kw] |= new_fill
                        filled_holes_count += 1
                        filled_holes_px += fill_cnt
        kept_area_px = int(kept_prop_bin.sum())

    if kept_count > 0:
        # Đệm 2 px vào trong vùng người tại điểm tiếp xúc để không tạo rãnh mờ ở mối nối
        k_seam = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        core_prop = kept_prop_bin | ((cv2.dilate(kept_prop_bin.astype(np.uint8), k_seam) > 0) & person_bin)
        prop_for_blur = core_prop.astype(np.float32)
        if feather_sigma > 0.0:
            gf_rad = max(1, round(feather_sigma * 1.5))
            alpha_prop_small = guided_filter_gray_guide(luma, prop_for_blur, radius=gf_rad, eps=1e-3)
            # Chặn biên mờ tràn sang vùng phông sáng ngoài vành 1 px của đạo cụ
            near_prop = cv2.dilate(core_prop.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
            bg_bleed = (is_bg | dropped_flat_floor) & (~near_prop)
            alpha_prop_small[bg_bleed] = 0.0
        else:
            alpha_prop_small = prop_for_blur
        alpha_prop_small = np.clip(alpha_prop_small, 0.0, 1.0).astype(np.float32)
    else:
        alpha_prop_small = np.zeros((wh, ww), dtype=np.float32)

    shadow_region = (is_shadow | dropped_flat_floor) & (~person_bin) & (~kept_prop_bin)
    shadow_raw = np.where(shadow_region, np.clip(1.0 - luma_ratio, 0.0, 1.0), 0.0).astype(
        np.float32
    )
    if bool(shadow_region.any()) and feather_sigma > 0.0:
        shadow_small = np.clip(
            cv2.GaussianBlur(shadow_raw, (0, 0), sigmaX=feather_sigma), 0.0, 1.0
        ).astype(np.float32)
    else:
        shadow_small = shadow_raw
    if bool(filled_holes_bin.any()):
        shadow_small[filled_holes_bin] = 0.0

    if work_scale < 1.0:
        alpha_prop_full = np.clip(
            cv2.resize(alpha_prop_small, (w, h), interpolation=cv2.INTER_LINEAR), 0.0, 1.0
        ).astype(np.float32)
        shadow_map_full = np.clip(
            cv2.resize(shadow_small, (w, h), interpolation=cv2.INTER_LINEAR), 0.0, 1.0
        ).astype(np.float32)
        if bool(filled_holes_bin.any()):
            filled_full = (
                cv2.resize(
                    filled_holes_bin.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST
                )
                > 0
            )
            shadow_map_full[filled_full] = 0.0
    else:
        alpha_prop_full = alpha_prop_small
        shadow_map_full = shadow_small

    alpha_final = np.maximum(a_person_full, alpha_prop_full).astype(np.float32)
    person_area_pct = float(person_bin.sum()) / float(total_work_pixels) * 100.0
    prop_area_pct = float(kept_area_px) / float(total_work_pixels) * 100.0
    dropped_area_pct = float(dropped_area_px) / float(total_work_pixels) * 100.0
    shadow_area_pct = float(shadow_region.sum()) / float(total_work_pixels) * 100.0
    dropped_flat_floor_pct = float(dropped_flat_floor_px) / float(total_work_pixels) * 100.0
    filled_holes_pct = float(filled_holes_px) / float(total_work_pixels) * 100.0

    info: dict[str, Any] = {
        "work_size": [ww, wh],
        "white_field_mean_luma": round(float(luma_w.mean()), 4),
        "kept_prop_components": kept_count,
        "dropped_prop_components": dropped_count,
        "dropped_top_edge_components": dropped_top_count,
        "dropped_side_edge_components": dropped_side_count,
        "dropped_flat_floor_components": dropped_flat_floor_count,
        "dropped_flat_floor_area_pct": round(dropped_flat_floor_pct, 3),
        "filled_holes_count": filled_holes_count,
        "filled_holes_area_pct": round(filled_holes_pct, 3),
        "side_edge_rule_enabled": bool(drop_tall_side_props),
        "person_touches_top": person_touches_top,
        "prop_area_pct": round(prop_area_pct, 3),
        "dropped_prop_area_pct": round(dropped_area_pct, 3),
        "shadow_area_pct": round(shadow_area_pct, 3),
        "person_area_pct": round(person_area_pct, 3),
        "sat_threshold": sat_threshold,
        "luma_ratio_threshold": luma_ratio_threshold,
        "shadow_luma_min": shadow_luma_min,
        "flat_floor_luma_min": flat_floor_luma_min,
        "flat_floor_tex_max": flat_floor_tex_max,
        "flat_floor_ring_ratio_min": flat_floor_ring_ratio_min,
        "flat_floor_person_pad_px": flat_floor_person_pad_px,
        "hole_max_bg_ratio": hole_max_bg_ratio,
        "min_prop_area_ratio": min_prop_area_ratio,
        "person_dilate_px": person_dilate_px,
    }
    if not include_work_maps:
        return alpha_final, alpha_prop_full, shadow_map_full, info

    return {
        "alpha_final": alpha_final,
        "alpha_prop": alpha_prop_full,
        "shadow_map": shadow_map_full,
        "prop_info": info,
        "work_scale": float(work_scale),
        "small_rgb": small,
        "luma": luma,
        "luma_ratio": luma_ratio,
        "sat_wb": sat,
        "tex": tex,
        "a_person_work": a_p_small.astype(np.float32),
        "alpha_prop_work": alpha_prop_small,
        "is_bg": is_bg,
        "is_shadow": is_shadow,
        "flat_floor": dropped_flat_floor,
        "filled_holes": filled_holes_bin,
        "floor_or_bg_mask": is_bg | is_shadow | dropped_flat_floor,
    }


def estimate_person_and_props_mask(
    rgb_srgb: np.ndarray,
    alpha_person: np.ndarray,
    sat_threshold: float = 0.08,
    luma_ratio_threshold: float = 0.55,
    min_prop_area_ratio: float = 0.003,
    person_dilate_px: int = 15,
    feather_sigma: float = 1.5,
    max_work_dim: int = 1024,
    shadow_luma_min: float = 0.20,
    drop_tall_side_props: bool = False,
    tall_side_min_height_ratio: float = 0.60,
    flat_floor_tex_max: float = 4.5,
    flat_floor_ring_ratio_min: float = 0.50,
    flat_floor_luma_min: float = 0.55,
    flat_floor_person_pad_px: int = 3,
    hole_max_bg_ratio: float = 0.15,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
    """Tạo mask người + đạo cụ và bản đồ bóng riêng theo quy tắc M0-01E."""
    res = _estimate_person_and_props_impl(
        rgb_srgb=rgb_srgb,
        alpha_person=alpha_person,
        sat_threshold=sat_threshold,
        luma_ratio_threshold=luma_ratio_threshold,
        min_prop_area_ratio=min_prop_area_ratio,
        person_dilate_px=person_dilate_px,
        feather_sigma=feather_sigma,
        max_work_dim=max_work_dim,
        shadow_luma_min=shadow_luma_min,
        drop_tall_side_props=drop_tall_side_props,
        tall_side_min_height_ratio=tall_side_min_height_ratio,
        flat_floor_tex_max=flat_floor_tex_max,
        flat_floor_ring_ratio_min=flat_floor_ring_ratio_min,
        flat_floor_luma_min=flat_floor_luma_min,
        flat_floor_person_pad_px=flat_floor_person_pad_px,
        hole_max_bg_ratio=hole_max_bg_ratio,
        include_work_maps=False,
    )
    assert isinstance(res, tuple)
    return res


def compute_m0_01e_work_maps(
    rgb_srgb: np.ndarray,
    alpha_person: np.ndarray,
    sat_threshold: float = 0.08,
    luma_ratio_threshold: float = 0.55,
    min_prop_area_ratio: float = 0.003,
    person_dilate_px: int = 15,
    feather_sigma: float = 1.5,
    max_work_dim: int = 1024,
    shadow_luma_min: float = 0.20,
    drop_tall_side_props: bool = False,
    tall_side_min_height_ratio: float = 0.60,
    flat_floor_tex_max: float = 4.5,
    flat_floor_ring_ratio_min: float = 0.50,
    flat_floor_luma_min: float = 0.55,
    flat_floor_person_pad_px: int = 3,
    hole_max_bg_ratio: float = 0.15,
) -> dict[str, Any]:
    """Tính mask M0-01E kèm các bản đồ trung gian ở độ phân giải 1024 để sinh gợi ý SAM (M0-01F)."""
    res = _estimate_person_and_props_impl(
        rgb_srgb=rgb_srgb,
        alpha_person=alpha_person,
        sat_threshold=sat_threshold,
        luma_ratio_threshold=luma_ratio_threshold,
        min_prop_area_ratio=min_prop_area_ratio,
        person_dilate_px=person_dilate_px,
        feather_sigma=feather_sigma,
        max_work_dim=max_work_dim,
        shadow_luma_min=shadow_luma_min,
        drop_tall_side_props=drop_tall_side_props,
        tall_side_min_height_ratio=tall_side_min_height_ratio,
        flat_floor_tex_max=flat_floor_tex_max,
        flat_floor_ring_ratio_min=flat_floor_ring_ratio_min,
        flat_floor_luma_min=flat_floor_luma_min,
        flat_floor_person_pad_px=flat_floor_person_pad_px,
        hole_max_bg_ratio=hole_max_bg_ratio,
        include_work_maps=True,
    )
    assert isinstance(res, dict)
    return res


FRAMING_FULL = "full"
FRAMING_THREE_QUARTER = "three_quarter"
FRAMING_HALF = "half"
FRAMING_CLOSEUP = "closeup"
FRAMING_CHOICES = ("auto", FRAMING_FULL, FRAMING_THREE_QUARTER, FRAMING_HALF, FRAMING_CLOSEUP)

DEFAULT_ZOOM_TABLE: dict[str, float] = {
    FRAMING_FULL: 1.00,
    FRAMING_THREE_QUARTER: 1.15,
    FRAMING_HALF: 1.30,
    FRAMING_CLOSEUP: 1.50,
}

DEFAULT_BLUR_RATIO_TABLE: dict[str, float] = {
    FRAMING_FULL: 0.0,
    FRAMING_THREE_QUARTER: 0.004,
    FRAMING_HALF: 0.008,
    FRAMING_CLOSEUP: 0.014,
}


INITIAL_FACE_RATIO_THRESHOLDS: dict[str, float] = {
    FRAMING_FULL: 0.07,
    FRAMING_THREE_QUARTER: 0.10,
    FRAMING_HALF: 0.15,
}

# Ngưỡng hiệu chỉnh từ số đo thực tế 6 ảnh (M0-01D): tách đều 4 nhóm
# full [0.0625..0.0762] | three_quarter [0.1523] | half [0.2344] | closeup [0.2461..0.2852]
DEFAULT_FACE_RATIO_THRESHOLDS: dict[str, float] = {
    FRAMING_FULL: 0.11,
    FRAMING_THREE_QUARTER: 0.19,
    FRAMING_HALF: 0.24,
}


def detect_face_in_person(
    rgb_srgb: np.ndarray,
    alpha_person: np.ndarray,
    max_work_dim: int = 1024,
    scale_factor: float = 1.1,
    min_neighbors: int = 5,
    min_size_ratio: float = 0.03,
    use_profile_fallback: bool = True,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Nhận diện khuôn mặt bằng OpenCV Haar trong vùng `alpha_person > threshold`."""
    h, w = rgb_srgb.shape[:2]
    max_dim = max(h, w)
    work_scale = min(1.0, float(max_work_dim) / float(max(max_dim, 1)))
    ww = max(16, round(w * work_scale))
    wh = max(16, round(h * work_scale))

    if work_scale < 1.0:
        small = cv2.resize(rgb_srgb.astype(np.float32), (ww, wh), interpolation=cv2.INTER_AREA)
        a_p_small = cv2.resize(alpha_person.astype(np.float32), (ww, wh), interpolation=cv2.INTER_AREA)
    else:
        small = rgb_srgb.astype(np.float32)
        a_p_small = alpha_person.astype(np.float32)
    if a_p_small.shape[:2] != (wh, ww):
        a_p_small = cv2.resize(a_p_small, (ww, wh), interpolation=cv2.INTER_AREA)

    u8_rgb = np.clip(np.round(np.clip(small, 0.0, 1.0) * 255.0), 0, 255).astype(np.uint8)
    gray = cv2.cvtColor(u8_rgb, cv2.COLOR_RGB2GRAY)
    eq = cv2.equalizeHist(gray)
    min_sz = max(8, round(min_size_ratio * float(wh)))

    def _run_cascade(xml_name: str, img_gray: np.ndarray, flipped: bool) -> list[tuple[int, int, int, int]]:
        cascade_path = cv2.data.haarcascades + xml_name
        clf = cv2.CascadeClassifier(cascade_path)
        if clf.empty():
            return []
        rects = clf.detectMultiScale(
            img_gray,
            scaleFactor=scale_factor,
            minNeighbors=min_neighbors,
            minSize=(min_sz, min_sz),
        )
        valid: list[tuple[int, int, int, int]] = []
        for x, y, fw, fh in rects:
            ix, iy, ifw, ifh = int(x), int(y), int(fw), int(fh)
            if flipped:
                ix = ww - (ix + ifw)
            cx = min(ww - 1, max(0, round(ix + ifw / 2.0)))
            cy = min(wh - 1, max(0, round(iy + ifh / 2.0)))
            if float(a_p_small[cy, cx]) > threshold:
                valid.append((ix, iy, ifw, ifh))
        return valid

    candidates = _run_cascade("haarcascade_frontalface_default.xml", eq, flipped=False)
    source: str | None = "face_haar_frontal" if candidates else None

    if not candidates and use_profile_fallback:
        prof = _run_cascade("haarcascade_profileface.xml", eq, flipped=False)
        prof_flip = _run_cascade("haarcascade_profileface.xml", cv2.flip(eq, 1), flipped=True)
        candidates = prof + prof_flip
        if candidates:
            source = "face_haar_profile"

    if not candidates:
        return {
            "found": False,
            "source": None,
            "face_ratio": None,
            "bbox_work_xywh": None,
            "work_size": [ww, wh],
            "num_candidates": 0,
        }

    best = max(candidates, key=lambda box: box[2] * box[3])
    face_ratio = float(best[3]) / float(max(wh, 1))
    return {
        "found": True,
        "source": source,
        "face_ratio": round(face_ratio, 4),
        "bbox_work_xywh": list(best),
        "work_size": [ww, wh],
        "num_candidates": len(candidates),
    }


def render_face_detection_preview(
    rgb_srgb: np.ndarray,
    face_info: dict[str, Any] | None,
    framing_info: dict[str, Any],
    long_edge: int = 1024,
) -> np.ndarray:
    """Vẽ khung khuôn mặt Haar và nhãn cỡ cảnh lên ảnh mẫu thu nhỏ."""
    small = resize_long_edge(np.clip(rgb_srgb.astype(np.float32), 0.0, 1.0), long_edge)
    sh, sw = small.shape[:2]
    canvas = np.clip(np.round(small * 255.0), 0, 255).astype(np.uint8)

    if face_info and face_info.get("found") and face_info.get("bbox_work_xywh"):
        work_w, work_h = face_info.get("work_size", [sw, sh])
        sx = float(sw) / float(max(work_w, 1))
        sy = float(sh) / float(max(work_h, 1))
        bx, by, bw, bh = face_info["bbox_work_xywh"]
        x0 = round(bx * sx)
        y0 = round(by * sy)
        x1 = round((bx + bw) * sx)
        y1 = round((by + bh) * sy)
        cv2.rectangle(canvas, (x0, y0), (x1, y1), (34, 211, 238), 3)

    fr = framing_info.get("face_ratio")
    fr_str = f"{fr:.4f}" if fr is not None else "None"
    label = f"{framing_info.get('framing')} | {framing_info.get('framing_source')} | fr={fr_str}"
    cv2.rectangle(canvas, (0, 0), (sw, 40), (24, 24, 27), -1)
    cv2.putText(canvas, label, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (244, 244, 245), 2, cv2.LINE_AA)
    return canvas.astype(np.float32) / 255.0


FRAMING_MODE_CONTINUOUS = "continuous"
FRAMING_MODE_BUCKETS = "buckets"
FRAMING_MODES = (FRAMING_MODE_CONTINUOUS, FRAMING_MODE_BUCKETS)

# Mốc nội suy liên tục (face_ratio, zoom z, blur_ratio r/H_nền) lấy từ bảng M0-01C
DEFAULT_FRAMING_ANCHORS: tuple[tuple[float, float, float], ...] = (
    (0.07, 1.00, 0.000),
    (0.15, 1.15, 0.004),
    (0.23, 1.30, 0.008),
    (0.29, 1.50, 0.014),
)


def interpolate_framing_bokeh(
    face_ratio: float,
    anchors: Sequence[tuple[float, float, float]] = DEFAULT_FRAMING_ANCHORS,
) -> tuple[float, float]:
    """Nội suy tuyến tính từng đoạn (z, r/H_nền) theo face_ratio, chặn ở hai đầu."""
    if len(anchors) < 2:
        raise ValueError("Cần ít nhất 2 mốc nội suy framing_anchors.")
    ordered = sorted((float(fr), float(z), float(br)) for fr, z, br in anchors)
    xs = np.array([item[0] for item in ordered], dtype=np.float64)
    if bool(np.any(np.diff(xs) <= 0.0)):
        raise ValueError(f"Các mốc face_ratio phải tăng nghiêm ngặt, nhận: {xs.tolist()}")
    zs = np.array([item[1] for item in ordered], dtype=np.float64)
    rs = np.array([item[2] for item in ordered], dtype=np.float64)
    z_val = float(np.interp(float(face_ratio), xs, zs))
    r_val = float(np.interp(float(face_ratio), xs, rs))
    return z_val, r_val


def _classify_by_face_ratio(
    face_ratio: float,
    full_max: float,
    tq_max: float,
    half_max: float,
) -> str:
    if face_ratio < full_max:
        return FRAMING_FULL
    if face_ratio < tq_max:
        return FRAMING_THREE_QUARTER
    if face_ratio < half_max:
        return FRAMING_HALF
    return FRAMING_CLOSEUP


def classify_framing(
    alpha: np.ndarray,
    override: str = "auto",
    tq_max_ratio: float = 0.17,
    half_max_ratio: float = 0.26,
    shoulder_width_mult: float = 1.6,
    ref_offset_ratio: float = 0.05,
    threshold: float = 0.5,
    rgb_srgb: np.ndarray | None = None,
    face_ratio_override: float | None = None,
    face_full_max_ratio: float = DEFAULT_FACE_RATIO_THRESHOLDS[FRAMING_FULL],
    face_tq_max_ratio: float = DEFAULT_FACE_RATIO_THRESHOLDS[FRAMING_THREE_QUARTER],
    face_half_max_ratio: float = DEFAULT_FACE_RATIO_THRESHOLDS[FRAMING_HALF],
    use_profile_fallback: bool = True,
    alpha_person: np.ndarray | None = None,
    cut_edges: Sequence[str] | None = None,
    framing_mode: str = FRAMING_MODE_CONTINUOUS,
    anchors: Sequence[tuple[float, float, float]] = DEFAULT_FRAMING_ANCHORS,
    zoom_table: dict[str, float] | None = None,
    blur_table: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Phân loại cỡ cảnh và tính (z, r/H) liên tục theo khuôn mặt Haar trên cùng α_final."""
    if override not in FRAMING_CHOICES:
        raise ValueError(f"Cỡ cảnh không hợp lệ: {override} (chọn trong {FRAMING_CHOICES})")
    if framing_mode not in FRAMING_MODES:
        raise ValueError(
            f"Chế độ framing_mode không hợp lệ: {framing_mode} (chọn trong {FRAMING_MODES})"
        )

    z_tbl = DEFAULT_ZOOM_TABLE if zoom_table is None else zoom_table
    b_tbl = DEFAULT_BLUR_RATIO_TABLE if blur_table is None else blur_table

    h, _ = alpha.shape[:2]
    resolved_edges = (
        tuple(cut_edges)
        if cut_edges is not None
        else detect_cut_edges(alpha, threshold=threshold)[0]
    )
    fg_final = alpha > threshold
    person_mask = alpha if alpha_person is None else alpha_person
    fg_person = person_mask > threshold
    if not bool(fg_person.any()):
        fg_person = fg_final
    row_counts = fg_person.sum(axis=1)
    nonzero_rows = np.nonzero(row_counts > 0)[0]

    head_ratio: float | None = None
    y_top: int | None = None
    y_ref: int | None = None
    y_shoulder: int | None = None
    ref_width: int | None = None

    face_detection: dict[str, Any] | None = None
    face_ratio: float | None = None
    face_source: str | None = None
    if face_ratio_override is not None:
        face_ratio = float(face_ratio_override)
        face_source = "face_ratio_override"
    elif rgb_srgb is not None:
        face_detection = detect_face_in_person(
            rgb_srgb,
            person_mask,
            use_profile_fallback=use_profile_fallback,
            threshold=threshold,
        )
        if face_detection.get("found"):
            face_ratio = float(face_detection["face_ratio"])
            face_source = str(face_detection["source"])

    if not bool(fg_final.any()) or nonzero_rows.size == 0:
        detected = FRAMING_FULL
        framing_source = "empty_mask"
    else:
        y_top = int(nonzero_rows[0])
        y_bot = int(nonzero_rows[-1])
        if EDGE_BOTTOM in resolved_edges:
            y_ref = min(y_bot, y_top + max(1, round(ref_offset_ratio * float(h))))
            # Lấy trung vị 5 hàng quanh y_ref để tránh nhiễu 1 hàng đơn lẻ ở chỏm tóc
            r0 = max(y_top, y_ref - 2)
            r1 = min(y_bot + 1, y_ref + 3)
            ref_width = max(1, round(float(np.median(row_counts[r0:r1]))))
            target_w = shoulder_width_mult * float(ref_width)

            below = np.nonzero(row_counts[y_ref:] > target_w)[0]
            y_shoulder = int(y_ref + below[0]) if below.size > 0 else y_bot
            head_ratio = float(y_shoulder - y_top) / float(max(h, 1))

        if EDGE_BOTTOM not in resolved_edges:
            detected = FRAMING_FULL
            framing_source = "no_bottom_cut"
        elif face_ratio is not None:
            detected = _classify_by_face_ratio(
                face_ratio, face_full_max_ratio, face_tq_max_ratio, face_half_max_ratio
            )
            framing_source = str(face_source)
        else:
            assert head_ratio is not None
            if head_ratio < tq_max_ratio:
                detected = FRAMING_THREE_QUARTER
            elif head_ratio < half_max_ratio:
                detected = FRAMING_HALF
            else:
                detected = FRAMING_CLOSEUP
            framing_source = "head_ratio"

    detected_initial: str | None = None
    if not bool(fg_final.any()) or nonzero_rows.size == 0 or EDGE_BOTTOM not in resolved_edges:
        detected_initial = FRAMING_FULL
    elif face_ratio is not None:
        detected_initial = _classify_by_face_ratio(
            face_ratio,
            INITIAL_FACE_RATIO_THRESHOLDS[FRAMING_FULL],
            INITIAL_FACE_RATIO_THRESHOLDS[FRAMING_THREE_QUARTER],
            INITIAL_FACE_RATIO_THRESHOLDS[FRAMING_HALF],
        )

    final_framing = detected if override == "auto" else override
    if override != "auto":
        zoom = float(z_tbl[final_framing])
        blur_ratio = float(b_tbl[final_framing])
        bokeh_source = "override_bucket"
    elif framing_source in ("no_bottom_cut", "empty_mask"):
        zoom = 1.0
        blur_ratio = 0.0
        bokeh_source = framing_source
    elif framing_mode == FRAMING_MODE_CONTINUOUS and face_ratio is not None:
        zoom, blur_ratio = interpolate_framing_bokeh(face_ratio, anchors=anchors)
        bokeh_source = "continuous_face_ratio"
    else:
        zoom = float(z_tbl[final_framing])
        blur_ratio = float(b_tbl[final_framing])
        bokeh_source = "head_ratio_bucket" if face_ratio is None else "buckets"

    return {
        "framing": final_framing,
        "detected_framing": detected,
        "detected_framing_initial_thresholds": detected_initial,
        "framing_source": framing_source,
        "framing_mode": framing_mode,
        "bokeh_source": bokeh_source,
        "zoom": round(zoom, 6),
        "blur_ratio": round(blur_ratio, 6),
        "override": override,
        "face_ratio": round(face_ratio, 4) if face_ratio is not None else None,
        "face_detection": face_detection,
        "head_ratio": round(head_ratio, 4) if head_ratio is not None else None,
        "cut_edges": list(resolved_edges),
        "y_top": y_top,
        "y_ref": y_ref,
        "y_shoulder": y_shoulder,
        "ref_width_px": ref_width,
        "thresholds": {"tq_max_ratio": tq_max_ratio, "half_max_ratio": half_max_ratio},
        "face_thresholds": {
            "full_max_ratio": face_full_max_ratio,
            "tq_max_ratio": face_tq_max_ratio,
            "half_max_ratio": face_half_max_ratio,
        },
        "initial_face_thresholds": {
            "full_max_ratio": INITIAL_FACE_RATIO_THRESHOLDS[FRAMING_FULL],
            "tq_max_ratio": INITIAL_FACE_RATIO_THRESHOLDS[FRAMING_THREE_QUARTER],
            "half_max_ratio": INITIAL_FACE_RATIO_THRESHOLDS[FRAMING_HALF],
        },
    }


def make_disk_kernel(radius_px: float) -> np.ndarray:
    """Tạo nhân đĩa tròn (disk bokeh) bán kính radius_px, chuẩn hoá tổng = 1."""
    if radius_px <= 0.0:
        return np.ones((1, 1), dtype=np.float32)
    r_int = max(1, int(np.ceil(radius_px)))
    yy, xx = np.mgrid[-r_int : r_int + 1, -r_int : r_int + 1].astype(np.float32)
    disk = (np.hypot(xx, yy) <= float(radius_px)).astype(np.float32)
    total = float(disk.sum())
    if total <= 0.0:
        disk[r_int, r_int] = 1.0
        total = 1.0
    return (disk / total).astype(np.float32)


def prepare_bokeh_background(
    bg_lin: np.ndarray,
    zoom: float = 1.0,
    blur_radius_px: float = 0.0,
    v_h_bg: float | None = None,
) -> np.ndarray:
    """Phóng (crop giữ tâm chân trời) và làm mờ nhân đĩa tròn trên Linear sRGB float32 (INV-08)."""
    if zoom < 1.0:
        raise ValueError(f"Hệ số phóng nền z phải >= 1.0, nhận {zoom}")
    if blur_radius_px < 0.0:
        raise ValueError(f"Bán kính mờ nền phải >= 0.0, nhận {blur_radius_px}")

    src = bg_lin.astype(np.float32)
    if abs(zoom - 1.0) <= 1e-9 and blur_radius_px <= 0.0:
        return src.copy()

    h, w = src.shape[:2]
    cy = (h / 2.0) if v_h_bg is None else float(v_h_bg)
    if zoom > 1.0:
        cw = max(1, min(w, round(w / zoom)))
        ch = max(1, min(h, round(h / zoom)))
        x0 = max(0, min(w - cw, round(w / 2.0 - cw / 2.0)))
        y0 = max(0, min(h - ch, round(cy - ch / 2.0)))
        cropped = src[y0 : y0 + ch, x0 : x0 + cw]
        work = np.clip(
            cv2.resize(cropped, (w, h), interpolation=cv2.INTER_CUBIC), 0.0, 1.0
        ).astype(np.float32)
    else:
        work = src.copy()

    if blur_radius_px <= 0.0:
        return work

    kernel = make_disk_kernel(blur_radius_px)
    if work.ndim == 2:
        out = cv2.filter2D(work, cv2.CV_32F, kernel, borderType=cv2.BORDER_REFLECT)
        return np.clip(out, 0.0, 1.0).astype(np.float32)

    out = np.empty_like(work, dtype=np.float32)
    for c in range(work.shape[2]):
        out[..., c] = cv2.filter2D(work[..., c], cv2.CV_32F, kernel, borderType=cv2.BORDER_REFLECT)
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def render_cutout_checkerboard(
    rgb_srgb: np.ndarray,
    alpha: np.ndarray,
    long_edge: int = 1600,
    tile_size: int = 24,
) -> np.ndarray:
    """Dựng ảnh cutout RGBA ghép trên nền caro (cạnh dài mặc định 1600 px) → sRGB float32."""
    small_rgb = resize_long_edge(np.clip(rgb_srgb.astype(np.float32), 0.0, 1.0), long_edge)
    sh, sw = small_rgb.shape[:2]
    small_a = np.clip(
        cv2.resize(alpha.astype(np.float32), (sw, sh), interpolation=cv2.INTER_AREA), 0.0, 1.0
    )[..., None]
    yy, xx = np.mgrid[0:sh, 0:sw]
    checker_bits = ((yy // tile_size) + (xx // tile_size)) % 2
    checker = np.where(checker_bits == 0, 0.82, 0.63).astype(np.float32)[..., None]
    checker_rgb = np.repeat(checker, 3, axis=-1)
    return np.clip(small_a * small_rgb + (1.0 - small_a) * checker_rgb, 0.0, 1.0).astype(
        np.float32
    )


def srgb_to_linear(img: np.ndarray) -> np.ndarray:
    """Chuyển sRGB [0, 1] sang Linear sRGB float32 theo IEC 61966-2-1."""
    x = np.clip(img.astype(np.float32), 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4)).astype(np.float32)


def linear_to_srgb(img: np.ndarray) -> np.ndarray:
    """Chuyển Linear sRGB [0, 1] sang sRGB float32 theo IEC 61966-2-1."""
    x = np.clip(img.astype(np.float32), 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1.0 / 2.4) - 0.055).astype(
        np.float32
    )


def select_lbm_bucket(width: int, height: int) -> tuple[int, int, float]:
    """Chọn bucket gần nhất trong ASPECT_RATIOS theo đúng logic lbm/inference/inference.py::evaluate.

    Trả về (bucket_w, bucket_h, aspect_distortion_pct).
    """
    if width <= 0 or height <= 0:
        raise ValueError(f"Kích thước ảnh không hợp lệ: {width}x{height}")
    ar = width / height
    closest_key = min(LBM_ASPECT_RATIOS, key=lambda key: abs(float(key) - ar))
    bucket_w, bucket_h = LBM_ASPECT_RATIOS[closest_key]
    bucket_ar = bucket_w / bucket_h
    distortion_pct = abs(bucket_ar - ar) / ar * 100.0
    return bucket_w, bucket_h, float(distortion_pct)


def estimate_white_bg_mask(
    rgb_srgb: np.ndarray,
    dist_threshold: float = 0.085,
    sat_threshold: float = 0.08,
    feather_sigma: float = 1.5,
) -> np.ndarray:
    """Tách mask PoC cho chủ thể trên phông trắng studio (không dùng model AI).

    Ước lượng trường trắng bậc 2 từ viền ảnh, flood-fill nền nối với viền để không đục lỗ vùng
    sáng trong chủ thể, lọc nhiễu bằng morphology và làm mượt biên bằng Gaussian feather.
    """
    h, w = rgb_srgb.shape[:2]
    # Làm việc ở tối đa 1024 px cho nhanh rồi phóng trả về kích thước gốc
    max_dim = max(h, w)
    work_scale = min(1.0, 1024.0 / max_dim)
    wh = max(16, round(h * work_scale))
    ww = max(16, round(w * work_scale))
    small = (
        cv2.resize(rgb_srgb, (ww, wh), interpolation=cv2.INTER_AREA)
        if work_scale < 1.0
        else rgb_srgb.astype(np.float32)
    )

    bw = max(4, round(min(wh, ww) * 0.03))
    border_mask = np.zeros((wh, ww), dtype=bool)
    border_mask[:bw, :] = True
    border_mask[:, :bw] = True
    border_mask[:, -bw:] = True
    # Thêm hai góc đáy (thường là sàn trắng), tránh giữa đáy nơi mẫu/đôn đứng
    corner_w = max(bw, ww // 6)
    border_mask[-bw:, :corner_w] = True
    border_mask[-bw:, -corner_w:] = True

    yy, xx = np.mgrid[0:wh, 0:ww]
    yn = (yy / max(wh - 1, 1) * 2.0 - 1.0).astype(np.float32)
    xn = (xx / max(ww - 1, 1) * 2.0 - 1.0).astype(np.float32)

    border_pix = small[border_mask]
    border_luma = border_pix.mean(axis=-1)
    bright_cut = float(np.percentile(border_luma, 35))
    fit_mask = border_mask & (small.mean(axis=-1) >= bright_cut)
    if int(fit_mask.sum()) < 20:
        fit_mask = border_mask

    xf = xn[fit_mask]
    yf = yn[fit_mask]
    design = np.stack([np.ones_like(xf), xf, yf, xf * xf, xf * yf, yf * yf], axis=-1)
    white_field = np.empty_like(small)
    full_basis = (np.ones_like(xn), xn, yn, xn * xn, xn * yn, yn * yn)
    for c in range(3):
        coeffs, *_ = np.linalg.lstsq(design, small[fit_mask, c], rcond=None)
        plane = sum(float(coeffs[i]) * full_basis[i] for i in range(6))
        white_field[..., c] = np.clip(plane, 0.0, 1.0)

    diff = small - white_field
    dist = np.linalg.norm(diff, axis=-1)
    c_max = small.max(axis=-1)
    c_min = small.min(axis=-1)
    sat = c_max - c_min

    # Pixel nền: gần trường trắng ước lượng và độ bão hoà thấp
    bg_candidate = (dist < dist_threshold) & (sat < sat_threshold)
    # Bảo đảm mọi pixel viền rất gần trắng đều có thể làm hạt giống flood-fill
    bg_u8 = bg_candidate.astype(np.uint8)

    # Flood-fill từ toàn bộ viền ngoài trên mảng có đệm 1 px để tách nền liên thông
    padded = np.pad(bg_u8, 1, mode="constant", constant_values=1)
    ff_mask = np.zeros((wh + 4, ww + 4), dtype=np.uint8)
    cv2.floodFill(padded, ff_mask, (0, 0), 2)
    bg_connected = padded[1:-1, 1:-1] == 2
    fg_u8 = (~bg_connected).astype(np.uint8) * 255

    k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    fg_u8 = cv2.morphologyEx(fg_u8, cv2.MORPH_OPEN, k_open)
    fg_u8 = cv2.morphologyEx(fg_u8, cv2.MORPH_CLOSE, k_close)

    # Giữ các thành phần liên thông đủ lớn (>= 2% diện tích thành phần lớn nhất)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(fg_u8, connectivity=8)
    if num_labels > 1:
        areas = stats[1:, cv2.CC_STAT_AREA]
        max_area = int(areas.max())
        keep = np.zeros_like(fg_u8)
        for idx in range(1, num_labels):
            if int(stats[idx, cv2.CC_STAT_AREA]) >= max(32, int(0.02 * max_area)):
                keep[labels == idx] = 255
        fg_u8 = keep

    alpha_small = fg_u8.astype(np.float32) / 255.0
    if feather_sigma > 0.0:
        alpha_small = cv2.GaussianBlur(alpha_small, (0, 0), sigmaX=feather_sigma)
    alpha_small = np.clip(alpha_small, 0.0, 1.0)
    if work_scale < 1.0:
        return cv2.resize(alpha_small, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    return alpha_small.astype(np.float32)


EDGE_TOP = "trên"
EDGE_BOTTOM = "dưới"
EDGE_LEFT = "trái"
EDGE_RIGHT = "phải"


def detect_cut_edges(
    alpha: np.ndarray,
    threshold: float = 0.5,
    strip_px: int = 3,
    min_ratio: float = 0.02,
) -> tuple[tuple[str, ...], dict[str, float]]:
    """Phát hiện cạnh cắt e ∈ {trên, dưới, trái, phải}: dải strip_px sát cạnh có ≥ min_ratio cạnh."""
    h, w = alpha.shape[:2]
    if h == 0 or w == 0:
        return (), {EDGE_TOP: 0.0, EDGE_BOTTOM: 0.0, EDGE_LEFT: 0.0, EDGE_RIGHT: 0.0}
    fg = alpha > threshold
    s_h = min(strip_px, h)
    s_w = min(strip_px, w)

    cov_top = float(fg[:s_h, :].any(axis=0).sum()) / float(w)
    cov_bottom = float(fg[-s_h:, :].any(axis=0).sum()) / float(w)
    cov_left = float(fg[:, :s_w].any(axis=1).sum()) / float(h)
    cov_right = float(fg[:, -s_w:].any(axis=1).sum()) / float(h)

    coverages = {
        EDGE_TOP: round(cov_top, 5),
        EDGE_BOTTOM: round(cov_bottom, 5),
        EDGE_LEFT: round(cov_left, 5),
        EDGE_RIGHT: round(cov_right, 5),
    }
    edges: list[str] = []
    for edge_name, cov in (
        (EDGE_TOP, cov_top),
        (EDGE_BOTTOM, cov_bottom),
        (EDGE_LEFT, cov_left),
        (EDGE_RIGHT, cov_right),
    ):
        if cov >= min_ratio:
            edges.append(edge_name)
    return tuple(edges), coverages


def filter_props_connected_to_head(
    alpha: np.ndarray,
    enable: bool = True,
    threshold: float = 0.5,
    head_band_ratio: float = 0.05,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Lọc đạo cụ rời: giữ đúng thành phần liên thông chứa điểm neo đầu của mask chính.

    Điểm neo đầu = tâm dải hàng trên cùng của thành phần chính (lớn nhất) trong `alpha > threshold`.
    Bảo toàn biên mờ (0 < alpha <= threshold) gần thành phần được giữ qua biến đổi khoảng cách.
    """
    a = np.clip(np.nan_to_num(alpha.astype(np.float32), nan=0.0), 0.0, 1.0)
    fg = a > threshold
    total_fg_area = int(fg.sum())
    if total_fg_area == 0:
        return a.copy(), {
            "enabled": enable,
            "num_components": 0,
            "kept_component_area": 0,
            "total_fg_area": 0,
            "dropped_components": 0,
            "dropped_area_pct": 0.0,
            "head_anchor_xy": None,
            "separated": False,
            "note": "mask rỗng",
        }

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
        fg.astype(np.uint8), connectivity=8
    )
    num_components = int(num_labels - 1)
    areas = stats[1:, cv2.CC_STAT_AREA]
    main_label = int(np.argmax(areas)) + 1

    # Tìm điểm neo người = tâm của dải hàng trên cùng của mask chính (vùng đầu)
    main_ys, main_xs = np.nonzero(labels == main_label)
    y_top = int(main_ys.min())
    y_bot = int(main_ys.max())
    band_h = max(3, round((y_bot - y_top + 1) * head_band_ratio))
    in_band = main_ys < (y_top + band_h)
    band_ys = main_ys[in_band]
    band_xs = main_xs[in_band]
    anchor_y = round(float(np.median(band_ys)))
    anchor_x = round(float(np.median(band_xs)))

    # Bảo đảm điểm neo nằm đúng trên pixel của thành phần (phòng trường hợp hình chữ U)
    if labels[anchor_y, anchor_x] == 0:
        dists_sq = (band_ys - anchor_y) ** 2 + (band_xs - anchor_x) ** 2
        nearest = int(np.argmin(dists_sq))
        anchor_y = int(band_ys[nearest])
        anchor_x = int(band_xs[nearest])

    kept_label = int(labels[anchor_y, anchor_x])
    kept_area = int(stats[kept_label, cv2.CC_STAT_AREA])
    dropped_components = max(0, num_components - 1)
    dropped_area = max(0, total_fg_area - kept_area)
    dropped_area_pct = (dropped_area / float(total_fg_area)) * 100.0

    if not enable:
        return a.copy(), {
            "enabled": False,
            "num_components": num_components,
            "kept_component_area": kept_area,
            "total_fg_area": total_fg_area,
            "dropped_components": 0,
            "dropped_area_pct": 0.0,
            "head_anchor_xy": [anchor_x, anchor_y],
            "separated": False,
            "note": "đã tắt lọc đạo cụ",
        }

    if dropped_components == 0:
        return a.copy(), {
            "enabled": True,
            "num_components": num_components,
            "kept_component_area": kept_area,
            "total_fg_area": total_fg_area,
            "dropped_components": 0,
            "dropped_area_pct": 0.0,
            "head_anchor_xy": [anchor_x, anchor_y],
            "separated": False,
            "note": "không tách được bằng liên thông",
        }

    kept_bin = labels == kept_label
    dropped_bin = fg & (~kept_bin)
    # Gán vùng viền mờ (0 < alpha <= threshold) theo khoảng cách gần nhất (Voronoi)
    dist_kept = cv2.distanceTransform((~kept_bin).astype(np.uint8), cv2.DIST_L2, 3)
    dist_dropped = cv2.distanceTransform((~dropped_bin).astype(np.uint8), cv2.DIST_L2, 3)
    keep_region = kept_bin | ((~fg) & (dist_kept <= dist_dropped))
    filtered = np.where(keep_region, a, 0.0).astype(np.float32)

    return filtered, {
        "enabled": True,
        "num_components": num_components,
        "kept_component_area": kept_area,
        "total_fg_area": total_fg_area,
        "dropped_components": dropped_components,
        "dropped_area_pct": round(dropped_area_pct, 4),
        "head_anchor_xy": [anchor_x, anchor_y],
        "separated": True,
        "note": f"đã bỏ {dropped_components} thành phần rời ({dropped_area_pct:.2f}% diện tích)",
    }


@dataclass(frozen=True)
class PlacementResult:
    """Tham số đặt vị trí PoC (P3 chân trời cho toàn thân, neo cạnh cắt cho ảnh bị cắt)."""

    scale: float
    x_center: float
    v_foot_bg: float
    v_foot_bg_unclamped: float
    v_foot_subj: float
    v_h_subj: float
    v_h_bg: float
    subj_bbox_yxyx: tuple[int, int, int, int]
    clamped_bottom: bool
    cut_edges: tuple[str, ...] = ()
    rule_branch: str = "p3_horizon"
    tx: float = 0.0
    ty: float = 0.0
    head_margin_pct: float = 0.0
    mapped_bbox_yxyx: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)


def compute_poc_placement(
    subj_h: int,
    subj_w: int,
    alpha: np.ndarray,
    bg_h: int,
    bg_w: int,
    target_height_ratio: float = 0.70,
    max_foot_ratio: float = 0.97,
    anchor_cut_edges: bool = True,
    target_head_margin_ratio: float = 0.10,
    min_head_margin_ratio: float = 0.03,
    cut_edges: Sequence[str] | None = None,
) -> PlacementResult:
    """Tính vị trí đặt chủ thể: P3 chân trời nếu không cắt đáy, neo cạnh cắt nếu cắt đáy."""
    ys, xs = np.where(alpha > 0.5)
    if len(ys) == 0:
        raise ValueError("Mask chủ thể rỗng (không có pixel nào > 0.5).")
    y_min, y_max = int(ys.min()), int(ys.max())
    x_min, x_max = int(xs.min()), int(xs.max())
    fg_h = float(y_max - y_min + 1)
    span_y = max(float(y_max - y_min), 1.0)
    span_x = max(float(x_max - x_min), 1.0)
    subj_cx = 0.5 * (x_min + x_max)

    v_h_subj = subj_h / 2.0
    v_h_bg = bg_h / 2.0
    v_foot_subj = float(y_max)

    resolved_edges = tuple(cut_edges) if cut_edges is not None else detect_cut_edges(alpha)[0]
    cut_edges_tuple = resolved_edges

    if (not anchor_cut_edges) or (EDGE_BOTTOM not in cut_edges_tuple):
        scale = (target_height_ratio * bg_h) / fg_h
        v_foot_bg_unclamped = v_h_bg + scale * (v_foot_subj - v_h_subj)
        max_foot = max_foot_ratio * bg_h
        clamped_bottom = v_foot_bg_unclamped > max_foot
        v_foot_bg = min(v_foot_bg_unclamped, max_foot)
        x_center = float(bg_w / 2.0)
        tx = x_center - scale * subj_cx
        ty = v_foot_bg - scale * v_foot_subj
        y_top_bg = ty + scale * float(y_min)
        x_left_bg = tx + scale * float(x_min)
        x_right_bg = tx + scale * float(x_max)
        return PlacementResult(
            scale=float(scale),
            x_center=x_center,
            v_foot_bg=float(v_foot_bg),
            v_foot_bg_unclamped=float(v_foot_bg_unclamped),
            v_foot_subj=v_foot_subj,
            v_h_subj=v_h_subj,
            v_h_bg=v_h_bg,
            subj_bbox_yxyx=(y_min, x_min, y_max, x_max),
            clamped_bottom=clamped_bottom,
            cut_edges=cut_edges_tuple,
            rule_branch="p3_horizon",
            tx=float(tx),
            ty=float(ty),
            head_margin_pct=float((y_top_bg / float(bg_h)) * 100.0),
            mapped_bbox_yxyx=(float(y_top_bg), float(x_left_bg), float(v_foot_bg), float(x_right_bg)),
        )

    # Nhánh neo cạnh cắt (có cạnh dưới bị cắt)
    has_top = EDGE_TOP in cut_edges_tuple
    has_left = EDGE_LEFT in cut_edges_tuple
    has_right = EDGE_RIGHT in cut_edges_tuple

    s_lr = max(bg_w / float(subj_w), bg_w / span_x) if (has_left and has_right) else 0.0

    if has_top:
        s_tb = max(bg_h / float(subj_h), bg_h / span_y)
        scale = max(s_tb, s_lr)
        v_foot_bg = 0.5 * (float(bg_h) + scale * span_y)
        rule_branch = "cut_anchor_tb_lr" if (has_left and has_right) else "cut_anchor_tb"
    else:
        s_head = ((1.0 - target_head_margin_ratio) * float(bg_h)) / span_y
        scale = max(s_head, s_lr)
        v_foot_bg = float(bg_h)
        y_top_try = v_foot_bg - scale * span_y
        min_top_y = min_head_margin_ratio * float(bg_h)
        if y_top_try < min_top_y:
            v_foot_bg = min_top_y + scale * span_y
        if has_left and has_right:
            rule_branch = "cut_anchor_bottom_lr"
        elif has_left:
            rule_branch = "cut_anchor_bottom_left"
        elif has_right:
            rule_branch = "cut_anchor_bottom_right"
        else:
            rule_branch = "cut_anchor_bottom"

    if has_left and not has_right:
        tx = -scale * float(x_min)
        x_center = tx + scale * subj_cx
    elif has_right and not has_left:
        tx = float(bg_w) - scale * float(x_max)
        x_center = tx + scale * subj_cx
    else:
        x_center = float(bg_w) / 2.0
        tx = x_center - scale * subj_cx

    ty = v_foot_bg - scale * v_foot_subj
    y_top_bg = ty + scale * float(y_min)
    x_left_bg = tx + scale * float(x_min)
    x_right_bg = tx + scale * float(x_max)

    return PlacementResult(
        scale=float(scale),
        x_center=float(x_center),
        v_foot_bg=float(v_foot_bg),
        v_foot_bg_unclamped=float(v_foot_bg),
        v_foot_subj=v_foot_subj,
        v_h_subj=v_h_subj,
        v_h_bg=v_h_bg,
        subj_bbox_yxyx=(y_min, x_min, y_max, x_max),
        clamped_bottom=False,
        cut_edges=cut_edges_tuple,
        rule_branch=rule_branch,
        tx=float(tx),
        ty=float(ty),
        head_margin_pct=float((y_top_bg / float(bg_h)) * 100.0),
        mapped_bbox_yxyx=(float(y_top_bg), float(x_left_bg), float(v_foot_bg), float(x_right_bg)),
    )


def warp_subject_to_canvas(
    arr: np.ndarray,
    placement: PlacementResult,
    canvas_w: int,
    canvas_h: int,
) -> np.ndarray:
    """Hàm warp affine duy nhất theo PlacementResult cho ảnh chủ thể và alpha (INV-01)."""
    _, x_min, _, x_max = placement.subj_bbox_yxyx
    subj_cx = 0.5 * (x_min + x_max)
    s = placement.scale
    tx = placement.x_center - s * subj_cx
    ty = placement.v_foot_bg - s * placement.v_foot_subj
    mat = np.array([[s, 0.0, tx], [0.0, s, ty]], dtype=np.float32)
    interp = cv2.INTER_AREA if s < 1.0 else cv2.INTER_LINEAR
    return cv2.warpAffine(
        arr.astype(np.float32),
        mat,
        (canvas_w, canvas_h),
        flags=interp,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0.0,
    ).astype(np.float32)


def check_image_validity(img: np.ndarray) -> dict[str, Any]:
    """Kiểm tra NaN/Inf và phát hiện ảnh đen (lỗi VAE fp16/bf16 trên MPS)."""
    has_nan = bool(np.isnan(img).any())
    has_inf = bool(np.isinf(img).any())
    is_finite = not (has_nan or has_inf)
    finite_vals = img[np.isfinite(img)]
    if finite_vals.size == 0:
        return {
            "is_finite": False,
            "has_nan": has_nan,
            "has_inf": has_inf,
            "is_black": True,
            "mean": 0.0,
            "std": 0.0,
            "min": 0.0,
            "max": 0.0,
        }
    mean_v = float(finite_vals.mean())
    std_v = float(finite_vals.std())
    min_v = float(finite_vals.min())
    max_v = float(finite_vals.max())
    is_black = (not is_finite) or (max_v < 0.02 and mean_v < 0.005) or (
        std_v < 1e-4 and mean_v < 0.01
    )
    return {
        "is_finite": is_finite,
        "has_nan": has_nan,
        "has_inf": has_inf,
        "is_black": bool(is_black),
        "mean": mean_v,
        "std": std_v,
        "min": min_v,
        "max": max_v,
    }


def _rgb_to_luma(img: np.ndarray) -> np.ndarray:
    return (0.2126 * img[..., 0] + 0.7152 * img[..., 1] + 0.0722 * img[..., 2]).astype(np.float32)


def align_ecc_affine(
    i_lbm_srgb: np.ndarray,
    i_pre_srgb: np.ndarray,
    subject_mask: np.ndarray | None = None,
    max_iter: int = 200,
    eps: float = 1e-6,
) -> dict[str, Any]:
    """Căn ECC affine giữa độ chói I_lbm và I_pre, đo dịch chuyển (px) và sai dư vùng chủ thể."""
    h, w = i_pre_srgb.shape[:2]
    if i_lbm_srgb.shape[:2] != (h, w):
        i_lbm_resized = cv2.resize(i_lbm_srgb, (w, h), interpolation=cv2.INTER_LINEAR)
    else:
        i_lbm_resized = i_lbm_srgb.astype(np.float32)

    lum_pre = _rgb_to_luma(i_pre_srgb)
    lum_lbm = _rgb_to_luma(i_lbm_resized)

    warp = np.eye(2, 3, dtype=np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, max_iter, eps)

    # Khởi tạo đa tỉ lệ (0.5x -> 1.0x) để hội tụ ổn định khi dịch chuyển vài px
    ecc_converged = True
    ecc_cc = 0.0
    try:
        if min(h, w) >= 256:
            pre_half = cv2.resize(lum_pre, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
            lbm_half = cv2.resize(lum_lbm, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
            warp_half = np.eye(2, 3, dtype=np.float32)
            cv2.findTransformECC(
                pre_half,
                lbm_half,
                warp_half,
                cv2.MOTION_AFFINE,
                (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-5),
            )
            warp = warp_half.copy()
            warp[0, 2] *= 2.0
            warp[1, 2] *= 2.0

        ecc_cc, warp = cv2.findTransformECC(
            lum_pre,
            lum_lbm,
            warp,
            cv2.MOTION_AFFINE,
            criteria,
        )
    except cv2.error:
        ecc_converged = False
        warp = np.eye(2, 3, dtype=np.float32)

    aligned = cv2.warpAffine(
        i_lbm_resized,
        warp,
        (w, h),
        flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REPLICATE,
    ).astype(np.float32)

    # Tính độ dịch chuyển trung bình (px) trên vùng chủ thể (hoặc toàn ảnh nếu không có mask)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (warp[0, 0] - 1.0) * xx + warp[0, 1] * yy + warp[0, 2]
    dy = warp[1, 0] * xx + (warp[1, 1] - 1.0) * yy + warp[1, 2]
    disp = np.hypot(dx, dy)

    if subject_mask is not None and bool((subject_mask > 0.5).any()):
        sel = subject_mask > 0.5
    else:
        sel = np.ones((h, w), dtype=bool)

    lum_aligned = _rgb_to_luma(aligned)
    residual_before = float(np.mean(np.abs(lum_lbm[sel] - lum_pre[sel])))
    residual_after = float(np.mean(np.abs(lum_aligned[sel] - lum_pre[sel])))
    shift_mean_px = float(np.mean(disp[sel]))
    shift_max_px = float(np.max(disp[sel]))

    return {
        "converged": ecc_converged,
        "ecc_cc": float(ecc_cc),
        "tx_px": float(warp[0, 2]),
        "ty_px": float(warp[1, 2]),
        "shift_mean_px": shift_mean_px,
        "shift_max_px": shift_max_px,
        "residual_luma_l1_before": residual_before,
        "residual_luma_l1_after": residual_after,
        "warp_matrix": warp.tolist(),
        "aligned_srgb": aligned,
    }


def guided_filter_gray_guide(
    guide: np.ndarray,
    src: np.ndarray,
    radius: int = 16,
    eps: float = 1e-3,
) -> np.ndarray:
    """Guided Filter (He et al. 2010) dùng boxFilter O(N) trong float32."""
    ksize = (2 * radius + 1, 2 * radius + 1)
    g = guide.astype(np.float32)
    mean_g = cv2.boxFilter(g, cv2.CV_32F, ksize, normalize=True, borderType=cv2.BORDER_REFLECT)
    mean_gg = cv2.boxFilter(g * g, cv2.CV_32F, ksize, normalize=True, borderType=cv2.BORDER_REFLECT)
    var_g = np.maximum(mean_gg - mean_g * mean_g, 0.0)

    def _filter_2d(p: np.ndarray) -> np.ndarray:
        p32 = p.astype(np.float32)
        mean_p = cv2.boxFilter(
            p32, cv2.CV_32F, ksize, normalize=True, borderType=cv2.BORDER_REFLECT
        )
        mean_gp = cv2.boxFilter(
            g * p32, cv2.CV_32F, ksize, normalize=True, borderType=cv2.BORDER_REFLECT
        )
        cov_gp = mean_gp - mean_g * mean_p
        a = cov_gp / (var_g + eps)
        b = mean_p - a * mean_g
        mean_a = cv2.boxFilter(a, cv2.CV_32F, ksize, normalize=True, borderType=cv2.BORDER_REFLECT)
        mean_b = cv2.boxFilter(b, cv2.CV_32F, ksize, normalize=True, borderType=cv2.BORDER_REFLECT)
        return (mean_a * g + mean_b).astype(np.float32)

    if src.ndim == 2:
        return _filter_2d(src)
    out = np.empty_like(src, dtype=np.float32)
    for c in range(src.shape[2]):
        out[..., c] = _filter_2d(src[..., c])
    return out


def decontaminate_white_spill_linear(
    subj_lin: np.ndarray,
    alpha: np.ndarray,
    refine_dark_hair_alpha: bool = False,
    max_fit_dim: int = 512,
) -> np.ndarray | tuple[np.ndarray, np.ndarray]:
    """Khử ám trắng phông studio trên viền bán trong suốt trong Linear sRGB (P2.4, INV-08, AC-01).

    - Lõi `alpha >= 0.98`: giữ nguyên bit-exact pixel gốc (AC-01).
    - Viền `0.005 < alpha < 0.98`: ước lượng trường trắng bậc 2 `W_lin` và khử pha trắng
      `F = clip((I - (1 - α)·W) / max(α, 0.08), 0, 1)` kết hợp màu lõi lân cận `F_prior`.
    - Nếu `refine_dark_hair_alpha=True`: trả thêm `alpha_refined` thắt chặt quầng trắng thô của
      BiRefNet quanh các lọn tóc tối trên phông sáng mà không chạm vùng màu hay vùng lõi.
    """
    h, w = subj_lin.shape[:2]
    src = np.clip(subj_lin.astype(np.float32), 0.0, 1.0)
    a = np.clip(alpha.astype(np.float32), 0.0, 1.0)

    scale = min(1.0, float(max_fit_dim) / float(max(h, w, 1)))
    sh = max(16, round(h * scale))
    sw = max(16, round(w * scale))
    if scale < 1.0:
        s_lin = cv2.resize(src, (sw, sh), interpolation=cv2.INTER_AREA)
        s_a = cv2.resize(a, (sw, sh), interpolation=cv2.INTER_AREA)
    else:
        s_lin = src
        s_a = a

    s_luma = _rgb_to_luma(s_lin)
    yy_s, xx_s = np.mgrid[0:sh, 0:sw]
    yn_s = (yy_s / max(sh - 1, 1) * 2.0 - 1.0).astype(np.float32)
    xn_s = (xx_s / max(sw - 1, 1) * 2.0 - 1.0).astype(np.float32)

    bg_pool = s_a < 0.03
    if int(bg_pool.sum()) >= 20:
        bright_cut = float(np.percentile(s_luma[bg_pool], 35))
        fit_mask = bg_pool & (s_luma >= bright_cut)
        if int(fit_mask.sum()) < 20:
            fit_mask = bg_pool
    else:
        fit_mask = s_luma >= float(np.percentile(s_luma, 80))
        if int(fit_mask.sum()) < 20:
            fit_mask = np.ones((sh, sw), dtype=bool)

    xf = xn_s[fit_mask]
    yf = yn_s[fit_mask]
    design = np.stack([np.ones_like(xf), xf, yf, xf * xf, xf * yf, yf * yf], axis=-1)
    coeffs_rgb: list[np.ndarray] = []
    for c in range(3):
        co, *_ = np.linalg.lstsq(design, s_lin[fit_mask, c], rcond=None)
        coeffs_rgb.append(co.astype(np.float32))

    # Lan truyền màu lõi chủ thể (α >= 0.65) ra dải viền để ổn định vùng α nhỏ (< 0.35)
    core_w = (s_a >= 0.65).astype(np.float32)
    if not bool((core_w > 0.0).any()):
        core_w = (s_a >= 0.25).astype(np.float32)
    prior_small = s_lin.copy()
    cur_w = core_w
    cur_rgb = s_lin * cur_w[..., None]
    for ksz in (9, 25, 51):
        sum_w = cv2.boxFilter(
            cur_w, cv2.CV_32F, (ksz, ksz), normalize=False, borderType=cv2.BORDER_CONSTANT
        )
        sum_rgb = cv2.boxFilter(
            cur_rgb, cv2.CV_32F, (ksz, ksz), normalize=False, borderType=cv2.BORDER_CONSTANT
        )
        valid = sum_w > 1e-4
        prior_small = np.where(
            (cur_w > 0.5)[..., None],
            prior_small,
            np.where(valid[..., None], sum_rgb / np.maximum(sum_w[..., None], 1e-4), prior_small),
        )
        cur_w = np.where(cur_w > 0.5, 1.0, valid.astype(np.float32) * 0.5)
        cur_rgb = prior_small * cur_w[..., None]

    border = (a > 0.005) & (a < 0.98)
    if not bool(border.any()):
        return (src.copy(), a.copy()) if refine_dark_hair_alpha else src.copy()

    by, bx = np.nonzero(border)
    yn_b = (by.astype(np.float32) / float(max(h - 1, 1))) * 2.0 - 1.0
    xn_b = (bx.astype(np.float32) / float(max(w - 1, 1))) * 2.0 - 1.0
    basis_b = (
        np.ones_like(xn_b),
        xn_b,
        yn_b,
        xn_b * xn_b,
        xn_b * yn_b,
        yn_b * yn_b,
    )
    w_b = np.stack(
        [
            np.clip(sum(float(coeffs_rgb[c][i]) * basis_b[i] for i in range(6)), 0.02, 1.0)
            for c in range(3)
        ],
        axis=-1,
    ).astype(np.float32)

    sy_idx = np.clip(np.round(by.astype(np.float32) * scale).astype(np.int32), 0, sh - 1)
    sx_idx = np.clip(np.round(bx.astype(np.float32) * scale).astype(np.int32), 0, sw - 1)
    f_prior_b = np.clip(prior_small[sy_idx, sx_idx], 0.0, 1.0)

    obs_b = src[by, bx]
    a_b = a[by, bx]
    a_eff = a_b.copy()

    if refine_dark_hair_alpha:
        luma_w_b = 0.2126 * w_b[:, 0] + 0.7152 * w_b[:, 1] + 0.0722 * w_b[:, 2]
        luma_obs_b = 0.2126 * obs_b[:, 0] + 0.7152 * obs_b[:, 1] + 0.0722 * obs_b[:, 2]
        luma_pr_b = 0.2126 * f_prior_b[:, 0] + 0.7152 * f_prior_b[:, 1] + 0.0722 * f_prior_b[:, 2]
        wb_b = obs_b / np.maximum(w_b, 0.05)
        sat_wb_b = wb_b.max(axis=-1) - wb_b.min(axis=-1)
        # Chỉ thắt chặt alpha trên viền ngoài của vật/tóc tối bị lọt phông trắng trung tính
        dark_fringe = (a_b < 0.90) & (luma_pr_b < 0.22 * luma_w_b) & (sat_wb_b < 0.10)
        if bool(dark_fringe.any()):
            a_opt = np.clip(
                (luma_w_b - luma_obs_b) / np.maximum(luma_w_b - luma_pr_b, 0.15),
                0.0,
                1.0,
            )
            a_eff = np.where(dark_fringe, np.minimum(a_b, a_opt), a_b)

    a_col = a_eff[:, None]
    f_unp = np.clip((obs_b - (1.0 - a_col) * w_b) / np.maximum(a_col, 0.08), 0.0, 1.0)
    blend_t = np.clip((a_col - 0.05) / 0.30, 0.0, 1.0)
    f_clean_b = blend_t * f_unp + (1.0 - blend_t) * f_prior_b
    # Vùng tiền cảnh tối hơn phông không được phép sáng hơn pixel quan sát sau khi gỡ trắng
    darker_than_bg = f_prior_b < w_b
    f_clean_b = np.where(darker_than_bg, np.minimum(f_clean_b, obs_b), f_clean_b)

    out_lin = src.copy()
    out_lin[by, bx] = np.clip(f_clean_b, 0.0, 1.0).astype(np.float32)
    if not refine_dark_hair_alpha:
        return out_lin

    out_alpha = a.copy()
    out_alpha[by, bx] = np.clip(a_eff, 0.0, 1.0).astype(np.float32)
    return out_lin, out_alpha


def compute_ground_shadow_atten(
    warped_alpha: np.ndarray,
    warped_shadow_map: np.ndarray | None,
    v_foot_bg: float,
    cut_edges: Sequence[str] = (),
    studio_shadow_weight: float = 0.45,
    ao_weight: float = 0.38,
    max_atten: float = 0.52,
) -> np.ndarray:
    """Tính độ suy giảm bóng sàn [0, max_atten] trong Linear sRGB cho chủ thể toàn thân (P4.5)."""
    h, w = warped_alpha.shape[:2]
    if EDGE_BOTTOM in cut_edges or h == 0 or w == 0:
        return np.zeros((h, w), dtype=np.float32)

    fg = warped_alpha > 0.45
    if not bool(fg.any()):
        return np.zeros((h, w), dtype=np.float32)

    ys, _ = np.where(fg)
    y_min = int(ys.min())
    fg_h = max(1.0, float(v_foot_bg) - float(y_min))

    yy = np.arange(h, dtype=np.float32)[:, None]
    y_start = float(v_foot_bg) - 0.14 * fg_h
    y_ramp = np.clip((yy - y_start) / max(0.06 * fg_h, 4.0), 0.0, 1.0)
    y_decay = np.exp(-np.maximum(yy - float(v_foot_bg), 0.0) / max(0.045 * fg_h, 6.0))
    floor_band = (y_ramp * y_decay).astype(np.float32)

    studio_term = np.zeros((h, w), dtype=np.float32)
    if warped_shadow_map is not None and studio_shadow_weight > 0.0:
        s_blur = cv2.GaussianBlur(
            np.clip(warped_shadow_map.astype(np.float32), 0.0, 1.0), (0, 0), sigmaX=6.0, sigmaY=4.0
        )
        studio_term = studio_shadow_weight * s_blur * floor_band

    contact_top = max(0, round(float(v_foot_bg) - max(0.035 * fg_h, 8.0)))
    contact_bot = min(h, round(float(v_foot_bg) + 3.0))
    ao_term = np.zeros((h, w), dtype=np.float32)
    if contact_bot > contact_top and ao_weight > 0.0:
        foot_seeds = np.zeros((h, w), dtype=np.float32)
        foot_seeds[contact_top:contact_bot, :] = warped_alpha[contact_top:contact_bot, :]
        shift_m = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 3.0]], dtype=np.float32)
        foot_shifted = cv2.warpAffine(
            foot_seeds, shift_m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT
        )
        ao_tight = cv2.GaussianBlur(foot_shifted, (0, 0), sigmaX=9.0, sigmaY=3.5)
        ao_soft = cv2.GaussianBlur(foot_shifted, (0, 0), sigmaX=22.0, sigmaY=7.0)
        ao_term = ao_weight * np.clip(0.70 * ao_tight + 0.45 * ao_soft, 0.0, 1.0) * floor_band

    return np.clip(np.maximum(studio_term, ao_term), 0.0, max_atten).astype(np.float32)


def compute_lighting_ratio(
    i_lbm_lin: np.ndarray,
    i_pre_lin: np.ndarray,
    radius: int = 16,
    eps: float = 1e-3,
) -> np.ndarray:
    """Tính tỉ lệ sáng tần thấp R = clip((GF(I_lbm)+0.02)/(GF(I_pre)+0.02), 0.25, 3.2)."""
    guide = _rgb_to_luma(i_pre_lin)
    gf_lbm = guided_filter_gray_guide(guide, i_lbm_lin, radius=radius, eps=eps)
    gf_pre = guided_filter_gray_guide(guide, i_pre_lin, radius=radius, eps=eps)
    ratio = (gf_lbm + 0.02) / (gf_pre + 0.02)
    return np.clip(ratio, 0.25, 3.2).astype(np.float32)


def apply_quotient_composite(
    bg_lin: np.ndarray,
    subj_lin: np.ndarray,
    alpha: np.ndarray,
    ratio_r: np.ndarray,
    lambda_light: float = 0.85,
    ground_shadow_atten: np.ndarray | None = None,
    light_wrap_strength: float = 0.0,
    light_wrap_sigma: float = 4.0,
) -> np.ndarray:
    """Áp tỉ lệ sáng R, bóng sàn và light wrap viền trong Linear sRGB (khoá lõi α >= 0.98 theo AC-01)."""
    h, w = bg_lin.shape[:2]
    if ratio_r.shape[:2] != (h, w):
        r_full = cv2.resize(ratio_r, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    else:
        r_full = ratio_r.astype(np.float32)
    r_eff = (1.0 - lambda_light) + lambda_light * r_full
    f_lit = np.clip(subj_lin.astype(np.float32) * r_eff, 0.0, 1.0)

    b_lit = bg_lin.astype(np.float32)
    if ground_shadow_atten is not None:
        att = np.clip(ground_shadow_atten.astype(np.float32), 0.0, 1.0)[..., None]
        b_lit = np.clip(b_lit * (1.0 - att), 0.0, 1.0)

    a_2d = np.clip(alpha.astype(np.float32), 0.0, 1.0)
    if light_wrap_strength > 0.0 and light_wrap_sigma > 0.0:
        bg_blur = cv2.GaussianBlur(b_lit, (0, 0), sigmaX=light_wrap_sigma)
        rim_weight = np.where(a_2d < 0.98, 4.0 * a_2d * (1.0 - a_2d), 0.0).astype(np.float32)[
            ..., None
        ]
        wrap_mix = np.clip(lambda_light * light_wrap_strength * rim_weight, 0.0, 0.35)
        f_final = (1.0 - wrap_mix) * f_lit + wrap_mix * bg_blur
    else:
        f_final = f_lit

    a = a_2d[..., None]
    return np.clip(a * f_final + (1.0 - a) * b_lit, 0.0, 1.0).astype(np.float32)


def visualize_ratio_r(ratio_r: np.ndarray) -> np.ndarray:
    """Chuyển bản đồ R ∈ [0.25, 3.2] sang ảnh sRGB trực quan (R=1.0 → xám trung tính 0.5)."""
    log_r = np.log2(np.clip(ratio_r.astype(np.float32), 0.25, 3.2))
    # log2(0.25)=-2, log2(3.2)≈1.68 → chuẩn hoá về [0, 1] với 0.5 tương ứng R=1.0
    return np.clip(0.5 + log_r / 4.0, 0.0, 1.0).astype(np.float32)


def build_panel_sheet(
    images: Sequence[np.ndarray],
    labels: Sequence[str],
    panel_height: int = 1200,
) -> np.ndarray:
    """Ghép N ảnh cạnh nhau kèm thanh tiêu đề ASCII trên cùng."""
    if len(images) != len(labels) or not images:
        raise ValueError("Số ảnh và số nhãn phải bằng nhau và > 0.")
    header_h = 44
    panels: list[np.ndarray] = []
    for img, title in zip(images, labels, strict=True):
        h, w = img.shape[:2]
        target_w = max(1, round(w * (panel_height / h)))
        resized = cv2.resize(
            np.clip(np.nan_to_num(img, nan=0.0), 0.0, 1.0),
            (target_w, panel_height),
            interpolation=cv2.INTER_AREA if h > panel_height else cv2.INTER_LINEAR,
        )
        u8 = np.clip(np.round(resized * 255.0), 0, 255).astype(np.uint8)
        canvas = np.full((panel_height + header_h, target_w, 3), 24, dtype=np.uint8)
        canvas[header_h:, :, :] = u8
        font_scale = 0.70
        thickness = 2
        (tw, _), _ = cv2.getTextSize(title, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)
        avail_w = max(40, target_w - 20)
        if tw > avail_w:
            font_scale = max(0.38, font_scale * (float(avail_w) / float(tw)))
            thickness = 1 if font_scale < 0.55 else 2
        cv2.putText(
            canvas,
            title,
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            (244, 244, 245),
            thickness,
            cv2.LINE_AA,
        )
        panels.append(canvas)

    sep = np.full((panel_height + header_h, 6, 3), 63, dtype=np.uint8)
    parts: list[np.ndarray] = []
    for idx, panel in enumerate(panels):
        if idx > 0:
            parts.append(sep)
        parts.append(panel)
    sheet_u8 = np.concatenate(parts, axis=1)
    return sheet_u8.astype(np.float32) / 255.0


def build_comparison_sheet(
    i_pre_srgb: np.ndarray,
    i_lbm_srgb: np.ndarray,
    quotient_srgb: np.ndarray,
    labels: tuple[str, str, str],
    panel_height: int = 1200,
) -> np.ndarray:
    """Ghép 3 ảnh (I_pre | I_lbm | Quotient) cạnh nhau kèm nhãn tiêu đề ASCII."""
    return build_panel_sheet(
        (i_pre_srgb, i_lbm_srgb, quotient_srgb),
        labels,
        panel_height=panel_height,
    )
