# MASTER_PLAN — Lộ trình điều phối (Claude Tech Lead)

Cập nhật: 2026-11-26. Claude chỉ Tech Lead/QA; Antigravity (`agy`) code. Nguồn chuẩn: `PROJECT_SPECIFICATION.md` `1.1.0`, `TASKS.md` (16 task M0–M3), `PROGRESS.md` (trạng thái thật).

## 1. Hiện trạng
- Chưa có mã nguồn sản phẩm. Mã PoC cũ (S00-01…S00-11) đã bị xoá ở working tree, còn trong commit `a02969f` (số đo dùng lại trong `PROGRESS.md`).
- Kho `/Users/phuthanh/LLMLocalAI` trống. `.venv` có torch 2.6.0, transformers 4.56.2, PySide6; thiếu `diffusers`, `lbm`, `moge`, `spandrel`, `sam2`, `google-genai`.
- 2026-11-26: rà soát bộ tài liệu `1.0.0` → viết lại `1.1.0` (quyết định R-01…R-12 trong `PROGRESS.md`).

## 2. Việc người dùng cần quyết
| # | Việc | Chặn |
|---|---|---|
| 1 | Duyệt cài `diffusers` + `lbm --no-deps`, tải LBM_relighting (~5 GB) | M0-01 |
| 2 | Chép ảnh nền sen vào `26.10 Stu Win/Nền/` | M0-01 (không bắt buộc, có thì tốt) |
| 3 | Key Gemini trả phí + trần chi phí PoC | M0-02 |
| 4 | `git tag poc-s00 a02969f` + commit bản làm lại | Không chặn, nên làm trước M0-01 |

## 3. Thứ tự giao việc
| Lượt | Task | Ai | Điều kiện | Trạng thái |
|---|---|---|---|---|
| 1 | M0-01 PoC LBM | agy | #1 (đã duyệt 2026-11-26) | ĐÃ GIAO, chờ RESULT.md |
| 2 | M0-02 PoC Gemini | agy | M0-01 + #3; Claude xác minh model/giá | CHỜ |
| 3 | M0-03 khung + governor + model | agy | M0-01 | CHỜ |
| 4 | M0-G cổng chọn oracle | Claude + người dùng | M0-01, M0-02 | CHỜ |
| 5+ | M1-01 → M3-04 theo `TASKS.md` | agy | thứ tự dependency | CHỜ |

## 4. Quy tắc vòng lặp
TASK.md → (người dùng) `agy` → RESULT.md → (người dùng) yêu cầu review → REVIEW.md: PASS / FAIL / BLOCKED. FAIL tính strike theo `GEMINI.md` mục 9. PASS → người dùng commit → giao lượt kế. Mỗi lượt đúng 1 task.
