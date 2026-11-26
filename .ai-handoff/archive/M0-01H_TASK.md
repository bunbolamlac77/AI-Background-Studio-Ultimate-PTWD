# TASK — M0-01H Mask đạo cụ lai bản hoàn thiện (sửa 4 lỗi còn lại của G + kiểm chéo 3 ảnh mới)

> **Trạng thái: ĐÃ DUYỆT — GIAO CHO `agy` (2026-11-26).** Người dùng duyệt trong chat ngày 2026-11-26 ("Làm m0-0h cho tôi, làm thật kĩ để có thể qua M0-02"). **Không tải model, không cài gói.** Coding Agent làm đúng task này, ghi `.ai-handoff/RESULT.md`, rồi dừng.

**Task ID:** M0-01H (sau M0-01G). **Model:** `Gemini 4 Neon (High)`.
**Bản trước đã lưu (không sửa):** `.ai-handoff/archive/M0-01*_TASK.md`, `.ai-handoff/archive/M0-01*_RESULT.md`.
**Đây là task mask đạo cụ cuối của M0.** PASS → chốt kiến trúc mask đạo cụ cho `M1-02` và sang `M0-02`. Vì vậy ưu tiên **đúng và tổng quát**, không ép số trên 6 ảnh.

## Vì sao có task này (Claude kiểm M0-01G, chạy lại `09648`/`09716`: mask trùng bit)
G tốt hơn F rõ, nhưng còn 4 lỗi, mỗi lỗi đã tìm ra nguyên nhân trong mã:

| # | Lỗi thấy trên ảnh | Nguyên nhân (mã G) |
|---|---|---|
| L1 | `09648`: nét chạm khung bàn sát đáy ảnh bị khoét; `detail_loss` 2.26%; ô chạm bàn trong suốt tụt `98.8% → 87%` | `compute_floor_contact_band_mask` áp dải 45 px cả khi vật **bị khung ảnh cắt** (`sy1 ≥ wh-4`), không phải chạm sàn. Lỗi do task G viết "chạm đáy ảnh/sàn". |
| L2 | `09716`: mảng trắng/xám `~34×20 px` dưới thanh ngang đợt đôn; `09579`: viền đợt gỗ nở | Đối tượng mảnh không có mặt nạ nào trong `[0.5, 1.5]×` → fallback lấy mặt nạ nở `4.27×`/`4.90×`. |
| L3 | `09579`: dải trắng `~122×9 px` trên đợt gỗ tầng dưới | `P` đòi `tex < 4.5`, nhưng cửa sổ `7×7` của `tex` trùm sang gỗ tối nên `tex` vọt `13–45` → phông trắng sát gỗ không bị loại. |
| L4 | `09648`: giữa cụm sen còn lỗ tối và vệt trắng (E đẹp hơn); chóp cánh sen nhạt khuyết `~38×45 px` | `D` chỉ nhận pixel E có `tex ≥ 9` hoặc `sat_wb ≥ 0.12` → cánh sen mịn, nhạt mà SAM bỏ sót không được bù. |

## Đọc trước
- `.ai-handoff/archive/M0-01G_RESULT.md`, `.ai-handoff/archive/M0-01G_TASK.md`.
- `tools/poc_sam_props.py`: hằng `HYBRID_*` (~78–97), `split_prop_solid_and_thin_parts` (~277), `build_hybrid_sam_prompts` (~345), `compute_floor_contact_band_mask` (~430), `compose_hybrid_prop_binary_work` (~452), `select_sam_candidate_mask` (~590), `compute_e_f_g_prop_metrics` (~941), `build_e_f_g_crops_sheet` (~1084).
- `tools/poc_common.py`: `compute_m0_01e_work_maps` (`is_bg`, `is_shadow`, `flat_floor`, `tex`, `luma_ratio`, `sat_wb`).

## Yêu cầu kỹ thuật (px ở độ phân giải làm việc cạnh dài 1024)
1. **Cờ mới** `--prop-mask-source hybrid_h`. `heuristic` bit-exact M0-01E, `sam` bit-exact M0-01F, `hybrid` bit-exact M0-01G (giữ để so). Mọi hằng mới có tên `HYBRID_H_*`.

