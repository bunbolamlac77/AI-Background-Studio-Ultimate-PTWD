# RESULT — M0-01 PoC hoà sáng LBM trên MPS

## 1. Task ID và trạng thái
- **Task ID:** `M0-01` (milestone `M0`, lượt chạy tiếp sau `BLOCKED` lần 1)
- **Trạng thái:** **HOÀN TẤT ĐO THẬT — CHỜ CLAUDE REVIEW**
- **Lệnh chạy lại một cấu hình mẫu (cho Tech Lead kiểm chứng):**
  ```bash
  .venv/bin/python tools/poc_lbm_relight.py --samples PWD09579 --configs B_t64 --steps 1
  ```

---

## 2. File đã tạo/sửa, lệnh cài đặt nguyên văn & license model

### File đã tạo/sửa (trong phạm vi được phép)
- `pyproject.toml` — khôi phục từ `git show poc-s00:pyproject.toml`, thêm `diffusers==0.32.2`, `pydantic==2.14.4`, `lpips==0.1.4`, ghi chú lệnh cài `lbm --no-deps` kèm commit hash, `extend-exclude = ["tools/m0_01_out"]`.
- `uv.lock` — khoá 71 gói (giữ nguyên `torch==2.6.0`, `torchvision==0.21.0`, `transformers==4.56.2`, `numpy==1.26.4`; không cài gói cấm `accelerate`, `gradio`, `flex-gemm`).
- `.gitignore` — thêm `tools/m0_01_out/`.
- `tools/poc_common.py` — đo `ri_phys_footprint` (`ctypes` `proc_pid_rusage`), `hw.memsize`, `memorystatus_vm_pressure_level`, chặn Photoshop, offline env & `socket_blocker` ngoài loopback, đọc/ghi ảnh (không dùng `PIL.Image.open`), chọn bucket `ASPECT_RATIOS`, mask phông trắng PoC, đặt vị trí P3, kiểm NaN/đen, căn ECC affine, Guided Filter `r=16` Linear sRGB, quotient 2K, ghép `sheet.jpg`.
- `tools/poc_lbm_relight.py` — orchestrator + worker con offline tuần tự, nạp model sao y `src/lbm/inference/utils.py::get_model` (dòng 45–85, chỉ đổi `config["backbone_signature"]` trỏ local) và suy luận sao y `src/lbm/inference/inference.py::evaluate` (dòng 45–68, đổi `.cuda()` → `.to("mps")`, `seed=42`).
- `tests/__init__.py`, `tests/unit/__init__.py`, `tests/unit/test_m0_01_poc_lbm.py` — 8 unit test không nạp model.
- `tools/m0_01_out/` (gitignore) — `summary.json` và 3 thư mục cặp (`I_pre.png`, `I_lbm_B_t64_{1,2,4}.png`, `R_vis.png`, `quotient_2k.png`, `sheet.jpg`, `metrics.json`).
- `/Users/phuthanh/LLMLocalAI/relighting/lbm-relighting/` — `README.md`, `config.yaml`, `model.safetensors`, `manifest.json`.
- `/Users/phuthanh/LLMLocalAI/relighting/sdxl-base-1.0-backbone/` — đúng 3 file `vae/config.json`, `vae/diffusion_pytorch_model.safetensors`, `scheduler/scheduler_config.json` + `manifest.json`.
- `.ai-handoff/RESULT.md` — báo cáo này.

*(Không sửa tài liệu chuẩn nào, không tạo `src/`, không sửa `site-packages`, không commit. Trong `git status` có `M .ai-handoff/TASK.md` là thay đổi do Tech Lead ghi mục "Quyết định sau BLOCKED lần 1" trước lượt chạy này.)*

