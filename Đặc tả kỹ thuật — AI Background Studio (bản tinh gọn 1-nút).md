# Đặc tả kỹ thuật — AI Background Studio (bản tinh gọn 1-nút)

Nov 22, 2026 · @Phú Thanh

## 1. Đánh giá dự án cũ

Kết luận: nền tảng kỹ thuật của đặc tả cũ (bất biến, matting, vòng đời worker, xuất in) **đúng hướng và giữ lại**, nhưng phạm vi sản phẩm **sai trọng tâm** so với nhu cầu 1 nút. Khoảng 40% đặc tả cũ là thừa; đồng thời thiếu hẳn các kỹ thuật quyết định độ chân thật.

| Hạng mục đặc tả cũ | Quyết định | Lý do |
| --- | --- | --- |
| Bất biến INV-001..018, Real First, offline, Semaphore=1, không quét SSD | Giữ | Cốt lõi chất lượng và ổn định |
| Chuỗi matting BiRefNet + SAM 2.1 + ViTMatte + reconcile | Thay bằng Photoshop (phương án A) | Thay bằng mask Photoshop; app bù đạo cụ và khử viền nhờ phông trắng đã biết |
| LaMa làm sạch tham chiếu | Bỏ khỏi MVP | Ảnh nền luôn trống, không có gì cần xoá |
| Workflow 6 bước, thư viện tham chiếu, ghim, active | Cắt | UX mới chỉ cần 2 ô ảnh + nút Tạo |
| Master Scene khóa phiên bản, áp hàng loạt | Cắt khỏi MVP | Không có trong nhu cầu; để P1 |
| Review gate bắt buộc trước khi xuất | Đơn giản hóa | Người dùng tự xem kết quả; giữ provenance |
| FLUX tái dựng nền | Bỏ hẳn | Tạo pixel sinh → dấu hiệu AI; chưa chạy được trên 16 GB |
| Real-ESRGAN upscale | Bỏ mặc định | Texture ảo trên nền dễ lộ AI; dùng resample có quản lý + grain |
| Biến đổi người = identity | Giữ, nâng thành nguyên tắc chính | Người ở độ phân giải gốc 1:1; **nền** được scale theo người |
| Photoshop Handoff (P1 cũ) | Nâng lên P0 | Yêu cầu bắt buộc mới |

**Thiếu trong đặc tả cũ (phải bổ sung để ảnh chân thật):** khử viền trắng (white spill) cho ảnh phông trắng; khớp ánh sáng–màu theo vùng đặt người; light wrap; khớp hạt nhiễu (grain) và độ nét; bóng tiếp xúc + bóng đổ + ambient occlusion; khớp độ mờ nền (DOF) với tiêu cự cảnh; tự đặt vị trí/tỷ lệ người theo phối cảnh; AI local phân lớp tiền cảnh/hậu cảnh cho ảnh nền.

## 2. Mục tiêu sản phẩm

Một ứng dụng macOS: thả **1 ảnh người chụp phông trắng** + **1 ảnh bối cảnh tham chiếu** → nhấn **Tạo** → nhận ảnh ghép chân thật; nhấn **Mở trong Photoshop** → nhận PSD nhiều layer để lấy lại vùng gốc. Thời gian xử lý không giới hạn; chất lượng là ưu tiên duy nhất.

| Mục | Đặc tả |
| --- | --- |
| Đầu vào A — Ảnh người | Chụp trên phông trắng/xám sáng; JPEG, PNG, TIFF 8/16-bit, HEIC; toàn thân hoặc bán thân; có thể kèm đạo cụ cầm/tựa |
| Đầu vào B — Ảnh tham chiếu | Ảnh nền thật, luôn không có người; không có thông tin tiền/hậu cảnh — AI local tự phân lớp (G6) |
| Đầu ra chính | TIFF 16-bit + ICC (in ấn) và JPEG chất lượng 95 + ICC; cùng độ phân giải ảnh người gốc |
| Đầu ra Photoshop | PSD 16-bit nhiều layer, tạo bằng chính Photoshop qua script (mục 5) |
| Thao tác tối thiểu | 2 lần thả ảnh + 1 lần nhấn Tạo |
| Thao tác tuỳ chọn | Kéo/scale nền sau khi tạo, chỉnh hướng bóng, bật/tắt mờ nền, cọ sửa viền — ẩn trong panel “Tinh chỉnh” |
| Chạy | 100% offline trên M1 Pro 16 GB; không cloud, không prompt |

**Giả định cần xác nhận:**

