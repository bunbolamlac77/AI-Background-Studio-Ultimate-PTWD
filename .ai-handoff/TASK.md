# TASK — M0-01J Mask đạo cụ: tinh chỉnh biên ở độ phân giải gốc + lỗ chạm thấy phông + phép đo lọt độc lập

> **Trạng thái: ĐÃ DUYỆT — GIAO CHO `agy` (2026-11-26).** Người dùng chọn "Viết M0-01J" trong chat ngày 2026-11-26 sau khi Claude kiểm M0-01I. **Không tải model, không cài gói.** Coding Agent làm đúng task này, ghi `.ai-handoff/RESULT.md`, rồi dừng.

**Task ID:** M0-01J (sau M0-01I). **Model:** `Gemini 4 Neon (High)`.
**Bản trước đã lưu (không sửa):** `.ai-handoff/archive/M0-01*_TASK.md`, `.ai-handoff/archive/M0-01*_RESULT.md`.
**Mục tiêu:** PASS → chốt kiến trúc mask đạo cụ cho `M1-02` và sang `M0-02`. Ưu tiên **đúng và tổng quát**: mỗi luật giải thích được bằng vật lý ảnh studio, không bằng toạ độ của một ảnh.

## Vì sao có task này (Claude kiểm M0-01I)
Đạt: `ruff` sạch, 61/61 test; Claude chạy lại `09716`, `09601` (`hybrid_i`) và `09716` (`hybrid_h`): `alpha_prop_*`, `alpha_final`, `quotient_bokeh_2k` **trùng bit**. Lỗi I2 (`09716`) và sàn dưới gầm đôn `09720`/`09717` đã sạch khi nhìn ảnh.

Chưa đạt — Claude đo trên ảnh gốc `4672×7008` và trên `quotient_plain_2k.png` của I (`09601`):

| # | Lỗi còn thấy | Kích thước | Nguyên nhân |
|---|---|---|---|
| J1 | `09601`: **mảng phông ở góc trên-trái mặt bàn** (phần còn lại của "mảng trắng ~150×120" ở I1) | gốc bbox `[253,4312]` 219×123; 2K ≈ `[67,1216]` 67×37 | Không thuộc `edge_bg` (dải `tex ≥ 3` sát gỗ cắt rời nó khỏi thành phần chạm biên khung) |
| J2 | `09601`: **viền phông sáng chạy dọc mép trái chân bàn** suốt chiều cao | gốc 45×1287 (`[212,5721]`); 2K ≈ `[42,1652]` 26×396, rộng 4–8 px | Mask nhị phân ở 1024 lấn ra phông ~2 px làm việc; nâng lên gốc bằng `INTER_LINEAR` + `guided_filter_gray_guide` không bám lại mép gỗ: ở `y=5000` gỗ bắt đầu từ `x≈270` nhưng `α_prop = 1` từ `x≈253` (≈17 px phông `RGB≈188` mang `α=1`), dốc `0.04→0.96` dài 14 px (`poc_sam_props.py` ~1429–1447) |
| J3 | **Phông thấy qua lỗ khung chạm** dưới mặt bàn (`09601`, `09648` — có từ E/H) | nhiều lỗ, mỗi lỗ ~5–30 px (2K) | Lỗ chạm quá nhỏ ở 1024 → bị mask nhị phân lấp; không có bước nào bỏ pixel màu phông nằm kín trong vật |
| J4 | **`leaks` của I báo `0×0` cho `09601`** dù J1–J2 thấy rõ | — | (a) bản chính chỉ đếm pixel đã được phân loại `is_bg/P/edge_bg` (cần `tex` thấp) → pixel sát mép gỗ (`tex` cao) không bao giờ được đếm; (b) phần sàn dùng đúng luật `luma/W ≥ 0.48 & sat_wb < 0.25` mà bước sửa dùng → đo vòng tròn; (c) đo ở 1024 rồi mới ánh xạ, có bước "khử sai số biên 0.5 px". |
| J5 | `crops.jpg` vùng `09601` quá hẹp (khung 460×988 ép vào cao 440 → rộng ~205 px), không chấm được | — | Bố cục tờ cắt |

