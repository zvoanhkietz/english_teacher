# Implementation Report: Cân lại XP, Lv và nhiệm vụ

Plan: `.claude/PRPs/plans/completed/xp-missions-balance.plan.md` · Ngày: 04/12/2026 · Nhánh: `main`

## Summary

Khung hai sổ (năng lực / nỗ lực) giữ nguyên. Thay đổi nằm ở chỗ nhiệm vụ luyện tập bị chấm như bài thi và bốn lỗi thật tìm thấy trong dữ liệu:

- **Chấm đúng số vòng nhiệm vụ yêu cầu**: N vòng tốt nhất trong N+2 vòng đầu; vòng chơi thêm không kéo điểm xuống. Bài thi và sổ năng lực vẫn tính mọi vòng.
- **"Chưa tính"**: Emma hỏi chưa đủ vòng dù học viên đã trả lời đủ lượt thì không cộng, không trừ, không mất lượt.
- **"Hoàn thành"**: làm đủ và thiếu dưới 20 điểm (hoặc trò chuyện đủ lượt nhưng chưa đạt mục tiêu) nhận 50% XP, một lần cho mỗi nhiệm vụ; không tính là "Đạt".
- **Bỏ dở chỉ trừ lần đầu**, như trượt.
- **Xếp lớp trả XP một lần**; nút xếp lớp đóng khi còn một bài đang chờ chấm.
- **Hết kẹt trước bài thi lên giai đoạn**: kỹ năng xếp thấp hơn mức của thanh XP được mở mức đó (sau mỗi lần chấm và một lần lúc khởi động).
- **XP dự trữ**: thanh đầy giữ thêm tới 30%, mang sang thanh mới khi thi đạt.
- **Bài luyện kỹ năng yếu nhất chọn theo mức** (A1 luyện tương tác bằng trò chuyện, không phải "Hỏi lại").
- **Hoàn học phí** tính đủ ở 2 nhiệm vụ đạt mỗi ngày cam kết (trước là 3).
- Emma không cho điểm một vòng mà chính Emma đã nói đáp án.
- `scripts/spikes/mission_stats.py`: tỉ lệ đạt thật theo loại × mức, từng tuần, chỉ đọc.

## Assessment vs Reality

| Metric | Predicted (Plan) | Actual |
|---|---|---|
| Complexity | Large | Large |
| Files Changed | ~22 | 40 (39 sửa, 1 mới) |
| Confidence | — | Cao cho luật thuần và luồng chấm (có test); trung bình cho prompt của Emma (chưa nghe buổi thật) |
| Lines | — | +716 / −99 trong file cũ, 147 dòng file mới |

Nhiều file hơn dự tính vì luật mới chạm vào các bài test sẵn có, README, và hai nơi plan chưa kể: trang lịch sử (`lesson_marks.py`, `history-rows.ts`) và huy hiệu "không bỏ cuộc" (`badge_tiers.py`).

## Tasks Completed

| # | Task | Status | Notes |
|---|---|---|---|
| 1 | N vòng tốt nhất trong N+2 vòng đầu | Done | `challenges.counted`, lý do ghi rõ "tính N/M vòng" |
| 2 | "Chưa tính" khi Emma hỏi thiếu vòng | Done | |
| 3 | Xếp lớp chỉ một lần | Done | |
| 4 | Mức của thanh XP mở cho mọi kỹ năng | Done | Lệch plan (1) |
| 5 | Mức "Hoàn thành" | Done | Lệch plan (2) |
| 6 | Bỏ dở chỉ trừ lần đầu | Done | |
| 7 | Bài luyện theo mức | Done | |
| 8 | Dự trữ trên thanh đầy | Done | |
| 9 | Hoàn học phí: 2 nhiệm vụ mỗi ngày | Done | |
| 10 | Emma không cho điểm vòng đã mớm lời | Done | Chỉ sửa prompt; chưa nghe lại buổi thật |
| 11 | Công cụ đo tỉ lệ đạt | Done | Khớp bảng "Số liệu thật" của plan |
| 12 | Chữ luật và giao diện | Done | Thêm trang lịch sử, README |

## Validation Results

