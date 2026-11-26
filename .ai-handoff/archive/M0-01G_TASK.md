# TASK — M0-01G Mask đạo cụ lai: SAM tách từng phần + giữ chi tiết mảnh của M0-01E

> **Trạng thái: ĐÃ DUYỆT — GIAO CHO `agy` (2026-11-26).** Người dùng duyệt trong chat ngày 2026-11-26 ("Duyệt"). **Không tải model mới, không cài gói** (dùng lại SAM 2.1 Small đã có ở `/Users/phuthanh/LLMLocalAI/segment/sam2.1-hiera-small/`). Coding Agent làm đúng task này, ghi `.ai-handoff/RESULT.md`, rồi dừng.

**Task ID:** M0-01G (sau M0-01F). **Model:** `Gemini 4 Neon (High)`.
**Bản trước đã lưu (không sửa):** `.ai-handoff/archive/M0-01*_TASK.md`, `.ai-handoff/archive/M0-01*_RESULT.md`.

## Vì sao có task này
Claude kiểm M0-01F (chạy lại SAM trên `09716`, `09648`: mask trùng bit, đỉnh 2.62–2.66 GB):
- **SAM tốt ở khối đặc:** đôn/bàn/bình sạch sàn; dải chân chạm sàn 45 px giảm `80 → 26 px` (`09716`), `248 → 6 px` (`09648`); hết mảnh xám chân đôn `09716`, chấm xám `09579`; giữ được đợt gỗ tầng dưới đôn.
- **SAM hỏng ở chi tiết mảnh:** bàn + bình + bó sen dính thành 1 thành phần → 1 gợi ý SAM → mất hoa/cành: `detail_loss` `6.9% / 7.9% / 19.5%` (`09579 / 09716 / 09648`); `09648` mất cụm sen giữa bình, còn vệt đen-trắng lem bên phải bình. Còn thanh trắng `~44×12 px` trên đợt đôn `09579` và chấm sáng trong khe chạm lọng.
- `floor_leak` toàn khung F > E vì công thức E tính đợt gỗ tầng dưới đôn là `is_shadow`. **Người dùng quyết: giữ đợt gỗ tầng dưới liền khối như F** (vật thật, không phải bóng). Vì vậy bỏ so `floor_leak` toàn khung, dùng dải chân chạm sàn.

## Mục tiêu
1. Tách mỗi thành phần đạo cụ M0-01E thành **phần đặc** và **phần mảnh**; mỗi cụm → 1 đối tượng SAM riêng.
2. Mask lai G = SAM (đã khử sàn) ∪ chi tiết mảnh có vân/màu của E bám sát vật SAM, rồi bỏ điểm ảnh phông trắng phẳng lọt trong mask.
3. So E vs F vs G trên 6 ảnh; ghi trung thực mọi chi tiết thừa/hụt còn lại.

## Đọc trước
- `.ai-handoff/archive/M0-01F_RESULT.md`, `.ai-handoff/archive/M0-01F_TASK.md`.
- `tools/poc_sam_props.py`: `build_sam_auto_prompts` (~72), `select_sam_candidate_mask` (~218), `compose_sam_prop_alpha` (~264), `compute_e_vs_f_prop_metrics` (~429), `resolve_prop_mask_with_source` (~870).
- `tools/poc_common.py`: `compute_m0_01e_work_maps` (~799) — dùng lại `is_bg`, `is_shadow`, `flat_floor`, `tex`, `alpha_prop_work`; định nghĩa `luma/W`, `sat_wb` lấy đúng như trong `_estimate_person_and_props_impl`, **không** tự định nghĩa lại.

## Yêu cầu kỹ thuật (mọi số px ở độ phân giải làm việc cạnh dài 1024)
1. **Cờ mới** `--prop-mask-source hybrid` (thêm vào `{heuristic, sam, hybrid}`). `heuristic` vẫn bit-exact M0-01E, `sam` vẫn bit-exact M0-01F.
2. **Tách phần đặc / mảnh** cho mỗi thành phần đạo cụ E giữ lại (`α_prop > 0.5`, ngoài `α_person > 0.5`):
   - `solid = opening(comp, ellipse đường kính k)`, `k = 15` (tham số `--solid-open-px`, mặc định 15);
   - `thin = comp & ~dilate(solid, 3×3)`;
   - Mỗi thành phần liên thông của `solid` có diện tích ≥ `max(200 px, 2% diện tích comp)` → 1 đối tượng SAM; mỗi thành phần liên thông của `thin` có diện tích ≥ `max(150 px, 1% diện tích comp)` → 1 đối tượng SAM riêng. Mảnh nhỏ hơn không sinh gợi ý (vẫn được xét ở bước 3).
   - Gợi ý cho mỗi đối tượng sinh như M0-01F (khung nới 2%, ≤ 3 điểm dương `distanceTransform`, ≤ 8 điểm âm từ `is_bg | is_shadow | flat_floor` ưu tiên đáy khung), nhưng **điểm âm không được nằm trong bất kỳ thành phần đạo cụ E nào** (tránh đặt điểm âm lên vật kề bên). Chọn mặt nạ theo IoU trong `[0.5, 1.5] ×` diện tích phần đó như M0-01F.
   - Ghi số đối tượng đặc/mảnh mỗi ảnh và mọi gợi ý vào `metrics.json`; `prompts.jpg` vẽ đặc = khung vàng, mảnh = khung xanh lam.
