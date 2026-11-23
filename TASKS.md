# TASKS — Roadmap thành công việc

Phạm vi: đúng MVP trong `PRD.md` mục 7. Module và node theo `ARCHITECTURE.md`. Quy tắc: `RULES.md`.
**Không đánh dấu DONE trước khi có bằng chứng (lệnh + kết quả thật) trong `PROGRESS.md`.** Trạng thái: `NOT STARTED` · `IN PROGRESS` · `BLOCKED(<lý do>)` · `FAILED` · `DONE`. Không bắt đầu task nào khi chưa được người dùng cho phép ("Next authorized task" trong `PROGRESS.md`).

## 1. Quality Gates
| Mã | Áp dụng | Điều kiện |
|---|---|---|
| **QG-C** | Mỗi task/commit | `ruff` sạch; unit + integration của task xanh; UI offscreen xanh (từ S02); regression các mốc trước xanh; bằng chứng ghi `PROGRESS.md` |
| **QG-P** | PoC S00a | Đạt tiêu chí số của task; số đo ghi `PROGRESS.md`; FAIL → kích hoạt phương án dự phòng, không vá lặng lẽ |
| **QG-M** | Kết thúc milestone | Chạy bộ golden; đo RAM `phys_footprint` (không đo dung lượng đĩa); soi 100% bằng mắt khi liên quan ảnh; Agent Desktop từ S02; Opus review và quyết PASS |
| **QG-B** | S05, S07 | Test mù: ≥ 30 ảnh (15 ghép, 15 thật), ≥ 3 người, n ≥ 90 phán đoán, đoán đúng ≤ 60% + khoảng tin cậy, cả toàn thân và bán thân |

Luôn áp dụng 3-Strike (`RULES.md` mục 9). Không chuyển milestone khi chưa PASS.

## 2. Docs gate
| ID | MS | Mục tiêu | Dep | Phạm vi | Model | TT | Acceptance | Test/QG |
|---|---|---|---|---|---|---|---|---|
| DOC-01 | S00b | Tạo/cập nhật 7 tài liệu chuẩn | Kế hoạch đã duyệt | 7 file `.md` ở thư mục gốc | Opus | DONE (Documentation Gate + E1–E6 duyệt 2026-11-22) | 7 file có đủ; CLAUDE.md < 200 dòng; nhất quán chéo; không đổi source | Kiểm Markdown, đếm dòng, rà chéo (bằng chứng ở `PROGRESS.md`) |

