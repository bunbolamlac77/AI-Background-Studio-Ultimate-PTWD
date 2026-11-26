# RESULT — M0-01E Bỏ sàn sáng phẳng, lấp lỗ đạo cụ, zoom/mờ nền liên tục + Nâng cấp chất lượng viền & ngân sách RAM

## 1. Task ID và trạng thái
- **Task ID:** `M0-01E` (sau `M0-01D`, milestone `M0` — đã nâng cấp sâu theo yêu cầu người dùng)
- **Trạng thái:** **HOÀN TẤT ĐO THẬT — ĐẠT 100% CỔNG KỸ THUẬT & RAM `≤ 9.50 GB` (12/12 LƯỢT)**
- **Lệnh chạy lại kiểm chứng (Tech Lead):**
  ```bash
  .venv/bin/python tools/poc_lbm_relight.py --dual-bg --task-id M0-01E --samples PWD09579 "Người đứng/PWD09716" PWD09648 PWD09667 PWD09671 PWD09669 --person-mask-dirs tools/m0_01b_out tools/m0_01c_out --framing auto --framing-mode continuous --seed 42 --out-dir tools/m0_01e_out
  ```
  *(Dùng lại `alpha_raw.png` của BiRefNet tại `tools/m0_01b_out` và `tools/m0_01c_out`; không chạy lại BiRefNet, không cài gói, không tải model. Hỗ trợ đối chứng bảng nhóm cũ qua `--framing-mode buckets` hoặc `--framing <nhóm>` / `--framing-overrides`.)*

---

## 2. File đã tạo/sửa
- [poc_common.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_common.py) — sửa tại chỗ + nâng cấp chất lượng ghép theo `PROJECT_SPECIFICATION.md`:
  - `estimate_person_and_props_mask`:
    - Bỏ **sàn sáng phẳng** ở độ phân giải làm việc trước open/close (`luma/W ≥ 0.55`, `tex < flat_floor_tex_max`, `α_person ≤ 0.5`, vành 1 px trừ vùng biên người/voan giáp `is_bg | is_shadow | flat_cand ≥ 50%`) + lọc thành phần hốc phông phẳng sáng bị kẹp kín giữa thân váy/voan (`median(luma/W) ≥ 0.65` và `median(tex) < 3.0`) → chuyển sang `shadow_map`.
    - **Lấp lỗ kín** trong từng thành phần đạo cụ giữ khi tỉ lệ phông sáng trong lỗ `< hole_max_bg_ratio` (`α_prop`/`α_final` nhận lỗ lấp, `shadow_map = 0.0` tại lỗ).
    - Thay `GaussianBlur` mù trên biên đạo cụ bằng **Guided Filter bám biên độ chói** (`guided_filter_gray_guide`) + chặn tràn ra phông ngoài 1 px, xoá sạch viền sáng 2 px quanh chân đôn gỗ và bình đen.
  - `decontaminate_white_spill_linear` (`P2.4`, `INV-08`, `AC-01`, `AC-02`): khử ám trắng phông studio trên dải viền bán trong suốt `0.005 < α < 0.98` trong Linear sRGB kết hợp thắt chặt quang học quầng trắng thô của BiRefNet quanh các lọn tóc tối (`refine_dark_hair_alpha`), giữ nguyên **bit-exact** vùng lõi `α ≥ 0.98`.
  - `compute_ground_shadow_atten` & `apply_quotient_composite` (`P4.5`, `INV-08`, `AC-01`): bóng tiếp xúc AO + `shadow_map` studio trong Linear sRGB dưới điểm chạm sàn cho ảnh toàn thân không cắt đáy (`0.0` trên ảnh cắt đáy), kèm Light Wrap nhẹ trên viền mờ (`α < 0.98`, khoá cứng lõi `α ≥ 0.98`).
  - `DEFAULT_FRAMING_ANCHORS`, `FRAMING_MODES`, `interpolate_framing_bokeh`, `classify_framing`, `compute_poc_placement`: nội suy `z` và `r/H_nền` liên tục theo `face_ratio`, dùng chung đúng một `α_final` và `cut_edges`; tự động co chữ tiêu đề `build_panel_sheet`.
