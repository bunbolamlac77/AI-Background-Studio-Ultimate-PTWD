# TASK — M0-01F Mask đạo cụ bằng SAM 2.1 Small (gợi ý tự động từ mask M0-01E)

> **Trạng thái: ĐÃ DUYỆT — GIAO CHO `agy` (2026-11-26).** Người dùng duyệt trong chat ngày 2026-11-26 ("Duyệt, viết M0-01F"), gồm việc tải SAM 2.1 Small (~184 MB). **Không cài gói** (`transformers 4.56.2` trong `.venv` đã có `Sam2Model`/`Sam2Processor`, Claude đã kiểm import). Coding Agent làm đúng task này, ghi `.ai-handoff/RESULT.md`, rồi dừng.

**Task ID:** M0-01F (sau M0-01E). **Model:** `Gemini 4 Neon (High)`.
**Bản trước đã lưu (không sửa):** `.ai-handoff/archive/M0-01*_TASK.md`, `.ai-handoff/archive/M0-01*_RESULT.md`.

## Vì sao có task này
M0-01E PASS theo số đo, nhưng người dùng chấm ảnh: **"còn nhiều chi tiết thừa"**. Mask đạo cụ hiện đoán theo từng pixel (màu, độ sáng, độ phẳng so với phông) nên không biết đâu là **một vật**: mảnh sàn, vệt bóng, chân đôn dính sàn vẫn lọt (ví dụ mảnh xám sát chân đôn `09716`, chấm xám chân đôn `09579`). Chỉnh ngưỡng thêm chỉ dời lỗi. Cần mô hình tách theo vật thể. `PROJECT_SPECIFICATION.md` đã định SAM 2.1 ở M3 → kéo sớm bản Small để thử.

## Mục tiêu
1. Tải và chạy offline SAM 2.1 hiera-small trong worker riêng (`w_segment`).
2. Mask đạo cụ = SAM, **gợi ý tự động** từ mask M0-01E (không click tay).
3. So sánh trực tiếp M0-01E (heuristic) và M0-01F (SAM) trên 6 ảnh; ảnh ghép không còn mảnh sàn/bóng thừa.
4. Ghi trung thực mọi chi tiết thừa còn lại để người dùng chấm.

## Đọc trước
- `.ai-handoff/archive/M0-01E_RESULT.md`, `.ai-handoff/archive/M0-01E_TASK.md`.
- `tools/poc_birefnet_mask.py` (mẫu worker: offline, socket blocker, đo bộ nhớ, dọn PID) — **sao theo mẫu này**.
- `tools/poc_common.py`: `estimate_person_and_props_mask` (~379), `guided_filter_gray_guide` (~1756), `render_person_props_overlay` (~343). `tools/poc_lbm_relight.py`: `run_m0_01c_poc` (~959), `main` (~1303).
- `PROJECT_SPECIFICATION.md` mục 4 (P2, P2.6), mục worker (`w_segment`), INV-03 (trần 9.5 GB).

## Model (đã xác minh 2026-11-26)
- Repo `facebook/sam2.1-hiera-small`, **revision `ee5bba1d82bb8749febdf90f45e84b687142ba03`**, giấy phép **Apache-2.0**.
- Chỉ tải (`huggingface_hub.snapshot_download`, `allow_patterns`): `config.json`, `preprocessor_config.json`, `processor_config.json`, `model.safetensors` (**184 305 280 byte**, sha256 `0a4067b11ce1e23d5229203f11c718a823060d15a4b23fa2372a7d4b77cbbc60`), `README.md`. **Không** tải `sam2.1_hiera_small.pt` (trùng).
- Đích: `/Users/phuthanh/LLMLocalAI/segment/sam2.1-hiera-small/` (thư mục mới; phần còn lại của `LLMLocalAI` chỉ đọc). Kiểm sha256 sau khi tải; lệch → dừng, báo.
- Tải là bước duy nhất được dùng mạng. Mọi lần chạy suy luận: offline env + socket blocker như các worker khác, nạp `Sam2Model.from_pretrained(<thư mục local>)`.

