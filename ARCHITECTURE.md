# ARCHITECTURE — AI Background Studio Ultimate

Thuật toán chi tiết: đặc tả v2 (mục 4–9), **trừ các điểm đã đính chính ở mục 14 của tài liệu này (mục 14 thắng v2)**. Tài liệu này chốt kiến trúc đã duyệt, ranh giới module, hợp đồng dữ liệu. **CTN** = chưa đo, chốt ở S00a/S00b. Không thay đổi kiến trúc khi chưa cập nhật tài liệu này và được duyệt.

## 1. Tech stack (đã duyệt)
| Thành phần | Lựa chọn | Lý do |
|---|---|---|
| Ngôn ngữ chính | Python 3.12 qua `uv` + `.venv` | Toàn bộ thuật toán ảnh (numpy, OpenCV, scipy). `python3` mặc định của máy là 3.14.7 nên bắt buộc ghim 3.12 (`~/.local/bin/python3.12` có sẵn) |
| UI | PySide6 ≥ 6.8 | Canvas zoom/pan, kéo thả, test offscreen; không cần bridge IPC cho preview |
| Suy luận | PyTorch MPS | M1 Pro; `PYTORCH_ENABLE_MPS_FALLBACK=1` |
| Native | Swift 6.3.3: `native/vision_people` (Vision), `native/launcher` (file chạy `.app`) | Vision 2D/3D chỉ có ở Swift; launcher Swift để macOS gán quyền Automation cho app (CTN) |
| Photoshop | `osascript` → `do javascript` (ExtendScript JSX) | Mask Refine Hair + dựng PSD. Khả thi trên Photoshop 28.0.0 là **CTN** (S00a-1). Dự phòng dài hạn UXP (P1) |
| Lưu trữ | Hệ thống file + JSON | Không DB, không server (mục 6) |
| Test/lint | `unittest` + `ruff` | Không thêm thư viện test |

Phiên bản khoá (S00-01 đã kiểm trên macOS 26.7.1 / Python 3.12.11; ghim chính xác trong `pyproject.toml`). **Đổi 2026-11-22 (duyệt):** `torch==2.6.0`, `torchvision==0.21.0` (thay 2.5.1/0.20.1 để nạp được ViTMatte `.bin`, CVE-2025-32434); thêm `timm`, `kornia`, `einops` (runtime BiRefNet, Apache-2.0/Apache-2.0/MIT, O11). Còn lại: `transformers==4.56.2`, `numpy==1.26.4`, `opencv-python-headless==4.11.0.86`, `scipy`, `scikit-image`, `tifffile`, `Pillow`, `pillow-heif`, `PySide6>=6.8`, `psutil>=6.0`. Bỏ: `diffusers`, `accelerate`, `rawpy`. Ghim patch Python cụ thể (ví dụ 3.12.8) trong `.python-version`.

**Rủi ro ma trận phiên bản (kiểm ở S00-01, không đoán):**
- transformers ≥ 4.50 từ chối `torch.load` trọng số `.bin`/`.pth` khi torch < 2.6 (vá CVE-2025-32434). Kiểm từng model trong `LLMLocalAI` có `.safetensors` hay không; không có → đề xuất nâng torch ≥ 2.6 (cần duyệt), không tự chuyển đổi trọng số.
- Mỗi model có thể cần gói runtime riêng chưa có trong ma trận: SAM 2.1 (gói `sam2` + `hydra-core`, `iopath` nếu thư mục là checkpoint gốc; hoặc lớp Sam2 của transformers nếu là định dạng HF), BiRefNet (mã `trust_remote_code` trong thư mục model, có thể cần `timm`, `kornia`, `einops`). Kiểm định dạng thư mục và liệt kê gói thiếu; cài chỉ khi được duyệt (đọc giấy phép).
- `trust_remote_code` chỉ được bật cho thư mục model cục bộ đã ghi SHA-256 mã `.py` kèm theo vào provenance.

### 1.1 Đọc/ghi ảnh và quản lý màu (đính chính)
`Pillow` **không có chế độ ảnh RGB 16-bit/float**: đọc PNG RGB 16-bit bằng Pillow tự hạ xuống 8-bit (vi phạm INV-08). Vì vậy:
| Việc | Công cụ | Ghi chú |
|---|---|---|
| TIFF 8/16-bit (gồm planar) | `tifffile` | Đọc ICC tag 34675, Orientation tag 274 |
| PNG 16-bit | `cv2.imread(..., IMREAD_UNCHANGED)` | BGR → RGB; ICC/`cICP`/`sRGB`/`gAMA` đọc bằng bộ phân tích chunk riêng (stdlib `zlib`/`struct`) |
| JPEG | `Pillow` (8-bit là đúng định dạng) | `ImageOps.exif_transpose` **không** dùng; xoay do P1 làm một lần |
| HEIC | `pillow_heif` với `convert_hdr_to_8bit=False`, xuất thẳng numpy | libheif đã áp `irot/imir` → **bỏ qua** EXIF Orientation để tránh xoay hai lần (CTN: kiểm bằng ảnh mẫu 8 hướng) |
| Ghi TIFF16 + ICC | `tifffile` (`extratags` 34675, **Deflate (`zlib`) + predictor 2** — không dùng LZW vì cần thêm `imagecodecs`; duyệt 2026-11-22) | Layer có alpha: `extrasamples` = unassociated |
| Ghi JPEG | `Pillow` (`quality=95`, `subsampling=0`, `icc_profile`) | Dither tam giác làm trong numpy trước khi lượng tử hoá |
| Chuyển đổi ICC 16-bit/float | **ColorSync/vImage qua Swift CLI `native/colorsync`** hoặc `liblcms2` qua `ctypes` (`TYPE_RGB_16`, `TYPE_RGB_FLT`) — chọn một ở S00-01 theo sai số ≤ 1 LSB | `PIL.ImageCms` chỉ dùng cho 8-bit; profile LUT của lab bắt buộc qua CMM thật |

