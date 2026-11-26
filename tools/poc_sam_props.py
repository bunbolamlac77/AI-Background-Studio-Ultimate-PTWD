"""PoC M0-01F / M0-01G — Worker tách mặt nạ đạo cụ bằng SAM 2.1 Small & ghép lai chi tiết mảnh.

Theo mẫu `tools/poc_birefnet_mask.py`:
- Tiến trình con (`w_segment`) chạy offline tuyệt đối (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`,
  `local_files_only=True`, `socket_blocker`), đặt trần MPS trước khi nạp model, đo `ri_phys_footprint`.
- Worker chỉ nhận ảnh mẫu đã thu cạnh dài 1024 + toạ độ gợi ý, không giữ ảnh full-res.
- Hỗ trợ 3 chế độ `--prop-mask-source`:
  * `heuristic`: bit-exact M0-01E;
  * `sam`: bit-exact M0-01F (mỗi thành phần liên thông E -> 1 đối tượng SAM);
  * `hybrid`: M0-01G (tách phần đặc/mảnh riêng cho SAM + bù chi tiết mảnh có vân/màu của E + bỏ phông phẳng sáng P).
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
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import psutil

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from poc_common import (
    PROP_MASK_SOURCE_HEURISTIC,
    PROP_MASK_SOURCE_HYBRID,
    PROP_MASK_SOURCE_HYBRID_H,
    PROP_MASK_SOURCE_HYBRID_I,
    PROP_MASK_SOURCE_SAM,
    PROP_MASK_SOURCES,
    PlacementResult,
    _rgb_to_luma,
    assert_photoshop_closed,
    build_panel_sheet,
    compute_m0_01e_work_maps,
    compute_sha256,
    configure_offline_env,
    estimate_person_and_props_mask,
    get_memory_pressure_level,
    get_phys_footprint_bytes,
    get_total_ram_bytes,
    guided_filter_gray_guide,
    load_alpha_float,
    load_image_srgb_float,
    render_person_props_overlay,
    resize_long_edge,
    resolve_sample_path,
    save_alpha_uint16,
    save_srgb_uint8,
    socket_blocker,
    warp_subject_to_canvas,
)

SAM_MODEL_DIR = Path("/Users/phuthanh/LLMLocalAI/segment/sam2.1-hiera-small")
SAM_REPO_ID = "facebook/sam2.1-hiera-small"
SAM_REVISION = "ee5bba1d82bb8749febdf90f45e84b687142ba03"
EXPECTED_SAM_SAFETENSORS_BYTES = 184_305_280
EXPECTED_SAM_SAFETENSORS_SHA256 = (
    "0a4067b11ce1e23d5229203f11c718a823060d15a4b23fa2372a7d4b77cbbc60"
)
DATA_DIR = Path("/Users/phuthanh/HINHANH/26.10 Stu Win")
OUT_DIR = TOOLS_DIR / "m0_01g_out"

TARGET_MPS_BYTES = int(9.0 * (1024**3))
WORKER_TIMEOUT_S = 240.0
POLL_INTERVAL_S = 0.05

# Hằng tham số có tên cho M0-01G (ở độ phân giải làm việc cạnh dài 1024)
DEFAULT_SOLID_OPEN_PX = 15
HYBRID_SOLID_MIN_AREA_PX = 200
HYBRID_SOLID_MIN_RATIO = 0.02
HYBRID_THIN_MIN_AREA_PX = 150
HYBRID_THIN_MIN_RATIO = 0.01

HYBRID_DETAIL_TEX_MIN = 9.0
HYBRID_DETAIL_SAT_MIN = 0.12
HYBRID_SAM_DILATE_PX = 12
HYBRID_FLOOR_BAND_PX = 45

# Giá trị khởi điểm đặc tả: (0.85, 0.05); hiệu chỉnh từ số đo thật trên 09579/09716/09648 sang (0.78, 0.08):
# vẫn là tập con chặt của is_bg M0-01E (luma/W >= 0.55 & sat_wb < 0.08 -> 0 px đạo cụ E bị xoá nhầm),
# đồng thời bắt được phông trắng bị bóng mặt đôn che nhẹ (luma/W = 0.78..0.85, sat_wb = 0.05..0.08).
INITIAL_HYBRID_FLAT_BG_LUMA_MIN = 0.85
INITIAL_HYBRID_FLAT_BG_SAT_MAX = 0.05
HYBRID_FLAT_BG_LUMA_MIN = 0.78
HYBRID_FLAT_BG_SAT_MAX = 0.08
HYBRID_FLAT_BG_TEX_MAX = 4.5
HYBRID_SPECK_MIN_AREA_PX = 16

# Hằng tham số có tên cho M0-01H (hybrid_h, ở độ phân giải làm việc cạnh dài 1024)
HYBRID_H_BOTTOM_CUT_MARGIN_PX = 4
HYBRID_H_FLOOR_PROBE_HEIGHT_PX = 10
HYBRID_H_FLOOR_CONTACT_MIN_RATIO = 0.30
HYBRID_H_FLOOR_MIN_Y_RATIO = 0.65
HYBRID_H_FLOOR_BAND_PX = 45
HYBRID_H_FLOOR_BAND_BELOW_PAD_PX = 15
HYBRID_H_SOLID_FALLBACK_PAD = 8
HYBRID_H_OUTSIDE_BG_MAX_RATIO = 0.15
HYBRID_H_HOLE_MAX_PX = 400
HYBRID_H_HOLE_MAX_BG_RATIO = 0.10
HYBRID_H_SPECK_MIN_AREA_PX = 16

# Hằng tham số có tên cho M0-01I (hybrid_i, ở độ phân giải làm việc cạnh dài 1024)
# Chốt từ số đo thật trên 9 ảnh phát triển (không chỉnh theo 3 ảnh kiểm chéo mới):
# - Phông tối viền biên trái 09601: tex p5/50/95 = 0.00/0.28/0.91, luma/W = 0.961/1.018/1.174,
#   sat_wb = 0.082/0.119/0.231 (tối đa 0.250 ở góc dưới-trái).
# - Đạo cụ thật chạm biên 09648/09635: hoa/cánh sen tex p5 >= 3.87 (p50 = 5.50..39.42),
#   gỗ tối chạm biên luma/W p95 <= 0.368.
HYBRID_I_EDGE_TEX_MAX = 3.0
HYBRID_I_EDGE_LUMA_MIN = 0.40
HYBRID_I_EDGE_SAT_MAX = 0.26
HYBRID_I_EDGE_MIN_AREA_RATIO = 0.002
HYBRID_I_EDGE_BORDER_PX = 2
HYBRID_I_EDGE_MAX_OBJ_RATIO = 0.30
HYBRID_I_EDGE_MAX_NEG_POINTS = 2

# Đo gỗ tối mặt đợt đôn (09579/09716/09600): luma/W p5/50/95 = 0.22..0.38..0.41 (max 0.446),
# sat_wb < 0.08 và tex p50 = 1.2..3.0 -> rơi vào is_shadow. Ngược lại 3 mảnh sàn dưới thanh ngang
# đôn 09716 có luma/W = 0.56..0.83, sat_wb = 0.08..0.23. Ngưỡng luma/W >= 0.48 & sat_wb < 0.25
# lọc sạch bóng/sàn dưới đôn (gồm cả is_shadow sáng >= 0.48 lẫn sàn ám ấm) mà giữ nguyên mặt đợt gỗ.
HYBRID_I_FLOOR_LUMA_MIN = 0.48
HYBRID_I_FLOOR_SAT_MAX = 0.25
HYBRID_I_FLOOR_SHADOW_MAX_RATIO = 0.15
HYBRID_I_LEAK_MIN_AREA_PX = 64


def compute_edge_bg_mask(
    tex: np.ndarray,
    luma_ratio: np.ndarray,
    sat_wb: np.ndarray,
    alpha_person_work: np.ndarray,
    edge_tex_max: float = HYBRID_I_EDGE_TEX_MAX,
    edge_luma_min: float = HYBRID_I_EDGE_LUMA_MIN,
    edge_sat_max: float = HYBRID_I_EDGE_SAT_MAX,
    edge_min_area_ratio: float = HYBRID_I_EDGE_MIN_AREA_RATIO,
    border_px: int = HYBRID_I_EDGE_BORDER_PX,
) -> np.ndarray:
    """Tìm vùng phông chạm biên trái/phải/trên (không tính biên dưới) ở độ phân giải làm việc 1024."""
    wh, ww = tex.shape[:2]
    if wh == 0 or ww == 0:
        return np.zeros((wh, ww), dtype=bool)
    person_bin = (
        alpha_person_work > 0.5
        if alpha_person_work.dtype != np.bool_
        else alpha_person_work.astype(bool)
    )
    cand = (
        (tex < float(edge_tex_max))
        & (luma_ratio >= float(edge_luma_min))
        & (sat_wb < float(edge_sat_max))
        & (~person_bin)
    )
    if not bool(cand.any()):
        return np.zeros((wh, ww), dtype=bool)

    min_area = float(edge_min_area_ratio) * float(wh * ww)
    _n_cc, labels, stats, _ = cv2.connectedComponentsWithStats(
        cand.astype(np.uint8), connectivity=8
    )
    bp = max(1, min(int(border_px), wh, ww))
    edge_touch = np.zeros((wh, ww), dtype=bool)
    edge_touch[:bp, :] = True
    edge_touch[:, :bp] = True
    edge_touch[:, -bp:] = True
    touch_ids = set(np.unique(labels[edge_touch]).tolist()) - {0}
    if not touch_ids:
        return np.zeros((wh, ww), dtype=bool)

    out = np.zeros((wh, ww), dtype=bool)
    for cid in touch_ids:
        if float(stats[cid, cv2.CC_STAT_AREA]) >= min_area:
            out |= labels == cid
    return out


def _sample_edge_bg_neg_points(
    edge_bg_box: np.ndarray,
    bx0: int,
    by0: int,
    existing_neg_pts: Sequence[Sequence[float]],
    max_points: int = HYBRID_I_EDGE_MAX_NEG_POINTS,
) -> list[list[float]]:
    """Lấy tối đa `max_points` điểm âm ưu tiên sâu bên trong `edge_bg ∩ box`."""
    if max_points <= 0 or not bool(edge_bg_box.any()):
        return []
    sub_u8 = edge_bg_box.astype(np.uint8)
    padded = np.pad(sub_u8, 1, mode="constant", constant_values=0)
    dist = cv2.distanceTransform(padded, cv2.DIST_L2, 5)[1:-1, 1:-1]
    sh, sw = edge_bg_box.shape[:2]
    yy, xx = np.mgrid[0:sh, 0:sw]

    # Đếm các điểm âm hiện hữu đã rơi vào `edge_bg ∩ box`
    avail = np.where(edge_bg_box, dist + 1e-3, 0.0)
    for nx, ny in existing_neg_pts:
        lx = float(nx) - float(bx0)
        ly = float(ny) - float(by0)
        avail[(xx - lx) ** 2 + (yy - ly) ** 2 < 9.0] = 0.0

    picked: list[list[float]] = []
    min_sep_sq = max(9.0, (0.12 * float(max(sh, sw))) ** 2)
    while len(picked) < max_points:
        iy, ix = np.unravel_index(int(np.argmax(avail)), avail.shape)
        if float(avail[iy, ix]) <= 0.0:
            break
        picked.append([float(ix + bx0), float(iy + by0)])
        avail[(xx - ix) ** 2 + (yy - iy) ** 2 < min_sep_sq] = 0.0

    if len(picked) < max_points:
        avail_tight = np.where(edge_bg_box, dist + 1e-3, 0.0)
        for nx, ny in list(existing_neg_pts) + picked:
            lx = float(nx) - float(bx0)
            ly = float(ny) - float(by0)
            avail_tight[(xx - lx) ** 2 + (yy - ly) ** 2 < 9.0] = 0.0
        while len(picked) < max_points:
            iy, ix = np.unravel_index(int(np.argmax(avail_tight)), avail_tight.shape)
            if float(avail_tight[iy, ix]) <= 0.0:
                break
            picked.append([float(ix + bx0), float(iy + by0)])
            avail_tight[(xx - ix) ** 2 + (yy - iy) ** 2 < 9.0] = 0.0

    return picked


def _build_single_component_prompt(
    comp: np.ndarray,
    obj_idx: int,
    xx_grid: np.ndarray,
    yy_grid: np.ndarray,
    neg_global: np.ndarray,
    neg_interior: np.ndarray,
    box_pad_ratio: float = 0.02,
    max_pos_points: int = 3,
    pos_min_dist_ratio: float = 0.05,
    max_neg_points: int = 8,
    part_type: str | None = None,
) -> dict[str, Any]:
    """Sinh gợi ý (khung nới 2% + <=3 điểm dương distanceTransform + <=8 điểm âm) cho 1 mặt nạ con."""
    wh, ww = comp.shape[:2]
    ys, xs = np.nonzero(comp)
    area = len(ys)
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    bw = x1 - x0 + 1
    bh = y1 - y0 + 1

    pad_x = max(1, round(box_pad_ratio * float(bw)))
    pad_y = max(1, round(box_pad_ratio * float(bh)))
    bx0 = max(0, x0 - pad_x)
    by0 = max(0, y0 - pad_y)
    bx1 = min(ww - 1, x1 + pad_x)
    by1 = min(wh - 1, y1 + pad_y)

    padded_comp = np.pad(comp.astype(np.uint8), 1, mode="constant", constant_values=0)
    dist = cv2.distanceTransform(padded_comp, cv2.DIST_L2, 5)[1:-1, 1:-1]
    min_pos_dist = pos_min_dist_ratio * float(max(bw, bh))
    wide_sep = max(min_pos_dist, 0.22 * float(max(bw, bh)))

    pos_pts: list[list[float]] = []
    d_wide = np.where(comp, dist, 0.0)
    for _ in range(max_pos_points):
        iy, ix = np.unravel_index(int(np.argmax(d_wide)), d_wide.shape)
        if float(d_wide[iy, ix]) <= 0.0:
            break
        pos_pts.append([float(ix), float(iy)])
        d_wide[(xx_grid - ix) ** 2 + (yy_grid - iy) ** 2 < wide_sep**2] = 0.0

    if len(pos_pts) < max_pos_points:
        d_min = np.where(comp, dist, 0.0)
        for px_prev, py_prev in pos_pts:
            d_min[(xx_grid - px_prev) ** 2 + (yy_grid - py_prev) ** 2 < min_pos_dist**2] = 0.0
        while len(pos_pts) < max_pos_points:
            iy, ix = np.unravel_index(int(np.argmax(d_min)), d_min.shape)
            if float(d_min[iy, ix]) <= 0.0:
                break
            pos_pts.append([float(ix), float(iy)])
            d_min[(xx_grid - ix) ** 2 + (yy_grid - iy) ** 2 < min_pos_dist**2] = 0.0

    sub_neg = neg_interior[by0 : by1 + 1, bx0 : bx1 + 1]
    if int(sub_neg.sum()) < max_neg_points:
        sub_neg = neg_global[by0 : by1 + 1, bx0 : bx1 + 1]
    nys, nxs = np.nonzero(sub_neg)
    neg_pts: list[list[float]] = []
    if len(nys) > 0 and max_neg_points > 0:
        c_xs = (nxs + bx0).astype(np.float32)
        c_ys = (nys + by0).astype(np.float32)
        if len(c_xs) > 6000:
            stride = len(c_xs) // 6000 + 1
            c_xs = c_xs[::stride]
            c_ys = c_ys[::stride]

        box_h = float(max(1, by1 - by0 + 1))
        box_w = float(max(1, bx1 - bx0 + 1))
        bot_cut = float(by1) - max(2.0, 0.08 * box_h)
        bot_mask = c_ys >= bot_cut
        chosen_idx: list[int] = []

        if bool(bot_mask.any()):
            b_indices = np.nonzero(bot_mask)[0]
            first_b = int(b_indices[int(np.argmax(c_ys[b_indices]))])
            chosen_idx.append(first_b)
            min_sq_b = (c_xs[b_indices] - c_xs[first_b]) ** 2 + (
                c_ys[b_indices] - c_ys[first_b]
            ) ** 2
            max_bot_pts = min(4, max_neg_points)
            min_bot_sep_sq = max(9.0, (0.06 * box_w) ** 2)
            while len(chosen_idx) < max_bot_pts:
                best_local = int(np.argmax(min_sq_b))
                if float(min_sq_b[best_local]) < min_bot_sep_sq:
                    break
                gi = int(b_indices[best_local])
                chosen_idx.append(gi)
                min_sq_b = np.minimum(
                    min_sq_b,
                    (c_xs[b_indices] - c_xs[gi]) ** 2 + (c_ys[b_indices] - c_ys[gi]) ** 2,
                )
        else:
            chosen_idx.append(int(np.argmax(c_ys)))

        min_sq_all = np.min(
            np.stack(
                [(c_xs - c_xs[idx]) ** 2 + (c_ys - c_ys[idx]) ** 2 for idx in chosen_idx],
                axis=0,
            ),
            axis=0,
        )
        while len(chosen_idx) < max_neg_points:
            nxt = int(np.argmax(min_sq_all))
            if float(min_sq_all[nxt]) < 9.0:
                break
            chosen_idx.append(nxt)
            min_sq_all = np.minimum(
                min_sq_all, (c_xs - c_xs[nxt]) ** 2 + (c_ys - c_ys[nxt]) ** 2
            )

        neg_pts = [[float(c_xs[idx]), float(c_ys[idx])] for idx in chosen_idx]

    entry: dict[str, Any] = {
        "object_index": obj_idx,
        "component_area_px": area,
        "component_bbox_xyxy": [x0, y0, x1, y1],
        "bbox_xyxy": [bx0, by0, bx1, by1],
        "positive_points_xy": pos_pts,
        "negative_points_xy": neg_pts,
    }
    if part_type is not None:
        entry["part_type"] = part_type
    return entry


def build_sam_auto_prompts(
    alpha_prop_work: np.ndarray,
    alpha_person_work: np.ndarray,
    floor_or_bg_mask: np.ndarray,
    box_pad_ratio: float = 0.02,
    max_pos_points: int = 3,
    pos_min_dist_ratio: float = 0.05,
    max_neg_points: int = 8,
    min_component_area_px: int = 4,
) -> list[dict[str, Any]]:
    """Sinh gợi ý tự động M0-01F (1 thành phần liên thông E -> 1 đối tượng SAM, giữ nguyên bit-exact)."""
    wh, ww = alpha_prop_work.shape[:2]
    person_bin = alpha_person_work > 0.5
    prop_bin = (alpha_prop_work > 0.5) & (~person_bin)
    if not bool(prop_bin.any()):
        return []

    n_cc, cc_labels, cc_stats, _ = cv2.connectedComponentsWithStats(
        prop_bin.astype(np.uint8), connectivity=8
    )
    yy_grid, xx_grid = np.mgrid[0:wh, 0:ww]
    neg_global = floor_or_bg_mask.astype(bool) & (~person_bin) & (~prop_bin)
    neg_interior = cv2.erode(neg_global.astype(np.uint8), np.ones((5, 5), dtype=np.uint8)) > 0

    prompts: list[dict[str, Any]] = []
    obj_idx = 0
    for cc_id in range(1, n_cc):
        area = int(cc_stats[cc_id, cv2.CC_STAT_AREA])
        if area < min_component_area_px:
            continue
        comp = cc_labels == cc_id
        prompts.append(
            _build_single_component_prompt(
                comp=comp,
                obj_idx=obj_idx,
                xx_grid=xx_grid,
                yy_grid=yy_grid,
                neg_global=neg_global,
                neg_interior=neg_interior,
                box_pad_ratio=box_pad_ratio,
                max_pos_points=max_pos_points,
                pos_min_dist_ratio=pos_min_dist_ratio,
                max_neg_points=max_neg_points,
                part_type=None,
            )
        )
        obj_idx += 1

    return prompts


def split_prop_solid_and_thin_parts(
    comp: np.ndarray,
    solid_open_px: int = DEFAULT_SOLID_OPEN_PX,
    solid_min_area_px: int = HYBRID_SOLID_MIN_AREA_PX,
    solid_min_ratio: float = HYBRID_SOLID_MIN_RATIO,
    thin_min_area_px: int = HYBRID_THIN_MIN_AREA_PX,
    thin_min_ratio: float = HYBRID_THIN_MIN_RATIO,
) -> list[dict[str, Any]]:
    """Tách 1 thành phần đạo cụ E thành các cụm đặc (`solid`) và cụm mảnh (`thin`) đủ ngưỡng diện tích."""
    if solid_open_px < 1:
        raise ValueError(f"solid_open_px phải >= 1, nhận {solid_open_px}")
    comp_bool = comp.astype(bool)
    comp_area = int(comp_bool.sum())
    if comp_area == 0:
        return []

    k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (solid_open_px, solid_open_px))
    solid = cv2.morphologyEx(comp_bool.astype(np.uint8), cv2.MORPH_OPEN, k_open) > 0
    k_3 = np.ones((3, 3), dtype=np.uint8)
    thin = comp_bool & (~(cv2.dilate(solid.astype(np.uint8), k_3) > 0))

    min_solid = max(float(solid_min_area_px), float(solid_min_ratio) * float(comp_area))
    min_thin = max(float(thin_min_area_px), float(thin_min_ratio) * float(comp_area))

    parts: list[dict[str, Any]] = []
    n_s, s_labels, s_stats, _ = cv2.connectedComponentsWithStats(
        solid.astype(np.uint8), connectivity=8
    )
    for sid in range(1, n_s):
        s_area = int(s_stats[sid, cv2.CC_STAT_AREA])
        if float(s_area) < min_solid:
            continue
        sx = int(s_stats[sid, cv2.CC_STAT_LEFT])
        sy = int(s_stats[sid, cv2.CC_STAT_TOP])
        sw = int(s_stats[sid, cv2.CC_STAT_WIDTH])
        sh = int(s_stats[sid, cv2.CC_STAT_HEIGHT])
        parts.append(
            {
                "part_type": "solid",
                "mask": s_labels == sid,
                "area_px": s_area,
                "bbox_xyxy": [sx, sy, sx + sw - 1, sy + sh - 1],
            }
        )

    n_t, t_labels, t_stats, _ = cv2.connectedComponentsWithStats(
        thin.astype(np.uint8), connectivity=8
    )
    for tid in range(1, n_t):
        t_area = int(t_stats[tid, cv2.CC_STAT_AREA])
        if float(t_area) < min_thin:
            continue
        tx = int(t_stats[tid, cv2.CC_STAT_LEFT])
        ty = int(t_stats[tid, cv2.CC_STAT_TOP])
        tw = int(t_stats[tid, cv2.CC_STAT_WIDTH])
        th = int(t_stats[tid, cv2.CC_STAT_HEIGHT])
        parts.append(
            {
                "part_type": "thin",
                "mask": t_labels == tid,
                "area_px": t_area,
                "bbox_xyxy": [tx, ty, tx + tw - 1, ty + th - 1],
            }
        )

    return parts


def build_hybrid_sam_prompts(
    alpha_prop_work: np.ndarray,
    alpha_person_work: np.ndarray,
    floor_or_bg_mask: np.ndarray,
    solid_open_px: int = DEFAULT_SOLID_OPEN_PX,
    box_pad_ratio: float = 0.02,
    max_pos_points: int = 3,
    pos_min_dist_ratio: float = 0.05,
    max_neg_points: int = 8,
    min_component_area_px: int = 4,
    edge_bg_mask: np.ndarray | None = None,
    edge_max_neg_points: int = HYBRID_I_EDGE_MAX_NEG_POINTS,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Sinh gợi ý SAM tách riêng phần đặc/mảnh; điểm âm không bao giờ nằm trên bất kỳ thành phần đạo cụ E nào."""
    wh, ww = alpha_prop_work.shape[:2]
    person_bin = alpha_person_work > 0.5
    eb_bool = edge_bg_mask.astype(bool) if edge_bg_mask is not None else None
    all_props_e_bin = (alpha_prop_work > 0.5) & (~person_bin)
    if eb_bool is not None:
        all_props_e_bin = all_props_e_bin & (~eb_bool)
    if not bool(all_props_e_bin.any()):
        return [], {
            "num_solid_objects": 0,
            "num_thin_objects": 0,
            "solid_open_px": solid_open_px,
        }

    n_cc, cc_labels, cc_stats, _ = cv2.connectedComponentsWithStats(
        all_props_e_bin.astype(np.uint8), connectivity=8
    )
    yy_grid, xx_grid = np.mgrid[0:wh, 0:ww]
    # Điểm âm bị cấm tuyệt đối trên toàn bộ hợp các thành phần đạo cụ E (tránh đè lên vật kề bên)
    neg_pool = floor_or_bg_mask.astype(bool) if eb_bool is None else (floor_or_bg_mask.astype(bool) | eb_bool)
    neg_global = neg_pool & (~person_bin) & (~all_props_e_bin)
    neg_interior = cv2.erode(neg_global.astype(np.uint8), np.ones((5, 5), dtype=np.uint8)) > 0

    prompts: list[dict[str, Any]] = []
    num_solid = 0
    num_thin = 0
    obj_idx = 0

    for cc_id in range(1, n_cc):
        c_area = int(cc_stats[cc_id, cv2.CC_STAT_AREA])
        if c_area < min_component_area_px:
            continue
        comp = cc_labels == cc_id
        parts = split_prop_solid_and_thin_parts(comp, solid_open_px=solid_open_px)
        if not parts and c_area >= HYBRID_THIN_MIN_AREA_PX:
            parts = [
                {
                    "part_type": "thin",
                    "mask": comp,
                    "area_px": c_area,
                    "bbox_xyxy": [
                        int(cc_stats[cc_id, cv2.CC_STAT_LEFT]),
                        int(cc_stats[cc_id, cv2.CC_STAT_TOP]),
                        int(cc_stats[cc_id, cv2.CC_STAT_LEFT] + cc_stats[cc_id, cv2.CC_STAT_WIDTH] - 1),
                        int(cc_stats[cc_id, cv2.CC_STAT_TOP] + cc_stats[cc_id, cv2.CC_STAT_HEIGHT] - 1),
                    ],
                }
            ]
        for part in parts:
            ptype = str(part["part_type"])
            if ptype == "solid":
                num_solid += 1
            else:
                num_thin += 1
            entry = _build_single_component_prompt(
                comp=part["mask"],
                obj_idx=obj_idx,
                xx_grid=xx_grid,
                yy_grid=yy_grid,
                neg_global=neg_global,
                neg_interior=neg_interior,
                box_pad_ratio=box_pad_ratio,
                max_pos_points=max_pos_points,
                pos_min_dist_ratio=pos_min_dist_ratio,
                max_neg_points=max_neg_points,
                part_type=ptype,
            )
            if eb_bool is not None:
                bx0, by0, bx1, by1 = entry["bbox_xyxy"]
                fbg_bool = floor_or_bg_mask.astype(bool)
                eb_box_all = (
                    eb_bool[by0 : by1 + 1, bx0 : bx1 + 1]
                    & (~person_bin[by0 : by1 + 1, bx0 : bx1 + 1])
                    & (~all_props_e_bin[by0 : by1 + 1, bx0 : bx1 + 1])
                )
                eb_box_new = eb_box_all & (~fbg_bool[by0 : by1 + 1, bx0 : bx1 + 1])
                existing_in_eb = sum(
                    1
                    for nx, ny in entry["negative_points_xy"]
                    if (
                        bx0 <= round(nx) <= bx1
                        and by0 <= round(ny) <= by1
                        and bool(eb_bool[round(ny), round(nx)])
                    )
                )
                if bool(eb_box_new.any()):
                    eb_neg = _sample_edge_bg_neg_points(
                        edge_bg_box=eb_box_new,
                        bx0=bx0,
                        by0=by0,
                        existing_neg_pts=entry["negative_points_xy"],
                        max_points=edge_max_neg_points,
                    )
                elif existing_in_eb < edge_max_neg_points and bool(eb_box_all.any()):
                    eb_neg = _sample_edge_bg_neg_points(
                        edge_bg_box=eb_box_all,
                        bx0=bx0,
                        by0=by0,
                        existing_neg_pts=entry["negative_points_xy"],
                        max_points=edge_max_neg_points - existing_in_eb,
                    )
                else:
                    eb_neg = []
                entry["edge_bg_negative_points_xy"] = eb_neg
                if eb_neg:
                    entry["negative_points_xy"] = list(entry["negative_points_xy"]) + eb_neg
            prompts.append(entry)
            obj_idx += 1

    return prompts, {
        "num_solid_objects": num_solid,
        "num_thin_objects": num_thin,
        "solid_open_px": solid_open_px,
    }


