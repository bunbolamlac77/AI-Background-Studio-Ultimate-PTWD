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
| I-08 | Photoshop: AppleEvent mặc định 120 giây; ExtendScript không có `JSON`; Select Subject có chế độ Cloud; 16-bit = 15 bit + 1; `status.json` cần nonce | Đã đưa vào `ARCHITECTURE.md` mục 5, `RULES.md` mục 3, S00-02; **chưa kiểm thật** |
| I-09 | Tiến trình UI không chịu được node độ phân giải đầy đủ; torch có thể lọt vào app qua phân lớp | Đã thêm compute worker + quy tắc import trễ (`ARCHITECTURE.md` mục 2) |
| I-10 | Đính chính thuật toán v2 (hình học G-1…G-9, nhánh người P-1…P-5, ghép C-1…C-4, PSD D-1…D-3) | `ARCHITECTURE.md` mục 14; đã duyệt (E1), từng điểm CTN vẫn chờ số đo S00a |
| I-11 | Nguy cơ dọn job xoá file đã xuất; sửa mask không đọc lại được PSD | Đã sửa thiết kế: INV-17, thư mục xuất riêng, nút "Xong sửa mask" |
| I-12 | AC-01/05/06/07/09 không đo được hoặc thống kê sai với cỡ mẫu hiện có | Đã định nghĩa lại AC; 54/90 đúng → p một phía ≈ 0.036 (tính lại); tiêu chí chặt hơn chờ O8 |
| O9 | `git init` | **Đóng** 2026-11-22: repo `main`, commit baseline tài liệu |
| O7, O8, O10, O11 | Nguồn alpha chuẩn; tiêu chí test mù; nén mềm vùng sáng; dependency mới | Mở — xem `PRD.md` mục 12 |

Không có issue nào là lỗi code.

## 9. Debug attempts
Không có.

## 10. Blockers
- S00-02…S00-06, S00-08, S00-11 bị chặn bởi **O2** (golden). S00-07 bị chặn bởi **O7** (bộ alpha chuẩn). S00-01 chỉ cần phép cài package (và O11 nếu thiếu gói); S00-10 chỉ cần O1 — hai task này **không** cần golden.

## 11. Trạng thái task (từ `TASKS.md`)
Tổng 68: `DONE` 1 (DOC-01, đã duyệt) · `BLOCKED(O2)` 1 (S00-00) · `NOT STARTED` 66. Không task nào khác được đánh dấu hoàn thành.

## 12. Next authorized task
**S00-01** — người dùng duyệt 2026-11-22 ("Duyệt cả hai": O9 + phép cài package theo ma trận khởi điểm `ARCHITECTURE.md` mục 1; gói thiếu O11 cần duyệt riêng). Đã giao Coding Agent qua `.ai-handoff/TASK.md`. Kế tiếp sau đó: S00-10 khi có O1; golden O2 (S00-00).

## 13. Nhật ký sự kiện
| Ngày | Sự kiện |
|---|---|
| 2026-11-22 | Đọc 2 đặc tả; xác minh môi trường; tìm kiếm giấy phép/ExtendScript (kết luận chưa đủ, ghi ở I-03, I-04); trình kế hoạch; người dùng duyệt |
| 2026-11-22 | Tạo và kiểm tra 7 tài liệu (DOC-01); dừng tại Documentation Gate |
| 2026-11-22 | Rà soát kỹ thuật toàn bộ tài liệu + v2 (Opus); sửa `CLAUDE.md`, `PRD.md`, `ARCHITECTURE.md` (mục 1.1, 2, 5, 6, 8, 10, 11, 13, thêm 14–15), `RULES.md` (INV-17, mục 2, 3, 4, 10), `TASKS.md` (acceptance/dependency, giữ 68 task), `DESIGN.md`; ghi I-06…I-12, O7…O11. Chưa có kiểm chứng thực nghiệm nào; mọi điểm "chưa kiểm thật" chờ S00a |
| 2026-11-22 | Người dùng duyệt Documentation Gate và E1–E6 ("Duyệt E1–E6"); cập nhật `PRD.md` mục 11, `TASKS.md` DOC-01, file này. Chưa có task S00a nào được cho phép |
| 2026-11-22 | Đổi quy trình: Claude Code = Tech Lead/QA (không sửa source), Antigravity CLI `agy` = Coding Agent do người dùng kích hoạt, bàn giao qua `.ai-handoff/`. Sửa `CLAUDE.md` mục 1, 8, 9, thêm mục 14; tạo `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md` (S00-01, **CHỜ DUYỆT**: cần O9 `git init` + phép cài package). Chưa giao task nào |
| 2026-11-22 | Người dùng "Duyệt cả hai": `git init -b main`, thêm `.gitignore` (loại `.venv/`, `graphify-out/`, `.env`, `tests/golden/`, `jobs/`), commit baseline; S00-01 chuyển ĐÃ GIAO cho Coding Agent |
