# RESULT — M0-01D Sửa mask toàn thân (bóng sàn, thanh cuộn phông) + nhận cỡ cảnh bằng khuôn mặt

## 1. Task ID và trạng thái
- **Task ID:** `M0-01D` (sau `M0-01C`, milestone `M0`)
- **Trạng thái:** **HOÀN TẤT ĐO THẬT — CHỜ CLAUDE REVIEW & NGƯỜI DÙNG CHẤM ẢNH**
- **Lệnh chạy lại kiểm chứng (Tech Lead):**
  ```bash
  .venv/bin/python tools/poc_lbm_relight.py --dual-bg --task-id M0-01D --samples PWD09579 "Người đứng/PWD09716" PWD09648 PWD09667 PWD09671 PWD09669 --person-mask-dirs tools/m0_01b_out tools/m0_01c_out --framing auto --seed 42 --out-dir tools/m0_01d_out
  ```
  *(Dùng lại `alpha_raw.png` của BiRefNet tại `tools/m0_01b_out` và `tools/m0_01c_out`; không chạy lại BiRefNet, không dùng `--framing-overrides`.)*

---

## 2. File đã tạo/sửa
- `tools/poc_common.py` — cập nhật tại chỗ:
  - `estimate_person_and_props_mask`: tách lớp bóng xám trung tính (`sat_wb < 0.08` và `0.20 ≤ luma/luma(W) < 0.55`) khỏi `cand_prop` vào `shadow_map` (`clip(1 - luma/luma(W), 0, 1)` trên vùng bóng không thuộc người/đạo cụ giữ, feather σ=1.5), giữ vật đen (`luma/luma(W) < 0.20`) làm đạo cụ; bỏ thành phần đạo cụ chạm dải 3 px mép trên khi người không chạm mép trên (và hỗ trợ tuỳ chọn `drop_tall_side_props`, mặc định `False`); trả về 4-tuple `(alpha_final, alpha_prop, shadow_map, info)`.
  - `render_person_props_overlay`: bổ sung tô 3 màu (`đỏ` = người, `xanh lá` = đạo cụ giữ thêm, `xanh dương` = bóng từ `shadow_map`).
  - `detect_face_in_person`, `render_face_detection_preview`, `classify_framing`: nhận diện khuôn mặt Haar (`haarcascade_frontalface_default.xml`, có fallback `haarcascade_profileface.xml`) trên ảnh mẫu thu cạnh dài ≤ 1024 trong vùng `α_person > 0.5`; dùng ngưỡng đề xuất `(0.11, 0.19, 0.24)` dựa trên số đo thật (đồng thời lưu kết quả ngưỡng khởi điểm `0.07/0.10/0.15` để đối chiếu), fallback về `head_ratio` khi không thấy mặt, giữ quy tắc không cắt đáy luôn là `full`.
- `tools/poc_lbm_relight.py` — cập nhật `run_m0_01c_poc` và `main` để xuất `shadow_map.png`, `overlay_final.jpg` 3 màu, `face.jpg`, nhãn `contact.jpg` có `face_ratio`, thêm `--drop-tall-side-props` và `--face-thresholds`; chế độ M0-01/M0-01B/M0-01C vẫn chạy nguyên vẹn.
- `tests/unit/test_m0_01c_props_bokeh.py` — cập nhật 3 dòng giải nén 4-tuple từ `estimate_person_and_props_mask`.
- `tests/unit/test_m0_01d_shadow_framing.py` (mới) — 5 unit test (lớp bóng `luma/W=0.4` vs vật đen `luma/W=0.1`, `shadow_map == 0` ngoài vùng bóng, overlay 3 màu, chặn đạo cụ mép trên / tuỳ chọn cột cao mép bên, `classify_framing` theo 4 mức `face_ratio` + fallback `head_ratio` + không cắt đáy luôn `full`, quét AST không `shell=True`/quét đĩa).
- `.gitignore` — thêm `tools/m0_01d_out/`.
- `tools/m0_01d_out/` (gitignore) — đầy đủ đầu ra 6 ảnh, `summary.json`, `contact.jpg`.
- `.ai-handoff/RESULT.md` — báo cáo này.

