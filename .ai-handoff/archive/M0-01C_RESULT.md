# RESULT — M0-01C PoC giữ đạo cụ + phóng & làm mờ nền theo cỡ cảnh (xoá phông)

## 1. Task ID và trạng thái
- **Task ID:** `M0-01C` (sau `M0-01B`, milestone `M0`)
- **Trạng thái:** **HOÀN TẤT ĐO THẬT — CHỜ CLAUDE REVIEW & NGƯỜI DÙNG CHẤM ẢNH**
- **Lệnh chạy lại kiểm chứng (Tech Lead):**
  ```bash
  .venv/bin/python tools/poc_lbm_relight.py --dual-bg --samples PWD09648 --person-mask-dirs tools/m0_01b_out tools/m0_01c_out --framing auto --seed 42 --out-dir tools/m0_01c_out
  ```
  *(Thử ép tay cỡ cảnh `three_quarter` cho `PWD09648` hoặc tắt đạo cụ đối chứng M0-01B bằng `--framing-overrides PWD09648=three_quarter` / `--no-props`.)*

---

## 2. File đã tạo/sửa
- `tools/poc_common.py` — bổ sung `resolve_sample_path` (hỗ trợ thư mục con `Người đứng/`), `estimate_person_and_props_mask` (fit trường trắng bậc 2 `W`, chuẩn hoá sắc độ theo `W`, phân loại phông/bóng từng pixel không flood-fill, morphology open 5 / close 9, lọc thành phần ≥ 0.3% chạm người giãn 15 px hoặc chạm đáy, feather σ=1.5, `α_final = max(α_person, α_prop)`), `render_person_props_overlay` (đỏ = người, xanh lá = đạo cụ), `classify_framing`, `make_disk_kernel`, `prepare_bokeh_background` (phóng crop giữ tâm chân trời + nhân đĩa tròn trong Linear sRGB).
- `tools/poc_birefnet_mask.py` — dùng `resolve_sample_path` và `clean_stem` để chạy cho ảnh trong thư mục con (`Người đứng/PWD09716.jpg`); không đổi logic nạp/suy luận.
- `tools/poc_lbm_relight.py` — thêm chế độ `--dual-bg` cho M0-01C (`--person-mask-dirs`, `--no-props`, `--framing`, `--framing-overrides`, `--zoom-table`, `--blur-table`), chạy LBM `B_t64` 1 bước cho cả 2 biến thể `plain` và `bokeh`, dựng `sheet.jpg` 3 khung và `contact.jpg` 6 ảnh; chế độ M0-01 và M0-01B vẫn chạy nguyên vẹn.
- `tests/unit/test_m0_01c_props_bokeh.py` (mới) — 6 unit test (mảng trắng bao kín + bình tối IoU ≥ 0.95, bóng xám nhạt `0.7·W`, khối rời vs khối chạm đáy, `α_final ≥ α_person`, phân loại cỡ cảnh + ép tay, `z=1, r=0` đồng nhất ≤ 1e-6, nhân disk tổng = 1, bất biến ảnh hằng, quét AST không `shell=True`/quét đĩa).
- `.gitignore` — thêm `tools/m0_01c_out/`.
- `tools/m0_01c_out/` (gitignore) — đầu ra đầy đủ 6 ảnh, `birefnet_summary.json`, `summary.json`, `contact.jpg`.
- `.ai-handoff/RESULT.md` — báo cáo này.

*(Không cài gói mới, không tải model mới, `/Users/phuthanh/LLMLocalAI` và `tools/m0_01_out/`, `tools/m0_01b_out/` chỉ đọc, không sửa tài liệu chuẩn hay `pyproject.toml`/`uv.lock`, không commit.)*

---

## 3. Bảng số đo BiRefNet_HR-matting `1024²` `fp32` (2 ảnh mới)

4 ảnh cũ dùng lại mask `tools/m0_01b_out/*/alpha_raw.png`; chỉ chạy BiRefNet `fp32` (không chạy `fp16`) cho 2 ảnh mới:

| Ảnh | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver / current alloc (GB) | NaN |
| :--- | ---: | ---: | ---: | :--- | :--- |
| `Người đứng/PWD09716` | 3.386 | 9.521 | 6.794 | `1.574 / 0.824` | `False` |
| `PWD09669` | 2.654 | 8.150 | 6.017 | `1.574 / 0.824` | `False` |

---

## 4. Bảng đạo cụ (giữ đạo cụ không flood-fill, `sat_wb < 0.08` & `luma/W ≥ 0.55`)

*(Lưu ý kỹ thuật: thực nghiệm trên 6 ảnh cho thấy đèn key studio chiếu sang nửa phải phông trắng tạo sắc ấm `R−B ≈ 0.09–0.14`, khiến `sat` thô nhận nhầm toàn bộ nửa phải phông là đạo cụ; chuẩn hoá theo trường trắng đã fit `wb = I / W` trước khi đo `sat` khắc phục hoàn toàn hiện tượng này trên cả 6 ảnh mà vẫn giữ nguyên hành vi trên phông trắng trung tính.)*

