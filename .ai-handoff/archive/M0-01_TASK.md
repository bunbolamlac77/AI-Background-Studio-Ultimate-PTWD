# TASK — M0-01 PoC hoà sáng LBM trên MPS

> **Trạng thái: GIAO LẠI SAU BLOCKED lần 1 (2026-11-26) — mục "Quyết định sau BLOCKED lần 1" ưu tiên hơn mọi chỗ mâu thuẫn bên dưới.** Lần giao đầu: Người dùng đã duyệt: cài `diffusers` + `lbm --no-deps`, tải `jasperai/LBM_relighting` (~5 GB) vào `/Users/phuthanh/LLMLocalAI/relighting/lbm-relighting/`. Coding Agent làm đúng task này, ghi `.ai-handoff/RESULT.md`, rồi dừng.

**Task ID:** M0-01 (milestone M0). **Model:** `Gemini 4 Neon (High)`.

## Quyết định sau BLOCKED lần 1 (Claude Tech Lead, 2026-11-26)
Claude đã kiểm chứng RESULT lần 1: đúng (`pydantic`/`lpips` thiếu; `get_model()` gọi `from_pretrained` SDXL; `evaluate()` hardcode `.cuda()`). Chốt **Phương án 1 (giữ gói `lbm`)**: PoC đo chất lượng LBM, tự viết lại vòng sample (PA2) có thể đo nhầm lỗi của mình. Dùng nguyên `LBMModel.sample()` chính thức.