2. **Sửa L1 — dải chân chỉ cho vật chạm sàn.** Một đối tượng đặc được coi là **chạm sàn** khi cả hai:
   - `sy1 < wh − 4` (đáy bbox không chạm mép dưới ảnh); và
   - trong dải ngay dưới đáy vật `[sy1+1, sy1+10]` × `[sx0, sx1]`, tỉ lệ pixel `is_bg | is_shadow | flat_floor` (ngoài `α_person > 0.5`) ≥ `0.30`.
   - Chỉ đối tượng chạm sàn mới có dải 45 px. Vật bị khung cắt → không dải. Ghi `floor_contact: true/false` + tỉ lệ đo được của từng đối tượng vào `metrics.json`. Bỏ điều kiện `global_prop_y_max` cũ.

3. **Sửa L2 — không fallback cho phần mảnh.** Đối tượng **mảnh** không có mặt nạ nào trong `[0.5, 1.5]×` → **không** dùng mặt nạ SAM của nó (chi tiết mảnh để `D` lo); ghi `dropped_thin_fallback`. Đối tượng **đặc** giữ fallback như G nhưng **cắt mặt nạ trong bbox nới `HYBRID_H_SOLID_FALLBACK_PAD = 8 px`** và ghi cảnh báo.

4. **Sửa L4 — mở rộng `D` cho cánh hoa mịn.** `D_h` = pixel đạo cụ E (`α_prop_E > 0.5`, ngoài người) thoả:
   - (a) `(tex ≥ 9) | (sat_wb ≥ 0.12) | ~is_shadow` (tức: bỏ điều kiện vân/màu với pixel không phải bóng — E đã loại `is_bg`/sàn phẳng);
   - (b) gần `S` như G (`dilate(S, 12)` hoặc thành phần liên thông chạm `S`);
   - (c) không trong dải chân của đối tượng **chạm sàn** (mục 2).

5. **Sửa L3 — bỏ phông thông ra ngoài (thay cho chỉnh `tex`).**
   - `G0 = (S ∪ D_h) & ~P` (giữ `P` của G).
   - `BG = is_bg | P`. Hạt giống ngoài = `BG & ~dilate(G0, 3×3)`.
   - Thành phần liên thông 8 của `BG` có chứa hạt giống ngoài = **phông thông ra ngoài**; bỏ phần giao của nó với `G0`.
   - **Chốt an toàn:** nếu phần bị bỏ trong 1 thành phần > `HYBRID_H_OUTSIDE_BG_MAX_RATIO = 0.15` diện tích đối tượng SAM nó chạm → không bỏ, ghi cảnh báo (tránh ăn mất mảng gỗ bóng sáng).
   - Ghi số px bỏ mỗi ảnh. Bước này không xoá đốm sáng phản chiếu nằm kín trong gỗ (không thông ra ngoài).

6. **Lấp lỗ nhỏ trong hoa.** Sau bước 5, lỗ kín (nền 4-liên thông không chạm biên) trong `G` được lấp khi **đủ cả**: diện tích < `HYBRID_H_HOLE_MAX_PX = 400`; tỉ lệ `is_bg` trong lỗ ≤ `0.10`; không giao `P`; không nằm trong bbox của đối tượng đặc **chạm sàn** (giữ khe chạm, khoang đôn). Sau đó open-close `3×3` + bỏ hạt < 16 px như G; phóng + `guided_filter_gray_guide` như G.

7. **Không chỉnh hằng theo 3 ảnh kiểm chéo.** Mọi hằng chốt trên 6 ảnh chuẩn; nếu chỉnh → ghi lý do + trước/sau. Sau khi chốt mới chạy 3 ảnh kiểm chéo (mục Dữ liệu), không sửa gì theo kết quả của chúng.

8. Phần sau mask (cạnh cắt, vị trí, `z`/`r`, bokeh, LBM `B_t64` 1 bước seed 42, quotient, bóng tiếp xúc, light wrap, nạp LBM streaming) **giữ nguyên**.

9. **Số đo** (ở 1024, cột `E | F | G | H`, mỗi ảnh có đạo cụ):
   - diện tích đạo cụ (%);
   - `detail_loss_tex` = % pixel E có `tex ≥ 9` không có trong mask, **trừ** dải chân của đối tượng chạm sàn;
   - `detail_loss_all` = % pixel E không phải `is_shadow` không có trong mask, cùng loại trừ (đo cánh hoa nhạt);
   - `floor_leak_band` = px `is_bg | is_shadow | flat_floor` trong dải chân, **chỉ đối tượng chạm sàn**;
   - `bg_outside_in_prop` = px phông thông ra ngoài (định nghĩa mục 5, không chốt an toàn) còn trong mask;
   - số mảnh rời (tổng / ≥ 16 px);
   - khe chân đôn (`09579`, `09716`), ô chạm bàn (`09648`) trong suốt — cùng cách đo G (vùng khoang trực tiếp + lỗ kín).