## 3. S00a-1 — PoC Photoshop + P6
| ID | Mục tiêu | Dep | Phạm vi | Model | TT | Acceptance | Test/QG |
|---|---|---|---|---|---|---|---|
| S00-00 | Nhận bộ golden (O2) | Người dùng | `tests/golden/` | Người dùng | BLOCKED(O2) | Đúng danh mục O2 (`PRD.md` mục 12): 12 ảnh người không crop, còn EXIF, kèm chiều cao thật; 8 ảnh cảnh trống; 10 ảnh cảnh có người thật **kèm chiều cao thật**; 15 ảnh thật cho test mù; tệp `golden/manifest.json` ghi nhãn (chế độ, chiều cao, chân trời gán tay hai lần, điểm click cố định cho AC-07); kiểm kê khớp danh mục | Đếm file bằng script (không đo dung lượng) |
| S00-01 | Môi trường: `.venv` Python 3.12 (`uv`), ghim ma trận, probe | Phép cài package + duyệt S00a (không cần O2) | `pyproject.toml`, `.python-version`, `tools/probe_env.py` | Sonnet | DONE (REVIEW PASS 2026-11-22) | Mọi import OK; `torch.backends.mps` khả dụng; ma trận lệch ghi lại. **Đọc ảnh:** PNG16, TIFF16, HEIC 10-bit đọc ra giá trị > 255 (không hạ bit), HEIC 8 hướng không xoay hai lần, nclx đọc được. **CMM:** chọn ColorSync (Swift) hoặc lcms2 (ctypes), chuyển 16-bit/float sai số ≤ 1 LSB với profile ma trận và LUT; `PIL.ImageCms` chỉ ghi nhận cho 8-bit. **Model:** kiểm định dạng từng thư mục trong `LLMLocalAI` (safetensors hay `.bin`; HF hay checkpoint gốc), nạp thử với torch 2.5.1 + transformers 4.56.2; liệt kê gói runtime thiếu (O11). **Offline:** nạp model với biến offline + `local_files_only` + chốt socket không lỗi | QG-P; log probe |
| S00-02 | PoC (a1): JSX `get_mask` cơ bản | S00-01; **3 ảnh `26.10 Stu Win` thay S00-00** (duyệt 2026-11-23) | `adapters/photoshop/get_mask.jsx`, `tools/` | Sonnet | DONE (2026-11-23) | 3/3 ảnh chạy không hộp thoại; đường dẫn tiếng Việt NFC+NFD, dấu cách, dấu nháy OK; `status.json` có nonce, ghi qua file tạm; `json2.js`, không `eval`; `with timeout` > 120 giây hoạt động; đọc/ép chế độ Device (không được → ghi rõ); không dùng clipboard; hành vi khi Photoshop có hộp thoại modal; đóng mọi document, không lưu; chỉ dùng document từ `open()`; mask TIFF16 cùng kích thước, thang giá trị (15-bit) xác định bằng dải xám đã biết (AC-02) | QG-P |
| S00-03 | PoC (a2): Refine Hair gọi được qua script? | S00-02; **3 ảnh `26.10 Stu Win` thay S00-00**, tự động hoàn toàn bằng script (duyệt 2026-11-23) | `tools/` | Sonnet | DONE (2026-11-23; kết luận KHÔNG, I-17/I-18) | Kết luận có/không bằng thử thật; không → ghi phương án dự phòng | QG-P |
| S00-04 | PoC (a3): quyền Automation từ launcher Swift tối thiểu | S00-02 | `native/launcher/`, `tools/` | Sonnet | DONE (2026-11-23; open issue I-21) | osascript chạy từ launcher sau khi cấp quyền; lỗi -1743 cho thông điệp hướng dẫn | QG-P |
| S00-05 | PoC: BiRefNet baseline mask trên 3 ảnh | S00-01 | `tools/` | Sonnet | DONE (2026-11-23; open issue I-13…I-16) | Có thời gian, RAM, ảnh so sánh viền với Photoshop; kết luận chất lượng dự phòng (D3) | QG-P; soi mắt |
| S00-06 | PoC (b): JSX dựng PSD/PSB 16-bit có mask + blend; ΔE với app | S00-02 | `adapters/photoshop/build_psd.jsx`, `tools/` | Sonnet | DONE (2026-11-23; 16-bit: ΔE max FAIL ở α nhỏ, 32-bit PASS; I-19)  | Mở đúng, ICC đúng; ΔE trung bình < 0.5, tối đa < 2 gồm layer grain, báo riêng vùng tóc α nhỏ; so phương án document 32-bit (blend tuyến tính); chuyển PSB hoạt động, ước tính gồm composite Maximize Compatibility; ghi giới hạn bù gamma (AC-11) | QG-P |
| S00-07 | PoC (d): P6 trên dữ liệu tổng hợp có α chuẩn | S00-01, O7 | `tools/`, prototype `person/p6_matte.py` | Sonnet | DONE (2026-11-23; dữ liệu tổng hợp tự sinh, O7 còn mở) | SAD giảm so với chỉ dùng α_PS; sai số màu báo cáo; ngưỡng τ_c đề xuất; đo riêng ca giữ α_PS (gamma vs tuyến tính, `ARCHITECTURE.md` 14.2 P-1) và ca bóng trên phông (P-2) (AC-04) | QG-P |
| S00-08 | PoC (e): bù đạo cụ + tách bóng trên 3 ảnh thật | S00-02 | `tools/`, prototype `person/p5_props.py` | Sonnet | DONE (2026-11-23; open issue I-20) | Đạo cụ có màu được phát hiện, bóng sàn bị loại; ngưỡng k, τ đề xuất; liệt kê ca thất bại | QG-P; soi mắt |
| S00-09 | Tổng kết S00a-1 | S00-02…S00-08 | `PROGRESS.md` | Opus | DONE (2026-11-23) | Quyết PASS/FAIL từng PoC; kích hoạt dự phòng nếu FAIL; cập nhật rủi ro | QG-M |

