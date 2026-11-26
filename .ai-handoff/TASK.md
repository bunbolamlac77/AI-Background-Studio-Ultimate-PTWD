# TASK — M0-01I Mask đạo cụ: chặn phông chạm biên khung + bóng sàn dưới đôn (kiểm chéo 3 ảnh mới)

> **Trạng thái: ĐÃ DUYỆT — GIAO CHO `agy` (2026-11-26).** Người dùng duyệt trong chat ngày 2026-11-26 ("Duyệt, viết M0-01I"). **Không tải model, không cài gói.** Coding Agent làm đúng task này, ghi `.ai-handoff/RESULT.md`, rồi dừng.

**Task ID:** M0-01I (sau M0-01H). **Model:** `Gemini 4 Neon (High)`.
**Bản trước đã lưu (không sửa):** `.ai-handoff/archive/M0-01*_TASK.md`, `.ai-handoff/archive/M0-01*_RESULT.md`.
**Mục tiêu:** PASS → chốt kiến trúc mask đạo cụ cho `M1-02` và sang `M0-02`. Ưu tiên **đúng và tổng quát**: mỗi luật phải giải thích được bằng vật lý ảnh studio, không bằng toạ độ của một ảnh.

## Vì sao có task này (Claude kiểm M0-01H, chạy lại `09648`/`09601`: `alpha_prop_hybrid_h` và `alpha_final` trùng bit)
H đạt mọi số đo trên 6 ảnh chuẩn, nhưng còn 2 lỗi nhìn thấy:

| # | Lỗi thấy trên ảnh (khung 2K `1365×2048`) | Nguyên nhân |
|---|---|---|
| I1 | `09601` (kiểm chéo): dải phông xám/trắng ở biên trái `x≈0..80, y≈1080..2048` (~80×970 px) + mảng trắng ~150×120 px ngay trên. RESULT H ghi ~95×270 px, thấp hơn thực tế. | Ở biên khung, phông bị tối viền (`luma/W ≈ 0.45–0.54`) và ám lạnh (`sat_wb ≈ 0.13`) nên **không** là `is_bg`, cũng **không** là `is_shadow` (`sat_wb ≥ 0.08`). Thành phần E dính liền phông biên với bàn → bbox `S#2` trùm `x=0..270`, có **điểm dương rơi trên phông** (`prompts.jpg`, ~`(38,848)` ở khung 1024) → SAM lấy cả dải phông. `D_h` (bỏ điều kiện vân/màu với pixel không phải bóng) cũng nhận thêm. |
| I2 | `09716`: 3 mảnh sàn xám dưới thanh ngang đợt đôn, mỗi mảnh ~35–50 × 20–35 px (G cũng có). RESULT H báo "đã sạch". | Pixel bóng sàn (`is_shadow`) nằm trong mask SAM của đôn chạm sàn. Bước 5 của H chỉ coi `is_bg | P` là phông, không tính `is_shadow`/`flat_floor` → bóng sàn thông ra ngoài qua khe chân không bị bỏ. |

Ghi nhận thêm từ H (không phải lỗi, nhưng phải xử lý minh bạch):
- `HYBRID_H_FLOOR_MIN_Y_RATIO = 0.65` phụ thuộc bố cục khung — giữ trong task này, nhưng **ghi `sy1/wh` của từng đối tượng** vào `metrics.json` để M1-02 thay bằng cách tổng quát.
- `detail_loss` của H loại pixel `is_bg` bị E bắc cầu. Chấp nhận định nghĩa này, nhưng **mọi bảng phải có cả số gốc (raw)** bên cạnh.
- Toạ độ lỗi tự ước lượng bằng mắt đã sai → task này **đo lỗi bằng máy** (mục 5).

