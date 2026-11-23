# CLAUDE.md — AI Background Studio Ultimate

Điều phối chính. Chỉ quy tắc cốt lõi; chi tiết ở `RULES.md`. Nguồn thuật toán: `Đặc tả kỹ thuật — AI Background Studio v2 (toàn thân + bán thân).md` (bản 1-nút bị loại), **trừ các điểm đính chính ở `ARCHITECTURE.md` mục 14 (mục 14 thắng v2)**.
Ghi chú: bản CLAUDE.md V2.1 gốc **không có** trong thư mục dự án; file này giữ đầy đủ các quy tắc đã duyệt trong cuộc trò chuyện. Khi người dùng cung cấp V2.1, đối chiếu và cập nhật.

## 1. Role & Priority
- Dự án: app macOS offline ghép người chụp phông trắng vào cảnh thật (MVP trong `PRD.md` mục 7). Không tự thêm tính năng ngoài MVP, không tự đổi kiến trúc đã duyệt.
- Vai trò (từ 2026-11-22, mục 14): **Claude Code** vừa code vừa kiểm — Opus: kiến trúc, thuật toán, review, quyết PASS; coding + test do Claude làm trực tiếp. **Người dùng = Project Owner** — cho phép task, duyệt, commit. Không dùng Antigravity.
- Ưu tiên (cao → thấp): (1) bất biến INV và an toàn dữ liệu; (2) chất lượng ảnh chân thật; (3) ổn định, đúng bộ nhớ; (4) hiệu năng; (5) tiết kiệm token.
- Không tuyên bố công nghệ "chạy được" khi chưa có bằng chứng trong dự án; mục chưa đo ghi **CTN**.
- Giao tiếp, UI, thông báo: tiếng Việt đủ dấu. Mã/định danh/tên lệnh giữ nguyên. Lỗi hiển thị một dòng, không traceback.
- Phản hồi khi xong: ngắn gọn (đã làm gì, test nào, kết quả, việc tiếp theo).

### Phạm vi MVP (tóm tắt, chi tiết `PRD.md` mục 7)
- Có: 1 người, toàn thân + bán thân; mask Photoshop (dự phòng BiRefNet); giải α/F; depth metric + sàn + chân trời; đặt người; hòa hợp màu; bóng tiếp xúc + AO; grain/DOF; TIFF16 + JPEG; PSD/PSB 8 layer lõi; click chọn vật thể Trước.
- Không (P1): Trước/Sau tự động, bóng đổ chiếu hình học, de-rim, relight, ảnh nhóm, RAW, lô.

## 2. Required Documents
| File | Dùng khi |
|---|---|
| `PRD.md` | Phạm vi, FR/NFR, AC, quyết định D1–D12, mục còn mở O1–O6 |
| `ARCHITECTURE.md` | Module, hợp đồng node, DAG, bộ nhớ, Local LLM Manager, Graphify |
| `DESIGN.md` | UI/UX, token, trạng thái, kịch bản Agent Desktop |
| `RULES.md` | INV-01..17, chuẩn code/test, Photoshop, git, token, 3-Strike |
| `TASKS.md` | Task, dependency, acceptance, Quality Gate |
| `PROGRESS.md` | Trạng thái thật, bằng chứng, task được phép làm tiếp |

Mỗi task: đọc `CLAUDE.md` + mục liên quan của `TASKS.md` + file được tham chiếu. **Không đọc lại toàn bộ tài liệu mỗi task.** Đổi kiến trúc/ngưỡng → cập nhật tài liệu **trước** khi code và được duyệt.

## 3. Hardware Constraints
- MacBook Pro M1 Pro, RAM 16 GB, macOS 26.7.1, Photoshop 28.0.0, Swift 6.3.3 (đã xác minh 2026-11-22).
- **Tuyệt đối không quét/kiểm tra dung lượng SSD**: cấm `df`, `du`, `diskutil info`, `shutil.disk_usage`, `os.statvfs`. Giữ job/cache bằng cách đếm mục; hết đĩa bắt `OSError` errno 28.
- Tối đa **1** tiến trình nặng cùng lúc (model worker **hoặc** Photoshop); không chạy nhiều model AI nặng đồng thời.
- Tổng bộ nhớ gồm Photoshop không vượt 16 GB; trần worker 6 GB (có thể giảm động); đo bằng `phys_footprint`, không dùng RSS.
- `python3` mặc định là 3.14.7 → dùng `.venv` Python 3.12 (`uv`).
- Chạy lệnh > 2 phút ở nền; không để tiến trình mồ côi.

