# RESULT — M0-01G Mask đạo cụ lai: SAM tách từng phần + giữ chi tiết mảnh của M0-01E

## 1. Task ID, trạng thái & lệnh chạy lại
- **Task ID:** `M0-01G` (sau `M0-01F`, milestone `M0`)
- **Trạng thái:** **HOÀN TẤT ĐO THẬT 6 ẢNH — ĐẠT CỔNG HỆ THỐNG/RAM/OFFLINE (`SAM ≤ 2.67 GB`, `LBM ≤ 9.05 GB`), KHÔI PHỤC CỤM SEN GIỮA BÌNH `09648` & HOA MẢNH (`detail_loss` ngoài dải sàn `0.05%–0.17%`), GHI TRUNG THỰC CÁC CHI TIẾT CÒN SÓT ĐỂ CHẤM `crops.jpg`**
- **Lệnh chạy lại kiểm chứng (Tech Lead):**
  ```bash
  .venv/bin/python tools/poc_lbm_relight.py --dual-bg --task-id M0-01G --prop-mask-source hybrid --solid-open-px 15 --samples PWD09579 "Người đứng/PWD09716" PWD09648 PWD09667 PWD09671 PWD09669 --person-mask-dirs tools/m0_01b_out tools/m0_01c_out --framing auto --framing-mode continuous --seed 42 --out-dir tools/m0_01g_out
  ```
  *(Chế độ `--prop-mask-source heuristic` giữ nguyên bit-exact M0-01E; `--prop-mask-source sam` giữ nguyên bit-exact M0-01F. Chạy riêng bước mask lai không qua LBM: `.venv/bin/python tools/poc_sam_props.py --prop-mask-source hybrid --samples PWD09648`.)*

---

## 2. File đã tạo/sửa & nguồn gốc yêu cầu

- **Việc ngoài TASK do người dùng yêu cầu thêm:** **Không có** (chỉ làm đúng danh sách trong `.ai-handoff/TASK.md`).
- **File đã tạo/sửa:**
  - [poc_common.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_common.py) — thêm `PROP_MASK_SOURCE_HYBRID = "hybrid"` vào `PROP_MASK_SOURCES`; xuất trực tiếp `luma_ratio` (`luma/W`) và `sat_wb` từ `_estimate_person_and_props_impl` trong `compute_m0_01e_work_maps` (không tự định nghĩa lại, không đổi chữ ký hay bit đầu ra của `estimate_person_and_props_mask`).
  - [poc_sam_props.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_sam_props.py) — thêm tách phần đặc/mảnh (`split_prop_solid_and_thin_parts`, `build_hybrid_sam_prompts` với điểm âm cấm rơi vào bất kỳ thành phần đạo cụ E nào), ghép nhị phân lai không lấp lỗ (`compose_hybrid_prop_binary_work`, `compose_hybrid_prop_alpha`), vẽ `prompts.jpg` phân màu khung vàng (đặc) / xanh lam (mảnh), đo bảng 3 cột `E | F | G` (`compute_e_f_g_prop_metrics`) và dựng bảng cắt phóng 4 vùng khó (`build_e_f_g_crops_sheet`).
  - [poc_lbm_relight.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_lbm_relight.py) — thêm `--prop-mask-source hybrid`, `--solid-open-px` (mặc định `15`), `--sam-ref-dir`; xuất `alpha_prop_hybrid.png`, `prompts.jpg`, `compare.jpg` (`Overlay G | Quotient Bokeh 2K E | F | G`), `crops.jpg` và `summary.json`.
  - [test_m0_01g_hybrid_props.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tests/unit/test_m0_01g_hybrid_props.py) *(mới)* — 5 nhóm unit test M0-01G (tách đặc/mảnh + lọc diện tích tối thiểu, điểm âm không rơi vào thành phần đạo cụ E lân cận, ghép lai `S ∪ D \ P` + loại chi tiết xa/dải sàn + giữ lỗ kín không lấp, kiểm chứng bit-exact `heuristic` == M0-01E và `sam` == M0-01F với mock SAM, quét AST tĩnh).
  - [.gitignore](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/.gitignore) — thêm `tools/m0_01g_out/`.
  - [.ai-handoff/RESULT.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/.ai-handoff/RESULT.md) — báo cáo này.

