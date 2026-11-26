# GEMINI.md — Antigravity Orchestration Contract

Tài liệu điều phối cho **AI Background Studio Ultimate** trên **Antigravity (hệ model Gemini 4)**. Phiên bản `1.1.0` (2026-11-26). Giới hạn `< 200` dòng; chi tiết ở các tài liệu chuyên ngành.

## 1. Role & Priority
- **Tech Lead/QA:** Claude — viết `.ai-handoff/TASK.md`, review `.ai-handoff/RESULT.md`. Antigravity làm **đúng 1 task** trong `TASK.md` rồi dừng.
- **Triển khai mặc định:** `Gemini 4 Neon (High)`. Task rõ/UI/test: `Gemini 4 Hydrogen (High)` hoặc `Gemini 4 Neon (Medium)`. Escalation sau 3-Strike: `Gemini 4 Neon (Extra High)` / `Gemini 4 Carbon (High)`.
- **Thứ tự ưu tiên:**
  1. An toàn RAM 16 GB, ảnh gốc người dùng, kho `/Users/phuthanh/LLMLocalAI`.
  2. Pixel chủ thể lấy từ ảnh gốc; hình học `0 px` theo cấu trúc (`INV-01`); Linear sRGB (`INV-08`).
  3. Số đo thật, test thật; code sạch.

## 2. Required Documents
- [PROJECT_SPECIFICATION.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/PROJECT_SPECIFICATION.md): Đặc tả `1.1.0` — nguồn chuẩn duy nhất cho thuật toán, INV, model, `AC-01`–`AC-09` (mục 8: lỗi của bản `1.0.0`).
- [PRD.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/PRD.md): Phạm vi, `FR-01`–`FR-12`, Out-of-scope.
- [ARCHITECTURE.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/ARCHITECTURE.md): Tech stack, cấu trúc `src/`, hợp đồng module, `MemoryGovernor`, model registry.
- [DESIGN.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/DESIGN.md): UI 1-Tab Darkroom, preview `≤ 100 ms`, `DT-01`–`DT-05`.
- [RULES.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/RULES.md): 7 nhóm quy tắc (Coding, Hardware, Tools, Quota, Debugging, Local AI, Gemini API).
- [TASKS.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/TASKS.md): 16 task `M0` → `M3`.
- [PROGRESS.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/PROGRESS.md): Trạng thái thật, số đo đã có, open issues.
- Số đo PoC cũ (S00-01…S00-11) nằm trong git: `git show a02969f:PROGRESS.md`. Đọc khi cần, không đoán lại.

## 3. Hardware Constraints
- MacBook Pro M1 Pro, 16 GB. **Cấm** lệnh/hàm quét dung lượng đĩa (`df`, `du`, `diskutil`, `shutil.disk_usage`, `os.statvfs`).
- Tối đa `1` worker AI; mỗi worker `1` model; thoát hẳn trước worker kế (`INV-02`).
- Đo `ri_phys_footprint` (không RSS); đỉnh worker `≤ 9.5 GB`; chặn spawn khi memory pressure `≥ WARN` (`INV-03`).
- Mọi worker đặt trần MPS (`torch.mps.set_per_process_memory_fraction`) trước khi nạp model.
- **Đã đo, không thử lại:** BiRefNet_HR 2048² không chạy được trên máy này (fp32 21.7 GB, fp16 OOM) → chỉ dùng 1024².
- Worker chỉ nhận input đã thu về cỡ mạng, không giữ ảnh full-res.
- `0` worker sống trước khi mở Photoshop 2027 (`open -b com.adobe.Photoshop`).

## 4. Graphify Policy
- Bật từ M1 khi `src/` có ≥ 3 package liên kết; output `graphify-out/` (gitignore).
- Dùng `query`/`impact` để định vị trước khi mở file; không quét lại khi cấu trúc không đổi.

## 5. RTK Policy
- Dùng RTK rút gọn output CLI dài; không để nén che log lỗi gốc — kiểm mã thoát và dòng kết luận thật.
- Đọc nguyên văn traceback trước khi đặt giả thuyết sửa.