Thứ tự xác định không gian màu nguồn: ICC nhúng → nclx/CICP (HEIC, PNG `cICP`) → chunk `sRGB`/`gAMA`+`cHRM` (PNG) → EXIF ColorSpace → mặc định sRGB kèm ⚠ "thiếu thông tin màu". ICC hỏng → ⛔ trừ khi người dùng chọn gán sRGB (ghi provenance).

## 2. Architecture overview
Ứng dụng desktop một tiến trình UI + các tiến trình con điều phối bởi scheduler DAG tĩnh. UI không chứa nghiệp vụ và không import torch.

**Mô hình tiến trình (đính chính):**
| Tiến trình | Chạy gì | Trần bộ nhớ |
|---|---|---|
| UI (PySide6) | Scheduler (chỉ điều phối), canvas, ảnh proxy ≤ 1536 px. **Không** chạy node nào trên ảnh độ phân giải đầy đủ | ≤ 1.5 GB |
| Compute worker (numpy/OpenCV, không torch) | Mọi node "nhẹ" ở độ phân giải đầy đủ: P1, P3, P5, P6, S1, S3, S5, J1, J3–J7 | Theo MemoryGovernor (CTN, đo S00-13) |
| Model worker (torch MPS) | P4-BiRefNet, S2, S4a, S4b, J2 | ≤ 6 GB, giảm động |
| Photoshop (không phải tiến trình con) | P4, sửa mask, PSD | Đo, không điều khiển |

Lý do: P3 (IRLS) và P6 (foreground estimation đa mức) trên ảnh 45–61 MP cần vài GB và giữ GIL; chạy trong tiến trình UI sẽ vượt 1.5 GB và làm treo UI. Compute worker và model worker **không chạy đồng thời** khi tổng ngân sách không đủ (MemoryGovernor quyết định).
**Quy tắc import:** torch/transformers chỉ được import bên trong entrypoint của model worker (import trễ). Test bắt buộc: sau `import abs_studio.app` thì `'torch' not in sys.modules`.

```
 app/ (PySide6) ──► pipeline/ (Scheduler DAG · LocalModelManager · ProcessRegistry · MemoryGovernor)
                         │ gọi
                         ▼
               adapters/ (hàm thuần: person · scene · compose · geometry · color · photoshop)
                         │ chạy nặng trong
                         ▼
               workers/ (tiến trình con, IPC JSON-lines, memmap)   native/vision_people (CLI)
                         │ đọc/ghi
                         ▼
               storage/ (job, cache theo hash, manifest, checkpoint)  ◄── domain/ (thực thể, INV, DAG)
```
Phụ thuộc một chiều: `domain ← storage ← adapters ← workers ← pipeline ← app`; không vòng import (kiểm bằng test).

**Pipeline DAG (18 node: P1–P6, S1–S5, J1–J7; khai báo tĩnh trong `domain/`):**
```
Nhánh người: P1 → P2(Vision) ; P1 → P4(Photoshop | BiRefNet) → P3 → P5 → P6
Nhánh cảnh : S1 → S2(depth) → S3(sàn, chân trời) ; S1 → S4a(SAM image embedding, cache theo hash cảnh)
             S4a, S2, điểm click → S4b(SAM decoder theo điểm)   [chỉ khi click]
             S5(ánh sáng) ← S1, S3  [hướng sáng = tham số thủ công trong MVP, xem O5]
Nhánh ghép : J1(đặt người) → J3(màu) · J4(bóng) · J5(quang học) → J6(ghép+QA) → J7(xuất)
             J2(Trước/Sau) chỉ chạy khi người dùng click chọn vật thể
```
Đếm node vẫn là 18 (S4 gồm hai pha S4a/S4b dùng chung một mã node trong DAG; checkpoint riêng từng pha).
Thứ tự model nặng trong lần Tạo, không chồng lấn: P4 (Photoshop hoặc BiRefNet) → S2 depth → S4a SAM encoder. Khi click: S4b (SAM decoder) → J2 ViTMatte — mỗi click tối đa hai lần nạp model; worker SAM được giữ ấm trong một "phiên click" (hết 60 giây không click hoặc cần model khác → giải phóng) nếu MemoryGovernor cho phép (CTN). Tinh chỉnh chỉ chạy lại nhánh ghép từ node bị ảnh hưởng.
**J1 trong MVP không có S4 tự động:** bản đồ sàn trống = inlier sàn (S3) trừ các vật thể người dùng đã click; luật "chân nằm trên vật thể chạm sàn" chỉ áp cho vật đã click. Báo cáo ghi ⚠ "sàn trống chưa loại đồ vật — kiểm tra vị trí chân". Bán thân: Z_sau tính trên toàn bộ pixel cảnh sau silhouette (không tách được vật Trước nếu chưa click).
**Ánh xạ click:** toạ độ click trên canvas → ảnh cảnh qua nghịch đảo (s, t, xoay roll). Click trúng pixel có α_người > 0.5 → bỏ qua kèm gợi ý "click vào vật, không vào người".

