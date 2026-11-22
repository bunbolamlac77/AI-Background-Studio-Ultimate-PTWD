# Đặc tả kỹ thuật — AI Background Studio v2 (toàn thân + bán thân)

Nov 22, 2026 · @Phú Thanh

## 1. Thay đổi so với bản 1-nút

Bản v2 hỗ trợ đủ hai dạng chụp toàn thân và bán thân, viết lại toàn bộ phần hình học đặt người và sửa 15 lỗi kỹ thuật của bản trước. Phạm vi sản phẩm giữ nguyên: 2 ảnh vào, 1 nút Tạo, 1 nút Mở trong Photoshop.

| Mã | Lỗi ở bản trước | Sửa trong v2 | Mục |
| --- | --- | --- | --- |
| A1 | Công thức G7 dùng độ cao máy chụp người thay cho máy chụp cảnh; ràng buộc chân trời và tỷ lệ chỉ thỏa cùng lúc khi hai độ cao máy bằng nhau | Công thức scale thống nhất `s = m_p·Z/f_s`; độ lệch độ cao máy thành chỉ số tương thích | 4 |
| A2 | Depth relative (affine-invariant) không chiếu ngược ra 3D được | Depth metric + ước lượng tiêu cự; bản relative chỉ dùng để xếp thứ tự | 4, 7 |
| A3 | G6 cần kết quả G7 (phụ thuộc vòng) | Pipeline DAG: nhánh người, nhánh cảnh, nhánh ghép | 5 |
| A4 | Phông trắng cháy sáng làm hỏng phương trình ghép | Đo tỷ lệ clip ở preflight; nhánh xử lý riêng; de-rim | 6 |
| A5 | Bóng studio và bóng tổng hợp chồng nhau, lệch hướng | Bóng studio chỉ giữ phần tiếp xúc; bóng đổ chỉ dùng bóng tổng hợp | 8 |
| A6 | Giới hạn ±1 EV làm người "phát sáng" trong cảnh tối | Bỏ giới hạn, chỉ cảnh báo | 8 |
| A7 | Ngân sách RAM bỏ quên Photoshop | Photoshop tính là tiến trình nặng; trần worker 6 GB | 10 |
| B1 | PSD blend gamma khác app blend tuyến tính | Layer flatten tham chiếu + layer người bù gamma | 9 |
| B2 | PSD vượt 2 GB | Tự chuyển PSB | 9 |
| B3 | Script Photoshop dễ treo, nhầm document, lỗi đường dẫn tiếng Việt, lỗi quyền | Bộ quy tắc script cứng | 9 |
| B4 | Viền vật thể Trước lẫn màu nền cũ | Foreground estimation cho vật thể Trước | 7 |
| B5 | Bóng chỉ rơi lên sàn | Bóng chiếu lên hình học depth | 8 |
| B6–B7 | Giải F không ổn định ở α nhỏ, JPEG, đồ trắng trên phông trắng | Đo độ điều kiện, trộn với ước lượng lân cận | 6 |
| B8 | QA "pixel người" kiểm trên ảnh ghép cuối nên luôn fail | QA kiểm trên layer người đã hòa hợp | 8 |
| D | Mâu thuẫn giữa các mục (matting kép, BiRefNet, "giữ nguyên byte") | Đồng bộ lại toàn văn | — |

## 2. Mục tiêu sản phẩm và hai chế độ chụp

Ứng dụng macOS nhận 1 ảnh người chụp phông trắng (toàn thân hoặc bán thân) và 1 ảnh bối cảnh trống, nhấn Tạo để ra ảnh ghép chân thật, nhấn Mở trong Photoshop để ra PSD/PSB nhiều layer. Chất lượng là ưu tiên duy nhất, thời gian xử lý không giới hạn, chạy 100% offline trên M1 Pro 16 GB.

### 2.1. Đầu vào và đầu ra

| Mục | Đặc tả |
| --- | --- |
| Ảnh người | Phông trắng/xám sáng; JPEG, PNG, TIFF 8/16-bit, HEIC; 1 người hoặc nhóm nhỏ đứng cùng mặt phẳng; có thể kèm đạo cụ cầm/tựa/ngồi |
| Ảnh cảnh | Ảnh thật, không có người; AI local tự phân lớp Trước/Sau |
| Đầu ra chính | TIFF 16-bit + ICC + ppi; JPEG q95, 4:4:4, có dither, sRGB; cùng khung và độ phân giải ảnh người |
| Đầu ra Photoshop | PSD 16-bit, tự chuyển PSB khi ước tính > 1.8 GB; do chính Photoshop tạo qua script |
| Thao tác tối thiểu | 2 lần thả ảnh + 1 lần nhấn Tạo |
| Thao tác tuỳ chọn | Panel Tinh chỉnh: chế độ chụp, độ cao máy, vị trí/scale nền, bóng, màu, mờ nền, đạo cụ, lớp Trước/Sau |

### 2.2. Hai chế độ chụp

App tự nhận chế độ từ Apple Vision; người dùng đổi được trong Tinh chỉnh. Chế độ quyết định cách đặt người, bóng và mờ nền.

| Khía cạnh | Toàn thân | Bán thân |
| --- | --- | --- |
| Nhận diện | Cổ chân thấy được, chân nằm trọn trong khung, có điểm tiếp đất | Không thấy chân, hoặc chân chạm mép dưới khung |
| Tư thế | Đứng, ngồi (ghế/đạo cụ), quỳ | Cắt ngang gối, hông, eo hoặc ngực |
| Độ sâu đặt người Z | Tính từ điểm chân chạm sàn cảnh | Chọn trong khoảng khả thi (mục 4.4) |
| Mốc tỷ lệ người m\_p | Chiều cao đứng; ngồi/quỳ dùng vai hoặc khoảng cách hai mắt | Vai hoặc khoảng cách hai mắt |
| Bóng | Tiếp xúc + AO + bóng đổ lên sàn và vật gần | Chỉ bóng mềm lên vật phía sau khi cách < 1.5 m |
| Mờ nền (DOF) | Tuỳ chọn, mặc định nhẹ | Mặc định bật, mạnh hơn |
| Rủi ro chính | Tỷ lệ, tiếp đất, phối cảnh sàn | Hướng sáng trên mặt (mặt chiếm diện tích lớn) |

### 2.3. Giả định cần xác nhận

- Đầu ra giữ khung và độ phân giải ảnh người; chỉ nền được biến đổi.
- Mỗi lần 1 cặp ảnh; xử lý lô để P1.
- Nhóm người được coi là một khối; scale theo người gần tâm nhất, cảnh báo khi chân các người lệch độ sâu.
- Photoshop đã cài cùng máy, có Select Subject chế độ Device.

## 3. Nguyên tắc chân thật và bất biến

Không có pixel nào do mô hình sinh vẽ ra, trên người cũng như trên nền. AI chỉ dùng để đo: tách, độ sâu, phát hiện. Mọi thay đổi trên người là phép quang học có tham số, kiểm tra và tắt được trong PSD.

### 3.1. Năm yếu tố quyết định ảnh ghép bị lộ

| Yếu tố | Dấu hiệu lộ | Xử lý | Mục |
| --- | --- | --- | --- |
| Viền | Viền trắng, tóc cụt, viền sáng do phông dội | Mask Photoshop + giải α/F với phông đã biết + de-rim | 6 |
| Ánh sáng–màu | Lệch nhiệt màu, độ sáng, điểm đen | CAT16, phơi sáng, đường cong haze trong không gian tuyến tính | 8 |
| Tiếp đất | Người lơ lửng | Bóng tiếp xúc + AO + bóng đổ lên hình học depth | 8 |
| Phối cảnh–tỷ lệ | Người quá to/nhỏ, chân trời lệch | Hình học metric, chỉ số tương thích độ cao máy | 4 |
| Kết cấu quang học | Người sắc/sạch hơn nền, nền mờ sai | Khớp grain và độ nét; DOF theo depth, chuẩn hoá alpha | 8 |