*(Không cài gói mới, không tải model mới, không chạy lại BiRefNet; `tools/m0_01_out/`, `tools/m0_01b_out/`, `tools/m0_01c_out/` và `/Users/phuthanh/LLMLocalAI` chỉ đọc; không sửa `pyproject.toml`/`uv.lock` hay các tài liệu `*.md` chuẩn.)*

---

## 3. Bảng mask (người, đạo cụ, bóng sàn, chặn mép trên)

Quy tắc cột cao sát mép bên **không bật** (`side_edge_rule_enabled = False`, `dropped_side_edge_components = 0`) vì trên `PWD09716` thành phần thanh cuộn mép trên (`y=0..503, x=0..682`) đã bao gồm luôn dải tường phải trên và bị loại trọn theo quy tắc mép trên (`top_drop = 1`).

| Ảnh | Giữ / bỏ (M0-01C) | Giữ / bỏ (M0-01D) | Diện tích giữ / bỏ (%) M0-01D | Chênh giữ so M0-01C (điểm %) | Bóng `shadow_map` (%) | Bỏ mép trên (`top_drop`) | Mô tả trực quan từ `overlay_final.jpg` (đỏ/xanh lá/xanh dương) & `cutout_final.png` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `PWD09579` | `1 / 209` (`5.634% / 0.194%`) | `1 / 194` | `5.012% / 0.170%` | `-0.622` | `0.528%` | `0` | **Đỏ:** người, hoa, quạt, mặt bình. **Xanh dương:** kệ dưới của đôn gỗ và vài điểm trên thân bình đen. **Xanh lá:** đôn gỗ + thân bình; **còn sót** mảng bóng sàn xám-lạnh bên trái chân đôn và gầm đôn (do `sat_wb ≈ 0.085 > 0.08` và `luma/W ≈ 0.86–0.94`). |
| `PWD09716` | `6 / 138` (`17.603% / 0.964%`) | `5 / 128` | `8.119% / 8.613%` | `-9.484` | `1.569%` | `1` | **Đã bỏ sạch** thanh cuộn phông mép trên và dải tường phải trên (`9.484%`, thanh trên tô xanh dương/không còn xanh lá trong `α_final`). **Xanh dương:** thanh cuộn trên (không vào mask), khoang đáy đôn, sọc phản quang trên bình. **Còn sót:** vệt sàn sáng dưới chân đôn/tà váy (`y≈900–1023`, `sat_wb ≈ 0.087–0.115`) và 1 mảnh tường nhỏ bên phải dưới tà voan (`0.772%`, cao `9.6%`). |
| `PWD09648` | `1 / 163` (`10.456% / 0.089%`) | `1 / 128` | `9.670% / 0.099%` | **`-0.786`** *(≤ 1%)* | `0.425%` | `0` | **Giữ trọn** người, bình đen, bàn gỗ chạm, cành sen, **sạch mảng trắng bao kín**. **Xanh dương (rủi ro):** các gờ phản quang xám trung tính trên thân bình men đen và mép bàn → trên `cutout_final.png` thấy đục lỗ caro nhỏ ngay các đốm sáng dọc thân bình. |
| `PWD09667` | `0 / 173` (`0.000% / 0.391%`) | `0 / 106` | `0.000% / 0.322%` | `+0.000` | `0.012%` | `0` | Chỉ người + hoa sen tiền cảnh (đỏ); phông sạch hoàn toàn; bóng không đáng kể. |
| `PWD09671` | `0 / 192` (`0.000% / 0.172%`) | `0 / 106` | `0.000% / 0.071%` | `+0.000` | `0.017%` | `0` | Chỉ chân dung cận mặt + hoa sen tiền cảnh (đỏ); viền tóc sạch. |
| `PWD09669` | `1 / 170` (`0.910% / 0.176%`) | `1 / 111` | `0.910% / 0.110%` | `+0.000` | `0.014%` | `0` | Chân dung cận mặt + hoa sen tiền cảnh (đỏ); còn góc phông tối nhỏ dưới-phải (`0.910%`, xanh lá) giống M0-01C. |

