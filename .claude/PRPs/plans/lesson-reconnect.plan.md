# Plan: Rớt mạng giữa buổi thì Emma chờ và học tiếp (giai đoạn 1)

## Summary

Hôm nay rớt kết nối giữa buổi là buổi học kết thúc ngay: trình duyệt coi như hết buổi, server
chốt và chấm luôn, nhiệm vụ dở có thể bị tính "bỏ dở" và trừ XP. Plan này cho server **giữ buổi
học 90 giây** sau khi mất kết nối, trình duyệt **tự nối lại vào đúng buổi đó**, Emma chào lại một
câu ngắn rồi học tiếp với cùng phiên Claude. Quá 90 giây thì chốt buổi như cũ nhưng **không tính
là bỏ dở** (kết quả "không tính", không trừ XP).

Giai đoạn 2 (server khởi động lại giữa buổi: dựng lại buổi từ database) để sau.

## User Story

Là học viên học trên điện thoại, khi mạng chập chờn tôi muốn buổi học tự nối lại và Emma tiếp tục
đúng chỗ đang dở, để tôi không phải bắt đầu lại và không bị trừ XP vì lỗi mạng.

## Metadata

- **Complexity**: Large
- **Branch**: `feat/lesson-reconnect`
- **Nền**: báo cáo hiện trạng 2026-12-05 (client.ts, app.ts, store.ts, main.py serve_socket,
  orchestrator.close, criteria void)

## Thiết kế

| Chỗ | Hôm nay | Sau |
|---|---|---|
| Server, socket đóng giữa buổi | `orch.close()`: chốt, chấm | `orch.pause_for_reconnect()`, buổi học vào `ParkedLessons` theo tài khoản, hẹn 90 s |
| Server, trong lúc chờ | — | Lượt Emma đang dở bị huỷ, không nhắc "Are you still there?", vẫn tính là một buổi đang diễn ra (`/health.lessons`, giới hạn số buổi, deploy chờ) |
| Server, socket mới `hello.resume=true` cùng tài khoản | buổi mới | gắn vào buổi đang giữ: `Ready`, `lesson.resumed {ok:true, awayS}`, Emma nói một câu chào lại (sự kiện `reconnected` cho Claude, như `face_returned`) |
| Server, `hello.resume=false` mà còn buổi đang giữ | — | chốt buổi đang giữ ngay (tải lại trang = bỏ buổi cũ) |
| Server, hết 90 s | — | ghi sự kiện `dropped`, `orch.close()` như cũ |
| Chấm điểm | nhiệm vụ dở = bỏ dở, trừ XP | có `dropped` và bị xét bỏ dở → `void` "Mất kết nối giữa buổi: buổi này không tính, bạn làm lại được" |
| Client, socket đóng giữa buổi | `lessonActive=false`, micro tắt | giữ buổi, `lessonInterrupted=true`, micro tạm dừng, thông báo "Mất kết nối… Emma đang chờ bạn" |
| Client, nối lại | chỉ `hello` | `hello.resume=true` khi đang dở buổi |
| Client, `lesson.resumed ok=false` hoặc quá 100 s | — | kết thúc buổi tại chỗ, báo buổi đã đóng vì mất kết nối lâu |

`TUTOR_RECONNECT_GRACE_S` (mặc định 90; 0 = như cũ).

## Tasks

1. `session/parking.py` `ParkedLessons` (park / take / finish_now / hết hạn) + test.
2. Sự kiện `ConnectionLost` / `ConnectionBack` trong reducer: huỷ lượt đang dở và hẹn giờ, chặn
   nhắc khi đang chờ; về lại thì lượt `reconnected` + test reducer.
3. Orchestrator: `pause_for_reconnect`, `resume_after_reconnect`, `note_dropped`; dọn outbox
   cũ khi gắn lại.
4. `main.serve_socket`: giữ buổi khi đóng, gắn lại theo `hello.resume`; `LiveLessons` vẫn đếm
   buổi đang giữ + test tích hợp (TestClient: đóng socket giữa buổi, mở lại, học tiếp; hết hạn).
5. Chấm điểm: `dropped` → `void` thay vì bỏ dở + test.
6. Prompt: `reconnected` trong `EVENT_TYPES` và hướng dẫn cho Emma.
7. Client: protocol (`hello.resume`, `lesson.resumed`), store, `onSocketClosed`, thông báo,
   hết hạn tại chỗ + test vitest.
8. Giới hạn 4 buổi cùng lúc trên máy Windows (`compose.emma.yaml`).

## Sau review (agent code-reviewer, 05/12/2026)

| # | Vấn đề | Xử lý |
|---|---|---|
| H1 | Bài thi rớt mạng bị khoá học/lộ trình coi là thi trượt (phí thi lại) | Kết quả "rớt" giữ cả `void` lẫn `abandoned`; `_exam_status` và `course_service` kiểm `void` trước; test `test_exam_status.py` |
| H4, M6 | Đóng tab/tải lại trang để né phạt; tab khác giết buổi đang chờ | **Chỉ giữ buổi khi kết nối đứt** (mã đóng khác 1000/1001: 1006, thiết bị im lặng, 4000 do app tự bỏ socket chết). Đóng tab/tải lại (1001) kết thúc buổi như cũ. Buổi đang chờ chỉ đóng khi tài khoản bắt đầu buổi mới, và đóng "bình thường" (không phải "rớt") |
| H2 | Đổi Wi‑Fi→4G: socket cũ còn treo phía server, `resume` bị từ chối | `_take_back`: thả socket cũ của tài khoản, chờ buổi được giữ (≤5 s) rồi lấy; test socket nửa mở |
| H3 | `speech_open` kẹt làm lượt chào lại bị giữ im | Xoá khi `ConnectionLost` |
| M1 | `Ready` bị xoá khỏi hàng đợi khi nối lại | Dọn hàng đợi lúc lấy lại; thứ tự `ready` → `state` → `lesson.resumed` → lượt của Emma |
| M2 | Câu nói đến muộn chạy lượt Claude khi không ai nghe; hai lượt chồng nhau | `_utterance` bỏ khi `disconnected`; nối lại thì huỷ lượt đang chạy |
| M3 | Rớt trước khi trả lời "sẵn sàng chưa?" thì hỏi Claude | Hỏi lại câu cố định |
| M5 | Tắt server có thể mất buổi đang đóng do hết hạn; lỗi bị nuốt | `close_all` chờ cả lần đóng do hết hạn; ghi log lỗi; một buổi lỗi không chặn buổi khác |
| L1–L3 | Không bấm "Kết thúc" được khi mất kết nối; 4403 chờ 100 s; micro bật khi chưa nối lại; rớt lúc chào tạm biệt | Đã sửa |
| M4 | Thời gian chờ (≤ 90 s) tính vào thời lượng buổi và hạn mức tán gẫu | **Để lại**: giới hạn đã biết của giai đoạn 1 |

Còn có thể lách: bật chế độ máy bay khi sắp trượt nhiệm vụ (giống rớt mạng thật, không phân biệt được). Chấp nhận ở giai đoạn 1.

## Ngoài phạm vi

- Giai đoạn 2: nối lại sau khi server khởi động lại.
- Âm thanh học viên đang gửi dở lúc rớt (vẫn mất, như hôm nay).
