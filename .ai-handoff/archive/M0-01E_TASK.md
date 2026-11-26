# TASK — M0-01E Bỏ sàn sáng phẳng, lấp lỗ đạo cụ, zoom/mờ nền liên tục theo khuôn mặt

> **Trạng thái: ĐÃ DUYỆT — GIAO CHO `agy` (2026-11-26).** Người dùng duyệt trong chat ngày 2026-11-26 ("Duyệt, viết M0-01E"). Không tải model, không cài gói. Coding Agent làm đúng task này, ghi `.ai-handoff/RESULT.md`, rồi dừng.

**Task ID:** M0-01E (sau M0-01D). **Model:** `Gemini 4 Neon (High)`.
**Bản trước đã lưu (không sửa):** `.ai-handoff/archive/M0-01*_TASK.md`, `.ai-handoff/archive/M0-01*_RESULT.md`.

## Vì sao có task này (Claude Tech Lead kiểm M0-01D)
M0-01D đạt một phần: đã bỏ thanh cuộn phông, `09648` nhận đúng `three_quarter`. Còn 4 lỗi:
1. **Sàn sáng/bóng mờ vẫn còn** dưới chân `PWD09579`, `PWD09716` (mảng trắng xám trong ảnh ghép). Các mảng này **không tối** (`luma/W ≈ 0.74–1.11`) mà hơi ngả màu (`sat_wb ≈ 0.085–0.115`) nên quy tắc bóng `[0.20, 0.55)` không bắt được. Claude đo: mảng sàn **rất phẳng** (độ lệch chuẩn xám 7×7 ≈ `0.6–2.5`, thang 0–255), còn đạo cụ sáng (hoa, cành) có vân (`9–16`). Vì mảng sàn chạm đáy nên `PWD09716` chưa về `p3_horizon`.
2. **Lỗ trên bình men đen** (`PWD09648`, `PWD09716`, `PWD09579`): đốm phản quang trung tính rơi vào lớp bóng.
3. **Ngưỡng cỡ cảnh `0.11/0.19/0.24` khớp theo mẫu:** `09667` (`0.2344`) và `09669` (`0.2461`) có số "chiều cao mặt dưới cằm" gần như bằng nhau (`2.33` vs `2.31`) — cùng khung hình. Chia 4 nhóm cứng thì dễ sai với ảnh mới.
4. **`PWD09716` lệch nhãn:** `framing_source = "no_bottom_cut"` nhưng bước đặt vị trí lại thấy cạnh dưới bị cắt → hai bước dùng hai mask khác nhau.

## Mục tiêu
1. Bỏ mảng sàn sáng phẳng giáp phông khỏi mask (không làm mất cánh sen nhạt) → `PWD09716` về `p3_horizon`.
2. Lấp lỗ bên trong đạo cụ đã giữ (bình không còn thủng).
3. `z`/`r` nội suy liên tục theo `face_ratio`, không còn ranh giới nhóm cứng.
4. Bước nhận cỡ cảnh và bước đặt vị trí dùng cùng một `α_final`.
5. Không làm xấu 4 ảnh đã ổn (`09648`, `09667`, `09671`, `09669`).

## Đọc trước
- `.ai-handoff/archive/M0-01D_RESULT.md` (mục 3, 4, 8), `.ai-handoff/archive/M0-01D_TASK.md`.
- `tools/poc_common.py`: `estimate_person_and_props_mask` (~379), `classify_framing` (~748), `prepare_bokeh_background` (~886), `detect_cut_edges` (~1083), `compute_poc_placement` (~1246). `tools/poc_lbm_relight.py` (~892, bảng `z`/`r`). **Sửa tại chỗ**, không viết lại.

## Dữ liệu
6 ảnh như M0-01D × `Nền/12.jpg`. Dùng lại `alpha_raw.png` (`tools/m0_01b_out/`, `tools/m0_01c_out/` cho `09716`, `09669`) — **không chạy lại BiRefNet**.

