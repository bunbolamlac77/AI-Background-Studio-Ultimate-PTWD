"""S00-08 — PoC (e): P3-lite (ước lượng phông B) + P5 (bù đạo cụ, tách bóng sàn) trên ảnh phông trắng.

Làm việc ở proxy (mặc định 1/4), không gian tuyến tính. I ≈ k·B với k ∈ [k_min, 1.02] và góc sắc độ < τ → phông/bóng.
Đầu ra: overlay để soi mắt + số đo + quét ngưỡng (k_min, τ). Nguồn chỉ đọc.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_env
import s00_05_birefnet_baseline as s5
import s00_06_psd_poc as m6

ROOT = Path(__file__).resolve().parent.parent
K_MAX = 1.10
DEG = 6


def design(h: int, w: int, step: int = 1) -> np.ndarray:
    ys, xs = np.mgrid[0:h:step, 0:w:step]
    x, y = xs.ravel() / w * 2 - 1, ys.ravel() / h * 2 - 1
    return np.stack([x**i * y**j for i in range(DEG + 1) for j in range(DEG + 1 - i)], axis=1).astype(np.float64)


def fit_background(lin: np.ndarray, valid: np.ndarray, iters: int = 6, n: int = 60000, seed: int = 0) -> np.ndarray:
    """Đa thức bậc 4 theo từng kênh, IRLS Tukey; `valid` = mẫu giấy phông. Trả B (H,W,3) tuyến tính."""
    h, w = valid.shape
    X = design(h, w)
    idx = np.flatnonzero(valid.ravel())
    if idx.size < 1000:
        raise ValueError("Quá ít pixel phông để fit B")
    idx = np.random.default_rng(seed).choice(idx, size=min(n, idx.size), replace=False)
    out = np.empty_like(lin)
    for c in range(3):
        y = lin[..., c].ravel()[idx].astype(np.float64)
        Xs = X[idx]
        wts = np.ones_like(y)
        for _ in range(iters):
            coef, *_ = np.linalg.lstsq(Xs * wts[:, None], y * wts, rcond=None)
            r = y - Xs @ coef
            s = 1.4826 * np.median(np.abs(r)) + 1e-6
            u = r / (4.685 * s)
            wts = np.where(np.abs(u) < 1, (1 - u**2) ** 2, 0.0)
            wts = np.sqrt(wts)
        out[..., c] = (X @ coef).reshape(h, w)
    return np.clip(out, 1e-4, None).astype(np.float32)


def bg_like(lin: np.ndarray, B: np.ndarray, k_min: float, tau_deg: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Trả (is_bg, k, angle°). k = I·B/B·B; góc giữa I và B."""
    dot = (lin * B).sum(-1)
    k = dot / (B * B).sum(-1)
    cosang = dot / (np.linalg.norm(lin, axis=-1) * np.linalg.norm(B, axis=-1) + 1e-9)
    ang = np.degrees(np.arccos(np.clip(cosang, -1, 1)))
    return (k >= k_min) & (k <= K_MAX) & (ang < tau_deg), k, ang


def classify(nonbg: np.ndarray, person: np.ndarray, min_area_frac: float = 0.0005, near_frac: float = 0.01
             ) -> tuple[list[dict[str, Any]], np.ndarray]:
    h, w = nonbg.shape
    kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    cand = cv2.morphologyEx((nonbg & ~person).astype(np.uint8), cv2.MORPH_OPEN, kern)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(cand, connectivity=8)
    dist = cv2.distanceTransform((~person).astype(np.uint8), cv2.DIST_L2, 3)
    comps, keep = [], np.zeros((h, w), bool)
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if area < min_area_frac * h * w:
            continue
        reg = lab == i
        dmin = float(dist[reg].min())
        touch_edge = x == 0 or y == 0 or x + bw >= w or y + bh >= h
        if dmin <= near_frac * h:
            cls, keep_it = "Đạo cụ (Giữ)", True
        elif touch_edge:
            cls, keep_it = "Thiết bị (Bỏ)", False
        else:
            cls, keep_it = "Giữ kèm ⚠", True
        comps.append({"id": i, "class": cls, "area_frac": round(float(area) / (h * w), 5), "bbox": [int(x), int(y), int(bw), int(bh)],
                      "dist_to_person_px": round(dmin, 1)})
        if keep_it:
            keep |= reg
    return comps, keep


def overlay(rgb8: np.ndarray, person: np.ndarray, keep: np.ndarray, shadow: np.ndarray) -> np.ndarray:
    o = rgb8.astype(np.float32).copy()
    for mk, col in ((person, (0, 120, 255)), (keep, (255, 40, 40)), (shadow, (255, 200, 0))):
        o[mk] = 0.55 * o[mk] + 0.45 * np.array(col, np.float32)
    return o.astype(np.uint8)


