# RESULT — S00-01

## 1. Task ID và trạng thái thực hiện
- **Task ID:** `S00-01` (milestone `S00a-1`)
- **Trạng thái thực hiện:** Đã hoàn tất dựng môi trường `.venv` Python `3.12.11`, ghim `pyproject.toml`/`uv.lock`, viết script probe + unit test, và chạy đầy đủ các lệnh kiểm chứng trong `TASK.md`. Chờ Tech Lead (`Claude`) review và quyết định PASS/FAIL.

## 2. Danh sách file đã tạo/sửa
- `.python-version` — ghim Python `3.12.11`
- `pyproject.toml` — ghim ma trận phiên bản thực cài, thêm `ruff==0.17.6` làm dev-dependency và `extend-exclude = ["tools/probe_out"]`
- `uv.lock` — khoá giải quyết phụ thuộc do `uv` sinh
- `.venv/` — môi trường ảo Python `3.12.11` tạo từ `/Users/phuthanh/.local/bin/python3.12`
- `tools/probe_fixtures.py` — sinh ảnh thử tổng hợp (PNG16, TIFF16 interleaved/planar, HEIC 10-bit, HEIC 8 hướng, profile ICC LUT `A2B0/A2B1/B2A0/B2A1/DToB0/DToB1`)
- `tools/probe_env.py` — kiểm chứng import/MPS, đọc ảnh bảo toàn bit (không dùng Pillow > 8-bit), CMM (`liblcms2` và `ColorSync`), model cục bộ tuần tự (INV-09, `phys_footprint`), và chế độ offline (INV-10)
- `tests/__init__.py`, `tests/unit/__init__.py` — file marker rỗng để `python -m unittest discover -s tests -v` phát hiện được thư mục con `tests/unit/`
- `tests/unit/test_probe_env.py` — 5 unit test cho đọc ảnh > 8-bit không qua Pillow, HEIC 10-bit & 8 hướng, chốt socket offline, static gate INV-11/gói cấm, và độ chính xác CMM `liblcms2`
- `tools/probe_out/` — gồm `probe.json`, `probe.log`, thư mục `fixtures/`, và `_hf_cache/`
- `.ai-handoff/RESULT.md` — báo cáo kết quả này

Xác nhận tuân thủ ranh giới file:
- Không sửa bất kỳ tài liệu chuẩn nào (`CLAUDE.md`, `PRD.md`, `ARCHITECTURE.md`, `DESIGN.md`, `RULES.md`, `TASKS.md`, `PROGRESS.md`, hai file `Đặc tả kỹ thuật — … .md`), `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`, `.ai-handoff/REVIEW.md`. (`PROGRESS.md` có sửa đổi chưa stage từ trước phiên làm việc này.)
- Không ghi gì vào `/Users/phuthanh/LLMLocalAI` (kiểm tra `stat` trước và sau khi chạy probe cho thấy danh sách file, kích thước và `mtime` trùng khớp hoàn toàn).
- Không chạy `git commit` / `git push`; không dùng `df`, `du`, `diskutil`, `shutil.disk_usage`, `os.statvfs`; không tải model.