## 3. Cấu trúc thư mục dự kiến
```text
AI Background Studio Ultimate/
├── CLAUDE.md  PRD.md  ARCHITECTURE.md  DESIGN.md  RULES.md  TASKS.md  PROGRESS.md
├── pyproject.toml  .env.example
├── native/{vision_people,launcher}/main.swift   (+ native/colorsync/ nếu S00-01 chọn ColorSync)
├── src/abs_studio/
│   ├── domain/     entities.py enums.py errors.py invariants.py dag.py policy.py
│   ├── storage/    jobs.py cache.py manifest.py checkpoint.py hashing.py
│   ├── adapters/
│   │   ├── person/     p1_ingest.py p2_vision.py p3_background.py p4_mask.py p5_props.py p6_matte.py
│   │   ├── scene/      s1_ingest.py s2_depth.py s3_geometry.py s4_segment.py s5_light.py
│   │   ├── compose/    j1_place.py j2_layers.py j3_harmonize.py j4_shadow.py j5_optics.py j6_composite.py j7_export.py
│   │   ├── geometry/   (mô hình hình học đặt người, chỉ số tương thích)
│   │   ├── color/      (ICC, CAT16, nén gamut, tuyến tính hoá)
│   │   └── photoshop/  runner.py get_mask.jsx export_edit_mask.jsx build_psd.jsx lib/json2.js
│   ├── workers/    entry.py ipc.py watchdog.py
│   ├── pipeline/   scheduler.py model_manager.py registry.py memory_governor.py modes.py
│   └── app/        main_window.py canvas.py panels/ widgets/ i18n_vi.py
├── tools/          probe_env.py bench_memory.py
├── tests/{unit,integration,ui,golden}/
└── packaging/
```
Tên file là dự kiến; Sonnet có thể tách/gộp nếu giữ nguyên trách nhiệm module (mục 4) và ghi lại trong `PROGRESS.md`.
Dữ liệu chạy (ngoài repo): `~/Pictures/AI Background Studio/Jobs/<YYYYMMDD_HHMMSS>_<6 ký tự ngẫu nhiên>/{inputs,stages/<node>,render,manifest.json,provenance.json}` và `~/Pictures/AI Background Studio/Cache/{person,scene}/<hash>/`.
**File xuất cho người dùng không nằm trong thư mục job**: Lưu ghi vào thư mục người dùng chọn qua hộp thoại Lưu (mặc định `~/Pictures/AI Background Studio/Xuất/`), kèm `provenance.json` cùng tên. `render/` trong job chỉ là bản nháp nội bộ. Dọn job không bao giờ đụng thư mục xuất (INV-17).

## 4. Module responsibilities
| Module | Trách nhiệm (một câu) | Không được làm |
|---|---|---|
| `domain/` | Thực thể, enum, lỗi, bất biến INV-01..17, PolicyGate, định nghĩa DAG. Chỉ stdlib + `numpy` (cần cho hàm kiểm INV-05 trên mảng) | Import module khác của dự án, I/O, torch |
| `storage/` | Thư mục job, cache theo hash, manifest nguyên tử, checkpoint, SHA-256, dọn job/cache cũ | Thuật toán ảnh |
| `adapters/person` | P1–P6: nhập, Vision, phông, mask, đạo cụ, giải α/F | Đọc ảnh cảnh |
| `adapters/scene` | S1–S5: nhập cảnh, depth, sàn/chân trời, SAM theo điểm click, ánh sáng | Đọc ảnh người |
| `adapters/geometry` | Công thức `s = m_p·Z/f_s`, chọn q, khoảng khả thi bán thân, chỉ số r/Δv | I/O, torch |
| `adapters/color` | Tuyến tính hoá theo ICC, CAT16, nén gamut, mã hoá khi xuất | Quyết định bố cục |
| `adapters/compose` | J1–J7: đặt, Trước/Sau, hòa hợp màu, bóng, quang học, ghép + QA, xuất | Sinh pixel trên người |
| `adapters/photoshop` | Chạy JSX qua osascript, `status.json`, timeout, file cờ huỷ. **Ngoại lệ có chủ đích** của quy tắc "adapters là hàm thuần": đây là adapter I/O duy nhất, mọi I/O tường minh qua tham số | Thao tác `activeDocument`; dùng clipboard |
| `workers/` | Entrypoint compute worker và model worker, IPC JSON-lines, memmap, tự thoát khi cha chết | Nghiệp vụ; import torch ngoài model worker |
| `pipeline/` | Scheduler DAG (chạy/huỷ/tiếp tục), LocalModelManager, ProcessRegistry, MemoryGovernor, chế độ preview/final | Vẽ UI |
| `app/` | PySide6: cửa sổ, canvas, panel, trạng thái; chuyển sự kiện người dùng thành lệnh scheduler | Nghiệp vụ, import torch |
| `native/vision_people` | CLI Vision: mặt, landmark, yaw, pose 2D/3D → JSON | Ghi file ngoài stdout/đường dẫn được chỉ định |
| `native/launcher` | File chạy `.app`, gán quyền Automation, khởi chạy `.venv/bin/python` | Nghiệp vụ |

## 5. Module contracts và data flow
Quy ước: ảnh tuyến tính = float32 linear Rec.2020, HxWx3; α = float32 HxW trong [0,1]; mask Photoshop = TIFF xám 16-bit giá trị thô; mảng lớn lưu `np.memmap` trong `stages/<node>/`. Mỗi node ghi `result.json` (tham số, cảnh báo, hash đầu vào) cùng tệp dữ liệu.

