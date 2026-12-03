# Plan: Cắt lãng phí token của Emma mà không đổi chất lượng dạy

## Summary

Đo trên dữ liệu thật (bảng `ai_usage`, 01–02/12/2026, 34 buổi) cho thấy khoảng một phần ba chi phí Claude không mua được gì cho việc dạy: giá ghi cache đang ở mức đắt nhất, bản chấm điểm ghi cache rồi không bao giờ đọc lại, prompt mang theo luật của 9 loại nhiệm vụ trong khi mỗi buổi chỉ dùng một, và ảnh camera được gửi khi không ai nhờ Emma nhìn. Plan này cắt các khoản đó. Mô hình, luật dạy, trí nhớ, lịch sử hội thoại và thang chấm giữ nguyên.

## User Story

Là người vận hành Emma cho gia đình bằng phiên Claude cá nhân,
tôi muốn mỗi buổi học tốn ít token hơn,
để hạn mức của tôi đủ cho nhiều buổi hơn mà con tôi vẫn được dạy như hôm nay.

## Metadata

- **Complexity**: Medium
- **Source PRD**: N/A
- **Estimated Files**: khoảng 14 (8 mã nguồn, 6 kiểm thử)

---

## Số đo hiện tại

Giá suy ra từ dữ liệu (khớp 3 dòng mẫu trong sai số 3%), mô hình `claude-sonnet-5`:

| Loại token | Giá /1 triệu | Ghi chú |
|---|---|---|
| Đọc cache | $0.20 | lịch sử và prompt được đọc lại mỗi lượt |
| Ghi cache (TTL 1 giờ) | $4.00 | gấp 20 lần đọc; Claude Code tự chọn TTL 1 giờ cho tài khoản thuê bao |
| Ghi cache (TTL 5 phút) | $2.50 | chưa dùng |
| Đầu vào không cache | $2.00 | |
| Đầu ra | $10.00 | |

Trên tài khoản thuê bao, số tiền là ước lượng theo giá API; plan coi nó là thước đo hạn mức.

Chi theo mục đích (tổng $2.29):

| Mục đích | Số lần | Chi | Tỷ lệ |
|---|---|---|---|
| Buổi học (`lesson`) | 34 buổi, 546 lượt | $1.375 | 60% |
| Chấm điểm (`grading`) | 13 | $0.765 | 33% |
| Tổng hợp góp ý (`digest`) | 3 | $0.112 | 5% |
| Phân tích đánh giá (`feedback`) | 2 | $0.040 | 2% |

Bên trong buổi học: ghi cache khoảng 49%, đọc cache 35%, đầu ra 16%.

Một buổi mẫu (33 lượt, 12 phút, bắt đầu nguội, không ảnh) tốn khoảng $0.18, cộng $0.07 chấm điểm, tức khoảng $0.25.

Các số đo khác:

- Phần hệ thống được cache là 7 108 token: prompt của Emma khoảng 5 400, phần còn lại do Claude Code thêm.
- Mỗi lượt thêm khoảng 200 token vào lịch sử; lượt có ảnh thêm khoảng 480.
- 171 trên 546 lượt có ảnh (31%); một buổi 33 lượt của Helen có 13 ảnh.
- 22 trên 34 buổi kết thúc mà học viên gần như chưa nói (`skipped`), tốn $0.346 (15% tổng). Phần lớn là các lần thử kết nối trong lúc phát triển.
- 2 trên 13 lần chấm phải gọi Claude hai lần, 1 lần gọi bốn lần ($0.134).
- Bản chấm trung bình 4 800 ký tự: `next_topics` 22%, `estimates` 14%, `mistakes` 12%, `app_feedback` 11%.
- 6 trên 12 lần chấm là cho buổi có 8 lượt học viên trở xuống; 4 lần cho buổi có 5 lượt trở xuống.

---

## Các khoản lãng phí, xếp theo tiền

Tiết kiệm tính trên buổi mẫu $0.25 và là ước tính; Task 8 đo lại.

