# RULES — Quy tắc phát triển

Quy tắc cốt lõi nằm ở `CLAUDE.md`; file này là bản chi tiết. Xung đột → `CLAUDE.md` thắng, rồi sửa file này. Mã `INV-xx` là bất biến, kiểm bằng test tự động; vi phạm → `InvariantViolationError`.

## 1. Bất biến sản phẩm (INV-01..17)
| ID | Quy tắc |
|---|---|
| INV-01 | Tệp nguồn không bao giờ bị ghi; SHA-256 trước = sau. Photoshop chỉ mở bản chuẩn hoá, không mở bản gốc |
| INV-02 | Người giữ độ phân giải gốc 1:1, không scale/xoay/warp; chỉ nền được biến đổi (kể cả xoay bù roll) |
| INV-03 | Không mô hình sinh nào ghi lên pixel có α > 0 của người |
| INV-04 | Chỉnh trên người chỉ là phép toàn cục hoặc bản đồ hệ số trơn có tham số, lưu lại được; tính trong float không clip; tách layer riêng trong PSD |
| INV-05 | α float32 trong [0,1], không NaN/Inf; vùng bán trong suốt bắt buộc có ước lượng màu tiền cảnh F |
| INV-06 | Vùng mắt–mũi–miệng không bị vật thể Trước che nếu chưa được cho phép |
| INV-07 | Relight (P1) chỉ sinh bản đồ hệ số sáng tần số thấp; không ghi pixel chi tiết |
| INV-08 | Xử lý 16-bit/float32 từ đầu đến cuối; không âm thầm hạ bit, hạ độ phân giải, bỏ ICC; input 8-bit gắn cờ ⚠. Không đọc ảnh > 8-bit bằng Pillow; `pillow_heif` luôn `convert_hdr_to_8bit=False`; mỗi định dạng có test chứng minh giá trị > 255 còn nguyên |
| INV-09 | Tối đa 1 tiến trình nặng cùng lúc (model worker hoặc bước Photoshop = lúc script JSX của app đang chạy); chỉ một phiên bản app; không còn tiến trình con sau khi đóng app |
| INV-10 | Offline; không tự tải model; không ghi dữ liệu dự án vào `/Users/phuthanh/LLMLocalAI`; model worker đặt biến offline HF, `local_files_only=True`, chốt socket; Select Subject chạy Device |
| INV-11 | Không dùng `shutil.disk_usage`, `statvfs`, `df`, `du` (static gate); hết đĩa xử lý bằng bắt `OSError` errno 28 |
| INV-12 | Mọi kết quả kèm provenance: hash đầu vào, model + hash trọng số, tham số, phiên bản code, cảnh báo |
| INV-13 | Không giả thành công: thiếu model, lỗi ICC, cảnh không tương thích → ⚠/⛔ kèm lý do |
| INV-14 | Mọi phép ghép, blur, resample, bóng tính trong không gian tuyến tính; chỉ mã hoá gamma khi xuất |
| INV-15 | Script Photoshop chỉ thao tác trên document do chính nó mở (object từ `open()`), không bao giờ dùng `activeDocument` |
| INV-16 | Lưu không ghi đè file đã có nếu chưa xác nhận; ghi theo thứ tự temp (cùng thư mục) → `F_FULLFSYNC` → `os.replace` → fsync thư mục; lỗi giữa chừng xoá file tạm |
| INV-17 | Không bao giờ xoá file người dùng đã xuất; file xuất nằm ngoài thư mục job; dọn job/cache chỉ chuyển vào Thùng rác, không xoá vĩnh viễn |

## 2. Coding
- **Clean code:** hàm ngắn một việc; tên nói đúng ý; không code chết; không comment lặp lại code; comment giải thích "vì sao" khi không hiển nhiên.
- **Modular:** tuân phân lớp `domain ← storage ← adapters ← workers ← pipeline ← app`; không vòng import (có test). Thuật toán là hàm thuần trong `adapters/`, không I/O ẩn (ngoại lệ có chủ đích: `adapters/photoshop`). `domain/` chỉ stdlib + numpy. `app/` không chứa nghiệp vụ, không import torch — kể cả gián tiếp: torch/transformers chỉ import bên trong entrypoint model worker; test `import abs_studio.app` → `'torch' not in sys.modules`.
- **Tiến trình:** UI không chạy node trên ảnh độ phân giải đầy đủ. Worker không ghi gì ra stdout ngoài kênh giao thức (fd 3); kết quả mảng ghi xong và `replace` trước khi báo `done`.
- **Type safety:** type hints đầy đủ ở API công khai; dùng `dataclass`/`Enum`; kiểu mảng ghi rõ dtype/shape trong docstring. Lưu ý: `ruff` **không** kiểm kiểu; hiện type hints chỉ được kiểm gián tiếp qua test. Thêm type checker (pyright/mypy) cần duyệt (đề xuất ở S01).
- **Error handling:** ném lỗi có kiểu từ `domain/errors.py`; không `except:` trần; không nuốt lỗi; không giả thành công. Thông điệp người dùng tiếng Việt một dòng; traceback chỉ vào log.
- **Security:** không network trong runtime; không nối chuỗi vào lệnh shell/osascript; tham số qua JSON UTF-8; không ghi file nguồn; không lưu secret; xác thực đường dẫn (không ghi ngoài thư mục job/đích do người dùng chọn).
- **Testing:** mỗi thuật toán/bất biến có unit test; mỗi node có integration test trên golden; dùng `unittest`. Không đánh dấu hoàn thành khi chưa chạy test thật. Sửa lỗi phải kèm test tái hiện.
- **Số học ảnh:** float32 tuyến tính; không clip sớm; kiểm NaN/Inf ở biên node; Lanczos3 kẹp âm khi phóng, area khi thu nhỏ. Tham số có kích thước không gian lưu theo đơn vị vật lý/chuẩn hoá theo m_p, không theo pixel (preview và final phải cho cùng hình).
- **Quy mô thay đổi:** chỉ sửa trong phạm vi task; không refactor ngoài phạm vi; không thêm tính năng ngoài `PRD.md`.