*(Kiểm chứng rủi ro vật trung tính: bình men đen bóng trên `PWD09648`/`PWD09716` và kệ gỗ tối mặt ngang dưới đôn bị tách một phần điểm phản quang trung tính `0.20 ≤ luma/W < 0.55` sang `shadow_map`.)*

---

## 4. Bảng cỡ cảnh (khuôn mặt Haar) + thông số bokeh & vị trí đặt

- **Kết quả ngưỡng khởi điểm (`< 0.07` `full` / `< 0.10` `three_quarter` / `< 0.15` `half` / `≥ 0.15` `closeup`):** chỉ đúng **4/6** vì `PWD09648` (`face_ratio = 0.1523`) và `PWD09667` (`face_ratio = 0.2344`) đều vượt `0.15` nên rơi vào `closeup`.
- **Ngưỡng đề xuất từ số đo thật (khoảng phân cách đều giữa 4 nhóm):** `< 0.11` → `full`; `< 0.19` → `three_quarter`; `< 0.24` → `half`; `≥ 0.24` → `closeup` → đạt **6/6** đúng tự động không cần ép tay.

| Ảnh | `face_ratio` | `head_ratio` | Nguồn phân loại (`framing_source`) | Ngưỡng khởi điểm | Cỡ cảnh (`auto` mới) | `z` | `r` (px) | Cạnh cắt (`α_final`) | Nhánh vị trí | `scale` (`s`) | Hở đỉnh (%) |
| :--- | ---: | ---: | :--- | :--- | :--- | ---: | ---: | :--- | :--- | ---: | ---: |
| `PWD09579` | `0.0762` | `None` | `no_bottom_cut` *(Haar frontal)* | `full` | `full` | `1.00` | `0.00` | `[]` | `p3_horizon` | `0.277292` | `24.46%` |
| `PWD09716` | `0.0625` | `None` | `no_bottom_cut` *(Haar frontal)* | `full` | `full` | `1.00` | `0.00` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.365569` | `10.00%` |
| `PWD09648` | `0.1523` | `0.2687` | `face_haar_frontal` | `closeup` | **`three_quarter`** | `1.15` | `8.19` | `['dưới', 'phải']` | `cut_anchor_bottom_right` | `0.291323` | `10.00%` |
| `PWD09667` | `0.2344` | `0.1926` | `face_haar_frontal` | `closeup` | `half` | `1.30` | `16.38` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `9.26%` |
| `PWD09671` | `0.2852` | `0.2633` | `face_haar_frontal` | `closeup` | `closeup` | `1.50` | `28.67` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `3.01%` |
| `PWD09669` | `0.2461` | `0.4188` | `face_haar_frontal` | `closeup` | `closeup` | `1.50` | `28.67` | `['dưới', 'trái', 'phải']` | `cut_anchor_bottom_lr` | `0.292229` | `5.00%` |

- **Lưu ý vị trí `PWD09716`:** đã thoát khỏi nhánh `cut_anchor_tb_lr` (hở đỉnh `0.00%` của M0-01C) nhờ bỏ thanh cuộn phông mép trên, chuyển sang `cut_anchor_bottom_lr` (`s=0.365569`, hở đỉnh `10.00%`). Tuy nhiên chưa quay về `p3_horizon` vì vệt sàn sáng dưới chân đôn/tà váy vẫn chạm `4.987%` dải 3 px cạnh đáy (lớn hơn ngưỡng `2%` của `detect_cut_edges`).

---

## 5. Bảng LBM `B_t64` (1 bước, `seed = 42`, bucket `768×1280`, 6 ảnh × 2 nền)

| Ảnh | Nền | Trạng thái | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver (GB) | NaN / Đen | ECC TB / max (px) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| `PWD09579` | `plain` | `OK` | 22.501 | 15.047 | 9.545 | 7.702 | `False / False` | `0.404 / 0.654` |
| `PWD09579` | `bokeh` | `OK` | 21.463 | 12.563 | 9.481 | 7.702 | `False / False` | `0.404 / 0.654` |
| `PWD09716` | `plain` | `OK` | 22.717 | 11.694 | 9.459 | 7.866 | `False / False` | `0.261 / 0.389` |
| `PWD09716` | `bokeh` | `OK` | 23.001 | 12.478 | 9.453 | 7.866 | `False / False` | `0.261 / 0.389` |
| `PWD09648` | `plain` | `OK` | 22.282 | 12.182 | 9.587 | 7.866 | `False / False` | `0.179 / 0.270` |
| `PWD09648` | `bokeh` | `OK` | 20.027 | 12.081 | 9.570 | 7.866 | `False / False` | `0.339 / 0.575` |
| `PWD09667` | `plain` | `OK` | 21.877 | 11.879 | 9.454 | 7.866 | `False / False` | `0.512 / 0.978` |
| `PWD09667` | `bokeh` | `OK` | 20.775 | 11.908 | 9.601 | 7.702 | `False / False` | `0.594 / 1.158` |
| `PWD09671` | `plain` | `OK` | 21.798 | 12.017 | 9.601 | 7.702 | `False / False` | `0.167 / 0.304` |
| `PWD09671` | `bokeh` | `OK` | 20.327 | 12.181 | 9.562 | 7.702 | `False / False` | `0.109 / 0.198` |
| `PWD09669` | `plain` | `OK` | 22.163 | 12.364 | 9.591 | 7.866 | `False / False` | `0.364 / 0.530` |
| `PWD09669` | `bokeh` | `OK` | 21.839 | 12.214 | 9.501 | 7.866 | `False / False` | `0.298 / 0.526` |

*(12/12 lượt `OK`, 0 NaN, 0 đen, ECC TB `0.109–0.594 px`.)*

---

## 6. Đường dẫn `sheet.jpg`, `contact.jpg` & nhận xét ngắn khách quan

- **Ảnh tổng hợp 6 cỡ cảnh (`quotient_bokeh_2k` kèm `face_ratio`):** `tools/m0_01d_out/contact.jpg`
- **6 bảng so sánh `(Overlay 3 màu | Quotient Plain | Quotient Bokeh)` và `face.jpg`:**
  1. `tools/m0_01d_out/PWD09579_x_12/sheet.jpg` (`face.jpg`) — Nhận đúng khuôn mặt (`fr=0.0762`, `full`, `p3_horizon`). Kệ đáy đôn gỗ chuyển sang `shadow_map`, nhưng mảng bóng xám-lạnh lớn phía trái đôn và cạnh chân đôn vẫn sót trên nền đất tối vì độ bão hoà chuẩn hoá vượt nhẹ `0.08`.
  2. `tools/m0_01d_out/PWD09716_x_12/sheet.jpg` (`face.jpg`) — Nhận đúng khuôn mặt (`fr=0.0625`, `full`). Sạch hoàn toàn thanh cuộn phông trên đỉnh và dải tường phải trên; chủ thể có khoảng thở đỉnh `10%` tự nhiên hơn M0-01C nhưng chân đôn vẫn neo đáy và còn 2 mảng sàn/bóng sáng dưới gấu váy và dưới tà voan bay bên phải.
  3. `tools/m0_01d_out/PWD09648_x_12/sheet.jpg` (`face.jpg`) — Nhận đúng khuôn mặt (`fr=0.1523`) và sửa đúng cỡ cảnh `three_quarter` (`z=1.15, r=8.2 px`), nền bokeh dịu tự nhiên hơn mức `closeup` bị mờ gắt ở M0-01C; nhìn từ ảnh ghép tổng thể bình đen vẫn liền khối, dù trên `cutout_final.png` có đục lỗ nhỏ tại vài đốm sáng phản quang dọc thân bình.
  4. `tools/m0_01d_out/PWD09667_x_12/sheet.jpg` (`face.jpg`) — Nhận đúng khuôn mặt (`fr=0.2344`, `half`, `z=1.30, r=16.4 px`), giữ nguyên chất lượng M0-01C.
  5. `tools/m0_01d_out/PWD09671_x_12/sheet.jpg` (`face.jpg`) — Nhận đúng khuôn mặt (`fr=0.2852`, `closeup`, `z=1.50, r=28.7 px`), giữ nguyên chất lượng M0-01C.
  6. `tools/m0_01d_out/PWD09669_x_12/sheet.jpg` (`face.jpg`) — Nhận đúng khuôn mặt (`fr=0.2461`, `closeup`, `z=1.50, r=28.7 px`), giữ nguyên chất lượng M0-01C.

---

## 7. Kết quả `ruff`, `unittest`, 0 PID sót & `git status`

- `.venv/bin/ruff check tools tests` → `All checks passed!` (exit `0`).
- `.venv/bin/python -m unittest discover -s tests -v` → `Ran 27 tests in 0.648s — OK` (exit `0`, gồm 22 test M0-01/01B/01C + 5 test mới M0-01D).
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
?? .ai-handoff/archive/M0-01_RESULT.md
?? .ai-handoff/archive/M0-01_TASK.md
?? pyproject.toml
?? tests/__init__.py
?? tests/unit/__init__.py
?? tests/unit/test_m0_01_poc_lbm.py
?? tests/unit/test_m0_01b_mask_placement.py
?? tests/unit/test_m0_01c_props_bokeh.py
?? tests/unit/test_m0_01d_shadow_framing.py
?? tools/poc_birefnet_mask.py
?? tools/poc_common.py
?? tools/poc_lbm_relight.py
?? uv.lock
```

