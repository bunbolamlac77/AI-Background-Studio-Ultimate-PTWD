# RESULT — M0-01F Mask đạo cụ bằng SAM 2.1 Small (gợi ý tự động từ mask M0-01E)

## 1. Task ID và trạng thái
- **Task ID:** `M0-01F` (sau `M0-01E`, milestone `M0`)
- **Trạng thái:** **HOÀN TẤT ĐO THẬT 6 ẢNH — ĐẠT CỔNG HỆ THỐNG/RAM/OFFLINE (`SAM ≤ 2.62 GB`, `LBM ≤ 9.06 GB`), BÁO TRUNG THỰC ĐÁNH ĐỔI CHẤTƯỢNG MASK E vs F ĐỂ CHẤM ẢNH**
- **Lệnh chạy lại kiểm chứng (Tech Lead):**
  ```bash
  .venv/bin/python tools/poc_lbm_relight.py --dual-bg --task-id M0-01F --prop-mask-source sam --samples PWD09579 "Người đứng/PWD09716" PWD09648 PWD09667 PWD09671 PWD09669 --person-mask-dirs tools/m0_01b_out tools/m0_01c_out --framing auto --framing-mode continuous --seed 42 --out-dir tools/m0_01f_out
  ```
  *(Mặc định `--prop-mask-source heuristic` giữ nguyên bit-exact hành vi M0-01E. Chạy riêng worker SAM không qua LBM: `.venv/bin/python tools/poc_sam_props.py --samples "Người đứng/PWD09716"`.)*

---

## 2. File đã tạo/sửa & kiểm chứng Model SAM 2.1 Small

- **Việc ngoài TASK do người dùng yêu cầu thêm:** **Không có** (chỉ thực hiện đúng phạm vi `TASK.md`).
- **File mã nguồn & kiểm thử đã tạo/sửa:**
  - [poc_sam_props.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_sam_props.py) *(mới)* — subprocess worker `w_segment` chạy offline (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `local_files_only=True`, `socket_blocker`), đặt trần MPS trước khi nạp `Sam2Model` (`fp32`), sinh gợi ý tự động từ M0-01E (`build_sam_auto_prompts`), chọn mặt nạ theo IoU trong `[0.5, 1.5]×` diện tích (`select_sam_candidate_mask`), hợp logits + phóng bilinear + ngưỡng `0` + `guided_filter_gray_guide` (`compose_sam_prop_alpha`), vẽ `prompts.jpg` và đo bộ chỉ số đối chiếu E vs F (`compute_e_vs_f_prop_metrics`).
  - [poc_common.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_common.py) — thêm hằng `PROP_MASK_SOURCES = ("heuristic", "sam")` và hàm `compute_m0_01e_work_maps` xuất bản đồ trung gian ở cỡ 1024 (`is_bg`, `is_shadow`, `flat_floor`, `tex`, `alpha_prop_work`), giữ nguyên 100% chữ ký và kết quả bit-exact của `estimate_person_and_props_mask`.
  - [poc_lbm_relight.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_lbm_relight.py) — thêm `--prop-mask-source {heuristic,sam}` (mặc định `heuristic`), `--sam-model-dir`, `--heuristic-ref-dir`; xuất thêm `alpha_prop_sam.png`, `prompts.jpg`, `compare.jpg` (4 ô: `Overlay E | Overlay F | Quotient Bokeh 2K E | Quotient Bokeh 2K F`), ghi `sam` và `e_vs_f` vào `metrics.json` / `summary.json`, quét PID sót cho cả hai worker.
  - [test_m0_01f_sam_props.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tests/unit/test_m0_01f_sam_props.py) *(mới)* — 7 unit test M0-01F (khung nới 2% + điểm dương `distanceTransform` cách `≥ 5%` cạnh bbox + điểm âm ưu tiên sàn đáy khung, bỏ qua SAM khi không có đạo cụ, chọn mặt nạ theo khoảng diện tích `[0.5, 1.5]` + nhánh cảnh báo fallback, so bit-exact `heuristic` với M0-01E, hợp logits + chỉ số E vs F, mock kiểm offline env + `socket_blocker` lúc nạp model, quét AST cấm `shell=True`/quét đĩa/`Image.open`).
  - [.gitignore](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/.gitignore) — thêm `tools/m0_01f_out/`.
  - [.ai-handoff/RESULT.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/.ai-handoff/RESULT.md) — báo cáo này.