- “Ảnh tham chiếu” = ảnh bối cảnh đích; “ảnh nền trắng” = ảnh người chụp phông trắng.
- Ảnh đầu ra giữ khung hình và độ phân giải của ảnh người (người không bị resample).
- Mỗi lần xử lý 1 cặp ảnh; xử lý lô để P1.
- Photoshop đã cài trên cùng máy.

## 3. Nguyên tắc chân thật và bất biến

Ảnh trông chân thật vì **không có pixel nào do AI vẽ ra trên người**: AI chỉ dùng để *đo* (tách alpha, ước lượng độ sâu, phát hiện người). Mọi thay đổi trên người là phép toán quang học toàn cục có thể kiểm tra. Trong MVP không có pixel nào do mô hình sinh tạo ra, cả trên người lẫn trên nền.

### 3.1. Năm yếu tố quyết định ảnh ghép có bị lộ

| Yếu tố | Dấu hiệu lộ ghép | Cách xử lý |
| --- | --- | --- |
| Viền | Viền trắng quanh tóc, tóc bị cắt cụt | Matting kép AI + known-background; khử white spill; ước lượng màu tiền cảnh |
| Ánh sáng–màu | Người sáng/ấm/lạnh khác cảnh, đen không cùng mức | Khớp cân bằng trắng, phơi sáng, điểm đen/trắng trong không gian tuyến tính; light wrap |
| Tiếp đất | Người “lơ lửng” | Contact shadow + ambient occlusion + cast shadow theo hướng sáng cảnh |
| Phối cảnh–tỷ lệ | Người quá to/nhỏ, horizon lệch | Đặt theo mốc người trong tham chiếu hoặc theo horizon–mặt đất; cảnh báo khi không tương thích |
| Kết cấu quang học | Người sắc/sạch hơn nền, nền không mờ đúng độ sâu | Khớp grain và độ nét; DOF theo độ sâu có trọng số alpha (không halo) |

### 3.2. Bất biến (kiểm bằng test tự động; vi phạm → `InvariantViolationError`)

| ID | Quy tắc |
| --- | --- |
| INV-01 | Tệp nguồn không bao giờ bị ghi; SHA-256 trước = sau |
| INV-02 | Người giữ độ phân giải gốc 1:1, không scale/xoay/warp; chỉ nền được biến đổi |
| INV-03 | Không mô hình sinh nào ghi lên pixel có alpha > 0 của người |
| INV-04 | Chỉnh màu người chỉ là phép biến đổi toàn cục/trơn có tham số, lưu lại được, đảo ngược được trong PSD |
| INV-05 | Alpha float32 trong \[0,1\], không NaN/Inf; vùng bán trong suốt bắt buộc có matting + foreground estimation |
| INV-06 | Vùng mặt (mắt–mũi–miệng) không bị vật thể tiền cảnh che nếu chưa được cho phép |
| INV-07 | Mô hình sinh (chỉ relight P1) chỉ được tạo bản đồ hệ số sáng tần số thấp; không ghi pixel chi tiết |
| INV-08 | Xử lý 16-bit/float32 từ đầu đến cuối; không âm thầm hạ bit, hạ độ phân giải, bỏ ICC |
| INV-09 | Tối đa 1 model nặng chạy cùng lúc; không còn tiến trình con sau khi đóng app |
| INV-10 | Offline; không tự tải model; không ghi dữ liệu dự án vào `/Users/phuthanh/LLMLocalAI` |
| INV-11 | Không dùng `shutil.disk_usage`, `statvfs`, `df`, `du` (static gate) |
| INV-12 | Mọi kết quả kèm provenance: hash đầu vào, model + hash trọng số, tham số, cảnh báo |
| INV-13 | Không giả thành công: thiếu model, lỗi ICC, cảnh không tương thích → báo `⚠`/`⛔` kèm lý do |

## 4. Pipeline kỹ thuật

Nút Tạo chạy 10 giai đoạn tuần tự, mỗi giai đoạn ghi checkpoint (tạo lại chỉ chạy từ giai đoạn bị ảnh hưởng). Toàn bộ tính toán màu trong **không gian tuyến tính float32, gác màu rộng** (linear Rec.2020) để không cắt màu; chỉ chuyển sang ICC đích khi xuất. Cột “Trạng thái”: **ĐKC** = đã kiểm chứng trong dự án cũ; **CTN** = cần thực nghiệm ở S00/S0x.