3. **Ghép lai** (ở 1024, nhị phân trước khi làm mềm):
   - `S` = hợp mặt nạ SAM mọi đối tượng (logits phóng bilinear, ngưỡng 0, như F).
   - `D` = pixel đạo cụ E (`α_prop_E > 0.5`) thoả **cả ba**: (a) `tex ≥ 9` **hoặc** `sat_wb ≥ 0.12`; (b) nằm trong `dilate(S, 12 px)` **hoặc** thuộc thành phần liên thông của `D` chạm `S`; (c) **không** thuộc dải chân chạm sàn = 45 px cuối bbox của mỗi đối tượng đặc chạm đáy ảnh/sàn (định nghĩa giống số đo dải 45 px của M0-01F).
   - `P` (phông phẳng sáng) = `luma/W ≥ 0.85` & `sat_wb < 0.05` & `tex < 4.5`.
   - `G_bin = (S ∪ D) & ~P`. Sau đó mở-đóng nhỏ 1 lần (`3×3`) để bỏ hạt lẻ < 16 px; **không** lấp lỗ (giữ khe chạm, khoang đôn trong suốt).
   - Phóng lên gốc + `guided_filter_gray_guide` như M0-01F. `α_final = max(α_person, α_prop_G)`.
   - Tham số `12`, `0.12`, `0.85`, `0.05` để thành hằng có tên; nếu chỉnh theo số đo → ghi lý do và giá trị trước/sau trong RESULT.
4. Phần sau mask (cạnh cắt, vị trí, `z`/`r` liên tục, bokeh, LBM `B_t64` 1 bước seed 42, quotient, bóng tiếp xúc, light wrap, nạp LBM streaming) **giữ nguyên M0-01E/F**.
5. **Số đo** (mỗi ảnh có đạo cụ, ở 1024), cột E | F | G:
   - diện tích đạo cụ (%);
   - `floor_leak_band` = px `is_bg | is_shadow | flat_floor` trong dải chân chạm sàn 45 px;
   - `detail_loss` = % pixel đạo cụ E có `tex ≥ 9` không có trong mask (F và G so với E);
   - `bg_flat_in_prop` = px `P` nằm trong `α_prop > 0.5`;
   - số mảnh rời (tổng / ≥ 16 px);
   - khe chân đôn (`09579`, `09716`) và ô chạm bàn (`09648`) trong suốt: đo như M0-01F (gồm cách đo vùng khung chạm trực tiếp cho `09648`).
6. Type hints; thông báo tiếng Việt; không đọc ảnh > 8-bit bằng Pillow; không lệnh quét đĩa; không `shell=True`. Worker SAM giữ offline + socket blocker + đo `ri_phys_footprint` + 0 PID sót như F.
7. **Phạm vi:** làm đúng danh sách này. Nếu người dùng giao thêm việc trực tiếp, ghi rõ từng việc ở mục 2 và mục 8 RESULT ("người dùng yêu cầu thêm"). Ý tưởng tự đề xuất → chỉ ghi ở mục 8, không làm.

## Dữ liệu
6 ảnh như M0-01F × `Nền/12.jpg`; `alpha_raw.png` có sẵn (`tools/m0_01b_out/`, `tools/m0_01c_out/`) — không chạy lại BiRefNet. Ảnh E/F để so lấy từ `tools/m0_01e_out/` (nếu có) và `tools/m0_01f_out/` (chỉ đọc).

## Đầu ra `tools/m0_01g_out/<ảnh>_x_12/` (gitignore)
Như M0-01F (chạy với `--prop-mask-source hybrid`), thêm `alpha_prop_hybrid.png`, `prompts.jpg`, `compare.jpg` (4 ô: overlay G | `quotient_bokeh_2k` E | F | G). Thêm `tools/m0_01g_out/summary.json`, `tools/m0_01g_out/contact.jpg` (6 ảnh `quotient_bokeh_2k` G, nhãn như M0-01F). Thêm `tools/m0_01g_out/crops.jpg`: cắt phóng cùng vùng E | F | G cho 4 chỗ — cụm sen giữa bình `09648`, chân + đợt gỗ đôn `09716`, đợt gỗ + thanh trắng `09579`, nụ sen trên miệng bình `09716`.