| Level | Status | Notes |
|---|---|---|
| Static Analysis | Pass | ruff, ruff format, mypy (121 file), tsc. biome còn 1 cảnh báo có từ trước (`nextBand` không dùng trong `web/src/ui/competency.ts`), không thuộc thay đổi này |
| Unit + Integration (server) | Pass | 861 test, coverage 96,4% (ngưỡng 80%) |
| Unit (web) | Pass | 607 test |
| Build | Pass | `vite build` ra thư mục tạm, không đụng `web/dist` |
| Database | Pass | Trên bản sao DB thật: so code cũ (HEAD) với code mới lúc khởi động, khác nhau đúng 2 ô `secured_band` 0→1 của một hồ sơ; không thêm dòng XP nào; chạy lần hai: 0. Chạy lại sau khi sửa theo review: vẫn vậy |
| Review độc lập | Pass sau khi sửa | 2 lỗi nặng và 1 lỗi vừa đã sửa, có test tái hiện; 2 điểm để chủ app quyết (xem dưới) |
| Browser | Pass | Bản sao DB, cổng 8790, 390px: thẻ "HOÀN THÀNH" và "CHƯA TÍNH" hiện đúng; server thử đã tắt |
| Edge Cases | Pass | Báo cáo cũ không có cờ mới vẫn đọc là "Chưa đạt"; bài thi không bao giờ ra "Chưa tính" / "Hoàn thành" |

Chưa làm: E2E Playwright cho luồng mới (cần buổi nói thật qua micro); nghe lại 3 buổi thật để xem prompt mới của Emma (rủi ro "chấm quá chặt lúc chơi" trong plan).

## Số liệu thật (script mới, bản sao DB, tuần từ 30/11/2026)

| | Lượt | Đạt | Hoàn thành | Trượt | Bỏ dở | Chưa chấm |
|---|---|---|---|---|---|---|
| Nhiệm vụ (không tính bài thi) | 12 | 0 | 0 | 7 | 4 | 1 |

XP được: +2 352 (huy hiệu 70%, xếp lớp 26%, nói tự do 5%, nhiệm vụ 0). XP trừ theo luật −342, áp được −211. Đây là mốc "trước khi đổi luật"; chạy lại script sau hai tuần để so.

## Files Changed

| File | Action | Lines |
|---|---|---|
| `server/src/tutor/learner/challenges.py` | UPDATED | +23 |
| `server/src/tutor/learner/criteria.py` | UPDATED | +46 / −8 |
| `server/src/tutor/learner/effort.py` | UPDATED | +41 / −11 |
| `server/src/tutor/learner/grading.py` | UPDATED | +14 / −2 |
| `server/src/tutor/learner/game_service.py` | UPDATED | +38 / −9 |
| `server/src/tutor/learner/sqlite_game.py` | UPDATED | +18 |
| `server/src/tutor/learner/roadmap_service.py` | UPDATED | +8 / −1 |
| `server/src/tutor/learner/missions.py` | UPDATED | +14 / −4 |
| `server/src/tutor/learner/exam_service.py` | UPDATED | +3 / −1 |
| `server/src/tutor/learner/competency_service.py` | UPDATED | +39 / −1 |
| `server/src/tutor/learner/service.py` | UPDATED | +7 |
| `server/src/tutor/learner/tuition.py` | UPDATED | +4 / −1 |
| `server/src/tutor/learner/rules.py` | UPDATED | +14 / −5 |
| `server/src/tutor/learner/lesson_marks.py` | UPDATED | +2 / −1 |
| `server/src/tutor/learner/badge_tiers.py` | UPDATED | +1 / −1 |
| `server/src/tutor/llm/prompts.py` | UPDATED | +6 / −2 |
| `server/src/tutor/api/schemas.py` | UPDATED | +5 / −2 |
| `server/tests/**` (11 file) | UPDATED | +321 / −26 |
| `web/src/api/schemas.ts` | UPDATED | +7 / −1 |
| `web/src/ui/mission-result.ts` | UPDATED | +34 / −8 |
| `web/src/ui/xp.ts` | UPDATED | +7 / −3 |
| `web/src/ui/styles/effort.css` | UPDATED | +6 |
| `web/src/pages/badges.ts` | UPDATED | +3 / −2 |
| `web/src/pages/history-rows.ts` | UPDATED | +1 |
| `web/tests/unit/*` (4 file) | UPDATED | +45 / −4 |
| `scripts/spikes/mission_stats.py` | CREATED | +147 |
| `README.md` | UPDATED | +9 / −6 |