## Yêu cầu kỹ thuật
1. **Worker `tools/poc_sam_props.py` (mới):** subprocess riêng như `poc_birefnet_mask.py` — offline, socket blocker, kiểm Photoshop, đo `ri_phys_footprint` đỉnh, 0 PID sót. Thiết bị MPS, fp32; op nào MPS không hỗ trợ → ghi rõ, chạy CPU cho op/model đó và báo thời gian. Ghi thời gian nạp, suy luận mỗi ảnh, đỉnh bộ nhớ.
2. **Gợi ý tự động** (cho mỗi ảnh, ở độ phân giải ảnh mẫu thu cạnh dài 1024 như M0-01E):
   - Lấy các thành phần đạo cụ **giữ** của M0-01E (`α_prop > 0.5`, đã qua mọi bộ lọc M0-01E, ngoài `α_person > 0.5`). Ảnh không có thành phần nào → bỏ qua SAM, `α_prop_sam = 0`.
   - Mỗi thành phần → 1 đối tượng SAM với:
     - **khung dương** = bbox thành phần, nới 2% mỗi phía, cắt trong ảnh;
     - **≤ 3 điểm dương** = cực đại của biến đổi khoảng cách (`cv2.distanceTransform`) bên trong thành phần, cách nhau ≥ 5% cạnh bbox;
     - **≤ 8 điểm âm** = pixel trong khung mà M0-01E xếp là phông / bóng / sàn phẳng (`is_bg | is_shadow | flat_floor`), chọn rải đều (farthest-point), ưu tiên vùng sát đáy khung (chân vật chạm sàn).
   - `multimask_output=True`; chọn mặt nạ có điểm IoU dự đoán cao nhất trong số mặt nạ có diện tích ∈ `[0.5, 1.5] ×` diện tích thành phần; không có mặt nạ nào thoả → lấy IoU cao nhất và ghi cảnh báo.
   - Ghi mọi gợi ý (toạ độ khung/điểm, IoU được chọn) vào `metrics.json`; vẽ lên `prompts.jpg` (khung vàng, điểm dương xanh lá, điểm âm đỏ).
3. **Ghép mask:** `α_prop_sam` = hợp các mặt nạ SAM, phóng logits lên độ phân giải gốc (bilinear) rồi ngưỡng 0, sau đó làm mềm biên bằng `guided_filter_gray_guide` như M0-01E. `α_final = max(α_person, α_prop_sam)`. **Không** áp lại quy tắc pixel M0-01E lên mặt nạ SAM (không bỏ sàn phẳng, không lấp lỗ) — để thấy SAM thật sự làm được gì.
4. **Chạy 2 nguồn mask đạo cụ** qua cờ `--prop-mask-source {heuristic,sam}` (mặc định `heuristic` để M0-01/01B/01C/01D/01E chạy y như cũ). Phần sau mask (cạnh cắt, vị trí, `z`/`r` liên tục, bokeh, LBM `B_t64` 1 bước seed 42, quotient, bóng tiếp xúc, light wrap, nạp LBM streaming) **giữ nguyên M0-01E**.
5. **Số đo so sánh** (mỗi ảnh có đạo cụ, ở 1024):
   - diện tích đạo cụ (%) E vs F;
   - `floor_leak` = % pixel `is_bg | is_shadow | flat_floor` (theo M0-01E) nằm trong `α_prop > 0.5` — E vs F;
   - `detail_loss` = % pixel đạo cụ E có `tex ≥ 9` (hoa, cành, chạm gỗ) **không** có trong F;
   - số mảnh rời (thành phần liên thông) của `α_prop` E vs F;
   - khe chân đôn (`09579`, `09716`) và ô chạm bàn (`09648`) còn trong suốt không (đo % `is_bg` trong lỗ kín của bbox đôn/bàn).
6. Type hints; thông báo tiếng Việt; không đọc ảnh > 8-bit bằng Pillow; không lệnh quét đĩa; không `shell=True`.
7. **Phạm vi:** làm đúng danh sách này. Nếu người dùng giao thêm việc trực tiếp, ghi rõ từng việc thêm ở mục 2 và mục 8 RESULT ("người dùng yêu cầu thêm") để Claude kiểm. Ý tưởng tự đề xuất → chỉ ghi ở mục 8, không làm.

## Dữ liệu
6 ảnh như M0-01E × `Nền/12.jpg`; `alpha_raw.png` có sẵn (`tools/m0_01b_out/`, `tools/m0_01c_out/`) — **không chạy lại BiRefNet**.

## Đầu ra `tools/m0_01f_out/<ảnh>_x_12/` (gitignore)
Như M0-01E (chạy với `--prop-mask-source sam`), thêm `alpha_prop_sam.png`, `prompts.jpg`, `compare.jpg` (4 ô: overlay E | overlay F | `quotient_bokeh_2k` E | `quotient_bokeh_2k` F). Thêm `tools/m0_01f_out/summary.json`, `tools/m0_01f_out/contact.jpg` (6 ảnh `quotient_bokeh_2k` F, nhãn như M0-01E).

