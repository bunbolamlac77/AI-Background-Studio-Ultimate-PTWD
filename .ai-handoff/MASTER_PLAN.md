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
| 1 | M0-01 PoC LBM | agy | #1 (đã duyệt 2026-11-26) | CÓ RESULT, chờ kiểm (lưu ở `archive/`) |
| 1b | M0-01B tách nền BiRefNet + neo cạnh cắt | agy | M0-01; duyệt tải BiRefNet (2026-11-26) | CÓ RESULT, người dùng chưa ưng (lưu ở `archive/`) |
| 1c | M0-01C giữ đạo cụ + phóng & làm mờ nền | agy | M0-01B; duyệt 2026-11-26 | PASS kỹ thuật, còn lỗi toàn thân (lưu ở `archive/`) |
| 1d | M0-01D bóng sàn + thanh cuộn phông + cỡ cảnh theo mặt | agy | M0-01C; duyệt 2026-11-26 | REVIEW: đạt một phần → 1e |
| 1e | M0-01E sàn sáng phẳng + lấp lỗ đạo cụ + z/r liên tục | agy | M0-01D; duyệt 2026-11-26 | REVIEW: PASS 7/7; 5 việc thêm do người dùng yêu cầu |
| 1f | M0-01F mask đạo cụ bằng SAM 2.1 Small (gợi ý tự động) | agy | M0-01E; duyệt 2026-11-26 (tải ~184 MB) | REVIEW: đạt một phần → 1g (lưu ở `archive/`) |
| 1g–1h | M0-01G, M0-01H mask đạo cụ lai SAM + chi tiết mảnh | agy | duyệt 2026-11-26 | REVIEW (lưu ở `archive/`) |
| 1i | M0-01I phông chạm biên + bóng sàn dưới đôn + đo `leaks` | agy | M0-01H; duyệt 2026-11-26 | ĐÃ GIAO, chờ RESULT.md |
| 2 | M0-02 PoC Gemini | agy | M0-01 + #3; Claude xác minh model/giá | CHỜ |
| 3 | M0-03 khung + governor + model | agy | M0-01 | CHỜ |
| 4 | M0-G cổng chọn oracle | Claude + người dùng | M0-01, M0-02 | CHỜ |
| 5+ | M1-01 → M3-04 theo `TASKS.md` | agy | thứ tự dependency | CHỜ |

## 4. Quy tắc vòng lặp
TASK.md → (người dùng) `agy` → RESULT.md → (người dùng) yêu cầu review → REVIEW.md: PASS / FAIL / BLOCKED. FAIL tính strike theo `GEMINI.md` mục 9. PASS → người dùng commit → giao lượt kế. Mỗi lượt đúng 1 task.
