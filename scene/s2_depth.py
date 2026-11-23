"""S2 depth (prototype S00-11) — DA-V2 Metric Hypersim, độ sâu mét.

Mô hình huấn luyện trên RGB mã hoá sRGB [0,1]; ảnh tuyến tính phải chuyển sRGB trước khi gọi.
Tiền xử lý mô phỏng `DepthAnythingV2.image2tensor` gốc (Resize lower_bound, bội 14, INTER_CUBIC,
chuẩn hoá ImageNet) nhưng nhận float32 RGB, không qua BGR uint8.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np

MODEL_ROOT = Path("/Users/phuthanh/LLMLocalAI/depth")
MODELS: dict[str, dict[str, Any]] = {
    "small": {
        "path": MODEL_ROOT / "Depth-Anything-V2-Metric-Hypersim-Small"
        / "depth_anything_v2_metric_hypersim_vits.pth",
        "sha256": "b782898d8a3e8be1f639de33837ed85e9b4b73e40f8f5e5cd99067588d722545",
        "cfg": {"encoder": "vits", "features": 64, "out_channels": [48, 96, 192, 384]},
    },
    "base": {
        "path": MODEL_ROOT / "Depth-Anything-V2-Metric-Hypersim-Base"
        / "depth_anything_v2_metric_hypersim_vitb.pth",
        "sha256": "9dc9e274c5eff55c6daf27b660c0ced0eca4e8593a6da90cdcb04d2b4d3f3fa2",
        "cfg": {"encoder": "vitb", "features": 128, "out_channels": [96, 192, 384, 768]},
    },
}
MAX_DEPTH_M = 20.0  # Hypersim (trong nhà), theo run.py gốc
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def net_size(h: int, w: int, input_size: int = 518, multiple: int = 14) -> tuple[int, int]:
    """(h', w') như Resize(keep_aspect_ratio, lower_bound, ensure_multiple_of=14) gốc."""
    if h <= 0 or w <= 0:
        raise ValueError("Kích thước ảnh phải > 0")
    scale = max(input_size / h, input_size / w)

    def fit(x: float) -> int:
        y = round(x / multiple) * multiple
        return int(math.ceil(x / multiple) * multiple) if y < input_size else int(y)

    return fit(scale * h), fit(scale * w)


def preprocess(rgb_srgb: np.ndarray, input_size: int = 518) -> np.ndarray:
    """(H,W,3) float32 sRGB [0,1] → (1,3,h',w') float32 đã chuẩn hoá."""
    if rgb_srgb.ndim != 3 or rgb_srgb.shape[2] != 3:
        raise ValueError("Cần ảnh RGB (H,W,3)")
    h, w = net_size(*rgb_srgb.shape[:2], input_size)
    x = cv2.resize(rgb_srgb.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    x = (x - MEAN) / STD
    return np.ascontiguousarray(x.transpose(2, 0, 1)[None])


def build_model(name: str) -> Any:
    """Nạp DA-V2 Metric (CPU, eval). Chỉ đọc trọng số cục bộ, weights_only=True."""
    import torch

    from scene._vendor.depth_anything_v2.dpt import DepthAnythingV2

    spec = MODELS[name]
    model = DepthAnythingV2(**spec["cfg"], max_depth=MAX_DEPTH_M)
    state = torch.load(spec["path"], map_location="cpu", weights_only=True)
    model.load_state_dict(state)
    return model.eval()


def predict_depth(model: Any, rgb_srgb: np.ndarray, device: str, input_size: int = 518) -> np.ndarray:
    """Độ sâu mét (H,W) float32, nội suy song tuyến về kích thước gốc (align_corners như gốc)."""
    import torch
    import torch.nn.functional as F

    h, w = rgb_srgb.shape[:2]
    x = torch.from_numpy(preprocess(rgb_srgb, input_size)).to(device)
    with torch.no_grad():
        d = model(x)
        d = F.interpolate(d[:, None], (h, w), mode="bilinear", align_corners=True)[0, 0]
    return d.float().cpu().numpy()
