# PRD — AI Background Studio Ultimate

**Phiên bản:** `1.1.0`
**Ngày cập nhật:** `2026-11-26` (sửa theo rà soát Tech Lead; đặc tả thuật toán ở `PROJECT_SPECIFICATION.md` `1.1.0`)
**Nền tảng:** macOS Apple Silicon — MacBook Pro M1 Pro, 16 GB
**Chế độ:** Local-first; Google Gemini API tuỳ chọn cho bước hoà sáng, có xác nhận chi phí.

---

## 1. Product Overview

Ứng dụng desktop 1 tab ghép **mẫu + đạo cụ chụp trên phông trắng studio** vào **ảnh nền concept đã dọn người**. Pixel chủ thể luôn lấy từ ảnh gốc; AI chỉ cung cấp mask, hình học nền và tỉ lệ ánh sáng tần thấp. Xuất ảnh 4000 px sRGB và `.psd` 3 layer mở thẳng trong **Adobe Photoshop 2027** để cứu nét bằng cọ.

## 2. Mục tiêu & phạm vi

1. **Tách chủ thể sạch:** viền tóc không quầng trắng; voan mỏng nhìn xuyên được nền (vùng do người dùng chọn 1 click).
2. **Đặt vị trí đúng phối cảnh:** khớp đường chân trời giữa ảnh mẫu và ảnh nền; người dùng kéo chỉnh được.
3. **Hoà sáng nhưng giữ nét gốc:** oracle (LBM local hoặc Gemini) chỉ cho tỉ lệ ánh sáng; bóng đổ + phản chiếu sàn.
4. **Khớp nền:** upscale nền khi nhỏ; khớp hạt/độ nét chủ thể với nền.
5. **Hậu kỳ tức thì & Photoshop:** thanh trượt preview `≤ 100 ms`; `.psd` 3 layer, Layer 3 = chủ thể gốc kèm mask đen.

**Lưu trữ:** model tại `/Users/phuthanh/LLMLocalAI` (hiện trống, tải lại có duyệt). **Phần mềm ngoài:** Adobe Photoshop 2027 (chỉ mở file). Google Gemini API: chỉ oracle hoà sáng.

## 3. Đối tượng sử dụng

Nhiếp ảnh gia/retoucher cá nhân (dùng cá nhân, không thương mại — O1 đã trả lời 2026-11-23) chụp cổ phục, voan, sen, đạo cụ trên phông trắng.

## 4. User Journeys

1. **Ghép 1 chạm:** kéo thả Nền + Mẫu → `GHÉP ẢNH (⌘R)` → xem kết quả, giữ `Space` so Trước/Sau → `Lưu ảnh (⌘S)`.
2. **Tinh chỉnh:** kéo thanh trượt (preview tức thì, không chạy lại AI). Bật `[Chỉnh vị trí]`, kéo khung → `Cập nhật ánh sáng (⌘R)` chỉ chạy lại P4.
3. **Voan (M3):** bấm `[Chọn vùng voan]`, click lên váy → kéo "Độ trong voan".
4. **Gemini (M3, tuỳ chọn):** bật công tắc `Hoà sáng: Gemini` → hộp xác nhận chi phí ước tính + tổng hôm nay → gọi.
5. **Cứu nét:** `Đưa vào Photoshop (⌘P)` → xác nhận 0 worker AI → mở `.psd`; tô cọ trắng lên mask Layer 3.

## 5. Functional Requirements

| Mã | Yêu cầu | Milestone |
| :--- | :--- | :--- |
| FR-01 | Đọc JPG/PNG/TIFF 8/16-bit, EXIF Orientation 1 lần, ICC → Linear sRGB `float32`; khung xuất cạnh dài 4000 px theo tỉ lệ nền. | M1 |
| FR-02 | Tách chủ thể: BiRefNet_HR-matting 1024² → trimap → ViTMatte trên dải viền → trường trắng `W` (đa thức IRLS) → `F` khử trắng; loại bóng xám studio. | M1 |
| FR-03 | Đặt vị trí: chân trời nền (MoGe-2, fallback dòng giữa) + khớp chân trời + scale theo khung; kéo tay giữ phối cảnh. | M1 |
| FR-04 | Bóng tiếp xúc AO dưới điểm chạm sàn. | M1 |
| FR-05 | Upscale nền RealPLKSR khi cạnh dài < 4000; khớp hạt + làm mềm viền theo độ nét nền. | M1 |
| FR-06 | Xuất `.jpg/.png/.tif` sRGB nhúng ICC; `.psd` 3 layer (writer tự viết) và mở Photoshop khi 0 worker sống. | M1 |
| FR-07 | Hoà sáng: oracle LBM (UNet fp16, VAE fp32) → căn ECC → tỉ lệ sáng R áp lên chủ thể gốc + vùng bóng nền; light wrap. | M2 |
| FR-08 | Thanh trượt `λ_light`, `λ_shadow`, `λ_sharp` preview cỡ khung nhìn `≤ 100 ms`; full-res khi xuất. | M2 |
| FR-09 | Oracle Gemini tuỳ chọn + `CostLedger`, trần ngày, xác nhận trước mỗi lần gọi, xử lý 429. | M3 |
| FR-10 | Voan: 1 click → SAM 2.1 → mô hình truyền sáng, thanh `λ_voan`. | M3 |
| FR-11 | Phản chiếu sàn nước, thanh `λ_refl` (mặc định 0). | M3 |
| FR-12 | MemoryGovernor: 1 worker, đo `phys_footprint`, chặn khi áp lực RAM `≥ WARN`; worker AI offline; model `.safetensors` (SHA-256 khi cài). | M0 |

