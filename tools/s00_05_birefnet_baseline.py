"""S00-05 — PoC: BiRefNet_HR-matting baseline mask trên ảnh studio (dự phòng D3).

Chạy một tiến trình, một model (INV-09), offline + chốt socket (INV-10). Đo thời gian và
`phys_footprint` (không RSS). Xuất mask TIFF16 (Deflate + predictor) và ảnh soi mắt 8-bit.
Ảnh nguồn chỉ đọc; SHA-256 trước = sau (INV-01). Nếu có mask Photoshop cùng tên
(`<stem>.tif`/`.tiff`/`.png` trong --ps-mask-dir) thì so sánh viền; nếu không, ghi rõ chưa so.

Cách chạy:
    .venv/bin/python tools/s00_05_birefnet_baseline.py --out tools/s00_05_out ảnh1.jpg ảnh2.jpg ...
"""

from __future__ import annotations

import argparse
import gc
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import tifffile

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import probe_env

MODEL_DIR = probe_env.MODEL_ROOT / "matting" / "BiRefNet_HR-matting"
NET_SIZE = 2048  # BiRefNet_HR huấn luyện ở 2048×2048 (README model)
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
VIEW_BG = {  # sRGB 8-bit, chỉ để soi mắt
    "toi": (0x18, 0x1A, 0x1D),
    "sang": (0xF2, 0xF2, 0xF2),
    "xanh": (0x2E, 0x7D, 0x32),
}
SOFT_LO, SOFT_HI = 0.02, 0.98
VIEW_HEIGHT = 1600


# --- Hàm thuần (có test) ---


def apply_exif_orientation(arr: np.ndarray, orientation: int) -> np.ndarray:
    """Áp EXIF Orientation đúng một lần (1..8)."""
    ops = {
        1: lambda a: a,
        2: lambda a: a[:, ::-1],
        3: lambda a: a[::-1, ::-1],
        4: lambda a: a[::-1, :],
        5: lambda a: np.swapaxes(a, 0, 1),
        6: lambda a: np.swapaxes(a, 0, 1)[:, ::-1],
        7: lambda a: np.swapaxes(a, 0, 1)[::-1, ::-1],
        8: lambda a: np.swapaxes(a, 0, 1)[::-1, :],
    }
    if orientation not in ops:
        raise ValueError(f"EXIF Orientation không hợp lệ: {orientation}")
    return np.ascontiguousarray(ops[orientation](arr))


def preprocess(rgb_u8: np.ndarray, size: int = NET_SIZE) -> np.ndarray:
    """RGB uint8 HxWx3 → float32 1x3xSxS chuẩn hoá ImageNet (như handler gốc, Resize không giữ tỷ lệ)."""
    if rgb_u8.dtype != np.uint8 or rgb_u8.ndim != 3 or rgb_u8.shape[2] != 3:
        raise ValueError("Cần ảnh RGB uint8 HxWx3")
    small = cv2.resize(rgb_u8, (size, size), interpolation=cv2.INTER_AREA)
    x = small.astype(np.float32) / 255.0
    x = (x - IMAGENET_MEAN) / IMAGENET_STD
    return np.ascontiguousarray(x.transpose(2, 0, 1)[None])


def upscale_mask(pred: np.ndarray, height: int, width: int) -> np.ndarray:
    """Mask float [0,1] kích thước mạng → kích thước ảnh gốc, kẹp [0,1]."""
    up = cv2.resize(pred.astype(np.float32), (width, height), interpolation=cv2.INTER_LINEAR)
    return np.clip(up, 0.0, 1.0)


def mask_to_u16(mask: np.ndarray) -> np.ndarray:
    return np.round(np.clip(mask, 0.0, 1.0) * 65535.0).astype(np.uint16)