Ghi nhận (không phải lỗi, giữ nguyên, đưa vào RESULT mục 8): luật sàn `HYBRID_I_FLOOR_*` thay cho `is_shadow` của TASK I là hợp lý theo số đo, nhưng rộng — có thể ăn đạo cụ sáng ở nửa dưới vật chạm sàn (vải trắng, bình men kem). Task này **không** đổi luật đó.

## Đọc trước
- `.ai-handoff/archive/M0-01I_RESULT.md`, `.ai-handoff/archive/M0-01I_TASK.md`.
- `tools/poc_sam_props.py`: `HYBRID_I_*` (~122–137), `compute_edge_bg_mask` (~140), `compose_hybrid_i_prop_binary_work` (~1074), bước nâng mask lên gốc (~1425–1450), `compute_2k_prop_leaks` (~2440–2550), `CROP_SPECS_2K_I` (~2340).
- `tools/poc_common.py`: `compute_m0_01e_work_maps` (~810), `guided_filter_gray_guide` (~1865).
- `tools/m0_01i_out/PWD09601_x_12/compare.jpg`, `quotient_plain_2k.png`; `tools/m0_01i_out/PWD09648_x_12/compare.jpg`.

## Yêu cầu kỹ thuật
1. **Cờ mới** `--prop-mask-source hybrid_j` = toàn bộ `hybrid_i` (mask 1024 giữ nguyên bit) + 2 bước ở **độ phân giải gốc** dưới đây. `heuristic`/`sam`/`hybrid`/`hybrid_h`/`hybrid_i` giữ bit-exact E/F/G/H/I. Mọi hằng mới tên `HYBRID_J_*`.

2. **Bản đồ phông cục bộ `B(x)`** (dùng chung cho mục 3, 4, 5; tính một lần mỗi ảnh):
   - Hạt giống = pixel phông chắc chắn: `(is_bg | P | edge_bg)` ở 1024, **ngoài** mask đạo cụ I đã giãn 3 px làm việc và ngoài người (`α_person ≤ 0.05`). Không lấy sàn.
   - `B` = trung bình có trọng số (normalized convolution, Gauss `σ` gợi ý 2% cạnh dài) màu hạt giống trong không gian tuyến tính, nâng lên gốc. Kèm `W_B` = tổng trọng số; nơi `W_B` thấp (xa phông, vd. vùng sàn) coi là **không có mẫu phông** → mục 3, 4 không áp ở đó.

3. **Sửa J1 + J2 — tinh chỉnh biên đạo cụ ở độ phân giải gốc (cạnh giáp phông).**
   - Dải biên `Band` = pixel gốc cách biên của mask nhị phân I (sau khi nâng lên gốc) ≤ `HYBRID_J_BAND_PX` (gợi ý 3 px làm việc ≈ 20 px gốc), **chỉ ở các đoạn biên mà phía ngoài là phông có mẫu** (`W_B` đủ, không phải người, không phải sàn).
   - Màu đạo cụ cục bộ `F(x)` = trung bình có trọng số màu pixel đạo cụ chắc chắn (mask I co lại `Band`), cùng kiểu normalized convolution nhưng `σ` nhỏ (gợi ý 1% cạnh dài).
   - Với mỗi pixel `c` trong `Band`: `α_est = clip(⟨c − B, F − B⟩ / ‖F − B‖², 0, 1)` (chiếu màu lên đoạn `B→F`). Nếu `‖F − B‖` nhỏ hơn `HYBRID_J_MIN_CONTRAST` (đạo cụ cùng màu phông, vd. cánh sen trắng) → **giữ nguyên α của I** ở pixel đó và đếm số pixel này.
   - `α_prop_J = α_est` trong `Band`, giữ α của I ngoài `Band`; sau đó lọc nhẹ (guided filter bán kính nhỏ, gợi ý 2 px gốc) để khử răng cưa. Phần pixel có `α_est < 0.5` phải **thông liên thông 8 với phông ngoài** mới được hạ α (không đục lỗ giữa vật).
   - **Chốt an toàn:** mỗi đối tượng, tổng diện tích bị hạ từ `≥ 0.5` xuống `< 0.5` > `HYBRID_J_BAND_MAX_OBJ_RATIO` (gợi ý 0.05) → không áp cho đối tượng đó, ghi cảnh báo.
   - **Đo trước khi chốt `HYBRID_J_MIN_CONTRAST`** (ghi bảng vào RESULT): phân bố `‖F − B‖` dọc biên của (i) gỗ tối/bình tối giáp phông; (ii) cánh sen trắng/hồng nhạt (`09648`, `09616`), sỏi trắng trên mặt đôn (`09716`, `09717`), lá sen nhạt.

