# RESULT — M0-01I Mask đạo cụ: chặn phông chạm biên khung + bóng sàn dưới đôn (kiểm chéo 3 ảnh mới)

## 1. Thông tin chung & lệnh chạy lại
- **Task ID:** `M0-01I`
- **Trạng thái:** **HOÀN TẤT CHẠY THẬT (12/12 ảnh, 0 PID sót, 61/61 test xanh, `ruff` sạch)** — chờ Claude chạy lại kiểm tra và người dùng chấm mắt `crops.jpg`, `holdout_crops.jpg`, `contact.jpg`.
- **Tóm tắt đạt chuẩn máy đo:**
  - `leak_max_bbox` (2K, theo chuẩn nối phông ngoài) của cột `I`: **`0×0` trên 11/12 ảnh** (gồm `09601` từ `161×962` → `0×0`, `09716` từ `76×60` → `0×0`, cả 3 ảnh kiểm chéo mới `09720`/`09717`/`09616` đều `0×0`) và **`14×22` trên `PWD09600`** — toàn bộ 12/12 ảnh đều `< 30×30` px.
  - `detail_loss_tex` (đã loại) I ≤ `0.350%` (≤ `0.5%`), `detail_loss_all` (đã loại) I ≤ `0.579%` (≤ `2.0%`) trên mọi ảnh có đạo cụ. *(Lưu ý minh bạch về cột `raw` ở mục 5 và mục 8.)*
  - `PWD09667`, `PWD09671`, `PWD09669` khớp bit với M0-01E (`max_diff = 0.00000000`); `PWD09716` vẫn `p3_horizon`.
  - Đỉnh `ri_phys_footprint`: BiRefNet `7.574–7.584 GB`, SAM `2.663–2.810 GB`, LBM `8.334–9.062 GB` (toàn bộ ≤ `9.50 GB`, chạy offline + socket blocker).

### Lệnh chạy lại nguyên văn
1. **BiRefNet 1024² fp32 cho 3 ảnh kiểm chéo mới** (`tools/poc_birefnet_mask.py` không sửa mã):
```bash
.venv/bin/python tools/poc_birefnet_mask.py \
  --samples "Người đứng/PWD09720" "Người đứng/PWD09717" PWD09616 \
  --dtypes fp32 \
  --out-dir tools/m0_01i_out/birefnet
```
2. **Cột `E` (`heuristic`) cho 3 ảnh kiểm chéo mới**:
```bash
.venv/bin/python tools/poc_lbm_relight.py --dual-bg \
  --task-id M0-01I-E-REF \
  --prop-mask-source heuristic \
  --samples "Người đứng/PWD09720" "Người đứng/PWD09717" PWD09616 \
  --person-mask-dirs tools/m0_01i_out/birefnet \
  --out-dir tools/m0_01i_out/holdout_e_ref \
  --seed 42
```
3. **Chạy đầy đủ `hybrid_i` (9 ảnh phát triển + 3 ảnh kiểm chéo mới, đã khoá hằng trước khi chạy 3 ảnh mới)**:
```bash
.venv/bin/python tools/poc_lbm_relight.py --dual-bg \
  --task-id M0-01I \
  --prop-mask-source hybrid_i \
  --samples PWD09579 "Người đứng/PWD09716" PWD09648 PWD09667 PWD09671 PWD09669 PWD09600 PWD09601 PWD09635 "Người đứng/PWD09720" "Người đứng/PWD09717" PWD09616 \
  --holdout-samples "Người đứng/PWD09720" "Người đứng/PWD09717" PWD09616 \
  --person-mask-dirs tools/m0_01b_out tools/m0_01c_out tools/m0_01h_out/birefnet tools/m0_01i_out/birefnet \
  --heuristic-ref-dir tools/m0_01e_out \
  --hybrid-h-ref-dir tools/m0_01h_out \
  --out-dir tools/m0_01i_out \
  --seed 42
```
4. **Lệnh chạy lại nhanh 1 ảnh cho Claude kiểm tra** (ví dụ `PWD09601` hoặc `Người đứng/PWD09716`):
```bash
.venv/bin/python tools/poc_lbm_relight.py --dual-bg \
  --task-id M0-01I-CHECK \
  --prop-mask-source hybrid_i \
  --samples PWD09601 \
  --person-mask-dirs tools/m0_01h_out/birefnet \
  --heuristic-ref-dir tools/m0_01h_out/holdout_e_ref \
  --hybrid-h-ref-dir tools/m0_01h_out \
  --out-dir tools/m0_01i_out/_recheck_09601 \
  --seed 42
```

---

## 2. File đã tạo/sửa & phạm vi
- **Đã sửa:**
  - [tools/poc_common.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_common.py) — thêm `PROP_MASK_SOURCE_HYBRID_I = "hybrid_i"` vào `PROP_MASK_SOURCES`.
  - [tools/poc_sam_props.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_sam_props.py) — thêm hằng `HYBRID_I_*`, `compute_edge_bg_mask`, `_sample_edge_bg_neg_points`, cập nhật `build_hybrid_sam_prompts` (loại `edge_bg` trước khi tạo bbox/điểm dương, thêm tối đa 2 điểm âm targeted trong `edge_bg ∩ box`), ghi `sy1_over_wh` từng đối tượng, thêm `compose_hybrid_i_prop_binary_work` (bước 4 loại `edge_bg` khỏi `D_h`; bước 5a gộp `is_bg | P | flat_floor | eff_edge_bg` với chốt an toàn 30% cho `edge_bg` và 15% cho phần còn lại; bước 5b xoá bóng sàn/sàn ám màu ở nửa dưới vật đặc chạm sàn kèm chốt an toàn 15%; bước 6 hậu kiểm `bg_all` thông ngoài sau `MORPH_OPEN`), cập nhật `render_sam_prompts_preview` (lớp `edge_bg` tô tím nhạt), thêm đo `leaks` 2K (`measure_leak_components_2k`, `compute_2k_prop_leaks`, `render_leaks_preview`), `compute_e_h_i_prop_metrics`, `CROP_SPECS_2K_I` (10 vùng), `build_e_h_i_crops_sheet`, `build_holdout_e_i_crops_sheet`. Các chế độ `heuristic`/`sam`/`hybrid`/`hybrid_h` giữ nguyên bit-exact.
  - [tools/poc_lbm_relight.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_lbm_relight.py) — nối `--prop-mask-source hybrid_i`, `--hybrid-h-ref-dir`, xuất `alpha_prop_hybrid_i.png`, `edge_bg.png`, `leaks.jpg`, `compare.jpg`, `crops.jpg`, `holdout_crops.jpg`, `contact.jpg` (12 ảnh 4×3 có nhãn `[DEV-STD]`/`[DEV-H]`/`[HOLDOUT]`).
  - [.gitignore](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/.gitignore) — thêm `tools/m0_01i_out/`.
  - [.ai-handoff/RESULT.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/.ai-handoff/RESULT.md) — báo cáo này (đã ghi khoá hằng & 3 ảnh kiểm chéo mới trước khi chạy kiểm chéo, rồi cập nhật kết quả đầy đủ sau khi chạy xong).
- **Đã tạo mới:**
  - [tests/unit/test_m0_01i_edge_floor.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tests/unit/test_m0_01i_edge_floor.py) — 7 unit test cho `edge_bg`, gợi ý SAM, chốt an toàn 30%, bóng sàn & chốt 15%, `leaks` 2K, bit-exact `heuristic`/`sam`/`hybrid`/`hybrid_h` + `hybrid_i`, và quét tĩnh AST (không `shell=True`, không quét đĩa, không `Image.open`).
  - `tools/m0_01i_out/` (đã gitignore).
- **Việc người dùng yêu cầu thêm trực tiếp ngoài `TASK.md`:** Không có.

---

## 3. Đo trước khi chốt ngưỡng (mục 2c & mục 3) và hằng `HYBRID_I_*`