- [poc_lbm_relight.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/poc_lbm_relight.py) — cập nhật `run_m0_01c_poc`, `main`, và nâng cấp `_load_lbm_local`:
  - Khởi tạo khung mạng trực tiếp ở `torch_dtype` (`bfloat16`) thay vì cấp phát tạm `float32` (~9.5 GB CPU) + nạp trọng số streaming từng tensor qua `safetensors.safe_open` + chuyển tuần tự sang MPS → **hạ đỉnh `ri_phys_footprint` từ `9.38–9.60 GB` xuống `8.32–9.01 GB` (đạt `≤ 9.50 GB` ở cả 12/12 lượt, đóng dứt điểm Open Issue RAM LBM từ M0-01)**.
  - Tính `detect_cut_edges(alpha_final)` một lần duy nhất, ghi `cut_edges` một lần vào `metrics.json`, ghi `framing_mode` + `framing_anchors` vào `summary.json`, thêm `--framing-mode`, `--framing-anchors`, `--flat-floor-tex-max`, `--flat-floor-ring-min`, `--hole-max-bg-ratio`.
- [test_m0_01e_floor_holes_continuous.py](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tests/unit/test_m0_01e_floor_holes_continuous.py) (mới) — 8 unit test M0-01E (sàn sáng phẳng vs cánh sen có viền vân, lấp lỗ bình tối vs giữ rỗng khung chân đôn, nội suy `z`/`r` liên tục + fallback + buckets, chung `cut_edges`, khử ám trắng tóc khoá lõi bit-exact `AC-01`, loại hốc phông kẹp giữa dải voan + biên Guided Filter không tràn trắng, bóng sàn toàn thân + light wrap khoá lõi, quét AST tĩnh).
- [.gitignore](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/.gitignore) — thêm `tools/m0_01e_out/`.
- `tools/m0_01e_out/` (gitignore) — đầy đủ đầu ra 6 ảnh, `summary.json`, `contact.jpg`.
- [.ai-handoff/RESULT.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/.ai-handoff/RESULT.md) — báo cáo này.

---

## 3. Bảng mask (bỏ sàn sáng phẳng, loại hốc phông voan, lấp lỗ đạo cụ)

### Hiệu chỉnh tham số từ số đo thực nghiệm (theo Yêu cầu kỹ thuật #2–3)
1. **`flat_floor_tex_max: 3.0 → 4.5` & `flat_floor_person_pad_px = 3`:** lòng sàn góc đáy trái `PWD09716` có `tex = 0.2–1.6`, nhưng dải 3 hàng uốn phông–sàn (`y=1007..1010`) có `tex = 3.2–5.0` (xa dải đạo cụ sáng `tex = 9–16`), và cửa sổ `7×7` quanh biên váy/voan có bán kính `3 px`. Đặt `flat_floor_tex_max = 4.5` + trừ biên người/voan `3 px` + loại thành phần hốc phông phẳng (`median(luma/W) ≥ 0.65, median(tex) < 3.0`) xoá sạch cả sàn đáy (`cov_bot = 0.00000`), mảng sàn dưới gấu váy lẫn tam giác phông kẹp giữa hai dải voan bay trên `PWD09716` mà không mất thêm pixel cánh sen nào.
2. **`hole_max_bg_ratio: 0.05 → 0.15`:** 31 lỗ kín trên 6 ảnh tách thành 2 cụm không giao nhau: mọi lỗ phản quang trên bình men đen/mặt bàn bóng có `is_bg ∈ [0.00%, 12.36%]` (sọc phản quang dọc bình đen `PWD09716` là `12.36%`, đốm bình `PWD09648` là `7.94%`), trong khi mọi khe chạm khắc gỗ và gầm chân đôn có `is_bg ∈ [40.45%, 100.00%]`. Mức `0.15` lấp sạch `100%` lỗ phản quang trên cả 3 ảnh có bình đen và giữ trong suốt `100%` khe đôn/bàn.