---

## 3. Bảng worker SAM 2.1 Small ở chế độ `hybrid` (`--solid-open-px 15`, offline, `mps` fp32)

Đỉnh `ri_phys_footprint` của worker SAM đạt **`2.616–2.665 GB ≤ 9.50 GB`**, `0` op fallback CPU:

| Ảnh | Trạng thái | Đặc / Mảnh (tổng) | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver (GB) | IoU dự đoán & tỉ lệ diện tích từng đối tượng được chọn | Cảnh báo diện tích `[0.5, 1.5]×` |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | :--- | :--- |
| `PWD09579` | `OK` | `1 / 2` (`3`) | `1.349` | `1.050` | **`2.665`** | `2.094` | `S#0: 0.8067 (1.36×)` · `T#1: 0.8407 (2.74×)` · `T#2: 0.7558 (4.90×)` | `2` cảnh báo ở `T#1` (`421 px`), `T#2` (`517 px` cạnh trước đợt đôn) — fallback lấy IoU cao nhất |
| `PWD09716` | `OK` | `4 / 1` (`5`) | `1.582` | `1.324` | **`2.616`** | `2.094` | `S#0: 0.8310 (1.00×)` · `S#1: 0.8946 (1.19×)` · `S#2: 0.8794 (1.30×)` · `T#3: 0.5374 (4.27×)` · `S#4: 0.7301 (0.97×)` | `1` cảnh báo ở `T#3` (`404 px` thanh đứng chân sau) — fallback lấy IoU cao nhất |
| `PWD09648` | `OK` | `3 / 0` (`3`) | `1.562` | `1.345` | **`2.619`** | `2.094` | `S#0: 0.8743 (0.93×)` · `S#1: 0.8621 (0.89×)` · `S#2: 0.9248 (0.91×)` | Không (`0` cảnh báo) |
| `PWD09667` | `SKIPPED_NO_PROPS` | `0 / 0` (`0`) | `—` | `—` | `—` | `—` | Bỏ qua SAM (`α_prop = 0`) | Không |
| `PWD09671` | `SKIPPED_NO_PROPS` | `0 / 0` (`0`) | `—` | `—` | `—` | `—` | Bỏ qua SAM (`α_prop = 0`) | Không |
| `PWD09669` | `SKIPPED_NO_PROPS` | `0 / 0` (`0`) | `—` | `—` | `—` | `—` | Bỏ qua SAM (`α_prop = 0`) | Không |

---

## 4. Bảng đối chiếu 3 cột `E | F | G` ở độ phân giải `1024` (`683×1024`) & hiệu chỉnh tham số

### Tham số hằng có tên đã dùng & hiệu chỉnh theo số đo thật
- **Giữ nguyên mặc định đặc tả:** `DEFAULT_SOLID_OPEN_PX = 15`, `HYBRID_SAM_DILATE_PX = 12`, `HYBRID_DETAIL_TEX_MIN = 9.0`, `HYBRID_DETAIL_SAT_MIN = 0.12`, `HYBRID_FLAT_BG_TEX_MAX = 4.5`, `HYBRID_FLOOR_BAND_PX = 45`.
- **Hiệu chỉnh có dẫn chứng số đo cho mặt nạ phông phẳng sáng `P`:**
  - `HYBRID_FLAT_BG_LUMA_MIN: 0.85 → 0.78` và `HYBRID_FLAT_BG_SAT_MAX: 0.05 → 0.08`.
  - **Lý do vật lý & toán học:** trong lòng khung đôn gỗ (`PWD09579`, `PWD09716`), phông trắng studio bị mặt đôn phía trên che bóng nhẹ nên `luma/W = 0.78–0.85` và phản xạ màu gỗ ấm `sat_wb = 0.05–0.08` (nằm ngoài ngưỡng `0.85 / 0.05` ban đầu). Vì M0-01E định nghĩa `is_bg` là `luma/W ≥ 0.55 & sat_wb < 0.08`, tập `(luma/W ≥ 0.78) & (sat_wb < 0.08) & (tex < 4.5)` vẫn là **tập con chặt của `is_bg`** → chồng lấp với đạo cụ thật E bằng **`0 px`** trên `09579`/`09716` (`detail_loss` không đổi `0.000%`), trong khi loại thêm phông xám-trắng lọt vào SAM (`bg_flat` lọt trong F được dọn từ `358 → 2 px` trên `09579`, `16 → 1 px` trên `09716`, `370 → 8 px` trên `09648`; ở ngưỡng cũ `0.85 / 0.05`, số đo tương ứng `E | F | G` là `0 | 92 | 0 px`, `0 | 0 | 0 px`, `6 | 308 | 6 px`).

