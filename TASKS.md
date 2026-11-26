# TASKS — AI Background Studio Ultimate

**Phiên bản:** `1.1.0` (2026-11-26) — thay 15 task `S00–S05` của bản `1.0.0` bằng **16 task `M0–M3`** theo `PROJECT_SPECIFICATION.md` mục 9.
Task chỉ `DONE` khi có lệnh + output thật; số đo hiệu năng phải đo trên M1 Pro. Mỗi lượt giao đúng 1 task qua `.ai-handoff/TASK.md`.

Quy ước chung cho mọi task (không nhắc lại từng task): `ruff check` sạch · `unittest` xanh · không `shell=True` · không lệnh quét đĩa · không ghi vào `/Users/phuthanh/LLMLocalAI` ngoài `tools/setup_models.py` / bước tải được duyệt · worker đặt trần MPS · `git status` chỉ có file trong phạm vi.

---

## M0 — PoC & nền tảng

### M0-01 — PoC hoà sáng LBM trên MPS
- **Mục tiêu:** Trả lời: LBM_relighting có chạy được trên M1 Pro 16 GB không, tốn bao nhiêu RAM/thời gian, có lỗi NaN VAE không, hình học có trôi không, và tỉ lệ sáng R có cho kết quả đẹp trên ảnh thật không.
- **Dependency:** Người dùng duyệt cài `diffusers` + `lbm --no-deps` và tải `jasperai/LBM_relighting` (~5 GB).
- **File:** `pyproject.toml` (tạo lại), `uv.lock`, `tools/poc_lbm_relight.py`, `tests/unit/test_m0_01_poc_lbm.py`, `.gitignore` (thêm `tools/m0_01_out/`).
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `TODO` (TASK.md đã viết)
- **AC:** Bảng số đo thật (nạp, suy luận theo số bước 1/2/4, đỉnh `phys_footprint`, MPS allocated) ở `1024×1536` (và `768×1152` nếu OOM); NaN/đen được phát hiện; sai dư căn ECC `I_LBM` vs `I_pre`; ảnh `I_pre`, `I_LBM`, bản đồ `R`, kết quả quotient cho 3 cặp ảnh thật. Kết quả xấu vẫn PASS nếu đo thật, báo thật.
- **Test:** đơn vị cho kích thước bội 64, kiểm NaN/đen, quotient bảo toàn chi tiết khi `R` hằng, mask phông trắng đơn giản.

### M0-02 — PoC oracle Gemini
- **Mục tiêu:** So chất lượng hoà sáng/bóng/phản chiếu của Gemini với LBM trên cùng `I_pre`; đo độ trôi hình học; đo thời gian và chi phí thật.
- **Dependency:** M0-01 (dùng lại `I_pre`); người dùng cấp **key trả phí** qua `GEMINI_API_KEY`, duyệt tối đa 6 lần gọi và trần chi phí PoC; Tech Lead xác minh tên model + giá trên trang chính thức trước khi giao.
- **File:** `tools/poc_gemini_oracle.py`, `tests/unit/test_m0_02_poc_gemini.py`, `pyproject.toml`/`uv.lock` (`google-genai`), `.gitignore` (`tools/m0_02_out/`).
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `TODO`
- **AC:** Ledger PoC ghi mỗi lần gọi; không vượt số lần/trần đã duyệt; sai dư ECC; ảnh so sánh LBM vs Gemini cho người dùng chọn. Key không xuất hiện trong log/file.
- **Test:** ledger chặn khi vượt trần (mock), xử lý 429 (mock), không gọi mạng khi thiếu xác nhận.

### M0-03 — Khung dự án, governor, model registry
- **Mục tiêu:** Package `studio_compositor`, `config.py`, `SessionWorkspace`, `offline_guard`, `MemoryGovernor` (1 worker, poll footprint, chặn pressure ≥ WARN, 0 mồ côi), `model_registry` + `tools/setup_models.py` (tải BiRefNet_HR-matting, ViTMatte → `.safetensors`, MoGe-2, RealPLKSR; manifest SHA-256 + license), `tools/bench_memory.py` (chế độ input cỡ mạng).
- **Dependency:** M0-01; người dùng duyệt tải 4 model và cài `moge --no-deps`, `spandrel`.
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `TODO`
- **AC:** test governor với tiến trình con thật (0 mồ côi); registry từ chối `.bin`/sai size; số đo thật đỉnh từng worker ≤ 9.5 GB (AC-04) hoặc báo vượt.
- **Test:** `test_governor_reaps_child`, `test_pressure_blocks_spawn` (mock sysctl), `test_registry_rejects_pickle_and_size_mismatch`, `test_socket_blocker_in_worker`, `test_session_workspace_cleans`.

### M0-G — Cổng M0 (Tech Lead + người dùng)
- Người dùng chọn oracle chính (LBM / Gemini / cả hai) từ ảnh PoC; Tech Lead chốt lại AC-05 bằng số đo M0 và cập nhật `PROJECT_SPECIFICATION.md`.

---

## M1 — Ghép cơ bản dùng được

### M1-01 — `core/color_io.py`
- **Mục tiêu:** FR-01. **Model:** `Gemini 4 Neon (Medium)` · **Dependency:** M0-03 · **Trạng thái:** `TODO`
- **AC:** giữ 16-bit PNG/TIFF; EXIF 8 hướng áp 1 lần; P3/AdobeRGB → Linear sRGB ≤ 1 LSB 16-bit; khung 4000 px giữ tỉ lệ.

