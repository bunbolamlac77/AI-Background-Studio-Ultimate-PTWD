# PROGRESS — Nhật ký tiến độ

Chỉ ghi sự kiện đã thực sự xảy ra. Task chưa làm = `NOT STARTED`/`TODO`. Không có kết quả PASS nào ở đây ngoài những mục có bằng chứng.
Cập nhật lần cuối: 2026-11-22.

## 1. Current milestone
**S00b — Tài liệu (Documentation Gate).** Đã tạo 7 tài liệu chuẩn, rà soát kỹ thuật và sửa theo rà soát; người dùng **duyệt Documentation Gate và E1–E6** ngày 2026-11-22. S00a (PoC) chưa bắt đầu; chờ người dùng cho phép task đầu tiên.

## 2. Current task
`DOC-01` — DONE, Documentation Gate đã duyệt (2026-11-22). Không có task code nào đang chạy.

## 3. Last verified checkpoint
2026-11-22 — kiểm tra tài liệu (mục 5): đủ 7 file, bảng Markdown hợp lệ, CLAUDE.md dưới 200 dòng, đối chiếu chéo PRD/TASKS/ARCHITECTURE bằng script. **Chưa** kiểm bất kỳ thuật toán/công nghệ nào (chưa có code).

## 4. Files changed
Tạo mới trong thư mục gốc dự án (trước đó chưa có file nào trong 7 file này):
`CLAUDE.md` · `PRD.md` · `ARCHITECTURE.md` · `DESIGN.md` · `RULES.md` · `TASKS.md` · `PROGRESS.md`
Trong cùng phiên, `CLAUDE.md`, `PRD.md`, `ARCHITECTURE.md`, `DESIGN.md` được ghi bản nháp trước rồi viết lại theo yêu cầu đầy đủ. Hai file đặc tả `Đặc tả kỹ thuật — … .md` không bị sửa (thời gian sửa cũ hơn phiên này). Không có file mã nguồn, không cài package, không tải model, không git.
Lần sửa thứ hai (rà soát kỹ thuật, 2026-11-22): sửa 6 file `CLAUDE.md`, `PRD.md`, `ARCHITECTURE.md`, `RULES.md`, `TASKS.md`, `DESIGN.md` và file này. Hai file đặc tả v2/1-nút **không** bị sửa; đính chính v2 nằm ở `ARCHITECTURE.md` mục 14.