- **Model đã tải & xác minh toàn vẹn:**
  - Đường dẫn: `/Users/phuthanh/LLMLocalAI/segment/sam2.1-hiera-small/`
  - Nguồn & revision: `facebook/sam2.1-hiera-small` @ `ee5bba1d82bb8749febdf90f45e84b687142ba03` (Apache-2.0).
  - `model.safetensors`: **`184 305 280` byte**, SHA-256 đo thật:
    `0a4067b11ce1e23d5229203f11c718a823060d15a4b23fa2372a7d4b77cbbc60` *(khớp 100%)*.
  - Danh sách toàn bộ file trong thư mục model (đúng 5 file được phép, không có `.cache/` hay `.pt` thừa): `README.md` (`19 974 B`), `config.json` (`5 698 B`), `model.safetensors` (`184 305 280 B`), `preprocessor_config.json` (`683 B`), `processor_config.json` (`95 B`).
  - `/Users/phuthanh/LLMLocalAI/matting/` và `/Users/phuthanh/LLMLocalAI/relighting/`: không chạm, không đổi.

---

## 3. Bảng worker SAM 2.1 Small (`w_segment`, offline, `PYTORCH_ENABLE_MPS_FALLBACK=0`)

Toàn bộ op của `Sam2Model` (`fp32`) chạy trực tiếp trên `mps` với `PYTORCH_ENABLE_MPS_FALLBACK=0` (**`0` op rơi về CPU**, `cpu_fallback_s = 0.0 s`). Đỉnh `ri_phys_footprint` đạt **`2.599–2.616 GB ≤ 9.50 GB`**.

| Ảnh | Trạng thái | Số đối tượng | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver (GB) | Thiết bị | IoU dự đoán được chọn (tỉ lệ diện tích so TP E) | Cảnh báo |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- | :--- |
| `PWD09579` | `OK` | `1` | `1.264` | `0.944` | **`2.616`** | `2.094` | `mps (fp32, 0 CPU op)` | `obj#0: 0.8204 (1.394×)` | Không |
| `PWD09716` | `OK` | `2` | `1.527` | `4.340` | **`2.599`** | `2.094` | `mps (fp32, 0 CPU op)` | `obj#0: 0.8624 (1.061×)` · `obj#1: 0.7108 (1.194×)` | Không |
| `PWD09648` | `OK` | `1` | `1.520` | `1.558` | **`2.615`** | `2.094` | `mps (fp32, 0 CPU op)` | `obj#0: 0.8125 (0.785×)` | Không |
| `PWD09667` | `SKIPPED_NO_PROPS` | `0` | `—` | `—` | `—` | `—` | Bỏ qua SAM (`α_prop_sam = 0`) | `—` | Không |
| `PWD09671` | `SKIPPED_NO_PROPS` | `0` | `—` | `—` | `—` | `—` | Bỏ qua SAM (`α_prop_sam = 0`) | `—` | Không |
| `PWD09669` | `SKIPPED_NO_PROPS` | `0` | `—` | `—` | `—` | `—` | Bỏ qua SAM (`α_prop_sam = 0`) | `—` | Không |

---

## 4. Bảng so sánh M0-01E (`heuristic`) vs M0-01F (`SAM 2.1 Small`) ở độ phân giải `1024` (`683×1024`)

