# BẢN ĐẶC TẢ DỰ ÁN — AI Background Studio Ultimate

**Phiên bản:** `1.1.0` (2026-11-26 — sửa theo rà soát Tech Lead, thay thế `1.0.0`)
**Nền tảng đích:** macOS Apple Silicon — MacBook Pro M1 Pro, 16 GB Unified Memory
**Chế độ vận hành:** Local-first. AI cục bộ chạy offline; Google Gemini API là **tuỳ chọn** cho đúng 1 bước (hoà sáng), chỉ gọi khi người dùng bật và xác nhận chi phí.
**Chuẩn đầu ra:** cạnh dài `4000 px`, `sRGB IEC61966-2.1` nhúng ICC · ảnh phẳng `.jpg/.png/.tif` · `.psd` 3 layer.

> [!IMPORTANT]
> **Quy tắc số liệu:** mọi con số RAM/thời gian trong tài liệu này phải là (a) số đo thật có dẫn nguồn (`PROGRESS.md`, commit), hoặc (b) ghi rõ `ước tính` / `mục tiêu — chốt sau PoC`. Bản `1.0.0` vi phạm quy tắc này (xem mục 8).

---

## 1. Bài toán & giá trị cốt lõi

Nhiếp ảnh gia chụp mẫu + đạo cụ (đôn gỗ, bình hoa, quạt, váy voan) trên **phông trắng studio**, cần ghép vào **ảnh nền concept đã dọn người**. Công cụ cắt ghép thường hỏng ở voan mỏng (đục trắng), lệch ánh sáng, thiếu bóng/phản chiếu. AI sinh ảnh toàn phần thì làm méo mặt, bệt đường thêu.

**Nguyên tắc thiết kế:** pixel chủ thể trong ảnh xuất **luôn lấy từ ảnh gốc máy ảnh**. Model AI chỉ cung cấp *thông tin* (mask, hình học nền, tỉ lệ ánh sáng tần số thấp), không bao giờ cung cấp pixel chi tiết của chủ thể (ở mặc định).

**Dữ liệu thật (đã kiểm kê 2026-11-22, `/Users/phuthanh/HINHANH/26.10 Stu Win`):** ảnh mẫu Sony ILCE-7M4 `4672×7008` (33 MP), 8-bit sRGB, máy luôn để ngang, cao `1.0–1.2 m`; ảnh nền `Nền/12.jpg` `1365×2048`, không EXIF. Hệ quả:
- Chủ thể **không cần upscale/làm nét** (đã sắc hơn nền). Ảnh nền **thường cần upscale** (cạnh dài < 4000).
- Rủi ro chính về độ thật là **chủ thể nét căng trên nền mềm** → phải khớp độ nét/hạt của chủ thể với nền (P5).

### 1.1 Mục tiêu / Ngoài phạm vi / Cấm kỵ

| Loại | Nội dung |
| :--- | :--- |
| **Mục tiêu** | Ghép 1 cặp ảnh ra 4000 px sRGB; giữ nguyên hình học & chi tiết chủ thể; thanh trượt preview tức thì; mở `.psd` 3 layer trong Photoshop để cứu nét bằng cọ. |
| **Ngoài phạm vi MVP** | Xoá người khỏi nền; đổi tư thế/trang phục; RAW; batch; DaVinci Resolve. |
| **Cấm kỵ** | Lệch nhân dạng/đường thêu; dùng pixel do AI sinh cho chủ thể ở mặc định; tràn RAM (2 model nặng cùng lúc); layer PSD lệch `≥ 1 px`; gọi Gemini khi người dùng chưa xác nhận chi phí. |

---

## 2. Bất biến kỹ thuật (INV)