## Đọc trước
- `.ai-handoff/archive/M0-01H_RESULT.md`, `.ai-handoff/archive/M0-01H_TASK.md`.
- `tools/poc_sam_props.py`: hằng `HYBRID_H_*` (~78–115), `build_hybrid_sam_prompts` (~359), `evaluate_solid_floor_contact` (~564), `compute_outside_connected_bg_mask` (~695), `compose_hybrid_h_prop_binary_work` (~712).
- `tools/poc_common.py`: `compute_m0_01e_work_maps` (`is_bg`, `is_shadow`, `flat_floor`, `tex`, `luma_ratio`, `sat_wb`).
- `tools/m0_01h_out/PWD09601_x_12/prompts.jpg`, `tools/m0_01h_out/crops.jpg` (hàng 5).

## Yêu cầu kỹ thuật (px ở độ phân giải làm việc cạnh dài 1024, trừ khi ghi 2K)
1. **Cờ mới** `--prop-mask-source hybrid_i`. `heuristic`/`sam`/`hybrid`/`hybrid_h` giữ bit-exact E/F/G/H. Mọi hằng mới tên `HYBRID_I_*`.

2. **Sửa I1 — vùng phông chạm biên khung (`edge_bg`).**
   - Ứng viên `C = (tex < HYBRID_I_EDGE_TEX_MAX) & (luma/W ≥ HYBRID_I_EDGE_LUMA_MIN) & (sat_wb < HYBRID_I_EDGE_SAT_MAX) & (α_person ≤ 0.5)`. Giá trị gợi ý `4.5 / 0.30 / 0.20` — **đo trước** (mục 2c) rồi mới chốt.
   - `edge_bg` = thành phần liên thông 8 của `C` **chạm biên trái, phải hoặc trên** (trong 2 px), diện tích ≥ `HYBRID_I_EDGE_MIN_AREA_RATIO` × diện tích ảnh (gợi ý `0.002`). Biên dưới **không** tính (sàn và vật bị khung cắt nằm ở đó).
   - (a) **Trước khi đặt gợi ý SAM:** bỏ `edge_bg` khỏi `α_prop_E` khi tách thành phần và tính bbox/điểm dương; điểm dương **không bao giờ** nằm trong `edge_bg`; thêm tối đa 2 điểm âm lấy trong `edge_bg ∩ box` (nếu có).
   - (b) **Sau SAM:** `BG` của bước 5 (H) thành `is_bg | P | edge_bg`; `D_h` không nhận pixel trong `edge_bg`.
   - (c) **Đo trước khi chốt ngưỡng**, ghi bảng vào RESULT: phân vị 5/50/95 của `tex`, `luma/W`, `sat_wb` trên (i) dải phông biên trái `09601`; (ii) mọi phần đạo cụ thật chạm biên trái/phải/trên ở 9 ảnh phát triển (lá sen, bình, đôn bị cắt…). Ngưỡng phải tách được (i) khỏi (ii); nếu không tách được, báo rõ và đề xuất, **không** ép.
   - **Chốt an toàn:** nếu `edge_bg` chiếm > `HYBRID_I_EDGE_MAX_OBJ_RATIO = 0.30` diện tích một đối tượng SAM sau cùng → không bỏ phần đó, ghi cảnh báo.

3. **Sửa I2 — bóng sàn dưới vật chạm sàn.**
   - Chỉ với đối tượng đặc **chạm sàn** (luật L1 của H): trong bbox của nó, nửa dưới (`y ≥ (sy0+sy1)/2`), dùng `BG_floor = is_bg | P | is_shadow | flat_floor`.
   - Thành phần liên thông 8 của `BG_floor` (trong vùng trên) có hạt giống ngoài (`BG_floor & ~dilate(G0, 3×3)`, tính trên cả ảnh) = **sàn thông ra ngoài** → bỏ phần giao với `G0`.
   - Chốt an toàn 15% như H (theo diện tích đối tượng); ghi số px bỏ mỗi đối tượng.
   - **Đo trước:** phân vị `luma/W`, `sat_wb` của gỗ tối ở mặt đợt/chân đôn (`09579`, `09716`, `09600`) để chứng minh gỗ không rơi vào `is_shadow`. Nếu gỗ rơi vào → thêm điều kiện `tex < HYBRID_I_FLOOR_TEX_MAX` cho pixel bóng bị bỏ và ghi lý do.