| # | Lãng phí | Vì sao là lãng phí | Cách cắt | Tiết kiệm |
|---|---|---|---|---|
| W1 | Ghi cache TTL 1 giờ trong buổi học | Các lượt cách nhau vài giây, TTL 5 phút là đủ; 1 giờ đắt hơn 60% | Ép TTL 5 phút cho phiên dạy | ~9% |
| W2 | Chấm điểm ghi cache rồi bỏ | Một lần gọi, bài hội thoại không bao giờ được đọc lại; đang trả gấp đôi giá đầu vào | Tắt cache cho các lần gọi một lượt (chấm, feedback, digest) | ~6% |
| W3 | Prompt mang luật không dùng | 9 loại nhiệm vụ, luật thi, luật camera luôn có mặt; mỗi buổi dùng nhiều nhất một loại. Đoạn `listen_story` lặp hai lần | Ghép prompt theo buổi | ~6% |
| W4 | Chấm lại do lỗi định dạng | 15% lần chấm gọi Claude hai lần trở lên | Ghi lý do, sửa chỗ prompt và schema lệch nhau | ~4% |
| W5 | Bản chấm dài ở phần không dạy | `next_topics` 3–5 ý và `app_feedback` tới 5 ghi chú mỗi buổi | 3 ý, 2 ghi chú | ~3% |
| W6 | Ảnh không ai nhờ | Từ "this", "that", "here", "see" trong câu nói bình thường cũng kích hoạt gửi ảnh; ảnh nằm lại trong lịch sử | Siết luật gửi ảnh | 0% khi tắt camera, tới ~15% khi bật |
| W7 | Chấm buổi quá ngắn | Dưới 5 câu, giám khảo vốn phải bỏ trống các kỹ năng nói | Ngưỡng 5 lượt | $0.05 mỗi buổi ngắn |
| W8 | Gọi Claude khi học viên chưa nói gì | Lời tạm biệt và hai câu nhắc im lặng của buổi 0 lượt | Câu có sẵn | ~$0.01 mỗi buổi rỗng |
| W9 | Dòng `<total_tokens>` mỗi lượt | Claude Code chèn vào từng lượt, Emma không dùng | Tắt nếu có công tắc | ~2% |

Tổng ước tính cho buổi mẫu không camera: khoảng 30%.

## Giữ nguyên

Đây là những thứ quyết định chất lượng dạy và plan không đụng tới:

- Mô hình `claude-sonnet-5` cho cả dạy và chấm.
- Toàn bộ luật TEACHING, MEMORY, LEVEL, VIETNAMESE, PRONUNCIATION và luật chung của MISSIONS.
- Lịch sử hội thoại đầy đủ trong buổi (không tóm tắt, không cắt bớt).
- Thẻ `<fix why_vi>`, `<round>`, `<drill>`, `<note>`.
- Thang CEFR và độ nghiêm của giám khảo; các phần học viên đọc (tóm tắt, điểm mạnh, cần luyện, lỗi, từ mới).
- Ảnh khi học viên nhờ nhìn hoặc Emma xin nhìn (`<look/>`), và độ phân giải ảnh.

## NOT Building

- Không đổi sang mô hình rẻ hơn cho bất kỳ lần gọi nào.
- Không rút ngắn câu trả lời của Emma hay bỏ thẻ biểu cảm.
- Không tóm tắt lịch sử giữa buổi, dù đọc lịch sử là 35% chi phí buổi học.
- Không sửa việc 9% câu trả lời bị ngắt giữa chừng: đó là giá của việc cho học viên chen lời.

---

## Mandatory Reading