### Bảng đối chiếu mask 6 ảnh
| Ảnh | Đạo cụ giữ / bỏ (%) M0-01C | Đạo cụ giữ / bỏ (%) M0-01D | Đạo cụ giữ / bỏ (%) M0-01E | Chênh giữ so M0-01C (điểm %) | Chênh giữ so M0-01D (điểm %) | Bóng `shadow_map` (%) | Sàn phẳng bỏ (`số TP / %`) | Lỗ lấp (`số lỗ / %`) | Mô tả trực quan từ `overlay_final.jpg` (đỏ/xanh lá/xanh dương) & `cutout_final.png` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `PWD09579` | `5.634 / 0.194` | `5.012 / 0.170` | `3.073 / 0.142` | `-2.561` | `-1.939` | `2.432%` | `57 / 1.913%` | `1 / 0.033%` | **Sạch hoàn toàn** mảng sàn xám-lạnh bên trái và dưới đôn (chuyển sang xanh dương `shadow_map`); bình đen lấp kín phản quang; chân đôn sắc nét không viền trắng, gầm đôn trong suốt. |
| `PWD09716` | `17.603 / 0.964` | `8.119 / 8.613` | `5.836 / 8.762` | `-11.767` | `-2.283` | `4.088%` | `49 / 2.562%` | `2 / 0.137%` | **Sạch hoàn toàn** thanh cuộn trên, mảng sàn dưới gấu váy, góc đáy trái, tường/sàn phải dưới voan **và cả tam giác phông trắng kẹp giữa eo váy với dải voan bay** (`kept_prop_components = 1` duy nhất là cụm đôn + bình + hoa). Bình đen liền khối 100%, khoảng trống chân đôn trong suốt; chỉ còn 1 vệt bóng phản xạ nâu ấm rất nhỏ sát gót chân đôn (`~0.25%`). |
| `PWD09648` | `10.456 / 0.089` | `9.670 / 0.099` | `9.957 / 0.060` | **`-0.499`** *(≤ 1%)* | `+0.287` | `0.413%` | `12 / 0.128%` | `13 / 0.386%` | **Bình men đen không còn lỗ** trên `cutout_final.png` (`13` lỗ phản quang được lấp kín, `shadow_map = 0`); các ô chạm bàn gỗ vẫn trong suốt; cánh sen giữ nguyên vẹn. |
| `PWD09667` | `0.000 / 0.391` | `0.000 / 0.322` | `0.000 / 0.164` | **`+0.000`** *(≤ 1%)* | `+0.000` | `0.184%` | `32 / 0.172%` | `0 / 0.000%` | Cánh sen tiền cảnh giữ nguyên 100%; lọn tóc xoăn bên phải hết sạch mạng quầng xám trắng trên nền tối. |
| `PWD09671` | `0.000 / 0.172` | `0.000 / 0.071` | `0.000 / 0.071` | **`+0.000`** *(≤ 1%)* | `+0.000` | `0.017%` | `0 / 0.000%` | `0 / 0.000%` | Hoa tiền cảnh giữ nguyên 100%; các sợi tóc mai/lọn tóc xoăn tách sợi đen mượt, hết quầng trắng studio. |
| `PWD09669` | `0.910 / 0.176` | `0.910 / 0.110` | `0.000 / 0.174` | **`-0.910`** *(≤ 1%)* | `-0.910` | `0.783%` | `15 / 0.769%` | `0 / 0.000%` | Hoa tiền cảnh giữ nguyên, sạch luôn góc phông dưới-phải `0.910%` từng sót ở M0-01C/D, viền tóc mai hết quầng trắng. |

---

## 4. Bảng cỡ cảnh, nội suy `z`/`r` liên tục & vị trí đặt (chung một `α_final`)

Khung nền 2K `1365×2048` (`H_nền = 2048`), mốc nội suy `DEFAULT_FRAMING_ANCHORS`: `(0.07, 1.00, 0.000)`, `(0.15, 1.15, 0.004)`, `(0.23, 1.30, 0.008)`, `(0.29, 1.50, 0.014)`. Khoá `cut_edges` ghi đúng 1 lần trong `metrics.json` và khớp tuyệt đối giữa hai bước:

| Ảnh | `face_ratio` | Nguồn (`framing_source`) | Nhãn cỡ cảnh | `z` (nội suy) | `r / H` | `r` (px) | `cut_edges` (`α_final`) | Nhánh vị trí | `scale` (`s`) | Hở đỉnh (%) |
| :--- | ---: | :--- | :--- | ---: | ---: | ---: | :--- | :--- | ---: | ---: |
| `PWD09579` | `0.0762` | `no_bottom_cut` | `full` | `1.0000` | `0.000000` | `0.00` | `[]` | `p3_horizon` | `0.277292` | `24.46%` |
| `PWD09716` | `0.0625` | `no_bottom_cut` | **`full`** | `1.0000` | `0.000000` | `0.00` | `['phải']` | **`p3_horizon`** | `0.290496` | `27.01%` |
| `PWD09648` | `0.1523` | `face_haar_frontal` | `three_quarter` | `1.1543` | `0.004115` | `8.43` | `['dưới', 'phải']` | `cut_anchor_bottom_right` | `0.291323` | `10.00%` |
| `PWD09667` | `0.2344` | `face_haar_frontal` | `half` | `1.3147` | `0.008440` | **`17.29`** | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `9.26%` |
| `PWD09671` | `0.2852` | `face_haar_frontal` | `closeup` | `1.4840` | `0.013520` | `27.69` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `3.01%` |
| `PWD09669` | `0.2461` | `face_haar_frontal` | `closeup` | `1.3537` | `0.009610` | **`19.68`** | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `5.00%` |

- `PWD09667` và `PWD09669` có `r = 17.29 px` và `19.68 px` → chênh lệch **`2.39 px ≤ 3.0 px`**.
- `PWD09716` về đúng nhánh `p3_horizon` (`v_foot_bg = 1986.56 px`, hở đỉnh `27.01%`), khớp với `framing_source = "no_bottom_cut"`.

---

## 5. Bảng LBM `B_t64` (1 bước, `seed = 42`, bucket `768×1280`, 6 ảnh × 2 nền)

| Ảnh | Nền | Trạng thái | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver (GB) | NaN / Đen | ECC TB / max (px) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| `PWD09579` | `plain` | `OK` | 21.011 | 12.820 | **8.320** | 7.702 | `False / False` | `0.399 / 0.592` |
| `PWD09579` | `bokeh` | `OK` | 21.749 | 13.336 | **8.465** | 7.866 | `False / False` | `0.399 / 0.592` |
| `PWD09716` | `plain` | `OK` | 19.374 | 12.388 | **8.842** | 7.866 | `False / False` | `0.341 / 0.458` |
| `PWD09716` | `bokeh` | `OK` | 18.997 | 14.250 | **9.008** | 7.426 | `False / False` | `0.341 / 0.458` |
| `PWD09648` | `plain` | `OK` | 19.422 | 12.532 | **8.842** | 7.866 | `False / False` | `0.131 / 0.228` |
| `PWD09648` | `bokeh` | `OK` | 19.110 | 12.186 | **8.887** | 7.702 | `False / False` | `0.302 / 0.542` |
| `PWD09667` | `plain` | `OK` | 18.956 | 12.264 | **8.320** | 7.702 | `False / False` | `0.542 / 0.947` |
| `PWD09667` | `bokeh` | `OK` | 19.910 | 12.970 | **8.384** | 7.426 | `False / False` | `0.600 / 1.001` |
| `PWD09671` | `plain` | `OK` | 19.350 | 12.538 | **9.013** | 7.866 | `False / False` | `0.200 / 0.387` |
| `PWD09671` | `bokeh` | `OK` | 18.294 | 12.084 | **8.884** | 7.426 | `False / False` | `0.152 / 0.354` |
| `PWD09669` | `plain` | `OK` | 19.094 | 11.827 | **8.877** | 7.702 | `False / False` | `0.502 / 0.924` |
| `PWD09669` | `bokeh` | `OK` | 16.539 | 12.794 | **8.887** | 7.426 | `False / False` | `0.460 / 0.873` |

*(12/12 lượt `OK`, 0 NaN, 0 đen, ECC TB `0.131–0.600 px`, **đỉnh `ri_phys_footprint` đạt `8.320–9.013 GB ≤ 9.50 GB` ở cả 12/12 lượt**.)*

---

## 6. Đường dẫn `sheet.jpg`, `contact.jpg` & nhận xét ngắn khách quan