| Node | Vào | Ra (trong `stages/<node>/`) | Tiến trình nặng |
|---|---|---|---|
| P1 | file ảnh người | ảnh tuyến tính, **bản chuẩn hoá TIFF16 đã xoay + ICC**, preflight (clip, độ đều, bit, 4:2:0, gain map) | — |
| P2 | P1 | mặt, landmark, yaw, pose 2D/3D, chế độ, tư thế, mốc `m_p` | Vision (nhẹ) |
| P4 | bản chuẩn hoá P1 | α_PS (TIFF xám 16-bit cùng kích thước; lệch → ⛔) | Photoshop hoặc BiRefNet |
| P3 | P1, P4 | B(x,y), bản đồ clip C, điểm trắng studio | — |
| P5 | P3, P4 | α₀, danh sách đạo cụ (Giữ/Bỏ), bản đồ bóng studio S | — |
| P6 | P3, P5 | α, F (tuyến tính), (de-rim: P1) | — |
| S1 | file ảnh cảnh | ảnh tuyến tính, hồ sơ nhiễu/độ nét; Vision xác nhận không có người | — |
| S2 | S1 | depth metric, `f_s` | model depth |
| S3 | S2 | mặt phẳng Π, `H_cs`, θ, φ, chân trời, bản đồ sàn trống | — |
| S4a | S1 | image embedding SAM (cache theo hash cảnh) | SAM 2.1 encoder |
| S4b | S4a, S2, điểm click | mask vật thể + độ sâu + điểm chạm sàn | SAM 2.1 decoder |
| S5 | S1, S3 | màu nguồn sáng, mức sáng, haze, tỷ lệ ambient; hướng sáng = tham số thủ công (đo tự động: CTN/O5) | — |
| J1 | P2, P6, S3 | `s`, `t`, xoay bù roll (chỉ nền), `Z_p`, chỉ số s/s*, r, Δv | — |
| J2 | J1, S4 | lớp Trước/Sau, (F_o, α_o) | ViTMatte-B |
| J3 | J1, P3, P6, S5 | người đã hòa hợp, light wrap | — |
| J4 | J1, P5, S3, S5 | layer bóng (tiếp xúc + AO; bán thân: bóng mềm phía sau) | — |
| J5 | J1, J2, S1, S2 | nền đã xử lý (scale, xoay, DOF), grain | — |
| J6 | J2–J5 | ảnh ghép tuyến tính, báo cáo QA | — |
| J7 | J6 | `render/` trong job; khi Lưu: TIFF16, JPEG, `<tên>_layers/` + `layers.json`, provenance vào thư mục người dùng chọn; PSD/PSB khi bấm nút | Photoshop (PSD) |

**Hợp đồng worker (IPC JSON-lines):**
- Kênh giao thức là **fd 3** (pipe riêng do cha tạo); `sys.stdout` của worker bị chuyển sang stderr ngay khi khởi động, vì cảnh báo/`print` của torch, transformers sẽ làm hỏng giao thức nếu đi chung stdout. stderr → file log.
- `{"cmd":"run","node":"S2","job":"<path>","gen":17,"params":{...}}` → luồng `{"event":"progress","unit":"tile","done":3,"total":12}` → `{"event":"done","gen":17,"outputs":[...],"warnings":[...]}` hoặc `{"event":"error","gen":17,"code":"...","message_vi":"..."}`. `gen` (generation id) để scheduler loại kết quả lỗi thời.
- Ghi mảng lớn: ghi `*.tmp` → `flush` → fsync → `os.replace` **trước** khi gửi `done`; bên đọc chỉ mở file có trong `outputs`.
- Huỷ: `{"cmd":"cancel"}` (hợp tác, kiểm giữa các tile) → sau 10 giây SIGTERM → sau 10 giây nữa SIGKILL cho **cả process group** (worker khởi chạy bằng `start_new_session=True`, giết bằng `os.killpg`).
- Phát hiện cha chết: luồng watchdog trong worker chặn đọc stdin; EOF (cha đóng pipe hoặc chết) → `os._exit`. Dự phòng: `kqueue` `NOTE_EXIT` trên PID cha.

**Hợp đồng Photoshop:**
- Vào = bản chuẩn hoá TIFF16 + `params.json` UTF-8 chứa `nonce` ngẫu nhiên của lần chạy; ra = tệp đích + `status.json` `{nonce, ok, code, message}`. App xoá `status.json` cũ trước khi chạy, chỉ tin `status.json` có đúng `nonce`, không tin mã thoát osascript.
- JSX là ES3: **không có `JSON`** → dùng `lib/json_es3.jsx` tự viết (parse đệ quy, không `eval`; `json2.js` gốc dùng `eval` sau kiểm regex nên không dùng); đọc file với `encoding = "UTF-8"`; ghi `status.json` qua file tạm rồi `File.rename`.
- Gọi: `osascript <runner.applescript> <đường dẫn JSX> <đường dẫn params.json>`; AppleScript nhận qua `on run argv` và bọc `with timeout of N seconds` (mặc định AppleEvent chỉ 120 giây, ngắn hơn timeout P4).
- Tiền kiểm trước mỗi bước: Photoshop có đang bận/có hộp thoại modal không (gọi nhẹ với timeout ngắn); bận → ⚠ "Photoshop đang bận, hãy đóng hộp thoại" và chờ, không xếp hàng mù.
- Select Subject phải chạy chế độ **Device** (thiết bị), không Cloud: script đọc tuỳ chọn xử lý; nếu là Cloud và không ép được về Device → ⛔ "Photoshop đang đặt xử lý trên đám mây — đổi sang Thiết bị" (INV-10). Cách đọc/ép tuỳ chọn qua script là **CTN** (S00-02).
- Không dùng clipboard (sao mask bằng duplicate channel/`Document.duplicate`), không đổi lịch sử của document người dùng đang mở.
- Photoshop 16-bit thực chất là **15 bit + 1 (0..32768)**: so khớp "1:1" với Photoshop nghĩa là khớp hình học, sai số giá trị ≤ 1/32768; thang giá trị trong TIFF16 do Photoshop ghi ra (0..65535 hay 0..32768) là **CTN**, kiểm ở S00-02 bằng ảnh dải xám đã biết.

