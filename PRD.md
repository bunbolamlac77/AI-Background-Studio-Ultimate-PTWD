# PRD — AI Background Studio Ultimate

Trạng thái: kế hoạch đã duyệt 2026-11-22 ("Duyệt, theo đề xuất"). Nguồn thuật toán chi tiết: `Đặc tả kỹ thuật — AI Background Studio v2 (toàn thân + bán thân).md` (v2 là nguồn chuẩn duy nhất; bản 1-nút lưu trữ, không dùng). Các điểm v2 sai hoặc thiếu đã được đính chính ở `ARCHITECTURE.md` mục 14; mục 14 thắng v2 khi mâu thuẫn.
Ký hiệu **CTN** = cần thực nghiệm, chưa đo; ngưỡng CTN được chốt ở S00b dựa trên số đo S00a. Mã node (P1–P6, S1–S5, J1–J7) định nghĩa trong `ARCHITECTURE.md`.

## 1. Product overview
Ứng dụng macOS chạy 100% offline. Người dùng thả **1 ảnh người chụp phông trắng** (toàn thân hoặc bán thân) và **1 ảnh cảnh thật không có người**, nhấn **Tạo** để nhận ảnh ghép chân thật, nhấn **Mở trong Photoshop** để nhận PSD/PSB nhiều layer. Người giữ độ phân giải gốc 1:1; chỉ nền được biến đổi. Không có pixel nào do mô hình sinh vẽ ra: AI chỉ dùng để đo (tách, độ sâu, phát hiện). Chất lượng là ưu tiên duy nhất; thời gian xử lý không giới hạn.

## 2. Mục tiêu và phạm vi
**Mục tiêu:** ảnh ghép không bị lộ ở 5 yếu tố: viền, ánh sáng–màu, tiếp đất, phối cảnh–tỷ lệ, kết cấu quang học; đủ chất lượng in (TIFF 16-bit + ICC).
**Phạm vi MVP và P1:** mục 7. **Ngoài phạm vi:** mục 10.

## 3. Đối tượng sử dụng
Một người dùng duy nhất: chủ dự án, nhiếp ảnh/hậu kỳ ảnh in, quen Photoshop. Dùng cá nhân, không thương mại (O1 trả lời 2026-11-23); vẫn ưu tiên model giấy phép sạch để mở đường thương mại sau. Máy: MacBook Pro M1 Pro, 16 GB.

## 4. User journeys
| ID | Hành trình | Các bước |
|---|---|---|
| UJ-1 | Ghép chuẩn (đường chính) | Thả ảnh cảnh → thả ảnh người → xem preflight ✓/⚠/⛔ và chế độ tự nhận → **Tạo ảnh** → xem canvas (Space so Trước/Sau) → **Lưu** (TIFF16 + JPEG) |
| UJ-2 | Chỉnh tinh | Sau khi Tạo: mở Tinh chỉnh → đổi vị trí/scale/màu/bóng/mờ nền → xem lại trên proxy → Lưu |
| UJ-3 | Chỉnh trong Photoshop | **Mở trong Photoshop** → nhận PSD/PSB 16-bit nhiều layer → tự grade/lấy lại vùng gốc từ layer ảnh gốc |
| UJ-4 | Sửa mask | Tinh chỉnh → Sửa mask trong Photoshop → lưu trong Photoshop → app đọc lại và chạy lại từ P5 |
| UJ-5 | Vật thể Trước | Click vật thể trong ảnh cảnh → app đưa lên lớp Trước (SAM theo điểm click + ViTMatte) |