## Yêu cầu kỹ thuật
1. **Worker, bộ nhớ, offline, Photoshop, 0 PID sót:** như M0-01D.
2. **Bỏ sàn sáng phẳng** (trong `estimate_person_and_props_mask`, ở độ phân giải làm việc, **trước** bước open/close):
   - `tex` = độ lệch chuẩn cục bộ của ảnh xám 0–255, cửa sổ 7×7 (`sqrt(blur(g²) − blur(g)²)`).
   - Pixel **sàn phẳng** nếu: thuộc ứng viên đạo cụ (sau khi tách phông/bóng), `luma/W ≥ 0.55`, `tex < 3.0`, `α_person ≤ 0.5`.
   - Lấy thành phần liên thông của vùng sàn phẳng. Với mỗi thành phần, xét vành 1 px quanh nó, **bỏ pixel `α_person > 0.5` khỏi vành**; nếu ≥ 50% vành còn lại là phông (`is_bg`), bóng (`is_shadow`) hoặc sàn phẳng → thành phần đó là **phông**: bỏ khỏi `cand_prop`, ghi `clip(1 − luma/W, 0, 1)` vào `shadow_map` (để dành làm bóng mềm). Ngược lại giữ (ví dụ lòng cánh sen nhạt có viền vân bao quanh).
   - Tham số (`tex < 3.0`, vành ≥ 50%) để thành đối số hàm có giá trị mặc định; ghi vào `metrics.json`. Nếu số đo thật cho thấy cần chỉnh thì chỉnh và báo số đo, không chỉnh để ép đạt.
   - Ghi: số thành phần bỏ, diện tích bỏ (%) mỗi ảnh.
3. **Lấp lỗ trong đạo cụ đã giữ** (sau mọi bộ lọc thành phần):
   - Với mỗi thành phần đạo cụ giữ, tìm lỗ kín (vùng không thuộc thành phần, không nối ra ngoài bbox của nó).
   - Lấp lỗ nếu **`is_bg` < 5% diện tích lỗ** (lỗ là phản quang/bóng, không phải phông nhìn xuyên qua). Không lấp lỗ có phông sáng (ví dụ khoảng trống giữa chân đôn).
   - Pixel được lấp: vào `α_prop`/`α_final`, xoá khỏi `shadow_map`. Ghi số lỗ lấp + diện tích.
4. **`z`/`r` liên tục theo `face_ratio`:**
   - Nội suy tuyến tính từng đoạn (`np.interp`) qua các mốc, chặn ở hai đầu:

     | `face_ratio` | `z` | `r / H_nền` |
     | ---: | ---: | ---: |
     | 0.07 | 1.00 | 0.000 |
     | 0.15 | 1.15 | 0.004 |
     | 0.23 | 1.30 | 0.008 |
     | 0.29 | 1.50 | 0.014 |

   - Mốc để thành hằng số module + cờ CLI (`--framing-anchors`); ghi vào `summary.json`.
   - Ảnh **không** có cạnh dưới bị cắt → luôn `z = 1.0`, `r = 0` (như cũ).
   - Không thấy mặt → dùng `head_ratio` → nhóm cũ → `z`/`r` theo bảng nhóm M0-01C (`framing_source = "head_ratio"`).
   - Vẫn ghi nhãn cỡ cảnh để hiển thị (nhóm gần nhất theo ngưỡng M0-01D `0.11/0.19/0.24`), nhưng **`z`/`r` lấy từ nội suy**.
   - `--framing <nhóm>` / `--framing-overrides` vẫn chạy và dùng bảng nhóm (để so sánh). Thêm `--framing-mode {continuous,buckets}`, mặc định `continuous`.
5. **Một mask cho cả hai bước:** `classify_framing` (kiểm tra cạnh dưới bị cắt) và `compute_poc_placement` dùng **cùng** `α_final` sau bước 2–3, cùng `detect_cut_edges`. Ghi `cut_edges` một lần vào `metrics.json`; `framing_source` phải khớp.
6. **Giữ nguyên M0-01D:** lớp bóng `[0.20, 0.55)`, bỏ đạo cụ chạm mép trên, nhận mặt Haar, phóng + nhân đĩa trong Linear sRGB, LBM `B_t64` 1 bước seed 42, chạy `plain` + `bokeh`.
7. Type hints; thông báo tiếng Việt; không đọc ảnh > 8-bit bằng Pillow; không lệnh quét đĩa.

## Đầu ra `tools/m0_01e_out/<ảnh>_x_12/` (gitignore)
Như M0-01D (gồm `overlay_final.jpg` 3 màu, `shadow_map.png`, `face.jpg`, `sheet.jpg`) + `tools/m0_01e_out/summary.json`, `tools/m0_01e_out/contact.jpg` (6 ảnh `quotient_bokeh_2k`, nhãn tên + nhãn cỡ cảnh + `face_ratio` + `z` + `r` px).