4. Giữ nguyên mọi thứ còn lại của H (L1–L4, lấp lỗ, open-close, guided filter) và toàn bộ phần sau mask (cạnh cắt, vị trí, `z`/`r`, bokeh, LBM `B_t64` 1 bước seed 42, quotient, bóng tiếp xúc, light wrap, nạp LBM streaming).

5. **Đo lỗi bằng máy (`leaks`) — thay cho ước lượng bằng mắt.** Ở khung 2K của ảnh ghép, sau khi đặt vị trí:
   - `leak_px = (α_final > 0.5) & (α_person ≤ 0.5) & (is_bg | is_shadow | flat_floor | edge_bg | P)` (ánh xạ các bản đồ 1024 sang khung 2K bằng cùng phép đặt vị trí).
   - Thành phần liên thông 8; ghi vào `metrics.json` mỗi thành phần ≥ 64 px: bbox 2K, diện tích, loại pixel chiếm đa số.
   - `leak_max_bbox` = bbox lớn nhất (rộng × cao). Thêm cột này vào mọi bảng.
   - Vẽ `leaks.jpg` mỗi ảnh: ảnh ghép H/I với khung đỏ quanh mọi thành phần ≥ 64 px.
   - Chạy đo này cho cả cột `H` (từ mask H) và `I` để so.

6. **Số đo** (mục 9 của H giữ nguyên, cột `E | H | I` cho 9 ảnh phát triển): diện tích đạo cụ; `detail_loss_tex`, `detail_loss_all` (**đã loại** và **raw**); `floor_leak_band`; `bg_outside_in_prop`; `edge_bg_px` bị bỏ; `floor_shadow_px` bị bỏ; số mảnh rời; khe/ô trong suốt; `leak_max_bbox`; `sy1/wh` từng đối tượng.

7. **Không chỉnh hằng theo 3 ảnh kiểm chéo mới.** Mọi hằng chốt trên 9 ảnh phát triển. Chốt xong mới chạy 3 ảnh kiểm chéo, không sửa gì theo kết quả của chúng.

8. Type hints; thông báo tiếng Việt; không đọc ảnh > 8-bit bằng Pillow; không lệnh quét đĩa; không `shell=True`; worker offline + socket blocker + đo `ri_phys_footprint` + 0 PID sót.
9. **Phạm vi:** làm đúng danh sách này. Việc người dùng giao thêm trực tiếp → ghi ở mục 2 và 8 RESULT ("người dùng yêu cầu thêm"). Ý tưởng tự đề xuất → chỉ ghi mục 8.

## Dữ liệu
- **9 ảnh phát triển** × `Nền/12.jpg`: 6 ảnh chuẩn (`PWD09579`, `Người đứng/PWD09716`, `PWD09648`, `PWD09667`, `PWD09671`, `PWD09669`) + 3 ảnh kiểm chéo cũ của H (`PWD09600`, `PWD09601`, `PWD09635`). Mask người có sẵn: `tools/m0_01b_out/`, `tools/m0_01c_out/`, `tools/m0_01h_out/birefnet/` (chỉ đọc).
- **3 ảnh kiểm chéo mới** (chưa từng dùng ở M0-01…M0-01H): chọn trong `/Users/phuthanh/HINHANH/26.10 Stu Win/` (gồm `Người đứng/`), theo thứ tự:
  1. 1 ảnh có **phông tối viền / thấy mép phông hoặc tường ở biên trái/phải** và có đạo cụ sát biên đó (đúng loại lỗi I1);
  2. 1 ảnh toàn thân có đôn/bàn **chạm sàn có khoang hở dưới đợt** (đúng loại lỗi I2);
  3. 1 ảnh có bình + hoa cắm, ưu tiên khác bố cục các ảnh đã dùng.
  - Xem ảnh thu nhỏ để chọn; **ghi tên 3 ảnh + lý do vào RESULT trước khi chạy I trên chúng**. Không có ảnh đủ loại → chọn gần nhất, ghi rõ.
