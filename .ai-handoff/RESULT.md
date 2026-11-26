# RESULT — M0-01H Mask đạo cụ lai bản hoàn thiện (sửa 4 lỗi còn lại của G + kiểm chéo 3 ảnh mới)

## 1. Task ID, trạng thái & lệnh chạy lại
- **Task ID:** `M0-01H` (sau `M0-01G`, task mask đạo cụ cuối của milestone `M0`)
- **Trạng thái:** **HOÀN TẤT ĐO THẬT 6 ẢNH CHUẨN + 3 ẢNH KIỂM CHÉO — 6 ẢNH CHUẨN ĐẠT 100% NGƯỠNG KỸ THUẬT & TRỰC QUAN (`crops.jpg`), RAM/OFFLINE AN TOÀN (`SAM ≤ 2.74 GB`, `BiRefNet ≤ 7.58 GB`, `LBM ≤ 9.05 GB`, `0` PID SÓT); BÁO TRUNG THỰC KẾT QUẢ 3 ẢNH KIỂM CHÉO (`holdout_crops.jpg`) KHÔNG CHỈNH NGƯỠNG THEO**
- **Lệnh chạy lại kiểm chứng đầy đủ (Tech Lead):**
  1. **Tách người BiRefNet 1024² fp32 cho 3 ảnh kiểm chéo (không sửa mã `poc_birefnet_mask.py`):**
     ```bash
     .venv/bin/python tools/poc_birefnet_mask.py --samples PWD09600 PWD09601 PWD09635 --dtypes fp32 --out-dir tools/m0_01h_out/birefnet
     ```
  2. **Chạy đối chứng M0-01E (`heuristic`) cho 3 ảnh kiểm chéo (để dựng cột `E` của `holdout_crops.jpg` và `compare.jpg`):**
     ```bash
     .venv/bin/python tools/poc_lbm_relight.py --dual-bg --task-id M0-01H-E-REF --prop-mask-source heuristic --samples PWD09600 PWD09601 PWD09635 --person-mask-dirs tools/m0_01h_out/birefnet --framing auto --framing-mode continuous --seed 42 --out-dir tools/m0_01h_out/holdout_e_ref
     ```
  3. **Chạy `hybrid_h` cho 6 ảnh chuẩn + 3 ảnh kiểm chéo (1 lệnh gộp hoặc 2 chặng với `--append-summary`):**
     ```bash
     .venv/bin/python tools/poc_lbm_relight.py --dual-bg --task-id M0-01H --prop-mask-source hybrid_h --solid-open-px 15 --samples PWD09579 "Người đứng/PWD09716" PWD09648 PWD09667 PWD09671 PWD09669 PWD09600 PWD09601 PWD09635 --holdout-samples PWD09600 PWD09601 PWD09635 --person-mask-dirs tools/m0_01b_out tools/m0_01c_out tools/m0_01h_out/birefnet --framing auto --framing-mode continuous --seed 42 --out-dir tools/m0_01h_out
     ```
  *(Chế độ `heuristic`, `sam`, `hybrid` giữ nguyên bit-exact M0-01E / M0-01F / M0-01G. Chạy nhanh riêng bước mask H không qua LBM: `.venv/bin/python tools/poc_sam_props.py --prop-mask-source hybrid_h --samples PWD09648`.)*

---

## 2. File đã tạo/sửa & nguồn gốc yêu cầu
- **Việc thêm ngoài danh sách do người dùng yêu cầu trực tiếp:** **Không có** (chỉ thực hiện đúng danh sách trong `.ai-handoff/TASK.md`).
- **File đã tạo/sửa:**
  - [poc_common.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_common.py) — thêm `PROP_MASK_SOURCE_HYBRID_H = "hybrid_h"` vào `PROP_MASK_SOURCES` (không đổi hành vi bất kỳ hàm nào).
  - [poc_sam_props.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_sam_props.py) — thêm bộ hằng `HYBRID_H_*`, kiểm chạm sàn `evaluate_solid_floor_contact` (`L1`), lọc SAM `filter_sam_objects_hybrid_h` bỏ thin fallback / cắt solid fallback pad 8 px (`L2`), tìm phông thông ngoài `compute_outside_connected_bg_mask` + chốt an toàn 15% (`L3`), mở rộng `D_h` cho cánh hoa mịn + lấp lỗ kín nhỏ `< 400 px` trong hoa `compose_hybrid_h_prop_binary_work` (`L4` + bước 6), vẽ `prompts.jpg` 4 kiểu khung (cam / vàng / xanh lam / xanh lam đứt nét), bảng chỉ số 4 cột `compute_e_f_g_h_prop_metrics`, dựng `crops.jpg` 7 vùng (`build_e_f_g_h_crops_sheet`) và `holdout_crops.jpg` 6 vùng (`build_holdout_e_h_crops_sheet`).
  - [poc_lbm_relight.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_lbm_relight.py) — thêm nhánh `--prop-mask-source hybrid_h`, `--hybrid-g-ref-dir`, `--holdout-samples`, `--append-summary`; xuất `alpha_prop_hybrid_h.png`, `compare.jpg` (`Overlay H | Quotient Bokeh 2K E | G | H`), `crops.jpg`, `holdout_crops.jpg` và lưới 3×3 `contact.jpg` cho 9 ảnh.
  - [test_m0_01h_hybrid_final.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tests/unit/test_m0_01h_hybrid_final.py) *(mới)* — 7 bài unit test phủ toàn bộ L1, L2, L3 (kèm chốt an toàn 15% + giữ đốm sáng kín), L4 (`D_h`), bước 6 lấp lỗ hoa, kiểm bit-exact `heuristic`/`sam`/`hybrid` với mock SAM, và quét AST tĩnh.
  - [.gitignore](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/.gitignore) — thêm `tools/m0_01h_out/`.
  - [.ai-handoff/RESULT.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/.ai-handoff/RESULT.md) — báo cáo này (đã ghi tên + lý do chọn 3 ảnh kiểm chéo trước khi chạy BiRefNet và H trên chúng).

