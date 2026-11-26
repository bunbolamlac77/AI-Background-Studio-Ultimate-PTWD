# RULES — AI Background Studio Ultimate

Bộ quy tắc bắt buộc cho mọi tác nhân triển khai, kiểm thử và nghiệm thu trên môi trường **Antigravity (hệ model Gemini 4)**. Mọi vi phạm quy tắc phần cứng, bảo mật hoặc quy trình kiểm chứng đều bị từ chối nghiệm thu.

---

## 1. Coding Rules

1. **Clean Code & Modular Architecture:** Mỗi file chỉ đảm nhận 1 trách nhiệm duy nhất đúng cấu trúc trong [ARCHITECTURE.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/ARCHITECTURE.md); không trùng lặp logic; tách hàm ngắn gọn, dùng early return, giữ nguyên comment/docstring hiện hữu không liên quan đến thay đổi.
2. **Type Safety:** Mọi hàm, phương thức, dataclass trong `src/` và `tools/` viết trên Python `3.12` bắt buộc có type annotations đầy đủ (`from __future__ import annotations` hoặc cú pháp 3.12 chuẩn); vượt qua `ruff check` sạch `0` lỗi.
3. **Error Handling:** Không nuốt ngoại lệ thầm lặng (`except Exception: pass` bị cấm). Sử dụng đúng hệ thống ngoại lệ của dự án (`ARCHITECTURE.md` mục 6), thu hồi tiến trình con và dọn file tạm trong `finally`, trả thông báo lỗi 1 dòng tiếng Việt rõ nguyên nhân.
4. **Security:**
   - Cấm tuyệt đối `shell=True` trong `subprocess`; luôn truyền danh sách tham số tường minh.
   - Runtime sản phẩm chỉ nạp trọng số `.safetensors` (`INV-07`): SHA-256 ghi vào `manifest.json` 1 lần khi cài, lúc chạy kiểm `size + mtime`; không nạp `.bin`/`.pth` từ `pickle`.
   - Worker AI cục bộ chạy offline (`INV-05`: `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HF_DATASETS_OFFLINE=1`, `local_files_only=True`, `socket_blocker`). Kết nối mạng chỉ được phép trong `cloud/gemini_oracle.py` theo mục 7.
   - Ảnh gốc người dùng và `/Users/phuthanh/LLMLocalAI` là Read-Only tuyệt đối lúc chạy (`INV-06`).
5. **Testing (Evidence Before Assertions):** Thực hành TDD — viết test trước hoặc song hành với chức năng; chỉ báo cáo `PASS` sau khi trực tiếp chạy lệnh kiểm thử sau lần sửa cuối và chứng kiến toàn bộ test xanh không skip/nới lỏng điều kiện. Tuyệt đối không giả PASS.
6. **Git Safety:** Không tự động `git push`, `git merge`, `git reset --hard`, hoặc xoá nhánh/lịch sử chưa được người dùng yêu cầu; không commit dữ liệu ảnh thật, `tests/golden/`, `temp_session/` hay bí mật môi trường.
7. **Dependency Management:** Mọi gói phải ghim trong `pyproject.toml` và khoá bằng `uv.lock`. Chỉ cài gói mà task đang làm ghi rõ và người dùng đã duyệt (danh sách theo milestone ở `ARCHITECTURE.md` mục 1); cấm cài `accelerate`, `gradio`, `flex-gemm`, hay nâng `numpy` lên `2.x`.
8. **Quy tắc số liệu:** Không ghi con số RAM/thời gian/chất lượng vào tài liệu hay báo cáo nếu không đo thật trên M1 Pro; ước tính phải ghi chữ `ước tính`. Số đo PoC cũ: `git show a02969f:PROGRESS.md`.

---

## 2. Hardware Rules (MacBook Pro M1 Pro · 16 GB RAM)

1. **CẤM QUÉT DUNG LƯỢNG SSD:** Tuyệt đối không chạy bất kỳ lệnh hoặc hàm nào kiểm tra/quét dung lượng đĩa (`df`, `du`, `diskutil info`, `shutil.disk_usage`, `os.statvfs`) trong terminal, source code, script hay unit test (`INV-09`).
2. **Đơn worker tuần tự tuyệt đối (`INV-02`):** Tại mỗi thời điểm chỉ tối đa `1` Subprocess Worker AI được hoạt động. Tiến trình cha phải đợi worker thoát hẳn (`wait()` + xác nhận PID không còn tồn tại) trước khi gọi worker kế tiếp.
3. **Ngân sách bộ nhớ 16 GB (`INV-03`):** Đo bộ nhớ thật qua `proc_pid_rusage(RUSAGE_INFO_V4).ri_phys_footprint` (không lấy RSS làm số chính). Đỉnh mỗi worker `≤ 9.5 GB`; chặn spawn khi `kern.memorystatus_vm_pressure_level ≥ WARN`; mọi worker đặt trần MPS trước khi nạp model; worker chỉ nhận input đã thu về cỡ mạng. BiRefNet_HR chỉ chạy `1024²` (2048² đã đo: không chạy được).
4. **Xả sạch AI trước Photoshop (`INV-04`):** Trước khi gọi mở Adobe Photoshop 2027, bắt buộc xác nhận `0` tiến trình worker AI còn sống (RAM ứng dụng về ~200–300 MB của UI).
5. **Không dùng `PIL.Image.open` cho ảnh > 8-bit:** Dùng `cv2.IMREAD_UNCHANGED` và `tifffile` để bảo toàn 16-bit và tránh sai lệch màu/EXIF.

---

## 3. Tools Rules (Chỉ dùng khi có lợi ích cụ thể)

