# DESIGN — UI/UX

Dự án **có giao diện** (ứng dụng macOS PySide6, một cửa sổ). Mọi mục dưới đây áp dụng cho `src/abs_studio/app/`. UI không chứa nghiệp vụ (xem ARCHITECTURE mục 4). Token đánh dấu "đề xuất" chưa được duyệt riêng; chốt sau rà UI UX Pro Max ở S02-08.

## 1. Design principles
1. **Một màn hình, hai ô ảnh, một nút.** Phần phức tạp nằm trong Tinh chỉnh, thu gọn mặc định.
2. **Trung thực:** mọi trạng thái có biểu tượng + chữ; cảnh báo nêu rõ lý do; không giả thành công (INV-13).
3. **Công cụ soi ảnh:** nền tối trung tính, không màu lạ làm sai cảm nhận màu ảnh; canvas là trọng tâm.
4. **Không prompt, không thuật ngữ AI** trong luồng chính. Chi tiết kỹ thuật ở tab Báo cáo.
5. **Phản hồi tức thời:** tinh chỉnh chạy trên proxy; tiến độ theo đơn vị việc thật.
6. **Bàn phím trước:** mọi thao tác chính có phím tắt và focus rõ.

## 2. Design system
### 2.1 Color tokens
Tương phản tính theo WCAG (đã tính trong phiên này cho nền `#181A1D`, `#1F2226`, `#272B30`).
| Token | Giá trị | Vai trò | Tương phản (bg / s1 / s2) |
|---|---|---|---|
| `bg` | `#181A1D` | Nền cửa sổ (đã duyệt) | — |
| `surface-1` | `#1F2226` | Panel (đề xuất) | — |
| `surface-2` | `#272B30` | Ô nhập, thẻ nổi (đề xuất) | — |
| `divider` | `#4A5058` | Đường chia trang trí, không phải đường bao control (đề xuất) | 2.14 / 1.96 / 1.75 |
| `border` | `#6E757F` | Đường bao control: ô thả ảnh, ô nhập, nút phụ (đề xuất) | 3.75 / 3.43 / 3.06 (≥ 3:1, WCAG 1.4.11) |
| `text` | `#F2F4F7` | Chữ chính | 15.8 / 14.5 / 12.9 |
| `text-2` | `#C4CAD2` | Chữ phụ | 10.6 / 9.7 / 8.6 |
| `accent` | `#7CB7FF` | Nhấn, nút chính, focus (đã duyệt) | 8.4 / 7.7 / **6.8** |
| `ok` | `#7FD99A` | ✓ thành công | 10.2 / 9.4 / 8.3 |
| `warn` | `#F5C76B` | ⚠ cảnh báo | 11.0 / 10.1 / 9.0 |
| `error` | `#FF9088` | ⛔ lỗi | 8.0 / 7.3 / **6.5** |

Ràng buộc: chữ dùng `accent` hoặc `error` **chỉ** trên `bg` và `surface-1` (≥ 7:1); trên `surface-2` chỉ dùng làm biểu tượng/viền kèm chữ `text`. Nút chính: nền `accent`, chữ `#181A1D` (8.37:1). Đường bao control dùng `border` (≥ 3:1), không dùng `divider`. Nền soi canvas (Sáng/Tối/Trung tính) tách khỏi token UI. Các tỷ lệ trên đã tính lại bằng công thức WCAG ngày 2026-11-22.
Màu ảnh trên canvas: chuyển sang profile màn hình (NFR-11); token UI là sRGB.

### 2.2 Typography
Font hệ thống macOS (SF Pro), hỗ trợ tiếng Việt đủ dấu; không nhúng font. Thang chữ (đề xuất): tiêu đề vùng 15 pt semibold; thân 13 pt regular; phụ 11 pt regular; số liệu/hash dùng chữ đơn cách (SF Mono) 11 pt. Chiều cao dòng ≥ 1.4; không cắt dấu tiếng Việt.

### 2.3 Spacing và hình dạng
Nhịp 8 px (đã duyệt): 4 (đệm chặt), 8, 16, 24, 32. Bo góc 6 px (thẻ), 4 px (nút). Vùng bấm tối thiểu 28×28 px. Đường viền 1 px.