4. **Sửa J3 — lỗ kín thấy phông bên trong vật đặc.**
   - Trong bbox mỗi đối tượng **đặc**, ở độ phân giải gốc: ứng viên `H = (‖c − B‖ < HYBRID_J_HOLE_DELTA) & (gradient cục bộ thấp)` & nằm trong mask I. Thành phần liên thông 8 của `H` có diện tích ≥ `HYBRID_J_HOLE_MIN_PX` (gốc) → hạ `α` về 0 (viền lỗ dùng cùng phép chiếu `B→F` của mục 3).
   - Bước lấp lỗ của H (`HYBRID_H_HOLE_*`) giữ nguyên; bước này chạy **sau** và chỉ trên lỗ khớp màu phông.
   - **Đo trước khi chốt `HYBRID_J_HOLE_DELTA`, `HYBRID_J_HOLE_MIN_PX`**: phân bố `‖c − B‖` và gradient của (i) lỗ chạm thật (`09648` khung chạm dưới mặt bàn, `09601` khung chạm); (ii) vùng sáng thật trong đạo cụ: vệt sáng phản chiếu trên bình gốm, sỏi trắng, cánh sen trắng, mép gỗ sáng. Ngưỡng phải tách (i) khỏi (ii); không tách được → báo, đề xuất, **không** ép.
   - **Chốt an toàn:** tổng lỗ bỏ > `HYBRID_J_HOLE_MAX_OBJ_RATIO` (gợi ý 0.08) diện tích đối tượng → không áp, ghi cảnh báo.

5. **Phép đo lọt độc lập (thay vai trò chính của `leaks`).** Tính ở **độ phân giải gốc**, trên `α_prop` cuối cùng (I hoặc J), **không** dùng `tex`, `is_bg`, `is_shadow`, `flat_floor`, `edge_bg` hay luật sàn I; **không** có bước khử dải biên. Sau đó ánh xạ bbox sang khung 2K bằng phép đặt vị trí.
   - (a) **`bg_resid`**: pixel `α_prop ≥ 0.5`, `α_person ≤ 0.5`, `W_B` đủ, `‖c − B‖ < HYBRID_J_RESID_DELTA` và **thông liên thông 8 ra ngoài mask qua chính các pixel thoả điều kiện màu**. Thành phần ≥ 64 px (2K) ghi bbox 2K + diện tích; `resid_max_bbox`. *(Ngưỡng màu của phép đo phải là hằng riêng, chốt trước bằng số đo, không dùng chung hằng với mục 3/4.)*
   - (b) **`edge_offset`** (không dùng màu phông, để kiểm chéo mục 3): trên các đoạn biên giáp phông có mẫu, khoảng cách từ đường đồng mức `α_prop = 0.5` tới cạnh Canny gần nhất của ảnh gốc (Canny trên luma, ngưỡng cố định ghi trong RESULT). Ghi p50/p95 (px gốc và quy ra px 2K) mỗi ảnh.
   - (c) **`hole_resid`**: số lỗ khớp màu phông còn `α ≥ 0.5` bên trong bbox vật đặc, ≥ 16 px (2K), và tổng diện tích.
   - Chạy (a)(b)(c) cho cả cột `I` (từ đầu ra M0-01I) và `J`. Giữ `leaks` của I trong `metrics.json` để đối chiếu, nhưng không dùng làm điều kiện PASS.
   - `leaks.jpg` đổi thành vẽ khung đỏ quanh mọi thành phần `bg_resid` ≥ 64 px và khung vàng quanh `hole_resid`.

