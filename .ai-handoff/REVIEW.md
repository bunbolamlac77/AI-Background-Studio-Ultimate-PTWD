# REVIEW — S00-01

## Lượt 1 — 2026-11-22

**Kết luận: BLOCKED** (không phải FAIL; không tính strike).

**Bằng chứng (Claude tự kiểm):**
- `.ai-handoff/RESULT.md`: không tồn tại.
- `git status --short --untracked-files=all`: trống — không file sửa, không file mới.
- `git log`: chỉ có `b9a9eeb` (baseline).
- Không có `.venv/`, `pyproject.toml`, `.python-version`, `tools/`, `tests/`.

**Nhận định:** Coding Agent chưa chạy trong thư mục dự án này, hoặc chạy nhưng chưa ghi gì. Nguyên nhân có thể: `agy` mở ở thư mục khác (ví dụ thư mục mẫu "D100H Control Studio" trong hướng dẫn), sandbox chặn ghi, hoặc phiên chưa hoàn tất.

**Yêu cầu để mở khoá:**
1. Chạy `agy` với thư mục làm việc là `/Users/phuthanh/APP_CaNhan/AI Background Studio Ultimate`.
2. Giao `@.ai-handoff/TASK.md` (không đổi nội dung task).
3. Chờ `.ai-handoff/RESULT.md` xuất hiện rồi gõ `REVIEW` lại.

TASK.md giữ nguyên, trạng thái ĐÃ GIAO.

## Lượt 2 — 2026-11-22

**Kết luận: BLOCKED (hẹp)** — mọi phần Claude chạy lại được đều đạt; chỉ còn **chạy lại phần nạp model** chưa làm được vì Photoshop đang mở (INV-09: không chạy model worker song song Photoshop). Không tính strike. Đóng Photoshop → Claude chạy `tools/probe_env.py` đầy đủ → nếu khớp RESULT.md thì chuyển **PASS**.

### Claude tự kiểm
| Hạng mục | Lệnh / cách | Kết quả |
|---|---|---|
| Phạm vi file | `git status --untracked-files=all` | Chỉ file được phép + `tests/__init__.py`, `tests/unit/__init__.py` (chấp nhận, cần cho `unittest discover`). `PROGRESS.md` sửa là dòng log của Claude, không phải agent |
| Lint | `.venv/bin/ruff check tools tests` | `All checks passed!` |
| Unit | `.venv/bin/python -m unittest discover -s tests -v` | `Ran 5 tests … OK` |
| Import/MPS, ảnh, CMM | Gọi `check_imports_and_mps`, `check_image_io`, `check_cmm` vào thư mục tạm | Khớp RESULT: PNG16/TIFF16 max 65535, HEIC10 max 65472, 8 hướng HEIC PASS; lcms2 1.0/0.0035 và 1.0/0.0051 LSB; ColorSync 15/428.3 và 15/13.3 LSB |
| SHA-256 trọng số | `shasum -a 256` độc lập | 3/3 khớp RESULT |
| Gói thiếu BiRefNet | đọc import `birefnet.py` | Xác nhận `einops`, `kornia`, `timm`; vitmatte chỉ có `pytorch_model.bin` |
| `LLMLocalAI` không bị ghi | `find … -newer` mốc baseline | Không file nào mới hơn |
| Lời gọi cấm | grep `disk_usage/statvfs/df/du/diskutil/Image.open/network` | Không có |
| `liblcms2` | `/opt/homebrew/Cellar/little-cms2/2.17` ngày 2025-03-24 | Có sẵn từ trước, agent không cài |
| Nạp model (MPS, `phys_footprint`, offline) | — | **Chưa chạy lại** (Photoshop mở) |

### Nhận xét (không chặn PASS, ghi Open issue)
1. Worker model gọi `subprocess.run` không `timeout` — chấp nhận cho probe; production phải theo watchdog S01-04.
2. Phép thử "profile LUT" dùng profile tổng hợp có thẻ float `DToB1` do chính lcms2 tạo → chưa kiểm profile LUT 16-bit `A2B` thật của lab (O3). Kết luận CMM cho LUT thật vẫn CTN.
3. ColorSync FAIL có thể do cách gọi (layout/byte order) chứ chưa chứng minh kém. Chọn **liblcms2** vì đạt ngưỡng, không vì loại trừ ColorSync.
4. `liblcms2` lấy từ Homebrew → phụ thuộc ngoài `.venv`; đóng gói `.app` (S07-04) phải xử lý. Wheel Pillow có kèm `PIL/.dylibs/liblcms2.2.dylib` — phương án cần thử.
5. HEIC 8 hướng mới kiểm trên file tổng hợp do libheif ghi; ảnh HEIC iPhone thật: CTN.
6. `birefnet.py` import `VGG16_Weights`/`ResNet50_Weights` của torchvision → nguy cơ tải trọng số backbone khi khởi tạo; S00-05 phải kiểm dưới chốt socket.
7. `tools/probe_out/_hf_cache/` chứa bản sao mã model → thêm vào `.gitignore` (Claude đã thêm).

### Quyết định cần người dùng (từ RESULT mục 8) — đề xuất của Tech Lead
| # | Vấn đề | Đề xuất |
|---|---|---|
| 1 | O11: `timm`, `kornia`, `einops` cho BiRefNet | Duyệt, sau khi đọc LICENSE gốc từng gói; **không** cài `accelerate` (cấm), bỏ `prettytable` |
| 2 | ViTMatte chỉ có `.bin`, bị chặn với torch 2.5.1 | Duyệt task riêng thử torch ≥ 2.6 + torchvision tương ứng, chạy lại toàn bộ probe; không chuyển đổi trọng số |
| 3 | TIFF LZW cần `imagecodecs` | Dùng Deflate (`zlib`) + predictor, không thêm dependency; cần sửa `ARCHITECTURE.md` mục 1.1 trước (Claude làm khi được duyệt) |
| 4 | `tests/__init__.py`, `tests/unit/__init__.py` | Giữ |

## Lượt 3 — 2026-11-22

**Kết luận: PASS.**

Photoshop đã thoát (xác nhận `pgrep`), Claude chạy `.venv/bin/python tools/probe_env.py` đầy đủ: exit 0, 35.2 giây, đỉnh footprint tiến trình cha 316 MiB, 0 tiến trình probe sót.
| Mục | Kết quả Claude | So RESULT |
|---|---|---|
| Import + MPS, 5 mục ảnh, CMM lcms2 | PASS | Khớp |
| CMM ColorSync | FAIL 15/428.3, 15/13.3 LSB | Khớp |
| Offline (INV-10) | PASS (chốt socket, nạp offline) | Khớp |
| BiRefNet | FAIL — thiếu `einops`, `kornia`, `timm`; 242.1 MiB | Khớp |
| SAM 2.1 base+ | PASS lên `mps`; 1520.8 MiB | Khớp (1520.9) |
| ViTMatte | FAIL — `.bin` + torch < 2.6 (CVE-2025-32434); 263.0 MiB | Khớp |
| `LLMLocalAI` | `diff` danh sách mtime/size 78 file trước–sau: không đổi | Khớp |

Ba mục FAIL là **phát hiện đo thật, báo trung thực** — đúng điều kiện PASS của TASK.md cho PoC. Đi tiếp vào 3 quyết định ở lượt 2 và các nhận xét 1–7 (Open issue).
