"""S00-06 — PoC (b): dựng PSD 16-bit bằng `build_psd.jsx`, so flatten của Photoshop với kết quả "app" (numpy).

Pipeline "app" (tuyến tính float32): nền × bóng → người (α, F hoà hợp) → light wrap → grain.
Layer PSD theo ARCHITECTURE 14.4 (bù gamma). Chỉ dùng ảnh nguồn đọc-chỉ; xuất vào `--work`.
"""
from __future__ import annotations

import argparse
import json
import secrets
import struct
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import tifffile
from PIL import Image
from skimage import color

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_env
import s00_02_get_mask as g2
import s00_05_birefnet_baseline as s5

ROOT = Path(__file__).resolve().parent.parent
BUILD_PSD = ROOT / "adapters" / "photoshop" / "build_psd.jsx"
EPS_A = 1.0 / 255.0  # α nhỏ hơn: không giải F' (kẹp)


def _tags(raw: bytes) -> dict[str, bytes]:
    n = struct.unpack(">I", raw[128:132])[0]
    out = {}
    for i in range(n):
        sig, off, sz = struct.unpack(">4sII", raw[132 + i * 12 : 144 + i * 12])
        out[sig.decode("ascii")] = raw[off : off + sz]
    return out


def _curv_table(raw: bytes) -> np.ndarray | None:
    t = _tags(raw)["rTRC"]
    if t[:4] != b"curv" or struct.unpack(">I", t[8:12])[0] < 2:
        return None
    n = struct.unpack(">I", t[8:12])[0]
    tab = np.frombuffer(t[12 : 12 + 2 * n], dtype=">u2").astype(np.float64) / 65535.0
    if not np.all(np.diff(tab) >= 0):
        raise ValueError("TRC không đơn điệu")
    return tab


def _mat(raw: bytes) -> np.ndarray:
    t = _tags(raw)
    cols = [np.array(struct.unpack(">3i", t[k][8:20]), dtype=np.float64) / 65536.0 for k in ("rXYZ", "gXYZ", "bXYZ")]
    return np.column_stack(cols)


class Icc:
    """ICC ma trận/TRC: mã hoá ↔ tuyến tính, và sang Lab D50."""

    def __init__(self, raw: bytes, work: Path) -> None:
        f = work / "profile.icc"
        f.write_bytes(raw)
        self.raw = raw
        self.table = _curv_table(raw)
        try:
            self.mat, self.trc = probe_env._parse_icc_matrix_trc(f)
        except ValueError:  # bảng curv nhiều điểm: tự nội suy
            self.mat, self.trc = _mat(raw), None

    def dec(self, x: np.ndarray) -> np.ndarray:
        if self.table is not None:
            return np.interp(np.clip(x, 0, 1), np.linspace(0, 1, self.table.size), self.table).astype(np.float32)
        return probe_env._eval_trc_forward(self.trc, x.astype(np.float32)).astype(np.float32)

    def enc(self, y: np.ndarray) -> np.ndarray:
        y = np.clip(y, 0, 1)
        if self.table is not None:
            return np.interp(y, self.table, np.linspace(0, 1, self.table.size)).astype(np.float32)
        return probe_env._eval_trc_inverse(self.trc, y.astype(np.float32)).astype(np.float32)

    def lab(self, enc: np.ndarray) -> np.ndarray:
        lin = self.dec(enc).astype(np.float64)
        xyz = lin @ self.mat.T
        return color.xyz2lab(xyz, illuminant="D50", observer="2")


def load_inputs(person: Path, bg: Path, ref_mask: Path, scale: float, work: Path) -> dict[str, Any]:
    rgb, _ = s5.read_jpeg_rgb(person)
    with Image.open(person) as im:
        icc = im.info["icc_profile"]
    H0, W0 = rgb.shape[:2]
    W, H = round(W0 * scale), round(H0 * scale)
    interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    P = cv2.resize(rgb, (W, H), interpolation=interp).astype(np.float32) / 255.0
    a = s5.read_ref_mask(ref_mask)
    if a.shape != (H0, W0):
        raise ValueError(f"Mask {a.shape} lệch ảnh {(H0, W0)}")
    A = np.clip(cv2.resize(a, (W, H), interpolation=interp), 0, 1)
    bgi = np.asarray(Image.open(bg).convert("RGB"))
    s = max(W / bgi.shape[1], H / bgi.shape[0])
    bgr = cv2.resize(bgi, (round(bgi.shape[1] * s), round(bgi.shape[0] * s)), interpolation=cv2.INTER_LANCZOS4)
    y0, x0 = (bgr.shape[0] - H) // 2, (bgr.shape[1] - W) // 2
    B = bgr[y0 : y0 + H, x0 : x0 + W].astype(np.float32) / 255.0
    return {"P": P, "A": A, "B": B, "icc": Icc(icc, work), "W": W, "H": H}