### M1-02 — Tách chủ thể: `w_matting`, `w_refine`, `core/decontamination.py`
- **Mục tiêu:** FR-02. **Model:** `Gemini 4 Neon (High)` · **Dependency:** M1-01 · **Trạng thái:** `TODO`
- **AC:** trimap đúng ngưỡng; ô ViTMatte phủ 100% dải viền; `W` đa thức IRLS; viền không quầng trắng trên tổng hợp (ΔE < 3) và trên 3 ảnh thật (người dùng duyệt); bóng studio ngoài lõi bị loại; đỉnh RAM từng worker ghi lại.

### M1-03 — Đặt vị trí: `w_geometry`, `core/placement.py`
- **Mục tiêu:** FR-03 (khớp chân trời, mục P3). **Model:** `Gemini 4 Neon (High)` · **Dependency:** M1-02 · **Trạng thái:** `TODO`
- **AC:** test công thức `v_chân_nền = v_h_nền + s·(v_chân_mẫu − v_h_mẫu)` trên cảnh tổng hợp; fallback khi sàn < 5%; `warp_subject` bit-exact lặp lại; AC-03 trên ≥ 6 cặp thật (người dùng chấm).

### M1-04 — Hoàn thiện: `w_upscale`, AO, khớp hạt/nét (`core/shadow.py`, `core/finish.py`)
- **Mục tiêu:** FR-04, FR-05. **Model:** `Gemini 4 Neon (Medium)` · **Dependency:** M1-03 · **Trạng thái:** `TODO`
- **AC:** ghép ô Hann không đường nối; bỏ qua upscale khi nền ≥ 4000; AO chỉ làm tối sàn quanh điểm chạm; hạt khớp phương sai nhiễu nền ±20%; thời gian upscale nền 1365×2048 đo thật.

### M1-05 — `exporters/psd_writer.py` + xuất ảnh + mở Photoshop
- **Mục tiêu:** FR-06. **Model:** `Gemini 4 Neon (High)` · **Dependency:** M1-03 · **Trạng thái:** `TODO`
- **AC:** AC-06 — magic `8BPS`, ICC `0x040F`, 3 layer đúng tên/thứ tự, mask đen; **mở thật trong Photoshop 2027** (người dùng xác nhận hoặc Agent Desktop); chặn mở khi còn worker. Không mở được → chuyển dự phòng JSX, báo Tech Lead.

### M1-06 — `pipeline_runner` + UI tối thiểu + E2E M1
- **Mục tiêu:** Chạy P1→P3→AO→P5 từ UI: 2 ô kéo thả, `GHÉP ẢNH`, canvas zoom/Space, `[Chỉnh vị trí]`, `Lưu ảnh`, `Đưa vào Photoshop`. **Model:** `Gemini 4 Hydrogen (High)` + `UI UX Pro Max` · **Dependency:** M1-04, M1-05 · **Trạng thái:** `TODO`
- **AC:** không `QTabWidget`; E2E trên 3 cặp ảnh thật ra file + PSD; tổng thời gian đo thật; 0 worker sót.

---

## M2 — Hoà sáng

### M2-01 — `w_relight` + `core/quotient.py`
- **Mục tiêu:** FR-07 (P4 với oracle local). **Model:** `Gemini 4 Neon (High)` · **Dependency:** M0-G, M1-06 · **Trạng thái:** `TODO`
- **AC:** ECC loại kết quả lệch > 3 px; `λ_sharp=1` → lõi = `F ⊙ R_eff` (AC-01); vùng bóng `Z` chỉ áp trên sàn quanh chân; kiểm NaN; đỉnh RAM đo thật.

### M2-02 — Thanh trượt + chạy lại P4 khi đổi vị trí
- **Mục tiêu:** FR-08. **Model:** `Gemini 4 Hydrogen (High)` · **Dependency:** M2-01 · **Trạng thái:** `TODO`
- **AC:** preview ≤ 100 ms đo thật trên proxy khung nhìn; biên 0/1 của 3 thanh đúng công thức; xuất full-res khớp preview (sai khác chỉ do nội suy); đổi vị trí chỉ chạy lại P4.

---

## M3 — Cloud & chi tiết khó

### M3-01 — Gemini oracle trong app + `CostLedger`
- **Mục tiêu:** FR-09, AC-09. **Model:** `Gemini 4 Neon (High)` · **Dependency:** M0-G (nếu người dùng chọn dùng Gemini), M2-02 · **Trạng thái:** `TODO`
- **AC:** hộp xác nhận chi phí; trần ngày; ledger; 429; key từ env/Keychain; chế độ Local không mở socket (AC-07).

### M3-02 — Voan: `w_segment` (SAM 2.1) + `core/voile.py`
- **Mục tiêu:** FR-10. **Model:** `Gemini 4 Neon (High)` · **Dependency:** M2-02; người dùng duyệt tải SAM 2.1 · **Trạng thái:** `TODO`
- **AC:** test tổng hợp: vải truyền sáng trên phông trắng ghép lên nền tối khôi phục đúng `T ⊙ B`; trên ảnh voan thật nhìn xuyên thấy nền (người dùng duyệt); warp vùng voan dùng `warp_subject`.

### M3-03 — Phản chiếu sàn nước
- **Mục tiêu:** FR-11. **Model:** `Gemini 4 Neon (Medium)` · **Dependency:** M2-02 · **Trạng thái:** `TODO`
- **AC:** `λ_refl=0` → không đổi ảnh; phản chiếu bắt đầu đúng đường chân, mờ dần; người dùng duyệt trên nền sen.

### M3-04 — Nghiệm thu E2E + Agent Desktop
- **Mục tiêu:** AC-01 → AC-09, kịch bản `DT-01`–`DT-05` (`DESIGN.md`). **Model:** `Gemini 4 Neon (Extra High)` · **Dependency:** M3-01 → M3-03 · **Trạng thái:** `TODO`
- **AC:** toàn bộ test xanh; E2E offline trên ảnh thật; kho model + ảnh nguồn không đổi; người dùng nghiệm thu.