| # | Giai đoạn | Kỹ thuật | Trạng thái |
| --- | --- | --- | --- |
| G1 | Nhập + Preflight | Decode 16-bit (IHDR PNG, TIFF planar, EXIF 1–8 một lần, ICC ok/missing/unreadable). Ảnh người: kiểm viền phông đủ sáng và đều; Apple Vision lấy mặt, pose, toàn thân/bán thân. Ảnh nền: Vision xác nhận không có người (có → ⚠) | ĐKC |
| G2 | Ước lượng phông trắng | Fit mặt trơn (đa thức bậc thấp hoặc thin-plate) cho từng kênh trên pixel phông ngoài mask thô → ảnh nền B(x,y) có cả độ rơi sáng và vignette; màu B = điểm trắng thật của đèn studio | CTN |
| G3 | Tách người + đạo cụ | Photoshop tạo mask người qua action (Select Subject chế độ Device + Refine Hair) → app bù đạo cụ bị bỏ sót dựa vào phông trắng đã biết (mục 4.1) → mask cuối = max(mask Photoshop, mask đạo cụ); viền đạo cụ tinh bằng known-background, viền tóc giữ của Photoshop | ĐKC + CTN |
| G4 | Khử viền trắng | Giải ngược màu tiền cảnh F = (I − (1−α)B) / α; vùng α nhỏ dùng foreground estimation đa mức + FB blur-fusion. Pixel α = 1 giữ nguyên byte | CTN |
| G5 | Phân tích cảnh | Depth-Anything-V2-Small (độ sâu tương đối) → chiếu ngược thành đám mây điểm theo tiêu cự EXIF (không có → mặc định 50 mm tương đương, ⚠) → pháp tuyến bề mặt → RANSAC mặt phẳng sàn → horizon = đường biến mất của sàn, đối chiếu với điểm tụ của đường thẳng. Ánh sáng: màu nguồn sáng (gray-edge cục bộ), mức sáng vùng đặt người, hướng sáng từ bóng có sẵn của vật thể (kèm độ tin cậy) | CTN |
| G6 | Phân lớp tiền/hậu cảnh (AI) | SAM 2.1 sinh mask tự động theo lưới điểm → mỗi vật thể có độ sâu trung vị và điểm chạm sàn. Sau khi có vị trí chân người (G7): vật thể chạm sàn gần camera hơn chân người, hoặc có độ sâu nhỏ hơn mặt phẳng người đứng, và có chồng lấn với người → Trước; còn lại → Sau. Viền vật thể Trước (lá, hoa) tinh chỉnh bằng ViTMatte trên dải viền. Click vật thể để đổi Trước/Sau. Vật thể Trước không được che vùng mặt nếu chưa cho phép | CTN |
| G7 | Đặt vị trí + khung | Canvas = ảnh người. Đo lường đơn ảnh: chiều cao người (pixel nền) tại chân y\_f = (y\_f − y\_h) × H\_người / H\_máy; y\_h = horizon, H\_máy = độ cao máy khi chụp người (mặc định 1.2 m), H\_người mặc định 1.65 m, đều chỉnh được. Hệ số scale nền = chiều cao người thật (pixel ảnh người) / chiều cao tính được. Vị trí chân mặc định: vùng sàn trống gần giữa. Bán thân: horizon ở tầm ngực. Nền phải phủ kín canvas (phóng > 2× → ⚠, không phủ kín → ⛔). Resample Lanczos3 trong không gian tuyến tính. **Không inpaint** vì nền trống | CTN |
| G8 | Hòa hợp ánh sáng–màu | Chỉ phép toàn cục trên người: CAT16 từ điểm trắng studio (B) sang nguồn sáng cảnh (70%); phơi sáng log-luminance ±1 EV; đường cong điểm đen/trắng khớp haze; light wrap. Tuỳ chọn P1: relight lai tần số thấp (mục 9) | CTN |
| G9 | Bóng + tiếp đất | Ưu tiên bóng thật từ sàn studio (shadow matte = I/B quanh chân, nhân tuyến tính, nhuộm màu ambient cảnh) + contact shadow + AO + cast shadow chiếu lên mặt phẳng sàn G5 theo hướng sáng; đậm nhạt khớp bóng có sẵn trong cảnh. Bán thân: bỏ bóng sàn | ĐKC + CTN |
| G10 | Quang học + ghép + xuất | Thứ tự lớp: nền Sau → bóng → người → vật thể Trước. DOF tuỳ chọn theo depth, chuẩn hóa theo alpha. Khớp grain phụ thuộc tín hiệu. Ghép tuyến tính → QA → TIFF16 + ICC, JPEG, provenance, bộ layer Photoshop | ĐKC + CTN |

### 4.1. Mask người từ Photoshop + bù đạo cụ (phương án A)

Photoshop cho mask người với viền tóc tốt nhất. App tự thêm lại đạo cụ mà Select Subject bỏ sót, dựa vào phông trắng đã biết, không cần model AI.

**Action Photoshop** (app gọi tự động qua JSX/osascript; bạn có thể ghi action riêng, app chỉ cần tên action và set):

