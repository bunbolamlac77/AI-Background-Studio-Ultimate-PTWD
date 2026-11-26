# RESULT — M0-01B PoC tách nền BiRefNet + neo cạnh cắt (bán thân / cận mặt)

## 1. Task ID và trạng thái
- **Task ID:** `M0-01B` (chen giữa `M0-01` và `M0-02`, milestone `M0`)
- **Trạng thái:** **HOÀN TẤT ĐO THẬT — CHỜ CLAUDE REVIEW & NGƯỜI DÙNG CHẤM ẢNH**
- **Lệnh chạy lại kiểm chứng cho Tech Lead:**
  ```bash
  .venv/bin/python tools/poc_birefnet_mask.py --samples PWD09579 --dtypes fp32 --out-dir tools/m0_01b_out
  .venv/bin/python tools/poc_lbm_relight.py --samples PWD09579 --configs B_t64 --steps 1 --seed 42 --mask-dir tools/m0_01b_out --mask-name alpha_filtered.png --anchor-cut-edges --out-dir tools/m0_01b_out --task-id M0-01B
  ```

---

## 2. File đã tạo/sửa, lệnh tải BiRefNet, remote code & license

### File đã tạo/sửa (trong phạm vi cho phép)
- `tools/poc_common.py` — bổ sung `save_alpha_uint16`, `load_alpha_float`, `resize_long_edge`, `render_mask_overlay`, `render_cutout_checkerboard`, `detect_cut_edges`, `filter_props_connected_to_head`, `build_panel_sheet`; mở rộng `PlacementResult` và `compute_poc_placement` (nhánh neo cạnh cắt khi có cạnh dưới bị cắt, giữ nguyên nhánh P3 chân trời khi không cắt đáy).
- `tools/poc_birefnet_mask.py` (mới) — orchestrator + worker con offline tuần tự cho `BiRefNet_HR-matting` @ `1024²` (chặn tuyệt đối `> 1024`), theo đúng mã nạp S00-05 (`AutoModelForImageSegmentation.from_pretrained(..., trust_remote_code=True, local_files_only=True)`, `model(x)[-1].sigmoid()`), xuất `alpha_raw.png`, `alpha_filtered.png`, `overlay_raw.jpg`, `overlay_filtered.jpg`, `cutout.png`, `birefnet_metrics.json`.
- `tools/poc_lbm_relight.py` — thêm chế độ `--mask-dir`, `--mask-name`, `--mask-overrides`, `--anchor-cut-edges`, `--bg`, `--task-id`, dựng `sheet.jpg` 4 khung `(Mask | I_pre | I_lbm | Quotient)` khi dùng mask ngoài; chế độ mặc định M0-01 giữ nguyên.
- `tests/unit/test_m0_01b_mask_placement.py` (mới) — 8 unit test không nạp model (cạnh cắt, P3 đối chứng không cắt, bán thân, cắt đáy+trái, cắt đáy+trái+phải, lọc đạo cụ rời/dính, chặn 2048², quét AST không `shell=True`/quét đĩa/`torch.load`/`*.bin`).
- `.gitignore` — thêm `tools/m0_01b_out/`.
- `tools/m0_01b_out/` (gitignore) — đầy đủ đầu ra cho 4 cặp `PWD09579_x_12`, `PWD09648_x_12`, `PWD09667_x_12`, `PWD09671_x_12`, `birefnet_summary.json`, `summary.json`.
- `/Users/phuthanh/LLMLocalAI/matting/BiRefNet_HR-matting/` — 6 file tải về + `manifest.json`.
- `.ai-handoff/RESULT.md` — báo cáo này.

*(Không sửa tài liệu chuẩn, không sửa `pyproject.toml`/`uv.lock`, không cài thêm gói nào, không tạo `src/`, không sửa `tools/m0_01_out/`, không commit.)*

