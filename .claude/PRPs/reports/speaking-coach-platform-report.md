# Báo cáo triển khai: Speaking Coach Platform — P2 đến P5

Kế hoạch: `.claude/PRPs/plans/completed/speaking-coach-platform.plan.md` (cả 5 giai đoạn đã xong).
P1: `.claude/PRPs/reports/speaking-coach-platform-p1-report.md`. Ngày: 2026-11-30.

## Tóm tắt

Sau mỗi buổi học, app gọi Claude thêm một lần để chấm điểm, cộng với số đo trên máy, rồi hiện báo cáo Nói/Nghe. Có lộ trình 32 kỹ năng nghe–nói (A1→B2), ba chủ đề gợi ý mỗi ngày, và bốn loại nhiệm vụ: trò chuyện, đóng vai, nghe kể chuyện, nói theo. Phần game gồm XP theo cấp, chuỗi ngày, 20 huy hiệu và luật trừ điểm nghiêm: XP không xuống dưới 0, không tụt cấp. Cuối cùng là trang cài đặt (sửa hồ sơ, xuất JSON, xoá có xác nhận), ghi âm gỡ lỗi theo từng hồ sơ, dải báo mất kết nối và bố cục cho điện thoại.

## Nhiệm vụ

| Giai đoạn | Task | Trạng thái | Ghi chú |
|---|---|---|---|
| P2 | 2.0 thử nghiệm structured output | Xong | Kết quả trong Notes của plan |
| P2 | 2.1–2.3 số đo, chấm điểm, trình độ | Xong | `metrics.py`, `scoring.py`, `level.py`, `report.py` |
| P2 | 2.4 chấm sau buổi, chấm bù, chấm lại | Xong | `grading.py`, `evaluator.py`; tin `lesson.report_ready` |
| P2 | 2.5–2.7 báo cáo, lịch sử có điểm, trí nhớ | Xong | Báo cáo nằm trong `#/history/:id`; biểu đồ SVG tự vẽ |
| P3 | 3.1–3.2 khung kỹ năng, độ thành thạo | Xong | `curriculum*.py`, `roadmap.py`, migration 3 |
| P3 | 3.3–3.5 nhiệm vụ, gợi ý, buổi có nhiệm vụ | Xong | Mục MISSIONS trong prompt; thẻ nhiệm vụ; điểm nói theo đo trên máy |
| P3 | 3.6–3.7 trang lộ trình, thẻ chủ đề, kết quả nhiệm vụ | Xong | |
| P4 | 4.1–4.3 luật XP, huy hiệu, lưu một giao dịch | Xong | `game.py`, `badges.py`, `game_service.py`, migration 4 |
| P4 | 4.4–4.5 giao diện game, Emma biết tiến độ | Xong | Điểm danh khi mở app; Emma không nhắc chuyện bị trừ điểm |
| P4 | 4.6 cân chỉnh con số | Xong | `scripts/spikes/xp_sim.py`; giữ nguyên hằng số |
| P5 | 5.1 cài đặt, xuất, xoá, ghi âm theo hồ sơ | Xong | Migration 5; tự xoá WAV sau 7 ngày |
| P5 | 5.2–5.4 trạng thái, trợ năng, điện thoại, buổi đầu | Xong | Dải báo mất kết nối, viền focus, e2e ở 390×844 |
| P5 | 5.5 tài liệu | Xong | README 98 dòng |

## Kiểm tra

| Mức | Kết quả |
|---|---|
| Phân tích tĩnh (ruff, mypy 69 file, biome, tsc) | Sạch |
| Test server | 280 qua, độ phủ 97% |
| Test web | 154 qua, độ phủ dòng 96%, nhánh 89% |
| E2E (server giả, cổng 8788) | 2 qua: luồng đầy đủ (hồ sơ → học → báo cáo → XP → lộ trình → huy hiệu) và màn hình điện thoại |
| Claude thật (đăng nhập Team) | Chấm điểm trả `AiReport` hợp lệ (A2, bắt đúng lỗi thì quá khứ, 22 s); 3 loại nhiệm vụ chạy đúng, không tự nói tiếng Việt; trí nhớ vẫn đúng |
| Dữ liệu thật | Test không ghi vào `data/tutor.db` (giờ sửa file không đổi) |

## Lỗi tìm thấy khi rà mã P2–P5 và cách sửa

| Mức | Lỗi | Sửa |
|---|---|---|
| Vừa | Ngày đã học nhưng chưa chấm xong bị tính là bỏ ngày (−15 XP, mất chuỗi) | Điểm danh tính từ buổi đạt chuẩn mới nhất trong `lessons`, kể cả buổi chưa chấm; buổi chấm muộn không kéo chuỗi lùi |
| Vừa | Chấm lỗi vẫn dùng mất lượt cộng XP duy nhất (mất +30 nhiệm vụ) | Buổi `failed` chưa cộng XP; cộng khi chấm lại thành công, hoặc khi đã hết lượt thử thì cộng theo điểm đo trên máy |
| Vừa | Một nhiệm vụ có thể làm lại để nhận XP lần nữa | Chỉ nhận nhiệm vụ đang `suggested`; web chỉ gửi nhiệm vụ cho đúng lần bắt đầu đó |
| Vừa | Buổi bị ngắt do app tắt bị tính là bỏ dở (`duration_s = 0`) | Khi đóng buổi treo, đếm lại lượt nói và ước lượng thời lượng từ các lượt đã lưu |
| Vừa | Trang báo cáo nháy "Đang tải…" mỗi 5 s khi đang chấm | Tải lại ngầm, giữ nguyên trang |
| Thấp | Không mở được hồ sơ thì vẫn lưu ghi âm | Lỗi mở hồ sơ thì không lưu ghi âm |
| (thêm) | Ba buổi học trước khi có game chưa được cộng XP | `backfill.py`: lúc khởi động, cộng XP một lần cho các buổi đã chấm mà chưa có XP |
| (Claude thật) | Emma tự nói tiếng Việt khi giới thiệu nhiệm vụ | Prompt cấm `<vi>` ở câu giới thiệu; test model kiểm tra |

## Lệch so với kế hoạch

Xem bảng "Điều chỉnh khi làm P2–P5" trong Notes của plan. Ý chính:
- Báo cáo nằm trong trang buổi học, không có route riêng.
- Lỗi lặp lại được đếm trên máy, không tin cờ của Claude.
- Thêm trường `recap_en` để làm trí nhớ cho Emma.
- Trạng thái game nằm ở bảng riêng `game_state`.

## Lưu ý vận hành

- Lần khởi động server tới sẽ chạy migration 5. Sau đó app tự cộng XP bù cho các buổi cũ (không gọi Claude).
- Mỗi buổi học đạt chuẩn tốn thêm một lần gọi Claude bằng token cá nhân để chấm điểm (9–23 s, chạy nền).
- File lớn nhất:
  - `web/src/coach.ts` 527 dòng
  - `server/src/tutor/learner/service.py` 495 dòng
  - `curriculum_data.py` 454 dòng

  Tất cả dưới giới hạn 800 dòng. Nếu còn mở rộng, nên tách `coach.ts` theo từng trang.
- Chưa commit: kho chưa có commit nào.