- Mask người cho 3 ảnh mới: chạy `tools/poc_birefnet_mask.py` **không sửa mã** (`--samples <3 ảnh> --dtypes fp32 --out-dir tools/m0_01i_out/birefnet`).
- Cột `E` cho 3 ảnh mới: chạy `--prop-mask-source heuristic` như H đã làm.

## Đầu ra `tools/m0_01i_out/` (gitignore)
- `<ảnh>_x_12/` như H (chạy `--prop-mask-source hybrid_i`), thêm `alpha_prop_hybrid_i.png`, `edge_bg.png`, `leaks.jpg`, `prompts.jpg` (thêm lớp `edge_bg` tô tím nhạt), `compare.jpg` (4 ô: overlay I | `quotient_bokeh_2k` E | H | I; ảnh không có H thì ô H để trống có nhãn).
- `crops.jpg`: cắt phóng `E | H | I`, gồm 7 vùng của H + biên trái bàn `09601` + dưới đợt đôn `09716` (đúng vùng của 3 mảnh xám) + dưới đợt đôn `09600`.
- `holdout_crops.jpg`: 3 ảnh kiểm chéo mới, mỗi ảnh 2 vùng khó nhất + vùng có `leak_max_bbox`, cột `E | I`.
- `summary.json`, `contact.jpg` (12 ảnh `quotient_bokeh_2k` I, nhãn rõ nhóm).

## File được phép tạo/sửa
- `tools/poc_sam_props.py`, `tools/poc_common.py`, `tools/poc_lbm_relight.py` (các chế độ cũ chạy y như cũ)
- `tests/unit/test_m0_01i_edge_floor.py` (mới); test cũ chỉ sửa nếu đổi chữ ký hàm, phải vẫn xanh
- `.gitignore` (thêm `tools/m0_01i_out/`), `tools/m0_01i_out/`, `.ai-handoff/RESULT.md` (ghi đè)

## File không được sửa
Mọi `*.md` tài liệu, `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`, `.ai-handoff/archive/`; `pyproject.toml`, `uv.lock`; ảnh nguồn; `tools/m0_01*_out/` cũ (chỉ đọc); `tools/poc_birefnet_mask.py` (chỉ chạy); toàn bộ `/Users/phuthanh/LLMLocalAI/` (chỉ đọc). Không tạo `src/`. Không tải gì từ mạng.

## Tests phải chạy
- `.venv/bin/ruff check tools tests`
- `.venv/bin/python -m unittest discover -s tests -v`
- Unit test tối thiểu (mặt nạ giả lập, không cần model):
  - `edge_bg`: dải mịn xám chạm biên trái → là `edge_bg`; cùng dải không chạm biên → không; dải chạm **biên dưới** → không; lá sen bão hoà chạm biên → không; vùng nhỏ hơn ngưỡng diện tích → không;
  - gợi ý SAM: thành phần E dính `edge_bg` → bbox và điểm dương không nằm trong `edge_bg`; có điểm âm trong `edge_bg`;
  - chốt an toàn `edge_bg` 30%: đối tượng gần như toàn `edge_bg` → không bỏ, có cảnh báo;
  - bóng sàn: mảnh `is_shadow` dưới đợt, thông ra sàn ngoài qua khe chân → bị bỏ; đốm `is_shadow` kín trong gỗ → giữ; vật **không** chạm sàn → không áp; chốt 15% hoạt động;
  - `leaks`: mặt nạ giả có 1 mảng phông 40×40 → `leak_max_bbox = 40×40`; mảng < 64 px → không ghi;
  - `heuristic`/`sam`/`hybrid`/`hybrid_h` bit-exact E/F/G/H (mock SAM);
  - quét mã: không `shell=True`, không quét đĩa;
  - test M0-01…M0-01H cũ vẫn xanh.
