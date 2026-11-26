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

### M0-01B — PoC tách nền BiRefNet + neo cạnh cắt (thêm 2026-11-26)
- **Mục tiêu:** Sửa 2 lỗi M0-01 trên ảnh bán thân/cận mặt: mask flood-fill giữ phông bị đạo cụ bao kín → thay bằng `BiRefNet_HR-matting` 1024² + lọc liên thông theo điểm neo đầu; P3 làm mép cắt treo giữa khung → quy tắc "cạnh cắt của ảnh mẫu phải chạm/ra ngoài cạnh khung". Chạy lại LBM `B_t64` 1 bước trên 4 dạng ảnh (`PWD09579`, `09648`, `09667`, `09671`).
- **Dependency:** M0-01; người dùng đã duyệt tải `BiRefNet_HR-matting` (2026-11-26).
- **File:** `tools/poc_birefnet_mask.py`, `tools/poc_common.py`, `tools/poc_lbm_relight.py`, `tests/unit/test_m0_01b_mask_placement.py`, `.gitignore` (`tools/m0_01b_out/`).
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `REVIEW` — đạt kỹ thuật (BiRefNet fp32 ~8–9 s, 7.6 GB; fp16 timeout do `deform_conv2d` CPU); người dùng chưa ưng → M0-01C. Lưu ở `.ai-handoff/archive/M0-01B_*.md`
- **AC:** số đo BiRefNet thật; ảnh nguyên người giữ vị trí cũ (≤ 1 px); bán thân/cận mặt không lộ mép cắt; `sheet.jpg` 4 ảnh cho người dùng chấm. Sau khi người dùng chấm, bổ sung quy tắc neo cạnh cắt vào P3 (`PROJECT_SPECIFICATION.md`).

### M0-01C — PoC giữ đạo cụ + phóng & làm mờ nền theo cỡ cảnh (thêm 2026-11-26)
- **Mục tiêu:** Người dùng chấm M0-01B: mất bình/bàn (BiRefNet matting chỉ lấy người) và nền cận mặt không có hiệu ứng xoá phông. Mask = BiRefNet người ∪ đạo cụ (phán phông trắng theo màu từng pixel, không flood-fill); phân loại cỡ cảnh (`full`/`three_quarter`/`half`/`closeup`) → phóng nền `z` 1.0–1.5 + làm mờ đĩa `r` 0–0.014·H trong Linear sRGB; LBM `B_t64` trên nền gốc và nền mờ. 6 ảnh: `PWD09579`, `Người đứng/PWD09716`, `09648`, `09667`, `09671`, `09669`.
- **Dependency:** M0-01B. Không tải model, không cài gói.
- **File:** `tools/poc_common.py`, `tools/poc_birefnet_mask.py`, `tools/poc_lbm_relight.py`, `tests/unit/test_m0_01c_props_bokeh.py`, `.gitignore` (`tools/m0_01c_out/`).
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `REVIEW` — PASS kỹ thuật; cận mặt/bán thân đạt xoá phông; toàn thân sót bóng sàn + thanh cuộn phông, `09648` nhận nhầm cỡ cảnh → M0-01D. Lưu ở `.ai-handoff/archive/M0-01C_*.md`
- **AC:** đạo cụ giữ, phông bị bao kín bị bỏ; bảng cỡ cảnh/`z`/`r`; `sheet.jpg` 6 ảnh + `contact.jpg`. Sau khi người dùng chấm: cập nhật P2 (đạo cụ), P3 (neo cạnh cắt), thêm bước làm mờ nền theo cỡ cảnh vào `PROJECT_SPECIFICATION.md`.

