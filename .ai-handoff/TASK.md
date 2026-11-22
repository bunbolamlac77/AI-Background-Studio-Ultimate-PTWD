# TASK — S00-01

> **Trạng thái: ĐÃ GIAO (2026-11-22).** Người dùng đã duyệt O9 (`git init` + baseline) và phép cài package cho S00-01 trong phạm vi danh sách ở mục "Yêu cầu kỹ thuật" 2.

**Task ID:** S00-01 (milestone S00a-1)

**Mục tiêu:** Dựng môi trường `.venv` Python 3.12 bằng `uv`, ghim ma trận phiên bản, viết `tools/probe_env.py` kiểm chứng thật: import, MPS, đọc ảnh không hạ bit, CMM 16-bit/float, định dạng model cục bộ, chế độ offline. Đây là PoC — kết quả là **số đo và kết luận**, không phải tính năng.

**Phạm vi:** Chỉ môi trường + script probe + test của probe. Không viết module sản phẩm (`domain/`, `adapters/`, `app/`…).

**File được phép chỉnh sửa / tạo:**
- `pyproject.toml`, `uv.lock`, `.python-version`
- `tools/probe_env.py`, `tools/probe_fixtures.py` (sinh ảnh thử tổng hợp)
- `tests/unit/test_probe_env.py`
- `tools/probe_out/` (log + JSON kết quả probe; ảnh thử tổng hợp tự sinh)
- `.venv/` (do `uv` tạo)
- `.ai-handoff/RESULT.md`

**File không được chỉnh sửa:**
- `CLAUDE.md`, `PRD.md`, `ARCHITECTURE.md`, `DESIGN.md`, `RULES.md`, `TASKS.md`, `PROGRESS.md`, hai file `Đặc tả kỹ thuật — … .md`
- `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`
- **Mọi thứ trong `/Users/phuthanh/LLMLocalAI`** (chỉ đọc; không ghi, không tạo cache trong đó)
- Không đọc `tests/golden/` (ảnh người thật) nếu có.

**Yêu cầu kỹ thuật:**
1. Python: `uv` + `~/.local/bin/python3.12`; ghim patch cụ thể trong `.python-version` (ví dụ 3.12.8 — dùng bản thực có). Không dùng `python3` hệ thống (3.14.7).
2. Ma trận khởi điểm (`ARCHITECTURE.md` mục 1): `torch==2.5.1`, `torchvision==0.20.1`, `transformers==4.56.2`, `numpy==1.26.4`, `opencv-python-headless==4.11.0.86`, `scipy`, `scikit-image`, `tifffile`, `Pillow`, `pillow-heif`, `PySide6>=6.8`, `psutil>=6.0` — ghim chính xác bản đã cài. **Cấm** `diffusers`, `accelerate`, `rawpy`, `psd-tools`, `pytoshop`. Gói nào cài lỗi/lệch → ghi lại, **không** tự thay bằng gói khác; gói thiếu cho SAM 2.1/BiRefNet chỉ **liệt kê** (O11), không cài.
3. Probe (mỗi mục in PASS/FAIL/SKIP + số đo, ghi `tools/probe_out/probe.json`):
   - **Import + MPS:** mọi gói import được; `torch.backends.mps.is_available()`.
   - **Đọc ảnh (sinh ảnh thử tổng hợp, không dùng ảnh thật):** PNG RGB16, TIFF16 (cả planar) đọc ra giá trị > 255, đúng dtype; **không** đọc > 8-bit bằng Pillow. HEIC 10-bit qua `pillow_heif` với `convert_hdr_to_8bit=False` → giá trị > 255. HEIC 8 hướng không xoay hai lần; đọc được nclx. Không sinh được HEIC 10-bit/8 hướng → SKIP kèm lý do, không giả PASS.
   - **CMM:** thử `liblcms2` qua `ctypes` (`TYPE_RGB_16`, `TYPE_RGB_FLT`) và/hoặc ColorSync; chuyển đổi với profile ma trận và profile LUT; sai số so với tham chiếu ≤ 1 LSB 16-bit. Ghi đề xuất chọn CMM. `PIL.ImageCms` chỉ ghi nhận cho 8-bit. Thiếu `liblcms2` trên máy → ghi rõ, không cài qua Homebrew khi chưa có phép.
   - **Model (chỉ đọc):** với từng thư mục BiRefNet_HR-matting, sam2.1-hiera-base-plus, vitmatte-base-composition-1k trong `/Users/phuthanh/LLMLocalAI`: định dạng (safetensors/.bin; HF/checkpoint gốc), SHA-256 trọng số; nạp thử với torch 2.5.1 + transformers 4.56.2 khi định dạng cho phép. Không chuyển đổi trọng số. Không nạp đồng thời hai model; giải phóng trước khi nạp model sau (INV-09). Đo `phys_footprint` đỉnh (không dùng RSS). Bỏ qua `big-lama`.
   - **Offline:** đặt `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HF_DATASETS_OFFLINE=1` trước import; `local_files_only=True`; chốt chặn `socket.socket.connect` ném lỗi — nạp model vẫn thành công.