| Ảnh | TP đạo cụ giữ / bỏ | Diện tích đạo cụ giữ / bỏ (%) | Mô tả trực tiếp từ `overlay_final.jpg` & `sheet.jpg` |
| :--- | ---: | ---: | :--- |
| `PWD09579` | `1 / 209` | `5.634% / 0.194%` | **Giữ được:** toàn bộ đôn gỗ + phần đáy bình đen (bình, quạt, hoa sen đã có trong mask người); khoảng trắng trong lòng chân đôn bỏ được phần lớn. **Còn sót:** 1 vệt bóng xám-lạnh phía trái chân đôn và vệt nhỏ cạnh chân đôn/gấu váy. **Mất:** không đáng kể. |
| `PWD09716` | `6 / 138` | `17.603% / 0.964%` | **Giữ được:** toàn bộ đôn gỗ cao, bình đen, thân cành xanh và 3 bông sen phải. **Còn sót:** thanh cuộn phông/trần studio ở mép trên (`y=0`), dải mép tường phải (do tà voan bay chạm mép phải nối liền), và 2 mảng bóng sàn dưới chân/tà voan. **Mất:** cánh sáng của 2 nụ sen trắng-hồng nhạt trên đỉnh bình bị hòa vào màu phông. |
| `PWD09648` | `1 / 163` | `10.456% / 0.089%` | **Giữ được:** trọn vẹn bình đen, bàn gỗ chạm khắc, toàn bộ cành sen xanh và các bông sen; **bỏ sạch mảng trắng bao kín** giữa người–bình và trong các ô chạm của bàn. **Còn sót:** 1 mảng phông rất nhỏ góc phải trên mặt bàn. **Mất:** 1 mảng sáng trắng nhỏ ở cánh bông sen nhạt phía sau. |
| `PWD09667` | `0 / 173` | `0.000% / 0.391%` | **Giữ được:** trọn người + hoa sen tiền cảnh (từ BiRefNet). **Còn sót:** không có phông sót. **Mất:** không. |
| `PWD09671` | `0 / 192` | `0.000% / 0.172%` | **Giữ được:** trọn chân dung cận mặt + hoa sen tiền cảnh. **Còn sót:** không. **Mất:** không. |
| `PWD09669` | `1 / 170` | `0.910% / 0.176%` | **Giữ được:** trọn chân dung cận mặt + hoa sen tiền cảnh. **Còn sót:** 1 góc phông tối nhỏ (`0.91%`) ở mép dưới-phải dưới các cành hoa. **Mất:** không. |

---

## 5. Bảng cỡ cảnh, thông số bokeh & vị trí đặt

Khung 2K `1365×2048` (`Nền/12.jpg`), ảnh mẫu `4672×7008`. Bảng khởi điểm: `full (1.00, 0)`, `three_quarter (1.15, 0.004·H = 8.19 px)`, `half (1.30, 0.008·H = 16.38 px)`, `closeup (1.50, 0.014·H = 28.67 px)`.

| Ảnh | Cạnh cắt (`α_final`) | `head_ratio` | Cỡ cảnh (`auto`) | `z` | `r` (px) | Nhánh vị trí | `scale` (`s`) | `x_center / tx` | `v_foot_bg / ty` | Hở đỉnh (%) |
| :--- | :--- | ---: | :--- | ---: | ---: | :--- | ---: | :--- | :--- | ---: |
| `PWD09579` | *(không)* | `None` | `full` | `1.00` | `0.00` | `p3_horizon` | `0.277292` | `682.50 / 185.87` | `1934.35 / 52.37` | `24.46%` |
| `PWD09716` | `trên, dưới, trái, phải` | `None` | `full` | `1.00` | `0.00` | `cut_anchor_tb_lr` | `0.292279` | `682.50 / -0.12` | `2048.00 / 0.00` | `0.00%` |
| `PWD09648` | `dưới, phải` | `0.2687` | `closeup` *(nhận nhầm từ 3/4)* | `1.50` | `28.67` | `cut_anchor_bottom_right` | `0.291323` | `781.33 / 4.23` | `2048.00 / 6.70` | `10.00%` |
| `PWD09667` | `dưới, trái, phải` | `0.1926` | `half` | `1.30` | `16.38` | `cut_anchor_bottom_lr` | `0.292229` | `682.50 / 0.00` | `2048.00 / 0.35` | `9.26%` |
| `PWD09671` | `dưới, trái, phải` | `0.2633` | `closeup` | `1.50` | `28.67` | `cut_anchor_bottom_lr` | `0.292229` | `682.50 / 0.00` | `2048.00 / 0.35` | `3.01%` |
| `PWD09669` | `dưới, trái, phải` | `0.4188` | `closeup` | `1.50` | `28.67` | `cut_anchor_bottom_lr` | `0.292229` | `682.50 / 0.00` | `2048.00 / 0.35` | `5.00%` |