6. **Số đo** (cột `I | J` cho 12 ảnh phát triển, `I | J` cho 3 ảnh kiểm chéo mới): diện tích đạo cụ; `detail_loss_tex`, `detail_loss_all` (đã loại và raw, định nghĩa như I); `floor_leak_band`; `bg_outside_in_prop`; số px hạ α ở mục 3 và mục 4 mỗi đối tượng; số px biên giữ nguyên vì tương phản thấp; `resid_max_bbox`; `edge_offset` p50/p95; `hole_resid`; khe/ô trong suốt; cảnh báo chốt an toàn.

7. Giữ nguyên mọi thứ còn lại của I (mask 1024, L1–L4, `edge_bg`, bóng sàn, lấp lỗ, open-close) và toàn bộ phần sau mask (cạnh cắt, vị trí, `z`/`r`, bokeh, LBM `B_t64` 1 bước seed 42, quotient, bóng tiếp xúc, light wrap, nạp LBM streaming).

8. **Không chỉnh hằng theo 3 ảnh kiểm chéo mới.** Mọi hằng chốt trên 12 ảnh phát triển. Chốt xong mới chạy 3 ảnh kiểm chéo, không sửa gì theo kết quả của chúng.

9. Type hints; thông báo tiếng Việt; không đọc ảnh > 8-bit bằng Pillow; không lệnh quét đĩa; không `shell=True`; worker offline + socket blocker + đo `ri_phys_footprint` + 0 PID sót. Bước mục 3–5 chạy ở độ phân giải gốc: dùng `float32`, xử lý theo bbox đối tượng (không cấp phát nhiều mảng `4672×7008×3 float64`); ghi thời gian và đỉnh RAM của bước này.

10. **Sửa J5 — tờ cắt.** Mỗi ô trong `crops.jpg`/`holdout_crops.jpg` rộng ≥ 360 px; vùng cao/hẹp thì tách thành 2 ô. Vùng bắt buộc: 10 vùng của I (sửa toạ độ `09601` cho đủ rộng) + góc trên-trái mặt bàn `09601` (2K quanh `[40,1180,200,1290]`) + mép trái chân bàn `09601` (2K quanh `[0,1600,160,2048]`) + khung chạm `09601` và `09648`. Toạ độ phải kiểm lại trên khung 2K thật của từng ảnh trước khi khoá.

11. **Phạm vi:** làm đúng danh sách này. Việc người dùng giao thêm trực tiếp → ghi ở mục 2 và 8 RESULT ("người dùng yêu cầu thêm"). Ý tưởng tự đề xuất → chỉ ghi mục 8.

## Dữ liệu
- **12 ảnh phát triển** × `Nền/12.jpg`: 9 ảnh phát triển của I (`PWD09579`, `Người đứng/PWD09716`, `PWD09648`, `PWD09667`, `PWD09671`, `PWD09669`, `PWD09600`, `PWD09601`, `PWD09635`) + 3 ảnh kiểm chéo của I (`Người đứng/PWD09720`, `Người đứng/PWD09717`, `PWD09616`). Mask người có sẵn: `tools/m0_01b_out/`, `tools/m0_01c_out/`, `tools/m0_01h_out/birefnet/`, `tools/m0_01i_out/birefnet/` (chỉ đọc).
- **3 ảnh kiểm chéo mới** (chưa dùng ở M0-01…M0-01I): chọn trong `/Users/phuthanh/HINHANH/26.10 Stu Win/` (gồm `Người đứng/`; `PWD09718`, `PWD09719` chưa dùng), ưu tiên theo thứ tự:
  1. đôn/bàn gỗ tối **giáp phông sáng** trên một đoạn biên dài (đúng loại J2);
  2. có **khung chạm/lỗ hở thấy phông** (đúng loại J3);
  3. có đạo cụ **sáng gần màu phông** sát biên đạo cụ (sen trắng, sỏi trắng, vải sáng) — để kiểm mục 3 không ăn nhầm.
  - Xem ảnh thu nhỏ để chọn; **ghi tên 3 ảnh + lý do vào RESULT trước khi chạy J trên chúng**. Không đủ loại → chọn gần nhất, ghi rõ.
