# Emma — giáo viên tiếng Anh giao tiếp chạy trên Mac

Bạn nói tiếng Anh với Emma qua micro; Emma trả lời bằng giọng nói, sửa lỗi nhẹ nhàng, tự dựng câu chuyện để dò trình độ, và giải thích bằng tiếng Việt khi bạn bí. "Bộ não" là Claude (phiên Claude cá nhân của bạn); nhận dạng giọng nói, giọng đọc và phát hiện hết lượt nói đều chạy trên máy.

Plan nền tảng: [.claude/PRPs/plans/ai-english-teacher-avatar.plan.md](.claude/PRPs/plans/ai-english-teacher-avatar.plan.md) (đã xong giọng nói, nhân vật Live2D, camera).
Plan chương trình luyện nghe–nói: [.claude/PRPs/plans/completed/speaking-coach-platform.plan.md](.claude/PRPs/plans/completed/speaking-coach-platform.plan.md) (đã xong cả 5 giai đoạn; báo cáo trong `.claude/PRPs/reports/`).

## Chạy

```bash
make setup     # lần đầu: cài thư viện, tải model (~3 GB)
make start     # build giao diện, mở Chrome ở http://127.0.0.1:8787
make dev       # như trên nhưng giao diện ở http://localhost:5173 (sửa code là thấy ngay)
```

Cần file `.env` ở thư mục gốc có `CLAUDE_CODE_OAUTH_TOKEN` (token Claude cá nhân, xem `.env.example`). Chỉ app đọc file này; test và công cụ dev dùng đăng nhập Claude Code trong Keychain.

## Các màn hình

| Màn hình | Có gì |
|---|---|
| Chọn hồ sơ | Mỗi người (ví dụ bố và con) một hồ sơ trên máy, không mật khẩu |
| Trang chủ | Cấp độ, thanh XP, chuỗi ngày; thẻ mục tiêu (đích, hạn, còn bao nhiêu kỹ năng, cần mấy buổi/tuần, có kịp không); 3 chủ đề gợi ý hoặc "Nói tự do"; tam giác Nói–Nghe–Từ vựng; 7 ngày gần nhất; buổi gần nhất |
| Buổi học | Cuộc gọi với Emma; thẻ nhiệm vụ phía trên nhân vật (ẩn được); thanh tiến độ buổi (thời gian, lượt nói, số vòng) cho biết còn thiếu gì để được tính; nút Gợi ý luôn hiện; kết thúc sớm thì app hỏi lại và nói rõ sẽ mất gì |
| Báo cáo buổi | Vòng điểm tổng, tam giác kỹ năng, điểm nổi bật và việc cần luyện; kết quả thử thách; sổ XP của buổi; huy hiệu mới; chi tiết và lời thoại gập lại |
| Lộ trình | Con đường zigzag từ trên xuống, 32 trạm kỹ năng nghe–nói từ A1 đến B2; mỗi cấp có tên, ý nghĩa và một phương tiện (xe đạp → xe máy → mô tô → ô tô → máy bay); trạm đầy dần theo điểm, đạt 70 là xong; bấm một trạm để chọn kiểu luyện |
| Sổ tay | Lỗi hay mắc (kèm câu đúng) và từ mới gom từ mọi buổi; nút "Ôn từ mới" (trò Đoán từ) và "Sửa lỗi hay mắc" (Phản xạ nhanh) |
| Lịch sử | Mọi buổi kèm điểm, biểu đồ 20 buổi gần nhất |
| Huy hiệu | Huy hiệu đã có và chưa có, sổ cộng/trừ XP |
| Cài đặt | Sửa hồ sơ và mục tiêu, đổi nhân vật và phòng, bật/tắt lưu ghi âm gỡ lỗi, tải dữ liệu về (JSON), xoá hồ sơ (gõ lại tên để xác nhận) |

Buổi đầu tiên của hồ sơ mới là buổi làm quen; từ buổi sau mới có chủ đề gợi ý.

**Mục tiêu.** Mỗi hồ sơ đặt được đích (A2, B1, B2 hoặc C1) và số tháng. Trang chủ tính từ lộ trình: còn bao nhiêu kỹ năng, mỗi tuần cần mấy buổi, và đang kịp hay chậm. Công thức nằm trong `server/src/tutor/learner/goal.py`.

## Cài như app