### Lệnh cài đặt đã chạy nguyên văn
```bash
uv sync
uv pip install --python .venv/bin/python --no-deps "lbm @ git+https://github.com/gojasper/LBM.git@cafebc46a9ac16dcc61691d289cc4676b5c75380"
uv lock && uv sync --inexact
```
- Phiên bản thực cài: `torch==2.6.0`, `torchvision==0.21.0`, `transformers==4.56.2`, `numpy==1.26.4`, `diffusers==0.32.2`, `pydantic==2.14.4`, `lpips==0.1.4`, `lbm==0.1` (`cafebc46a9ac16dcc61691d289cc4676b5c75380`).
- Gói cấm: `accelerate=False`, `gradio=False`, `flex_gemm=False`.

### License & xác minh SHA-256 kho model (`/Users/phuthanh/LLMLocalAI/relighting/`)
- **`jasperai/LBM_relighting`** (rev `9bd5091f1768acac248528738c11c064cdc83b9c`): **CC BY-NC 4.0** (đọc từ `README.md` và `LICENCE.txt` của `gojasper/LBM`).
  - `README.md`: `2,029 B` · `sha256=fa5f50bf88c22dc8e673fcaf6d0b96fcb725f4c9bf6bc1db5239a5d7802c7723`
  - `config.yaml`: `351 B` · `sha256=1d547e2e06a9d0370a2ed4f09b60f97a2cb31232f4c2589bba6f70aa94e005c8`
  - `model.safetensors`: `5,020,040,640 B` · `sha256=3862fe208cabd245b0f9212f7451d80723a5a9e4978a0af728f8b033cba7397a`
- **`stabilityai/stable-diffusion-xl-base-1.0`** (rev `462165984030d82259a11f4367a4eed129e94a7b`): **CreativeML Open RAIL++-M License (`openrail++`)** (đọc từ `LICENSE.md` & model card).
  - `vae/config.json`: `642 B` · `sha256=0b331c8ac22ded5f9997a144a575c1d113d6169aff262c353f39015bd24a6264`
  - `vae/diffusion_pytorch_model.safetensors`: `334,643,268 B` · `sha256=1598f3d24932bcfe6634e8b618ea1e30ab1d57f5aad13a6d2de446d2199f2341`
  - `scheduler/scheduler_config.json`: `479 B` · `sha256=af3e45a949aff8b8341ab8b811429ec03fee857a700a1d9477363e4fff9666e2`
- Đã kiểm độc lập `6/6` file khớp SHA-256 & kích thước với 2 `manifest.json`.

---

## 3. Bảng số đo thật trên M1 Pro 16 GB

- **Thông số chung:** `seed = 42` · nền `/Users/phuthanh/HINHANH/26.10 Stu Win/Nền/12.jpg` (`1365×2048`) · bucket LBM `768×1280` (méo tỉ lệ `9.978%` so với nền `2:3`) · trần MPS `torch.mps.set_per_process_memory_fraction(0.760134)` ứng với `9.00 GiB` trên mẫu số `torch.mps.recommended_max_memory() = 12,713,115,648 B` (`11.840 GiB`, tổng RAM `17,179,869,184 B`).
- **Cấu hình thử nghiệm:**
  - `B`: toàn model `bfloat16`, giữ nguyên `tiling_size=(128, 128)` từ `_get_model_from_config`.
  - `B_t64`: toàn model `bfloat16`, đặt thuộc tính công khai `model.vae.tiling_size = (64, 64)` (mặc định của `AutoencoderKLDiffusersConfig`, dùng `Tiler` sẵn của wrapper, không gọi `enable_tiling()` của diffusers, không sửa `site-packages`).
  - `A`: UNet `float16`, VAE `float32` (gắn `forward_pre_hook` ép `fp32` tại `post_quant_conv`), `tiling_size=(128, 128)`.
  - Không chạy `fp32` toàn phần vì trọng số `~10 GB` vượt trần `9.0 GB` MPS và `9.5 GB` `phys_footprint`.