1. Mở bản sao ảnh người.
2. Select Subject ở chế độ **Device** → Select and Mask: Refine Hair, Output = Layer Mask, **tắt** Decontaminate Colors.
3. Xuất mask TIFF grayscale 16-bit cùng kích thước, không crop; đóng file không lưu.

**Bù đạo cụ (trong G3):**

1. Từ ảnh phông B (G2), tính bản đồ “không phải phông”: pixel không giải thích được bằng I ≈ k·B với k ≤ 1. Bóng trên sàn là phông tối đi nhưng giữ sắc màu của B nên bị loại; bàn, bình, hoa có màu và kết cấu riêng nên được giữ.
2. Tách thành các vùng liên thông, bỏ vùng rất nhỏ và nhiễu.
3. Phân loại từng vùng: chạm hoặc gần mask người → **Đạo cụ**, mặc định Giữ; chạm mép khung và tách rời người (chân đèn, mép phông, đường nối sàn) → **Thiết bị**, mặc định Bỏ; còn lại → Giữ kèm ⚠.
4. Mask cuối = max(mask Photoshop, mask đạo cụ). Viền đạo cụ tinh bằng known-background (đạo cụ thường có viền cứng nên kết quả ổn định); viền tóc giữ nguyên của Photoshop.
5. App viền màu từng đạo cụ phát hiện được; click để Giữ/Bỏ. Cần sửa chi tiết → nút “Sửa mask trong Photoshop”, app đọc lại mask khi bạn lưu.

Giới hạn: đạo cụ trắng hoặc xám rất nhạt trùng màu phông (bình sứ trắng) sẽ không phát hiện được và cần sửa tay. Ngưỡng tách bóng với vật thể: **CTN**, chốt ở S00.

**QA tự động sau G10** (hiển thị ✓/⚠, không chặn trừ lỗi nghiêm trọng): pixel người = phép biến đổi màu đã khai báo (sai số ≤ 1 LSB 16-bit); đo halo viền (vượt sáng quanh mép alpha); độ phủ viền vật thể Trước; độ lệch nhiệt màu/phơi sáng sau hòa hợp; chân có chạm mặt đất; hướng sáng người vs cảnh (chỉ cảnh báo — đổi hướng sáng trên mặt người cần relight sinh, bị cấm bởi INV-03).

**Giới hạn vật lý cần nói rõ:** Ảnh người và ảnh cảnh chụp khác tiêu cự, độ cao máy, hướng sáng sẽ không sửa hoàn toàn được nếu không vẽ lại người. Ứng dụng sẽ chấm điểm tương thích và cảnh báo thay vì giả vờ khắc phục. Chất lượng cuối phụ thuộc nhiều nhất vào việc chọn cặp ảnh có ánh sáng và góc máy tương đồng.

## 5. Nút “Mở trong Photoshop”

PSD được **chính Photoshop tạo** qua script: ứng dụng xuất từng layer ra TIFF 16-bit + ICC cùng file mô tả JSON, rồi gọi `osascript` → Photoshop `do javascript` chạy một file JSX dựng tài liệu 16-bit, đặt layer, layer mask và blend mode. Không dùng thư viện ghi PSD của Python (`psd-tools`, `pytoshop`) vì hỗ trợ ghi layer mask 16-bit không đầy đủ. Trạng thái: **CTN** — cần thử trên phiên bản Photoshop của bạn ở S00.

| Thứ tự (trên → dưới) | Layer | Nội dung | Mặc định |
| --- | --- | --- | --- |
| 1 | Vật thể tiền cảnh | Pixel cảnh gốc + mask | Hiện |
| 2 | Light wrap | Lớp tràn sáng mép, blend Screen | Hiện |
| 3 | Grain | Grain đã khớp, blend Overlay/Linear Light | Hiện |
| 4 | Người — đã hòa hợp | Người sau chỉnh màu + layer mask = alpha | Hiện |
| 5 | Người — gốc đã khử viền | `F` chưa chỉnh màu + cùng mask (để tự grade lại) | Ẩn |
| 6 | Ảnh người gốc nguyên bản | Ảnh phông trắng gốc, khớp 1:1 với canvas, không mask | Ẩn |
| 7 | Bóng | Bóng tiếp xúc + bóng đổ, blend Multiply, opacity chỉnh được | Hiện |
| 8 | Relight (tuỳ chọn) | Bản đồ hệ số sáng, blend Multiply; chỉ có khi bật relight (P1) | Hiện |
| 9 | Nền — đã xử lý | Nền đã scale + DOF | Hiện |
| 10 | Nền — tham chiếu gốc | Tham chiếu đã scale/đặt, chưa DOF | Ẩn |