### Lệnh tải nguyên văn & commit hash `revision`
- **Repo:** `ZhengPeng7/BiRefNet_HR-matting`
- **Commit hash (`revision`):** `5d6b6f8adcb5b417c871b1d84ceaae9871355b7f`
- **License:** **MIT** (đọc từ frontmatter `README.md`: `license: mit` và badge `License-MIT`).
- **Lệnh tải đã chạy nguyên văn:**
  ```bash
  TMP_HF=$(mktemp -d /tmp/hf_birefnet_XXXXXX) && HF_HOME="$TMP_HF" .venv/bin/python -c "
  import hashlib, json, shutil, time
  from pathlib import Path
  from huggingface_hub import snapshot_download

  dst = Path('/Users/phuthanh/LLMLocalAI/matting/BiRefNet_HR-matting')
  dst.mkdir(parents=True, exist_ok=True)
  rev = '5d6b6f8adcb5b417c871b1d84ceaae9871355b7f'
  snapshot_download(
      repo_id='ZhengPeng7/BiRefNet_HR-matting',
      revision=rev,
      local_dir=str(dst),
      allow_patterns=['*.safetensors', 'config.json', '*.py', 'README*', 'LICENSE*'],
      ignore_patterns=['*.bin', '*.pth', '*.pt'],
  )
  cache_sub = dst / '.cache'
  if cache_sub.exists():
      shutil.rmtree(cache_sub)
  ... # ghi manifest.json
  " && rm -rf "$TMP_HF"
  ```
- **Xác minh SHA-256 kho model (`6/6` file khớp `manifest.json`, 0 file `.bin`/`.pth`/`.pt`):**
  - `BiRefNet_config.py`: `298 B` · `sha256=e7b8c2a74f6cea6a59553d517f71d47f2c1d90e670a13416af17c25fe2f3dc52`
  - `README.md`: `11,522 B` · `sha256=834ba4551d22697900286f26909064338c1e04dd44a8feb43e2992c0d644334b`
  - `birefnet.py`: `92,134 B` · `sha256=2a45b4e0ece72d7c4212bca1a988e7d7e52bfe9f98ec59c58b8809c8a8b7a831`
  - `config.json`: `416 B` · `sha256=d0b779ee9a76bf079673c5852c346f439591f016ca0d778a87bbd1dcbe24398a`
  - `handler.py`: `4,765 B` · `sha256=b0578adfb01ab1db250a30f4450ca8b9ac4f0a544105f4c13188bd82bd121059`
  - `model.safetensors`: `444,473,596 B` · `sha256=a5a4de698739ea5e0e8bbab28e1b293dde95092b87a442d566cbc585c53cef55`

### Kiểm tra remote code `*.py` & import ngoài
Tất cả gói ngoài đều đã có sẵn trong `.venv` (không cài thêm gói nào):
- `BiRefNet_config.py`: `transformers` (có sẵn `4.56.2`)
- `birefnet.py`: `einops` (`0.8.2`), `kornia` (`0.9.2`), `numpy` (`1.26.4`), `timm` (`1.0.31`), `torch` (`2.6.0`), `torchvision` (`0.21.0`), `transformers` (`4.56.2`). `config.json` đặt `"bb_pretrained": false` nên không gọi mạng khi nạp.
- `handler.py` (không dùng lúc chạy): `PIL`, `cv2`, `numpy`, `requests`, `torch`, `torchvision`, `transformers`.

---

## 3. Bảng số đo thật BiRefNet_HR-matting @ `1024²` trên MPS

Trần MPS `9.00 GiB` (`fraction = 0.760134` trên `recommended_max_memory = 11.840 GiB`). Worker chỉ nhận tensor `1×3×1024×1024` (không giữ ảnh gốc 33 MP).

| Ảnh | `dtype` | Trạng thái | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver / current alloc (GB) | NaN | IoU `fp16/fp32` |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- | :--- | :--- |
| `PWD09579` | `fp32` | `OK` | 1.835 | 9.268 | 7.575 | `1.574 / 0.824` | `False` | — |
| `PWD09579` | `fp16` | `TIMEOUT (>240 s)` | — | — | 2.981 | `0.000 / 0.000` | — | Không có (timeout) |
| `PWD09648` | `fp32` | `OK` | 2.458 | 8.609 | 7.576 | `1.574 / 0.824` | `False` | — |
| `PWD09648` | `fp16` | `SKIP` (sau timeout `PWD09579`) | — | — | — | — | — | — |
| `PWD09667` | `fp32` | `OK` | 2.224 | 8.564 | 7.574 | `1.574 / 0.824` | `False` | — |
| `PWD09667` | `fp16` | `SKIP` (sau timeout `PWD09579`) | — | — | — | — | — | — |
| `PWD09671` | `fp32` | `OK` | 2.170 | 7.876 | 7.579 | `1.574 / 0.824` | `False` | — |
| `PWD09671` | `fp16` | `SKIP` (sau timeout `PWD09579`) | — | — | — | — | — | — |

