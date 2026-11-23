"""S00-03 — PoC (a2): Refine Hair / Select and Mask gọi được qua script không?

Tự động hoàn toàn: với mỗi ảnh, chuẩn hoá TIFF16 → `tools/s00_03_refine_hair.jsx`:
Select Subject (Device) làm gốc, các biến thể `smartBrushWorkspace` (Select and Mask không giao
diện); ảnh đầu thêm một lượt thử các event ứng viên của nút Refine Hair. So mỗi mask với gốc,
đếm độ mềm vùng tóc, lưu ảnh mask vùng tóc để soi. Ảnh nguồn chỉ đọc (INV-01); không chạy khi có
model worker (INV-09) — người gọi tự bảo đảm.

Cách chạy:
    .venv/bin/python tools/s00_03_refine_hair.py --ref-dir <mask xuất tay> ảnh1.jpg ...
"""

from __future__ import annotations

import argparse
import json
import logging
import secrets
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import tifffile

ROOT_DIR = Path(__file__).resolve().parent.parent
TOOLS_DIR = ROOT_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import probe_env
import s00_02_get_mask as s2
import s00_05_birefnet_baseline as s5

JSX = TOOLS_DIR / "s00_03_refine_hair.jsx"
LOGGER = logging.getLogger("s00_03")

VARIANTS: list[dict[str, Any]] = [
    # smart=True với radius > 0 làm Photoshop 28.0.0 crash (I-18) → không dùng. Kết quả S00-03:
    # chạy không giao diện thì mask giống hệt Select Subject (I-17)
    {"name": "sbw_r0", "radius": 0, "smart": False, "deep": False},
    {"name": "sbw_r10_color", "radius": 10, "smart": False, "deep": False},
    {"name": "sbw_r10_object", "radius": 10, "smart": False, "deep": True},
    {"name": "sbw_r30_object", "radius": 30, "smart": False, "deep": True},
]
# Nút Refine Hair trong layout Select and Mask có view_id 'atri' ("AutoTrimap"); thử các tên
# event có thể có. Không có trong binary dưới dạng stringID → nhiều khả năng không gọi được.
EVENTS = ["autoTrimap", "refineHair", "smartBrushRefineHair", "selectAndMaskRefineHair", "c:atri"]


# --- Hàm thuần (có test) ---


def soft_ratio(mask: np.ndarray, lo: float = 0.02, hi: float = 0.98) -> float:
    """Tỉ lệ điểm ảnh bán trong suốt trong vùng mask đang xét."""
    if mask.size == 0:
        raise ValueError("mask rỗng")
    return float(((mask > lo) & (mask < hi)).mean())


def hair_metrics(mask: np.ndarray, box: tuple[int, int, int, int]) -> dict[str, float]:
    y0, y1, x0, x1 = box
    crop = mask[y0:y1, x0:x1]
    return {
        "hair_soft_ratio": round(soft_ratio(crop), 5),
        "hair_unique_levels": int(np.unique(crop).size),
        "hair_mean": round(float(crop.mean()), 5),
    }