10. Type hints; thông báo tiếng Việt; không đọc ảnh > 8-bit bằng Pillow; không lệnh quét đĩa; không `shell=True`; worker offline + socket blocker + đo `ri_phys_footprint` + 0 PID sót.
11. **Phạm vi:** làm đúng danh sách này. Việc người dùng giao thêm trực tiếp → ghi ở mục 2 và 8 RESULT ("người dùng yêu cầu thêm"). Ý tưởng tự đề xuất → chỉ ghi mục 8.

## Dữ liệu
- **6 ảnh chuẩn** như G × `Nền/12.jpg`; `alpha_raw.png` có sẵn (`tools/m0_01b_out/`, `tools/m0_01c_out/`).
- **3 ảnh kiểm chéo (mới, chưa dùng để chỉnh):** chọn trong `/Users/phuthanh/HINHANH/26.10 Stu Win/` (gồm cả thư mục `Người đứng/`), ngoài 6 ảnh chuẩn, theo thứ tự: 1 ảnh toàn thân có đôn/bàn chạm sàn; 1 ảnh có bình + hoa cắm; 1 ảnh có đạo cụ bị khung cắt ở mép dưới. Xem ảnh thu nhỏ để chọn; **ghi tên 3 ảnh và lý do chọn vào RESULT trước khi chạy H trên chúng**. Không có ảnh đủ loại → chọn gần nhất và ghi rõ.
- Mask người cho 3 ảnh mới: chạy `tools/poc_birefnet_mask.py` **không sửa mã** (`--samples <3 ảnh> --dtypes fp32 --out-dir tools/m0_01h_out/birefnet`), đúng cách các bản trước đã làm. Model BiRefNet đã có, offline.

## Đầu ra `tools/m0_01h_out/` (gitignore)
- `<ảnh>_x_12/` như G (chạy `--prop-mask-source hybrid_h`), thêm `alpha_prop_hybrid_h.png`, `prompts.jpg` (đặc chạm sàn = khung cam, đặc khác = vàng, mảnh = xanh lam, mảnh bị bỏ fallback = xanh lam đứt nét), `compare.jpg` (4 ô: overlay H | `quotient_bokeh_2k` E | G | H).
- `crops.jpg`: cắt phóng `E | F | G | H`, 7 vùng — 4 vùng của G + mảng dưới thanh ngang đợt đôn `09716`, khung chạm đáy bàn `09648`, khe chạm lọng dưới mặt đôn `09579`.
- `holdout_crops.jpg`: 3 ảnh kiểm chéo, mỗi ảnh 2 vùng đạo cụ khó nhất, cột `E | H`.
- `summary.json`, `contact.jpg` (9 ảnh `quotient_bokeh_2k` H: 6 chuẩn + 3 kiểm chéo, nhãn rõ).

## File được phép tạo/sửa
- `tools/poc_sam_props.py`, `tools/poc_common.py`, `tools/poc_lbm_relight.py` (các chế độ cũ chạy y như cũ)
- `tests/unit/test_m0_01h_hybrid_final.py` (mới); test cũ chỉ sửa nếu đổi chữ ký hàm, phải vẫn xanh
- `.gitignore` (thêm `tools/m0_01h_out/`), `tools/m0_01h_out/`, `.ai-handoff/RESULT.md` (ghi đè)

## File không được sửa
Mọi `*.md` tài liệu, `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`, `.ai-handoff/archive/`; `pyproject.toml`, `uv.lock`; ảnh nguồn; `tools/m0_01*_out/` cũ (chỉ đọc); `tools/poc_birefnet_mask.py` (chỉ chạy); toàn bộ `/Users/phuthanh/LLMLocalAI/` (chỉ đọc). Không tạo `src/`. Không tải gì từ mạng.