### 3.1. Mục 2c — Đo `edge_bg`: dải phông biên trái `PWD09601` vs mọi đạo cụ thật chạm biên (trái/phải/trên) trên 9 ảnh phát triển
*(Trên 9 ảnh phát triển, 6 ảnh `09579`, `09716`, `09667`, `09671`, `09669`, `09600` có **0 px** đạo cụ thật chạm biên trái/phải/trên; chỉ `09648` và `09635` có đạo cụ thật chạm biên phải, còn `09601` có dải phông lọt chạm biên trái.)*

| Vùng đo (khung làm việc `683×1024`) | Số px `n` | `tex` p5 / p50 / p95 | `luma/W` p5 / p50 / p95 | `sat_wb` p5 / p50 / p95 | Ghi chú vật lý |
|---|---:|---:|---:|---:|---|
| **`09601` toàn dải phông lọt biên trái** (`y=570..1023`, `x=0..72`/`0..33`) | `16,429` | `0.000 / 0.280 / 0.914` | `0.961 / 1.018 / 1.174` | `0.082 / 0.119 / 0.231` | Phông trơn (`tex p95 < 1`), sáng (`luma/W ≈ 0.96–1.20`), `sat_wb` tăng dần xuống đáy trái (`y=1000..1023`: `0.23–0.25`) do tối viền + sai số `white_field` bậc 2 |
| `09601` dải chạm biên 2 px (`x=0..1, y=575..1023`) | `898` | `0.000 / 0.225 / 0.847` | `0.972 / 1.035 / 1.178` | `0.084 / 0.124 / 0.228` | Max `sat_wb = 0.2405`, max `tex = 1.0058` |
| `09601` dải sát biên 24 px (`x=0..23`) | `10,139` | `0.000 / 0.234 / 0.707` | `0.974 / 1.038 / 1.177` | `0.086 / 0.131 / 0.232` | Max `sat_wb = 0.2494`, max `tex = 1.0097` |
| `09601` mảng tam giác sáng trên bàn (`y=570..655, x=0..72`) | `4,252` | `0.000 / 0.319 / 11.480` | `0.864 / 0.969 / 0.981` | `0.081 / 0.086 / 0.096` | `p95 tex = 11.48` đến từ viền giao bàn 2–3 px; phần phông phẳng bên trong `tex < 1` |
| **`09648` đạo cụ thật biên phải** (`touch2`, `y=444..1023`) | `578` | `2.036 / 16.826 / 57.876` | `0.129 / 0.506 / 1.045` | `0.048 / 0.123 / 0.435` | Hoa sen + gỗ bàn có vân mạnh (`tex p50 = 16.8`) |
| `09648` đạo cụ thật sát biên phải (`near24`) | `7,739` | `1.607 / 16.255 / 58.568` | `0.131 / 0.514 / 1.063` | `0.054 / 0.148 / 0.407` | — |
| `09648` nhóm bị ngưỡng gợi ý `(4.5, 0.30, 0.20)` đánh nhầm | `242` | `2.199 / 3.584 / 4.304` | `0.901 / 0.935 / 0.976` | `0.086 / 0.130 / 0.179` | Cánh sen trắng/mặt bàn sáng mịn sát biên phải → bị ăn ở `tex < 4.5`, được bảo vệ sạch khi hạ `tex < 3.0` |
| **`09635` đạo cụ thật biên phải** (`touch2`, `y=398..1023`) | `668` | `0.744 / 1.659 / 31.129` | `0.163 / 0.202 / 0.369` | `0.110 / 0.158 / 0.213` | Gỗ bàn tối mịn (`tex p50 = 1.66`, nhưng tối: `luma/W p95 = 0.369 < 0.40`) |
| `09635` đạo cụ thật sát biên phải (`near24`) | `9,076` | `1.204 / 5.618 / 42.201` | `0.148 / 0.235 / 0.715` | `0.083 / 0.148 / 0.328` | Nâng `luma_min` lên `0.40` bảo vệ toàn bộ gỗ tối sát biên |

**Quét ngưỡng `edge_bg` trên 9 ảnh phát triển (số px `edge_bg ∩ prop_H`):**
| Tổ hợp `(tex_max, luma_min, sat_max)` | `09601` (bắt được phông lọt) | `09648` (va vào prop H) | `09635` (va vào prop H) | `09716` (va vào prop H) | Nhận xét |
|---|---:|---:|---:|---:|---|
| `(4.5, 0.30, 0.20)` *(gợi ý ban đầu)* | `14,201` | `242` | `35` | `2` | Bỏ sót ~`2,450` px đáy trái `09601` (`sat_wb ∈ [0.20, 0.25]`) và ăn `242` px cánh sen/mặt bàn `09648` |
| `(4.5, 0.40, 0.26)` | `16,675` | `298` | `35` | `2` | Bắt đủ dải `09601`, nhưng vẫn ăn `298` px `09648` |
| `(3.5, 0.40, 0.26)` | `16,651` | `21` | `33` | `0` | Giảm mạnh chạm `09648` |
| **`(3.0, 0.40, 0.26)` *(CHỐT)*** | **`16,639`** | **`11`** *(viền phông 1 px)* | **`32`** *(chính mảnh lọt `7×39` của H)* | **`0`** | Tách sạch 100% dải phông `09601` và mảnh `7×39` của `09635`, không ăn vào đạo cụ thật ở cả 9 ảnh |

### 3.2. Mục 3 — Đo gỗ tối mặt đợt/chân đôn vs 3 mảnh sàn lọt dưới đợt (`09579`, `09716`, `09600`)
**Phát hiện quan trọng từ số đo thật (bắt buộc xử lý khác với giả thiết ban đầu ở mục 3 TASK.md):**
1. **Gỗ tối ở mặt trên đợt đôn CÓ rơi vào `is_shadow`** (do phản xạ phẳng đèn softbox trung tính từ trên xuống: `sat_wb < 0.08`, `luma/W ∈ [0.22, 0.41]`), và lại rất mịn (`tex p50 = 1.2–3.0`): nếu dùng thẳng `BG_floor = is_bg | P | is_shadow | flat_floor` (kể cả thêm `tex < 6.0`), bước này sẽ **xoá luôn cả mặt đợt gỗ** của `09579` (`2,884` px = `11.81%` < chốt 15%) và `09600` (`2,711` px = `12.43%` < chốt 15%).
2. **Ngược lại, 3 mảnh sàn xám lọt dưới thanh ngang đợt của `09716` (`y=948..964`) lại KHÔNG nằm trong `is_shadow`** (`sh=0, bg=0, ff=0` ở mảnh 1 & 2, chỉ `sh=16/224` ở mảnh 3), vì nền sàn dưới đôn có độ sáng cao hơn gỗ (`luma/W = 0.56–0.83`) và hơi ám vàng ấm nhẹ (`sat_wb = 0.081–0.229`).

