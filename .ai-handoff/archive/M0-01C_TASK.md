# TASK — M0-01C PoC giữ đạo cụ + phóng & làm mờ nền theo cỡ cảnh (xoá phông)

> **Trạng thái: ĐÃ DUYỆT — GIAO CHO `agy` (2026-11-26).** Người dùng duyệt phương án trong chat ngày 2026-11-26. Không tải model mới, không cài gói mới. Coding Agent làm đúng task này, ghi `.ai-handoff/RESULT.md`, rồi dừng.

**Task ID:** M0-01C (sau M0-01B). **Model:** `Gemini 4 Neon (High)`.
**Bản trước đã lưu (không sửa):** `.ai-handoff/archive/M0-01_*.md`, `.ai-handoff/archive/M0-01B_*.md`.

## Vì sao có task này (người dùng chấm M0-01B + Claude Tech Lead)
M0-01B đạt kỹ thuật (BiRefNet fp32 ~8–9 s, 7.6 GB; neo cạnh cắt đúng) nhưng người dùng **chưa ưng**:
1. **Mất bình hoa.** `BiRefNet_HR-matting` là model matting *người* → tự bỏ bình đen, bàn gỗ, đôn. Ở `PWD09648` còn 2 bông sen trơ trọi lơ lửng cạnh vai. Người dùng muốn **giữ đạo cụ** (bình, hoa, bàn, đôn), chỉ bỏ phông trắng studio.
2. **"Xoá phông" = làm mờ nền kiểu chụp khẩu lớn (bokeh)**, không phải tách nền. Ảnh cận mặt đang dùng nguyên cảnh nền như ảnh toàn thân (lá sen nét, cùng cỡ) → nhìn như dán. Cần **phóng (crop vào) + làm mờ nền** theo cỡ cảnh.
3. Thêm 2 ảnh: 1 ảnh người đứng toàn thân, 1 ảnh cận cảnh.

## Mục tiêu (ảnh thật + số đo thật, người dùng chấm)
1. Mask "người + đạo cụ" giữ được bình/bàn/đôn/hoa, bỏ sạch phông trắng (kể cả mảng trắng bị bao kín) trên 6 ảnh không?
2. Phân loại cỡ cảnh + mức phóng/mờ nền khởi điểm có cho cảm giác xoá phông tự nhiên không? → người dùng chấm và chỉnh số.
3. LBM `B_t64` hoà sáng trên nền đã mờ có ổn không (NaN/đen, ECC)?

## Đọc trước
- `.ai-handoff/archive/M0-01B_RESULT.md` (số đo, quy tắc neo cạnh cắt, lọc liên thông).
- `PROJECT_SPECIFICATION.md` mục 2 (INV-08: trộn/làm mờ trong Linear sRGB), 4 (P2, P3, P5 "khớp nét" dòng ~125). `RULES.md` mục 1, 2. `GEMINI.md` mục 3, 8, 10.
- Mã hiện có: `tools/poc_common.py` (`estimate_white_bg_mask`, `detect_cut_edges`, `filter_props_connected_to_head`, `compute_poc_placement`, `warp_subject_to_canvas`), `tools/poc_birefnet_mask.py`, `tools/poc_lbm_relight.py`. **Dùng lại**, không viết lại.

## Dữ liệu (chỉ đọc) — `/Users/phuthanh/HINHANH/26.10 Stu Win/`
| Dạng | File | Ghi chú |
| :--- | :--- | :--- |
| Nguyên người (ngồi) | `PWD09579.jpg` | Bình sen + quạt + đôn gỗ |
| Nguyên người (đứng) — **mới** | `Người đứng/PWD09716.jpg` | Bình sen trên đôn cao bên trái |
| Ba phần tư | `PWD09648.jpg` | Bình đen + bàn gỗ bên phải |
| Bán thân | `PWD09667.jpg` | Cầm hoa sen |
| Cận mặt | `PWD09671.jpg` | Chạm đáy + trái |
| Cận mặt — **mới** | `PWD09669.jpg` | |

Nền: `/Users/phuthanh/HINHANH/26.10 Stu Win/Nền/12.jpg` (đầm sen, `1365×2048`). Mask BiRefNet fp32 của 4 ảnh cũ có sẵn ở `tools/m0_01b_out/*/alpha_raw.png` — dùng lại; chỉ chạy BiRefNet fp32 cho 2 ảnh mới (worker như M0-01B, **không** thử fp16).

