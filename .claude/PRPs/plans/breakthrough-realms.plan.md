# Plan: XP thanh theo bậc và thi vượt ải

## Mục tiêu (đã chốt 2026-12-01)
- Mỗi bậc (A1…C1) là một ải. XP lấp một thanh riêng của bậc, chia 10 tầng ("B1 · Tầng 6/10").
  XP cần: A1 4 400 · A2 6 600 · B1 8 800 · B2 11 000 · C1 13 200 (~1 100 XP/tuần học đều).
- Làm nhiệm vụ vừa cộng XP vừa thêm bằng chứng năng lực (đã có).
- Mở ải khi: thanh XP đầy **và** cả 6 kỹ năng đã đo, mỗi kỹ năng ≥ 70/100 trong bậc.
- Thi vượt ải: một bài 6 kỹ năng ở bậc kế tiếp (dạng bài thi cuối khoá, đạt từ 70 điểm).
  Đạt: mở bậc mới cho mọi kỹ năng, +400 XP vào thanh mới. Trượt: mất 30% thanh, chờ 3 ngày.
- Bỏ thi lên bậc từng kỹ năng. Kỹ năng vẫn dừng ở đỉnh bậc cho tới khi vượt ải.
- Khoá học: vượt ải vào bậc đích = đạt khoá. Thi cuối khoá cũng là vượt ải vào bậc đích.
- Chống cày: XP mỗi ngày đủ tới 250, giảm còn một nửa tới 400, sau đó 0 (thưởng bộ ba và
  nhiệm vụ tuần không tính). Học tiếp vẫn được, vẫn tính năng lực. Nhiệm vụ giao tiếp
  (trò chuyện 70, đóng vai 100) cho nhiều XP hơn bài luyện ngắn (40).

## Các bước
1. Luật thuần (`effort.py`): REALM_XP, tầng, apply theo tổng trong bậc, trần XP ngày, mất 30%.
2. Lưu trữ: V17 `game_state.realm`; chuyển dữ liệu cũ (XP tổng → thanh của bậc hiện tại).
3. Ải (`checkpoint.py`, `exam_service.py`): điều kiện mở, đề, chấm như thi cuối khoá, đạt/trượt.
4. Nối với khoá học và năng lực (mở bậc cho cả 6 kỹ năng).
5. API: `GameSummaryOut` (bậc, tầng, thanh), `ExamsOut.breakthrough`.
6. Web: thanh XP "B1 · Tầng 6/10", thẻ "Vượt ải", vòng ngưỡng trên radar, thông báo đủ XP ngày.
7. Test, mô phỏng (`xp_sim.py`), README.