| Priority | File | Why |
|---|---|---|
| P0 | `server/src/tutor/llm/claude_session.py` | `build_options` đặt biến môi trường của phiên dạy |
| P0 | `server/src/tutor/llm/prompts.py` | các đoạn prompt và `build_system_prompt` |
| P0 | `server/src/tutor/learner/evaluator.py` | prompt chấm, `ClaudeEvaluator.options` |
| P0 | `server/src/tutor/learner/report.py` | schema của bản chấm |
| P1 | `server/src/tutor/llm/oneshot.py` | lần gọi một lượt của feedback và digest |
| P1 | `server/src/tutor/llm/vision_policy.py` | luật gửi ảnh |
| P1 | `server/src/tutor/session/reducer.py` | `_lesson_end`, `_silence`, `_ctx` |
| P1 | `server/src/tutor/session/orchestrator.py` | `fx.StartLlm`, `llm_factory`, ghi `teacher.reply` |
| P2 | `server/src/tutor/main.py` | `prompt_features`, `build_real_engines` |

## Files to Change

| File | Action | Justification |
|---|---|---|
| `server/src/tutor/llm/claude_session.py` | UPDATE | biến môi trường TTL 5 phút, tắt dòng nhắc token |
| `server/src/tutor/llm/oneshot.py`, `learner/evaluator.py` | UPDATE | tắt cache cho lần gọi một lượt; ghi lý do gọi lại |
| `server/src/tutor/llm/prompts.py` | UPDATE | `build_system_prompt(features, mission_type, exam)` |
| `server/src/tutor/main.py`, `session/orchestrator.py` | UPDATE | `llm_factory` nhận loại nhiệm vụ của buổi |
| `server/src/tutor/learner/report.py`, `evaluator.py` | UPDATE | giới hạn `next_topics`, `app_feedback` |
| `server/src/tutor/llm/vision_policy.py`, `config.py` | UPDATE | luật gửi ảnh, ngưỡng chấm |
| `server/src/tutor/session/reducer.py` | UPDATE | câu có sẵn khi học viên chưa nói |
| `server/src/tutor/session/orchestrator.py` | UPDATE | ghi token của từng lượt vào journal |
| `scripts/token_report.py` | CREATE | bảng token theo buổi từ journal và `ai_usage` |

---

## Step-by-Step Tasks

Mọi lần thử với mô hình thật chạy bằng phiên team: `env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file …`.

### Task 1: Đo được từng lượt
- **ACTION**: Ghi `input`, `cache_read`, `cache_write`, `output` của `LlmDone.usage` vào dòng `teacher.reply` của journal. Viết `scripts/token_report.py` in bảng theo buổi: lượt, token từng loại, tiền, số ảnh, số lượt `cache_read == 0` sau lượt đầu.
- **GOTCHA**: `usage` có thể là `None` khi lượt bị huỷ lúc còn trong hàng đợi.
- **VALIDATE**: Chạy script trên các journal cũ không lỗi (thiếu trường thì để trống); kiểm thử đơn vị cho dòng journal.

### Task 2: TTL 5 phút cho phiên dạy (W1)
- **ACTION**: Thử trước: một phiên 3 lượt với `FORCE_PROMPT_CACHING_5M=1` trong `env` của `ClaudeAgentOptions`, đọc `usage.cache_creation` trong tệp phiên của Claude Code xem token rơi vào `ephemeral_5m_input_tokens`. Nếu đúng, thêm vào `build_options`.
- **GOTCHA**: Tên biến lấy từ chuỗi trong CLI đóng gói của SDK (`FORCE_PROMPT_CACHING_5M`, `CLAUDE_CODE_PROMPT_CACHE_TTL`, `CLAUDE_CODE_MESSAGES_PROMPT_CACHE_TTL`); ý nghĩa chưa được kiểm chứng. Nếu không biến nào có tác dụng thì bỏ task, không tìm đường vòng.
- **GOTCHA**: Học viên dừng quá 5 phút giữa buổi thì lượt sau ghi lại cả lịch sử (khoảng $0.04 cho buổi dài). Task 1 đếm số lần này.
- **VALIDATE**: Thử cho thấy ghi ở mức 5 phút và các lượt sau vẫn đọc từ cache.