## 4. S00a-2 — PoC cảnh, hình học, bộ nhớ
| ID | Mục tiêu | Dep | Phạm vi | Model | TT | Acceptance | Test/QG |
|---|---|---|---|---|---|---|---|
| S00-10 | Đọc LICENSE gốc DA-V2 Metric (Small/Base) và Depth Pro; xin phép tải cụ thể (D5) | O1 | `PROGRESS.md` | Opus | DONE (2026-11-23) | Báo cáo trích nguồn giấy phép, kích thước; **không tải khi chưa có phép đúng model** | Rà bằng chứng |
| S00-11 | PoC (c): so depth metric trên 10 ảnh cảnh có người thật | S00-10 + phép tải, S00-01 | `tools/`, prototype `scene/s2_depth.py`, `geometry/` | Sonnet | DONE có điều kiện (2026-11-23): AC-05 n = 10 **CTN** — người dùng bỏ qua vì không có ảnh mẫu (I-22); chọn DA-V2 Metric Small | Sai số chiều cao người: trung vị ≤ 10%, lớn nhất ≤ 20% (n = 10, biết chiều cao thật); báo riêng sai số `H_cs` và chân trời (14.1 G-1); kiểm quy tắc ghép f_s với thang depth (G-2); worker ≤ 6 GB; chọn 1 model (AC-05, AC-13) | QG-P |
| S00-12 | PoC (f): E2E thô 3 cặp (đứng, ngồi, bán thân) | S00-06, S00-07, S00-08, S00-11 | `tools/` | Sonnet | NOT STARTED | Có ảnh ghép thô cho 3 cặp; nhận xét "có trông thật không" ghi lại; không bắt buộc đẹp | QG-P; soi mắt |
| S00-13 | PoC (g): đo RAM từng model + Photoshop; chốt trần worker, ngưỡng MemoryGovernor | S00-02, S00-05, S00-11 | `tools/bench_memory.py` | Sonnet | NOT STARTED | Bảng `phys_footprint` đỉnh từng thành phần (gồm compute worker chạy P6 trên ảnh lớn nhất); kiểm đọc được `phys_footprint` của Photoshop qua `proc_pid_rusage` hay không; chốt kích thước ảnh tối đa; xác định cấu hình không vượt 16 GB; đề xuất cách xử lý Photoshop mở (AC-13) | QG-P |
| S00-14 | PoC (h): khảo sát relight lai | S00-12 | `PROGRESS.md` | Opus | NOT STARTED | Kết luận khả thi/giấy phép/RAM để P1; **không tải model** | Rà bằng chứng |
| S00-15 | Thăm dò O5: đo hướng sáng tự động từ bóng có sẵn | S00-11 | `tools/` | Sonnet | NOT STARTED | Có số liệu trên golden; đề xuất đưa vào MVP hay P1 | QG-P |
| S00-16 | Tổng kết S00a-2 | S00-10…S00-15 | `PROGRESS.md` | Opus | NOT STARTED | Quyết PASS/FAIL, kích hoạt dự phòng | QG-M |

## 5. S00b — Chốt tài liệu theo PoC
| ID | Mục tiêu | Dep | Phạm vi | Model | TT | Acceptance | Test/QG |
|---|---|---|---|---|---|---|---|
| S00-17 | Cập nhật 7 tài liệu theo số đo; chốt ngưỡng CTN; chốt danh sách layer PSD; chốt O5 | S00-09, S00-16 | 7 file `.md` | Opus | NOT STARTED | Mọi CTN có ngưỡng hoặc ghi lý do hoãn; người dùng duyệt | Rà nhất quán chéo |