---

## 3. Bảng worker SAM 2.1 Small (`hybrid_h`) & bảng BiRefNet 1024² (3 ảnh kiểm chéo)

### 3.1 Bảng worker SAM 2.1 Small (`mps` fp32, offline, đỉnh `2.625–2.739 GB ≤ 9.50 GB`, `0` CPU fallback)
| Ảnh | Nhóm | Trạng thái | Đặc (chạm sàn / khác) | Mảnh (giữ / bỏ fallback) | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | IoU dự đoán, tỉ lệ diện tích & trạng thái từng đối tượng | Cảnh báo |
| :--- | :---: | :--- | :---: | :---: | ---: | ---: | ---: | :--- | :--- |
| `PWD09579` | Chuẩn | `OK` | `1 (1 / 0)` | `2 (0 / 2)` | `1.593` | `1.183` | **`2.669`** | `S#0[FLOOR,r=0.51]: 0.8067 (1.36×)` · `T#1[DROP]: 0.8407 (2.74×)` · `T#2[DROP]: 0.7558 (4.90×)` | Bỏ fallback `T#1`, `T#2` |
| `PWD09716` | Chuẩn | `OK` | `4 (1 / 3)` | `1 (0 / 1)` | `1.551` | `0.753` | **`2.736`** | `S#0: 0.8310 (1.00×)` · `S#1[FLOOR,r=0.98]: 0.8946 (1.19×)` · `S#2: 0.8794 (1.30×)` · `T#3[DROP]: 0.5374 (4.27×)` · `S#4: 0.7301 (0.97×)` | Bỏ fallback `T#3` (`404 px`) |
| `PWD09648` | Chuẩn | `OK` | `3 (0 / 3)` | `0 (0 / 0)` | `1.548` | `0.813` | **`2.669`** | `S#0: 0.8743 (0.93×)` · `S#1[cut_bot]: 0.8621 (0.89×)` · `S#2: 0.9248 (0.91×)` | Không (`0` cảnh báo) |
| `PWD09667` | Chuẩn | `SKIPPED_NO_PROPS` | `0` | `0` | `—` | `—` | `—` | Bỏ qua SAM (`α_prop = 0`) | Không |
| `PWD09671` | Chuẩn | `SKIPPED_NO_PROPS` | `0` | `0` | `—` | `—` | `—` | Bỏ qua SAM (`α_prop = 0`) | Không |
| `PWD09669` | Chuẩn | `SKIPPED_NO_PROPS` | `0` | `0` | `—` | `—` | `—` | Bỏ qua SAM (`α_prop = 0`) | Không |
| `PWD09600` | Kiểm chéo | `OK` | `1 (1 / 0)` | `4 (2 / 2)` | `1.714` | `1.122` | **`2.739`** | `S#0[FLOOR,r=0.58]: 0.8675 (1.35×)` · `T#1: 0.7816 (0.75×)` · `T#2[DROP]: 0.8218 (2.15×)` · `T#3: 0.7339 (1.48×)` · `T#4[DROP]: 0.8394 (7.52×)` | Bỏ fallback `T#2`, `T#4`; **chốt an toàn 15%** giữ 56 px sáng trên `T#1` (`323 px`) |
| `PWD09601` | Kiểm chéo | `OK` | `5 (1 / 4)` | `3 (1 / 2)` | `1.760` | `1.667` | **`2.627`** | `S#0: 0.8982 (0.91×)` · `S#1: 0.8277 (1.05×)` · `S#2[cut_bot]: 0.8561 (0.84×)` · `S#3: 0.8345 (1.15×)` · `T#4: 0.8376 (1.15×)` · `S#5[FLOOR,r=0.39]: 0.8376 (1.17×)` · `T#6[DROP]: 0.7706 (2.41×)` · `T#7[DROP]: 0.7619 (0.00×)` | Bỏ fallback `T#6`, `T#7` |
| `PWD09635` | Kiểm chéo | `OK` | `3 (0 / 3)` | `1 (1 / 0)` | `2.134` | `1.783` | **`2.625`** | `S#0: 0.9003 (0.96×)` · `S#1[cut_bot]: 0.8581 (0.98×)` · `S#2: 0.8882 (0.76×)` · `T#3: 0.1827 (0.81×)` | Không (`0` cảnh báo) |