## 6. Database / storage
Không DB. Lý do: một người dùng, dữ liệu là file ảnh lớn và JSON nhỏ.
- `manifest.json` (có `schema_version`, ghi nguyên tử), checkpoint theo node, `provenance.json` (INV-12).
- Khoá cache node = SHA-256(khoá node cha, tham số, **phiên bản code node**, hash trọng số model, **phiên bản công cụ ngoài**). Đổi tham số chỉ chạy lại node đó và các node con.
  - Phiên bản code node = SHA-256 nội dung các file mã nguồn của node (tự tính lúc chạy, không đặt tay để tránh quên tăng → cache cũ bị dùng âm thầm).
  - Công cụ ngoài: P4 gồm phiên bản Photoshop + tên action/set + chế độ Device; P2/S1 (Vision) gồm bản build macOS; P4-BiRefNet và các node model gồm hash trọng số.
  - Phiên bản code của cả app trong provenance: commit git nếu có repo, nếu không thì SHA-256 cây `src/` (O9).
- Giữ 10 mục gần nhất mỗi cache nhánh, 20 job gần nhất (đếm số mục, **không đo dung lượng**). Dọn job/cache = chuyển vào **Thùng rác** (`NSFileManager.trashItem` qua launcher Swift hoặc `send2trash` nếu được duyệt), không xoá vĩnh viễn; không bao giờ đụng thư mục xuất (INV-17).
- **Dữ liệu giữ lại sau khi xuất** (cần để tinh chỉnh lại không phải chạy lại phần nặng): α_PS (P4, bắt buộc — tạo lại cần Photoshop), α và F của P6 dạng TIFF16, depth S2 (float16), embedding S4a, mọi `result.json`. Xoá: memmap float32 trung gian của J3–J6.
- Hash trọng số model: cache theo (inode, kích thước, mtime) để không băm lại ~1 GB mỗi lần `acquire`; băm lại khi một trong ba thay đổi.
- `inputs/` là bản sao byte-for-byte; file nguồn không bao giờ bị ghi.
- **Một phiên bản app:** khoá `fcntl.flock` trên `~/Pictures/AI Background Studio/.lock`; mở phiên thứ hai → đưa cửa sổ cũ lên trước và thoát (INV-09).
- Ghi bền trên macOS: `fsync()` không đảm bảo dữ liệu xuống đĩa → dùng `fcntl(fd, F_FULLFSYNC)`, file tạm cùng thư mục đích, `os.replace`, rồi fsync thư mục; lỗi giữa chừng → xoá file tạm.

## 7. Error handling
- Hệ phân cấp lỗi trong `domain/errors.py`: `InvariantViolationError`, lỗi nhập, lỗi worker, lỗi Photoshop, lỗi tài nguyên. Mỗi lỗi có mã + thông điệp tiếng Việt một dòng; traceback chỉ vào log (tab Báo cáo).
- Mức: ✓ (ok), ⚠ (cảnh báo, vẫn chạy), ⛔ (chặn kết quả hoặc node). QA không chặn trừ lỗi nghiêm trọng.
- Không giả thành công (INV-13): thiếu model, ICC lỗi, cảnh không tương thích → ⚠/⛔ kèm lý do.
- Photoshop: timeout theo bước (P4: 180 giây, lần đầu khởi động 300 giây; **CTN**), quá hạn → ⛔ không kill Photoshop; lỗi -1743 → hướng dẫn mở Cài đặt → Quyền riêng tư → Tự động hoá. Thiếu Photoshop → ⛔ và đề nghị dự phòng BiRefNet (D3).
- Hết đĩa: bắt `OSError` errno 28, dừng node, báo, tiếp tục từ checkpoint. Hết đĩa **bên trong Photoshop** (khi lưu PSB) không thành `OSError` của Python: JSX bắt lỗi lưu và ghi `status.json` `code="disk_full"` (CTN: thông điệp lỗi của Photoshop).
- Kết quả lỗi thời: mỗi lần Tạo/Tinh chỉnh tăng `gen`; kết quả có `gen` cũ bị bỏ, không hiển thị.

## 8. Concurrency và resource management
- **INV-09:** tối đa 1 tiến trình nặng mỗi lúc (model worker hoặc bước Photoshop). Hiện thực bằng Semaphore(1) trong LocalModelManager; node nhẹ chạy trong compute worker (mục 2), không trong tiến trình UI.
  - Định nghĩa: "bước Photoshop" = khoảng thời gian một script JSX của app đang chạy. Photoshop **mở nhưng rảnh** không giữ Semaphore, nhưng bộ nhớ của nó luôn được MemoryGovernor tính vào ngân sách.
  - Compute worker không giữ Semaphore nhưng phải xin ngân sách bộ nhớ từ MemoryGovernor trước mỗi node độ phân giải đầy đủ.
