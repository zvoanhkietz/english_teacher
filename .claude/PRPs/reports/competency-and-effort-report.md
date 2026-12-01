# Implementation Report: Năng lực và nỗ lực

## Summary

Điểm số tách thành hai sổ không trộn vào nhau:

- **Năng lực**: sáu kỹ năng, mỗi kỹ năng 0–600 điểm, cập nhật bằng bằng chứng có trọng số, suy giảm khi không luyện, chặn ở đỉnh bậc cho đến khi qua bài kiểm tra.
- **Nỗ lực**: XP chỉ đến từ nhiệm vụ được chấm đạt. Điều kiện đạt khó dần theo bậc, XP thì không tăng. Mất XP khi trượt, bỏ dở hoặc học thiếu tuần. Cấp nỗ lực có đường cong tăng dần và mốc giữ.

Thêm bài kiểm tra lên bậc, bài xếp lớp, cam kết với tỉ lệ hoàn học phí **mô phỏng**, và sổ XP kiểm tra lại được.

## Assessment vs Reality

| Metric | Predicted (Plan) | Actual |
|---|---|---|
| Complexity | XL | XL |
| Files Changed | ~45 | 127 (44 mới, 80 sửa, 3 xoá) |
| Lines | — | +4 855 / −951 trong file cũ, ~8 400 dòng file mới (gồm test) |

## Tasks Completed

| # | Task | Status | Notes |
|---|---|---|---|
| 1.1–1.6 | Thang năng lực, bằng chứng, grader ước lượng tuyệt đối, lưu trữ V8, service, giao diện | Done | |
| 2.1–2.5 | Số đo lưu loát, nhìn chữ, từ vựng, lưu kết quả chấm âm (V9), mật độ lỗi | Done | 2.5 lệch plan (xem dưới) |
| 2.6 | Hiệu chỉnh điểm neo trên bản sao DB | Done | `scripts/spikes/calibrate_competency.py` |
| 2.7 | Spike trọng âm, ngữ điệu | Done (khảo sát) | Dưới 80%: dừng, ghi vào README |
| 3.1–3.5 | Luật nỗ lực, tiêu chí theo bậc, bộ ba nhiệm vụ ngày, nhiệm vụ tuần, Emma theo số của bậc, service nỗ lực, V10 | Done | |
| 3.6 | Mô phỏng kinh tế | Done | Bảng dưới |
| 3.7 | Giao diện nỗ lực | Done | |
| 4.1 | Bài kiểm tra lên bậc, bài xếp lớp, điều kiện thi | Done | |
| 4.2 | Suy giảm hiện cho học viên | Done | |
| 5.1–5.3 | Cam kết (V11), XP đã xác minh, tỉ lệ hoàn mô phỏng, sổ có bằng chứng | Done | |
| 5.4 | README | Done | Gồm mục "Trước khi dùng tiền thật" |

## Validation Results

| Level | Status | Notes |
|---|---|---|
| Static Analysis | Pass | ruff, ruff format, mypy (88 file), biome, tsc |
| Unit + Integration (server) | Pass | 484 test, phủ 96% |
| Unit (web) | Pass | 327 test, phủ 95,8% câu lệnh |
| E2E | Pass | 3 test Playwright (thêm luồng bài xếp lớp: chat khoá, không gợi ý) |
| Model (Claude thật, tài khoản Team) | Pass | 7 test: grader ước lượng từng kỹ năng; truyện B1 đúng độ dài; câu Nói theo A1 ≤ 5 từ; bài thi không tiếng Việt, dùng đúng đề cố định |
| Migration | Pass | Bản sao DB thật nâng V9 → V11, schema trùng với DB mới; chỉ in số liệu |
| Code review | Done | 6 lỗi tìm được, đã sửa cả 6, mỗi lỗi có test |

## Mô phỏng kinh tế (16 tuần, `scripts/spikes/xp_sim.py`)

| Học viên | 4 tuần | 8 tuần | 16 tuần | Cấp | Tuần lỗ | Hoàn (chưa thi) |
|---|---|---|---|---|---|---|
| Đều đặn 5 ngày/tuần | 3 830 | 7 660 | 15 320 | 23 | 0 | 61% |
| Chăm 7 ngày/tuần | 5 067 | 10 180 | 20 232 | 26 | 0 | 60% |
| Thất thường (5 rồi 1) | 2 015 | 3 688 | 6 817 | 17 | 8 | 27% |
| Cày một loại dễ | 3 280 | 6 560 | 13 120 | 22 | 0 | 52% |

Cày một loại dễ được ít hơn học đều; tuần học thiếu bị lỗ. Phần còn lại tới 90% chỉ đến từ bài kiểm tra.

## Deviations from Plan