- **Nguyên nhân gốc `fp16` timeout (log thật từ worker):**
  `Warning: The operator 'torchvision::deform_conv2d' is not currently supported on the MPS backend and will fall back to run on the CPU.`
  Trên CPU ARM64, `deform_conv2d` ở `float32` hoàn tất toàn mạng trong `7.9–9.3 s` (đỉnh `7.57–7.58 GB ≤ 9.5 GB`, `0` NaN), nhưng ở `float16` chạy fallback CPU không tối ưu nên vượt quá `240 s` ngay ảnh đầu tiên (lượt thử 1 của `PWD09579` đo được `fp32` load `3.224 s`, infer `8.833 s`, đỉnh `6.859 GB`, `fp16` `TIMEOUT` tại `240 s` với đỉnh `2.981 GB`). → Chốt dùng `fp32` @ `1024²` cho BiRefNet trên M1 Pro.

---

## 4. Bảng lọc đạo cụ (thành phần liên thông chứa điểm neo đầu)

| Ảnh | Số thành phần (`α>0.5`) | Thành phần bỏ | Diện tích bị bỏ (%) | Điểm neo đầu `(x, y)` | Đạo cụ còn sót (quan sát trực tiếp trên `overlay_filtered.jpg` & `cutout.png`) |
| :--- | ---: | ---: | ---: | :--- | :--- |
| `PWD09579` | 4 | 3 | `0.0093%` | `(2390, 1775)` | **Còn sót bình sen + quạt** đặt trên đôn gỗ bên trái người (đôn gỗ đã được BiRefNet bỏ sạch, nhưng bình/quạt/cành sen chạm trực tiếp vào khuỷu tay áo phải của người → dính thành 1 thành phần duy nhất, **không tách được bằng liên thông**). |
| `PWD09648` | 20 | 19 | `0.0302%` | `(2137, 877)` | BiRefNet đã **bỏ sạch bình đen, bàn gỗ và khối nền trắng bên phải**; chỉ **còn sót 2 bông sen** từ bình phía sau chồng/dính sát vai trái người → dính thành 1 thành phần với người, **không tách được bằng liên thông** (19 thành phần bị bỏ là các đốm nhiễu nhỏ). |
| `PWD09667` | 15 | 14 | `0.0203%` | `(2578, 854)` | Không có bình/bàn rời; chỉ còn người và các cành/bông sen tiền cảnh trước ngực (liền khối với người). 14 thành phần bỏ là đốm nhiễu nhỏ viền tóc/hoa. |
| `PWD09671` | 29 | 28 | `0.0329%` | `(2484, 429)` | Không có bình/bàn rời; giữ người cận mặt và hoa sen tiền cảnh (liền khối). 28 thành phần bỏ là đốm nhiễu nhỏ viền tóc/hoa. |

*(Cả 4 ảnh đều dùng `alpha_filtered.png` cho bước ghép LBM vì chỉ bỏ `0.01%–0.03%` đốm nhiễu rời mà không làm mất chi tiết chủ thể so với `alpha_raw.png`.)*

---

## 5. Bảng đặt vị trí (neo cạnh cắt vs P3 chân trời)

Khung nền 2K `1365×2048` (`Nền/12.jpg`), ảnh mẫu `4672×7008`.

| Ảnh | Cạnh cắt phát hiện | Nhánh quy tắc | `scale` (`s`) | `x_center` / `tx` (px) | `v_foot_bg` / `ty` (px) | `mapped_bbox (y0, x0, y1, x1)` | Khoảng hở đỉnh (%) |
| :--- | :--- | :--- | ---: | :--- | :--- | :--- | ---: |
| `PWD09579` | *(không có)* | `p3_horizon` | `0.277292` | `682.50 / 44.73` | `1934.35 / 52.37` | `(501.03, 327.01, 1934.35, 1037.99)` | `24.46%` |
| `PWD09648` | `dưới` | `cut_anchor_bottom` | `0.291323` | `682.50 / 33.43` | `2048.00 / 6.70` | `(204.80, 226.87, 2048.00, 1138.13)` | `10.00%` |
| `PWD09667` | `dưới, trái, phải` | `cut_anchor_bottom_lr` | `0.292229` | `682.50 / 0.00` | `2048.00 / 0.35` | `(189.72, 0.00, 2048.00, 1365.00)` | `9.26%` |
| `PWD09671` | `dưới, trái, phải` | `cut_anchor_bottom_lr` | `0.292229` | `682.50 / 0.00` | `2048.00 / 0.35` | `(61.72, 0.00, 2048.00, 1365.00)` | `3.01%` |