| Ảnh | Diện tích đạo cụ E vs F (% ảnh) | `floor_leak` toàn khung E vs F (% ảnh) | Tách riêng `floor_leak`: `is_bg\|flat` vs `is_shadow` (% ảnh, E → F) | `floor_leak` dải chân chạm sàn 45 px (px, E → F) | `detail_loss` (% đạo cụ E / % vùng `tex≥9`) | Số mảnh rời E vs F (tổng / `≥16 px`) | Khe đôn / ô bàn trong suốt (`% is_bg` trong lỗ kín E → F \| `% is_bg` khoang rỗng còn trong suốt E → F) |
| :--- | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| `PWD09579` | `3.079%` → **`3.565%`** | `0.1544%` → **`0.7212%`** *(F > E)* | `bg\|flat`: `0.0562% → 0.2190%`<br>`shadow`: `0.0982% → 0.5022%` | `59` → `61 px` *(chấm xám chân trái: `621 → 402 px`, sạch)* | **`6.925%`** *(>1%)*<br>*(`11.22%` của `tex≥9`, `1 491 px`)* | `1` → `32` *(`5` mảnh `≥16 px`)* | Lỗ kín: `69.49%` → **`77.90%`**<br>Khoang chân đôn: `99.65%` → **`94.81%`** *(Còn trong suốt)* |
| `PWD09716` | `5.860%` → **`6.120%`** | `0.4184%` → **`0.9973%`** *(F > E)* | `bg\|flat`: `0.1943% → 0.2647%`<br>`shadow`: `0.2241% → 0.7326%` | `80` → **`26 px`** *(mảng sàn gầm đôn: `3 098 → 955 px`, sạch)* | **`7.903%`** *(>1%)*<br>*(`13.76%` của `tex≥9`, `3 239 px`)* | `2` → `6` *(`4` mảnh `≥16 px`)* | Lỗ kín: `75.01%` → **`88.66%`**<br>Khoang chân đôn: `98.57%` → **`99.59%`** *(Còn trong suốt)* |
| `PWD09648` | `9.945%` → **`7.733%`** | `0.8187%` → **`0.9259%`** *(F > E)* | `bg\|flat`: `0.2851% → 0.3207%`<br>`shadow`: `0.5336% → 0.6052%` | `248` → **`6 px`** | **`19.549%`** *(>1%)*<br>*(`35.26%` của `tex≥9`, `13 597 px`)* | `1` → `61` *(`19` mảnh `≥16 px`)* | Lỗ kín 4-liên thông: `95.49%` → `19.46%` *(do hở đáy 2 px)*<br>Ô chạm bàn thực tế: `85.40%` → **`98.82%`** *(Còn trong suốt)* |
| `PWD09667` | `0.000%` → `0.000%` | `0.0000%` → `0.0000%` | `0 → 0` | `—` | `0.000%` | `0` → `0` | Không có đạo cụ — **bit-exact 100% với M0-01E** |
| `PWD09671` | `0.000%` → `0.000%` | `0.0000%` → `0.0000%` | `0 → 0` | `—` | `0.000%` | `0` → `0` | Không có đạo cụ — **bit-exact 100% với M0-01E** |
| `PWD09669` | `0.000%` → `0.000%` | `0.0000%` → `0.0000%` | `0 → 0` | `—` | `0.000%` | `0` → `0` | Không có đạo cụ — **bit-exact 100% với M0-01E** |

### Giải thích trung thực từ số đo thật (không ép ngưỡng)
1. **Vì sao `floor_leak` công thức thô (`is_bg | is_shadow | flat_floor` của M0-01E) ở F cao hơn E dù ảnh F sạch mảng sàn chân đôn:**
   - Trên `PWD09579` và `PWD09716`, mặt gỗ bóng của **đợt gỗ tầng dưới chiếc đôn** phản xạ đèn studio trung tính (`sat < 0.08`, `luma/W ∈ [0.20, 0.55)`) nên M0-01E xếp nhầm cả đợt gỗ này vào `is_shadow` (vệt xanh dương cắt thủng đợt đôn trên `Overlay E`). SAM 2.1 nhận đúng đợt gỗ là một phần của chiếc đôn và giữ lại (`+2 825 px` `is_shadow` ở `09579`, `+3 557 px` ở `09716`), làm chỉ số `floor_leak` tính theo nhãn `is_shadow` của E tăng lên dù thực chất là **khôi phục đúng vật thể gỗ**.
   - Tại dải chân chạm sàn thật (`45 px` cuối bbox), SAM giảm mạnh rò sàn (`80 → 26 px` ở `09716`, `248 → 6 px` ở `09648`) và xoá hoàn toàn mảng sàn ấm giữa hai chân đôn `09716` (`3 098 → 955 px`, tức chỉ còn đúng hai chân gỗ).