### Task 3: Tắt cache cho lần gọi một lượt (W2)
- **ACTION**: Thêm `DISABLE_PROMPT_CACHING=1` vào `env` của `ClaudeEvaluator.options` và `ClaudeJson._options`.
- **GOTCHA**: Khi lần chấm phải gọi lại, lần hai trả đủ giá đầu vào; vì vậy làm Task 4 cùng lúc.
- **VALIDATE**: Chấm lại một buổi đã lưu: `cache_write_tokens == 0`, bản chấm hợp lệ.

### Task 4: Hết gọi lại khi chấm (W4)
- **ACTION**: Ghi `num_turns` và lý do vào log `eval.answered` khi lớn hơn 1. Chấm lại 12 buổi đã lưu, gom các lý do, rồi sửa chỗ prompt và schema nói khác nhau (ví dụ prompt cho phép bỏ trống một trường mà schema bắt buộc).
- **VALIDATE**: 12 buổi chấm lại, không buổi nào gọi quá một lần.

### Task 5: Bản chấm gọn phần không dạy (W5)
- **ACTION**: Trong `EVAL_SYSTEM` và schema: `next_topics` đúng 3 ý (một `roadmap`, một `review`, một `interest`), `app_feedback` tối đa 2.
- **GOTCHA**: `roadmap_service.py:383` đọc `next_topics`; kiểm tra nó không cần quá 3 ý.
- **VALIDATE**: Chấm lại 12 buổi, so với bản cũ theo mục Kiểm tra chất lượng.

### Task 6: Prompt theo buổi (W3)
- **ACTION**: Tách `_MISSIONS` thành luật chung và một đoạn cho mỗi loại. `build_system_prompt(features, mission_type=None, exam=False)` chỉ ghép đoạn của loại đang học; `_EXAM` chỉ khi là bài thi; buổi không nhiệm vụ chỉ có luật chung và câu "Without a mission line…". Gộp hai đoạn `listen_story`. `llm_factory` nhận loại nhiệm vụ từ sự kiện bắt đầu buổi (`fx.StartLlm` chạy sau khi đã biết nhiệm vụ).
- **GOTCHA**: `vocab_guess` nhắc tới nút gợi ý trong EVENTS; giữ câu đó ở EVENTS vì nó cũng nói về các trò chơi khác.
- **GOTCHA**: Đoạn CAMERA chỉ bỏ được khi `camera_mode == "off"`; học viên có thể bật camera giữa buổi nên không gắn nó với trạng thái nút.
- **VALIDATE**: Kiểm thử đơn vị: mỗi loại nhiệm vụ cho ra prompt chứa đúng đoạn của nó và không chứa đoạn của loại khác; bộ thử hội thoại ở mục Kiểm tra chất lượng.

### Task 7: Ảnh chỉ khi cần, buổi rỗng, ngưỡng chấm (W6, W7, W8, W9)
- **ACTION** (ảnh): Bỏ các từ chỉ định chung khỏi `_LOOK_WORDS` (`this, that, these, those, here, see`), giữ các cụm nói rõ việc nhìn (`look at`, `show`, `what is this`, `how many fingers`, `wearing`, `holding`, `màu`, `giơ`, `nhìn`, `xem`). `max_frames_per_session` 15 → 8, `frame_min_gap_turns` 3 → 5.
- **ACTION** (buổi rỗng): Trong `_lesson_end` và `_silence`, khi `learner_turns == 0` thì phát câu có sẵn qua TTS, không gọi Claude.
- **ACTION** (ngưỡng): `eval_min_turns` 3 → 5; ngoại lệ cho buổi đã chơi đủ vòng thử thách giữ nguyên.
- **ACTION** (dòng nhắc): Thử `CLAUDE_CODE_TOTAL_TOKENS_REMINDER=0`; nếu dòng `<total_tokens>` biến mất khỏi tệp phiên thì thêm vào `build_options`.
- **GOTCHA**: `<look/>` của Emma và ảnh lúc bắt đầu buổi không đổi.
- **VALIDATE**: Kiểm thử `vision_policy`: "I think that is good" không gửi ảnh, "What is this?" có gửi. Kiểm thử reducer cho buổi 0 lượt.

