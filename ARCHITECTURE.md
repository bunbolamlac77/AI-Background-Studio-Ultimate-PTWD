# ARCHITECTURE — AI Background Studio Ultimate

**Phiên bản:** `1.1.0` (2026-11-26)
**Phần cứng:** MacBook Pro M1 Pro · 16 GB Unified Memory
**Đặc tả tham chiếu:** `PROJECT_SPECIFICATION.md` (thuật toán, INV, AC) · `PRD.md` (phạm vi, FR)

---

## 1. Tech Stack

| Tầng | Công nghệ | Ghi chú |
| :--- | :--- | :--- |
| Runtime | Python `3.12.11` · `uv` | `pyproject.toml` + `uv.lock` (file `pyproject.toml` đang bị xoá ở working tree — tạo lại ở `M0-01` từ `git show HEAD:pyproject.toml`) |
| GUI | `PySide6 6.12.0` | 1 cửa sổ, không tab |
| AI | `torch 2.6.0` (MPS) · `torchvision 0.21.0` · `transformers 4.56.2` · `safetensors` | Có sẵn trong `.venv` |
| Gói thêm (duyệt theo task) | `diffusers`, `lbm` (`--no-deps`) — M0-01 · `google-genai` — M0-02 · `moge` (`--no-deps`), `spandrel` — M0-03 · `sam2` — M3 | Ghim phiên bản cụ thể tại task cài; giữ `numpy 1.26.4`, `torch 2.6.0`. Cấm `accelerate`, `gradio`, `flex-gemm`. |
| Ảnh & toán | `numpy 1.26.4` · `scipy` · `opencv-python-headless 4.11.0.86` · `tifffile` · `Pillow` (chỉ 8-bit) | Không `PIL.Image.open` cho ảnh > 8-bit |
| ICC | `liblcms2.dylib` (Homebrew) qua `ctypes` | |
| PSD | Writer Python tự viết (PSD v1 8-bit, PackBits, ICC `0x040F`) | Dự phòng: `build_psd.jsx` (commit `a02969f`) |
| Giám sát | `psutil` · `ctypes` (`libproc`, `sysctlbyname`) · `ruff` · `unittest` | |

---

## 2. Architecture Overview

UI (PySide6, không import torch) ↔ `PipelineRunner` (QThread) ↔ `MemoryGovernor` → worker AI một-model-một-tiến-trình, trao đổi qua `.npy` (`mmap_mode='r'`) trong `temp_session/`. Bước tính toán nặng không AI (khử trắng, quotient full-res, xuất) chạy trong compute worker để UI không giữ mảng full-res.

```mermaid
flowchart TD
    UI["UI PySide6 (preview cỡ khung nhìn)"] --> Runner["PipelineRunner P1→P5"]
    Runner --> Gov["MemoryGovernor: 1 worker, phys_footprint, chặn khi pressure ≥ WARN"]
    subgraph Local["Worker AI offline — tuần tự, mỗi worker 1 model"]
        W1["w_matting: BiRefNet_HR 1024²"]
        W2["w_refine: ViTMatte crop 1024² trên dải viền"]
        W3["w_geometry: MoGe-2 → sàn + chân trời"]
        W4["w_upscale: RealPLKSR (nếu nền < 4000)"]
        W5["w_relight: LBM (UNet fp16, VAE fp32)"]
        W6["w_segment: SAM 2.1 (M3, khi click voan)"]
    end
    Gov --> Local
    Runner --> Cloud["cloud/gemini_oracle (M3, tuỳ chọn): CostLedger + xác nhận"]
    Local --> Core["core/: decontam, placement, quotient, shadow, finish"]
    Cloud --> Core
    Core --> UI
    Core --> PSD["exporters/psd_writer → open -b com.adobe.Photoshop (0 worker)"]
```

---

## 3. Cấu trúc thư mục

```text
AI Background Studio Ultimate/
├── pyproject.toml · uv.lock · .python-version · .gitignore
├── PROJECT_SPECIFICATION.md · PRD.md · ARCHITECTURE.md · DESIGN.md · RULES.md · TASKS.md · PROGRESS.md · GEMINI.md
├── src/studio_compositor/
│   ├── config.py                 # đường dẫn, hằng số, ngoại lệ, bảng giá Gemini (kèm ngày xác minh)
│   ├── main.py
│   ├── core/
│   │   ├── color_io.py           # P1
│   │   ├── decontamination.py    # P2: trimap, W đa thức IRLS, F, bóng studio
│   │   ├── voile.py              # P2 (M3): mô hình truyền sáng vùng voan
│   │   ├── placement.py          # P3: khớp chân trời, PlacementMatrix, warp duy nhất
│   │   ├── shadow.py             # AO tiếp xúc, vùng bóng Z, phản chiếu (M3)
│   │   ├── quotient.py           # P4: căn ECC, tỉ lệ sáng R, render preview/full-res
│   │   └── finish.py             # P5: khớp hạt/nét, mã hoá sRGB
│   ├── orchestrator/
│   │   ├── governor.py           # MemoryGovernor
│   │   ├── offline_guard.py      # biến môi trường offline + socket_blocker (dùng trong worker)
│   │   ├── model_registry.py     # đường dẫn model, manifest SHA-256 (cài) / size+mtime (chạy)
│   │   └── pipeline_runner.py
│   ├── workers/                  # ipc.py + w_matting, w_refine, w_geometry, w_upscale, w_relight, w_segment
│   ├── cloud/
│   │   ├── gemini_oracle.py      # gọi Gemini image, timeout 60 s, 429 → dừng
│   │   └── cost_ledger.py        # sổ chi phí, trần ngày
│   ├── exporters/psd_writer.py
│   └── ui/main_window.py · canvas_view.py
├── tools/                        # setup_models.py, bench_memory.py, poc_*.py (PoC M0)
└── tests/unit · tests/integration
```

