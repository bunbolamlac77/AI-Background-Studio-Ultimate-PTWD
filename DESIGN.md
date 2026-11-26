# DESIGN — AI Background Studio Ultimate

**Nền tảng giao diện:** PySide6 (Qt6 Native macOS) · **Tài liệu liên kết:** [PRD.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/PRD.md) · [ARCHITECTURE.md](file:///Users/phuthanh/APP_CaNhan/AI%20Background%20Studio%20Ultimate/ARCHITECTURE.md)  
**Modules chịu trách nhiệm:** `src/studio_compositor/ui/main_window.py`, `src/studio_compositor/ui/canvas_view.py`, `src/studio_compositor/main.py`  

---

## 1. Design Principles

1. **Một Tab Duy Nhất (Zero-Tab Flat Darkroom):** Mọi thao tác từ nhận ảnh, ghép AI, điều chỉnh ánh sáng/nét và đưa sang Photoshop diễn ra trên đúng 1 màn hình duy nhất; tuyệt đối không dùng `QTabWidget`, không chia menu phụ rườm rà.
2. **Không Gian Trung Tính Tuyệt Đối:** Toàn bộ nền giao diện dùng tông xám trung tính không ám xanh/vàng để mắt nhiếp ảnh gia đánh giá chuẩn sắc độ da và cân bằng trắng `sRGB` của ảnh.
3. **Ưu Tiên Tối Đa Khung Ảnh (Canvas-First ≥ 78%):** Cột điều khiển cố định gọn bên trái (`280 px`), dành trọn vùng trung tâm cho `DarkroomCanvas` soi chi tiết tóc tơ và vải voan ở mức phóng `100%–400%`.
4. **Phản Hồi Tức Thì & Minh Bạch Tài Nguyên:** Kéo thanh trượt hậu kỳ phải mượt (`≤ 100 ms`, preview tính ở độ phân giải khung nhìn; full-res chỉ khi lưu/xuất), luôn hiển thị RAM và chế độ hoà sáng (`Local` / `Gemini`) trên thanh tiêu đề; chế độ Gemini luôn hỏi xác nhận chi phí trước mỗi lần gọi.

---

## 2. Design System

- **Phong cách:** Native macOS Pro Darkroom Studio (lấy chuẩn mật độ thông tin gọn gàng của ứng dụng chỉnh ảnh chuyên nghiệp).
- **Biểu tượng (Icons):** Sử dụng SVG nét mảnh (`stroke-width: 1.5px`, màu đồng bộ `#F4F4F5` / `#A1A1AA`); nghiêm cấm dùng emoji thay thế icon giao diện.
- **Tích hợp QSS:** Toàn bộ token màu, bo góc và trạng thái focus định nghĩa tập trung trong bảng style QSS của `main_window.py`, không gắn mã màu cứng rải rác trong widget con.

---

## 3. Color Tokens

| Semantic Token | Giá trị Hex | Vai trò áp dụng | Độ tương phản (WCAG AA) |
| :--- | :--- | :--- | :--- |
| `--bg-canvas` | `#141416` | Nền vùng hiển thị ảnh `DarkroomCanvas` | Trung tính hoàn toàn |
| `--bg-panel` | `#18181B` | Nền cột điều khiển trái và thanh trên/dưới | Trung tính hoàn toàn |
| `--bg-surface` | `#27272A` | Nền card kéo thả ảnh, ô thông số, nút phụ | Tách lớp rõ từ `#18181B` |
| `--bg-surface-hover` | `#323236` | Trạng thái hover của card và nút phụ | Rõ khi di chuột |
| `--border-subtle` | `#3F3F46` | Viền `1px` phân cách panel và drop zone | `1px solid` |
| `--text-primary` | `#F4F4F5` | Nhãn chính, tiêu đề, giá trị phần trăm slider | `~15.6:1` trên `#18181B` |
| `--text-secondary` | `#A1A1AA` | Nhãn phụ, chú thích phím tắt, thông số toạ độ | `~6.8:1` trên `#18181B` |
| `--accent-primary` | `#2563EB` | Nút hành động chính `GHÉP ẢNH AI` & thanh slider | `≥ 4.5:1` với chữ trắng `#FFFFFF` |
| `--accent-focus` | `#60A5FA` | Viền focus bàn phím `2px` | Nổi bật rõ ràng |
| `--status-ok` | `#22C55E` | Pill `Hoà sáng: Local` (offline) và RAM bình thường | Kèm chữ nhãn rõ ràng |
| `--status-warn` | `#F59E0B` | Pill `Hoà sáng: Gemini` (có gọi mạng, tốn phí) · cảnh báo căn ảnh oracle bị loại | Kèm biểu tượng cảnh báo + chữ |
| `--status-danger` | `#EF4444` | Trạng thái `BLOCKED` vượt ngưỡng RAM hoặc lỗi worker | Kèm thông báo 1 dòng tiếng Việt |

---

## 4. Typography

- **Font giao diện:** Hệ thống macOS chuẩn `SF Pro Text` / `SF Pro Display` (`-apple-system`, fallback `Helvetica Neue`).
- **Font số liệu & toạ độ:** `SF Mono` với thuộc tính `tabular-nums` cho thông số RAM (`1.2 / 16.0 GB`), phần trăm thanh trượt (`85%`), thời gian xử lý (`21.4s`) và toạ độ `M_place` để số không bị nhảy ngang khi cập nhật.

| Cấp độ chữ | Kích thước | Trọng lượng | Line-height | Áp dụng |
| :--- | :--- | :--- | :--- | :--- |
| **App Header** | `14px` | SemiBold (`600`) | `1.3` | Tên ứng dụng trên Top Bar |
| **Section Title** | `12px` (Uppercase, tracking `0.06em`) | SemiBold (`600`) | `1.3` | `1. ĐẦU VÀO`, `2. TINH CHỈNH TỨC THÌ`, `3. XUẤT HẬU KỲ` |
| **Control / Button** | `13px` | Medium (`500`) / SemiBold (`600`) | `1.4` | Nút bấm, nhãn thanh trượt, tên file ảnh |
| **Status / Hint** | `12px` | Regular (`400`) | `1.4` | Thanh trạng thái dưới cùng, badge RAM/Offline (không dùng chữ `< 12px`) |

---

## 5. Spacing

- **Đơn vị cơ sở:** Hệ lưới `4px`.
- **Padding bên trong panel điều khiển:** `16px`.
- **Khoảng cách giữa các nhóm chức năng:** `16px` (có đường kẻ phân tách `--border-subtle` `1px`).
- **Khoảng cách giữa các thành phần trong cùng nhóm:** `8px` (`12px` giữa các thanh trượt).
- **Bo góc:** `8px` cho card/nút chính; `6px` cho nút phụ và hộp xem trước nhỏ; `999px` cho status pill.

---

## 6. Layout

Giao diện chỉ có **1 cửa sổ duy nhất (`MainWindow`, không có `QTabWidget`)**:

```text
+--------------------------------------------------------------------------------------------------+
|  AI Background Studio Ultimate              [RAM: 1.2/16 GB] [Hoà sáng: Local | Gemini]          |  <- Top Bar (40px)
+----------------------------+---------------------------------------------------------------------+
| 1. ĐẦU VÀO                 |  [Zoom: 100%]  [Giữ Space: Trước/Sau]  [Chỉnh vị trí]             |  <- Canvas Toolbar (36px)
| +------------------------+ |                                                                     |
| | [Thumb] Ảnh Nền        | |                                                                     |
| |  sen_concept.jpg       | |                                                                     |
| +------------------------+ |                     KHUNG CANVAS HIỂN THỊ 4K                        |
| +------------------------+ |                        (DarkroomCanvas)                             |
| | [Thumb] Mẫu Phông Trắng| |                                                                     |
| |  mau_voan_hong.jpg     | |            - Cuộn chuột: Phóng 25% -> 400%                          |
| +------------------------+ |            - Kéo chuột giữa / Space+kéo: Pan ảnh                    |
|                            |            - Khi bật [Chỉnh vị trí]: hiện khung hộp M_place         |
| [   GHÉP ẢNH AI (⌘R)    ] |              cho phép kéo vị trí & kéo góc đổi tỉ lệ                |
|                            |                                                                     |
| 2. TINH CHỈNH TỨC THÌ      |  [Chọn vùng voan] (M3)                                              |
| Cường độ Hoà Sáng   [ 85%] |                                                                     |
| [=========O--------------] |                                                                     |
| Độ Bóng Mặt Sàn     [ 70%] |                                                                     |
| [=======O----------------] |                                                                     |
| Độ Giữ Nét Gốc      [100%] |                                                                     |
| [=======================O] |                                                                     |
| Độ Trong Voan (M3)  [ 60%] |                                                                     |
| Phản Chiếu (M3)     [  0%] |                                                                     |
|                            |                                                                     |
| 3. XUẤT HẬU KỲ             |                                                                     |
| [    Lưu Ảnh 4K (⌘S)    ] |                                                                     |
| [ Đưa vào Photoshop (⌘P) ] |                                                                     |
+----------------------------+---------------------------------------------------------------------+
| Trạng thái: Sẵn sàng · Kéo thả 2 ảnh để bắt đầu                                                 |  <- Status Bar (32px)
+--------------------------------------------------------------------------------------------------+
```

- **Kích thước cửa sổ tối thiểu:** `1120 × 720 px` (tối ưu mặc định `1440 × 900 px`).
- **Tỉ lệ vùng:** Cột trái cố định `280 px`; Canvas trung tâm chiếm phần còn lại (`≥ 78%` chiều ngang ở `1440 px`, không thanh cuộn ngang).

---

## 7. Components

1. **`ImageDropCard` (×2 — Nền & Mẫu phông trắng):** Vùng kéo thả kích thước `248 × 84 px`, click mở hộp thoại chọn ảnh (`JPG/PNG/TIFF`), hiển thị thumbnail tỉ lệ gốc, tên file (rút gọn giữa nếu dài kèm tooltip đầy đủ) và kích thước gốc (`px`).
2. **`PrimaryActionButton` (`GHÉP ẢNH AI (⌘R)`):** Chiều cao `40 px`, toàn chiều rộng panel (`248 px`), vô hiệu hoá rõ ràng khi thiếu 1 trong 2 ảnh hoặc đang ở trạng thái `BLOCKED`.
3. **`InstantSliderRow` (×3 ở M2, ×5 ở M3):** Gồm nhãn tiếng Việt, ô số `%` monospace canh phải và thanh trượt ngang `QSlider` chiều cao vùng chạm `28 px`; double-click nhãn trả về mặc định (`85%` / `70%` / `100%` / `60%` / `0%`). Ở M1 chỉ có thanh "Độ Bóng Mặt Sàn" điều khiển bóng AO.
4. **`DarkroomCanvas` (`canvas_view.py`):** `QGraphicsView` tăng tốc dựng hình, hiển thị nền kẻ caro tối mờ khi xem alpha, hỗ trợ giữ `Space` chuyển tức thì giữa ảnh trước/sau khi hoà sáng, và lớp phủ khung bao `PlacementOverlayItem` khi bật `[Chỉnh vị trí]`.
5. **`StatusPills` (Top Bar):** `RamPill` (`RAM hệ thống / 16 GB`, đổi màu khi memory pressure `≥ WARN`), `RelightToggle` (`Local` mặc định / `Gemini` — bật Gemini hiện hộp xác nhận: chi phí ước tính lần này + tổng hôm nay + trần ngày).
6. **`ExportActionBar`:** Gồm `Lưu Ảnh 4K (⌘S)` (lưu `.jpg`/`.png`/`.tif` chuẩn `sRGB`) và `Đưa vào Photoshop (⌘P)` (nút phụ nổi bật chỉ bật khi đã có kết quả ghép và `MemoryGovernor.active_workers == 0`).

---

## 8. Navigation

- **Zero-Tab Flat Workspace:** Không có chuyển trang, không có drawer ẩn, toàn bộ chức năng nhìn thấy ngay lần đầu mở app.
- **Bảng phím tắt tiêu chuẩn macOS:**
  - `⌘R`: Chạy `Ghép Ảnh AI` (hoặc `Cập nhật Ánh Sáng` khi vừa chỉnh vị trí).
  - `Giữ Space`: Xem ảnh gốc/chưa hoà sáng (Trước) ↔ Nhả `Space`: Xem ảnh đã ghép (Sau).
  - `⌘0`: Vừa khít màn hình (`Fit to View`) · `⌘1`: Phóng `100%` kiểm tra độ nét từng pixel.
  - `⌘S`: Lưu ảnh 4K `sRGB` · `⌘P`: Xuất `.psd` 3 Layer và mở trong Adobe Photoshop 2027.
  - `Esc`: Thoát chế độ `[Chỉnh vị trí]` (hoàn tác khung kéo chưa áp dụng).

---

## 9. Interaction

- Kéo thả trực tiếp file ảnh từ Finder vào 2 ô bên trái hoặc thả thẳng ảnh hợp lệ lên ô tương ứng.
- Kéo bất kỳ thanh trượt nào trong nhóm `2. TINH CHỈNH TỨC THÌ`: gọi `core/quotient.render_preview()` trên proxy cỡ khung nhìn của `CompositeCache`, cập nhật pixmap Canvas `≤ 100 ms`; full-res chỉ tính khi `⌘S`/`⌘P`.
- Khi bật `[Chỉnh vị trí]`: khung hộp chữ nhật màu `#3B82F6` quanh chủ thể cho phép kéo `(x, y)` và kéo góc đổi tỉ lệ (giữ tỉ lệ khung). Mặc định bật "Khoá phối cảnh": kéo dọc thì tỉ lệ tự đổi theo công thức khớp chân trời (`PROJECT_SPECIFICATION.md` P3). Sau đó nút chính đổi thành **`Cập nhật Ánh Sáng (⌘R)`**, chỉ chạy lại P4 (không tách nền lại).
- `[Chọn vùng voan]` (M3): click 1 điểm lên váy → SAM 2.1 tô vùng voan (viền nhấp nháy) → kéo "Độ Trong Voan".

---

## 10. Loading / Empty / Error / Success States

| Trạng thái | Biểu hiện giao diện bắt buộc |
| :--- | :--- |
| **Empty (Khởi động)** | Canvas hiển thị khung hướng dẫn 2 bước tối giản (chưa có ảnh); 3 thanh trượt và 2 nút xuất ở trạng thái disabled (`opacity 0.45`). |
| **Loading (Đang ghép AI)** | Thanh tiến trình mảnh ngay trên Status Bar dưới cùng hiển thị chính xác bước đang chạy theo thứ tự (`1/5 Tách chủ thể` → `2/5 Tinh viền` → `3/5 Đặt vị trí` → `4/5 Upscale nền` → `5/5 Hoà sáng`; bước nào bỏ qua thì ghi `bỏ qua`), khoá nút `Ghép` và 2 nút `Xuất`, hiện nút `Huỷ` thu hồi worker an toàn. |
| **Success (Hoàn tất)** | Hiện ảnh 4K trên Canvas, bật cả 3 thanh trượt và 2 nút xuất, Status Bar hiện thời gian xử lý + toạ độ đặt mẫu `(x, y, scale)` + xác nhận `0 worker AI đang chạy`. |
| **Error / Memory Blocked** | Viền Status Bar chuyển đỏ `--status-danger` kèm thông báo 1 dòng tiếng Việt rõ nguyên nhân và hành động (ví dụ: `"RAM đang bị áp lực — hãy đóng bớt file trong Photoshop rồi bấm Ghép lại."`, `"Gemini vượt trần chi phí hôm nay — đã dùng hoà sáng Local."`, `"Ảnh hoà sáng bị lệch hình học > 3 px — giữ kết quả chưa hoà sáng."`), không bao giờ treo trắng hoặc crash app. |

---

## 11. Accessibility

- Mọi văn bản và icon điều khiển đạt độ tương phản tối thiểu `4.5:1` trên nền `#18181B` / `#27272A`.
- Toàn bộ nút bấm, drop card và thanh trượt hỗ trợ điều hướng phím `Tab` / mũi tên với focus ring `2px solid #60A5FA`.
- Mọi vùng tương tác chính cao từ `36 px` đến `44 px`, khoảng cách tối thiểu `8 px`.
- Không dùng màu đơn lẻ để báo trạng thái: `RamPill`, `RelightToggle` và lỗi luôn đi kèm cả màu, biểu tượng SVG hình học phân biệt và văn bản tiếng Việt.

---

## 12. Responsive Behavior

- Khi thu hẹp cửa sổ về kích thước tối thiểu `1120 × 720 px`, cột trái giữ nguyên `280 px` không bị cắt chữ; Canvas tự co giãn theo tỉ lệ và cập nhật độ phân giải dựng ảnh theo `devicePixelRatio()` của màn hình Retina macOS.
- Khi kéo giãn ra màn hình ngoài `2560×1440` hoặc `4K`, chỉ có `DarkroomCanvas` mở rộng giữ nguyên tỉ lệ hiển thị tối đa cho ảnh 4K.

---

## 13. UI UX Pro Max Guidelines

- Kích hoạt kỹ năng **`UI UX Pro Max`** ở **`M1-06`** (UI tối thiểu) và **`M2-02`** (thanh trượt) trước khi viết QSS và widget PySide6.
- Chạy truy vấn theo hợp đồng ưu tiên:
  1. Accessibility & Interaction (`--domain ux`) cho dark-mode image editor, slider feedback và keyboard shortcuts.
  2. Color & Typography (`--domain color`, `--domain typography`) xác nhận bảng Darkroom trung tính `#18181B`/`#27272A`.
- Không lưu hay áp dụng khuyến nghị chưa kiểm chứng tương phản trên thực tế PySide6 macOS.

---

## 14. Agent Desktop UI Test Scenarios

Sử dụng **`Agent Desktop`** kiểm thử ứng dụng thật trên macOS ở **`M3-04`** (DT-05 có thể chạy sớm ở `M1-05`) theo 5 kịch bản bắt buộc:

| Mã Test | Kịch bản kiểm thử thực tế trên macOS | Kết quả kỳ vọng |
| :--- | :--- | :--- |
| **`DT-01`** | Khởi chạy app ở `1120×720` và `1440×900` | Chỉ có đúng 1 màn hình (0 tab phụ), đủ chữ không cắt xén, hiển thị `RAM` và `Hoà sáng: Local`. |
| **`DT-02`** | Chọn cặp ảnh Đầm Sen (Nền sen trống + Mẫu váy voan hồng nền trắng) và bấm `⌘R` | Các bước chạy tuần tự; chân mẫu nằm trên sàn đúng phối cảnh (gần đáy khung như ảnh ghép tay), có bóng tiếp xúc. |
| **`DT-03`** | Kéo các thanh trượt và giữ `Space`; chọn vùng voan rồi kéo "Độ Trong Voan" | Canvas cập nhật `≤ 100 ms`, không chạy lại worker AI (trừ SAM khi click voan); `Space` chuyển Trước/Sau đúng; voan nhìn xuyên thấy nền. |
| **`DT-04`** | Bật `[Chỉnh vị trí]`, kéo khung xuống `50 px` và bấm `Cập nhật Ánh Sáng` | Tỉ lệ tự đổi theo khoá phối cảnh; chỉ chạy lại P4; bóng/hoà sáng cập nhật theo vị trí mới. |
| **`DT-05`** | Bấm `Đưa vào Photoshop (⌘P)` | Kiểm tra `ps`/`Governor` xác nhận `0` worker AI còn sống; **Adobe Photoshop 2027** mở lên file `.psd` có đúng 3 Layer và Layer 3 kèm Mask đen sẵn sàng tô cọ. |

---

## 15. Visual Quality Acceptance Criteria

1. Không gian UI hoàn toàn trung tính (độ lệch kênh R-G-B của nền `#18181B`/`#27272A`/`#141416` ≤ `3` đơn vị), không ám màu làm sai mắt khi chỉnh ảnh.
2. Ảnh trên `DarkroomCanvas` sắc nét đúng độ phân giải Retina HiDPI, không răng cưa khi phóng `100%`–`400%`.
3. Không có lỗi cắt chữ, chồng lấn widget hay thanh cuộn ngang thừa ở kích thước cửa sổ `1120 × 720 px`.
4. Thanh trượt kéo liên tục không gây nhấp nháy khung hình hoặc đóng băng con trỏ chuột.