Vì người luôn khớp 1:1 với ảnh gốc (INV-02), bạn có thể bật layer 6 và dùng mask để lấy lại bất kỳ vùng gốc nào (tóc, ren, đạo cụ) mà không lệch pixel. Thiếu Photoshop hoặc script lỗi → ⛔ kèm lý do; bộ layer TIFF vẫn được giữ để mở tay.

## 6. Kiến trúc, stack, model, bộ nhớ

Giữ stack cũ (Python 3.12.8 + PySide6 + PyTorch MPS + Swift Vision) vì đã được đo thật trên M1 Pro; không thêm framework, server hay database.

### 6.1. Phân lớp (phụ thuộc một chiều, 0 vòng import)

| Lớp | Trách nhiệm |
| --- | --- |
| `domain/` | Thực thể, enum, bất biến INV-01..13, PolicyGate. Chỉ stdlib |
| `storage/` | Thư mục job, manifest JSON ghi nguyên tử, checkpoint từng giai đoạn, SHA-256 |
| `adapters/` | Thuật toán thuần theo giai đoạn G1–G10 + `photoshop/` (JSX, osascript) |
| `workers/` | Entrypoint tiến trình con, IPC JSON-lines, watchdog tiến trình cha |
| `pipeline/` | Coordinator (chạy G1–G10, huỷ, tiếp tục từ checkpoint), LocalModelManager (Semaphore=1), ProcessRegistry |
| `app/` | Cửa sổ PySide6, không chứa nghiệp vụ |

### 6.2. Thư mục

```text
AI Background Studio Ultimate/
├── CLAUDE.md, PRD.md, ARCHITECTURE.md, DESIGN.md, RULES.md, TASKS.md, PROGRESS.md
├── pyproject.toml, .env.example
├── native/vision_people/main.swift
├── src/abs_studio/{domain,storage,adapters,workers,pipeline,app}/
├── src/abs_studio/adapters/photoshop/build_psd.jsx
├── tools/ (probe môi trường, benchmark RAM/thời gian)
├── tests/{unit,integration,ui,golden}/
└── packaging/ (.app launcher gọi .venv/bin/python)
```

Dữ liệu mỗi lần tạo: `~/Pictures/AI Background Studio/Jobs/<YYYYMMDD_HHMMSS>/` gồm `inputs/` (bản sao byte-for-byte), `stages/G1..G10/` (checkpoint), `output/` (TIFF16, JPEG, layers/, PSD), `manifest.json`, `provenance.json`.

### 6.3. Model

| Model | Dùng cho | Runtime | Trạng thái |
| --- | --- | --- | --- |
| Apple Vision (hệ thống) | Người, mặt, pose | Swift CLI | Có sẵn |
| BiRefNet\_HR-matting | Không dùng (Photoshop tạo mask người) | MPS fp32, `PYTORCH_ENABLE_MPS_FALLBACK=1` | Có sẵn, ĐKC |
| SAM 2.1 hiera-base-plus | Phân lớp vật thể ảnh nền (G6) | MPS, cạnh 1536 | Có sẵn, ĐKC |
| ViTMatte-B | Viền vật thể Trước trong ảnh nền | MPS, tile 1024 | Có sẵn, ĐKC |
| big-LaMa | Không dùng trong MVP | CPU fp32, 4 luồng | Có sẵn, ĐKC |
| Depth-Anything-V2-Small (Apache-2.0) | Độ sâu tương đối | MPS qua `transformers==4.56.2` | **Thiếu — cần cho phép tải** |
| FLUX, Real-ESRGAN (relight: xem mục 9) | — | — | **Loại bỏ** (tạo dấu vết AI) |

### 6.4. Bộ nhớ và tiến trình

- UI ≤ 1.5 GB, chỉ giữ preview ≤ 1536 px; mỗi model chạy trong một worker riêng ≤ 11.5 GB.
- Thứ tự model cố định, không chồng lấn: Photoshop (mask người, ngoài app) → Depth → SAM (cảnh) → ViTMatte (viền vật thể Trước); worker cũ phải thoát hẳn (xác nhận PID) trước khi nạp model sau.
- Ảnh lớn xử lý theo tile hoặc `np.memmap` trong `stages/`; chỉ nạp một bản float32 đầy đủ mỗi lúc (ảnh 32 MP RGBA float32 ≈ 512 MB).
- Đóng app: SIGTERM → chờ 10 giây → SIGKILL; worker tự thoát sau 0.5 giây nếu tiến trình cha chết.
- Checkpoint cho phép tiếp tục sau crash; manifest ghi theo thứ tự temp → fsync → replace.