## 5. Use cases
| ID | Use case | Kết quả mong đợi |
|---|---|---|
| UC-01 | Toàn thân đứng trên sàn cảnh | Tiếp đất đúng, tỷ lệ theo hình học metric, có bóng tiếp xúc + AO |
| UC-02 | Ngồi/quỳ, có đạo cụ (ghế, bàn) | Đạo cụ được bù vào mask; điểm tiếp đất gồm chân đạo cụ |
| UC-03 | Bán thân | Z chọn trong khoảng khả thi; không có bóng sàn; DOF mặc định bật |
| UC-04 | Không có Photoshop hoặc script lỗi | ⛔ kèm lý do; mask dự phòng BiRefNet (D3); bộ layer TIFF vẫn được giữ |
| UC-05 | Cảnh không có sàn/chân trời | ⚠ "không xác định được chân trời"; chỉ ràng buộc phủ kín canvas; đặt thủ công |
| UC-06 | Hai ảnh lệch độ cao máy/hướng sáng | Chỉ số tương thích ⚠/⚠ đỏ; vẫn cho Tạo; không giả khắc phục |
| UC-07 | Hủy giữa chừng / crash / đóng app | Tiến trình dừng sạch (0 PID sót); mở lại tiếp tục từ checkpoint |
| UC-08 | Phông cháy sáng hoặc input 8-bit/JPEG 4:2:0 | Preflight ⚠; nhánh xử lý riêng, không im lặng giảm chất lượng |

## 6. Functional requirements
Mỗi FR trỏ tới node (ARCHITECTURE) và task (TASKS, mục "Truy vết").

| ID | Yêu cầu | Node |
|---|---|---|
| FR-01 | Nhập 2 ảnh (JPEG, PNG, TIFF 8/16-bit, HEIC); decode 16-bit không qua Pillow cho ảnh > 8-bit (`ARCHITECTURE.md` mục 1.1), áp orientation đúng một lần (EXIF/TIFF tag; HEIC theo `irot/imir`), xác định màu nguồn theo thứ tự ICC → nclx/CICP → chunk PNG → mặc định sRGB kèm ⚠; preflight phông (clip, độ đều); ảnh người có kênh alpha thật → ⛔; vượt kích thước tối đa (chốt S00-13) → ⛔; `s_cover > 1.5` → ⚠ | P1, S1 |
| FR-02 | Nhận diện số người, mặt, pose, chế độ toàn thân/bán thân, tư thế; người dùng đổi được; ảnh người > 1 người → ⛔ (D7); ảnh cảnh có người → ⚠ | P2, S1 |
| FR-03 | Mask người từ Photoshop (Select Subject **chế độ Device** + Refine Hair, Output = Layer Mask); Photoshop đặt xử lý Cloud mà không ép được → ⛔; dự phòng BiRefNet khi Photoshop không khả dụng | P4 |
| FR-04 | Ước lượng phông B(x,y) và bù đạo cụ bị Select Subject bỏ sót; click Giữ/Bỏ từng đạo cụ | P3, P5 |
| FR-05 | Giải α, F, khử viền trắng; xử lý đồ trắng/tóc sáng, phông clip, chroma 4:2:0 | P6 |
| FR-06 | Phân tích cảnh: depth metric, tiêu cự, mặt phẳng sàn, chân trời; màu nguồn sáng, mức sáng, haze, nhiễu/độ nét | S2, S3, S5 |
| FR-07 | Đặt người tự động theo hình học metric (toàn thân: từ điểm chạm sàn; bán thân: Z khả thi); chiều cao người do người dùng nhập (mặc định 1.65 m kèm ⚠); "Độ cao máy cảnh" sửa được và hiển thị rõ; chỉ số tương thích (s, s*, Z, r, Δv); kéo chân/Z chỉnh tay; xoay bù roll chỉ áp lên nền; nền luôn phủ kín canvas (`ARCHITECTURE.md` 14.1) | J1 |
| FR-08 | Click vật thể cảnh để đổi Trước/Sau (SAM: embedding tính sẵn S4a + decoder theo điểm click S4b, rồi ViTMatte); vật Trước không che vùng mắt–mũi–miệng khi chưa cho phép | S4a, S4b, J2 |
| FR-09 | Hòa hợp ánh sáng–màu: CAT16, phơi sáng, haze, light wrap; chỉ phép toàn cục/trơn trên người | J3 |
| FR-10 | Bóng tiếp xúc + AO (toàn thân); bán thân: bóng mềm lên bề mặt phía sau khi cách < 1.5 m | J4 |
| FR-11 | Resample nền (Lanczos3/area), DOF tuỳ chọn chuẩn hoá alpha, grain khớp đường cong nhiễu | J5 |
| FR-12 | Ghép tuyến tính + QA ✓/⚠/⛔ | J6 |
| FR-13 | Lưu qua hộp thoại (chọn thư mục, tên, ICC đầu ra gồm `.icc` của lab, ppi): TIFF16 + ICC (tag 34675) + ppi, JPEG sRGB q95 4:4:4 có dither, `provenance.json`, thư mục layer TIFF + `layers.json`; nén mềm vùng sáng > 1.0 giống nhau ở mọi đầu ra; file xuất nằm ngoài thư mục job | J7 |
| FR-14 | Xuất PSD 16-bit 8 layer cốt lõi do chính Photoshop dựng qua script; tự chuyển PSB khi > 1.8 GB hoặc cạnh > 30000 px | J7 |
| FR-15 | Panel Tinh chỉnh 6 nhóm, chạy lại từ node bị ảnh hưởng trên proxy ≤ 1536 px, ⌘Z/⇧⌘Z cho mọi tham số **và** thao tác Giữ/Bỏ đạo cụ, đổi Trước/Sau, sửa mask (lịch sử hoàn tác lưu trong job, còn sau khi mở lại); nút "Render đầy đủ" | J1–J6, UI |
| FR-16 | Huỷ, tiếp tục từ checkpoint, cache nhánh người/cảnh theo hash, dọn job cũ vào Thùng rác (không bao giờ đụng file đã xuất); chỉ một phiên bản app chạy | scheduler, storage |
| FR-17 | Báo cáo: QA, cảnh báo tương thích, model + hash, log; mọi lỗi một dòng tiếng Việt | UI, provenance |
| FR-18 | Cài đặt tối thiểu: tên action/set Photoshop, thư mục xuất mặc định, số job giữ lại, ICC lab mặc định, ppi mặc định | UI, storage |