### M0-01D — Sửa mask toàn thân + nhận cỡ cảnh bằng khuôn mặt (thêm 2026-11-26)
- **Mục tiêu:** Sau M0-01C (cận mặt/bán thân đạt xoá phông): tách lớp bóng sàn (`sat_wb < 0.08`, `0.20 ≤ luma/W < 0.55`) ra khỏi mask và lưu `shadow_map`; bỏ đạo cụ chạm mép trên (thanh cuộn phông); cỡ cảnh theo `face_ratio` (Haar OpenCV có sẵn), dự phòng `head_ratio`. 6 ảnh như M0-01C, dùng lại mask BiRefNet.
- **Dependency:** M0-01C. Không tải model, không cài gói.
- **File:** `tools/poc_common.py`, `tools/poc_lbm_relight.py`, `tests/unit/test_m0_01d_shadow_framing.py`, `.gitignore` (`tools/m0_01d_out/`).
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `REVIEW` — đạt một phần: bỏ được thanh cuộn phông, `09648` đúng `three_quarter`; còn sàn sáng phẳng, lỗ trên bình đen, ngưỡng cỡ cảnh khớp theo mẫu → M0-01E. Lưu ở `.ai-handoff/archive/M0-01D_*.md`
- **AC:** `PWD09716` về nhánh `p3_horizon`, không thanh cuộn phông; không còn bóng sàn trong ảnh ghép toàn thân; cỡ cảnh 6/6 (hoặc ngưỡng đề xuất từ số đo); không làm xấu ảnh đã ổn.

### M0-01E — Bỏ sàn sáng phẳng, lấp lỗ đạo cụ, zoom/mờ nền liên tục (thêm 2026-11-26)
- **Mục tiêu:** Bỏ mảng sàn sáng phẳng (`luma/W ≥ 0.55`, độ lệch xám 7×7 `< 3`, vành ≥ 50% giáp phông) khỏi mask; lấp lỗ kín không chứa phông trong đạo cụ giữ; `z`/`r` nội suy liên tục theo `face_ratio`; phân loại và đặt vị trí dùng chung `α_final`.
- **Dependency:** M0-01D. Không tải model, không cài gói.
- **File:** `tools/poc_common.py`, `tools/poc_lbm_relight.py`, `tests/unit/test_m0_01e_floor_holes_continuous.py`, `.gitignore` (`tools/m0_01e_out/`).
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `REVIEW` — PASS 7/7 (2026-11-26): `09716` về `p3_horizon`, hết sàn trắng xám (còn ~0,25% sát chân đôn `09716`), bình đen hết lỗ, `r` `09667`/`09669` = 17,3/19,7 px. Tham số chỉnh theo số đo: `flat_floor_tex_max = 4.5`, `hole_max_bg_ratio = 0.15`. Lưu ở `.ai-handoff/archive/M0-01E_*.md`
- **Việc thêm do người dùng yêu cầu trực tiếp Antigravity (xác nhận 2026-11-26):** khử ám trắng viền tóc (`decontaminate_white_spill_linear`, `refine_dark_hair_alpha`); Guided Filter biên đạo cụ; lọc hốc phông kẹp giữa váy/voan; bóng tiếp xúc sàn + light wrap (`compute_ground_shadow_atten`); nạp LBM `bfloat16` streaming `safe_open` (đỉnh RAM 8,32–9,01 GB). Còn mở: O-08.
- **AC:** `PWD09716` về `p3_horizon`; không còn mảng sàn trắng xám ở ảnh toàn thân; bình đen không thủng; 4 ảnh đã ổn lệch đạo cụ ≤ 1 điểm %; `09667`/`09669` chênh `r` ≤ 3 px.

### M0-01F — Mask đạo cụ bằng SAM 2.1 Small (thêm 2026-11-26)
- **Mục tiêu:** Người dùng chấm M0-01E "còn nhiều chi tiết thừa". Thay mask đạo cụ đoán theo pixel bằng SAM 2.1 hiera-small (Apache-2.0, `ee5bba1d`, 184 MB), gợi ý tự động từ thành phần đạo cụ M0-01E (khung + điểm dương + điểm âm trên sàn/bóng). So E vs F trên 6 ảnh.
- **Dependency:** M0-01E. Tải 1 model (người dùng duyệt 2026-11-26); không cài gói (`transformers 4.56.2` có `Sam2Model`).
- **File:** `tools/poc_sam_props.py`, `tools/poc_common.py`, `tools/poc_lbm_relight.py`, `tests/unit/test_m0_01f_sam_props.py`, `.gitignore` (`tools/m0_01f_out/`), `/Users/phuthanh/LLMLocalAI/segment/sam2.1-hiera-small/`.
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `REVIEW` — đạt một phần (2026-11-26): SAM sạch sàn khối đặc (dải chân 45 px `80→26`, `248→6` px), giữ đợt gỗ đôn; mất hoa/cành mảnh (`detail_loss` 6,9 / 7,9 / 19,5%). Claude chạy lại 2 ảnh: mask trùng bit, đỉnh 2,66 GB. Người dùng quyết giữ đợt gỗ tầng dưới → M0-01G. Lưu ở `.ai-handoff/archive/M0-01F_*.md`
- **AC:** `floor_leak` F < E ở 3 ảnh có đạo cụ; hết mảnh xám chân đôn `09716`/`09579`; `detail_loss` ≤ 1%; khe đôn/ô bàn trong suốt; RAM ≤ 9.5 GB; người dùng chấm `compare.jpg`.

