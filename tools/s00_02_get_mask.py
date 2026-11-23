"""S00-02 — PoC (a1): gọi `adapters/photoshop/get_mask.jsx` qua osascript và kiểm hợp đồng.

Kiểm: 3 ảnh chạy không hộp thoại; đường dẫn tiếng Việt NFC + NFD, dấu cách, dấu nháy; nonce;
timeout > 120 giây; chế độ Device; mask TIFF16 cùng kích thước; thang giá trị (dải xám đã biết).
Ảnh nguồn chỉ đọc (INV-01). Không chạy khi có model worker (INV-09) — người gọi tự bảo đảm.

Cách chạy:
    .venv/bin/python tools/s00_02_get_mask.py --work <thư mục làm việc> ảnh1.jpg ảnh2.jpg ...
"""

from __future__ import annotations

import argparse
import json
import logging
import secrets
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any

import numpy as np
import tifffile

ROOT_DIR = Path(__file__).resolve().parent.parent
TOOLS_DIR = ROOT_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import probe_env
import s00_05_birefnet_baseline as s5

PS_DIR = ROOT_DIR / "adapters" / "photoshop"
RUNNER = PS_DIR / "runner.applescript"
GET_MASK = PS_DIR / "get_mask.jsx"
PING_JSX = PS_DIR / "ping.jsx"
LOGGER = logging.getLogger("s00_02")


class PhotoshopError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# --- Hàm thuần (có test) ---


def make_params(mode: str, inp: Path, out: Path, status: Path, **extra: Any) -> dict[str, Any]:
    if mode not in ("mask", "roundtrip"):
        raise ValueError(f"mode không hợp lệ: {mode}")
    return {
        "nonce": secrets.token_hex(16),
        "mode": mode,
        "input": str(inp),
        "output": str(out),
        "status": str(status),
        **extra,
    }


def validate_status(raw: str | None, nonce: str) -> dict[str, Any]:
    """Chỉ tin status đúng nonce; không tin mã thoát osascript (RULES 3.5)."""
    if raw is None:
        raise PhotoshopError("no_status", "Photoshop không ghi status.json")
    try:
        st = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PhotoshopError("bad_status", f"status.json hỏng: {exc}") from exc
    if st.get("nonce") != nonce:
        raise PhotoshopError("stale_status", "status.json sai nonce — bỏ qua")
    if not st.get("ok"):
        raise PhotoshopError(str(st.get("code")), str(st.get("message")))
    return st


def check_mask(mask: np.ndarray, width: int, height: int) -> None:
    if mask.ndim != 2:
        raise PhotoshopError("bad_mask", f"Mask không phải ảnh xám 1 kênh: {mask.shape}")
    if mask.shape != (height, width):
        raise PhotoshopError("size_mismatch", f"Mask {mask.shape[::-1]} lệch ảnh {width}x{height}")
    if mask.dtype != np.uint16:
        raise PhotoshopError("bad_mask", f"Mask không phải 16-bit: {mask.dtype}")


def path_variants(base: Path, name: str) -> dict[str, Path]:
    """Hai thư mục cùng tên tiếng Việt: dạng NFC và NFD."""
    return {
        "nfc": base / unicodedata.normalize("NFC", name),
        "nfd": base / unicodedata.normalize("NFD", name),
    }


def ramp_u16(width: int = 4096, height: int = 16) -> np.ndarray:
    """Dải xám đã biết: 0..65535 tuyến tính theo cột (để đo thang giá trị Photoshop)."""
    row = np.round(np.linspace(0, 65535, width)).astype(np.uint16)
    return np.repeat(row[None, :], height, axis=0)


def ramp_mapping(inp: np.ndarray, out: np.ndarray) -> dict[str, Any]:
    if inp.shape != out.shape:
        raise ValueError("Kích thước dải xám lệch")
    a, b = inp[0].astype(np.int64), out[0].astype(np.int64)
    d = np.abs(a - b)
    return {
        "out_max": int(b.max()),
        "out_unique": int(np.unique(b).size),
        "max_abs_diff": int(d.max()),
        "mean_abs_diff": round(float(d.mean()), 3),
        "max_diff_over_65535": round(float(d.max()) / 65535.0, 7),
        "within_1_over_32768": bool(d.max() / 65535.0 <= 1.0 / 32768.0),
    }