### Bảng số đo `E | F | G`
| Ảnh | Diện tích đạo cụ (%)<br>`E \| F \| G` | `floor_leak_band` 45 px (px)<br>`E \| F \| G` *(riêng `bg\|flat`)* | `detail_loss` tổng (% đạo cụ E)<br>`E \| F \| G` *(ngoài dải sàn 45 px)* | `bg_flat_in_prop` `P` (px)<br>`E \| F \| G` *(ngưỡng `0.85/0.05`)* | Số mảnh rời `tổng / ≥16px`<br>`E \| F \| G` | Khe đôn / ô bàn trong suốt (`% is_bg` vùng khoang trực tiếp \| `% is_bg` lỗ kín)<br>`E \| F \| G` |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `PWD09579` | `3.079 \| 3.565 \| 3.719` | `59 \| 61 \|` **`29`**<br>*(bg\|flat: `12 \| 4 \| 0`)* | `0.000 \| 6.925 \|` **`0.766%`** *(≤1%)*<br>*(ngoài dải sàn: `0.051%`)* | `0 \| 358 \|` **`2`**<br>*(0.85/0.05: `0 \| 92 \| 0`)* | `1/1 \| 32/5 \|` **`6/3`** | Khoang đôn: `99.65% \| 94.81% \|` **`96.34%`** *(≥F)*<br>Lỗ kín: `69.49% \| 77.90% \|` **`82.17%`** *(≥F)* |
| `PWD09716` | `5.860 \| 6.120 \| 6.435` | `80 \| 26 \|` **`26`**<br>*(bg\|flat: `42 \| 0 \| 0`)* | `0.000 \| 7.903 \|` **`1.630%`** *(>1%)*<br>*(ngoài dải sàn: **`0.046%`**)* | `0 \| 16 \|` **`1`**<br>*(0.85/0.05: `0 \| 0 \| 0`)* | `2/2 \| 6/4 \|` **`4/4`** | Khoang đôn: `98.57% \| 99.59% \|` **`97.76%`**<br>Lỗ kín: `75.01% \| 88.66% \|` **`99.03%`** *(≥F)* |
| `PWD09648` | `9.945 \| 7.733 \| 9.931` | `248 \| 6 \|` **`87`** *(G > F)*<br>*(bg\|flat: `92 \| 0 \| 6`)* | `0.000 \| 19.549 \|` **`2.262%`** *(>1%)*<br>*(ngoài dải sàn: **`0.168%`**)* | `40 \| 370 \|` **`8`**<br>*(0.85/0.05: `6 \| 308 \| 6`)* | `1/1 \| 61/19 \|` **`2/2`** | Ô chạm bàn: `85.40% \| 98.82% \|` **`87.32%`** *(>E)*<br>Lỗ kín: `95.49% \| 19.46% \|` **`94.01%`** *(>F)* |
| `PWD09667` | `0.0 \| 0.0 \| 0.0` | `0 \| 0 \| 0` | `0.0 \| 0.0 \| 0.0` | `0 \| 0 \| 0` | `0/0 \| 0/0 \| 0/0` | Không có đạo cụ — **bit-exact 100% với M0-01E (`max_diff = 0`)** |
| `PWD09671` | `0.0 \| 0.0 \| 0.0` | `0 \| 0 \| 0` | `0.0 \| 0.0 \| 0.0` | `0 \| 0 \| 0` | `0/0 \| 0/0 \| 0/0` | Không có đạo cụ — **bit-exact 100% với M0-01E (`max_diff = 0`)** |
| `PWD09669` | `0.0 \| 0.0 \| 0.0` | `0 \| 0 \| 0` | `0.0 \| 0.0 \| 0.0` | `0 \| 0 \| 0` | `0/0 \| 0/0 \| 0/0` | Không có đạo cụ — **bit-exact 100% với M0-01E (`max_diff = 0`)** |