## Deviations from Plan

1. **Task 4 chạy qua một hook, không nằm trong `_placed`.** `CompetencyService.realm_of` (gán bằng `GameService.realm`) được gọi sau mỗi lần chấm và một lần lúc khởi động. Lý do: kỹ năng có thể được xếp mức muộn (tự xếp sau vài buổi), sau khi rồng đã lên giai đoạn; chỉ sửa ở bài xếp lớp sẽ bỏ sót ca đó.
2. **"Hoàn thành" trả một lần cho mỗi nhiệm vụ, tra trong sổ XP** (`has_mission_reason`), không dùng cờ `retry`. Lý do: trượt lần đầu rồi làm lại được "Hoàn thành" vẫn đáng nhận nửa XP; cờ `retry` sẽ chặn ca đó.
3. **`judge(..., practice=...)`**: bài kiểm tra kỹ năng dùng chung hàm chấm với nhiệm vụ, nên cần một cờ để bài thi không bao giờ ra "Chưa tính" / "Hoàn thành".
4. **`MissionFacts.rounds_played`** (plan ghi "không đổi"): cần để câu lý do nói được "tính 6/8 vòng đã chơi".
5. **Thêm ngoài plan**: kết quả "Hoàn thành" trên trang lịch sử; huy hiệu "không bỏ cuộc" coi một lượt "Hoàn thành" là đã làm tới cùng; thẻ kết quả ngắt câu đúng giữa lý do và bước tiếp theo; thẻ "Chưa tính" không hiện điểm của nửa buổi.
6. **Q4**: không thu lại +100 XP xếp lớp đã trả thừa (theo mặc định của plan).
7. **"Đã trừ / đã trả chưa" hỏi sổ XP, không hỏi bộ đếm `tries`** (sau review). Plan dùng cờ `retry = tries > 0`. Cờ đó sai ở hai chỗ: buổi làm lại không ghi dòng XP nên lần khởi động sau tưởng là "chưa tính" và trừ lại; và bộ đếm tăng cả khi lần chấm bị lỗi, nên lần chấm lại bỏ sót khoản trừ. Giờ `has_mission_reason` tra mọi buổi của nhiệm vụ đó trong sổ.
8. **Dự trữ mang sang không phải một dòng XP riêng** (sau review). Plan ghi `XpChange("reserve_carried")`; như vậy XP đó bị cộng lần hai vào tổng XP và vào "XP tuần này". Giờ dự trữ được chuyển thẳng vào thanh mới, và dòng "Rồng lớn thêm một giai đoạn" ghi kèm số đã mang sang.

## Review độc lập (code-reviewer, đọc diff không kèm kết luận của người viết)

| # | Mức | Phát hiện | Xử lý |
|---|---|---|---|
| 1 | Nặng | Buổi làm lại (trượt / bỏ dở lần hai) không có dòng XP; lần khởi động sau bước backfill trừ lại lần nữa. Với trượt, lỗi này có từ trước; luật "bỏ dở chỉ trừ lần đầu" làm nó lan sang bỏ dở | Đã sửa (lệch plan 7), test `test_the_next_start_never_charges_a_second_try_again` |
| 2 | Nặng | Bỏ dở khi bộ chấm đang lỗi: bộ đếm lượt tăng trước, lần chấm lại bỏ sót khoản trừ | Đã sửa (lệch plan 7), test `test_a_mission_given_up_while_the_grader_was_down_still_costs_once` |
| 3 | Vừa | XP dự trữ mang sang bị tính hai lần vào tổng XP và biểu đồ tuần | Đã sửa (lệch plan 8), test dự trữ kiểm cả tổng XP |
| 4 | Vừa | Mức của thanh XP có thể đến từ ước lượng ban đầu của hồ sơ (chưa xếp lớp); mở mức đó cho kỹ năng nghĩa là kỹ năng đi qua các mức ở giữa mà không qua bài kiểm tra từng kỹ năng | **Để nguyên, chủ app quyết.** Đây đúng là quyết định Q4: sau mỗi lần thi lên giai đoạn, hệ thống vốn đã mở mức mới cho cả sáu kỹ năng; thay đổi này giữ cùng nguyên tắc cho người vào mức bằng xếp lớp. Điểm năng lực vẫn phải đo được thật, và bài thi lên giai đoạn vẫn là cửa duy nhất |
| 5 | Vừa | "Chưa tính" có thể bị lợi dụng: nói đủ số lượt rồi tự dừng trước khi đủ vòng thì thoát được khoản trừ lần đầu, không giới hạn số lần | **Chưa sửa, chủ app quyết.** Hệ thống không lưu ai là người kết thúc buổi. Thiệt hại tối đa là một khoản trừ lần đầu cho mỗi nhiệm vụ, không sinh ra XP. `mission_stats.py` in số lượt "Chưa tính" theo loại và mức, nên nếu bị lạm dụng sẽ thấy. Cách chặn nếu cần: mỗi nhiệm vụ chỉ được "Chưa tính" một lần mỗi ngày |