### 3.2. Bất biến (kiểm bằng test tự động; vi phạm → `InvariantViolationError`)

| ID | Quy tắc |
| --- | --- |
| INV-01 | Tệp nguồn không bao giờ bị ghi; SHA-256 trước = sau. Photoshop chỉ mở bản chuẩn hoá, không mở bản gốc |
| INV-02 | Người giữ độ phân giải gốc 1:1, không scale/xoay/warp; chỉ nền được biến đổi (kể cả xoay bù roll) |
| INV-03 | Không mô hình sinh nào ghi lên pixel có α > 0 của người |
| INV-04 | Chỉnh trên người chỉ là phép toàn cục hoặc bản đồ hệ số trơn (tần số thấp) có tham số, lưu lại được; tính toán trong float không clip; tách thành layer riêng trong PSD |
| INV-05 | Alpha float32 trong \[0,1\], không NaN/Inf; vùng bán trong suốt bắt buộc có ước lượng màu tiền cảnh F |
| INV-06 | Vùng mặt (mắt–mũi–miệng) không bị vật thể Trước che nếu chưa được cho phép |
| INV-07 | Relight (P1) chỉ sinh bản đồ hệ số sáng tần số thấp; không ghi pixel chi tiết |
| INV-08 | Xử lý 16-bit/float32 từ đầu đến cuối; không âm thầm hạ bit, hạ độ phân giải, bỏ ICC; input 8-bit được gắn cờ ⚠ |
| INV-09 | Tối đa 1 tiến trình nặng cùng lúc (model worker hoặc bước Photoshop); không còn tiến trình con sau khi đóng app |
| INV-10 | Offline; không tự tải model; không ghi dữ liệu dự án vào `/Users/phuthanh/LLMLocalAI` |
| INV-11 | Không dùng `shutil.disk_usage`, `statvfs`, `df`, `du` (static gate); hết ổ đĩa xử lý qua bắt `OSError` errno 28 |
| INV-12 | Mọi kết quả kèm provenance: hash đầu vào, model + hash trọng số, tham số, phiên bản code, cảnh báo |
| INV-13 | Không giả thành công: thiếu model, lỗi ICC, cảnh không tương thích → ⚠/⛔ kèm lý do |
| INV-14 | Mọi phép ghép, blur, resample, bóng tính trong không gian tuyến tính; chỉ mã hoá gamma khi xuất |
| INV-15 | Script Photoshop chỉ thao tác trên document do chính nó mở (object trả về từ `open()`), không bao giờ dùng `activeDocument` |
| INV-16 | Lưu không ghi đè file đã có nếu chưa xác nhận; ghi tệp theo thứ tự temp → fsync → replace |

## 4. Mô hình hình học đặt người

Nền được scale sao cho 1 mét tại độ sâu đứng của người trong cảnh bằng đúng số pixel/mét của người trên canvas. Một công thức dùng chung cho cả hai chế độ; khác biệt chỉ nằm ở cách lấy độ sâu Z. Độ lệch độ cao máy giữa hai ảnh không sửa được, chỉ đo và cảnh báo.

### 4.1. Ký hiệu

| Ký hiệu | Ý nghĩa | Nguồn |
| --- | --- | --- |
| `f_s`, `f_p` | Tiêu cự tính bằng pixel của ảnh cảnh, ảnh người | EXIF (FocalLengthIn35mmFilm hoặc tiêu cự + cảm biến); cảnh thiếu EXIF → ước lượng từ model depth; người thiếu → ⚠ |
| Π | Mặt phẳng sàn trong hệ toạ độ camera cảnh | RANSAC trên đám mây điểm từ depth metric |
| `H_cs`, θ\_s, φ\_s | Độ cao, góc chúi, góc nghiêng (roll) của máy chụp cảnh | Khoảng cách và pháp tuyến của Π |
| `v_h` | Đường chân trời cảnh | Ảnh của đường vô cực của Π; đối chiếu điểm tụ đường thẳng |
| `H_cp` | Độ cao máy khi chụp người | Vision 3D pose (CTN) → preset người dùng chọn → mặc định 1.2 m kèm ⚠ |
| `m_p` | Pixel/mét của người trên canvas | Mục 4.2 |
| Z | Độ sâu (theo trục quang) nơi đặt người trong cảnh | Toàn thân: mục 4.3; bán thân: mục 4.4 |
| s, t | Scale và dịch chuyển áp lên nền (cùng xoay bù −φ\_s) | Kết quả bài toán đặt |

Công thức scale chung:

```latex
s = \frac{m_p \, Z}{f_s}
```

Scale giữ đúng phối cảnh là khi người được đặt đúng khoảng cách đã chụp `Z_shoot = f_p / m_p`, tức là:

```latex
s^{*} = \frac{f_p}{f_s}
```

`s*` là mục tiêu ưu tiên: cùng khoảng cách chụp thì độ co rút phối cảnh trên người khớp với cảnh. Lệch `s/s*` ngoài \[0.67, 1.5\] → ⚠ "khác phối cảnh".

### 4.2. Ước lượng m\_p (pixel/mét của người)

Tính từ nhiều mốc, lấy trung vị có trọng số; các mốc lệch nhau > 15% → ⚠.

| Mốc | Dùng khi | Giá trị thật mặc định |
| --- | --- | --- |
| Chiều cao đứng: đỉnh đầu (trừ phần tóc bồng) → điểm chân chạm sàn | Toàn thân, đứng thẳng | Người lớn 1.65 m; người dùng nhập được |
| Độ rộng vai (hai khớp vai từ Vision pose) | Mọi tư thế, người gần như chính diện | 0.38 m (CTN) |
| Khoảng cách hai đồng tử, hiệu chỉnh theo góc xoay mặt (yaw) | Bán thân, ngồi, quỳ | 0.063 m |
| Chiều cao cơ thể từ Vision 3D (macOS 14+) | Khi khả dụng | Theo Vision (CTN) |

Nhóm tuổi (Người lớn / Thiếu niên / Trẻ em) chọn trong Tinh chỉnh, đổi bảng giá trị mặc định. Không tự đoán tuổi.

### 4.3. Toàn thân

1. Điểm tiếp đất trên canvas `(u_f, v_f)`: điểm thấp nhất của hai bàn chân, xác nhận bằng vùng bóng tiếp xúc trên phông studio. Ngồi trên đạo cụ giữ lại: thêm các điểm chân ghế chạm sàn.
2. Với mỗi điểm ứng viên q trên vùng sàn trống của cảnh: tia `K_s⁻¹·q` cắt Π → độ sâu Z(q) → `s = m_p·Z(q)/f_s` → `t = (u_f, v_f) − s·q`.
3. Loại q không khả thi: nền không phủ kín canvas; s > 2.5; điểm chân nằm trên vật thể chạm sàn; các điểm tiếp đất của đạo cụ không cùng nằm trên Π (sai số > 5% Z).
4. Chọn q có điểm thấp nhất cho: `|ln(s/s*)|` + khoảng cách ngang tới tâm vùng sàn trống + phạt khi s > 1.5. Người dùng kéo chân sang chỗ khác → tính lại từ bước 2 với q mới.

### 4.4. Bán thân

Không có điểm chạm sàn nên Z là biến tự do, chọn trong khoảng khả thi:

- **Giới hạn dưới:** nền phủ kín canvas (s ≥ s\_cover).
- **Giới hạn trên 1:** s ≤ 2.5.
- **Giới hạn trên 2:** Z ≤ Z\_sau − 0.3 m, với Z\_sau = phân vị 10% độ sâu của các pixel cảnh nằm sau silhouette người (không tính vật thể Trước). Vi phạm nghiêm trọng nhất là người nằm "trong" tường hoặc tủ.
- **Mặc định:** Z = Z\_shoot (tức s = s\*) kẹp vào khoảng khả thi. Thiếu EXIF người → Z = 2.0 m kèm ⚠.
- **Dịch dọc t\_y:** khớp chân trời cảnh với chân trời của ảnh người `v_hp`. `v_hp` lấy từ preset "Máy ngang: mắt / cằm / ngực / thấp" theo landmark Vision; mặc định ngang mắt (CTN).
- **Dịch ngang t\_x:** người nằm giữa vùng trống lớn nhất của cảnh, không trùng vật thể nổi bật phía sau người (đèn, cột "mọc" từ đầu).
- Cảnh không có sàn và không có điểm tụ (ví dụ cận tán lá) → bỏ ràng buộc chân trời, chỉ phủ kín canvas; ⚠ "không xác định được chân trời cảnh".

### 4.5. Chỉ số tương thích độ cao máy

Khi scale đúng (ưu tiên tỷ lệ), chân trời cảnh trên canvas lệch khỏi chân trời ảnh người một đoạn không phụ thuộc vị trí đặt:

```latex
\Delta v = m_p \,(H_{cs} - H_{cp}), \qquad r = \frac{H_{cs}}{H_{cp}}
```

| Trị tuyệt đối của ln r | Trạng thái | Ý nghĩa |
| --- | --- | --- |
| ≤ 0.15 | ✓ | Lệch độ cao máy ≤ 16%, mắt thường khó nhận ra |
| 0.15–0.35 | ⚠ | Thấy được nếu soi sàn quanh chân |
| > 0.35 | ⚠ đỏ | Nên chọn ảnh cảnh khác; vẫn cho tạo |

Ngưỡng là **CTN**, chốt ở S04. Tinh chỉnh có công tắc "Ưu tiên chân trời": nhân s với `H_cp/H_cs`, đổi lại người sẽ trông cao `H_p·r`. Mặc định là ưu tiên tỷ lệ, vì sai kích thước dễ lộ hơn sai góc nhìn.

Các trường hợp khác:

- Roll cảnh |φ\_s| > 0.5° → xoay nền bù (chỉ nền).
- |θ\_s| > 8°, hoặc ảnh người chụp chúi máy (đường dọc trên đạo cụ hội tụ) → ⚠ "góc máy khác nhau".
- Không tìm được sàn ở chế độ toàn thân → dùng chân trời từ điểm tụ + `H_cs` mặc định 1.5 m kèm ⚠; thất bại cả hai → đặt thủ công.
- Chân chạm mép dưới khung → tự chuyển sang chế độ bán thân, báo cho người dùng.

Báo cáo ghi: s, s\*, Z, r, Δv, nguồn của `H_cp` và `f_p`.

## 5. Pipeline dạng DAG

Pipeline v2 là đồ thị phụ thuộc, không còn chuỗi G1–G10. Nhánh người và nhánh cảnh không phụ thuộc nhau, nên cache riêng và dùng lại được giữa các lần tạo. Phân lớp Trước/Sau nằm sau bước đặt người, nên không còn phụ thuộc vòng.

&#91;embedded content: pipeline DAG · nhánh người, nhánh cảnh, nhánh ghép\]

Trong mỗi nhánh các node chạy tuần tự vì chỉ một tiến trình nặng được chạy mỗi lúc; tinh chỉnh chỉ chạy lại nhánh ghép từ node bị ảnh hưởng.

| Node | Phụ thuộc | Đầu ra chính | Tiến trình nặng |
| --- | --- | --- | --- |
| P1 | Ảnh người | Ảnh tuyến tính, bản chuẩn hoá, preflight | — |
| P2 | P1 | Mặt, pose 2D/3D, chế độ, mốc m\_p | Vision (nhẹ) |
| P4 | P1 | α\_PS 16-bit | Photoshop |
| P3 | P1, P4 | B(x,y), bản đồ clip, điểm trắng studio | — |
| P5 | P3, P4 | α₀, danh sách đạo cụ, bản đồ bóng S | — |
| P6 | P3, P5 | α, F, bản đồ de-rim | — |
| S1 | Ảnh cảnh | Ảnh tuyến tính, hồ sơ nhiễu/độ nét | — |
| S2 | S1 | Depth metric, f\_s | Model depth |
| S3 | S2 | Π, H\_cs, θ\_s, φ\_s, chân trời, sàn | — |
| S4 | S1, S2 | Vật thể + độ sâu + điểm chạm sàn | SAM 2.1 |
| S5 | S1, S3, S4 | Nguồn sáng, mức sáng, hướng sáng, haze | — |
| J1 | P2, P6, S3, S4 | s, t, xoay, Z\_p, chỉ số tương thích | — |
| J2 | J1, S4 | Lớp Trước/Sau, (F\_o, α\_o) | ViTMatte-B |
| J3 | J1, P3, P6, S5 | Người đã hòa hợp | — |
| J4 | J1, P5, S3, S5 | Layer bóng | — |
| J5 | J1, J2, S1, S2 | Nền đã xử lý, grain | — |
| J6 | J2–J5 | Ảnh ghép, báo cáo QA | — |
| J7 | J6 | TIFF, JPEG, bộ layer; PSD/PSB khi bấm nút | Photoshop (PSD) |

## 6. Nhánh người: phông trắng, mask, đạo cụ, khử viền

Nhánh người ra ba thứ: alpha cuối α, màu tiền cảnh F đã khử viền (tuyến tính) và bản đồ bóng studio S. Nó không phụ thuộc ảnh cảnh nên cache được theo hash ảnh người.

### 6.1. P1 — Nhập và preflight

- Decode 16-bit (PNG IHDR, TIFF planar, HEIC 10-bit qua pillow-heif), áp EXIF orientation một lần, đọc ICC (ok / thiếu / hỏng). Tuyến tính hoá theo TRC của ICC rồi chuyển sang không gian làm việc linear Rec.2020 float32.
- Đo và báo:
  - Tỷ lệ pixel phông bị clip (bất kỳ kênh nào ≥ 0.998) trong dải cách người 5% chiều cao: > 5% → ⚠; > 30% → bật chế độ "phông cháy" (mục 6.6).
  - Độ đều phông, vùng ngoài giấy phông (lộ mép studio).
  - Input 8-bit hoặc JPEG chroma 4:2:0 → ⚠ "viền tóc giảm chất lượng".
  - HEIC có gain map HDR → bỏ gain map, ⚠. CMYK/xám → chuyển RGB, ⚠.
- Tạo **bản chuẩn hoá** cho Photoshop: TIFF 16-bit, đã xoay, ICC nhúng, đặt trong `stages/P1/`. Photoshop không bao giờ mở file gốc.

### 6.2. P2 — Vision

Swift CLI trả JSON: số người, khung mặt + landmark (mắt, mũi, miệng, yaw), pose 2D 19 khớp, pose 3D và chiều cao cơ thể nếu macOS ≥ 14 (CTN). Từ đó suy ra chế độ toàn thân/bán thân, tư thế đứng/ngồi/quỳ và các mốc cho m\_p (mục 4.2).

### 6.3. P3 — Ước lượng phông B(x,y)

1. Vùng giấy phông = sáng và trơn, nối liền với mép ảnh, loại mask Photoshop đã nở rộng 2%.
2. Tìm đường chuyển tường–sàn của phông cong (cyc) theo gradient dọc. Fit **từng đoạn** (tường, sàn) cho từng kênh bằng thin-plate spline thưa hoặc đa thức bậc ≤ 4, trọng số chống ngoại lai (IRLS, Tukey), trong không gian tuyến tính. Ngoại lai (đạo cụ, bóng) tự bị giảm trọng số.
3. Xuất B(x,y), bản đồ clip C(x,y) và điểm trắng studio = trung vị B trên vùng không clip. Toàn bộ clip → coi là trung tính, ⚠ "không đo được màu đèn studio".