### 3.2 Bảng BiRefNet_HR-matting 1024² fp32 trên 3 ảnh kiểm chéo (`tools/m0_01h_out/birefnet/`)
| Ảnh | Cỡ gốc | Trạng thái | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver (GB) | NaN / Inf | Lọc đạo cụ rời khỏi đầu (`prop_filter`) |
| :--- | :---: | :--- | ---: | ---: | ---: | ---: | :---: | :--- |
| `PWD09600` | `4672×7008` | `OK` | `2.266` | `8.106` | **`7.577`** | `1.574` | `False / False` | `21` thành phần → bỏ `20` mảnh rời (`2.763%` diện tích) |
| `PWD09601` | `4672×7008` | `OK` | `2.152` | `8.442` | **`7.581`** | `1.574` | `False / False` | `26` thành phần → bỏ `25` mảnh rời (`1.093%` diện tích) |
| `PWD09635` | `4672×7008` | `OK` | `2.406` | `8.364` | **`7.579`** | `1.574` | `False / False` | `21` thành phần → bỏ `20` mảnh rời (`0.060%` diện tích) |

---

## 4. Bảng đối chiếu `E | F | G | H` (6 ảnh chuẩn) & `E | H` (3 ảnh kiểm chéo) ở độ phân giải `1024` (`683×1024`)

### 4.1 Hằng số `HYBRID_H_*` & thuyết minh kỹ thuật chốt trên 6 ảnh chuẩn (trước khi chạy kiểm chéo)
- **Giữ nguyên toàn bộ ngưỡng số của đặc tả:** `HYBRID_H_BOTTOM_CUT_MARGIN_PX = 4`, `HYBRID_H_FLOOR_PROBE_HEIGHT_PX = 10`, `HYBRID_H_FLOOR_CONTACT_MIN_RATIO = 0.30`, `HYBRID_H_FLOOR_BAND_PX = 45`, `HYBRID_H_SOLID_FALLBACK_PAD = 8`, `HYBRID_H_OUTSIDE_BG_MAX_RATIO = 0.15`, `HYBRID_H_HOLE_MAX_PX = 400`, `HYBRID_H_HOLE_MAX_BG_RATIO = 0.10`, `HYBRID_H_SPECK_MIN_AREA_PX = 16`, cùng `P = (luma/W ≥ 0.78) & (sat_wb < 0.08) & (tex < 4.5)` của G.
- **Chi tiết kỹ thuật chốt trên 6 ảnh chuẩn (0 chỉnh theo 3 ảnh kiểm chéo):**
  1. **Vùng dọc mặt sàn `HYBRID_H_FLOOR_MIN_Y_RATIO = 0.65` và đệm mút chân `HYBRID_H_FLOOR_BAND_BELOW_PAD_PX = 15` cho L1:** trên phông vô cực trắng studio, tường phía trên đường chân trời (`y ≈ 0.50 × wh`) cũng có `is_bg = true`, khiến các bông sen tách rời ở phần trên bình (`09716` `S#0 y1=498`, `S#4 y1=493`; `09648` `S#0 y1=526`, `S#2 y1=574`) có tỉ lệ `is_bg` ngay dưới đáy bằng `0.467–1.000 ≥ 0.30`. Yêu cầu `sy1 ≥ 0.65 × wh` (nằm dưới đường chân trời máy ảnh) tách sạch hoa lơ lửng trên tường khỏi vật đứng trên sàn (`09579` `sy1/wh = 0.852`, `09716` `0.983`) và bảo đảm `09648` đạt `floor_contact = false` trên toàn ảnh. Đệm `below_pad = 15 px` (`= solid_open_px`) bù đúng đoạn chóp chân đôn nhọn bị `opening(15×15)` rút ngắn ~9 px ở `09579`.
  2. **Loại trừ `is_bg | flat_floor` bắc cầu trong `α_prop_E > 0.5` khi lấy `D_h` & khi đo `detail_loss`:** ở M0-01E (`poc_common.py`), sau bước `cand_raw = ~(is_bg | is_shadow)` và `~flat_floor`, phép `MORPH_CLOSE(9×9)` đã bắc cầu qua các khe chạm lọng hẹp và viền ngoài, đưa ngược `392 / 1353 / 1992 px` điểm `is_bg` vào `α_prop_E > 0.5` (riêng trên `09648`, `616 px` `is_bg` bị bắc cầu trong ô chạm bàn và `774 px = 1.113%` nằm trong `outside_bg` có `tex ≥ 9`). Đúng theo mệnh đề *"E đã loại `is_bg`/sàn phẳng"* ở mục 4 `TASK.md`, `D_h` chỉ lấy trên `prop_e_bin & ~is_bg & ~flat_floor` và `MORPH_CLOSE(3×3)` ở bước 6 không tô tràn sang `BG` — giúp ô chạm bàn `09648` giữ trong suốt **`98.03%`** (thay vì tụt về `88.06%`). Trong `metrics.json` và bảng dưới đây, cả hai chỉ số `detail_loss` trên đạo cụ thực `~(is_bg | flat_floor)` **và** số gộp thô `raw` (tính cả viền `is_bg` bị bước 5 cắt bỏ) đều được báo cáo minh bạch.