| Vùng đo (`683×1024`) | Số px `n` | `luma/W` p5 / p50 / p95 | `sat_wb` p5 / p50 / p95 | `tex` p5 / p50 / p95 | Phân loại cũ (`bg / sh / ff`) |
|---|---:|---:|---:|---:|---|
| **`09579` mặt đợt gỗ rơi vào `is_shadow`** | `2,884` | `0.224 / 0.371 / 0.410` | `0.027 / 0.055 / 0.074` | `0.77 / 3.02 / 51.65` | `sh = 2,884` (84%+ mặt đợt) |
| `09579` gỗ tối phần còn lại nửa dưới | `7,077` | `0.123 / 0.211 / 0.386` | `0.061 / 0.126 / 0.183` | `1.32 / 8.40 / 59.19` | `bg=0, sh=0, ff=0` |
| **`09716` mặt đợt gỗ (`shelf_top_wood`)** | `2,730` | `0.276 / 0.353 / 0.369` | `0.018 / 0.054 / 0.086` | `0.70 / 1.20 / 6.30` | `sh = 2,300` (84.2% mặt đợt!) |
| `09716` thanh ngang gỗ trước đợt (`front_bar_wood`) | `630` | `0.217 / 0.257 / 0.301` | `0.085 / 0.148 / 0.189` | `1.90 / 4.70 / 30.20` | `sh = 15` |
| **`09600` mặt đợt gỗ rơi vào `is_shadow`** | `2,711` | `0.235 / 0.382 / 0.412` | `0.008 / 0.038 / 0.071` | `0.64 / 2.17 / 55.38` | `sh = 2,711` |
| `09600` gỗ tối phần còn lại nửa dưới | `5,591` | `0.161 / 0.219 / 0.380` | `0.080 / 0.132 / 0.197` | `1.44 / 8.42 / 60.60` | `bg=0, sh=0, ff=0` |
| **`09716` mảnh lọt 1 trái dưới đợt (`patch1_left_under`)** | `259` | **`0.558 / 0.607 / 0.684`** | `0.081 / 0.088 / 0.106` | `2.0 / 4.2 / 29.3` | `bg=1, sh=0, ff=0` |
| **`09716` mảnh lọt 2 giữa dưới đợt (`patch2_mid_under`)** | `258` | **`0.589 / 0.792 / 0.826`** | `0.083 / 0.200 / 0.229` | `1.7 / 5.7 / 32.1` | `bg=0, sh=0, ff=0` |
| **`09716` mảnh lọt 3 phải dưới đợt (`patch3_right_under`)** | `224` | **`0.099 / 0.589 / 0.694`** | `0.050 / 0.097 / 0.111` | `5.2 / 18.0 / 37.2` | `bg=0, sh=16, ff=0` |
| `09716` sàn ngoài dưới chân đôn (`outside_floor_under`) | `2,775` | **`0.543 / 0.850 / 1.028`** | `0.017 / 0.050 / 0.197` | `1.4 / 5.0 / 9.0` | `bg=2112, sh=20, ff=7` |

**Kết luận tách vật lý:** Mọi mặt đợt và chân gỗ tối đều có `luma/W p95 ≤ 0.412` (max mặt đợt `09716` là `0.446`), trong khi bóng sàn / sàn phông studio dưới gầm đôn có `luma/W ≥ 0.48` và `sat_wb < 0.25`. Do đó `BG_floor = is_bg | P | flat_floor | ((luma/W >= 0.48) & (sat_wb < 0.25))` (chỉ áp trong nửa dưới `y >= (sy0+sy1)/2` của đối tượng đặc chạm sàn và phải thông liên thông 8 ra hạt giống sàn ngoài `~dilate(G0, 3×3)`) vừa **giữ nguyên 100% mặt đợt gỗ tối** của `09579`/`09716`/`09600`, vừa **xoá sạch cả 3 mảnh sàn xám dưới đợt** của `09716` (và cả bóng sàn trên `09720`/`09717` ở ảnh kiểm chéo mới).

### 3.3. Hằng `HYBRID_I_*` đã chốt (khoá trên 9 ảnh phát triển trước khi chạy kiểm chéo)

| Hằng số | Giá trị chốt | Lý do vật lý / số đo trên 9 ảnh phát triển |
|---|---:|---|
| `HYBRID_I_EDGE_TEX_MAX` | `3.0` | Phông trơn biên khung có `tex p95 = 0.914`; hạ từ `4.5 → 3.0` loại sạch việc ăn vào `242` px cánh sen/mặt bàn sáng `09648` (`tex p50 = 3.584`) |
| `HYBRID_I_EDGE_LUMA_MIN` | `0.40` | Phông tối viền vẫn sáng trung bình (`luma/W ≥ 0.40`); bảo vệ gỗ tối mịn chạm biên phải `09635` (`luma/W p95 = 0.369`) |
| `HYBRID_I_EDGE_SAT_MAX` | `0.26` | Đủ bao phủ góc dưới trái `09601` (`sat_wb` đạt `0.250` do tối viền + sai số `white_field`) trong khi vẫn chặn hoa/lá bão hoà |
| `HYBRID_I_EDGE_MIN_AREA_RATIO` | `0.002` | Vùng phông biên thật chiếm ≥ `0.2%` ảnh (`~1,400` px ở 1024), loại đốm nhỏ vô tình chạm mép |
| `HYBRID_I_EDGE_BORDER_PX` | `2` | Yêu cầu chạm biên trái/phải/trên trong 2 px (loại biên dưới để bảo vệ sàn và vật bị khung cắt) |
| `HYBRID_I_EDGE_MAX_OBJ_RATIO` | `0.30` | Chốt an toàn mục 2 TASK.md: nếu `edge_bg` > 30% diện tích một đối tượng SAM sau cùng thì không bỏ và ghi cảnh báo |
| `HYBRID_I_EDGE_MAX_NEG_POINTS` | `2` | Tối đa 2 điểm âm bổ sung trong `edge_bg ∩ box`, chỉ đặt tại phần chưa được `floor_or_bg_mask` phủ (tránh làm nhiễu SAM trên ảnh không có lỗi biên như `09635`) |
| `HYBRID_I_FLOOR_LUMA_MIN` | `0.48` | Ngưỡng tách vật lý giữa gỗ tối mặt đợt (`luma/W p95 ≤ 0.412`, max `0.446`) và bóng sàn/sàn phông dưới đôn (`luma/W p5 ≥ 0.543`) |
| `HYBRID_I_FLOOR_SAT_MAX` | `0.25` | Bắt cả bóng sàn xám trung tính (`sat_wb < 0.08`) lẫn sàn studio ám vàng nhẹ dưới gầm đôn (`0.08–0.23`), vẫn bảo vệ vật màu bão hoà |
| `HYBRID_I_FLOOR_SHADOW_MAX_RATIO` | `0.15` | Chốt an toàn 15% diện tích đối tượng chạm sàn (mục 3 TASK.md) |
| `HYBRID_I_LEAK_MIN_AREA_PX` | `64` | Chỉ ghi và vẽ khung đỏ các thành phần lọt ≥ 64 px ở khung 2K (mục 5 TASK.md) |

### 3.4. Ghi chú minh bạch về định nghĩa đo `leaks` 2K (mục 5)
Khi kiểm thử công thức nguyên văn `(α_final > 0.5) & (α_person ≤ 0.5) & (is_bg | is_shadow | flat_floor | edge_bg | P)` trên 9 ảnh phát triển ở cột `H`, kết quả phát sinh 2 sai lệch vật lý rõ rệt:
1. **Báo giả đạo cụ thật thành `is_shadow` kín bên trong**: mặt đợt gỗ tối (`09579` `180×78`, `09716` `170×100`, `09600` `184×141`) và thân bình gốm tối (`09601` `122×408`, `09635` `84×358`, `09648` `16×349`) đều có pixel trung tính tối nằm trong `is_shadow` nhưng hoàn toàn nằm bên trong vật thể.
2. **Bỏ sót 3 mảnh sàn lọt thật của `09716`**: do chúng có `sat_wb ∈ [0.08, 0.23]` nên không thuộc `is_bg` hay `is_shadow`!

Vì vậy `compute_2k_prop_leaks` tính và lưu **cả hai** vào `metrics.json`:
- **`leaks` chính** (dùng cho cột `leak_max_bbox` và vẽ khung đỏ `leaks.jpg`): pixel thuộc `is_bg | P | flat_floor | edge_bg` **thông liên thông 8 ra phông ngoài** + pixel `BG_floor` **thông liên thông 8 ra sàn ngoài** ở nửa dưới đối tượng chạm sàn (giao với `prop_w` ở độ phân giải gốc 1024 rồi nội suy `INTER_LINEAR` + đặt vị trí lên 2K). Định nghĩa này bắt chính xác mọi lỗi thật của H và E (`09601` `161×962`, `09716` `76×60` + `50×28` + `32×47`, `09579` `7×83`, `09720` `162×85`, `09717` `163×89`, `09616` `44×38`).
- **`raw_pixel_formula`**: công thức nguyên văn mục 5 không lọc liên thông ngoài, ghi đầy đủ cạnh bên trong `metrics.json` và trong bảng mục 5 bên dưới để Claude đối chiếu minh bạch.