### Giải thích trung thực các chỉ số lệch ngưỡng kỹ thuật
1. **`detail_loss` trên `PWD09716` (`1.630%`) và `PWD09648` (`2.262%`):**
   - Ngoài dải cấm 45 px đáy khung, `detail_loss` của G chỉ còn **`0.046%`** (`09716`) và **`0.168%`** (`09648`) — tức **đã khôi phục `> 99%` chi tiết hoa/cành/chạm gỗ phía trên** (cụm sen giữa bình `09648` và nụ sen trên miệng bình `09716` đã hiện lại đầy đủ).
   - Toàn bộ phần chênh còn lại (`1.584%` trên `09716` và `2.094%` trên `09648`) nằm **bên trong dải 45 px cuối bbox** do quy tắc 3(c) chủ động cấm `D` bù vào dải 45 px: ở `09716` đó chính là viền có vân của **mảng sàn thừa gầm đôn** (nhờ cấm nên mảng sàn thừa không quay lại!); còn ở `09648` (ảnh bán thân `three_quarter` bị cắt cạnh dưới `y=1023`, không có sàn đất), dải 45 px cắt ngang thanh gỗ chạm lọng sát mép dưới ảnh nên các nét chạm mảnh bị `opening(15×15)` bào mòn ở đáy không được `D` bù lại.
2. **`floor_leak_band` trên `PWD09648` (`G = 87 px` vs `F = 6 px`, `E = 248 px`):**
   - Trong `87 px` này chỉ có **`6 px` là `is_bg | flat_floor`**, còn **`81 px` là `is_shadow`** nằm trên bề mặt gỗ nâu tối của chân/khung bàn chạm ở `y = 978..1023` (ở F, 1 đối tượng SAM chung làm hụt khung chạm đáy bàn nên chỉ chạm `6 px`; ở G, đối tượng đặc `S#1` tách riêng bàn+bình nên SAM bao phủ đầy đủ thanh gỗ chạm đáy hơn, kéo theo `81 px` mặt gỗ phản xạ trung tính vốn bị M0-01E gắn nhãn `is_shadow`).
3. **Thanh trắng mỏng trên đợt gỗ tầng dưới `PWD09579`:**
   - Mặt nạ `P` đã dọn sạch các đốm sáng lơ lửng phía trên đợt đôn và giảm ~75% bề dày vùng sáng (`bg_flat` giảm `358 → 2 px`), nhưng sát mép tiếp giáp trực tiếp với đợt gỗ nâu sẫm (`y_1024 = 770..772`) vẫn còn 1 dải trắng mỏng ngang (`~120×9 px` trên khung 2K) vì cửa sổ `7×7` của `tex` (`±3 px`) trùm qua biên gỗ tối – tường trắng làm `tex` vọt lên `13–45 ≥ 4.5` nên không thoả `P` (`tex < 4.5`), đồng thời `T#2` (`517 px`) rơi vào nhánh fallback IoU `4.90×` diện tích.

---

## 5. Bảng vị trí + `z`/`r` liên tục & bảng LBM `B_t64` (1 bước, `seed = 42`)