def compute_floor_contact_band_mask(
    wh: int,
    ww: int,
    solid_bboxes_xyxy: Sequence[Sequence[int]],
    global_prop_y_max: int | None,
    floor_band_px: int = HYBRID_FLOOR_BAND_PX,
    horiz_pad_px: int = 2 * HYBRID_SAM_DILATE_PX,
) -> np.ndarray:
    """Tính mặt nạ dải chân chạm sàn 45 px cuối của các đối tượng đặc chạm đáy ảnh/sàn."""
    band = np.zeros((wh, ww), dtype=bool)
    if global_prop_y_max is None or not solid_bboxes_xyxy:
        return band
    for sx0, _sy0, sx1, sy1 in solid_bboxes_xyxy:
        if int(sy1) >= wh - 4 or int(sy1) >= int(global_prop_y_max) - 20:
            by_end = min(wh - 1, max(int(sy1), int(global_prop_y_max)))
            by_start = max(0, by_end - floor_band_px)
            cx0 = max(0, int(sx0) - horiz_pad_px)
            cx1 = min(ww - 1, int(sx1) + horiz_pad_px)
            band[by_start : by_end + 1, cx0 : cx1 + 1] = True
    return band


def compose_hybrid_prop_binary_work(
    sam_union_bin: np.ndarray,
    prop_e_bin: np.ndarray,
    person_bin: np.ndarray,
    tex: np.ndarray,
    sat_wb: np.ndarray,
    luma_ratio: np.ndarray,
    solid_bboxes_xyxy: Sequence[Sequence[int]],
    global_prop_y_max: int | None,
    detail_tex_min: float = HYBRID_DETAIL_TEX_MIN,
    detail_sat_min: float = HYBRID_DETAIL_SAT_MIN,
    sam_dilate_px: int = HYBRID_SAM_DILATE_PX,
    floor_band_px: int = HYBRID_FLOOR_BAND_PX,
    flat_bg_luma_min: float = HYBRID_FLAT_BG_LUMA_MIN,
    flat_bg_sat_max: float = HYBRID_FLAT_BG_SAT_MAX,
    flat_bg_tex_max: float = HYBRID_FLAT_BG_TEX_MAX,
    speck_min_area_px: int = HYBRID_SPECK_MIN_AREA_PX,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Ghép nhị phân G_bin = (S ∪ D) & ~P + open-close 3x3 bỏ hạt < 16 px (không lấp lỗ)."""
    wh, ww = sam_union_bin.shape[:2]
    s_mask = sam_union_bin.astype(bool)
    e_mask = prop_e_bin.astype(bool) & (~person_bin.astype(bool))

    floor_band = compute_floor_contact_band_mask(
        wh=wh,
        ww=ww,
        solid_bboxes_xyxy=solid_bboxes_xyxy,
        global_prop_y_max=global_prop_y_max,
        floor_band_px=floor_band_px,
    )

    if bool(s_mask.any()) and sam_dilate_px > 0:
        k_dil = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (2 * sam_dilate_px + 1, 2 * sam_dilate_px + 1)
        )
        s_dilated = cv2.dilate(s_mask.astype(np.uint8), k_dil) > 0
    else:
        s_dilated = s_mask.copy()

    d_cand = e_mask & ((tex >= detail_tex_min) | (sat_wb >= detail_sat_min)) & (~floor_band)
    if bool(d_cand.any()) and bool(s_mask.any()):
        _, d_labels, _, _ = cv2.connectedComponentsWithStats(
            d_cand.astype(np.uint8), connectivity=8
        )
        touching_labels = set(np.unique(d_labels[d_cand & s_mask]).tolist()) - {0}
        touching_s = (
            np.isin(d_labels, list(touching_labels))
            if touching_labels
            else np.zeros((wh, ww), dtype=bool)
        )
        d_mask = d_cand & (s_dilated | touching_s)
    else:
        d_mask = np.zeros((wh, ww), dtype=bool)

    p_mask = (luma_ratio >= flat_bg_luma_min) & (sat_wb < flat_bg_sat_max) & (tex < flat_bg_tex_max)
    union_sd = s_mask | d_mask
    removed_p_px = int((union_sd & p_mask).sum())
    added_d_px = int((d_mask & (~s_mask) & (~p_mask)).sum())

    g_raw = union_sd & (~p_mask)
    k_3 = np.ones((3, 3), dtype=np.uint8)
    g_oc_u8 = cv2.morphologyEx(
        cv2.morphologyEx(g_raw.astype(np.uint8) * 255, cv2.MORPH_OPEN, k_3),
        cv2.MORPH_CLOSE,
        k_3,
    )
    g_oc = g_oc_u8 > 0

    if speck_min_area_px > 1 and bool(g_oc.any()):
        n_g, g_labels, g_stats, _ = cv2.connectedComponentsWithStats(
            g_oc.astype(np.uint8), connectivity=8
        )
        g_clean = np.zeros((wh, ww), dtype=bool)
        for gid in range(1, n_g):
            if int(g_stats[gid, cv2.CC_STAT_AREA]) >= speck_min_area_px:
                g_clean |= g_labels == gid
    else:
        g_clean = g_oc

    meta: dict[str, Any] = {
        "added_detail_px": added_d_px,
        "removed_flat_bg_px": removed_p_px,
        "floor_band_mask": floor_band,
        "flat_bg_mask": p_mask,
        "params": {
            "detail_tex_min": detail_tex_min,
            "detail_sat_min": detail_sat_min,
            "sam_dilate_px": sam_dilate_px,
            "floor_band_px": floor_band_px,
            "flat_bg_luma_min": flat_bg_luma_min,
            "flat_bg_sat_max": flat_bg_sat_max,
            "flat_bg_tex_max": flat_bg_tex_max,
            "speck_min_area_px": speck_min_area_px,
        },
    }
    return g_clean, meta


def evaluate_solid_floor_contact(
    solid_bboxes_xyxy: Sequence[Sequence[int]],
    floor_or_bg_mask: np.ndarray,
    person_bin: np.ndarray,
    bottom_cut_margin_px: int = HYBRID_H_BOTTOM_CUT_MARGIN_PX,
    probe_height_px: int = HYBRID_H_FLOOR_PROBE_HEIGHT_PX,
    min_ratio: float = HYBRID_H_FLOOR_CONTACT_MIN_RATIO,
    min_y_ratio: float = HYBRID_H_FLOOR_MIN_Y_RATIO,
    floor_band_px: int = HYBRID_H_FLOOR_BAND_PX,
    below_pad_px: int = HYBRID_H_FLOOR_BAND_BELOW_PAD_PX,
    horiz_pad_px: int = 2 * HYBRID_SAM_DILATE_PX,
) -> tuple[np.ndarray, np.ndarray, list[dict[str, Any]]]:
    """Xác định đối tượng đặc thật sự chạm sàn (L1) và tạo mặt nạ dải chân 45 px + bbox chạm sàn."""
    wh, ww = floor_or_bg_mask.shape[:2]
    fbg_bool = floor_or_bg_mask.astype(bool)
    p_bool = person_bin.astype(bool)
    band = np.zeros((wh, ww), dtype=bool)
    fc_bbox_mask = np.zeros((wh, ww), dtype=bool)
    reports: list[dict[str, Any]] = []
    min_y_px = round(float(min_y_ratio) * float(wh))

    for box in solid_bboxes_xyxy:
        sx0, sy0, sx1, sy1 = int(box[0]), int(box[1]), int(box[2]), int(box[3])
        not_bottom_cut = sy1 < (wh - bottom_cut_margin_px)
        in_floor_zone = sy1 >= min_y_px

        py0 = min(wh, sy1 + 1)
        py1 = min(wh, sy1 + 1 + probe_height_px)
        px0 = max(0, sx0)
        px1 = min(ww, sx1 + 1)
        if py1 > py0 and px1 > px0:
            sub_non_p = ~p_bool[py0:py1, px0:px1]
            denom = int(sub_non_p.sum())
            num = int((fbg_bool[py0:py1, px0:px1] & sub_non_p).sum())
            ratio = float(num) / float(denom) if denom > 0 else 0.0
        else:
            denom = 0
            num = 0
            ratio = 0.0

        floor_contact = bool(not_bottom_cut and in_floor_zone and (ratio >= min_ratio))
        if floor_contact:
            fc_bbox_mask[max(0, sy0) : min(wh, sy1 + 1), max(0, sx0) : min(ww, sx1 + 1)] = True
            by_start = max(0, sy1 - floor_band_px)
            by_end = min(wh - 1, sy1 + below_pad_px)
            cx0 = max(0, sx0 - horiz_pad_px)
            cx1 = min(ww - 1, sx1 + horiz_pad_px)
            band[by_start : by_end + 1, cx0 : cx1 + 1] = True

        reports.append(
            {
                "bbox_xyxy": [sx0, sy0, sx1, sy1],
                "sy1_over_wh": round(float(sy1) / float(max(wh, 1)), 4),
                "not_bottom_cut": not_bottom_cut,
                "in_floor_zone": in_floor_zone,
                "floor_probe_non_person_px": denom,
                "floor_probe_bg_px": num,
                "floor_probe_ratio": round(ratio, 4),
                "floor_contact": floor_contact,
            }
        )

    return band, fc_bbox_mask, reports


def filter_sam_objects_hybrid_h(
    prompts: Sequence[dict[str, Any]],
    chosen_logits: Sequence[np.ndarray],
    obj_reports: Sequence[dict[str, Any]],
    wh: int,
    ww: int,
    solid_fallback_pad_px: int = HYBRID_H_SOLID_FALLBACK_PAD,
) -> tuple[list[np.ndarray], list[dict[str, Any]], list[str], int]:
    """Lọc kết quả SAM cho hybrid_h (L2): bỏ thin fallback ngoài [0.5, 1.5]x; cắt solid fallback trong bbox nới 8 px."""
    kept_masks: list[np.ndarray] = []
    updated_reports: list[dict[str, Any]] = []
    warnings_out: list[str] = []
    num_dropped_thin = 0

    for idx, p in enumerate(prompts):
        lg = chosen_logits[idx]
        rep_in = obj_reports[idx] if idx < len(obj_reports) else {}
        rep_out = dict(rep_in)
        sat_ok = bool(rep_out.get("area_constraint_satisfied", True))
        ptype = p.get("part_type")
        m_bin = lg.astype(np.float32) > 0.0

        if ptype == "thin" and not sat_ok:
            rep_out["dropped_thin_fallback"] = True
            rep_out["solid_fallback_clipped"] = False
            msg = (
                f"Bỏ mặt nạ SAM fallback của phần mảnh obj#{p['object_index']} "
                f"(area_ratio={rep_out.get('area_ratio')}× nằm ngoài [0.5, 1.5]×)."
            )
            rep_out["warning"] = (
                f"{rep_out['warning']} | {msg}" if rep_out.get("warning") else msg
            )
            warnings_out.append(str(rep_out["warning"]))
            num_dropped_thin += 1
        elif ptype != "thin" and not sat_ok:
            bx0, by0, bx1, by1 = p.get("component_bbox_xyxy") or p["bbox_xyxy"]
            clip_box = np.zeros((wh, ww), dtype=bool)
            cy0 = max(0, int(by0) - solid_fallback_pad_px)
            cy1 = min(wh, int(by1) + solid_fallback_pad_px + 1)
            cx0 = max(0, int(bx0) - solid_fallback_pad_px)
            cx1 = min(ww, int(bx1) + solid_fallback_pad_px + 1)
            clip_box[cy0:cy1, cx0:cx1] = True
            m_clipped = m_bin & clip_box
            rep_out["dropped_thin_fallback"] = False
            rep_out["solid_fallback_clipped"] = True
            rep_out["clipped_area_px"] = int(m_clipped.sum())
            msg = (
                f"Cắt mặt nạ SAM fallback của phần đặc obj#{p['object_index']} "
                f"trong bbox nới {solid_fallback_pad_px} px ({int(m_bin.sum())} -> {int(m_clipped.sum())} px)."
            )
            rep_out["warning"] = (
                f"{rep_out['warning']} | {msg}" if rep_out.get("warning") else msg
            )
            warnings_out.append(str(rep_out["warning"]))
            kept_masks.append(m_clipped)
        else:
            rep_out["dropped_thin_fallback"] = False
            rep_out["solid_fallback_clipped"] = False
            if rep_out.get("warning"):
                warnings_out.append(str(rep_out["warning"]))
            kept_masks.append(m_bin)

        updated_reports.append(rep_out)

    return kept_masks, updated_reports, warnings_out, num_dropped_thin


def compute_outside_connected_bg_mask(bg_mask: np.ndarray, fg_bin: np.ndarray) -> np.ndarray:
    """Tìm các thành phần liên thông 8 của `bg_mask` nối với hạt giống ngoài `bg_mask & ~dilate(fg_bin, 3x3)`."""
    bg_b = bg_mask.astype(bool)
    if not bool(bg_b.any()):
        return np.zeros_like(bg_b, dtype=bool)
    k_3 = np.ones((3, 3), dtype=np.uint8)
    fg_dil = cv2.dilate(fg_bin.astype(np.uint8), k_3) > 0
    outside_seed = bg_b & (~fg_dil)
    if not bool(outside_seed.any()):
        return np.zeros_like(bg_b, dtype=bool)
    _, labels, _, _ = cv2.connectedComponentsWithStats(bg_b.astype(np.uint8), connectivity=8)
    ext_ids = set(np.unique(labels[outside_seed]).tolist()) - {0}
    if not ext_ids:
        return np.zeros_like(bg_b, dtype=bool)
    return np.isin(labels, list(ext_ids))


def compose_hybrid_h_prop_binary_work(
    sam_union_bin: np.ndarray,
    prop_e_bin: np.ndarray,
    person_bin: np.ndarray,
    is_bg: np.ndarray,
    is_shadow: np.ndarray,
    flat_floor: np.ndarray,
    tex: np.ndarray,
    sat_wb: np.ndarray,
    luma_ratio: np.ndarray,
    solid_bboxes_xyxy: Sequence[Sequence[int]],
    sam_object_masks: Sequence[np.ndarray] | None = None,
    detail_tex_min: float = HYBRID_DETAIL_TEX_MIN,
    detail_sat_min: float = HYBRID_DETAIL_SAT_MIN,
    sam_dilate_px: int = HYBRID_SAM_DILATE_PX,
    floor_band_px: int = HYBRID_H_FLOOR_BAND_PX,
    flat_bg_luma_min: float = HYBRID_FLAT_BG_LUMA_MIN,
    flat_bg_sat_max: float = HYBRID_FLAT_BG_SAT_MAX,
    flat_bg_tex_max: float = HYBRID_FLAT_BG_TEX_MAX,
    outside_bg_max_ratio: float = HYBRID_H_OUTSIDE_BG_MAX_RATIO,
    hole_max_px: int = HYBRID_H_HOLE_MAX_PX,
    hole_max_bg_ratio: float = HYBRID_H_HOLE_MAX_BG_RATIO,
    speck_min_area_px: int = HYBRID_H_SPECK_MIN_AREA_PX,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Ghép mặt nạ lai hoàn thiện M0-01H (dải chân L1, D_h cánh hoa mịn L4, phông thông ra ngoài L3, lấp lỗ hoa)."""
    wh, ww = sam_union_bin.shape[:2]
    s_mask = sam_union_bin.astype(bool)
    p_bool = person_bin.astype(bool)
    bg_bool = is_bg.astype(bool)
    sh_bool = is_shadow.astype(bool)
    ff_bool = flat_floor.astype(bool)
    floor_or_bg = bg_bool | sh_bool | ff_bool

    floor_band, fc_bbox_mask, fc_reports = evaluate_solid_floor_contact(
        solid_bboxes_xyxy=solid_bboxes_xyxy,
        floor_or_bg_mask=floor_or_bg,
        person_bin=p_bool,
        floor_band_px=floor_band_px,
    )

    if bool(s_mask.any()) and sam_dilate_px > 0:
        k_dil = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (2 * sam_dilate_px + 1, 2 * sam_dilate_px + 1)
        )
        s_dilated = cv2.dilate(s_mask.astype(np.uint8), k_dil) > 0
    else:
        s_dilated = s_mask.copy()

    # Bước 4 (L4): D_h nhận cả cánh hoa mịn không phải bóng (trừ is_bg/flat_floor do MORPH_CLOSE 9x9 của E bắc cầu)
    e_real = prop_e_bin.astype(bool) & (~p_bool) & (~bg_bool) & (~ff_bool)
    cond_a = (tex >= detail_tex_min) | (sat_wb >= detail_sat_min) | (~sh_bool)
    d_cand = e_real & cond_a & (~floor_band)
    if bool(d_cand.any()) and bool(s_mask.any()):
        _, d_labels, _, _ = cv2.connectedComponentsWithStats(
            d_cand.astype(np.uint8), connectivity=8
        )
        touching_ids = set(np.unique(d_labels[d_cand & s_mask]).tolist()) - {0}
        touching_s = (
            np.isin(d_labels, list(touching_ids))
            if touching_ids
            else np.zeros((wh, ww), dtype=bool)
        )
        d_h = d_cand & (s_dilated | touching_s)
    else:
        d_h = np.zeros((wh, ww), dtype=bool)

    # Bước 5 (L3): G0 = (S U D_h) & ~P, sau đó bỏ phông thông ra ngoài có chốt an toàn 15%
    p_mask = (
        (luma_ratio >= flat_bg_luma_min) & (sat_wb < flat_bg_sat_max) & (tex < flat_bg_tex_max)
    )
    union_sd = s_mask | d_h
    removed_p_px = int((union_sd & p_mask).sum())
    added_d_px = int((d_h & (~s_mask) & (~p_mask)).sum())
    g0 = union_sd & (~p_mask)

    bg_all = bg_bool | p_mask
    outside_bg = compute_outside_connected_bg_mask(bg_all, g0)
    cand_drop = g0 & outside_bg
    dropped_outside_bg = np.zeros((wh, ww), dtype=bool)
    safety_warnings: list[str] = []
    k_3 = np.ones((3, 3), dtype=np.uint8)

    if sam_object_masks is not None and len(sam_object_masks) > 0:
        ref_sam_masks = [m.astype(bool) for m in sam_object_masks if bool(m.any())]
    elif bool(s_mask.any()):
        n_s_cc, s_cc_lbl, _, _ = cv2.connectedComponentsWithStats(
            s_mask.astype(np.uint8), connectivity=8
        )
        ref_sam_masks = [s_cc_lbl == sid for sid in range(1, n_s_cc)]
    else:
        ref_sam_masks = []

    if bool(cand_drop.any()):
        n_cd, cd_labels, cd_stats, _ = cv2.connectedComponentsWithStats(
            cand_drop.astype(np.uint8), connectivity=8
        )
        for cid in range(1, n_cd):
            c_area = int(cd_stats[cid, cv2.CC_STAT_AREA])
            c_m = cd_labels == cid
            c_dil = cv2.dilate(c_m.astype(np.uint8), k_3) > 0
            touching_sam = [sm for sm in ref_sam_masks if bool((sm & c_dil).any())]
            sam_ref_area = (
                int(np.logical_or.reduce(touching_sam).sum())
                if touching_sam
                else int(s_mask.sum())
            )
            if sam_ref_area > 0 and float(c_area) > outside_bg_max_ratio * float(sam_ref_area):
                safety_warnings.append(
                    f"Chốt an toàn 15% giữ lại thành phần phông thông ngoài #{cid} "
                    f"({c_area} px > {outside_bg_max_ratio:.2f} × {sam_ref_area} px)."
                )
            else:
                dropped_outside_bg |= c_m

    removed_outside_bg_px = int(dropped_outside_bg.sum())
    g1 = g0 & (~dropped_outside_bg)

    # Bước 6: Lấp lỗ kín nhỏ trong hoa (< 400 px, is_bg <= 0.10, ~P, ngoài bbox vật đặc chạm sàn)
    padded = np.zeros((wh + 2, ww + 2), dtype=np.uint8)
    padded[1:-1, 1:-1] = g1.astype(np.uint8)
    inv = (padded == 0).astype(np.uint8)
    n_inv, inv_labels, inv_stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    ext_label = int(inv_labels[0, 0])
    inner_inv = inv_labels[1:-1, 1:-1]

    g2 = g1.copy()
    filled_holes_count = 0
    filled_holes_px = 0
    for hid in range(1, n_inv):
        if hid == ext_label:
            continue
        h_area = int(inv_stats[hid, cv2.CC_STAT_AREA])
        if h_area <= 0 or h_area >= hole_max_px:
            continue
        h_mask = inner_inv == hid
        bg_ratio = float((h_mask & bg_bool).sum()) / float(h_area)
        if (
            bg_ratio <= hole_max_bg_ratio
            and not bool((h_mask & p_mask).any())
            and not bool((h_mask & fc_bbox_mask).any())
        ):
            g2 |= h_mask
            filled_holes_count += 1
            filled_holes_px += h_area

    g_open = cv2.morphologyEx(g2.astype(np.uint8) * 255, cv2.MORPH_OPEN, k_3) > 0
    g_close = cv2.morphologyEx(g_open.astype(np.uint8) * 255, cv2.MORPH_CLOSE, k_3) > 0
    # Không để MORPH_CLOSE tô tràn ngược sang các điểm BG (is_bg | P) vốn đã bị loại ở bước 5
    g_oc = (g_close & (~bg_all)) | (g_close & g2)

    if speck_min_area_px > 1 and bool(g_oc.any()):
        n_g, g_labels, g_stats, _ = cv2.connectedComponentsWithStats(
            g_oc.astype(np.uint8), connectivity=8
        )
        g_clean = np.zeros((wh, ww), dtype=bool)
        for gid in range(1, n_g):
            if int(g_stats[gid, cv2.CC_STAT_AREA]) >= speck_min_area_px:
                g_clean |= g_labels == gid
    else:
        g_clean = g_oc

    meta: dict[str, Any] = {
        "added_detail_px": added_d_px,
        "removed_flat_bg_px": removed_p_px,
        "removed_outside_bg_px": removed_outside_bg_px,
        "outside_bg_candidate_px": int(cand_drop.sum()),
        "outside_bg_safety_warnings": safety_warnings,
        "filled_flower_holes_count": filled_holes_count,
        "filled_flower_holes_px": filled_holes_px,
        "floor_contact_reports": fc_reports,
        "has_floor_contact": any(bool(r["floor_contact"]) for r in fc_reports),
        "floor_band_mask": floor_band,
        "floor_contact_bbox_mask": fc_bbox_mask,
        "flat_bg_mask": p_mask,
        "params": {
            "detail_tex_min": detail_tex_min,
            "detail_sat_min": detail_sat_min,
            "sam_dilate_px": sam_dilate_px,
            "floor_band_px": floor_band_px,
            "floor_min_y_ratio": HYBRID_H_FLOOR_MIN_Y_RATIO,
            "floor_contact_min_ratio": HYBRID_H_FLOOR_CONTACT_MIN_RATIO,
            "solid_fallback_pad_px": HYBRID_H_SOLID_FALLBACK_PAD,
            "flat_bg_luma_min": flat_bg_luma_min,
            "flat_bg_sat_max": flat_bg_sat_max,
            "flat_bg_tex_max": flat_bg_tex_max,
            "outside_bg_max_ratio": outside_bg_max_ratio,
            "hole_max_px": hole_max_px,
            "hole_max_bg_ratio": hole_max_bg_ratio,
            "speck_min_area_px": speck_min_area_px,
        },
    }
    return g_clean, meta


