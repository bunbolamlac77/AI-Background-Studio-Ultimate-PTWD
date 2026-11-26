# TASK — M0-01B PoC tách nền BiRefNet + neo cạnh cắt (bán thân / cận mặt)

> **Trạng thái: ĐÃ DUYỆT — GIAO CHO `agy` (2026-11-26).** Người dùng duyệt trong chat ngày 2026-11-26: tải `ZhengPeng7/BiRefNet_HR-matting` vào kho model, giao task này. Coding Agent làm đúng task này, ghi `.ai-handoff/RESULT.md`, rồi dừng.

**Task ID:** M0-01B (chen giữa M0-01 và M0-02). **Model:** `Gemini 4 Neon (High)`.
**Bản M0-01 đã lưu:** `.ai-handoff/archive/M0-01_TASK.md`, `.ai-handoff/archive/M0-01_RESULT.md` — không sửa.

## Vì sao có task này (Claude Tech Lead đã chẩn đoán)
Trên ảnh bán thân/cận mặt, kết quả M0-01 hỏng vì 2 lỗi độc lập (LBM không lỗi, ECC < 0.2 px):
1. **Mask:** `estimate_white_bg_mask` (`tools/poc_common.py:290`) flood-fill phông trắng từ viền. Khi người chạm mép đáy và đạo cụ (bình, bàn, hoa) chạm mép phải, mảng phông trắng bị bao kín → không loang tới → bị giữ làm chủ thể (khối chữ nhật trắng trong `PWD09648`, `PWD09667`). Không sửa bằng chỉnh ngưỡng.
2. **Đặt vị trí:** P3 neo theo chân chạm sàn. Ảnh bị cắt ngang thân không có chân → mép cắt treo ở ~88% khung, lộ sàn bên dưới.

Mục tiêu: người dùng muốn **xoá phông giữ đúng người** (và thứ người cầm trên tay) cho 3 dạng ảnh: nguyên người, bán thân, cận mặt.