### Task 8: Đo lại
- **ACTION**: Sau ba buổi học thật trên bản mới, chạy `scripts/token_report.py` và so với bảng "Số đo hiện tại".
- **VALIDATE**: Xem Acceptance Criteria.

---

## Kiểm tra chất lượng

Mỗi thay đổi chạm vào prompt phải qua so sánh trước và sau trên mô hình thật.

**Emma (Task 6).** Một kịch bản 6 lượt cho mỗi loại trong 9 loại nhiệm vụ, một bài thi và một buổi không nhiệm vụ, chạy với prompt cũ và prompt mới. Đạt khi với prompt mới:

- mỗi vòng có thẻ `<round>` đúng `kind` và đúng thuộc tính của loại đó;
- `vocab_guess` có `<word>` đầu mỗi vòng và không nói ra từ trước khi vòng kết thúc;
- câu sửa lỗi vẫn theo mẫu (một câu mẫu, một lý do, xin nhắc lại) và có `<fix why_vi>`;
- không có `<vi>` khi học viên không yêu cầu;
- độ dài lượt không quá ba câu, trừ truyện của `listen_story`.

**Giám khảo (Task 4, 5).** Chấm lại 12 buổi đã lưu bằng prompt cũ và mới. Đạt khi:

- cấp CEFR từng kỹ năng trùng nhau, hoặc lệch nhiều nhất một nấc `within`;
- `mission_done` trùng ở mọi buổi;
- phán quyết `round_checks` trùng ít nhất 95%;
- các trường học viên đọc không bị bỏ trống ở buổi trước đó có.

Chấm lại 12 buổi hai lần tốn khoảng $1.2 trên phiên team.

## Validation Commands

```bash
cd server && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file pytest -q
cd server && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file ruff check . && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file mypy src
env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file python scripts/token_report.py
```

EXPECT: kiểm thử qua, không lỗi kiểu, bảng token in ra cho mọi journal.

## Acceptance Criteria

- [ ] Buổi 30 lượt trở lên, không camera: tiền buổi học giảm ít nhất 20% so với $0.18.
- [ ] Một lần chấm tốn nhiều nhất $0.05 và gọi Claude đúng một lần.
- [ ] Buổi có camera: nhiều nhất 8 ảnh, không ảnh nào đến từ câu nói không nhắc việc nhìn.
- [ ] Buổi 0 lượt học viên: đúng một lần gọi Claude (lời chào).
- [ ] Bộ thử Emma và bộ chấm lại đều đạt.
- [ ] Mọi kiểm thử cũ vẫn qua.

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Biến môi trường TTL không có tác dụng với tài khoản thuê bao | Trung bình | Mất khoản 9% | Task 2 thử trước; không được thì bỏ |
| Prompt theo buổi làm Emma chạy sai một trò chơi | Thấp | Cao | Bộ thử 11 kịch bản; lệch thì giữ đoạn cũ cho loại đó |
| Giám khảo đổi điểm khi sửa schema | Thấp | Cao (điểm gắn với học phí) | Chấm lại 12 buổi, so từng kỹ năng |
| Siết ảnh làm Emma "không thấy" khi trẻ giơ đồ vật mà không nói gì | Trung bình | Thấp | `scene_changed` và `<look/>` vẫn hoạt động; Emma xin nhìn khi cần |
| Hạn mức thuê bao không tính theo giá API | Trung bình | Tiết kiệm thật khác ước tính | Task 8 báo cả số token từng loại, không chỉ tiền |

## Quyết định cần chủ dự án

Plan dùng các giá trị khuyến nghị; đổi thì báo trước khi làm Task 5 và 7.

1. Ngưỡng chấm 5 lượt thay vì 3: buổi 3–4 lượt sẽ không có bản chấm của Claude, chỉ có số đo của app.
2. Tối đa 8 ảnh mỗi buổi thay vì 15.
3. `next_topics` còn 3 ý mỗi buổi.

## Notes

