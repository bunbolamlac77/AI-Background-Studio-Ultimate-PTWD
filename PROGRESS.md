# PROGRESS — AI Background Studio Ultimate

> Chỉ ghi sự kiện đã xảy ra kèm bằng chứng. Task chưa làm giữ `TODO` / `NOT STARTED`. Không PASS giả.

---

## Trạng thái tổng thể (2026-11-26)

- **Current milestone:** `M0` (PoC & nền tảng)
- **Current task:** `M0-01J` — tinh chỉnh biên đạo cụ ở độ phân giải gốc, bỏ lỗ chạm thấy phông, phép đo lọt độc lập (`bg_resid`, `edge_offset`, `hole_resid`); 12 ảnh phát triển + 3 kiểm chéo mới. `.ai-handoff/TASK.md` đã viết, người dùng duyệt 2026-11-26, giao cho Antigravity.
- **Last verified checkpoint:** 2026-11-26 — rà soát Tech Lead (Claude) bộ tài liệu `1.0.0`, đối chiếu với số đo thật ở commit `a02969f`; viết lại tài liệu lên `1.1.0`. Không có mã nguồn mới, không cài gói, không tải model.
- **Files changed (2026-11-26):** `PROJECT_SPECIFICATION.md`, `PRD.md`, `ARCHITECTURE.md`, `TASKS.md`, `GEMINI.md`, `RULES.md`, `DESIGN.md`, `PROGRESS.md`, `.ai-handoff/MASTER_PLAN.md`, `.ai-handoff/TASK.md`.
- **Tests executed:** chưa có mã → `NOT STARTED`.
- **Debug attempts:** `0`

---

## Rà soát Tech Lead 2026-11-26 — quyết định

| ID | Quyết định | Lý do (bằng chứng) |
| :--- | :--- | :--- |
| R-01 | BiRefNet_HR chỉ 1024² | S00-05: 2048² fp32 21.7 GB (swap), fp16 OOM; 1024² 10.5–11.5 s, đỉnh 8.0 GB |
| R-02 | Bỏ DepthPro; MoGe-2 (dự phòng DA-V2 Small) | S00-10: license Apple AMLR chỉ nghiên cứu; DA-V2 Small đo 3.46 GB (S00-11) |
| R-03 | Bỏ DAT-2, dùng RealPLKSR | Không có số đo cho "4–8 s"; DAT-2 nặng; nền thật 1365×2048 |
| R-04 | Đặt vị trí = khớp đường chân trời | Luật 1.0.0 đặt chân ở `y≈1340–1430/2000` trên nền sen, trái ảnh ghép tay (chân ~97%); người dùng xác nhận máy ngang, cao 1.0–1.2 m (S00-11) |
| R-05 | Voan = mô hình truyền sáng + chọn vùng (M3) | Matting cho voan α≈1; tách α/F trên phông trắng thiếu phương trình |
| R-06 | Bóng từ oracle + AO; bỏ ước lượng hướng sáng | Không tin cậy trên phông vẽ (O5 cũ chưa đóng) |
| R-07 | Thêm phản chiếu sàn nước (M3) | Nền sen có sàn nước |
| R-08 | Gemini = oracle hoà sáng tuỳ chọn, có ledger + xác nhận | Người dùng có API Google (2026-11-26); pixel Gemini không dùng cho chủ thể |
| R-09 | Preview thanh trượt cỡ khung nhìn | 12 MP float32 numpy ước tính 300–600 ms/lần |
| R-10 | SHA-256 chỉ khi cài | Băm ~8 GB mỗi lần chạy tốn hàng chục giây |
| R-11 | AC-05 thành mục tiêu `≤ 120 s`, chốt sau M0 | "18–30 s" của 1.0.0 không có số đo |
| R-12 | Lộ trình 6 milestone → M0–M3, M1 là bản ghép dùng được không cần hoà sáng | Rút ngắn đường tới bản dùng được |

---

## Open issues

| ID | Vấn đề | Trạng thái |
| :--- | :--- | :--- |
| O-01 | Duyệt cài `diffusers`, `lbm --no-deps` và tải `jasperai/LBM_relighting` (~5 GB, CC BY-NC 4.0) cho `M0-01` | **Đã duyệt 2026-11-26** |
| O-02 | Chép ảnh nền sen (gửi trong chat 2026-11-26) vào `/Users/phuthanh/HINHANH/26.10 Stu Win/Nền/` để dùng làm ảnh thử | Chờ người dùng |
| O-03 | Key Gemini **trả phí** + trần chi phí PoC cho `M0-02`; Tech Lead xác minh tên model/giá trên trang chính thức trước khi viết TASK | Chờ người dùng / Tech Lead |
| O-04 | Git: working tree xoá toàn bộ mã PoC đã commit (S00-01…S00-11) nhưng chưa commit việc xoá. Đề xuất `git tag poc-s00 a02969f` rồi commit bản làm lại | Tag `poc-s00` → `a02969f` đã tạo 2026-11-26; còn chờ commit bản làm lại |
| O-05 | `pyproject.toml` bị xoá ở working tree → `M0-01` tạo lại từ `git show HEAD:pyproject.toml` | Trong `M0-01` |
| O-06 | Đọc `phys_footprint` của Photoshop qua `proc_pid_rusage` chưa kiểm → governor dùng memory pressure | Kiểm ở `M0-03` |
| O-07 | AC-03 cần ≥ 6 cặp ảnh thật (mẫu × nền) | Trước `M1-03` |
| O-08 | Nạp LBM `bfloat16` streaming (M0-01E) chưa so khớp đầu ra với cách nạp cũ (buffer tính lúc khởi tạo ở `bfloat16` có thể lệch nhẹ). Chạy cùng `I_pre` hai cách nạp, so sai khác | Trước khi đưa vào worker `M2` |
| I-22 (cũ) | Sai số chiều cao người trên cảnh thật chưa kiểm (không có ảnh có chiều cao thật) | Mở — không chặn |