## 5. Tests executed và kết quả
| Kiểm tra | Cách làm | Kết quả |
|---|---|---|
| Đủ 7 file | `os.path.exists` | PASS (sau khi tạo `PROGRESS.md`) |
| Cú pháp bảng Markdown | Script đếm cột mọi bảng; sửa 2 lỗi (tiêu đề "Mục mục tiêu", ký tự `\|` trong ô) | PASS sau sửa |
| Hàng rào code cân bằng | Đếm ``` | PASS |
| CLAUDE.md < 200 dòng | `wc -l` | PASS (97 dòng) |
| Task: 68 task, không trùng ID, không ô trống, mọi tham chiếu task tồn tại | Script | PASS |
| Mọi FR có trong bảng truy vết; mọi AC được task tham chiếu | Script | PASS |
| Không có placeholder (TBD/XXX/…) | Script | PASS |
| Không có file mã nguồn (`*.py`, `*.swift`, `*.jsx`, `*.toml`) | `find` | PASS (không có) |
| Sửa số node DAG 17 → 18 (P1–P6, S1–S5, J1–J7) | Đếm theo bảng v2 | Đã sửa |

Chưa chạy: mọi test mã (không có mã). Rà nhất quán nội dung (không chỉ cú pháp) do người viết tự đối chiếu, chưa có người thứ hai.

## 6. Môi trường đã xác minh (2026-11-22)
macOS 26.7.1 · RAM 17 179 869 184 byte · Photoshop 28.0.0 ("Adobe Photoshop 2027") · Swift 6.3.3 · `uv` 0.10.8 · `python3` = 3.14.7, `~/.local/bin/python3.12` có sẵn · công cụ: `graphify`, `rtk` (`/opt/homebrew/bin/rtk`), `agent-desktop` 1.3.1 · model cục bộ: BiRefNet_HR-matting (MIT), sam2.1-hiera-base-plus (Apache-2.0), vitmatte-base-composition-1k (Apache-2.0), big-lama (không dùng) · Quyền chạy không xác minh: Accessibility/Screen Recording cho Agent Desktop, Automation cho Photoshop.

## 7. Quyết định đã duyệt (2026-11-22, "Duyệt, theo đề xuất")
D1 v2 là nguồn chuẩn · D2 phạm vi MVP, Trước/Sau tự động → P1 · D3 BiRefNet dự phòng · D4 giả định thương mại (chờ O1) · D5 cho phép tải DA-V2 Metric Small/Base, Depth Pro có điều kiện, đọc LICENSE gốc trước · D6 Ưu tiên tỷ lệ · D7 1 người · D8 tách S00a-1/2, thêm MemoryGovernor · D9 ICC · D12 test mù n ≥ 90. Ngày 2026-11-22 ("Duyệt E1–E6"): E1 đính chính v2 (`ARCHITECTURE.md` mục 14) · E2 ngăn xếp đọc ảnh/ICC · E3 compute worker · E4 INV-17 · E5 ⛔ ảnh có alpha / > 1 người · E6 FR-18 + hộp thoại Lưu. Chi tiết: `PRD.md` mục 11.

## 8. Open issues
| ID | Vấn đề | Trạng thái |
|---|---|---|
| O1 | Xác nhận mục đích thương mại | Mở |
| O2 | Bộ golden (12 + 8 + 10 ảnh) | Mở — **chặn S00a** |
| O3 | File `.icc` của lab | Mở |
| O4 | RAW | Mở (mặc định P1) |
| O5 | Đo hướng sáng tự động: MVP hay P1 | Mở — quyết sau S00-15 |
| O6 | CLAUDE.md V2.1 gốc không có trong thư mục dự án | Mở — file hiện tại dựng từ quy tắc đã duyệt |
| I-01 | Ngân sách RAM v2 (3.5 + 1.5 + 6 + 6 = 17 GB) vượt 16 GB | Đã xử lý bằng MemoryGovernor trong thiết kế; **chưa đo thật** (S00-13) |
| I-02 | v2 đo hướng sáng từ bóng có sẵn cần S4 tự động, trong khi MVP dùng S4 theo điểm click | Tài liệu ghi hướng sáng = tham số thủ công; chờ O5 |
| I-03 | Giấy phép DA-V2 Metric và Depth Pro chưa đọc từ nguồn gốc (tìm kiếm web không cho kết luận rõ) | Mở — S00-10 |
| I-04 | Mọi mục CTN (Refine Hair qua script, quyền Automation, depth metric thực tế, ngưỡng đạo cụ/hình học, ΔE PSD, Pose 3D Vision, ma trận phiên bản torch/numpy trên macOS 26) chưa kiểm chứng | Mở — S00a |
| I-05 | Token màu `surface-1/2`, `divider`, `border`, `text`, `ok/warn/error` và thang chữ là đề xuất; `border` đổi `#4A5058` → `#6E757F` để đạt 3:1 cho đường bao control (đã tính lại) | Chốt ở S02-08 |
| I-06 | Rà soát kỹ thuật 2026-11-22: Pillow không giữ RGB 16-bit; `pillow_heif` mặc định hạ 8-bit; HEIC có nguy cơ xoay hai lần, màu nclx; `PIL.ImageCms` không đủ cho 16-bit/float | Đã đưa vào `ARCHITECTURE.md` 1.1 + S00-01; **chưa kiểm thật** |
| I-07 | transformers ≥ 4.50 từ chối `.bin` khi torch < 2.6; gói runtime SAM 2.1/BiRefNet chưa có trong ma trận | S00-01; chờ O11 |
| I-08 | Photoshop: AppleEvent mặc định 120 giây; ExtendScript không có `JSON`; Select Subject có chế độ Cloud; 16-bit = 15 bit + 1; `status.json` cần nonce | **Đã kiểm thật ở S00-02** (2026-11-23): `with timeout` qua 142.9 s; ép Device + khôi phục; TIFF16 do Photoshop ghi dùng thang 0..65535; nonce hoạt động; hộp thoại modal → preflight báo bận sau 15 s |
| I-09 | Tiến trình UI không chịu được node độ phân giải đầy đủ; torch có thể lọt vào app qua phân lớp | Đã thêm compute worker + quy tắc import trễ (`ARCHITECTURE.md` mục 2) |
| I-10 | Đính chính thuật toán v2 (hình học G-1…G-9, nhánh người P-1…P-5, ghép C-1…C-4, PSD D-1…D-3) | `ARCHITECTURE.md` mục 14; đã duyệt (E1), từng điểm CTN vẫn chờ số đo S00a |
| I-11 | Nguy cơ dọn job xoá file đã xuất; sửa mask không đọc lại được PSD | Đã sửa thiết kế: INV-17, thư mục xuất riêng, nút "Xong sửa mask" |
| I-12 | AC-01/05/06/07/09 không đo được hoặc thống kê sai với cỡ mẫu hiện có | Đã định nghĩa lại AC; 54/90 đúng → p một phía ≈ 0.036 (tính lại); tiêu chí chặt hơn chờ O8 |
| O9 | `git init` | **Đóng** 2026-11-22: repo `main`, commit baseline tài liệu |
| I-13 | BiRefNet_HR trên M1 Pro 16 GB: 2048² không chạy được trong trần 6 GB (fp32 21.7 GB, fp16 OOM); 1024² chạy 11 s/ảnh nhưng đỉnh `phys_footprint` 8.0 GB > 6 GB | Mở — chốt ngân sách node P4-BiRefNet ở S00-13 |
| I-14 | Đạo cụ không nhất quán ở **cả** Photoshop Select Subject và BiRefNet (09579: PS lấy kệ gỗ, BiRefNet lấy bó hoa) → P5 + Giữ/Bỏ là bắt buộc, không dựa vào mask gốc | Mở — S00-08, S03-03 |
| I-15 | `torchvision::deform_conv2d` không có trên MPS → chạy CPU, chiếm phần lớn thời gian BiRefNet | Mở — ghi nhận |
| I-16 | Lần chạy S00-05 đầu (fp32 2048², chưa đặt trần MPS) đã vượt trần worker và RAM máy (21.7 GB, swap). Đã sửa script (`--mps-cap-gb` mặc định 6). Quy tắc: mọi script nạp model phải đặt trần MPS trước khi suy luận | Đã sửa |
| I-17 | **Refine Hair không gọi được qua script** trên Photoshop 28.0.0 (S00-03): `autoTrimap` (nút Refine Hair) tồn tại nhưng "hiện không khả dụng" (-25920) ngoài giao diện Select and Mask; `smartBrushWorkspace` và `refineSelectionEdge` chạy không giao diện nhưng **không tác động** (mask giống hệt Select Subject, MAE 0.0). Lệch với FR-03 / v2 mục P4 bước 2 | Mở — chờ S00-09 (Opus) quyết dự phòng: mask Select Subject Device + P6 giải α/F lo viền tóc; action người dùng ghi tay có Refine Hair vẫn **CTN** (chưa kiểm, cần thao tác tay) |
| I-18 | Photoshop 28.0.0 **crash (SIGSEGV)** khi gọi `smartBrushWorkspace` với `smartBrushRadius` > 0 + `smartBrushUseSmartRadius` = true, hoặc `refineSelectionEdge` với `refineEdgeAutoRadius` = true (tái hiện 4/4). Crash làm script không kịp khôi phục chế độ Select Subject — đo lại sau khởi động: vẫn Cloud (pref không lưu khi crash) | Mở — quy tắc: không gọi Smart/Auto Radius qua script; S03-01 cần phát hiện Photoshop chết (osascript -609) và báo ⛔ một dòng |
| O7, O8, O10, O11 | Nguồn alpha chuẩn; tiêu chí test mù; nén mềm vùng sáng; dependency mới | Mở — xem `PRD.md` mục 12 |