### 6.4. P4 — Mask người từ Photoshop

Hợp đồng: vào = bản chuẩn hoá; ra = TIFF xám 16-bit cùng kích thước, đọc **giá trị thô**, không qua chuyển đổi màu. Kích thước lệch → ⛔.

1. Mở bản chuẩn hoá, giữ object document trả về (INV-15). Đảm bảo 16-bit trước khi chọn.
2. Chạy action người dùng (tên action + set cấu hình được): Select Subject chế độ Device → Select and Mask, Refine Hair, tắt Decontaminate Colors, Output = Layer Mask.
3. Sao mask sang document xám 16-bit mới, lưu TIFF, đóng tất cả document do script mở, không lưu.

Timeout 180 giây (lần đầu Photoshop khởi động: 300 giây). Refine Hair có ghi được vào action hay không: **CTN**, kiểm ở S00. Quy tắc script chung ở mục 9.3.

**Sửa mask trong Photoshop:** app mở bản chuẩn hoá kèm mask hiện tại làm layer mask vào một file trong `stages/P4/edit/`. Người dùng sửa rồi lưu; app theo dõi file, chờ kích thước ổn định 2 giây mới đọc, kiểm kích thước rồi chạy lại từ P5.

### 6.5. P5 — Bù đạo cụ và mask cuối

1. Pixel là "phông hoặc bóng trên phông" khi `I ≈ k·B` với k trong \[0.15, 1.02\] và góc sắc độ giữa I và B nhỏ hơn τ. Còn lại là "không phải phông". Ngưỡng k và τ: **CTN**.
2. Tách vùng liên thông, bỏ vùng < 0.05% diện tích canvas.
3. Phân loại: chạm hoặc cách mask người < 1% chiều cao → **Đạo cụ**, mặc định Giữ; chạm mép khung và tách rời người → **Thiết bị**, mặc định Bỏ; còn lại → Giữ kèm ⚠.
4. Mask thô α₀ = max(α\_PS, α\_đạo cụ). Viền đạo cụ tinh bằng phông đã biết trên dải viền; viền tóc giữ của Photoshop.
5. Phát sinh thêm bản đồ bóng studio `S = lum(I)/lum(B)` trên vùng phông quanh chân và chân đạo cụ (dùng ở J4).

Giới hạn: đạo cụ trắng/xám nhạt trùng phông không tự phát hiện được → sửa trong Photoshop. Vật thủy tinh chỉ được giữ như vật đục, kèm ⚠.

### 6.6. P6 — Giải α, F và khử viền

Trên dải viền (0 < α₀ < 1, nở rộng 3 px), phương trình ghép `I = αF + (1−α)B` có 3 phương trình, 4 ẩn. V2 xử lý như sau:

1. Ước lượng màu lân cận F̂ bằng foreground estimation đa mức, gieo từ màu phía trong (α = 1).
2. Độ điều kiện `c = |F̂ − B|`. Khi c ≥ τ\_c (tóc tối trên nền trắng): ước lượng lại α bằng chiếu bình phương tối thiểu `α = ((I−B)·(F̂−B)) / |F̂−B|²`, trộn với α\_PS theo độ tin cậy (CTN).
3. Giải `F = (I − (1−α)B)/α` khi α ≥ 0.15 và c ≥ τ\_c. Ngược lại dùng F̂.
4. Trường hợp đặc biệt:
   - Đồ trắng / tóc sáng (c < τ\_c): giữ α\_PS, F = F̂.
   - Vùng phông clip (C = 1): không giải, F = F̂, giữ α\_PS.
   - Input chroma 4:2:0: chỉ giải độ sáng; sắc độ lấy từ F̂.
5. Kẹp F về khoảng hợp lệ, không NaN/Inf (INV-05).

**De-rim (viền sáng do phông dội lại):** bật khi phông sáng hơn vùng đặt người trong cảnh > 2 EV. Đo độ vượt sáng trên dải trong mép (α = 1, rộng 0.5–1.5% chiều cao người) so với vùng trong, dựng bản đồ hệ số trơn g ≤ 1 chỉ trên dải này, có thanh cường độ, là layer riêng trong PSD. Hợp lệ với INV-04.

**Khử lóa (veiling flare):** tuỳ chọn, mặc định tắt; trừ một hằng số nhỏ ước lượng từ mức đen của vùng tóc tối nhất. **CTN**.

## 7. Nhánh cảnh: độ sâu, sàn, ánh sáng, phân lớp

Nhánh cảnh đo hình học metric, ánh sáng và các vật thể của ảnh nền. S1–S5 không phụ thuộc ảnh người nên cache được theo hash ảnh cảnh. Phân lớp Trước/Sau (J2) chỉ chạy sau khi đã đặt người.

### 7.1. S1 — Nhập và preflight

Giống P1 (bit, orientation, ICC, gain map). Thêm: Vision xác nhận không có người (có → ⚠); đo hồ sơ nhiễu theo mức tín hiệu từ các mảng phẳng; đo độ nét cục bộ.

### 7.2. S2 — Độ sâu metric và tiêu cự

| Thành phần | Đặc tả |
| --- | --- |
| Model | Ứng viên: Depth-Anything-V2 Metric (Indoor/Outdoor, Small hoặc Base) và Apple Depth Pro. Chọn ở S00 theo sai số trên bộ golden, RAM, thời gian và giấy phép. Cả hai đều chưa có, cần cho phép tải |
| Tiêu cự f\_s | EXIF → ước lượng từ model (nếu có) → 50 mm tương đương kèm ⚠ |
| Độ phân giải | Chạy ở độ phân giải gốc của model; phóng lên 1/2 ảnh bằng guided filter theo ảnh cảnh để bám cạnh |
| Sai số scale | Sai số tuyệt đối của depth metric chuyển thẳng thành sai kích thước người qua `H_cs`. Kiểm hợp lý: `H_cs` ngoài \[0.5, 2.2\] m → ⚠; người dùng sửa được "Độ cao máy cảnh" |

### 7.3. S3 — Hình học cảnh

1. Chiếu ngược depth thành đám mây điểm theo f\_s.
2. RANSAC tìm mặt phẳng sàn: ứng viên ở nửa dưới ảnh, pháp tuyến lệch trục dọc camera ≤ 30°, nhiều inlier nhất; tinh chỉnh bằng bình phương tối thiểu. Suy ra `H_cs`, θ\_s, φ\_s, đường chân trời.
3. Đối chiếu: điểm tụ dọc và ngang từ đoạn thẳng (LSD). Lệch góc > 2° → ⚠, ưu tiên nguồn có độ tin cậy cao hơn.
4. Bản đồ sàn trống = inlier sàn trừ vùng vật thể (S4). Là miền tìm điểm chân q ở mục 4.3.

### 7.4. S4 — Phân đoạn vật thể (SAM 2.1)

1. Sinh mask tự động theo lưới điểm trên ảnh cảnh (cạnh dài 1536, chia tile nếu cần); ngưỡng IoU dự đoán, độ ổn định và diện tích tối thiểu là **CTN**.
2. Giải quyết chồng lấn: dựng cây bao hàm (lá ⊂ cành ⊂ cây). Gộp con vào cha khi độ trải depth của cha nhỏ; tách khi độ trải lớn (cha trải qua nhiều lớp sâu).
3. Mỗi vật thể lưu: mask, độ sâu trung vị và phân vị 10%, điểm chạm sàn (pixel thấp nhất giáp inlier sàn) nếu có.

### 7.5. S5 — Ánh sáng cảnh