## File được phép tạo/sửa
- `tools/poc_sam_props.py`, `tools/poc_common.py`, `tools/poc_lbm_relight.py` (chế độ `heuristic`, `sam` chạy y như cũ)
- `tests/unit/test_m0_01g_hybrid_props.py` (mới); test cũ chỉ sửa nếu đổi chữ ký hàm, phải vẫn xanh
- `.gitignore` (thêm `tools/m0_01g_out/`), `tools/m0_01g_out/`, `.ai-handoff/RESULT.md` (ghi đè)

## File không được sửa
Mọi `*.md` tài liệu, `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`, `.ai-handoff/archive/`; `pyproject.toml`, `uv.lock`; ảnh nguồn; `tools/m0_01*_out/` cũ (chỉ đọc); toàn bộ `/Users/phuthanh/LLMLocalAI/` (chỉ đọc); `tools/poc_birefnet_mask.py`. Không tạo `src/`. Không tải gì từ mạng.

## Tests phải chạy
- `.venv/bin/ruff check tools tests`
- `.venv/bin/python -m unittest discover -s tests -v`
- Unit test tối thiểu (không cần model, mặt nạ giả lập):
  - tách đặc/mảnh: hình chữ nhật đặc + nét mảnh 3 px dính trên → ra 1 đối tượng đặc + 1 đối tượng mảnh; mảnh dưới ngưỡng diện tích không sinh gợi ý;
  - điểm âm không rơi vào thành phần đạo cụ E nào;
  - ghép lai: pixel `tex ≥ 9` sát `S` được thêm; pixel có vân nhưng xa `S` và không nối `S` bị loại; pixel trong dải chân chạm sàn không được thêm; pixel `P` bị bỏ khỏi `S`;
  - không lấp lỗ: lỗ kín trong `S` vẫn trống sau ghép;
  - `heuristic` bit-exact M0-01E và `sam` bit-exact M0-01F (so bit trên ảnh tổng hợp với mock SAM);
  - quét mã: không `shell=True`, không quét đĩa;
  - test M0-01…M0-01F cũ vẫn xanh.
- Chạy thật 6 ảnh (Photoshop đã đóng); lệnh dài > 2 phút chạy nền, không để tiến trình mồ côi.

## Điều kiện PASS (Claude kiểm lại)
- `ruff` sạch; unittest xanh; Claude chạy lại được ≥ 1 ảnh, mask trùng bit hoặc số cùng bậc.
- Đỉnh `ri_phys_footprint` worker SAM ≤ 9.5 GB, LBM ≤ 9.5 GB (số thật); suy luận offline.
- `detail_loss` G ≤ 1% diện tích đạo cụ E ở mỗi ảnh có đạo cụ (hoặc báo thật + ảnh `crops.jpg`); cụm sen giữa bình `09648` có lại trong ảnh ghép G.
- `floor_leak_band` G ≤ F ở `09579`, `09716`, `09648`; không còn mảnh xám chân đôn `09716`, chấm xám chân đôn `09579`; đợt gỗ tầng dưới đôn vẫn liền khối.
- `bg_flat_in_prop` G < F; thanh trắng `~44×12 px` trên đợt đôn `09579` không còn (hoặc báo thật).
- Khe chân đôn và ô chạm bàn vẫn trong suốt (≥ mức F, hoặc báo thật).
- `09716` vẫn `p3_horizon`; 3 ảnh không có đạo cụ (`09667`, `09671`, `09669`) y như M0-01E (`max_diff = 0`).
- Mọi việc thêm ngoài danh sách ghi rõ nguồn; 0 PID sót; `git status` chỉ có file trong danh sách; `LLMLocalAI/` không đổi.
- Người dùng chấm `compare.jpg` / `crops.jpg` / `contact.jpg` là bước quyết định cuối.

## Báo cáo bắt buộc (`.ai-handoff/RESULT.md`)
1. Task ID, trạng thái, lệnh chạy lại.
2. File đã tạo/sửa; việc thêm do người dùng yêu cầu (nếu có).
3. Bảng worker SAM: ảnh → số đối tượng đặc/mảnh, nạp/suy luận (s), đỉnh (GB), IoU chọn từng đối tượng, cảnh báo.
4. Bảng E | F | G: diện tích, `floor_leak_band`, `detail_loss`, `bg_flat_in_prop`, số mảnh rời, khe đôn/ô bàn trong suốt; tham số đã chỉnh (nếu có) kèm lý do.
5. Bảng vị trí + `z`/`r` và bảng LBM (như M0-01F).
6. Đường dẫn `compare.jpg`, `prompts.jpg` 6 ảnh, `crops.jpg`, `contact.jpg`; **liệt kê từng chi tiết thừa/hụt còn thấy ở G** (ảnh, vị trí trên khung 2K, kích thước ước lượng).
7. ruff/unittest; 0 PID sót; `git status`.
8. Vấn đề cần Claude/người dùng quyết (gồm ý tưởng ngoài phạm vi, nếu có).

Dừng sau khi ghi RESULT.md. Không commit, không sửa tài liệu, không nhận task kế.