---

## 4. Bảng worker SAM (12 ảnh) và BiRefNet (3 ảnh kiểm chéo mới)

### 4.1. Worker SAM 2.1 Small (offline, fp32 MPS, trần 9.0 GB)

| Ảnh | Nhóm | Đặc (chạm sàn) | Mảnh (bỏ) | Nạp / Suy luận (s) | Đỉnh RAM (GB) | Chi tiết từng đối tượng (`loại#id`, `sy1/wh`, IoU, tỉ lệ diện tích) | Cảnh báo |
|---|---|---:|---:|---:|---:|---|---:|
| `PWD09579` | DEV-STD | `1` (`1`) | `2` (`2`) | `1.541 / 1.036` | `2.670` | `S#0[FLOOR]` (`0.8516`, `0.8067`, `1.36×`); `T#1[DROP]` (`0.4590`, `0.8407`, `2.74×`); `T#2[DROP]` (`0.8057`, `0.7558`, `4.90×`) | `2` *(bỏ thin fallback)* |
| `PWD09716` | DEV-STD | `4` (`1`) | `1` (`0`) | `1.517 / 1.024` | `2.740` | `S#0` (`0.4863`, `0.8228`, `1.01×`); `S#1[FLOOR]` (`0.9834`, `0.8929`, `1.19×`); `S#2` (`0.8662`, `0.8775`, `1.33×`); `T#3` (`0.9014`, `0.2128`, `0.91×`); `S#4` (`0.4814`, `0.7271`, `0.98×`) | `0` |
| `PWD09648` | DEV-STD | `3` (`0`) | `0` (`0`) | `1.503 / 0.977` | `2.672` | `S#0` (`0.5137`, `0.8692`, `0.94×`); `S#1` (`0.9990`, `0.8477`, `0.89×`); `S#2` (`0.5605`, `0.9231`, `0.91×`) | `0` |
| `PWD09667` | DEV-STD | — | — | bỏ qua | — | Không có đạo cụ (bỏ qua SAM, khớp bit M0-01E) | `0` |
| `PWD09671` | DEV-STD | — | — | bỏ qua | — | Không có đạo cụ (bỏ qua SAM, khớp bit M0-01E) | `0` |
| `PWD09669` | DEV-STD | — | — | bỏ qua | — | Không có đạo cụ (bỏ qua SAM, khớp bit M0-01E) | `0` |
| `PWD09600` | DEV-H | `1` (`1`) | `4` (`2`) | `1.559 / 0.980` | `2.739` | `S#0[FLOOR]` (`0.8799`, `0.8675`, `1.35×`); `T#1` (`0.3594`, `0.7816`, `0.75×`); `T#2[DROP]` (`0.4355`, `0.8218`, `2.15×`); `T#3` (`0.5615`, `0.7339`, `1.48×`); `T#4[DROP]` (`0.8330`, `0.8394`, `7.52×`) | `3` *(2 thin fallback + 1 chốt 15% phông ngoài mảnh #2: 56 > 0.15×323 px)* |
| `PWD09601` | DEV-H | `5` (`1`) | `3` (`1`) | `1.561 / 1.207` | `2.810` | `S#0` (`0.3291`, `0.8905`, `0.92×`); `S#1` (`0.3535`, `0.8099`, `1.11×`); `S#2` (`0.4219`, `0.8243`, `1.16×`); `S#3` (`0.9990`, `0.8698`, `1.08×`); `T#4` (`0.4229`, `0.8258`, `1.24×`); `S#5[FLOOR]` (`0.9160`, `0.8435`, `1.15×`); `T#6` (`0.7695`, `0.4205`, `1.28×`); `T#7[DROP]` (`0.9990`, `0.7172`, `0.00×`) | `1` *(bỏ thin fallback `T#7`)* |
| `PWD09635` | DEV-H | `3` (`0`) | `1` (`0`) | `1.579 / 0.901` | `2.703` | `S#0` (`0.4004`, `0.8992`, `0.95×`); `S#1` (`0.9990`, `0.8643`, `1.02×`); `S#2` (`0.4600`, `0.8881`, `0.74×`); `T#3` (`0.8232`, `0.0879`, `0.70×`) | `0` |
| `PWD09720` | HOLDOUT | `2` (`1`) | `0` (`0`) | `1.547 / 1.048` | `2.664` | `S#0` (`0.4863`, `0.7555`, `1.02×`); `S#1[FLOOR]` (`0.9844`, `0.8822`, `1.14×`) | `0` |
| `PWD09717` | HOLDOUT | `3` (`1`) | `0` (`0`) | `1.572 / 0.857` | `2.672` | `S#0` (`0.4863`, `0.8228`, `0.96×`); `S#1[FLOOR]` (`0.9844`, `0.8702`, `1.16×`); `S#2` (`0.8398`, `0.8095`, `1.46×`) | `0` |
| `PWD09616` | HOLDOUT | `2` (`0`) | `0` (`0`) | `1.565 / 0.762` | `2.663` | `S#0` (`0.9990`, `0.8121`, `0.79×`); `S#1` (`0.3984`, `0.8726`, `1.18×`) | `0` |

*Đỉnh RAM SAM toàn đợt: **`2.810 GB`** (`≤ 9.50 GB`), `cpu_fallback_ops = []`, `has_nan = False`, `has_inf = False`, `pid_still_alive = False`, chốt an toàn `edge_bg` 30% không kích hoạt ở ảnh nào (`0` cảnh báo `edge_bg`).*

### 4.2. Worker BiRefNet_HR-matting 1024² fp32 (3 ảnh kiểm chéo mới)

| Ảnh kiểm chéo | Cỡ gốc (W×H) | Trạng thái | Nạp / Suy luận (s) | Đỉnh RAM (GB) | MPS driver (GB) | NaN / Inf | `prop_filter` (bỏ mảnh rời) | PID sót |
|---|---|---|---:|---:|---:|---|---|---:|
| `Người đứng/PWD09720` | `4672×7008` | `OK` | `2.122 / 8.049` | `7.577` | `1.574` | `False / False` | `14 → 1` (bỏ `13`, `0.0908%`) | `0` |
| `Người đứng/PWD09717` | `4672×7008` | `OK` | `2.174 / 8.167` | `7.574` | `1.574` | `False / False` | `17 → 1` (bỏ `16`, `0.1955%`) | `0` |
| `PWD09616` | `4672×7008` | `OK` | `2.089 / 7.971` | `7.584` | `1.574` | `False / False` | `18 → 1` (bỏ `17`, `0.6372%`) | `0` |

---

## 5. Bảng số đo `E | H | I` (9 ảnh phát triển) và `E | I` (3 ảnh kiểm chéo mới)

### 5.1. 9 ảnh phát triển (`E | H | I`)

| Ảnh | Diện tích đạo cụ `%` (`E / H / I`) | `detail_loss_tex %` đã loại (`H → I`) \| **raw** (`H → I`) | `detail_loss_all %` đã loại (`H → I`) \| **raw** (`H → I`) | `floor_leak_band` px (`E / H / I`, `bf`) | `bg_outside_in_prop` px (`E / H / I`) | `edge_bg` bỏ px (`từ E / sau SAM`) | `floor_shadow` bỏ px (tổng / theo đ.tượng) | Mảnh rời tổng/`≥16` (`E / H / I`) | Khe/ô trong suốt `bbox_bg %` (`E / H / I`) [direct] | `leak_max_bbox` 2K chính (`E / H / I`) \| raw I |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| `PWD09579` | `3.079 / 3.556 / 3.519` | `0.093 → 0.107` \| `0.660 → 1.691`\* | `0.074 → 0.079` \| `0.646 → 1.658`\* | `64(12) / 31(0) / 31(0)` | `117 / 2 / 2` | `0 / 0` | `261` (`S#0: 261/27371`) | `1/1 \| 2/1 \| 2/1` | `98.00 / 98.53 / 98.53` [`99.82`] | `8×79 / 7×83 / 0×0` \| `180×76` |
| `PWD09716` | `5.860 / 6.270 / 6.158` | `0.107 → 0.129` \| `1.530 → 2.235`\* | `0.110 → 0.129` \| `1.818 → 3.611`\* | `80(42) / 26(0) / 26(0)` | `746 / 9 / 6` | `0 / 0` | `924` (`S#1: 924/39837`) | `2/2 \| 4/3 \| 6/4` | `97.96 / 98.42 / 98.31` [`99.27`] | `159×90 / 76×60 / 0×0` \| `230×10` |
| `PWD09648` | `9.945 / 9.923 / 9.913` | `0.141 → 0.184` \| `2.092 → 2.152` | `0.144 → 0.187` \| `2.246 → 2.323` | `0(0) / 0(0) / 0(0)` | `873 / 14 / 14` | `11 / 0` | `0` | `1/1 \| 2/2 \| 2/2` | `95.26 / 98.73 / 98.76` [`98.32`] | `56×89 / 0×0 / 0×0` \| `127×390` |
| `PWD09667` | `0 / 0 / 0` | `0 / 0` \| `0 / 0` | `0 / 0` \| `0 / 0` | `0 / 0 / 0` | `0 / 0 / 0` | `0 / 0` | `0` | `0 / 0 / 0` | — | `0×0 / 0×0 / 0×0` \| `0×0` |
| `PWD09671` | `0 / 0 / 0` | `0 / 0` \| `0 / 0` | `0 / 0` \| `0 / 0` | `0 / 0 / 0` | `0 / 0 / 0` | `0 / 0` | `0` | `0 / 0 / 0` | — | `0×0 / 0×0 / 0×0` \| `0×0` |
| `PWD09669` | `0 / 0 / 0` | `0 / 0` \| `0 / 0` | `0 / 0` \| `0 / 0` | `0 / 0 / 0` | `0 / 0 / 0` | `0 / 0` | `0` | `0 / 0 / 0` | — | `0×0 / 0×0 / 0×0` \| `0×0` |
| `PWD09600` | `2.820 / 3.295 / 3.286` | `0.350 → 0.350` \| `1.708 → 1.749` | `0.340 → 0.340` \| `1.708 → 1.744` | `63(7) / 49(0) / 49(0)` | `313 / 59 / 59` | `0 / 0` | `51` (`S#0: 51/23178`) | `3/1 \| 5/1 \| 5/1` | `98.50 / 98.94 / 98.94` [`hole:68.56`] | `18×55 / 2×33 / 14×22` \| `64×213` |
| `PWD09601` | `12.263 / 12.279 / 9.940` | `0.140 → 0.206` \| `1.754 → 1.440` | `0.149 → 0.219` \| `2.056 → 21.233`\* | `4(0) / 60(0) / 60(0)` | `1106 / 42 / 4` | **`16,814 / 0`** | `0` (`S#5: 0/55796`) | `3/2 \| 2/2 \| 3/2` | `97.13 / 98.75 / 98.25` [`hole:94.81`] | `161×961 / 161×962 / 0×0` \| `121×351` |
| `PWD09635` | `10.479 / 10.483 / 10.470` | `0.186 → 0.284` \| `2.576 → 2.631` | `0.371 → 0.579` \| `2.991 → 3.198` | `0(0) / 0(0) / 0(0)` | `1141 / 13 / 14` | `33 / 0` | `0` | `1/1 \| 11/11 \| 8/8` | `97.32 / 99.43 / 99.39` [`hole:97.84`] | `19×57 / 7×39 / 0×0` \| `84×357` |

**\*Giải trình minh bạch biến động cột `raw` (`detail_loss_*_raw_incl_bg_pct` — đo phần nằm trong E nhưng không có trong I, gồm cả phông/sàn mà E từng ôm nhầm):**
- Trên `09648`, `09600`, `09635`: `raw` tăng chỉ `+0.036` đến `+0.207` điểm % (≤ `0.3` điểm).
- Trên **`09601`**: `detail_loss_tex` **raw giảm** (`1.754% → 1.440%`); còn `detail_loss_all` raw tăng `2.056% → 21.233%` **hoàn toàn** vì E từng ôm dải phông biên trái `16,814` px (`19.6%` diện tích E) nay đã bị I1 loại sạch (`detail_loss_all` bản đã loại chỉ `0.219%`).
- Trên **`09716`**: `raw` tăng `+0.705` (tex) / `+1.793` (all) điểm % **hoàn toàn** vì E từng ôm 3 mảnh sàn dưới đợt (`924` px = `2.25%` diện tích E) nay đã bị I2 loại sạch (`detail_loss_tex/all` bản đã loại chỉ `0.129% / 0.129%`).
- Trên **`09579`**: `raw` tăng `+1.031` (tex) / `+1.012` (all) điểm % vì `fl_drop = 261` px xoá đúng 2 viền phông sáng dọc chân gỗ (`luma/W = 0.805..0.859`, chính là 2 mảnh lọt `7×83` và `7×29` ở H) từng nằm trong E (`detail_loss_tex/all` bản đã loại chỉ `0.107% / 0.079%`).

### 5.2. 3 ảnh kiểm chéo mới (`E | I` — chạy mù sau khi khoá hằng)

| Ảnh kiểm chéo | Diện tích đạo cụ `%` (`E / I`) | `detail_loss_tex %` đã loại \| **raw** | `detail_loss_all %` đã loại \| **raw** | `floor_leak_band` px (`E / I`, `bf`) | `bg_outside_in_prop` px (`E / I`) | `edge_bg` bỏ px (`từ E / sau SAM`) | `floor_shadow` bỏ px (tổng / theo đ.tượng) | Mảnh rời tổng/`≥16` (`E / I`) | Khe/ô trong suốt `bbox_bg %` (`E / I`) [hole] | `leak_max_bbox` 2K chính (`E → I`) \| raw I |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| `PWD09720` | `5.853 / 6.237` | `0.134` \| `2.001` | `0.120` \| `3.386` | `107(33) / 13(0)` | `508 / 4` | `0 / 0` | `969` (`S#1: 969/39007`) | `1/1 \| 1/1` | `97.92 / 98.10` [`98.47`] | **`162×85 → 0×0`** \| `231×8` |
| `PWD09717` | `5.798 / 5.960` | `0.168` \| `2.789` | `0.150` \| `4.791` | `73(29) / 24(0)` | `515 / 6` | `0 / 0` | `1,378` (`S#1: 1378/39484`) | `2/2 \| 2/2` | `98.24 / 98.86` [`97.25`] | **`163×89 → 0×0`** \| `221×8` |
| `PWD09616` | `8.722 / 8.666` | `0.336` \| `2.141` | `0.352` \| `2.382` | `0(0) / 0(0)` | `735 / 11` | `0 / 0` | `0` | `6/1 \| 2/1` | `97.02 / 99.12` [`91.05`] | **`44×38 → 0×0`** \| `66×186` |

### 5.3. Danh sách toàn bộ thành phần `leaks ≥ 64 px` (khung 2K `[x0, y0, x1, y1]`)
- **9 ảnh phát triển (`H` → `I`):**
  - `PWD09579`: **H** (`n=3`, max `7×83`): `7×83` (455 px, `floor_shadow`, `[549, 1334, 555, 1416]`); `2×68` (135 px, `floor_shadow`, `[380, 1334, 381, 1401]`); `7×29` (162 px, `floor_shadow`, `[327, 1398, 333, 1426]`) → **I**: **`n=0`, `0×0`**.
  - `PWD09716`: **H** (`n=4`, max `76×60`): `76×60` (1,179 px, `floor_shadow`, `[196, 1871, 271, 1930]`); `50×28` (1,018 px, `floor_shadow`, `[116, 1873, 165, 1900]`); `32×47` (618 px, `floor_shadow`, `[306, 1854, 337, 1900]`); `20×34` (236 px, `floor_shadow`, `[124, 1712, 143, 1745]`) → **I**: **`n=0`, `0×0`**.
  - `PWD09648`, `PWD09667`, `PWD09671`, `PWD09669`: **H** `n=0`, `0×0` → **I**: **`n=0`, `0×0`**.
  - `PWD09600`: **H** (`n=2`, max `2×33`): `2×33` (64 px, `floor_shadow`, `[375, 1469, 376, 1501]`); `14×22` (212 px, `is_bg`, `[397, 683, 410, 704]`) → **I** (`n=1`, max **`14×22`**): `14×22` (212 px, `is_bg`, `[397, 683, 410, 704]`) *(do chốt an toàn 15% giữ mảnh mỏng #2)*.
  - `PWD09601`: **H** (`n=3`, max `161×962`): `161×962` (74,487 px, `edge_bg`, `[0, 1086, 160, 2047]`); `36×25` (379 px, `flat_floor`, `[406, 702, 441, 726]`); `8×17` (72 px, `is_bg`, `[417, 596, 424, 612]`) → **I**: **`n=0`, `0×0`**.
  - `PWD09635`: **H** (`n=1`, max `7×39`): `7×39` (158 px, `edge_bg`, `[929, 1588, 935, 1626]`) → **I**: **`n=0`, `0×0`**.
- **3 ảnh kiểm chéo mới (`E` → `I`):**
  - `PWD09720`: **E** (`n=14`, max `162×85`): `162×85` (7,099 px, `floor_shadow`, `[242, 1863, 403, 1947]`); `51×69` (1,630 px, `floor_shadow`, `[422, 1907, 472, 1975]`); `34×61` (761 px, `floor_shadow`, `[436, 1845, 469, 1905]`); `4×48` (75 px, `floor_shadow`, `[160, 1760, 163, 1807]`); `45×4` (171 px, `is_bg`, `[228, 1313, 272, 1316]`); `41×4` (120 px, `is_bg`, `[228, 1299, 268, 1302]`); `32×36` (480 px, `floor_shadow`, `[188, 1950, 219, 1985]`); `30×6` (120 px, `is_bg`, `[408, 1315, 437, 1320]`); `15×18` (97 px, `floor_shadow`, `[260, 1720, 274, 1737]`); `17×6` (74 px, `is_bg`, `[343, 1349, 359, 1354]`); `14×16` (134 px, `is_bg`, `[462, 1811, 475, 1826]`); `9×16` (88 px, `is_bg`, `[466, 849, 474, 864]`); `8×12` (73 px, `is_bg`, `[226, 1436, 233, 1447]`); `11×11` (78 px, `is_bg`, `[500, 901, 510, 911]`) → **I**: **`n=0`, `0×0`**.
  - `PWD09717`: **E** (`n=12`, max `163×89`): `163×89` (8,470 px, `floor_shadow`, `[113, 1863, 275, 1951]`); `53×134` (2,580 px, `floor_shadow`, `[296, 1843, 348, 1976]`); `6×47` (257 px, `floor_shadow`, `[30, 1768, 35, 1814]`); `22×38` (402 px, `is_bg`, `[339, 848, 360, 885]`); `31×35` (505 px, `floor_shadow`, `[64, 1951, 94, 1985]`); `35×6` (129 px, `is_bg`, `[278, 1315, 312, 1320]`); `23×28` (261 px, `floor_shadow`, `[129, 1710, 151, 1737]`); `22×4` (78 px, `is_bg`, `[121, 1313, 142, 1316]`); `21×6` (79 px, `is_bg`, `[214, 1349, 234, 1354]`); `11×18` (111 px, `is_bg`, `[96, 1432, 106, 1449]`); `15×16` (88 px, `is_bg`, `[318, 934, 332, 949]`); `14×10` (75 px, `is_bg`, `[371, 902, 384, 911]`) → **I**: **`n=0`, `0×0`**.
  - `PWD09616`: **E** (`n=8`, max `44×38`): `44×38` (375 px, `is_bg`, `[1285, 533, 1328, 570]`); `16×42` (331 px, `is_bg`, `[1282, 701, 1297, 742]`); `40×15` (429 px, `is_bg`, `[1090, 602, 1129, 616]`); `33×23` (291 px, `is_bg`, `[1084, 683, 1116, 705]`); `16×30` (234 px, `is_bg`, `[1046, 1647, 1061, 1676]`); `19×24` (157 px, `is_bg`, `[1131, 562, 1149, 585]`); `15×22` (174 px, `is_bg`, `[1338, 549, 1352, 570]`); `15×15` (125 px, `is_bg`, `[1177, 673, 1191, 687]`) → **I**: **`n=0`, `0×0`**.

---

## 6. Bảng đặt vị trí + `z`/`r` và bảng LBM `B_t64` (12 ảnh)

### 6.1. Đặt vị trí + cỡ cảnh + `z`/`r`

| Ảnh | Nhóm | Cỡ cảnh | `face_ratio` | Nguồn | Cạnh cắt | Nhánh đặt vị trí | `scale` | Khoảng đầu `%` | `z` | `r/H` | `r` (px) |
|---|---|---|---:|---|---|---|---:|---:|---:|---:|---:|
| `PWD09579` | DEV-STD | `full` | `0.0762` | `no_bottom_cut` | `[]` | `p3_horizon` | `0.277292` | `24.46` | `1.0000` | `0.000000` | `0.00` |
| `PWD09716` | DEV-STD | `full` | `0.0625` | `no_bottom_cut` | `['phải']` | `p3_horizon` | `0.291797` | `27.01` | `1.0000` | `0.000000` | `0.00` |
| `PWD09648` | DEV-STD | `three_quarter` | `0.1523` | `face_haar_frontal` | `['dưới', 'phải']` | `cut_anchor_bottom_right` | `0.291323` | `10.00` | `1.1543` | `0.004115` | `8.43` |
| `PWD09667` | DEV-STD | `half` | `0.2344` | `face_haar_frontal` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `9.26` | `1.3147` | `0.008440` | `17.29` |
| `PWD09671` | DEV-STD | `closeup` | `0.2852` | `face_haar_frontal` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `3.01` | `1.4840` | `0.013520` | `27.69` |
| `PWD09669` | DEV-STD | `closeup` | `0.2461` | `face_haar_frontal` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `5.00` | `1.3537` | `0.009610` | `19.68` |
| `PWD09600` | DEV-H | `full` | `0.0723` | `no_bottom_cut` | `[]` | `p3_horizon` | `0.286148` | `27.01` | `1.0000` | `0.000000` | `0.00` |
| `PWD09601` | DEV-H | `three_quarter` | `0.1230` | `face_haar_frontal` | `['dưới']` | `cut_anchor_bottom` | `0.309003` | `10.00` | `1.0994` | `0.002650` | `5.43` |
| `PWD09635` | DEV-H | `full` | `0.0996` | `face_haar_frontal` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.338016` | `10.00` | `1.0555` | `0.001480` | `3.03` |
| `PWD09720` | HOLDOUT | `full` | `0.0625` | `no_bottom_cut` | `[]` | `p3_horizon` | `0.291797` | `27.01` | `1.0000` | `0.000000` | `0.00` |
| `PWD09717` | HOLDOUT | `full` | `0.0625` | `no_bottom_cut` | `[]` | `p3_horizon` | `0.291560` | `27.01` | `1.0000` | `0.000000` | `0.00` |
| `PWD09616` | HOLDOUT | `three_quarter` | `0.1260` | `face_haar_frontal` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.322802` | `10.00` | `1.1050` | `0.002800` | `5.73` |

### 6.2. Worker LBM `B_t64` (1 bước, seed 42, streaming, 24/24 lượt `OK`, toàn bộ `has_nan=False`, `has_inf=False`, `is_black=False`, `pid_still_alive=False`)

| Ảnh | `plain`: nạp / suy luận (s) | `plain`: đỉnh RAM / MPS (GB) | `plain`: ECC mean / max (px) | `bokeh`: nạp / suy luận (s) | `bokeh`: đỉnh RAM / MPS (GB) | `bokeh`: ECC mean / max (px) |
|---|---:|---:|---:|---:|---:|---:|
| `PWD09579` | `18.403 / 11.641` | `8.890 / 7.702` | `0.380 / 0.570` | `17.027 / 11.461` | `8.890 / 7.702` | `0.380 / 0.570` |
| `PWD09716` | `18.851 / 12.781` | `8.888 / 7.426` | `0.357 / 0.492` | `17.288 / 11.640` | `9.051 / 7.866` | `0.357 / 0.492` |
| `PWD09648` | `18.180 / 11.402` | `8.518 / 7.866` | `0.153 / 0.281` | `16.648 / 11.847` | `8.890 / 7.702` | `0.337 / 0.651` |
| `PWD09667` | `18.659 / 11.503` | `8.886 / 7.702` | `0.542 / 0.947` | `16.658 / 11.803` | `8.334 / 7.702` | `0.600 / 1.001` |
| `PWD09671` | `19.056 / 11.341` | `9.049 / 7.866` | `0.200 / 0.387` | `17.536 / 11.804` | `8.876 / 7.702` | `0.152 / 0.354` |
| `PWD09669` | `19.395 / 12.205` | `8.844 / 7.866` | `0.502 / 0.924` | `18.352 / 12.012` | `9.050 / 7.866` | `0.460 / 0.873` |
| `PWD09600` | `18.505 / 11.843` | `9.040 / 7.866` | `0.483 / 0.802` | `17.085 / 11.913` | `9.054 / 7.866` | `0.483 / 0.802` |
| `PWD09601` | `18.792 / 11.862` | `8.879 / 7.702` | `0.396 / 0.975` | `17.092 / 11.896` | `9.054 / 7.866` | `0.616 / 1.471` |
| `PWD09635` | `18.973 / 12.002` | `9.045 / 7.866` | `0.280 / 0.557` | `17.768 / 11.882` | `9.062 / 7.866` | `0.391 / 0.825` |
| `PWD09720` | `18.723 / 11.478` | `8.500 / 7.866` | `0.299 / 0.422` | `16.971 / 11.873` | `8.895 / 7.702` | `0.299 / 0.422` |
| `PWD09717` | `18.700 / 11.525` | `9.059 / 7.866` | `0.357 / 0.493` | `16.585 / 11.961` | `8.890 / 7.426` | `0.357 / 0.493` |
| `PWD09616` | `18.995 / 11.382` | `8.498 / 7.866` | `0.187 / 0.459` | `17.398 / 11.671` | `9.056 / 7.866` | `0.323 / 0.752` |

*Đỉnh RAM LBM toàn đợt: **`9.062 GB`** (`≤ 9.50 GB`, trên `PWD09635` bokeh).*

---

## 7. Đường dẫn đầu ra, 3 ảnh kiểm chéo mới & tồn đọng thật

### 7.1. Bảng tổng hợp đầu ra
- **Tờ cắt phóng 10 vùng phát triển (`E | H | I`):** [crops.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/crops.jpg)
- **Tờ cắt phóng 3 ảnh kiểm chéo mới (`E | I`):** [holdout_crops.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/holdout_crops.jpg)
- **Tờ tổng hợp 12 ảnh (4×3):** [contact.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/contact.jpg)
- **Tóm tắt JSON:** [summary.json](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/summary.json) · [birefnet_summary.json](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/birefnet/birefnet_summary.json)

| Ảnh | Nhóm | `compare.jpg` | `prompts.jpg` | `leaks.jpg` | `edge_bg.png` | `alpha_prop_hybrid_i.png` |
|---|---|---|---|---|---|---|
| `PWD09579` | DEV-STD | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09579_x_12/compare.jpg) | [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09579_x_12/prompts.jpg) | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09579_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09579_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09579_x_12/alpha_prop_hybrid_i.png) |
| `PWD09716` | DEV-STD | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09716_x_12/compare.jpg) | [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09716_x_12/prompts.jpg) | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09716_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09716_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09716_x_12/alpha_prop_hybrid_i.png) |
| `PWD09648` | DEV-STD | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09648_x_12/compare.jpg) | [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09648_x_12/prompts.jpg) | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09648_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09648_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09648_x_12/alpha_prop_hybrid_i.png) |
| `PWD09667` | DEV-STD | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09667_x_12/compare.jpg) | — *(0 đạo cụ)* | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09667_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09667_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09667_x_12/alpha_prop_hybrid_i.png) |
| `PWD09671` | DEV-STD | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09671_x_12/compare.jpg) | — *(0 đạo cụ)* | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09671_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09671_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09671_x_12/alpha_prop_hybrid_i.png) |
| `PWD09669` | DEV-STD | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09669_x_12/compare.jpg) | — *(0 đạo cụ)* | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09669_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09669_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09669_x_12/alpha_prop_hybrid_i.png) |
| `PWD09600` | DEV-H | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09600_x_12/compare.jpg) | [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09600_x_12/prompts.jpg) | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09600_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09600_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09600_x_12/alpha_prop_hybrid_i.png) |
| `PWD09601` | DEV-H | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09601_x_12/compare.jpg) | [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09601_x_12/prompts.jpg) | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09601_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09601_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09601_x_12/alpha_prop_hybrid_i.png) |
| `PWD09635` | DEV-H | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09635_x_12/compare.jpg) | [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09635_x_12/prompts.jpg) | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09635_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09635_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09635_x_12/alpha_prop_hybrid_i.png) |
| `PWD09720` | HOLDOUT | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09720_x_12/compare.jpg) | [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09720_x_12/prompts.jpg) | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09720_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09720_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09720_x_12/alpha_prop_hybrid_i.png) |
| `PWD09717` | HOLDOUT | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09717_x_12/compare.jpg) | [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09717_x_12/prompts.jpg) | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09717_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09717_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09717_x_12/alpha_prop_hybrid_i.png) |
| `PWD09616` | HOLDOUT | [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09616_x_12/compare.jpg) | [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09616_x_12/prompts.jpg) | [leaks.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09616_x_12/leaks.jpg) | [edge_bg.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09616_x_12/edge_bg.png) | [alpha_prop_hybrid_i.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01i_out/PWD09616_x_12/alpha_prop_hybrid_i.png) |