- Chạy thật 9 + 3 ảnh (Photoshop đã đóng); lệnh dài > 2 phút chạy nền, không để tiến trình mồ côi.

## Điều kiện PASS (Claude kiểm lại)
- `ruff` sạch; unittest xanh; Claude chạy lại được ≥ 1 ảnh, mask trùng bit hoặc số cùng bậc.
- Đỉnh `ri_phys_footprint`: SAM, BiRefNet, LBM đều ≤ 9.5 GB (số thật); offline.
- **9 ảnh phát triển:**
  - `leak_max_bbox` I < `30×30` px (khung 2K) ở mọi ảnh — gồm `09601` và `09716`;
  - `detail_loss_tex` I ≤ 0.5% và `detail_loss_all` I ≤ 2% (bản đã loại) ở mọi ảnh có đạo cụ; raw không tăng quá 0.3 điểm so với H;
  - `floor_leak_band`, `bg_outside_in_prop`, khe/ô trong suốt: không xấu hơn H quá 1 điểm % / 5 px;
  - không mất nguyên bông hoa, cành, lá, đợt gỗ nào so với H (nhìn `crops.jpg`);
  - `09716` vẫn `p3_horizon`; `09667`, `09671`, `09669` y như M0-01E (`max_diff = 0`).
- **3 ảnh kiểm chéo mới:** `leak_max_bbox` I < `30×30` px; không mất nguyên một bông hoa/cành; báo thật mọi lỗi kèm `holdout_crops.jpg` + `leaks.jpg`. Lỗi ở ảnh kiểm chéo **không sửa trong task này** — chỉ báo.
- Mọi việc thêm ngoài danh sách ghi rõ nguồn; 0 PID sót; `git status` chỉ có file trong danh sách; `LLMLocalAI/` không đổi.
- Người dùng chấm `crops.jpg`, `holdout_crops.jpg`, `contact.jpg` là bước quyết định cuối.

## Báo cáo bắt buộc (`.ai-handoff/RESULT.md`)
1. Task ID, trạng thái, lệnh chạy lại (9 phát triển + 3 kiểm chéo + BiRefNet + cột E).
2. File đã tạo/sửa; việc thêm do người dùng yêu cầu (nếu có).
3. Bảng đo trước khi chốt ngưỡng (mục 2c, 3); hằng `HYBRID_I_*` đã chốt + lý do.
4. Bảng worker SAM (12 ảnh): đối tượng đặc (chạm sàn / không, `sy1/wh`) / mảnh / bỏ, IoU, cảnh báo, đỉnh RAM. Bảng BiRefNet 3 ảnh mới.
5. Bảng `E | H | I` (9 ảnh phát triển) và `E | I` (3 ảnh kiểm chéo): mọi số đo ở mục 6, `leak_max_bbox`, danh sách `leaks` ≥ 64 px (bbox 2K).
6. Bảng vị trí + `z`/`r` và bảng LBM (12 ảnh).
7. Đường dẫn `compare.jpg`, `prompts.jpg`, `leaks.jpg`, `crops.jpg`, `holdout_crops.jpg`, `contact.jpg`; tên 3 ảnh kiểm chéo + lý do chọn; chi tiết thừa/hụt còn thấy (lấy toạ độ từ `leaks`, không ước lượng bằng mắt).
8. ruff/unittest; 0 PID sót; `git status`; vấn đề cần Claude/người dùng quyết (gồm ý tưởng ngoài phạm vi).

Dừng sau khi ghi RESULT.md. Không commit, không sửa tài liệu, không nhận task kế.