4. Cấm (INV-11): `df`, `du`, `diskutil info`, `shutil.disk_usage`, `os.statvfs`. Không mạng ngoài lệnh `uv` cài gói đã liệt kê. Không tải model.
5. Code: type hints, tiếng Việt cho thông báo, lỗi một dòng không traceback ở output người đọc (traceback đầy đủ vào log).
6. Lệnh chạy > 2 phút → chạy nền, không để tiến trình mồ côi.

**Tests phải chạy:**
- `.venv/bin/ruff check tools tests` (nếu ruff chưa có trong ma trận: thêm làm dev-dependency và ghi lý do trong RESULT.md)
- `.venv/bin/python -m unittest discover -s tests -v`
- `.venv/bin/python tools/probe_env.py` → in tóm tắt + ghi `tools/probe_out/probe.json`

`test_probe_env.py` tối thiểu: ảnh PNG16/TIFF16 tổng hợp đọc ra giá trị > 255; hàm đọc ảnh probe không gọi Pillow cho ảnh > 8-bit; chốt socket chặn kết nối thật; script không chứa lời gọi bị cấm ở mục 4 (quét mã nguồn).

**Điều kiện PASS (Claude tự kiểm lại):**
- `ruff` sạch; unittest xanh; probe chạy hết, mọi mục có PASS/FAIL/SKIP + lý do, không mục nào "giả PASS".
- `pyproject.toml` ghim chính xác; `.python-version` là 3.12.x.
- Không file nào ngoài danh sách được phép bị sửa/tạo (kiểm bằng `git status`).
- Không ghi gì vào `LLMLocalAI` (so mtime/danh sách trước–sau); SHA-256 trọng số ghi trong `probe.json`.
- Danh sách gói thiếu (O11) và lệch ma trận được liệt kê rõ.
- Lưu ý: PoC có thể có mục FAIL về kỹ thuật (ví dụ HEIC xoay sai) — task vẫn PASS nếu kết quả **đo thật và báo trung thực**; task FAIL nếu probe không chạy, số đo thiếu, hoặc báo sai.

**Rủi ro:**
- transformers ≥ 4.50 từ chối `.bin` khi torch < 2.6 → ghi lại, đề xuất nâng torch, **không tự nâng**.
- torch 2.5.1 có thể không có wheel phù hợp → ghi lỗi nguyên văn, dừng mục đó.
- Nạp model tốn RAM: không chạy khi Photoshop đang mở; chỉ một model một lúc.
- HEIC mẫu 10-bit/8 hướng có thể không tự sinh được → SKIP có lý do.

**Báo cáo bắt buộc (`.ai-handoff/RESULT.md`):**
1. Task ID và trạng thái thực hiện.
2. Danh sách file đã tạo/sửa.
3. Tóm tắt thay đổi.
4. Lệnh đã chạy (nguyên văn) và output tóm tắt; bảng kết quả probe từng mục.
5. Số PASS/FAIL/SKIP của unittest.
6. Ma trận phiên bản thực cài; gói lỗi/lệch; gói thiếu (O11).
7. Đề xuất CMM; định dạng + SHA-256 từng model.
8. Vấn đề cần Claude/người dùng phê duyệt.

Dừng sau khi ghi RESULT.md. Không commit, không nhận task kế.