## 3. Layout
Cửa sổ tối thiểu 1100×700; mặc định 1440×900.
| Vùng | Rộng | Nội dung |
|---|---|---|
| Trái | 280 px cố định | Ô "Ảnh cảnh", ô "Ảnh người (phông trắng)": kéo thả hoặc bấm chọn; thumbnail; kích thước, bit, ICC; dòng preflight ✓/⚠/⛔; nhãn chế độ ("Toàn thân · đứng" / "Bán thân") |
| Giữa | co giãn | Canvas; thanh công cụ (Fit/100%, nền soi Sáng/Tối/Trung tính, lớp phủ); hàng nút dưới canvas: **Tạo ảnh**, **Mở trong Photoshop**, **Lưu** |
| Phải | 320 px, thu gọn mặc định | Tinh chỉnh (6 nhóm) |
| Dưới | 32 px | Node đang chạy, tiến độ, nút Huỷ, "Offline", cảnh báo RAM |

**Responsive (desktop):** dưới 1280 px chiều rộng, panel Tinh chỉnh chuyển thành lớp phủ trượt từ phải (không đẩy canvas); cột trái giữ 280 px; canvas luôn ≥ 480 px. Không có bố cục di động/web. Hỗ trợ full-screen và đổi kích thước liên tục không vỡ bố cục.