## 6. S01 — Core
| ID | Mục tiêu | Dep | Phạm vi | Model | TT | Acceptance | Test/QG |
|---|---|---|---|---|---|---|---|
| S01-01 | `domain`: thực thể, enum, lỗi, INV-01..17, PolicyGate | S00-17 | `domain/` | Sonnet | NOT STARTED | Mỗi INV (01..17) có hàm kiểm và test; `domain` chỉ import stdlib + numpy | Unit; QG-C |
| S01-02 | Định nghĩa DAG + khoá cache | S01-01 | `domain/dag.py`, `storage/hashing.py` | Sonnet | NOT STARTED | Topo đúng, không chu trình; khoá đổi khi tham số/phiên bản/hash model đổi | Unit; QG-C |
| S01-03 | `storage`: job, manifest nguyên tử, checkpoint, cache giữ N mục | S01-02 | `storage/` | Sonnet | NOT STARTED | Dừng giữa lúc ghi không hỏng manifest; ghi bền `F_FULLFSYNC` + fsync thư mục; SHA-256 nguồn không đổi (INV-01); không ghi đè khi chưa xác nhận (INV-16); giữ N bằng đếm mục, dọn vào Thùng rác, không đụng thư mục xuất (INV-17); khoá một phiên bản app; ID job không trùng trong cùng giây; khoá cache gồm hash mã nguồn node + phiên bản công cụ ngoài | Unit + integration; QG-C |
| S01-04 | `workers`: entrypoint, IPC JSON-lines, watchdog | S01-01 | `workers/` | Sonnet | NOT STARTED | Hợp đồng ARCHITECTURE mục 5: giao thức trên fd 3, `print` trong worker không làm hỏng giao thức; `cancel` → SIGTERM → SIGKILL theo process group; worker tự thoát khi stdin EOF; file mảng `replace` trước `done` | Integration với worker giả; QG-C |
| S01-05 | ProcessRegistry + LocalModelManager | S01-04 | `pipeline/registry.py`, `pipeline/model_manager.py` | Sonnet | NOT STARTED | Semaphore=1 (hai `acquire` tuần tự); `release` xác nhận PID chết; đóng → 0 PID sót | Integration; QG-C |
| S01-06 | MemoryGovernor | S00-13, S01-05 | `pipeline/memory_governor.py` | Sonnet | NOT STARTED | Đọc `phys_footprint` và memory pressure; mời thoát Photoshop khi vượt ngân sách (giả lập); không tự kill Photoshop | Unit + integration; QG-C |
| S01-07 | Scheduler DAG: chạy, huỷ, tiếp tục, preview/final | S01-02, S01-03, S01-05, S01-06 | `pipeline/scheduler.py`, `pipeline/modes.py` | Sonnet | NOT STARTED | Crash giả lập → tiếp tục đúng node; đổi tham số chỉ chạy lại node con; huỷ sạch; kết quả `gen` cũ bị bỏ; node độ phân giải đầy đủ chạy trong compute worker, không trong UI | Integration; QG-C |
| S01-08 | Static gate + regression S01 | S01-01…S01-07 | `tests/unit/`, tools quét mã | Sonnet | NOT STARTED | Gate bắt `disk_usage/statvfs/df/du`, network client, ghi vào `LLMLocalAI`, vòng import, Pillow đọc ảnh > 8-bit, `convert_hdr_to_8bit` thiếu `False`; test `import abs_studio.app` → không có torch; có test chứng minh gate bắt được vi phạm; 0 PID sót | Unit; **QG-M** |

## 7. S02 — Nhập + UI khung
| ID | Mục tiêu | Dep | Phạm vi | Model | TT | Acceptance | Test/QG |
|---|---|---|---|---|---|---|---|
| S02-01 | P1: decode 16-bit, EXIF một lần, ICC, tuyến tính hoá, bản chuẩn hoá TIFF16 | S01-08 | `adapters/person/p1_ingest.py`, `adapters/color/` | Sonnet | NOT STARTED | 8 orientation, HEIC không xoay hai lần; PNG/TIFF16/HEIC 10-bit không hạ bit; ICC → nclx → chunk PNG → sRGB ⚠; ICC hỏng → ⛔; 8-bit/4:2:0/gain map → ⚠; alpha thật → ⛔; vượt kích thước tối đa → ⛔ (INV-08) (AC-01) | Unit + golden; QG-C |
| S02-02 | P1 preflight phông (clip, độ đều, lộ mép) | S02-01 | `adapters/person/p1_ingest.py` | Sonnet | NOT STARTED | Clip > 5% ⚠; > 30% bật nhánh "phông cháy"; báo độ đều | Unit; QG-C |
| S02-03 | Vision CLI + P2 | S02-01 | `native/vision_people/`, `adapters/person/p2_vision.py` | Sonnet | NOT STARTED | JSON theo hợp đồng; đọc bản chuẩn hoá đã xoay (orientation = up); chế độ đúng 12/12 golden; > 1 người → ⛔; `bodyHeight` dạng `.reference` không dùng làm số đo; xuất `cameraOriginMatrix` để tính tỷ số độ cao máy/chiều cao (14.1 G-5); pose 3D thiếu → ghi rõ, không giả (INV-13) (AC-01) | Integration + golden; QG-C |
| S02-04 | S1: nhập cảnh, Vision "không có người", hồ sơ nhiễu/độ nét | S02-01 | `adapters/scene/s1_ingest.py` | Sonnet | NOT STARTED | Cảnh có người → ⚠; hồ sơ nhiễu theo mức tín hiệu có trong `result.json` | Unit + golden; QG-C |
| S02-05 | Khung ứng dụng: cửa sổ, 2 `ImageDropSlot`, canvas cơ bản, thanh dưới, tiếng Việt | S02-01, S02-04 | `app/` | Sonnet | NOT STARTED | Trạng thái Empty và chưa đủ điều kiện đúng `DESIGN.md`; `app/` không import torch; canvas chuyển màu sang profile màn hình (ảnh thử ngoài sRGB, NFR-11) | UI offscreen; QG-C |
| S02-06 | Nối scheduler ↔ UI: tiến độ thật, Huỷ, preview proxy ≤ 1536 px | S02-05, S01-07 | `app/`, `pipeline/` | Sonnet | NOT STARTED | UI không treo; Huỷ → "Đang yêu cầu huỷ…" → "Đã dừng", 0 PID sót | UI offscreen + integration; QG-C |
| S02-07 | Đủ trạng thái UI + accessibility cơ bản | S02-06 | `app/` | Sonnet | NOT STARTED | Mọi trạng thái `DESIGN.md` mục 7; tên accessible; điều hướng bàn phím; Space không kích hoạt nút đang focus khi so Trước/Sau; hộp thoại Cài đặt tối thiểu (FR-18) (AC-14) | UI offscreen; QG-C |
| S02-08 | Agent Desktop UI-01…UI-07, UI-12 + rà UI UX Pro Max | S02-07 | `tests/ui/` | Sonnet; Opus duyệt | NOT STARTED | Kịch bản PASS trên bản chạy thực (launcher tạm) có ảnh chụp; đề xuất UI UX Pro Max ghi lại; token đề xuất được chốt | **QG-M** |