| Đại lượng | Cách đo | Dùng ở |
| --- | --- | --- |
| Màu nguồn sáng | Gray-edge cục bộ quanh vùng đặt người + toàn cục | J3 (CAT16) |
| Mức sáng | Trung bình log-luminance vùng đặt người | J3 (phơi sáng) |
| Điểm đen / haze | Phân vị thấp theo độ sâu | J3 (đường cong) |
| Hướng sáng chính | Từ bóng đổ có sẵn: véc-tơ từ điểm chạm sàn của vật đến đầu bóng trên Π; kèm độ tin cậy. Không đo được → ánh sáng tán xạ, ⚠ | J4, QA |
| Tỷ lệ ambient/trực tiếp | Cặp vùng sáng–bóng trên cùng vật liệu sàn | J4 (độ đậm bóng tối đa) |
| Nhiễu và độ nét | Hồ sơ từ S1, theo độ sâu | J5 |
| Sàn bóng loáng | Độ phản chiếu trên sàn (vật thể có ảnh đối xứng qua điểm chạm sàn) | ⚠ "thiếu phản chiếu của người" |

### 7.6. J2 — Phân lớp Trước/Sau (sau khi đặt người)

Chỉ xét vật thể chồng lấn silhouette người; còn lại là Sau. Gọi `Z_p` là độ sâu người, δ = 0.2 m (CTN).

| Điều kiện | Lớp |
| --- | --- |
| Có điểm chạm sàn và Z\_chạm < Z\_p − δ | Trước |
| Không chạm sàn và phân vị 10% độ sâu < Z\_p − δ | Trước |
| Độ lệch sâu nằm trong ±δ | Sau, liệt kê ⚠ "mơ hồ" để người dùng xem |
| Vật Trước sẽ che vùng mắt–mũi–miệng | Ép Sau trừ khi người dùng cho phép (INV-06) |
| Còn lại | Sau |

Người dùng click vật thể để đổi lớp; chạy lại từ J2.

**Lớp vật thể Trước:** trimap từ mask SAM (co/giãn theo kích thước vật) → ViTMatte-B trên dải viền, tile 1024 → foreground estimation đa mức từ màu phía trong vật để loại màu nền cũ ở viền → ra (F\_o, α\_o). Nền gốc phía sau vật thể ở chỗ không có người giữ nguyên.

## 8. Ghép: màu, bóng, quang học, QA

Mọi bước ở mục này chạy trong không gian tuyến tính float32 và đều là layer tắt được trong PSD. Không bước nào thay đổi hình dạng hay chi tiết của người.

### 8.1. J3 — Hòa hợp ánh sáng–màu

| Phép | Đặc tả | Tham số mặc định |
| --- | --- | --- |
| Cân bằng trắng | CAT16 từ điểm trắng studio (P3) sang nguồn sáng cảnh (S5) | Mức thích nghi D = 0.7 |
| Phơi sáng | Nhân hằng số 2^E, `E = log2(L_cảnh_ref / L_phông)`. L\_phông = độ sáng giấy phông (hệ số phản xạ ≈ 0.85); L\_cảnh\_ref = phân vị 95% độ sáng các bề mặt tán xạ quanh vị trí đặt (CTN) | Không giới hạn; ⚠ khi \|E\| > 3 EV với input 8-bit |
| Haze / điểm đen | `I' = (1−h)·I + h·A`, A = màu haze và h = mức haze của cảnh tại độ sâu Z\_p | Theo S5 |
| De-rim | Bản đồ hệ số từ P6 | Theo P6 |
| Light wrap | Nền đã làm mờ × trọng số dải trong mép α; chỉ khi nền sáng hơn mép người; bề rộng tỉ lệ với m\_p | Cường độ 0.3 |
| Relight lai (P1) | Bản đồ hệ số tần số thấp `G = blur_α(relit)/blur_α(orig)`, blur chuẩn hoá theo alpha, epsilon ở vùng tối, kẹp ±1 EV | Tắt; PoC ở S00 |

Bán thân: mặt chiếm diện tích lớn nên kiểm lệch hướng sáng (8.4) có trọng số cao hơn, và relight lai là ứng viên đầu tiên cho P1.

### 8.2. J4 — Bóng và tiếp đất

Bóng được áp bằng phép nhân trên nền Sau (vật Trước không nhận bóng của người). Độ đậm tối đa = `1 − ambient/(ambient + trực tiếp)` từ S5; màu bóng nhuộm theo màu ambient của cảnh.

**Toàn thân:**

1. **Bóng tiếp xúc:** lấy bản đồ S của studio trong bán kính khoảng 8 cm thật quanh điểm tiếp đất của chân và chân đạo cụ, giữ nguyên toạ độ canvas. Phần bóng studio ngoài bán kính này bị bỏ.
2. **AO:** tổng hợp theo khoảng cách trên Π tới điểm tiếp đất, suy giảm mũ.
3. **Bóng đổ:** silhouette người dựng thành tấm đứng tại Z\_p, chiếu theo hướng sáng S5 lên hình học cảnh (Π và bề mặt từ depth: tường, đồ vật). Độ mềm tăng theo khoảng cách tới chân và độ sắc của bóng có sẵn trong cảnh. Ánh sáng tán xạ (không đo được hướng) → chỉ AO + bóng tiếp xúc.

Giới hạn: tấm phẳng cho bóng sai hình khi sáng chiếu ngang từ bên (bóng bị mỏng như lưỡi dao). **CTN**: đo ở S05, có thể cần thêm độ dày giả định cho tấm.

**Bán thân:** không có bóng sàn. Khi `Z_sau − Z_p < 1.5 m`, chiếu bóng rất mềm lên bề mặt phía sau; ngược lại không có bóng.

### 8.3. J5 — Quang học

- **Mờ nền (DOF):** vòng mờ tỉ lệ `|1/Z − 1/Z_p|`, hệ số từ độ mở giả định (bán thân f/2.8, bật; toàn thân f/8, tắt) có thanh chỉnh. Chỉ thêm phần mờ còn thiếu: `blur_thêm² = blur_đích² − blur_sẵn²`. Làm mờ theo lớp độ sâu, chuẩn hoá theo alpha để không có halo.
- **Resample nền:** phóng lên dùng Lanczos3 kẹp giá trị âm; thu nhỏ dùng bộ lọc vùng (area) chống răng cưa. s > 1.5 → ⚠ "nền mềm hơn người".
- **Độ nét:** không làm mềm người. Nền mềm hơn người quá ngưỡng → ⚠.
- **Grain:** đo đường cong nhiễu σ(tín hiệu) theo kênh của người (trên giấy phông) và của nền sau resample. Thêm grain tổng hợp vào bên sạch hơn cho tới đường cong đích, khớp cả kích thước hạt. Layer riêng.

### 8.4. J6 — Ghép và QA

Thứ tự ghép tuyến tính: nền Sau (đã scale, DOF) × bóng → người (α, F đã hòa hợp + light wrap) → vật Trước (α\_o, F\_o) → grain.

QA hiển thị ✓/⚠, không chặn trừ lỗi nghiêm trọng:

| Kiểm | Cách đo | Ngưỡng |
| --- | --- | --- |
| Phép màu trên người | Trên **layer "Người — đã hòa hợp"**: pixel = phép biến đổi đã khai báo áp lên F | ≤ 1 LSB 16-bit; sai → ⛔ |
| Halo viền | Vượt sáng trên dải ngoài mép α so với hai phía | CTN |
| Viền vật Trước | Độ phủ và lệch màu viền | CTN |
| Màu / phơi sáng sau hòa hợp | Điểm trắng và mức sáng hiệu dụng của người so với cảnh | ΔE, ΔEV: CTN |
| Tiếp đất (toàn thân) | Điểm tiếp đất nằm trên sàn trống và có bóng | Sai → ⚠ |
| Hướng sáng | Hướng sáng trên mặt (fit Lambert thô trên landmark) so với hướng sáng cảnh | > 60° → ⚠ (CTN) |
| Tương thích hình học | r, Δv, s/s\* (mục 4) | Theo bảng 4.5 |

## 9. Xuất file và Photoshop