- Mask người cho 3 ảnh mới: `tools/poc_birefnet_mask.py` **không sửa mã** (`--samples <3 ảnh> --dtypes fp32 --out-dir tools/m0_01j_out/birefnet`).
- Cột `I` cho 3 ảnh mới: chạy `--prop-mask-source hybrid_i` (hằng I giữ nguyên) vào `tools/m0_01j_out/holdout_i_ref/`.

## Đầu ra `tools/m0_01j_out/` (gitignore)
- `<ảnh>_x_12/` như I (chạy `--prop-mask-source hybrid_j`), thêm `alpha_prop_hybrid_j.png`, `bg_field.jpg` (ảnh `B` + `W_B`), `band_holes.jpg` (dải biên tô xanh, pixel hạ α tô đỏ, lỗ bỏ tô vàng, pixel giữ vì tương phản thấp tô tím), `leaks.jpg` (theo mục 5), `compare.jpg` (4 ô: overlay J | `quotient_bokeh_2k` E | I | J).
- `crops.jpg` (`E | I | J`), `holdout_crops.jpg` (`I | J`), `summary.json`, `contact.jpg` (15 ảnh J, nhãn nhóm rõ).

## File được phép tạo/sửa
- `tools/poc_sam_props.py`, `tools/poc_common.py`, `tools/poc_lbm_relight.py` (các chế độ cũ chạy y như cũ)
- `tests/unit/test_m0_01j_band_holes.py` (mới); test cũ chỉ sửa nếu đổi chữ ký hàm, phải vẫn xanh
- `.gitignore` (thêm `tools/m0_01j_out/`), `tools/m0_01j_out/`, `.ai-handoff/RESULT.md` (ghi đè)

## File không được sửa
Mọi `*.md` tài liệu, `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`, `.ai-handoff/archive/`; `pyproject.toml`, `uv.lock`; ảnh nguồn; `tools/m0_01*_out/` cũ (chỉ đọc); `tools/poc_birefnet_mask.py` (chỉ chạy); toàn bộ `/Users/phuthanh/LLMLocalAI/` (chỉ đọc). Không tạo `src/`. Không tải gì từ mạng.

## Tests phải chạy
- `.venv/bin/ruff check tools tests`
- `.venv/bin/python -m unittest discover -s tests -v`
- Unit test tối thiểu (ảnh/mặt nạ giả lập, không cần model):
  - `B(x)`: phông có gradient sáng dần → `B` bám đúng; vùng xa phông → `W_B` thấp, mục 3/4 không áp;
  - tinh chỉnh biên: thanh gỗ tối trên phông sáng, mask nhị phân lấn 15 px ra phông → sau J, `α = 0.5` cách mép thật ≤ 2 px; mask **hụt** vào gỗ 5 px → không bị khoét thêm (dải chỉ hạ α ở pixel giống phông); đạo cụ trắng trên phông trắng (`‖F − B‖` thấp) → giữ nguyên α của I; pixel giống phông bị kẹp kín giữa vật → không hạ (không thông ra ngoài);
  - chốt an toàn dải 5% và lỗ 8%: kích hoạt → không áp, có cảnh báo;
  - lỗ: khung chạm có lỗ màu phông → lỗ trong suốt; vệt sáng phản chiếu trắng trên bình tối (gradient cao/nhỏ hơn ngưỡng) → giữ;
  - `bg_resid`: mặt nạ giả có viền phông 6×400 px nối ra ngoài → được ghi; vệt sáng kín bên trong → không; không dùng `tex`/`is_bg` (kiểm bằng cách đặt các bản đồ đó toàn `False` mà kết quả không đổi);
  - `edge_offset`: biên lệch 10 px khỏi cạnh Canny → p50 ≈ 10;
  - `heuristic`/`sam`/`hybrid`/`hybrid_h`/`hybrid_i` bit-exact E/F/G/H/I (mock SAM);
  - quét mã: không `shell=True`, không quét đĩa;
  - test M0-01…M0-01I cũ vẫn xanh.
- Chạy thật 12 + 3 ảnh (Photoshop đã đóng); lệnh dài > 2 phút chạy nền, không để tiến trình mồ côi.