### 5.1 Bảng cỡ cảnh, nội suy `z`/`r` & đặt vị trí (`1365×2048`)
| Ảnh | `face_ratio` | Nguồn (`framing_source`) | Nhãn cỡ cảnh | `z` | `r / H` | `r` (px) | `cut_edges` (`α_final`) | Nhánh vị trí | `scale` (`s`) | Hở đỉnh (%) |
| :--- | ---: | :--- | :--- | ---: | ---: | ---: | :--- | :--- | ---: | ---: |
| `PWD09579` | `0.0762` | `no_bottom_cut` | `full` | `1.0000` | `0.000000` | `0.00` | `[]` | `p3_horizon` | `0.277292` | `24.46%` |
| `PWD09716` | `0.0625` | `no_bottom_cut` | **`full`** | `1.0000` | `0.000000` | `0.00` | `['phải']` | **`p3_horizon`** | `0.291797` | `27.01%` |
| `PWD09648` | `0.1523` | `face_haar_frontal` | `three_quarter` | `1.1543` | `0.004115` | `8.43` | `['dưới', 'phải']` | `cut_anchor_bottom_right` | `0.291323` | `10.00%` |
| `PWD09667` | `0.2344` | `face_haar_frontal` | `half` | `1.3147` | `0.008440` | `17.29` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `9.26%` |
| `PWD09671` | `0.2852` | `face_haar_frontal` | `closeup` | `1.4840` | `0.013520` | `27.69` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `3.01%` |
| `PWD09669` | `0.2461` | `face_haar_frontal` | `closeup` | `1.3537` | `0.009610` | `19.68` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `5.00%` |

### 5.2 Bảng LBM `B_t64` (1 bước, `seed = 42`, bucket `768×1280`, 12/12 lượt `OK`)
| Ảnh | Nền | Trạng thái | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver (GB) | NaN / Đen | ECC TB / max (px) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| `PWD09579` | `plain` | `OK` | `18.694` | `11.961` | **`8.330`** | `7.702` | `False / False` | `0.360 / 0.558` |
| `PWD09579` | `bokeh` | `OK` | `17.483` | `11.952` | **`8.875`** | `7.702` | `False / False` | `0.360 / 0.558` |
| `PWD09716` | `plain` | `OK` | `18.810` | `12.012` | **`9.041`** | `7.426` | `False / False` | `0.332 / 0.455` |
| `PWD09716` | `bokeh` | `OK` | `16.875` | `12.534` | **`8.875`** | `7.426` | `False / False` | `0.332 / 0.455` |
| `PWD09648` | `plain` | `OK` | `18.601` | `12.201` | **`8.890`** | `7.426` | `False / False` | `0.166 / 0.295` |
| `PWD09648` | `bokeh` | `OK` | `16.909` | `12.108` | **`8.876`** | `7.702` | `False / False` | `0.353 / 0.638` |
| `PWD09667` | `plain` | `OK` | `18.896` | `11.973` | **`9.041`** | `7.426` | `False / False` | `0.542 / 0.947` |
| `PWD09667` | `bokeh` | `OK` | `16.580` | `12.484` | **`8.875`** | `7.426` | `False / False` | `0.600 / 1.001` |
| `PWD09671` | `plain` | `OK` | `19.514` | `11.837` | **`8.878`** | `7.426` | `False / False` | `0.200 / 0.387` |
| `PWD09671` | `bokeh` | `OK` | `16.146` | `12.362` | **`8.877`** | `7.426` | `False / False` | `0.152 / 0.354` |
| `PWD09669` | `plain` | `OK` | `19.237` | `12.628` | **`9.049`** | `7.426` | `False / False` | `0.502 / 0.924` |
| `PWD09669` | `bokeh` | `OK` | `16.745` | `12.153` | **`8.840`** | `7.426` | `False / False` | `0.460 / 0.873` |

---

## 6. Đường dẫn `crops.jpg`, `compare.jpg`, `prompts.jpg`, `contact.jpg` & kiểm kê chi tiết thừa/hụt còn thấy ở G (trên khung 2K `1365×2048`)

- **Ảnh cắt phóng 4 vùng khó (`E | F | G`):** [crops.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/crops.jpg)
- **Ảnh tổng hợp 6 cỡ cảnh G (`contact.jpg`):** [contact.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/contact.jpg)
- **Đường dẫn từng cặp ảnh:**
  1. `PWD09579`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09579_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09579_x_12/prompts.jpg) · [alpha_prop_hybrid.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09579_x_12/alpha_prop_hybrid.png)
  2. `PWD09716`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09716_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09716_x_12/prompts.jpg) · [alpha_prop_hybrid.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09716_x_12/alpha_prop_hybrid.png)
  3. `PWD09648`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09648_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09648_x_12/prompts.jpg) · [alpha_prop_hybrid.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09648_x_12/alpha_prop_hybrid.png)
  4. `PWD09667`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09667_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09667_x_12/prompts.jpg) · [alpha_prop_hybrid.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09667_x_12/alpha_prop_hybrid.png)
  5. `PWD09671`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09671_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09671_x_12/prompts.jpg) · [alpha_prop_hybrid.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09671_x_12/alpha_prop_hybrid.png)
  6. `PWD09669`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09669_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09669_x_12/prompts.jpg) · [alpha_prop_hybrid.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/PWD09669_x_12/alpha_prop_hybrid.png)