def side_by_side(crops: list[np.ndarray], gap: int = 8) -> np.ndarray:
    """Ghép các crop mask (float 0..1, cùng cao) thành ảnh xám uint8 có khe trắng."""
    if not crops:
        raise ValueError("không có crop")
    h = crops[0].shape[0]
    if any(c.shape[0] != h for c in crops):
        raise ValueError("crop khác chiều cao")
    parts: list[np.ndarray] = []
    for k, c in enumerate(crops):
        if k:
            parts.append(np.full((h, gap), 255, np.uint8))
        parts.append((np.clip(c, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8))
    return np.concatenate(parts, axis=1)


def crashed_step(raw: str | None, nonce: str, rc: int) -> str:
    """Tên lệnh đang chạy dở nếu status (đúng nonce) còn ghi `current` và osascript lỗi."""
    if raw is None or rc == 0:
        return ""
    try:
        st = json.loads(raw)
    except json.JSONDecodeError:
        return ""
    return str(st.get("current") or "") if st.get("nonce") == nonce else ""


# --- Gọi Photoshop ---


def call_jsx(params: dict[str, Any], work: Path, timeout_s: int) -> dict[str, Any]:
    status = Path(params["status"])
    status.unlink(missing_ok=True)
    p = work / f"params_{params['nonce'][:8]}.json"
    p.write_text(json.dumps(params, ensure_ascii=False), encoding="utf-8")
    t0 = time.perf_counter()
    try:
        r = s2.run_jsx(JSX, p, timeout_s)
    except subprocess.TimeoutExpired as exc:
        raise s2.PhotoshopError("timeout", f"Quá {timeout_s} s — không kill Photoshop") from exc
    raw = status.read_text(encoding="utf-8") if status.exists() else None
    cur = crashed_step(raw, params["nonce"], r.returncode)
    if cur:
        raise s2.PhotoshopError("crashed", f"Photoshop dừng giữa lệnh '{cur}' (osascript rc={r.returncode})")
    st = s2.validate_status(raw, params["nonce"])
    st["elapsed_s"] = round(time.perf_counter() - t0, 2)
    st["osascript_stderr"] = r.stderr.strip()[-300:]
    return st


def make_params(inp: Path, out_dir: Path, w: int, h: int, events: list[str]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("*.tif"):
        f.unlink()  # kết quả PoC tạm của lần chạy trước, không phải file xuất của người dùng
    return {
        "nonce": secrets.token_hex(16),
        "input": str(inp),
        "out_dir": str(out_dir),
        "status": str(out_dir / "status.json"),
        "expected_w": w,
        "expected_h": h,
        "variants": [] if events else VARIANTS,
        "events": events,
    }


def analyse(out_dir: Path, saved: list[str], w: int, h: int, ref: Path | None) -> dict[str, Any]:
    masks: dict[str, np.ndarray] = {}
    for name in saved:
        m = tifffile.imread(str(out_dir / f"{name}.tif"))
        s2.check_mask(m, w, h)
        masks[name] = m.astype(np.float32) / s5.ref_mask_scale(m)
    base = masks["base"]
    box = s5.hair_crop_box(base, frac=0.15)
    ref_mask = s5.read_ref_mask(ref) if ref is not None else None
    rep: dict[str, Any] = {"hair_box": list(box)}
    for name, m in masks.items():
        e: dict[str, Any] = {"unique_levels": int(np.unique(m).size), **hair_metrics(m, box)}
        if name != "base":
            e["vs_base"] = s5.compare_masks(m, base)
        if ref_mask is not None:
            e["vs_manual_export"] = s5.compare_masks(m, ref_mask)
        rep[name] = e
    y0, y1, x0, x1 = box
    view = side_by_side([masks[n][y0:y1, x0:x1] for n in saved])
    from PIL import Image

    Image.fromarray(view).save(out_dir / "toc_so_sanh.png")
    rep["view_order"] = saved
    return rep


def probe_event_ids(norm: Path, work: Path) -> dict[str, Any]:
    """Thử từng event ứng viên Refine Hair, mỗi event một lần gọi; crash → ghi lại và dừng."""
    w, h = tifffile.TiffFile(str(norm)).pages[0].shape[1::-1]
    out: dict[str, Any] = {}
    for ev in EVENTS:
        tag = ev.replace(":", "_")
        try:
            st = call_jsx(make_params(norm, norm.parent / f"event_{tag}", w, h, [ev]), work, 300)
            out[ev] = st["results"].get(f"ev_{ev.replace('c:', 'c_')}")
        except s2.PhotoshopError as exc:
            out[ev] = {"ok": False, "fatal": exc.code, "err": str(exc)}
            if exc.code in ("crashed", "timeout", "no_status"):
                break  # Photoshop đã dừng: các event sau chưa thử
        print("event", ev, out[ev])
    return out


def run(images: list[Path], work: Path, ref_dir: Path | None, probe_events: bool) -> dict[str, Any]:
    work.mkdir(parents=True, exist_ok=True)
    rep: dict[str, Any] = {"task_id": "S00-03", "preflight_s": s2.preflight(), "images": {}}
    for k, src in enumerate(images):
        sha0 = probe_env.compute_sha256(src)
        d = work / src.stem
        d.mkdir(exist_ok=True)
        norm = d / "chuan_hoa.tif"
        w, h = s2.normalize_jpeg_to_tiff16(src, norm)
        st = call_jsx(make_params(norm, d / "variants", w, h, []), work, 600)
        ref = s5.find_ref(ref_dir, src.stem) if ref_dir is not None else None
        entry: dict[str, Any] = {
            "status": {x: st[x] for x in st if x != "nonce"},
            "analysis": analyse(d / "variants", st.get("saved", []), w, h, ref),
        }
        entry["source_sha256_unchanged"] = probe_env.compute_sha256(src) == sha0
        if not (probe_events and k == 0):
            norm.unlink()  # bản chuẩn hoá tạm, tạo lại được
        rep["images"][src.name] = entry
        res = entry["status"].get("results", {})
        print(src.name, st["elapsed_s"], "s;",
              ", ".join(f"{n}={'OK' if r.get('ok') else 'LỖI'} {r.get('ms')}ms" for n, r in res.items()))
    if probe_events:
        rep["events"] = probe_event_ids(work / images[0].stem / "chuan_hoa.tif", work)
        (work / images[0].stem / "chuan_hoa.tif").unlink()
    (work / "result.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), "utf-8")
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="S00-03: Refine Hair qua script")
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--work", type=Path, default=ROOT_DIR / "tools" / "s00_03_out")
    ap.add_argument("--ref-dir", type=Path, help="Thư mục mask xuất tay để đối chiếu")
    ap.add_argument("--no-events", action="store_true", help="Bỏ lượt thử event Refine Hair")
    args = ap.parse_args(argv)
    try:
        run(args.images, args.work, args.ref_dir, not args.no_events)
    except Exception as exc:  # lỗi một dòng, traceback vào log
        args.work.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=args.work / "error.log", level=logging.ERROR)
        LOGGER.exception("S00-03 thất bại")
        print(f"LỖI S00-03 [{getattr(exc, 'code', type(exc).__name__)}]: {exc}")
        return 1
    print(f"Kết quả: {args.work / 'result.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