## 8. S03 — Nhánh người
| ID | Mục tiêu | Dep | Phạm vi | Model | TT | Acceptance | Test/QG |
|---|---|---|---|---|---|---|---|
| S03-01 | P4 production: runner Photoshop + `get_mask.jsx` + dự phòng BiRefNet | S02-08, S00-09 | `adapters/photoshop/`, `adapters/person/p4_mask.py` | Sonnet | NOT STARTED | Theo S00-02/03 và `RULES.md` mục 3 (1–14); kích thước lệch → ⛔; timeout, file cờ huỷ; Device mode; nonce; thiếu Photoshop → ⛔ + đề nghị BiRefNet; Photoshop và worker không chạy đồng thời (INV-09) (AC-02) | Integration + golden; QG-C |
| S03-02 | P3: ước lượng phông B(x,y), bản đồ clip, điểm trắng studio | S03-01 | `adapters/person/p3_background.py` | Sonnet | NOT STARTED | Fit từng đoạn (tường/sàn), IRLS; toàn clip → trung tính + ⚠ | Unit + golden; QG-C |
| S03-03 | P5: bù đạo cụ + UI Giữ/Bỏ | S03-02 | `adapters/person/p5_props.py`, `app/` | Sonnet | NOT STARTED | Ngưỡng theo S00-08; đạo cụ/thiết bị phân loại đúng; click đổi → chạy lại từ P5 | Unit + golden + UI; QG-C |
| S03-04 | P6: giải α, F, xử lý ca đặc biệt | S03-03, S00-07 | `adapters/person/p6_matte.py` | Sonnet | NOT STARTED | Theo S00-07; INV-05; không NaN/Inf; đồ trắng/clip/4:2:0 theo spec (AC-04) | Unit + test tổng hợp; QG-C |
| S03-05 | Sửa mask trong Photoshop (theo dõi file, chạy lại từ P5) | S03-01, S03-03 | `adapters/photoshop/`, `app/` | Sonnet | NOT STARTED | Theo `ARCHITECTURE.md` mục 11: nút "Xong sửa mask" → `export_edit_mask.jsx` xuất mask TIFF16; không tự đọc PSD; đóng không lưu → "mask chưa thay đổi"; kiểm kích thước; có Huỷ sửa | Integration; QG-C |
| S03-06 | Soi golden: tóc tơ, voan, ren, áo trắng, đạo cụ | S03-04, S03-05 | `tests/golden/` | Opus | NOT STARTED | Không viền trắng trên nền Sáng/Tối/Đích; halo dưới ngưỡng; peak RAM ≤ 6 GB/worker (AC-03, AC-13) | **QG-M** |