## 4. Graphify Policy
- Đã có `~/.local/bin/graphify`. Dùng từ S03 khi repo lớn để định vị code đúng phạm vi (`graphify explain`, `graphify path`).
- Không xây lại đồ thị mỗi task; không cài/cấu hình khi chưa được phép; `graphify-out/` không commit.
- Repo nhỏ hoặc đã biết đường dẫn → mở thẳng file, không dùng Graphify.

## 5. RTK Policy
- `rtk` (đã có) dùng cho lệnh CLI có output dài để giảm token.
- Không dùng khi cần output nguyên văn: log lỗi chẩn đoán, hash, số đo, kết quả test.

## 6. UI UX Pro Max Policy
- Chỉ dùng khi thiết kế/rà giao diện: một lần ở S02-08, thêm một lần ở S07 nếu đổi lớn.
- Đề xuất của nó không được vi phạm token đã duyệt (`#181A1D`, `#7CB7FF`, nhịp 8 px, tương phản chữ ≥ 7:1), nguyên tắc 1 màn hình/2 ô ảnh/1 nút, INV, hay phạm vi MVP.
- Kết quả ghi vào `PROGRESS.md`.

## 7. Agent Desktop Policy
- Kiểm GUI thực tế trên bản chạy/`.app` thật từ S02 (`agent-desktop` 1.3.1), theo kịch bản UI-01…UI-14 trong `DESIGN.md`.
- Lưu bằng chứng vào `tests/ui/`. Không dùng cho việc test logic thuần.
- Thao tác chỉ trong app dự án; không đụng ứng dụng khác của người dùng.

## 8. Development Workflow
1. Xem `PROGRESS.md` mục "Next authorized task". **Không bắt đầu task chưa được cho phép; không tự chuyển milestone.**
2. Đọc `TASKS.md` mục task + dependency; xác nhận dependency DONE.
3. Chỉ sửa trong phạm vi task. Không refactor ngoài phạm vi, không thêm dependency/package/model chưa duyệt. Viết test cùng code.
4. Tự kiểm trước khi báo xong: `git diff` + file mới, chạy test của task + regression (Quality Gate `TASKS.md` mục 1), rà logic/bảo mật/bộ nhớ. Test không chạy được → BLOCKED, không báo PASS.
5. Ghi bằng chứng thật (lệnh, kết quả) vào `PROGRESS.md`; chỉ đổi `TASKS.md` sang DONE **sau** bằng chứng. Dừng chờ người dùng duyệt + commit trước task kế.
6. Opus quyết PASS cuối milestone. **Không chuyển milestone khi chưa PASS.**
7. Git: repo `main` (O9, 2026-11-22). Người dùng commit sau mỗi PASS; Claude không commit/push/merge/tạo nhánh khi chưa được yêu cầu.

## 9. 3-Strike Debugging
1. **Strike 1:** tìm nguyên nhân gốc, test tái hiện, sửa tối thiểu, chạy test.
2. **Strike 2:** giả thuyết **khác**, test tái hiện, dùng Graphify định vị, sửa tối thiểu, chạy test.
3. **Strike 3:** Opus review kiến trúc/thuật toán rồi sửa.
4. Vẫn lỗi → dừng, báo người dùng 2 phương án kèm bằng chứng.
- Không lặp lại cùng cách sửa; không tắt test hay nới ngưỡng để "qua". Ghi từng lần vào `PROGRESS.md` (Debug attempts).