## 3. Photoshop script
1. `osascript` → `tell application id "com.adobe.Photoshop"` → `do javascript` một file JSX cố định; tham số qua file JSON UTF-8. Đường dẫn JSX/JSON truyền qua `argv` (`on run argv`), không nhúng vào chuỗi lệnh; bọc `with timeout of N seconds` (mặc định AppleEvent chỉ 120 giây).
2. Test đường dẫn tiếng Việt (NFC và NFD), dấu cách, dấu nháy.
3. `app.displayDialogs = DialogModes.NO`; lưu và trả lại preference bị đổi.
4. Chỉ thao tác document do script mở (INV-15); `try/finally` đóng mọi document đó, không lưu.
5. Script ghi `status.json` (qua file tạm + `File.rename`) chứa `nonce` của lần chạy; app xoá `status.json` cũ trước khi chạy, chỉ tin file đúng `nonce`, không tin mã thoát.
6. Timeout theo bước; quá hạn → ⛔, không kill Photoshop. Huỷ bằng file cờ; script kiểm cờ giữa các bước.
7. Quyền Automation: `NSAppleEventsUsageDescription`; launcher Swift biên dịch; lỗi -1743 → hướng dẫn cài đặt (**CTN**).
8. Không worker model nào chạy khi script Photoshop chạy (INV-09).
9. Thiếu Photoshop/script lỗi → ⛔ kèm lý do; bộ layer TIFF vẫn được giữ.
10. JSX là ES3: không có `JSON` → dùng `lib/json_es3.jsx` tự viết (không `eval`), cấm `eval`; đọc/ghi file với `encoding = "UTF-8"`.
11. Select Subject chạy chế độ Device; không xác nhận được → ⛔ (INV-10).
12. Không dùng clipboard; không đụng document/lịch sử của người dùng; Photoshop bận hoặc có hộp thoại modal → ⚠ và chờ, không xếp hàng mù.
13. Photoshop 16-bit = 15 bit + 1: so khớp giá trị với sai số ≤ 1/32768.
14. Lỗi lưu (hết đĩa) bên trong Photoshop phải được bắt trong JSX và ghi vào `status.json`.

## 4. Git safety
Dự án là git repository (nhánh `main`, khởi tạo 2026-11-22 theo O9). Không commit, không push, không merge, không tạo nhánh khi chưa được người dùng yêu cầu. Khi có repo: commit chỉ khi được yêu cầu; không commit `.venv/`, `graphify-out/`, dữ liệu job, ảnh golden gốc, `.env`; không bao giờ `push --force`; không `reset --hard`/`checkout .`/xoá nhánh khi chưa xác nhận; kiểm `git status` trước khi báo hoàn thành.

## 5. Dependency management
Ghim phiên bản trong `pyproject.toml` (`uv`, Python 3.12). Không cài package/plugin/model nếu chưa được phép ghi trong `TASKS.md`/`PROGRESS.md`. Mỗi dependency hoặc model mới: ghi lý do, giấy phép (đọc từ nguồn gốc), kích thước ước tính và kết quả duyệt vào `PROGRESS.md`. Bỏ: `diffusers`, `accelerate`, `rawpy`. Không dùng `psd-tools`/`pytoshop`. Test chỉ `unittest` + `ruff`.

## 6. Hardware (MacBook Pro M1 Pro, RAM 16 GB)
- **Tuyệt đối không quét/kiểm tra dung lượng SSD**: cấm `df`, `du`, `diskutil info`, `shutil.disk_usage`, `os.statvfs`, `get_storage_usage` và mọi cách tương tự. Giữ N job/cache bằng cách **đếm mục**, không đo dung lượng. Hết đĩa → bắt `OSError` errno 28.
- Không chạy nhiều worker/model AI nặng đồng thời (INV-09); Photoshop tính là tiến trình nặng.
- Đo bộ nhớ bằng `phys_footprint` + `torch.mps.driver_allocated_memory()` (không dùng RSS); trần worker 6 GB (có thể giảm động); tổng gồm Photoshop không vượt 16 GB.
- Chạy lệnh > 2 phút ở chế độ nền; không để tiến trình mồ côi sau khi xong việc.
- Ảnh lớn: tile/memmap; một bản float32 đầy đủ mỗi lúc.