---

## 8. Vấn đề cần Claude / người dùng quyết

1. **Chốt ngưỡng `face_ratio` (`0.11 / 0.19 / 0.24` vs `0.07 / 0.10 / 0.15`):** ngưỡng khởi điểm chỉ đạt 4/6; ngưỡng `(0.11, 0.19, 0.24)` phân tách đúng 6/6, nhưng ranh giới giữa bán thân `PWD09667` (`0.2344`) và cận mặt `PWD09669` (`0.2461`) chỉ cách `0.0117`. Cần xác nhận giữ ngưỡng `(0.11, 0.19, 0.24)` hay điều chỉnh trên tập mẫu rộng hơn ở M1.
2. **Phần sàn/bóng còn sót trên `PWD09579` và `PWD09716` (khiến `PWD09716` ở `cut_anchor_bottom_lr` thay vì `p3_horizon`):**
   - Trong studio thực tế, vùng sàn sáng và bóng sàn dưới chân mẫu/đôn có `luma/W ≈ 0.74–1.11` và `sat_wb ≈ 0.085–0.115` (chỉ nhỉnh hơn `0.08` một chút do ánh phản xạ sàn hoặc bóng lạnh), nên cả ngưỡng `sat_wb < 0.08` lẫn ngưỡng bóng `[0.20, 0.55)` đều chưa bắt được mảng sàn này.
   - Nếu sau này đặt thêm SAM 2.1 (M3) hoặc cọ xoá/phục hồi Layer 3 PSD hoặc nới ngưỡng phông riêng theo vùng chân, mới sạch dứt điểm sàn và đưa `PWD09716` về `p3_horizon` mà không làm mất cánh sen nhạt.
3. **Rủi ro phản quang trung tính trên vật tối bóng (bình men đen ở `PWD09648`, `PWD09716`, `PWD09579`):** phần phản quang đèn có `0.20 ≤ luma/W < 0.55` và `sat_wb < 0.08` bị đưa vào `shadow_map` thay vì giữ vào đạo cụ, tạo lỗ caro nhỏ trên bề mặt bình trong `cutout_final.png`. Cần cân nhắc ở M1 lấp lỗ kín trong từng thành phần đạo cụ (`morphology` / `fill_holes` bên trong thành phần đạo cụ đã giữ, chỉ bỏ bóng ở *ngoài* ranh giới vật thể).
4. **Đỉnh RAM LBM (`9.45–9.60 GB`):** vượt nhẹ ngưỡng `9.50 GB` ở 8/12 lượt do bước nạp CPU trước khi chuyển MPS (như đã ghi nhận từ M0-01).