| Mã | Quy định |
| :--- | :--- |
| **INV-01** | `PlacementMatrix` là hệ quy chiếu duy nhất. Layer 2 và Layer 3 dùng **cùng một hàm warp** → lệch `0 px` theo cấu trúc (test bit-exact), không cần đo tương quan pha. |
| **INV-02** | Tối đa **1** worker AI sống. Mỗi worker nạp **1 model**, thoát hẳn, cha xác nhận PID chết trước worker kế. |
| **INV-03** | Đo `proc_pid_rusage(RUSAGE_INFO_V4).ri_phys_footprint` (không dùng RSS). Đỉnh mỗi worker `≤ 9.5 GB`. Trước khi spawn: đọc `kern.memorystatus_vm_pressure_level`; `≥ WARN` → chặn, báo 1 dòng. Đặt trần MPS (`set_per_process_memory_fraction`) trong mọi worker. |
| **INV-04** | `0` worker AI sống trước khi mở Photoshop. |
| **INV-05** | Worker AI cục bộ chạy offline: `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `local_files_only=True`, chặn socket ngoài loopback **trong worker**. Kết nối mạng duy nhất được phép: module `cloud/gemini_oracle.py`, chỉ sau khi người dùng xác nhận, có ghi sổ chi phí (mục 6). |
| **INV-06** | Ảnh nguồn và `/Users/phuthanh/LLMLocalAI` chỉ đọc lúc chạy; không ghi cache HF vào kho model. |
| **INV-07** | Runtime chỉ nạp `.safetensors`. SHA-256 tính **1 lần khi cài** (`manifest.json`); lúc chạy chỉ kiểm `size + mtime` (băm ~8 GB mỗi lần tốn hàng chục giây). |
| **INV-08** | Mọi phép trộn alpha/khử trắng/tỉ lệ sáng/bóng tính trong Linear sRGB `float32`; xuất sRGB nhúng ICC. |
| **INV-09** | Cấm `df`, `du`, `diskutil`, `shutil.disk_usage`, `os.statvfs`; cấm `shell=True`. |
| **INV-10** | Dữ liệu trung gian ở `temp_session/`, tự xoá khi xong phiên/đóng app. API key Gemini không bao giờ ghi vào repo, log hay `temp_session/`. |

---

## 3. Danh mục model

Kho: `/Users/phuthanh/LLMLocalAI` (hiện **trống** — mọi model phải tải lại có duyệt).

| Vai trò | Model | License | Số đo / trạng thái |
| :--- | :--- | :--- | :--- |
| Tách nền thô | `ZhengPeng7/BiRefNet_HR-matting` @ **1024²** | MIT | **Đo thật (S00-05):** fp32 1024² 10.5–11.5 s/ảnh, đỉnh 8.0 GB. 2048²: fp32 21.7 GB (swap), fp16 OOM → **cấm 2048²**. `deform_conv2d` chạy CPU trên MPS. Thử fp16 ở 1024². |
| Tinh viền tóc | `hustvl/vitmatte-base-composition-1k`, crop 1024² trên dải viền | Apache-2.0 | Sơ bộ chưa review (nháp S00-13): 6.75 GB khi worker giữ ảnh full. Chuyển `.bin` → `.safetensors` 1 lần khi cài. Ứng viên thay thế nếu kém: MEMatte (AAAI 2025). |
| Hình học nền | `Ruicheng/moge-2-vitl-normal` (fp16) | đọc license gốc khi tải | Chưa đo. Chỉ dùng để tìm **mặt sàn + đường chân trời**. Dự phòng: DA-V2 Metric Small (Apache-2.0, đo thật 3.46 GB, S00-11). |
| Vùng voan (M3) | SAM 2.1 hiera-base-plus (1 click) | Apache-2.0 | Sơ bộ 6.37 GB (encoder 1024², nháp S00-13). |
| Hoà sáng local | `jasperai/LBM_relighting` | **CC BY-NC 4.0** (dùng cá nhân được) | **Chưa đo** → PoC `M0-01` quyết định giữ hay bỏ. |
| Hoà sáng cloud (tuỳ chọn) | Gemini image (`gemini-3-pro-image` hoặc `gemini-3.1-flash-image`) | Điều khoản Google | Chưa đo. Giá tham khảo (trang tổng hợp, **phải xác minh trên trang giá chính thức trước khi code**): ~0.134 USD/ảnh 1K–2K (Pro). Ảnh đầu ra không có free tier. PoC `M0-02`. |
| Upscale nền | `Phips/4xNomos2_realplksr_dysample` qua `spandrel` | đọc license gốc khi tải | Chưa đo. Chọn vì nhanh; nền là phông/ảnh mềm, không cần DAT-2. |

**Đã loại (lý do):** `apple/DepthPro-hf` — trọng số Apple AMLR chỉ cho nghiên cứu (đọc ở S00-10) và trùng chức năng MoGe-2 · `BiRefNet_lite` — dự phòng RAM thay bằng hạ net-size 1024→768 · `4xNomos2_hq_dat2` — transformer nặng, ước tính hàng phút cho nền 1365×2048 trên M1 Pro · FLUX Kontext / Qwen-Image-Edit — vượt 16 GB.

---

## 4. Pipeline 5 bước

```mermaid
flowchart TD
    P1["P1 Đọc ảnh → Linear sRGB"] --> P2["P2 Tách chủ thể: BiRefNet 1024² → trimap → ViTMatte viền → khử trắng (+ voan M3)"]
    P1 --> P3["P3 Đặt vị trí: chân trời nền (MoGe-2) + khớp chân trời → PlacementMatrix (kéo tay được)"]
    P2 --> P4["P4 Hoà sáng: oracle (LBM local | Gemini) → tỉ lệ sáng R → chủ thể gốc + vùng bóng nền; bóng tiếp xúc AO; phản chiếu (M3)"]
    P3 --> P4
    P4 --> P5["P5 Hoàn thiện: upscale nền, khớp nét/hạt, xuất ảnh + PSD 3 layer, mở Photoshop"]