- **MemoryGovernor** (D8, bắt buộc vì ngân sách v2 3.5 + 1.5 + 6 + 6 = 17 GB vượt 16 GB):
  - Đo `phys_footprint` (`proc_pid_rusage`), `torch.mps.driver_allocated_memory()` (trong model worker) và mức memory pressure hệ thống (`kern.memorystatus_vm_pressure_level`). Đọc `phys_footprint` của **Photoshop** (tiến trình không phải con, hardened runtime) qua `proc_pid_rusage` là **CTN** (S00-13); không đọc được → dùng memory pressure hệ thống làm tín hiệu chính.
  - Photoshop cần ở P4, sửa mask và PSD. Trước worker nặng, nếu Photoshop còn mở và ngân sách không đủ → thông báo mời người dùng thoát Photoshop; **app không tự kill Photoshop**.
  - Trần worker mặc định 6 GB, giảm động theo số đo thật (S00a-2(g)). `PYTORCH_MPS_HIGH_WATERMARK_RATIO` là **tỷ lệ** so với `recommendedMaxWorkingSetSize` của GPU, không phải số GB: worker đọc giá trị này (Metal) rồi tính tỷ lệ = trần / giá trị đó.
  - UI ≤ 1.5 GB, preview ≤ 1536 px.
- Ảnh lớn: tile hoặc `np.memmap`; mục tiêu một bản float32 đầy đủ trong RAM mỗi lúc (32 MP RGBA ≈ 512 MB; 61 MP ≈ 976 MB). Kích thước ảnh người tối đa được hỗ trợ: chốt ở S00-13 theo số đo (CTN); vượt → ⛔ kèm lý do, không tự hạ độ phân giải (INV-08).
- Đóng app: SIGTERM → chờ 10 giây → SIGKILL toàn bộ tiến trình con đã đăng ký trong ProcessRegistry; kiểm 0 PID sót.
- Preview: J1–J6 trên proxy ≤ 1536 px khi tinh chỉnh; render đầy đủ khi Lưu / Mở trong Photoshop / người dùng bấm "Render đầy đủ".
  - Mọi tham số có kích thước không gian (bán kính DOF, bề rộng light wrap, bán kính bóng tiếp xúc/AO, kích thước hạt grain) lưu theo **đơn vị vật lý hoặc chuẩn hoá theo m_p**, quy đổi ra pixel theo độ phân giải đang render; không lưu bằng pixel.
  - Zoom 100% khi chưa có render đầy đủ: hiển thị proxy phóng to kèm nhãn "Bản xem trước — chưa phải 100% thật" và nút "Render đầy đủ"; không giả là ảnh thật 100%.
- Quản lý màu khi hiển thị: canvas chuyển ảnh tuyến tính → profile màn hình (`QColorSpace`/`QImage.convertToColorSpace`, định dạng 16-bit `Format_RGBA64`); hành vi màu của cửa sổ Qt trên màn hình P3 là **CTN**, kiểm ở S02-05 bằng ảnh thử có màu ngoài sRGB.

## 9. Dependency management
Ghim phiên bản trong `pyproject.toml`; dùng `uv` + `.venv` Python 3.12. Không thêm dependency khi chưa ghi lý do và được duyệt trong `PROGRESS.md`. Không dùng thư viện ghi PSD của Python (`psd-tools`, `pytoshop`). Quét license mỗi dependency/model mới trước khi thêm. Model depth mới (D5) có thể kéo thêm gói riêng → phải duyệt. Static gate cấm import network client trong runtime.

## 10. Security
Offline (INV-10): static gate chỉ quét mã dự án, không quét thư viện; vì vậy model worker còn phải (1) đặt `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HF_DATASETS_OFFLINE=1` trước khi import, (2) gọi `from_pretrained(..., local_files_only=True)`, (3) cài chốt chặn socket (thay `socket.socket.connect` bằng hàm ném lỗi) ngay đầu entrypoint; audit S07-03 kiểm thêm bằng `lsof -i` trong lúc chạy. Photoshop: Select Subject chế độ Device (mục 5); bản thân Photoshop có kết nối mạng (bản quyền Adobe) nằm ngoài phạm vi kiểm soát của app, ghi rõ trong báo cáo audit. Không tự tải model; Photoshop chỉ mở bản chuẩn hoá, không `activeDocument` (INV-15); tham số script qua JSON UTF-8, không nối chuỗi lệnh; không ghi vào `LLMLocalAI`; file nguồn bất biến (INV-01); không ghi đè file xuất khi chưa xác nhận (INV-16); không đưa dữ liệu người dùng ra ngoài máy; không lưu secret.

## 11. Recovery và rollback
- Mỗi node là đơn vị checkpoint; crash/huỷ → tiếp tục từ node dở (không rollback trạng thái ngoài thư mục job).
- Tạo lại: xoá checkpoint của node bị ảnh hưởng và con của nó; không đụng `inputs/`.
- Photoshop lỗi/treo: bộ layer TIFF + `layers.json` vẫn còn để mở tay.
- **Sửa mask (đính chính):** app không tự đọc layer mask từ PSD/TIFF nhiều layer (không có thư viện đọc PSD được duyệt). Luồng: `get_mask` mở bản chuẩn hoá + mask thành `stages/P4/edit/edit.psd` → người dùng sửa, **lưu** trong Photoshop → bấm **"Xong sửa mask"** trong app → `export_edit_mask.jsx` mở `edit.psd` bằng `open()` (INV-15), xuất layer mask ra TIFF xám 16-bit, đóng không lưu, ghi `status.json` → app kiểm kích thước rồi chạy lại từ P5. Người dùng đóng mà không lưu → JSX báo "mask chưa thay đổi". Có nút Huỷ sửa.
- Crash giữa bước Photoshop: script vẫn chạy xong trong Photoshop; khi mở lại, app bỏ `status.json` không khớp `nonce` và chạy lại bước đó.
- Khởi động sau crash: đọc ProcessRegistry của phiên trước; PID còn sống **và** thời điểm khởi tạo khớp bản ghi (tránh PID bị tái dùng) → SIGTERM/SIGKILL.
- Manifest: temp → fsync → replace; manifest hỏng → dựng lại từ thư mục `stages/` + báo ⚠.
- Phiên bản schema mới → migrate hoặc từ chối mở job cũ với thông báo rõ.