| Cặp | Cấu hình | Bước | Trạng thái | Nạp (s) | Suy luận (s) | Đỉnh `phys_footprint` (GB) | MPS driver alloc (GB) | NaN / Đen | ECC dịch chuyển TB / max (px) |
| :--- | :--- | ---: | :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| `PWD09579_x_12` | `B` | 1 | `OOM` (`vae.decode`) | 29.508 | — | 9.518 | 8.827 | — | — |
| `PWD09579_x_12` | `B` | 2, 4 | `SKIP` (sau OOM bước 1) | — | — | — | — | — | — |
| `PWD09579_x_12` | `B_t64` | 1 | `OK` | 24.361 | 13.369 | 9.518 | 7.866 | `False / False` | `0.073 / 0.139` |
| `PWD09579_x_12` | `B_t64` | 2 | `OK` | 23.472 | 17.233 | 9.589 | 7.426 | `False / False` | `0.076 / 0.159` |
| `PWD09579_x_12` | `B_t64` | 4 | `OK` | 26.644 | 24.217 | 9.470 | 7.426 | `False / False` | `0.067 / 0.147` |
| `PWD09579_x_12` | `A` | 1 | `OOM` (`vae.encode`) | 25.064 | — | 9.453 | 8.313 | — | — |
| `PWD09579_x_12` | `A` | 2, 4 | `SKIP` (sau OOM bước 1) | — | — | — | — | — | — |
| `PWD09648_x_12` | `B` | 1 | `OOM` (`vae.decode`) | 28.101 | — | 9.450 | 8.827 | — | — |
| `PWD09648_x_12` | `B` | 2, 4 | `SKIP` (sau OOM bước 1) | — | — | — | — | — | — |
| `PWD09648_x_12` | `B_t64` | 1 | `OK` | 23.625 | 13.699 | 9.486 | 7.426 | `False / False` | `0.111 / 0.180` |
| `PWD09648_x_12` | `B_t64` | 2 | `OK` | 25.689 | 15.897 | 9.424 | 7.866 | `False / False` | `0.096 / 0.151` |
| `PWD09648_x_12` | `B_t64` | 4 | `OK` | 24.244 | 23.111 | 9.594 | 7.866 | `False / False` | `0.084 / 0.140` |
| `PWD09648_x_12` | `A` | 1 | `OOM` (`vae.encode`) | 25.052 | — | 9.601 | 8.313 | — | — |
| `PWD09648_x_12` | `A` | 2, 4 | `SKIP` (sau OOM bước 1) | — | — | — | — | — | — |
| `PWD09667_x_12` | `B` | 1 | `OOM` (`vae.decode`) | 28.505 | — | 9.459 | 8.827 | — | — |
| `PWD09667_x_12` | `B` | 2, 4 | `SKIP` (sau OOM bước 1) | — | — | — | — | — | — |
| `PWD09667_x_12` | `B_t64` | 1 | `OK` | 23.248 | 12.642 | 9.513 | 7.426 | `False / False` | `0.151 / 0.249` |
| `PWD09667_x_12` | `B_t64` | 2 | `OK` | 24.690 | 16.322 | 9.592 | 7.702 | `False / False` | `0.127 / 0.187` |
| `PWD09667_x_12` | `B_t64` | 4 | `OK` | 23.552 | 22.882 | 9.593 | 7.426 | `False / False` | `0.118 / 0.176` |
| `PWD09667_x_12` | `A` | 1 | `OOM` (`vae.encode`) | 23.836 | — | 9.593 | 8.313 | — | — |
| `PWD09667_x_12` | `A` | 2, 4 | `SKIP` (sau OOM bước 1) | — | — | — | — | — | — |