1. **Gói thêm (người dùng duyệt trong chat 2026-11-26):** `pydantic`, `lpips` — ghim phiên bản cụ thể trong `pyproject.toml`, `uv sync`. Không được nâng torch/torchvision/transformers/numpy (kiểm diff `uv.lock`). `lpips` chỉ để import; không gọi `lpips.LPIPS()` (sẽ tải VGG).
2. **Backbone SDXL offline (người dùng duyệt trong chat 2026-11-26):** tải từ `stabilityai/stable-diffusion-xl-base-1.0` đúng 3 file: `vae/config.json`, `vae/diffusion_pytorch_model.safetensors`, `scheduler/scheduler_config.json` vào `/Users/phuthanh/LLMLocalAI/relighting/sdxl-base-1.0-backbone/` (giữ cấu trúc `vae/`, `scheduler/`), `HF_HOME` tạm như bước 4; ghi SHA-256 + kích thước + license vào `manifest.json` của thư mục đó. Trọng số VAE này bị `load_state_dict` ghi đè ngay, chỉ để constructor chạy offline — không thay bằng `from_config`/monkeypatch.
3. **Nạp model:** hàm nạp trong `tools/` sao y `lbm/inference/utils.py::get_model` (đọc `config.yaml`, `_get_model_from_config(**config, torch_dtype=...)`, `load_file`, `load_state_dict(strict=True)`), **chỉ khác** `config["backbone_signature"]` = đường dẫn local ở mục 2. Ghi số dòng gốc đã sao. Không sửa file trong `site-packages`.
4. **Suy luận:** sao y `lbm/inference/inference.py::evaluate` dòng 52–68 (`ToTensor()*2−1`, `model.vae.encode`, `model.sample(z=..., num_steps=..., conditioner_inputs=batch, max_samples=1).clamp(-1,1)`), thay `.cuda()` bằng `.to("mps")`. `vae.encode` dùng `latent_dist.sample()` → seed cố định (`torch.manual_seed`), ghi seed.
5. **Kích thước (thay Yêu cầu kỹ thuật #7 và nhánh 768×1152 ở #8):** dùng bucket gần nhất trong `ASPECT_RATIOS` của `inference.py` theo đúng logic `evaluate()` (khoá = rộng/cao). Ảnh dọc 2:3 → `768×1280`. Không dùng `1024×1536` (ngoài bucket huấn luyện). `I_pre` dựng theo tỉ lệ khung nền rồi resize về bucket; ghi bucket + méo tỉ lệ (%) vào metrics. Unit test "bội 64 giữ tỉ lệ" đổi thành "chọn đúng bucket như `evaluate()`".
6. **Ma trận dtype (thay cấu hình A ở #8):** VAE dùng tiling sẵn của wrapper (`tiling_size=(128,128)`), không gọi `enable_tiling()` của diffusers.
   - **B (chính thức):** toàn model `bfloat16` trên MPS, bước 1, 2, 4.
   - **A:** UNet `float16`, VAE `float32` (ép dtype ở ranh giới encode/decode nếu cần); bước 1, 2, 4. Nếu `sample()` lỗi dtype trộn → ghi traceback, SKIP A, không vá `site-packages`.
   - Ghi NaN/đen từng lần. Trần MPS ~9 GB như cũ.
7. **Cài đặt #1:** lấy `pyproject.toml` từ `poc-s00` là đúng (HEAD đã xoá) — giữ nguyên. Bước #2 (`lbm --no-deps`) đã xong, không cài lại.
8. **File được phép tạo thêm:** `/Users/phuthanh/LLMLocalAI/relighting/sdxl-base-1.0-backbone/` (chỉ 3 file + `manifest.json`). Mọi mục khác giữ nguyên.

## Mục tiêu
Trả lời bằng số đo thật và ảnh thật:
1. LBM_relighting chạy được trên M1 Pro 16 GB không? Đỉnh `phys_footprint`, thời gian nạp, thời gian suy luận theo số bước.
2. Có lỗi NaN/ảnh đen của SDXL VAE trên MPS không, cấu hình nào tránh được?
3. Ảnh LBM trả về có trôi hình học so với ảnh vào không (sai dư căn ECC)?
4. Tỉ lệ sáng `R` (công thức P4 trong `PROJECT_SPECIFICATION.md`) áp lên chủ thể gốc có cho kết quả đẹp trên ảnh thật không? → người dùng chấm.
5. (Phụ) Công thức đặt vị trí khớp chân trời (P3) cho bố cục hợp lý không?

Đây là PoC: sản phẩm là **số đo + ảnh + báo cáo**, không phải module sản phẩm. Kết quả xấu vẫn PASS nếu đo thật, báo thật.

## Đọc trước
- `PROJECT_SPECIFICATION.md` mục 2 (INV), 3 (bảng model), 4 (P3, P4).
- `GEMINI.md` mục 3, 8, 10. `RULES.md` mục 1, 2.
- Số đo cũ: `PROGRESS.md` mục "Số đo đã có". Bài học: quên đặt trần MPS → 21.7 GB, swap (I-16).

## Dữ liệu
- Ảnh mẫu (chỉ đọc): `/Users/phuthanh/HINHANH/26.10 Stu Win/` — `PWD09579` (ngồi, đạo cụ), `PWD09648` (voan, cầm hoa), `PWD09667` (bán thân). Tìm đúng file bằng tên trong thư mục này (không quét toàn ổ).
- Ảnh nền (chỉ đọc): `/Users/phuthanh/HINHANH/26.10 Stu Win/Nền/12.jpg`; nếu người dùng đã chép thêm ảnh nền sen vào `Nền/` thì dùng thêm.
- 3 cặp: mỗi ảnh mẫu × 1 nền (ưu tiên nền sen nếu có).

## Cài đặt (đã được duyệt khi giao task)
1. Tạo lại `pyproject.toml` từ `git show HEAD:pyproject.toml` (đổi `description`), thêm `diffusers` ghim phiên bản cụ thể tương thích `torch 2.6.0` / `transformers 4.56.2` / `numpy 1.26.4`. **Không** nâng torch/transformers/numpy.
2. `lbm`: `uv pip install --no-deps "lbm @ git+https://github.com/gojasper/LBM.git@<commit>"` — ghim commit hash, ghi lệnh + hash vào RESULT và comment trong `pyproject.toml`.
3. Nếu `lbm` cần thêm gói ngoài `diffusers` để import/suy luận: **dừng, liệt kê gói + lý do trong RESULT**, không tự cài.
4. Tải `jasperai/LBM_relighting` vào `/Users/phuthanh/LLMLocalAI/relighting/lbm-relighting/` bằng `huggingface_hub` với `HF_HOME` trỏ vào thư mục tạm (không phải kho model). Ghi SHA-256 + kích thước từng file vào `/Users/phuthanh/LLMLocalAI/relighting/lbm-relighting/manifest.json`. Đọc license trên model card, ghi vào manifest + RESULT. Đây là **lần ghi duy nhất** được phép vào kho model.
5. Dùng API nạp/suy luận theo **ví dụ inference chính thức trong repo LBM** (ghi đường dẫn file ví dụ đã theo). Không đoán API.

## Yêu cầu kỹ thuật
1. **Worker riêng:** mỗi cấu hình đo chạy trong 1 tiến trình con (`subprocess` danh sách tham số, không `shell=True`), tuần tự. Cha poll `proc_pid_rusage(RUSAGE_INFO_V4).ri_phys_footprint` của con ≤ 0.1 s qua `ctypes` (không dùng RSS). Con tự báo thêm `torch.mps.driver_allocated_memory()`. Con chết hẳn trước khi chạy con kế; cuối mỗi lần chạy báo 0 PID sót.
2. **Trần MPS:** con gọi `torch.mps.set_per_process_memory_fraction(...)` ứng với ~9 GB trước khi nạp model; ghi fraction và mẫu số đã dùng.
3. **Offline lúc suy luận:** `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, nạp từ đường dẫn local; chặn socket ngoài loopback trong con.
4. **Chặn Photoshop:** nếu Photoshop đang chạy → ⛔ dừng, báo 1 dòng (không tự tắt Photoshop).
5. **Mask PoC (không dùng model):** tách chủ thể khỏi phông trắng bằng khoảng cách màu tới trường trắng ước lượng từ viền ảnh + ngưỡng + morphology + feather. Chất lượng viền không phải mục tiêu của PoC.
6. **Đặt vị trí PoC (P3):** `v_h_mẫu` = dòng giữa ảnh mẫu, `v_h_nền` = dòng giữa ảnh nền (PoC chưa có MoGe-2); chọn `s` để chủ thể cao ~70% khung; `v_chân_nền = v_h_nền + s·(v_chân_mẫu − v_h_mẫu)`, kẹp `≤ 0.97·H`; `x` giữa khung. Ghi `s`, `v_chân_nền` mỗi cặp.
7. **`I_pre`:** ghép nền + chủ thể đã đặt, thu về cỡ LBM `1024×1536` (bội 64, giữ tỉ lệ nền).
8. **Ma trận đo (mỗi cặp ảnh):**
   - Cấu hình A: UNet `float16`, VAE `float32` + `enable_tiling()` (nếu API cho phép), số bước 1, 2, 4.
   - Nếu A ra NaN/đen: thử VAE upcast/các tuỳ chọn chính thức của repo; ghi từng lần thử.
   - Nếu `1024×1536` OOM hoặc đỉnh > 9.5 GB: chạy `768×1152` và ghi rõ.
   - Không chạy cấu hình fp32 toàn phần nếu ước tính vượt trần (ghi lý do).
9. **Phân tích (trong cha, không cần model):**
   - Kiểm `np.isfinite` + phát hiện ảnh đen.
   - Căn ECC affine (`cv2.findTransformECC`) giữa độ chói `I_lbm` và `I_pre`: ghi dịch chuyển (px) và sai dư trên vùng chủ thể.
   - `R = clip((GF(I_lbm)+0.02)/(GF(I_pre)+0.02), 0.25, 3.2)`, Guided Filter `r=16` trong Linear sRGB.
   - Kết quả quotient ở cạnh dài 2048: chủ thể gốc (ảnh mẫu thu nhỏ) `⊙ ((1−0.85) + 0.85·R)` ghép lên nền.
10. **Đầu ra** `tools/m0_01_out/<cặp>/` (gitignore): `I_pre.png`, `I_lbm_<cấu hình>_<bước>.png`, `R_vis.png`, `quotient_2k.png`, `sheet.jpg` (I_pre | I_lbm | quotient cạnh nhau), `metrics.json`. Thêm `tools/m0_01_out/summary.json`.
11. Type hints; thông báo tiếng Việt; không đọc ảnh > 8-bit bằng Pillow; không lệnh quét đĩa.

## File được phép tạo/sửa
- `pyproject.toml` (tạo lại), `uv.lock`
- `.gitignore` (thêm `tools/m0_01_out/`)
- `tools/poc_lbm_relight.py` (+ tối đa 1 file hỗ trợ `tools/poc_common.py`)
- `tests/__init__.py`, `tests/unit/__init__.py`, `tests/unit/test_m0_01_poc_lbm.py`
- `tools/m0_01_out/` (đầu ra), `.ai-handoff/RESULT.md` (ghi đè)
- `/Users/phuthanh/LLMLocalAI/relighting/lbm-relighting/` (chỉ bước tải + `manifest.json`)

## File không được sửa
Mọi `*.md` tài liệu (`PROJECT_SPECIFICATION.md`, `PRD.md`, `ARCHITECTURE.md`, `DESIGN.md`, `RULES.md`, `TASKS.md`, `PROGRESS.md`, `GEMINI.md`), `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`; ảnh nguồn; mọi thứ khác trong `/Users/phuthanh/LLMLocalAI`. Không tạo `src/`.

## Tests phải chạy
- `.venv/bin/ruff check tools tests`
- `.venv/bin/python -m unittest discover -s tests -v`
- Unit test tối thiểu (không nạp model): kích thước LBM bội 64 giữ tỉ lệ; phát hiện NaN/ảnh đen; quotient với `R ≡ 1` trả đúng ảnh vào; mask phông trắng trên ảnh tổng hợp (IoU ≥ 0.95); công thức đặt vị trí trên số liệu giả; ECC khôi phục dịch chuyển 2 px trên ảnh tổng hợp (sai số ≤ 0.2 px); quét mã: không `shell=True`, không lời gọi quét đĩa.
- Chạy đo thật (Photoshop đã đóng) toàn ma trận ở mục 8; lệnh dài > 2 phút chạy nền, không để tiến trình mồ côi.

## Điều kiện PASS (Claude kiểm lại)
- `ruff` sạch; unittest xanh; Claude chạy lại được ít nhất 1 cấu hình và ra số cùng bậc.
- Có bảng số đo đủ ma trận (hoặc FAIL/SKIP kèm lý do thật); có ảnh `sheet.jpg` cho 3 cặp.
- 0 PID sót; `git status` chỉ có file trong danh sách; kho model chỉ thêm đúng thư mục LBM; SHA-256 trong manifest khớp file.

## Rủi ro đã biết
- SDXL VAE fp16 trên MPS hay ra NaN → lý do giữ VAE fp32.
- Model ~5 GB + VAE fp32 + activations 1024×1536 có thể sát trần → có phương án 768×1152.
- LBM có thể dịch chủ thể vài px → chính là điều cần đo (ECC).

## Báo cáo bắt buộc (`.ai-handoff/RESULT.md`)
1. Task ID, trạng thái.
2. File đã tạo/sửa; lệnh cài nguyên văn (phiên bản, commit hash); license model.
3. Bảng số đo: cặp × cấu hình × số bước → nạp (s), suy luận (s), đỉnh `phys_footprint` (GB), MPS allocated, NaN/đen, ECC dịch chuyển (px).
4. Đường dẫn `sheet.jpg` từng cặp + nhận xét ngắn (không tự kết luận "đẹp" thay người dùng).
5. `s`, `v_chân_nền` từng cặp (P3).
6. Kết quả unittest/ruff; kiểm 0 PID sót; `git status`.
7. Vấn đề cần Claude/người dùng quyết (ví dụ: gói thiếu, OOM, NaN không tránh được).

Dừng sau khi ghi RESULT.md. Không commit, không sửa tài liệu, không nhận task kế.