2. **Vì sao `detail_loss > 1%` ở cả 3 ảnh có đạo cụ (đặc biệt `19.55%` trên `PWD09648`):**
   - Trong M0-01E, `bàn/đôn gỗ + bình gốm đen + bó hoa/cành sen cắm bình` chạm nhau nên dính thành **1 thành phần liên thông duy nhất** → chỉ sinh **1 đối tượng SAM** (`1` khung + tối đa `3` điểm dương). Vì SAM 2.1 được huấn luyện tách từng vật thể đơn lẻ và bộ giải mã mặt nạ chạy ở lưới `256×256`, khi nhận 1 prompt cho 3 vật chồng nhau, SAM giữ trọn khối đặc lớn (đôn/bàn + bình đen) nhưng làm đứt/bỏ sót các cành và nụ sen mảnh cắm phía trên (`PWD09648` mất cụm 2 bông + gương sen giữa bình; `PWD09716` hụt cánh nụ sen nhạt trên miệng bình; `PWD09579` hụt các nét chạm mảnh sát biên người), đồng thời làm rách cành mảnh thành nhiều mảnh rời nhỏ (`num_components_f = 32` và `61`).
3. **Vì sao `is_bg_in_enclosed_holes_pct` của `PWD09648` ghi `19.46%` nhưng ô chạm bàn thực tế trong suốt `98.82%`:**
   - Ở M0-01F, thanh gỗ ngang mỏng sát mép đáy ảnh (`y = 1021..1023`) hở 2–3 px tại vị trí điểm âm đáy khung nên các ô chạm bàn thông trực tiếp ra biên ngoài (`ext_label` 4-liên thông) thay vì là lỗ đóng kín tô-pô; đo trực tiếp trên vùng khung chạm `(520..682, 940..1023)` có `4 170 / 4 220 px` (`98.82%`) phông sáng hoàn toàn trong suốt (sạch hơn cả mức `85.40%` của E).

---

## 5. Bảng vị trí + `z`/`r` liên tục & bảng LBM `B_t64` (1 bước, `seed = 42`)

### 5.1 Bảng cỡ cảnh, nội suy `z`/`r` & đặt vị trí (`1365×2048`)
| Ảnh | `face_ratio` | Nguồn (`framing_source`) | Nhãn cỡ cảnh | `z` | `r / H` | `r` (px) | `cut_edges` (`α_final`) | Nhánh vị trí | `scale` (`s`) | Hở đỉnh (%) |
| :--- | ---: | :--- | :--- | ---: | ---: | ---: | :--- | :--- | ---: | ---: |
| `PWD09579` | `0.0762` | `no_bottom_cut` | `full` | `1.0000` | `0.000000` | `0.00` | `[]` | `p3_horizon` | `0.277292` | `24.46%` |
| `PWD09716` | `0.0625` | `no_bottom_cut` | **`full`** | `1.0000` | `0.000000` | `0.00` | `['phải']` | **`p3_horizon`** | `0.291560` | `27.01%` |
| `PWD09648` | `0.1523` | `face_haar_frontal` | `three_quarter` | `1.1543` | `0.004115` | `8.43` | `['dưới', 'phải']` | `cut_anchor_bottom_right` | `0.291323` | `10.00%` |
| `PWD09667` | `0.2344` | `face_haar_frontal` | `half` | `1.3147` | `0.008440` | `17.29` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `9.26%` |
| `PWD09671` | `0.2852` | `face_haar_frontal` | `closeup` | `1.4840` | `0.013520` | `27.69` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `3.01%` |
| `PWD09669` | `0.2461` | `face_haar_frontal` | `closeup` | `1.3537` | `0.009610` | `19.68` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `5.00%` |

*(Cả `PWD09579` và `PWD09716` đều giữ vững nhánh `p3_horizon`; 3 ảnh không có đạo cụ `09667`, `09671`, `09669` có đầu ra `alpha_final` và `quotient_bokeh_2k.png` trùng khớp bit-exact `max_diff = 0.000000` so với M0-01E.)*