Mở `http://127.0.0.1:8787` bằng Chrome trên Mac, bấm biểu tượng cài đặt ở cuối thanh địa chỉ (hoặc menu ⋮ › "Cài đặt Emma"). App mở trong cửa sổ riêng, có biểu tượng trên Dock. Giao diện tự chuyển sang dạng điện thoại (thanh tab dưới đáy) khi cửa sổ hẹp. Muốn dùng trên điện thoại thật thì server phải mở ra mạng LAN và có HTTPS (để dùng micro); hiện app chỉ nghe trên máy này.

## Trí nhớ, chấm điểm, game

- **Trí nhớ.** Emma nhớ tên, nghề, sở thích, những điều bạn kể (tự ghi chú), nhận xét buổi trước và lỗi hay lặp lại. Đầu buổi Emma nhắc một điều cần luyện từ buổi trước.
- **Chấm điểm.** Sau mỗi buổi (từ 3 lượt nói và 1,5 phút trở lên) app gọi Claude **thêm một lần** để chấm theo tiêu chí nói CEFR; một nửa điểm đến từ số đo trên máy (tốc độ nói, độ rõ theo Whisper, phản xạ, số lần nhờ gợi ý hoặc nói tiếng Việt). Claude chấm **so với trình độ hiện tại** của hồ sơ: 3/5 là đúng mức mong đợi (60 điểm), 5/5 là vượt hẳn. Claude chỉ đọc chữ nên không chấm phát âm; "độ rõ" là ước lượng từ độ tự tin của Whisper. Chấm lỗi thì vẫn có điểm đo trên máy và nút "Chấm lại"; khi mở lại app, buổi chưa chấm sẽ được chấm bù. Trình độ CEFR chỉ đổi khi hai buổi liên tiếp cùng đề xuất, mỗi lần một bậc.
- **Thử thách.** Trước mỗi thử thách app hiện cách chơi và luật XP; bấm "Bắt đầu" mới vào học. Tám loại: Trò chuyện, Đóng vai, Nghe kể chuyện (3 câu hỏi, mỗi câu 10 điểm), Nói theo (máy chấm % từ nói đúng và rõ, điểm là trung bình các câu), Đoán từ (đúng ngay 10 điểm, mỗi gợi ý trừ dần 8/6/4/3/2, sau 5 gợi ý Emma nói đáp án và được 1 điểm), Phản xạ nhanh (đúng trong 3 giây 10 điểm, trong 6 giây 7, chậm hơn 4), Kể theo tranh (Emma tả một cảnh, bạn kể tiếp; mỗi đoạn từ 15 từ 10 điểm, từ 8 từ 7, từ 4 từ 4, lạc truyện chỉ được nửa), Hỏi lại cho rõ (Emma cố ý nói mập mờ; hỏi đúng chỗ 10 điểm, hỏi chưa đúng chỗ 4). Emma báo kết quả từng vòng, app tự tính điểm và hiện thẻ điểm ngay. Đạt thử thách khi có ít nhất 4 vòng và 60 điểm; chơi từ 3 vòng là buổi đã được tính và chấm. Trong trò có câu trả lời ngắn (Đoán từ, Phản xạ nhanh…), app báo trước cho bộ nhận dạng giọng nói từ đang chờ, để một tiếng "Went!" không bị coi là tạp âm.
- **Game** (nghiêm với mọi hồ sơ). Mỗi cấp có thanh XP riêng (cấp n cần 100 + 40·(n−1) XP, tối đa 500). Được cộng khi học đủ chuẩn (≥ 3 phút và ≥ 5 lượt, hoặc ≥ 3 vòng thử thách), theo thời gian **chính bạn nói** (cứ 10 giây +1 XP, tối đa 60), theo điểm, khi xong nhiệm vụ, buổi đầu trong ngày và chuỗi ngày. Thử thách có điểm được cộng thêm điểm÷4. Bị trừ khi bấm gợi ý (trừ trò Đoán từ, vì gợi ý đã trừ vào điểm vòng), nói tiếng Việt, lặp lỗi cũ, bỏ dở buổi, không đạt nhiệm vụ, và mỗi ngày không học: 10% thanh XP của cấp hiện tại (tính khi mở app, tối đa 3 ngày). XP không xuống dưới 0 và không bao giờ tụt cấp. Lên cấp có huy hiệu. Con số nằm trong `server/src/tutor/learner/game.py`.