## 4. Navigation
Một cửa sổ, không điều hướng nhiều trang. Hai tab ở vùng giữa: **Kết quả** (mặc định) và **Báo cáo** (ẩn tới khi có kết quả/lỗi). Tinh chỉnh là panel, không phải trang. Hộp thoại phụ: **Lưu** (thư mục, tên, ICC đầu ra gồm `.icc` của lab, ppi; mặc định lấy từ Cài đặt) và **Cài đặt** (⌘, — tên action/set Photoshop, thư mục xuất mặc định, số job giữ lại, ICC lab mặc định, ppi mặc định) (FR-18).
Phím tắt (đề xuất, chốt ở S02): ⌘Return Tạo · ⌘S Lưu · ⌘E Mở trong Photoshop · ⎋ Huỷ · Space (giữ) so Trước/Sau · `\` bật/tắt so Trước/Sau · ⌘0 Fit · ⌘1 100% · ⌘Z/⇧⌘Z · ⌥⌘I mở/đóng Tinh chỉnh · ⌘, Cài đặt · công cụ canvas: H Xem, F Đặt chân, O Chọn vật Trước.
**Xung đột Space:** khi một nút đang focus, Space kích hoạt nút (hành vi chuẩn macOS/Qt). Vì vậy giữ Space so Trước/Sau chỉ hoạt động khi canvas có focus; ở mọi nơi khác dùng `\`. "Trước" = ảnh người gốc trên nền soi hiện tại; "Sau" = kết quả ghép.

## 5. Components
| Component | Hành vi chính |
|---|---|
| `ImageDropSlot` | Kéo thả/bấm chọn; hiện thumbnail + metadata; trạng thái: trống, đang đọc, ✓, ⚠, ⛔ |
| `PreflightLine` | Biểu tượng + một dòng tiếng Việt; bấm để mở chi tiết trong Báo cáo |
| `ModeBadge` | Nhãn chế độ tự nhận; bấm để đổi (Toàn thân/Bán thân) |
| `ResultCanvas` | Zoom/pan, Fit/100%, so Trước/Sau, nền soi, lớp phủ (chân trời, điểm tiếp đất, viền đạo cụ/vật Trước). Ba công cụ loại trừ nhau để kéo/click không xung đột: **Xem** (mặc định; kéo = pan), **Đặt chân** (kéo điểm chân/Z), **Chọn vật Trước** (click vật thể; click trúng người → gợi ý "click vào vật, không vào người"). Cuộn hai ngón luôn pan. Zoom 100% khi chưa render đầy đủ: nhãn "Bản xem trước — chưa phải 100% thật" + nút "Render đầy đủ" |
| `PrimaryActionBar` | Tạo ảnh / Mở trong Photoshop / Lưu; tắt kèm tooltip lý do khi chưa đủ điều kiện |
| `RefinePanel` | 6 nhóm (bảng dưới); mỗi nhóm ghi "chạy lại từ <node>"; Hoàn tác/Làm lại gồm cả Giữ/Bỏ đạo cụ, đổi Trước/Sau, sửa mask |
| `SaveDialog` | Thư mục, tên, ICC đầu ra (theo ảnh người / sRGB / chọn `.icc`), ppi; trùng tên → hỏi xác nhận (INV-16) |
| `SettingsDialog` | Các mục FR-18 |
| `ProgressBar` | Node đang chạy + đơn vị thật (tile/ảnh); Huỷ; phân biệt "Đang yêu cầu huỷ…" và "Đã dừng" |
| `QaList` | ✓/⚠/⛔ kèm lý do và giá trị đo |
| `ReportTab` | s, s*, Z, r, Δv, model + hash, log; nút sao chép |
| `StatusToast` | Lỗi/ thành công ngắn, không che canvas |

**Nhóm Tinh chỉnh (chi tiết):**
| Nhóm | Điều khiển | Chạy lại từ |
|---|---|---|
| Chụp | Chế độ (Tự động/Toàn thân/Bán thân); tư thế; nhóm tuổi; **chiều cao người (m)** — để trống thì dùng mặc định kèm ⚠; máy ngang (Mắt/Cằm/Ngực/Thấp) hoặc độ cao máy chụp người (m) | J1 |
| Đặt người | Công cụ Đặt chân hoặc thanh Z (bán thân); **Độ cao máy cảnh (m)** đặt ở đầu nhóm (điều khiển chính của tỷ lệ); công tắc Ưu tiên tỷ lệ/chân trời; kéo nền tự do (vẫn bắt buộc phủ kín, kèm ⚠) | J1 |
| Lớp và đạo cụ | Giữ/Bỏ từng đạo cụ; danh sách vật Trước đã chọn; Sửa mask trong Photoshop → "Xong sửa mask" / "Huỷ sửa" | P5 hoặc J2 |
| Màu | Mức khớp trắng D, bù phơi sáng, haze, light wrap | J3 |
| Bóng | Độ đậm, độ mềm; hướng và độ cao nguồn sáng ghi chú "MVP: chỉ dùng cho kiểm tra hướng sáng, chưa tạo bóng đổ" | J4 |
| Quang học | Mờ nền (tắt/bật, độ mở), grain | J5 |

## 6. Interaction
Tạo ảnh chạy nền; UI không khoá trừ lúc render đầy đủ. Mọi thay đổi Tinh chỉnh → chạy lại từ node phù hợp trên proxy; kéo thanh trượt chỉ chạy lại khi thả hoặc sau debounce (**CTN**, chốt ở S05). "Sửa mask trong Photoshop": mở bản chuẩn hoá + mask trong Photoshop, hiển thị "Đang sửa mask trong Photoshop — lưu xong rồi bấm Xong sửa mask"; app không tự theo dõi file (`ARCHITECTURE.md` mục 11). Đổi ảnh hoặc bấm Tạo khi đang chạy: huỷ lần chạy cũ, kết quả cũ không bao giờ hiện đè kết quả mới. Mở app lần hai: đưa cửa sổ đang có lên trước. Đóng app khi đang chạy: hỏi xác nhận, rồi dừng sạch tiến trình con. Preflight cảnh báo sớm (trước khi Tạo): nền sẽ phóng > 1.5×, cảnh nắng gắt (sau S5), đang dùng chiều cao mặc định.

## 7. States
| Trạng thái | Hiển thị |
|---|---|
| Empty | Hướng dẫn thả 2 ảnh; nút Tạo tắt |
| Chưa đủ điều kiện | Nút Tạo tắt, tooltip ghi lý do (thiếu ảnh nào, preflight ⛔ nào) |
| Loading | Tên node + tiến độ thật; skeleton trên canvas; Photoshop: "Đang chờ Photoshop" + thời gian còn lại trước timeout |
| Cancelling | "Đang yêu cầu huỷ…" → "Đã dừng" khi xác nhận mọi PID thoát |
| Error | Một dòng tiếng Việt + hành động gợi ý; không traceback; chi tiết ở Báo cáo |
| Success | ✓ kèm danh sách cảnh báo QA; Mở trong Photoshop và Lưu được bật |
| Warning RAM | Thanh dưới hiện cảnh báo khi Photoshop chiếm nhiều bộ nhớ và mời thoát Photoshop |

## 8. Accessibility
- Thao tác toàn bộ bằng bàn phím; thứ tự Tab theo bố cục (trái → giữa → dưới → phải); focus ring `accent` 2 px.
- Tương phản chữ ≥ 7:1 theo mục 2.1; không chỉ dùng màu để báo trạng thái.
- Đặt `accessibleName`/`accessibleDescription` cho mọi control (VoiceOver); trạng thái đọc được bằng lời.
- Tôn trọng cỡ chữ hệ thống ở mức khả thi của Qt (**CTN**, kiểm S02); giảm chuyển động: không animation trang trí.
- Kiểm: test offscreen đọc thuộc tính accessible, công cụ đo tương phản, duyệt bàn phím bằng Agent Desktop.

## 9. UI UX Pro Max guidelines
- Dùng **một lần ở S02-08** để rà bố cục và tương phản của khung giao diện; thêm một lần ở S07 trước phát hành nếu có thay đổi lớn.
- Đầu vào: mục 1–8 của tài liệu này. Đầu ra: danh sách đề xuất ghi vào `PROGRESS.md` (chấp nhận/từ chối kèm lý do).
- Đề xuất của công cụ **không** được vi phạm: token đã duyệt (`#181A1D`, `#7CB7FF`, nhịp 8 px, tương phản ≥ 7:1), nguyên tắc 1 màn hình/2 ô ảnh/1 nút, bất biến INV, hay thêm tính năng ngoài MVP.
- Không dùng công cụ cho từng widget nhỏ; chỉ khi có lợi ích cụ thể.