| Công cụ | Điều kiện kích hoạt | Quy định không dùng thừa |
| :--- | :--- | :--- |
| **Antigravity (Gemini 4)** | Toàn bộ vòng đời dự án theo bảng phân bổ model ở `GEMINI.md`. | Giao đúng cỡ model cho đúng độ khó task. |
| **Graphify** | Từ M1 khi `src/` có ≥ 3 package liên kết. | Không quét khi chưa có mã; output `graphify-out/`. |
| **RTK** | Tự động rút gọn output các lệnh CLI dài (test, git, lint). | Không thay thế bước kiểm tra chứng cứ xác thực của test. |
| **UI UX Pro Max** | Chỉ ở `M1-06` và `M2-02`. | Không dùng cho task xử lý ảnh/worker. |
| **Agent Desktop** | `M1-05` (kiểm PSD mở thật trong Photoshop) và `M3-04` (`DT-01`–`DT-05`). | Không dùng thay unit test hoặc test Qt offscreen. |
| **Google Gemini API** | Chỉ `M0-02` (PoC) và `M3-01` (oracle hoà sáng). | Không dùng cho bước nào khác; theo mục 7. |

---

## 4. Quota & Token Rules

1. **Đọc tối thiểu:** Định vị chính xác file/dòng cần sửa trước khi đọc; chỉ đọc đoạn liên quan của `TASKS.md` / `ARCHITECTURE.md` / file mã nguồn thay vì đọc lại toàn bộ 7 tài liệu ở mỗi task.
2. **Không quét repo vô cớ:** Chỉ liệt kê hoặc tìm kiếm phạm vi hẹp đúng task đang làm; batch các lệnh đọc/tìm kiếm độc lập trong cùng 1 lượt.
3. **Không chạy thừa:** Chỉ chạy bài test của task hiện tại và bài test bị ảnh hưởng; chỉ chạy full test suite ở cổng tổng kết milestone hoặc trước bàn giao cuối; không chạy lại bộ test vừa PASS nếu chưa có sửa đổi mới.
4. **Báo cáo ngắn gọn:** Trình bày thẳng kết quả, đường dẫn file (`file://`), số liệu đo thật và trạng thái test — giữ chất lượng kỹ thuật và kiểm chứng đầy đủ, không cắt bớt verification để tiết kiệm token.

---

## 5. Debugging Rules (3-Strike Escalation Protocol)

1. **Phân tích nguyên nhân gốc (Root-Cause Analysis):** Trước khi sửa bất kỳ lỗi nào, đọc đầy đủ thông báo lỗi, tái hiện lỗi và xác định đúng nguyên nhân gốc; nghiêm cấm sửa đoán mò hoặc vá triệu chứng.
2. **Sửa tối thiểu & Test ngay:** Chỉ sửa phần mã tối thiểu xử lý tận gốc lỗi; chạy lại test kiểm chứng ngay sau mỗi lần sửa và cập nhật bộ đếm `Debug attempts` trong `PROGRESS.md`.
3. **Quy tắc 3-Strike Escalation:**
   - Lần thất bại thứ 1 & thứ 2: tự phân tích lại giả thuyết và sửa triệt để.
   - **Ngay sau 3 lần sửa thất bại liên tiếp cho cùng một lỗi (Strike 3):** BẮT BUỘC DỪNG tự sửa tiếp, ghi rõ 3 phương án đã thử + output lỗi thật vào `PROGRESS.md`, và **Escalate lên `Gemini 4 Neon (Extra High)` hoặc `Gemini 4 Carbon (High)`** để chẩn đoán lại kiến trúc/thuật toán gốc.

---

## 6. Local AI Rules

1. **Quản lý tập trung:** Mọi model AI cục bộ đăng ký trong `src/studio_compositor/orchestrator/model_registry.py`.
2. **Đúng kho lưu trữ:** Toàn bộ trọng số đặt trong `/Users/phuthanh/LLMLocalAI` theo cây thư mục tại `ARCHITECTURE.md` mục 9; không tải ra `~/Downloads`, `~/.cache/huggingface` hay vào repo. Mỗi lần tải cần người dùng duyệt (tên, nguồn, dung lượng) và đọc license gốc trước.
3. **An toàn nạp model:** `local_files_only=True`, `HF_HOME` trỏ vào vùng tạm phiên làm việc, không ghi file nào vào `/Users/phuthanh/LLMLocalAI` lúc chạy app (`INV-06`). Model đã loại (DepthPro, BiRefNet_lite, DAT-2) không được dùng lại.
4. **Giải phóng tài nguyên bắt buộc:** Mỗi worker thoát hẳn (`exit(0)`) ngay sau khi ghi `.npy` đầu ra; tiến trình chính gọi `MemoryGovernor.shutdown_and_verify_zero()` khi đóng app hoặc trước khi mở Photoshop.

---

## 7. Google Gemini API Rules

1. **Phạm vi:** chỉ oracle hoà sáng (P4) trong `cloud/gemini_oracle.py` / PoC `tools/poc_gemini_oracle.py`. Pixel Gemini không dùng cho chủ thể ở mặc định (`λ_sharp = 1`).
2. **Key:** `GEMINI_API_KEY` hoặc macOS Keychain; chỉ key trả phí; cấm in/log/ghi file/commit key.
3. **Kiểm quota & chi phí trước khi gọi:** ghi `CostLedger`; chặn khi vượt trần ngày; hộp xác nhận (chi phí ước tính + tổng hôm nay); 429 → backoff 1 lần rồi dừng; timeout 60 s.
4. **Model & giá:** chỉ dùng tên model và bảng giá Tech Lead đã xác minh trên trang chính thức và ghi trong `TASK.md`/`config.py` (kèm ngày xác minh).
5. **Test:** mọi test của module cloud dùng mock, không gọi mạng thật; gọi thật chỉ trong bước đo đã được người dùng duyệt số lần.