## Dữ liệu

Mọi thứ nằm trong `data/tutor.db` (SQLite) trên máy này và chỉ gồm chữ. Sao lưu: chép file đó khi app đang tắt, hoặc "Tải dữ liệu về" trong Cài đặt. Xoá một người: Cài đặt › Xoá hồ sơ. Xoá sạch: xoá file đó. Ghi âm gỡ lỗi (`data/debug/utterances`) chỉ lưu khi hồ sơ bật, và tự xoá sau 7 ngày.

Trong buổi học:

| Thao tác | Cách làm |
|---|---|
| Bắt đầu / kết thúc | Nút "Bắt đầu" trên thẻ chủ đề hoặc "Nói tự do" ở trang chủ; nút tròn đỏ để kết thúc. Lần đầu Chrome hỏi quyền micro |
| Nói | Cứ nói tự nhiên; app tự nhận ra khi bạn nói xong |
| "Tôi nói xong" | Phím cách, khi app đang chờ bạn nói tiếp |
| Ngắt lời Emma | Nói chen vào. Nên đeo tai nghe và bật ô "Đeo tai nghe" để nhạy hơn |
| Số đo độ trễ | Phím `D` |
| Đổi nhân vật / phòng | Hai ô chọn ở góc trên phải của ô gọi (đổi nhân vật sẽ tải lại trang) |
| Camera | Ô "Camera". Camera tắt khi hết buổi học; ảnh chỉ nằm trong RAM |
| Lọc tạp âm | Ô "Lọc ồn" (RNNoise, mặc định bật), cộng thêm bộ lọc sẵn có của Chrome |

## Nhân vật

Cô giáo là nhân vật Live2D (tranh anime vẽ tay): mặc định **Mao**, chọn thêm **Haru** hoặc **Hiyori** ở góc trên ô gọi. Nhân vật có chuyển động đứng chờ, tóc và áo theo vật lý, chớp mắt, miệng mấp máy theo giọng nói (cả Anh lẫn Việt).

Cử chỉ đi theo lời nói:

| Khi | Emma làm gì |
|---|---|
| Đang nói | Mỗi cụm từ đổi dáng một chút (xoay người, đầu xoay trước thân), tay nhịp theo giọng, gật nhẹ và nhướn mày ở từ nhấn, thỉnh thoảng liếc đi rồi nhìn lại |
| Câu nói có ý nghĩa rõ | Cử chỉ toàn thân đúng lúc câu đó vang lên: vẫy tay khi chào, gật khi đồng ý, lắc đầu nhẹ khi "Not quite", giơ tay chỉ khi nêu mẹo, mở hai tay khi cho ví dụ, nghiêng người tới khi mời bạn nói, nhún vai, nghĩ ngợi |
| Cảm xúc | Vui, trìu mến, ngạc nhiên, tò mò (câu hỏi), suy nghĩ, buồn: thể hiện cả ở mắt, mày, miệng lẫn độ nghiêng đầu; đến và đi từ từ, giữ suốt lúc đang nói |
| Bạn đang nói | Đứng yên, nghiêng đầu, hơi ngả tới, vài giây gật một lần |
| Đang nghĩ câu trả lời | Mắt nhìn lên và sang bên, rồi nhìn lại bạn khi mở lời |

Cử chỉ và cảm xúc đến từ hai nguồn: thẻ `<mood/>`, `<gesture/>` Claude viết trước câu nói, và chính nội dung câu (`web/src/avatar/speech-cues.ts`) khi Claude không viết thẻ. Thẻ luôn thắng. Mao được điều khiển trực tiếp bằng tham số tay; Haru và Hiyori dùng phần đầu, mặt, thân giống vậy còn tay thì phát động tác có sẵn của model.

Thêm nhân vật Live2D khác (mua hoặc thuê vẽ, file `.model3.json` + thư mục đi kèm): chép vào `web/public/live2d/Ten/`, rồi thêm vào `AVATARS` trong `web/src/config.ts`:
`ten: { label: "Tên", url: "/live2d/Ten/Ten.model3.json", framing: { fill: 1.9, top: 0.03, gestures: {} } }`.
`fill` > 1 là phóng to để cắt ngang eo (khung gọi video); `gestures` gán tên cử chỉ tay (`wave`, `thumbup`, `index`, `open`, `shrug`…) vào số thứ tự động tác trong nhóm `TapBody`. Nhân vật cần tham số chuẩn `ParamAngleX/Y/Z`, `ParamBodyAngleX/Y/Z`, `ParamMouthOpenY`, `ParamMouthForm`.