## 3. Tóm tắt thay đổi
1. Dựng `.venv` Python `3.12.11` qua `uv` và ghim chính xác toàn bộ 12 gói trong ma trận khởi điểm cùng dev-dependency `ruff==0.17.6` trong `pyproject.toml` + `uv.lock`.
2. Xây `tools/probe_fixtures.py` để tạo bộ ảnh thử tổng hợp không dùng ảnh người thật: PNG RGB 16-bit (kèm chunk `iCCP`/`cICP`), TIFF RGB 16-bit (`interleaved` và `planar`, nén `zlib`, kèm tag `34675` ICC và tag `274` Orientation), HEIC 10-bit (`RGB;10`, kèm `nclx_profile`), bộ HEIC 8 hướng (EXIF `1..8` kích hoạt hộp `irot`/`imir` của `libheif`), và profile ICC v4.3 3D LUT (`A2B0/A2B1`, `B2A0/B2A1`, `DToB0/DToB1`).
3. Xây `tools/probe_env.py` chạy tách bạch 5 hạng mục kiểm chứng:
   - Import ma trận + kiểm tra vắng mặt gói cấm + smoke test trên PyTorch MPS.
   - Đọc ảnh tổng hợp qua `cv2.IMREAD_UNCHANGED`, `tifffile`, và `pillow_heif.open_heif(..., convert_hdr_to_8bit=False)` (bỏ qua EXIF Orientation để không xoay hai lần), tuyệt đối không dùng `PIL.Image.open`.
   - Đối chiếu CMM 16-bit và float32 (`liblcms2` qua `ctypes` với `TYPE_RGB_16`/`TYPE_RGB_FLT` so với `ColorSync.framework` qua `ctypes`) trên profile ma trận (`Display P3 -> ROMM RGB`) và profile LUT (`synthetic_lut -> ROMM RGB`), so với tham chiếu giải tích `float64`.
   - Kiểm định dạng, SHA-256 trọng số + file `.py` (chỉ đọc `/Users/phuthanh/LLMLocalAI`), và nạp tuần tự từng model trong tiến trình con riêng biệt (INV-09) dưới chế độ offline (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HF_DATASETS_OFFLINE=1`, `HF_HOME` trỏ vào `tools/probe_out/_hf_cache`, `local_files_only=True`, chốt chặn `socket.socket.connect`), đo `phys_footprint` đỉnh bằng `proc_pid_rusage(RUSAGE_INFO_V4)`.
4. Viết `tests/unit/test_probe_env.py` kiểm chứng các yêu cầu bắt buộc và chạy sạch qua `ruff` + `unittest`.

## 4. Lệnh đã chạy và kết quả

### Lệnh đã chạy (nguyên văn)
1. `uv sync --python /Users/phuthanh/.local/bin/python3.12`
   - Output tóm tắt: `Resolved 57 packages in 12.16s ... Installed 42 packages in 450ms` (exit `0`).
2. `uv lock --offline`
   - Output tóm tắt: `Resolved 57 packages in 619ms`.
3. `.venv/bin/ruff check tools tests`
   - Output: `All checks passed!` (exit `0`).
4. `.venv/bin/python -m unittest discover -s tests -v`
   - Output: `Ran 5 tests in 0.195s` → `OK` (exit `0`).
5. `.venv/bin/python tools/probe_env.py`
   - Ghi chú sandbox: khi chạy trong sandbox bị cô lập ngoài workspace, đọc `/Users/phuthanh/LLMLocalAI` bị chặn và in lỗi một dòng `LỖI probe: PermissionError: [Errno 1] Operation not permitted: '/Users/phuthanh/LLMLocalAI/matting/BiRefNet_HR-matting'`; khi chạy ngoài sandbox đọc trực tiếp `/Users/phuthanh/LLMLocalAI` hoàn tất exit `0`, ghi `tools/probe_out/probe.json` và `tools/probe_out/probe.log`.

### Bảng kết quả probe từng mục (`tools/probe_out/probe.json`)
| Mục kiểm chứng | Kết quả | Số đo & Chi tiết |
|---|---|---|
| Import + MPS | **PASS** | Python `3.12.11`; 12/12 gói import OK; gói cấm = 0; `torch.backends.mps.is_available() == True`, `smoke_value == 40.0` |
| Ảnh PNG16 tổng hợp | **PASS** | `dtype=uint16`, `max_value=65535` (> 255), `exact_roundtrip=True`, `has_iccp=True`, `cICP=[1, 13, 0, 1]` |
| Ảnh TIFF16 interleaved | **PASS** | `dtype=uint16`, `shape=[64, 64, 3]`, `max_value=65535`, `exact_roundtrip=True`, `planarconfig=1`, `icc_size=536`, `orientation_tag=1` |
| Ảnh TIFF16 planar | **PASS** | `dtype=uint16`, `shape=[64, 64, 3]`, `max_value=65535`, `exact_roundtrip=True`, `planarconfig=2`, `icc_size=536`, `orientation_tag=1` |
| Ảnh HEIC 10-bit | **PASS** | `dtype=uint16`, `bit_depth=10`, `max_value=65472` (> 255), `nclx_present=True` (`color_primaries=1`, `transfer_characteristics=13`, `matrix_coefficients=6`, `full_range_flag=1`) |
| Ảnh HEIC 8 hướng | **PASS** | `8/8` hướng khớp trực tiếp từ `libheif` khi bỏ qua EXIF Orientation (`max_abs_diff=1`, `mean_abs_diff=0.083`); `irot`/`imir` hiện diện ở các hướng xoay/lật |
| CMM `liblcms2` (`ctypes`) | **PASS** | `/opt/homebrew/lib/liblcms2.dylib` (2.17): ma trận `u16/flt = 1.0 / 0.0035 LSB`; LUT (`DToB1/A2B1`) `u16/flt = 1.0 / 0.0051 LSB` (đều ≤ 1 LSB) |
| CMM `ColorSync` (`ctypes`) | **FAIL** | Ma trận `u16/flt = 15.0 / 428.3223 LSB`; LUT `u16/flt = 15.0 / 13.2707 LSB` (vượt ngưỡng ≤ 1 LSB) |
| Offline (INV-10) | **PASS** | `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HF_DATASETS_OFFLINE=1`, `socket_blocker_verified=True`, `loaded_model_offline_ok=True` |
| Model `BiRefNet_HR-matting` | **FAIL** | `safetensors` (`HF + trust_remote_code`), đỉnh `phys_footprint = 252,626,000 B` (~240.9 MiB) — thiếu gói runtime ngoài ma trận: `einops`, `kornia`, `timm` |
| Model `sam2.1-hiera-base-plus` | **PASS** | `safetensors` (`HF (có kèm yaml gốc)`), nạp offline lên `mps` thành công (`2.335 s`), đỉnh `phys_footprint = 1,594,754,512 B` (~1520.9 MiB), `mps_driver_allocated = 1,300,643,840 B` (~1240.4 MiB) |
| Model `vitmatte-base-composition-1k` | **FAIL** | `.bin` (`HF chuẩn`), đỉnh `phys_footprint = 275,907,760 B` (~263.1 MiB) — `transformers==4.56.2` từ chối `torch.load` trên `.bin` với `torch==2.5.1 < 2.6` (CVE-2025-32434) |
| Model `big-lama` | — | Bỏ qua theo yêu cầu `TASK.md` |

## 5. Kết quả unittest
- **Tổng:** 5 tests
- **PASS:** 5 (`test_cmm_liblcms2_matrix_and_lut_precision`, `test_heic_10bit_and_8_orientations_without_pillow_open`, `test_png16_and_tiff16_preserve_values_above_255`, `test_socket_blocker_blocks_real_connections`, `test_static_gate_no_forbidden_calls_or_banned_imports`)
- **FAIL:** 0
- **SKIP:** 0

## 6. Ma trận phiên bản thực cài, gói lỗi/lệch và gói thiếu (O11)

### Ma trận thực cài (`.venv` Python `3.12.11`)
| Gói | Yêu cầu khởi điểm | Bản thực cài & ghim | Ghi chú |
|---|---|---|---|
| `torch` | `==2.5.1` | `2.5.1` | Khớp |
| `torchvision` | `==0.20.1` | `0.20.1` | Khớp |
| `transformers` | `==4.56.2` | `4.56.2` | Khớp |
| `numpy` | `==1.26.4` | `1.26.4` | Khớp |
| `opencv-python-headless` | `==4.11.0.86` | `4.11.0.86` | Khớp |
| `scipy` | `scipy` | `1.17.1` | Đã ghim `==1.17.1` |
| `scikit-image` | `scikit-image` | `0.26.0` | Đã ghim `==0.26.0` |
| `tifffile` | `tifffile` | `2026.3.3` | Đã ghim `==2026.3.3` |
| `Pillow` | `Pillow` | `13.0.0` | Đã ghim `==13.0.0` |
| `pillow-heif` | `pillow-heif` | `1.8.1` | Đã ghim `==1.8.1` (`libheif 1.23.6`, `x265 4.3`, `libde265 1.1.3`) |
| `PySide6` | `>=6.8` | `6.12.0` | Đã ghim `==6.12.0` |
| `psutil` | `>=6.0` | `7.2.2` | Đã ghim `==7.2.2` |
| `ruff` *(dev)* | Thêm theo `TASK.md` | `0.17.6` | Thêm làm dev-dependency trong `[dependency-groups]` để chạy `.venv/bin/ruff check tools tests`, đã ghim `==0.17.6` |

- **Gói lỗi/lệch:** Không có (tất cả 12 gói trong ma trận khởi điểm cài đúng trên Python `3.12.11`; không cài bất kỳ gói cấm nào).
- **Gói thiếu (O11 — chưa cài):**
  1. Cho `BiRefNet_HR-matting` (runtime bắt buộc trong `birefnet.py`): `timm`, `kornia`, `einops`. (File `requirements.txt` trong thư mục model còn liệt kê `prettytable` và `accelerate` — lưu ý `accelerate` thuộc danh sách **cấm**).
  2. Cho `sam2.1-hiera-base-plus`: **không thiếu gói** để nạp `Sam2VideoModel` trực tiếp bằng `transformers==4.56.2` (không cần `sam2`, `hydra-core`, `iopath`).
  3. Cho `tifffile` nén LZW (`ARCHITECTURE.md` mục 1.1): phát hiện `tifffile.imwrite(..., compression="lzw")` yêu cầu gói **`imagecodecs`** (vắng mặt trong ma trận khởi điểm); nén `"zlib"` chạy bình thường bằng stdlib `zlib`.

## 7. Đề xuất CMM, định dạng và SHA-256 từng model

### Đề xuất CMM
- **Chọn `liblcms2` qua `ctypes`** (`/opt/homebrew/lib/liblcms2.dylib`, little-cms2 2.17 đã có sẵn trên máy) với `TYPE_RGB_16` và `TYPE_RGB_FLT`.
- **Lý do dựa trên số đo:** `liblcms2` đạt sai số ≤ 1 LSB 16-bit trên cả profile ma trận (`1.0 LSB` ở 16-bit, `0.0035 LSB` ở float32) và profile LUT `DToB1`/`A2B1` (`1.0 LSB` ở 16-bit, `0.0051 LSB` ở float32). Trong khi đó `ColorSync` qua `ctypes` sai lệch `15.0 LSB` (16-bit) và `428.3223 LSB` (float32) trên phép thử ma trận `Display P3 -> ROMM RGB`, cũng như `15.0 / 13.2707 LSB` trên profile LUT. `PIL.ImageCms` chỉ hỗ trợ 8-bit nên không dùng cho pipeline 16-bit/float.
- **Lưu ý triển khai sau:** với các profile LUT 16-bit chỉ có `A2B0/A2B1` (không có `DToB0/DToB1`), bản thân bảng 16-bit `XYZ PCS` trong chuẩn ICC có độ phân giải bước `2/65535` (tương đương ~2 LSB tuyến tính, hoặc ~7 LSB ở vùng tối có hệ số dốc lớn như `ROMM RGB`), nên cần ưu tiên truyền buffer `TYPE_RGB_FLT` trong suốt pipeline tính toán tuyến tính.

### Định dạng & SHA-256 từng model (`/Users/phuthanh/LLMLocalAI/matting`)
| Model | Định dạng | File trọng số & mã `.py` | Kích thước (bytes) | SHA-256 |
|---|---|---|---|---|
| `BiRefNet_HR-matting` | `safetensors` (`HF + trust_remote_code`) | `model.safetensors` | `444,473,596` | `a5a4de698739ea5e0e8bbab28e1b293dde95092b87a442d566cbc585c53cef55` |
| — | — | `BiRefNet_config.py` | `298` | `e7b8c2a74f6cea6a59553d517f71d47f2c1d90e670a13416af17c25fe2f3dc52` |
| — | — | `birefnet.py` | `92,134` | `2a45b4e0ece72d7c4212bca1a988e7d7e52bfe9f98ec59c58b8809c8a8b7a831` |
| — | — | `handler.py` | `4,765` | `b0578adfb01ab1db250a30f4450ca8b9ac4f0a544105f4c13188bd82bd121059` |
| `sam2.1-hiera-base-plus` | `safetensors` (`HF`, có kèm `sam2.1_hiera_b+.yaml`) | `model.safetensors` | `323,476,296` | `2012733a0de5d03efd1bba550a2847c4551be9ef2e0d497c83074df66189f780` |
| `vitmatte-base-composition-1k` | `.bin` (`HF chuẩn`, không có `.safetensors`) | `pytorch_model.bin` | `386,836,309` | `b2521bcc4b719fb24611c39605b6642162fd7502e69b3cc846506ca921757b41` |

## 8. Vấn đề cần Claude / người dùng phê duyệt
1. **O11 — Cài gói runtime cho `BiRefNet_HR-matting`:** Xin duyệt cài `timm`, `kornia`, `einops` (cần cho `S00-05` và P4 dự phòng; không cài `accelerate`; `prettytable` chỉ cần nếu giữ mã không rút gọn).
2. **Nâng `torch >= 2.6` (hoặc cấp bản trọng số `.safetensors` cho `vitmatte-base-composition-1k`):** Với `torch==2.5.1` + `transformers==4.56.2`, `vitmatte-base-composition-1k` (`pytorch_model.bin`) bị chặn nạp bởi kiểm tra bảo mật CVE-2025-32434. Đề xuất duyệt nâng `torch >= 2.6` (cùng `torchvision` tương thích) vì dự án **không** tự chuyển đổi trọng số.
3. **O11 — Nén TIFF16 (`imagecodecs` vs `zlib`):** `ARCHITECTURE.md` mục 1.1 ghi nén `LZW + predictor 2` bằng `tifffile`, nhưng `tifffile` đòi hỏi thêm gói `imagecodecs`. Xin duyệt chọn một trong hai: (a) thêm `imagecodecs` (O11) hoặc (b) dùng nén `zlib`/Deflate không cần thêm dependency.
4. **File package marker trong `tests/`:** Đã tạo thêm `tests/__init__.py` và `tests/unit/__init__.py` (rỗng) vì `python -m unittest discover -s tests -v` không quét vào `tests/unit/` nếu thiếu `__init__.py`; xin xác nhận giữ hai file này.