---

## Số đo đã có (từ PoC cũ, commit `a02969f`)

| Thành phần | Số đo | Nguồn |
| :--- | :--- | :--- |
| BiRefNet_HR 1024² fp32 | 10.5–11.5 s/ảnh, đỉnh 8.0 GB (giữ ảnh full) | S00-05 |
| BiRefNet_HR 2048² | fp32 21.7 GB (swap), fp16 OOM | S00-05 / I-13 |
| DA-V2 Metric Small / Base | 3.46 GB / 5.03 GB | S00-11 |
| Nháp S00-13 (chưa review) | ViTMatte crop 1024² 6.75 GB, SAM encoder 6.37 GB (ở 33 MP, chế độ giữ ảnh full) | `.ai-handoff/TASK.md` cũ |
| Photoshop | 28.0.0 (Photoshop 2027); Refine Hair không gọi được qua script; Smart/Auto Radius qua script làm crash | S00-03 / I-17 / I-18 |

---

## Bảng task

| Task | Trạng thái | Ghi chú |
| :--- | :--- | :--- |
| `M0-01` | `REVIEW` (2026-11-26) | Có RESULT (`.ai-handoff/archive/M0-01_RESULT.md`); LBM `B_t64` chạy được; lỗi mask + P3 ở bán thân/cận mặt → M0-01B; chờ Claude kiểm lại + người dùng chấm |
| `M0-01B` | `REVIEW` (2026-11-26) | Đạt kỹ thuật; người dùng chưa ưng (mất bình/bàn, nền chưa xoá phông) → M0-01C |
| `M0-01C` | `REVIEW` (2026-11-26) | PASS kỹ thuật; cận mặt/bán thân đạt; toàn thân còn lỗi → M0-01D |
| `M0-01D` | `REVIEW` (2026-11-26) | Đạt một phần: hết thanh cuộn phông, `09648` đúng cỡ; còn sàn sáng, lỗ bình, ngưỡng khớp mẫu → M0-01E |
| `M0-01E` | `REVIEW` (2026-11-26) | PASS 7/7; 5 việc thêm do người dùng yêu cầu trực tiếp (xem `TASKS.md`); còn O-08. Người dùng chấm: còn nhiều chi tiết thừa → M0-01F |
| `M0-01F` | `REVIEW` (2026-11-26) | Đạt một phần: SAM sạch sàn khối đặc, giữ đợt gỗ đôn; mất hoa/cành (`detail_loss` đến 19,5%); Claude chạy lại khớp bit → M0-01G |
| `M0-01G` | `REVIEW` (2026-11-26) | Gần đạt: hoa mảnh khôi phục, phông lọt `370→8` px; còn 4 lỗi có nguyên nhân rõ; Claude chạy lại khớp bit → M0-01H |
| `M0-01H` | `REVIEW` (2026-11-26) | 6 ảnh chuẩn đạt số đo, Claude chạy lại `09648`/`09601` khớp bit. Chưa PASS: ảnh kiểm chéo `09601` lọt dải phông biên trái ~80×970 px (2K); `09716` còn 3 mảnh sàn xám dưới đợt đôn (~35–50×20–35 px). → M0-01I |
| `M0-01I` | `REVIEW` (2026-11-26) | ruff sạch, 61/61 test; Claude chạy lại `09716`/`09601` (I) + `09716` (H) trùng bit cả LBM. I2 và sàn dưới gầm đôn 2 ảnh kiểm chéo mới đã sạch. Chưa PASS: `09601` còn mảng phông góc mặt bàn ~67×37 px (2K), viền phông dọc mép trái chân bàn, phông qua lỗ khung chạm; `leaks` báo `0×0` (đo mù với pixel sát mép, đo sàn vòng tròn). → M0-01J |
| `M0-01J` | `ASSIGNED` (2026-11-26) | Tinh chỉnh biên gốc + lỗ chạm + `bg_resid`/`edge_offset`/`hole_resid`; 12 ảnh phát triển + 3 kiểm chéo mới; chờ `RESULT.md` |
| `M0-02` | `TODO` | Chờ M0-01, O-03 |
| `M0-03` | `TODO` | Chờ M0-01 |
| `M0-G` | `TODO` | Cổng chọn oracle |
| `M1-01` → `M1-06` | `TODO` | — |
| `M2-01`, `M2-02` | `TODO` | — |
| `M3-01` → `M3-04` | `TODO` | — |