## Camera tiết kiệm token

Emma luôn biết bạn có ngồi trước máy và có nhìn màn hình không (MediaPipe tính ngay trên máy, khoảng 20 token/lượt). Ảnh thật (448×336, ~190 token) chỉ gửi khi: chào đầu buổi, bạn nói "look at this"/"nhìn này", Emma tự xin nhìn, hoặc cảnh đổi rõ; tối đa 15 ảnh/buổi. Chỉnh bằng `TUTOR_CAMERA_MODE=off|eco|rich` và `TUTOR_MAX_FRAMES_PER_SESSION`.

## Tạp âm

Mic đi qua ba lớp: khử vọng + lọc ồn của Chrome → RNNoise (ô "Lọc ồn") → bộ phát hiện giọng nói chỉ nhận tiếng nói rõ. Ở nơi rất ồn, đeo tai nghe có mic là hiệu quả nhất.

## Số đo trên máy (M4 Pro 24 GB, 2026-11-30)

| Chặng | Kết quả |
|---|---|
| Claude, chữ đầu tiên với prompt giáo viên | `claude-sonnet-5` tắt thinking 0,68 s · `sonnet` (5.5) effort thấp 0,97 s · `haiku` (5.5) 0,54 s |
| Nhận dạng giọng nói (Whisper large-v3-turbo, một lượt encoder) | 0,63–0,87 s/câu 3–4 s, đúng cả Anh lẫn Việt |
| Kokoro (giọng Anh, có mốc thời gian từng từ) | 0,3–0,6 s/câu |
| VieNeu v3 Turbo fp32 (giọng Việt) | khung đầu ~84 ms, nhanh gấp 6–7 lần thời gian thực |
| Cả lượt: câu nói đến server → tiếng đầu của Emma | 2,4 s (cộng ~0,6 s chờ im lặng của VAD) |
| Chấm điểm sau buổi (một lần gọi Claude, chạy nền) | 9–23 s |

## Kiểm tra

```bash
make test          # test nhanh (server + web), không cần model
make test-models   # model thật + Claude bằng đăng nhập Keychain, không đọc .env
make lint
cd web && pnpm e2e # Chrome + micro giả, engine giả
```

## Giới hạn đã biết

- Whisper có xu hướng "sửa hộ" ngữ pháp: bạn nói "I go yesterday" đôi khi được ghi thành "I went yesterday", nên Emma không thấy lỗi để sửa.
- Điểm phát âm ở trò Nói theo là ước lượng (từ nghe được × độ tự tin của Whisper), không phải chấm âm vị.

## Chưa kiểm chứng

Cử chỉ của Emma mới được kiểm bằng ảnh chụp và số đo từng khung hình; cảm giác "giống người" cần bạn xem trực tiếp.

Khử tiếng vọng khi dùng **loa ngoài** cần người thật thử: nói chen khi Emma đang nói, và để Emma nói một lúc khi bạn im lặng (Emma không được tự ngắt lời mình). Nếu Emma hay tự ngắt, hãy đeo tai nghe.

## Giấy phép thành phần

Kokoro-82M và VieNeu-TTS v3 Turbo: Apache-2.0. Smart Turn: BSD-2. Whisper: MIT. HeadAudio, web-noise-suppressor: MIT. MediaPipe: Apache-2.0. Live2D: nhân vật mẫu Mao/Haru/Hiyori và ảnh lớp học theo Live2D Free Material License, khung Cubism Web theo Live2D Open Software License, lõi Cubism là "Redistributable Code" theo Live2D Proprietary Software License; miễn phí cho cá nhân và doanh nghiệp nhỏ (doanh thu dưới 10 triệu yên/năm), khi đăng nội dung lên mạng cần ghi "This content uses sample data owned and copyrighted by Live2D Inc.". Ảnh `web/public/emma.jpg` là ảnh chụp nhân vật mẫu Mao: This content uses sample data owned and copyrighted by Live2D Inc. untitled-pixi-live2d-engine, PixiJS: MIT. Ảnh nền dựng từ ảnh 360° CC0 của Poly Haven (`scripts/make_background.py`). Dùng cá nhân, không phân phối lại.