### 6.5. Dependency (khóa phiên bản)

Giữ ma trận cũ (`torch==2.5.1`, `torchvision==0.20.1`, `transformers==4.56.2`, `numpy==1.26.4`, `opencv-python-headless==4.11.0.86`, `scipy`, `scikit-image`, `tifffile`, `Pillow`, `pillow-heif`, `PySide6>=6.8`). Thay đổi: `psutil>=6.0` (bản 5.8.0 không có wheel cp312 arm64). Bỏ: `diffusers`, `accelerate`, `rawpy`. Không thêm thư viện test ngoài `unittest` + `ruff`.

## 7. UI/UX

Một cửa sổ, một màn hình; phần phức tạp nằm trong panel “Tinh chỉnh” thu gọn mặc định. Giữ design tokens tối của đặc tả cũ (`#181A1D`, nhấn `#7CB7FF`, tương phản chữ ≥ 7:1, font hệ thống, nhịp 8 px).

| Vùng | Thành phần |
| --- | --- |
| Trái | Ô “Ảnh tham chiếu” và ô “Ảnh người (phông trắng)”: kéo thả hoặc bấm chọn, thumbnail, kích thước/bit/ICC, dòng preflight ✓/⚠/⛔ |
| Giữa | Canvas kết quả: fit/100%, zoom/pan, giữ phím Space để so Trước/Sau, nền soi Sáng/Tối/Trung tính cho viền |
| Dưới canvas | Nút chính **Tạo ảnh** · **Mở trong Photoshop** · **Lưu** (TIFF16 + JPEG) |
| Phải (thu gọn) | Tinh chỉnh: kéo/scale nền, độ cao horizon, góc và độ đậm bóng, cường độ khớp màu, light wrap, mờ nền, grain, bật/tắt từng đạo cụ phát hiện được, nút “Sửa mask trong Photoshop”. Mọi thay đổi chạy lại từ checkpoint phù hợp |
| Thanh dưới | Giai đoạn đang chạy (G1–G10), tiến độ theo đơn vị việc thật, nút Huỷ, “Offline” |
| Tab ẩn “Báo cáo” | Kết quả QA, cảnh báo tương thích, model + hash, log lỗi chi tiết |

**Trạng thái:**

- **Empty:** hướng dẫn thả 2 ảnh.
- **Chưa đủ điều kiện:** nút Tạo tắt, tooltip ghi lý do.
- **Đang chạy:** tên giai đoạn và tiến độ thật; tách rõ “Đang yêu cầu huỷ…” và “Worker đã dừng”.
- **Lỗi:** một dòng tiếng Việt, không lộ traceback; chi tiết nằm trong tab Báo cáo.
- **Xong:** ✓ kèm danh sách cảnh báo QA nếu có.

Trạng thái luôn có biểu tượng kèm chữ. Không có ô nhập prompt. Có thể thao tác toàn bộ bằng bàn phím. Kiểm tra bằng test offscreen + Agent Desktop trên bản `.app`; UI UX Pro Max dùng một lần để rà bố cục và tương phản.

## 8. Roadmap, Quality Gate, rủi ro, quyết định

8 milestone. S00 chứng minh 4 kỹ thuật CTN trước khi viết code sản phẩm; kỹ thuật nào FAIL sẽ dùng phương án dự phòng đã ghi. Opus: kiến trúc, thuật toán, review, quyết định PASS. Sonnet: code. Graphify dùng từ S03 khi repo lớn.

### 8.1. Milestone