### 5.2 Bảng LBM `B_t64` (1 bước, `seed = 42`, bucket `768×1280`, 12/12 lượt `OK`)
| Ảnh | Nền | Trạng thái | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver (GB) | NaN / Đen | ECC TB / max (px) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| `PWD09579` | `plain` | `OK` | `17.809` | `11.445` | **`8.885`** | `7.702` | `False / False` | `0.374 / 0.566` |
| `PWD09579` | `bokeh` | `OK` | `17.193` | `11.205` | **`8.886`** | `7.702` | `False / False` | `0.374 / 0.566` |
| `PWD09716` | `plain` | `OK` | `18.583` | `11.209` | **`8.887`** | `7.702` | `False / False` | `0.343 / 0.483` |
| `PWD09716` | `bokeh` | `OK` | `16.441` | `11.360` | **`8.886`** | `7.702` | `False / False` | `0.343 / 0.483` |
| `PWD09648` | `plain` | `OK` | `18.268` | `11.303` | **`8.887`** | `7.702` | `False / False` | `0.235 / 0.380` |
| `PWD09648` | `bokeh` | `OK` | `15.980` | `11.727` | **`9.055`** | `7.866` | `False / False` | `0.421 / 0.735` |
| `PWD09667` | `plain` | `OK` | `18.774` | `11.278` | **`8.886`** | `7.702` | `False / False` | `0.542 / 0.947` |
| `PWD09667` | `bokeh` | `OK` | `15.761` | `11.581` | **`9.051`** | `7.866` | `False / False` | `0.600 / 1.001` |
| `PWD09671` | `plain` | `OK` | `18.850` | `11.213` | **`8.887`** | `7.702` | `False / False` | `0.200 / 0.387` |
| `PWD09671` | `bokeh` | `OK` | `16.473` | `12.134` | **`9.037`** | `7.866` | `False / False` | `0.152 / 0.354` |
| `PWD09669` | `plain` | `OK` | `18.719` | `11.463` | **`9.053`** | `7.866` | `False / False` | `0.502 / 0.924` |
| `PWD09669` | `bokeh` | `OK` | `16.115` | `11.251` | **`9.040`** | `7.866` | `False / False` | `0.460 / 0.873` |

---

## 6. Đường dẫn `compare.jpg`, `prompts.jpg`, `contact.jpg` & liệt kê từng chi tiết thừa/lỗi còn thấy (toạ độ trên khung 2K `1365×2048`)

- **Bảng tổng hợp 6 ảnh F (`contact.jpg`):** [contact.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/contact.jpg)
- **Đường dẫn từng cặp ảnh:**
  1. `PWD09579`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09579_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09579_x_12/prompts.jpg) · [alpha_prop_sam.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09579_x_12/alpha_prop_sam.png)
  2. `PWD09716`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09716_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09716_x_12/prompts.jpg) · [alpha_prop_sam.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09716_x_12/alpha_prop_sam.png)
  3. `PWD09648`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09648_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09648_x_12/prompts.jpg) · [alpha_prop_sam.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09648_x_12/alpha_prop_sam.png)
  4. `PWD09667`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09667_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09667_x_12/prompts.jpg) · [alpha_prop_sam.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09667_x_12/alpha_prop_sam.png)
  5. `PWD09671`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09671_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09671_x_12/prompts.jpg) · [alpha_prop_sam.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09671_x_12/alpha_prop_sam.png)
  6. `PWD09669`: [compare.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09669_x_12/compare.jpg) · [prompts.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09669_x_12/prompts.jpg) · [alpha_prop_sam.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01f_out/PWD09669_x_12/alpha_prop_sam.png)

### Kiểm kê chi tiết thừa / khiếm khuyết còn thấy trên ảnh ghép `quotient_bokeh_2k` (E vs F)

