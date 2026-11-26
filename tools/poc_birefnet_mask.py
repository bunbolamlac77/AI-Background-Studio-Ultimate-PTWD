"""PoC M0-01B — Tách nền BiRefNet_HR-matting 1024² trên MPS + lọc đạo cụ liên thông.

Bám sát mã nạp đã xác minh ở S00-05 (`git show poc-s00:tools/s00_05_birefnet_baseline.py`):
- `AutoModelForImageSegmentation.from_pretrained(..., trust_remote_code=True, local_files_only=True)`
- `model(x)[-1].sigmoid()`
- Cấm tuyệt đối 2048² trên M1 Pro 16 GB (chỉ dùng 1024²).
- Worker con offline tuần tự, chỉ nhận input 1024×1024 đã thu nhỏ, thoát hẳn sau mỗi lượt.
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import psutil

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from poc_common import (
    assert_photoshop_closed,
    configure_offline_env,
    filter_props_connected_to_head,
    get_memory_pressure_level,
    get_phys_footprint_bytes,
    get_total_ram_bytes,
    load_image_srgb_float,
    render_cutout_checkerboard,
    render_mask_overlay,
    resolve_sample_path,
    save_alpha_uint16,
    save_srgb_uint8,
    socket_blocker,
)

MODEL_DIR = Path("/Users/phuthanh/LLMLocalAI/matting/BiRefNet_HR-matting")
DATA_DIR = Path("/Users/phuthanh/HINHANH/26.10 Stu Win")
OUT_DIR = TOOLS_DIR / "m0_01b_out"

DEFAULT_SAMPLES = ("PWD09579", "PWD09648", "PWD09667", "PWD09671")
DEFAULT_DTYPES = ("fp32", "fp16")
NET_SIZE = 1024
MAX_NET_SIZE = 1024
TARGET_MPS_BYTES = int(9.0 * (1024**3))
PEAK_RAM_LIMIT_GB = 9.5
WORKER_TIMEOUT_S = 240.0
POLL_INTERVAL_S = 0.05

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def preprocess_birefnet(rgb_srgb: np.ndarray, size: int = NET_SIZE) -> np.ndarray:
    """sRGB float32 HxWx3 → float32 1x3xSxS chuẩn hoá ImageNet (đúng quy ước S00-05)."""
    if size <= 0 or size > MAX_NET_SIZE:
        raise ValueError(
            f"Kích thước mạng {size} không hợp lệ (cấm > {MAX_NET_SIZE} trên máy 16 GB)."
        )
    u8 = np.clip(np.round(np.nan_to_num(rgb_srgb, nan=0.0) * 255.0), 0, 255).astype(np.uint8)
    small = cv2.resize(u8, (size, size), interpolation=cv2.INTER_AREA)
    x = small.astype(np.float32) / 255.0
    x = (x - IMAGENET_MEAN) / IMAGENET_STD
    return np.ascontiguousarray(x.transpose(2, 0, 1)[None])


def upscale_alpha_linear(pred: np.ndarray, height: int, width: int) -> np.ndarray:
    """Phóng α_coarse về cỡ ảnh gốc bằng nội suy tuyến tính, kẹp [0, 1]."""
    up = cv2.resize(pred.astype(np.float32), (width, height), interpolation=cv2.INTER_LINEAR)
    return np.clip(up, 0.0, 1.0).astype(np.float32)


def compute_mask_iou(alpha_a: np.ndarray, alpha_b: np.ndarray, threshold: float = 0.5) -> float:
    """Tính IoU nhị phân giữa hai mask tại ngưỡng threshold."""
    ba = alpha_a > threshold
    bb = alpha_b > threshold
    union = int(np.logical_or(ba, bb).sum())
    if union == 0:
        return 1.0
    inter = int(np.logical_and(ba, bb).sum())
    return float(inter / union)


def _run_worker(req_path: Path, res_path: Path) -> int:
    """Tiến trình con offline: đặt trần MPS, nạp BiRefNet_HR-matting 1024², suy luận 1 ảnh."""
    req = json.loads(req_path.read_text(encoding="utf-8"))
    cache_dir = Path(req["hf_cache_dir"])
    configure_offline_env(cache_dir)

    dtype_name: str = req["dtype"]
    input_npy = Path(req["input_npy"])
    output_npy = Path(req["output_npy"])
    model_dir = Path(req["model_dir"])
    net_size = int(req.get("net_size", NET_SIZE))
    if net_size > MAX_NET_SIZE:
        raise ValueError(f"Cấm chạy BiRefNet_HR ở {net_size}² trên máy 16 GB.")

    result: dict[str, Any] = {
        "status": "ERROR",
        "dtype": dtype_name,
        "net_size": net_size,
    }

    with socket_blocker():
        try:
            import torch
            import transformers

            if not torch.backends.mps.is_available():
                raise RuntimeError("PyTorch MPS không khả dụng trên máy này.")

            total_ram = get_total_ram_bytes()
            rec_max = int(torch.mps.recommended_max_memory())
            mps_fraction = min(0.95, TARGET_MPS_BYTES / float(rec_max))
            torch.mps.set_per_process_memory_fraction(mps_fraction)
            result["mps_cap"] = {
                "target_bytes": TARGET_MPS_BYTES,
                "recommended_max_memory_bytes": rec_max,
                "total_ram_bytes": total_ram,
                "fraction": round(mps_fraction, 6),
                "denominator_used": "torch.mps.recommended_max_memory()",
            }

            if dtype_name == "fp32":
                torch_dtype = torch.float32
            elif dtype_name == "fp16":
                torch_dtype = torch.float16
            else:
                raise ValueError(f"dtype không hợp lệ: {dtype_name}")

            t_load0 = time.perf_counter()
            model = transformers.AutoModelForImageSegmentation.from_pretrained(
                str(model_dir),
                trust_remote_code=True,
                local_files_only=True,
            )
            model.to("mps").eval()
            if dtype_name == "fp16":
                model.half()
            torch.mps.synchronize()
            torch.mps.empty_cache()
            load_s = time.perf_counter() - t_load0
            result["load_s"] = round(load_s, 3)

            # Worker chỉ nạp tensor input 1x3x1024x1024, không giữ ảnh full-res
            x_np = np.load(str(input_npy))
            x = torch.from_numpy(x_np).to(device="mps", dtype=torch_dtype)

            t_inf0 = time.perf_counter()
            with torch.no_grad():
                pred = model(x)[-1].sigmoid()
            torch.mps.synchronize()
            pred_np = pred[0, 0].float().cpu().numpy().astype(np.float32)
            infer_s = time.perf_counter() - t_inf0

            del x, pred
            gc.collect()
            torch.mps.empty_cache()

            has_nan = bool(np.isnan(pred_np).any())
            has_inf = bool(np.isinf(pred_np).any())
            np.save(str(output_npy), pred_np)

            fp = get_phys_footprint_bytes()
            mps_driver = int(torch.mps.driver_allocated_memory())
            mps_current = int(torch.mps.current_allocated_memory())

            result.update(
                {
                    "status": "OK",
                    "infer_s": round(infer_s, 3),
                    "has_nan": has_nan,
                    "has_inf": has_inf,
                    "worker_self_phys_footprint_bytes": fp["phys_footprint_bytes"],
                    "worker_self_lifetime_max_bytes": fp["lifetime_max_phys_footprint_bytes"],
                    "mps_driver_allocated_bytes": mps_driver,
                    "mps_current_allocated_bytes": mps_current,
                    "output_shape": list(pred_np.shape),
                }
            )
            res_path.write_text(
                json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            return 0
        except (
            RuntimeError,
            ValueError,
            TypeError,
            OSError,
            KeyError,
            AttributeError,
            ImportError,
            MemoryError,
        ) as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            low = err_msg.lower()
            status = "OOM" if ("out of memory" in low or ("mps" in low and "memory" in low)) else "ERROR"
            result["status"] = status
            result["error"] = err_msg
            result["traceback"] = traceback.format_exc()
            try:
                fp = get_phys_footprint_bytes()
                result["worker_self_lifetime_max_bytes"] = fp["lifetime_max_phys_footprint_bytes"]
            except OSError:
                pass
            try:
                import torch as _t

                if _t.backends.mps.is_available():
                    result["mps_driver_allocated_bytes"] = int(_t.mps.driver_allocated_memory())
                    result["mps_current_allocated_bytes"] = int(_t.mps.current_allocated_memory())
            except (ImportError, RuntimeError):
                pass
            res_path.write_text(
                json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            return 1


def _spawn_worker_and_monitor(req: dict[str, Any], tmp_dir: Path) -> dict[str, Any]:
    """Chạy 1 worker BiRefNet tuần tự, poll ri_phys_footprint, xác nhận PID đã thoát."""
    pressure = get_memory_pressure_level()
    if pressure >= 2:
        raise RuntimeError(
            f"Áp lực RAM ở mức cao (kern.memorystatus_vm_pressure_level={pressure}) — dừng spawn."
        )

    req_path = tmp_dir / "req.json"
    res_path = tmp_dir / "res.json"
    req_path.write_text(json.dumps(req, indent=2, ensure_ascii=False), encoding="utf-8")

    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        "--req",
        str(req_path),
        "--res",
        str(res_path),
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    peak_polled_bytes = 0
    lifetime_max_bytes = 0
    timed_out = False
    t0 = time.monotonic()

    try:
        while proc.poll() is None:
            try:
                fp = get_phys_footprint_bytes(proc.pid)
                peak_polled_bytes = max(peak_polled_bytes, fp["phys_footprint_bytes"])
                lifetime_max_bytes = max(
                    lifetime_max_bytes, fp["lifetime_max_phys_footprint_bytes"]
                )
            except OSError:
                pass
            if time.monotonic() - t0 > WORKER_TIMEOUT_S:
                timed_out = True
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                break
            time.sleep(POLL_INTERVAL_S)
    finally:
        if proc.poll() is None:
            proc.kill()
        stdout_txt, stderr_txt = proc.communicate()
        proc.wait()

    deadline = time.monotonic() + 5.0
    while psutil.pid_exists(proc.pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    pid_still_alive = psutil.pid_exists(proc.pid)

    if res_path.exists():
        res = json.loads(res_path.read_text(encoding="utf-8"))
    else:
        res = {
            "status": "TIMEOUT" if timed_out else "CRASHED",
            "error": (stderr_txt or stdout_txt or "Worker không ghi res.json").strip()[-1000:],
        }

    peak_bytes = max(
        peak_polled_bytes,
        lifetime_max_bytes,
        int(res.get("worker_self_lifetime_max_bytes", 0)),
    )
    res["exit_code"] = int(proc.returncode or 0)
    res["timed_out"] = timed_out
    res["pid_still_alive"] = pid_still_alive
    res["parent_polled_peak_bytes"] = peak_polled_bytes
    res["peak_phys_footprint_bytes"] = peak_bytes
    res["peak_phys_footprint_gb"] = round(peak_bytes / (1024**3), 3)
    res["mps_driver_allocated_gb"] = round(
        int(res.get("mps_driver_allocated_bytes", 0)) / (1024**3), 3
    )
    res["mps_current_allocated_gb"] = round(
        int(res.get("mps_current_allocated_bytes", 0)) / (1024**3), 3
    )
    return res


def _resolve_sample_path(stem: str) -> Path:
    return resolve_sample_path(stem, DATA_DIR)


def run_birefnet_poc(
    sample_stems: list[str],
    dtypes: list[str],
    bg_stem: str = "12",
    out_dir: Path = OUT_DIR,
    filter_props: bool = True,
) -> dict[str, Any]:
    """Chạy tách nền BiRefNet_HR-matting 1024² tuần tự trên danh sách ảnh mẫu."""
    assert_photoshop_closed()
    if not MODEL_DIR.exists():
        raise FileNotFoundError(f"Thiếu model BiRefNet_HR-matting tại {MODEL_DIR}")

    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {
        "task_id": "M0-01B",
        "model_dir": str(MODEL_DIR),
        "net_size": NET_SIZE,
        "filter_props": filter_props,
        "samples": {},
    }

    skipped_dtypes: dict[str, str] = {}

    for stem in sample_stems:
        sample_path = _resolve_sample_path(stem)
        clean_stem = sample_path.stem
        pair_name = f"{clean_stem}_x_{bg_stem}"
        pair_dir = out_dir / pair_name
        pair_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n=== BiRefNet 1024²: {pair_name} ===", flush=True)

        # Đọc ảnh gốc trong tiến trình cha, tạo tensor 1024², giải phóng ảnh full-res trước khi spawn
        subj_srgb = load_image_srgb_float(sample_path)
        subj_h, subj_w = subj_srgb.shape[:2]
        x_1024 = preprocess_birefnet(subj_srgb, NET_SIZE)
        del subj_srgb
        gc.collect()

        runs: dict[str, dict[str, Any]] = {}
        preds_1024: dict[str, np.ndarray] = {}

        ordered_dtypes = list(dtypes)
        if "fp32" in ordered_dtypes and ordered_dtypes[0] != "fp32":
            ordered_dtypes.remove("fp32")
            ordered_dtypes.insert(0, "fp32")

        for dtype_name in ordered_dtypes:
            if dtype_name in skipped_dtypes:
                runs[dtype_name] = {
                    "status": "SKIPPED_AFTER_PREV_FAIL",
                    "dtype": dtype_name,
                    "error": skipped_dtypes[dtype_name],
                }
                print(
                    f"  [{dtype_name}] status=SKIPPED_AFTER_PREV_FAIL ({skipped_dtypes[dtype_name]})",
                    flush=True,
                )
                continue
            if (
                dtype_name == "fp16"
                and "fp32" in runs
                and float(runs["fp32"].get("peak_phys_footprint_gb") or 99.0) > PEAK_RAM_LIMIT_GB
            ):
                runs["fp16"] = {
                    "status": "SKIPPED_FP32_EXCEEDED_LIMIT",
                    "dtype": "fp16",
                }
                continue

            tmp_run = Path(tempfile.mkdtemp(prefix=f"m0_01b_birefnet_{clean_stem}_{dtype_name}_"))
            try:
                in_npy = tmp_run / "input_1024.npy"
                out_npy = tmp_run / "pred_1024.npy"
                np.save(str(in_npy), x_1024)

                req = {
                    "dtype": dtype_name,
                    "net_size": NET_SIZE,
                    "input_npy": str(in_npy),
                    "output_npy": str(out_npy),
                    "model_dir": str(MODEL_DIR),
                    "hf_cache_dir": str(tmp_run / "hf_cache"),
                }
                worker_res = _spawn_worker_and_monitor(req, tmp_run)
                runs[dtype_name] = {
                    "status": worker_res.get("status"),
                    "dtype": dtype_name,
                    "load_s": worker_res.get("load_s"),
                    "infer_s": worker_res.get("infer_s"),
                    "peak_phys_footprint_gb": worker_res.get("peak_phys_footprint_gb"),
                    "peak_phys_footprint_bytes": worker_res.get("peak_phys_footprint_bytes"),
                    "mps_driver_allocated_gb": worker_res.get("mps_driver_allocated_gb"),
                    "mps_current_allocated_gb": worker_res.get("mps_current_allocated_gb"),
                    "has_nan": worker_res.get("has_nan"),
                    "has_inf": worker_res.get("has_inf"),
                    "pid_still_alive": worker_res.get("pid_still_alive"),
                    "mps_cap": worker_res.get("mps_cap"),
                }
                if worker_res.get("error"):
                    runs[dtype_name]["error"] = worker_res.get("error")
                if worker_res.get("status") == "OK" and out_npy.exists():
                    preds_1024[dtype_name] = np.load(str(out_npy)).astype(np.float32)
                elif worker_res.get("status") in ("TIMEOUT", "OOM"):
                    skipped_dtypes[dtype_name] = (
                        f"Bỏ qua sau khi {stem} gặp {worker_res.get('status')}: "
                        f"{(worker_res.get('error') or '')[:200]}"
                    )

                r = runs[dtype_name]
                print(
                    f"  [{dtype_name}] status={r['status']} load={r.get('load_s')}s "
                    f"infer={r.get('infer_s')}s peak={r.get('peak_phys_footprint_gb')}GB "
                    f"mps_drv={r.get('mps_driver_allocated_gb')}GB nan={r.get('has_nan')}",
                    flush=True,
                )
            finally:
                shutil.rmtree(tmp_run, ignore_errors=True)

        iou_fp16_vs_fp32: float | None = None
        max_diff_fp16_vs_fp32: float | None = None
        if (
            "fp32" in preds_1024
            and "fp16" in preds_1024
            and not (runs["fp16"].get("has_nan") or runs["fp32"].get("has_nan"))
        ):
            iou_fp16_vs_fp32 = round(compute_mask_iou(preds_1024["fp16"], preds_1024["fp32"]), 5)
            max_diff_fp16_vs_fp32 = round(
                float(np.max(np.abs(preds_1024["fp16"] - preds_1024["fp32"]))), 5
            )

        primary_dtype = "fp32" if "fp32" in preds_1024 else next(iter(preds_1024), None)
        if primary_dtype is None:
            raise RuntimeError(f"BiRefNet không tạo được mask hợp lệ cho {stem}.")

        # Phóng mask thô lên cỡ ảnh gốc và chạy lọc đạo cụ
        alpha_raw = upscale_alpha_linear(preds_1024[primary_dtype], subj_h, subj_w)
        alpha_filtered, prop_info = filter_props_connected_to_head(alpha_raw, enable=filter_props)

        subj_srgb = load_image_srgb_float(sample_path)
        save_alpha_uint16(pair_dir / "alpha_raw.png", alpha_raw)
        save_alpha_uint16(pair_dir / "alpha_filtered.png", alpha_filtered)
        save_srgb_uint8(
            pair_dir / "overlay_raw.jpg",
            render_mask_overlay(subj_srgb, alpha_raw, long_edge=1600),
            jpeg_quality=90,
        )
        save_srgb_uint8(
            pair_dir / "overlay_filtered.jpg",
            render_mask_overlay(subj_srgb, alpha_filtered, long_edge=1600),
            jpeg_quality=90,
        )
        save_srgb_uint8(
            pair_dir / "cutout.png",
            render_cutout_checkerboard(subj_srgb, alpha_filtered, long_edge=1600),
        )
        del subj_srgb
        gc.collect()

        sample_entry: dict[str, Any] = {
            "pair": pair_name,
            "sample_path": str(sample_path),
            "sample_size": [subj_w, subj_h],
            "net_size": NET_SIZE,
            "primary_dtype": primary_dtype,
            "runs": runs,
            "iou_fp16_vs_fp32": iou_fp16_vs_fp32,
            "max_abs_diff_fp16_vs_fp32": max_diff_fp16_vs_fp32,
            "prop_filter": prop_info,
        }
        (pair_dir / "birefnet_metrics.json").write_text(
            json.dumps(sample_entry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        summary["samples"][pair_name] = sample_entry
        print(
            f"  [prop_filter] components={prop_info['num_components']} "
            f"dropped_pct={prop_info['dropped_area_pct']}% note={prop_info['note']} "
            f"iou_fp16_fp32={iou_fp16_vs_fp32}",
            flush=True,
        )

    stray_workers: list[int] = []
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            cmdline = proc.info.get("cmdline") or []
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if (
            proc.info["pid"] != os.getpid()
            and any("poc_birefnet_mask.py" in a for a in cmdline)
            and "--worker" in cmdline
        ):
            stray_workers.append(int(proc.info["pid"]))
    summary["stray_worker_pids"] = stray_workers

    (out_dir / "birefnet_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"\nHoàn tất BiRefNet M0-01B. Số worker sót: {len(stray_workers)}", flush=True)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="PoC M0-01B: tách nền BiRefNet_HR-matting 1024² trên Apple Silicon MPS"
    )
    parser.add_argument("--worker", action="store_true", help="Chế độ tiến trình con suy luận")
    parser.add_argument("--req", type=Path, help="Đường dẫn JSON yêu cầu (chế độ worker)")
    parser.add_argument("--res", type=Path, help="Đường dẫn JSON kết quả (chế độ worker)")
    parser.add_argument("--samples", nargs="+", default=list(DEFAULT_SAMPLES))
    parser.add_argument(
        "--dtypes", nargs="+", default=list(DEFAULT_DTYPES), choices=["fp32", "fp16"]
    )
    parser.add_argument("--bg-stem", type=str, default="12")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument(
        "--no-filter-props",
        action="store_true",
        help="Tắt lọc đạo cụ liên thông (alpha_filtered = alpha_raw)",
    )
    args = parser.parse_args()

    if args.worker:
        if args.req is None or args.res is None:
            raise SystemExit("Chế độ --worker yêu cầu --req và --res.")
        return _run_worker(args.req, args.res)

    run_birefnet_poc(
        sample_stems=list(args.samples),
        dtypes=list(args.dtypes),
        bg_stem=args.bg_stem,
        out_dir=args.out_dir,
        filter_props=not args.no_filter_props,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
