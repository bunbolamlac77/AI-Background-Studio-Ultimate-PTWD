# TASK — M0-01D Sửa mask toàn thân (bóng sàn, thanh cuộn phông) + nhận cỡ cảnh bằng khuôn mặt

> **Trạng thái: ĐÃ DUYỆT — GIAO CHO `agy` (2026-11-26).** Người dùng duyệt trong chat ngày 2026-11-26. Không tải model, không cài gói. Coding Agent làm đúng task này, ghi `.ai-handoff/RESULT.md`, rồi dừng.

**Task ID:** M0-01D (sau M0-01C). **Model:** `Gemini 4 Neon (High)`.
**Bản trước đã lưu (không sửa):** `.ai-handoff/archive/M0-01*_TASK.md`, `.ai-handoff/archive/M0-01*_RESULT.md`.

## Vì sao có task này (Claude Tech Lead kiểm M0-01C)
M0-01C PASS kỹ thuật; cận mặt/bán thân đạt hiệu ứng xoá phông. Còn 3 lỗi, chủ yếu ở ảnh toàn thân:
1. **Bóng sàn bị giữ** (`PWD09579`, `PWD09716`): bóng trên phông/sàn tối hơn `0.55·W` → bị coi là đạo cụ, chạm chân người → giữ → mảng trắng xám dưới chân trong ảnh ghép.
2. **Thanh cuộn phông đen + dải tường phải** (`PWD09716`) bị giữ vì nối với tà voan → `α_final` chạm 4 cạnh → nhánh `cut_anchor_tb_lr` → người phóng kín khung, hở đỉnh `0%`.
3. **`PWD09648` (ba phần tư) nhận nhầm `closeup`** (`head_ratio = 0.2687`) vì hoa cài tóc làm rộng lát cắt đầu.

## Mục tiêu
1. Bỏ bóng sàn khỏi mask nhưng **giữ lại thành bản đồ bóng riêng** (dùng cho bóng/AO sau này).
2. Bỏ thành phần đạo cụ chạm mép trên ảnh mẫu → `PWD09716` quay về nhánh `p3_horizon`.
3. Nhận cỡ cảnh bằng chiều cao khuôn mặt → `6/6` đúng không cần ép tay.
4. Không làm xấu 4 ảnh đã ổn (`09648` mask, `09667`, `09671`, `09669`).