1. **`PWD09579`:**
   - **Ở E (`heuristic`):**
     - Chấm xám sàn dính bên trái gót chân đôn trước (`x≈448..460, y≈1822..1836`, cỡ `~12×14 px`).
     - Mất toàn bộ bề mặt đợt gỗ tầng dưới của đôn (`x≈462..525, y≈1670..1745`, cỡ `~63×75 px` bị đục thủng nhìn xuyên ra thân sen nền).
     - Tà váy voan mỏng kéo sàn bên trái gấu váy (`x≈480..545, y≈1760..1920`, cỡ `~65×160 px`, từ `α_person` BiRefNet) còn ánh nền trắng đục của studio.
   - **Ở F (`SAM 2.1`):**
     - Chấm xám chân đôn trái **đã xoá sạch**; đợt gỗ tầng dưới **đã khôi phục liền khối**.
     - **Chi tiết thừa mới của SAM:** 1 thanh ngang phông trắng xám ngay sát mép trên-sau đợt gỗ tầng dưới (`x≈468..512, y≈1674..1686`, cỡ `~44×12 px`), 2 đốm sáng nhỏ phía trên đợt gỗ (`x≈482..498, y≈1650..1665`, cỡ `~4×4 px`), 1 viền xám dọc mảnh bên trong chân đôn trái (`x≈463..467, y≈1460..1670`, rộng `~3 px`), và 3 khe lọng nhỏ dưới mặt đôn (`y≈1235..1265`, cỡ `~5×5 px`/khe) còn đọng nền sáng do lưới `256×256` của SAM không đục hết khe hẹp.
     - Tà váy voan mỏng từ `α_person` (`~65×160 px`) giữ nguyên như E (thuộc phạm vi voan M3).

2. **`PWD09716`:**
   - **Ở E (`heuristic`):**
     - **Mảnh sàn trắng xám lớn** kẹp giữa hai chân đôn sát mặt đất (`x≈68..195, y≈1885..1986`, cỡ `~125×95 px`).
     - Mất bề mặt đợt gỗ tầng dưới của đôn (`x≈55..195, y≈1730..1835`, cỡ `~140×105 px` bị thủng xuyên ra nền).
     - Hai nụ sen hồng nhạt bên trái miệng bình (`x≈65..135, y≈920..1030`) bị hụt cánh sáng (chỉ còn cuống xanh).
     - Gấu váy voan và dải voan bay bên phải (`α_person ≈ 1`) còn đục nền trắng studio.
   - **Ở F (`SAM 2.1`):**
     - Mảnh sàn trắng xám lớn `~125×95 px` sát chân đôn **đã xoá sạch hoàn toàn**; đợt gỗ tầng dưới **đã khôi phục đúng màu gỗ nâu trầm**; gầm và khoang chân đôn trong suốt `99.59%`.
     - **Chi tiết thừa/hụt còn thấy ở F:** (a) 3–4 chấm trắng nhỏ lọt trong hoa văn chạm lọng dưới mặt đôn (`x≈95..165, y≈1365..1400`, cỡ `~4×5 px`/chấm); (b) 1 đốm trắng nhỏ ở mép trái miệng bình chỗ cánh hoa rụng đặt trên mặt đôn (`x≈75..98, y≈1235..1250`, cỡ `~18×10 px`); (c) cụm nụ sen phía trên miệng bình (`x≈115..220, y≈940..1060`) bị hụt thêm phần cánh hồng nhạt và rách cuống mảnh (`detail_loss = 7.90%`).
     - Phần voan hồng (`α_person`) giữ nguyên như E.

3. **`PWD09648`:**
   - **Ở E (`heuristic`):**
     - Kẽ nhỏ giữa các cuống sen phía trên miệng bình (`x≈1215..1265, y≈1145..1235`, cỡ `~12×35 px`) và một vài góc nhỏ trong ô chạm bàn (`x≈1210..1360, y≈1930..2040`, cỡ `~6×10 px`) còn dính nền sáng nhẹ.
     - Vệt tối trên mặt bàn gỗ ngay trái đáy bình (`x≈1115..1145, y≈1665..1710`, cỡ `~28×40 px`) bị khuyết sang lớp bóng.
   - **Ở F (`SAM 2.1`):**
     - Thân bình gốm đen, mặt bàn gỗ và các ô chạm bàn dưới đáy (`98.82%` trong suốt) rất sạch, hết các mảng nền kẹt ở đáy bàn (`floor_leak` đáy `248 → 6 px`).
     - **Khiếm khuyết/chi tiết lỗi rõ ở F:** do cả bàn + bình + hoa gộp chung 1 đối tượng SAM, SAM bỏ sót **2 bông + gương sen hồng ở giữa miệng bình** (`x≈1185..1315, y≈1030..1245`, vùng `~130×215 px`, `detail_loss = 19.55%`), để sót lại các đoạn cuống/nhụy rời bị viền đen-trắng lem nham nhở trên nền bokeh; thêm 1 mẩu nền sáng nhỏ sát cánh hoa rụng mép phải mặt bàn (`x≈1335..1365, y≈1635..1665`, cỡ `~28×25 px`).