## Yêu cầu kỹ thuật
1. **Worker, bộ nhớ, offline, Photoshop, 0 PID sót:** y như M0-01B (`tools/poc_common.py`). BiRefNet và LBM là 2 worker khác nhau, tuần tự.
2. **Mask người + đạo cụ** (hàm mới trong `tools/poc_common.py`, thuần numpy/OpenCV, làm ở cạnh dài ≤ 1024 rồi phóng α về gốc):
   - `α_person` = BiRefNet fp32 (thô, **không** lọc liên thông).
   - **Trường trắng `W`:** fit bậc 2 (như `estimate_white_bg_mask`) nhưng lấy mẫu ở pixel `α_person < 0.05` và sáng (≥ phân vị 35 độ chói của tập đó), không chỉ viền.
   - **Phông/bóng phông:** pixel là phông nếu `sat < 0.08` **và** `luma / luma(W) ≥ 0.55` (bóng xám nhạt trên phông vẫn là phông). **Không flood-fill** — phán theo màu từng pixel, nên mảng trắng bị bao kín vẫn bị bỏ.
   - `cand_prop` = không phải phông, morphology open 5 / close 9.
   - Giữ thành phần `cand_prop` có diện tích ≥ 0.3% ảnh **và** (chạm `α_person > 0.5` giãn 15 px **hoặc** chạm cạnh đáy ảnh mẫu). Bỏ phần còn lại (nhiễu, vết bẩn phông).
   - `α_prop` = mask đạo cụ feather Gaussian σ=1.5 (px ở cỡ làm việc). `α_final = max(α_person, α_prop)` — viền người vẫn lấy từ BiRefNet.
   - Cờ `--no-props` để chạy lại kiểu M0-01B (đối chứng).
   - Ghi mỗi ảnh: số thành phần đạo cụ giữ/bỏ, % diện tích đạo cụ, và mô tả bằng lời từ overlay: đạo cụ nào giữ được, chỗ phông còn sót, phần hoa trắng/nhạt bị mất (rủi ro đã biết: búp sen trắng gần màu phông).
3. **Đặt vị trí:** dùng `compute_poc_placement` của M0-01B trên `α_final` (đạo cụ chạm đáy → `v_chân_mẫu` tính cả chân đôn/bàn). Ảnh nguyên người không cạnh cắt → nhánh `p3_horizon` như cũ.
4. **Cỡ cảnh** (hàm mới, có cờ `--framing {auto,full,three_quarter,half,closeup}` để ép tay):
   - Không cạnh dưới bị cắt → `full`.
   - Có cạnh dưới bị cắt: tính `head_ratio` = chiều cao từ đỉnh `α_person` tới hàng mà bề rộng `α_person` lớn hơn 1.6× bề rộng tại 5% chiều cao dưới đỉnh (≈ vai), chia cho chiều cao ảnh mẫu. Ngưỡng khởi điểm: `head_ratio < 0.17` → `three_quarter`; `< 0.26` → `half`; còn lại → `closeup`. Ghi `head_ratio` từng ảnh; ngưỡng là tham số, sai thì báo — người dùng sẽ ép tay bằng `--framing`.
5. **Phóng + làm mờ nền** (hàm mới; trước khi ghép, toàn bộ trong Linear sRGB float32):
   | Cỡ cảnh | Phóng `z` | Bán kính mờ `r` (theo chiều cao khung `H`) |
   | :--- | :--- | :--- |
   | `full` | 1.00 | 0 |
   | `three_quarter` | 1.15 | 0.004·H |
   | `half` | 1.30 | 0.008·H |
   | `closeup` | 1.50 | 0.014·H |
   - Phóng: crop vùng `W/z × H/z` tâm `(W/2, v_h_nền)` (giữ đường chân trời giữa khung), resize về khung bằng `INTER_CUBIC`, kẹp [0,1].
   - Mờ: nhân đĩa tròn (disk) bán kính `r` px, chuẩn hoá tổng = 1, `cv2.filter2D` từng kênh, `BORDER_REFLECT`. Không Gaussian (cần đốm tròn kiểu ống kính).
   - `z`, `r` là tham số CLI (`--zoom-table`, `--blur-table` hoặc tương đương); ghi giá trị đã dùng vào metrics.
   - Ghép: `I_pre = α·F + (1−α)·B_mờ` (F = ảnh mẫu đã warp; chưa khử ám trắng — đó là M1-02).
6. **LBM:** `B_t64` (`bfloat16`, `tiling_size=(64,64)`), **1 bước**, seed như M0-01B, bucket `ASPECT_RATIOS`. Mỗi ảnh chạy **2 lần**: (a) nền gốc (không phóng/mờ, mask người + đạo cụ), (b) nền phóng + mờ. Phân tích như M0-01 (NaN/đen, ECC, `R`, quotient 2K) cho cả hai.
7. Type hints; thông báo tiếng Việt; không đọc ảnh > 8-bit bằng Pillow; không lệnh quét đĩa.