## 6. Non-Functional Requirements

| Mã | Nhóm | Yêu cầu |
| :--- | :--- | :--- |
| NFR-01 | Hiệu năng | **Mục tiêu, chốt sau M0:** toàn trình local `≤ 120 s`; preview `≤ 100 ms`; lưu full-res `≤ 10 s`. |
| NFR-02 | RAM | 1 worker; đỉnh `≤ 9.5 GB`/worker (đo `ri_phys_footprint`); 0 mồ côi. |
| NFR-03 | Hình học | Layer 2/Layer 3 cùng warp, bit-exact. |
| NFR-04 | Mạng | Chế độ Local chạy khi ngắt mạng; mạng chỉ qua `cloud/gemini_oracle.py` sau xác nhận. |
| NFR-05 | Toàn vẹn | Ảnh nguồn & kho model chỉ đọc; `temp_session/` tự xoá; API key không vào repo/log. |
| NFR-06 | Màu | Tính Linear sRGB `float32`, xuất sRGB nhúng ICC. |
| NFR-07 | Bảo trì | Python 3.12 type hints, `ruff` sạch, tách `core/ workers/ orchestrator/ cloud/ exporters/ ui/`. |
| NFR-08 | Phục hồi | Ghi file atomic; mọi lỗi worker thu hồi PID, báo 1 dòng tiếng Việt. |

## 7. MVP & mở rộng

- **MVP = M1 + M2** (ghép local hoàn chỉnh có hoà sáng). **M3** = Gemini, voan, phản chiếu, kiểm thử GUI thật.
- **Sau MVP:** hàng đợi 3–10 cặp ảnh; RAW; hướng sáng thủ công.

## 8. Use Cases

- **UC-01 Nền sen + váy voan hồng + đôn gỗ:** đặt mẫu giữa hai khóm sen đúng phối cảnh (chân gần đáy khung như ảnh ghép tay), bóng tiếp xúc dưới chân đôn, phản chiếu trên sàn nước (M3), voan nhìn xuyên thấy sàn (M3), giữ nét đường thêu.
- **UC-02 Cứu nét:** hoa tai/mép voan bị mềm → `⌘P` → tô cọ mask Layer 3.
- **UC-03 Photoshop đang mở tài liệu lớn:** áp lực RAM `≥ WARN` → chặn trước khi nạp model, báo 1 dòng đóng bớt tài liệu.
- **UC-04 Nền không thấy sàn:** chân trời = dòng giữa + cảnh báo; người dùng kéo khung.
- **UC-05 Nền nhỏ/chất lượng thấp:** upscale RealPLKSR + làm mềm viền chủ thể cho khớp.

## 9. Acceptance Criteria

Xem bảng `AC-01` → `AC-09` tại `PROJECT_SPECIFICATION.md` mục 7 (nguồn duy nhất, không chép lại để tránh lệch). Nghiệm thu trên ảnh thật `/Users/phuthanh/HINHANH/26.10 Stu Win`.

## 10. Out-of-scope

- Xoá người/vật thể khỏi nền.
- Batch, catalog, chỉnh màu kiểu Lightroom.
- Re-pose, đổi trang phục, xoay đầu.
- Dùng pixel do AI sinh cho chủ thể ở mặc định (chỉ khi người dùng hạ `λ_sharp`).
- FLUX Kontext / Qwen-Image-Edit cục bộ (vượt 16 GB).
- RAW; DaVinci Resolve.
- Gọi Gemini cho bất kỳ bước nào ngoài oracle hoà sáng.