def compose_hybrid_i_prop_binary_work(
    sam_union_bin: np.ndarray,
    prop_e_bin: np.ndarray,
    person_bin: np.ndarray,
    is_bg: np.ndarray,
    is_shadow: np.ndarray,
    flat_floor: np.ndarray,
    edge_bg: np.ndarray,
    tex: np.ndarray,
    sat_wb: np.ndarray,
    luma_ratio: np.ndarray,
    solid_bboxes_xyxy: Sequence[Sequence[int]],
    sam_object_masks: Sequence[np.ndarray] | None = None,
    detail_tex_min: float = HYBRID_DETAIL_TEX_MIN,
    detail_sat_min: float = HYBRID_DETAIL_SAT_MIN,
    sam_dilate_px: int = HYBRID_SAM_DILATE_PX,
    floor_band_px: int = HYBRID_H_FLOOR_BAND_PX,
    flat_bg_luma_min: float = HYBRID_FLAT_BG_LUMA_MIN,
    flat_bg_sat_max: float = HYBRID_FLAT_BG_SAT_MAX,
    flat_bg_tex_max: float = HYBRID_FLAT_BG_TEX_MAX,
    outside_bg_max_ratio: float = HYBRID_H_OUTSIDE_BG_MAX_RATIO,
    edge_max_obj_ratio: float = HYBRID_I_EDGE_MAX_OBJ_RATIO,
    floor_luma_min: float = HYBRID_I_FLOOR_LUMA_MIN,
    floor_sat_max: float = HYBRID_I_FLOOR_SAT_MAX,
    floor_shadow_max_ratio: float = HYBRID_I_FLOOR_SHADOW_MAX_RATIO,
    hole_max_px: int = HYBRID_H_HOLE_MAX_PX,
    hole_max_bg_ratio: float = HYBRID_H_HOLE_MAX_BG_RATIO,
    speck_min_area_px: int = HYBRID_H_SPECK_MIN_AREA_PX,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Ghép mặt nạ lai M0-01I: giữ H + chặn phông chạm biên `edge_bg` (I1) + lọc bóng/sàn dưới đôn chạm sàn (I2)."""
    wh, ww = sam_union_bin.shape[:2]
    s_mask = sam_union_bin.astype(bool)
    p_bool = person_bin.astype(bool)
    bg_bool = is_bg.astype(bool)
    sh_bool = is_shadow.astype(bool)
    ff_bool = flat_floor.astype(bool)
    eb_bool = edge_bg.astype(bool) & (~p_bool)
    floor_or_bg = bg_bool | sh_bool | ff_bool

    floor_band, fc_bbox_mask, fc_reports = evaluate_solid_floor_contact(
        solid_bboxes_xyxy=solid_bboxes_xyxy,
        floor_or_bg_mask=floor_or_bg,
        person_bin=p_bool,
        floor_band_px=floor_band_px,
    )

    if bool(s_mask.any()) and sam_dilate_px > 0:
        k_dil = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (2 * sam_dilate_px + 1, 2 * sam_dilate_px + 1)
        )
        s_dilated = cv2.dilate(s_mask.astype(np.uint8), k_dil) > 0
    else:
        s_dilated = s_mask.copy()

    # Bước 4 (L4 + I1): D_h không nhận pixel nằm trong edge_bg
    prop_e_raw = prop_e_bin.astype(bool) & (~p_bool)
    edge_bg_in_e_px = int((prop_e_raw & eb_bool).sum())
    e_real = prop_e_raw & (~bg_bool) & (~ff_bool) & (~eb_bool)
    cond_a = (tex >= detail_tex_min) | (sat_wb >= detail_sat_min) | (~sh_bool)
    d_cand = e_real & cond_a & (~floor_band)
    if bool(d_cand.any()) and bool(s_mask.any()):
        _, d_labels, _, _ = cv2.connectedComponentsWithStats(
            d_cand.astype(np.uint8), connectivity=8
        )
        touching_ids = set(np.unique(d_labels[d_cand & s_mask]).tolist()) - {0}
        touching_s = (
            np.isin(d_labels, list(touching_ids))
            if touching_ids
            else np.zeros((wh, ww), dtype=bool)
        )
        d_h = d_cand & (s_dilated | touching_s)
    else:
        d_h = np.zeros((wh, ww), dtype=bool)

    p_mask = (
        (luma_ratio >= flat_bg_luma_min) & (sat_wb < flat_bg_sat_max) & (tex < flat_bg_tex_max)
    )
    union_sd = s_mask | d_h
    removed_p_px = int((union_sd & p_mask).sum())
    added_d_px = int((d_h & (~s_mask) & (~p_mask)).sum())
    g0 = union_sd & (~p_mask)

    k_3 = np.ones((3, 3), dtype=np.uint8)
    if sam_object_masks is not None and len(sam_object_masks) > 0:
        ref_sam_masks = [m.astype(bool) for m in sam_object_masks if bool(m.any())]
    elif bool(s_mask.any()):
        n_s_cc, s_cc_lbl, _, _ = cv2.connectedComponentsWithStats(
            s_mask.astype(np.uint8), connectivity=8
        )
        ref_sam_masks = [s_cc_lbl == sid for sid in range(1, n_s_cc)]
    else:
        ref_sam_masks = []

    # Chốt an toàn edge_bg 30% theo từng đối tượng SAM sau cùng
    protected_edge_bg = np.zeros((wh, ww), dtype=bool)
    edge_bg_safety_warnings: list[str] = []
    for sm_idx, sm in enumerate(ref_sam_masks):
        sm_area = int(sm.sum())
        if sm_area <= 0:
            continue
        ov = sm & eb_bool
        ov_area = int(ov.sum())
        if ov_area > 0 and float(ov_area) > float(edge_max_obj_ratio) * float(sm_area):
            protected_edge_bg |= ov
            edge_bg_safety_warnings.append(
                f"Chốt an toàn edge_bg {edge_max_obj_ratio:.0%} giữ lại {ov_area}/{sm_area} px "
                f"({ov_area / sm_area * 100.0:.1f}%) trên đối tượng SAM #{sm_idx}."
            )
    eff_edge_bg = eb_bool & (~protected_edge_bg)

    # Bước 5a (L3 + I1): BG = is_bg | P | flat_floor | edge_bg (trừ phần edge_bg được chốt 30% bảo vệ)
    bg_all = bg_bool | p_mask | ff_bool | eff_edge_bg
    outside_bg = compute_outside_connected_bg_mask(bg_all, g0)
    cand_drop = g0 & outside_bg
    dropped_outside_bg = np.zeros((wh, ww), dtype=bool)
    safety_warnings: list[str] = list(edge_bg_safety_warnings)

    if bool(cand_drop.any()):
        n_cd, cd_labels, _, _ = cv2.connectedComponentsWithStats(
            cand_drop.astype(np.uint8), connectivity=8
        )
        for cid in range(1, n_cd):
            c_m = cd_labels == cid
            c_eb = c_m & eff_edge_bg
            c_non_eb = c_m & (~eff_edge_bg)
            # Phần edge_bg đã qua kiểm chốt an toàn 30% theo đối tượng SAM
            if bool(c_eb.any()):
                dropped_outside_bg |= c_eb
            non_eb_area = int(c_non_eb.sum())
            if non_eb_area > 0:
                c_dil = cv2.dilate(c_non_eb.astype(np.uint8), k_3) > 0
                touching_sam = [sm for sm in ref_sam_masks if bool((sm & c_dil).any())]
                sam_ref_area = (
                    int(np.logical_or.reduce(touching_sam).sum())
                    if touching_sam
                    else int(s_mask.sum())
                )
                if sam_ref_area > 0 and float(non_eb_area) > outside_bg_max_ratio * float(
                    sam_ref_area
                ):
                    safety_warnings.append(
                        f"Chốt an toàn 15% giữ lại thành phần phông thông ngoài #{cid} "
                        f"({non_eb_area} px > {outside_bg_max_ratio:.2f} × {sam_ref_area} px)."
                    )
                else:
                    dropped_outside_bg |= c_non_eb

    removed_outside_bg_px = int(dropped_outside_bg.sum())
    removed_edge_bg_post_sam_px = int((dropped_outside_bg & eff_edge_bg).sum())
    g1 = g0 & (~dropped_outside_bg)

    # Bước 5b (I2): Lọc bóng/sàn thông ra ngoài ở nửa dưới đối tượng đặc chạm sàn (chốt an toàn 15%)
    floor_shadow_safe = (
        (luma_ratio >= float(floor_luma_min))
        & (sat_wb < float(floor_sat_max))
        & (~p_bool)
    )
    bg_floor = bg_bool | p_mask | ff_bool | floor_shadow_safe
    g0_dil = cv2.dilate(g0.astype(np.uint8), k_3) > 0
    floor_outside_seed = bg_floor & (~g0_dil)

    dropped_floor_shadow = np.zeros((wh, ww), dtype=bool)
    floor_shadow_per_obj: list[dict[str, Any]] = []
    floor_shadow_warnings: list[str] = []

    for fc_idx, fc_rep in enumerate(fc_reports):
        if not bool(fc_rep["floor_contact"]):
            continue
        sx0, sy0, sx1, sy1 = [int(v) for v in fc_rep["bbox_xyxy"]]
        ymid = (sy0 + sy1) // 2
        lower_mask = np.zeros((wh, ww), dtype=bool)
        lower_mask[max(0, ymid) : min(wh, sy1 + 1), max(0, sx0) : min(ww, sx1 + 1)] = True
        # Nới vùng liên thông 4 px ra trái/phải/dưới (không lên trên ymid) để vượt dải dilate(G0, 3x3) chạm hạt giống ngoài
        conn_mask = np.zeros((wh, ww), dtype=bool)
        conn_mask[max(0, ymid) : min(wh, sy1 + 5), max(0, sx0 - 4) : min(ww, sx1 + 5)] = True
        bfl_conn = bg_floor & conn_mask
        cand_fl_drop = np.zeros((wh, ww), dtype=bool)
        if bool(bfl_conn.any()):
            _, fl_lbl, _, _ = cv2.connectedComponentsWithStats(
                bfl_conn.astype(np.uint8), connectivity=8
            )
            ext_fl_ids = set(np.unique(fl_lbl[bfl_conn & floor_outside_seed]).tolist()) - {0}
            if ext_fl_ids:
                cand_fl_drop = g1 & lower_mask & np.isin(fl_lbl, list(ext_fl_ids))

        cand_fl_area = int(cand_fl_drop.sum())
        box_full_mask = np.zeros((wh, ww), dtype=bool)
        box_full_mask[max(0, sy0) : min(wh, sy1 + 1), max(0, sx0) : min(ww, sx1 + 1)] = True
        touching_sam = [sm for sm in ref_sam_masks if bool((sm & box_full_mask).any())]
        obj_ref_area = (
            int(np.logical_or.reduce(touching_sam).sum())
            if touching_sam
            else int((g1 & box_full_mask).sum())
        )
        cap_triggered = False
        dropped_px = 0
        if cand_fl_area > 0:
            if obj_ref_area > 0 and float(cand_fl_area) > float(floor_shadow_max_ratio) * float(
                obj_ref_area
            ):
                cap_triggered = True
                msg = (
                    f"Chốt an toàn bóng sàn 15% giữ lại {cand_fl_area}/{obj_ref_area} px "
                    f"({cand_fl_area / obj_ref_area * 100.0:.1f}%) ở đối tượng chạm sàn #{fc_idx}."
                )
                floor_shadow_warnings.append(msg)
                safety_warnings.append(msg)
            else:
                dropped_floor_shadow |= cand_fl_drop
                dropped_px = cand_fl_area
        floor_shadow_per_obj.append(
            {
                "floor_contact_index": fc_idx,
                "bbox_xyxy": [sx0, sy0, sx1, sy1],
                "sy1_over_wh": fc_rep["sy1_over_wh"],
                "ymid": ymid,
                "obj_ref_area_px": obj_ref_area,
                "candidate_floor_shadow_px": cand_fl_area,
                "dropped_floor_shadow_px": dropped_px,
                "safety_cap_triggered": cap_triggered,
            }
        )

    removed_floor_shadow_px = int(dropped_floor_shadow.sum())
    g1b = g1 & (~dropped_floor_shadow)

    # Bước 6: Lấp lỗ kín nhỏ trong hoa như H (< 400 px, is_bg <= 0.10, ~P, ~edge_bg, ngoài bbox chạm sàn)
    padded = np.zeros((wh + 2, ww + 2), dtype=np.uint8)
    padded[1:-1, 1:-1] = g1b.astype(np.uint8)
    inv = (padded == 0).astype(np.uint8)
    n_inv, inv_labels, inv_stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    ext_label = int(inv_labels[0, 0])
    inner_inv = inv_labels[1:-1, 1:-1]

    g2 = g1b.copy()
    filled_holes_count = 0
    filled_holes_px = 0
    for hid in range(1, n_inv):
        if hid == ext_label:
            continue
        h_area = int(inv_stats[hid, cv2.CC_STAT_AREA])
        if h_area <= 0 or h_area >= hole_max_px:
            continue
        h_mask = inner_inv == hid
        bg_ratio = float((h_mask & bg_bool).sum()) / float(h_area)
        if (
            bg_ratio <= hole_max_bg_ratio
            and not bool((h_mask & p_mask).any())
            and not bool((h_mask & eff_edge_bg).any())
            and not bool((h_mask & fc_bbox_mask).any())
        ):
            g2 |= h_mask
            filled_holes_count += 1
            filled_holes_px += h_area

    g_open = cv2.morphologyEx(g2.astype(np.uint8) * 255, cv2.MORPH_OPEN, k_3) > 0
    g_close = cv2.morphologyEx(g_open.astype(np.uint8) * 255, cv2.MORPH_CLOSE, k_3) > 0
    no_bleed_bg = bg_all | dropped_floor_shadow
    g_oc = (g_close & (~no_bleed_bg)) | (g_close & g2)
    # Dọn lại các hốc phông nhỏ mới thông ra ngoài sau khi MORPH_OPEN(3x3) cắt cầu nối 1 px (giữ chốt an toàn)
    post_obg = g_oc & compute_outside_connected_bg_mask(bg_all, g_oc)
    if bool(post_obg.any()):
        n_po, po_lbl, po_st, _ = cv2.connectedComponentsWithStats(
            post_obg.astype(np.uint8), connectivity=8
        )
        for pid in range(1, n_po):
            p_area = int(po_st[pid, cv2.CC_STAT_AREA])
            p_m = po_lbl == pid
            p_dil = cv2.dilate(p_m.astype(np.uint8), k_3) > 0
            touching_sam = [sm for sm in ref_sam_masks if bool((sm & p_dil).any())]
            sam_ref_area = (
                int(np.logical_or.reduce(touching_sam).sum())
                if touching_sam
                else int(s_mask.sum())
            )
            if sam_ref_area <= 0 or float(p_area) <= outside_bg_max_ratio * float(sam_ref_area):
                g_oc &= ~p_m
                removed_outside_bg_px += p_area

    if speck_min_area_px > 1 and bool(g_oc.any()):
        n_g, g_labels, g_stats, _ = cv2.connectedComponentsWithStats(
            g_oc.astype(np.uint8), connectivity=8
        )
        g_clean = np.zeros((wh, ww), dtype=bool)
        for gid in range(1, n_g):
            if int(g_stats[gid, cv2.CC_STAT_AREA]) >= speck_min_area_px:
                g_clean |= g_labels == gid
    else:
        g_clean = g_oc

    meta: dict[str, Any] = {
        "added_detail_px": added_d_px,
        "removed_flat_bg_px": removed_p_px,
        "removed_outside_bg_px": removed_outside_bg_px,
        "outside_bg_candidate_px": int(cand_drop.sum()),
        "edge_bg_total_px": int(eb_bool.sum()),
        "edge_bg_removed_from_e_px": edge_bg_in_e_px,
        "edge_bg_removed_post_sam_px": removed_edge_bg_post_sam_px,
        "edge_bg_protected_px": int(protected_edge_bg.sum()),
        "edge_bg_safety_warnings": edge_bg_safety_warnings,
        "removed_floor_shadow_px": removed_floor_shadow_px,
        "floor_shadow_per_object": floor_shadow_per_obj,
        "floor_shadow_safety_warnings": floor_shadow_warnings,
        "outside_bg_safety_warnings": safety_warnings,
        "filled_flower_holes_count": filled_holes_count,
        "filled_flower_holes_px": filled_holes_px,
        "floor_contact_reports": fc_reports,
        "has_floor_contact": any(bool(r["floor_contact"]) for r in fc_reports),
        "floor_band_mask": floor_band,
        "floor_contact_bbox_mask": fc_bbox_mask,
        "flat_bg_mask": p_mask,
        "edge_bg_mask": eb_bool,
        "params": {
            "detail_tex_min": detail_tex_min,
            "detail_sat_min": detail_sat_min,
            "sam_dilate_px": sam_dilate_px,
            "floor_band_px": floor_band_px,
            "floor_min_y_ratio": HYBRID_H_FLOOR_MIN_Y_RATIO,
            "floor_contact_min_ratio": HYBRID_H_FLOOR_CONTACT_MIN_RATIO,
            "solid_fallback_pad_px": HYBRID_H_SOLID_FALLBACK_PAD,
            "flat_bg_luma_min": flat_bg_luma_min,
            "flat_bg_sat_max": flat_bg_sat_max,
            "flat_bg_tex_max": flat_bg_tex_max,
            "outside_bg_max_ratio": outside_bg_max_ratio,
            "edge_tex_max": HYBRID_I_EDGE_TEX_MAX,
            "edge_luma_min": HYBRID_I_EDGE_LUMA_MIN,
            "edge_sat_max": HYBRID_I_EDGE_SAT_MAX,
            "edge_min_area_ratio": HYBRID_I_EDGE_MIN_AREA_RATIO,
            "edge_max_obj_ratio": edge_max_obj_ratio,
            "floor_luma_min": floor_luma_min,
            "floor_sat_max": floor_sat_max,
            "floor_shadow_max_ratio": floor_shadow_max_ratio,
            "hole_max_px": hole_max_px,
            "hole_max_bg_ratio": hole_max_bg_ratio,
            "speck_min_area_px": speck_min_area_px,
        },
    }
    return g_clean, meta


def compose_hybrid_prop_alpha(
    g_bin_work: np.ndarray,
    rgb_srgb_full: np.ndarray,
    alpha_person_full: np.ndarray,
    feather_sigma: float = 1.5,
) -> tuple[np.ndarray, np.ndarray]:
    """Phóng mặt nạ nhị phân lai G_bin lên cỡ gốc + làm mềm biên bằng Guided Filter như M0-01F."""
    h, w = rgb_srgb_full.shape[:2]
    a_person = np.clip(np.nan_to_num(alpha_person_full.astype(np.float32), nan=0.0), 0.0, 1.0)
    if a_person.shape[:2] != (h, w):
        a_person = cv2.resize(a_person, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32)

    if not bool(g_bin_work.any()):
        alpha_prop_g = np.zeros((h, w), dtype=np.float32)
        return a_person.copy(), alpha_prop_g

    if g_bin_work.shape[:2] != (h, w):
        g_up = cv2.resize(
            g_bin_work.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR
        )
        g_bin_full = (g_up > 0.5).astype(np.float32)
    else:
        g_bin_full = g_bin_work.astype(np.float32)

    if feather_sigma > 0.0 and bool((g_bin_full > 0.0).any()):
        luma_full = _rgb_to_luma(np.clip(rgb_srgb_full.astype(np.float32), 0.0, 1.0))
        gf_rad = (
            max(1, round(feather_sigma * 1.5))
            if max(h, w) <= 1600
            else max(2, round(feather_sigma * 2.5))
        )
        alpha_prop_g = guided_filter_gray_guide(luma_full, g_bin_full, radius=gf_rad, eps=1e-3)
    else:
        alpha_prop_g = g_bin_full

    alpha_prop_g = np.clip(alpha_prop_g, 0.0, 1.0).astype(np.float32)
    alpha_final = np.maximum(a_person, alpha_prop_g).astype(np.float32)
    return alpha_final, alpha_prop_g


def select_sam_candidate_mask(
    pred_logits_3hw: np.ndarray,
    iou_scores_3: np.ndarray,
    component_area_px: int,
    area_ratio_range: tuple[float, float] = (0.5, 1.5),
) -> dict[str, Any]:
    """Chọn mặt nạ SAM có IoU dự đoán cao nhất trong khoảng diện tích [0.5, 1.5] x diện tích thành phần."""
    num_masks = int(pred_logits_3hw.shape[0])
    cand_areas = [int((pred_logits_3hw[m] > 0.0).sum()) for m in range(num_masks)]
    cand_ious = [float(iou_scores_3[m]) for m in range(num_masks)]
    min_area = area_ratio_range[0] * float(component_area_px)
    max_area = area_ratio_range[1] * float(component_area_px)

    valid_indices = [
        m for m in range(num_masks) if min_area <= float(cand_areas[m]) <= max_area
    ]
    warning: str | None = None
    if valid_indices:
        chosen_idx = max(valid_indices, key=lambda m: cand_ious[m])
        satisfied = True
    else:
        chosen_idx = int(np.argmax(iou_scores_3))
        satisfied = False
        ratios_txt = ", ".join(
            f"#{m}:{cand_areas[m]}px({cand_areas[m] / max(1, component_area_px):.2f}x,IoU={cand_ious[m]:.3f})"
            for m in range(num_masks)
        )
        warning = (
            f"Không mặt nạ SAM nào nằm trong [{area_ratio_range[0]}, {area_ratio_range[1]}]×"
            f"{component_area_px}px ({ratios_txt}); chọn mặt nạ #{chosen_idx} có IoU cao nhất={cand_ious[chosen_idx]:.4f}."
        )

    chosen_area = cand_areas[chosen_idx]
    return {
        "chosen_index": int(chosen_idx),
        "chosen_iou": round(cand_ious[chosen_idx], 6),
        "chosen_area_px": int(chosen_area),
        "area_ratio": round(float(chosen_area) / float(max(1, component_area_px)), 4),
        "candidate_ious": [round(v, 6) for v in cand_ious],
        "candidate_areas_px": cand_areas,
        "area_constraint_satisfied": satisfied,
        "warning": warning,
        "chosen_logits": pred_logits_3hw[chosen_idx].astype(np.float32),
    }


def compose_sam_prop_alpha(
    chosen_logits_list: Sequence[np.ndarray],
    rgb_srgb_full: np.ndarray,
    alpha_person_full: np.ndarray,
    feather_sigma: float = 1.5,
) -> tuple[np.ndarray, np.ndarray]:
    """Hợp các mặt nạ SAM ở không gian logits, phóng bilinear lên cỡ gốc, ngưỡng 0 + Guided Filter (M0-01F)."""
    h, w = rgb_srgb_full.shape[:2]
    a_person = np.clip(np.nan_to_num(alpha_person_full.astype(np.float32), nan=0.0), 0.0, 1.0)
    if a_person.shape[:2] != (h, w):
        a_person = cv2.resize(a_person, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32)

    if not chosen_logits_list:
        alpha_prop_sam = np.zeros((h, w), dtype=np.float32)
        return a_person.copy(), alpha_prop_sam

    union_logits_work = np.maximum.reduce([arr.astype(np.float32) for arr in chosen_logits_list])
    if union_logits_work.shape[:2] != (h, w):
        logits_full = cv2.resize(union_logits_work, (w, h), interpolation=cv2.INTER_LINEAR).astype(
            np.float32
        )
    else:
        logits_full = union_logits_work

    sam_bin_full = (logits_full > 0.0).astype(np.float32)
    if feather_sigma > 0.0 and bool((sam_bin_full > 0.0).any()):
        luma_full = _rgb_to_luma(np.clip(rgb_srgb_full.astype(np.float32), 0.0, 1.0))
        gf_rad = (
            max(1, round(feather_sigma * 1.5))
            if max(h, w) <= 1600
            else max(2, round(feather_sigma * 2.5))
        )
        alpha_prop_sam = guided_filter_gray_guide(
            luma_full, sam_bin_full, radius=gf_rad, eps=1e-3
        )
    else:
        alpha_prop_sam = sam_bin_full

    alpha_prop_sam = np.clip(alpha_prop_sam, 0.0, 1.0).astype(np.float32)
    alpha_final = np.maximum(a_person, alpha_prop_sam).astype(np.float32)
    return alpha_final, alpha_prop_sam


def _draw_dashed_rect(
    canvas: np.ndarray,
    pt1: tuple[int, int],
    pt2: tuple[int, int],
    color: tuple[int, int, int],
    thickness: int = 2,
    dash_len: int = 8,
    gap_len: int = 6,
) -> None:
    """Vẽ khung chữ nhật nét đứt (dùng cho phần mảnh bị bỏ fallback ở chế độ hybrid_h)."""
    x0, y0 = pt1
    x1, y1 = pt2
    step = max(2, dash_len + gap_len)
    for x in range(x0, x1 + 1, step):
        xe = min(x1, x + dash_len)
        cv2.line(canvas, (x, y0), (xe, y0), color, thickness)
        cv2.line(canvas, (x, y1), (xe, y1), color, thickness)
    for y in range(y0, y1 + 1, step):
        ye = min(y1, y + dash_len)
        cv2.line(canvas, (x0, y), (x0, ye), color, thickness)
        cv2.line(canvas, (x1, y), (x1, ye), color, thickness)


def render_sam_prompts_preview(
    rgb_work: np.ndarray,
    prompts: Sequence[dict[str, Any]],
    long_edge: int = 1024,
    mode: str | None = None,
    edge_bg_mask: np.ndarray | None = None,
) -> np.ndarray:
    """Vẽ gợi ý SAM lên ảnh mẫu: đặc chạm sàn = cam, đặc khác = vàng, mảnh = xanh lam, mảnh bỏ = đứt nét, edge_bg = tím nhạt."""
    wh, ww = rgb_work.shape[:2]
    preview = resize_long_edge(np.clip(rgb_work.astype(np.float32), 0.0, 1.0), long_edge)
    ph, pw = preview.shape[:2]
    sx = float(pw) / float(max(ww, 1))
    sy = float(ph) / float(max(wh, 1))
    canvas = np.clip(np.round(preview * 255.0), 0, 255).astype(np.uint8)

    if edge_bg_mask is not None and bool(np.asarray(edge_bg_mask, dtype=bool).any()):
        eb_u8 = np.asarray(edge_bg_mask, dtype=np.uint8)
        eb_prev = (
            cv2.resize(eb_u8, (pw, ph), interpolation=cv2.INTER_NEAREST) > 0
            if eb_u8.shape[:2] != (ph, pw)
            else eb_u8 > 0
        )
        purple = np.array([196.0, 148.0, 245.0], dtype=np.float32)
        blended = 0.68 * canvas[eb_prev].astype(np.float32) + 0.32 * purple
        canvas[eb_prev] = np.clip(np.round(blended), 0, 255).astype(np.uint8)

    is_i_mode = mode == PROP_MASK_SOURCE_HYBRID_I
    is_h_mode = mode in (PROP_MASK_SOURCE_HYBRID_H, PROP_MASK_SOURCE_HYBRID_I) or any(
        ("floor_contact" in p or "dropped_thin_fallback" in p) for p in prompts
    )
    has_part_types = any(p.get("part_type") in ("solid", "thin") for p in prompts)
    n_solid = sum(1 for p in prompts if p.get("part_type") == "solid")
    n_solid_fc = sum(
        1 for p in prompts if p.get("part_type") == "solid" and bool(p.get("floor_contact"))
    )
    n_thin = sum(1 for p in prompts if p.get("part_type") == "thin")
    n_thin_drop = sum(
        1
        for p in prompts
        if p.get("part_type") == "thin" and bool(p.get("dropped_thin_fallback"))
    )

    for p in prompts:
        bx0, by0, bx1, by1 = p["bbox_xyxy"]
        rx0, ry0 = round(bx0 * sx), round(by0 * sy)
        rx1, ry1 = round(bx1 * sx), round(by1 * sy)
        ptype = p.get("part_type")
        dropped_thin = bool(p.get("dropped_thin_fallback", False))
        is_fc = bool(p.get("floor_contact", False))

        if ptype == "thin":
            box_color = (59, 130, 246)
        elif is_h_mode and is_fc:
            box_color = (249, 115, 22)
        else:
            box_color = (250, 204, 21)

        if is_h_mode and ptype == "thin" and dropped_thin:
            _draw_dashed_rect(canvas, (rx0, ry0), (rx1, ry1), box_color, thickness=2)
        else:
            cv2.rectangle(canvas, (rx0, ry0), (rx1, ry1), box_color, 2)

        for px, py in p.get("positive_points_xy", []):
            cx, cy = round(px * sx), round(py * sy)
            cv2.circle(canvas, (cx, cy), 7, (18, 18, 20), -1, cv2.LINE_AA)
            cv2.circle(canvas, (cx, cy), 5, (34, 197, 94), -1, cv2.LINE_AA)

        for nx, ny in p.get("negative_points_xy", []):
            cx, cy = round(nx * sx), round(ny * sy)
            cv2.circle(canvas, (cx, cy), 7, (18, 18, 20), -1, cv2.LINE_AA)
            cv2.circle(canvas, (cx, cy), 5, (239, 68, 68), -1, cv2.LINE_AA)

        iou_val = p.get("chosen_iou")
        prefix = f"{ptype[0].upper()}#" if ptype in ("solid", "thin") else "obj#"
        suffix = ""
        if is_h_mode and ptype == "thin" and dropped_thin:
            suffix = " [DROP]"
        elif is_h_mode and ptype == "solid" and is_fc:
            suffix = " [FLOOR]"
        tag = (
            f"{prefix}{p['object_index']}"
            + (f" IoU={float(iou_val):.3f}" if iou_val is not None else "")
            + suffix
        )
        ty = max(56, ry0 - 6)
        cv2.putText(
            canvas,
            tag,
            (max(4, rx0), ty),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            box_color,
            2,
            cv2.LINE_AA,
        )

    if not prompts:
        header = (
            "SAM hybrid_i: 0 prop components (edge_bg=purple, SAM skipped)"
            if is_i_mode
            else "SAM prompts: 0 prop components (SAM skipped)"
        )
    elif is_i_mode:
        header = (
            f"SAM hybrid_i: solid={n_solid} (floor={n_solid_fc} orange) | "
            f"thin={n_thin} (drop={n_thin_drop}) | edge_bg=purple"
        )
    elif is_h_mode:
        header = (
            f"SAM hybrid_h: solid={n_solid} (floor={n_solid_fc} orange, other yellow) | "
            f"thin={n_thin} (drop={n_thin_drop} dashed blue)"
        )
    elif has_part_types:
        header = (
            f"SAM hybrid: {n_solid} solid (yellow) + {n_thin} thin (blue) | +pt green, -pt red"
        )
    else:
        header = f"SAM prompts: {len(prompts)} obj (yellow=box, green=+pt, red=-pt)"

    cv2.rectangle(canvas, (0, 0), (pw, 38), (24, 24, 27), -1)
    cv2.putText(
        canvas,
        header,
        (10, 26),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.54,
        (244, 244, 245),
        2,
        cv2.LINE_AA,
    )
    return canvas.astype(np.float32) / 255.0


def _measure_bbox_enclosed_openings(
    prop_bin: np.ndarray,
    person_bin: np.ndarray,
    is_bg: np.ndarray,
    ref_bbox_xyxy: tuple[int, int, int, int] | None,
    direct_zone_xyxy: tuple[int, int, int, int] | None = None,
) -> dict[str, Any]:
    """Đo % is_bg trong lỗ kín của bbox đôn/bàn và tỉ lệ is_bg vùng khe chân đôn/ô chạm bàn còn trong suốt."""
    if ref_bbox_xyxy is None:
        return {
            "bbox_xyxy": None,
            "enclosed_hole_px": 0,
            "is_bg_in_enclosed_holes_px": 0,
            "is_bg_in_enclosed_holes_pct": None,
            "bbox_bg_total_px": 0,
            "bbox_bg_transparent_px": 0,
            "bbox_bg_transparent_pct": None,
            "direct_zone_xyxy": None,
            "direct_zone_bg_transparent_pct": None,
            "transparent": None,
        }

    x0, y0, x1, y1 = ref_bbox_xyxy
    occ_sub = (prop_bin | person_bin)[y0 : y1 + 1, x0 : x1 + 1]
    bg_sub = is_bg[y0 : y1 + 1, x0 : x1 + 1]
    person_sub = person_bin[y0 : y1 + 1, x0 : x1 + 1]
    prop_sub = prop_bin[y0 : y1 + 1, x0 : x1 + 1]

    sh, sw = occ_sub.shape[:2]
    padded = np.zeros((sh + 2, sw + 2), dtype=np.uint8)
    padded[1:-1, 1:-1] = occ_sub.astype(np.uint8)
    inv = (padded == 0).astype(np.uint8)
    _, inv_labels, _, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    ext_label = int(inv_labels[0, 0])
    inner = inv_labels[1:-1, 1:-1]
    enclosed_holes = (inner > 0) & (inner != ext_label)

    hole_px = int(enclosed_holes.sum())
    bg_in_holes_px = int((enclosed_holes & bg_sub).sum())
    bg_in_holes_pct = (
        round(float(bg_in_holes_px) / float(hole_px) * 100.0, 2) if hole_px > 0 else 0.0
    )

    bg_outside_person = bg_sub & (~person_sub)
    bg_total = int(bg_outside_person.sum())
    bg_trans = int((bg_outside_person & (~prop_sub)).sum())
    bg_trans_pct = round(float(bg_trans) / float(bg_total) * 100.0, 2) if bg_total > 0 else 100.0

    direct_pct: float | None = None
    if direct_zone_xyxy is not None:
        zx0, zy0, zx1, zy1 = direct_zone_xyxy
        z_bg = is_bg[zy0:zy1, zx0:zx1] & (~person_bin[zy0:zy1, zx0:zx1])
        z_tot = int(z_bg.sum())
        if z_tot > 0:
            z_tr = int((z_bg & (~prop_bin[zy0:zy1, zx0:zx1])).sum())
            direct_pct = round(float(z_tr) / float(z_tot) * 100.0, 2)

    check_pct = direct_pct if direct_pct is not None else bg_trans_pct
    is_transparent = bool(check_pct >= 80.0)

    return {
        "bbox_xyxy": [x0, y0, x1, y1],
        "enclosed_hole_px": hole_px,
        "is_bg_in_enclosed_holes_px": bg_in_holes_px,
        "is_bg_in_enclosed_holes_pct": bg_in_holes_pct,
        "bbox_bg_total_px": bg_total,
        "bbox_bg_transparent_px": bg_trans,
        "bbox_bg_transparent_pct": bg_trans_pct,
        "direct_zone_xyxy": list(direct_zone_xyxy) if direct_zone_xyxy is not None else None,
        "direct_zone_bg_transparent_pct": direct_pct,
        "transparent": is_transparent,
    }


DIRECT_OPENING_ZONES_1024: dict[str, tuple[int, int, int, int]] = {
    "PWD09579": (170, 580, 270, 875),
    "PWD09716": (48, 700, 195, 995),
    "PWD09648": (520, 940, 682, 1023),
}


def compute_e_vs_f_prop_metrics(
    work_maps_e: dict[str, Any],
    alpha_prop_sam_full: np.ndarray,
) -> dict[str, Any]:
    """Tính bộ chỉ số đối chiếu M0-01E vs M0-01F ở độ phân giải 1024 (giữ tương thích ngược M0-01F)."""
    alpha_prop_e_work = work_maps_e["alpha_prop_work"]
    a_person_work = work_maps_e["a_person_work"]
    wh, ww = alpha_prop_e_work.shape[:2]
    total_px = float(max(1, wh * ww))

    if alpha_prop_sam_full.shape[:2] != (wh, ww):
        alpha_prop_f_work = cv2.resize(
            alpha_prop_sam_full.astype(np.float32), (ww, wh), interpolation=cv2.INTER_AREA
        ).astype(np.float32)
    else:
        alpha_prop_f_work = alpha_prop_sam_full.astype(np.float32)

    person_bin = a_person_work > 0.5
    prop_e_bin = (alpha_prop_e_work > 0.5) & (~person_bin)
    prop_f_bin = (alpha_prop_f_work > 0.5) & (~person_bin)

    is_bg = work_maps_e["is_bg"]
    is_shadow = work_maps_e["is_shadow"]
    flat_floor = work_maps_e["flat_floor"]
    floor_mask = work_maps_e["floor_or_bg_mask"]
    tex = work_maps_e["tex"]

    prop_e_px = int(prop_e_bin.sum())
    prop_f_px = int(prop_f_bin.sum())

    leak_e_px = int((prop_e_bin & floor_mask).sum())
    leak_f_px = int((prop_f_bin & floor_mask).sum())
    leak_bg_flat_e_px = int((prop_e_bin & (is_bg | flat_floor)).sum())
    leak_bg_flat_f_px = int((prop_f_bin & (is_bg | flat_floor)).sum())
    leak_shadow_e_px = int((prop_e_bin & is_shadow).sum())
    leak_shadow_f_px = int((prop_f_bin & is_shadow).sum())

    tex_e_mask = prop_e_bin & (tex >= 9.0)
    tex_e_px = int(tex_e_mask.sum())
    lost_tex_px = int((tex_e_mask & (~prop_f_bin)).sum())
    detail_loss_pct = (
        float(lost_tex_px) / float(prop_e_px) * 100.0 if prop_e_px > 0 else 0.0
    )
    detail_loss_of_tex_pct = (
        float(lost_tex_px) / float(tex_e_px) * 100.0 if tex_e_px > 0 else 0.0
    )

    n_cc_e = int(cv2.connectedComponents(prop_e_bin.astype(np.uint8), connectivity=8)[0] - 1)
    n_cc_f, _, stats_f, _ = cv2.connectedComponentsWithStats(
        prop_f_bin.astype(np.uint8), connectivity=8
    )
    num_cc_f = int(n_cc_f - 1)
    num_cc_f_ge16 = (
        int(sum(1 for i in range(1, n_cc_f) if int(stats_f[i, cv2.CC_STAT_AREA]) >= 16))
        if n_cc_f > 1
        else 0
    )

    ref_bbox: tuple[int, int, int, int] | None = None
    union_ef = prop_e_bin | prop_f_bin
    if bool(union_ef.any()):
        ys_u, xs_u = np.nonzero(union_ef)
        ref_bbox = (int(xs_u.min()), int(ys_u.min()), int(xs_u.max()), int(ys_u.max()))

    openings_e = _measure_bbox_enclosed_openings(prop_e_bin, person_bin, is_bg, ref_bbox)
    openings_f = _measure_bbox_enclosed_openings(prop_f_bin, person_bin, is_bg, ref_bbox)

    return {
        "work_size": [ww, wh],
        "has_props_e": bool(prop_e_px > 0),
        "prop_area_px_e": prop_e_px,
        "prop_area_px_f": prop_f_px,
        "prop_area_pct_e": round(float(prop_e_px) / total_px * 100.0, 3),
        "prop_area_pct_f": round(float(prop_f_px) / total_px * 100.0, 3),
        "floor_leak_px_e": leak_e_px,
        "floor_leak_px_f": leak_f_px,
        "floor_leak_pct_e": round(float(leak_e_px) / total_px * 100.0, 4),
        "floor_leak_pct_f": round(float(leak_f_px) / total_px * 100.0, 4),
        "floor_leak_of_prop_pct_e": (
            round(float(leak_e_px) / float(prop_e_px) * 100.0, 3) if prop_e_px > 0 else 0.0
        ),
        "floor_leak_of_prop_pct_f": (
            round(float(leak_f_px) / float(prop_f_px) * 100.0, 3) if prop_f_px > 0 else 0.0
        ),
        "floor_leak_breakdown": {
            "bg_or_flat_px_e": leak_bg_flat_e_px,
            "bg_or_flat_px_f": leak_bg_flat_f_px,
            "bg_or_flat_pct_e": round(float(leak_bg_flat_e_px) / total_px * 100.0, 4),
            "bg_or_flat_pct_f": round(float(leak_bg_flat_f_px) / total_px * 100.0, 4),
            "is_shadow_px_e": leak_shadow_e_px,
            "is_shadow_px_f": leak_shadow_f_px,
            "is_shadow_pct_e": round(float(leak_shadow_e_px) / total_px * 100.0, 4),
            "is_shadow_pct_f": round(float(leak_shadow_f_px) / total_px * 100.0, 4),
        },
        "tex_ge9_px_e": tex_e_px,
        "lost_tex_ge9_px": lost_tex_px,
        "detail_loss_pct": round(detail_loss_pct, 3),
        "detail_loss_of_tex_pct": round(detail_loss_of_tex_pct, 3),
        "num_components_e": n_cc_e,
        "num_components_f": num_cc_f,
        "num_components_f_ge16px": num_cc_f_ge16,
        "openings_e": openings_e,
        "openings_f": openings_f,
    }


def compute_e_f_g_prop_metrics(
    work_maps_e: dict[str, Any],
    alpha_prop_f_full: np.ndarray | None,
    alpha_prop_g_full: np.ndarray,
    solid_bboxes_xyxy: Sequence[Sequence[int]],
    sample_stem: str = "",
    flat_bg_luma_min: float = HYBRID_FLAT_BG_LUMA_MIN,
    flat_bg_sat_max: float = HYBRID_FLAT_BG_SAT_MAX,
    flat_bg_tex_max: float = HYBRID_FLAT_BG_TEX_MAX,
    floor_band_px: int = HYBRID_FLOOR_BAND_PX,
) -> dict[str, Any]:
    """Tính bảng đối chiếu 3 cột E | F | G ở độ phân giải 1024 cho M0-01G."""
    alpha_prop_e_work = work_maps_e["alpha_prop_work"]
    a_person_work = work_maps_e["a_person_work"]
    wh, ww = alpha_prop_e_work.shape[:2]
    total_px = float(max(1, wh * ww))

    def _to_work_bin(arr_full: np.ndarray, person_b: np.ndarray) -> np.ndarray:
        if arr_full.shape[:2] != (wh, ww):
            w_arr = cv2.resize(
                arr_full.astype(np.float32), (ww, wh), interpolation=cv2.INTER_AREA
            )
        else:
            w_arr = arr_full.astype(np.float32)
        return (w_arr > 0.5) & (~person_b)

    person_bin = a_person_work > 0.5
    prop_e_bin = (alpha_prop_e_work > 0.5) & (~person_bin)
    prop_g_bin = _to_work_bin(alpha_prop_g_full, person_bin)
    prop_f_bin = (
        _to_work_bin(alpha_prop_f_full, person_bin) if alpha_prop_f_full is not None else None
    )

    prop_e_px = int(prop_e_bin.sum())
    global_y_max = int(np.nonzero(prop_e_bin)[0].max()) if prop_e_px > 0 else None
    # Nếu dùng dải 45 px của M0-01F làm chuẩn so E|F|G, bao phủ toàn bề ngang bbox đạo cụ chạm sàn
    eff_solid_boxes = list(solid_bboxes_xyxy)
    if prop_e_px > 0:
        ys_e, xs_e = np.nonzero(prop_e_bin)
        eff_solid_boxes.append(
            [int(xs_e.min()), int(ys_e.min()), int(xs_e.max()), int(ys_e.max())]
        )
    floor_band = compute_floor_contact_band_mask(
        wh=wh,
        ww=ww,
        solid_bboxes_xyxy=eff_solid_boxes,
        global_prop_y_max=global_y_max,
        floor_band_px=floor_band_px,
    )

    floor_mask = work_maps_e["floor_or_bg_mask"]
    is_bg = work_maps_e["is_bg"]
    tex = work_maps_e["tex"]
    luma_ratio = work_maps_e["luma_ratio"]
    sat_wb = work_maps_e["sat_wb"]

    p_calibrated = (
        (luma_ratio >= flat_bg_luma_min) & (sat_wb < flat_bg_sat_max) & (tex < flat_bg_tex_max)
    )
    p_initial = (
        (luma_ratio >= INITIAL_HYBRID_FLAT_BG_LUMA_MIN)
        & (sat_wb < INITIAL_HYBRID_FLAT_BG_SAT_MAX)
        & (tex < flat_bg_tex_max)
    )
    tex_e_mask = prop_e_bin & (tex >= HYBRID_DETAIL_TEX_MIN)
    tex_e_outside_band = tex_e_mask & (~floor_band)

    union_all = prop_e_bin | prop_g_bin | (prop_f_bin if prop_f_bin is not None else False)
    ref_bbox: tuple[int, int, int, int] | None = None
    if bool(union_all.any()):
        yu, xu = np.nonzero(union_all)
        ref_bbox = (int(xu.min()), int(yu.min()), int(xu.max()), int(yu.max()))
    direct_zone = DIRECT_OPENING_ZONES_1024.get(sample_stem)

    def _summarize_one(m_bin: np.ndarray | None) -> dict[str, Any] | None:
        if m_bin is None:
            return None
        area_px = int(m_bin.sum())
        fl_band_px = int((m_bin & floor_band & floor_mask).sum())
        fl_band_bg_flat_px = int(
            (m_bin & floor_band & (is_bg | work_maps_e["flat_floor"])).sum()
        )
        lost_tex_px = int((tex_e_mask & (~m_bin)).sum())
        lost_tex_out_band_px = int((tex_e_outside_band & (~m_bin)).sum())
        dloss_pct = float(lost_tex_px) / float(prop_e_px) * 100.0 if prop_e_px > 0 else 0.0
        dloss_out_band_pct = (
            float(lost_tex_out_band_px) / float(prop_e_px) * 100.0 if prop_e_px > 0 else 0.0
        )
        bg_flat_px = int((m_bin & p_calibrated).sum())
        bg_flat_init_px = int((m_bin & p_initial).sum())
        n_cc, _, st_m, _ = cv2.connectedComponentsWithStats(
            m_bin.astype(np.uint8), connectivity=8
        )
        cc_total = int(n_cc - 1)
        cc_ge16 = (
            int(sum(1 for i in range(1, n_cc) if int(st_m[i, cv2.CC_STAT_AREA]) >= 16))
            if n_cc > 1
            else 0
        )
        openings = _measure_bbox_enclosed_openings(
            m_bin, person_bin, is_bg, ref_bbox, direct_zone_xyxy=direct_zone
        )
        return {
            "prop_area_px": area_px,
            "prop_area_pct": round(float(area_px) / total_px * 100.0, 3),
            "floor_leak_band_px": fl_band_px,
            "floor_leak_band_bg_or_flat_px": fl_band_bg_flat_px,
            "lost_tex_ge9_px": lost_tex_px,
            "detail_loss_pct": round(dloss_pct, 3),
            "detail_loss_outside_floor_band_pct": round(dloss_out_band_pct, 3),
            "bg_flat_in_prop_px": bg_flat_px,
            "bg_flat_in_prop_initial_085_005_px": bg_flat_init_px,
            "num_components": cc_total,
            "num_components_ge16px": cc_ge16,
            "openings": openings,
        }

    return {
        "work_size": [ww, wh],
        "has_props_e": bool(prop_e_px > 0),
        "floor_band_px": floor_band_px,
        "flat_bg_params": {
            "initial": [
                INITIAL_HYBRID_FLAT_BG_LUMA_MIN,
                INITIAL_HYBRID_FLAT_BG_SAT_MAX,
                flat_bg_tex_max,
            ],
            "calibrated": [flat_bg_luma_min, flat_bg_sat_max, flat_bg_tex_max],
        },
        "E": _summarize_one(prop_e_bin),
        "F": _summarize_one(prop_f_bin),
        "G": _summarize_one(prop_g_bin),
    }


CROP_SPECS_2K: tuple[tuple[str, str, tuple[int, int, int, int]], ...] = (
    ("PWD09648", "09648: Cum sen giua binh", (955, 860, 1365, 1460)),
    ("PWD09716", "09716: Chan + dot go don", (10, 1550, 470, 2010)),
    ("PWD09579", "09579: Dot go + vung tren dot", (295, 1460, 615, 1900)),
    ("PWD09716", "09716: Nu sen tren mieng binh", (20, 840, 460, 1320)),
)

CROP_SPECS_2K_H: tuple[tuple[str, str, tuple[int, int, int, int]], ...] = (
    ("PWD09648", "09648: Cum sen giua binh", (955, 860, 1365, 1460)),
    ("PWD09716", "09716: Chan + dot go don", (10, 1550, 470, 2010)),
    ("PWD09579", "09579: Dot go + vung tren dot", (295, 1460, 615, 1900)),
    ("PWD09716", "09716: Nu sen tren mieng binh", (20, 840, 460, 1320)),
    ("PWD09716", "09716: Mang duoi thanh ngang dot don", (80, 1740, 260, 1920)),
    ("PWD09648", "09648: Khung cham day ban", (960, 1760, 1365, 2048)),
    ("PWD09579", "09579: Khe cham long duoi mat don", (300, 1180, 520, 1360)),
)

HOLDOUT_CROP_SPECS_2K: tuple[tuple[str, str, tuple[int, int, int, int]], ...] = (
    ("PWD09600", "09600 [Holdout]: Cum hoa sen + mieng binh", (290, 640, 610, 1140)),
    ("PWD09600", "09600 [Holdout]: Chan don cham san + dot go duoi", (290, 1420, 610, 1850)),
    ("PWD09601", "09601 [Holdout]: Cum hoa sen + binh gom", (35, 390, 540, 1260)),
    ("PWD09601", "09601 [Holdout]: Khung cham + mep trai ban", (0, 1100, 590, 1850)),
    ("PWD09635", "09635 [Holdout]: Cum hoa sen + binh gom", (960, 460, 1365, 1320)),
    ("PWD09635", "09635 [Holdout]: Khung cham + chan don cat day", (890, 1260, 1365, 2048)),
)


def compute_e_f_g_h_prop_metrics(
    work_maps_e: dict[str, Any],
    alpha_prop_f_full: np.ndarray | None,
    alpha_prop_g_full: np.ndarray | None,
    alpha_prop_h_full: np.ndarray,
    solid_bboxes_xyxy: Sequence[Sequence[int]],
    sample_stem: str = "",
    flat_bg_luma_min: float = HYBRID_FLAT_BG_LUMA_MIN,
    flat_bg_sat_max: float = HYBRID_FLAT_BG_SAT_MAX,
    flat_bg_tex_max: float = HYBRID_FLAT_BG_TEX_MAX,
    floor_band_px: int = HYBRID_H_FLOOR_BAND_PX,
) -> dict[str, Any]:
    """Tính bảng đối chiếu 4 cột E | F | G | H ở độ phân giải 1024 cho M0-01H (hoặc E | H cho ảnh kiểm chéo)."""
    alpha_prop_e_work = work_maps_e["alpha_prop_work"]
    a_person_work = work_maps_e["a_person_work"]
    wh, ww = alpha_prop_e_work.shape[:2]
    total_px = float(max(1, wh * ww))

    def _to_work_bin(arr_full: np.ndarray, person_b: np.ndarray) -> np.ndarray:
        if arr_full.shape[:2] != (wh, ww):
            w_arr = cv2.resize(
                arr_full.astype(np.float32), (ww, wh), interpolation=cv2.INTER_AREA
            )
        else:
            w_arr = arr_full.astype(np.float32)
        return (w_arr > 0.5) & (~person_b)

    person_bin = a_person_work > 0.5
    prop_e_bin = (alpha_prop_e_work > 0.5) & (~person_bin)
    prop_h_bin = _to_work_bin(alpha_prop_h_full, person_bin)
    prop_f_bin = (
        _to_work_bin(alpha_prop_f_full, person_bin) if alpha_prop_f_full is not None else None
    )
    prop_g_bin = (
        _to_work_bin(alpha_prop_g_full, person_bin) if alpha_prop_g_full is not None else None
    )

    is_bg = work_maps_e["is_bg"]
    is_shadow = work_maps_e["is_shadow"]
    flat_floor = work_maps_e["flat_floor"]
    floor_mask = work_maps_e["floor_or_bg_mask"]
    tex = work_maps_e["tex"]
    luma_ratio = work_maps_e["luma_ratio"]
    sat_wb = work_maps_e["sat_wb"]

    floor_band, _, fc_reports = evaluate_solid_floor_contact(
        solid_bboxes_xyxy=solid_bboxes_xyxy,
        floor_or_bg_mask=floor_mask,
        person_bin=person_bin,
        floor_band_px=floor_band_px,
    )
    has_floor_contact = any(bool(r["floor_contact"]) for r in fc_reports)

    p_mask = (
        (luma_ratio >= flat_bg_luma_min) & (sat_wb < flat_bg_sat_max) & (tex < flat_bg_tex_max)
    )
    bg_all = is_bg | p_mask

    prop_e_px = int(prop_e_bin.sum())
    # Đạo cụ thật của E (không tính pixel is_bg/flat_floor do MORPH_CLOSE 9x9 bắc cầu qua khe rỗng)
    prop_e_real = prop_e_bin & (~is_bg) & (~flat_floor)
    tex_e_out = prop_e_real & (tex >= HYBRID_DETAIL_TEX_MIN) & (~floor_band)
    all_e_out = prop_e_real & (~is_shadow) & (~floor_band)
    tex_e_raw_out = prop_e_bin & (tex >= HYBRID_DETAIL_TEX_MIN) & (~floor_band)
    all_e_raw_out = prop_e_bin & (~is_shadow) & (~floor_band)

    union_all = (
        prop_e_bin
        | prop_h_bin
        | (prop_f_bin if prop_f_bin is not None else False)
        | (prop_g_bin if prop_g_bin is not None else False)
    )
    ref_bbox: tuple[int, int, int, int] | None = None
    if bool(union_all.any()):
        yu, xu = np.nonzero(union_all)
        ref_bbox = (int(xu.min()), int(yu.min()), int(xu.max()), int(yu.max()))
    direct_zone = DIRECT_OPENING_ZONES_1024.get(sample_stem)

    def _summarize_one(m_bin: np.ndarray | None) -> dict[str, Any] | None:
        if m_bin is None:
            return None
        area_px = int(m_bin.sum())
        fl_band_px = int((m_bin & floor_band & floor_mask).sum())
        fl_band_bg_flat_px = int((m_bin & floor_band & (is_bg | flat_floor)).sum())

        lost_tex_px = int((tex_e_out & (~m_bin)).sum())
        lost_all_px = int((all_e_out & (~m_bin)).sum())
        lost_tex_raw_px = int((tex_e_raw_out & (~m_bin)).sum())
        lost_all_raw_px = int((all_e_raw_out & (~m_bin)).sum())

        dl_tex_pct = float(lost_tex_px) / float(prop_e_px) * 100.0 if prop_e_px > 0 else 0.0
        dl_all_pct = float(lost_all_px) / float(prop_e_px) * 100.0 if prop_e_px > 0 else 0.0
        dl_tex_raw_pct = (
            float(lost_tex_raw_px) / float(prop_e_px) * 100.0 if prop_e_px > 0 else 0.0
        )
        dl_all_raw_pct = (
            float(lost_all_raw_px) / float(prop_e_px) * 100.0 if prop_e_px > 0 else 0.0
        )

        obg_m = compute_outside_connected_bg_mask(bg_all, m_bin)
        bg_outside_px = int((m_bin & obg_m).sum())

        n_cc, _, st_m, _ = cv2.connectedComponentsWithStats(
            m_bin.astype(np.uint8), connectivity=8
        )
        cc_total = int(n_cc - 1)
        cc_ge16 = (
            int(sum(1 for i in range(1, n_cc) if int(st_m[i, cv2.CC_STAT_AREA]) >= 16))
            if n_cc > 1
            else 0
        )
        openings = _measure_bbox_enclosed_openings(
            m_bin, person_bin, is_bg, ref_bbox, direct_zone_xyxy=direct_zone
        )
        return {
            "prop_area_px": area_px,
            "prop_area_pct": round(float(area_px) / total_px * 100.0, 3),
            "detail_loss_tex_px": lost_tex_px,
            "detail_loss_tex_pct": round(dl_tex_pct, 3),
            "detail_loss_tex_raw_incl_bg_pct": round(dl_tex_raw_pct, 3),
            "detail_loss_all_px": lost_all_px,
            "detail_loss_all_pct": round(dl_all_pct, 3),
            "detail_loss_all_raw_incl_bg_pct": round(dl_all_raw_pct, 3),
            "floor_leak_band_px": fl_band_px,
            "floor_leak_band_bg_or_flat_px": fl_band_bg_flat_px,
            "bg_outside_in_prop_px": bg_outside_px,
            "num_components": cc_total,
            "num_components_ge16px": cc_ge16,
            "openings": openings,
        }

    return {
        "work_size": [ww, wh],
        "has_props_e": bool(prop_e_px > 0),
        "has_floor_contact": has_floor_contact,
        "floor_contact_reports": fc_reports,
        "floor_band_px": floor_band_px,
        "e_bridged_outside_bg_tex_ge9_px": int(
            (prop_e_bin & compute_outside_connected_bg_mask(bg_all, prop_e_bin) & (tex >= 9.0) & (~floor_band)).sum()
        ),
        "E": _summarize_one(prop_e_bin),
        "F": _summarize_one(prop_f_bin),
        "G": _summarize_one(prop_g_bin),
        "H": _summarize_one(prop_h_bin),
    }


def _concat_sheet_rows(rows: Sequence[np.ndarray]) -> np.ndarray | None:
    if not rows:
        return None
    max_w = max(r.shape[1] for r in rows)
    padded_rows: list[np.ndarray] = []
    sep_h = np.full((8, max_w, 3), 63.0 / 255.0, dtype=np.float32)
    for idx, r in enumerate(rows):
        if idx > 0:
            padded_rows.append(sep_h)
        if r.shape[1] < max_w:
            pad_right = np.full(
                (r.shape[0], max_w - r.shape[1], 3), 24.0 / 255.0, dtype=np.float32
            )
            r = np.concatenate([r, pad_right], axis=1)
        padded_rows.append(r)
    return np.concatenate(padded_rows, axis=0).astype(np.float32)


def build_e_f_g_h_crops_sheet(
    e_dir: Path,
    f_dir: Path,
    g_dir: Path,
    h_dir: Path,
    bg_stem: str = "12",
    crop_specs: Sequence[tuple[str, str, tuple[int, int, int, int]]] = CROP_SPECS_2K_H,
    panel_height: int = 440,
) -> np.ndarray | None:
    """Cắt phóng cùng toạ độ E | F | G | H trên khung 2K cho 7 vùng khó của M0-01H."""
    rows: list[np.ndarray] = []
    for stem, title, (x0, y0, x1, y1) in crop_specs:
        pair_name = f"{stem}_x_{bg_stem}"
        paths = [
            e_dir / pair_name / "quotient_bokeh_2k.png",
            f_dir / pair_name / "quotient_bokeh_2k.png",
            g_dir / pair_name / "quotient_bokeh_2k.png",
            h_dir / pair_name / "quotient_bokeh_2k.png",
        ]
        if not all(p.is_file() for p in paths):
            continue
        crops: list[np.ndarray] = []
        for p in paths:
            img = load_image_srgb_float(p)
            ih, iw = img.shape[:2]
            cx0, cy0 = max(0, min(iw - 1, x0)), max(0, min(ih - 1, y0))
            cx1, cy1 = max(cx0 + 1, min(iw, x1)), max(cy0 + 1, min(ih, y1))
            crops.append(img[cy0:cy1, cx0:cx1])
        rows.append(
            build_panel_sheet(
                crops,
                (
                    f"{title} [E: heuristic]",
                    f"{title} [F: SAM]",
                    f"{title} [G: hybrid]",
                    f"{title} [H: hybrid_h]",
                ),
                panel_height=panel_height,
            )
        )
    return _concat_sheet_rows(rows)


def build_holdout_e_h_crops_sheet(
    e_dir: Path,
    h_dir: Path,
    crop_specs: Sequence[tuple[str, str, tuple[int, int, int, int]]],
    bg_stem: str = "12",
    panel_height: int = 460,
) -> np.ndarray | None:
    """Cắt phóng cột E | H trên khung 2K cho 3 ảnh kiểm chéo (mỗi ảnh 2 vùng đạo cụ khó nhất)."""
    rows: list[np.ndarray] = []
    for stem, title, (x0, y0, x1, y1) in crop_specs:
        pair_name = f"{stem}_x_{bg_stem}"
        paths = [
            e_dir / pair_name / "quotient_bokeh_2k.png",
            h_dir / pair_name / "quotient_bokeh_2k.png",
        ]
        if not all(p.is_file() for p in paths):
            continue
        crops: list[np.ndarray] = []
        for p in paths:
            img = load_image_srgb_float(p)
            ih, iw = img.shape[:2]
            cx0, cy0 = max(0, min(iw - 1, x0)), max(0, min(ih - 1, y0))
            cx1, cy1 = max(cx0 + 1, min(iw, x1)), max(cy0 + 1, min(ih, y1))
            crops.append(img[cy0:cy1, cx0:cx1])
        rows.append(
            build_panel_sheet(
                crops,
                (f"{title} [E: heuristic]", f"{title} [H: hybrid_h]"),
                panel_height=panel_height,
            )
        )
    return _concat_sheet_rows(rows)


def build_e_f_g_crops_sheet(
    e_dir: Path,
    f_dir: Path,
    g_dir: Path,
    bg_stem: str = "12",
    crop_specs: Sequence[tuple[str, str, tuple[int, int, int, int]]] = CROP_SPECS_2K,
    panel_height: int = 520,
) -> np.ndarray | None:
    """Cắt phóng cùng toạ độ E | F | G trên khung 2K cho 4 vùng khó để chấm trực tiếp."""
    rows: list[np.ndarray] = []
    for stem, title, (x0, y0, x1, y1) in crop_specs:
        pair_name = f"{stem}_x_{bg_stem}"
        paths = [
            e_dir / pair_name / "quotient_bokeh_2k.png",
            f_dir / pair_name / "quotient_bokeh_2k.png",
            g_dir / pair_name / "quotient_bokeh_2k.png",
        ]
        if not all(p.is_file() for p in paths):
            continue
        crops: list[np.ndarray] = []
        for p in paths:
            img = load_image_srgb_float(p)
            ih, iw = img.shape[:2]
            cx0, cy0 = max(0, min(iw - 1, x0)), max(0, min(ih - 1, y0))
            cx1, cy1 = max(cx0 + 1, min(iw, x1)), max(cy0 + 1, min(ih, y1))
            crops.append(img[cy0:cy1, cx0:cx1])
        row_img = build_panel_sheet(
            crops,
            (f"{title} [E: heuristic]", f"{title} [F: SAM]", f"{title} [G: hybrid]"),
            panel_height=panel_height,
        )
        rows.append(row_img)

    if not rows:
        return None
    max_w = max(r.shape[1] for r in rows)
    padded_rows: list[np.ndarray] = []
    sep_h = np.full((8, max_w, 3), 63.0 / 255.0, dtype=np.float32)
    for idx, r in enumerate(rows):
        if idx > 0:
            padded_rows.append(sep_h)
        if r.shape[1] < max_w:
            pad_right = np.full(
                (r.shape[0], max_w - r.shape[1], 3), 24.0 / 255.0, dtype=np.float32
            )
            r = np.concatenate([r, pad_right], axis=1)
        padded_rows.append(r)
    return np.concatenate(padded_rows, axis=0).astype(np.float32)


CROP_SPECS_2K_I: tuple[tuple[str, str, tuple[int, int, int, int]], ...] = (
    ("PWD09648", "09648: Cum sen giua binh", (955, 860, 1365, 1460)),
    ("PWD09716", "09716: Chan + dot go don", (10, 1550, 470, 2010)),
    ("PWD09579", "09579: Dot go + vung tren dot", (295, 1460, 615, 1900)),
    ("PWD09716", "09716: Nu sen tren mieng binh", (20, 840, 460, 1320)),
    ("PWD09716", "09716: Mang duoi thanh ngang dot don (vung H)", (80, 1740, 260, 1920)),
    ("PWD09648", "09648: Khung cham day ban", (960, 1760, 1365, 2048)),
    ("PWD09579", "09579: Khe cham long duoi mat don", (300, 1180, 520, 1360)),
    ("PWD09601", "09601: Bien trai ban + phong toi vien (I1)", (0, 1060, 460, 2048)),
    ("PWD09716", "09716: 3 manh san duoi thanh ngang dot don (I2)", (35, 1800, 355, 1985)),
    ("PWD09600", "09600: Duoi dot don cham san (I2)", (290, 1500, 610, 1850)),
)


def measure_leak_components_2k(
    alpha_final_2k: np.ndarray,
    alpha_person_2k: np.ndarray,
    is_bg_2k: np.ndarray,
    is_shadow_2k: np.ndarray,
    flat_floor_2k: np.ndarray,
    edge_bg_2k: np.ndarray,
    p_mask_2k: np.ndarray,
    floor_bg_2k: np.ndarray | None = None,
    min_area_px: int = HYBRID_I_LEAK_MIN_AREA_PX,
) -> dict[str, Any]:
    """Đo các thành phần liên thông 8 của mảng phông/sàn lọt (>= min_area_px) trên khung 2K."""
    prop_2k = (alpha_final_2k > 0.5) & (alpha_person_2k <= 0.5)
    bg_b = is_bg_2k.astype(bool)
    sh_b = is_shadow_2k.astype(bool)
    ff_b = flat_floor_2k.astype(bool)
    eb_b = edge_bg_2k.astype(bool)
    p_b = p_mask_2k.astype(bool)
    fl_b = floor_bg_2k.astype(bool) if floor_bg_2k is not None else np.zeros_like(bg_b)

    leak_px = prop_2k & (bg_b | sh_b | ff_b | eb_b | p_b | fl_b)
    total_leak_px = int(leak_px.sum())
    if total_leak_px == 0:
        return {
            "min_area_px": int(min_area_px),
            "total_leak_px": 0,
            "num_components": 0,
            "max_bbox_wh": [0, 0],
            "max_bbox_str": "0x0",
            "max_area_px": 0,
            "components": [],
        }

    n_cc, labels, stats, _ = cv2.connectedComponentsWithStats(
        leak_px.astype(np.uint8), connectivity=8
    )
    components: list[dict[str, Any]] = []
    for cid in range(1, n_cc):
        area = int(stats[cid, cv2.CC_STAT_AREA])
        if area < int(min_area_px):
            continue
        x = int(stats[cid, cv2.CC_STAT_LEFT])
        y = int(stats[cid, cv2.CC_STAT_TOP])
        cw = int(stats[cid, cv2.CC_STAT_WIDTH])
        ch = int(stats[cid, cv2.CC_STAT_HEIGHT])
        cm = labels == cid
        counts = {
            "edge_bg": int((cm & eb_b).sum()),
            "is_bg": int((cm & bg_b).sum()),
            "P": int((cm & p_b).sum()),
            "flat_floor": int((cm & ff_b).sum()),
            "floor_shadow": int((cm & fl_b).sum()),
            "is_shadow": int((cm & sh_b).sum()),
        }
        dominant = max(counts, key=lambda k: counts[k])
        components.append(
            {
                "bbox_xyxy": [x, y, x + cw - 1, y + ch - 1],
                "width": cw,
                "height": ch,
                "bbox_wh_str": f"{cw}x{ch}",
                "area_px": area,
                "dominant_type": dominant,
                "type_counts": {k: v for k, v in counts.items() if v > 0},
            }
        )

    components.sort(key=lambda d: (max(int(d["width"]), int(d["height"])), int(d["area_px"])), reverse=True)
    if components:
        top = components[0]
        max_wh = [int(top["width"]), int(top["height"])]
        max_str = str(top["bbox_wh_str"])
        max_area = int(top["area_px"])
    else:
        max_wh = [0, 0]
        max_str = "0x0"
        max_area = 0

    return {
        "min_area_px": int(min_area_px),
        "total_leak_px": total_leak_px,
        "num_components": len(components),
        "max_bbox_wh": max_wh,
        "max_bbox_str": max_str,
        "max_area_px": max_area,
        "components": components,
    }


def compute_2k_prop_leaks(
    alpha_final_full: np.ndarray,
    alpha_person_full: np.ndarray,
    work_maps_e: dict[str, Any],
    edge_bg_work: np.ndarray,
    placement: PlacementResult,
    bg_w2k: int,
    bg_h2k: int,
    solid_bboxes_xyxy: Sequence[Sequence[int]] = (),
    flat_bg_luma_min: float = HYBRID_FLAT_BG_LUMA_MIN,
    flat_bg_sat_max: float = HYBRID_FLAT_BG_SAT_MAX,
    flat_bg_tex_max: float = HYBRID_FLAT_BG_TEX_MAX,
    floor_luma_min: float = HYBRID_I_FLOOR_LUMA_MIN,
    floor_sat_max: float = HYBRID_I_FLOOR_SAT_MAX,
    min_area_px: int = HYBRID_I_LEAK_MIN_AREA_PX,
) -> dict[str, Any]:
    """Đo `leaks` trên khung 2K sau đặt vị trí: gồm cả bản phông/sàn thông ngoài (chính) lẫn công thức thô (raw)."""
    sh, sw = alpha_final_full.shape[:2]
    wh, ww = work_maps_e["is_bg"].shape[:2]

    af_full = alpha_final_full.astype(np.float32)
    ap_full = (
        cv2.resize(alpha_person_full.astype(np.float32), (sw, sh), interpolation=cv2.INTER_LINEAR)
        if alpha_person_full.shape[:2] != (sh, sw)
        else alpha_person_full.astype(np.float32)
    )
    af_2k = np.clip(warp_subject_to_canvas(af_full, placement, bg_w2k, bg_h2k), 0.0, 1.0)
    ap_2k = np.clip(warp_subject_to_canvas(ap_full, placement, bg_w2k, bg_h2k), 0.0, 1.0)

    is_bg_w = work_maps_e["is_bg"].astype(bool)
    is_sh_w = work_maps_e["is_shadow"].astype(bool)
    ff_w = work_maps_e["flat_floor"].astype(bool)
    eb_w = edge_bg_work.astype(bool)
    lr_w = work_maps_e["luma_ratio"]
    sat_w = work_maps_e["sat_wb"]
    tex_w = work_maps_e["tex"]
    p_w = (lr_w >= flat_bg_luma_min) & (sat_w < flat_bg_sat_max) & (tex_w < flat_bg_tex_max)
    person_w = work_maps_e["a_person_work"] > 0.5
    prop_w = (
        cv2.resize(af_full, (ww, wh), interpolation=cv2.INTER_AREA) > 0.5
    ) & (~person_w)

    # 1) Bản chính: phông thông ra ngoài (is_bg | P | flat_floor | edge_bg) + bóng/sàn thông ngoài nửa dưới đôn chạm sàn
    ext_bg_w = compute_outside_connected_bg_mask(is_bg_w | p_w | ff_w | eb_w, prop_w)
    ext_floor_w = np.zeros((wh, ww), dtype=bool)
    if solid_bboxes_xyxy:
        _, _, fc_reps = evaluate_solid_floor_contact(
            solid_bboxes_xyxy=solid_bboxes_xyxy,
            floor_or_bg_mask=work_maps_e["floor_or_bg_mask"],
            person_bin=person_w,
        )
        floor_safe = (lr_w >= float(floor_luma_min)) & (sat_w < float(floor_sat_max)) & (~person_w)
        bg_floor_w = is_bg_w | p_w | ff_w | floor_safe
        k3 = np.ones((3, 3), dtype=np.uint8)
        seed_fl = bg_floor_w & (~(cv2.dilate(prop_w.astype(np.uint8), k3) > 0))
        for fc_rep in fc_reps:
            if not bool(fc_rep["floor_contact"]):
                continue
            sx0, sy0, sx1, sy1 = [int(v) for v in fc_rep["bbox_xyxy"]]
            ymid = (sy0 + sy1) // 2
            lower = np.zeros((wh, ww), dtype=bool)
            lower[max(0, ymid) : min(wh, sy1 + 1), max(0, sx0) : min(ww, sx1 + 1)] = True
            conn = np.zeros((wh, ww), dtype=bool)
            conn[max(0, ymid) : min(wh, sy1 + 5), max(0, sx0 - 4) : min(ww, sx1 + 5)] = True
            bfl_c = bg_floor_w & conn
            if not bool(bfl_c.any()):
                continue
            _, lbl_fl, _, _ = cv2.connectedComponentsWithStats(bfl_c.astype(np.uint8), connectivity=8)
            ext_ids = set(np.unique(lbl_fl[bfl_c & seed_fl]).tolist()) - {0}
            if ext_ids:
                ext_floor_w |= lower & np.isin(lbl_fl, list(ext_ids))

    def _warp_work_bool(mask_w: np.ndarray) -> np.ndarray:
        if not bool(mask_w.any()):
            return np.zeros((bg_h2k, bg_w2k), dtype=bool)
        full_m = cv2.resize(mask_w.astype(np.float32), (sw, sh), interpolation=cv2.INTER_LINEAR)
        return warp_subject_to_canvas(full_m, placement, bg_w2k, bg_h2k) > 0.5

    # Giao tại độ phân giải gốc của bản đồ 1024 (`prop_w`) trước khi ánh xạ sang 2K
    # để tránh lỗi răng cưa nội suy 0.5 px dọc biên thẳng giữa pixel gỗ (is_bg=False) và nền (af<=0.5).
    ext_bg_hit_w = ext_bg_w & prop_w
    ext_fl_hit_w = ext_floor_w & prop_w
    primary = measure_leak_components_2k(
        alpha_final_2k=af_2k,
        alpha_person_2k=ap_2k,
        is_bg_2k=_warp_work_bool(is_bg_w & ext_bg_hit_w),
        is_shadow_2k=_warp_work_bool(is_sh_w & ext_fl_hit_w),
        flat_floor_2k=_warp_work_bool(ff_w & (ext_bg_hit_w | ext_fl_hit_w)),
        edge_bg_2k=_warp_work_bool(eb_w & ext_bg_hit_w),
        p_mask_2k=_warp_work_bool(p_w & (ext_bg_hit_w | ext_fl_hit_w)),
        floor_bg_2k=_warp_work_bool(ext_fl_hit_w & (~is_bg_w) & (~p_w) & (~ff_w)),
        min_area_px=min_area_px,
    )

    # 2) Bản công thức pixel thô (raw, gồm cả is_shadow nằm trong bình gốm / mặt đợt gỗ)
    raw_all = measure_leak_components_2k(
        alpha_final_2k=af_2k,
        alpha_person_2k=ap_2k,
        is_bg_2k=_warp_work_bool(is_bg_w),
        is_shadow_2k=_warp_work_bool(is_sh_w),
        flat_floor_2k=_warp_work_bool(ff_w),
        edge_bg_2k=_warp_work_bool(eb_w),
        p_mask_2k=_warp_work_bool(p_w),
        floor_bg_2k=None,
        min_area_px=min_area_px,
    )
    primary["raw_pixel_formula"] = {
        "total_leak_px": raw_all["total_leak_px"],
        "num_components": raw_all["num_components"],
        "max_bbox_wh": raw_all["max_bbox_wh"],
        "max_bbox_str": raw_all["max_bbox_str"],
        "max_area_px": raw_all["max_area_px"],
        "top_components": raw_all["components"][:5],
    }
    return primary


def render_leaks_preview(
    img_2k_srgb: np.ndarray,
    leaks_info: dict[str, Any],
    title: str,
) -> np.ndarray:
    """Vẽ khung đỏ quanh mọi thành phần phông/sàn lọt >= 64 px lên ảnh ghép 2K."""
    canvas = np.clip(np.round(np.clip(img_2k_srgb.astype(np.float32), 0.0, 1.0) * 255.0), 0, 255).astype(
        np.uint8
    )
    _ch, cw = canvas.shape[:2]
    for comp in leaks_info.get("components") or []:
        x0, y0, x1, y1 = [int(v) for v in comp["bbox_xyxy"]]
        cv2.rectangle(canvas, (x0, y0), (x1, y1), (239, 48, 48), 3)
        tag = f"{comp['bbox_wh_str']} ({comp['dominant_type']})"
        tx = max(4, min(cw - 180, x0))
        ty = max(56, y0 - 6)
        cv2.putText(
            canvas,
            tag,
            (tx, ty),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (239, 48, 48),
            2,
            cv2.LINE_AA,
        )
    header = (
        f"{title} | leaks>={leaks_info.get('min_area_px', 64)}px: "
        f"n={leaks_info.get('num_components', 0)}, max={leaks_info.get('max_bbox_str', '0x0')}"
    )
    cv2.rectangle(canvas, (0, 0), (cw, 44), (24, 24, 27), -1)
    cv2.putText(
        canvas,
        header,
        (12, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.68,
        (244, 244, 245),
        2,
        cv2.LINE_AA,
    )
    return canvas.astype(np.float32) / 255.0


def compute_e_h_i_prop_metrics(
    work_maps_e: dict[str, Any],
    alpha_prop_h_full: np.ndarray | None,
    alpha_prop_i_full: np.ndarray,
    edge_bg_work: np.ndarray,
    solid_bboxes_xyxy: Sequence[Sequence[int]],
    sample_stem: str = "",
    flat_bg_luma_min: float = HYBRID_FLAT_BG_LUMA_MIN,
    flat_bg_sat_max: float = HYBRID_FLAT_BG_SAT_MAX,
    flat_bg_tex_max: float = HYBRID_FLAT_BG_TEX_MAX,
    floor_band_px: int = HYBRID_H_FLOOR_BAND_PX,
    floor_luma_min: float = HYBRID_I_FLOOR_LUMA_MIN,
    floor_sat_max: float = HYBRID_I_FLOOR_SAT_MAX,
) -> dict[str, Any]:
    """Tính bảng đối chiếu E | H | I (hoặc E | I cho kiểm chéo mới) ở độ phân giải 1024 cho M0-01I."""
    alpha_prop_e_work = work_maps_e["alpha_prop_work"]
    a_person_work = work_maps_e["a_person_work"]
    wh, ww = alpha_prop_e_work.shape[:2]
    total_px = float(max(1, wh * ww))

    def _to_work_bin(arr_full: np.ndarray, person_b: np.ndarray) -> np.ndarray:
        if arr_full.shape[:2] != (wh, ww):
            w_arr = cv2.resize(
                arr_full.astype(np.float32), (ww, wh), interpolation=cv2.INTER_AREA
            )
        else:
            w_arr = arr_full.astype(np.float32)
        return (w_arr > 0.5) & (~person_b)

    person_bin = a_person_work > 0.5
    prop_e_bin = (alpha_prop_e_work > 0.5) & (~person_bin)
    prop_i_bin = _to_work_bin(alpha_prop_i_full, person_bin)
    prop_h_bin = (
        _to_work_bin(alpha_prop_h_full, person_bin) if alpha_prop_h_full is not None else None
    )

    is_bg = work_maps_e["is_bg"]
    is_shadow = work_maps_e["is_shadow"]
    flat_floor = work_maps_e["flat_floor"]
    floor_mask = work_maps_e["floor_or_bg_mask"]
    tex = work_maps_e["tex"]
    luma_ratio = work_maps_e["luma_ratio"]
    sat_wb = work_maps_e["sat_wb"]
    eb_bool = edge_bg_work.astype(bool) & (~person_bin)

    floor_band, _, fc_reports = evaluate_solid_floor_contact(
        solid_bboxes_xyxy=solid_bboxes_xyxy,
        floor_or_bg_mask=floor_mask,
        person_bin=person_bin,
        floor_band_px=floor_band_px,
    )
    has_floor_contact = any(bool(r["floor_contact"]) for r in fc_reports)

    p_mask = (
        (luma_ratio >= flat_bg_luma_min) & (sat_wb < flat_bg_sat_max) & (tex < flat_bg_tex_max)
    )
    bg_all_h = is_bg | p_mask
    bg_all_i = is_bg | p_mask | eb_bool

    # Vùng sàn sáng/ám ấm thông ra ngoài trong nửa dưới đôn chạm sàn (để tính riêng phần E giữ nhầm ở I2)
    floor_leak_in_e = np.zeros((wh, ww), dtype=bool)
    if has_floor_contact:
        floor_safe = (luma_ratio >= float(floor_luma_min)) & (sat_wb < float(floor_sat_max)) & (~person_bin)
        bg_fl = is_bg | p_mask | flat_floor | floor_safe
        k3 = np.ones((3, 3), dtype=np.uint8)
        seed_e = bg_fl & (~(cv2.dilate(prop_e_bin.astype(np.uint8), k3) > 0))
        for fc_rep in fc_reports:
            if not bool(fc_rep["floor_contact"]):
                continue
            sx0, sy0, sx1, sy1 = [int(v) for v in fc_rep["bbox_xyxy"]]
            ymid = (sy0 + sy1) // 2
            lower = np.zeros((wh, ww), dtype=bool)
            lower[max(0, ymid) : min(wh, sy1 + 1), max(0, sx0) : min(ww, sx1 + 1)] = True
            conn = np.zeros((wh, ww), dtype=bool)
            conn[max(0, ymid) : min(wh, sy1 + 5), max(0, sx0 - 4) : min(ww, sx1 + 5)] = True
            bfl_c = bg_fl & conn
            if not bool(bfl_c.any()):
                continue
            _, fl_lbl, _, _ = cv2.connectedComponentsWithStats(bfl_c.astype(np.uint8), connectivity=8)
            ext_ids = set(np.unique(fl_lbl[bfl_c & seed_e]).tolist()) - {0}
            if ext_ids:
                floor_leak_in_e |= prop_e_bin & lower & np.isin(fl_lbl, list(ext_ids))

    prop_e_px = int(prop_e_bin.sum())
    # Đạo cụ thật của E (loại phông bắc cầu is_bg/flat_floor, phông chạm biên edge_bg, và sàn thông ngoài dưới đôn chạm sàn)
    prop_e_real = prop_e_bin & (~is_bg) & (~flat_floor) & (~eb_bool) & (~floor_leak_in_e)
    tex_e_out = prop_e_real & (tex >= HYBRID_DETAIL_TEX_MIN) & (~floor_band)
    all_e_out = prop_e_real & (~is_shadow) & (~floor_band)
    # Số gốc (raw) giữ đúng định nghĩa H để so trực tiếp không giấu lệch
    tex_e_raw_out = prop_e_bin & (tex >= HYBRID_DETAIL_TEX_MIN) & (~floor_band)
    all_e_raw_out = prop_e_bin & (~is_shadow) & (~floor_band)

    union_all = prop_e_bin | prop_i_bin | (prop_h_bin if prop_h_bin is not None else False)
    ref_bbox: tuple[int, int, int, int] | None = None
    if bool(union_all.any()):
        yu, xu = np.nonzero(union_all)
        ref_bbox = (int(xu.min()), int(yu.min()), int(xu.max()), int(yu.max()))
    direct_zone = DIRECT_OPENING_ZONES_1024.get(sample_stem)

    def _summarize_one(m_bin: np.ndarray | None) -> dict[str, Any] | None:
        if m_bin is None:
            return None
        area_px = int(m_bin.sum())
        fl_band_px = int((m_bin & floor_band & floor_mask).sum())
        fl_band_bg_flat_px = int((m_bin & floor_band & (is_bg | flat_floor)).sum())

        lost_tex_px = int((tex_e_out & (~m_bin)).sum())
        lost_all_px = int((all_e_out & (~m_bin)).sum())
        lost_tex_raw_px = int((tex_e_raw_out & (~m_bin)).sum())
        lost_all_raw_px = int((all_e_raw_out & (~m_bin)).sum())

        dl_tex_pct = float(lost_tex_px) / float(prop_e_px) * 100.0 if prop_e_px > 0 else 0.0
        dl_all_pct = float(lost_all_px) / float(prop_e_px) * 100.0 if prop_e_px > 0 else 0.0
        dl_tex_raw_pct = (
            float(lost_tex_raw_px) / float(prop_e_px) * 100.0 if prop_e_px > 0 else 0.0
        )
        dl_all_raw_pct = (
            float(lost_all_raw_px) / float(prop_e_px) * 100.0 if prop_e_px > 0 else 0.0
        )

        obg_h = compute_outside_connected_bg_mask(bg_all_h, m_bin)
        obg_i = compute_outside_connected_bg_mask(bg_all_i, m_bin)
        bg_outside_px = int((m_bin & obg_h).sum())
        bg_outside_incl_eb_px = int((m_bin & obg_i).sum())

        n_cc, _, st_m, _ = cv2.connectedComponentsWithStats(
            m_bin.astype(np.uint8), connectivity=8
        )
        cc_total = int(n_cc - 1)
        cc_ge16 = (
            int(sum(1 for i in range(1, n_cc) if int(st_m[i, cv2.CC_STAT_AREA]) >= 16))
            if n_cc > 1
            else 0
        )
        openings = _measure_bbox_enclosed_openings(
            m_bin, person_bin, is_bg, ref_bbox, direct_zone_xyxy=direct_zone
        )
        return {
            "prop_area_px": area_px,
            "prop_area_pct": round(float(area_px) / total_px * 100.0, 3),
            "detail_loss_tex_px": lost_tex_px,
            "detail_loss_tex_pct": round(dl_tex_pct, 3),
            "detail_loss_tex_raw_incl_bg_pct": round(dl_tex_raw_pct, 3),
            "detail_loss_all_px": lost_all_px,
            "detail_loss_all_pct": round(dl_all_pct, 3),
            "detail_loss_all_raw_incl_bg_pct": round(dl_all_raw_pct, 3),
            "floor_leak_band_px": fl_band_px,
            "floor_leak_band_bg_or_flat_px": fl_band_bg_flat_px,
            "bg_outside_in_prop_px": bg_outside_px,
            "bg_outside_incl_edge_bg_in_prop_px": bg_outside_incl_eb_px,
            "edge_bg_in_prop_px": int((m_bin & eb_bool).sum()),
            "num_components": cc_total,
            "num_components_ge16px": cc_ge16,
            "openings": openings,
        }

    return {
        "work_size": [ww, wh],
        "has_props_e": bool(prop_e_px > 0),
        "has_floor_contact": has_floor_contact,
        "floor_contact_reports": fc_reports,
        "floor_band_px": floor_band_px,
        "edge_bg_total_px": int(eb_bool.sum()),
        "edge_bg_in_e_px": int((prop_e_bin & eb_bool).sum()),
        "floor_leak_in_e_px": int(floor_leak_in_e.sum()),
        "E": _summarize_one(prop_e_bin),
        "H": _summarize_one(prop_h_bin),
        "I": _summarize_one(prop_i_bin),
    }


def build_e_h_i_crops_sheet(
    e_dirs: Sequence[Path],
    h_dir: Path,
    i_dir: Path,
    bg_stem: str = "12",
    crop_specs: Sequence[tuple[str, str, tuple[int, int, int, int]]] = CROP_SPECS_2K_I,
    panel_height: int = 440,
) -> np.ndarray | None:
    """Cắt phóng cùng toạ độ E | H | I trên khung 2K cho 10 vùng kiểm định M0-01I."""
    rows: list[np.ndarray] = []
    for stem, title, (x0, y0, x1, y1) in crop_specs:
        pair_name = f"{stem}_x_{bg_stem}"
        e_path = next(
            (d / pair_name / "quotient_bokeh_2k.png" for d in e_dirs if (d / pair_name / "quotient_bokeh_2k.png").is_file()),
            None,
        )
        h_path = h_dir / pair_name / "quotient_bokeh_2k.png"
        i_path = i_dir / pair_name / "quotient_bokeh_2k.png"
        if e_path is None or not h_path.is_file() or not i_path.is_file():
            continue
        crops: list[np.ndarray] = []
        for p in (e_path, h_path, i_path):
            img = load_image_srgb_float(p)
            ih, iw = img.shape[:2]
            cx0, cy0 = max(0, min(iw - 1, x0)), max(0, min(ih - 1, y0))
            cx1, cy1 = max(cx0 + 1, min(iw, x1)), max(cy0 + 1, min(ih, y1))
            crops.append(img[cy0:cy1, cx0:cx1])
        rows.append(
            build_panel_sheet(
                crops,
                (f"{title} [E: heuristic]", f"{title} [H: hybrid_h]", f"{title} [I: hybrid_i]"),
                panel_height=panel_height,
            )
        )
    return _concat_sheet_rows(rows)


def build_holdout_e_i_crops_sheet(
    e_dir: Path,
    i_dir: Path,
    crop_specs: Sequence[tuple[str, str, tuple[int, int, int, int]]],
    bg_stem: str = "12",
    panel_height: int = 440,
) -> np.ndarray | None:
    """Cắt phóng cột E | I trên khung 2K cho 3 ảnh kiểm chéo mới (2 vùng khó + vùng leak_max_bbox)."""
    rows: list[np.ndarray] = []
    for stem, title, (x0, y0, x1, y1) in crop_specs:
        pair_name = f"{stem}_x_{bg_stem}"
        paths = [
            e_dir / pair_name / "quotient_bokeh_2k.png",
            i_dir / pair_name / "quotient_bokeh_2k.png",
        ]
        if not all(p.is_file() for p in paths):
            continue
        crops: list[np.ndarray] = []
        for p in paths:
            img = load_image_srgb_float(p)
            ih, iw = img.shape[:2]
            cx0, cy0 = max(0, min(iw - 1, x0)), max(0, min(ih - 1, y0))
            cx1, cy1 = max(cx0 + 1, min(iw, x1)), max(cy0 + 1, min(ih, y1))
            crops.append(img[cy0:cy1, cx0:cx1])
        rows.append(
            build_panel_sheet(
                crops,
                (f"{title} [E: heuristic]", f"{title} [I: hybrid_i]"),
                panel_height=panel_height,
            )
        )
    return _concat_sheet_rows(rows)


def _run_worker(req_path: Path, res_path: Path) -> int:
    """Tiến trình con offline (`w_segment`): nạp SAM 2.1 Small fp32 trên MPS, suy luận cho 1 ảnh."""
    req = json.loads(req_path.read_text(encoding="utf-8"))
    cache_dir = Path(req["hf_cache_dir"])
    configure_offline_env(cache_dir)
    os.environ["PYTORCH_ENABLE_MPS_FALLBACK"] = "0"

    input_npy = Path(req["input_npy"])
    output_npy = Path(req["output_npy"])
    model_dir = Path(req["model_dir"])
    prompts: list[dict[str, Any]] = list(req["prompts"])
    skip_size_check = bool(req.get("skip_size_check", False))

    result: dict[str, Any] = {
        "status": "ERROR",
        "dtype": "fp32",
        "num_objects": len(prompts),
    }

    with socket_blocker():
        try:
            st_file = model_dir / "model.safetensors"
            if not st_file.is_file():
                raise FileNotFoundError(f"Thiếu model.safetensors tại {st_file}")
            st_size = st_file.stat().st_size
            if not skip_size_check and st_size != EXPECTED_SAM_SAFETENSORS_BYTES:
                raise RuntimeError(
                    f"Kích thước model.safetensors lệch chuẩn: {st_size} != {EXPECTED_SAM_SAFETENSORS_BYTES}"
                )

            import torch
            import transformers

            device = "mps" if torch.backends.mps.is_available() else "cpu"
            if device == "mps":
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

            t_load0 = time.perf_counter()
            processor = transformers.Sam2Processor.from_pretrained(
                str(model_dir),
                local_files_only=True,
            )
            model = transformers.Sam2Model.from_pretrained(
                str(model_dir),
                local_files_only=True,
            )
            model.to(device=device, dtype=torch.float32).eval()
            if device == "mps":
                torch.mps.synchronize()
                torch.mps.empty_cache()
            load_s = time.perf_counter() - t_load0
            result["load_s"] = round(load_s, 3)

            rgb_u8 = np.load(str(input_npy))
            boxes_batch = [[[float(v) for v in p["bbox_xyxy"]] for p in prompts]]
            points_batch = [
                [list(p["positive_points_xy"]) + list(p["negative_points_xy"]) for p in prompts]
            ]
            labels_batch = [
                [
                    [1] * len(p["positive_points_xy"]) + [0] * len(p["negative_points_xy"])
                    for p in prompts
                ]
            ]

            inputs = processor(
                images=rgb_u8,
                input_points=points_batch,
                input_labels=labels_batch,
                input_boxes=boxes_batch,
                return_tensors="pt",
            )
            orig_sizes = inputs["original_sizes"]
            model_inputs: dict[str, Any] = {}
            for key, val in inputs.items():
                if key in ("original_sizes", "reshaped_input_sizes"):
                    continue
                if isinstance(val, torch.Tensor):
                    model_inputs[key] = (
                        val.to(device=device, dtype=torch.float32)
                        if val.is_floating_point()
                        else val.to(device=device)
                    )
                else:
                    model_inputs[key] = val

            cpu_fallback_ops: list[str] = []
            cpu_fallback_s = 0.0
            active_device = device

            t_inf0 = time.perf_counter()
            try:
                with torch.no_grad():
                    outputs = model(**model_inputs, multimask_output=True)
                if active_device == "mps":
                    torch.mps.synchronize()
            except NotImplementedError as mps_exc:
                cpu_fallback_ops.append(str(mps_exc))
                active_device = "mps_with_cpu_fallback"
                t_cpu0 = time.perf_counter()
                model.to(device="cpu", dtype=torch.float32).eval()
                cpu_inputs = {
                    k: (v.to(device="cpu") if isinstance(v, torch.Tensor) else v)
                    for k, v in model_inputs.items()
                }
                with torch.no_grad():
                    outputs = model(**cpu_inputs, multimask_output=True)
                cpu_fallback_s = time.perf_counter() - t_cpu0

            post_masks = processor.post_process_masks(
                outputs.pred_masks.cpu(),
                orig_sizes,
                binarize=False,
            )[0]
            logits_np = post_masks.float().cpu().numpy().astype(np.float32)
            ious_np = outputs.iou_scores[0].float().cpu().numpy().astype(np.float32)
            infer_s = time.perf_counter() - t_inf0

            chosen_stack: list[np.ndarray] = []
            obj_reports: list[dict[str, Any]] = []
            warnings_list: list[str] = []
            for oi, p in enumerate(prompts):
                sel = select_sam_candidate_mask(
                    logits_np[oi],
                    ious_np[oi],
                    component_area_px=int(p["component_area_px"]),
                )
                chosen_stack.append(sel.pop("chosen_logits"))
                sel["object_index"] = int(p["object_index"])
                if "part_type" in p:
                    sel["part_type"] = p["part_type"]
                if sel["warning"]:
                    warnings_list.append(str(sel["warning"]))
                obj_reports.append(sel)

            out_arr = np.stack(chosen_stack, axis=0).astype(np.float32)
            has_nan = bool(np.isnan(out_arr).any())
            has_inf = bool(np.isinf(out_arr).any())
            np.save(str(output_npy), out_arr)

            del inputs, model_inputs, outputs, post_masks
            gc.collect()
            if device == "mps":
                torch.mps.empty_cache()

            fp = get_phys_footprint_bytes()
            mps_driver = int(torch.mps.driver_allocated_memory()) if device == "mps" else 0
            mps_current = int(torch.mps.current_allocated_memory()) if device == "mps" else 0

            result.update(
                {
                    "status": "OK",
                    "device": active_device,
                    "infer_s": round(infer_s, 3),
                    "cpu_fallback_ops": cpu_fallback_ops,
                    "cpu_fallback_s": round(cpu_fallback_s, 3),
                    "has_nan": has_nan,
                    "has_inf": has_inf,
                    "objects": obj_reports,
                    "warnings": warnings_list,
                    "worker_self_phys_footprint_bytes": fp["phys_footprint_bytes"],
                    "worker_self_lifetime_max_bytes": fp["lifetime_max_phys_footprint_bytes"],
                    "mps_driver_allocated_bytes": mps_driver,
                    "mps_current_allocated_bytes": mps_current,
                    "output_shape": list(out_arr.shape),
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
            err_msg = f"{type(exc).__name__}: {exc}"
            low = err_msg.lower()
            status = (
                "OOM"
                if ("out of memory" in low or ("mps" in low and "memory" in low))
                else "ERROR"
            )
            result["status"] = status
            result["error"] = err_msg
            result["traceback"] = traceback.format_exc()
            try:
                fp = get_phys_footprint_bytes()
                result["worker_self_lifetime_max_bytes"] = fp["lifetime_max_phys_footprint_bytes"]
            except OSError:
                pass
            res_path.write_text(
                json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            return 1


def _spawn_worker_and_monitor(req: dict[str, Any], tmp_dir: Path) -> dict[str, Any]:
    """Chạy 1 worker SAM 2.1 tuần tự, poll ri_phys_footprint, xác nhận PID đã thoát hẳn."""
    pressure = get_memory_pressure_level()
    if pressure >= 2:
        raise RuntimeError(
            f"Áp lực RAM ở mức cao (kern.memorystatus_vm_pressure_level={pressure}) — dừng spawn SAM."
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

    deadline = time.monotonic() + 5.0
    while psutil.pid_exists(proc.pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    pid_still_alive = psutil.pid_exists(proc.pid)

    if res_path.exists():
        res = json.loads(res_path.read_text(encoding="utf-8"))
    else:
        res = {
            "status": "TIMEOUT" if timed_out else "CRASHED",
            "error": (stderr_txt or stdout_txt or "Worker SAM không ghi res.json").strip()[-1000:],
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
    res["mps_current_allocated_gb"] = round(
        int(res.get("mps_current_allocated_bytes", 0)) / (1024**3), 3
    )
    return res


def _run_sam_worker_subprocess(
    rgb_work_u8: np.ndarray,
    prompts: list[dict[str, Any]],
    model_dir: Path,
) -> tuple[list[np.ndarray], dict[str, Any]]:
    """Lưu ảnh cỡ 1024 vào thư mục tạm, gọi subprocess worker SAM và đọc logits đầu ra."""
    assert_photoshop_closed()
    if not model_dir.exists():
        raise FileNotFoundError(f"Thiếu thư mục model SAM 2.1 tại {model_dir}")

    tmp_run = Path(tempfile.mkdtemp(prefix="m0_01g_sam_"))
    try:
        in_npy = tmp_run / "rgb_work_1024.npy"
        out_npy = tmp_run / "sam_logits.npy"
        np.save(str(in_npy), rgb_work_u8)
        req = {
            "input_npy": str(in_npy),
            "output_npy": str(out_npy),
            "model_dir": str(model_dir),
            "hf_cache_dir": str(tmp_run / "hf_cache"),
            "prompts": prompts,
        }
        worker_res = _spawn_worker_and_monitor(req, tmp_run)
        if worker_res.get("status") != "OK" or not out_npy.is_file():
            err = worker_res.get("error") or "Worker SAM thất bại không rõ lỗi."
            raise RuntimeError(f"Worker SAM 2.1 lỗi ({worker_res.get('status')}): {err}")
        logits_arr = np.load(str(out_npy)).astype(np.float32)
        logits_list = [logits_arr[i] for i in range(logits_arr.shape[0])]
        return logits_list, worker_res
    finally:
        shutil.rmtree(tmp_run, ignore_errors=True)


SamRunnerFn = Callable[
    [np.ndarray, list[dict[str, Any]], Path],
    tuple[list[np.ndarray], dict[str, Any]],
]


def resolve_prop_mask_with_source(
    rgb_srgb: np.ndarray,
    alpha_person: np.ndarray,
    prop_mask_source: str = PROP_MASK_SOURCE_HEURISTIC,
    model_dir: Path = SAM_MODEL_DIR,
    drop_tall_side_props: bool = False,
    flat_floor_tex_max: float = 4.5,
    flat_floor_ring_ratio_min: float = 0.50,
    hole_max_bg_ratio: float = 0.15,
    feather_sigma: float = 1.5,
    solid_open_px: int = DEFAULT_SOLID_OPEN_PX,
    alpha_prop_f_ref: np.ndarray | None = None,
    alpha_prop_g_ref: np.ndarray | None = None,
    alpha_prop_h_ref: np.ndarray | None = None,
    sample_stem: str = "",
    sam_runner: SamRunnerFn | None = None,
) -> dict[str, Any]:
    """Tính mask người + đạo cụ theo nguồn `heuristic` (E), `sam` (F), `hybrid` (G), `hybrid_h` (H) hoặc `hybrid_i` (I)."""
    if prop_mask_source not in PROP_MASK_SOURCES:
        raise ValueError(
            f"Nguồn mask đạo cụ không hợp lệ: {prop_mask_source} (chọn trong {PROP_MASK_SOURCES})"
        )

    if prop_mask_source == PROP_MASK_SOURCE_HEURISTIC:
        af_e, ap_e, sm_e, info_e = estimate_person_and_props_mask(
            rgb_srgb,
            alpha_person,
            feather_sigma=feather_sigma,
            drop_tall_side_props=drop_tall_side_props,
            flat_floor_tex_max=flat_floor_tex_max,
            flat_floor_ring_ratio_min=flat_floor_ring_ratio_min,
            hole_max_bg_ratio=hole_max_bg_ratio,
        )
        return {
            "prop_mask_source": PROP_MASK_SOURCE_HEURISTIC,
            "alpha_final": af_e,
            "alpha_prop": ap_e,
            "shadow_map": sm_e,
            "prop_info": info_e,
            "heuristic_alpha_final": af_e,
            "heuristic_alpha_prop": ap_e,
            "heuristic_shadow_map": sm_e,
            "sam_info": None,
            "e_vs_f": None,
            "e_f_g": None,
            "e_f_g_h": None,
            "e_h_i": None,
            "edge_bg_work": None,
            "work_maps_e": None,
            "solid_bboxes_xyxy": [],
            "prompts_preview": None,
        }

    work = compute_m0_01e_work_maps(
        rgb_srgb,
        alpha_person,
        feather_sigma=feather_sigma,
        drop_tall_side_props=drop_tall_side_props,
        flat_floor_tex_max=flat_floor_tex_max,
        flat_floor_ring_ratio_min=flat_floor_ring_ratio_min,
        hole_max_bg_ratio=hole_max_bg_ratio,
    )

    is_hybrid_g = prop_mask_source == PROP_MASK_SOURCE_HYBRID
    is_hybrid_h = prop_mask_source == PROP_MASK_SOURCE_HYBRID_H
    is_hybrid_i = prop_mask_source == PROP_MASK_SOURCE_HYBRID_I
    is_any_hybrid = is_hybrid_g or is_hybrid_h or is_hybrid_i

    edge_bg_work: np.ndarray | None = None
    if is_hybrid_i:
        edge_bg_work = compute_edge_bg_mask(
            tex=work["tex"],
            luma_ratio=work["luma_ratio"],
            sat_wb=work["sat_wb"],
            alpha_person_work=work["a_person_work"],
        )

    part_counts: dict[str, int] | None = None
    if is_any_hybrid:
        prompts, part_counts = build_hybrid_sam_prompts(
            alpha_prop_work=work["alpha_prop_work"],
            alpha_person_work=work["a_person_work"],
            floor_or_bg_mask=work["floor_or_bg_mask"],
            solid_open_px=solid_open_px,
            edge_bg_mask=edge_bg_work if is_hybrid_i else None,
        )
    else:
        prompts = build_sam_auto_prompts(
            alpha_prop_work=work["alpha_prop_work"],
            alpha_person_work=work["a_person_work"],
            floor_or_bg_mask=work["floor_or_bg_mask"],
        )

    h, w = rgb_srgb.shape[:2]
    a_person_full = np.clip(np.nan_to_num(alpha_person.astype(np.float32), nan=0.0), 0.0, 1.0)
    if a_person_full.shape[:2] != (h, w):
        a_person_full = cv2.resize(a_person_full, (w, h), interpolation=cv2.INTER_LINEAR).astype(
            np.float32
        )

    solid_bboxes = [
        list(p["component_bbox_xyxy"]) for p in prompts if p.get("part_type") == "solid"
    ]
    hybrid_meta: dict[str, Any] | None = None
    wh_w, ww_w = work["small_rgb"].shape[:2]

    if not prompts:
        alpha_prop_out = np.zeros((h, w), dtype=np.float32)
        alpha_final = a_person_full.copy()
        shadow_map = work["shadow_map"]
        sam_info: dict[str, Any] = {
            "skipped": True,
            "reason": "no_prop_components_in_m0_01e",
            "model_dir": str(model_dir),
            "num_objects": 0,
            "num_solid_objects": 0 if is_any_hybrid else None,
            "num_thin_objects": 0 if is_any_hybrid else None,
            "num_dropped_thin_fallback": 0 if (is_hybrid_h or is_hybrid_i) else None,
            "solid_open_px": solid_open_px if is_any_hybrid else None,
            "status": "SKIPPED_NO_PROPS",
            "device": None,
            "dtype": "fp32",
            "load_s": None,
            "infer_s": None,
            "peak_phys_footprint_gb": None,
            "mps_driver_allocated_gb": None,
            "cpu_fallback_ops": [],
            "cpu_fallback_s": 0.0,
            "pid_still_alive": False,
            "prompts": [],
            "warnings": [],
        }
        prompts_preview = render_sam_prompts_preview(
            work["small_rgb"],
            [],
            mode=prop_mask_source,
            edge_bg_mask=edge_bg_work if is_hybrid_i else None,
        )
    else:
        runner = _run_sam_worker_subprocess if sam_runner is None else sam_runner
        rgb_work_u8 = np.clip(np.round(work["small_rgb"] * 255.0), 0, 255).astype(np.uint8)
        chosen_logits, worker_res = runner(rgb_work_u8, prompts, model_dir)
        obj_reports = list(worker_res.get("objects") or [])
        warnings_all: list[str] = list(worker_res.get("warnings") or [])
        num_dropped_thin: int | None = None

        if is_hybrid_i:
            assert edge_bg_work is not None
            kept_sam_masks, obj_reports, warnings_all, num_dropped_thin = (
                filter_sam_objects_hybrid_h(
                    prompts=prompts,
                    chosen_logits=chosen_logits,
                    obj_reports=obj_reports,
                    wh=wh_w,
                    ww=ww_w,
                    solid_fallback_pad_px=HYBRID_H_SOLID_FALLBACK_PAD,
                )
            )
            sam_union_i = (
                np.logical_or.reduce(kept_sam_masks)
                if kept_sam_masks
                else np.zeros((wh_w, ww_w), dtype=bool)
            )
            person_bin_w = work["a_person_work"] > 0.5
            prop_e_bin_w = (work["alpha_prop_work"] > 0.5) & (~person_bin_w)
            i_bin_w, i_cm = compose_hybrid_i_prop_binary_work(
                sam_union_bin=sam_union_i,
                prop_e_bin=prop_e_bin_w,
                person_bin=person_bin_w,
                is_bg=work["is_bg"],
                is_shadow=work["is_shadow"],
                flat_floor=work["flat_floor"],
                edge_bg=edge_bg_work,
                tex=work["tex"],
                sat_wb=work["sat_wb"],
                luma_ratio=work["luma_ratio"],
                solid_bboxes_xyxy=solid_bboxes,
                sam_object_masks=kept_sam_masks,
            )
            if i_cm["outside_bg_safety_warnings"]:
                warnings_all.extend(i_cm["outside_bg_safety_warnings"])

            fc_iter = iter(i_cm["floor_contact_reports"])
            for idx_p, p in enumerate(prompts):
                cb = p.get("component_bbox_xyxy") or p["bbox_xyxy"]
                sy1_ratio = round(float(cb[3]) / float(max(wh_w, 1)), 4)
                if idx_p < len(obj_reports):
                    obj_reports[idx_p]["sy1_over_wh"] = sy1_ratio
                if p.get("part_type") == "solid":
                    fc_entry = next(fc_iter, None)
                    if fc_entry is not None and idx_p < len(obj_reports):
                        obj_reports[idx_p]["floor_contact"] = fc_entry["floor_contact"]
                        obj_reports[idx_p]["floor_probe_ratio"] = fc_entry["floor_probe_ratio"]
                        obj_reports[idx_p]["not_bottom_cut"] = fc_entry["not_bottom_cut"]
                        obj_reports[idx_p]["in_floor_zone"] = fc_entry["in_floor_zone"]
                elif idx_p < len(obj_reports):
                    obj_reports[idx_p]["floor_contact"] = False
                    obj_reports[idx_p]["floor_probe_ratio"] = None

            hybrid_meta = {
                "added_detail_px": i_cm["added_detail_px"],
                "removed_flat_bg_px": i_cm["removed_flat_bg_px"],
                "removed_outside_bg_px": i_cm["removed_outside_bg_px"],
                "outside_bg_candidate_px": i_cm["outside_bg_candidate_px"],
                "edge_bg_total_px": i_cm["edge_bg_total_px"],
                "edge_bg_removed_from_e_px": i_cm["edge_bg_removed_from_e_px"],
                "edge_bg_removed_post_sam_px": i_cm["edge_bg_removed_post_sam_px"],
                "edge_bg_protected_px": i_cm["edge_bg_protected_px"],
                "edge_bg_safety_warnings": i_cm["edge_bg_safety_warnings"],
                "removed_floor_shadow_px": i_cm["removed_floor_shadow_px"],
                "floor_shadow_per_object": i_cm["floor_shadow_per_object"],
                "floor_shadow_safety_warnings": i_cm["floor_shadow_safety_warnings"],
                "outside_bg_safety_warnings": i_cm["outside_bg_safety_warnings"],
                "filled_flower_holes_count": i_cm["filled_flower_holes_count"],
                "filled_flower_holes_px": i_cm["filled_flower_holes_px"],
                "has_floor_contact": i_cm["has_floor_contact"],
                "floor_contact_reports": i_cm["floor_contact_reports"],
                "dropped_thin_fallback_count": num_dropped_thin,
                "params": i_cm["params"],
            }
            alpha_final, alpha_prop_out = compose_hybrid_prop_alpha(
                i_bin_w,
                rgb_srgb,
                a_person_full,
                feather_sigma=feather_sigma,
            )
        elif is_hybrid_h:
            kept_sam_masks, obj_reports, warnings_all, num_dropped_thin = (
                filter_sam_objects_hybrid_h(
                    prompts=prompts,
                    chosen_logits=chosen_logits,
                    obj_reports=obj_reports,
                    wh=wh_w,
                    ww=ww_w,
                    solid_fallback_pad_px=HYBRID_H_SOLID_FALLBACK_PAD,
                )
            )
            sam_union_h = (
                np.logical_or.reduce(kept_sam_masks)
                if kept_sam_masks
                else np.zeros((wh_w, ww_w), dtype=bool)
            )
            person_bin_w = work["a_person_work"] > 0.5
            prop_e_bin_w = (work["alpha_prop_work"] > 0.5) & (~person_bin_w)
            h_bin_w, h_cm = compose_hybrid_h_prop_binary_work(
                sam_union_bin=sam_union_h,
                prop_e_bin=prop_e_bin_w,
                person_bin=person_bin_w,
                is_bg=work["is_bg"],
                is_shadow=work["is_shadow"],
                flat_floor=work["flat_floor"],
                tex=work["tex"],
                sat_wb=work["sat_wb"],
                luma_ratio=work["luma_ratio"],
                solid_bboxes_xyxy=solid_bboxes,
                sam_object_masks=kept_sam_masks,
            )
            if h_cm["outside_bg_safety_warnings"]:
                warnings_all.extend(h_cm["outside_bg_safety_warnings"])

            # Gắn floor_contact + floor_probe_ratio vào từng đối tượng đặc trong prompts
            fc_iter = iter(h_cm["floor_contact_reports"])
            for idx_p, p in enumerate(prompts):
                if p.get("part_type") == "solid":
                    fc_entry = next(fc_iter, None)
                    if fc_entry is not None and idx_p < len(obj_reports):
                        obj_reports[idx_p]["floor_contact"] = fc_entry["floor_contact"]
                        obj_reports[idx_p]["floor_probe_ratio"] = fc_entry["floor_probe_ratio"]
                        obj_reports[idx_p]["not_bottom_cut"] = fc_entry["not_bottom_cut"]
                        obj_reports[idx_p]["in_floor_zone"] = fc_entry["in_floor_zone"]
                elif idx_p < len(obj_reports):
                    obj_reports[idx_p]["floor_contact"] = False
                    obj_reports[idx_p]["floor_probe_ratio"] = None

            hybrid_meta = {
                "added_detail_px": h_cm["added_detail_px"],
                "removed_flat_bg_px": h_cm["removed_flat_bg_px"],
                "removed_outside_bg_px": h_cm["removed_outside_bg_px"],
                "outside_bg_candidate_px": h_cm["outside_bg_candidate_px"],
                "outside_bg_safety_warnings": h_cm["outside_bg_safety_warnings"],
                "filled_flower_holes_count": h_cm["filled_flower_holes_count"],
                "filled_flower_holes_px": h_cm["filled_flower_holes_px"],
                "has_floor_contact": h_cm["has_floor_contact"],
                "floor_contact_reports": h_cm["floor_contact_reports"],
                "dropped_thin_fallback_count": num_dropped_thin,
                "params": h_cm["params"],
            }
            alpha_final, alpha_prop_out = compose_hybrid_prop_alpha(
                h_bin_w,
                rgb_srgb,
                a_person_full,
                feather_sigma=feather_sigma,
            )
        elif is_hybrid_g:
            person_bin_w = work["a_person_work"] > 0.5
            prop_e_bin_w = (work["alpha_prop_work"] > 0.5) & (~person_bin_w)
            sam_union_w = np.maximum.reduce([arr.astype(np.float32) for arr in chosen_logits]) > 0.0
            global_y_max = (
                int(np.nonzero(prop_e_bin_w)[0].max()) if bool(prop_e_bin_w.any()) else None
            )
            g_bin_w, hybrid_cm = compose_hybrid_prop_binary_work(
                sam_union_bin=sam_union_w,
                prop_e_bin=prop_e_bin_w,
                person_bin=person_bin_w,
                tex=work["tex"],
                sat_wb=work["sat_wb"],
                luma_ratio=work["luma_ratio"],
                solid_bboxes_xyxy=solid_bboxes,
                global_prop_y_max=global_y_max,
            )
            hybrid_meta = {
                "added_detail_px": hybrid_cm["added_detail_px"],
                "removed_flat_bg_px": hybrid_cm["removed_flat_bg_px"],
                "params": hybrid_cm["params"],
            }
            alpha_final, alpha_prop_out = compose_hybrid_prop_alpha(
                g_bin_w,
                rgb_srgb,
                a_person_full,
                feather_sigma=feather_sigma,
            )
        else:
            alpha_final, alpha_prop_out = compose_sam_prop_alpha(
                chosen_logits,
                rgb_srgb,
                a_person_full,
                feather_sigma=feather_sigma,
            )

        shadow_map = np.where(alpha_prop_out > 0.5, 0.0, work["shadow_map"]).astype(np.float32)
        enriched_prompts: list[dict[str, Any]] = []
        for idx, p in enumerate(prompts):
            merged = dict(p)
            if idx < len(obj_reports):
                merged.update(obj_reports[idx])
            enriched_prompts.append(merged)

        sam_info = {
            "skipped": False,
            "model_dir": str(model_dir),
            "num_objects": len(enriched_prompts),
            "num_solid_objects": part_counts["num_solid_objects"] if part_counts else None,
            "num_thin_objects": part_counts["num_thin_objects"] if part_counts else None,
            "num_dropped_thin_fallback": num_dropped_thin if (is_hybrid_h or is_hybrid_i) else None,
            "solid_open_px": solid_open_px if is_any_hybrid else None,
            "hybrid_composition": hybrid_meta,
            "status": worker_res.get("status"),
            "device": worker_res.get("device"),
            "dtype": worker_res.get("dtype", "fp32"),
            "load_s": worker_res.get("load_s"),
            "infer_s": worker_res.get("infer_s"),
            "peak_phys_footprint_gb": worker_res.get("peak_phys_footprint_gb"),
            "peak_phys_footprint_bytes": worker_res.get("peak_phys_footprint_bytes"),
            "mps_driver_allocated_gb": worker_res.get("mps_driver_allocated_gb"),
            "mps_cap": worker_res.get("mps_cap"),
            "cpu_fallback_ops": worker_res.get("cpu_fallback_ops", []),
            "cpu_fallback_s": worker_res.get("cpu_fallback_s", 0.0),
            "has_nan": worker_res.get("has_nan"),
            "has_inf": worker_res.get("has_inf"),
            "pid_still_alive": worker_res.get("pid_still_alive"),
            "prompts": enriched_prompts,
            "warnings": warnings_all,
        }
        prompts_preview = render_sam_prompts_preview(
            work["small_rgb"],
            enriched_prompts,
            mode=prop_mask_source,
            edge_bg_mask=edge_bg_work if is_hybrid_i else None,
        )

    e_vs_f = compute_e_vs_f_prop_metrics(work, alpha_prop_out)
    e_f_g = (
        compute_e_f_g_prop_metrics(
            work,
            alpha_prop_f_full=alpha_prop_f_ref,
            alpha_prop_g_full=alpha_prop_out,
            solid_bboxes_xyxy=solid_bboxes,
            sample_stem=sample_stem,
        )
        if is_hybrid_g
        else None
    )
    e_f_g_h = (
        compute_e_f_g_h_prop_metrics(
            work,
            alpha_prop_f_full=alpha_prop_f_ref,
            alpha_prop_g_full=alpha_prop_g_ref,
            alpha_prop_h_full=alpha_prop_out,
            solid_bboxes_xyxy=solid_bboxes,
            sample_stem=sample_stem,
        )
        if is_hybrid_h
        else None
    )
    e_h_i = (
        compute_e_h_i_prop_metrics(
            work,
            alpha_prop_h_full=alpha_prop_h_ref,
            alpha_prop_i_full=alpha_prop_out,
            edge_bg_work=edge_bg_work if edge_bg_work is not None else np.zeros((wh_w, ww_w), dtype=bool),
            solid_bboxes_xyxy=solid_bboxes,
            sample_stem=sample_stem,
        )
        if is_hybrid_i
        else None
    )

    prop_info = dict(work["prop_info"])
    prop_info["prop_mask_source"] = prop_mask_source
    prop_info["heuristic_prop_area_pct"] = prop_info["prop_area_pct"]
    prop_info["prop_area_pct"] = e_vs_f["prop_area_pct_f"]
    prop_info["kept_prop_components"] = e_vs_f["num_components_f"]

    return {
        "prop_mask_source": prop_mask_source,
        "alpha_final": alpha_final,
        "alpha_prop": alpha_prop_out,
        "shadow_map": shadow_map,
        "prop_info": prop_info,
        "heuristic_alpha_final": work["alpha_final"],
        "heuristic_alpha_prop": work["alpha_prop"],
        "heuristic_shadow_map": work["shadow_map"],
        "sam_info": sam_info,
        "e_vs_f": e_vs_f,
        "e_f_g": e_f_g,
        "e_f_g_h": e_f_g_h,
        "e_h_i": e_h_i,
        "edge_bg_work": edge_bg_work,
        "work_maps_e": work if is_hybrid_i else None,
        "solid_bboxes_xyxy": solid_bboxes,
        "prompts_preview": prompts_preview,
    }


def find_stray_sam_workers() -> list[int]:
    """Liệt kê mọi PID worker `poc_sam_props.py --worker` còn sót trên hệ thống."""
    stray: list[int] = []
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            cmdline = proc.info.get("cmdline") or []
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if (
            proc.info["pid"] != os.getpid()
            and any("poc_sam_props.py" in a for a in cmdline)
            and "--worker" in cmdline
        ):
            stray.append(int(proc.info["pid"]))
    return stray


def run_sam_props_standalone(
    sample_stems: list[str],
    person_mask_dirs: list[Path],
    bg_stem: str = "12",
    out_dir: Path = OUT_DIR,
    model_dir: Path = SAM_MODEL_DIR,
    prop_mask_source: str = PROP_MASK_SOURCE_HYBRID,
    solid_open_px: int = DEFAULT_SOLID_OPEN_PX,
) -> dict[str, Any]:
    """Chạy độc lập worker SAM 2.1 Small (`sam` hoặc `hybrid`) trên danh sách ảnh mẫu."""
    assert_photoshop_closed()
    st_path = model_dir / "model.safetensors"
    if not st_path.is_file():
        raise FileNotFoundError(f"Thiếu model SAM 2.1 tại {st_path}")

    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {
        "task_id": "M0-01G-SAM-ONLY",
        "prop_mask_source": prop_mask_source,
        "model_dir": str(model_dir),
        "safetensors_sha256": compute_sha256(st_path),
        "samples": {},
    }

    for stem in sample_stems:
        sample_path = resolve_sample_path(stem, DATA_DIR)
        clean_stem = sample_path.stem
        pair_name = f"{clean_stem}_x_{bg_stem}"
        pair_dir = out_dir / pair_name
        pair_dir.mkdir(parents=True, exist_ok=True)

        mask_path = next(
            (
                d / pair_name / "alpha_raw.png"
                for d in person_mask_dirs
                if (d / pair_name / "alpha_raw.png").is_file()
            ),
            None,
        )
        if mask_path is None:
            raise FileNotFoundError(f"Không tìm thấy alpha_raw.png cho {pair_name}")

        f_ref_path = TOOLS_DIR / "m0_01f_out" / pair_name / "alpha_prop_sam.png"
        f_ref = load_alpha_float(f_ref_path) if f_ref_path.is_file() else None
        g_ref_path = TOOLS_DIR / "m0_01g_out" / pair_name / "alpha_prop_hybrid.png"
        g_ref = load_alpha_float(g_ref_path) if g_ref_path.is_file() else None
        h_ref_path = TOOLS_DIR / "m0_01h_out" / pair_name / "alpha_prop_hybrid_h.png"
        h_ref = load_alpha_float(h_ref_path) if h_ref_path.is_file() else None

        subj_srgb = load_image_srgb_float(sample_path)
        alpha_person = load_alpha_float(mask_path)
        res = resolve_prop_mask_with_source(
            subj_srgb,
            alpha_person,
            prop_mask_source=prop_mask_source,
            model_dir=model_dir,
            solid_open_px=solid_open_px,
            alpha_prop_f_ref=f_ref,
            alpha_prop_g_ref=g_ref,
            alpha_prop_h_ref=h_ref,
            sample_stem=clean_stem,
        )
        if prop_mask_source == PROP_MASK_SOURCE_HYBRID_I:
            out_mask_name = "alpha_prop_hybrid_i.png"
        elif prop_mask_source == PROP_MASK_SOURCE_HYBRID_H:
            out_mask_name = "alpha_prop_hybrid_h.png"
        elif prop_mask_source == PROP_MASK_SOURCE_HYBRID:
            out_mask_name = "alpha_prop_hybrid.png"
        else:
            out_mask_name = "alpha_prop_sam.png"
        save_alpha_uint16(pair_dir / out_mask_name, res["alpha_prop"])
        save_alpha_uint16(pair_dir / "alpha_final.png", res["alpha_final"])
        if res.get("edge_bg_work") is not None:
            cv2.imwrite(
                str(pair_dir / "edge_bg.png"),
                (res["edge_bg_work"].astype(np.uint8) * 255),
            )
        if res["prompts_preview"] is not None:
            save_srgb_uint8(pair_dir / "prompts.jpg", res["prompts_preview"], jpeg_quality=92)
        overlay_out = render_person_props_overlay(
            subj_srgb, alpha_person, res["alpha_final"], long_edge=1600, shadow_map=res["shadow_map"]
        )
        save_srgb_uint8(pair_dir / "overlay_final.jpg", overlay_out, jpeg_quality=90)
        summary["samples"][pair_name] = {
            "sam": res["sam_info"],
            "e_vs_f": res["e_vs_f"],
            "e_f_g": res["e_f_g"],
            "e_f_g_h": res["e_f_g_h"],
            "e_h_i": res["e_h_i"],
        }
        del subj_srgb
        gc.collect()

    summary["stray_worker_pids"] = find_stray_sam_workers()
    (out_dir / "sam_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="PoC M0-01F/M0-01G: tách mặt nạ đạo cụ bằng SAM 2.1 Small offline trên MPS"
    )
    parser.add_argument("--worker", action="store_true", help="Chế độ tiến trình con suy luận")
    parser.add_argument("--req", type=Path, help="Đường dẫn JSON yêu cầu (chế độ worker)")
    parser.add_argument("--res", type=Path, help="Đường dẫn JSON kết quả (chế độ worker)")
    parser.add_argument(
        "--samples",
        nargs="+",
        default=[
            "PWD09579",
            "Người đứng/PWD09716",
            "PWD09648",
            "PWD09667",
            "PWD09671",
            "PWD09669",
        ],
    )
    parser.add_argument(
        "--person-mask-dirs",
        nargs="+",
        type=Path,
        default=[TOOLS_DIR / "m0_01b_out", TOOLS_DIR / "m0_01c_out"],
    )
    parser.add_argument(
        "--prop-mask-source",
        type=str,
        default=PROP_MASK_SOURCE_HYBRID_I,
        choices=[
            PROP_MASK_SOURCE_SAM,
            PROP_MASK_SOURCE_HYBRID,
            PROP_MASK_SOURCE_HYBRID_H,
            PROP_MASK_SOURCE_HYBRID_I,
        ],
    )
    parser.add_argument("--solid-open-px", type=int, default=DEFAULT_SOLID_OPEN_PX)
    parser.add_argument("--bg-stem", type=str, default="12")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--model-dir", type=Path, default=SAM_MODEL_DIR)
    args = parser.parse_args()

    if args.worker:
        if args.req is None or args.res is None:
            raise SystemExit("Chế độ --worker yêu cầu --req và --res.")
        return _run_worker(args.req, args.res)

    run_sam_props_standalone(
        sample_stems=list(args.samples),
        person_mask_dirs=list(args.person_mask_dirs),
        bg_stem=args.bg_stem,
        out_dir=args.out_dir,
        model_dir=args.model_dir,
        prop_mask_source=str(args.prop_mask_source),
        solid_open_px=int(args.solid_open_px),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