Không có issue nào là lỗi code.

## 9. Debug attempts
| Ngày | Task | Lần | Nội dung |
|---|---|---|---|
| 2026-11-23 | S00-03 | Strike 1 | Lần chạy đầu: Photoshop crash, không có `status.json`. Nguyên nhân chưa rõ → JSX ghi status trước/sau từng lệnh (`current`). Chạy lại: crash đúng ở biến thể `sbw_r10_smart_color` |
| 2026-11-23 | S00-03 | Strike 2 | Giả thuyết khác: do thông số cụ thể, không phải do bản thân lệnh. Tách từng thông số, mỗi lần gọi riêng: r10 không Smart / Smart r0 / Object Aware r0 / Contrast / gọi 2 lần liền đều OK; r10+Smart và r10+Smart+Object Aware crash → nguyên nhân gốc: bán kính > 0 + Smart Radius. Sửa: bỏ Smart Radius khỏi biến thể; event thử từng cái một, crash thì ghi và dừng. Đã giải quyết |

## 10. Blockers
- S00-02…S00-06, S00-08, S00-11 bị chặn bởi **O2** (golden) — riêng S00-02 đã làm bằng 3 ảnh `26.10 Stu Win` (duyệt 2026-11-23). S00-07 bị chặn bởi **O7** (bộ alpha chuẩn). S00-01 chỉ cần phép cài package (và O11 nếu thiếu gói); S00-10 chỉ cần O1 — hai task này **không** cần golden.