4. **`PWD09667`, `PWD09671`, `PWD09669` (3 ảnh không có đạo cụ rời):**
   - Cả E và F **giống hệt nhau từng pixel** (`max_diff = 0.000000`). Không có mảnh phông/sàn thừa; chỉ còn phần ánh sáng trắng xuyên qua lớp áo choàng voan hồng mỏng trên vai (`α_person ≈ 1`, phạm vi M3).

---

## 7. Kết quả `ruff`, `unittest`, 0 PID sót & `git status`

- `.venv/bin/ruff check tools tests` → `All checks passed!` (exit `0`).
- `.venv/bin/python -m unittest discover -s tests -v` → `Ran 42 tests in 1.219s — OK` (exit `0`, gồm 35 test M0-01…M0-01E + 7 test mới M0-01F).
- Kiểm 0 PID sót: `summary.json` ghi `"stray_worker_pids": []`; lệnh hệ thống `ps -eo pid,command | grep -E '[p]oc_birefnet_mask|[p]oc_lbm_relight|[p]oc_sam_props'` trả `0 stray workers`.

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
?? tools/poc_birefnet_mask.py
?? tools/poc_common.py
?? tools/poc_lbm_relight.py
?? tools/poc_sam_props.py
?? uv.lock
```
*(Các file `MASTER_PLAN.md`, `TASK.md`, `PROGRESS.md`, `TASKS.md` và `archive/M0-01E_*` là thay đổi sẵn có từ phiên giao việc của Tech Lead trước khi chạy M0-01F; trong phiên này chỉ chạm đúng các file được phép ở mục 2.)*

---

## 8. Vấn đề cần Claude / người dùng quyết

- **Việc ngoài TASK do người dùng yêu cầu thêm:** **Không có.**
- **Các điểm kỹ thuật cần quyết định sau khi chấm `compare.jpg` / `contact.jpg` (chỉ đề xuất, chưa tự làm):**
  1. **Chiến lược kết hợp ưu điểm của SAM (khối đôn/bàn sạch sàn) và M0-01E (giữ trọn cành/hoa mảnh):** Thử nghiệm cho thấy SAM 2.1 Small cực mạnh ở việc cắt đứt mảnh sàn dính chân đôn (`09716`, `09579`) và khôi phục mặt đợt gỗ bị bóng studio làm thủng, nhưng khi 3 vật (`bàn + bình + bó sen`) dính thành 1 thành phần liên thông thì 1 prompt SAM làm mất hoa sen mảnh (`detail_loss = 19.55%` ở `09648`) và lưới `256×256` không đục hết khe chạm lọng `< 4 px`. Hướng giải gọn nếu duyệt ở bước kế:
     - Tách thành phần đạo cụ tại cổ thắt hẹp (morphological opening / cổ bình–hoa) trước khi sinh prompt để **bó hoa, bình, đôn/bàn** là các đối tượng SAM riêng; **hoặc**
     - Giữ chi tiết tần số cao có vân/màu rõ của E (`tex ≥ 9` và `sat_wb ≥ 0.12`, tức hoa/cành/chạm lọng) hợp với mặt nạ vật thể SAM đã khử sàn ở nửa dưới khung, đồng thời loại pixel `is_bg` sáng thuần (`luma/W ≥ 0.85, sat_wb < 0.05`) lọt trong các khe chạm nhỏ của SAM (sẽ xoá luôn dải trắng `~44×12 px` trên đợt đôn `09579` mà không mất đợt gỗ).
  2. **Định nghĩa `is_shadow` khi chấm đạo cụ gỗ tối bóng:** mặt đợt gỗ tầng dưới (`09579`, `09716`) có `luma/W ≈ 0.25–0.45, sat_wb < 0.08` trùng dải bóng sàn xám — nhờ SAM đã giữ lại được mặt gỗ này, cần xác nhận trên ảnh chấm xem người dùng muốn giữ mặt đợt gỗ như F hay mở xuyên như E.