### 7.2. Tên 3 ảnh kiểm chéo mới & lý do chọn *(đã ghi khoá trong `RESULT.md` trước khi chạy BiRefNet / E / I)*
1. **`Người đứng/PWD09720`** *(loại I1 — phông tối viền / mép phông tường biên + đạo cụ sát biên)*: phông tối viền sát biên trái ngay cạnh chân đôn gỗ, đồng thời lộ mép tường tối ở biên phải và thanh treo phông trên đỉnh.
2. **`Người đứng/PWD09717`** *(loại I2 — toàn thân có đôn chạm sàn có khoang hở dưới đợt)*: đôn gỗ đứng chạm sàn lộ khoang hở dưới thanh ngang tầng dưới kèm bóng sàn giữa các chân; tư thế tà voan bay chạm biên phải khác `09720`/`09716`. *(Trong kho chưa dùng không còn loạt toàn thân studio có đôn chạm sàn ngoài `09717..09720`; các ảnh khác trong `Người đứng/` là ngoại cảnh đông người).*
3. **`PWD09616`** *(loại 3 — có bình + hoa cắm, bố cục khác)*: dáng ngồi nghiêng tựa tay lên đôn chạm bên phải, cầm quạt tròn sáng, bình gốm + bó sen sát biên phải bị cắt cả hoa lẫn đôn, khác hẳn `09648`/`09601`/`09635`.