# --- I/O ---


def normalize_jpeg_to_tiff16(src: Path, dst: Path) -> tuple[int, int]:
    """Bản chuẩn hoá tạm cho PoC (P1 chưa có): JPEG 8-bit → TIFF16 RGB ×257 + ICC gốc."""
    rgb, _meta = s5.read_jpeg_rgb(src)
    from PIL import Image

    with Image.open(src) as im:
        icc = im.info.get("icc_profile")
    extratags = [(34675, "B", len(icc), icc, False)] if icc else []
    tifffile.imwrite(
        str(dst), rgb.astype(np.uint16) * 257, photometric="rgb", compression="zlib",
        predictor=True, extratags=extratags,
    )
    return rgb.shape[1], rgb.shape[0]


def run_jsx(jsx: Path, params_path: Path, timeout_s: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["osascript", str(RUNNER), str(jsx), str(params_path), str(timeout_s)],
        capture_output=True, text=True, timeout=timeout_s + 30, check=False,
    )


def preflight(timeout_s: int = 15) -> float:
    """Gọi nhẹ để biết Photoshop có rảnh không (RULES 3.12). Trả về thời gian phản hồi."""
    t0 = time.perf_counter()
    try:
        r = run_jsx(PING_JSX, Path("/dev/null"), timeout_s)
    except subprocess.TimeoutExpired as exc:
        raise PhotoshopError("busy", "Photoshop đang bận, hãy đóng hộp thoại") from exc
    if r.returncode != 0:
        if "-1712" in r.stderr:  # AppleEvent timeout: thường do hộp thoại modal đang mở
            raise PhotoshopError("busy", "Photoshop đang bận, hãy đóng hộp thoại")
        raise PhotoshopError("busy", f"Photoshop không phản hồi: {r.stderr.strip()[-200:]}")
    return round(time.perf_counter() - t0, 2)


def call_photoshop(params: dict[str, Any], work: Path, timeout_s: int) -> dict[str, Any]:
    status = Path(params["status"])
    if status.exists():
        status.unlink()  # xoá status cũ trước khi chạy (RULES 3.5)
    p = work / f"params_{params['nonce'][:8]}.json"
    p.write_text(json.dumps(params, ensure_ascii=False), encoding="utf-8")
    t0 = time.perf_counter()
    try:
        r = run_jsx(GET_MASK, p, timeout_s)
    except subprocess.TimeoutExpired as exc:
        raise PhotoshopError("timeout", f"Quá {timeout_s} s — không kill Photoshop") from exc
    elapsed = round(time.perf_counter() - t0, 2)
    raw = status.read_text(encoding="utf-8") if status.exists() else None
    st = validate_status(raw, params["nonce"])
    st["elapsed_s"] = elapsed
    st["osascript_rc"] = r.returncode
    st["osascript_stderr"] = r.stderr.strip()[-300:]
    return st


# --- Chạy PoC ---