## 11. Trạng thái task (từ `TASKS.md`)
Tổng 68: `DONE` 5 (DOC-01, S00-01, S00-05, S00-02, S00-03) · `BLOCKED(O2)` 1 (S00-00) · `NOT STARTED` 62. Không task nào khác được đánh dấu hoàn thành.

## 12. Next authorized task
**Chưa có.** S00-01, S00-01b, S00-05, S00-02, S00-03 DONE. Chờ người dùng: (1) commit S00-03; (2) cho phép task kế — S00-04, S00-06, S00-08 (dependency S00-02 DONE; cần golden O2 hoặc duyệt dùng ảnh `26.10 Stu Win`); (3) O1 cho S00-10; (4) O7 cho S00-07. I-17 (dự phòng Refine Hair) quyết ở S00-09.

## 13. Nhật ký sự kiện
| Ngày | Sự kiện |
|---|---|
| 2026-11-22 | Đọc 2 đặc tả; xác minh môi trường; tìm kiếm giấy phép/ExtendScript (kết luận chưa đủ, ghi ở I-03, I-04); trình kế hoạch; người dùng duyệt |
| 2026-11-22 | Tạo và kiểm tra 7 tài liệu (DOC-01); dừng tại Documentation Gate |
| 2026-11-22 | Rà soát kỹ thuật toàn bộ tài liệu + v2 (Opus); sửa `CLAUDE.md`, `PRD.md`, `ARCHITECTURE.md` (mục 1.1, 2, 5, 6, 8, 10, 11, 13, thêm 14–15), `RULES.md` (INV-17, mục 2, 3, 4, 10), `TASKS.md` (acceptance/dependency, giữ 68 task), `DESIGN.md`; ghi I-06…I-12, O7…O11. Chưa có kiểm chứng thực nghiệm nào; mọi điểm "chưa kiểm thật" chờ S00a |
| 2026-11-22 | Người dùng duyệt Documentation Gate và E1–E6 ("Duyệt E1–E6"); cập nhật `PRD.md` mục 11, `TASKS.md` DOC-01, file này. Chưa có task S00a nào được cho phép |
| 2026-11-22 | Đổi quy trình: Claude Code = Tech Lead/QA (không sửa source), Antigravity CLI `agy` = Coding Agent do người dùng kích hoạt, bàn giao qua `.ai-handoff/`. Sửa `CLAUDE.md` mục 1, 8, 9, thêm mục 14; tạo `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md` (S00-01, **CHỜ DUYỆT**: cần O9 `git init` + phép cài package). Chưa giao task nào |
| 2026-11-22 | Người dùng "Duyệt cả hai": `git init -b main`, thêm `.gitignore` (loại `.venv/`, `graphify-out/`, `.env`, `tests/golden/`, `jobs/`), commit baseline; S00-01 chuyển ĐÃ GIAO cho Coding Agent |
| 2026-11-22 | REVIEW S00-01 lượt 1: **BLOCKED** — không có `RESULT.md`, git sạch, không file mới; Coding Agent chưa làm việc trong thư mục dự án. Không tính strike. Chi tiết `.ai-handoff/REVIEW.md` |
| 2026-11-22 | REVIEW S00-01 lượt 2: **BLOCKED (hẹp)** — ruff, 5/5 unittest, probe ảnh/CMM, SHA-256 3 model đều khớp RESULT; chưa chạy lại phần nạp model vì Photoshop đang mở (INV-09). 3 quyết định chờ người dùng: O11 gói BiRefNet, torch ≥ 2.6 cho ViTMatte, Deflate thay LZW. Thư mục `~/Downloads/AIBack`: 5 `.ARW` + 2 `.jpg` — chưa đủ danh mục O2, RAW ngoài MVP (O4) |
| 2026-11-22 | Người dùng chỉ định thư mục ảnh test `/Users/phuthanh/HINHANH/26.10 Stu Win` (thay `~/Downloads/AIBack`, nhầm dự án). Kiểm kê bằng metadata (không mở ảnh): 41 JPEG người 4672×7008, 8-bit, sRGB, Sony ILCE-7M4, có EXIF tiêu cự 32–70 mm (27 ảnh 65 mm); thư mục `Nền/` 1 JPEG 1365×2048, sRGB, **không EXIF**. So O2: đủ số ảnh người (≥ 12) nhưng thiếu chiều cao thật, `manifest.json`, phân loại toàn thân/bán thân; cảnh chỉ 1/8 trống + 0/10 có người; chưa có bộ 15 ảnh thật cho test mù. S00-00 vẫn BLOCKED(O2). Chưa sao chép vào `tests/golden/`; Coding Agent chưa được phép đọc |
| 2026-11-22 | REVIEW S00-01 lượt 3: **PASS**. Claude chạy `tools/probe_env.py` đầy đủ sau khi Photoshop thoát: exit 0, 35.2 s; SAM 2.1 nạp `mps` offline 1520.8 MiB; BiRefNet FAIL thiếu `einops/kornia/timm`; ViTMatte FAIL `.bin` + torch 2.5.1; lcms2 ≤ 1 LSB, ColorSync 15 LSB; `LLMLocalAI` không đổi (diff 78 file); 0 tiến trình sót. `TASKS.md` S00-01 → DONE |
| 2026-11-22 | Người dùng chuyển môi trường: **Claude code và kiểm trực tiếp, không qua Antigravity**. Sửa `CLAUDE.md` mục 1, 8, 9, 14; `.ai-handoff/` chỉ còn làm lịch sử. Next authorized task vẫn chưa có |
| 2026-11-22 | Người dùng "Duyệt cả 3": (1) cài `timm`, `kornia`, `einops` cho BiRefNet — LICENSE gốc đã đọc trên GitHub: timm Apache-2.0 (huggingface/pytorch-image-models), kornia Apache-2.0 (+ `kornia-rs` Apache-2.0), einops MIT; không cài `accelerate`, `prettytable`; (2) nâng `torch` 2.6.0 + `torchvision` 0.21.0; (3) TIFF Deflate thay LZW. Đã sửa `ARCHITECTURE.md` mục 1 + 1.1, `PRD.md` O11 trước khi cài. Làm như bổ sung S00-01 (S00-01b) |
| 2026-11-22 | **S00-01b DONE** (Claude code + kiểm). `uv sync`: torch 2.5.1→2.6.0, torchvision 0.20.1→0.21.0, +timm 1.0.31, kornia 0.9.2, kornia-rs 0.2.0, einops 0.8.2. Sửa `tools/probe_env.py` (ma trận kỳ vọng 15 gói), `tools/probe_fixtures.py` (TIFF Deflate + `predictor=True`), `tests/unit/test_probe_env.py` (kiểm thẻ nén ADOBE_DEFLATE + predictor HORIZONTAL). `ruff check tools tests`: All checks passed!; `unittest`: Ran 5 tests OK. `tools/probe_env.py`: exit 0, 40.7 s, Photoshop không chạy. Model nạp offline lên `mps` dưới chốt socket: **BiRefNet PASS** đỉnh phys_footprint 2667.2 MiB (MPS 1608 MiB), **SAM 2.1 PASS** 1539.1 MiB, **ViTMatte PASS** 698.3 MiB (`.bin` nạp được với torch 2.6.0). BiRefNet khởi tạo không tải backbone (chốt socket không chặn gì) — đóng nhận xét 6 ở mức nạp. Ảnh/CMM không đổi (lcms2 ≤ 1 LSB). `LLMLocalAI` không đổi (diff 78 file); 0 tiến trình sót. `prettytable` (requirements upstream) không cần để nạp, không cài |
| 2026-11-23 | **S00-05 (đang làm, QG-P chưa đạt)**. Người dùng cho phép dùng ảnh `26.10 Stu Win`; chọn `PWD09579` (toàn thân ngồi, đạo cụ), `PWD09648` (3/4, voan, cầm hoa), `PWD09667` (bán thân, tóc xoăn, hoa tiền cảnh). Code: `tools/s00_05_birefnet_baseline.py`, `tests/unit/test_s00_05_birefnet.py` (ruff sạch, unittest 12/12 OK). Ảnh xuất trong `tools/s00_05_out*/` (gitignore). **Lần 1 fp32 2048², không trần MPS:** chạy được, SHA nguồn không đổi, `LLMLocalAI` không đổi; nhưng MPS cấp ~17 GB, đỉnh `phys_footprint` **21.7 GB** — **vi phạm trần worker 6 GB và vượt RAM 16 GB** (máy swap; suy luận 78/277/354 s). Lỗi của script (chưa đặt trần MPS) — đã sửa: `--mps-cap-gb` mặc định 6 qua `torch.mps.set_per_process_memory_fraction`. **Lần 2 fp16 2048², trần 6 GB:** `RuntimeError: MPS backend out of memory (MPS allocated: 6.08 GB … max allowed: 6.00 GB)`, 1734 s, đỉnh footprint 8.3 GB. `torchvision::deform_conv2d` không có trên MPS → chạy CPU, chiếm phần lớn thời gian. **Soi mắt (lần 1):** thân/váy/voan tách tốt; tóc ở 100% mềm, bậc thang, có viền sáng trên nền tối (mask 2048 phóng 3.4× lên 7008, chưa giải F); đạo cụ không nhất quán (09579 lấy hoa + quạt + miệng bình, bỏ kệ; 09648 bỏ bình/kệ, giữ hoa cầm tay). Chưa so Photoshop (thiếu mask). Kết luận tạm: BiRefNet_HR ở 2048² **không chạy được trong trần 6 GB** trên M1 Pro 16 GB |
| 2026-11-23 | S00-05 lần 3 (người dùng chọn "Thử 1024²"): thêm `--net-size`; ruff sạch, unittest 12/12 OK. Chạy fp32 1024², trần MPS 6 GB (fraction 0.5068 của 12 713 115 648 B): **chạy được**, nạp 6.1 s, suy luận 11.5 / 11.3 / 10.5 s mỗi ảnh, MPS 5404 MiB, đỉnh `phys_footprint` 6.7 / 7.6 / 8.0 GB (cả tiến trình **8.0 GB, vẫn vượt trần worker 6 GB ~2 GB** — phần CPU: `deform_conv2d` fallback + xử lý ảnh 32 MP), tổng 51 s; SHA nguồn không đổi; `LLMLocalAI` không đổi; 0 tiến trình sót. **Soi mắt:** bóng người/váy/voan gần như giống 2048²; tóc mờ hơn (mask phóng 6.8×), mất sợi tóc lẻ, viền sáng/ám màu phông quanh tóc trên nền tối và xanh; đạo cụ vẫn không nhất quán. **Kết luận tạm D3:** BiRefNet chỉ dùng được làm mask thô dự phòng; chất lượng viền tóc phụ thuộc bước tinh α/F (P6, có thể ViTMatte theo trimap — cần quyết kiến trúc, chưa đổi). Ngân sách 6 GB cho node P4-BiRefNet: CTN, chốt ở S00-13. Còn thiếu: so viền với mask Photoshop → S00-05 BLOCKED |
| 2026-11-23 | **S00-05 DONE.** Người dùng xuất mask Photoshop vào `26.10 Stu Win/tif/`: TIFF RGB + 1 kênh phụ, uint16 nhưng chỉ 256 mức (độ chính xác 8-bit; khác đường S00-02 16-bit). Script thêm `--compare-only` (không nạp model) và chọn kênh mask theo kênh phụ (`pick_mask_channel`); ruff sạch, unittest 15/15 OK. So với Photoshop — IoU / MAE / MAE dải viền ±15 px: **1024²** 09579 0.847 / 0.039 / 0.255; 09648 0.982 / 0.008 / 0.103; 09667 0.997 / 0.005 / 0.095. **2048²** 0.853 / 0.038 / 0.223; 0.984 / 0.007 / 0.072; 0.997 / 0.003 / 0.069. Chênh lớn ở 09579 do đạo cụ (chỉ PS 3.0%: kệ gỗ; chỉ BiRefNet 0.84%: bó hoa); vùng người gần trùng. Soi mắt vùng tóc 100%: PS viền gọn hơn; BiRefNet dải mềm rộng hơn, quầng sáng/ám phông rõ hơn, có vệt mờ trên tóc 09667; cả hai đều cần giải F (P6). Viền mềm/tiền cảnh: PS 0.036–0.050, BiRefNet 1024² 0.070–0.185. SHA-256 3 ảnh nguồn không đổi. **Kết luận D3:** giữ BiRefNet làm dự phòng **ở mức mask thô** (1024², bóng người khớp PS khi bỏ đạo cụ), bắt buộc qua P6 và có ⚠ "viền kém hơn Photoshop"; Photoshop vẫn là nguồn chính. Không đổi kiến trúc |
| 2026-11-23 | Người dùng cho phép **S00-02 với 3 ảnh `26.10 Stu Win`** (PWD09579, PWD09648, PWD09667) thay golden S00-00; ghi vào `TASKS.md`. Đổi thư viện JSON trong JSX: `lib/json2.js` → `lib/json_es3.jsx` tự viết vì `json2.js` gốc gọi `eval` (trái RULES 3.10); sửa `ARCHITECTURE.md` mục 5, `RULES.md` mục 3 trước khi code |
| 2026-11-23 | **S00-02 (gần xong, còn kiểm hộp thoại modal).** Code: `adapters/photoshop/{runner.applescript, get_mask.jsx, ping.jsx, lib/json_es3.jsx}`, `tools/s00_02_get_mask.py`, `tests/unit/test_s00_02_get_mask.py` (ruff sạch; unittest 22/22 OK, gồm parse JSON ES3 qua node và kiểm tĩnh JSX không eval/clipboard/activeDocument). **Phát hiện:** (1) `do javascript <alias>` lỗi 8800, dạng `file <HFS>` chạy được; (2) Select Subject của máy đang đặt **Cloud** (`imageProcessingModeCloud`) — script ép `imageProcessingModeDevice` qua ActionManager, kiểm lại, chạy, rồi **khôi phục Cloud** (3/3 lần đúng); (3) `app.open()` mở TIFF16 thành **8-bit** (dải xám ra uint8) — đổi sang mở bằng ActionManager ép định dạng TIFF → 16-bit, kèm ⛔ `bit_depth` nếu không phải 16-bit; (4) Select Subject trong document 16-bit vẫn cho mask chỉ **256 mức** (độ chính xác 8-bit) — ghi cho P6; (5) APFS coi tên NFC/NFD là cùng thư mục — cả hai dạng chuỗi đường dẫn đều chạy. **Kết quả chạy thật** (Photoshop 28.0.0, không model worker): preflight 0.69 s; dải xám 16-bit mở/lưu qua Photoshop: TIFF ra thang **0..65535**, sai lệch tối đa 1 LSB (≤ 1/32768) → đóng CTN thang giá trị; 3/3 ảnh OK không hộp thoại, đường dẫn có dấu tiếng Việt + dấu cách + dấu nháy, NFC/NFD xen kẽ; mask TIFF16 xám 4672×7008 khớp kích thước; 09579 có chờ thêm 130 s → **142.9 s, không lỗi -1712**; 09648 12.8 s, 09667 11.5 s; 0 document còn mở sau chạy; SHA-256 nguồn không đổi; status sai nonce bị bỏ (unit + kiểm trong run). So mask Device với mask người dùng xuất tay (IoU/MAE/MAE dải viền): 0.938/0.016/0.092; 0.957/0.018/0.063; 0.998/0.002/0.051 — chênh chủ yếu do Device lấy thêm đạo cụ (kệ, bình, hoa); viền tóc gần giống. Chưa kiểm: hành vi khi Photoshop có hộp thoại modal |
| 2026-11-23 | **S00-02 DONE.** Kiểm hộp thoại modal: người dùng mở hộp thoại trong Photoshop; `preflight()` (ping.jsx, `with timeout` 15 s) trả ⛔ `busy` sau **15.2 s**, không treo, không chạy tiếp. Lần đầu thông báo kèm stderr osascript dài (có đường dẫn) → sửa: lỗi `-1712` ánh xạ thành một dòng "Photoshop đang bận, hãy đóng hộp thoại"; chạy lại xác nhận đúng thông báo, 15.21 s. Thêm unit `test_preflight_busy_mapping` (giả lập `run_jsx`: -1712, `TimeoutExpired`, lỗi khác, thành công). `ruff check tools adapters tests` sạch; unittest **23/23 OK**. Đạt đủ acceptance S00-02 |
| 2026-11-23 | Người dùng commit S00-02 (`7108ba9`) và cho phép **S00-03 với 3 ảnh `26.10 Stu Win`, tự động hoàn toàn bằng script** (không thao tác tay) |
| 2026-11-23 | **S00-03 DONE — kết luận: KHÔNG**, Refine Hair không gọi được qua script trên Photoshop 28.0.0 (I-17). Cách tìm: nút Refine Hair trong layout `Select-And-Mask/Tools/selectandMaskAutoMaskingToolOptions-1449.exv` có `view_id 'atri'` ("AutoTrimap"); tìm chuỗi trong binary PS: không có stringID `refineHair`, có `smartBrushWorkspace`, `smartBrush*`, `refineEdge*`. Code: `tools/s00_03_refine_hair.{jsx,py}`, `tests/unit/test_s00_03_refine_hair.py`. **Chạy thật** (3 ảnh, Device ép + khôi phục Cloud 3/3, 0 document còn mở, SHA-256 nguồn không đổi): Select Subject 9.5–9.9 s; `smartBrushWorkspace` r0 / r10 Color Aware / r10 Object Aware / r30 Object Aware chạy OK 2.8–4.9 s nhưng **mask giống hệt** gốc (IoU 1.0, MAE dải viền 0.0, cả 3 ảnh); `refineSelectionEdge` r10 OK 2.1 s nhưng cũng giống hệt. Event thử: `autoTrimap` → lỗi -25920 "Lệnh 'Bản đồ cắt tự động' hiện không khả dụng" (lệnh có thật, chỉ dùng trong giao diện); `refineHair`, `smartBrushRefineHair`, `selectAndMaskRefineHair`, charID `atri` → -25920 lệnh `<unknown>`. Smart/Auto Radius → Photoshop crash (I-18, debug Strike 1–2). Mask gốc so mask người dùng xuất tay (IoU / MAE dải viền): 0.938/0.114, 0.954/0.108, 0.995/0.109; vùng tóc 228–253 mức, tỉ lệ mềm 4.2–6.6%. **Dự phòng đề xuất** (S00-09 quyết): giữ Select Subject Device làm mask thô, viền tóc do P6 (giải α/F) đảm nhận — đã có trong kiến trúc; action ghi tay Refine Hair để CTN. `ruff` sạch; unittest **29/29 OK** |