### Kiểm kê trung thực từng chi tiết thừa / hụt còn thấy ở G (`quotient_bokeh_2k` & `crops.jpg`)

1. **`PWD09648`:**
   - **Đã khắc phục hoàn toàn so với F:** cụm 2 bông sen hồng + gương sen + cuống xanh giữa miệng bình đã hiện lại sắc nét, hết mảng lem đen-trắng rách nát của F; các cánh hoa rụng trên mặt bàn và khung chạm gỗ dưới bàn sạch, thông thoáng.
   - **Chi tiết còn hụt/thừa ở G:**
     - **Khuyết chóp cánh sen hồng nhạt chính giữa** (`x≈1182..1220, y≈995..1040`, cỡ `~38×45 px`, thấy rõ ở hàng 1 `crops.jpg`): lòng chóp cánh sen rất mịn và nhạt (`tex < 9`, `sat_wb < 0.12`) nên cả `S` lẫn `D` đều không lấy, tạo 1 vết khuyết nhỏ lộ nền tối phía sau chóp cánh.
     - **Mẩu nền sáng nhỏ cạnh cánh hoa rụng sát mép phải mặt bàn** (`x≈1338..1362, y≈1638..1660`, cỡ `~24×22 px`).
     - Thanh gỗ ngang mỏng sát biên đáy ảnh (`y≈2038..2048`) hở nhẹ ở phần bị cắt đáy.

2. **`PWD09716`:**
   - **Đã khắc phục hoàn toàn so với E & F:** xoá sạch mảng sàn trắng xám lớn `~125×95 px` sát mặt đất của E; mặt đợt gỗ tầng dưới phẳng mịn liền khối (hết các vết thủng lốm đốm trên mặt đợt gỗ của F — hàng 2 `crops.jpg`); cánh hoa rụng bên trái đáy bình và cụm cuống/gương sen trên miệng bình liền lạc trở lại (hết vụn hồng lem trên mặt đôn của F — hàng 4 `crops.jpg`).
   - **Chi tiết còn thừa/hụt ở G:**
     - **Tam giác xám nhạt nhỏ dưới gầm thanh ngang đợt gỗ tầng dưới** (`x≈138..172, y≈1842..1862`, cỡ `~34×20 px`, sát bên trái chân đôn trước-phải ở hàng 2 `crops.jpg`): do đối tượng mảnh `T#3` (`404 px`) rơi vào nhánh cảnh báo fallback IoU (`4.27×` diện tích) nở nhẹ ra vùng bóng sàn ngay dưới đợt gỗ (cao hơn dải chân 45 px nên không bị cắt).
     - **Chóp hồng rất nhạt của 2 nụ sen bên trái miệng bình** (`x≈65..135, y≈915..975`, cỡ `~22×28 px`/nụ, hàng 4 `crops.jpg`): vốn đã vắng trong `prop_e` của M0-01E (`sat_wb < 0.08, luma/W ≥ 0.55`) và nằm ngoài khối đặc nên vẫn chỉ giữ được phần đài/cuống xanh như E.
     - Phần voan hồng bán trong suốt (`α_person ≈ 1`) giữ nguyên như E/F (thuộc phạm vi M3).