### M0-01G — Mask đạo cụ lai SAM + chi tiết mảnh M0-01E (thêm 2026-11-26)
- **Mục tiêu:** Tách đạo cụ thành phần đặc/mảnh, mỗi phần 1 đối tượng SAM; ghép SAM với chi tiết có vân/màu của E bám sát vật, bỏ phông trắng phẳng lọt trong mask.
- **Dependency:** M0-01F. Không tải model, không cài gói.
- **File:** `tools/poc_sam_props.py`, `tools/poc_common.py`, `tools/poc_lbm_relight.py`, `tests/unit/test_m0_01g_hybrid_props.py`, `.gitignore` (`tools/m0_01g_out/`).
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `REVIEW` — gần đạt (2026-11-26): khôi phục hoa mảnh (mất chi tiết ngoài dải sàn 0,05–0,17%), sạch phông lọt (`370→8` px). Còn 4 lỗi: dải 45 px áp nhầm khi vật bị khung cắt, fallback mảnh nở 4–5×, dải trắng sát gỗ, cánh sen nhạt. Claude chạy lại 2 ảnh khớp bit → M0-01H. Lưu ở `.ai-handoff/archive/M0-01G_*.md`
- **AC:** `detail_loss` G ≤ 1%; `floor_leak_band` G ≤ F; `bg_flat_in_prop` G < F; khe đôn/ô bàn trong suốt; RAM ≤ 9.5 GB; người dùng chấm `compare.jpg`/`crops.jpg`.

### M0-01H — Mask đạo cụ lai bản hoàn thiện (thêm 2026-11-26)
- **Mục tiêu:** Sửa 4 lỗi của G (dải chân chỉ cho vật chạm sàn; bỏ fallback mảnh; bỏ phông thông ra ngoài; bù cánh hoa mịn + lấp lỗ nhỏ). Kiểm chéo trên 3 ảnh mới chưa dùng để chỉnh. Task mask đạo cụ cuối của M0.
- **Dependency:** M0-01G. Không tải model, không cài gói; chạy `poc_birefnet_mask.py` (không sửa) cho 3 ảnh mới.
- **File:** `tools/poc_sam_props.py`, `tools/poc_common.py`, `tools/poc_lbm_relight.py`, `tests/unit/test_m0_01h_hybrid_final.py`, `.gitignore` (`tools/m0_01h_out/`).
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `REVIEW` — chưa PASS (2026-11-26): 6 ảnh chuẩn đạt số đo (`detail_loss_tex` ≤ 0,141%, `bg_outside` ≤ 14 px), Claude chạy lại 2 ảnh khớp bit. Lỗi: ảnh kiểm chéo `09601` lọt dải phông biên trái ~80×970 px (2K) do thành phần E dính bàn → điểm dương SAM rơi trên phông; `09716` còn 3 mảnh sàn xám (`is_shadow`) dưới đợt đôn. Agy thêm hằng `HYBRID_H_FLOOR_MIN_Y_RATIO = 0,65`, `..._BELOW_PAD_PX = 15` và loại `is_bg` khỏi `detail_loss` (số gốc 0,66–2,09%), có ghi lý do
- **AC:** `detail_loss_tex` ≤ 0,5%, `detail_loss_all` ≤ 2%; `floor_leak_band` ≤ F; `bg_outside_in_prop` ≤ 20 px; khe/ô trong suốt ≥ F − 1; 3 ảnh kiểm chéo không mảnh sàn/phông > 30×30 px; người dùng chấm `crops.jpg`/`holdout_crops.jpg`. PASS → chốt mask đạo cụ cho M1-02, sang M0-02.

