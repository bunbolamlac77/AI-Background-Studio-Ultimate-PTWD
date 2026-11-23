"""S00-11 bước 1: chạy thử DA-V2 Metric (small|base) — nạp, suy luận, bộ nhớ, đối chiếu với mã gốc.

Một model mỗi lần chạy (INV-09), offline + chốt socket (INV-10), đo `phys_footprint`.
Ảnh: tổng hợp (mặc định) hoặc `--image` (JPEG 8-bit sRGB). Chưa tính sai số chiều cao (cần golden O2).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import probe_env

from scene import s2_depth


def synthetic_room(h: int = 2000, w: int = 3000) -> np.ndarray:
    """Phòng giả: sàn xa dần, tường, một hộp — sRGB [0,1] float32."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.empty((h, w, 3), np.float32)
    img[:] = (0.75, 0.72, 0.68)
    floor = yy > h * 0.55
    t = (yy - h * 0.55) / (h * 0.45)
    img[floor] = np.stack([0.35 + 0.3 * t, 0.25 + 0.2 * t, 0.18 + 0.1 * t], -1)[floor]
    img[(xx // 120 + yy // 120) % 2 == 0] *= 0.97
    cv2.rectangle(img, (int(w * 0.6), int(h * 0.45)), (int(w * 0.75), int(h * 0.8)), (0.2, 0.3, 0.5), -1)
    return img


def photoshop_running() -> bool:
    """INV-09: Photoshop là tiến trình nặng; không chạy model song song."""
    import psutil

    for proc in psutil.process_iter(["name"]):
        try:
            if (proc.info["name"] or "").startswith("Adobe Photoshop"):
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


def run(model_name: str, image: Path | None, cap_gb: float) -> dict:
    if photoshop_running():
        raise SystemExit("⛔ Photoshop đang mở — đóng Photoshop trước khi chạy model (INV-09)")
    probe_env.configure_offline_env()
    spec = s2_depth.MODELS[model_name]
    rep: dict = {"task_id": "S00-11", "model": model_name, "weights": str(spec["path"])}
    sha = probe_env.compute_sha256(spec["path"])
    if sha != spec["sha256"]:
        raise SystemExit(f"⛔ SHA-256 trọng số không khớp: {sha}")
    rep["weights_sha256"] = sha
    if image:
        bgr = cv2.imread(str(image), cv2.IMREAD_COLOR)
        if bgr is None:
            raise SystemExit("⛔ Không đọc được ảnh")
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    else:
        rgb = synthetic_room()
        bgr = (cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR) * 255).round().astype(np.uint8)
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    rep["size"] = [rgb.shape[1], rgb.shape[0]]
    with probe_env.socket_blocker():
        import torch

        device = "mps" if torch.backends.mps.is_available() else "cpu"
        if device == "mps":
            rec = int(torch.mps.recommended_max_memory())
            torch.mps.set_per_process_memory_fraction(min(cap_gb * 2**30 / rec, 1.0))
        rep["device"] = device
        t0 = time.perf_counter()
        model = s2_depth.build_model(model_name).to(device)
        rep["load_seconds"] = round(time.perf_counter() - t0, 2)
        times = []
        for _ in range(3):
            t1 = time.perf_counter()
            depth = s2_depth.predict_depth(model, rgb, device)
            times.append(round(time.perf_counter() - t1, 2))
        rep["infer_seconds"] = times
        ref = model.infer_image(bgr)  # đường gốc (BGR uint8, cùng thiết bị)
        rep["max_abs_diff_vs_original_m"] = float(np.abs(depth - ref).max())
        rep["depth_m"] = {k: round(float(f(depth)), 3) for k, f in
                          (("min", np.min), ("median", np.median), ("max", np.max))}
        rep["finite"] = bool(np.isfinite(depth).all())
        fp = probe_env.get_phys_footprint_bytes()
        rep["peak_phys_footprint_bytes"] = fp["lifetime_max_phys_footprint_bytes"]
    return rep


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(s2_depth.MODELS), required=True)
    ap.add_argument("--image", type=Path)
    ap.add_argument("--cap-gb", type=float, default=6.0)
    args = ap.parse_args()
    print(json.dumps(run(args.model, args.image, args.cap_gb), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
