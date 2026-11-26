"""PoC M0-01 — Đo hiệu năng, bộ nhớ, NaN, ECC và tỉ lệ sáng R của LBM_relighting trên MPS.

Quy ước nạp/suy luận sao y từ mã nguồn chính thức `gojasper/LBM`
(commit `cafebc46a9ac16dcc61691d289cc4676b5c75380`):
- Nạp model: `src/lbm/inference/utils.py::get_model` (dòng 45–85), chỉ thay
  `config["backbone_signature"]` bằng đường dẫn local SDXL backbone để chạy offline.
- Suy luận: `src/lbm/inference/inference.py::evaluate` (dòng 45–68), thay `.cuda()` bằng `.to("mps")`.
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
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import psutil

ROOT_DIR = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from poc_common import (
    DEFAULT_BLUR_RATIO_TABLE,
    DEFAULT_FACE_RATIO_THRESHOLDS,
    DEFAULT_FRAMING_ANCHORS,
    DEFAULT_ZOOM_TABLE,
    FRAMING_CHOICES,
    FRAMING_MODE_CONTINUOUS,
    FRAMING_MODES,
    PROP_MASK_SOURCE_HEURISTIC,
    PROP_MASK_SOURCE_HYBRID,
    PROP_MASK_SOURCE_HYBRID_H,
    PROP_MASK_SOURCE_HYBRID_I,
    PROP_MASK_SOURCE_SAM,
    PROP_MASK_SOURCES,
    align_ecc_affine,
    apply_quotient_composite,
    assert_photoshop_closed,
    build_comparison_sheet,
    build_panel_sheet,
    check_image_validity,
    classify_framing,
    compute_ground_shadow_atten,
    compute_lighting_ratio,
    compute_poc_placement,
    configure_offline_env,
    decontaminate_white_spill_linear,
    detect_cut_edges,
    estimate_person_and_props_mask,
    estimate_white_bg_mask,
    get_memory_pressure_level,
    get_phys_footprint_bytes,
    get_total_ram_bytes,
    linear_to_srgb,
    load_alpha_float,
    load_image_srgb_float,
    prepare_bokeh_background,
    render_cutout_checkerboard,
    render_face_detection_preview,
    render_mask_overlay,
    render_person_props_overlay,
    resolve_sample_path,
    save_alpha_uint16,
    save_srgb_uint8,
    select_lbm_bucket,
    socket_blocker,
    srgb_to_linear,
    visualize_ratio_r,
    warp_subject_to_canvas,
)

MODEL_DIR = Path("/Users/phuthanh/LLMLocalAI/relighting/lbm-relighting")
SDXL_BACKBONE_DIR = Path("/Users/phuthanh/LLMLocalAI/relighting/sdxl-base-1.0-backbone")
DATA_DIR = Path("/Users/phuthanh/HINHANH/26.10 Stu Win")
BG_DIR = DATA_DIR / "Nền"
OUT_DIR = TOOLS_DIR / "m0_01_out"

DEFAULT_SAMPLES = ("PWD09579", "PWD09648", "PWD09667")
DEFAULT_CONFIGS = ("B", "B_t64", "A")
DEFAULT_STEPS = (1, 2, 4)
DEFAULT_SEED = 42
TARGET_MPS_BYTES = int(9.0 * (1024**3))
WORKER_TIMEOUT_S = 360.0
POLL_INTERVAL_S = 0.05


def _load_lbm_local(
    model_dir: Path,
    sdxl_backbone_dir: Path,
    torch_dtype: Any,
    device: str = "mps",
) -> Any:
    """Nạp LBM offline theo `get_model()` nhưng stream từng tensor từ `.safetensors` để giảm đỉnh RAM."""
    import torch
    import yaml
    from lbm.inference.utils import _get_model_from_config
    from safetensors import safe_open

    model_files = os.listdir(model_dir)
    yaml_files = [f for f in model_files if f.endswith(".yaml")]
    if not yaml_files:
        raise ValueError(f"Không tìm thấy file .yaml trong {model_dir}")

    safetensors_files = sorted([f for f in model_files if f.endswith(".safetensors")])
    if not safetensors_files:
        raise ValueError(f"Không tìm thấy file .safetensors trong {model_dir}")

    with (model_dir / yaml_files[0]).open("r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    # Khác biệt duy nhất về cấu hình so với get_model(): trỏ backbone_signature tới thư mục local offline.
    config["backbone_signature"] = str(sdxl_backbone_dir)

    # Khởi tạo khung mạng trực tiếp ở torch_dtype (tránh cấp phát tạm ~9.5 GB float32 trên CPU rồi mới ép kiểu)
    prev_default_dtype = torch.get_default_dtype()
    try:
        torch.set_default_dtype(torch_dtype)
        model = _get_model_from_config(**config, torch_dtype=torch_dtype)
    finally:
        torch.set_default_dtype(prev_default_dtype)
    gc.collect()

    st_path = str(model_dir / safetensors_files[-1])
    sd_refs = model.state_dict(keep_vars=True)
    expected_keys = set(sd_refs.keys())

    with safe_open(st_path, framework="pt", device="cpu") as sf:
        file_keys = set(sf.keys())
        missing = sorted(expected_keys - file_keys)
        unexpected = sorted(file_keys - expected_keys)
        if missing or unexpected:
            raise RuntimeError(
                f"Lệch khoá state_dict LBM (missing={len(missing)}, unexpected={len(unexpected)})"
            )
        with torch.no_grad():
            for key in file_keys:
                tensor = sf.get_tensor(key)
                sd_refs[key].data.copy_(tensor)
                del tensor
    del sd_refs
    gc.collect()

    for child in model.children():
        child.to(device=device, dtype=torch_dtype)
        gc.collect()
    model.to(device=device, dtype=torch_dtype)
    if device == "mps" and torch.backends.mps.is_available():
        torch.mps.empty_cache()
    gc.collect()
    model.eval()
    return model


def _run_worker(req_path: Path, res_path: Path) -> int:
    """Tiến trình con offline: đặt trần MPS, nạp LBM, suy luận 1 cấu hình × 1 số bước."""
    req = json.loads(req_path.read_text(encoding="utf-8"))
    cache_dir = Path(req["hf_cache_dir"])
    configure_offline_env(cache_dir)

    config_name: str = req["config"]
    num_steps: int = int(req["num_steps"])
    seed: int = int(req["seed"])
    input_npy = Path(req["input_npy"])
    output_npy = Path(req["output_npy"])
    model_dir = Path(req["model_dir"])
    sdxl_backbone_dir = Path(req["sdxl_backbone_dir"])

    result: dict[str, Any] = {
        "status": "ERROR",
        "config": config_name,
        "num_steps": num_steps,
        "seed": seed,
    }

    with socket_blocker():
        try:
            import torch
            from PIL import Image
            from torchvision.transforms import ToTensor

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

            if config_name in ("B", "B_t64"):
                load_dtype = torch.bfloat16
            elif config_name == "A":
                load_dtype = torch.float16
            else:
                raise ValueError(f"Cấu hình không hợp lệ: {config_name}")

            t_load0 = time.monotonic()
            model = _load_lbm_local(
                model_dir=model_dir,
                sdxl_backbone_dir=sdxl_backbone_dir,
                torch_dtype=load_dtype,
                device="mps",
            )
            if config_name == "B_t64":
                # Dùng tiling có sẵn của AutoencoderKLDiffusers với cỡ mặc định (64, 64)
                model.vae.tiling_size = (64, 64)

            hook_handle = None
            if config_name == "A":
                # UNet float16, VAE float32; ép dtype ở ranh giới decode qua PyTorch forward_pre_hook
                model.vae.to(device="mps", dtype=torch.float32)
                if getattr(model.vae.vae_model, "post_quant_conv", None) is not None:

                    def _cast_to_fp32(_mod: Any, inputs: tuple[Any, ...]) -> tuple[Any, ...]:
                        return tuple(
                            x.to(torch.float32) if isinstance(x, torch.Tensor) else x
                            for x in inputs
                        )

                    hook_handle = model.vae.vae_model.post_quant_conv.register_forward_pre_hook(
                        _cast_to_fp32
                    )

            torch.mps.synchronize()
            torch.mps.empty_cache()
            load_s = time.monotonic() - t_load0
            result["load_s"] = round(load_s, 3)

            # Đọc I_pre bucket float32 [0, 1] -> chuyển đúng định dạng ToTensor()*2-1 như evaluate()
            arr_srgb = np.load(str(input_npy))
            u8 = np.clip(np.round(arr_srgb * 255.0), 0, 255).astype(np.uint8)
            pil_img = Image.fromarray(u8, mode="RGB")

            torch.manual_seed(seed)
            if hasattr(torch.mps, "manual_seed"):
                torch.mps.manual_seed(seed)

            # Sao y lbm/inference/inference.py::evaluate dòng 52-68, thay .cuda() -> .to("mps")
            img_pasted_tensor = ToTensor()(pil_img).unsqueeze(0) * 2.0 - 1.0
            encode_dtype = torch.float32 if config_name == "A" else torch.bfloat16
            batch = {
                "source_image": img_pasted_tensor.to("mps").to(encode_dtype),
            }

            t_inf0 = time.monotonic()
            with torch.no_grad():
                z_source = model.vae.encode(batch[model.source_key])
                if config_name == "A":
                    z_source = z_source.to(torch.float16)
                torch.mps.empty_cache()
                output_tensor = model.sample(
                    z=z_source,
                    num_steps=num_steps,
                    conditioner_inputs=batch,
                    max_samples=1,
                ).clamp(-1.0, 1.0)
            torch.mps.synchronize()
            infer_s = time.monotonic() - t_inf0

            if hook_handle is not None:
                hook_handle.remove()

            out_chw = (output_tensor[0].float().cpu() + 1.0) / 2.0
            out_hwc = out_chw.permute(1, 2, 0).numpy().astype(np.float32)
            np.save(str(output_npy), out_hwc)

            fp = get_phys_footprint_bytes()
            mps_driver = int(torch.mps.driver_allocated_memory())
            mps_current = int(torch.mps.current_allocated_memory())

            result.update(
                {
                    "status": "OK",
                    "infer_s": round(infer_s, 3),
                    "worker_self_phys_footprint_bytes": fp["phys_footprint_bytes"],
                    "worker_self_lifetime_max_bytes": fp["lifetime_max_phys_footprint_bytes"],
                    "mps_driver_allocated_bytes": mps_driver,
                    "mps_current_allocated_bytes": mps_current,
                    "output_shape": list(out_hwc.shape),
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
            tb = traceback.format_exc()
            err_msg = f"{type(exc).__name__}: {exc}"
            low = err_msg.lower()
            if config_name == "A" and ("dtype" in low or "half" in low or "scalar type" in low):
                status = "SKIP_DTYPE_ERROR"
            elif "out of memory" in low or "mps" in low and "memory" in low:
                status = "OOM"
            else:
                status = "ERROR"
            result["status"] = status
            result["error"] = err_msg
            result["traceback"] = tb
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
    """Chạy 1 worker con tuần tự, poll ri_phys_footprint <= 0.1s, xác nhận PID chết hẳn."""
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

    # Xác nhận PID đã chết hoàn toàn trước khi trả kết quả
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
    return res


def _resolve_background_path() -> Path:
    """Ưu tiên ảnh nền sen nếu có trong Nền/, ngược lại dùng 12.jpg."""
    candidates = sorted(
        p
        for p in BG_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".tif", ".tiff")
    )
    if not candidates:
        raise FileNotFoundError(f"Không tìm thấy ảnh nền nào trong {BG_DIR}")
    for p in candidates:
        if p.name != "12.jpg":
            return p
    return BG_DIR / "12.jpg"


def _resolve_sample_path(stem: str) -> Path:
    return resolve_sample_path(stem, DATA_DIR)


def _resize_long_edge(img: np.ndarray, long_edge: int) -> np.ndarray:
    h, w = img.shape[:2]
    scale = long_edge / float(max(h, w))
    nw = max(1, round(w * scale))
    nh = max(1, round(h * scale))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LANCZOS4
    return cv2.resize(img, (nw, nh), interpolation=interp).astype(np.float32)


def _parse_mask_overrides(items: list[str] | None) -> dict[str, str]:
    overrides: dict[str, str] = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"--mask-overrides phải có dạng STEM=TEN_FILE, nhận: {item}")
        stem, fname = item.split("=", 1)
        overrides[stem.strip()] = fname.strip()
    return overrides


def run_benchmark(
    sample_stems: list[str],
    configs: list[str],
    steps_list: list[int],
    seed: int = DEFAULT_SEED,
    out_dir: Path = OUT_DIR,
    mask_dir: Path | None = None,
    mask_name: str = "alpha_filtered.png",
    mask_overrides: dict[str, str] | None = None,
    anchor_cut_edges: bool = False,
    bg_path_override: Path | None = None,
    task_id: str = "M0-01",
) -> dict[str, Any]:
    """Chạy ma trận đo LBM trên ảnh thật (hỗ trợ cả chế độ M0-01 và M0-01B dùng mask ngoài)."""
    assert_photoshop_closed()
    if not MODEL_DIR.exists():
        raise FileNotFoundError(f"Thiếu model LBM tại {MODEL_DIR}")
    if not SDXL_BACKBONE_DIR.exists():
        raise FileNotFoundError(f"Thiếu SDXL backbone offline tại {SDXL_BACKBONE_DIR}")

    bg_path = bg_path_override if bg_path_override is not None else _resolve_background_path()
    bg_srgb_orig = load_image_srgb_float(bg_path)
    bg_h0, bg_w0 = bg_srgb_orig.shape[:2]

    # Khung làm việc 2K giữ đúng tỉ lệ ảnh nền cho quotient_2k.png
    bg_srgb_2k = _resize_long_edge(bg_srgb_orig, 2048)
    bg_h2k, bg_w2k = bg_srgb_2k.shape[:2]
    bg_lin_2k = srgb_to_linear(bg_srgb_2k)

    # Chọn bucket LBM đúng theo evaluate()
    bucket_w, bucket_h, distortion_pct = select_lbm_bucket(bg_w2k, bg_h2k)

    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {
        "task_id": task_id,
        "seed": seed,
        "background_path": str(bg_path),
        "background_size_orig": [bg_w0, bg_h0],
        "canvas_2k_size": [bg_w2k, bg_h2k],
        "lbm_bucket_size": [bucket_w, bucket_h],
        "aspect_distortion_pct": round(distortion_pct, 3),
        "model_dir": str(MODEL_DIR),
        "sdxl_backbone_dir": str(SDXL_BACKBONE_DIR),
        "anchor_cut_edges": anchor_cut_edges,
        "mask_dir": str(mask_dir) if mask_dir is not None else None,
        "reference_lbm_files": {
            "loader": "src/lbm/inference/utils.py::get_model (lines 45-85)",
            "inference": "src/lbm/inference/inference.py::evaluate (lines 45-68)",
        },
        "pairs": {},
    }

    overrides = mask_overrides or {}

    for stem in sample_stems:
        sample_path = _resolve_sample_path(stem)
        pair_name = f"{stem}_x_{bg_path.stem}"
        pair_dir = out_dir / pair_name
        pair_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n=== Cặp {pair_name} (bucket {bucket_w}x{bucket_h}) ===", flush=True)

        subj_srgb = load_image_srgb_float(sample_path)
        subj_h, subj_w = subj_srgb.shape[:2]

        mask_source = "estimate_white_bg_mask"
        overlay_for_sheet: np.ndarray | None = None
        if mask_dir is not None:
            chosen_name = overrides.get(stem, mask_name)
            candidate_a = mask_dir / pair_name / chosen_name
            candidate_b = mask_dir / f"{stem}.png"
            mask_path = candidate_a if candidate_a.exists() else candidate_b
            if not mask_path.exists():
                raise FileNotFoundError(
                    f"Không tìm thấy mask ngoài cho {stem}: đã kiểm {candidate_a} và {candidate_b}"
                )
            alpha_raw = load_alpha_float(mask_path)
            if alpha_raw.shape[:2] != (subj_h, subj_w):
                alpha_raw = cv2.resize(
                    alpha_raw, (subj_w, subj_h), interpolation=cv2.INTER_LINEAR
                ).astype(np.float32)
            mask_source = str(mask_path)
            overlay_for_sheet = render_mask_overlay(subj_srgb, alpha_raw, long_edge=1600)
        else:
            alpha_raw = estimate_white_bg_mask(subj_srgb)

        placement = compute_poc_placement(
            subj_h,
            subj_w,
            alpha_raw,
            bg_h2k,
            bg_w2k,
            anchor_cut_edges=anchor_cut_edges,
        )

        subj_lin = srgb_to_linear(subj_srgb)
        warped_subj_lin = warp_subject_to_canvas(subj_lin, placement, bg_w2k, bg_h2k)
        warped_alpha = np.clip(
            warp_subject_to_canvas(alpha_raw, placement, bg_w2k, bg_h2k), 0.0, 1.0
        )

        i_pre_lin_2k = (
            warped_alpha[..., None] * warped_subj_lin
            + (1.0 - warped_alpha[..., None]) * bg_lin_2k
        ).astype(np.float32)
        i_pre_srgb_2k = linear_to_srgb(i_pre_lin_2k)

        # Resize I_pre và mask về bucket LBM
        i_pre_srgb_bucket = cv2.resize(
            i_pre_srgb_2k, (bucket_w, bucket_h), interpolation=cv2.INTER_AREA
        ).astype(np.float32)
        i_pre_lin_bucket = srgb_to_linear(i_pre_srgb_bucket)
        mask_bucket = cv2.resize(
            warped_alpha, (bucket_w, bucket_h), interpolation=cv2.INTER_AREA
        ).astype(np.float32)

        save_srgb_uint8(pair_dir / "I_pre.png", i_pre_srgb_bucket)

        pair_metrics: dict[str, Any] = {
            "pair": pair_name,
            "sample_path": str(sample_path),
            "sample_size": [subj_w, subj_h],
            "background_path": str(bg_path),
            "mask_source": mask_source,
            "lbm_bucket": [bucket_w, bucket_h],
            "aspect_distortion_pct": round(distortion_pct, 3),
            "placement": {
                "scale": round(placement.scale, 6),
                "x_center": round(placement.x_center, 2),
                "v_foot_bg": round(placement.v_foot_bg, 2),
                "v_foot_bg_unclamped": round(placement.v_foot_bg_unclamped, 2),
                "v_foot_bg_ratio": round(placement.v_foot_bg / bg_h2k, 4),
                "v_foot_subj": round(placement.v_foot_subj, 2),
                "v_h_subj": round(placement.v_h_subj, 2),
                "v_h_bg": round(placement.v_h_bg, 2),
                "clamped_bottom": placement.clamped_bottom,
                "cut_edges": list(placement.cut_edges),
                "rule_branch": placement.rule_branch,
                "tx": round(placement.tx, 2),
                "ty": round(placement.ty, 2),
                "head_margin_pct": round(placement.head_margin_pct, 2),
                "subj_bbox_yxyx": list(placement.subj_bbox_yxyx),
                "mapped_bbox_yxyx": [round(v, 2) for v in placement.mapped_bbox_yxyx],
            },
            "runs": [],
            "primary_visual_run": None,
        }

        birefnet_meta_path = (
            (mask_dir / pair_name / "birefnet_metrics.json")
            if mask_dir is not None
            else (pair_dir / "birefnet_metrics.json")
        )
        if birefnet_meta_path.exists():
            pair_metrics["birefnet"] = json.loads(birefnet_meta_path.read_text(encoding="utf-8"))

        primary_saved = False

        for cfg in configs:
            skip_rest_of_cfg = False
            for steps in steps_list:
                if skip_rest_of_cfg:
                    pair_metrics["runs"].append(
                        {
                            "config": cfg,
                            "num_steps": steps,
                            "status": "SKIPPED_AFTER_PREV_FAIL",
                        }
                    )
                    continue

                tmp_run = Path(tempfile.mkdtemp(prefix=f"m0_01_{pair_name}_{cfg}_{steps}_"))
                try:
                    in_npy = tmp_run / "i_pre_bucket.npy"
                    out_npy = tmp_run / "i_lbm_bucket.npy"
                    np.save(str(in_npy), i_pre_srgb_bucket)

                    req = {
                        "config": cfg,
                        "num_steps": steps,
                        "seed": seed,
                        "input_npy": str(in_npy),
                        "output_npy": str(out_npy),
                        "model_dir": str(MODEL_DIR),
                        "sdxl_backbone_dir": str(SDXL_BACKBONE_DIR),
                        "hf_cache_dir": str(tmp_run / "hf_cache"),
                    }
                    worker_res = _spawn_worker_and_monitor(req, tmp_run)

                    run_entry: dict[str, Any] = {
                        "config": cfg,
                        "num_steps": steps,
                        "status": worker_res.get("status"),
                        "load_s": worker_res.get("load_s"),
                        "infer_s": worker_res.get("infer_s"),
                        "peak_phys_footprint_gb": worker_res.get("peak_phys_footprint_gb"),
                        "peak_phys_footprint_bytes": worker_res.get("peak_phys_footprint_bytes"),
                        "mps_driver_allocated_gb": worker_res.get("mps_driver_allocated_gb"),
                        "mps_cap": worker_res.get("mps_cap"),
                        "pid_still_alive": worker_res.get("pid_still_alive"),
                    }

                    if worker_res.get("status") == "OK" and out_npy.exists():
                        i_lbm_srgb = np.load(str(out_npy)).astype(np.float32)
                        validity = check_image_validity(i_lbm_srgb)
                        run_entry["validity"] = validity

                        out_img_path = pair_dir / f"I_lbm_{cfg}_{steps}.png"
                        save_srgb_uint8(out_img_path, i_lbm_srgb)
                        run_entry["lbm_image"] = str(out_img_path)

                        if validity["is_finite"] and not validity["is_black"]:
                            ecc = align_ecc_affine(
                                i_lbm_srgb, i_pre_srgb_bucket, subject_mask=mask_bucket
                            )
                            aligned_srgb = ecc.pop("aligned_srgb")
                            run_entry["ecc"] = ecc

                            i_lbm_lin = srgb_to_linear(aligned_srgb)
                            ratio_r = compute_lighting_ratio(
                                i_lbm_lin, i_pre_lin_bucket, radius=16
                            )
                            quotient_lin_2k = apply_quotient_composite(
                                bg_lin_2k, warped_subj_lin, warped_alpha, ratio_r, lambda_light=0.85
                            )
                            quotient_srgb_2k = linear_to_srgb(quotient_lin_2k)

                            run_entry["ratio_r_stats"] = {
                                "min": round(float(ratio_r.min()), 4),
                                "max": round(float(ratio_r.max()), 4),
                                "mean": round(float(ratio_r.mean()), 4),
                                "std": round(float(ratio_r.std()), 4),
                            }

                            # Chọn lần hợp lệ đầu tiên làm ảnh chuẩn cho sheet
                            if not primary_saved:
                                save_srgb_uint8(pair_dir / "R_vis.png", visualize_ratio_r(ratio_r))
                                save_srgb_uint8(pair_dir / "quotient_2k.png", quotient_srgb_2k)
                                if overlay_for_sheet is not None:
                                    sheet = build_panel_sheet(
                                        (
                                            overlay_for_sheet,
                                            i_pre_srgb_2k,
                                            aligned_srgb,
                                            quotient_srgb_2k,
                                        ),
                                        (
                                            f"Mask ({Path(mask_source).stem})",
                                            f"I_pre ({pair_name})",
                                            f"I_lbm {cfg} {steps}st (ECC {ecc['shift_mean_px']:.2f}px)",
                                            "Quotient 2K (lambda=0.85)",
                                        ),
                                    )
                                else:
                                    sheet = build_comparison_sheet(
                                        i_pre_srgb_2k,
                                        aligned_srgb,
                                        quotient_srgb_2k,
                                        labels=(
                                            f"I_pre ({pair_name})",
                                            f"I_lbm {cfg} {steps}st (ECC {ecc['shift_mean_px']:.2f}px)",
                                            "Quotient 2K (lambda=0.85)",
                                        ),
                                    )
                                save_srgb_uint8(pair_dir / "sheet.jpg", sheet, jpeg_quality=90)
                                pair_metrics["primary_visual_run"] = f"{cfg}_{steps}"
                                primary_saved = True
                        else:
                            run_entry["ecc"] = None
                    else:
                        run_entry["error"] = worker_res.get("error")
                        run_entry["traceback"] = worker_res.get("traceback")
                        if worker_res.get("status") in ("SKIP_DTYPE_ERROR", "OOM"):
                            skip_rest_of_cfg = True

                    pair_metrics["runs"].append(run_entry)
                    val_info = run_entry.get("validity") or {}
                    ecc_info = run_entry.get("ecc") or {}
                    print(
                        f"  [{cfg} step={steps}] status={run_entry['status']} "
                        f"load={run_entry.get('load_s')}s infer={run_entry.get('infer_s')}s "
                        f"peak={run_entry.get('peak_phys_footprint_gb')}GB "
                        f"mps={run_entry.get('mps_driver_allocated_gb')}GB "
                        f"nan={val_info.get('has_nan')} black={val_info.get('is_black')} "
                        f"ecc_shift={ecc_info.get('shift_mean_px')}",
                        flush=True,
                    )
                finally:
                    shutil.rmtree(tmp_run, ignore_errors=True)

        (pair_dir / "metrics.json").write_text(
            json.dumps(pair_metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        summary["pairs"][pair_name] = pair_metrics

    # Kiểm tra 0 worker sót trên toàn hệ thống
    stray_workers = []
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            cmdline = proc.info.get("cmdline") or []
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if (
            proc.info["pid"] != os.getpid()
            and any(("poc_lbm_relight.py" in a or "poc_sam_props.py" in a) for a in cmdline)
            and "--worker" in cmdline
        ):
            stray_workers.append(int(proc.info["pid"]))
    summary["stray_worker_pids"] = stray_workers

    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"\nHoàn tất {task_id}. Số worker sót: {len(stray_workers)}", flush=True)
    return summary


def _parse_float_table(spec: str | None, defaults: dict[str, float]) -> dict[str, float]:
    table = dict(defaults)
    if not spec:
        return table
    for part in spec.split(","):
        item = part.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"Bảng tham số phải có dạng key=value, nhận: {item}")
        key, val = item.split("=", 1)
        k = key.strip()
        if k not in table:
            raise ValueError(f"Khoá cỡ cảnh không hợp lệ '{k}' (hợp lệ: {sorted(table)})")
        table[k] = float(val.strip())
    return table


def _parse_framing_anchors(
    spec: str | None,
    defaults: tuple[tuple[float, float, float], ...] = DEFAULT_FRAMING_ANCHORS,
) -> tuple[tuple[float, float, float], ...]:
    """Đọc mốc nội suy dạng '0.07:1.0:0.0,0.15:1.15:0.004,...'."""
    if not spec:
        return tuple(defaults)
    anchors: list[tuple[float, float, float]] = []
    for raw in spec.split(","):
        item = raw.strip()
        if not item:
            continue
        parts = item.split(":")
        if len(parts) != 3:
            raise ValueError(
                f"Mỗi mốc --framing-anchors phải có dạng face_ratio:z:blur_ratio, nhận: {item}"
            )
        anchors.append((float(parts[0]), float(parts[1]), float(parts[2])))
    if len(anchors) < 2:
        raise ValueError("--framing-anchors cần ít nhất 2 mốc.")
    return tuple(anchors)


def _find_person_mask_path(pair_name: str, mask_dirs: list[Path]) -> Path:
    for d in mask_dirs:
        cand = d / pair_name / "alpha_raw.png"
        if cand.is_file():
            return cand
    searched = ", ".join(str(d / pair_name / "alpha_raw.png") for d in mask_dirs)
    raise FileNotFoundError(f"Không tìm thấy alpha_raw.png cho {pair_name}; đã tìm tại: {searched}")


def _find_birefnet_metrics(pair_name: str, mask_dirs: list[Path]) -> dict[str, Any] | None:
    for d in mask_dirs:
        cand = d / pair_name / "birefnet_metrics.json"
        if cand.is_file():
            return json.loads(cand.read_text(encoding="utf-8"))
    return None


def _run_lbm_single_variant(
    pair_name: str,
    variant: str,
    bg_lin_var: np.ndarray,
    warped_subj_lin: np.ndarray,
    warped_alpha: np.ndarray,
    bucket_w: int,
    bucket_h: int,
    pair_dir: Path,
    seed: int,
    ground_shadow_atten: np.ndarray | None = None,
    light_wrap_strength: float = 0.0,
) -> tuple[dict[str, Any], np.ndarray | None]:
    """Dựng I_pre, chạy 1 worker LBM B_t64 1 bước, căn ECC và tính Quotient 2K cho 1 biến thể nền."""
    if ground_shadow_atten is not None:
        att = np.clip(ground_shadow_atten.astype(np.float32), 0.0, 1.0)[..., None]
        bg_pre_lin = np.clip(bg_lin_var.astype(np.float32) * (1.0 - att), 0.0, 1.0)
    else:
        bg_pre_lin = bg_lin_var
    i_pre_lin_2k = (
        warped_alpha[..., None] * warped_subj_lin
        + (1.0 - warped_alpha[..., None]) * bg_pre_lin
    ).astype(np.float32)
    i_pre_srgb_2k = linear_to_srgb(i_pre_lin_2k)

    i_pre_srgb_bucket = cv2.resize(
        i_pre_srgb_2k, (bucket_w, bucket_h), interpolation=cv2.INTER_AREA
    ).astype(np.float32)
    i_pre_lin_bucket = srgb_to_linear(i_pre_srgb_bucket)
    mask_bucket = cv2.resize(
        warped_alpha, (bucket_w, bucket_h), interpolation=cv2.INTER_AREA
    ).astype(np.float32)

    save_srgb_uint8(pair_dir / f"I_pre_{variant}.png", i_pre_srgb_bucket)

    tmp_run = Path(tempfile.mkdtemp(prefix=f"m0_01c_{pair_name}_{variant}_"))
    try:
        in_npy = tmp_run / "i_pre_bucket.npy"
        out_npy = tmp_run / "i_lbm_bucket.npy"
        np.save(str(in_npy), i_pre_srgb_bucket)

        req = {
            "config": "B_t64",
            "num_steps": 1,
            "seed": seed,
            "input_npy": str(in_npy),
            "output_npy": str(out_npy),
            "model_dir": str(MODEL_DIR),
            "sdxl_backbone_dir": str(SDXL_BACKBONE_DIR),
            "hf_cache_dir": str(tmp_run / "hf_cache"),
        }
        worker_res = _spawn_worker_and_monitor(req, tmp_run)

        entry: dict[str, Any] = {
            "variant": variant,
            "config": "B_t64",
            "num_steps": 1,
            "status": worker_res.get("status"),
            "load_s": worker_res.get("load_s"),
            "infer_s": worker_res.get("infer_s"),
            "peak_phys_footprint_gb": worker_res.get("peak_phys_footprint_gb"),
            "peak_phys_footprint_bytes": worker_res.get("peak_phys_footprint_bytes"),
            "mps_driver_allocated_gb": worker_res.get("mps_driver_allocated_gb"),
            "mps_cap": worker_res.get("mps_cap"),
            "pid_still_alive": worker_res.get("pid_still_alive"),
        }

        quotient_srgb_2k: np.ndarray | None = None
        if worker_res.get("status") == "OK" and out_npy.exists():
            i_lbm_srgb = np.load(str(out_npy)).astype(np.float32)
            validity = check_image_validity(i_lbm_srgb)
            entry["validity"] = validity
            lbm_path = pair_dir / f"I_lbm_{variant}.png"
            save_srgb_uint8(lbm_path, i_lbm_srgb)
            entry["lbm_image"] = str(lbm_path)

            if validity["is_finite"] and not validity["is_black"]:
                ecc = align_ecc_affine(i_lbm_srgb, i_pre_srgb_bucket, subject_mask=mask_bucket)
                aligned_srgb = ecc.pop("aligned_srgb")
                entry["ecc"] = ecc

                i_lbm_lin = srgb_to_linear(aligned_srgb)
                ratio_r = compute_lighting_ratio(i_lbm_lin, i_pre_lin_bucket, radius=16)
                quotient_lin_2k = apply_quotient_composite(
                    bg_lin_var,
                    warped_subj_lin,
                    warped_alpha,
                    ratio_r,
                    lambda_light=0.85,
                    ground_shadow_atten=ground_shadow_atten,
                    light_wrap_strength=light_wrap_strength,
                )
                quotient_srgb_2k = linear_to_srgb(quotient_lin_2k)
                q_path = pair_dir / f"quotient_{variant}_2k.png"
                save_srgb_uint8(q_path, quotient_srgb_2k)
                entry["quotient_image"] = str(q_path)
                entry["ratio_r_stats"] = {
                    "min": round(float(ratio_r.min()), 4),
                    "max": round(float(ratio_r.max()), 4),
                    "mean": round(float(ratio_r.mean()), 4),
                    "std": round(float(ratio_r.std()), 4),
                }
            else:
                entry["ecc"] = None
        else:
            entry["error"] = worker_res.get("error")
            entry["traceback"] = worker_res.get("traceback")

        val_info = entry.get("validity") or {}
        ecc_info = entry.get("ecc") or {}
        print(
            f"  [{variant} B_t64 step=1] status={entry['status']} "
            f"load={entry.get('load_s')}s infer={entry.get('infer_s')}s "
            f"peak={entry.get('peak_phys_footprint_gb')}GB "
            f"mps={entry.get('mps_driver_allocated_gb')}GB "
            f"nan={val_info.get('has_nan')} black={val_info.get('is_black')} "
            f"ecc_shift={ecc_info.get('shift_mean_px')}",
            flush=True,
        )
        return entry, quotient_srgb_2k
    finally:
        shutil.rmtree(tmp_run, ignore_errors=True)


def run_m0_01c_poc(
    sample_stems: list[str],
    person_mask_dirs: list[Path],
    keep_props: bool = True,
    framing: str = "auto",
    framing_overrides: dict[str, str] | None = None,
    zoom_table: dict[str, float] | None = None,
    blur_table: dict[str, float] | None = None,
    seed: int = DEFAULT_SEED,
    out_dir: Path = TOOLS_DIR / "m0_01c_out",
    bg_path_override: Path | None = None,
    task_id: str = "M0-01C",
    drop_tall_side_props: bool = False,
    face_thresholds: dict[str, float] | None = None,
    framing_mode: str = FRAMING_MODE_CONTINUOUS,
    framing_anchors: tuple[tuple[float, float, float], ...] = DEFAULT_FRAMING_ANCHORS,
    flat_floor_tex_max: float = 4.5,
    flat_floor_ring_ratio_min: float = 0.50,
    hole_max_bg_ratio: float = 0.15,
    prop_mask_source: str = PROP_MASK_SOURCE_HEURISTIC,
    solid_open_px: int = 15,
    sam_model_dir: Path | None = None,
    heuristic_ref_dir: Path | None = None,
    sam_ref_dir: Path | None = None,
    hybrid_g_ref_dir: Path | None = None,
    hybrid_h_ref_dir: Path | None = None,
    holdout_stems: Sequence[str] = (),
    append_summary: bool = False,
) -> dict[str, Any]:
    """Chạy PoC M0-01C/D/E/F/G/H/I: mask người + đạo cụ, z/r liên tục, LBM 2 lượt."""
    if prop_mask_source not in PROP_MASK_SOURCES:
        raise ValueError(
            f"Nguồn mask đạo cụ không hợp lệ: {prop_mask_source} (chọn trong {PROP_MASK_SOURCES})"
        )
    assert_photoshop_closed()
    if not MODEL_DIR.exists():
        raise FileNotFoundError(f"Thiếu model LBM tại {MODEL_DIR}")
    if not SDXL_BACKBONE_DIR.exists():
        raise FileNotFoundError(f"Thiếu SDXL backbone offline tại {SDXL_BACKBONE_DIR}")

    z_tbl = dict(DEFAULT_ZOOM_TABLE if zoom_table is None else zoom_table)
    b_tbl = dict(DEFAULT_BLUR_RATIO_TABLE if blur_table is None else blur_table)
    f_tbl = dict(DEFAULT_FACE_RATIO_THRESHOLDS if face_thresholds is None else face_thresholds)
    resolved_anchors = tuple(framing_anchors)
    f_overrides = framing_overrides or {}

    bg_path = bg_path_override if bg_path_override is not None else _resolve_background_path()
    bg_srgb_orig = load_image_srgb_float(bg_path)
    bg_h0, bg_w0 = bg_srgb_orig.shape[:2]

    bg_srgb_2k = _resize_long_edge(bg_srgb_orig, 2048)
    bg_h2k, bg_w2k = bg_srgb_2k.shape[:2]
    bg_lin_2k = srgb_to_linear(bg_srgb_2k)
    bucket_w, bucket_h, distortion_pct = select_lbm_bucket(bg_w2k, bg_h2k)

    out_dir.mkdir(parents=True, exist_ok=True)
    holdout_clean_set = {Path(s).stem for s in holdout_stems}
    existing_pairs: dict[str, Any] = {}
    if append_summary and (out_dir / "summary.json").is_file():
        prev_data = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
        existing_pairs = dict(prev_data.get("pairs") or {})

    summary: dict[str, Any] = {
        "task_id": task_id,
        "seed": seed,
        "keep_props": keep_props,
        "prop_mask_source": prop_mask_source,
        "solid_open_px": (
            solid_open_px
            if prop_mask_source
            in (PROP_MASK_SOURCE_HYBRID, PROP_MASK_SOURCE_HYBRID_H, PROP_MASK_SOURCE_HYBRID_I)
            else None
        ),
        "holdout_stems": sorted(holdout_clean_set),
        "drop_tall_side_props": drop_tall_side_props,
        "framing_arg": framing,
        "framing_mode": framing_mode,
        "framing_anchors": [
            {"face_ratio": float(fr), "zoom": float(z), "blur_ratio": float(br)}
            for fr, z, br in resolved_anchors
        ],
        "face_thresholds": f_tbl,
        "zoom_table": z_tbl,
        "blur_ratio_table": b_tbl,
        "background_path": str(bg_path),
        "background_size_orig": [bg_w0, bg_h0],
        "canvas_2k_size": [bg_w2k, bg_h2k],
        "lbm_bucket_size": [bucket_w, bucket_h],
        "aspect_distortion_pct": round(distortion_pct, 3),
        "pairs": existing_pairs,
    }

    contact_imgs: list[np.ndarray] = []
    contact_labels: list[str] = []
    if existing_pairs:
        for prev_pair_name, prev_pm in existing_pairs.items():
            prev_q_path = out_dir / prev_pair_name / "quotient_bokeh_2k.png"
            if not prev_q_path.is_file():
                continue
            prev_stem = prev_pair_name.split("_x_")[0]
            prev_fr_info = prev_pm.get("framing") or {}
            prev_bk_info = prev_pm.get("bokeh") or {}
            prev_fr = prev_fr_info.get("face_ratio")
            prev_fr_str = f"{float(prev_fr):.4f}" if prev_fr is not None else "None"
            role_tag = (
                "[HOLDOUT] "
                if prev_stem in holdout_clean_set
                else (
                    "[DEV-H] "
                    if (
                        prop_mask_source == PROP_MASK_SOURCE_HYBRID_I
                        and prev_stem in ("PWD09600", "PWD09601", "PWD09635")
                    )
                    else (
                        "[DEV-STD] "
                        if (prop_mask_source == PROP_MASK_SOURCE_HYBRID_I and holdout_clean_set)
                        else ("[STD] " if holdout_clean_set else "")
                    )
                )
            )
            contact_imgs.append(load_image_srgb_float(prev_q_path))
            contact_labels.append(
                f"{role_tag}{prev_stem} | {prev_fr_info.get('framing')} | "
                f"fr={prev_fr_str} | z={float(prev_bk_info.get('zoom', 1.0)):.2f} | "
                f"r={float(prev_bk_info.get('blur_radius_px', 0.0)):.1f}px"
            )

    for stem in sample_stems:
        sample_path = _resolve_sample_path(stem)
        clean_stem = sample_path.stem
        pair_name = f"{clean_stem}_x_{bg_path.stem}"
        pair_dir = out_dir / pair_name
        pair_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n=== {task_id} {pair_name} (keep_props={keep_props}) ===", flush=True)

        person_mask_path = _find_person_mask_path(pair_name, person_mask_dirs)
        subj_srgb = load_image_srgb_float(sample_path)
        subj_h, subj_w = subj_srgb.shape[:2]
        alpha_person = load_alpha_float(person_mask_path)
        if alpha_person.shape[:2] != (subj_h, subj_w):
            alpha_person = cv2.resize(
                alpha_person, (subj_w, subj_h), interpolation=cv2.INTER_LINEAR
            ).astype(np.float32)

        sam_info: dict[str, Any] | None = None
        e_vs_f_info: dict[str, Any] | None = None
        e_f_g_info: dict[str, Any] | None = None
        e_f_g_h_info: dict[str, Any] | None = None
        e_h_i_info: dict[str, Any] | None = None
        edge_bg_work: np.ndarray | None = None
        work_maps_e: dict[str, Any] | None = None
        solid_bboxes_xyxy: list[list[int]] = []
        heuristic_alpha_final_ref: np.ndarray | None = None
        overlay_e_for_compare: np.ndarray | None = None

        if keep_props and prop_mask_source in (
            PROP_MASK_SOURCE_SAM,
            PROP_MASK_SOURCE_HYBRID,
            PROP_MASK_SOURCE_HYBRID_H,
            PROP_MASK_SOURCE_HYBRID_I,
        ):
            from poc_sam_props import SAM_MODEL_DIR, resolve_prop_mask_with_source

            f_root = (TOOLS_DIR / "m0_01f_out") if sam_ref_dir is None else sam_ref_dir
            f_alpha_path = f_root / pair_name / "alpha_prop_sam.png"
            f_alpha_ref = (
                load_alpha_float(f_alpha_path)
                if (
                    prop_mask_source in (PROP_MASK_SOURCE_HYBRID, PROP_MASK_SOURCE_HYBRID_H)
                    and f_alpha_path.is_file()
                )
                else None
            )
            g_root = (TOOLS_DIR / "m0_01g_out") if hybrid_g_ref_dir is None else hybrid_g_ref_dir
            g_alpha_path = g_root / pair_name / "alpha_prop_hybrid.png"
            g_alpha_ref = (
                load_alpha_float(g_alpha_path)
                if (prop_mask_source == PROP_MASK_SOURCE_HYBRID_H and g_alpha_path.is_file())
                else None
            )
            h_root = (TOOLS_DIR / "m0_01h_out") if hybrid_h_ref_dir is None else hybrid_h_ref_dir
            h_alpha_path = h_root / pair_name / "alpha_prop_hybrid_h.png"
            h_alpha_ref = (
                load_alpha_float(h_alpha_path)
                if (prop_mask_source == PROP_MASK_SOURCE_HYBRID_I and h_alpha_path.is_file())
                else None
            )

            sam_res = resolve_prop_mask_with_source(
                subj_srgb,
                alpha_person,
                prop_mask_source=prop_mask_source,
                model_dir=SAM_MODEL_DIR if sam_model_dir is None else sam_model_dir,
                drop_tall_side_props=drop_tall_side_props,
                flat_floor_tex_max=flat_floor_tex_max,
                flat_floor_ring_ratio_min=flat_floor_ring_ratio_min,
                hole_max_bg_ratio=hole_max_bg_ratio,
                solid_open_px=solid_open_px,
                alpha_prop_f_ref=f_alpha_ref,
                alpha_prop_g_ref=g_alpha_ref,
                alpha_prop_h_ref=h_alpha_ref,
                sample_stem=clean_stem,
            )
            alpha_final = sam_res["alpha_final"]
            alpha_prop = sam_res["alpha_prop"]
            shadow_map = sam_res["shadow_map"]
            prop_info = sam_res["prop_info"]
            sam_info = sam_res["sam_info"]
            e_vs_f_info = sam_res["e_vs_f"]
            e_f_g_info = sam_res["e_f_g"]
            e_f_g_h_info = sam_res["e_f_g_h"]
            e_h_i_info = sam_res.get("e_h_i")
            edge_bg_work = sam_res.get("edge_bg_work")
            work_maps_e = sam_res.get("work_maps_e")
            solid_bboxes_xyxy = list(sam_res.get("solid_bboxes_xyxy") or [])
            heuristic_alpha_final_ref = sam_res.get("heuristic_alpha_final")
            if prop_mask_source == PROP_MASK_SOURCE_HYBRID_I:
                specific_mask_name = "alpha_prop_hybrid_i.png"
            elif prop_mask_source == PROP_MASK_SOURCE_HYBRID_H:
                specific_mask_name = "alpha_prop_hybrid_h.png"
            elif prop_mask_source == PROP_MASK_SOURCE_HYBRID:
                specific_mask_name = "alpha_prop_hybrid.png"
            else:
                specific_mask_name = "alpha_prop_sam.png"
            save_alpha_uint16(pair_dir / specific_mask_name, alpha_prop)
            if prop_mask_source == PROP_MASK_SOURCE_HYBRID_I and edge_bg_work is not None:
                cv2.imwrite(
                    str(pair_dir / "edge_bg.png"),
                    (edge_bg_work.astype(np.uint8) * 255),
                )
            if sam_res["prompts_preview"] is not None:
                save_srgb_uint8(
                    pair_dir / "prompts.jpg", sam_res["prompts_preview"], jpeg_quality=92
                )
            overlay_e_for_compare = render_person_props_overlay(
                subj_srgb,
                alpha_person,
                sam_res["heuristic_alpha_final"],
                long_edge=1600,
                shadow_map=sam_res["heuristic_shadow_map"],
            )
        elif keep_props:
            alpha_final, alpha_prop, shadow_map, prop_info = estimate_person_and_props_mask(
                subj_srgb,
                alpha_person,
                drop_tall_side_props=drop_tall_side_props,
                flat_floor_tex_max=flat_floor_tex_max,
                flat_floor_ring_ratio_min=flat_floor_ring_ratio_min,
                hole_max_bg_ratio=hole_max_bg_ratio,
            )
        else:
            alpha_final = alpha_person.copy()
            alpha_prop = np.zeros_like(alpha_person, dtype=np.float32)
            shadow_map = np.zeros_like(alpha_person, dtype=np.float32)
            prop_info = {
                "enabled": False,
                "kept_prop_components": 0,
                "dropped_prop_components": 0,
                "dropped_top_edge_components": 0,
                "dropped_side_edge_components": 0,
                "dropped_flat_floor_components": 0,
                "dropped_flat_floor_area_pct": 0.0,
                "filled_holes_count": 0,
                "filled_holes_area_pct": 0.0,
                "side_edge_rule_enabled": bool(drop_tall_side_props),
                "prop_area_pct": 0.0,
                "dropped_prop_area_pct": 0.0,
                "shadow_area_pct": 0.0,
            }

        save_alpha_uint16(pair_dir / "alpha_final.png", alpha_final)
        save_alpha_uint16(pair_dir / "alpha_prop.png", alpha_prop)
        save_alpha_uint16(pair_dir / "shadow_map.png", shadow_map)
        overlay_final = render_person_props_overlay(
            subj_srgb,
            alpha_person,
            alpha_final,
            long_edge=1600,
            shadow_map=shadow_map,
        )
        save_srgb_uint8(pair_dir / "overlay_final.jpg", overlay_final, jpeg_quality=90)
        save_srgb_uint8(
            pair_dir / "cutout_final.png",
            render_cutout_checkerboard(subj_srgb, alpha_final, long_edge=1600),
        )

        # Dùng đúng một α_final và một lần detect_cut_edges cho cả phân loại cỡ cảnh lẫn đặt vị trí
        shared_cut_edges, cut_coverages = detect_cut_edges(alpha_final)

        chosen_override = f_overrides.get(clean_stem, framing)
        framing_info = classify_framing(
            alpha_final,
            override=chosen_override,
            rgb_srgb=subj_srgb,
            face_full_max_ratio=float(f_tbl["full"]),
            face_tq_max_ratio=float(f_tbl["three_quarter"]),
            face_half_max_ratio=float(f_tbl["half"]),
            alpha_person=alpha_person,
            cut_edges=shared_cut_edges,
            framing_mode=framing_mode,
            anchors=resolved_anchors,
            zoom_table=z_tbl,
            blur_table=b_tbl,
        )
        face_preview = render_face_detection_preview(
            subj_srgb, framing_info.get("face_detection"), framing_info, long_edge=1024
        )
        save_srgb_uint8(pair_dir / "face.jpg", face_preview, jpeg_quality=90)

        chosen_framing = str(framing_info["framing"])
        zoom = float(framing_info["zoom"])
        blur_ratio = float(framing_info["blur_ratio"])
        blur_radius_px = blur_ratio * float(bg_h2k)

        placement = compute_poc_placement(
            subj_h,
            subj_w,
            alpha_final,
            bg_h2k,
            bg_w2k,
            anchor_cut_edges=True,
            cut_edges=shared_cut_edges,
        )
        if tuple(framing_info["cut_edges"]) != placement.cut_edges:
            raise RuntimeError(
                f"Lệch cut_edges giữa classify_framing ({framing_info['cut_edges']}) "
                f"và compute_poc_placement ({placement.cut_edges})"
            )

        bg_lin_bokeh = prepare_bokeh_background(
            bg_lin_2k, zoom=zoom, blur_radius_px=blur_radius_px, v_h_bg=bg_h2k / 2.0
        )
        save_srgb_uint8(pair_dir / "bg_bokeh.png", linear_to_srgb(bg_lin_bokeh))

        subj_lin = srgb_to_linear(subj_srgb)
        decontam_res = decontaminate_white_spill_linear(
            subj_lin, alpha_final, refine_dark_hair_alpha=True
        )
        assert isinstance(decontam_res, tuple)
        clean_subj_lin, clean_alpha_final = decontam_res
        save_srgb_uint8(
            pair_dir / "cutout_final.png",
            render_cutout_checkerboard(
                linear_to_srgb(clean_subj_lin), clean_alpha_final, long_edge=1600
            ),
        )

        warped_subj_lin = warp_subject_to_canvas(clean_subj_lin, placement, bg_w2k, bg_h2k)
        warped_alpha = np.clip(
            warp_subject_to_canvas(clean_alpha_final, placement, bg_w2k, bg_h2k), 0.0, 1.0
        )
        warped_shadow = np.clip(
            warp_subject_to_canvas(shadow_map, placement, bg_w2k, bg_h2k), 0.0, 1.0
        )
        ground_atten = compute_ground_shadow_atten(
            warped_alpha,
            warped_shadow,
            v_foot_bg=placement.v_foot_bg,
            cut_edges=shared_cut_edges,
        )
        del subj_srgb, subj_lin, clean_subj_lin
        gc.collect()

        print(
            f"  framing={chosen_framing} (src={framing_info['framing_source']}, "
            f"mode={framing_mode}, bokeh_src={framing_info['bokeh_source']}, "
            f"face_ratio={framing_info['face_ratio']}, head_ratio={framing_info['head_ratio']}) "
            f"z={zoom:.3f} r={blur_radius_px:.2f}px "
            f"props_kept={prop_info['kept_prop_components']} props_area={prop_info['prop_area_pct']}% "
            f"flat_drop={prop_info.get('dropped_flat_floor_components', 0)} "
            f"({prop_info.get('dropped_flat_floor_area_pct', 0.0)}%) "
            f"holes_filled={prop_info.get('filled_holes_count', 0)} "
            f"({prop_info.get('filled_holes_area_pct', 0.0)}%) "
            f"shadow={prop_info.get('shadow_area_pct', 0.0)}% "
            f"top_drop={prop_info.get('dropped_top_edge_components', 0)} "
            f"branch={placement.rule_branch} edges={list(shared_cut_edges)} "
            f"s={placement.scale:.5f} head_gap={placement.head_margin_pct:.2f}%",
            flush=True,
        )

        plain_entry, q_plain = _run_lbm_single_variant(
            pair_name,
            "plain",
            bg_lin_2k,
            warped_subj_lin,
            warped_alpha,
            bucket_w,
            bucket_h,
            pair_dir,
            seed,
            ground_shadow_atten=ground_atten,
            light_wrap_strength=0.10,
        )
        bokeh_entry, q_bokeh = _run_lbm_single_variant(
            pair_name,
            "bokeh",
            bg_lin_bokeh,
            warped_subj_lin,
            warped_alpha,
            bucket_w,
            bucket_h,
            pair_dir,
            seed,
            ground_shadow_atten=ground_atten,
            light_wrap_strength=0.10,
        )

        leaks_info: dict[str, Any] | None = None
        if (
            prop_mask_source == PROP_MASK_SOURCE_HYBRID_I
            and work_maps_e is not None
            and edge_bg_work is not None
        ):
            from poc_sam_props import compute_2k_prop_leaks, render_leaks_preview

            leaks_i = compute_2k_prop_leaks(
                alpha_final_full=alpha_final,
                alpha_person_full=alpha_person,
                work_maps_e=work_maps_e,
                edge_bg_work=edge_bg_work,
                placement=placement,
                bg_w2k=bg_w2k,
                bg_h2k=bg_h2k,
                solid_bboxes_xyxy=solid_bboxes_xyxy,
            )
            h_root = (TOOLS_DIR / "m0_01h_out") if hybrid_h_ref_dir is None else hybrid_h_ref_dir
            h_af_path = h_root / pair_name / "alpha_final.png"
            leaks_h: dict[str, Any] | None = None
            if h_af_path.is_file():
                af_h_ref = load_alpha_float(h_af_path)
                if af_h_ref.shape[:2] != (subj_h, subj_w):
                    af_h_ref = cv2.resize(
                        af_h_ref, (subj_w, subj_h), interpolation=cv2.INTER_LINEAR
                    ).astype(np.float32)
                h_cut_edges, _ = detect_cut_edges(af_h_ref)
                h_placement = compute_poc_placement(
                    subj_h,
                    subj_w,
                    af_h_ref,
                    bg_h2k,
                    bg_w2k,
                    anchor_cut_edges=True,
                    cut_edges=h_cut_edges,
                )
                h_solid_boxes = solid_bboxes_xyxy
                h_metrics_path = h_root / pair_name / "metrics.json"
                if h_metrics_path.is_file():
                    h_m_data = json.loads(h_metrics_path.read_text(encoding="utf-8"))
                    h_fc = (
                        ((h_m_data.get("sam") or {}).get("hybrid_composition") or {}).get(
                            "floor_contact_reports"
                        )
                        or []
                    )
                    if h_fc:
                        h_solid_boxes = [list(r["bbox_xyxy"]) for r in h_fc]
                leaks_h = compute_2k_prop_leaks(
                    alpha_final_full=af_h_ref,
                    alpha_person_full=alpha_person,
                    work_maps_e=work_maps_e,
                    edge_bg_work=edge_bg_work,
                    placement=h_placement,
                    bg_w2k=bg_w2k,
                    bg_h2k=bg_h2k,
                    solid_bboxes_xyxy=h_solid_boxes,
                )
            leaks_e: dict[str, Any] | None = None
            if heuristic_alpha_final_ref is not None:
                e_cut_edges, _ = detect_cut_edges(heuristic_alpha_final_ref)
                e_placement = compute_poc_placement(
                    subj_h,
                    subj_w,
                    heuristic_alpha_final_ref,
                    bg_h2k,
                    bg_w2k,
                    anchor_cut_edges=True,
                    cut_edges=e_cut_edges,
                )
                leaks_e = compute_2k_prop_leaks(
                    alpha_final_full=heuristic_alpha_final_ref,
                    alpha_person_full=alpha_person,
                    work_maps_e=work_maps_e,
                    edge_bg_work=edge_bg_work,
                    placement=e_placement,
                    bg_w2k=bg_w2k,
                    bg_h2k=bg_h2k,
                    solid_bboxes_xyxy=solid_bboxes_xyxy,
                )
            leaks_info = {"E": leaks_e, "H": leaks_h, "I": leaks_i}

        if q_plain is not None and q_bokeh is not None:
            sheet = build_panel_sheet(
                (overlay_final, q_plain, q_bokeh),
                (
                    f"Overlay ({clean_stem}: R=person G=prop B=shadow)",
                    "Quotient Plain (z=1.00, r=0px)",
                    f"Quotient Bokeh ({chosen_framing}, z={zoom:.2f}, r={blur_radius_px:.1f}px)",
                ),
            )
            save_srgb_uint8(pair_dir / "sheet.jpg", sheet, jpeg_quality=90)
            if prop_mask_source == PROP_MASK_SOURCE_HYBRID_I:
                e_root = (TOOLS_DIR / "m0_01e_out") if heuristic_ref_dir is None else heuristic_ref_dir
                h_root = (TOOLS_DIR / "m0_01h_out") if hybrid_h_ref_dir is None else hybrid_h_ref_dir
                e_q_path = next(
                    (
                        cand
                        for cand in (
                            e_root / pair_name / "quotient_bokeh_2k.png",
                            h_root / "holdout_e_ref" / pair_name / "quotient_bokeh_2k.png",
                            out_dir / "holdout_e_ref" / pair_name / "quotient_bokeh_2k.png",
                        )
                        if cand.is_file()
                    ),
                    None,
                )
                q_bokeh_e = load_image_srgb_float(e_q_path) if e_q_path is not None else q_bokeh
                h_q_path = h_root / pair_name / "quotient_bokeh_2k.png"
                if h_q_path.is_file():
                    panel_h_img = load_image_srgb_float(h_q_path)
                    panel_h_lbl = f"Quotient Bokeh 2K H ({chosen_framing})"
                else:
                    blank_h = np.full(
                        (q_bokeh.shape[0], q_bokeh.shape[1], 3), 24, dtype=np.uint8
                    )
                    cv2.putText(
                        blank_h,
                        "H: Khong co (anh kiem cheo moi)",
                        (max(20, q_bokeh.shape[1] // 8), q_bokeh.shape[0] // 2),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        1.4,
                        (180, 180, 190),
                        3,
                        cv2.LINE_AA,
                    )
                    panel_h_img = blank_h.astype(np.float32) / 255.0
                    panel_h_lbl = "Quotient Bokeh 2K H (Khong co)"
                compare_sheet = build_panel_sheet(
                    (overlay_final, q_bokeh_e, panel_h_img, q_bokeh),
                    (
                        f"Overlay I ({clean_stem}: hybrid_i)",
                        f"Quotient Bokeh 2K E ({chosen_framing})",
                        panel_h_lbl,
                        f"Quotient Bokeh 2K I ({chosen_framing})",
                    ),
                    panel_height=1200,
                )
                save_srgb_uint8(pair_dir / "compare.jpg", compare_sheet, jpeg_quality=90)

                if leaks_info is not None:
                    leaks_i_vis = render_leaks_preview(q_bokeh, leaks_info["I"], f"{clean_stem} [I]")
                    if h_q_path.is_file() and leaks_info.get("H") is not None:
                        leaks_h_vis = render_leaks_preview(
                            panel_h_img, leaks_info["H"], f"{clean_stem} [H]"
                        )
                        leaks_sheet = build_panel_sheet(
                            (leaks_h_vis, leaks_i_vis),
                            (
                                f"Leaks H (max={leaks_info['H']['max_bbox_str']})",
                                f"Leaks I (max={leaks_info['I']['max_bbox_str']})",
                            ),
                            panel_height=1200,
                        )
                    elif e_q_path is not None and leaks_info.get("E") is not None:
                        leaks_e_vis = render_leaks_preview(
                            q_bokeh_e, leaks_info["E"], f"{clean_stem} [E]"
                        )
                        leaks_sheet = build_panel_sheet(
                            (leaks_e_vis, leaks_i_vis),
                            (
                                f"Leaks E (max={leaks_info['E']['max_bbox_str']})",
                                f"Leaks I (max={leaks_info['I']['max_bbox_str']})",
                            ),
                            panel_height=1200,
                        )
                    else:
                        leaks_sheet = leaks_i_vis
                    save_srgb_uint8(pair_dir / "leaks.jpg", leaks_sheet, jpeg_quality=90)
            elif prop_mask_source == PROP_MASK_SOURCE_SAM and overlay_e_for_compare is not None:
                ref_root = (TOOLS_DIR / "m0_01e_out") if heuristic_ref_dir is None else heuristic_ref_dir
                ref_q_bokeh_path = ref_root / pair_name / "quotient_bokeh_2k.png"
                q_bokeh_e = (
                    load_image_srgb_float(ref_q_bokeh_path) if ref_q_bokeh_path.is_file() else q_bokeh
                )
                ref_ov_path = ref_root / pair_name / "overlay_final.jpg"
                ov_e = (
                    load_image_srgb_float(ref_ov_path)
                    if ref_ov_path.is_file()
                    else overlay_e_for_compare
                )
                compare_sheet = build_panel_sheet(
                    (ov_e, overlay_final, q_bokeh_e, q_bokeh),
                    (
                        f"Overlay E ({clean_stem}: heuristic)",
                        f"Overlay F ({clean_stem}: SAM 2.1)",
                        f"Quotient Bokeh 2K E ({chosen_framing})",
                        f"Quotient Bokeh 2K F ({chosen_framing})",
                    ),
                    panel_height=1200,
                )
                save_srgb_uint8(pair_dir / "compare.jpg", compare_sheet, jpeg_quality=90)
            elif prop_mask_source == PROP_MASK_SOURCE_HYBRID:
                e_root = (TOOLS_DIR / "m0_01e_out") if heuristic_ref_dir is None else heuristic_ref_dir
                f_root = (TOOLS_DIR / "m0_01f_out") if sam_ref_dir is None else sam_ref_dir
                e_q_path = e_root / pair_name / "quotient_bokeh_2k.png"
                f_q_path = f_root / pair_name / "quotient_bokeh_2k.png"
                q_bokeh_e = load_image_srgb_float(e_q_path) if e_q_path.is_file() else q_bokeh
                q_bokeh_f = load_image_srgb_float(f_q_path) if f_q_path.is_file() else q_bokeh
                compare_sheet = build_panel_sheet(
                    (overlay_final, q_bokeh_e, q_bokeh_f, q_bokeh),
                    (
                        f"Overlay G ({clean_stem}: hybrid)",
                        f"Quotient Bokeh 2K E ({chosen_framing})",
                        f"Quotient Bokeh 2K F ({chosen_framing})",
                        f"Quotient Bokeh 2K G ({chosen_framing})",
                    ),
                    panel_height=1200,
                )
                save_srgb_uint8(pair_dir / "compare.jpg", compare_sheet, jpeg_quality=90)
            elif prop_mask_source == PROP_MASK_SOURCE_HYBRID_H:
                e_root = (TOOLS_DIR / "m0_01e_out") if heuristic_ref_dir is None else heuristic_ref_dir
                g_root = (TOOLS_DIR / "m0_01g_out") if hybrid_g_ref_dir is None else hybrid_g_ref_dir
                e_q_path = e_root / pair_name / "quotient_bokeh_2k.png"
                if not e_q_path.is_file():
                    alt_e_path = out_dir / "holdout_e_ref" / pair_name / "quotient_bokeh_2k.png"
                    if alt_e_path.is_file():
                        e_q_path = alt_e_path
                g_q_path = g_root / pair_name / "quotient_bokeh_2k.png"
                q_bokeh_e = load_image_srgb_float(e_q_path) if e_q_path.is_file() else q_bokeh
                if g_q_path.is_file():
                    panel_3_img = load_image_srgb_float(g_q_path)
                    panel_3_lbl = f"Quotient Bokeh 2K G ({chosen_framing})"
                elif overlay_e_for_compare is not None:
                    panel_3_img = overlay_e_for_compare
                    panel_3_lbl = f"Overlay E ({clean_stem}: heuristic)"
                else:
                    panel_3_img = q_plain
                    panel_3_lbl = f"Quotient Plain 2K H ({chosen_framing})"
                compare_sheet = build_panel_sheet(
                    (overlay_final, q_bokeh_e, panel_3_img, q_bokeh),
                    (
                        f"Overlay H ({clean_stem}: hybrid_h)",
                        f"Quotient Bokeh 2K E ({chosen_framing})",
                        panel_3_lbl,
                        f"Quotient Bokeh 2K H ({chosen_framing})",
                    ),
                    panel_height=1200,
                )
                save_srgb_uint8(pair_dir / "compare.jpg", compare_sheet, jpeg_quality=90)

            contact_imgs.append(q_bokeh)
            fr_val = framing_info.get("face_ratio")
            fr_str = f"{fr_val:.4f}" if fr_val is not None else "None"
            role_tag = (
                "[HOLDOUT] "
                if clean_stem in holdout_clean_set
                else (
                    "[DEV-H] "
                    if (
                        prop_mask_source == PROP_MASK_SOURCE_HYBRID_I
                        and clean_stem in ("PWD09600", "PWD09601", "PWD09635")
                    )
                    else (
                        "[DEV-STD] "
                        if (prop_mask_source == PROP_MASK_SOURCE_HYBRID_I and holdout_clean_set)
                        else ("[STD] " if holdout_clean_set else "")
                    )
                )
            )
            contact_labels.append(
                f"{role_tag}{clean_stem} | {chosen_framing} | fr={fr_str} | z={zoom:.2f} | r={blur_radius_px:.1f}px"
            )

        framing_metrics = {k: v for k, v in framing_info.items() if k != "cut_edges"}
        pair_metrics: dict[str, Any] = {
            "pair": pair_name,
            "is_holdout": clean_stem in holdout_clean_set,
            "sample_path": str(sample_path),
            "sample_size": [subj_w, subj_h],
            "background_path": str(bg_path),
            "person_mask_source": str(person_mask_path),
            "keep_props": keep_props,
            "prop_mask_source": prop_mask_source,
            "cut_edges": list(shared_cut_edges),
            "cut_edge_coverages": cut_coverages,
            "props": prop_info,
            "sam": sam_info,
            "e_vs_f": e_vs_f_info,
            "e_f_g": e_f_g_info,
            "e_f_g_h": e_f_g_h_info,
            "e_h_i": e_h_i_info,
            "leaks": leaks_info,
            "framing": framing_metrics,
            "bokeh": {
                "mode": framing_mode,
                "source": framing_info["bokeh_source"],
                "zoom": round(zoom, 6),
                "blur_ratio": round(blur_ratio, 6),
                "blur_radius_px": round(blur_radius_px, 2),
            },
            "placement": {
                "scale": round(placement.scale, 6),
                "x_center": round(placement.x_center, 2),
                "v_foot_bg": round(placement.v_foot_bg, 2),
                "v_foot_bg_unclamped": round(placement.v_foot_bg_unclamped, 2),
                "v_foot_bg_ratio": round(placement.v_foot_bg / bg_h2k, 4),
                "v_foot_subj": round(placement.v_foot_subj, 2),
                "v_h_subj": round(placement.v_h_subj, 2),
                "v_h_bg": round(placement.v_h_bg, 2),
                "clamped_bottom": placement.clamped_bottom,
                "rule_branch": placement.rule_branch,
                "tx": round(placement.tx, 2),
                "ty": round(placement.ty, 2),
                "head_margin_pct": round(placement.head_margin_pct, 2),
                "subj_bbox_yxyx": list(placement.subj_bbox_yxyx),
                "mapped_bbox_yxyx": [round(v, 2) for v in placement.mapped_bbox_yxyx],
            },
            "runs": {
                "plain": plain_entry,
                "bokeh": bokeh_entry,
            },
        }
        biref_meta = _find_birefnet_metrics(pair_name, person_mask_dirs)
        if biref_meta is not None:
            pair_metrics["birefnet"] = biref_meta

        (pair_dir / "metrics.json").write_text(
            json.dumps(pair_metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        summary["pairs"][pair_name] = pair_metrics

    if contact_imgs:
        if len(contact_imgs) > 6:
            from poc_sam_props import _concat_sheet_rows

            grid_rows = [
                build_panel_sheet(
                    contact_imgs[i : i + 3], contact_labels[i : i + 3], panel_height=900
                )
                for i in range(0, len(contact_imgs), 3)
            ]
            contact = _concat_sheet_rows(grid_rows)
            assert contact is not None
        else:
            contact = build_panel_sheet(contact_imgs, contact_labels, panel_height=900)
        save_srgb_uint8(out_dir / "contact.jpg", contact, jpeg_quality=90)
        summary["contact_sheet"] = str(out_dir / "contact.jpg")

    if prop_mask_source == PROP_MASK_SOURCE_HYBRID:
        from poc_sam_props import build_e_f_g_crops_sheet

        e_root = (TOOLS_DIR / "m0_01e_out") if heuristic_ref_dir is None else heuristic_ref_dir
        f_root = (TOOLS_DIR / "m0_01f_out") if sam_ref_dir is None else sam_ref_dir
        crops_img = build_e_f_g_crops_sheet(
            e_dir=e_root,
            f_dir=f_root,
            g_dir=out_dir,
            bg_stem=bg_path.stem,
        )
        if crops_img is not None:
            save_srgb_uint8(out_dir / "crops.jpg", crops_img, jpeg_quality=92)
            summary["crops_sheet"] = str(out_dir / "crops.jpg")
    elif prop_mask_source == PROP_MASK_SOURCE_HYBRID_H:
        from poc_sam_props import (
            HOLDOUT_CROP_SPECS_2K,
            build_e_f_g_h_crops_sheet,
            build_holdout_e_h_crops_sheet,
        )

        e_root = (TOOLS_DIR / "m0_01e_out") if heuristic_ref_dir is None else heuristic_ref_dir
        f_root = (TOOLS_DIR / "m0_01f_out") if sam_ref_dir is None else sam_ref_dir
        g_root = (TOOLS_DIR / "m0_01g_out") if hybrid_g_ref_dir is None else hybrid_g_ref_dir
        crops_img = build_e_f_g_h_crops_sheet(
            e_dir=e_root,
            f_dir=f_root,
            g_dir=g_root,
            h_dir=out_dir,
            bg_stem=bg_path.stem,
        )
        if crops_img is not None:
            save_srgb_uint8(out_dir / "crops.jpg", crops_img, jpeg_quality=92)
            summary["crops_sheet"] = str(out_dir / "crops.jpg")

        holdout_e_dir = out_dir / "holdout_e_ref"
        eff_holdout_e = holdout_e_dir if holdout_e_dir.is_dir() else e_root
        holdout_crops_img = build_holdout_e_h_crops_sheet(
            e_dir=eff_holdout_e,
            h_dir=out_dir,
            crop_specs=HOLDOUT_CROP_SPECS_2K,
            bg_stem=bg_path.stem,
        )
        if holdout_crops_img is not None:
            save_srgb_uint8(out_dir / "holdout_crops.jpg", holdout_crops_img, jpeg_quality=92)
            summary["holdout_crops_sheet"] = str(out_dir / "holdout_crops.jpg")
    elif prop_mask_source == PROP_MASK_SOURCE_HYBRID_I:
        from poc_sam_props import (
            CROP_SPECS_2K_I,
            build_e_h_i_crops_sheet,
            build_holdout_e_i_crops_sheet,
        )

        e_root = (TOOLS_DIR / "m0_01e_out") if heuristic_ref_dir is None else heuristic_ref_dir
        h_root = (TOOLS_DIR / "m0_01h_out") if hybrid_h_ref_dir is None else hybrid_h_ref_dir
        e_dirs_i = [e_root, h_root / "holdout_e_ref", out_dir / "holdout_e_ref"]
        crops_img = build_e_h_i_crops_sheet(
            e_dirs=e_dirs_i,
            h_dir=h_root,
            i_dir=out_dir,
            bg_stem=bg_path.stem,
            crop_specs=CROP_SPECS_2K_I,
        )
        if crops_img is not None:
            save_srgb_uint8(out_dir / "crops.jpg", crops_img, jpeg_quality=92)
            summary["crops_sheet"] = str(out_dir / "crops.jpg")

        holdout_e_dir = out_dir / "holdout_e_ref"
        eff_holdout_e = holdout_e_dir if holdout_e_dir.is_dir() else e_root
        dyn_holdout_specs: list[tuple[str, str, tuple[int, int, int, int]]] = []
        for h_stem in holdout_stems:
            hc = Path(h_stem).stem
            h_pair = f"{hc}_x_{bg_path.stem}"
            pm_h = summary["pairs"].get(h_pair)
            if pm_h is None:
                continue
            ap_i_path = out_dir / h_pair / "alpha_prop_hybrid_i.png"
            ap_e_path = eff_holdout_e / h_pair / "alpha_prop.png"
            pl_dict = pm_h.get("placement") or {}
            if ap_i_path.is_file() and pl_dict:
                ap_i_arr = load_alpha_float(ap_i_path)
                sh_i, sw_i = ap_i_arr.shape[:2]
                # Ánh xạ bbox đạo cụ sang khung 2K theo placement đã lưu
                ys_p, xs_p = np.nonzero(ap_i_arr > 0.5)
                if ap_e_path.is_file():
                    ap_e_arr = load_alpha_float(ap_e_path)
                    if ap_e_arr.shape[:2] == (sh_i, sw_i):
                        ys_p, xs_p = np.nonzero((ap_i_arr > 0.5) | (ap_e_arr > 0.5))
                if len(ys_p) > 0:
                    s_pl = float(pl_dict["scale"])
                    tx_pl = float(pl_dict["tx"])
                    ty_pl = float(pl_dict["ty"])
                    px0 = max(0, round(tx_pl + s_pl * float(xs_p.min())) - 40)
                    px1 = min(bg_w2k, round(tx_pl + s_pl * float(xs_p.max())) + 40)
                    py0 = max(0, round(ty_pl + s_pl * float(ys_p.min())) - 40)
                    py1 = min(bg_h2k, round(ty_pl + s_pl * float(ys_p.max())) + 40)
                    py_mid = (py0 + py1) // 2
                    dyn_holdout_specs.append(
                        (
                            hc,
                            f"{hc} [Holdout]: Phan tren (hoa/binh)",
                            (px0, py0, px1, min(bg_h2k, py_mid + 40)),
                        )
                    )
                    dyn_holdout_specs.append(
                        (
                            hc,
                            f"{hc} [Holdout]: Phan duoi (don/chan/san)",
                            (px0, max(0, py_mid - 40), px1, py1),
                        )
                    )
            lk_i = (pm_h.get("leaks") or {}).get("I") or {}
            lk_e = (pm_h.get("leaks") or {}).get("E") or {}
            lk_comps = lk_i.get("components") or []
            if lk_comps:
                lx0, ly0, lx1, ly1 = [int(v) for v in lk_comps[0]["bbox_xyxy"]]
                cx, cy = (lx0 + lx1) // 2, (ly0 + ly1) // 2
                half_w = max(140, (lx1 - lx0) // 2 + 60)
                half_h = max(140, (ly1 - ly0) // 2 + 60)
                dyn_holdout_specs.append(
                    (
                        hc,
                        f"{hc} [Holdout]: leak_max I ({lk_i.get('max_bbox_str')})",
                        (
                            max(0, cx - half_w),
                            max(0, cy - half_h),
                            min(bg_w2k, cx + half_w),
                            min(bg_h2k, cy + half_h),
                        ),
                    )
                )
            elif lk_e.get("components"):
                lx0, ly0, lx1, ly1 = [int(v) for v in lk_e["components"][0]["bbox_xyxy"]]
                cx, cy = (lx0 + lx1) // 2, (ly0 + ly1) // 2
                half_w = max(160, (lx1 - lx0) // 2 + 60)
                half_h = max(160, (ly1 - ly0) // 2 + 60)
                dyn_holdout_specs.append(
                    (
                        hc,
                        f"{hc} [Holdout]: leak_max I=0x0 (vung leak E {lk_e.get('max_bbox_str')})",
                        (
                            max(0, cx - half_w),
                            max(0, cy - half_h),
                            min(bg_w2k, cx + half_w),
                            min(bg_h2k, cy + half_h),
                        ),
                    )
                )
            else:
                dyn_holdout_specs.append(
                    (
                        hc,
                        f"{hc} [Holdout]: leak_max I=0x0 (bien khung dao cu)",
                        (0, bg_h2k // 2, min(bg_w2k, 520), bg_h2k),
                    )
                )
        holdout_crops_img = build_holdout_e_i_crops_sheet(
            e_dir=eff_holdout_e,
            i_dir=out_dir,
            crop_specs=dyn_holdout_specs,
            bg_stem=bg_path.stem,
        )
        if holdout_crops_img is not None:
            save_srgb_uint8(out_dir / "holdout_crops.jpg", holdout_crops_img, jpeg_quality=92)
            summary["holdout_crops_sheet"] = str(out_dir / "holdout_crops.jpg")

    stray_workers: list[int] = []
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            cmdline = proc.info.get("cmdline") or []
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if (
            proc.info["pid"] != os.getpid()
            and any(("poc_lbm_relight.py" in a or "poc_sam_props.py" in a) for a in cmdline)
            and "--worker" in cmdline
        ):
            stray_workers.append(int(proc.info["pid"]))
    summary["stray_worker_pids"] = stray_workers

    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"\nHoàn tất {task_id}. Số worker sót: {len(stray_workers)}", flush=True)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="PoC M0-01/M0-01B/M0-01C: đo LBM_relighting trên MPS")
    parser.add_argument("--worker", action="store_true", help="Chế độ tiến trình con suy luận")
    parser.add_argument("--req", type=Path, help="Đường dẫn JSON yêu cầu (chế độ worker)")
    parser.add_argument("--res", type=Path, help="Đường dẫn JSON kết quả (chế độ worker)")
    parser.add_argument("--samples", nargs="+", default=list(DEFAULT_SAMPLES))
    parser.add_argument(
        "--configs", nargs="+", default=list(DEFAULT_CONFIGS), choices=["A", "B", "B_t64"]
    )
    parser.add_argument("--steps", nargs="+", type=int, default=list(DEFAULT_STEPS))
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument(
        "--mask-dir",
        type=Path,
        default=None,
        help="Thư mục chứa mask ngoài (ví dụ tools/m0_01b_out); bỏ trống để dùng chế độ M0-01",
    )
    parser.add_argument(
        "--mask-name",
        type=str,
        default="alpha_filtered.png",
        help="Tên file mask trong thư mục cặp khi bật --mask-dir",
    )
    parser.add_argument(
        "--mask-overrides",
        nargs="*",
        default=None,
        help="Ghi đè tên mask cho từng ảnh, dạng STEM=alpha_raw.png",
    )
    parser.add_argument(
        "--anchor-cut-edges",
        action="store_true",
        help="Bật quy tắc neo cạnh cắt cho ảnh bán thân/cận mặt (M0-01B)",
    )
    parser.add_argument("--bg", type=Path, default=None, help="Đường dẫn ảnh nền chỉ định")
    parser.add_argument("--task-id", type=str, default=None)
    # Các cờ dành cho chế độ M0-01C/D (giữ đạo cụ + bóng riêng + phóng/mờ nền + chạy 2 nền plain/bokeh)
    parser.add_argument(
        "--dual-bg",
        action="store_true",
        help="Chạy chế độ M0-01C/D: giữ đạo cụ, phân loại cỡ cảnh, chạy LBM B_t64 2 lần (plain + bokeh)",
    )
    parser.add_argument(
        "--person-mask-dirs",
        nargs="+",
        type=Path,
        default=[TOOLS_DIR / "m0_01b_out", TOOLS_DIR / "m0_01c_out"],
        help="Danh sách thư mục tìm alpha_raw.png của BiRefNet cho chế độ --dual-bg",
    )
    parser.add_argument(
        "--no-props",
        action="store_true",
        help="Tắt giữ đạo cụ trong chế độ --dual-bg (chỉ dùng mask người BiRefNet như M0-01B)",
    )
    parser.add_argument(
        "--drop-tall-side-props",
        action="store_true",
        help="Bỏ thành phần đạo cụ chạm mép trái/phải có chiều cao >= 60%% ảnh mẫu",
    )
    parser.add_argument(
        "--face-thresholds",
        type=str,
        default=None,
        help="Ghi đè ngưỡng face_ratio, dạng full=0.11,three_quarter=0.19,half=0.24",
    )
    parser.add_argument(
        "--framing",
        type=str,
        default="auto",
        choices=list(FRAMING_CHOICES),
        help="Cỡ cảnh (auto hoặc ép tay full/three_quarter/half/closeup)",
    )
    parser.add_argument(
        "--framing-overrides",
        nargs="*",
        default=None,
        help="Ép cỡ cảnh cho từng ảnh, dạng STEM=half",
    )
    parser.add_argument(
        "--framing-mode",
        type=str,
        default=FRAMING_MODE_CONTINUOUS,
        choices=list(FRAMING_MODES),
        help="Chế độ tính z/r: continuous (nội suy theo face_ratio) hoặc buckets (bảng nhóm cứng)",
    )
    parser.add_argument(
        "--framing-anchors",
        type=str,
        default=None,
        help="Mốc nội suy face_ratio:z:blur_ratio, phân tách dấu phẩy (mặc định M0-01E)",
    )
    parser.add_argument(
        "--flat-floor-tex-max",
        type=float,
        default=4.5,
        help="Ngưỡng độ lệch chuẩn xám 7x7 (0-255) cho vùng sàn sáng phẳng (hiệu chỉnh thực nghiệm 4.5)",
    )
    parser.add_argument(
        "--flat-floor-ring-min",
        type=float,
        default=0.50,
        help="Tỉ lệ tối thiểu vành 1 px (trừ người) giáp phông/bóng để bỏ sàn phẳng",
    )
    parser.add_argument(
        "--hole-max-bg-ratio",
        type=float,
        default=0.15,
        help="Tỉ lệ phông sáng tối đa trong lỗ kín đạo cụ để được lấp (hiệu chỉnh thực nghiệm 0.15)",
    )
    parser.add_argument(
        "--prop-mask-source",
        type=str,
        default=PROP_MASK_SOURCE_HEURISTIC,
        choices=list(PROP_MASK_SOURCES),
        help="Nguồn mask đạo cụ: heuristic (mặc định M0-01E), sam (M0-01F) hoặc hybrid (M0-01G)",
    )
    parser.add_argument(
        "--solid-open-px",
        type=int,
        default=15,
        help="Đường kính ellipse mở hình thái để tách phần đặc/mảnh ở chế độ hybrid (mặc định 15)",
    )
    parser.add_argument(
        "--sam-model-dir",
        type=Path,
        default=None,
        help="Thư mục local chứa model SAM 2.1 Small (mặc định /Users/phuthanh/LLMLocalAI/segment/sam2.1-hiera-small)",
    )
    parser.add_argument(
        "--heuristic-ref-dir",
        type=Path,
        default=TOOLS_DIR / "m0_01e_out",
        help="Thư mục đầu ra M0-01E để ghép compare.jpg / crops.jpg",
    )
    parser.add_argument(
        "--sam-ref-dir",
        type=Path,
        default=TOOLS_DIR / "m0_01f_out",
        help="Thư mục đầu ra M0-01F để ghép compare.jpg / crops.jpg ở chế độ hybrid / hybrid_h",
    )
    parser.add_argument(
        "--hybrid-g-ref-dir",
        type=Path,
        default=TOOLS_DIR / "m0_01g_out",
        help="Thư mục đầu ra M0-01G để ghép compare.jpg / crops.jpg ở chế độ hybrid_h",
    )
    parser.add_argument(
        "--hybrid-h-ref-dir",
        type=Path,
        default=TOOLS_DIR / "m0_01h_out",
        help="Thư mục đầu ra M0-01H để ghép compare.jpg / crops.jpg / leaks.jpg ở chế độ hybrid_i",
    )
    parser.add_argument(
        "--holdout-samples",
        nargs="*",
        default=None,
        help="Danh sách stem ảnh kiểm chéo để gắn nhãn [HOLDOUT] rõ trên contact.jpg",
    )
    parser.add_argument(
        "--append-summary",
        action="store_true",
        help="Gộp thêm cặp ảnh mới vào summary.json / contact.jpg sẵn có trong --out-dir",
    )
    parser.add_argument(
        "--zoom-table",
        type=str,
        default=None,
        help="Ghi đè bảng phóng nền, dạng full=1.0,three_quarter=1.15,half=1.3,closeup=1.5",
    )
    parser.add_argument(
        "--blur-table",
        type=str,
        default=None,
        help="Ghi đè bảng bán kính mờ theo H, dạng full=0.0,three_quarter=0.004,half=0.008,closeup=0.014",
    )
    args = parser.parse_args()

    if args.worker:
        if args.req is None or args.res is None:
            raise SystemExit("Chế độ --worker yêu cầu --req và --res.")
        return _run_worker(args.req, args.res)

    if args.dual_bg:
        run_m0_01c_poc(
            sample_stems=list(args.samples),
            person_mask_dirs=list(args.person_mask_dirs),
            keep_props=not args.no_props,
            framing=args.framing,
            framing_overrides=_parse_mask_overrides(args.framing_overrides),
            zoom_table=_parse_float_table(args.zoom_table, DEFAULT_ZOOM_TABLE),
            blur_table=_parse_float_table(args.blur_table, DEFAULT_BLUR_RATIO_TABLE),
            seed=int(args.seed),
            out_dir=args.out_dir,
            bg_path_override=args.bg,
            task_id=args.task_id or "M0-01C",
            drop_tall_side_props=bool(args.drop_tall_side_props),
            face_thresholds=_parse_float_table(args.face_thresholds, DEFAULT_FACE_RATIO_THRESHOLDS),
            framing_mode=str(args.framing_mode),
            framing_anchors=_parse_framing_anchors(args.framing_anchors),
            flat_floor_tex_max=float(args.flat_floor_tex_max),
            flat_floor_ring_ratio_min=float(args.flat_floor_ring_min),
            hole_max_bg_ratio=float(args.hole_max_bg_ratio),
            prop_mask_source=str(args.prop_mask_source),
            solid_open_px=int(args.solid_open_px),
            sam_model_dir=args.sam_model_dir,
            heuristic_ref_dir=args.heuristic_ref_dir,
            sam_ref_dir=args.sam_ref_dir,
            hybrid_g_ref_dir=args.hybrid_g_ref_dir,
            hybrid_h_ref_dir=args.hybrid_h_ref_dir,
            holdout_stems=list(args.holdout_samples or []),
            append_summary=bool(args.append_summary),
        )
        return 0

    run_benchmark(
        sample_stems=list(args.samples),
        configs=list(args.configs),
        steps_list=list(args.steps),
        seed=int(args.seed),
        out_dir=args.out_dir,
        mask_dir=args.mask_dir,
        mask_name=args.mask_name,
        mask_overrides=_parse_mask_overrides(args.mask_overrides),
        anchor_cut_edges=bool(args.anchor_cut_edges),
        bg_path_override=args.bg,
        task_id=args.task_id or "M0-01",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