- **Ghi nhận phân loại cỡ cảnh (`5/6` đúng):** `PWD09648` (ảnh 3/4) có `head_ratio = 0.2687` (vượt ngưỡng `0.26` nên rơi vào `closeup`) vì cụm hoa sen cài tóc lớn sau tai làm bề rộng tham chiếu tại `5%` dưới đỉnh tăng mạnh (`1096 px`), khiến `1.6×` không vượt được tại vai mà chỉ vượt ở tầm khuỷu tay (`y = 2563`).
- **Ghi nhận vị trí `PWD09716`:** vì thanh cuộn phông studio ở mép trên bị giữ vào `alpha_prop` nên `alpha_final` chạm đủ 4 cạnh, kích hoạt nhánh `cut_anchor_tb_lr` (thay vì `p3_horizon`).

---

## 6. Bảng số đo LBM `B_t64` (1 bước, `seed = 42`, bucket `768×1280`, 6 ảnh × 2 nền)

| Ảnh | Nền | Trạng thái | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver (GB) | NaN / Đen | ECC TB / max (px) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| `PWD09579` | `plain` | `OK` | 30.396 | 13.656 | 9.384 | 7.426 | `False / False` | `0.409 / 0.663` |
| `PWD09579` | `bokeh` | `OK` | 22.802 | 13.495 | 9.593 | 7.426 | `False / False` | `0.409 / 0.663` |
| `PWD09716` | `plain` | `OK` | 23.896 | 13.550 | 9.501 | 7.426 | `False / False` | `0.184 / 0.305` |
| `PWD09716` | `bokeh` | `OK` | 22.370 | 14.106 | 9.525 | 7.426 | `False / False` | `0.184 / 0.305` |
| `PWD09648` | `plain` | `OK` | 23.842 | 14.729 | 9.522 | 7.426 | `False / False` | `0.157 / 0.238` |
| `PWD09648` | `bokeh` | `OK` | 24.525 | 12.554 | 9.457 | 7.426 | `False / False` | `0.395 / 0.878` |
| `PWD09667` | `plain` | `OK` | 22.252 | 15.474 | 9.568 | 7.426 | `False / False` | `0.512 / 0.978` |
| `PWD09667` | `bokeh` | `OK` | 23.417 | 12.574 | 9.447 | 7.426 | `False / False` | `0.594 / 1.158` |
| `PWD09671` | `plain` | `OK` | 22.122 | 13.814 | 9.502 | 7.426 | `False / False` | `0.167 / 0.304` |
| `PWD09671` | `bokeh` | `OK` | 22.746 | 12.338 | 9.494 | 7.426 | `False / False` | `0.109 / 0.198` |
| `PWD09669` | `plain` | `OK` | 19.821 | 12.204 | 9.603 | 7.702 | `False / False` | `0.364 / 0.530` |
| `PWD09669` | `bokeh` | `OK` | 22.176 | 14.099 | 9.599 | 7.426 | `False / False` | `0.298 / 0.526` |

*(LBM trên nền mờ ổn định: `12/12` `OK`, `0` NaN, `0` đen, ECC TB `0.109–0.594 px`.)*

---

## 7. Đường dẫn `sheet.jpg`, `contact.jpg` & nhận xét ngắn khách quan

- **Ảnh tổng hợp 6 cỡ cảnh (`quotient_bokeh_2k`):** `tools/m0_01c_out/contact.jpg`
- **6 bảng so sánh `(Overlay | Quotient nền gốc | Quotient nền mờ)`:**
  1. `tools/m0_01c_out/PWD09579_x_12/sheet.jpg` — Giữ đủ đôn gỗ + bình + quạt, hết cảnh bình lơ lửng của M0-01B; còn vệt xám bóng sàn bên trái và chân đôn lộ rõ trên nền sàn nước tối.
  2. `tools/m0_01c_out/PWD09716_x_12/sheet.jpg` — Dáng đứng + tà voan + đôn cao + bình sen giữ tốt; nhưng thanh cuộn phông ở đỉnh trên và mảng bóng sàn dưới chân/tà voan lọt vào ảnh ghép, đồng thời 2 nụ sen nhạt trên bình bị khuyết cánh sáng.
  3. `tools/m0_01c_out/PWD09648_x_12/sheet.jpg` — Giữ nguyên bình đen, bàn gỗ chạm, hoa sen và bỏ sạch mảng trắng kín; nền bokeh (`z=1.50, r=28.7 px` do nhận `closeup`) tách biệt rõ mặt phẳng chủ thể và hậu cảnh so với nền gốc nét gắt.
  4. `tools/m0_01c_out/PWD09667_x_12/sheet.jpg` — Nền bokeh (`half, z=1.30, r=16.4 px`) làm mềm bình sen và lá sen phía sau tự nhiên, tách rõ chủ thể + hoa tiền cảnh so với bản nền gốc.
  5. `tools/m0_01c_out/PWD09671_x_12/sheet.jpg` — Cận mặt sạch viền tóc, nền bokeh (`closeup, z=1.50, r=28.7 px`) xoá mềm hẳn hậu cảnh lá sen, hết cảm giác ảnh dán.
  6. `tools/m0_01c_out/PWD09669_x_12/sheet.jpg` — Cận mặt sạch viền tóc, nền bokeh tách hậu cảnh tốt; còn 1 góc nền sáng nhỏ (`0.91%`) ở mép dưới-phải sau cuống hoa.