File app xuất và PSD phải cho cùng một hình khi mở. Vì Photoshop blend trong không gian đã mã hoá gamma, mọi layer điều chỉnh được tính sẵn sao cho blend gamma của Photoshop tái tạo đúng kết quả tuyến tính của app tại thời điểm xuất.

### 9.1. TIFF và JPEG

| Mục | TIFF | JPEG |
| --- | --- | --- |
| Không gian màu | ICC ảnh người (thường Adobe RGB) hoặc `.icc` của lab | sRGB |
| Chuyển gamut | Nén gamut mềm từ linear Rec.2020 trước khi chuyển; profile ma trận dùng relative colorimetric + bù điểm đen; profile LUT của lab cho chọn perceptual | Như TIFF |
| Bit, nén | 16-bit, LZW + predictor ngang | 8-bit có dither tam giác, q95, chroma 4:4:4 (`subsampling=0`) |
| Metadata | ICC (tag 34675), ppi theo ảnh người hoặc người dùng chọn, orientation = 1 | ICC, ppi, orientation = 1 |
| Ghi file | Tên mới, không ghi đè khi chưa xác nhận; temp → fsync → replace | Như TIFF |

Kèm `provenance.json` (INV-12) và thư mục `output/layers/` gồm TIFF 16-bit từng layer + `layers.json` mô tả thứ tự, blend, opacity, mask.

### 9.2. Cấu trúc layer PSD/PSB

| Thứ tự (trên → dưới) | Layer | Blend | Mặc định |
| --- | --- | --- | --- |
| 1 | Kết quả app (flatten), để so khớp | Normal | Ẩn |
| 2 | Vật thể Trước: F\_o + layer mask α\_o | Normal | Hiện |
| 3 | Grain | Linear Light, xám 50% trung tính | Hiện |
| 4 | Light wrap (hiệu số đã mã hoá) | Linear Dodge (Add) | Hiện |
| 5 | Relight (P1), clipping mask vào layer 7 | Multiply | Chỉ khi bật |
| 6 | De-rim, clipping mask vào layer 7 | Multiply | Hiện |
| 7 | Người — đã hòa hợp, bù gamma + layer mask α | Normal | Hiện |
| 8 | Người — F gốc đã khử viền + layer mask α (để tự grade) | Normal | Ẩn |
| 9 | Ảnh người gốc nguyên bản, khớp 1:1, không mask | Normal | Ẩn |
| 10 | Bóng (tỷ số trong không gian mã hoá) | Multiply | Hiện |
| 11 | Nền — đã xử lý (scale, xoay, DOF) | Normal | Hiện |
| 12 | Nền — tham chiếu đã đặt, chưa DOF | Normal | Ẩn |

Cách tính để PSD khớp app (ký hiệu `_g` = giá trị đã mã hoá theo ICC đích):

- Bóng: `M_g = (nền × bóng)_g / nền_g`, Multiply trong Photoshop tái tạo đúng.
- Người: `F'_g = (T_g − (1−α)·U_g) / α`, với T = kết quả app trước light wrap, U = nền × bóng. α rất nhỏ thì kẹp.
- Light wrap: hiệu số đã mã hoá giữa sau và trước wrap, blend Add.
- QA so PSD flatten với TIFF của app: ΔE trung bình < 0.5, tối đa < 2. Giới hạn: khi người dùng dịch nền trong Photoshop, viền tóc sẽ lệch nhẹ vì F' gắn với nền cũ; layer 8 dùng cho trường hợp này.

Document 16-bit, ICC đích. Ước tính dung lượng = tổng rộng × cao × kênh × 2 byte của mọi layer và mask; > 1.8 GB hoặc cạnh > 30.000 px → lưu **PSB**. App không đổi Color Settings của người dùng.

### 9.3. Quy tắc script Photoshop (dùng cho P4 và PSD)

1. Gọi `osascript` → `tell application id "com.adobe.Photoshop"` → `do javascript` một file JSX cố định. Mọi tham số truyền qua file JSON UTF-8, không nối chuỗi vào lệnh.
2. Đường dẫn: test với tiếng Việt có dấu (NFC và NFD), dấu cách, dấu nháy.
3. `app.displayDialogs = DialogModes.NO`; lưu và trả lại preference bị đổi (đơn vị thước).
4. Chỉ thao tác document do script mở (INV-15); `try/finally` đóng mọi document đó, không lưu.
5. Script ghi `status.json` (ok/lỗi + thông điệp) khi kết thúc; app đọc file này, không tin mã thoát của osascript.
6. Timeout theo bước; quá hạn → ⛔, không kill Photoshop. Huỷ: app ghi file cờ, script kiểm cờ giữa các bước.
7. Quyền Automation: Info.plist có `NSAppleEventsUsageDescription`; file chạy của `.app` là launcher Swift biên dịch (không phải shell script) để macOS gán quyền cho app (CTN). Gặp lỗi -1743 → hướng dẫn mở Cài đặt → Quyền riêng tư → Tự động hoá.
8. Không có model worker nào chạy trong lúc script Photoshop chạy (INV-09).
9. Thiếu Photoshop, phiên bản không hỗ trợ hoặc script lỗi → ⛔ kèm lý do; bộ layer TIFF vẫn còn để mở tay.
10. Rủi ro Adobe ngừng ExtendScript: theo dõi; phương án dự phòng P1 là plugin UXP.

## 10. Kiến trúc, model, bộ nhớ

Giữ stack cũ: Python 3.12.8 + PySide6 + PyTorch MPS + Swift Vision. Không thêm framework, server hay database. Thay đổi chính: pipeline DAG có cache theo nội dung, preview proxy tách khỏi render cuối, ngân sách RAM tính cả Photoshop.

### 10.1. Phân lớp (phụ thuộc một chiều, 0 vòng import)

| Lớp | Trách nhiệm |
| --- | --- |
| `domain/` | Thực thể, enum, bất biến INV-01..16, PolicyGate, định nghĩa DAG. Chỉ stdlib |
| `storage/` | Thư mục job, cache theo hash, manifest ghi nguyên tử có `schema_version`, SHA-256, dọn job cũ |
| `adapters/` | Thuật toán thuần theo node: `person/` (P1–P6), `scene/` (S1–S5), `compose/` (J1–J7), `geometry/`, `color/` (ICC, CAT16, gamut), `photoshop/` (JSX, osascript) |
| `workers/` | Entrypoint tiến trình con, IPC JSON-lines, mảng lớn qua `np.memmap`, watchdog tiến trình cha |
| `pipeline/` | Scheduler DAG (chạy, huỷ, tiếp tục), LocalModelManager (Semaphore = 1 cho mọi tiến trình nặng), ProcessRegistry, chế độ preview/final |
| `app/` | Cửa sổ PySide6, không chứa nghiệp vụ, không import torch |

### 10.2. Thư mục

```text
AI Background Studio Ultimate/
├── CLAUDE.md, PRD.md, ARCHITECTURE.md, DESIGN.md, RULES.md, TASKS.md, PROGRESS.md
├── pyproject.toml, .env.example
├── native/vision_people/main.swift      (mặt, pose 2D/3D, người)
├── native/launcher/main.swift           (file chạy của .app)
├── src/abs_studio/{domain,storage,adapters,workers,pipeline,app}/
├── src/abs_studio/adapters/photoshop/{get_mask.jsx,build_psd.jsx}
├── tools/   (probe môi trường, benchmark RAM/thời gian)
├── tests/{unit,integration,ui,golden}/
└── packaging/
```

Dữ liệu: `~/Pictures/AI Background Studio/Jobs/<YYYYMMDD_HHMMSS>/` gồm `inputs/` (bản sao byte-for-byte), `stages/<node>/`, `output/`, `manifest.json`, `provenance.json`. Cache nhánh: `~/Pictures/AI Background Studio/Cache/{person,scene}/<hash>/`.

### 10.3. Model