## 9. S04 — Nhánh cảnh + đặt người
| ID | Mục tiêu | Dep | Phạm vi | Model | TT | Acceptance | Test/QG |
|---|---|---|---|---|---|---|---|
| S04-01 | S2: worker depth metric + tiêu cự | S03-06, S00-11 | `adapters/scene/s2_depth.py`, `workers/` | Sonnet | NOT STARTED | Dùng model đã chọn; worker ≤ ngân sách; giải phóng sạch; thiếu EXIF → ước lượng/⚠ | Integration; QG-C |
| S04-02 | S3: mặt phẳng sàn (RANSAC), `H_cs`, θ, φ, chân trời, LSD đối chiếu | S04-01 | `adapters/scene/s3_geometry.py` | Sonnet | NOT STARTED | Chân trời lệch ≤ 1.5% chiều cao ảnh so với nhãn tay; chọn mặt phẳng ngang thấp nhất nối mép dưới (không bắt mặt bàn); sàn dốc/bậc → ⚠; roll > 0.5° → xoay nền; `H_cs` ngoài [0.5, 2.2] m → ⚠ | Unit + golden; QG-C |
| S04-03 | Hình học toàn thân: tìm q, s, t | S04-02, S02-03 | `adapters/geometry/` | Sonnet | NOT STARTED | Theo v2 mục 4.3 + `ARCHITECTURE.md` 14.1 (G-1, G-3…G-6, G-9); chiều cao người nhập/mặc định ⚠; phát hiện crop ảnh người; nền luôn phủ kín; loại q không khả thi; kéo chân → tính lại | Unit; QG-C |
| S04-04 | Hình học bán thân: Z khả thi, t_y, t_x | S04-03 | `adapters/geometry/` | Sonnet | NOT STARTED | Theo v2 mục 4.4 + 14.1 G-8 (lặp điểm bất động Z_sau); 0 ca người "nằm trong" vật thể phía sau; cảnh không sàn → ⚠ | Unit + golden; QG-C |
| S04-05 | Chỉ số tương thích (r, Δv, s/s*), công tắc Ưu tiên tỷ lệ/chân trời, fallback | S04-03 | `adapters/geometry/` | Sonnet | NOT STARTED | Ngưỡng \|ln r\| chốt bằng số đo (CTN); mặc định Ưu tiên tỷ lệ (D6); báo cáo ghi nguồn `H_cp`, `f_p` | Unit; QG-C |
| S04-06 | S4a SAM embedding (cache theo hash cảnh) + S4b decoder theo click + J2 ViTMatte (lớp Trước) | S04-01, S04-03 | `adapters/scene/s4_segment.py`, `adapters/compose/j2_layers.py` | Sonnet | NOT STARTED | Click đúng vật ≥ 90% trên ≥ 30 click cố định; ánh xạ click canvas → cảnh qua nghịch (s, t, roll); click trúng người → bỏ qua kèm gợi ý; đo thời gian một click; viền không lẫn màu nền cũ; không che mắt–mũi–miệng khi chưa cho phép (INV-06) (AC-07) | Unit + golden; QG-C |
| S04-07 | J1 tích hợp UI: kéo chân/Z, lớp phủ chân trời, báo cáo s/s*/Z/r/Δv | S04-05, S04-06 | `app/`, `adapters/compose/j1_place.py` | Sonnet | NOT STARTED | Kéo → tính lại từ J1; kéo nền tự do kèm ⚠; hiển thị đúng Báo cáo | UI offscreen + integration; QG-C |
| S04-08 | Kiểm hình học trên 10 ảnh cảnh có người thật | S04-07 | `tests/golden/` | Opus | NOT STARTED | Trung vị sai số ≤ 10%, p90 ≤ 20%; Trước/Sau đúng ≥ 90%; 0 ca bán thân nằm trong vật (AC-05, AC-06, AC-07) | **QG-M** |