---

## 4. Module contracts

- `ImageAsset(linear_rgb: float32 HxWx3 [0,1], width, height, bit_depth, icc_bytes, source_path)`.
- `Matte(alpha: float32 HxW, fg: float32 HxWx3, white_field_coeffs)`.
- `Horizon(v_h: float, source: "moge" | "center_fallback", floor_ratio: float)`.
- `PlacementMatrix(x_anchor, y_foot, scale, canvas_w, canvas_h, perspective_lock: bool)` — **`warp_subject(PlacementMatrix, arr)` là hàm warp duy nhất** cho Layer 2, Layer 3, alpha, vùng voan (INV-01).
- `OracleResult(image: float32, provider: "lbm" | "gemini", align_residual_px: float, cost_usd: float)`.
- `CompositeCache` lưu ở **2 mức**: proxy cỡ khung nhìn (cho thanh trượt) và đường dẫn `.npy` full-res (cho xuất).
- `WorkerMetrics(peak_phys_footprint_bytes, duration_s, exit_code)`.

**IPC:** `subprocess.Popen([sys.executable, "-m", module, req_json, res_json])`, không `shell=True`. Worker đọc `.npy` `mmap_mode='r'`, chỉ nhận input **đã thu về cỡ mạng** (không giữ ảnh full-res trong tiến trình model — bài học nháp S00-13: giữ ảnh full đẩy đỉnh BiRefNet lên 8.19 GB).

**Hệ trục MoGe-2 (OpenCV):** `+Y` hướng xuống → sàn có `normal[..., 1] < −0.65`.

---

## 5. Storage

Không DB. Các vùng: kho model `/Users/phuthanh/LLMLocalAI` (chỉ `tools/setup_models.py` được ghi); `temp_session/<uuid>/` (tự xoá); thư mục xuất do người dùng chọn (ghi `*.tmp` → `os.replace`); `~/Library/Application Support/AIBackgroundStudio/gemini_ledger.jsonl` (M3).

---

## 6. Error handling

`StudioError` → `MemoryPressureError`, `ModelIntegrityError`, `OfflineViolationError`, `WorkerTimeoutError`, `NumericalInstabilityError`, `AlignmentError` (oracle lệch > 3 px), `CloudCostError` (vượt trần/không xác nhận), `CloudQuotaError` (429), `PhotoshopLaunchError`. Mọi lỗi: thu hồi PID trong `finally`, báo 1 dòng tiếng Việt kèm hành động; lỗi oracle → giữ kết quả không hoà sáng thay vì dừng cả pipeline.

---

## 7. Resource management

- 1 worker tại 1 thời điểm; poll `ri_phys_footprint` ≤ 0.1 s; timeout mặc định 180 s (LBM/upscale: chốt sau đo M0); `wait()` + kiểm PID chết.
- Trước spawn: `kern.memorystatus_vm_pressure_level` `≥ WARN` → `MemoryPressureError`. Bỏ 3 tầng ULTRA/CONSERVATIVE/BLOCKED; nếu số đo thật cho thấy cần, thêm 1 chế độ "nhẹ" (BiRefNet 768²) ở M1.
- Mọi worker đặt trần MPS bằng `torch.mps.set_per_process_memory_fraction` trước khi nạp model (bài học I-16: quên trần → 21.7 GB, swap).
- Đọc `phys_footprint` của Photoshop qua `proc_pid_rusage` **chưa kiểm** (có thể bị hardened runtime từ chối) → không phụ thuộc vào nó; dùng memory pressure.

---

## 8. Security

1. Worker AI: `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `local_files_only=True`, `socket_blocker()`.
2. Mạng chỉ ở `cloud/gemini_oracle.py`, chỉ khi người dùng bật + xác nhận; key từ `GEMINI_API_KEY`/Keychain, không log, không ghi file.
3. Chỉ `.safetensors`; SHA-256 ở `setup_models.py`, runtime `size + mtime`.
4. Ảnh nguồn và kho model chỉ đọc; cấm lệnh quét đĩa và `shell=True`.

---

## 9. Model registry (`/Users/phuthanh/LLMLocalAI`)

| Thư mục | Repo | Milestone |
| :--- | :--- | :--- |
| `relighting/lbm-relighting/` | `jasperai/LBM_relighting` | M0-01 |
| `matting/birefnet-hr/` | `ZhengPeng7/BiRefNet_HR-matting` | M0-03 |
| `matting/vitmatte-base/` | `hustvl/vitmatte-base-composition-1k` (→ `.safetensors` khi cài) | M0-03 |
| `geometry/moge-2-vitl-normal/` | `Ruicheng/moge-2-vitl-normal` | M0-03 |
| `upscale/nomos2-realplksr/` | `Phips/4xNomos2_realplksr_dysample` | M0-03 |
| `segment/sam2.1-hiera-base-plus/` | `facebook/sam2.1-hiera-base-plus` | M3 |

Mỗi lần tải cần người dùng duyệt (tên, nguồn, dung lượng). Đọc license gốc trước khi tải, ghi vào `manifest.json`.

---

## 10. Recovery

Lỗi giữa chừng → dọn `temp_session/`, giữ ảnh nguồn, UI sẵn sàng chạy lại. Hoàn tác vị trí về placement tự động. Photoshop không mở được → `.psd` vẫn nằm ở thư mục xuất.

---

## 11. Graphify

Bật từ M1 khi `src/` có ≥ 3 package liên kết; output `graphify-out/` (gitignore).