- **Xếp bậc tự động bằng bằng chứng.** Kỹ năng chưa có `secured_band` cho đến khi đủ bằng chứng; khi đủ thì tự xếp bậc. Bài xếp lớp là tuỳ chọn, không bắt buộc. Lý do: không chặn người dùng hiện có.
- **Không có bài kiểm tra riêng cho mức chung.** Mức chung bị chặn bởi các kỹ năng đã qua cổng và kỹ năng yếu nhất + 100.
- **Mốc giữ ở cấp 5, 10, 15…** thay vì công thức `5 × floor((level−1)/5) + 1`.
- **Mật độ lỗi ngữ pháp không làm bằng chứng.** Không thấy lỗi thì đẩy ngữ pháp lên B1 sai. Con số chỉ đưa cho grader.
- **Giữ tên `game_service.py`** thay vì đổi thành `effort_service.py`, để bớt thay đổi không cần thiết.
- **Phạt theo tuần, không theo ngày.** Khi mở app, tuần trước thiếu bao nhiêu ngày cam kết thì −40 mỗi ngày, cộng −100 vì hụt nhiệm vụ tuần. Tuần chưa chấm xong thì chưa chốt.
- **`wordfreq`** thay cho danh sách từ tự đóng gói.
- **XP kế hoạch = 85% tuần đều hoàn hảo.** Mô phỏng cho thấy học đều mà trượt 1/10 nhiệm vụ đạt khoảng 87%.
- **Đổi điều kiện cam kết là bắt đầu cam kết mới từ hôm nay** (cam kết cũ giữ trong lịch sử). Với tiền thật thì phải khoá kỳ.
- **Thông tin buổi gửi về trình duyệt bằng tin `lesson.info`** (cờ thi, số lượt, số vòng).

## Issues Encountered

Review server tìm ra 6 lỗi, đã sửa hết:

1. **Nghiêm trọng:** gửi lại mã nhiệm vụ đã làm vẫn được XP. Đã sửa: nhiệm vụ chỉ gắn vào buổi khi thật sự bắt đầu, nhận nhiệm vụ là một câu lệnh SQL nguyên tử, và chỉ chấm nhiệm vụ trong đúng buổi của nó.
2. Lần mở app đầu sau khi nâng cấp phạt cả tuần đã học. V10 đóng sẵn các tuần cũ, và mọi buổi có XP theo luật cũ được tính là ngày học.
3. Tuần có buổi chưa chấm xong bị chốt sớm. Giờ tuần đó chờ chấm xong mới chốt.
4. Đổi số ngày cam kết kéo lùi ngày bắt đầu và làm phồng tỉ lệ hoàn.
5. Bài thi mở từ trước vẫn thi được sau khi kỹ năng đã tụt, và hai yêu cầu cùng lúc mở hai bài thi. Đã thêm kiểm tra lại cổng thi và khoá.
6. Màn hình luật thi nghe C1/C2 ghi thiếu số câu đúng cần có. Ngoài ra, việc đổi đường cong cấp có thể bị một lần ghi khác đè lên lúc khởi động; đã đưa vào trong khoá.

## Tests Written

| Test File | Coverage |
|---|---|
| `server/tests/unit/learner/test_competency.py`, `test_evidence.py`, `test_lexical.py` | Thang, cập nhật, suy giảm, cổng bậc, bằng chứng |
| `server/tests/unit/learner/test_criteria.py`, `test_effort.py`, `test_checkpoint.py`, `test_stake.py` | Tiêu chí, XP, bài thi, tỉ lệ hoàn |
| `server/tests/unit/audio/test_speech_stats.py` | Số đo lưu loát |
| `server/tests/integration/test_game_flow.py` | XP nói tự do, đạt, trượt, bỏ dở, lần 3 cùng loại, bộ ba, nhiệm vụ tuần, chốt tuần, chấm lại, backfill, đổi đường cong, chơi lại nhiệm vụ, tranh chấp |
| `server/tests/integration/test_exam_flow.py` | Xếp lớp, qua hoặc trượt, chờ 3 ngày, mở chat thì không tính, grader hỏng, suy giảm, cổng đã đóng |
| `server/tests/integration/test_stake_flow.py` | Cam kết, XP đã xác minh, dựng lại tổng XP từ sổ |
| `server/tests/integration/test_api.py`, `test_lesson_recording.py`, `test_repositories.py` | API, khoá gợi ý khi thi, migration V10 |
| `server/tests/models/test_real_engines.py` | Emma theo số của bậc, chạy bài thi, grader |
| `web/tests/unit/effort.test.ts`, `exams.test.ts`, `competency.test.ts` và các test cũ | Giao diện |
| `web/tests/e2e/lesson.spec.ts` | Luồng bài xếp lớp |

## Next Steps

- [ ] Bạn dùng thử trên app thật: bài xếp lớp, ba nhiệm vụ hôm nay, báo cáo ĐẠT/CHƯA ĐẠT
- [ ] Commit khi bạn đồng ý (đang ở nhánh `feat/competency-and-effort`, chưa commit)
- [ ] Trước khi dùng tiền thật: xem mục cùng tên trong README