## File được phép tạo/sửa
- `tools/poc_common.py`, `tools/poc_lbm_relight.py` (chế độ M0-01/01B/01C/01D vẫn chạy được)
- `tests/unit/test_m0_01e_floor_holes_continuous.py` (mới); test cũ chỉ sửa nếu đổi chữ ký hàm, phải vẫn xanh
- `.gitignore` (thêm `tools/m0_01e_out/`), `tools/m0_01e_out/`, `.ai-handoff/RESULT.md` (ghi đè)

## File không được sửa
Mọi `*.md` tài liệu, `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`, `.ai-handoff/archive/`; `pyproject.toml`, `uv.lock`; ảnh nguồn; `tools/m0_01_out/`, `tools/m0_01b_out/`, `tools/m0_01c_out/`, `tools/m0_01d_out/` (chỉ đọc); toàn bộ `/Users/phuthanh/LLMLocalAI` (chỉ đọc); `tools/poc_birefnet_mask.py`. Không tạo `src/`.

## Tests phải chạy
- `.venv/bin/ruff check tools tests`
- `.venv/bin/python -m unittest discover -s tests -v`
- Unit test tối thiểu (ảnh tổng hợp):
  - mảng sáng phẳng hơi ngả màu (`luma/W = 0.9`, `sat_wb = 0.10`, `tex ≈ 0`) giáp phông, cạnh chân "người" → bị bỏ; vùng sáng phẳng bị **bao kín** bởi viền có vân (giả cánh sen) → giữ;
  - đạo cụ tối có lỗ trung tính `luma/W = 0.4` bên trong → lỗ được lấp, `shadow_map` = 0 tại đó; đạo cụ dạng khung có lỗ là phông sáng → **không** lấp;
  - nội suy: `face_ratio` 0.05 → `z=1.0, r=0`; 0.19 → `z=1.225, r/H=0.006`; 0.35 → `z=1.5, r/H=0.014`; không cắt đáy → `z=1, r=0` dù mặt to; không thấy mặt → bảng nhóm;
  - `classify_framing` và đặt vị trí nhận cùng `cut_edges`;
  - test M0-01/01B/01C/01D cũ vẫn xanh; quét mã: không `shell=True`, không quét đĩa.
- Chạy thật 6 ảnh (Photoshop đã đóng); lệnh dài > 2 phút chạy nền, không để tiến trình mồ côi.

## Điều kiện PASS (Claude kiểm lại)
- `ruff` sạch; unittest xanh; Claude chạy lại được ≥ 1 ảnh, số cùng bậc.
- `PWD09716` về nhánh `p3_horizon`; `PWD09579`, `PWD09716` không còn mảng sàn trắng xám trong ảnh ghép (hoặc báo thật diện tích còn sót + lý do).
- Bình đen `09648` không còn lỗ trên `cutout_final.png`; khoảng trống giữa chân đôn `09579`/`09716` vẫn trong suốt.
- Diện tích đạo cụ giữ của `09648`, `09667`, `09671`, `09669` lệch ≤ 1 điểm % so với M0-01C; cánh sen tiền cảnh không mất thêm (so overlay).
- Bảng `z`/`r` 6 ảnh theo nội suy; `09667` và `09669` chênh `r` ≤ 3 px.
- `framing_source` và `cut_edges` khớp giữa phân loại và đặt vị trí ở cả 6 ảnh.
- 0 PID sót; `git status` chỉ có file trong danh sách; `/Users/phuthanh/LLMLocalAI` không đổi.

## Báo cáo bắt buộc (`.ai-handoff/RESULT.md`)
1. Task ID, trạng thái. 2. File đã tạo/sửa.
3. Bảng mask: ảnh → đạo cụ giữ/bỏ (%), % bóng, sàn phẳng bỏ (số thành phần, %), lỗ lấp (số, %), so với M0-01D và M0-01C; mô tả từ overlay 3 màu.
4. Bảng cỡ cảnh + vị trí: ảnh → `face_ratio`, nguồn, nhãn, `z`, `r` (px), `cut_edges`, nhánh vị trí, `s`, hở đỉnh (%).
5. Bảng LBM: ảnh × {plain, bokeh} → suy luận (s), đỉnh (GB), NaN/đen, ECC (px).
6. Đường dẫn `sheet.jpg` 6 ảnh + `contact.jpg` + nhận xét ngắn khách quan.
7. ruff/unittest; 0 PID sót; `git status`.
8. Vấn đề cần Claude/người dùng quyết.

Dừng sau khi ghi RESULT.md. Không commit, không sửa tài liệu, không nhận task kế.