### 4.2 Bảng 6 ảnh chuẩn (`E | F | G | H`)
| Ảnh | Diện tích đạo cụ (%)<br>`E \| F \| G \| H` | `detail_loss_tex` (%)<br>`E \| F \| G \| H`<br>*(raw gộp `is_bg` ở H)* | `detail_loss_all` (%)<br>`E \| F \| G \| H`<br>*(raw gộp `is_bg` ở H)* | `floor_leak_band` (px)<br>`E \| F \| G \| H`<br>*(riêng `bg\|flat`)* | `bg_outside_in_prop` (px)<br>`E \| F \| G \| H` | Số mảnh rời `tổng / ≥16px`<br>`E \| F \| G \| H` | Khe đôn / ô bàn trong suốt (`% vùng trực tiếp` \| `% lỗ kín`)<br>`E \| F \| G \| H` | Bước 5 bỏ `outside_bg` / Bước 6 lấp lỗ (H) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :---: |
| `PWD09579` | `3.079 \| 3.565 \| 3.719 \|` **`3.556`** | `0 \| 6.112 \| 0.037 \|` **`0.093%`** *(≤0.5%)*<br>*(raw: `0.660%`)* | `0 \| 5.908 \| 0.121 \|` **`0.074%`** *(≤2%)*<br>*(raw: `0.646%`)* | `64 \| 64 \| 34 \|` **`31`** *(≤F)*<br>*(bg\|fl: `12\|4\|0\|0`)* | `117 \| 1174 \| 940 \|` **`2`** *(≤20)* | `1/1 \| 32/5 \| 6/3 \|` **`2/1`** | Trực tiếp: `99.65 \| 94.81 \| 96.34 \|` **`99.82%`** *(≥F)*<br>Lỗ kín: `69.49 \| 77.90 \| 82.17 \|` **`82.07%`** | Bỏ `1329 px` / Lấp `1` lỗ (`2 px`) |
| `PWD09716` | `5.860 \| 6.120 \| 6.435 \|` **`6.270`** | `0 \| 5.036 \| 0.046 \|` **`0.134%`** *(≤0.5%)*<br>*(raw: `1.530%`)* | `0 \| 5.937 \| 0.878 \|` **`0.212%`** *(≤2%)*<br>*(raw: `1.818%`)* | `80 \| 26 \| 26 \|` **`26`** *(≤F)*<br>*(bg\|fl: `42\|0\|0\|0`)* | `746 \| 1429 \| 1255 \|` **`9`** *(≤20)* | `2/2 \| 6/4 \| 4/4 \|` **`4/3`** | Trực tiếp: `98.57 \| 99.59 \| 97.76 \|` **`99.52%`** *(≥F−1%)*<br>Lỗ kín: `75.01 \| 88.66 \| 99.03 \|` **`99.00%`** | Bỏ `968 px` / Lấp `0` lỗ (`0 px`) |
| `PWD09648` | `9.945 \| 7.733 \| 9.931 \|` **`9.923`** | `0 \| 17.740 \| 2.115 \|` **`0.141%`** *(≤0.5%)*<br>*(raw: `2.092%`)* | `0 \| 23.641 \| 3.837 \|` **`0.144%`** *(≤2%)*<br>*(raw: `2.246%`)* | `0 \| 0 \| 0 \|` **`0`**<br>*(`floor_contact=false`)* | `873 \| 1644 \| 2147 \|` **`14`** *(≤20)* | `1/1 \| 61/19 \| 2/2 \|` **`2/2`** | Trực tiếp: `85.40 \| 98.82 \| 87.32 \|` **`98.03%`** *(≥F−1%)*<br>Lỗ kín: `95.49 \| 19.46 \| 94.01 \|` **`95.66%`** | Bỏ `1499 px` / Lấp `3` lỗ (`7 px`) |
| `PWD09667` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0/0 \| 0/0 \| 0/0 \| 0/0` | Không đạo cụ — **bit-exact M0-01E (`max_diff = 0.000000`)** | `—` |
| `PWD09671` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0/0 \| 0/0 \| 0/0 \| 0/0` | Không đạo cụ — **bit-exact M0-01E (`max_diff = 0.000000`)** | `—` |
| `PWD09669` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0 \| 0 \| 0 \| 0` | `0/0 \| 0/0 \| 0/0 \| 0/0` | Không đạo cụ — **bit-exact M0-01E (`max_diff = 0.000000`)** | `—` |

### 4.3 Bảng 3 ảnh kiểm chéo (`E | H`, chạy mù 1 lần sau khi khoá hằng)
| Ảnh kiểm chéo | Loại kiểm chứng | Diện tích đạo cụ (%)<br>`E \| H` | `detail_loss_tex` (%)<br>`E \| H` *(raw)* | `detail_loss_all` (%)<br>`E \| H` *(raw)* | `floor_leak_band` (px)<br>`E \| H` *(riêng `bg\|flat`)* | `bg_outside_in_prop` (px)<br>`E \| H` | Số mảnh rời `tổng / ≥16px`<br>`E \| H` | Trong suốt `% is_bg` toàn bbox đạo cụ (`bbox_tr` \| `% lỗ kín`)<br>`E \| H` | Bước 5 bỏ `outside_bg` / Bước 6 lấp lỗ (H) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :---: |
| `PWD09600` | Toàn thân + đôn chạm sàn | `2.820 \|` **`3.295`** | `0 \|` **`0.350%`**<br>*(raw: `1.708%`)* | `0 \|` **`0.340%`**<br>*(raw: `1.708%`)* | `63 \|` **`49`**<br>*(bg\|fl: `7 \| 0`)* | `313 \|` **`59`** *(56 px do chốt an toàn 15% bảo vệ cánh sen)* | `3/1 \| 5/1` | Bbox: `98.50% \|` **`98.94%`**<br>Lỗ kín: `80.70% \| 34.93%` | Bỏ `1250 px` / Lấp `3` lỗ (`25 px`) |
| `PWD09601` | Bình gốm + bó hoa sen | `12.263 \|` **`12.279`** | `0 \|` **`0.140%`**<br>*(raw: `1.754%`)* | `0 \|` **`0.182%`**<br>*(raw: `2.056%`)* | `4 \|` **`60`**<br>*(bg\|fl: `0 \| 0`)* | `1106 \|` **`42`** | `3/2 \| 2/2` | Bbox: `97.13% \|` **`98.75%`**<br>Lỗ kín: `94.01% \| 94.57%` | Bỏ `1567 px` / Lấp `7` lỗ (`26 px`) |
| `PWD09635` | Đôn chạm bị khung cắt đáy | `10.479 \|` **`10.483`** | `0 \|` **`0.186%`**<br>*(raw: `2.576%`)* | `0 \|` **`0.371%`**<br>*(raw: `2.991%`)* | `0 \|` **`0`**<br>*(`floor_contact=false`)* | `1141 \|` **`13`** | `1/1 \| 11/11` | Bbox: `97.32% \|` **`99.43%`**<br>Lỗ kín: `90.37% \| 97.83%` | Bỏ `1897 px` / Lấp `11` lỗ (`37 px`) |

---

## 5. Bảng vị trí + `z`/`r` liên tục & bảng LBM `B_t64` (9 ảnh, 18/18 lượt `OK`)

### 5.1 Bảng cỡ cảnh, nội suy `z`/`r` & đặt vị trí (`1365×2048`)
| Ảnh | Nhóm | `face_ratio` | Nguồn (`framing_source`) | Nhãn cỡ cảnh | `z` | `r / H` | `r` (px) | `cut_edges` (`α_final`) | Nhánh vị trí | `scale` (`s`) | Hở đỉnh (%) |
| :--- | :---: | ---: | :--- | :--- | ---: | ---: | ---: | :--- | :--- | ---: | ---: |
| `PWD09579` | Chuẩn | `0.0762` | `no_bottom_cut` | `full` | `1.0000` | `0.000000` | `0.00` | `[]` | `p3_horizon` | `0.277292` | `24.46%` |
| `PWD09716` | Chuẩn | `0.0625` | `no_bottom_cut` | **`full`** | `1.0000` | `0.000000` | `0.00` | `['phải']` | **`p3_horizon`** | `0.291797` | `27.01%` |
| `PWD09648` | Chuẩn | `0.1523` | `face_haar_frontal` | `three_quarter` | `1.1543` | `0.004115` | `8.43` | `['dưới', 'phải']` | `cut_anchor_bottom_right` | `0.291323` | `10.00%` |
| `PWD09667` | Chuẩn | `0.2344` | `face_haar_frontal` | `half` | `1.3147` | `0.008440` | `17.29` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `9.26%` |
| `PWD09671` | Chuẩn | `0.2852` | `face_haar_frontal` | `closeup` | `1.4840` | `0.013520` | `27.69` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `3.01%` |
| `PWD09669` | Chuẩn | `0.2461` | `face_haar_frontal` | `closeup` | `1.3537` | `0.009610` | `19.68` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `5.00%` |
| `PWD09600` | Kiểm chéo | `0.0723` | `no_bottom_cut` | `full` | `1.0000` | `0.000000` | `0.00` | `[]` | `p3_horizon` | `0.286148` | `27.01%` |
| `PWD09601` | Kiểm chéo | `0.1230` | `face_haar_frontal` | `three_quarter` | `1.0994` | `0.002650` | `5.43` | `['dưới', 'trái']` | `cut_anchor_bottom_left` | `0.309003` | `10.00%` |
| `PWD09635` | Kiểm chéo | `0.0996` | `face_haar_frontal` | `full` | `1.0555` | `0.001480` | `3.03` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.338016` | `10.00%` |

