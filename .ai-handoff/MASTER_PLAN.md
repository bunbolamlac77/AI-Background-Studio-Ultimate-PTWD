# MASTER_PLAN — Lộ trình điều phối (Claude Tech Lead)

> **NGỪNG DÙNG từ 2026-11-22 (sau S00-01):** người dùng chuyển sang Claude code + kiểm trực tiếp, không qua Antigravity. File giữ làm lịch sử; trạng thái thật ở `PROGRESS.md`, `TASKS.md`.

Nguồn chuẩn: `TASKS.md` (68 task), `PROGRESS.md` (trạng thái thật). File này chỉ ghi **thứ tự giao việc** và trạng thái vòng Tech Lead ↔ Coding Agent; không thay đổi phạm vi/acceptance của `TASKS.md`.
Cập nhật: 2026-11-22.

## 1. Khảo sát hiện trạng
- Chưa có mã nguồn; chỉ có 7 tài liệu + 2 đặc tả. Documentation Gate + E1–E6 đã duyệt.
- Git repo đã khởi tạo, baseline tài liệu đã commit (O9 đóng, 2026-11-22).
- S00-01 PASS 2026-11-22. Next authorized task: **chưa có** — chờ người dùng commit + quyết O11 / torch ≥ 2.6 / Deflate.

## 2. Vấn đề ưu tiên
| # | Vấn đề | Ảnh hưởng | Người quyết |
|---|---|---|---|
| 1 | ~~O9 `git init` + baseline~~ | Đã xong 2026-11-22 | — |
| 2 | Phép cài package S00-01: **đã duyệt** ma trận khởi điểm; gói thiếu (O11) vẫn cần duyệt riêng | — | Người dùng |
| 3 | O2 bộ golden | Chặn S00-02…S00-06, S00-08, S00-11 | Người dùng |
| 4 | O1 mục đích thương mại | Chặn S00-10 | Người dùng |
| 5 | O7 bộ alpha chuẩn | Chặn S00-07 | Người dùng |

## 3. Thứ tự giao việc
| Lượt | Task | Ai | Điều kiện mở | Trạng thái |
|---|---|---|---|---|
| 0 | O9: `git init`, `.gitignore`, commit baseline tài liệu | Claude (được yêu cầu) | — | DONE |
| 1 | S00-01 môi trường + probe | Coding Agent | Lượt 0 xong + phép cài package | PASS 2026-11-22 |
| 2 | S00-10 đọc LICENSE (task tài liệu) | Claude | O1 | CHỜ O1 |
| 3 | S00-02 → S00-03, S00-04, S00-06, S00-08 | Coding Agent | S00-00 (O2) + S00-01 PASS | CHỜ |
| 4 | S00-05 BiRefNet baseline | Coding Agent | S00-01 PASS | CHỜ |
| 5 | S00-07 P6 tổng hợp | Coding Agent | O7 + S00-01 PASS | CHỜ |
| 6 | S00-09 tổng kết S00a-1 | Claude | Lượt 3–5 | CHỜ |
| 7 | S00-11…S00-16 | Theo `TASKS.md` | Như trên | CHỜ |

Sau S00a: S00-17 → S01 … S07 theo đúng thứ tự dependency trong `TASKS.md`. Mỗi lượt đúng **1 task**; task Opus (tổng kết, đọc LICENSE, soi golden) Claude tự làm, không giao `agy`.

## 4. Quy tắc vòng lặp
TASK.md → (người dùng) `agy` → RESULT.md → (người dùng) `REVIEW` → REVIEW.md: PASS / FAIL / BLOCKED. FAIL tính strike theo `CLAUDE.md` mục 9. PASS → người dùng commit → xác nhận → giao lượt kế.
Task song song (nhiều worker, git worktree): chưa dùng cho đến khi vòng 1 worker ổn định.