def mask_stats(mask: np.ndarray) -> dict[str, float]:
    fg = mask >= 0.5
    soft = (mask > SOFT_LO) & (mask < SOFT_HI)
    return {
        "foreground_ratio": round(float(fg.mean()), 5),
        "soft_ratio": round(float(soft.mean()), 6),
        "soft_over_fg": round(float(soft.sum() / max(int(fg.sum()), 1)), 5),
    }


def hair_crop_box(mask: np.ndarray, frac: float = 0.2) -> tuple[int, int, int, int]:
    """Ô vuông quanh đỉnh vùng tiền cảnh (thường là tóc): (y0, y1, x0, x1)."""
    h, w = mask.shape
    ys, xs = np.nonzero(mask >= 0.5)
    if ys.size == 0:
        raise ValueError("Mask không có tiền cảnh")
    top = int(ys.min())
    band = ys < top + max(int(0.03 * h), 1)
    cx = int(np.median(xs[band]))
    side = max(int(frac * min(h, w)), 16)
    y0 = max(top - side // 5, 0)
    y0 = min(y0, h - side)
    x0 = min(max(cx - side // 2, 0), w - side)
    return y0, y0 + side, x0, x0 + side


def composite_view(rgb_u8: np.ndarray, mask: np.ndarray, bg: tuple[int, int, int]) -> np.ndarray:
    """Ghép xem nhanh trong sRGB 8-bit (chỉ để soi mắt, không phải ghép sản phẩm)."""
    a = mask[..., None].astype(np.float32)
    out = rgb_u8.astype(np.float32) * a + np.array(bg, dtype=np.float32) * (1.0 - a)
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def compare_masks(ours: np.ndarray, ref: np.ndarray, band_px: int = 15) -> dict[str, float]:
    """So mask với mask tham chiếu (Photoshop): IoU, MAE toàn ảnh và MAE trong dải viền."""
    if ours.shape != ref.shape:
        raise ValueError(f"Kích thước mask lệch: {ours.shape} vs {ref.shape}")
    a, b = ours >= 0.5, ref >= 0.5
    union = int((a | b).sum())
    iou = float((a & b).sum() / union) if union else 1.0
    edge = cv2.morphologyEx(b.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    band = cv2.dilate(edge, np.ones((2 * band_px + 1, 2 * band_px + 1), np.uint8)) > 0
    diff = np.abs(ours.astype(np.float64) - ref.astype(np.float64))
    return {
        "iou": round(iou, 5),
        "mae": round(float(diff.mean()), 6),
        "edge_band_mae": round(float(diff[band].mean()) if band.any() else 0.0, 6),
    }


# --- I/O ---


def read_jpeg_rgb(path: Path) -> tuple[np.ndarray, dict[str, Any]]:
    """JPEG 8-bit đọc bằng Pillow (đúng định dạng 8-bit); xoay theo EXIF một lần, không exif_transpose."""
    from PIL import Image

    with Image.open(path) as im:
        if im.format != "JPEG":
            raise ValueError(f"S00-05 chỉ nhận JPEG 8-bit: {path.name}")
        orientation = int(im.getexif().get(274, 1) or 1)
        icc = im.info.get("icc_profile")
        rgb = np.asarray(im.convert("RGB"))
    return apply_exif_orientation(rgb, orientation), {
        "orientation": orientation,
        "has_icc": bool(icc),
        "bit_depth": 8,
        "warning": "Ảnh nguồn 8-bit (INV-08 ⚠)",
    }


def read_ref_mask(path: Path) -> np.ndarray:
    arr = read_ref_mask_raw(path)
    return arr.astype(np.float32) / ref_mask_scale(arr)


def pick_mask_channel(arr: np.ndarray, n_extra: int) -> np.ndarray:
    """Chọn kênh mask: ảnh xám → chính nó; có kênh phụ (alpha/kênh đã lưu) → kênh phụ cuối; còn lại → lỗi."""
    if arr.ndim == 2:
        return arr
    if arr.ndim == 3 and n_extra >= 1:
        return arr[..., -1]
    raise ValueError("Mask tham chiếu có nhiều kênh nhưng không có kênh phụ (alpha) — không biết kênh nào là mask")


def read_ref_mask_raw(path: Path) -> np.ndarray:
    if path.suffix.lower() in (".tif", ".tiff"):
        with tifffile.TiffFile(str(path)) as tf:
            page = tf.pages[0]
            return pick_mask_channel(page.asarray(), len(page.extrasamples or ()))
    arr = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if arr is None:
        raise OSError(f"Không đọc được {path}")
    return pick_mask_channel(arr, 1 if arr.ndim == 3 and arr.shape[2] in (2, 4) else 0)


def ref_mask_scale(arr: np.ndarray) -> float:
    """Thang mask tham chiếu: uint16 có max đúng 32768 = thang 15-bit nội bộ Photoshop; còn lại = max của kiểu."""
    if arr.dtype == np.uint16 and int(arr.max()) == 32768:
        return 32768.0
    if arr.dtype not in (np.uint8, np.uint16):
        raise ValueError(f"Mask tham chiếu phải là uint8/uint16, nhận {arr.dtype}")
    return float(np.iinfo(arr.dtype).max)


def write_tiff16_atomic(path: Path, arr_u16: np.ndarray) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tifffile.imwrite(str(tmp), arr_u16, compression="zlib", predictor=True, photometric="minisblack")
    with open(tmp, "rb") as fh:
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def write_png8(path: Path, rgb: np.ndarray) -> None:
    if not cv2.imwrite(str(path), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)):
        raise OSError(f"Không ghi được {path}")


def _resize_h(img: np.ndarray, height: int) -> np.ndarray:
    h, w = img.shape[:2]
    return cv2.resize(img, (round(w * height / h), height), interpolation=cv2.INTER_AREA)


def save_views(out_dir: Path, rgb: np.ndarray, mask: np.ndarray) -> list[str]:
    small_rgb, small_mask = _resize_h(rgb, VIEW_HEIGHT), _resize_h(mask, VIEW_HEIGHT)
    tiles = [composite_view(small_rgb, small_mask, bg) for bg in VIEW_BG.values()]
    mask_rgb = np.repeat(np.round(small_mask * 255).astype(np.uint8)[..., None], 3, axis=2)
    write_png8(out_dir / "tong_the.png", np.concatenate([small_rgb, mask_rgb, *tiles], axis=1))

    y0, y1, x0, x1 = hair_crop_box(mask)
    c_rgb, c_mask = rgb[y0:y1, x0:x1], mask[y0:y1, x0:x1]
    c_tiles = [composite_view(c_rgb, c_mask, VIEW_BG[k]) for k in ("toi", "xanh")]
    c_m = np.repeat(np.round(c_mask * 255).astype(np.uint8)[..., None], 3, axis=2)
    crop = np.concatenate([c_rgb, c_m, *c_tiles], axis=1)
    write_png8(out_dir / "vien_toc_100.png", _resize_h(crop, min(1000, crop.shape[0])))
    return ["tong_the.png", "vien_toc_100.png"]


# --- Chạy ---


def mps_cap_fraction(cap_bytes: int, recommended_bytes: int) -> float:
    """Tỷ lệ trần MPS so với recommendedMaxWorkingSetSize (ARCHITECTURE.md mục 8), kẹp (0, 1]."""
    if cap_bytes <= 0 or recommended_bytes <= 0:
        raise ValueError("Trần và recommendedMaxWorkingSetSize phải > 0")
    return min(cap_bytes / recommended_bytes, 1.0)


def run(
    images: list[Path], out_root: Path, ps_mask_dir: Path | None, fp16: bool, cap_gb: float,
    net_size: int = NET_SIZE,
) -> dict[str, Any]:
    probe_env.configure_offline_env()
    out_root.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {"task_id": "S00-05", "model_dir": str(MODEL_DIR), "images": {}}
    with probe_env.socket_blocker():
        import torch
        import transformers

        device = "mps" if torch.backends.mps.is_available() else "cpu"
        report["device"], report["dtype"] = device, "float16" if fp16 else "float32"
        report["net_size"] = net_size
        if device == "mps":
            rec = int(torch.mps.recommended_max_memory())
            frac = mps_cap_fraction(int(cap_gb * 2**30), rec)
            torch.mps.set_per_process_memory_fraction(frac)
            report["mps_cap"] = {"cap_gb": cap_gb, "recommended_bytes": rec, "fraction": round(frac, 4)}
        report["weights_sha256"] = probe_env.compute_sha256(MODEL_DIR / "model.safetensors")
        base = probe_env.get_phys_footprint_bytes()["phys_footprint_bytes"]
        t0 = time.perf_counter()
        model = transformers.AutoModelForImageSegmentation.from_pretrained(
            str(MODEL_DIR), trust_remote_code=True, local_files_only=True
        )
        model.to(device).eval()
        if fp16:
            model.half()
        report["load_seconds"] = round(time.perf_counter() - t0, 2)
        dtype = torch.float16 if fp16 else torch.float32
        try:
            for path in images:
                sha_before = probe_env.compute_sha256(path)
                rgb, meta = read_jpeg_rgb(path)
                h, w = rgb.shape[:2]
                t1 = time.perf_counter()
                x = torch.from_numpy(preprocess(rgb, net_size)).to(device=device, dtype=dtype)
                with torch.no_grad():
                    pred = model(x)[-1].sigmoid()
                if device == "mps":
                    torch.mps.synchronize()
                pred_np = pred[0, 0].float().cpu().numpy()
                infer_s = time.perf_counter() - t1
                mask = upscale_mask(pred_np, h, w)
                total_s = time.perf_counter() - t1
                del x, pred
                out_dir = out_root / path.stem
                out_dir.mkdir(parents=True, exist_ok=True)
                write_tiff16_atomic(out_dir / "mask_birefnet.tif", mask_to_u16(mask))
                views = save_views(out_dir, rgb, mask)
                ref = None
                if ps_mask_dir is not None:
                    for ext in (".tif", ".tiff", ".png"):
                        if (ps_mask_dir / f"{path.stem}{ext}").is_file():
                            ref = ps_mask_dir / f"{path.stem}{ext}"
                            break
                fp = probe_env.get_phys_footprint_bytes()
                entry: dict[str, Any] = {
                    "size": [w, h],
                    **meta,
                    "inference_seconds": round(infer_s, 2),
                    "inference_plus_upscale_seconds": round(total_s, 2),
                    "peak_phys_footprint_bytes": fp["lifetime_max_phys_footprint_bytes"],
                    "mps_driver_allocated_bytes": int(torch.mps.driver_allocated_memory())
                    if device == "mps"
                    else 0,
                    **mask_stats(mask),
                    "views": views,
                    "photoshop_compare": compare_masks(mask, read_ref_mask(ref))
                    if ref
                    else "Chưa so: chưa có mask Photoshop (cần S00-02 hoặc mask xuất tay)",
                    "source_sha256_unchanged": probe_env.compute_sha256(path) == sha_before,
                }
                report["images"][path.name] = entry
                print(
                    f"{path.name}: suy luận {entry['inference_seconds']} s, "
                    f"đỉnh {entry['peak_phys_footprint_bytes'] / 2**20:.0f} MiB, "
                    f"viền mềm/tiền cảnh {entry['soft_over_fg']}"
                )
        finally:
            del model
            gc.collect()
            if device == "mps":
                torch.mps.empty_cache()
        report["baseline_phys_footprint_bytes"] = base
        report["peak_phys_footprint_bytes"] = probe_env.get_phys_footprint_bytes()[
            "lifetime_max_phys_footprint_bytes"
        ]
    (out_root / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    return report


def find_ref(ps_dir: Path, stem: str) -> Path | None:
    for ext in (".tif", ".tiff", ".png"):
        if (ps_dir / f"{stem}{ext}").is_file():
            return ps_dir / f"{stem}{ext}"
    return None


def compare_only(images: list[Path], out_root: Path, ps_dir: Path) -> dict[str, Any]:
    """So mask BiRefNet đã có với mask Photoshop — không nạp model (chạy được khi Photoshop mở)."""
    rep: dict[str, Any] = {"task_id": "S00-05", "mode": "compare_only", "images": {}}
    for path in images:
        out_dir = out_root / path.stem
        ref_path = find_ref(ps_dir, path.stem)
        if ref_path is None:
            rep["images"][path.name] = "Thiếu mask Photoshop"
            continue
        ours = tifffile.imread(str(out_dir / "mask_birefnet.tif")).astype(np.float32) / 65535.0
        ref_raw = read_ref_mask_raw(ref_path)
        ref = ref_raw.astype(np.float32) / ref_mask_scale(ref_raw)
        metrics = compare_masks(ours, ref)
        rgb, _ = read_jpeg_rgb(path)
        y0, y1, x0, x1 = hair_crop_box(ref)
        crop = rgb[y0:y1, x0:x1]
        rows = [
            np.concatenate(
                [composite_view(crop, m[y0:y1, x0:x1], VIEW_BG[k]) for k in ("toi", "xanh")], axis=1
            )
            for m in (ref, ours)
        ]
        view = np.concatenate(rows, axis=0)
        write_png8(out_dir / "so_sanh_ps_tren_birefnet_duoi.png", _resize_h(view, min(1400, view.shape[0])))
        rep["images"][path.name] = {
            "ref": str(ref_path),
            "ref_dtype": str(ref_raw.dtype),
            "ref_scale": ref_mask_scale(ref_raw),
            "ref_levels": int(np.unique(ref_raw).size),
            **metrics,
            "ps": mask_stats(ref),
            "birefnet": mask_stats(ours),
        }
        print(f"{path.name}: IoU {metrics['iou']}, MAE {metrics['mae']}, MAE dải viền {metrics['edge_band_mae']}")
    (out_root / "compare.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), "utf-8")
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="S00-05: BiRefNet baseline mask")
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=TOOLS_DIR / "s00_05_out")
    ap.add_argument("--ps-mask-dir", type=Path)
    ap.add_argument("--fp16", action="store_true")
    ap.add_argument("--net-size", type=int, default=NET_SIZE, help="Cạnh ảnh vào mạng (mặc định 2048)")
    ap.add_argument("--compare-only", action="store_true", help="Chỉ so với mask Photoshop, không nạp model")
    ap.add_argument("--mps-cap-gb", type=float, default=6.0, help="Trần bộ nhớ MPS (mặc định 6 GB)")
    args = ap.parse_args(argv)
    if args.compare_only:
        if args.ps_mask_dir is None:
            print("LỖI S00-05: --compare-only cần --ps-mask-dir")
            return 1
        try:
            compare_only(args.images, args.out, args.ps_mask_dir)
        except Exception as exc:  # lỗi một dòng, traceback vào log
            logging.basicConfig(filename=args.out / "error.log", level=logging.ERROR)
            logging.getLogger("s00_05").exception("So sánh thất bại")
            print(f"LỖI S00-05: {type(exc).__name__}: {exc}")
            return 1
        return 0
    try:
        rep = run(args.images, args.out, args.ps_mask_dir, args.fp16, args.mps_cap_gb, args.net_size)
    except Exception as exc:  # lỗi một dòng cho người đọc, traceback vào log
        args.out.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=args.out / "error.log", level=logging.ERROR)
        logging.getLogger("s00_05").exception("S00-05 thất bại")
        print(f"LỖI S00-05: {type(exc).__name__}: {exc}")
        return 1
    print(f"Đỉnh phys_footprint: {rep['peak_phys_footprint_bytes'] / 2**20:.0f} MiB; kết quả: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