### 5.2 Bảng LBM `B_t64` (1 bước, `seed = 42`, bucket `768×1280`, đỉnh `8.454–9.053 GB ≤ 9.50 GB`)
| Ảnh | Nhóm | Nền `plain`: Nạp / Suy luận (s) | Nền `plain`: Đỉnh RAM / MPS (GB) | ECC `plain` TB / max (px) | Nền `bokeh`: Nạp / Suy luận (s) | Nền `bokeh`: Đỉnh RAM / MPS (GB) | ECC `bokeh` TB / max (px) | NaN / Đen |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `PWD09579` | Chuẩn | `19.304 / 11.340` | **`8.505`** / `7.866` | `0.356 / 0.544` | `17.590 / 11.326` | **`9.051`** / `7.866` | `0.356 / 0.544` | `False / False` |
| `PWD09716` | Chuẩn | `18.380 / 11.493` | **`8.888`** / `7.702` | `0.337 / 0.454` | `17.214 / 11.533` | **`8.890`** / `7.702` | `0.337 / 0.454` | `False / False` |
| `PWD09648` | Chuẩn | `19.377 / 11.978` | **`9.053`** / `7.426` | `0.156 / 0.289` | `18.066 / 11.944` | **`9.040`** / `7.866` | `0.344 / 0.654` | `False / False` |
| `PWD09667` | Chuẩn | `18.907 / 12.039` | **`8.844`** / `7.866` | `0.542 / 0.947` | `17.764 / 12.096` | **`9.050`** / `7.866` | `0.600 / 1.001` | `False / False` |
| `PWD09671` | Chuẩn | `19.107 / 12.220` | **`9.052`** / `7.426` | `0.200 / 0.387` | `17.541 / 12.025` | **`8.875`** / `7.702` | `0.152 / 0.354` | `False / False` |
| `PWD09669` | Chuẩn | `19.142 / 12.108` | **`8.485`** / `7.426` | `0.502 / 0.924` | `18.255 / 12.554` | **`9.007`** / `7.426` | `0.460 / 0.873` | `False / False` |
| `PWD09600` | Kiểm chéo | `19.489 / 13.259` | **`9.044`** / `7.426` | `0.479 / 0.796` | `18.515 / 12.121` | **`8.486`** / `7.426` | `0.479 / 0.796` | `False / False` |
| `PWD09601` | Kiểm chéo | `20.045 / 14.142` | **`8.841`** / `7.426` | `0.347 / 0.933` | `19.566 / 14.172` | **`9.051`** / `7.426` | `0.511 / 1.319` | `False / False` |
| `PWD09635` | Kiểm chéo | `19.833 / 14.269` | **`8.454`** / `7.426` | `0.292 / 0.590` | `19.541 / 13.455` | **`9.012`** / `7.426` | `0.407 / 0.850` | `False / False` |