3. **`PWD09579`:**
   - **Đã khắc phục so với E & F:** sạch chấm xám gót chân đôn trái của E; giữ nguyên vẹn đợt gỗ tầng dưới; xoá hết các đốm trắng lơ lửng phía trên đợt gỗ và lấp lại các nét chạm khắc gỗ bị đứt ở F (`detail_loss = 0.766% ≤ 1%`, `floor_leak_band = 29 px < 61 px`).
   - **Chi tiết thừa còn thấy ở G:**
     - **Dải viền trắng ngang mảnh sát mép trên-sau đợt gỗ tầng dưới** (`x≈386..508, y≈1675..1684`, cỡ `~122×9 px`, hàng 3 `crops.jpg`): đã gọn và sạch đốm rời hơn F nhưng chưa mất hẳn vì 3–4 hàng pixel tường trắng tiếp giáp trực tiếp cạnh gỗ nâu sẫm có `tex` cửa sổ `7×7` bị vọt lên `13–45` (không lọt `P`), cộng với `T#2` (`517 px`) fallback IoU `4.90×` diện tích.
     - Vài chấm sáng li ti `~3×4 px` trong khe chạm lọng hẹp dưới mặt đôn (`y≈1238..1262`) và tà váy voan mỏng kéo sàn (`α_person`).

4. **`PWD09667`, `PWD09671`, `PWD09669`:**
   - Giống hệt M0-01E từng pixel (`max_diff = 0.000000`), không phát sinh bất kỳ chi tiết thừa mới nào.

---

## 7. Kết quả `ruff`, `unittest`, 0 PID sót & `git status`

- `.venv/bin/ruff check tools tests` → `All checks passed!` (exit `0`).
- `.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v` → `Ran 47 tests in 1.531s — OK` (exit `0`, gồm 42 test M0-01…M0-01F + 5 test mới M0-01G).
- Kiểm 0 PID sót: `summary.json` ghi `"stray_worker_pids": []`; lệnh `ps -eo pid,command | grep -E '[p]oc_birefnet_mask|[p]oc_lbm_relight|[p]oc_sam_props'` trả `0 stray workers`.
- `/Users/phuthanh/LLMLocalAI/`: hoàn toàn không đổi (chỉ đọc).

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
?? tools/poc_birefnet_mask.py
?? tools/poc_common.py
?? tools/poc_lbm_relight.py
?? tools/poc_sam_props.py
?? uv.lock
```

---

## 8. Vấn đề cần Claude / người dùng quyết

- **Việc ngoài TASK do người dùng yêu cầu thêm:** **Không có.**
- **Đề xuất kỹ thuật nhỏ sau khi người dùng chấm [crops.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01g_out/crops.jpg) (ngoài phạm vi hiện tại — chỉ ghi đề xuất, chưa tự làm):**
  1. **Nếu chất lượng G trên `crops.jpg` đã đủ đạt cho PoC M0:** chốt kiến trúc mask đạo cụ lai cho `M1-02` và chuyển sang `M0-02` / `M0-03` (các vết nhỏ vài chục px ở biên đôn/cánh hoa vốn nằm đúng vai trò cứu nét 1 nét cọ trên Layer 3 PSD hoặc ViTMatte crop viền ở `M1-02`).
  2. **Nếu muốn xử lý nốt 3 vết nhỏ vừa chỉ ra ở mục 6 khi đưa vào `M1-02`:**
     - *Bỏ đối tượng `thin` khi không mặt nạ SAM nào thoả `[0.5, 1.5]×` diện tích* (thay vì fallback lấy mask nở `4.3×–4.9×`, vì bản thân chi tiết mảnh đã có nhánh `D` giữ lại): sẽ xoá ngay tam giác xám `~34×20 px` dưới đợt đôn `09716` (`T#3` nở `4.27×`) và giảm nở viền ở `T#2` `09579` (`4.90×`).
     - *Tính `tex` cho mặt nạ `P` bằng cửa sổ một phía hoặc `erode`/`masked-std` trên vùng `luma/W ≥ 0.70`*: tránh việc gỗ nâu sẫm cạnh đó làm vọt `std 7×7` lên `13–45`, sẽ cắt dứt điểm 3 hàng pixel của dải trắng mỏng `~122×9 px` sát mép trên đợt đôn `09579`.
     - *Lấp lỗ kín nhỏ `< 400 px` không chứa `is_bg` bên trong bông hoa `D`*: sẽ điền đầy vết khuyết chóp cánh sen mịn `~38×45 px` ở hàng 1 `crops.jpg` (`09648`).