---

## 8. Kết quả `ruff`, `unittest`, 0 PID sót & `git status`

- `.venv/bin/ruff check tools tests` → `All checks passed!` (exit `0`).
- `.venv/bin/python -m unittest discover -s tests -v` → `Ran 22 tests in 0.364s — OK` (exit `0`, gồm 8 test M0-01 + 8 test M0-01B + 6 test M0-01C).
- Kiểm 0 PID sót: `summary.json` ghi `"stray_worker_pids": []`, `birefnet_summary.json` ghi `"stray_worker_pids": []`, lệnh `ps -eo pid,command | grep -E '[p]oc_birefnet_mask|[p]oc_lbm_relight'` → `0 stray workers`.
- `/Users/phuthanh/LLMLocalAI`: không thay đổi.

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
?? .ai-handoff/archive/M0-01_RESULT.md
?? .ai-handoff/archive/M0-01_TASK.md
?? pyproject.toml
?? tests/__init__.py
?? tests/unit/__init__.py
?? tests/unit/test_m0_01_poc_lbm.py
?? tests/unit/test_m0_01b_mask_placement.py
?? tests/unit/test_m0_01c_props_bokeh.py
?? tools/poc_birefnet_mask.py
?? tools/poc_common.py
?? tools/poc_lbm_relight.py
?? uv.lock
```

---

## 9. Vấn đề cần Claude / người dùng quyết

1. **Ngưỡng & cách đo `head_ratio` trên `PWD09648` (`0.2687` → `closeup` thay vì `three_quarter`):** hoa cài tóc làm rộng lát cắt đầu. Cần quyết xem chỉnh quy tắc đo cỡ cảnh (ví dụ dùng nhận diện khuôn mặt / MediaPipe hoặc lấy bề rộng tối thiểu vùng cổ) hay để người dùng chỉnh tay/chọn preset cỡ cảnh trên UI.
2. **Sót phông studio trên ảnh toàn thân có trần/bóng (`PWD09716` thanh cuộn phông trên đỉnh + tường phải; `PWD09579` vệt bóng xám-lạnh trái chân đôn; `PWD09669` góc nhỏ mép dưới-phải):**
   - Thanh cuộn phông trên đỉnh (`PWD09716`) bị kéo vào vì tà voan bay chạm tường phải; có thể chặn đơn giản thành phần đạo cụ chạm mép trên khi người không chạm mép trên, hoặc kết hợp SAM/cọ xoá nhanh trên Layer 3.
   - Bóng sàn lạnh trên phông ấm (`PWD09579`) có sắc lệch nhẹ khỏi `W` (~0.08–0.09); nâng nhẹ `sat_threshold` (ví dụ `0.10–0.12`) sẽ sạch bóng nhưng có rủi ro ăn thêm cánh hoa sen nhạt (như 2 nụ sen sáng ở `PWD09716`).
3. **Mất một phần cánh hoa sen trắng/hồng nhạt trên `PWD09716`:** đây là giới hạn đã dự báo trước của lọc màu thuần trên phông trắng (màu hoa gần trùng màu phông trắng). Giải quyết triệt để ở M3 bằng SAM 2.1 hoặc tô cọ giữ lại trên Layer 3 PSD.
4. **Mức phóng `z` và bán kính mờ `r` khởi điểm:** người dùng xem `contact.jpg` và 6 `sheet.jpg` để chốt bảng `(z, r)` chuẩn (đặc biệt độ mờ `r=0.014·H ≈ 29 px` ở cận mặt và `r=0.008·H ≈ 16 px` ở bán thân).
5. **Đỉnh RAM LBM (`9.38–9.60 GB`):** vẫn vượt nhẹ ngưỡng `9.50 GB` ở 7/12 lượt do bước nạp CPU của `get_model()` (như đã ghi nhận ở M0-01/M0-01B).