## Tests phải chạy
- `.venv/bin/ruff check tools tests`
- `.venv/bin/python -m unittest discover -s tests -v`
- Unit test tối thiểu (mặt nạ giả lập, không cần model):
  - chạm sàn: vật đứng trên sàn → có dải; vật cắt ở mép dưới ảnh → không dải; vật lơ lửng trên phông (dưới đáy không có sàn/phông ≥ 30%) → không dải;
  - mảnh không có mặt nạ trong khoảng → bị bỏ, `dropped_thin_fallback` ghi; đặc fallback → mặt nạ bị cắt trong bbox nới 8 px;
  - `D_h`: pixel E mịn không phải bóng, sát `S` → được thêm; pixel `is_shadow` mịn → không thêm; pixel trong dải chân chạm sàn → không thêm;
  - phông thông ra ngoài: dải trắng nối với phông ngoài bị bỏ dù `tex` cao ở biên; đốm sáng kín trong vật giữ nguyên; chốt an toàn 15% hoạt động;
  - lấp lỗ: lỗ 100 px không có `is_bg` trong hoa → lấp; lỗ có `is_bg` > 10% → giữ; lỗ trong bbox vật chạm sàn → giữ;
  - `heuristic`/`sam`/`hybrid` bit-exact E/F/G (mock SAM);
  - quét mã: không `shell=True`, không quét đĩa;
  - test M0-01…M0-01G cũ vẫn xanh.
- Chạy thật 6 + 3 ảnh (Photoshop đã đóng); lệnh dài > 2 phút chạy nền, không để tiến trình mồ côi.

## Điều kiện PASS (Claude kiểm lại)
- `ruff` sạch; unittest xanh; Claude chạy lại được ≥ 1 ảnh, mask trùng bit hoặc số cùng bậc.
- Đỉnh `ri_phys_footprint`: SAM, BiRefNet, LBM đều ≤ 9.5 GB (số thật); offline.
- **6 ảnh chuẩn:**
  - `detail_loss_tex` H ≤ 0.5% và `detail_loss_all` H ≤ 2% ở cả 3 ảnh có đạo cụ;
  - `floor_leak_band` H ≤ F ở `09579`, `09716` (`09648` phải `floor_contact = false`);
  - `bg_outside_in_prop` H ≤ 20 px mỗi ảnh; dải trắng `~122×9 px` (`09579`) và mảng `~34×20 px` (`09716`) không còn trên `crops.jpg`;
  - khe đôn/ô bàn trong suốt H ≥ F − 1 điểm % ở cả 3 ảnh;
  - đợt gỗ tầng dưới đôn liền khối; cụm sen giữa bình `09648` liền, không lỗ tối/vệt trắng (nhìn `crops.jpg`);
  - `09716` vẫn `p3_horizon`; `09667`, `09671`, `09669` y như M0-01E (`max_diff = 0`).
- **3 ảnh kiểm chéo:** không có mảnh sàn/phông lớn (> `30×30 px` trên khung 2K) trong ảnh ghép H; không mất nguyên một bông hoa/cành; báo thật mọi lỗi kèm `holdout_crops.jpg`. Lỗi ở ảnh kiểm chéo **không được sửa trong task này** — chỉ báo.
- Mọi việc thêm ngoài danh sách ghi rõ nguồn; 0 PID sót; `git status` chỉ có file trong danh sách; `LLMLocalAI/` không đổi.
- Người dùng chấm `crops.jpg`, `holdout_crops.jpg`, `contact.jpg` là bước quyết định cuối.

## Báo cáo bắt buộc (`.ai-handoff/RESULT.md`)
1. Task ID, trạng thái, lệnh chạy lại (6 chuẩn + 3 kiểm chéo + BiRefNet).
2. File đã tạo/sửa; việc thêm do người dùng yêu cầu (nếu có).
3. Bảng worker SAM: ảnh → đặc (chạm sàn / không) / mảnh / mảnh bị bỏ, nạp/suy luận (s), đỉnh (GB), IoU từng đối tượng, cảnh báo. Bảng BiRefNet 3 ảnh mới.
4. Bảng `E | F | G | H` (6 ảnh chuẩn) và bảng `E | H` (3 ảnh kiểm chéo): mọi số đo ở mục 9; px bị bỏ ở bước 5, số lỗ được lấp ở bước 6; hằng đã chỉnh (nếu có) + lý do.
5. Bảng vị trí + `z`/`r` và bảng LBM (9 ảnh).
6. Đường dẫn `compare.jpg`, `prompts.jpg`, `crops.jpg`, `holdout_crops.jpg`, `contact.jpg`; tên 3 ảnh kiểm chéo + lý do chọn; **liệt kê từng chi tiết thừa/hụt còn thấy ở H** (ảnh, vị trí khung 2K, kích thước ước lượng).
7. ruff/unittest; 0 PID sót; `git status`.
8. Vấn đề cần Claude/người dùng quyết (gồm ý tưởng ngoài phạm vi).

Dừng sau khi ghi RESULT.md. Không commit, không sửa tài liệu, không nhận task kế.