### Chi tiết lỗi OOM thật
- **`B` (`tiling_size=(128, 128)`):** Chạy xong `vae.encode` và toàn bộ UNet, OOM tại `vae.decode` → `group_norm` trên tile `1024×1024 px`: `MPS allocated: 7.88 GB, other allocations: 966.62 MB, max allowed: 9.00 GB. Tried to allocate 1024.00 MB on private pool.`
- **`A` (`UNet fp16, VAE fp32`):** OOM ngay tại `vae.encode` → `mid_block` `F.scaled_dot_product_attention` (không có tiling cho `encode` trong `AutoencoderKLDiffusers`): `MPS allocated: 8.30 GB, other allocations: 16.86 MB, max allowed: 9.00 GB. Tried to allocate 900.00 MB on private pool.`
- **`B_t64` (`tiling_size=(64, 64)`):** `9/9` lượt hoàn tất ổn định (`12.6–13.7 s` ở 1 bước, `15.9–17.2 s` ở 2 bước, `22.9–24.2 s` ở 4 bước; tổng `load + infer ≈ 36–51 s`), `0` NaN, `0` ảnh đen, dịch chuyển ECC rất nhỏ (`0.067–0.151 px`, tương quan `ecc_cc = 0.928–0.980`).

---

## 4. Đường dẫn `sheet.jpg` từng cặp & nhận xét khách quan

*(Tất cả ảnh `sheet.jpg` dựng từ lần hợp lệ đầu tiên `B_t64` bước 1; không đánh giá chủ quan "đẹp/xấu" thay người dùng.)*

1. `tools/m0_01_out/PWD09579_x_12/sheet.jpg` (ngồi + đôn gỗ):
   - `I_lbm` hạ độ sáng và làm ấm tông da/váy so với `I_pre` để gần tông nền nâu/sen, đồng thời làm mềm/biến đổi nhẹ chi tiết khuôn mặt và hoa văn thêu (độ phân giải bucket `768×1280`).
   - `Quotient 2K` truyền tông ánh sáng trầm/ấm sang chủ thể trong khi giữ nguyên độ sắc nét khuôn mặt và đường thêu từ ảnh gốc.
   - Mask PoC đơn giản (không dùng model) còn giữ một mảng sàn/phông xám studio quanh đôn gỗ và mép phải.
2. `tools/m0_01_out/PWD09648_x_12/sheet.jpg` (váy voan + cầm hoa + bình sen):
   - `I_lbm` hạ phơi sáng vùng da/váy gắt của đèn studio và ngả ấm theo nền; chi tiết mắt/môi trên `I_lbm` mềm hơn ảnh gốc, trong khi `Quotient 2K` giữ chi tiết gốc.
   - Mask PoC còn sót mảng phông trắng bị kín giữa người và bình hoa bên phải.
3. `tools/m0_01_out/PWD09667_x_12/sheet.jpg` (bán thân):
   - `I_lbm` giảm độ chói trên mặt/cổ/hoa và đưa màu về cùng dải sáng nền; `Quotient 2K` bảo toàn kết cấu da, tóc và hoa thêu gốc.
   - Mask PoC còn giữ phần phông bên phải vùng tóc/hoa.

---

## 5. Tham số đặt vị trí PoC (P3) từng cặp

Khung 2K `1365×2048` (`v_h_nền = 1024.0`, `x_center = 682.5`), ảnh mẫu `4672×7008` (`v_h_mẫu = 3504.0`):

| Cặp | `v_chân_mẫu` (px) | `scale` (`s`) | `v_chân_nền` (px) | Tỉ lệ `v_chân_nền / H` | Kẹp `0.97·H`? | Ghi chú bố cục |
| :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| `PWD09579_x_12` | 6921.0 | `0.219373` | `1773.60` | `86.60%` | Không | Mẫu ngồi + đôn đặt gọn trên vùng sàn nước |
| `PWD09648_x_12` | 7007.0 | `0.226477` | `1817.35` | `88.74%` | Không | Ảnh cắt ngang thân (`v_foot=7007`) → mép cắt bị treo trên đáy khung |
| `PWD09667_x_12` | 7007.0 | `0.224949` | `1812.00` | `88.48%` | Không | Ảnh bán thân (`v_foot=7007`) → mép cắt bị treo trên đáy khung |

---

## 6. Kết quả `ruff`, `unittest`, kiểm PID sót & `git status`