| Mốc | Mục tiêu và việc chính | PASS khi | Dự phòng nếu FAIL |
| --- | --- | --- | --- |
| S00 Foundation + PoC | 7 tài liệu; `.venv` + probe; PoC: (a) action Photoshop xuất mask 16-bit + bù đạo cụ + giải ngược màu trên 3 ảnh thật có bàn/bình/hoa, (b) JSX tạo PSD 16-bit có layer mask, (c) Depth-Anything-V2-Small, (d) tách bóng sàn studio, (e) mặt phẳng sàn + phân lớp Trước/Sau, (f) thăm dò relight lai (mục 9) | Mỗi PoC đạt khi soi 100%; benchmark lệch ≤ 25% so với đặc tả cũ | (a) thêm đạo cụ vào mask bằng tay trong Photoshop; (b) xuất layer TIFF + hướng dẫn; (c) đặt thủ công; (d) chỉ dùng bóng tổng hợp |
| S01 Core | `domain`, `storage`, `workers`, `LocalModelManager`, Coordinator + checkpoint, static gate INV-10/11 | Test bất biến, vòng đời, crash, huỷ xanh 100%; 0 PID sót | — |
| S02 Nhập + UI khung | G1, Swift Vision, cửa sổ 2 ô + canvas + thanh tiến độ | 8 orientation, PNG/TIFF16, ICC; UI offscreen xanh | HEIC 16-bit qua `sips` |
| S03 Tách người | G2–G4: chạy action Photoshop, đọc mask 16-bit, bù đạo cụ, khử viền | Soi tóc tơ, voan, ren, đạo cụ trên nền Sáng/Tối/Đích: không viền trắng; peak RAM ≤ 11.5 GB | Sửa mask tay trong Photoshop |
| S04 Cảnh + đặt người | G5–G7 | Tỷ lệ, horizon và vị trí chân đúng trên bộ golden; phân lớp Trước/Sau đúng ≥ 90% vật thể | Kéo thả thủ công |
| S05 Hòa hợp + xuất | G8–G10, TIFF16 + ICC tag 34675, JPEG, provenance | Bạn không phân biệt được ghép trong bài test mù (mục 8.2); QA tự động xanh | Tắt từng hiệu ứng lỗi |
| S06 Photoshop | Xuất 10 layer + JSX + osascript | PSD mở đúng, 16-bit, ICC đúng, layer 6 khớp 1:1 | Layer TIFF + hướng dẫn |
| S07 Integration + Release | E2E, huỷ/đóng/mở lại/crash-resume, audit offline, `.app`, Agent Desktop | Toàn bộ test xanh trên bản `.app` thật; bạn nghiệm thu | — |

### 8.2. Quality Gate

- **Mỗi commit:** `ruff` + unit + integration + UI offscreen; regression của các mốc trước vẫn xanh.
- **Mỗi milestone:** chạy trên bộ golden; đo RAM bằng psutil (không đo dung lượng đĩa); soi 100% bằng mắt; Agent Desktop từ S02.
- **Test chân thật (S05, S07):** trộn 5 ảnh ghép với 5 ảnh chụp thật cùng bối cảnh nếu có; bạn đoán mù. Mục tiêu: tỷ lệ đoán đúng ≤ 60%.
- **Không chuyển mốc khi chưa PASS.**
- **3-Strike:** (1) Sonnet tìm nguyên nhân gốc rồi sửa; (2) Sonnet giả thuyết khác + test tái hiện + Graphify; (3) Opus review kiến trúc; vẫn lỗi → dừng, báo bạn 2 phương án. Không lặp lại cùng cách sửa.

### 8.3. Rủi ro cần thực nghiệm

1. Khác hướng sáng giữa hai ảnh: không sửa được nếu không vẽ lại người → chỉ cảnh báo. Đây là giới hạn chính của chất lượng.
2. Đạo cụ trắng/xám nhạt trùng phông không tự bù được → sửa mask trong Photoshop. App phụ thuộc Photoshop (phiên bản, chế độ Device, quyền Automation).
3. Tự đặt vị trí phụ thuộc horizon và giả định độ cao máy; phân lớp sai với tán lá, vật thể mảnh → có thanh chỉnh và click đổi lớp.
4. Phóng nền > 2× làm nền mềm hơn người; grain chỉ che được một phần.
5. Photoshop script: hành vi khác nhau theo phiên bản và quyền Automation của macOS.

### 8.4. Quyết định cần bạn duyệt

- [ ] Loại FLUX, Real-ESRGAN; relight sinh chỉ ở dạng lai P1 (mục 9); cắt workflow 6 bước, thư viện tham chiếu, Master Scene, xử lý lô (P1).
- [ ] Đầu ra giữ khung và độ phân giải ảnh người; chỉ nền được scale.
- [ ] Ảnh nền luôn trống; AI tự phân lớp Trước/Sau, bạn click để đổi khi sai. Đặt người theo đo lường đơn ảnh (G7).
- [ ] ICC đầu ra: mặc định theo ICC ảnh người (thường Adobe RGB), JPEG sRGB, cho phép chọn file `.icc` của lab.
- [ ] Cho phép tải Depth-Anything-V2-Small (\~100 MB) vào `LLMLocalAI`.
- [ ] RAW: để P1 hay cần ngay (nếu cần, cho biết đuôi file).
- [ ] Phiên bản Photoshop đang dùng. Đã chốt phương án A: Photoshop là nguồn mask người duy nhất.
- [ ] Bộ ảnh golden: khoảng 10 ảnh người phông trắng (tóc tơ, voan, áo trắng, đạo cụ, toàn thân, bán thân) + 5 ảnh nền trống, có vật thể tiền cảnh và sàn rõ.

## 9. Giải đáp: vì sao vẫn phải tách người khỏi phông trắng