| Model | Dùng cho | Runtime | Trạng thái |
| --- | --- | --- | --- |
| Apple Vision | Người, mặt, pose 2D/3D | Swift CLI | Có sẵn; pose 3D cần macOS ≥ 14 |
| Depth metric: Depth-Anything-V2 Metric hoặc Depth Pro | S2 | MPS | **Thiếu — cần cho phép tải**; chọn ở S00 |
| SAM 2.1 hiera-base-plus | S4 | MPS, cạnh 1536 | Có sẵn |
| ViTMatte-B | Viền vật Trước (J2) | MPS, tile 1024 | Có sẵn |
| BiRefNet\_HR-matting | Dự phòng khi không có Photoshop (nếu duyệt) | MPS fp32 | Có sẵn |
| IC-Light (nền SD 1.5) | Relight lai P1 | MPS | Chưa có; PoC; kiểm giấy phép |
| big-LaMa, FLUX, Real-ESRGAN | — | — | Không dùng |

### 10.4. Bộ nhớ và tiến trình

| Thành phần | Ngân sách |
| --- | --- |
| macOS + ứng dụng nền | ≈ 3.5 GB |
| UI (preview ≤ 1536 px) | ≤ 1.5 GB |
| Photoshop khi đang mở | 3–6 GB (đo thật ở S00) |
| Mỗi model worker | ≤ 6 GB; đặt `PYTORCH_MPS_HIGH_WATERMARK_RATIO` |

- Đo bằng `phys_footprint` (qua `proc_pid_rusage`) và `torch.mps.driver_allocated_memory()`; RSS không đủ cho bộ nhớ Metal.
- Thứ tự cố định, không chồng lấn: P4 Photoshop → S2 depth → S4 SAM → J2 ViTMatte. Worker cũ phải thoát hẳn (xác nhận PID) trước khi nạp model sau.
- Ảnh lớn xử lý theo tile hoặc `np.memmap`; chỉ một bản float32 đầy đủ trong RAM mỗi lúc (32 MP RGBA ≈ 512 MB).
- Preview: J1–J6 chạy ở proxy ≤ 1536 px khi tinh chỉnh; render đầy đủ chỉ khi Lưu hoặc Mở trong Photoshop.
- Đóng app: SIGTERM → chờ 10 giây → SIGKILL; worker tự thoát sau 0.5 giây nếu tiến trình cha chết.

### 10.5. Checkpoint, cache, dọn dẹp

- Khoá mỗi node = SHA-256 của (khoá các node cha, tham số node, phiên bản code node, hash trọng số model). Đổi tham số chỉ chạy lại node đó và các node con.
- Cache nhánh người/cảnh dùng chung giữa các job; giữ 10 mục gần nhất mỗi nhánh (đếm số mục, không đo dung lượng đĩa).
- Sau khi xuất: xoá memmap float32 trong `stages/`, giữ dữ liệu nhẹ để tạo lại. Giữ 20 job gần nhất, cài đặt được.
- Hết ổ đĩa (errno 28) → dừng node, báo một dòng tiếng Việt, tiếp tục được từ checkpoint.

### 10.6. Dependency (khoá phiên bản)

Giữ ma trận cũ: `torch==2.5.1`, `torchvision==0.20.1`, `transformers==4.56.2`, `numpy==1.26.4`, `opencv-python-headless==4.11.0.86`, `scipy`, `scikit-image`, `tifffile`, `Pillow`, `pillow-heif`, `PySide6>=6.8`, `psutil>=6.0`. Model depth chọn ở S00 có thể cần thêm gói riêng (ví dụ Depth Pro), cần duyệt. Quản lý màu: xác nhận `PIL.ImageCms` (LittleCMS) đủ cho chuyển đổi 16-bit/float ở S00. Bỏ: `diffusers`, `accelerate`, `rawpy`. Test chỉ `unittest` + `ruff`.

## 11. UI/UX

Một cửa sổ, một màn hình; chế độ chụp và mọi tham số hình học nằm trong panel Tinh chỉnh thu gọn. Giữ design token tối của đặc tả cũ (`#181A1D`, nhấn `#7CB7FF`, tương phản chữ ≥ 7:1, font hệ thống, nhịp 8 px).

| Vùng | Thành phần |
| --- | --- |
| Trái | Ô "Ảnh cảnh" và ô "Ảnh người (phông trắng)": kéo thả hoặc bấm chọn; thumbnail; kích thước, bit, ICC; dòng preflight ✓/⚠/⛔; nhãn chế độ tự nhận "Toàn thân · đứng" hoặc "Bán thân" |
| Giữa | Canvas: fit/100%, zoom/pan, giữ Space để so Trước/Sau, nền soi Sáng/Tối/Trung tính; lớp phủ tuỳ chọn: chân trời cảnh, chân trời ảnh người, điểm tiếp đất, viền đạo cụ và vật Trước |
| Dưới canvas | **Tạo ảnh** · **Mở trong Photoshop** · **Lưu** (TIFF16 + JPEG) |
| Phải (thu gọn) | Tinh chỉnh, chia nhóm (bảng dưới) |
| Thanh dưới | Node đang chạy, tiến độ theo đơn vị việc thật, nút Huỷ, "Offline", cảnh báo RAM khi Photoshop chiếm nhiều |
| Tab ẩn "Báo cáo" | QA, chỉ số tương thích (s, s\*, Z, r, Δv), model + hash, log lỗi chi tiết |

**Nhóm trong Tinh chỉnh:**

| Nhóm | Điều khiển | Chạy lại từ |
| --- | --- | --- |
| Chụp | Chế độ (Tự động / Toàn thân / Bán thân); tư thế (Đứng / Ngồi / Quỳ); nhóm tuổi; chiều cao người; máy ngang (Mắt / Cằm / Ngực / Thấp) hoặc độ cao máy chụp người (m) | J1 |
| Đặt người | Kéo điểm chân (toàn thân) hoặc thanh khoảng cách Z (bán thân); độ cao máy cảnh; công tắc Ưu tiên tỷ lệ / chân trời; kéo nền tự do (tắt ràng buộc, kèm ⚠) | J1 |
| Lớp và đạo cụ | Bật/tắt từng đạo cụ; click vật thể cảnh để đổi Trước/Sau; Sửa mask trong Photoshop | P5 hoặc J2 |
| Màu | Mức khớp trắng D, bù phơi sáng, haze, de-rim, light wrap | J3 |
| Bóng | Hướng và độ cao nguồn sáng, độ đậm, độ mềm | J4 |
| Quang học | Mờ nền (tắt/bật, độ mở), grain | J5 |

Mọi thay đổi chạy trên proxy, phản hồi < 2 giây với J3–J5 (mục tiêu, đo ở S05). Có Hoàn tác/Làm lại (⌘Z / ⇧⌘Z) cho toàn bộ tham số Tinh chỉnh.

**Trạng thái:**

- **Trống:** hướng dẫn thả 2 ảnh.
- **Chưa đủ điều kiện:** nút Tạo tắt, tooltip ghi lý do.
- **Đang chạy:** tên node và tiến độ thật; tách rõ "Đang yêu cầu huỷ…" và "Đã dừng"; bước Photoshop hiển thị "Đang chờ Photoshop" kèm thời gian còn lại trước timeout.
- **Lỗi:** một dòng tiếng Việt, không lộ traceback; chi tiết trong Báo cáo.
- **Xong:** ✓ kèm danh sách cảnh báo QA.
- **Mở trong Photoshop** và **Lưu** chỉ bật khi đã có kết quả; đang render đầy đủ thì khoá Tinh chỉnh.

Trạng thái luôn có biểu tượng kèm chữ. Không có ô nhập prompt. Thao tác được toàn bộ bằng bàn phím. Kiểm bằng test offscreen + Agent Desktop trên bản `.app`; dùng UI UX Pro Max một lần để rà bố cục và tương phản.