### Lệnh đã chạy nguyên văn & kết quả
1. `.venv/bin/ruff check tools tests` → `All checks passed!` (exit `0`)
2. `.venv/bin/python -m unittest discover -s tests -v` → `Ran 8 tests in 0.048s — OK` (exit `0`):
   - `test_bucket_selection_matches_official_evaluate`: PASS
   - `test_detect_nan_and_black_image`: PASS
   - `test_ecc_recovers_2px_shift`: PASS
   - `test_poc_placement_formula`: PASS
   - `test_quotient_with_unit_ratio_preserves_input`: PASS
   - `test_socket_blocker_blocks_external_connect`: PASS
   - `test_static_gate_no_shell_true_or_disk_scan_or_pillow_open`: PASS
   - `test_white_bg_mask_synthetic_iou`: PASS
3. `.venv/bin/python tools/poc_lbm_relight.py --samples PWD09579 PWD09648 PWD09667 --configs B B_t64 A --steps 1 2 4` → exit `0`, `stray_worker_pids = []` (`0` PID sót; xác nhận thêm `pgrep -f poc_lbm_relight.py` → `0 stray workers`).

### `git status --short --untracked-files=all`
```text
 M .ai-handoff/RESULT.md
 M .ai-handoff/TASK.md
 M .gitignore
?? pyproject.toml
?? tests/__init__.py
?? tests/unit/__init__.py
?? tests/unit/test_m0_01_poc_lbm.py
?? tools/poc_common.py
?? tools/poc_lbm_relight.py
?? uv.lock
```

---

## 7. Vấn đề cần Claude / người dùng quyết

1. **Đánh giá chất lượng ảnh `sheet.jpg` (`B_t64`):** Người dùng xem 3 file `sheet.jpg` (cùng `I_lbm_B_t64_{1,2,4}.png`, `quotient_2k.png`, `R_vis.png`) để chấm chất lượng hoà sáng LBM trước khi sang `M0-02` (PoC Gemini) và cổng `M0-G`.
2. **Trần `tiling_size` và đỉnh RAM `9.42–9.59 GB` (AC-04 quy định `≤ 9.5 GB`):**
   - `B` (`tiling_size=(128, 128)`) và `A` (`UNet fp16 + VAE fp32`) đều OOM dưới trần `9.0 GB` MPS.
   - `B_t64` (`bfloat16`, `tiling_size=(64, 64)`) chạy ổn định không NaN/đen (`mps_driver_allocated = 7.43–7.87 GB`), nhưng `peak_phys_footprint` đạt `9.42–9.59 GB` (nhỉnh quá `9.50 GB` tối đa `0.094 GB` ở 6/9 lượt). Nguyên nhân: hàm nạp sao y `get_model()` khởi tạo `model` trên CPU (`~4.7 GiB`) đồng thời `load_file()` giữ `sd` (`~4.7 GiB`) trước khi `load_state_dict` xong và `del sd`. Nếu sang `M2-01` dùng LBM, cần duyệt tối ưu bước nạp (ví dụ `load_state_dict(..., assign=True)` hoặc khởi tạo `meta`) để hạ đỉnh nạp về `~7.5–8.0 GB` dưới ngưỡng AC-04, đồng thời chính thức chốt `bfloat16` + `tiling_size=(64, 64)` thay vì `UNet fp16 + VAE fp32`.
3. **Ngoại lệ P3 cho ảnh bán thân (`PWD09648`, `PWD09667`):** Công thức khớp chân trời P3 hoạt động hợp lý cho ảnh toàn thân/ngồi (`PWD09579`, chân ở `86.6%`), nhưng với ảnh cắt ngang thân chạm mép đáy ảnh mẫu (`v_foot_subj == H_subj - 1`), công thức đặt mép cắt lơ lửng ở `~88.5%` chiều cao khung nền — cần bổ sung quy tắc neo đáy cho ảnh bán thân ở `M1-03`.
4. **Cập nhật `12.jpg`:** Ảnh `/Users/phuthanh/HINHANH/26.10 Stu Win/Nền/12.jpg` chính là nền đầm sen (sàn nước + bình sen); cả 3 cặp đã chạy trên nền này.