def run_one(src: Path, mask_path: Path, out: Path, scale: float, k_min: float, tau: float, sweep: bool) -> dict[str, Any]:
    rgb, _ = s5.read_jpeg_rgb(src)
    h0, w0 = rgb.shape[:2]
    w, h = round(w0 * scale), round(h0 * scale)
    P = cv2.resize(rgb, (w, h), interpolation=cv2.INTER_AREA)
    a = cv2.resize(s5.read_ref_mask(mask_path), (w, h), interpolation=cv2.INTER_AREA)
    person = a > 0.5
    from PIL import Image

    with Image.open(src) as im:
        icc = m6.Icc(im.info["icc_profile"], out)
    lin = icc.dec(P.astype(np.float32) / 255.0)
    near = cv2.dilate(person.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.02 * h) + 1,) * 2)) > 0
    lum = lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    valid = (~near) & (lum > 0.35)  # giấy phông sáng, ngoài mask nở 2%
    B = fit_background(lin, valid)
    for _ in range(2):  # tinh lại chỉ trên pixel đã nhận là phông
        isbg, k, _ang = bg_like(lin, B, k_min, tau)
        B = fit_background(lin, isbg & ~near & (k > 0.9))
    isbg, k, _ang = bg_like(lin, B, k_min, tau)
    comps, keep = classify(~isbg, person)
    shadow = isbg & (k < 0.9) & (~person) & (~keep)
    cv2.imwrite(str(out / "overlay.png"), cv2.cvtColor(overlay(P, person, keep, shadow), cv2.COLOR_RGB2BGR))
    cv2.imwrite(str(out / "B_est.png"), cv2.cvtColor((icc.enc(B) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR))
    cv2.imwrite(str(out / "k_map.png"), (np.clip(k, 0, 1.2) / 1.2 * 255).astype(np.uint8))
    S = np.clip(k, 0, 1.2)
    cv2.imwrite(str(out / "shadow_S.png"), (np.where(isbg & ~person, S, 1.0) / 1.2 * 255).astype(np.uint8))
    res: dict[str, Any] = {
        "image": src.name, "proxy": [w, h], "k_min": k_min, "k_max": K_MAX, "deg": DEG, "tau_deg": tau,
        "person_frac": round(float(person.mean()), 4), "valid_frac": round(float(valid.mean()), 4),
        "bg_frac_outside_person": round(float((isbg & ~person).sum() / (~person).sum()), 4),
        "props_keep_frac": round(float(keep.mean()), 5), "shadow_frac": round(float(shadow.mean()), 5),
        "shadow_mean_k": round(float(k[shadow].mean()), 3) if shadow.any() else None, "components": comps,
        "B_fit_residual_valid": round(float(np.abs(lin - B)[valid & isbg].mean()), 5),
    }
    if sweep:
        grid = []
        for km in (0.15, 0.30, 0.50):
            for t in (2.0, 4.0, 6.0, 10.0, 15.0):
                bgx, kx, _ = bg_like(lin, B, km, t)
                cs, kp = classify(~bgx, person)
                grid.append({"k_min": km, "tau": t, "keep_frac": round(float(kp.mean()), 5), "n_comp": len(cs),
                             "n_keep": sum(c["class"] != "Thiết bị (Bỏ)" for c in cs),
                             "shadow_frac": round(float((bgx & (kx < 0.9) & ~person & ~kp).mean()), 5)})
        res["sweep"] = grid
    return res


def main(argv: list[str] | None = None) -> int:
    global K_MAX, DEG
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--mask-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "tools" / "s00_08_out")
    ap.add_argument("--scale", type=float, default=0.25)
    ap.add_argument("--k-min", type=float, default=0.15)
    ap.add_argument("--tau", type=float, default=6.0)
    ap.add_argument("--k-max", type=float, default=K_MAX)
    ap.add_argument("--deg", type=int, default=DEG)
    ap.add_argument("--sweep", action="store_true")
    a = ap.parse_args(argv)
    K_MAX, DEG = a.k_max, a.deg
    allres = []
    for src in a.images:
        sha0 = probe_env.compute_sha256(src)
        o = a.out / src.stem
        o.mkdir(parents=True, exist_ok=True)
        r = run_one(src, a.mask_dir / f"{src.stem}.tif", o, a.scale, a.k_min, a.tau, a.sweep)
        r["source_sha256_unchanged"] = probe_env.compute_sha256(src) == sha0
        (o / "result.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), "utf-8")
        allres.append(r)
        print(src.name, {k: v for k, v in r.items() if k not in ("components", "sweep")})
        for c in r["components"]:
            print("   ", c)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