### Đối chiếu `PWD09579` với M0-01
- **Trên cùng mask M0-01 (`estimate_white_bg_mask`, bbox `(387, 0, 6921, 4671)`):** gọi `compute_poc_placement(..., anchor_cut_edges=False)` và `anchor_cut_edges=True` đều đi vào nhánh `p3_horizon` và cho **cùng tuyệt đối** `s = 0.219373`, `v_foot_bg = 1773.60`, `x_center = 682.50` — **độ lệch `0.00 px` (`≤ 1 px`)**.
- **Khi đổi sang mask BiRefNet của M0-01B:** bbox thực của người thu gọn từ `(387, 0, 6921, 4671)` (`fg_h = 6535`, do mask M0-01 bị loang lên phông xám phía trên đầu) về `(1618, 1018, 6787, 3582)` (`fg_h = 5170`). Công thức P3 không đổi nhưng dùng đúng chiều cao chủ thể thực nên `s` tăng từ `0.219373` lên `0.277292` và `v_foot_bg` đặt ở `1934.35 px` (`94.45%` H, trên sàn nước, không chạm kẹp `97%`).

---

## 6. Bảng LBM `B_t64` (1 bước, `seed = 42`, bucket `768×1280`)

| Cặp | Trạng thái | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver alloc (GB) | NaN / Đen | ECC TB / max (px) | `ecc_cc` |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- | :--- | ---: |
| `PWD09579_x_12` | `OK` | 27.527 | 12.393 | 9.410 | 7.866 | `False / False` | `0.406 / 0.554` | `0.921` |
| `PWD09648_x_12` | `OK` | 27.670 | 12.516 | 9.448 | 7.702 | `False / False` | `0.535 / 1.093` | `0.860` |
| `PWD09667_x_12` | `OK` | 26.153 | 11.996 | 9.454 | 7.866 | `False / False` | `0.506 / 0.972` | `0.880` |
| `PWD09671_x_12` | `OK` | 21.297 | 12.461 | 9.586 | 7.702 | `False / False` | `0.175 / 0.311` | `0.956` |

---

## 7. Đường dẫn `sheet.jpg` từng ảnh & nhận xét khách quan

1. `tools/m0_01b_out/PWD09579_x_12/sheet.jpg` (nguyên người ngồi):
   - Đôn gỗ và phông trắng đã mất; bình sen + quạt phía trên đôn vẫn bám vào tay áo phải nên hiện "lơ lửng" trên nền đầm sen.
   - Chủ thể đứng đúng tỉ lệ hơn M0-01 nhờ bỏ được vùng loang phía trên đầu; `Quotient 2K` giữ chi tiết khuôn mặt/hoa thêu và đưa tông ánh sáng trầm ấm gần nền.
2. `tools/m0_01b_out/PWD09648_x_12/sheet.jpg` (ba phần tư cắt đùi):
   - Hết hẳn lỗi mảng trắng chữ nhật và đã bỏ được toàn bộ bình đen + bàn gỗ; còn sót 2 bông sen rời sát vai trái của mẫu.
   - Mép cắt ngang đùi chạm kín đáy khung (`y=2048`), đỉnh đầu cách mép trên đúng `10.0%` H, không còn bị treo lơ lửng trên sàn như M0-01.
3. `tools/m0_01b_out/PWD09667_x_12/sheet.jpg` (bán thân):
   - Hết mảng trắng dính viền; mép cắt đáy, trái và phải (đầu bông sen) chạm kín viền khung (`y=2048`, `x=0`, `x=1365`), khoảng hở đỉnh `9.26%`.
   - `Quotient 2K` giữ nguyên độ nét mắt/tóc/hoa gốc và giảm độ chói đèn studio.
4. `tools/m0_01b_out/PWD09671_x_12/sheet.jpg` (cận mặt):
   - Tách tóc và gương mặt cận cảnh sạch phông trắng; 3 cạnh cắt (đáy, trái, phải) đều chạm kín khung (`y=2048`, `x=0`, `x=1365`), khoảng hở đỉnh `3.01%` (không cắt đỉnh đầu).
   - `I_lbm` và `Quotient 2K` đồng bộ tông màu ấm nhẹ, dịch chuyển ECC nhỏ (`0.175 px`).