### 7.3. Chi tiết thừa / hụt còn thấy (toạ độ từ `leaks` đo máy, kèm soi mắt trên ảnh cắt phóng)
- **Từ máy đo `leaks` 2K (mọi thành phần ≥ 64 px của `I`):**
  - **11/12 ảnh = `0×0`** (`PWD09579`, `PWD09716`, `PWD09648`, `PWD09667`, `PWD09671`, `PWD09669`, `PWD09601`, `PWD09635`, `PWD09720`, `PWD09717`, `PWD09616`).
  - **`PWD09600`**: còn đúng 1 chấm `14×22` px (`212` px, loại `is_bg`) tại bbox 2K `[397, 683, 410, 704]` giữa khe hoa phía trên bình (giữ nguyên từ H do chốt an toàn 15% bảo vệ mảnh nhánh nhỏ `323` px: `56 > 0.15×323`).
- **Ghi nhận trung thực khi soi mắt `crops.jpg`, `holdout_crops.jpg`, `compare.jpg`, `leaks.jpg`:**
  - **I1 (`09601`)**: dải phông biên trái `161×962` + mảng tam giác trắng trên bàn + túi `flat_floor` `36×25` giữa cánh hoa đã biến mất hoàn toàn; cạnh gỗ bàn bên trái sắc gọn, không mất hoa/lá/đợt gỗ.
  - **I2 (`09716`)**: cả 3 mảnh sàn xám dưới thanh ngang đợt (`76×60`, `50×28`, `32×47`) đã sạch hoàn toàn; mặt đợt gỗ trên và thanh ngang phía trước giữ nguyên vẹn; dưới đáy chân đôn vẫn có bóng tiếp xúc nền tự nhiên.
  - **Ảnh kiểm chéo mới `09720`, `09717`**: sàn xám dưới gầm đôn (`162×85`, `163×89` ở E) được bỏ sạch, khoang hở chân đôn trong suốt (`bbox_bg = 98.10% / 98.86%`), đợt gỗ giữ nguyên, mép tường phải không bị kéo vào mask; không mất bông hoa/cành nào.
  - **Ảnh kiểm chéo mới `09616`**: các mảng phông trắng giữa cành/hoa (`44×38`, `40×15`, `33×23` ở E) sạch hoàn toàn (`0×0`), không mất nguyên bông hoa hay cành; có vết khuyết nhỏ ở mép ngoài cánh sen trắng/hồng nhạt sát biên phải (bản thân E đã phân loại viền sáng này thành `is_bg` trước khi sang SAM).
  - **`09600`**: ở mép sau mặt đợt gỗ có vết lẹm nhỏ vốn đã có từ mask SAM của H (không tăng thêm ở I); không mất đợt gỗ hay hoa/cành.