**8 layer PSD cốt lõi (trên → dưới):** (1) Vật thể Trước + mask [chỉ khi có]; (2) Grain; (3) Light wrap; (4) Người — đã hòa hợp + mask; (5) Người — F gốc đã khử viền + mask [ẩn]; (6) Ảnh người gốc 1:1, không mask [ẩn]; (7) Bóng [Multiply]; (8) Nền — đã xử lý. Hai layer tham chiếu ẩn tuỳ chọn (kết quả app flatten; nền tham chiếu chưa DOF) được quyết định ở S00b sau PoC (b). Layer relight và de-rim thuộc P1.

## 7. MVP và tính năng mở rộng
**MVP:** FR-01…FR-18 như trên, với giới hạn: 1 người; bóng tiếp xúc + AO (không bóng đổ chiếu hình học; cảnh nắng gắt → ⚠ ở preflight); không de-rim/khử lóa/relight; Trước/Sau chỉ khi click; hướng sáng là tham số người dùng (mặc định ánh sáng tán xạ ⚠) — việc đo hướng sáng tự động từ bóng có sẵn là **CTN** và cần S4 tự động, quyết định đưa vào MVP hay P1 sau khi có số đo ở S00a-2 (O5).
**P1 (không làm trong MVP):** phân lớp Trước/Sau tự động; bóng đổ chiếu lên hình học depth; de-rim; khử lóa; relight lai (IC-Light); ảnh nhóm; RAW; xử lý lô; plugin UXP; đo hướng sáng tự động nếu O5 chọn P1.