- **Ảnh tổng hợp 6 cỡ cảnh (`quotient_bokeh_2k` kèm tên + nhãn cỡ cảnh + `face_ratio` + `z` + `r` px):** [contact.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01e_out/contact.jpg)
- **6 bảng so sánh `(Overlay 3 màu | Quotient Plain | Quotient Bokeh)`:**
  1. [PWD09579_x_12/sheet.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01e_out/PWD09579_x_12/sheet.jpg) — Sạch toàn bộ mảng sàn xám-lạnh, hết viền trắng 2 px quanh chân đôn gỗ và gấu váy, có bóng tiếp xúc mềm dưới chân đôn/váy bám tự nhiên xuống mặt nước nền sen (`p3_horizon`).
  2. [PWD09716_x_12/sheet.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01e_out/PWD09716_x_12/sheet.jpg) — Về đúng nhánh `p3_horizon` (hở đỉnh `27.01%`), xoá sạch cả sàn dưới váy, tường phải lẫn hốc phông trắng kẹp giữa hai dải voan bay (nhìn xuyên thấy lá sen xanh phía sau trên [cutout_final.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01e_out/PWD09716_x_12/cutout_final.png)), bình đen liền khối 100%, chân đôn có bóng tiếp xúc bám sàn; chỉ còn 1 chấm phản xạ nâu ấm nhỏ sát gót chân đôn (`~0.25%`).
  3. [PWD09648_x_12/sheet.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01e_out/PWD09648_x_12/sheet.jpg) — Bình men đen liền khối hoàn toàn trên [cutout_final.png](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01e_out/PWD09648_x_12/cutout_final.png), các ô bàn chạm khắc trong suốt, viền tóc sạch quầng trắng, nền bokeh nhẹ (`z=1.15, r=8.4 px`).
  4. [PWD09667_x_12/sheet.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01e_out/PWD09667_x_12/sheet.jpg) — Lọn tóc xoăn bên phải hết sạch mạng quầng trắng xám, xoá phông mượt (`z=1.31, r=17.3 px`).
  5. [PWD09671_x_12/sheet.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01e_out/PWD09671_x_12/sheet.jpg) — Cận mặt (`z=1.48, r=27.7 px`) tách sợi tóc mai sắc gọn trên hậu cảnh tối, giữ trọn hoa tiền cảnh.
  6. [PWD09669_x_12/sheet.jpg](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/tools/m0_01e_out/PWD09669_x_12/sheet.jpg) — Độ mờ (`z=1.35, r=19.7 px`) đồng nhất với `PWD09667` (`r=17.3 px`), sạch góc phông dưới-phải và sạch quầng trắng lọn tóc xoăn.

---

## 7. Kết quả `ruff`, `unittest`, 0 PID sót & `git status`

- `.venv/bin/ruff check tools tests` → `All checks passed!` (exit `0`).
- `.venv/bin/python -m unittest discover -s tests -v` → `Ran 35 tests in 0.950s — OK` (exit `0`, gồm 27 test M0-01/01B/01C/01D + 8 test mới M0-01E).
- Kiểm 0 PID sót: `summary.json` ghi `"stray_worker_pids": []`; `ps -eo pid,command | grep -E '[p]oc_birefnet_mask|[p]oc_lbm_relight'` → `0 stray workers`.
- `/Users/phuthanh/LLMLocalAI`: không thay đổi (`matting/`, `relighting/`).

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
?? tools/poc_birefnet_mask.py
?? tools/poc_common.py
?? tools/poc_lbm_relight.py
?? uv.lock
```

---

## 8. Vấn đề cần Claude / người dùng quyết

1. **Đưa cơ chế nạp LBM `bfloat16` trực tiếp + streaming `safe_open` vào kiến trúc worker M2 (`w_relight`):** giải pháp này đã hạ đỉnh `ri_phys_footprint` từ `9.60 GB` xuống `8.32–9.01 GB` (tiết kiệm `~0.6–1.2 GB` và rút thời gian nạp `~3–5 s`) mà không đổi bit trọng số nào.
2. **Xác nhận giữ bộ tham số và bước khử ám trắng/bóng sàn cho M1:** `flat_floor_tex_max = 4.5`, `hole_max_bg_ratio = 0.15`, Guided Filter biên đạo cụ, `decontaminate_white_spill_linear` (`P2.4`) và `compute_ground_shadow_atten` (`P4.5`).
3. **Phần vải voan bán trong suốt (`PWD09716` dải voan bay hồng, `PWD09579` gấu váy voan):** viền trắng và hốc phông kẹp giữa voan đã sạch, còn bản thân thân dải voan vẫn có `α ≈ 1.0` từ BiRefNet (đúng như `PROJECT_SPECIFICATION.md` mục P2.6 đã định hướng tách sang M3 với mô hình truyền sáng `T = I / W` + SAM 2.1).