## Đầu ra `tools/m0_01c_out/<ảnh>_x_12/` (gitignore)
`alpha_final.png`, `alpha_prop.png`, `overlay_final.jpg` (đỏ = người, xanh = đạo cụ), `cutout_final.png`, `bg_bokeh.png`, `I_pre_plain.png`, `I_pre_bokeh.png`, `I_lbm_plain.png`, `I_lbm_bokeh.png`, `quotient_plain_2k.png`, `quotient_bokeh_2k.png`, `sheet.jpg` (overlay | quotient nền gốc | quotient nền mờ), `metrics.json`. Thêm `tools/m0_01c_out/summary.json` và `tools/m0_01c_out/contact.jpg` (6 ảnh `quotient_bokeh_2k` thu nhỏ cạnh nhau, có nhãn tên + cỡ cảnh).

## File được phép tạo/sửa
- `tools/poc_common.py`, `tools/poc_birefnet_mask.py`, `tools/poc_lbm_relight.py` (chế độ M0-01 và M0-01B vẫn chạy được)
- `tests/unit/test_m0_01c_props_bokeh.py` (mới); test cũ chỉ sửa nếu đổi chữ ký hàm, phải vẫn xanh
- `.gitignore` (thêm `tools/m0_01c_out/`), `tools/m0_01c_out/`, `.ai-handoff/RESULT.md` (ghi đè)

## File không được sửa
Mọi `*.md` tài liệu, `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`, `.ai-handoff/archive/`; `pyproject.toml`, `uv.lock`; ảnh nguồn; `tools/m0_01_out/`, `tools/m0_01b_out/` (chỉ đọc); toàn bộ `/Users/phuthanh/LLMLocalAI` (chỉ đọc). Không tạo `src/`.

## Tests phải chạy
- `.venv/bin/ruff check tools tests`
- `.venv/bin/python -m unittest discover -s tests -v`
- Unit test tối thiểu (ảnh tổng hợp, không nạp model):
  - phông trắng có gradient + mảng trắng bị bao kín giữa "người" và "bình tối" → mảng kín bị bỏ, bình giữ (IoU bình ≥ 0.95);
  - bóng xám nhạt (`luma/W = 0.7`, sat thấp) trên phông → là phông;
  - khối màu rời không chạm người cũng không chạm đáy → bị bỏ; khối chạm đáy → giữ;
  - `α_final ≥ α_person` mọi pixel;
  - phân loại cỡ cảnh trên hình tổng hợp (không cắt → `full`; đầu to so với khung → `closeup`);
  - phóng `z=1, r=0` trả đúng nền gốc (sai số ≤ 1e-6); nhân disk tổng = 1; ảnh hằng sau làm mờ vẫn hằng;
  - quét mã: không `shell=True`, không quét đĩa.
- Chạy thật (Photoshop đã đóng) 6 ảnh; lệnh dài > 2 phút chạy nền, không để tiến trình mồ côi.

## Điều kiện PASS (Claude kiểm lại)
- `ruff` sạch; unittest xanh; Claude chạy lại được ≥ 1 ảnh, số cùng bậc.
- Có `sheet.jpg` 6 ảnh + `contact.jpg`; bảng số đo BiRefNet (2 ảnh mới) + LBM (6 ảnh × 2).
- 0 PID sót; `git status` chỉ có file trong danh sách; `/Users/phuthanh/LLMLocalAI` không đổi.
- Mask/bokeh chưa đẹp vẫn PASS nếu đo thật, báo thật — người dùng chấm.

## Báo cáo bắt buộc (`.ai-handoff/RESULT.md`)
1. Task ID, trạng thái.
2. File đã tạo/sửa.
3. Bảng BiRefNet 2 ảnh mới: nạp (s), suy luận (s), đỉnh `phys_footprint` (GB), NaN.
4. Bảng đạo cụ: ảnh → thành phần giữ/bỏ, % diện tích, mô tả giữ/sót/mất.
5. Bảng cỡ cảnh + vị trí: ảnh → cạnh cắt, `head_ratio`, cỡ cảnh, `z`, `r` (px), `s`, `x`, `y`, khoảng hở đỉnh (%).
6. Bảng LBM: ảnh × {plain, bokeh} → suy luận (s), đỉnh (GB), NaN/đen, ECC (px).
7. Đường dẫn `sheet.jpg` từng ảnh + `contact.jpg` + nhận xét ngắn khách quan.
8. ruff/unittest; 0 PID sót; `git status`.
9. Vấn đề cần Claude/người dùng quyết (ngưỡng cỡ cảnh sai, hoa trắng bị mất, phông còn sót…).

Dừng sau khi ghi RESULT.md. Không commit, không sửa tài liệu, không nhận task kế.