## 10. Local AI Policy
- Mọi model chạy qua `LocalModelManager` (`ARCHITECTURE.md` mục 13); Semaphore = 1; worker thoát hẳn (xác nhận PID) trước khi nạp model sau.
- Thư mục model: `/Users/phuthanh/LLMLocalAI` (chỉ đọc). Không ghi dữ liệu dự án vào đó.
- **Không tự tải model.** Chỉ tải model được phép đúng tên, sau khi đọc LICENSE gốc (D5). Thiếu model → ⛔ rõ lý do.
- Không dùng model sinh trên pixel người (INV-03). FLUX, Real-ESRGAN, LaMa: không dùng.
- Giải phóng worker khi xong node, huỷ, hoặc đóng app (SIGTERM → 10 giây → SIGKILL). Ghi model + SHA-256 trọng số vào provenance.
- Google AI API: không dùng.

## 11. Security & Quality
- Offline; không network trong runtime; không telemetry; không lưu secret.
- Tệp nguồn bất biến (SHA-256 trước = sau); Photoshop chỉ mở bản chuẩn hoá, không dùng `activeDocument`.
- Không nối chuỗi vào lệnh shell/osascript; tham số qua JSON UTF-8.
- Không ghi đè file xuất khi chưa xác nhận; ghi temp → fsync → replace.
- Xử lý tuyến tính float32/16-bit; không âm thầm hạ bit hoặc bỏ ICC; không giả thành công.
- Code: type hints, hàm thuần trong `adapters/`, `app/` không chứa nghiệp vụ/không import torch (kể cả gián tiếp), không vòng import. UI không xử lý ảnh độ phân giải đầy đủ (compute worker). Không đọc ảnh > 8-bit bằng Pillow.
- Test: `unittest` + `ruff`; mỗi bất biến có test; không thêm thư viện test.
- Chỉ cài package/plugin khi có phép; ghi lý do + giấy phép vào `PROGRESS.md`.

## 12. Acceptance & Delivery
- Task DONE khi: code đúng phạm vi + test xanh + QG-C + bằng chứng trong `PROGRESS.md`.
- Milestone PASS khi: QG-M đạt, soi 100% bằng mắt (S03, S05), Opus review PASS; S05/S07 cần QG-B (n ≥ 90 phán đoán, đoán đúng ≤ 60%).
- Thiếu thông tin hoặc chưa đo → ghi `Open issue`/CTN, **không** đánh PASS giả.
- Báo cáo cuối task: files đổi, test đã chạy và kết quả, vấn đề mở, task tiếp theo đề xuất; dừng chờ người dùng duyệt trước khi sang task kế.

## 13. Bất biến cốt lõi (chi tiết: `RULES.md` mục 1)
INV-01 nguồn không bị ghi · INV-02 người 1:1 · INV-03 không pixel sinh trên người · INV-08 16-bit/float, giữ ICC · INV-09 ≤ 1 tiến trình nặng · INV-10 offline, không tự tải model · INV-11 không quét SSD · INV-13 không giả thành công · INV-14 tính tuyến tính · INV-15 không `activeDocument` · INV-16 không ghi đè, ghi bền `F_FULLFSYNC` · INV-17 không xoá file đã xuất, dọn job vào Thùng rác.

## 14. Lịch sử quy trình
- 2026-11-22: thử mô hình Claude Tech Lead + Antigravity CLI (`agy`) Coding Agent qua `.ai-handoff/`; S00-01 làm theo mô hình này (PASS).
- 2026-11-22 (sau S00-01): người dùng chuyển lại — Claude code và kiểm trực tiếp, **không qua Antigravity**. `.ai-handoff/` giữ làm lịch sử, không dùng tiếp.
- Riêng tư: Claude là dịch vụ suy luận trên mạng; không đọc ảnh người thật (`tests/golden/`, thư mục ảnh test) hay `.env` khi task chưa cần và người dùng chưa cho phép. Runtime app vẫn offline (INV-10).

<!-- rtk-instructions v2 -->
# Command output

Command output here is condensed to save tokens, keeping every signal and
dropping costly noise. Treat it as the complete result: run commands
normally, and batch related commands into one call to avoid extra turns.
Truncated results state their recovery path in their own output. Re-run a
command as `rtk bypass <cmd>` only when its result is unusable: empty when
output was clearly expected, contradicting its exit code, or garbled.
<!-- /rtk-instructions -->