## 8. Non-functional requirements
| ID | Yêu cầu |
|---|---|
| NFR-01 | Offline hoàn toàn; không telemetry; không tự tải model; không network trong runtime (static gate + biến offline HF + `local_files_only` + chốt socket trong worker); Photoshop Select Subject chạy Device |
| NFR-02 | Chạy trên M1 Pro 16 GB; tổng bộ nhớ gồm cả Photoshop không vượt 16 GB; tối đa 1 tiến trình nặng mỗi lúc; tiến trình UI ≤ 1.5 GB, không xử lý ảnh độ phân giải đầy đủ |
| NFR-03 | Xử lý 16-bit/float32 tuyến tính (linear Rec.2020) từ đầu đến cuối; chỉ mã hoá gamma khi xuất |
| NFR-04 | Tinh chỉnh J3–J5 phản hồi < 2 giây trên proxy (mục tiêu, đo ở S05) |
| NFR-05 | Crash/huỷ không mất dữ liệu: checkpoint theo node, ghi file temp → fsync → replace |
| NFR-06 | Provenance mọi kết quả: hash đầu vào, model + hash trọng số, tham số, phiên bản code, cảnh báo |
| NFR-07 | Không bao giờ ghi vào file nguồn (SHA-256 trước = sau); không ghi vào `/Users/phuthanh/LLMLocalAI` |
| NFR-08 | Không quét dung lượng SSD; hết đĩa xử lý bằng bắt `OSError` errno 28 |
| NFR-09 | Thông báo và giao diện bằng tiếng Việt đủ dấu; lỗi một dòng, không lộ traceback |
| NFR-10 | Thao tác toàn bộ bằng bàn phím; tương phản chữ ≥ 7:1; đường bao control ≥ 3:1 (WCAG 1.4.11) |
| NFR-11 | Canvas hiển thị đúng màu: chuyển từ không gian làm việc sang profile màn hình (CTN, kiểm S02-05) |
| NFR-12 | Ghi bền: `F_FULLFSYNC` + `os.replace` + fsync thư mục; không bao giờ xoá file người dùng đã xuất (INV-17) |

## 9. Acceptance criteria (MVP)
| ID | Tiêu chí | Đo bằng | FR/NFR |
|---|---|---|---|
| AC-01 | Nhận đúng chế độ toàn thân/bán thân **12/12** ảnh người golden (cỡ mẫu nhỏ, ghi rõ trong báo cáo; ≥ 95% chỉ áp dụng khi có bộ mở rộng ≥ 40 ảnh); 8 orientation EXIF đúng, HEIC không bị xoay hai lần; PNG/TIFF/HEIC 16/10-bit đọc **không bị hạ bit** (kiểm giá trị > 255 còn nguyên); ICC/nclx/thiếu/hỏng xử lý đúng | Test golden + ảnh tổng hợp | FR-01, FR-02 |
| AC-02 | Mask người: 3/3 ảnh PoC chạy không hộp thoại, đường dẫn tiếng Việt (NFC/NFD) OK; kích thước lệch → ⛔; chạy chế độ Device; script chạy > 120 giây không bị lỗi -1712; `status.json` sai nonce bị bỏ | S00a-1 | FR-03 |
| AC-03 | Soi 100% tóc tơ, voan, ren, áo trắng, đạo cụ trên nền Sáng/Tối/Đích: không viền trắng; halo dưới ngưỡng (**CTN**) | Soi mắt + số đo | FR-04, FR-05 |
| AC-04 | P6 trên ảnh có α chuẩn ghép lên phông thật: SAD giảm so với chỉ dùng α_PS | Test P6 | FR-05 |
| AC-05 | Sai số chiều cao người đặt trong cảnh (n = 10 ảnh cảnh có người thật, **biết chiều cao thật** của người trong ảnh — O2): trung vị ≤ 10%, **lớn nhất** ≤ 20% (với n = 10, p90 ≈ giá trị lớn nhất); báo riêng sai số `H_cs` và chân trời | Kiểm hình học | FR-06, FR-07 |
| AC-06 | Chân trời lệch ≤ 1.5% chiều cao ảnh so với chân trời **gán nhãn tay** (từ điểm tụ, hai lần gán độc lập, lấy trung bình; hai lần lệch > 0.5% → gán lại); bán thân: 0 ca người "nằm trong" vật thể phía sau | Golden S04 | FR-07 |
| AC-07 | Click chọn vật thể Trước đúng ≥ 90% trên ≥ 30 lần click thuộc ≥ 6 ảnh cảnh (danh sách điểm click cố định, ghi trong `tests/golden/`); vùng mắt–mũi–miệng không bị che khi chưa cho phép | Golden S04 | FR-08 |
| AC-08 | QA "phép màu trên người": **layer tuyến tính của app** "Người — đã hòa hợp" = phép biến đổi đã khai báo áp lên F, sai số ≤ 1 LSB 16-bit (không kiểm trên layer PSD, vốn đã bù gamma) | Test tự động | FR-09, FR-12 |
| AC-09 | Test mù: ≥ 30 ảnh (15 ghép, 15 thật — O2), ≥ 3 người xem, **n ≥ 90 phán đoán**, tỷ lệ đoán đúng ≤ 60% (D12), kèm khoảng tin cậy 95% tính bằng **bootstrap theo cụm** (người xem × ảnh, vì các phán đoán không độc lập); đạt cho cả toàn thân và bán thân. Giao thức cố định trước khi chạy: xem từng ảnh đơn, câu hỏi "ảnh thật hay ghép", màn hình và zoom 100%, không giới hạn thời gian, thứ tự ngẫu nhiên có seed. Lưu ý: 54/90 = 60% cho p một phía ≈ 0.036 so với ngẫu nhiên, tức vẫn **phân biệt được** — tiêu chí chặt hơn chờ O8 | S05, S07 | Tổng thể |
| AC-10 | TIFF 16-bit có ICC tag 34675, ppi, orientation = 1; JPEG sRGB q95 4:4:4; không ghi đè khi chưa xác nhận | Test tự động | FR-13 |
| AC-11 | PSD/PSB 16-bit mở đúng, ICC đúng, layer ảnh gốc khớp 1:1 về hình học, sai số giá trị ≤ 1/32768 (Photoshop 16-bit = 15 bit + 1); ΔE trung bình < 0.5, tối đa < 2 so với TIFF của app; ước tính (gồm composite Maximize Compatibility) > 1.8 GB tự chuyển PSB | S00a-1(b), S06 | FR-14 |
| AC-12 | Hủy, đóng app, crash rồi mở lại: tiếp tục từ checkpoint; 0 PID model sót; mở phiên app thứ hai bị chặn; dọn job không xoá file đã xuất; offline audit xanh (gồm `lsof -i` khi chạy) | S07 | FR-16, NFR-01, NFR-05, NFR-12 |
| AC-13 | Peak bộ nhớ từng worker ≤ 6 GB (trần có thể giảm động); tổng cả Photoshop không vượt 16 GB (đo `phys_footprint`) | S00a-2(g), mỗi mốc | NFR-02 |
| AC-14 | Mọi trạng thái UI (trống, chưa đủ điều kiện, đang chạy, lỗi, xong) hiển thị đúng; tương phản chữ ≥ 7:1, đường bao control ≥ 3:1; thao tác bằng bàn phím; Cài đặt và hộp thoại Lưu hoạt động | Offscreen + Agent Desktop | NFR-09, NFR-10, FR-18 |