---

## 8. Kiểm định kỹ thuật & vấn đề cần Claude / người dùng quyết định
- **`ruff`:** `.venv/bin/ruff check tools tests` → `All checks passed!` (exit 0).
- **`unittest`:** `.venv/bin/python -m unittest discover -s tests -q` → `Ran 61 tests in 2.530s — OK` (54 test M0-01…M0-01H cũ + 7 test mới `test_m0_01i_edge_floor.py`).
- **Bit-exact không đạo cụ vs M0-01E:** `PWD09667`, `PWD09671`, `PWD09669` đều `max_diff_alpha_final_vs_E = 0.00000000`.
- **Tiến trình nền & kho model:** `0` PID worker AI sót (`ps`, `summary.json`, `birefnet_summary.json` đều `[]`); `/Users/phuthanh/LLMLocalAI/` chỉ đọc, không thay đổi.
- **`git status --short --untracked-files=all`:**
```text
 M .ai-handoff/RESULT.md
 M .gitignore
?? pyproject.toml
?? tests/__init__.py
?? tests/unit/__init__.py
?? tests/unit/test_m0_01_poc_lbm.py
?? tests/unit/test_m0_01b_mask_placement.py
?? tests/unit/test_m0_01c_props_bokeh.py
?? tests/unit/test_m0_01d_shadow_framing.py
?? tests/unit/test_m0_01e_floor_holes_continuous.py
?? tests/unit/test_m0_01f_sam_props.py
?? tests/unit/test_m0_01g_hybrid_props.py
?? tests/unit/test_m0_01h_hybrid_final.py
?? tests/unit/test_m0_01i_edge_floor.py
?? tools/poc_birefnet_mask.py
?? tools/poc_common.py
?? tools/poc_lbm_relight.py
?? tools/poc_sam_props.py
?? uv.lock
```
*(Các file `??` khác ngoài `test_m0_01i_edge_floor.py` là mã PoC từ các lượt trước chưa commit như người dùng đã thông báo; không sửa bất kỳ file tài liệu `*.md`, `pyproject.toml`, `uv.lock`, `tools/poc_birefnet_mask.py` hay thư mục `m0_01*_out/` cũ nào.)*