Cách “tái tạo AI toàn ảnh rồi lấy lại chi tiết gốc” **không bỏ được bước tách người**. Nó chỉ dời bước này ra sau và làm nó khó hơn. Ngược lại, chụp trên phông trắng là trường hợp **dễ nhất** của bài toán tách nền.

### 9.1. Lý do kỹ thuật

1. **“Lấy lại chi tiết gốc” cũng là tách nền.** Để dán lại pixel gốc đúng chỗ, phải biết pixel nào thuộc người và thuộc người bao nhiêu phần trăm, tức là vẫn cần mask/alpha. Không có cách đi vòng.
2. **Chi tiết khó là pixel pha trộn.** Một pixel chứa sợi tóc tơ hay voan là một phần người cộng một phần phông trắng. Không có “pixel gốc thuần” để lấy lại: dán nguyên pixel đó vào sẽ mang theo vệt trắng. Cách đúng duy nhất là tính tỷ lệ trộn α và màu thật F. Vì phông trắng đã biết (G2), phương trình I = αF + (1−α)B giải được gần như chính xác. Đây là lợi thế của ảnh phông trắng mà AI sinh ảnh không tận dụng được.
3. **AI tái tạo sẽ vẽ lại đúng những chỗ khó.** Mô hình khuếch tán (diffusion) vẽ lại tóc thành tóc giả, làm mịn da, đổi vân vải và có thể làm lệch khuôn mặt. Đó chính là những dấu hiệu khiến người xem nhận ra ảnh AI. Chỗ nối giữa tóc gốc và tóc AI lại phải tách nền thêm một lần.
4. **Độ phân giải.** Trên 16 GB RAM, mô hình sinh ảnh chạy local chỉ xử lý được khoảng 1–2 MP. Ảnh in cần 24–50 MP nên phải upscale, tức là thêm một lớp chi tiết bịa.
5. **Nền cũng bị vẽ lại.** Ảnh tham chiếu không còn là ảnh thật.

| Tiêu chí | Tách người (đề xuất) | Tái tạo AI rồi lấy lại chi tiết |
| --- | --- | --- |
| Có cần mask/alpha | Có | Có, ở bước lấy lại chi tiết |
| Tóc tơ, voan, ren | Giải theo vật lý với phông đã biết | Bị vẽ lại, mất dữ liệu gốc |
| Khuôn mặt, da, vải | Pixel gốc (chỉ chỉnh màu toàn cục) | Có thể lệch nhận dạng, da bị mịn |
| Độ phân giải | Gốc 1:1 | \~1–2 MP rồi upscale |
| Nền | Ảnh thật | Bị vẽ lại |
| Khớp hướng ánh sáng | Hạn chế (chỉ toàn cục) | Tốt hơn |
| Dấu vết AI | Không có pixel sinh | Có |

### 9.2. Phần đúng trong ý tưởng của bạn: relight lai

AI sinh ảnh giỏi đúng ở chỗ pipeline yếu nhất: **hướng ánh sáng**. Đề xuất giữ ý tưởng này nhưng chỉ lấy phần ánh sáng, không lấy pixel:

1. Sau G4, chạy một mô hình relight local (ứng viên: IC-Light có điều kiện nền, dựa trên SD 1.5) với người đã tách + nền đích, ở khoảng 1 MP.
2. **Không dùng pixel đầu ra.** Chỉ tính bản đồ hệ số sáng tần số thấp: G = làm mờ(ảnh relight) / làm mờ(ảnh gốc). Làm mượt mạnh và giới hạn biên độ ±1 EV.
3. Phóng G lên độ phân giải gốc rồi nhân vào người gốc trong không gian tuyến tính. Đây là kỹ thuật tách tần số mà retoucher vẫn dùng.

Kết quả: hướng sáng và màu sáng trên người đổi theo cảnh, còn mọi chi tiết (sợi tóc, lỗ chân lông, vân vải, khuôn mặt) vẫn là pixel gốc. Trong PSD, G là một layer Multiply riêng, tắt được.

Giới hạn: không tạo được bóng sắc cạnh trên mặt, không đảo được hướng sáng ngược 180°, và có thể làm sai khối mặt nếu biên độ lớn. Trạng thái: **CTN**. Đề xuất để P1 và thăm dò PoC ở S00. Cần thêm mô hình (khoảng 2–4 GB, chưa đo trên MPS) và cần kiểm tra giấy phép.

### 9.3. Kết luận

Giữ tách người làm nền móng. Nhờ phông trắng đã biết, đây là cách giữ tóc và voan tốt nhất, không làm chúng hỏng. Thêm relight lai như một tuỳ chọn để khắc phục điểm yếu về hướng sáng.
