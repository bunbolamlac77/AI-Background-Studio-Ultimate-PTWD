"""S00-11 bước 1: chạy thử DA-V2 Metric (small|base) — nạp, suy luận, bộ nhớ, đối chiếu với mã gốc.

Một model mỗi lần chạy (INV-09), offline + chốt socket (INV-10), đo `phys_footprint`.
Ảnh: tổng hợp (mặc định) hoặc `--image` (JPEG 8-bit sRGB).
`--eval DIR --mask-root M --height-m H`: đo sai số chiều cao người (mask từ S00-05), `H_cs`, chân trời.
Hình học: camera pinhole (cx, cy giữa ảnh), f từ EXIF FocalLengthIn35mmFilm; trục Y hướng xuống.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import tifffile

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


HYPERSIM_F_OVER_DIAG = (512 / np.tan(np.radians(30))) / 1280  # 1024×768, hFOV 60° — giả thuyết G-2, CTN


def focal_px_from_35mm(f35: float, w: int, h: int) -> float:
    """f (px) từ tiêu cự quy đổi 35 mm, theo đường chéo (36×24 mm)."""
    if f35 <= 0:
        raise ValueError("Thiếu FocalLengthIn35mmFilm")
    return f35 * float(np.hypot(w, h)) / float(np.hypot(36.0, 24.0))


def rays(us: np.ndarray, vs: np.ndarray, f: float, cx: float, cy: float) -> np.ndarray:
    return np.stack([(us - cx) / f, (vs - cy) / f, np.ones_like(us, dtype=np.float64)], -1)


def fit_plane_ransac(
    pts: np.ndarray, thr: float = 0.02, iters: int = 500, seed: int = 0
) -> tuple[np.ndarray, float, float]:
    """Mặt phẳng n·P + d = 0 (|n| = 1, d > 0: camera ở phía n). Trả (n, d, tỷ lệ inlier)."""
    if len(pts) < 3:
        raise ValueError("Không đủ điểm sàn")
    rng = np.random.default_rng(seed)
    best = np.zeros(len(pts), bool)
    for _ in range(iters):
        a, b, c = pts[rng.choice(len(pts), 3, replace=False)]
        n = np.cross(b - a, c - a)
        if np.linalg.norm(n) < 1e-12:
            continue
        n /= np.linalg.norm(n)
        inl = np.abs(pts @ n - n @ a) < thr
        if inl.sum() > best.sum():
            best = inl
    q = pts[best]
    c = q.mean(0)
    n = np.linalg.svd(q - c, full_matrices=False)[2][-1]
    d = -float(n @ c)
    if d < 0:
        n, d = -n, -d
    return n, d, float(best.mean())


def horizon_v(n: np.ndarray, f: float, cy: float) -> float:
    """Dòng ảnh của chân trời tại cột giữa (phương (0, dy, 1) song song mặt sàn)."""
    return cy + f * (-n[2] / n[1])


def height_on_plane(
    n: np.ndarray, d: float, f: float, cx: float, cy: float,
    foot_uv: tuple[float, float], head_uv: tuple[float, float],
) -> float:
    """Chân = tia chân ∩ sàn; đầu = điểm trên pháp tuyến qua chân gần tia đầu nhất → độ cao."""
    rf = rays(np.array([foot_uv[0]]), np.array([foot_uv[1]]), f, cx, cy)[0]
    foot = rf * (-d / float(n @ rf))
    rh = rays(np.array([head_uv[0]]), np.array([head_uv[1]]), f, cx, cy)[0]
    a = np.stack([n, -rh], 1)
    s, _ = np.linalg.lstsq(a, -foot, rcond=None)[0]
    return float(s)


def height_g1(h_cs: float, v_foot: float, v_head: float, v_h: float) -> float:
    """G-1 (ARCHITECTURE 14.1): máy gần ngang, f triệt tiêu."""
    return h_cs * (v_foot - v_head) / (v_foot - v_h)


def person_keypoints(mask: np.ndarray, thr: float = 0.5) -> tuple[tuple[float, float], tuple[float, float]]:
    """(đỉnh đầu, đáy chân) (u, v) của thành phần liên thông lớn nhất."""
    m = (mask >= thr).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n < 2:
        raise ValueError("Mask không có người")
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    ys, xs = np.nonzero(lab == k)
    top, bot = int(ys.min()), int(ys.max())
    band = max(3, (bot - top) // 100)
    head = (float(xs[ys <= top + band].mean()), float(top))
    foot = (float(np.median(xs[ys >= bot - band])), float(bot))
    return head, foot


def floor_points(
    depth: np.ndarray, mask: np.ndarray, f: float, frac: float = 0.25, step: int = 8, pad: int = 60
) -> np.ndarray:
    """Điểm 3D ở dải đáy ảnh, ngoài mask người (nới pad px)."""
    h, w = depth.shape
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * pad + 1, 2 * pad + 1))
    person = cv2.dilate((mask > 0.05).astype(np.uint8), k).astype(bool)
    vs, us = np.mgrid[int(h * (1 - frac)):h:step, 0:w:step]
    keep = ~person[vs, us]
    us, vs = us[keep].astype(np.float64), vs[keep].astype(np.float64)
    return rays(us, vs, f, w / 2, h / 2) * depth[vs.astype(int), us.astype(int)][:, None]


def eval_scene(depth: np.ndarray, mask: np.ndarray, f: float) -> tuple[dict, np.ndarray, float]:
    """Mặt sàn → `H_cs`, chúi, chân trời (không cần chiều cao người)."""
    h = depth.shape[0]
    n, d, inl = fit_plane_ransac(floor_points(depth, mask, f))
    v_h = horizon_v(n, f, h / 2)
    return {
        "H_cs_m": round(d, 3), "plane_inlier_frac": round(inl, 3),
        "pitch_deg": round(float(np.degrees(np.arcsin(np.clip(-n[2], -1, 1)))), 2),
        "horizon_v": round(v_h, 1), "horizon_off_frac_h": round((v_h - h / 2) / h, 4),
    }, n, d


def eval_image(depth: np.ndarray, mask: np.ndarray, f: float, height_m: float) -> dict:
    h, w = depth.shape
    cx, cy = w / 2, h / 2
    head, foot = person_keypoints(mask)
    scene, n, d = eval_scene(depth, mask, f)
    v_h = scene["horizon_v"]
    band = (mask >= 0.5) & (np.arange(h)[:, None] >= foot[1] - 30)
    z_foot = float(np.median(depth[band]))
    est = {
        "pinhole_exif_f": z_foot * (foot[1] - head[1]) / f,
        "ray_plane": height_on_plane(n, d, f, cx, cy, foot, head),
        "g1": height_g1(d, foot[1], head[1], v_h),
    }
    return {
        "head_uv": [round(x, 1) for x in head], "foot_uv": [round(x, 1) for x in foot],
        "z_foot_m": round(z_foot, 3), **scene,
        "height_m": {k: round(v, 3) for k, v in est.items()},
        "rel_err": {k: round(v / height_m - 1, 4) for k, v in est.items()},
    }


def summarize(rel_errs: list[float]) -> dict:
    a = np.abs(np.asarray(rel_errs))
    return {"n": int(a.size), "median_abs": round(float(np.median(a)), 4), "max_abs": round(float(a.max()), 4),
            "pass_median_10": bool(np.median(a) <= 0.10), "pass_max_20": bool(a.max() <= 0.20)}


def read_f35(path: Path) -> float:
    from PIL import Image

    with Image.open(path) as im:
        return float(im.getexif().get_ifd(0x8769).get(41989) or 0)


def run_eval(
    model_name: str, img_dir: Path, mask_root: Path, height_m: float | None, cap_gb: float,
    only: list[str] | None = None,
) -> dict:
    """height_m None → chỉ đo cảnh (`H_cs`, chúi, chân trời)."""
    if photoshop_running():
        raise SystemExit("⛔ Photoshop đang mở — đóng Photoshop trước khi chạy model (INV-09)")
    probe_env.configure_offline_env()
    spec = s2_depth.MODELS[model_name]
    if probe_env.compute_sha256(spec["path"]) != spec["sha256"]:
        raise SystemExit("⛔ SHA-256 trọng số không khớp")
    rep: dict = {"task_id": "S00-11", "model": model_name, "height_true_m": height_m, "images": {}}
    with probe_env.socket_blocker():
        import torch

        device = "mps" if torch.backends.mps.is_available() else "cpu"
        if device == "mps":
            torch.mps.set_per_process_memory_fraction(
                min(cap_gb * 2**30 / int(torch.mps.recommended_max_memory()), 1.0))
        model = s2_depth.build_model(model_name).to(device)
        for path in sorted(img_dir.glob("*.jpg")):
            if only and path.name not in only:
                continue
            sha0 = probe_env.compute_sha256(path)
            bgr = cv2.imread(str(path), cv2.IMREAD_COLOR)
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            depth = s2_depth.predict_depth(model, rgb, device)
            mask = tifffile.imread(mask_root / path.stem / "mask_birefnet.tif").astype(np.float32) / 65535
            f = focal_px_from_35mm(read_f35(path), rgb.shape[1], rgb.shape[0])
            e = eval_image(depth, mask, f, height_m) if height_m else eval_scene(depth, mask, f)[0]
            e["f_px"] = round(f, 1)
            e["source_unchanged"] = probe_env.compute_sha256(path) == sha0
            rep["images"][path.name] = e
        rep["peak_phys_footprint_bytes"] = probe_env.get_phys_footprint_bytes()[
            "lifetime_max_phys_footprint_bytes"]
    ims = list(rep["images"].values())
    if not height_m:
        return rep
    rep["summary"] = {k: summarize([e["rel_err"][k] for e in ims]) for k in ims[0]["rel_err"]}
    ratios = [height_m / e["height_m"]["ray_plane"] for e in ims]
    rep["g2_scale_needed_median"] = round(float(np.median(ratios)), 4)
    f_over_diag = ims[0]["f_px"] / float(np.hypot(*rgb.shape[:2]))
    rep["g2_scale_hypothesis_f_ratio"] = round(f_over_diag / HYPERSIM_F_OVER_DIAG, 4)
    return rep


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
    ap.add_argument("--eval", type=Path, help="Thư mục ảnh JPEG có người")
    ap.add_argument("--mask-root", type=Path, help="Thư mục mask S00-05 (<stem>/mask_birefnet.tif)")
    ap.add_argument("--height-m", type=float, help="Chiều cao thật (m)")
    ap.add_argument("--only", nargs="+", help="Chỉ các tên tệp này")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.eval:
        if not args.mask_root:
            raise SystemExit("⛔ --eval cần --mask-root")
        rep = run_eval(args.model, args.eval, args.mask_root, args.height_m, args.cap_gb, args.only)
    else:
        rep = run(args.model, args.image, args.cap_gb)
    text = json.dumps(rep, ensure_ascii=False, indent=1)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, "utf-8")
    print(text)


if __name__ == "__main__":
    main()
