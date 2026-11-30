# Báo cáo triển khai: Speaking Coach Platform — P1 (Hồ sơ và trí nhớ)

Kế hoạch: `.claude/PRPs/plans/completed/speaking-coach-platform.plan.md` (đã lưu trữ sau khi xong P5).
Ngày: 2026-11-30.

## Tóm tắt

Ứng dụng có hồ sơ người học lưu trên máy (không mật khẩu), ghi lại từng buổi học vào SQLite
(`data/tutor.db`) và Emma nhớ người học giữa các buổi: tên, nghề, sở thích, trình độ, điều đã kể,
tóm tắt các buổi gần nhất, lỗi hay lặp lại. Giao diện có thêm khung điều hướng, trang chọn hồ sơ,
trang chủ, lịch sử và chi tiết buổi học.

## Dự đoán và thực tế

| Chỉ số | Kế hoạch | Thực tế |
|---|---|---|
| Độ phức tạp | Large | Large; phần khó nhất là đường ghi buổi học khi kết thúc/huỷ giữa chừng |
| File tạo mới | khoảng 30 | 27 file mã nguồn, 10 file test |
| File sửa | khoảng 12 | 16 |
| Một lượt là xong | 7/10 | Cần một vòng rà mã: 2 lỗi mức cao, 3 mức vừa, 3 mức thấp, đã sửa hết |

## Nhiệm vụ

| # | Nhiệm vụ | Trạng thái | Ghi chú |
|---|---|---|---|
| 1.1 | `Database` + migrations | Xong | Một luồng riêng, WAL, `PRAGMA user_version` |
| 1.2 | Mô hình và repository | Xong | Lệch: không có `memory_repository.py`, test dùng SQLite `:memory:` |
| 1.3 | `build_profile_text` | Xong | Thuần, giới hạn 1200 ký tự |
| 1.4 | `LessonRecorder` + `LearnerService` | Xong | Lệch: ghi lượt người học ngay lúc chốt lượt (xem dưới) |
| 1.5 | Nối vào reducer/orchestrator | Xong | Thêm thẻ `<note text="…"/>`, tin `lesson.saved` |
| 1.6 | REST `/api/*` | Xong | Envelope chung, kiểm Host + `X-Tutor-Token` |
| 1.7 | Web: router, API client | Xong | zod, làm mới token một lần khi 403 |
| 1.8 | Web: khung và các trang | Xong | Lệch: lớp CSS `.sheet`, đường dẫn `#/history/:id` |
| 1.9 | E2E | Xong | Tạo hồ sơ → học → chi tiết buổi → lịch sử → hồ sơ thứ hai |
| 1.10 | README | Xong | Mục "Hồ sơ và lịch sử" |

## Kiểm tra

| Mức | Kết quả | Ghi chú |
|---|---|---|
| Phân tích tĩnh | Đạt | ruff, mypy (51 file), biome, tsc |
| Test server | Đạt | 214 test, độ phủ 96,3% |
| Test web | Đạt | 124 test, độ phủ dòng 98,5%, nhánh 90% |
| E2E (máy chủ giả, cổng 8788) | Đạt | 1 luồng đầy đủ |
| Mô hình thật (đăng nhập Team) | Đạt | Emma dùng điều đã nhớ và phát thẻ `<note>` |
| Buổi học thật | Đạt | Buổi 21:35–21:42: 18 lượt nói, B1 (0,6), 3 điều ghi nhớ, 1 lỗi, có tóm tắt |

Test, e2e và script dev không ghi vào dữ liệu thật (`db_path=None`); `data/tutor.db` hiện có là do
ứng dụng thật tạo.

## Lệch so với kế hoạch