- Claude Code gắn vào ngữ cảnh của Emma một dòng `session_context` chứa email của tài khoản đang đăng nhập trên máy Mac (thấy trong tệp phiên dưới `~/.claude/projects/…-data-claude-cwd/`). Khoảng 80 token, không đáng kể về tiền, nhưng là thông tin Emma không cần biết. Nằm ngoài plan này; đáng xem riêng.
- Đọc lại lịch sử (35% chi phí buổi học) tăng theo bình phương số lượt. Một buổi 70 lượt đọc hơn 1 triệu token. Nếu sau này cần cắt tiếp thì đây là chỗ lớn nhất còn lại, nhưng mọi cách cắt đều đụng tới trí nhớ của Emma trong buổi.

---

## Kết quả (2026-12-03)

Đã làm cả 9 mục. Đo trên mô hình thật bằng phiên team.

| Mục | Kết quả đo |
|---|---|
| W1 TTL 5 phút | `FORCE_PROMPT_CACHING_5M=1` có tác dụng: token ghi rơi vào `ephemeral_5m`, các lượt sau vẫn đọc từ cache |
| W2 tắt cache khi chấm | `DISABLE_PROMPT_CACHING=1`: 12 lần chấm lại, không lần nào ghi cache |
| W3 prompt theo buổi | 21 600 ký tự → 17 300 (buổi tự do) đến 18 800 (đoán từ); bài thi giữ đủ |
| W4 chấm lại | Bản chấm gửi thành một đối tượng `report`; tối đa một lần viết lại (`max_turns=3`). 11 trên 12 lần chấm một lượt, 1 lần viết lại vì JSON hỏng |
| W5 bản chấm gọn | 3 ý chủ đề, 2 ghi chú. Token đầu ra của 12 lần chấm: 39 419 → 33 988 |
| W6 ảnh | Luật mới trong `vision_policy.py`; chưa đo trên buổi thật có camera |
| W7 ngưỡng chấm | `eval_min_turns = 5` |
| W8 buổi rỗng | Lời tạm biệt có sẵn khi học viên chưa nói; câu nhắc im lặng vẫn do Claude nói vì nó giúp người chưa biết trả lời |
| W9 dòng nhắc token | `CLAUDE_CODE_TOTAL_TOKENS_REMINDER=off` (giá trị `0` không có tác dụng) |

Chấm 12 buổi: $0.630 → $0.534 dù có một lần viết lại.

### Lệch so với kế hoạch

- **Thẻ chấm vòng cũng phải theo buổi.** Lần thử đầu, Emma tự đánh dấu vòng trong bài shadowing và role-play vì prompt còn nhắc thẻ `<round>` "trong nhiệm vụ có chấm" mà không nói nhiệm vụ nào. Buổi không chấm vòng giờ không được nhắc tới thẻ đó; buổi có chấm chỉ thấy loại vòng của mình. Thử lại 2 lượt cho mỗi loại có chấm: không thẻ sai loại, không thẻ thiếu kết quả.
- **Chấm lại không hết hẳn.** Kế hoạch đặt mục tiêu "đúng một lần gọi"; thực tế còn khoảng 1 trên 12 lần phải viết lại.
- **Tiết kiệm prompt nhỏ hơn ước tính** (khoảng 700–1 000 token thay vì 1 200–1 500): đoạn CAMERA giữ nguyên vì học viên có thể bật camera giữa buổi.

### Chưa kiểm chứng

- **Giám khảo mới so với cũ.** So bản chấm mới với bản đã lưu thì 8 trên 35 ước lượng kỹ năng lệch từ hai nấc trở lên, đều theo hướng thấp hơn. Nhưng 9 trên 12 bản đã lưu được chấm bằng prompt cũ hơn (giám khảo đổi lần cuối ở commit `de1e110`), nên phép so này không tách được ảnh hưởng của thay đổi lần này. Phép so công bằng (chạy giám khảo cũ trên cùng dữ liệu, khoảng $0.6) chưa chạy.
- Số đo trên buổi học thật (Task 8) chờ ba buổi đầu tiên sau khi chạy lại `make start`.
