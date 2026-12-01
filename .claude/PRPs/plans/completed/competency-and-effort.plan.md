# Plan: Năng lực và Nỗ lực — xây lại chấm điểm, kỹ năng, nhiệm vụ và XP

## Summary

Tách hệ thống điểm thành hai sổ không trộn vào nhau. **Năng lực** là điều học viên làm được: sáu kỹ năng giao tiếp trên một thang tuyệt đối 0–600 gắn với CEFR, cộng một mức tổng quan; nó lên xuống theo bằng chứng đo được và tụt dần khi lâu không luyện. **Nỗ lực** là việc học viên đã làm: XP chỉ đến từ nhiệm vụ có tiêu chí đạt rõ ràng, nhiệm vụ khó dần theo năng lực, mỗi cấp nỗ lực cần nhiều XP hơn cấp trước, và XP mất thật khi trượt hoặc bỏ. Sổ nỗ lực được thiết kế để sau này gắn với học phí hoàn lại; plan này chỉ làm phần điểm và một con số mô phỏng, không làm thanh toán.

## User Story

Là người học tiếng Anh giao tiếp có mục tiêu trong vài tháng,
tôi muốn thấy riêng năng lực thật của từng kỹ năng và riêng công sức tôi bỏ ra,
để biết mình yếu ở đâu, phải luyện gì hôm nay, và không thể lên điểm chỉ nhờ ngồi đủ giờ.

## Problem → Solution

Hiện tại một con số "điểm buổi học" và một thanh XP trộn cả năng lực lẫn công sức, và cả hai đều dễ:

| Chỗ dễ dãi | Ở đâu trong code |
|---|---|
| Grader chấm 1–5 **so với trình độ hiện tại**, 3 = đúng mức = 60 điểm; người học trung bình luôn 60–80 | `server/src/tutor/learner/scoring.py:68-71`, `evaluator.py:54-56` |
| Nửa điểm đến từ đường cong rộng rãi (80 từ/phút đã 60 điểm) | `scoring.py:33-37` |
| Không có số đo nghe thì điểm Nghe lấy bằng điểm Nói | `scoring.py:122-124` |
| Một trạm lộ trình "xong" sau hai lần được 4/5 | `roadmap.py:15-18` |
| Trình độ CEFR đổi sau hai buổi cùng đề xuất | `level.py:11-13` |
| XP có ngay khi có mặt: 20 cho buổi đủ dài, tới 60 cho thời gian nói, điểm÷5 | `game.py:26-35`, `game.py:126-142` |
| Mất XP có trần nhỏ, không bao giờ tụt cấp, mỗi cấp tối đa 500 XP | `game.py:16-19`, `game.py:38-48`, `game.py:106-110` |
| Năng lực không bao giờ giảm khi nghỉ | (không có) |

→ Sau plan: năng lực là ước lượng tuyệt đối có trọng số theo độ tin cậy của bằng chứng, có suy giảm, lên bậc CEFR phải qua bài kiểm tra; XP chỉ có khi đạt nhiệm vụ, có mất, đường cong cấp tăng theo luỹ thừa.

## Metadata

- **Complexity**: XL (5 giai đoạn, mỗi giai đoạn chạy được độc lập)
- **Source PRD**: N/A
- **PRD Phase**: N/A
- **Estimated Files**: khoảng 60 (25 mới, 35 sửa)

---

## Quyết định cần bạn xác nhận

Tôi đã chọn mặc định cho từng mục để plan không bị treo; đổi mục nào thì báo trước khi chạy `/prp-implement`.

| # | Quyết định | Mặc định tôi chọn | Vì sao |
|---|---|---|---|
| D1 | Số kỹ năng | **Sáu**: năm kỹ năng bạn nêu + **Tương tác** | Giao tiếp còn là trả lời đúng câu hỏi, hỏi lại, giữ nhịp; CEFR chấm riêng mục này và app đã có số đo |
| D2 | Thang năng lực | 0–600, mỗi bậc CEFR 100 điểm (A1 0–99 … C2 500–600) | Một con số dễ so, vẫn đọc ra bậc |
| D3 | Lên bậc CEFR | Phải qua **bài kiểm tra lên bậc** trong điều kiện thi; chưa qua thì điểm dừng ở x99 | Đây là "thực tích rõ ràng" để sau này gắn tiền |
| D4 | Cấp nỗ lực có tụt không | Có, nhưng không tụt dưới mốc đã giữ (mỗi 5 cấp một mốc) | Điểm mất phải là mất thật; mốc để không nản |
| D5 | Phạt ngày nghỉ | Chỉ tính ở **ngày đã cam kết** (học viên chọn 3–7 ngày/tuần) | Công bằng hơn phạt mọi ngày như hiện nay |
| D6 | Hoàn học phí | Chỉ làm sổ điểm sẵn sàng và **con số mô phỏng**; không làm thanh toán | Tiền thật cần máy chủ tin cậy, chống gian lận, tư vấn pháp lý (xem "Hoàn học phí") |
| D7 | Căn cứ hoàn tiền | 70% theo XP đã xác minh, 30% theo bài kiểm tra đã qua | Cày nhiệm vụ dễ không lấy được hết; người chăm mà tiến chậm vẫn lấy được phần lớn |
| D8 | Dữ liệu cũ | Giữ; năng lực khởi tạo từ lịch sử với trọng số thấp, XP cũ quy đổi sang đường cong mới | Không ai bị về 0 |

---

## Thiết kế

### 1. Hai sổ

| | Năng lực | Nỗ lực |
|---|---|---|
| Trả lời câu hỏi | Tôi làm được gì? | Tôi đã làm bao nhiêu? |
| Đơn vị | Điểm năng lực 0–600 mỗi kỹ năng, và tổng quan | XP, cấp nỗ lực |
| Lên khi | Có bằng chứng tốt hơn mức hiện tại | Đạt nhiệm vụ |
| Xuống khi | Bằng chứng kém hơn; lâu không luyện | Trượt, bỏ dở, lỡ cam kết |
| Mua bằng thời gian được không | Không | Có, nhưng phải đạt tiêu chí |
| Ảnh hưởng qua lại | Quyết định độ khó nhiệm vụ | Không bao giờ cộng vào năng lực |

### 2. Sáu kỹ năng

| Kỹ năng | Nghĩa là | Kỹ năng con | Đo bằng | Chỉ tính đủ khi |
|---|---|---|---|---|
| **Nghe** | Hiểu Emma nói ở tốc độ tự nhiên mà không đọc chữ | Ý chính; chi tiết; số, tên, giờ; chịu được tốc độ thường; không cần nhắc lại | Câu hỏi sau truyện nghe, câu trả lời có khớp câu hỏi (grader), số lần xin nhắc lại / xin tiếng Việt / xin nói chậm | **Khung chat đang đóng**. Mở chat thì bằng chứng chỉ còn 30% trọng số |
| **Lưu loát** | Nói thành mạch, ít ngắt, không phải dừng lâu tìm từ | Tốc độ phát âm; độ dài mạch nói giữa hai chỗ ngắt; tỉ lệ im lặng; ngắt giữa câu; lặp và nói lại; thời gian bắt đầu trả lời | Mốc thời gian từng từ của Whisper (đã có sẵn trong `SttResult.words`) | Lượt nói từ 8 từ trở lên |
| **Ngữ pháp** | Nói đúng cấu trúc ở mức của mình | Thì; hoà hợp chủ–vị; mạo từ; trật tự từ; câu hỏi; lỗi cũ có lặp lại không | Ước lượng của grader, số lỗi trên 100 từ, tỉ lệ đúng ở vòng sửa lỗi | Có ít nhất 60 từ của học viên trong buổi |
| **Phát âm** | Người nghe hiểu ngay, không phải đoán | Âm đơn (th, sh/s, r/l, v, z…); **âm cuối** (-s, -ed, t/d/k); nguyên âm dài–ngắn; *trọng âm từ; ngữ điệu lên xuống; nối âm* | Bộ chấm âm vị trên câu đã biết (đã có). Ba mục in nghiêng **chưa đo được**, xem Giai đoạn 2 | Chỉ từ các lượt luyện đọc; lời nói tự do không tính |
| **Từ vựng** | Dùng được nhiều từ và đúng từ | Độ đa dạng; tỉ lệ từ ngoài nhóm thông dụng nhất; dùng lại từ đã học; đoán từ với ít gợi ý | Chỉ số đa dạng từ, bảng tần suất từ, sổ tay từ mới, vòng Đoán từ, ước lượng của grader | Có ít nhất 60 từ của học viên trong buổi |
| **Tương tác** | Giữ được cuộc trò chuyện | Trả lời đúng điều được hỏi; hỏi lại; xin làm rõ; mở rộng câu trả lời; nối ý | Ước lượng của grader, số câu hỏi học viên đặt ra, tỉ lệ thời gian nói, trò Hỏi lại cho rõ, đóng vai | Buổi có từ 5 lượt nói |

Các trạm "làm được gì" trên lộ trình (32 trạm hiện có) giữ nguyên vai trò **nội dung**: mỗi trạm gắn một kỹ năng chính và cấp bằng chứng cho kỹ năng đó.

### 3. Thang năng lực