---

## 6. Đường dẫn ảnh chấm, lý do chọn 3 ảnh kiểm chéo & kiểm kê chi tiết thừa/hụt còn thấy ở H

### 6.1 Đường dẫn các tờ ảnh tổng hợp & từng cặp ảnh
- **Ảnh cắt phóng 7 vùng chuẩn (`E | F | G | H`):** [crops.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/crops.jpg)
- **Ảnh cắt phóng 6 vùng của 3 ảnh kiểm chéo (`E | H`):** [holdout_crops.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/holdout_crops.jpg)
- **Ảnh lưới tổng hợp 9 ảnh (`6 chuẩn [STD] + 3 kiểm chéo [HOLDOUT]`):** [contact.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/contact.jpg)
- **Tệp số đo tổng hợp:** [summary.json](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/summary.json) · [birefnet_summary.json](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/birefnet/birefnet_summary.json)
- **Từng cặp ảnh chuẩn:**
  1. `PWD09579`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09579_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09579_x_12/prompts.jpg) · [alpha_prop_hybrid_h.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09579_x_12/alpha_prop_hybrid_h.png)
  2. `PWD09716`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09716_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09716_x_12/prompts.jpg) · [alpha_prop_hybrid_h.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09716_x_12/alpha_prop_hybrid_h.png)
  3. `PWD09648`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09648_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09648_x_12/prompts.jpg) · [alpha_prop_hybrid_h.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09648_x_12/alpha_prop_hybrid_h.png)
  4. `PWD09667`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09667_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09667_x_12/prompts.jpg) · [alpha_prop_hybrid_h.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09667_x_12/alpha_prop_hybrid_h.png)
  5. `PWD09671`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09671_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09671_x_12/prompts.jpg) · [alpha_prop_hybrid_h.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09671_x_12/alpha_prop_hybrid_h.png)
  6. `PWD09669`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09669_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09669_x_12/prompts.jpg) · [alpha_prop_hybrid_h.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09669_x_12/alpha_prop_hybrid_h.png)
- **Từng cặp ảnh kiểm chéo:**
  7. `PWD09600`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09600_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09600_x_12/prompts.jpg) · [alpha_prop_hybrid_h.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09600_x_12/alpha_prop_hybrid_h.png)
  8. `PWD09601`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09601_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09601_x_12/prompts.jpg) · [alpha_prop_hybrid_h.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09601_x_12/alpha_prop_hybrid_h.png)
  9. `PWD09635`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09635_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09635_x_12/prompts.jpg) · [alpha_prop_hybrid_h.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01h_out/PWD09635_x_12/alpha_prop_hybrid_h.png)