## 10. S05 — Hòa hợp + xuất
| ID | Mục tiêu | Dep | Phạm vi | Model | TT | Acceptance | Test/QG |
|---|---|---|---|---|---|---|---|
| S05-01 | S5: màu nguồn sáng, mức sáng, haze, ambient; hướng sáng thủ công (theo O5) | S04-08, S00-17 | `adapters/scene/s5_light.py` | Sonnet | NOT STARTED | Giá trị đo có trong `result.json`; không đo được hướng sáng → ánh sáng tán xạ + ⚠; tỷ lệ ambient/trực tiếp thấp (nắng gắt) → ⚠ "MVP chưa có bóng đổ" (14.3 C-3) | Unit + golden; QG-C |
| S05-02 | J3: CAT16, phơi sáng, haze, light wrap | S05-01 | `adapters/compose/j3_harmonize.py`, `adapters/color/` | Sonnet | NOT STARTED | Chỉ phép toàn cục/trơn (INV-04); không giới hạn EV, chỉ ⚠ khi \|E\| > 3 EV với input 8-bit; phông clip > 30% → mốc phơi sáng thay thế (14.3 C-1), đo cả hai cách trên golden; tắt được từng phép | Unit; QG-C |
| S05-03 | J4: bóng tiếp xúc, AO; bán thân: bóng mềm phía sau | S05-01, S04-07 | `adapters/compose/j4_shadow.py` | Sonnet | NOT STARTED | Bóng studio chỉ giữ trong bán kính ~8 cm thật; độ đậm theo ambient; bán thân chỉ khi `Z_sau − Z_p < 1.5 m` | Unit + soi mắt; QG-C |
| S05-04 | J5: resample nền, DOF chuẩn hoá α, grain khớp đường cong | S04-07 | `adapters/compose/j5_optics.py` | Sonnet | NOT STARTED | Lanczos3 kẹp âm/area; s > 1.5 → ⚠; DOF không halo; grain khớp σ(tín hiệu); tham số theo đơn vị vật lý: preview và final cho cùng hình (so proxy với final thu nhỏ); phông clip → nguồn grain thay thế (14.2 P-5) | Unit + soi mắt; QG-C |
| S05-05 | J6: ghép tuyến tính + QA ✓/⚠/⛔ | S05-02, S05-03, S05-04 | `adapters/compose/j6_composite.py` | Sonnet | NOT STARTED | QA phép màu trên layer "Người — đã hòa hợp" ≤ 1 LSB 16-bit (sai → ⛔); halo; tiếp đất; tương thích hình học (AC-08) | Unit + golden; QG-C |
| S05-06 | J7: TIFF16 + ICC (34675) + ppi, JPEG sRGB q95 4:4:4 dither, `provenance.json`, layer TIFF + `layers.json` | S05-05 | `adapters/compose/j7_export.py`, `adapters/color/` | Sonnet | NOT STARTED | Nén gamut theo v2 mục 9.1; nén mềm vùng sáng > 1.0 (14.3 C-2, O10); hộp thoại Lưu chọn thư mục/tên/ICC lab/ppi; file xuất ngoài thư mục job (INV-17); không ghi đè khi chưa xác nhận; provenance đủ trường (AC-10) | Unit + integration; QG-C |
| S05-07 | Panel Tinh chỉnh 6 nhóm, Hoàn tác/Làm lại, chạy lại từ node | S05-06 | `app/panels/` | Sonnet | NOT STARTED | Đúng bảng "chạy lại từ"; J3–J5 trên proxy < 2 giây (đo, ghi số); hoàn tác gồm Giữ/Bỏ đạo cụ, Trước/Sau, sửa mask, lưu trong job; nút "Render đầy đủ"; zoom 100% trên proxy có nhãn | UI offscreen + đo thời gian; QG-C |
| S05-08 | Test mù + QA tổng | S05-07 | `tests/golden/` | Opus + người dùng | NOT STARTED | AC-09 cho cả toàn thân và bán thân theo giao thức cố định trước (seed, màn hình, câu hỏi); CI bootstrap theo cụm; QA xanh | **QG-M + QG-B** |

## 11. S06 — Photoshop
| ID | Mục tiêu | Dep | Phạm vi | Model | TT | Acceptance | Test/QG |
|---|---|---|---|---|---|---|---|
| S06-01 | Xuất layer TIFF + `layers.json` (giá trị bù gamma tính sẵn) | S05-08, S00-06 | `adapters/compose/j7_export.py` | Sonnet | NOT STARTED | Theo v2 mục 9.2; `layers.json` mô tả thứ tự/blend/opacity/mask | Unit; QG-C |
| S06-02 | `build_psd.jsx` production | S06-01 | `adapters/photoshop/build_psd.jsx`, `runner.py` | Sonnet | NOT STARTED | Document 16-bit + ICC; layer, mask, blend, clipping; tuân `RULES.md` mục 3 | Integration; QG-C |
| S06-03 | Ước tính dung lượng bằng công thức; chuyển PSB | S06-02 | `adapters/photoshop/` | Sonnet | NOT STARTED | > 1.8 GB (gồm composite Maximize Compatibility) hoặc cạnh > 30000 px → PSB; ước tính không dùng thao tác đo đĩa; hết đĩa trong Photoshop → `status.json` `disk_full` | Unit; QG-C |
| S06-04 | QA ΔE PSD flatten so với TIFF | S06-02 | `tests/integration/` | Sonnet | NOT STARTED | ΔE trung bình < 0.5, tối đa < 2; layer ảnh gốc khớp 1:1 về hình học, sai số ≤ 1/32768 (AC-11) | Integration; QG-C |
| S06-05 | Nút "Mở trong Photoshop": trạng thái, lỗi | S06-02 | `app/` | Sonnet | NOT STARTED | "Đang chờ Photoshop" + thời gian còn lại; lỗi -1743 → hướng dẫn; thiếu Photoshop → ⛔ + giữ layer TIFF | UI + Agent Desktop UI-10; **QG-M** |