def run(images: list[Path], work: Path, ref_dir: Path | None, long_test: bool) -> dict[str, Any]:
    work.mkdir(parents=True, exist_ok=True)
    rep: dict[str, Any] = {"task_id": "S00-02", "preflight_s": preflight(), "images": {}, "checks": {}}
    dirs = path_variants(work, "Ảnh thử 'dấu nháy' và dấu cách")
    for d in dirs.values():
        d.mkdir(exist_ok=True)
    # Chuỗi NFC và NFD khác nhau; APFS coi là cùng thư mục — kiểm việc truyền cả hai dạng chuỗi
    rep["checks"]["nfc_nfd_strings_differ"] = len({str(d) for d in dirs.values()}) == 2

    # 1) Thang giá trị: dải xám đã biết, mở và lưu lại qua Photoshop
    ramp_in = dirs["nfc"] / "dai_xam_in.tif"
    ramp = ramp_u16()
    tifffile.imwrite(str(ramp_in), ramp, photometric="minisblack")
    ramp_out = dirs["nfc"] / "dai_xam_out.tif"
    ramp_out.unlink(missing_ok=True)
    st = call_photoshop(
        make_params("roundtrip", ramp_in, ramp_out, dirs["nfc"] / "status.json"), work, 120
    )
    rep["checks"]["ramp"] = {**ramp_mapping(ramp, tifffile.imread(str(ramp_out))), "bits": st.get("bits")}

    # 2) Mask 3 ảnh, xen kẽ NFC/NFD
    for k, src in enumerate(images):
        sha0 = probe_env.compute_sha256(src)
        d = dirs["nfc" if k % 2 == 0 else "nfd"]
        norm = d / f"{src.stem} chuẩn hoá.tif"
        w, h = normalize_jpeg_to_tiff16(src, norm)
        out = d / f"{src.stem}_mask.tif"
        out.unlink(missing_ok=True)
        extra: dict[str, Any] = {"expected_w": w, "expected_h": h}
        timeout_s = 300
        if long_test and k == 0:
            extra["debug_sleep_s"] = 130  # AC-02: > 120 giây không lỗi -1712
        st = call_photoshop(make_params("mask", norm, out, d / "status.json", **extra), work, timeout_s)
        mask = tifffile.imread(str(out))
        check_mask(mask, w, h)
        entry: dict[str, Any] = {
            "path_form": "nfc" if k % 2 == 0 else "nfd",
            "status": {k2: st[k2] for k2 in st if k2 != "nonce"},
            "mask_max": int(mask.max()),
            "mask_unique": int(np.unique(mask).size),
            "source_sha256_unchanged": probe_env.compute_sha256(src) == sha0,
        }
        mf = mask.astype(np.float32) / s5.ref_mask_scale(mask)
        entry["stats"] = s5.mask_stats(mf)
        if ref_dir is not None and (ref := s5.find_ref(ref_dir, src.stem)) is not None:
            entry["vs_manual_export"] = s5.compare_masks(mf, s5.read_ref_mask(ref))
        bir = ROOT_DIR / "tools" / "s00_05_out_1024" / src.stem / "mask_birefnet.tif"
        if bir.is_file():
            entry["vs_birefnet_1024"] = s5.compare_masks(
                tifffile.imread(str(bir)).astype(np.float32) / 65535.0, mf
            )
        rep["images"][src.name] = entry
        print(f"{src.name}: {st['elapsed_s']} s, Device={st.get('subject_mode_used')}, "
              f"khôi phục={st.get('subject_mode_restored')}, max={entry['mask_max']}")

    # 3) status sai nonce bị bỏ
    try:
        validate_status(json.dumps({"nonce": "khac", "ok": True}), "dung")
        rep["checks"]["stale_nonce_rejected"] = False
    except PhotoshopError:
        rep["checks"]["stale_nonce_rejected"] = True
    (work / "result.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), "utf-8")
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="S00-02: Photoshop get_mask PoC")
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--work", type=Path, default=ROOT_DIR / "tools" / "s00_02_out")
    ap.add_argument("--ref-dir", type=Path, help="Thư mục mask xuất tay để đối chiếu")
    ap.add_argument("--long-test", action="store_true", help="Ảnh đầu chờ thêm 130 s (kiểm > 120 s)")
    args = ap.parse_args(argv)
    try:
        run(args.images, args.work, args.ref_dir, args.long_test)
    except Exception as exc:  # lỗi một dòng, traceback vào log
        args.work.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=args.work / "error.log", level=logging.ERROR)
        LOGGER.exception("S00-02 thất bại")
        code = getattr(exc, "code", type(exc).__name__)
        print(f"LỖI S00-02 [{code}]: {exc}")
        return 1
    print(f"Kết quả: {args.work / 'result.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