### Vấn đề cần Claude / người dùng quyết định
1. **Điều kiện `detail_loss` raw trên 3 ảnh sửa lỗi (`09601`, `09716`, `09579`):** Đề nghị xác nhận chấp nhận mức tăng cột `raw` trên 3 ảnh này vì toàn bộ phần tăng là chính các vùng phông biên (`16,814` px ở `09601`) và sàn dưới đôn (`924` px ở `09716`, `261` px ở `09579`) mà `E` từng nhận nhầm; cột `detail_loss` đã loại đạt `0.079%–0.219%` (rất thấp dưới trần `0.5% / 2.0%`), và 3 ảnh không có lỗi mới (`09648`, `09600`, `09635`) chỉ biến thiên raw `≤ +0.21` điểm (`≤ 0.3`).
2. **Định nghĩa `leaks` chính vs `raw_pixel_formula`:** Đề nghị Claude duyệt định nghĩa `leaks` chính (chỉ tính phông/sàn thông liên thông ra ngoài) vì công thức nguyên văn không lọc liên thông báo giả toàn bộ mặt đợt gỗ tối và thân bình gốm tối là `is_shadow` đồng thời bỏ sót 3 mảnh sàn `09716`. Cả hai đều được lưu trong `metrics.json`.
3. **Bước chốt cuối:** Claude chạy lại kiểm tra ≥ 1 ảnh + kiểm `leaks.jpg` (`09601`, `09716`, 3 ảnh kiểm chéo), sau đó người dùng chấm mắt `crops.jpg`, `holdout_crops.jpg`, `contact.jpg` để chốt M0-01I và chuyển sang M0-02.
4. **Ý tưởng ngoài phạm vi để mang sang `M1-02` (chưa làm ở task này):**
   - **Thay `HYBRID_H_FLOOR_MIN_Y_RATIO = 0.65` bằng quy tắc tổng quát:** Dữ liệu `sy1/wh` đo được trên toàn bộ 12 ảnh cho thấy sự tách lớp rõ giữa vật trên cao (`0.3291–0.5605`), vật chạm sàn không bị cắt đáy (`0.8516–0.9844`, cách đáy người ≤ 15% chiều cao người và có vòng dò sàn `floor_probe_ratio ≥ 0.30`), và vật bị cắt biên dưới (`0.9990`). Ở `M1-02`, có thể thay ngưỡng tuyệt đối `0.65` theo khung bằng vị trí tương đối so với `y_foot_person` (chân người) kết hợp bản đồ độ sâu/pháp tuyến mặt sàn từ MoGe-2 (bề mặt có pháp tuyến hướng lên + gần mặt phẳng chân người), độc lập với bố cục khung hình.
   - **Bảo vệ cánh hoa trắng/hồng nhạt sát biên (như mép nhỏ ở `09616`):** Ở `M1-02`, cân nhắc dùng thêm xác suất mềm từ SAM 2.1 hoặc ViTMatte ở vùng có gradient màu hồng/trắng gần hoa thay vì cắt cứng theo `is_bg` của `E`.