## 12. S07 — Tích hợp + phát hành
| ID | Mục tiêu | Dep | Phạm vi | Model | TT | Acceptance | Test/QG |
|---|---|---|---|---|---|---|---|
| S07-01 | E2E ba tình huống (đứng, ngồi, bán thân) | S06-05 | `tests/integration/` | Sonnet | NOT STARTED | Tạo → Lưu → Mở trong Photoshop chạy trọn vẹn; kết quả khớp kỳ vọng golden | E2E; QG-C |
| S07-02 | Huỷ, đóng, mở lại, crash-resume | S07-01 | `tests/integration/` | Sonnet | NOT STARTED | Tiếp tục từ checkpoint; 0 PID sót (AC-12) | Integration; QG-C |
| S07-03 | Audit offline, static gate, provenance | S07-01 | `tests/unit/` | Sonnet | NOT STARTED | Không network (static gate + chốt socket + `lsof -i` khi chạy E2E); không ghi vào `LLMLocalAI`; provenance đủ trường (INV-10, INV-12) | Unit; QG-C |
| S07-04 | Đóng gói `.app` + launcher Swift + quyền Automation trên `.app` | S07-02 | `packaging/`, `native/launcher/` | Sonnet | NOT STARTED | `.app` khởi chạy `.venv/bin/python`; ký bằng identity cố định, quyền Automation còn sau khi build lại; hộp thoại TCC Desktop/Documents/Downloads có hướng dẫn; đường dẫn có dấu cách/tiếng Việt (`ARCHITECTURE.md` mục 15) | Thủ công + Agent Desktop; QG-C |
| S07-05 | Agent Desktop UI-01…UI-14 + VQ-01…VQ-07 trên `.app` | S07-04 | `tests/ui/` | Sonnet; Opus duyệt | NOT STARTED | Toàn bộ PASS có ảnh chụp bằng chứng (AC-14) | **QG-M** |
| S07-06 | Test mù cuối + nghiệm thu | S07-03, S07-05 | `tests/golden/` | Opus + người dùng | NOT STARTED | AC-09 và toàn bộ AC-01…AC-14 PASS; người dùng ký nghiệm thu | **QG-M + QG-B** |

## 13. Truy vết FR → Task
| FR | Task chính |
|---|---|
| FR-01 | S02-01, S02-02, S02-04 |
| FR-02 | S02-03, S04-04 |
| FR-03 | S00-02…S00-05, S03-01 |
| FR-04 | S00-08, S03-02, S03-03 |
| FR-05 | S00-07, S03-04 |
| FR-06 | S04-01, S04-02, S05-01 |
| FR-07 | S04-03, S04-04, S04-05, S04-07 |
| FR-08 | S04-06 |
| FR-09 | S05-02 |
| FR-10 | S05-03 |
| FR-11 | S05-04 |
| FR-12 | S05-05 |
| FR-13 | S05-06 |
| FR-14 | S00-06, S06-01…S06-05 |
| FR-15 | S02-06, S04-07, S05-07 |
| FR-16 | S01-03, S01-07, S07-02 |
| FR-17 | S02-07, S05-05, S07-03 |
| FR-18 | S02-07, S03-01, S05-06 |

Hạ tầng: S01-01…S01-08 (INV, DAG, storage, worker, Local LLM Manager, MemoryGovernor, scheduler, static gate) phục vụ NFR-01…NFR-08. AC-01…AC-14 được kiểm ở các task có ghi "(AC-xx)" và nghiệm thu tổng ở S07-06.