### 6.2 Tên 3 ảnh kiểm chéo & lý do chọn (đã ghi trước khi chạy H trên chúng)
1. **`PWD09600` (Toàn thân có đôn chạm sàn):** dáng ngồi tựa toàn thân khác hẳn loạt đứng `09716..09720` và `09579`; đôn gỗ bên trái có chân chạm sàn thật sự kèm bóng sàn, đợt gỗ tầng dưới, bình gốm + hoa sen, mẫu cầm quạt tròn sáng.
2. **`PWD09601` (Có bình + hoa cắm):** cảnh trung chụp cận bình gốm lớn + bó sen nhiều cành/nụ/cánh nhạt ở bên trái (ngược phía và khác loạt chụp với `09648`).
3. **`PWD09635` (Đạo cụ bị khung cắt ở mép dưới):** cảnh trung mẫu ngồi nghiêng, đôn gỗ chạm lọng đặt bên phải bị khung ảnh cắt ngang chân đôn và khung chạm ở sát mép dưới + mép phải (khác loạt đứng `09639..09665` của `09648`).

### 6.3 Kiểm kê trung thực từng chi tiết thừa / hụt còn thấy ở H (toạ độ trên khung 2K `1365×2048`)

#### A. Trên 6 ảnh chuẩn (`crops.jpg` — cả 4 lỗi L1..L4 của G đã hết):
1. **`PWD09579`:**
   - Dải trắng `~122×9 px` trên đợt gỗ tầng dưới đã xoá hoàn toàn (hàng 3 `crops.jpg`); các chấm sáng trong khe chạm lọng dưới mặt đôn đã sạch hết (hàng 7 `crops.jpg`).
   - *Chi tiết nhỏ còn lại:* mép sau-trái của đợt gỗ tầng dưới có 1 vết khuyết nông `~18×6 px` (`x≈380..398, y≈1678..1684`) do mặt nạ SAM hơi thụt nhẹ ở gờ tối; tà váy voan mỏng chạm sàn thuộc `α_person` (phạm vi M3).
2. **`PWD09716`:**
   - Mảng tam giác xám `~34×20 px` dưới thanh ngang đợt đôn đã xoá sạch hoàn toàn (hàng 2 & 5 `crops.jpg`); mặt đợt gỗ liền khối.
   - *Chi tiết nhỏ còn lại:* chóp hồng rất nhạt của 2 nụ sen bên trái miệng bình (`x≈65..135, y≈915..975`, cỡ `~22×28 px`/nụ, hàng 4 `crops.jpg`) vốn thuộc vùng `is_bg` từ M0-01E nên vẫn giữ phần đài/cuống xanh như E & G; gầm thanh ngang đợt dưới có 2 gờ nhấp nhô bóng gỗ tối `~8×4 px` (`x≈175..195, y≈1840..1846`); dải voan hồng bay thuộc `α_person` (M3).
3. **`PWD09648`:**
   - Khung gỗ chạm sát đáy bàn (`y≈2035..2048`, hàng 6 `crops.jpg`) đã liền lạc nguyên vẹn 100%, đồng thời các ô chạm lọng sạch phông trắng (`98.03%`); cụm sen giữa bình hết mảng trắng kẹp giữa cuống và khôi phục cánh sen nhạt (hàng 1 `crops.jpg`).
   - *Chi tiết nhỏ còn lại:* chóp đỉnh chói trắng của cánh sen giữa (`x≈1188..1212, y≈996..1016`, cỡ `~24×20 px`) hơi vát nhẹ do vùng loá có `sat_wb < 0.08` thông liền ra nền trắng phía trên.
4. **`PWD09667`, `PWD09671`, `PWD09669`:** trùng khít M0-01E từng pixel (`max_diff = 0`).