## 10. Out-of-scope
FLUX, Real-ESRGAN, LaMa và mọi pixel do mô hình sinh; xử lý lô; ảnh nhóm; RAW (O4); relight; bóng đổ chiếu hình học; de-rim, khử lóa; Trước/Sau tự động; đa ngôn ngữ ngoài tiếng Việt; chạy trên Windows/Intel; cloud, tài khoản, đồng bộ; Google AI API (không cần); plugin UXP.

## 11. Quyết định đã duyệt
| ID | Quyết định | Trạng thái |
|---|---|---|
| D1 | v2 là nguồn chuẩn duy nhất | Đã duyệt |
| D2 | Phạm vi MVP như mục 7; Trước/Sau tự động → P1 | Đã duyệt |
| D3 | BiRefNet là dự phòng mask khi Photoshop không khả dụng | Đã duyệt |
| D4 | Dùng cá nhân, không thương mại (O1, 2026-11-23) → được phép CC-BY-NC-4.0 (DA-V2 Metric Base); ưu tiên Apache-2.0 (Small). Depth Pro (Apple AMLR, chỉ nghiên cứu) loại (S00-10) | Đã xác nhận 2026-11-23 |
| D5 | Tải DA-V2 Metric Small (trước), Base nếu giấy phép cho phép; Depth Pro chỉ khi giấy phép + RAM cho phép; đọc LICENSE gốc trước khi tải | Đã duyệt; thực hiện ở S00a-2 |
| D6 | Mặc định "Ưu tiên tỷ lệ" khi độ cao máy lệch | Đã duyệt |
| D7 | MVP chỉ 1 người | Đã duyệt |
| D8 | Tách S00a-1/S00a-2; thêm memory governor vào S01 | Đã duyệt |
| D9 | ICC đầu ra theo ICC ảnh người; JPEG sRGB; cho chọn `.icc` của lab | Đã duyệt |
| D12 | Test mù n ≥ 90 phán đoán, tỷ lệ đoán đúng ≤ 60% kèm khoảng tin cậy | Đã duyệt (xem O8) |