def shadow_field(A: np.ndarray) -> np.ndarray:
    """Bóng tiếp xúc tổng hợp: elip mờ dưới chân (hệ số nhân tuyến tính ∈ [0.5, 1])."""
    H, W = A.shape
    rows = np.where((A > 0.5).any(axis=1))[0]
    y1 = int(rows[-1])
    xs = np.where((A[max(0, y1 - H // 50) : y1 + 1] > 0.5).any(axis=0))[0]
    cx = int(xs.mean())
    e = np.zeros((H, W), np.float32)
    cv2.ellipse(e, (cx, y1), (int(0.25 * W), max(2, int(0.02 * H))), 0, 0, 360, 1.0, -1)
    e = cv2.GaussianBlur(e, (0, 0), 0.01 * H)
    return 1.0 - 0.5 * np.clip(e, 0, 1)


def app_pipeline(d: dict[str, Any], grain_sigma: float, seed: int) -> dict[str, np.ndarray]:
    icc: Icc = d["icc"]
    P, A, B = d["P"], d["A"], d["B"]
    H = A.shape[0]
    B_lin, F_lin = icc.dec(B), icc.dec(P)
    S = shadow_field(A)
    U = B_lin * S[..., None]
    Fh = F_lin * np.array([0.95, 0.92, 0.88], np.float32)  # hoà hợp: gain toàn cục (INV-04)
    a3 = A[..., None]
    T = a3 * Fh + (1 - a3) * U
    sig = max(1.0, 0.004 * H)
    ga = cv2.GaussianBlur(A, (0, 0), sig)
    band = np.clip(2.0 * A * (1.0 - ga), 0, 1)[..., None]
    wrap = 0.35 * cv2.GaussianBlur(B_lin, (0, 0), sig) * band
    rng = np.random.default_rng(seed)
    n = (rng.standard_normal(A.shape + (3,), dtype=np.float32) * grain_sigma).astype(np.float32)
    T_g, C_g = icc.enc(T), icc.enc(T + wrap)
    Bg_g, U_g = icc.enc(B_lin), icc.enc(U)
    final_g = np.clip(C_g + n, 0, 1)
    return {"B_g": Bg_g, "U_g": U_g, "T_g": T_g, "C_g": C_g, "n": n, "final_g": final_g, "S": S,
            "stats_over1": float(((T + wrap) > 1).any(axis=2).mean())}


def psd_layers(d: dict[str, Any], r: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    A = d["A"][..., None]
    M = np.clip(r["U_g"] / np.maximum(r["B_g"], 1e-6), 0, 1)
    solid = A >= EPS_A
    Fp = np.where(solid, (r["T_g"] - (1 - A) * r["U_g"]) / np.maximum(A, EPS_A), r["T_g"])
    clamped = float((((Fp < 0) | (Fp > 1)) & solid).any(axis=2).sum()) / max(1, int(solid.sum() / 3))
    return {"bg": r["B_g"], "shadow": M, "person_f": np.clip(Fp, 0, 1), "wrap": np.clip(r["C_g"] - r["T_g"], 0, 1),
            "grain": np.clip(0.5 + r["n"] / 2, 0, 1), "orig": d["P"], "_clamp_ratio": np.float32(clamped)}


def u16(x: np.ndarray) -> np.ndarray:
    return np.round(np.clip(x, 0, 1) * 65535).astype(np.uint16)


def write_rgb16(path: Path, x: np.ndarray, icc: bytes) -> None:
    tifffile.imwrite(str(path), u16(x), photometric="rgb", compression="zlib", predictor=True,
                     extratags=[(34675, "B", len(icc), icc, False)])


def delta_e(icc: Icc, a16: np.ndarray, b16: np.ndarray, hair: np.ndarray, rows: int = 256) -> dict[str, Any]:
    """ΔE2000 theo khối hàng; báo toàn ảnh, vùng viền α nhỏ (hair) và sai số mã hoá LSB."""
    vals, hv, lsb = [], [], 0
    for y in range(0, a16.shape[0], rows):
        sa, sb = a16[y : y + rows], b16[y : y + rows]
        de = color.deltaE_ciede2000(icc.lab(sa.astype(np.float32) / 65535), icc.lab(sb.astype(np.float32) / 65535))
        vals.append(de.astype(np.float32).ravel())
        m = hair[y : y + rows]
        hv.append(de[m].astype(np.float32))
        lsb = max(lsb, int(np.abs(sa.astype(np.int32) - sb.astype(np.int32)).max()))
    v, h = np.concatenate(vals), np.concatenate(hv)

    def st(x: np.ndarray) -> dict[str, float]:
        return {"mean": float(x.mean()), "p99": float(np.percentile(x, 99)), "max": float(x.max()), "n": int(x.size)} \
            if x.size else {"n": 0}
    return {"all": st(v), "edge_alpha_0.02_0.98": st(h), "max_abs_code_diff_u16": lsb}


def run(args: argparse.Namespace) -> dict[str, Any]:
    work: Path = args.work
    work.mkdir(parents=True, exist_ok=True)
    tag = f"{args.person.stem}_s{args.scale}"
    job = work / tag
    job.mkdir(exist_ok=True)
    sha0 = probe_env.compute_sha256(args.person)
    t0 = time.perf_counter()
    d = load_inputs(args.person, args.bg, args.mask, args.scale, job)
    r = app_pipeline(d, args.grain, 7)
    L = psd_layers(d, r)
    icc: Icc = d["icc"]
    paths = {k: job / f"L_{k}.tif" for k in ("bg", "shadow", "person_f", "wrap", "grain", "orig")}
    for k, p in paths.items():
        p.unlink(missing_ok=True)
        write_rgb16(p, L[k], icc.raw)
    # layer mask α và kết quả "app"
    for nm, arr in (("alpha", d["A"]),):
        p = job / f"M_{nm}.tif"
        p.unlink(missing_ok=True)
        tifffile.imwrite(str(p), u16(arr), photometric="minisblack", compression="zlib", predictor=True)
    app_tif = job / "app_result.tif"
    app_tif.unlink(missing_ok=True)
    write_rgb16(app_tif, r["final_g"], icc.raw)
    prep_s = round(time.perf_counter() - t0, 1)

    layers = [
        {"name": "Bóng", "file": str(paths["shadow"]), "blend": "multiply"},
        {"name": "Ảnh người gốc 1:1", "file": str(paths["orig"]), "blend": "normal", "visible": False},
        {"name": "Người — F gốc", "file": str(paths["orig"]), "blend": "normal", "visible": False,
         "mask": str(job / "M_alpha.tif")},
        {"name": "Người — đã hòa hợp (bù gamma)", "file": str(paths["person_f"]), "blend": "normal",
         "mask": str(job / "M_alpha.tif")},
        {"name": "Light wrap", "file": str(paths["wrap"]), "blend": "lineardodge"},
        {"name": "Grain", "file": str(paths["grain"]), "blend": "linearlight"},
    ]
    outs = {"flatten": job / "ps_flatten.tif", "psd": job / "result.psd", "psb": job / "result.psb"}
    for p in outs.values():
        p.unlink(missing_ok=True)
    params = {"nonce": secrets.token_hex(16), "status": str(job / "status.json"), "bg": str(paths["bg"]),
              "layers": layers, "flatten_out": str(outs["flatten"]), "psd_out": str(outs["psd"]),
              "psb_out": str(outs["psb"]), "reopen": True}
    pf = job / "params.json"
    pf.write_text(json.dumps(params, ensure_ascii=False), encoding="utf-8")
    (job / "status.json").unlink(missing_ok=True)
    t1 = time.perf_counter()
    cp = g2.run_jsx(BUILD_PSD, pf, 600)
    ps_s = round(time.perf_counter() - t1, 1)
    raw = (job / "status.json").read_text("utf-8") if (job / "status.json").exists() else None
    if raw is None:
        print("osascript stderr:", cp.stderr.strip()[-400:])
    st = g2.validate_status(raw, params["nonce"])

    ps = tifffile.imread(str(outs["flatten"]))
    with tifffile.TiffFile(str(outs["flatten"])) as tf:
        tag34675 = tf.pages[0].tags.get(34675)
        icc_ps = bytes(tag34675.value) if tag34675 else b""
    a16 = u16(r["final_g"])
    hair = (d["A"] > 0.02) & (d["A"] < 0.98)
    rep: dict[str, Any] = {
        "image": args.person.name, "scale": args.scale, "size": [d["W"], d["H"]], "prep_s": prep_s, "ps_s": ps_s,
        "osascript_rc": cp.returncode, "status": {k: v for k, v in st.items() if k != "nonce"},
        "icc_same_bytes": icc_ps == icc.raw, "icc_ps_len": len(icc_ps), "ps_dtype": str(ps.dtype),
        "frac_T_over_1": r["stats_over1"], "person_F_clamp_ratio": float(L["_clamp_ratio"]),
        "delta_e": delta_e(icc, a16, ps, hair),
        "source_sha256_unchanged": probe_env.compute_sha256(args.person) == sha0,
        "est_bytes_layers": int(d["W"] * d["H"] * 3 * 2 * (len(paths) + 1) + d["W"] * d["H"] * 2 * 2),
    }
    (job / "result.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), "utf-8")
    return rep


def write_f32(path: Path, x: np.ndarray, icc: bytes | None = None) -> None:
    extra = [(34675, "B", len(icc), icc, False)] if icc else []
    tifffile.imwrite(str(path), x.astype(np.float32), photometric="rgb" if x.shape[-1] == 3 else "minisblack",
                     compression="zlib", extratags=extra)


def run32(args: argparse.Namespace) -> dict[str, Any]:
    """Phương án D-2: document 32-bit (blend tuyến tính). Layer lưu giá trị tuyến tính; không grain (so trước grain)."""
    job = args.work / f"{args.person.stem}_s{args.scale}_32"
    job.mkdir(parents=True, exist_ok=True)
    d = load_inputs(args.person, args.bg, args.mask, args.scale, job)
    icc: Icc = d["icc"]
    r = app_pipeline(d, args.grain, 7)
    B_lin, F_lin = icc.dec(d["B"]), icc.dec(d["P"])
    wrap_lin = icc.dec(r["C_g"]) - icc.dec(r["T_g"])
    # wrap tuyến tính chính xác: C_lin − T_lin (không qua mã hoá)
    ref_pre = r["C_g"]  # tham chiếu app trước grain, mã hoá
    fh = F_lin * np.array([0.95, 0.92, 0.88], np.float32)
    files = {"bg": B_lin, "shadow": np.repeat(r["S"][..., None], 3, axis=2), "person": fh, "wrap": wrap_lin}
    for k, v in files.items():
        (job / f"L_{k}.tif").unlink(missing_ok=True)
        write_f32(job / f"L_{k}.tif", v, icc.raw)
    (job / "M_alpha.tif").unlink(missing_ok=True)
    write_f32(job / "M_alpha.tif", d["A"])
    layers = [
        {"name": "Bóng", "file": str(job / "L_shadow.tif"), "blend": "multiply"},
        {"name": "Người (tuyến tính)", "file": str(job / "L_person.tif"), "blend": "normal",
         "mask": str(job / "M_alpha.tif")},
        {"name": "Light wrap", "file": str(job / "L_wrap.tif"), "blend": "lineardodge"},
    ]
    outs = {"flatten": job / "ps_flatten.tif", "psd": job / "result.psd"}
    for p in outs.values():
        p.unlink(missing_ok=True)
    params = {"nonce": secrets.token_hex(16), "status": str(job / "status.json"), "bg": str(job / "L_bg.tif"),
              "layers": layers, "flatten_out": str(outs["flatten"]), "psd_out": str(outs["psd"]), "reopen": True}
    pf = job / "params.json"
    pf.write_text(json.dumps(params, ensure_ascii=False), encoding="utf-8")
    (job / "status.json").unlink(missing_ok=True)
    t1 = time.perf_counter()
    cp = g2.run_jsx(BUILD_PSD, pf, 600)
    ps_s = round(time.perf_counter() - t1, 1)
    raw = (job / "status.json").read_text("utf-8") if (job / "status.json").exists() else None
    if raw is None:
        print("osascript stderr:", cp.stderr.strip()[-400:])
    st = g2.validate_status(raw, params["nonce"])
    ps = tifffile.imread(str(outs["flatten"])).astype(np.float32)
    ps_g = u16(icc.enc(ps))  # mã hoá lại bằng TRC của profile → so với tham chiếu app
    hair = (d["A"] > 0.02) & (d["A"] < 0.98)
    rep = {"variant": "32-bit linear (không grain)", "ps_s": ps_s, "ps_dtype": str(ps.dtype),
           "ps_min_max": [float(ps.min()), float(ps.max())],
           "status": {k: v for k, v in st.items() if k != "nonce"},
           "delta_e": delta_e(icc, u16(ref_pre), ps_g, hair)}
    (job / "result.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), "utf-8")
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("person", type=Path)
    ap.add_argument("--bg", type=Path, required=True)
    ap.add_argument("--mask", type=Path, required=True)
    ap.add_argument("--scale", type=float, default=0.5)
    ap.add_argument("--grain", type=float, default=0.008)
    ap.add_argument("--mode32", action="store_true")
    ap.add_argument("--work", type=Path, default=ROOT / "tools" / "s00_06_out")
    a = ap.parse_args(argv)
    rep = run32(a) if a.mode32 else run(a)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["status"].get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