### M0-01I — Mask đạo cụ: phông chạm biên khung + bóng sàn dưới đôn (thêm 2026-11-26)
- **Mục tiêu:** Sửa 2 lỗi của H: dải phông tối viền chạm biên khung lọt vào mask (`09601`), bóng sàn dưới đợt đôn thông ra ngoài (`09716`). Đo lỗi bằng máy (`leaks`, `leak_max_bbox`). 9 ảnh phát triển (6 chuẩn + 3 kiểm chéo cũ) + 3 ảnh kiểm chéo mới.
- **Dependency:** M0-01H. Không tải model, không cài gói; chạy `poc_birefnet_mask.py` (không sửa) cho 3 ảnh mới.
- **File:** `tools/poc_sam_props.py`, `tools/poc_common.py`, `tools/poc_lbm_relight.py`, `tests/unit/test_m0_01i_edge_floor.py`, `.gitignore` (`tools/m0_01i_out/`).
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `REVIEW` — chưa PASS (2026-11-26): ruff sạch, 61/61 test, Claude chạy lại `09716`/`09601` (I) và `09716` (H) trùng bit cả LBM. Lỗi I2 và sàn dưới gầm đôn 2 ảnh kiểm chéo mới đã sạch. Còn: `09601` mảng phông góc mặt bàn ~67×37 px (2K) + viền phông dọc mép trái chân bàn (~26×396, rộng 4–8 px) + phông qua lỗ khung chạm; `leaks` báo `0×0` vì chỉ đếm pixel `tex` thấp và đo sàn bằng chính luật sửa. → M0-01J. Lưu ở `.ai-handoff/archive/M0-01I_*.md`
- **AC:** `leak_max_bbox` < 30×30 px (2K) ở 12 ảnh; `detail_loss_tex` ≤ 0,5%, `detail_loss_all` ≤ 2%, raw không tăng quá 0,3 điểm so với H; các số khác không xấu hơn H; người dùng chấm `crops.jpg`/`holdout_crops.jpg`. PASS → chốt mask đạo cụ cho M1-02, sang M0-02.

### M0-01J — Mask đạo cụ: tinh chỉnh biên ở độ phân giải gốc + lỗ chạm + đo lọt độc lập (thêm 2026-11-26)
- **Mục tiêu:** Sửa lỗi còn lại của I ở độ phân giải gốc: dải biên giáp phông chiếu màu lên đoạn phông `B` → đạo cụ `F` (bỏ viền/mảng phông `09601`), bỏ lỗ kín khớp màu phông trong vật đặc (khung chạm). Thay `leaks` bằng phép đo độc lập: `bg_resid` (màu so với phông cục bộ), `edge_offset` (so với cạnh Canny), `hole_resid`. 12 ảnh phát triển + 3 ảnh kiểm chéo mới.
- **Dependency:** M0-01I. Không tải model, không cài gói; chạy `poc_birefnet_mask.py` (không sửa) cho 3 ảnh mới.
- **File:** `tools/poc_sam_props.py`, `tools/poc_common.py`, `tools/poc_lbm_relight.py`, `tests/unit/test_m0_01j_band_holes.py`, `.gitignore` (`tools/m0_01j_out/`).
- **Model:** `Gemini 4 Neon (High)` · **Trạng thái:** `TODO` (TASK.md đã viết; M0-01I lưu ở `.ai-handoff/archive/`)
- **AC:** `resid_max_bbox` < 30×30 px (2K) và `edge_offset` p95 ≤ 2 px (2K) ở 15 ảnh; `hole_resid` = 0 ở `09648`/`09601`; `detail_loss_tex` ≤ 0,5%, `detail_loss_all` ≤ 2%, raw không tăng quá 0,3 điểm so với I; không khuyết thêm cánh sen trắng/sỏi; người dùng chấm `crops.jpg`/`holdout_crops.jpg`. PASS → chốt mask đạo cụ cho M1-02, sang M0-02.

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