Ghi chú: không có D10, D11 trong kế hoạch đã duyệt hiện có; nếu bản gốc có, bổ sung khi nhận V2.1 (O6).

**Quyết định từ rà soát kỹ thuật — người dùng duyệt 2026-11-22 ("Duyệt E1–E6"), có hiệu lực:**
| ID | Quyết định |
|---|---|
| E1 | Đính chính v2 theo `ARCHITECTURE.md` mục 14 (hình học, nhánh người, ghép, PSD) |
| E2 | Ngăn xếp đọc ảnh/ICC theo `ARCHITECTURE.md` mục 1.1 (không dùng Pillow cho > 8-bit; CMM qua ColorSync hoặc lcms2) |
| E3 | Mô hình tiến trình: thêm compute worker; UI không xử lý ảnh độ phân giải đầy đủ |
| E4 | INV-17: không xoá file đã xuất; dọn job vào Thùng rác |
| E5 | Ảnh người có alpha thật → ⛔; > 1 người → ⛔ |
| E6 | Thêm FR-18 (Cài đặt tối thiểu) và hộp thoại Lưu — cần cho D9 |

## 12. Thông tin còn thiếu (cần người dùng)
| ID | Nội dung | Ảnh hưởng |
|---|---|---|
| O1 | Xác nhận mục đích thương mại (D4) — **đã trả lời: cá nhân (2026-11-23)** | Chọn model depth theo giấy phép |
| O2 | Bộ golden: 12 ảnh người (6 toàn thân gồm đứng + ngồi ghế, 6 bán thân; tóc tơ, voan, áo trắng, đạo cụ; còn EXIF; **không crop**; ghi chiều cao thật và độ cao máy nếu biết) + 8 ảnh cảnh trống (6 có sàn rõ và vật tiền cảnh, 2 không thấy sàn) + 10 ảnh cảnh có người thật (**kèm chiều cao thật của người trong ảnh**) + **15 ảnh người chụp thật trong bối cảnh tương tự cho test mù (AC-09)** | **Chặn** S00-02…S00-06, S00-08, S00-11 (không chặn S00-01, S00-10) |
| O3 | File `.icc` của lab (nếu có) | S05 |
| O4 | RAW: để P1 trừ khi cần ngay (cho biết đuôi file) | Phạm vi |
| O5 | Đo hướng sáng tự động từ bóng có sẵn: MVP hay P1 (quyết định sau số đo S00a-2) | S05 |
| O6 | Bản CLAUDE.md V2.1 gốc (không có trong thư mục dự án) để đối chiếu | Governance |
| O7 | Nguồn bộ alpha chuẩn cho S00-07 (ví dụ AIM-500, Distinctions-646, Composition-1k) và giấy phép từng bộ; tải chỉ khi được phép | Chặn S00-07 |
| O8 | Tiêu chí test mù chặt hơn D12? (ví dụ cận trên khoảng tin cậy 95% ≤ 65%, hoặc không khác ngẫu nhiên p > 0.05 như v2) | S05, S07 |
| O9 | Cho phép `git init` trước khi viết mã (cần cho phiên bản code trong provenance và rollback) | S00-01 |
| O10 | Duyệt chính sách nén mềm vùng sáng > 1.0 khi xuất (thay cho cắt cứng) | S05 |
| O11 | Duyệt dependency mới có thể cần: gói runtime SAM 2.1/BiRefNet, CMM (lcms2 qua ctypes hoặc ColorSync Swift), `send2trash` (nếu không dùng Swift), nâng torch ≥ 2.6 nếu trọng số không phải safetensors. **Đã duyệt 2026-11-22:** `timm`, `kornia`, `einops`; torch 2.6.0 + torchvision 0.21.0; TIFF dùng Deflate thay LZW (không thêm `imagecodecs`). Còn mở: `send2trash`, gói khác nếu phát sinh | S00-01 |