## 12. Graphify integration
Công cụ đã có: `~/.local/bin/graphify` (xác minh: lệnh `explain`, `path`, `diagnose`, `install`, `clone`; đồ thị mặc định `graphify-out/graph.json`). Cách xây đồ thị qua skill `/graphify` (cài bằng `graphify install --platform claude`) là **CTN**, kiểm ở S03; chưa cài trong bước tài liệu này.
Chính sách: dùng từ S03 khi repo đủ lớn để định vị code đúng phạm vi (`graphify explain "<module>"`, `graphify path "A" "B"`) thay vì quét thư mục. Không xây lại đồ thị mỗi task; chỉ khi cấu trúc module đổi. `graphify-out/` là sản phẩm phái sinh, không commit.

## 13. Local LLM Manager (`pipeline/model_manager.py`)
Ứng dụng có Local AI (depth, SAM, ViTMatte, BiRefNet), nên bắt buộc có LocalModelManager.
| Hạng mục | Quy định |
|---|---|
| Thư mục model | `/Users/phuthanh/LLMLocalAI` (chỉ đọc): `matting/{BiRefNet_HR-matting, sam2.1-hiera-base-plus, vitmatte-base-composition-1k}`, `depth/{Depth-Anything-V2-Metric-Hypersim-Small, Depth-Anything-V2-Metric-Hypersim-Base}` (tải 2026-11-23, S00-10); depth và các model mới: thêm vào đây **chỉ khi được phép** |
| API | `acquire(model_id) → handle` (chờ Semaphore, spawn worker, nạp trọng số, kiểm hash) · `release(handle)` (gửi `shutdown`, chờ thoát, xác nhận PID chết) · `status()` |
| Đồng thời | Semaphore(1) cho mọi tiến trình nặng, gồm cả Photoshop |
| Vòng đời | Worker thoát hẳn trước khi nạp model sau; giải phóng khi xong node, khi huỷ, hoặc khi đóng app |
| Không tự tải | Thiếu model → ⛔ "thiếu model X"; không gọi mạng |
| Provenance | Ghi tên model + SHA-256 trọng số vào `provenance.json` |
| Cấu hình | Trần bộ nhớ theo MemoryGovernor (tỷ lệ watermark tính như mục 8); `PYTORCH_ENABLE_MPS_FALLBACK=1`; biến offline + `local_files_only` + chốt socket (mục 10) |
| Phiên click | Worker SAM/ViTMatte có thể giữ ấm trong phiên click (mục 2); vẫn tuân Semaphore(1) |
| Tái lập | MPS không bảo đảm kết quả bit-exact giữa các lần chạy; provenance ghi điều này, cache dựa trên khoá chứ không dựa trên so sánh kết quả |

## 14. Đính chính đặc tả v2 (thắng v2 khi mâu thuẫn)
Nguồn: rà soát kỹ thuật 2026-11-22 (`PROGRESS.md` mục 13). Mục nào ghi CTN thì chốt bằng số đo, không đoán.

### 14.1 Hình học đặt người
| Mã | Đính chính |
|---|---|
| G-1 | Với máy cảnh gần ngang, toàn thân: `Z(q) = f_s·H_cs/(v_q − v_h)` nên `s = m_p·H_cs/(v_q − v_h)` — **f_s triệt tiêu**. Tỷ lệ người chỉ phụ thuộc `H_cs` và chân trời; depth metric chỉ là một cách ước lượng `H_cs`. Hệ quả: S00-11 đo **sai số `H_cs` và chân trời** cùng sai số chiều cao; ô "Độ cao máy cảnh" là điều khiển chính, hiển thị rõ trong nhóm Đặt người |
| G-2 | DA-V2 Metric không ước lượng tiêu cự; thang metric của nó gắn với FOV lúc huấn luyện. Không ghép f_s từ EXIF với depth DA-V2 để chiếu ngược khi chưa có quy tắc hiệu chỉnh được kiểm ở S00-11. Depth Pro tự ước lượng tiêu cự |
| G-3 | `f_p` từ EXIF sai khi ảnh người đã bị crop. Phát hiện crop: so `PixelXDimension`/`ImageWidth` với độ phân giải gốc suy từ `FocalPlaneXResolution` hoặc bảng thân máy; nghi crop → ⚠, không dùng `s*` (mặc định Z bán thân = 2.0 m kèm ⚠) |
| G-4 | Góc chúi/roll của máy chụp người (θ_p, φ_p) phải được ước lượng (Vision 3D `cameraOriginMatrix` nếu có; đường dọc của đạo cụ) vì làm lệch m_p và chân trời ảnh người. Không đo được → giả định máy ngang kèm ⚠ |
| G-5 | Vision 3D `bodyHeight` khi không có dữ liệu depth trả giá trị **tham chiếu** (`heightEstimation = .reference`, ~1.8 m), không phải số đo → **không** dùng làm mốc m_p (INV-13). Dùng được: **tỷ số** độ cao máy / chiều cao người từ `cameraOriginMatrix`, nhân với chiều cao người do người dùng nhập → nguồn `H_cp` |
| G-6 | Thứ tự nguồn `H_cp`: tỷ số Vision 3D × chiều cao nhập → preset "Máy ngang" → 1.2 m kèm ⚠. Chiều cao người: người dùng nhập; mặc định 1.65 m kèm ⚠ "đang dùng chiều cao mặc định" (sai số dân số ±8–10% đã đủ ăn hết ngưỡng AC-05) |
| G-7 | RANSAC sàn: chọn mặt phẳng ngang **thấp nhất**, diện tích lớn, nối liền mép dưới ảnh (tránh bắt mặt bàn). Inlier phân bố cho thấy dốc/bậc → ⚠ "sàn không phẳng" |
| G-8 | Bán thân: `Z_sau` phụ thuộc silhouette người trên nền, mà silhouette phụ thuộc (s, t) ← Z → lặp điểm bất động tối đa 5 vòng; không hội tụ → dùng bao của silhouette trên toàn khoảng Z khả thi (bảo thủ) |
| G-9 | Phủ kín canvas: `s_cover` (gồm cả xoay bù roll) tính ngay khi đủ hai ảnh; `s_cover > 1.5` → preflight ⚠ "nền sẽ bị phóng > 1.5×, nên chọn ảnh cảnh lớn hơn/cùng hướng". Đặt thủ công vẫn bắt buộc phủ kín (s ≥ s_cover); MVP **không** crop khung ảnh người và không để vùng trống |