Review cũng xác nhận: "Chưa tính" / "Hoàn thành" không lọt vào bài thi; báo cáo cũ thiếu trường mới vẫn đọc được; "Hoàn thành" và xếp lớp không trả hai lần khi chấm lại; trượt bài thi lên giai đoạn với dự trữ đầy thì còn đúng một thanh đầy.

## Issues Encountered

- Các test tích hợp cũ dùng "trò chuyện đủ lượt nhưng `mission_done: False`" làm ca trượt; theo luật mới đó là "Hoàn thành". Đổi các test đó sang ca trượt thật (nói 5/8 lượt) và viết lại test cộng/trừ.
- Số trong test hoàn học phí đổi theo mẫu số mới (129 → 86 nhiệm vụ cho cùng khoá); tỉ lệ ví dụ giữ nguyên.
- Lúc kiểm trình duyệt, bản sao DB có một buổi đang chờ chấm; bộ chấm giả chấm nó và phát huy hiệu ảo. Đã đối chiếu lại bằng một bản sao mới chạy song song code cũ và code mới: không khác nhau về XP.

## Tests Written

20 test mới (18 server, 2 web), cộng các ca thêm vào test sẵn có.

| Test File | Tests | Coverage |
|---|---|---|
| `server/tests/unit/learner/test_challenges.py` | +2 | `counted`, chữ luật |
| `server/tests/unit/learner/test_criteria.py` | +4 | void, complete, ghi chú vòng được tính, trò chuyện "Hoàn thành" |
| `server/tests/unit/learner/test_effort.py` | +3 | nửa XP một lần, bỏ dở một lần, void, dự trữ |
| `server/tests/unit/learner/test_roadmap.py` (+1), `test_tuition.py`, `test_lesson_marks.py`, `test_badge_tiers.py` | +1, còn lại thêm ca vào test sẵn có | bài luyện theo mức, mẫu số hoàn phí, kết quả lịch sử, huy hiệu |
| `server/tests/integration/test_exam_flow.py` | +4 | xếp lớp một lần / đang chấm, mở mức kỹ năng, mang dự trữ |
| `server/tests/integration/test_challenge_flow.py` | +2 | Emma hỏi thiếu vòng; vòng thừa |
| `server/tests/integration/test_game_flow.py` (+2), `test_api.py` | +2 (lần khởi động sau không trừ lại; bỏ dở lúc bộ chấm lỗi vẫn trừ một lần), viết lại ca sẵn có | luồng "Hoàn thành", bỏ dở lần hai |
| `web/tests/unit/effort.test.ts`, `game.test.ts`, `exams.test.ts`, `history-redesign.test.ts` | +2, còn lại thêm ca vào test sẵn có | thẻ kết quả, thanh XP có dự trữ, sổ XP, lịch sử |

## Next Steps

- [ ] Chủ app chạy `make start` khi không có ai đang học (thay đổi chỉ có hiệu lực sau đó; lần khởi động đầu mở 2 kỹ năng đang kẹt)
- [ ] Quyết hai điểm còn mở của review (#4 mở mức theo thanh XP; #5 giới hạn "Chưa tính")
- [ ] Nghe lại 3 buổi Phản xạ nhanh / Hỏi lại sau khi chạy bản mới để xem Emma có chấm quá chặt không
- [ ] Sau hai tuần: chạy `mission_stats.py`, rồi mới quyết có đổi ngưỡng đạt 60/65/70/75 hay không
- [ ] Thứ Hai 14/12 là tuần đầu tiên bị trừ XP cam kết: bản mới nên chạy trước ngày đó
