"""P6 (prototype S00-07) — giải α, F trên dải viền. Hàm thuần numpy/OpenCV, không torch.

Không gian tuyến tính float32 [0,1]. I = αF + (1−α)B. Theo đặc tả v2 mục 6.6.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

EPS = 1e-6
RADII = (2, 4, 8, 16, 32, 64)


def estimate_foreground(img: np.ndarray, weight: np.ndarray, min_den: float = 0.05) -> np.ndarray:
    """F̂: chuẩn hoá tích chập đa mức, gieo từ pixel có weight > 0 (α = 1)."""
    out = np.zeros_like(img)
    done = np.zeros(weight.shape, bool)
    for r in RADII:
        num = cv2.GaussianBlur(img * weight[..., None], (0, 0), r)
        den = cv2.GaussianBlur(weight, (0, 0), r)
        ok = (den > min_den) & ~done
        out[ok] = num[ok] / den[ok][:, None]
        done |= ok
    out[~done] = img[~done]
    return out


def solve_matte(
    img: np.ndarray, bg: np.ndarray, alpha_ps: np.ndarray, *, tau_c: float = 0.12,
    band_px: int = 3, clip_thr: float = 0.99, a_min: float = 0.15, inner_thr: float = 0.995,
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Trả (α, F, info). img, bg: (H,W,3) tuyến tính; alpha_ps: (H,W) [0,1]."""
    if img.shape != bg.shape or img.shape[:2] != alpha_ps.shape:
        raise ValueError("Kích thước img/bg/alpha_ps không khớp")
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * band_px + 1, 2 * band_px + 1))
    soft = ((alpha_ps > 0) & (alpha_ps < 1)).astype(np.uint8)
    band = cv2.dilate(soft, k).astype(bool) | (alpha_ps < inner_thr) & cv2.dilate((alpha_ps > 0).astype(np.uint8), k).astype(bool)
    inner = alpha_ps >= inner_thr
    f_hat = estimate_foreground(img, inner.astype(np.float32))
    d = f_hat - bg
    c = np.sqrt((d**2).sum(-1))
    clipped = (bg.max(-1) >= clip_thr) | (img.max(-1) >= clip_thr) & (bg.max(-1) >= clip_thr - 0.05)
    a_proj = np.clip(((img - bg) * d).sum(-1) / (c**2 + EPS), 0, 1)
    conf = np.clip((c - tau_c) / tau_c, 0, 1)
    conf[clipped] = 0
    alpha = alpha_ps.copy()
    alpha[band] = (conf * a_proj + (1 - conf) * alpha_ps)[band]
    solve = band & (alpha >= a_min) & (c >= tau_c) & ~clipped
    f_solved = (img - (1 - alpha)[..., None] * bg) / np.maximum(alpha, a_min)[..., None]
    f = np.where(inner[..., None], img, f_hat)
    f = np.where(solve[..., None], f_solved, f)
    f = np.clip(np.nan_to_num(f, nan=0.0, posinf=1.0, neginf=0.0), 0, 1).astype(np.float32)
    info = {"band_frac": float(band.mean()), "solved_frac": float(solve.mean()), "clipped_frac": float(clipped.mean())}
    return np.clip(alpha, 0, 1).astype(np.float32), f, info