## 12. Roadmap, Quality Gate, rủi ro, quyết định

S00 chia làm hai: PoC có tiêu chí số trước, rồi mới viết 7 tài liệu. Một lát cắt E2E thô cho cả hai chế độ nằm ngay trong S00a để kiểm "có trông thật không" sớm. Opus: kiến trúc, thuật toán, review, quyết định PASS. Sonnet: code. Graphify từ S03.

### 12.1. Milestone

| Mốc | Việc chính | PASS khi | Dự phòng nếu FAIL |
| --- | --- | --- | --- |
| S00a PoC | (a) Action Photoshop xuất mask 16-bit, Refine Hair ghi được, quy tắc script 9.3, quyền Automation từ launcher; (b) JSX dựng PSD/PSB 16-bit có mask, blend; (c) so 2 model depth metric; (d) P6 trên dữ liệu tổng hợp có alpha chuẩn; (e) bù đạo cụ + tách bóng trên 3 ảnh thật; (f) lát cắt E2E thô trên 3 cặp (đứng, ngồi, bán thân); (g) đo RAM từng model + Photoshop; (h) thăm dò relight lai | (a) 3/3 ảnh chạy không hộp thoại, đường dẫn tiếng Việt OK; (b) ΔE PSD so app trung bình < 0.5; (c) sai số chiều cao người thật trong cảnh: trung vị ≤ 10%, p90 ≤ 20%; (d) SAD giảm so với chỉ dùng α\_PS; (g) mọi worker ≤ 6 GB | (a) sửa mask tay; (b) bộ layer TIFF; (c) đặt thủ công + độ cao máy nhập tay; (d) giữ α\_PS, chỉ giải F |
| S00b Tài liệu | 7 tài liệu theo kết quả PoC; chốt ngưỡng CTN đã đo | Bạn duyệt | — |
| S01 Core | `domain`, `storage` (DAG, khoá cache), `workers`, LocalModelManager, scheduler, static gate INV-10/11 | Test bất biến, vòng đời, crash, huỷ, tiếp tục xanh 100%; 0 PID sót | — |
| S02 Nhập + UI khung | P1, S1, P2 (Vision 2D/3D), cửa sổ 2 ô + canvas + tiến độ, hạ tầng preview proxy | 8 orientation, PNG/TIFF16/HEIC, ICC; nhận đúng chế độ ≥ 95% bộ golden; UI offscreen xanh | HEIC 16-bit qua `sips`; chế độ chọn tay |
| S03 Nhánh người | P3–P6 | Soi tóc tơ, voan, ren, áo trắng, đạo cụ trên nền Sáng/Tối/Đích: không viền trắng; halo dưới ngưỡng | Sửa mask trong Photoshop |
| S04 Nhánh cảnh + đặt người | S2–S4, J1, J2 | Sai số chiều cao như S00a(c); chân trời lệch ≤ 1.5% chiều cao ảnh; Trước/Sau đúng ≥ 90%; bán thân: 0 ca người nằm "trong" vật thể phía sau | Kéo thả thủ công |
| S05 Hòa hợp + xuất | S5, J3–J6, TIFF/JPEG | Test mù (12.2) đạt cho cả hai chế độ; QA xanh | Tắt từng hiệu ứng lỗi |
| S06 Photoshop | J7: PSD/PSB 12 layer | Mở đúng, 16-bit, ICC đúng, layer 9 khớp 1:1, ΔE như S00a(b) | Bộ layer TIFF + hướng dẫn |
| S07 Tích hợp + phát hành | E2E, huỷ/đóng/mở lại/crash-resume, audit offline, `.app`, Agent Desktop | Toàn bộ test xanh trên bản `.app` thật; bạn nghiệm thu | — |

### 12.2. Quality Gate

- **Mỗi commit:** `ruff` + unit + integration + UI offscreen; regression các mốc trước vẫn xanh.
- **Mỗi milestone:** chạy bộ golden; đo RAM bằng `phys_footprint` (không đo dung lượng đĩa); soi 100%; Agent Desktop từ S02.
- **Kiểm hình học không cần ảnh ghép:** dùng ảnh cảnh **có người thật** đứng ở nhiều độ sâu; dự đoán chiều cao bằng J1 rồi so với người thật.
- **Kiểm P6:** ghép ảnh có alpha chuẩn lên phông trắng đã chụp thật, giải ngược, đo SAD và sai số màu.
- **Test chân thật (S05, S07):** ≥ 30 ảnh (15 ghép, 15 ảnh chụp thật ở bối cảnh tương tự), chia đều toàn thân và bán thân; ≥ 3 người xem không tham gia dự án, trộn ngẫu nhiên, xem ở 100%. Đạt khi tỷ lệ đoán đúng ≤ 60% và không khác ngẫu nhiên có ý nghĩa (kiểm định nhị thức, p > 0.05).
- **Không chuyển mốc khi chưa PASS.**
- **3-Strike:** (1) Sonnet tìm nguyên nhân gốc rồi sửa; (2) Sonnet giả thuyết khác + test tái hiện + Graphify; (3) Opus review kiến trúc; vẫn lỗi → dừng, báo bạn 2 phương án. Không lặp cùng cách sửa.

### 12.3. Rủi ro

| Rủi ro | Ảnh hưởng | Giảm thiểu |
| --- | --- | --- |
| Hướng sáng hai ảnh khác nhau | Lớn nhất, nặng hơn ở bán thân | Cảnh báo; relight lai P1; hướng dẫn chọn cặp ảnh |
| Lệch độ cao máy giữa hai ảnh | Sai tỷ lệ hoặc sai góc nhìn | Chỉ số r, công tắc ưu tiên, nhập độ cao máy |
| Sai số scale của depth metric | Người to/nhỏ sai theo cùng tỷ lệ | Kiểm hợp lý `H_cs`; sửa tay; benchmark S00a |
| Phụ thuộc Photoshop (phiên bản, quyền, ExtendScript) | Không có mask | Quy tắc 9.3; dự phòng BiRefNet nếu duyệt; UXP P1 |
| Đạo cụ trắng, thủy tinh | Thiếu hoặc sai mask | Sửa trong Photoshop |
| Bóng tấm phẳng khi sáng chiếu ngang | Bóng mỏng sai | Đo ở S05; thêm độ dày giả định |
| Phóng nền > 1.5× | Nền mềm hơn người | Grain; cảnh báo; khuyên dùng ảnh cảnh độ phân giải cao |

### 12.4. Quyết định cần bạn duyệt

- [ ] Loại FLUX, Real-ESRGAN; relight chỉ ở dạng lai, P1.
- [ ] Đầu ra giữ khung và độ phân giải ảnh người; chỉ nền được scale/xoay.
- [ ] Mặc định "Ưu tiên tỷ lệ" khi độ cao máy hai ảnh lệch nhau.
- [ ] Cho phép tải 2 ứng viên depth metric vào `LLMLocalAI` để benchmark ở S00a, sau đó giữ 1.
- [ ] BiRefNet làm dự phòng khi không có Photoshop: có hay không.
- [ ] MVP nhận ảnh nhóm (coi là một khối) hay chỉ 1 người.
- [ ] ICC đầu ra: mặc định theo ICC ảnh người, JPEG sRGB, cho chọn `.icc` của lab.
- [ ] RAW: P1 hay cần ngay (cho biết đuôi file).
- [ ] Cho biết phiên bản Photoshop và macOS (pose 3D của Vision cần macOS ≥ 14).
- [ ] Bộ golden: 12 ảnh người (6 toàn thân gồm đứng và ngồi ghế; 6 bán thân; có tóc tơ, voan, áo trắng, đạo cụ; còn EXIF) + 8 ảnh cảnh trống (6 có sàn rõ và vật tiền cảnh, 2 không thấy sàn) + 10 ảnh cảnh có người thật để kiểm hình học.