## 7. Công cụ
| Công cụ | Quy định |
|---|---|
| **Graphify** (`~/.local/bin/graphify`) | Từ S03 khi repo lớn: `graphify explain`/`path` để định vị code đúng phạm vi thay vì quét thư mục. Không xây lại đồ thị mỗi task. Cách xây đồ thị (**CTN**) kiểm ở S03; không cài khi chưa được phép |
| **RTK** (`/opt/homebrew/bin/rtk`) | Dùng cho lệnh CLI có output dài (ví dụ `rtk git`, `rtk read`, `rtk ls`) để giảm token. Không dùng khi cần output nguyên văn (log lỗi cần chẩn đoán, hash, số đo) |
| **UI UX Pro Max** | Một lần ở S02-08 (và S07 nếu đổi lớn); không vi phạm `DESIGN.md` mục 9 |
| **Agent Desktop** (`agent-desktop` 1.3.1) | Kiểm GUI thực tế trên `.app` từ S02, kịch bản UI-01…UI-14; lưu bằng chứng vào `tests/ui/` |
| **Opus / Sonnet** | Opus: kiến trúc, thuật toán, review, quyết định PASS. Sonnet: coding chính |

Chỉ dùng công cụ khi có lợi ích cụ thể; không dùng cho việc đơn giản.

## 8. Quota và token
- Đọc tối thiểu file cần thiết; đọc phần cần dùng (offset/limit) thay vì cả file lớn.
- Không quét repository không có lý do; dùng Graphify/`grep` có phạm vi.
- Không đọc lại toàn bộ tài liệu mỗi task: chỉ `CLAUDE.md` + mục liên quan trong `TASKS.md` và file được tham chiếu.
- Không chạy công cụ hoặc kiểm thử dư thừa; chạy đúng bộ test của task + regression theo Quality Gate.
- Gộp các lệnh độc lập vào một lượt gọi.
- Báo cáo khi xong **ngắn gọn**: đã làm gì, test nào, kết quả, việc tiếp theo.
- **Không hy sinh chất lượng để tiết kiệm token**: không bỏ test bắt buộc, không bỏ soi mắt (S03/S05), không bỏ đo số liệu.

## 9. Debugging — 3-Strike Escalation
1. **Strike 1:** Sonnet tìm **nguyên nhân gốc** (không đoán), viết test tái hiện, sửa **tối thiểu**, chạy test.
2. **Strike 2:** Sonnet đưa **giả thuyết khác** (khác cách sửa lần 1), test tái hiện, dùng Graphify để định vị, sửa tối thiểu, chạy test.
3. **Strike 3:** **Opus** review kiến trúc/thuật toán và đề xuất sửa; áp dụng, chạy test.
4. Vẫn lỗi → **dừng**, báo người dùng 2 phương án kèm bằng chứng. Không lặp lại cùng cách sửa; không "sửa" bằng cách tắt test hoặc nới ngưỡng.
Ghi mỗi lần thử vào `PROGRESS.md` mục "Debug attempts" (giả thuyết, thay đổi, kết quả). Sau mỗi lần sửa phải chạy test liên quan.

## 10. Local AI
- Mọi model chạy qua `LocalModelManager` (`ARCHITECTURE.md` mục 13); không nạp model trực tiếp từ nơi khác.
- Thư mục model: `/Users/phuthanh/LLMLocalAI` (chỉ đọc). Chỉ thêm model mới khi được phép đúng model đó, sau khi đọc LICENSE gốc (D5).
- Ưu tiên trọng số `.safetensors`; transformers ≥ 4.50 từ chối `.bin` khi torch < 2.6 — không tự chuyển đổi trọng số, báo và chờ duyệt. `trust_remote_code` chỉ cho thư mục cục bộ, ghi SHA-256 các file `.py` vào provenance.
- Không tự tải model; thiếu model → ⛔ rõ lý do.
- Semaphore=1; worker thoát hẳn (xác nhận PID) trước khi nạp model sau; giải phóng khi xong node, huỷ, hoặc đóng app (SIGTERM → 10 giây → SIGKILL).
- Provenance ghi tên model + SHA-256 trọng số.

## 11. Definition of Done của một task
Code trong phạm vi · test của task xanh · regression theo Quality Gate xanh · `ruff` sạch · tài liệu liên quan cập nhật · bằng chứng (lệnh + kết quả thật) ghi vào `PROGRESS.md` · trạng thái trong `TASKS.md` đổi sang DONE **sau** khi có bằng chứng. Mọi thiếu sót ghi thành `Open issue`, không giấu.