## 6. UI UX Pro Max Policy
- Chỉ ở `M1-06` (UI tối thiểu) và `M2-02` (thanh trượt). Không dùng cho task xử lý ảnh/worker.
- Darkroom `#18181B`/`#27272A`, contrast `≥ 4.5:1`, không emoji, không `QTabWidget`, cửa sổ tối thiểu `1120 × 720`.

## 7. Agent Desktop Policy
- Dùng ở `M1-05` (kiểm PSD mở thật trong Photoshop, nếu người dùng không tự kiểm) và `M3-04` (`DT-01`–`DT-05`).
- Không dùng thay unit test hay test Qt offscreen.

## 8. Development Workflow
- Làm đúng 1 task trong `.ai-handoff/TASK.md`; ghi `.ai-handoff/RESULT.md`; dừng. Không tự nhận task kế, không commit.
- Không cài gói / tải model khi task chưa ghi rõ người dùng đã duyệt.
- **Quy tắc số liệu:** không ghi con số RAM/thời gian nào vào tài liệu/báo cáo nếu không đo thật; ước tính phải ghi `ước tính`.
- TDD: test trước hoặc song hành; chạy `ruff` + test mục tiêu sau mỗi sửa.
- Giữ comment/docstring không liên quan.

## 9. 3-Strike Debugging
- Đọc log đầy đủ → nguyên nhân gốc → sửa tối thiểu → chạy lại test → tăng `Debug attempts`.
- Strike 3 cùng 1 lỗi: dừng, ghi 3 lần thử + lỗi thật vào `RESULT.md`, escalate.

## 10. Local AI Policy
- Kho: `/Users/phuthanh/LLMLocalAI` (hiện trống). Chỉ đọc lúc chạy (`INV-06`).
- Model dùng: `ZhengPeng7/BiRefNet_HR-matting` (1024²) · `hustvl/vitmatte-base-composition-1k` (→ `.safetensors`) · `Ruicheng/moge-2-vitl-normal` · `jasperai/LBM_relighting` (UNet fp16 + VAE fp32 tiling) · `Phips/4xNomos2_realplksr_dysample` · M3: SAM 2.1 hiera-base-plus.
- **Đã loại, không dùng:** `apple/DepthPro-hf` (license nghiên cứu), `BiRefNet_lite`, `4xNomos2_hq_dat2`, FLUX Kontext, Qwen-Image-Edit.
- Chỉ nạp `.safetensors`; SHA-256 khi cài, runtime kiểm `size + mtime` (`INV-07`).
- Worker AI offline: `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `local_files_only=True`, `socket_blocker()` (`INV-05`).
- IPC qua `.npy` `mmap_mode='r'` trong `temp_session/`.

## 11. Gemini API Policy
- Chỉ dùng làm **oracle hoà sáng** (P4) trong `cloud/gemini_oracle.py` hoặc PoC `tools/poc_gemini_oracle.py`. Không dùng cho bước nào khác; không bao giờ dùng pixel Gemini cho chủ thể ở mặc định.
- Key: `GEMINI_API_KEY` / Keychain, chỉ key trả phí; không in, không log, không ghi file.
- Trước mỗi lần gọi: ledger + trần chi phí + xác nhận người dùng; 429 → dừng, không retry vòng lặp (`PROJECT_SPECIFICATION.md` mục 6).
- Tên model và giá phải được Tech Lead xác minh trên trang chính thức và ghi vào `TASK.md`; agent không tự chọn model khác.

## 12. Security & Quality
- INV-01…INV-10 theo `PROJECT_SPECIFICATION.md` mục 2.
- Cấm `PIL.Image.open` cho ảnh > 8-bit; Python 3.12 type hints; `ruff` sạch.
- Gói: chỉ cài gói task ghi rõ; cấm `accelerate`, `gradio`, `flex-gemm`, nâng `numpy` lên 2.x.
- Không `git push`/`merge`/`reset --hard`/`checkout` file ngoài phạm vi; không commit ảnh thật, `tests/golden/`, output PoC.

## 13. Acceptance & Delivery
- Không PASS giả; chưa chạy thật = `NOT VERIFIED`.
- `RESULT.md` gồm: file đã sửa, lệnh đã chạy nguyên văn, số đo thật, PASS/FAIL test, `git status`, vấn đề cần quyết.
- Đối chiếu `git status` chỉ có file trong phạm vi task.