- Trong code: `ability` là số thực 0.0–6.0; phần nguyên là bậc (0 = A1, 1 = A2, 2 = B1, 3 = B2, 4 = C1, 5 = C2), phần lẻ là đã đi được bao xa trong bậc.
- Hiển thị: `điểm = round(ability × 100)`, ví dụ "Nghe 235 · B1".
- Chưa đủ bằng chứng (độ tin cậy dưới 0,5, tức khoảng ba lần đo tốt) thì ghi "đang đo", không ghi số.

### 4. Bằng chứng và cách cập nhật

Mỗi lần đo là một dòng bằng chứng: `(kỹ năng, giá trị 0–6, trọng số 0–1, nguồn, điều kiện, buổi học)`. Sổ bằng chứng chỉ thêm, không sửa.

Trọng số = độ tin cậy của nguồn × hệ số điều kiện × hệ số cỡ mẫu.

| Nguồn | Độ tin cậy |
|---|---|
| Bài kiểm tra lên bậc | 1,0 |
| Vòng thử thách có điểm (máy tự chấm) | 0,8 |
| Ước lượng của grader trong buổi có nhiệm vụ | 0,6 |
| Số đo trên máy (lưu loát, từ vựng, phát âm) | 0,5 |
| Ước lượng của grader trong buổi nói tự do | 0,4 |
| Dữ liệu cũ quy đổi (D8) | 0,3 |

| Điều kiện | Hệ số |
|---|---|
| Nghe khi chat đang mở | × 0,3 |
| Mỗi lần bấm Gợi ý hoặc nói tiếng Việt | × 0,85 mỗi lần, không thấp hơn 0,4 |
| Mẫu nhỏ (ít hơn 120 từ của học viên, cho các kỹ năng nói) | × số từ ÷ 120 |

Cập nhật: `ability mới = ability + 0,3 × trọng số × (giá trị − ability)`. Lên và xuống dùng cùng hệ số. Khi đang thấp hơn đỉnh cũ (sau một thời gian nghỉ) hệ số là 0,45 để lấy lại nhanh hơn lần đầu.

**Chống dễ dãi ở grader**: grader không còn chấm "so với trình độ"; nó trả về cho mỗi kỹ năng một bậc CEFR tuyệt đối kèm vị trí trong bậc (thấp / giữa / cao), độ tin cậy, và một câu trích làm bằng chứng. Prompt yêu cầu: phân vân thì chọn bậc thấp hơn; không có bằng chứng thì trả về "không đánh giá được". Điểm buổi học (0–100, để phản hồi) được suy ra từ cùng ước lượng đó: đúng giữa bậc hiện tại = 60, cao hơn một bậc = 100, thấp hơn một bậc = 20.

### 5. Suy giảm

- 7 ngày đầu không luyện một kỹ năng: giữ nguyên.
- Sau đó giảm theo chu kỳ bán rã về một mức sàn: `sàn = ability lúc đo cuối − 1,0` (mất tối đa một bậc), `chu kỳ = 21 + 3 × min(số lần đo, 30)` ngày, tức 21 đến 111 ngày. Luyện càng nhiều thì quên càng chậm.
- Ví dụ: Nghe 250 (giữa B1), đã đo 10 lần → chu kỳ 51 ngày. Nghỉ 37 ngày còn khoảng 217; nghỉ 3 tháng còn khoảng 182 (rơi về A2).
- Suy giảm tính lúc đọc (hàm thuần của trạng thái và ngày hôm nay), chỉ ghi xuống khi có bằng chứng mới.
- Kỹ năng đang giảm sinh ra **nhiệm vụ ôn giữ** ngắn; đạt là dừng giảm.

### 6. Tổng quan

- Trung bình có trọng số: Nghe 0,20 · Lưu loát 0,20 · Tương tác 0,15 · Ngữ pháp 0,15 · Từ vựng 0,15 · Phát âm 0,15.
- Bị chặn ở `kỹ năng thấp nhất + 100 điểm`: một kỹ năng quá yếu kìm cả mức chung.
- Trình độ CEFR của hồ sơ = bậc của điểm tổng quan (thay cho quy tắc "hai buổi cùng đề xuất" ở `level.py`).

### 7. Kiểm tra lên bậc và xếp lớp

- Điểm một kỹ năng không vượt qua ranh giới bậc (ví dụ 199 → 200) cho đến khi qua **bài kiểm tra lên bậc** của kỹ năng đó. Mức tổng quan cũng vậy.
- Điều kiện thi: chat bị khoá ở trạng thái đóng, nút Gợi ý tắt, Emma không giải thích tiếng Việt, đề cố định theo bậc (không do học viên chọn chủ đề), 8–12 phút.
- Qua: mở bậc, +400 XP. Trượt: −100 XP và chờ 3 ngày mới thi lại.
- Hồ sơ mới làm **bài xếp lớp** (cùng dạng, 8 phút) ngay sau buổi làm quen để có bậc khởi đầu đã xác nhận.

### 8. Nỗ lực: nhiệm vụ, XP, cấp

**XP chỉ đến từ nhiệm vụ đạt.** Nói tự do không có nhiệm vụ chỉ được 1 XP cho mỗi 20 giây học viên nói, tối đa 30 XP mỗi ngày.

| Nhiệm vụ | Thời lượng | XP khi đạt | Ghi chú |
|---|---|---|---|
| Luyện ngắn (một kỹ năng) | 5–8 phút | 40 | Nhắm vào kỹ năng yếu nhất |
| Nhiệm vụ chuẩn (một trạm lộ trình) | 10–15 phút | 70 | |
| Nhiệm vụ dài (đóng vai, kể chuyện) | 15–20 phút | 100 | |
| Ôn giữ (kỹ năng đang giảm) | 5 phút | 40 | |
| Xong cả bộ ba nhiệm vụ trong ngày | | +30 | |
| Nhiệm vụ tuần | cả tuần | 200 | Đủ số ngày cam kết + số phút nói + số nhiệm vụ |
| Bài xếp lớp | 8 phút | 100 | Một lần |
| Bài kiểm tra lên bậc | 8–12 phút | 400 | |

- Chất lượng: đạt = × 1,0; vượt ngưỡng đạt từ 20 điểm = × 1,25.
- Cày cùng một loại: lần thứ ba trong ngày của cùng loại nhiệm vụ chỉ còn 50% XP.

**Mất XP**

| Việc | Mất |
|---|---|
| Nhiệm vụ không đạt | 30% XP của nhiệm vụ đó |
| Bỏ dở nhiệm vụ | 50% XP của nhiệm vụ đó |
| Ngày đã cam kết mà không làm nhiệm vụ nào | 40 |
| Không xong nhiệm vụ tuần | 100 |
| Trượt bài kiểm tra | 100 |

**Độ khó tăng theo năng lực.** Tiêu chí đạt lấy theo bậc hiện tại của kỹ năng mà nhiệm vụ nhắm tới; XP danh nghĩa không tăng theo bậc, nên càng giỏi càng khó kiếm.

| Loại | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| Nói theo: số câu / độ dài câu / ngưỡng % âm rõ | 6 / ≤5 từ / 60 | 6 / ≤8 / 65 | 8 / ≤12 / 70 | 8 / ≤16 / 75 |
| Nghe kể chuyện: độ dài / tốc độ / số câu hỏi / cần đúng | 40 từ / chậm / 3 / 2 | 70 / chậm / 4 / 3 | 110 / thường / 5 / 4 | 160 / thường / 5 / 4 |
| Phản xạ nhanh: số câu / giây để đủ điểm / ngưỡng | 6 / 4 / 60 | 8 / 3 / 65 | 10 / 3 / 70 | 10 / 2,5 / 75 |
| Đoán từ: số từ / gợi ý tối đa / ngưỡng | 6 / 5 / 60 | 6 / 4 / 65 | 8 / 3 / 70 | 8 / 3 / 75 |
| Kể theo tranh: số đoạn / từ tối thiểu mỗi đoạn / ngưỡng | 4 / 8 / 60 | 4 / 12 / 65 | 5 / 18 / 70 | 5 / 25 / 75 |
| Hỏi lại cho rõ: số lượt / ngưỡng | 4 / 60 | 5 / 65 | 6 / 70 | 6 / 75 |
| Trò chuyện, đóng vai: lượt nói / tỉ lệ nói của học viên / lượt tiếng Việt tối đa | 6 / 35% / 2 | 8 / 40% / 1 | 10 / 45% / 0 | 12 / 50% / 0 |

Từ A2 trở lên, nhiệm vụ nghe chỉ được đủ XP khi chat đóng suốt bài; mở chat thì còn 50%.

**Cấp nỗ lực**: cấp n cần `150 × 1,12^(n−1)` XP, làm tròn đến chục, không có trần. Cấp 1: 150 · cấp 5: 240 · cấp 10: 420 · cấp 20: 1 290 · cấp 30: 4 010. Mỗi 5 cấp là một mốc giữ: XP mất có thể làm tụt cấp nhưng không dưới mốc gần nhất (D4).

### 9. Học viên cày điểm thế nào