## Điều kiện PASS (Claude kiểm lại)
- `ruff` sạch; unittest xanh; Claude chạy lại được ≥ 1 ảnh, mask trùng bit hoặc số cùng bậc.
- Đỉnh `ri_phys_footprint`: SAM, BiRefNet, LBM đều ≤ 9.5 GB (số thật); bước tinh chỉnh gốc ghi đỉnh RAM và thời gian; offline.
- **12 ảnh phát triển:**
  - `resid_max_bbox` J < `30×30` px (2K) ở mọi ảnh — gồm góc mặt bàn và mép trái chân bàn `09601`;
  - `edge_offset` p95 của J ≤ 2 px (2K) trên đoạn biên giáp phông, ở mọi ảnh có đạo cụ giáp phông; ghi cả số của I để so;
  - `hole_resid` J = 0 lỗ ≥ 16 px (2K) ở `09648` và `09601`;
  - `detail_loss_tex` J ≤ 0.5%, `detail_loss_all` J ≤ 2% (bản đã loại); raw không tăng quá 0.3 điểm so với I;
  - `floor_leak_band`, `bg_outside_in_prop`, khe/ô trong suốt: không xấu hơn I quá 1 điểm % / 5 px;
  - không mất nguyên bông hoa, cành, lá, sỏi, đợt gỗ nào so với I; cánh sen trắng sát biên (`09616`, `09648`) không bị khuyết thêm so với I (nhìn `crops.jpg`);
  - `09716` vẫn `p3_horizon`; `09667`, `09671`, `09669` y như M0-01E (`max_diff = 0`).
- **3 ảnh kiểm chéo mới:** `resid_max_bbox` J < `30×30` px; `edge_offset` p95 ≤ 2 px (2K); không mất nguyên một bông hoa/cành/sỏi; báo thật mọi lỗi kèm `holdout_crops.jpg` + `leaks.jpg`. Lỗi ở ảnh kiểm chéo **không sửa trong task này** — chỉ báo.
- Mọi việc thêm ngoài danh sách ghi rõ nguồn; 0 PID sót; `git status` chỉ có file trong danh sách; `LLMLocalAI/` không đổi.
- Người dùng chấm `crops.jpg`, `holdout_crops.jpg`, `contact.jpg` là bước quyết định cuối.

## Báo cáo bắt buộc (`.ai-handoff/RESULT.md`)
1. Task ID, trạng thái, lệnh chạy lại (12 phát triển + 3 kiểm chéo + BiRefNet + cột I cho ảnh mới).
2. File đã tạo/sửa; việc thêm do người dùng yêu cầu (nếu có).
3. Bảng đo trước khi chốt ngưỡng (mục 3, 4, 5a); hằng `HYBRID_J_*` đã chốt + lý do.
4. Bảng worker SAM (15 ảnh) + bảng bước tinh chỉnh gốc (thời gian, đỉnh RAM, px hạ α ở dải/lỗ mỗi đối tượng, px giữ vì tương phản thấp, cảnh báo). Bảng BiRefNet 3 ảnh mới.
5. Bảng `I | J` (12 ảnh phát triển) và `I | J` (3 ảnh kiểm chéo mới): mọi số đo ở mục 6; danh sách thành phần `bg_resid` ≥ 64 px và `hole_resid` (bbox 2K) cho cả I và J.
6. Bảng vị trí + `z`/`r` và bảng LBM (15 ảnh).
7. Đường dẫn `compare.jpg`, `band_holes.jpg`, `bg_field.jpg`, `leaks.jpg`, `crops.jpg`, `holdout_crops.jpg`, `contact.jpg`; tên 3 ảnh kiểm chéo + lý do; chi tiết thừa/hụt còn thấy (toạ độ từ `bg_resid`/`hole_resid`, không ước lượng bằng mắt).
8. ruff/unittest; 0 PID sót; `git status`; vấn đề cần Claude/người dùng quyết (gồm ý tưởng ngoài phạm vi và ghi nhận về luật sàn `HYBRID_I_FLOOR_*`).

Dừng sau khi ghi RESULT.md. Không commit, không sửa tài liệu, không nhận task kế.