*(Tất cả ảnh debug đầy đủ nằm trong `tools/m0_01b_out/<ảnh>_x_12/`: `alpha_raw.png`, `alpha_filtered.png`, `overlay_raw.jpg`, `overlay_filtered.jpg`, `cutout.png`, `I_pre.png`, `I_lbm_B_t64_1.png`, `R_vis.png`, `quotient_2k.png`, `sheet.jpg`, `metrics.json`.)*

---

## 8. Kết quả `ruff`, `unittest`, kiểm 0 PID sót & `git status`

### Lệnh đã chạy nguyên văn & kết quả
1. `.venv/bin/ruff check tools tests` → `All checks passed!` (exit `0`).
2. `.venv/bin/python -m unittest discover -s tests -v` → `Ran 16 tests in 0.151s — OK` (exit `0`, gồm đủ 8 test M0-01 + 8 test M0-01B).
3. Kiểm SHA-256 `manifest.json` BiRefNet → `MANIFEST_SHA256_OK: 6/6`.
4. Kiểm 0 PID sót: `summary.json` ghi `"stray_worker_pids": []`, `birefnet_summary.json` ghi `"stray_worker_pids": []`, xác nhận hệ thống `0` worker đang chạy.
5. Kiểm kho `/Users/phuthanh/LLMLocalAI`: chỉ thêm đúng `/Users/phuthanh/LLMLocalAI/matting/BiRefNet_HR-matting/` (không thay đổi thư mục `relighting/`).

### `git status --short --untracked-files=all`
```text
 M .ai-handoff/MASTER_PLAN.md
 M .ai-handoff/RESULT.md
 M .ai-handoff/TASK.md
 M .gitignore
 M PROGRESS.md
 M TASKS.md
?? .ai-handoff/archive/M0-01_RESULT.md
?? .ai-handoff/archive/M0-01_TASK.md
?? pyproject.toml
?? tests/__init__.py
?? tests/unit/__init__.py
?? tests/unit/test_m0_01_poc_lbm.py
?? tests/unit/test_m0_01b_mask_placement.py
?? tools/poc_birefnet_mask.py
?? tools/poc_common.py
?? tools/poc_lbm_relight.py
?? uv.lock
```
*(Ghi chú: `M .ai-handoff/MASTER_PLAN.md`, `M .ai-handoff/TASK.md`, `M PROGRESS.md`, `M TASKS.md`, `?? .ai-handoff/archive/...`, `pyproject.toml`, `uv.lock` là trạng thái có sẵn từ trước khi nhận task M0-01B.)*

---

## 9. Vấn đề cần Claude / người dùng quyết

1. **Đạo cụ dính liền người (`PWD09579` bình + quạt bên tay phải; `PWD09648` 2 bông sen sát vai trái):**
   - BiRefNet_HR-matting `1024²` tách sạch phông trắng và tự bỏ được toàn bộ bàn/đôn gỗ trên cả `PWD09579` và `PWD09648`, nhưng phần đạo cụ chạm trực tiếp vào cơ thể/tay áo dính chung thành phần liên thông với người nên quy tắc lọc liên thông không cắt được.
   - Đề xuất giữ nguyên kế hoạch dự án: xử lý trường hợp đạo cụ dính liền bằng điểm click / mask loại trừ SAM 2.1 ở M3 (hoặc tô cọ nhanh trên Layer 3 trong Photoshop).
2. **Chốt `fp32` cho BiRefNet_HR-matting `1024²` trên MPS:**
   - `fp32` chạy ổn định `7.9–9.3 s/ảnh`, đỉnh `7.57–7.58 GB` (`≤ 9.5 GB`), `0` NaN. `fp16` bị timeout `> 240 s` do `torchvision::deform_conv2d` rơi về CPU ở `float16`. Đề xuất chốt `fp32` cho M1-02 (không dùng `fp16` cho BiRefNet trên MPS).
3. **Đỉnh RAM LBM trên `PWD09671` (`9.586 GB`, nhỉnh quá ngưỡng AC-04 `9.50 GB` `0.086 GB`):**
   - Cùng nguyên nhân đã báo ở M0-01 (`get_model()` nạp bản sao CPU + `safetensors.load_file` trước khi giải phóng). Nếu chọn LBM làm oracle ở M2-01, cần duyệt tối ưu bước nạp (`assign=True` / `meta` init).
4. **Chấm ảnh `sheet.jpg`:** Người dùng xem 4 file `sheet.jpg` trong `tools/m0_01b_out/` để duyệt chất lượng tách nền, bố cục neo cạnh cắt và hoà sáng LBM trước khi sang `M0-02`.