- **Mỗi ngày** app đưa ba nhiệm vụ: một luyện ngắn cho kỹ năng yếu nhất (hoặc ôn giữ nếu có kỹ năng đang giảm), một trạm lộ trình, một ôn lỗi hoặc từ cũ. Làm đủ: 40 + 70 + 40 + 30 = 180 XP, khoảng 25 phút.
- **Mỗi tuần** một nhiệm vụ tuần theo số ngày đã cam kết: +200.
- **Khi điểm một kỹ năng chạm x99**: mở bài kiểm tra lên bậc, +400.
- Với nhịp 5 ngày/tuần: khoảng 1 100 XP/tuần. Cấp 1–5 mất chưa tới một tuần, cấp 10 mất khoảng 2 ngày mỗi cấp, cấp 20 hơn một tuần mỗi cấp. Con số cuối cùng chốt bằng mô phỏng ở Task 3.8.

### 10. Hoàn học phí (tương lai): chuẩn bị gì trong plan này

Plan này làm:
- Bảng **cam kết**: đích, số tháng, số ngày/tuần, ngày bắt đầu và kết thúc.
- **XP đã xác minh**: XP ròng từ nhiệm vụ đạt trong kỳ cam kết, đã trừ các khoản mất.
- **Tỉ lệ hoàn mô phỏng** = 90% × (0,7 × XP đã xác minh ÷ XP kế hoạch + 0,3 × số bài kiểm tra đã qua ÷ số bài cần qua), mỗi vế không quá 1. XP kế hoạch = số tuần × XP một tuần đều đặn ở nhịp đã cam kết. Hiển thị kèm chữ "mô phỏng".
- Sổ XP chỉ thêm, mỗi dòng có nhiệm vụ, tiêu chí, kết quả đo để kiểm tra lại được.

Chưa làm, và **phải có trước khi nhận tiền thật**:
- Điểm phải do máy chủ tin cậy tính và giữ. Bản hiện tại chạy trên máy học viên với file SQLite, ai cũng sửa được.
- Chống gian lận: người khác nói hộ, phát loa máy đọc, nhìn bản ghi. App có sẵn phát hiện khuôn mặt, nhưng nhận diện giọng nói và phát hiện tiếng phát lại thì chưa có.
- Độ tin cậy của phép đo: bộ chấm âm có báo nhầm, Whisper sửa hộ ngữ pháp, grader dao động giữa các lần chấm. Cần quy trình khiếu nại và chấm lại.
- Tư vấn pháp lý về nhận cọc, hoàn tiền và điều khoản mất tiền ở nơi bạn kinh doanh. Tôi không đánh giá được phần này.

---

## UX Design

### Before

```
Trang chủ:  [Cấp 4 ▓▓▓░ 120/220 XP]  [Tam giác: Nói 72 · Nghe 72 · Từ vựng 60]
            3 chủ đề gợi ý (bấm cái nào cũng được, hoặc Nói tự do)
Báo cáo:    Điểm 74  (Nói 76, Nghe 71)   +86 XP (buổi đủ dài, phút nói, điểm…)
```

### After

```
Trang chủ:
  NĂNG LỰC  Tổng quan 168 · A2      (lục giác 6 kỹ năng)
    Nghe 205 · B1 ↓ đang giảm (9 ngày chưa luyện)   Lưu loát 150 · A2
    Ngữ pháp 142 · A2    Phát âm 131 · A2    Từ vựng 176 · A2    Tương tác 199 · A2 ▸ Thi lên B1
  NỖ LỰC    Cấp 7 ▓▓▓▓░ 210/300 XP · Tuần này 640/1 100 · Hoàn mô phỏng 41%
  HÔM NAY   ① Ôn giữ Nghe (5') +40   ② Trạm "Kể việc hôm qua" (12') +70   ③ Sửa lỗi hay mắc (6') +40
Trước nhiệm vụ: tiêu chí đạt theo bậc của bạn, XP được và XP mất nếu trượt hoặc bỏ.
Báo cáo:  Nhiệm vụ ĐẠT 78/65 → +70 XP
          Năng lực sau buổi: Lưu loát 150 → 156 (bằng chứng: 96 từ/phút, mạch nói 5,2 từ)
                             Nghe: không đổi (bạn mở chat, bằng chứng chỉ tính 30%)
```

### Interaction Changes

| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Trang chủ | Tam giác 3 góc, 3 chủ đề | Lục giác 6 kỹ năng với điểm và bậc; ba nhiệm vụ trong ngày có XP | Kỹ năng "đang đo" không có số |
| Trước nhiệm vụ | Cách chơi + luật XP chung | Thêm tiêu chí đạt theo bậc, XP được/mất của chính nhiệm vụ này | Dùng lại `challenge-sheet.ts` |
| Trong buổi | Chat bật tắt tuỳ ý | Như cũ; bài kiểm tra thì khoá chat và tắt Gợi ý | App báo cho server mỗi lần mở/đóng chat |
| Báo cáo | Điểm + sổ XP | Kết quả nhiệm vụ so với ngưỡng; thay đổi từng kỹ năng kèm bằng chứng | |
| Mở app sau thời gian nghỉ | Trừ XP ngày nghỉ | Thông báo kỹ năng nào đã giảm bao nhiêu, kèm nhiệm vụ ôn giữ; chỉ trừ XP ở ngày đã cam kết | |
| Lộ trình | Trạm đầy theo điểm | Như cũ; cổng giữa hai bậc là bài kiểm tra | |
| Cài đặt | Đích + số tháng | Thêm số ngày cam kết mỗi tuần | |

---

## Mandatory Reading

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 | `server/src/tutor/learner/game.py` | 1-212 | Luật XP hiện tại, kiểu viết hàm thuần + dataclass bất biến; sẽ thay bằng `effort.py` |
| P0 | `server/src/tutor/learner/scoring.py` | 1-132 | Điểm buổi học, hàm `curve`; sẽ đổi nguồn điểm |
| P0 | `server/src/tutor/learner/grading.py` | 35-66, 103-214 | `GradeOutcome`, các hook `after`, chỗ gọi grader và lưu |
| P0 | `server/src/tutor/learner/evaluator.py` | 47-82 | Prompt grader đang chấm tương đối |
| P0 | `server/src/tutor/learner/report.py` | 29-109 | `AiReport` (pydantic, cắt gọt đầu vào), `json_schema()` |
| P0 | `server/src/tutor/learner/service.py` | 117-134, 271-300, 410-575 | Nối các service, `home()`, `ServiceRecorder` |
| P1 | `server/src/tutor/learner/roadmap.py` | 1-122 | Mastery của trạm; giữ lại làm nội dung |
| P1 | `server/src/tutor/learner/level.py` | 1-41 | Quy tắc đổi CEFR sẽ bị thay |
| P1 | `server/src/tutor/learner/challenges.py` | toàn bộ | Điểm từng vòng; sẽ nhận tiêu chí theo bậc |
| P1 | `server/src/tutor/learner/game_service.py` | 104-163 | `after_grade`, `_facts`; mẫu cho `effort_service` |
| P1 | `server/src/tutor/learner/sqlite_game.py` | 47-106 | Mẫu repository một giao dịch |
| P1 | `server/src/tutor/store/migrations.py` | 141-220 | Cách thêm migration theo `PRAGMA user_version` |
| P1 | `server/src/tutor/learner/metrics.py` | 25-116 | `LessonMetrics`, `compute_metrics` |
| P1 | `server/src/tutor/audio/stt.py` | 40-58 | `Word(w, start, end, p)`: nguồn cho số đo lưu loát |
| P1 | `server/src/tutor/session/orchestrator.py` | `_record_learner`, `_measure`, `_begin_lesson` | Chỗ có mốc thời gian từng từ và kết quả chấm âm |
| P2 | `server/src/tutor/learner/missions.py`, `roadmap_service.py` | toàn bộ | Nhiệm vụ gợi ý hiện tại |
| P2 | `server/src/tutor/learner/rules.py` | toàn bộ | Luật hiện cho học viên trước nhiệm vụ |
| P2 | `server/src/tutor/learner/goal.py` | 19-94 | Mục tiêu và nhịp học; mở rộng thành cam kết |
| P2 | `server/src/tutor/api/schemas.py` | 259-345 | Mẫu `XxxOut.of(...)` |
| P2 | `web/src/ui/radar.ts` | 1-80 | Tam giác SVG; tổng quát hoá thành N góc |
| P2 | `web/src/pages/home.ts`, `report.ts` | 192-230, 133-165 | Mẫu view-model thuần + hàm render |
| P2 | `web/src/ui/challenge-sheet.ts` | toàn bộ | Bảng trước nhiệm vụ |
| P2 | `scripts/spikes/xp_sim.py` | toàn bộ | Mô phỏng kinh tế XP |

## External Documentation