```

Worker AI (mỗi worker 1 model, tuần tự): `w_matting` (BiRefNet) → `w_refine` (ViTMatte) → `w_geometry` (MoGe-2) → `w_upscale` (RealPLKSR, chỉ khi nền < 4000 px) → `w_relight` (LBM) hoặc gọi `cloud/gemini_oracle`. `w_segment` (SAM 2.1) chỉ chạy khi người dùng click vùng voan.

### P1 — Đọc ảnh
- JPG/PNG/TIFF 8/16-bit qua `cv2.IMREAD_UNCHANGED`/`tifffile`, áp EXIF Orientation đúng 1 lần, ICC → Linear sRGB `float32` qua `liblcms2`.
- Khung xuất: cạnh dài `4000 px`, giữ tỉ lệ ảnh nền. Ảnh mẫu thu nhỏ theo `scale` của P3 (không phóng to chủ thể quá `1.0×` gốc).

### P2 — Tách chủ thể & khử ám trắng
1. `BiRefNet_HR-matting` ở 1024² → `α_coarse`, phóng về độ phân giải làm việc.
2. Trimap: nền `α < 0.01`, lõi `α > 0.98`, viền = phần còn lại giãn `15 px`. `ViTMatte` chạy theo crop 1024² **chỉ trên dải viền** → `α`.
3. **Trường trắng phông `W(x,y)`:** fit đa thức 2D bậc 6 theo kênh, IRLS Tukey trên pixel nền sạch (`α < 0.005`) — kế thừa S00-08 (không dùng Gaussian lớn: sai ở vùng bị chủ thể che rộng).
4. Màu tiền cảnh: `F = clip((I − (1−α)·W) / max(α, 0.08), 0, 1)`; vùng `α < 0.12` kẹp bão hoà theo trung vị lân cận `α ∈ [0.25, 0.60]`.
5. Bóng xám studio trên phông/sàn trắng (ngoài lõi) không được tính là vật thể: pixel có `k = I·W/W·W ∈ [k_min, 1.10]` và góc sắc độ nhỏ → nền (ngưỡng `1.10` từ S00-08; chốt trên golden).
6. **Voan (M3) — không giải được bằng matting.** Matting cho váy voan `α≈1` (vào vùng lõi → không bao giờ được tinh), và tách α/F của vải hồng nhạt trên phông trắng là bài toán thiếu phương trình. Dùng **mô hình truyền sáng**: trong vùng voan `V` (người dùng click 1 điểm → SAM 2.1 cho mask), `T = clip(I / W, 0, 1)`, ghép `F_voan = λ_voan·(T ⊙ B) + (1−λ_voan)·F` (`λ_voan` = thanh "Độ trong voan", mặc định `0.6`; `λ_voan=1` ≡ chế độ Multiply của Photoshop).

### P3 — Đặt vị trí bằng khớp đường chân trời
Lý do bỏ thuật toán `1.0.0`: luật "chân cách chân tường 6–18% chiều cao sàn" đặt mẫu sát tường và nhỏ (nền sen: chân rơi vào `y≈1340–1430/2000`, trong khi ảnh ghép tay của người dùng chân ở `~97%` chiều cao); `D`, `f_px` không xuất hiện trong công thức scale.

**Mô hình:** hai máy đều để ngang, cùng độ cao (`1.0–1.2 m`, người dùng xác nhận) → mọi điểm chạm sàn thoả `h_px / (v_chân − v_h) = H_vật / H_máy` ở cả hai ảnh. Do đó khi **trùng đường chân trời** và chọn 1 tham số `s`:

`v_chân_nền = v_h_nền + s · (v_chân_mẫu − v_h_mẫu)` ; `x` tự do.

1. `v_h_mẫu`: dòng giữa ảnh mẫu (máy ngang, ảnh không crop — kiểm kích thước gốc `4672×7008`; khác kích thước → coi là đã crop, dùng MoGe-2 trên ảnh mẫu).
2. `v_h_nền`: MoGe-2 → mặt sàn (pháp tuyến OpenCV `n_y < −0.65`) → fit mặt phẳng RANSAC → đường chân trời. Không tìm được sàn (`< 5%` ảnh) → giả định dòng giữa + cảnh báo 1 dòng.
3. `v_chân_mẫu`: hàng thấp nhất của `α > 0.5` thuộc cụm chạm sàn (chân/chân đôn/gấu váy).
4. Chọn `s` sao cho chiều cao cụm chủ thể chiếm `62–76%` khung, mép trên `≥ 8%`, `v_chân_nền ≤ 0.97·H`; nếu không thoả đồng thời → ưu tiên không cắt đầu/chân. `x` = tâm khoảng trống sàn rộng nhất (tránh vật cản theo bước nhảy độ sâu), mặc định giữa khung.
5. Người dùng kéo/phóng khung khi bật `[Chỉnh vị trí]`; kéo dọc thì `s` đổi theo công thức trên để giữ phối cảnh (tuỳ chọn "Khoá phối cảnh", mặc định bật).

### P4 — Hoà sáng qua oracle + khoá chi tiết
1. Dựng ảnh sơ bộ `I_pre` (nền + chủ thể đã đặt + bóng tiếp xúc) ở cỡ oracle (LBM: `1024×1536` dọc, bội 64; Gemini: cạnh dài ~2K).
2. Oracle trả `I_orc`:
   - **LBM local:** UNet `float16`, VAE `float32` + tiling, kiểm `np.isfinite`.
   - **Gemini (tuỳ chọn):** prompt yêu cầu hoà ánh sáng, đổ bóng, phản chiếu sàn, **không** dịch/đổi kích thước/đổi người, mặt, trang phục, đạo cụ.
3. **Căn ảnh:** ECC affine trên độ chói giữa `I_orc` và `I_pre`; sai dư `> 3 px` (ở cỡ oracle) → loại kết quả, báo 1 dòng, giữ kết quả không hoà sáng.
4. Tỉ lệ sáng tần thấp (Guided Filter `r=16`): `R = clip((GF(I_orc)+0.02)/(GF(I_pre)+0.02), 0.25, 3.2)` → phóng lên khung xuất.
5. Áp dụng:
   - Chủ thể: `F_lit = F ⊙ ((1−λ_light) + λ_light·R)`.
   - Nền trong **vùng bóng** `Z` (dải sàn quanh chân chủ thể, giãn theo chiều cao chủ thể): `B_lit = B ⊙ ((1−λ_shadow) + λ_shadow·R)` — bóng đổ/phản chiếu do oracle vẽ có sẵn, không tự ước lượng hướng sáng.
   - Bóng tiếp xúc AO (luôn có, kể cả khi không có oracle): lớp tối hẹp `3–16 px` dưới điểm chạm sàn.
   - `F_final = λ_sharp·F_lit + (1−λ_sharp)·I_orc` (mặc định `λ_sharp = 1.0` → không pixel AI nào trên chủ thể).
   - `I_out = α·F_final + (1−α)·B_lit + λ_light·L_wrap` (light wrap `2–6 px`).
6. **Phản chiếu sàn nước (M3)** khi oracle là LBM hoặc người dùng bật: lật chủ thể qua đường chân, mờ dần theo khoảng cách + hệ số Fresnel, méo theo thành phần tần số cao của sàn nền; thanh "Phản chiếu" mặc định `0`.

> Bỏ khỏi `1.0.0`: ước lượng hướng sáng bằng bình phương tối thiểu trên pháp tuyến (không tin cậy trên phông vẽ, O5 cũ chưa từng đóng) và kiểm tương quan pha "0 px" cho chủ thể (thừa theo INV-01).

### P5 — Hoàn thiện & xuất
1. Upscale nền khi cạnh dài `< 4000`: RealPLKSR 4×, ô `512` chồng `64` trộn Hann, rồi Lanczos về khung đích.
2. Khớp hạt: đo phương sai nhiễu cao tần vùng phẳng của nền, phủ hạt tương ứng lên chủ thể. Khớp nét: nếu nền mềm hơn chủ thể (năng lượng cao tần thấp hơn), làm mềm nhẹ **viền** `α` theo mức tương ứng (không làm mờ lõi).
3. Mã hoá sRGB (`uint8` cho `.jpg/.psd`, `uint16` cho `.tif`), nhúng ICC.
4. **PSD 3 layer** (writer Python tự viết, PSD v1 8-bit RGB, RLE PackBits, ICC resource `0x040F`): `01_Background` · `02_AI_Composite` · `03_Original_Subject` (pixel gốc sau warp + khử trắng, kênh trong suốt từ `α`, User Mask `-2` toàn đen). Dự phòng nếu writer không mở được trong Photoshop 2027: `adapters/photoshop/build_psd.jsx` đã chạy được ở S00-06 (lấy lại từ commit `a02969f`).
5. Mở Photoshop: `open -b com.adobe.Photoshop <psd>` sau khi `active_workers == 0`.

### Thanh trượt
Preview tính ở **độ phân giải khung nhìn** (~2–3 MP), mục tiêu `≤ 100 ms`; full-res chỉ tính khi lưu/xuất. (Tính 12 MP `float32` bằng numpy mỗi lần kéo ước tính 300–600 ms — không đạt.)

| Thanh | Ký hiệu | Mặc định | Milestone |
| :--- | :--- | :--- | :--- |
| Cường độ hoà sáng | `λ_light` | `0.85` | M2 |
| Độ bóng sàn | `λ_shadow` | `0.70` | M2 (M1: chỉ AO) |
| Giữ nét gốc | `λ_sharp` | `1.00` | M2 |
| Độ trong voan | `λ_voan` | `0.60` | M3 |
| Phản chiếu | `λ_refl` | `0.00` | M3 |

---

## 5. Giao diện 1 tab (PySide6)

Một cửa sổ, không tab. Cột trái: 2 ô kéo thả (Nền, Mẫu) → `GHÉP ẢNH (⌘R)` → thanh trượt → `Lưu ảnh (⌘S)`, `Đưa vào Photoshop (⌘P)`. Công tắc `Hoà sáng: Local | Gemini` (Gemini tắt mặc định; bật thì mỗi lần chạy hiện hộp xác nhận chi phí). Canvas: zoom 25–400%, giữ `Space` xem Trước/Sau, `[Chỉnh vị trí]`, `[Chọn vùng voan]` (M3). Chi tiết: `DESIGN.md`.

---

## 6. Google Gemini API — quy tắc dùng

- **Chỉ 1 chỗ:** oracle hoà sáng P4. Không dùng cho matting, đặt vị trí, hay pixel chủ thể.
- **Key:** biến môi trường `GEMINI_API_KEY` hoặc macOS Keychain; **chỉ dùng key trả phí** (gói miễn phí có thể dùng dữ liệu gửi lên để cải thiện sản phẩm — đây là ảnh khách hàng).
- **Kiểm quota/chi phí trước khi gọi** (API không trả "quota còn lại"):
  1. `CostLedger` (`~/Library/Application Support/AIBackgroundStudio/gemini_ledger.jsonl`): mỗi lần gọi ghi thời điểm, model, cỡ ảnh, chi phí ước tính theo bảng giá trong `config.py` (kèm ngày xác minh giá).
  2. Trần chi tiêu/ngày (mặc định `1.00 USD`, người dùng đổi được); vượt trần → không gọi.
  3. Hộp xác nhận trước mỗi lần gọi: chi phí ước tính + tổng hôm nay.
  4. Lỗi `429 RESOURCE_EXHAUSTED` → backoff 1 lần rồi dừng, báo 1 dòng, rơi về LBM/không hoà sáng.
  5. Đối chiếu usage thật trên AI Studio / Cloud Billing (thủ công).
- Timeout mạng `60 s`; không retry vòng lặp.

---

## 7. Tiêu chí nghiệm thu (AC)

Nghiệm thu trên **ảnh thật** `26.10 Stu Win` (≥ 3 ảnh mẫu × ≥ 2 nền, gồm nền sen người dùng gửi 2026-11-26 — cần chép vào `Nền/`), không chỉ dữ liệu tổng hợp.

| Mã | Hạng mục | PASS |
| :--- | :--- | :--- |
| AC-01 | Khoá hình học & chi tiết | Layer 3 và chủ thể Layer 2 dùng cùng warp, test bit-exact; với `λ_sharp=1`, vùng `α>0.98` của Layer 2 = `F ⊙ R_eff` (không có pixel oracle). |
| AC-02 | Viền & voan | Viền tóc không quầng trắng (ΔE viền so tham chiếu tổng hợp `< 3`); vùng voan đã chọn nhìn xuyên thấy nền (người dùng duyệt trên ảnh thật). |
| AC-03 | Đặt vị trí | Trên ≥ 6 cặp thật: không cắt đầu/chân, chân nằm trên sàn, sai lệch chân trời `≤ 2%` chiều cao; người dùng chấp nhận ≥ 4/6 không cần kéo tay. |
| AC-04 | RAM | Đo thật: mỗi worker `≤ 9.5 GB`, đồng thời `1`, mồ côi `0`. |
| AC-05 | Tốc độ | **Mục tiêu, chốt lại sau M0:** chạy đủ local `≤ 120 s` (gồm upscale nền); preview thanh trượt `≤ 100 ms`; lưu full-res `≤ 10 s`. |
| AC-06 | PSD | Mở trong Photoshop 2027 không lỗi, đủ 3 layer đúng thứ tự, Layer 3 mask đen tô cọ được, profile sRGB. |
| AC-07 | Offline & toàn vẹn | Chế độ Local: chạy đủ khi ngắt mạng; kho model và ảnh nguồn không đổi (SHA-256 + mtime trước/sau). |
| AC-08 | Mã nguồn | `ruff` sạch; AST: 0 lời gọi INV-09, 0 `shell=True`; toàn bộ test xanh. |
| AC-09 | Chi phí Gemini | Mọi lần gọi có bản ghi ledger; vượt trần ngày bị chặn; không gọi khi chưa xác nhận; 429 xử lý đúng (test mock). |

---

## 8. Đính chính bản 1.0.0 (lý do sửa)

| Bản 1.0.0 | Thực tế / quyết định 1.1.0 |
| :--- | :--- |
| BiRefNet_HR 2048², ~7.8 GB, 3–4.5 s | Đo thật: 2048² không chạy được (21.7 GB / OOM); 1024² 11 s, 8.0 GB. |
| DepthPro + MoGe-2 | DepthPro bị loại ở S00-10 (license nghiên cứu); MoGe-2 đủ. |
| DAT-2 upscale 4–8 s | Không có số đo; DAT-2 nặng → dùng RealPLKSR. |
| Toàn trình 18–30 s | Không có số đo; mục tiêu mới `≤ 120 s`, chốt sau PoC. |
| Thanh trượt 4K `< 80 ms` | Không khả thi bằng numpy full-res → preview cỡ khung nhìn. |
| Auto-place theo chân tường + "62–76% khung" | Sai phối cảnh, trái ảnh ghép tay → khớp đường chân trời. |
| Voan giải bằng matting (AC-02) | Matting cho voan `α≈1` → mô hình truyền sáng + chọn vùng. |
| Hướng sáng ước lượng từ pháp tuyến | Không tin cậy → bóng lấy từ oracle + AO. |
| Phản chiếu nước ngoài phạm vi | Nền mẫu có sàn nước → thêm (M3). |
| SHA-256 mỗi lần chạy | 1 lần khi cài; runtime `size + mtime`. |
| 100% offline, cấm Google API | Gemini tuỳ chọn cho oracle, có ledger + xác nhận. |
| MemoryGovernor 3 tầng + BiRefNet_lite | 1 cổng áp lực RAM; dự phòng = hạ net-size. |
| `pytoshop`/`psd-tools` | Writer PSD tự viết + test mở thật; JSX S00-06 làm dự phòng. |

---

## 9. Lộ trình 4 milestone

| Milestone | Nội dung | Cổng |
| :--- | :--- | :--- |
| **M0 — PoC & nền tảng** | PoC LBM trên MPS; PoC Gemini oracle; khung dự án + governor + tải model | Người dùng chọn oracle chính (LBM / Gemini / cả hai) từ ảnh PoC |
| **M1 — Ghép cơ bản dùng được** | P1, P2 (không voan), P3, P5, bóng AO, UI tối thiểu | Ghép được ảnh thật, mở PSD trong Photoshop |
| **M2 — Hoà sáng** | P4 với oracle local, 3 thanh trượt, chỉnh vị trí → chạy lại P4 | AC-01, AC-05 |
| **M3 — Cloud & chi tiết khó** | Gemini trong app + ledger, voan, phản chiếu, kiểm thử GUI thật | AC-01 → AC-09 |

Chi tiết task: `TASKS.md`.