## Đọc trước
- `.ai-handoff/archive/M0-01C_RESULT.md` (mục 4, 5, 9), `.ai-handoff/archive/M0-01C_TASK.md` (yêu cầu kỹ thuật #2, #4, #5).
- `tools/poc_common.py`: `estimate_person_and_props_mask` (~dòng 370), `classify_framing` (~540), `prepare_bokeh_background` (~623). **Sửa tại chỗ**, không viết lại.
- `PROJECT_SPECIFICATION.md` mục 2 (INV-08), 4 (P2, P3, P5).

## Dữ liệu
6 ảnh như M0-01C: `PWD09579`, `Người đứng/PWD09716`, `PWD09648`, `PWD09667`, `PWD09671`, `PWD09669` × nền `Nền/12.jpg`. Dùng lại mask BiRefNet có sẵn (`tools/m0_01b_out/*/alpha_raw.png`, `tools/m0_01c_out/*/` cho 2 ảnh mới) — **không chạy lại BiRefNet**.

## Yêu cầu kỹ thuật
1. **Worker, bộ nhớ, offline, Photoshop, 0 PID sót:** như M0-01C.
2. **Lớp bóng** (trong `estimate_person_and_props_mask`, sau khi chuẩn hoá `wb = I / W`):
   - Pixel là **bóng** nếu `sat_wb < 0.08` **và** `0.20 ≤ luma/luma(W) < 0.55`. Pixel `luma/W ≥ 0.55` & `sat_wb < 0.08` vẫn là phông như cũ.
   - Bóng **không** vào `cand_prop` và không vào `α_final`.
   - Xuất `shadow_map = clip(1 − (luma/luma(W)), 0, 1)` trên vùng bóng (0 ngoài vùng bóng), feather σ=1.5, lưu `shadow_map.png`. Chưa dùng để ghép trong task này.
   - Rủi ro phải báo: đạo cụ trung tính xám (bình men xám, đá) có thể rơi vào lớp bóng; vật đen (`luma/W < 0.20`) vẫn là đạo cụ.
3. **Chặn đạo cụ chạm mép trên:** thành phần `cand_prop` chạm dải 3 px mép trên ảnh mẫu → bỏ, **trừ khi** `α_person > 0.5` cũng chạm mép trên. Ghi số thành phần bị bỏ theo quy tắc này.
   - Nếu dải tường phải của `PWD09716` vẫn còn sau quy tắc này: thêm quy tắc thành phần chạm mép trái/phải **và** có chiều cao ≥ 60% ảnh mẫu → bỏ (cột/mép phông), ghi rõ đã bật. Không thêm quy tắc nào khác.
4. **Cỡ cảnh theo khuôn mặt** (sửa `classify_framing`):
   - `cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")`, chạy trên ảnh mẫu thu cạnh dài 1024, xám, `equalizeHist`; `scaleFactor=1.1`, `minNeighbors=5`, `minSize` = 3% chiều cao. Chỉ xét mặt có tâm nằm trong `α_person > 0.5`; lấy mặt lớn nhất. Có thể thêm `haarcascade_profileface.xml` nếu frontal không thấy (mặt nghiêng).
   - `face_ratio = h_mặt / H_ảnh_mẫu`. Ngưỡng khởi điểm: `< 0.07` → `full`; `< 0.10` → `three_quarter`; `< 0.15` → `half`; còn lại → `closeup`. Ghi `face_ratio` 6 ảnh; nếu ngưỡng không tách đúng 6/6 thì **đề xuất ngưỡng mới từ số đo** (giữ khoảng cách đều giữa các nhóm) và báo, không ép bằng override.
   - Không thấy mặt → quay về `head_ratio` cũ, ghi `framing_source = "head_ratio"`. `--framing` / `--framing-overrides` giữ nguyên.
   - Ảnh không có cạnh dưới bị cắt vẫn luôn là `full` (giữ quy tắc M0-01C).
5. **Phần còn lại giữ nguyên M0-01C:** bảng `z`/`r`, phóng + nhân đĩa trong Linear sRGB, LBM `B_t64` 1 bước seed như cũ, chạy `plain` + `bokeh`.
6. Type hints; thông báo tiếng Việt; không đọc ảnh > 8-bit bằng Pillow; không lệnh quét đĩa.

## Đầu ra `tools/m0_01d_out/<ảnh>_x_12/` (gitignore)
Như M0-01C, thêm `shadow_map.png` và `overlay_final.jpg` tô 3 màu (đỏ = người, xanh lá = đạo cụ, xanh dương = bóng); `face.jpg` (ảnh mẫu thu nhỏ + khung mặt đã nhận). Thêm `tools/m0_01d_out/summary.json`, `tools/m0_01d_out/contact.jpg` (6 ảnh `quotient_bokeh_2k`, nhãn tên + cỡ cảnh + `face_ratio`).

## File được phép tạo/sửa
- `tools/poc_common.py`, `tools/poc_lbm_relight.py` (chế độ M0-01/01B/01C vẫn chạy được)
- `tests/unit/test_m0_01d_shadow_framing.py` (mới); test cũ chỉ sửa nếu đổi chữ ký hàm, phải vẫn xanh
- `.gitignore` (thêm `tools/m0_01d_out/`), `tools/m0_01d_out/`, `.ai-handoff/RESULT.md` (ghi đè)

## File không được sửa
Mọi `*.md` tài liệu, `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`, `.ai-handoff/archive/`; `pyproject.toml`, `uv.lock`; ảnh nguồn; `tools/m0_01_out/`, `tools/m0_01b_out/`, `tools/m0_01c_out/` (chỉ đọc); toàn bộ `/Users/phuthanh/LLMLocalAI` (chỉ đọc); `tools/poc_birefnet_mask.py` (không cần sửa). Không tạo `src/`.

## Tests phải chạy
- `.venv/bin/ruff check tools tests`
- `.venv/bin/python -m unittest discover -s tests -v`
- Unit test tối thiểu (ảnh tổng hợp):
  - vùng xám trung tính `luma/W = 0.4` cạnh chân "người" → vào lớp bóng, không vào `α_final`; vùng `luma/W = 0.1` (vật đen) → vẫn là đạo cụ;
  - `shadow_map` = 0 ngoài vùng bóng, trong [0,1];
  - khối tối chạm mép trên, người không chạm mép trên → bị bỏ; người chạm mép trên → khối giữ (nếu thoả điều kiện cũ);
  - `classify_framing` với `face_ratio` giả lập ở 4 mức → đúng 4 nhóm; không có mặt → dùng `head_ratio`; không cắt đáy → `full` dù mặt to;
  - test M0-01C cũ vẫn xanh;
  - quét mã: không `shell=True`, không quét đĩa.
- Chạy thật 6 ảnh (Photoshop đã đóng); lệnh dài > 2 phút chạy nền, không để tiến trình mồ côi.

## Điều kiện PASS (Claude kiểm lại)
- `ruff` sạch; unittest xanh; Claude chạy lại được ≥ 1 ảnh, số cùng bậc.
- `PWD09716` không còn thanh cuộn phông trong `α_final` và về nhánh `p3_horizon`; `PWD09579`, `PWD09716` không còn mảng bóng sàn trong ảnh ghép (hoặc báo thật phần còn sót).
- Bảng cỡ cảnh 6 ảnh có `face_ratio` + nguồn; `PWD09648` → `three_quarter` hoặc báo thật lý do + ngưỡng đề xuất.
- Diện tích đạo cụ giữ của `09648` lệch ≤ 1 điểm % so với M0-01C (không làm xấu ảnh đã ổn).
- 0 PID sót; `git status` chỉ có file trong danh sách; `/Users/phuthanh/LLMLocalAI` không đổi.

## Báo cáo bắt buộc (`.ai-handoff/RESULT.md`)
1. Task ID, trạng thái. 2. File đã tạo/sửa.
3. Bảng mask: ảnh → đạo cụ giữ/bỏ (%), % bóng, số thành phần bỏ do mép trên (và mép bên nếu bật), so với M0-01C; mô tả từ overlay 3 màu.
4. Bảng cỡ cảnh + vị trí: ảnh → `face_ratio`, `head_ratio`, nguồn, cỡ cảnh, `z`, `r`, nhánh vị trí, `s`, hở đỉnh (%).
5. Bảng LBM: ảnh × {plain, bokeh} → suy luận (s), đỉnh (GB), NaN/đen, ECC (px).
6. Đường dẫn `sheet.jpg` 6 ảnh + `contact.jpg` + nhận xét ngắn khách quan.
7. ruff/unittest; 0 PID sót; `git status`.
8. Vấn đề cần Claude/người dùng quyết.

Dừng sau khi ghi RESULT.md. Không commit, không sửa tài liệu, không nhận task kế.