### 14.2 Nhánh người
| Mã | Đính chính |
|---|---|
| P-1 | α_PS do Photoshop tính trên ảnh mã hoá gamma, còn app ghép tuyến tính. Ở vùng giữ α_PS (tóc sáng, phông clip) có nguy cơ viền tối/sáng. S00-07 đo riêng ca này và đề xuất hiệu chỉnh α (CTN) |
| P-2 | Gần chân và chi sát thân, phông bị bóng người che: P6 dùng `I = αF + (1−α)·k(x)·B` với k(x) lấy từ bản đồ bóng studio của P5, không dùng B thuần |
| P-3 | Ảnh người có kênh alpha thật (đã tách nền) → ⛔ "ảnh đã tách nền — cần ảnh phông trắng gốc" (MVP dựa trên phông đã biết) |
| P-4 | Phát hiện > 1 người → ⛔ "MVP chỉ hỗ trợ 1 người" (D7) |
| P-5 | Phông trắng bị clip: không đo được nhiễu trên giấy phông → grain người lấy từ vùng da/áo phẳng (CTN); không đo được → ⚠, chỉ khớp grain theo nền |

### 14.3 Ghép
| Mã | Đính chính |
|---|---|
| C-1 | Phơi sáng `E = log2(L_cảnh_ref/L_phông)` sai khi phông clip (L_phông chỉ là cận dưới) và khi bề mặt cảnh tối (p95 không ứng với phản xạ 0.85). Clip > 30% → dùng mốc thay thế là độ sáng vùng da mặt (landmark) với hệ số phản xạ giả định (CTN); S05-02 đo cả hai cách trên golden |
| C-2 | Giá trị > 1.0 sau CAT16/phơi sáng: tính trong float không clip (INV-04); khi xuất áp **nén mềm vùng sáng** (soft shoulder, ngưỡng CTN) giống nhau cho TIFF, JPEG và PSD; báo tỷ lệ pixel bị nén trong QA (O10) |
| C-3 | MVP không có bóng đổ nên "hướng sáng" thủ công chỉ dùng cho QA hướng sáng. S5 đo tỷ lệ ambient/trực tiếp; nắng gắt (trực tiếp chiếm ưu thế) → preflight ⚠ "cảnh có nắng gắt — MVP chưa có bóng đổ, dễ lộ" |
| C-4 | QA "phép màu trên người" (AC-08) kiểm trên layer tuyến tính của app, **không** trên layer PSD (layer PSD là `F'_g` đã bù gamma, phụ thuộc nền) |

### 14.4 PSD
| Mã | Đính chính |
|---|---|
| D-1 | Photoshop 16-bit = 15 bit + 1; "khớp 1:1" định nghĩa ở mục 5 |
| D-2 | `F'_g = (T_g − (1−α)U_g)/α` bị kẹp ở α nhỏ → ΔE tối đa < 2 có nguy cơ FAIL ở tóc. S00-06 thử thêm phương án document 32-bit (blend tuyến tính) và so ΔE, độ tiện dụng; chốt ở S00b |
| D-3 | Ước tính dung lượng PSD cộng thêm ảnh composite "Maximize Compatibility" (W×H×kênh×2 byte) |

## 15. Đóng gói và quyền macOS (CTN, kiểm S00-04 và S07-04)
- Launcher Swift phải ký bằng **một identity cố định** (chứng chỉ tự ký trong Keychain); ký ad-hoc làm cdhash đổi mỗi lần build → macOS hỏi lại quyền Automation sau mỗi lần build.
- Thả file từ Desktop/Documents/Downloads kích hoạt hộp thoại TCC cho app; thông điệp và cách xử lý khi bị từ chối phải có (một dòng tiếng Việt + hướng dẫn).
- `.app` gọi `.venv/bin/python` trong thư mục dự án → không tự chứa; di chuyển thư mục dự án làm hỏng `.app`. Ghi rõ trong hướng dẫn; đóng gói tự chứa là P1.
- Mọi đường dẫn (thư mục dự án, Jobs, xuất) có dấu cách/tiếng Việt: test như quy tắc Photoshop.
