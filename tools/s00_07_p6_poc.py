"""S00-07 — PoC (d): P6 trên dữ liệu tổng hợp có α chuẩn (không tải bộ ngoài, không ảnh thật).

Sinh người tổng hợp (thân + tóc tơ siêu lấy mẫu 4×) → ghép tuyến tính lên phông → mã hoá sRGB 8-bit + nhiễu
→ α_PS giả lập (mờ, mất sợi mảnh, 256 mức) → P6 → so α/F/ảnh ghép với chuẩn.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from skimage.color import deltaE_ciede2000, rgb2lab

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "adapters" / "person"))
import p6_matte

W, H, SS = 480, 640, 4


def enc(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)


def dec(x: np.ndarray) -> np.ndarray:
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def make_alpha(rng: np.random.Generator, n_strands: int = 350) -> np.ndarray:
    """α chuẩn (H,W): thân elip + đầu tròn + sợi tóc cong mảnh (0.5–1.6 px), siêu lấy mẫu rồi thu nhỏ."""
    a = np.zeros((H * SS, W * SS), np.uint8)
    cv2.ellipse(a, (W * SS // 2, int(H * 0.78) * SS), (int(W * 0.34) * SS, int(H * 0.30) * SS), 0, 0, 360, 255, -1, cv2.LINE_AA)
    hc, hr = (W * SS // 2, int(H * 0.30) * SS), int(W * 0.15) * SS
    cv2.circle(a, hc, hr, 255, -1, cv2.LINE_AA)
    hair = np.zeros_like(a, dtype=np.float32)
    for _ in range(n_strands):
        th = rng.uniform(-np.pi * 0.95, np.pi * 0.05)
        p0 = np.array([hc[0] + np.cos(th) * hr * 0.92, hc[1] + np.sin(th) * hr * 0.92])
        length = rng.uniform(0.15, 0.7) * hr
        ang = th + rng.normal(0, 0.5)
        ctrl = rng.normal(0, 0.35, 2) * length
        t = np.linspace(0, 1, 24)[:, None]
        end = p0 + length * np.array([np.cos(ang), np.sin(ang)])
        pts = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * (0.5 * (p0 + end) + ctrl) + t**2 * end
        layer = np.zeros_like(a)
        cv2.polylines(layer, [pts.astype(np.int32)], False, 255, max(1, int(rng.uniform(0.5, 1.6) * SS)), cv2.LINE_AA)
        hair = np.maximum(hair, layer.astype(np.float32) * rng.uniform(0.5, 1.0))
    full = np.maximum(a.astype(np.float32), hair) / 255.0
    full = cv2.GaussianBlur(full, (0, 0), 0.5 * SS)
    return cv2.resize(full, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32)


def make_fg(rng: np.random.Generator, hair_rgb: tuple[float, float, float]) -> np.ndarray:
    """F tuyến tính: đầu/tóc = hair_rgb, áo = màu xanh; nhiễu nền thấp tần."""
    f = np.empty((H, W, 3), np.float32)
    f[:] = (0.05, 0.18, 0.30)
    f[: int(H * 0.50)] = hair_rgb
    tex = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 12) * 0.25
    return np.clip(f * (1 + tex[..., None]), 0, 1)


def make_bg(kind: str) -> tuple[np.ndarray, np.ndarray]:
    """Trả (B_thật dùng khi ghép, B_ước lượng đưa cho P6)."""
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 1 - 0.08 * (((xs / W - 0.5) ** 2 + (ys / H - 0.5) ** 2) * 2)
    lvl = {"white": 0.86, "clip": 1.0, "mid": 0.18}[kind.split("+")[0]]
    b = np.repeat((lvl * vig)[..., None], 3, -1) * np.array([1.0, 0.99, 0.97], np.float32)
    b = np.clip(b, 0, 1).astype(np.float32)
    est = np.clip(b * (1 + 0.01 * np.sin(xs / W * 3)[..., None]), 0, 1).astype(np.float32)  # lỗi ước lượng ~1%
    if "+shadow" in kind:
        k = 1 - 0.45 * np.exp(-(((xs - W * 0.5) / (W * 0.5)) ** 2 + ((ys - H * 0.80) / (H * 0.12)) ** 2))
        b = b * k[..., None]
        if kind.startswith("white+shadowk"):
            est = est * k[..., None]  # P-2: P6 nhận B·k(x) từ bản đồ bóng P5
    return b, est


def alpha_ps_sim(alpha: np.ndarray) -> np.ndarray:
    """Giả lập Select Subject: mờ nhẹ, mất sợi mảnh (mở 3×3 trên α), tương phản hoá, 256 mức."""
    a = cv2.GaussianBlur(alpha, (0, 0), 1.2)
    a = np.minimum(a, cv2.dilate(cv2.erode(alpha, np.ones((3, 3), np.uint8)), np.ones((3, 3), np.uint8)) * 1.0 + 0.0)
    a = np.clip((a - 0.5) * 1.6 + 0.5, 0, 1)
    return np.round(a * 255) / 255


def alpha_ps_gamma(alpha: np.ndarray, f: np.ndarray, b: np.ndarray) -> np.ndarray:
    """P-1: α do công cụ làm trên ảnh mã hoá gamma: α_g = (I_g−B_g)·(F_g−B_g)/|F_g−B_g|²."""
    i_g, f_g, b_g = (enc(alpha[..., None] * f + (1 - alpha[..., None]) * b), enc(f), enc(b))
    d = f_g - b_g
    return np.clip(((i_g - b_g) * d).sum(-1) / ((d**2).sum(-1) + 1e-6), 0, 1).astype(np.float32)


def de(a_lin: np.ndarray, b_lin: np.ndarray, mask: np.ndarray) -> dict[str, float]:
    if not mask.any():
        return {"mean": 0.0, "p99": 0.0, "max": 0.0}
    v = deltaE_ciede2000(rgb2lab(enc(a_lin)[mask][None]), rgb2lab(enc(b_lin)[mask][None]))[0]
    return {"mean": float(v.mean()), "p99": float(np.percentile(v, 99)), "max": float(v.max())}


def evaluate(alpha_gt, f_gt, b_true, b_est, alpha_in, tau_c, new_bgs, name):
    img_lin = dec(np.round(enc(alpha_gt[..., None] * f_gt + (1 - alpha_gt[..., None]) * b_true) * 255) / 255).astype(np.float32)
    a6, f6, info = p6_matte.solve_matte(img_lin, b_est, alpha_in, tau_c=tau_c)
    band = (alpha_gt > 0.02) & (alpha_gt < 0.98) | ((alpha_in > 0) & (alpha_in < 1))
    inner_f = p6_matte.estimate_foreground(img_lin, (alpha_in >= 0.995).astype(np.float32))
    res: dict = {"case": name, "tau_c": tau_c, "band_px": int(band.sum()), **info}
    res["sad_alpha_band"] = {"alpha_in": float(np.abs(alpha_in - alpha_gt)[band].sum()), "p6": float(np.abs(a6 - alpha_gt)[band].sum())}
    res["sad_alpha_total_per_px"] = {"alpha_in": float(np.abs(alpha_in - alpha_gt).mean()), "p6": float(np.abs(a6 - alpha_gt).mean())}
    fm = band & (alpha_gt > 0.15)
    res["F_dE_band"] = {"F_hat": de(inner_f, f_gt, fm), "p6": de(f6, f_gt, fm)}
    comp = {"raw(F=I)": (alpha_in, img_lin), "alpha_in+F_hat": (alpha_in, inner_f), "p6": (a6, f6)}
    res["composite"] = {}
    for bn, nb in new_bgs.items():
        gt = alpha_gt[..., None] * f_gt + (1 - alpha_gt[..., None]) * nb
        res["composite"][bn] = {
            k: {"sad_band": float(np.abs(a[..., None] * f + (1 - a[..., None]) * nb - gt)[band].sum()), "dE": de(a[..., None] * f + (1 - a[..., None]) * nb, gt, band)}
            for k, (a, f) in comp.items()
        }
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "tools" / "s00_07_out"))
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(args.seed)
    alpha = make_alpha(rng)
    new_bgs = {"toi": np.full((H, W, 3), (0.03, 0.06, 0.03), np.float32), "sang": np.full((H, W, 3), (0.7, 0.7, 0.55), np.float32)}
    cases = [("toc_toi_phong_trang", "white", (0.02, 0.015, 0.01), "ps"), ("toc_sang_phong_trang", "white", (0.55, 0.42, 0.22), "ps"),
             ("toc_toi_phong_clip", "clip", (0.02, 0.015, 0.01), "ps"), ("toc_toi_phong_xam", "mid", (0.02, 0.015, 0.01), "ps"),
             ("toc_toi_bong_B_khong_k(P-2)", "white+shadow", (0.02, 0.015, 0.01), "ps"), ("toc_toi_bong_B_co_k(P-2)", "white+shadowk", (0.02, 0.015, 0.01), "ps"), ("toc_toi_alpha_gamma(P-1)", "white", (0.02, 0.015, 0.01), "gamma"),
             ("toc_sang_alpha_gamma(P-1)", "white", (0.55, 0.42, 0.22), "gamma")]
    results = []
    for name, bk, hair, mode in cases:
        f = make_fg(rng, hair)
        b_true, b_est = make_bg(bk)
        a_in = alpha_ps_sim(alpha) if mode == "ps" else alpha_ps_gamma(alpha, f, b_true)
        for tau in (0.12,):
            results.append(evaluate(alpha, f, b_true, b_est, a_in, tau, new_bgs, name))
    f = make_fg(rng, (0.02, 0.015, 0.01)); b_true, b_est = make_bg("white")
    sweep = [evaluate(alpha, f, b_true, b_est, alpha_ps_sim(alpha), t, new_bgs, "sweep_toc_toi")
             for t in (0.03, 0.06, 0.12, 0.2, 0.3)]
    f2 = make_fg(rng, (0.78, 0.74, 0.64))
    sweep += [evaluate(alpha, f2, b_true, b_est, alpha_ps_sim(alpha), t, new_bgs, "sweep_toc_nhat") for t in (0.03, 0.06, 0.12, 0.2, 0.3)]
    (out / "result.json").write_text(json.dumps({"cases": results, "tau_sweep": sweep}, indent=1, ensure_ascii=False))
    for r in results + sweep:
        s, c = r["sad_alpha_band"], r["composite"]["sang"]
        print(f'{r["case"]:30s} τ={r["tau_c"]:<5} SADα in/p6 {s["alpha_in"]:8.1f}/{s["p6"]:8.1f}  ΔE ghép sáng raw/F̂/p6 '
              f'{c["raw(F=I)"]["dE"]["mean"]:.2f}/{c["alpha_in+F_hat"]["dE"]["mean"]:.2f}/{c["p6"]["dE"]["mean"]:.2f}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