## 10. Agent Desktop UI test scenarios
Công cụ: `agent-desktop` 1.3.1 (đã cài). Chạy trên bản `.app` thật từ S02; mỗi kịch bản lưu ảnh chụp + kết quả vào `tests/ui/`. Cần quyền Accessibility/Screen Recording cho công cụ (CTN, kiểm lần đầu).
| ID | Kịch bản | Kết quả mong đợi |
|---|---|---|
| UI-01 | Mở app lần đầu | Trạng thái Empty; nút Tạo tắt kèm tooltip lý do |
| UI-02 | Thả ảnh cảnh hợp lệ | Thumbnail + metadata + dòng preflight ✓ |
| UI-03 | Thả ảnh người toàn thân | Nhãn "Toàn thân · …"; nút Tạo bật khi đủ 2 ảnh |
| UI-04 | Thả file không phải ảnh / ảnh hỏng | ⛔ một dòng tiếng Việt, không traceback |
| UI-05 | Đổi chế độ Toàn thân ↔ Bán thân | Nhãn đổi; kết quả đánh dấu cần chạy lại từ J1 |
| UI-06 | Nhấn Tạo, theo dõi tiến độ | Hiện node + đơn vị thật; không treo UI |
| UI-07 | Nhấn Huỷ giữa chừng | "Đang yêu cầu huỷ…" → "Đã dừng"; 0 tiến trình con sót |
| UI-08 | Hoàn tất → so Trước/Sau (Space khi canvas focus; `\` khi một nút đang focus) | Canvas đổi đúng khi giữ/thả Space; Space không kích hoạt nút đang focus ngoài ý muốn; `\` hoạt động mọi nơi |
| UI-09 | Mở Tinh chỉnh, đổi một tham số màu | Chạy lại từ J3 trên proxy, phản hồi nhanh |
| UI-10 | Mở trong Photoshop | "Đang chờ Photoshop"; PSD/PSB mở đúng; lỗi quyền → hướng dẫn -1743 |
| UI-11 | Lưu qua hộp thoại (chọn thư mục, ICC lab, ppi); mở Cài đặt (⌘,) | TIFF16 + JPEG tạo ra đúng thư mục, ngoài thư mục job; ICC/ppi đúng lựa chọn; không ghi đè khi trùng tên mà chưa xác nhận; Cài đặt lưu và áp dụng |
| UI-12 | Điều hướng chỉ bằng bàn phím | Hoàn tất UJ-1 không dùng chuột |
| UI-13 | Đổi kích thước cửa sổ về 1100 px | Panel Tinh chỉnh thành lớp phủ; không vỡ bố cục |
| UI-14 | Đóng app khi đang chạy | Hỏi xác nhận; thoát sạch |

## 11. Visual quality acceptance criteria
- VQ-01 Mọi trạng thái mục 7 có ảnh chụp kiểm và đúng token mục 2.1.
- VQ-02 Chữ chính/phụ đạt ≥ 7:1, đường bao control ≥ 3:1 (đo bằng công cụ); biểu tượng trạng thái đi kèm chữ.
- VQ-03 Không cắt hoặc mất dấu tiếng Việt ở mọi cỡ cửa sổ hợp lệ (1100×700 trở lên).
- VQ-04 Căn lề và khoảng cách theo bội số 8 px (kiểm bằng rà mắt + kiểm tra layout trong test).
- VQ-05 Focus ring hiển thị trên mọi control tương tác.
- VQ-06 Canvas không đổi màu cảm nhận của ảnh (không lớp phủ màu lên ảnh khi không bật lớp phủ; ảnh thử có màu ngoài sRGB hiển thị đúng trên màn hình P3).
- VQ-07 Tất cả kịch bản UI-01…UI-14 chạy PASS trên bản `.app` ở S07.