## Mục tiêu (trả lời bằng ảnh thật + số đo thật)
1. `BiRefNet_HR-matting` @ `1024²` trên MPS cho mask người tốt trên 4 ảnh mẫu không? Có giữ luôn đạo cụ (bình sen, bàn gỗ, bình hoa phía sau) không?
2. Nếu giữ đạo cụ: quy tắc lọc đơn giản nào bỏ được (xem Yêu cầu #4)? Không đạt thì báo thật — sẽ cần click SAM 2.1 ở bước sau, **không** làm SAM trong task này.
3. Quy tắc **neo cạnh cắt** (Yêu cầu #5) có cho bố cục đúng trên bán thân và cận mặt, và không làm đổi kết quả ảnh nguyên người không?
4. Chạy lại LBM (`B_t64`, 1 bước) với mask + vị trí mới để người dùng chấm lại.

## Đọc trước
- `PROJECT_SPECIFICATION.md` mục 3 (bảng model), 4 (P2, P3). `GEMINI.md` mục 3, 8, 10. `RULES.md` mục 1, 2.
- `.ai-handoff/archive/M0-01_RESULT.md` (đặc biệt mục 3, 5, 7: cấu hình `B_t64` và đỉnh RAM).
- Mã nạp BiRefNet đã chạy được ở S00-05: `git show poc-s00:tools/s00_05_birefnet_baseline.py` (dòng ~243–275: `AutoModelForImageSegmentation.from_pretrained(..., trust_remote_code=True, local_files_only=True)`, `model(x)[-1].sigmoid()`). Bám theo, không đoán API. Số đo cũ: fp32 1024² 10.5–11.5 s, đỉnh 8.0 GB; **cấm 2048²**.

## Dữ liệu (chỉ đọc) — `/Users/phuthanh/HINHANH/26.10 Stu Win/`
| Dạng | File | Ghi chú |
| :--- | :--- | :--- |
| Nguyên người (ngồi) | `PWD09579.jpg` | Đối chứng: kết quả bố cục không được xấu đi |
| Ba phần tư (cắt đùi) | `PWD09648.jpg` | Có bình + bàn gỗ bên phải |
| Bán thân | `PWD09667.jpg` | Cầm hoa sen, chạm đáy |
| Cận mặt | `PWD09671.jpg` | Chạm đáy và mép trái |

Nền: `/Users/phuthanh/HINHANH/26.10 Stu Win/Nền/12.jpg` (đầm sen). 4 cặp: mỗi ảnh × nền 12.

## Cài đặt / tải (đã duyệt)
1. Tải `ZhengPeng7/BiRefNet_HR-matting` vào `/Users/phuthanh/LLMLocalAI/matting/BiRefNet_HR-matting/` bằng `huggingface_hub`, **ghim `revision` = commit hash** (ghi hash vào RESULT + manifest), `HF_HOME` tạm ngoài kho model. Chỉ tải `*.safetensors`, `config.json`, các file `*.py` remote code, README/LICENSE; **không** tải `*.bin`/`*.pth`/`*.pt`. Ghi SHA-256 + kích thước từng file + license (đọc trên model card) vào `manifest.json` cùng thư mục. Đây là lần ghi duy nhất được phép vào kho model.
2. Đọc các file `*.py` remote code trước khi chạy: liệt kê import ngoài (gói nào). Nếu cần gói chưa có trong `.venv` → **dừng, báo trong RESULT**, không tự cài. (S00-05 đã chạy được với `timm`, `kornia`, `einops` có sẵn.)
3. Không cài thêm gói nào khác. `uv.lock` không đổi.

## Yêu cầu kỹ thuật
1. **Worker riêng, tuần tự** như M0-01 (dùng lại `tools/poc_common.py`: `phys_footprint` qua `proc_pid_rusage`, trần MPS ~9 GB trước khi nạp, offline `HF_HUB_OFFLINE=1`/`TRANSFORMERS_OFFLINE=1`, chặn socket ngoài loopback, chặn Photoshop, 0 PID sót). BiRefNet và LBM là **2 worker khác nhau**, không bao giờ cùng lúc.
2. **BiRefNet:** input thu về `1024×1024` (theo đúng tiền xử lý của S00-05), thử `fp32` trước; nếu đỉnh ≤ 9.5 GB thì thử thêm `fp16` và so mask (IoU fp16 vs fp32, NaN). Ghi thời gian, đỉnh `phys_footprint`, MPS allocated. `α_coarse` phóng về cỡ ảnh gốc bằng nội suy tuyến tính. Không làm ViTMatte/khử trắng (đó là M1-02).
3. **Ảnh debug mask** mỗi ảnh: `alpha.png` (xám 8/16-bit), `overlay.jpg` (vùng `α>0.5` tô đỏ 40% lên ảnh gốc thu nhỏ cạnh dài 1600), `cutout.png` (RGBA trên nền caro, cạnh dài 1600).
4. **Lọc đạo cụ (chỉ quy tắc đơn giản, có cờ bật/tắt, xuất cả 2 bản):** từ `α>0.5` lấy các thành phần liên thông; giữ thành phần chứa **điểm neo người** = tâm của dải hàng trên cùng của mask chính (vùng đầu). Nếu thành phần đó đã dính liền đạo cụ thì ghi "không tách được bằng liên thông", không cố cắt. Báo cho từng ảnh: số thành phần, diện tích bị bỏ (%), đạo cụ còn sót hay không (mô tả bằng lời từ `overlay.jpg`, không tự kết luận "đẹp").
5. **Neo cạnh cắt (sửa P3 cho ảnh bị cắt):** viết trong `tools/poc_common.py`, mở rộng `compute_poc_placement`:
   - Cạnh `e ∈ {trên, dưới, trái, phải}` của ảnh mẫu là **cạnh cắt** nếu số pixel `α>0.5` trong dải 3 px sát cạnh ≥ 2% chiều dài cạnh.
   - **Không có cạnh dưới bị cắt** → giữ nguyên P3 cũ (ảnh nguyên người phải ra cùng `s`, `v_chân_nền` như M0-01, sai khác ≤ 1 px).
   - **Có cạnh dưới bị cắt** → bỏ công thức chân trời; mỗi cạnh cắt của ảnh mẫu phải nằm **trùng hoặc ra ngoài** cạnh tương ứng của khung (không để lộ mép cắt trong khung). Chọn `s` theo thứ tự ưu tiên: (a) các cạnh cắt chạm khung; (b) mép trên chủ thể (nếu cạnh trên không bị cắt) cách đỉnh khung `10%` H, tối thiểu `3%`; (c) cắt cả trái và phải → `s ≥ W_khung / W_mẫu`. `x`: một bên bị cắt → dồn sát bên đó; không bên nào bị cắt → giữa khung.
   - Ghi cho từng ảnh: cạnh cắt phát hiện được, `s`, `x`, `y`, nhánh quy tắc đã dùng, khoảng hở đỉnh (%).
6. **Ghép + LBM:** dùng mask đã lọc (nếu bản lọc tệ hơn thì dùng bản thô và ghi lý do) + vị trí mới → `I_pre`, bucket `ASPECT_RATIOS` như M0-01, chạy **chỉ** cấu hình `B_t64` (`bfloat16`, `tiling_size=(64,64)`), **1 bước**, seed như M0-01. Phân tích như M0-01 (NaN/đen, ECC, `R`, quotient 2K). Không chạy lại ma trận đầy đủ.
7. Type hints; thông báo tiếng Việt; không đọc ảnh > 8-bit bằng Pillow; không lệnh quét đĩa.

## Đầu ra `tools/m0_01b_out/<ảnh>_x_12/` (gitignore)
`alpha_raw.png`, `alpha_filtered.png`, `overlay_raw.jpg`, `overlay_filtered.jpg`, `cutout.png`, `I_pre.png`, `I_lbm_B_t64_1.png`, `quotient_2k.png`, `sheet.jpg` (overlay mask | I_pre | I_lbm | quotient), `metrics.json`. Thêm `tools/m0_01b_out/summary.json`.

## File được phép tạo/sửa
- `tools/poc_birefnet_mask.py` (mới), `tools/poc_common.py`, `tools/poc_lbm_relight.py` (thêm chế độ dùng mask ngoài + vị trí mới, chế độ M0-01 vẫn chạy được)
- `tests/unit/test_m0_01b_mask_placement.py` (mới), `tests/unit/test_m0_01_poc_lbm.py` (chỉ sửa nếu đổi chữ ký hàm, phải vẫn xanh)
- `.gitignore` (thêm `tools/m0_01b_out/`), `tools/m0_01b_out/`, `.ai-handoff/RESULT.md` (ghi đè)
- `/Users/phuthanh/LLMLocalAI/matting/BiRefNet_HR-matting/` (chỉ bước tải + `manifest.json`)

## File không được sửa
Mọi `*.md` tài liệu, `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`, `.ai-handoff/archive/`; `pyproject.toml`, `uv.lock`; ảnh nguồn; `tools/m0_01_out/`; mọi thứ khác trong `/Users/phuthanh/LLMLocalAI`. Không tạo `src/`.

## Tests phải chạy
- `.venv/bin/ruff check tools tests`
- `.venv/bin/python -m unittest discover -s tests -v`
- Unit test tối thiểu (không nạp model, ảnh tổng hợp):
  - phát hiện cạnh cắt: hình chạm đáy → chỉ `dưới`; chạm đáy + trái → `dưới, trái`; nằm giữa → không cạnh nào;
  - ảnh không bị cắt → kết quả vị trí trùng hàm M0-01 trên cùng số liệu;
  - bán thân → mép cắt đáy nằm `≥ H_khung` và đỉnh chủ thể ở `10% ± 0.5%` H;
  - cắt cả trái lẫn phải → hai mép cắt nằm ngoài hoặc trùng mép khung;
  - lọc đạo cụ: 2 khối rời (người + bình) → giữ khối chứa điểm neo đầu; 2 khối dính → báo "không tách được";
  - quét mã: không `shell=True`, không lời gọi quét đĩa, không tải `*.bin`.
- Chạy thật (Photoshop đã đóng) 4 ảnh; lệnh dài > 2 phút chạy nền, không để tiến trình mồ côi.

## Điều kiện PASS (Claude kiểm lại)
- `ruff` sạch; unittest xanh; Claude chạy lại được BiRefNet trên ≥ 1 ảnh, số cùng bậc.
- Có `sheet.jpg` cho 4 ảnh; bảng số đo BiRefNet (fp32, và fp16 nếu chạy) + LBM `B_t64`.
- Ảnh nguyên người `PWD09579`: vị trí không đổi so với M0-01 (≤ 1 px).
- 0 PID sót; `git status` chỉ có file trong danh sách; kho model chỉ thêm đúng `matting/BiRefNet_HR-matting/`; SHA-256 manifest khớp.
- Mask xấu / đạo cụ còn sót vẫn PASS nếu đo thật, báo thật — người dùng chấm ảnh.

## Báo cáo bắt buộc (`.ai-handoff/RESULT.md`)
1. Task ID, trạng thái.
2. File đã tạo/sửa; lệnh tải nguyên văn + commit hash `revision`; danh sách file remote code + import ngoài; license.
3. Bảng BiRefNet: ảnh × dtype → nạp (s), suy luận (s), đỉnh `phys_footprint` (GB), MPS allocated, NaN, IoU fp16/fp32.
4. Bảng lọc đạo cụ: ảnh → số thành phần, % diện tích bỏ, đạo cụ còn sót (mô tả).
5. Bảng vị trí: ảnh → cạnh cắt, nhánh quy tắc, `s`, `x`, `y`, khoảng hở đỉnh (%); so `PWD09579` với M0-01.
6. Bảng LBM `B_t64` 1 bước: ảnh → suy luận (s), đỉnh (GB), NaN/đen, ECC (px).
7. Đường dẫn `sheet.jpg` từng ảnh + nhận xét ngắn khách quan.
8. ruff/unittest; 0 PID sót; `git status`.
9. Vấn đề cần Claude/người dùng quyết.

Dừng sau khi ghi RESULT.md. Không commit, không sửa tài liệu, không nhận task kế.