## File được phép tạo/sửa
- `tools/poc_sam_props.py` (mới), `tools/poc_common.py`, `tools/poc_lbm_relight.py` (các chế độ cũ chạy y như cũ khi `--prop-mask-source heuristic`)
- `tests/unit/test_m0_01f_sam_props.py` (mới); test cũ chỉ sửa nếu đổi chữ ký hàm, phải vẫn xanh
- `.gitignore` (thêm `tools/m0_01f_out/`), `tools/m0_01f_out/`, `.ai-handoff/RESULT.md` (ghi đè)
- `/Users/phuthanh/LLMLocalAI/segment/sam2.1-hiera-small/` (mới, chỉ các file ở mục Model)

## File không được sửa
Mọi `*.md` tài liệu, `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`, `.ai-handoff/archive/`; `pyproject.toml`, `uv.lock` (không cài gói); ảnh nguồn; `tools/m0_01*_out/` cũ (chỉ đọc); `/Users/phuthanh/LLMLocalAI/matting/`, `/Users/phuthanh/LLMLocalAI/relighting/` (chỉ đọc); `tools/poc_birefnet_mask.py`. Không tạo `src/`.

## Tests phải chạy
- `.venv/bin/ruff check tools tests`
- `.venv/bin/python -m unittest discover -s tests -v`
- Unit test tối thiểu (không cần model, dùng mặt nạ giả lập):
  - sinh gợi ý: thành phần hình chữ nhật + vùng sàn bên dưới → khung nới 2% đúng, điểm dương nằm trong thành phần, điểm âm nằm trên sàn/phông và trong khung, số điểm ≤ giới hạn;
  - không có thành phần đạo cụ → không gọi SAM, `α_prop_sam = 0`;
  - chọn mặt nạ theo IoU trong khoảng diện tích `[0.5, 1.5]`, và nhánh cảnh báo khi không mặt nạ nào thoả;
  - `--prop-mask-source heuristic` cho kết quả mask y hệt M0-01E (so bit trên ảnh tổng hợp);
  - worker: biến môi trường offline + socket blocker bật khi nạp model (mock);
  - quét mã: không `shell=True`, không quét đĩa;
  - test M0-01…M0-01E cũ vẫn xanh.
- Chạy thật 6 ảnh (Photoshop đã đóng); lệnh dài > 2 phút chạy nền, không để tiến trình mồ côi.

## Điều kiện PASS (Claude kiểm lại)
- sha256 `model.safetensors` khớp; revision đúng; chỉ các file được liệt kê nằm trong thư mục model.
- `ruff` sạch; unittest xanh; Claude chạy lại được ≥ 1 ảnh, số cùng bậc.
- Đỉnh `ri_phys_footprint` worker SAM ≤ 9.5 GB (báo số thật); suy luận chạy offline.
- `floor_leak` F < E ở `09579`, `09716`, `09648`; không còn mảnh xám sát chân đôn `09716` và chấm xám chân đôn `09579` trong ảnh ghép F (hoặc báo thật).
- `detail_loss` ≤ 1% diện tích đạo cụ E ở mỗi ảnh (hoặc báo thật phần mất + ảnh minh hoạ); khe chân đôn và ô chạm bàn vẫn trong suốt (hoặc báo thật).
- `09716` vẫn ở nhánh `p3_horizon`; 3 ảnh không có đạo cụ (`09667`, `09671`, `09669`) kết quả y như M0-01E.
- Mọi việc thêm ngoài danh sách đều được ghi rõ nguồn; 0 PID sót; `git status` chỉ có file trong danh sách; `LLMLocalAI/matting`, `LLMLocalAI/relighting` không đổi.
- Người dùng chấm `compare.jpg` / `contact.jpg` là bước quyết định cuối.

## Báo cáo bắt buộc (`.ai-handoff/RESULT.md`)
1. Task ID, trạng thái. 2. File đã tạo/sửa; đường dẫn + sha256 model.
3. Bảng worker SAM: ảnh → số đối tượng, thời gian nạp/suy luận (s), đỉnh (GB), thiết bị, IoU chọn, cảnh báo.
4. Bảng so sánh E vs F: diện tích đạo cụ, `floor_leak`, `detail_loss`, số mảnh rời, khe đôn/ô bàn trong suốt.
5. Bảng vị trí + `z`/`r` (như M0-01E) và bảng LBM (như M0-01E).
6. Đường dẫn `compare.jpg`, `prompts.jpg` 6 ảnh + `contact.jpg`; **liệt kê từng chi tiết thừa còn thấy** (ảnh, vị trí, kích thước ước lượng) cho cả E và F.
7. ruff/unittest; 0 PID sót; `git status`.
8. Vấn đề cần Claude/người dùng quyết (gồm ý tưởng ngoài phạm vi, nếu có).

Dừng sau khi ghi RESULT.md. Không commit, không sửa tài liệu, không nhận task kế.