| Topic | Source | Key Takeaway |
|---|---|---|
| Các mặt chất lượng của lời nói theo CEFR | [Bảng 3 CEFR](https://www.coe.int/en/web/common-european-framework-reference-languages/table-3-cefr-3.3-common-reference-levels-qualitative-aspects-of-spoken-language-use), [Companion Volume](https://rm.coe.int/cefr-companion-volume-with-new-descriptors-2018/1680787989) | Range, accuracy, fluency, interaction, coherence, phonology là các thang riêng: cơ sở cho sáu kỹ năng |
| Thang phát âm mới của CEFR | [Phonological competence](https://coe.int/web/common-european-framework-reference-languages/phonological-competence), [Piccardo](https://rm.coe.int/the-new-scale-for-phonological-control-piccardo-/1680788b29) | Ba thang con: tổng thể, phát âm âm, ngữ điệu; tiêu chí là **dễ hiểu**, không phải giống người bản ngữ |
| Số đo lưu loát | [Suzuki 2021](https://eprints.lancs.ac.uk/id/eprint/154312/1/2021suzukiphd.pdf), [Research agenda](https://www.cambridge.org/core/journals/language-teaching/article/oral-fluency-in-a-second-language-a-research-agenda-for-the-next-ten-years/9C05358121F94757BE14049B2F4887FC/share/5db835c18522e3a8198bdc85d4e4de26c9352d34) | Ba nhóm: tốc độ, ngắt quãng, sửa lời. Tốc độ nói (r≈0,76) và độ dài mạch nói (r≈0,72) gắn với trình độ mạnh nhất; kết quả phụ thuộc ngưỡng ngắt (0,25–0,40 s) |
| Hợp đồng cam kết có đặt cọc | [Nghiên cứu StickK](https://pmc.ncbi.nlm.nih.gov/articles/PMC5316505), [Scientific American](https://www.scientificamerican.com/article/can-cash-incentives-keep-people-healthy/) | Đặt cọc đi kèm kết quả tốt hơn, nhưng chưa rõ nhân quả; khâu xác minh là điểm yếu. Không tìm thấy bằng chứng riêng cho app học ngoại ngữ |

GOTCHA từ nghiên cứu:
- Whisper thường bỏ tiếng "ờ, um" khỏi bản chép, nên không đếm được ngập ngừng có tiếng; chỉ dùng khoảng lặng giữa các từ.
- VAD cắt câu ở chỗ im 0,9 giây (`VAD_TIMING.redemptionMs` trong `web/src/config.ts`), nên chỗ ngắt dài nằm **giữa hai utterance** của cùng một lượt; phải tính cả khoảng đó.

---

## Patterns to Mirror

### NAMING_CONVENTION và dữ liệu bất biến
// SOURCE: server/src/tutor/learner/game.py:51-73
```python
@dataclass(frozen=True, slots=True)
class XpChange:
    reason: str  # a stable key; the UI shows a Vietnamese text for it
    delta: int
    detail: str = ""  # e.g. "3 lần" for the UI


@dataclass(frozen=True, slots=True)
class GameState:
    level: int = 1
    xp: int = 0
```
Hằng số viết HOA ở đầu module kèm một dòng giải thích bằng tiếng Anh; chuỗi cho người dùng bằng tiếng Việt; docstring module nói luật bằng lời thường.

### PURE_RULES (hàm thuần trả về trạng thái mới)
// SOURCE: server/src/tutor/learner/game.py:106-115
```python
def apply_xp(level: int, xp: int, delta: int) -> tuple[int, int, int]:
    """Returns (level, xp, applied). Gains carry over into new levels; losses stop at 0."""
    if delta < 0:
        new_xp = max(0, xp + delta)
        return level, new_xp, new_xp - xp
    xp += delta
    while xp >= xp_needed(level):
        xp -= xp_needed(level)
        level += 1
    return level, xp, delta
```

### CURVE (đổi số đo thành điểm)
// SOURCE: server/src/tutor/learner/scoring.py:57-65
```python
def curve(value: float, points: tuple[tuple[float, float], ...]) -> float:
    """Straight lines between the points; flat beyond the first and last one."""
    ordered = sorted(points)
    if value <= ordered[0][0]:
        return ordered[0][1]
    for (x0, y0), (x1, y1) in pairwise(ordered):
        if value <= x1:
            return y0 + (y1 - y0) * (value - x0) / (x1 - x0)
    return ordered[-1][1]
```

### ERROR_HANDLING (grader hỏng không làm hỏng buổi học)
// SOURCE: server/src/tutor/learner/grading.py:138-142
```python
        try:
            ai: AiReport | None = await self._evaluator.evaluate(data)
        except EvaluationError as exc:
            log.warning("eval.failed", lesson=lesson.id, detail=str(exc)[:160])
            ai = None
```

### UNTRUSTED_MODEL_OUTPUT (cắt gọt thay vì từ chối)
// SOURCE: server/src/tutor/learner/report.py:14-31
```python
def _clip(limit: int) -> BeforeValidator:
    def run(value: Any) -> Any:
        return " ".join(value.split())[:limit] if isinstance(value, str) else value

    return BeforeValidator(run)

class _Report(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")
```

### LOGGING_PATTERN
// SOURCE: server/src/tutor/learner/game_service.py:133-139
```python
            log.info(
                "game.lesson_rewarded",
                lesson=lesson.id,
                xp=sum(a.applied for a in applied),
                level=state.level,
                badges=len(badges),
            )
```
Tên sự kiện dạng `miền.việc_đã_xảy_ra`, dữ liệu là tham số có tên, không ghi nội dung lời nói.

### REPOSITORY_PATTERN (một giao dịch, SQL thuần, chạy trên luồng của DB)
// SOURCE: server/src/tutor/learner/sqlite_game.py:55-66, 106
```python
    async def commit(self, profile_id: str, state: GameState, applied: tuple[AppliedXp, ...],
                     badges: tuple[str, ...], lesson_id: str | None, at: str) -> None:
        def run(c: sqlite3.Connection) -> None:
            c.execute(
                "INSERT INTO game_state (profile_id, level, xp, ...) VALUES (?, ?, ?, ...)"
                " ON CONFLICT (profile_id) DO UPDATE SET level = excluded.level, ...",
                (...),
            )
        await self._db.call(run)
```

### MIGRATION_PATTERN
// SOURCE: server/src/tutor/store/migrations.py:205-220
```python
# P7: the learner's goal ("B1 in four months"), so the app can show the pace it takes
_V7_GOAL: tuple[str, ...] = (
    "ALTER TABLE profiles ADD COLUMN goal_cefr TEXT",
    ...
)

MIGRATIONS: tuple[tuple[str, ...], ...] = (_V1_PROFILES_AND_LESSONS, ..., _V7_GOAL)
```

### SERVICE_PATTERN (hook sau khi chấm, theo thứ tự)
// SOURCE: server/src/tutor/learner/service.py:126-134
```python
            self.roadmap = RoadmapService(...)
            self.grader.after.append(self.roadmap.after_grade)
        if game_repo is not None:  # after the roadmap: badges look at its new progress
            self.game = GameService(game_repo, profiles, roadmap_repo, lambda: self.clock())
            self.grader.after.append(self.game.after_grade)
```
Thứ tự mới: năng lực → lộ trình → nỗ lực (nỗ lực cần bậc năng lực để xét tiêu chí).

### API_PATTERN
// SOURCE: server/src/tutor/api/schemas.py:259-274, router.py:76-78
```python
class GameOut(_Api):
    summary: GameSummaryOut
    @classmethod
    def of(cls, v: GameView) -> GameOut: ...

@router.get("/profiles/{profile_id}/home")
async def home(profile_id: Id, service: Service) -> dict[str, Any]:
    return ok(HomeOut.of(await service.home(profile_id)))
```

### WEB_VIEW_MODEL (view-model thuần + render bằng `el()`, chỉ `textContent`)
// SOURCE: web/src/ui/pron-card.ts (pronCardView, showPronCard), web/src/ui/radar.ts:14-26
```ts
export const CORNERS: readonly Corner[] = [
  { key: "speaking", label: "Nói", tone: "coral", angle: 0 },
  { key: "listening", label: "Nghe", tone: "sky", angle: 120 },
  { key: "vocabulary", label: "Từ vựng", tone: "violet", angle: 240 },
];
```

### TEST_STRUCTURE
// SOURCE: server/tests/unit/learner/test_game.py:1-30
```python
"""XP, levels, streaks, penalties and badges (pure)."""

def facts(**changes) -> LessonFacts:
    base = {"duration_s": 600.0, "learner_turns": 20, ...}
```
Tên test là một câu nói rõ hành vi (`test_a_question_instead_of_a_repeat_is_not_scored_as_a_failed_repeat`). Test tích hợp dùng `FakeLlm`, `FakeStt`, `FakeEvaluator` và DB trong bộ nhớ; không bao giờ ghi vào `data/`.

---

## Files to Change

### Giai đoạn 1 — Năng lực

| File | Action | Justification |
|---|---|---|
| `server/src/tutor/learner/competency.py` | CREATE | Thuần: kỹ năng, thang, cập nhật theo bằng chứng, suy giảm, tổng quan |
| `server/src/tutor/learner/evidence.py` | CREATE | Thuần: một buổi đã chấm → danh sách bằng chứng có trọng số |
| `server/src/tutor/learner/report.py` | UPDATE | `SkillEstimate` trong `AiReport`; bỏ sáu điểm 1–5 tương đối |
| `server/src/tutor/learner/evaluator.py` | UPDATE | Prompt chấm tuyệt đối theo từng kỹ năng, kèm trích dẫn |
| `server/src/tutor/learner/scoring.py` | UPDATE | Điểm buổi học suy từ ước lượng tuyệt đối |
| `server/src/tutor/learner/sqlite_competency.py` | CREATE | Bảng `skill_state`, `skill_evidence` |
| `server/src/tutor/learner/competency_service.py` | CREATE | Hook sau chấm, đọc trạng thái có suy giảm, đặt CEFR hồ sơ |
| `server/src/tutor/learner/level.py` | DELETE | Thay bằng bậc của điểm tổng quan |
| `server/src/tutor/learner/backfill.py` | UPDATE | Khởi tạo năng lực từ lịch sử (D8) |
| `server/src/tutor/store/migrations.py` | UPDATE | V8 |
| `server/src/tutor/learner/service.py`, `grading.py`, `dashboard.py` | UPDATE | Nối service; `home()` trả năng lực thay tam giác |
| `server/src/tutor/api/schemas.py`, `router.py` | UPDATE | `CompetencyOut`, `GET /profiles/{id}/competency` |
| `server/src/tutor/fakes.py` | UPDATE | `FakeEvaluator` trả ước lượng theo kỹ năng |
| `web/src/ui/radar.ts` | UPDATE | Đa giác N góc |
| `web/src/ui/competency.ts` | CREATE | Thẻ năng lực: điểm, bậc, xu hướng, "đang đo" |
| `web/src/pages/home.ts`, `report.ts`, `web/src/api/schemas.ts`, `client.ts` | UPDATE | Hiển thị |
| Test tương ứng ở `server/tests/unit/learner/`, `tests/integration/`, `web/tests/unit/` | CREATE/UPDATE | |

### Giai đoạn 2 — Đo tốt hơn

| File | Action | Justification |
|---|---|---|
| `server/src/tutor/audio/speech_stats.py` | CREATE | Thuần: mốc thời gian từ → thời gian phát âm, số chỗ ngắt, mạch nói |
| `server/src/tutor/learner/recorder.py`, `service.py`, `models.py`, `sqlite_repository.py` | UPDATE | Lưu số đo theo từng lượt; cờ "đã thấy chữ" |
| `server/src/tutor/learner/metrics.py` | UPDATE | Tốc độ phát âm, mạch nói trung bình, tỉ lệ im lặng, lỗi trên 100 từ |
| `server/src/tutor/learner/lexical.py` | CREATE | Thuần: độ đa dạng từ, tỉ lệ từ theo nhóm tần suất |
| `server/src/tutor/learner/data/wordbands.tsv` | CREATE | Bảng tần suất từ (kiểm tra giấy phép trước khi đưa vào) |
| `server/src/tutor/protocol.py`, `session/orchestrator.py`, `web/src/ui/app.ts`, `web/src/protocol.ts` | UPDATE | Tin nhắn `ui.chat` (mở/đóng) |
| `server/src/tutor/store/migrations.py` | UPDATE | V9: cột mới của `turns`, bảng `pron_attempts` |
| `scripts/spikes/calibrate_competency.py` | CREATE | So số đo máy với ước lượng grader trên bản sao DB |

### Giai đoạn 3 — Nỗ lực và nhiệm vụ

| File | Action | Justification |
|---|---|---|
| `server/src/tutor/learner/effort.py` | CREATE | Thuần: đường cong cấp, XP nhiệm vụ, mất XP, mốc giữ |
| `server/src/tutor/learner/criteria.py` | CREATE | Thuần: tiêu chí theo loại × bậc; `judge()` |
| `server/src/tutor/learner/game.py` | DELETE | Thay bằng `effort.py` |
| `server/src/tutor/learner/game_service.py` → `effort_service.py` | RENAME/UPDATE | Thưởng theo kết quả nhiệm vụ |
| `server/src/tutor/learner/missions.py`, `roadmap_service.py`, `sqlite_roadmap.py` | UPDATE | Bộ ba nhiệm vụ ngày, nhiệm vụ tuần, ôn giữ |
| `server/src/tutor/learner/challenges.py`, `rules.py` | UPDATE | Nhận tiêu chí theo bậc; hiện ngưỡng và XP của nhiệm vụ |
| `server/src/tutor/llm/prompts.py` | UPDATE | Mô tả nhiệm vụ kèm tham số theo bậc |
| `server/src/tutor/learner/badges.py`, `sqlite_game.py`, `goal.py` | UPDATE | Huy hiệu theo mốc; ngày cam kết |
| `server/src/tutor/store/migrations.py` | UPDATE | V10 |
| `scripts/spikes/xp_sim.py` | UPDATE | Mô phỏng kinh tế mới |
| `web/src/pages/home.ts`, `badges.ts`, `settings.ts`, `profiles.ts`, `web/src/ui/xp.ts`, `challenge-sheet.ts`, `mission-card.ts` | UPDATE | Nhiệm vụ hôm nay, nhiệm vụ tuần, cấp nỗ lực |

### Giai đoạn 4 — Kiểm tra lên bậc và suy giảm

| File | Action | Justification |
|---|---|---|
| `server/src/tutor/learner/checkpoint.py` | CREATE | Thuần: đề theo bậc, điều kiện đạt, thời gian chờ |
| `server/src/tutor/learner/curriculum_data.py` | UPDATE | Đề kiểm tra A1→A2 … B2→C1 và bài xếp lớp |
| `server/src/tutor/llm/prompts.py` | UPDATE | Mục EXAM cho Emma |
| `server/src/tutor/learner/recorder.py`, `protocol.py`, `main.py` | UPDATE | Cờ `exam` tới client |
| `web/src/ui/app.ts`, `layout.ts` | UPDATE | Khoá chat, tắt Gợi ý khi thi |
| `web/src/pages/home.ts`, `roadmap.ts` | UPDATE | Cổng thi; kỹ năng đang giảm |

### Giai đoạn 5 — Sổ sẵn sàng cho học phí

| File | Action | Justification |
|---|---|---|
| `server/src/tutor/learner/stake.py` | CREATE | Thuần: XP kế hoạch, XP đã xác minh, tỉ lệ hoàn mô phỏng |
| `server/src/tutor/learner/sqlite_commitment.py`, `commitment_service.py` | CREATE | Bảng `commitments` |
| `server/src/tutor/store/migrations.py` | UPDATE | V11; `xp_events` thêm `mission_id`, `evidence` |
| `server/src/tutor/api/schemas.py`, `router.py`, `web/src/pages/home.ts`, `settings.ts` | UPDATE | Thẻ cam kết và con số mô phỏng |
| `README.md` | UPDATE | Mô tả hai sổ, luật mới, điều kiện trước khi dùng tiền thật |

## NOT Building

- Thanh toán, ví, hoàn tiền thật, hoá đơn, điều khoản pháp lý.
- Máy chủ tin cậy và đăng nhập (thuộc plan chia microservice đang chờ).
- Chống gian lận bằng nhận diện giọng nói hoặc phát hiện tiếng phát lại.
- Đo trọng âm từ, ngữ điệu và nối âm ở Giai đoạn 1–5. Chỉ làm một spike khả thi (Task 2.7); kết quả quyết định có plan riêng hay không.
- Bảng xếp hạng giữa các học viên.
- Thay đổi nội dung 32 trạm lộ trình (chỉ gắn thêm kỹ năng chính cho từng trạm).
- Chấm phát âm trên lời nói tự do.

---

## Step-by-Step Tasks

### Giai đoạn 1 — Năng lực

#### Task 1.1: Luật năng lực (thuần)
- **ACTION**: Tạo `server/src/tutor/learner/competency.py` và `tests/unit/learner/test_competency.py` (viết test trước).
- **IMPLEMENT**: `SKILLS = ("listening","fluency","grammar","pronunciation","vocabulary","interaction")`; `SkillState(ability, peak, confidence, evidence_count, last_evidence_at, secured_band)`; `Evidence(skill, value, weight, source, lesson_id, at)`; `apply_evidence(state, evidence) -> SkillState` (hệ số 0,3; 0,45 khi dưới `peak`; chặn ở `secured_band + 0.99`); `decayed(state, today) -> float`; `overall(states, today) -> float` (trọng số mục 6, chặn `min + 1.0`); `band(ability) -> str`; `points(ability) -> int`; `is_measured(state) -> bool` (confidence ≥ 0,5).
- **MIRROR**: PURE_RULES, NAMING_CONVENTION.
- **IMPORTS**: `dataclasses`, `datetime.date`, `tutor.learner.report.CEFR_ORDER`.
- **GOTCHA**: `secured_band` là bậc đã qua kiểm tra; chặn trên là `secured_band + 0.99` chứ không phải `floor(ability) + 0.99`, nếu không điểm tự trôi qua ranh giới. Ngày dùng ngày địa phương như `game_service.local_day`.
- **VALIDATE**: `uv run pytest tests/unit/learner/test_competency.py -q`; có test cho ví dụ suy giảm ở mục 5 (250 → ≈217 sau 37 ngày) và test "không vượt ranh giới khi chưa thi".

#### Task 1.2: Grader chấm tuyệt đối theo kỹ năng
- **ACTION**: Sửa `report.py`, `evaluator.py`, `fakes.py`, `tests/unit/learner/test_evaluator.py`.
- **IMPLEMENT**: `SkillEstimate(skill: Literal[5 kỹ năng trừ pronunciation], level: Cefr, within: Literal["low","mid","high"], confidence: 0..1, evidence_vi: ≤160 ký tự)`; `AiReport.estimates: list[SkillEstimate]` (tối đa 5, trùng kỹ năng thì giữ cái đầu); bỏ `range/accuracy/fluency/interaction/coherence/comprehension`; `cefr` giữ làm ước lượng chung. Prompt: mô tả từng bậc bằng một dòng hành vi cho mỗi kỹ năng; "phân vân thì chọn bậc thấp hơn"; "không có bằng chứng thì bỏ kỹ năng đó"; không chấm phát âm.
- **MIRROR**: UNTRUSTED_MODEL_OUTPUT.
- **GOTCHA**: `json_schema()` phải vẫn không có `$ref` (`report.py:95-109`). Báo cáo cũ trong DB có sáu điểm 1–5: `AiReport` phải đọc được cả hai dạng (`extra="ignore"` + trường mới có mặc định rỗng) vì trang báo cáo cũ còn mở lại.
- **VALIDATE**: test đơn vị; rồi test model thật trên tài khoản Team: `env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file pytest -m models tests/models -q -k grader`. Thêm vào test đó: cùng một bản chép A2 chấm hai lần không lệch quá một phần ba bậc.

#### Task 1.3: Buổi học → bằng chứng (thuần)
- **ACTION**: Tạo `evidence.py` và test.
- **IMPLEMENT**: `lesson_evidence(metrics, ai, rounds, pron_percents, conditions) -> tuple[Evidence, ...]` theo bảng nguồn và điều kiện ở mục 4. Giá trị từ ước lượng: `index(level) + {low: .17, mid: .5, high: .83}`. Vòng thử thách → giá trị = bậc mục tiêu của nhiệm vụ ± theo điểm (đạt ngưỡng = giữa bậc; 100% = +0,5; 0% = −0,5).
- **MIRROR**: CURVE cho mọi chỗ đổi số đo thành giá trị; hằng số neo đặt ở đầu module.
- **GOTCHA**: Ở Giai đoạn 1 chưa có cờ chat; coi mọi buổi là "chat mở" cho bằng chứng Nghe (trọng số 0,3) để không cộng dồn dễ dãi rồi phải sửa sau.
- **VALIDATE**: test bảng: buổi 30 từ cho trọng số nhỏ hơn buổi 150 từ; 3 lần gợi ý giảm đúng 0,85³.

#### Task 1.4: Lưu trữ
- **ACTION**: V8 trong `migrations.py`; `sqlite_competency.py`; test trong `tests/unit/store/`.
- **IMPLEMENT**: `skill_state(profile_id, skill, ability, peak, confidence, evidence_count, last_evidence_at, secured_band, PRIMARY KEY(profile_id, skill))`; `skill_evidence(id, profile_id, lesson_id, skill, value, weight, source, conditions TEXT, created_at)` + chỉ mục theo `(profile_id, skill, id DESC)` và theo `lesson_id`. Repository: `find_states`, `commit(profile_id, states, evidence)` trong một giao dịch, `has_lesson_evidence(lesson_id)`.
- **MIRROR**: MIGRATION_PATTERN, REPOSITORY_PATTERN.
- **GOTCHA**: Chấm lại một buổi không được ghi bằng chứng hai lần: kiểm tra `has_lesson_evidence` như `has_lesson_xp` (`game_service.py:109-110`).
- **VALIDATE**: test migration từ V7 có dữ liệu; `make test`.

#### Task 1.5: Service và nối dây
- **ACTION**: `competency_service.py`; sửa `service.py`, `grading.py`; xoá `level.py` và test của nó.
- **IMPLEMENT**: `after_grade(outcome)`: tính bằng chứng, áp dụng, lưu, đặt `profile.cefr = band(overall)`; `view(profile_id) -> CompetencyView(skills, overall, measured, declining)`. Đăng ký hook **trước** roadmap và game.
- **MIRROR**: SERVICE_PATTERN, LOGGING_PATTERN (`competency.updated`, không ghi nội dung lời nói).
- **GOTCHA**: `Grader._update_level` (`grading.py:208-214`) phải bỏ, nếu không hai nơi cùng ghi CEFR. `roadmap.open_levels` đọc `profile.cefr`: kiểm tra lại test lộ trình.
- **VALIDATE**: test tích hợp mới `tests/integration/test_competency_flow.py`: ba buổi → kỹ năng chuyển từ "đang đo" sang có số; chấm lại không nhân đôi.

#### Task 1.6: Khởi tạo từ lịch sử
- **ACTION**: Mở rộng `backfill.py`.
- **IMPLEMENT**: Với mỗi buổi đã chấm theo thứ tự thời gian chưa có bằng chứng: giá trị = `index(eval_cefr) + 0.5 + (điểm cũ − 3) × 0.33` cho từng tiêu chí cũ, nguồn `legacy`, trọng số 0,3. `secured_band = floor(ability)` sau khi chạy xong.
- **GOTCHA**: Chỉ chạy lúc khởi động như `backfill_xp`; tuyệt đối không chạy trong test với DB thật.
- **VALIDATE**: test với DB trong bộ nhớ có 5 buổi kiểu cũ.

#### Task 1.7: API và giao diện
- **ACTION**: `CompetencyOut`, `GET /profiles/{id}/competency`, `HomeOut.competency` (thay `triangle`); `radar.ts` N góc; `ui/competency.ts`; trang chủ và báo cáo.
- **MIRROR**: API_PATTERN, WEB_VIEW_MODEL.
- **GOTCHA**: Màu không được là dấu hiệu duy nhất (đã áp dụng ở thẻ phát âm); kỹ năng "đang đo" vẽ nét đứt và không có số. Lục giác phải vừa màn 390 px (test e2e điện thoại hiện có).
- **VALIDATE**: `cd web && pnpm -s vitest run && pnpm -s e2e`.

### Giai đoạn 2 — Đo tốt hơn

#### Task 2.1: Số đo lưu loát theo lượt
- **ACTION**: `audio/speech_stats.py` + test; truyền qua `LearnerTurnStats`; V9 thêm cột `speech_s, pauses, pause_s, runs` vào `turns`.
- **IMPLEMENT**: `speech_stats(utterances: tuple[tuple[Word, ...], ...], gaps_s: tuple[float, ...]) -> SpeechStats`; ngắt = khoảng lặng ≥ 0,4 s giữa hai từ hoặc giữa hai utterance của cùng lượt; mạch nói = số từ giữa hai chỗ ngắt.
- **GOTCHA**: Reducer gộp nhiều utterance thành một lượt; khoảng cách giữa chúng lấy từ `Utterance.received_at` và `duration_s` (`session/state.py:15-19`). Whisper đặt mốc thời gian từ không chính xác tuyệt đối: làm tròn 0,05 s và bỏ qua khoảng lặng âm.
- **VALIDATE**: test đơn vị với mốc thời gian dựng tay; test model: câu do Kokoro đọc liền mạch có 0 chỗ ngắt, câu ghép có 1 giây lặng có 1 chỗ ngắt.

#### Task 2.2: Biết học viên có nhìn chữ không
- **ACTION**: Tin nhắn client `ui.chat {open}`; orchestrator giữ trạng thái; recorder ghi `saw_text` cho mỗi lượt học viên.
- **MIRROR**: cách thêm tin nhắn client ở `protocol.py` (ví dụ `HintRequest`) và `web/src/ui/app.ts:410-418`.
- **GOTCHA**: Gửi cả lúc bắt đầu buổi, không chỉ khi bấm. Một lượt tính là "đã thấy chữ" nếu chat mở **bất kỳ lúc nào** từ khi Emma bắt đầu nói tới khi học viên trả lời xong.
- **VALIDATE**: test tích hợp: mở chat giữa chừng → bằng chứng Nghe của lượt đó có trọng số × 0,3.

#### Task 2.3: Số đo từ vựng
- **ACTION**: `learner/lexical.py`, `data/wordbands.tsv`, test.
- **IMPLEMENT**: Độ đa dạng theo cách ổn định với độ dài (MTLD hoặc TTR trượt 50 từ); tỉ lệ từ ngoài 1 000 và 2 000 từ thông dụng nhất; số từ trong sổ tay được dùng lại.
- **GOTCHA**: **Kiểm tra giấy phép bảng tần suất trước khi đưa vào repo công khai**; nếu không rõ thì dựng bảng từ nguồn cho phép và ghi nguồn trong README. Tên riêng và số không tính là từ hiếm.
- **VALIDATE**: test với ba đoạn văn mẫu A1/B1/C1 cho thứ tự đúng.

#### Task 2.4: Lưu kết quả chấm âm
- **ACTION**: Bảng `pron_attempts(lesson_id, text, percent, weak TEXT, created_at)`; `ServiceRecorder.pronounced` nhận thêm danh sách âm yếu; bằng chứng Phát âm theo nhóm âm.
- **GOTCHA**: `pronounced` hiện chỉ nhận `percent` (`service.py`, `recorder.py`); đổi chữ ký ở cả `NullRecorder` và test `test_pron_flow.py`.
- **VALIDATE**: test tích hợp; báo cáo buổi hiện "âm hay lệch: th, âm cuối".

#### Task 2.5: Ngữ pháp theo mật độ lỗi
- **ACTION**: `metrics.py`: lỗi ngữ pháp trên 100 từ (từ thẻ `<fix kind="grammar">` và lỗi grader); `evidence.py` dùng nó với nguồn "số đo trên máy".
- **GOTCHA**: Whisper sửa hộ ngữ pháp nên con số này **thấp hơn thật**; ghi rõ trong docstring và README, và cho trọng số 0,3 thay vì 0,5.
- **VALIDATE**: test đơn vị.

#### Task 2.6: Hiệu chỉnh các điểm neo
- **ACTION**: `scripts/spikes/calibrate_competency.py`.
- **IMPLEMENT**: Đọc **bản sao** DB, in tương quan giữa số đo máy và ước lượng grader theo từng kỹ năng, đề xuất điểm neo cho các đường `curve`.
- **GOTCHA**: Chỉ in số thống kê, không in lời nói. Không mở `data/tutor.db` trực tiếp.
- **VALIDATE**: chạy được trên bản sao; cập nhật hằng số neo và ghi ngày đo vào docstring.

#### Task 2.7: Spike trọng âm và ngữ điệu (chỉ khảo sát)
- **ACTION**: Một script trong scratch, không vào repo: dùng khoảng thời gian từng âm từ bộ chấm âm (`pronunciation.forced_align`) để ước lượng trọng âm từ; theo dõi cao độ cuối câu cho câu hỏi.
- **VALIDATE**: Báo cáo một trang: phân biệt được "REcord / reCORD" và câu hỏi lên giọng ở bao nhiêu % trên giọng máy và trên ghi âm thật. Dưới 80% thì dừng, ghi vào README là chưa đo được.

### Giai đoạn 3 — Nỗ lực và nhiệm vụ

#### Task 3.1: Luật nỗ lực (thuần)
- **ACTION**: `effort.py` + `tests/unit/learner/test_effort.py`; xoá `game.py` sau khi mọi nơi đã chuyển.
- **IMPLEMENT**: `xp_needed(level)`; `MissionReward(kind) -> int`; `reward(result: MissionResult, repeats_today: int) -> tuple[XpChange, ...]`; `loss(...)`; `apply_xp` có tụt cấp nhưng không dưới mốc `5 × floor((level−1)/5) + 1`; `free_practice_xp(spoken_s, already_today)`.
- **MIRROR**: PURE_RULES; giữ nguyên `XpChange`, `AppliedXp` để giao diện sổ XP không đổi.
- **GOTCHA**: `xp_events.level_after/xp_after` đang là NOT NULL: vẫn ghi đủ.
- **VALIDATE**: test bảng cho đường cong (150, 240, 420, 1 290) và cho mốc giữ.

#### Task 3.2: Tiêu chí nhiệm vụ theo bậc (thuần)
- **ACTION**: `criteria.py` + test.
- **IMPLEMENT**: `Criteria` cho từng loại × bậc theo bảng ở mục 8; `judge(kind, band, facts) -> MissionResult(passed, score, threshold, quality, why_vi)`.
- **GOTCHA**: `challenges.MIN_ROUNDS`, `PASS_SCORE`, `VOCAB_MAX_HINTS`, `QUICK_FAST_MS` trở thành tham số từ `Criteria`; giữ hằng số cũ làm mặc định cho bậc A2 để test cũ còn nghĩa.
- **VALIDATE**: test: cùng một kết quả đạt ở A2 nhưng trượt ở B1.

#### Task 3.3: Bộ ba nhiệm vụ ngày, nhiệm vụ tuần, ôn giữ
- **ACTION**: `missions.py`, `roadmap_service.py`, V10 (`missions` thêm `kind, target_skill, band, xp, due_on, result`).
- **IMPLEMENT**: `daily_set(competency_view, roadmap_view, notebook, today) -> 3 nhiệm vụ`; nhiệm vụ tuần sinh vào ngày đầu tuần theo số ngày cam kết; ôn giữ thay vị trí số một khi có kỹ năng đang giảm.
- **GOTCHA**: `RoadmapService.start` chỉ nhận nhiệm vụ `suggested` (`roadmap_service.py:116-128`): nhiệm vụ đã hết hạn phải chuyển trạng thái, không xoá (sổ XP tham chiếu tới nó).
- **VALIDATE**: test đơn vị + tích hợp cho ba ngày liên tiếp.

#### Task 3.4: Emma chạy nhiệm vụ đúng độ khó
- **ACTION**: `prompts.py` mục MISSIONS và `missions.mission_text`.
- **IMPLEMENT**: Dòng nhiệm vụ gửi Emma có tham số: độ dài truyện, tốc độ, số vòng, độ dài câu mẫu, số gợi ý tối đa.
- **VALIDATE**: test model trên tài khoản Team: truyện B1 dài 90–130 từ; câu Nói theo A1 không quá 5 từ.

#### Task 3.5: Service nỗ lực
- **ACTION**: Đổi `game_service.py` thành `effort_service.py`; `sqlite_game.py` thêm `total_xp`, ngày cam kết.
- **IMPLEMENT**: `after_grade`: `judge` → `reward` hoặc `loss`; nói tự do → `free_practice_xp`; `checkin` chỉ phạt ở ngày đã cam kết; quy đổi XP cũ: giữ tổng XP, tính lại cấp theo đường cong mới, ghi một dòng `migrated` trong sổ.
- **GOTCHA**: Các quy tắc đã sửa qua review trước phải giữ: không thưởng hai lần khi chấm lại; buổi chấm hỏng được thưởng khi chấm lại; không phạt ngày nghỉ khi buổi còn chưa chấm (`game_service.py:104-110`, `game.py:190-196`).
- **VALIDATE**: chạy lại toàn bộ `tests/integration/test_challenge_flow.py` và `test_lesson_recording.py` sau khi sửa kỳ vọng.

#### Task 3.6: Mô phỏng và chốt con số
- **ACTION**: Cập nhật `scripts/spikes/xp_sim.py`.
- **IMPLEMENT**: Bốn kiểu học viên trong 16 tuần: đều đặn 5 ngày/tuần; chăm 7 ngày; thất thường; cày một loại nhiệm vụ dễ.
- **VALIDATE**: Người cày một loại dễ được ít XP hơn người đều đặn; người thất thường mất XP ròng ở tuần bỏ; ghi bảng kết quả vào phần Notes của plan trước khi chốt hằng số.

#### Task 3.7: Giao diện nỗ lực
- **ACTION**: Trang chủ (Hôm nay, tuần này), bảng trước nhiệm vụ (ngưỡng đạt theo bậc, XP được và mất), báo cáo (ĐẠT/TRƯỢT so với ngưỡng), huy hiệu, cài đặt ngày cam kết.
- **MIRROR**: `challenge-sheet.ts`, `xp.ts`.
- **VALIDATE**: unit + e2e (luồng: xem tiêu chí → làm nhiệm vụ → báo cáo ĐẠT → XP).

### Giai đoạn 4 — Kiểm tra lên bậc và suy giảm

#### Task 4.1: Bài kiểm tra và bài xếp lớp
- **ACTION**: `checkpoint.py`, đề trong `curriculum_data.py`, mục EXAM trong `prompts.py`, cờ `exam` trong `LessonStartInfo` → `Ready`.
- **IMPLEMENT**: Đề cố định theo bậc và kỹ năng; Emma không gợi ý, không tiếng Việt, không nhận xét giữa bài; chấm bằng `judge` với nguồn "bài kiểm tra" (trọng số 1,0); qua thì `secured_band += 1`.
- **GOTCHA**: Nút Gợi ý gửi `hint.request`: khi thi server phải bỏ qua, không chỉ ẩn nút.
- **VALIDATE**: test tích hợp qua/trượt/thời gian chờ; e2e: chat bị khoá.

#### Task 4.2: Suy giảm hiện cho học viên
- **ACTION**: `CompetencyView.declining`; thông báo khi mở app; nhiệm vụ ôn giữ.
- **VALIDATE**: test với đồng hồ giả: nghỉ 10, 40, 90 ngày.

### Giai đoạn 5 — Sổ sẵn sàng cho học phí

#### Task 5.1: Cam kết
- **ACTION**: V11 `commitments`; `commitment_service.py`; chuyển `goal_cefr/goal_months` hiện có thành cam kết đang chạy.
- **GOTCHA**: `goal.py` đang tính nhịp theo số trạm; giữ hàm cũ cho thẻ mục tiêu, thêm XP kế hoạch.

#### Task 5.2: XP đã xác minh và tỉ lệ hoàn mô phỏng
- **ACTION**: `stake.py` (thuần) + test; hiển thị kèm chữ "mô phỏng".
- **VALIDATE**: test: không nhiệm vụ nào → 0%; đủ XP nhưng không qua bài kiểm tra nào → tối đa 63%; đủ cả hai → 90%.

#### Task 5.3: Sổ kiểm tra lại được
- **ACTION**: `xp_events` thêm `mission_id`, `evidence` (JSON: tiêu chí, kết quả đo); xuất trong "Tải dữ liệu về".
- **VALIDATE**: từ sổ dựng lại được tổng XP của một kỳ.

#### Task 5.4: Tài liệu
- **ACTION**: README: hai sổ, sáu kỹ năng, bảng XP, suy giảm, và mục "Trước khi dùng tiền thật".

---

## Testing Strategy

### Unit Tests

| Test | Input | Expected Output | Edge Case? |
|---|---|---|---|
| Cập nhật năng lực | ability 1,5; bằng chứng 2,5 trọng số 1 | 1,8 | |
| Không vượt ranh giới | ability 1,95; secured_band 1; bằng chứng 3,0 | 1,99 | Có |
| Lấy lại nhanh hơn | ability 1,6 dưới peak 2,2 | hệ số 0,45 | |
| Suy giảm | 2,5; 10 lần đo; 37 ngày | ≈ 2,17 | |
| Suy giảm có sàn | 2,5; 400 ngày | ≥ 1,5 | Có |
| Trong 7 ngày | 2,5; 6 ngày | 2,5 | Có |
| Tổng quan bị kìm | năm kỹ năng 3,0; một kỹ năng 1,0 | 2,0 | Có |
| Chưa đủ bằng chứng | 1 lần đo trọng số 0,4 | "đang đo" | Có |
| Nghe khi mở chat | bằng chứng nghe, saw_text | trọng số × 0,3 | |
| Mẫu nhỏ | 30 từ | trọng số × 0,25 | Có |
| Đường cong cấp | n = 1, 5, 10, 20 | 150, 240, 420, 1 290 | |
| Tụt cấp có mốc | cấp 7, mất nhiều XP | không dưới cấp 6 | Có |
| Cày một loại | lần thứ 3 cùng loại trong ngày | 50% XP | Có |
| Tiêu chí theo bậc | cùng kết quả, A2 và B1 | đạt, trượt | |
| Số đo lưu loát | mốc thời gian có 2 khoảng lặng 0,5 s | 2 chỗ ngắt, 3 mạch | |
| Tỉ lệ hoàn mô phỏng | đủ XP, 0 bài kiểm tra | 63% | Có |

### Edge Cases Checklist
- [ ] Hồ sơ mới chưa có buổi nào: mọi kỹ năng "đang đo", vẫn có nhiệm vụ
- [ ] Buổi quá ngắn: không sinh bằng chứng, không phạt như bỏ dở nếu không có nhiệm vụ
- [ ] Grader hỏng: vẫn có bằng chứng từ số đo máy, đánh dấu thiếu
- [ ] Chấm lại một buổi: không nhân đôi bằng chứng và XP
- [ ] Báo cáo cũ (sáu điểm 1–5) vẫn mở được
- [ ] Đổi múi giờ hoặc ngày: suy giảm và ngày cam kết theo ngày địa phương
- [ ] Hồ sơ trẻ em: grader chấm theo tuổi, tiêu chí nhiệm vụ không đổi
- [ ] Tắt chấm phát âm (`TUTOR_PRONUNCIATION=false`): kỹ năng Phát âm "đang đo" mãi, tổng quan tính trên năm kỹ năng còn lại
- [ ] Nhiệm vụ hết hạn khi đang làm dở

---

## Validation Commands

### Static Analysis
```bash
make lint
```
EXPECT: ruff, mypy, biome, tsc không lỗi

### Unit Tests
```bash
cd server && uv run --no-env-file pytest tests/unit/learner -q
cd web && pnpm -s vitest run
```
EXPECT: xanh

### Full Test Suite
```bash
make test
cd web && pnpm -s e2e
```
EXPECT: độ phủ ≥ 80%, không hồi quy

### Database Validation
```bash
cd server && uv run --no-env-file pytest tests/unit/store -q
```
EXPECT: nâng từ V7 có dữ liệu lên V8–V11 không mất dòng nào

### Model Validation (tài khoản Team, không đọc `.env`)
```bash
cd server && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file pytest -m models tests/models -q -k "grader or mission"
```
EXPECT: grader trả ước lượng theo kỹ năng; hai lần chấm cùng bản chép lệch không quá một phần ba bậc

### Economy Validation
```bash
cd server && uv run --no-env-file python ../scripts/spikes/xp_sim.py
```
EXPECT: bốn kiểu học viên cho kết quả đúng thứ tự mong muốn (Task 3.6)

### Manual Validation
- [ ] Hồ sơ cũ sau nâng cấp: có sáu kỹ năng với số hợp lý, XP không về 0
- [ ] Làm một nhiệm vụ nghe với chat mở rồi chat đóng: báo cáo nói rõ khác nhau ở đâu
- [ ] Bấm Kết thúc giữa nhiệm vụ: app nói sẽ mất bao nhiêu XP trước khi xác nhận
- [ ] Chỉnh ngày máy tới 40 ngày sau (trên DB thử): trang chủ báo kỹ năng giảm và đưa nhiệm vụ ôn giữ
- [ ] Làm bài kiểm tra: không mở được chat, không có nút Gợi ý

---

## Acceptance Criteria
- [ ] Năng lực và nỗ lực hiển thị và lưu ở hai nơi riêng; không đường nào cộng XP vào năng lực
- [ ] Sáu kỹ năng có điểm 0–600, bậc CEFR, xu hướng; kỹ năng thiếu bằng chứng ghi "đang đo"
- [ ] Năng lực giảm theo công thức khi không luyện, tối đa một bậc
- [ ] Không kỹ năng nào vượt ranh giới bậc khi chưa qua bài kiểm tra
- [ ] XP chỉ đến từ nhiệm vụ đạt (và tối đa 30 XP/ngày từ nói tự do)
- [ ] Tiêu chí nhiệm vụ khó dần theo bậc; cấp nỗ lực cần XP tăng theo luỹ thừa
- [ ] Trượt, bỏ dở, lỡ ngày cam kết đều mất XP thật, ghi trong sổ kèm lý do
- [ ] Mỗi dòng XP có nhiệm vụ và kết quả đo; từ sổ dựng lại được tổng
- [ ] Tỉ lệ hoàn chỉ là con số mô phỏng, có nhãn rõ
- [ ] Mọi lệnh kiểm tra ở trên đều qua

## Completion Checklist
- [ ] Hàm thuần cho mọi luật; service chỉ nối dây
- [ ] File dưới 800 dòng, hàm dưới 50 dòng (`service.py` đang 685 dòng: tách khi chạm vào)
- [ ] Không ghi nội dung lời nói vào log
- [ ] Test, e2e và script không ghi vào `data/`
- [ ] README cập nhật
- [ ] Hằng số có một dòng lý do; con số đo được ghi ngày đo

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Phép đo chưa đủ tin để gắn với tiền (bộ chấm âm báo nhầm, Whisper sửa ngữ pháp, grader dao động) | Cao | Cao | Trọng số theo nguồn; cần nhiều bằng chứng; bài kiểm tra trong điều kiện thi; không làm tiền thật trong plan này |
| Chấm nghiêm + suy giảm làm học viên nản | Trung bình | Cao | Mốc giữ cấp nỗ lực; lấy lại năng lực nhanh hơn lần đầu; thông báo suy giảm luôn kèm nhiệm vụ ôn giữ ngắn |
| Học viên lách luật để cày XP | Trung bình | Trung bình | XP chỉ khi đạt tiêu chí; giảm XP khi lặp cùng loại; mô phỏng kiểu "cày dễ" ở Task 3.6 |
| Grader chấm tuyệt đối kém ổn định hơn chấm tương đối | Trung bình | Trung bình | Mô tả hành vi từng bậc trong prompt; test độ lệch giữa hai lần chấm; cập nhật có trọng số nên một lần lệch không quyết định |
| Điểm neo của các số đo máy sai | Cao | Trung bình | Script hiệu chỉnh (Task 2.6) trước khi tăng trọng số nguồn này |
| Chuyển đổi dữ liệu cũ làm sai trình độ | Thấp | Trung bình | Trọng số 0,3; giữ bản sao DB trước khi nâng; test migration có dữ liệu |
| Đo trọng âm, ngữ điệu, nối âm không khả thi | Trung bình | Thấp | Chỉ làm spike; ghi rõ là chưa đo được |
| Phạm vi quá lớn cho một lượt | Cao | Trung bình | Năm giai đoạn chạy độc lập; dừng sau mỗi giai đoạn để bạn dùng thử |

## Notes

- **Thứ tự làm**: 1 → 2 → 3 → 4 → 5. Giai đoạn 1 đã cho thấy ngay sáu kỹ năng; Giai đoạn 3 mới đổi cách kiếm XP.
- **Vì sao hoàn tiền nên dựa cả vào bài kiểm tra (D7)**: nếu chỉ theo XP, học viên có thể lấy lại gần hết học phí bằng nhiệm vụ dễ mà không tiến bộ; nếu chỉ theo năng lực, người chăm nhưng tiến chậm mất tiền vì điều họ không kiểm soát được và vì sai số của phép đo.
- **Điều tôi không biết**: các con số (hệ số 0,3; chu kỳ bán rã; bảng XP; ngưỡng đạt) là điểm khởi đầu có lý do, chưa được kiểm trên học viên thật. Task 2.6 và 3.6 tồn tại để chỉnh chúng bằng dữ liệu.
- **Liên quan tới plan chia microservice** (đang chờ bạn trả lời về cách gọi Claude và Cloudflare): phần tiền thật cần máy chủ tin cậy của plan đó. Luật trong plan này viết thành hàm thuần nên chuyển sang service nào cũng dùng lại được.