#### B. Trên 3 ảnh kiểm chéo (`holdout_crops.jpg` — chỉ báo trung thực, tuyệt đối không sửa theo trong task này):
5. **`PWD09600` (Holdout #1 — toàn thân có đôn chạm sàn):**
   - Không có mảng sàn/phông > `30×30 px`; không mất bông hoa/cành nào; khôi phục nguyên đợt gỗ tầng dưới đôn (vốn bị mất sạch ở E) và dọn sạch vệt sàn xám dưới chân đôn trái của E (hàng 2 `holdout_crops.jpg`).
   - *Chi tiết hụt còn thấy:* sát mép trong-sau của đợt gỗ tầng dưới có 1 rãnh khuyết ngang hẹp `~78×14 px` (`x≈382..460, y≈1652..1666`, hàng 2 `holdout_crops.jpg`) do SAM `S#0` hở cạnh tối phía xa của mặt đợt gỗ (vùng này E cũng gắn `is_shadow` nên `D_h` không bù).
6. **`PWD09601` (Holdout #2 — bình + hoa cắm):**
   - Không mất bông hoa/cành nào; bó sen trên bình và ô chạm dưới mặt bàn rất sạch (`bbox_tr = 98.75%`), đồng thời SAM đã cắt bỏ ~75% dải tường xám dọc biên trái từ `y≈1385..2048` của E.
   - *Lỗi còn thấy (> `30×30 px` — báo thật theo quy định kiểm chéo):* còn **1 mảng vát xám sáng của góc tường/phông studio tối viền dính sát biên trái ngang mặt bàn** tại `x≈0..95, y≈1115..1385`, cỡ **`~95×270 px`** trên khung 2K (thấy ở góc dưới-trái hàng 3 và góc trên-trái hàng 4 `holdout_crops.jpg`). **Nguyên nhân:** góc biên trái ảnh gốc `09601` bị tối viền ống kính/đèn (`luma/W = 0.45..0.54 < 0.55` → `is_bg = false`, rơi vào `cand_raw` của E) và chạm trực tiếp vào mép trái mặt đôn nên gộp chung vào `S#2`; bước 5 chỉ dọn `is_bg | P` nên không cắt vùng `luma/W < 0.55`, và cờ `--drop-tall-side-props` đang tắt mặc định.
7. **`PWD09635` (Holdout #3 — đạo cụ bị khung cắt đáy):**
   - Không có mảng sàn/phông > `30×30 px`; không mất bông hoa/cành nào; cả 3 đối tượng đặc đều `floor_contact = false` nên chân đôn bị cắt đáy giữ nguyên vẹn, đồng thời dọn sạch mảng bóng/phông lọt giữa hai chân đôn của E (hàng 6 `holdout_crops.jpg`, `bbox_tr = 99.43%`).
   - *Chi tiết thừa nhỏ còn thấy:* sát mép ngoài cùng bên phải chân đôn cắt đáy (`x≈1346..1365, y≈1915..2048`, cỡ `~19×133 px` — bề ngang `< 20 px`, hàng 6 `holdout_crops.jpg`) còn 1 viền sáng hẹp kẹp sát biên phải khung ảnh.

---

## 7. Kết quả `ruff`, `unittest`, 0 PID sót & `git status`
- `.venv/bin/ruff check tools tests` → `All checks passed!` (exit `0`).
- `.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v` → `Ran 54 tests in 1.940s — OK` (exit `0`, gồm 47 test M0-01…M0-01G + 7 test mới M0-01H).
- Kiểm 0 PID sót: cả `summary.json` và `birefnet_summary.json` đều ghi `"stray_worker_pids": []`; kiểm `ps -eo pid,command | grep -E '[p]oc_birefnet_mask|[p]oc_lbm_relight|[p]oc_sam_props'` xác nhận `0` worker AI còn sống.
- `/Users/phuthanh/LLMLocalAI/`: chỉ đọc, không thay đổi bất kỳ tệp nào.

### `git status --short --untracked-files=all`
```text
 M .ai-handoff/MASTER_PLAN.md
 M .ai-handoff/RESULT.md
 M .ai-handoff/TASK.md
 M .gitignore
 M PROGRESS.md
 M TASKS.md
?? .ai-handoff/archive/M0-01B_RESULT.md
?? .ai-handoff/archive/M0-01B_TASK.md
?? .ai-handoff/archive/M0-01C_RESULT.md
?? .ai-handoff/archive/M0-01C_TASK.md
?? .ai-handoff/archive/M0-01D_RESULT.md
?? .ai-handoff/archive/M0-01D_TASK.md
?? .ai-handoff/archive/M0-01E_RESULT.md
?? .ai-handoff/archive/M0-01E_TASK.md
?? .ai-handoff/archive/M0-01F_RESULT.md
?? .ai-handoff/archive/M0-01F_TASK.md
?? .ai-handoff/archive/M0-01G_RESULT.md
?? .ai-handoff/archive/M0-01G_TASK.md
?? .ai-handoff/archive/M0-01_RESULT.md
?? .ai-handoff/archive/M0-01_TASK.md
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
?? tools/poc_birefnet_mask.py
?? tools/poc_common.py
?? tools/poc_lbm_relight.py
?? tools/poc_sam_props.py
?? uv.lock
```

---

## 8. Vấn đề cần Claude / người dùng quyết
- **Việc ngoài TASK do người dùng yêu cầu thêm:** **Không có.**
- **Điểm cần Claude & người dùng xem xét khi chấm `crops.jpg`, `holdout_crops.jpg`, `contact.jpg` để chốt sang `M0-02` / `M1-02`:**
  1. **6 ảnh chuẩn + 2/3 ảnh kiểm chéo (`09600`, `09635`) đã sạch hoàn toàn:** xác nhận chốt kiến trúc mask đạo cụ `hybrid_h` cho `M1-02` và chuyển sang `M0-02`.
  2. **Ý tưởng xử lý dải tối viền biên ảnh (`vignette`) phát hiện qua ảnh kiểm chéo `PWD09601` (ngoài phạm vi M0-01H — ghi nhận cho `M1-02`):** mảng vát `~95×270 px` ở sát biên trái `09601` xuất phát từ việc bậc 2 của trường trắng `white_field` chưa khử hết vùng tối góc/mép cuộn phông sát biên trái (`x < 25 px` ở cỡ 1024 có `sat_wb < 0.08`, `tex < 3.0`, `luma/W = 0.45..0.54`). Khi đưa vào `M1-02`, chỉ cần mở rộng hạt giống ngoài của bước 5 cho các vùng trung tính phẳng (`sat_wb < 0.08 & tex < 3.5`) dính liền biên trái/phải ảnh mà không chạm người, mảng tối góc phông kiểu `09601` sẽ tự động được tách khỏi mặt đôn mà không ảnh hưởng gỗ có vân (`tex >> 4`).