| Thay đổi | Lý do |
|---|---|
| Bảng `facts` có ngay từ migration 1, điền bằng thẻ `<note>` | Trí nhớ cần điều người học kể, không chỉ tóm tắt buổi |
| `lessons.recap` (lời chào kết của Emma) làm trí nhớ buổi trước | P1 chưa có bản đánh giá của P2 |
| P1 cập nhật trình độ hồ sơ khi độ tin cậy ≥ 0,5 | Có sẵn thẻ `<level>`; P2 sẽ thay bằng điểm chấm |
| Lượt người học được ghi lúc chốt lượt, rút lại nếu người học nói tiếp | Ghi sau khi Emma trả lời làm mất câu cuối khi bấm Kết thúc |
| Đóng buổi học chạy trong tác vụ của `LearnerService`, có `shield` | Đóng tab không được huỷ việc ghi |
| `ProfileRepository.set_level` riêng | Cập nhật trình độ không được ghi đè lần sửa hồ sơ |
| `styles.css` (853 dòng) tách thành 5 file | Giới hạn kích thước file |

## Lỗi tìm thấy khi rà mã và cách sửa

| Mức | Lỗi | Sửa |
|---|---|---|
| Cao | Bấm Kết thúc khi Emma đang nghĩ làm mất câu cuối của người học | Ghi lúc chốt lượt; `CancelTeacherTurn(resend=True)` mới rút lại |
| Cao | `finish()` có thể treo khi một lần ghi ném lỗi lạ | Vòng ghi bắt mọi `Exception`, chờ có hạn 10 giây |
| Vừa | `begin()` trong lúc `finish()` làm hỏng buổi trước | Trạng thái riêng từng buổi (`_Active`) |
| Vừa | `Orchestrator.close()` huỷ việc lưu buổi | Chờ các tác vụ đã huỷ rồi mới `finish()` |
| Vừa | Chuyển trang lịch sử nhanh có thể hiện nhầm trang | Mỗi lần tải có vé riêng trong `coach.ts` |
| Thấp | Token có ký tự lạ gây lỗi 500 | So sánh theo byte |
| Thấp | Bấm Kết thúc khi đang mở buổi bị bỏ qua | Cờ `_end_while_opening` |
| Thấp | Cập nhật trình độ ghi đè hồ sơ vừa sửa | `set_level` |

## Test đã viết

| File | Số test | Phạm vi |
|---|---|---|
| `server/tests/unit/store/test_db.py` | 4 | Migration, giao dịch, lỗi lưu trữ |
| `server/tests/unit/learner/test_memory.py` | 5 | Văn bản hồ sơ, cắt ngắn |
| `server/tests/unit/learner/test_service.py` | 11 | Ghi buổi, đóng buổi, lỗi ghi, tắt máy chủ |
| `server/tests/integration/test_repositories.py` | 6 | CRUD, lỗi lặp lại, giới hạn 30 điều ghi nhớ |
| `server/tests/integration/test_lesson_recording.py` | 10 | Ghi qua orchestrator, các ca kết thúc giữa chừng |
| `server/tests/integration/test_api.py` | 6 | REST, xác thực, kiểm tra đầu vào |
| `web/tests/unit/{router,api-client,pages,coach}.test.ts` | 32 | Điều hướng, API, các trang |
| `web/tests/e2e/lesson.spec.ts` | 1 | Luồng đầy đủ |

## Việc để lại cho các giai đoạn sau

- Điều ghi nhớ đôi khi trùng ý (ví dụ "dẫn dắt một nhóm" và "dẫn dắt nhóm 40 người"): gộp ở P2 khi
  có bước đánh giá sau buổi học.
- `server/src/tutor/session/orchestrator.py` (531 dòng) và `reducer.py` (563 dòng) đang lớn dần;
  tách phần ghi buổi học ra khi P2 thêm bước chấm điểm.
- Chưa commit: kho chưa có commit nào, chờ người dùng yêu cầu.

## Bước tiếp theo

- [ ] Người dùng học thử vài buổi trên P1 (buổi thứ hai để xem Emma nhớ gì).
- [ ] P2 — chấm điểm: bắt đầu bằng thử nghiệm Task 2.0 (structured output, đăng nhập Team).
