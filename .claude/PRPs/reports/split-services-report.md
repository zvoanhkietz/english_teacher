# Báo cáo thực hiện: tách Emma thành các service deploy riêng

Kế hoạch: `.claude/PRPs/plans/completed/split-services.plan.md` · Nhánh: `feat/split-services` · 05/12/2026

## Tóm tắt

Emma trên máy Windows giờ là bốn phần thay vì một container: `caddy` (cửa vào, phát giao diện web),
`web` (job chép bản giao diện mới vào volume rồi thoát), `app` (API, buổi học, Claude, database;
không có model) và `speech` (Whisper, Smart Turn, hai giọng, chấm phát âm trên GPU). Script deploy
so danh sách file của từng phần giữa commit đang chạy và commit mới, chỉ build và khởi động lại
phần đã đổi. Trên Mac, `make start` vẫn một tiến trình như cũ.

Task 1-12 đã xong và đã kiểm trên Mac. **Task 13 (chạy thử trên Windows rồi merge) chưa làm**: đó
là việc trên máy Windows. Chưa commit, chưa push.

## Dự đoán và thực tế

| | Kế hoạch | Thực tế |
|---|---|---|
| Độ phức tạp | XL | XL |
| Số file | ~40 | 56 (24 mới, 25 sửa, 5 đổi chỗ, 2 xoá); +2530 / -566 dòng không kể `uv.lock` |
| Image app | < 1,5 GB | 2,09 GB theo `docker images` trên Mac (arm64): venv 0,93 GB, gói apt 0,32 GB. Không có torch, MLX, onnxruntime, transformers |
| App khởi động | ≤ 10 s | container app trả lời `/health` sau ~1 s (chế độ giả, trên Mac) |

## Các task

| # | Task | Trạng thái | Ghi chú |
|---|---|---|---|
| 1 | `audio/transcript.py` | Xong | |
| 2 | `SpeechSettings` | Xong | `Settings` kế thừa; mọi biến `TUTOR_*` cũ giữ nguyên tên |
| 3 | Engine vào `speech/engines/` | Xong | 4 file `git mv`, 3 file tách ra |
| 4 | `speech/wire.py` | Xong | hợp đồng v1 |
| 5 | `speech/server.py`, `speech/main.py` | Xong | lệch kế hoạch, xem dưới |
| 6 | `remote_speech.py`, nối vào app | Xong | |
| 7 | Hai tiến trình trên Mac | Xong một phần | kiểm bằng máy với model thật; chưa học thử một buổi bằng tay |
| 8 | Nhóm phụ thuộc `speech` | Xong | lệch kế hoạch, xem dưới |
| 9 | Ba Dockerfile, ba danh sách | Xong | `app`, `web` build được trên Mac; `speech` chỉ build được trên Windows |
| 10 | `deploy/Caddyfile`, compose | Xong | Caddyfile đã chạy thật trên Mac |
| 11 | `emma-deploy.ps1` | Xong | 53 kịch bản qua với PowerShell 7; chưa chạy trên PowerShell 5.1 |
| 12 | README | Xong | |
| 13 | Kiểm trên Windows, merge | **Chưa** | cần máy Windows |

## Kết quả kiểm tra

| Mức | Kết quả |
|---|---|
| Lint, format, kiểu | `ruff check`, `ruff format --check`, `mypy src` (138 file): sạch. Web: `typecheck` sạch, `lint` còn 1 cảnh báo có từ trước (`competency.ts`) |
| Test server | 986 qua, coverage 96,99 % (ngưỡng 80 %). Trong môi trường chỉ cài phần app (không thư viện model): 979 qua, 1 bỏ qua |
| Test web | qua, coverage dòng 95,31 % |
| Test model thật (`-m models`) | lần 1: 20 qua, 2 trượt, cả hai là bài hành vi của Claude (quick-fire, clarify), không phải engine; chạy lại riêng: qua cả. Coi là không ổn định, không do việc tách |
| Build image | `deploy/app.Dockerfile`, `deploy/web.Dockerfile`: build được trên Mac. `docker compose config`: sạch, kể cả profile `tunnel` và `-p emma-next` với `EMMA_PORT` |
| Caddy + web + app thật (Docker trên Mac, project thử) | file `/assets` có `immutable`; `sw.js`, manifest, trang chính `no-cache`; chưa có app thì trang chính trả trang nghỉ sau 10 s; **khởi động lại container app giữa 120 yêu cầu liên tục: 120/120 trả 200, chậm nhất 0,76 s** |
| Hai tiến trình với model thật (Mac) | giọng Anh, giọng Việt, nghe lại đúng câu, đoán hết lượt, chấm phát âm 12 từ, ngắt lời giữa câu rồi yêu cầu kế tiếp vẫn trả lời. Một vòng HTTP tới service: 0,4 ms |
| Script deploy | 53/53 kịch bản với lệnh `docker` giả và `/health` giả: bảng "đổi gì thì khởi động lại gì" (18 loại commit), web-only lên ngay dù có buổi học, app chờ buổi học, `[force-deploy]`, build hỏng thì quay về, speech dừng thì bật lại, lần chuyển đầu (dừng app cũ trước khi speech nạp model; hỏng thì quay về bố cục một image) |
| Script publish web | chạy trong busybox 1.37: chép, chạy lại không ghi đè file giống nhau, xoá asset cũ quá 7 ngày; một lần chép hỏng thì thoát mã 1 và trang cũ còn nguyên |

## Lệch so với kế hoạch

1. **`/health` của speech không có trạng thái "loading" (503).** Service chỉ mở cổng sau khi nạp
   xong model, nên trong lúc nạp app thấy `down`. App báo ba trạng thái: `ok`, `down`, `mismatch`.
2. **Ghi bộ nhớ GPU chuyển hẳn sang speech** (`speech.log`), vì app không còn model nào.
3. **`RemotePron.warm()` không làm gì**: `/v1/warm` làm nóng cả Whisper lẫn bộ chấm phát âm.
4. **Test service dùng uvicorn thật trên cổng 0**, không dùng `ASGITransport`: transport đó gom hết
   phản hồi rồi mới trả, không thử được luồng TTS và ngắt lời.
5. **App cài `misaki`, `num2words`, `spacy` riêng** thay cho `misaki[en]`, để không kéo theo thư viện
   model. IPA cho ra kết quả như cũ.
6. **`uv.lock` khoá bằng `uvx --from 'uv==0.5.20' uv lock`**, không qua Docker. Không gói nào đổi phiên bản.
7. **Service `web` chạy với `network_mode: none`.** Tên `web` trên network compose là bí danh của
   Caddy, nơi Cloudflare trỏ tên miền vào; job publish không được phép trả lời tên đó.
8. **Trang chính chờ app 10 s, không dùng `forward_auth`.** Viết bằng `reverse_proxy` + `handle_response`
   để có `lb_try_duration`: app đang khởi động lại thì trang chờ rồi hiện, app tắt hẳn thì hiện trang
   nghỉ. Các yêu cầu khác chờ tới 30 s.
9. **Image app bỏ thêm `speech/server.py`, `speech/main.py`, `speech/gpu_memory.py`**: sửa máy chủ
   speech không khởi động lại app. App chỉ đọc `wire.py` và `settings.py` của `tutor/speech`.
10. **Script deploy** (thêm so với kế hoạch):
    - publish web bằng `compose run --rm --no-deps -T web` (chạy xong mới đi tiếp, có mã thoát);
    - `compose.emma.yaml` đổi thì `caddy` và `app` luôn được tạo lại, `speech` do Docker tự xét;
    - Caddy có container mới thì app được tạo lại (so id container trước và sau), không dựa vào cách compose tự xử lý;
    - khởi động lại `speech` khi app báo `down` **và** Docker báo `unhealthy` (sau 15 phút cho phép
      nạp model), thay cho "hai lần liên tiếp": tránh giết một service đang tải model lần đầu;
    - thêm đường quay về bố cục một image (`up -d --remove-orphans caddy app`) cho lần chuyển đầu.
11. **`build_real_engines` báo lỗi rõ** khi app không có thư viện model mà cũng không có `TUTOR_SPEECH_URL`.
12. **Sửa thứ tự import trong `web/tests/unit/mobile.test.ts`**: lỗi lint có sẵn trên `main`, nằm ở file phải sửa.

## Chưa kiểm được trên Mac

- Build và chạy image `speech` (cần Linux x86_64 có GPU).
- `emma-deploy.ps1` trên PowerShell 5.1 và với Docker thật. Đã tránh `&&`, `??`, toán tử ba ngôi;
  mọi chỗ dùng `.Count` đều bọc `@()`; file chỉ có ký tự ASCII.
- Độ trễ mỗi lượt trong một buổi học thật so với trước (ngưỡng 10 ms). Số đo gián tiếp: 0,4 ms mỗi vòng HTTP.
- Bộ nhớ GPU khi model ở container riêng.

## Review độc lập (agent code-reviewer)

Không có lỗi CRITICAL. Đã xử lý:

| Mức | Phát hiện | Xử lý |
|---|---|---|
| HIGH | Lần deploy đầu do script **cũ** chạy với compose mới: `speech` nạp model trong lúc app cũ còn giữ model trên card 8 GB; nếu hỏng, script cũ quay về mà không dừng `speech` | Script mới dừng app cũ trước khi `speech` khởi động (`-StopAppFirst`), và quay về bằng `--remove-orphans`. Cần làm lần chuyển đầu theo các bước dưới đây để script mới là cái chạy |
| MEDIUM | Quay về mà cũng hỏng thì Emma nằm im 60 phút | Trong 60 phút đó, phần nào của commit tốt đang dừng thì được bật lại mỗi lần chạy |
| MEDIUM | `web-publish.sh`: vòng lặp chạy sau dấu `\|` nên lỗi chép bị nuốt, trang mới vẫn được đưa lên | Danh sách file đi qua file tạm, lỗi chép dừng publish trước khi đổi `index.html` |
| MEDIUM | Chưa build image `speech` | Không làm được trên Mac; nằm trong bảng kiểm Windows |
| LOW | Vòng theo dõi speech của app có thể chết im | Bắt mọi lỗi, ghi log, coi là `down`; có test |
| LOW | `/health` quá 5 s bị coi là "không có buổi học" | Chưa sửa: hành vi có từ trước khi tách |

## Lần chuyển đầu trên Windows

Tác vụ định kỳ chạy script nằm trong bản clone deploy, nên lần chạy ngay sau khi `main` đổi vẫn là
script cũ. Để script mới làm lần chuyển (nó chờ hết buổi học, dừng app cũ trước, quay về sạch):

1. Tạo `C:\emma\deploy.paused` (script cũ không làm gì nữa).
2. Merge nhánh vào `main` và push.
3. Trong `C:\emma\english`: `git pull --ff-only` (script mới đã nằm trên đĩa).
4. Xoá `deploy.paused`. Lần chạy kế tiếp là script mới.

Lần đầu `speech` kiểm lại toàn bộ model với Hugging Face (dấu trong volume `hf-cache` tính từ
`speech/settings.py` thay cho `config.py`); chỉ tải cái còn thiếu. Trong lúc đó trang chủ chạy,
bấm học thì thấy "Emma đang khởi động lại".

## File

Mới: `deploy/{app,speech,web}.Dockerfile` và ba `.dockerignore`, `deploy/Caddyfile`,
`deploy/web-publish.sh`, `server/src/tutor/speech/` (`settings`, `wire`, `server`, `main`, `local`,
`engines/{whisper_stt,smart_turn,wav2vec_pron}`), `server/src/tutor/remote_speech.py`,
`server/src/tutor/audio/transcript.py`, bốn file test.
Đổi chỗ: `kokoro`, `vieneu`, `whisper_single_pass` vào `speech/engines/`; `gpu_memory` vào `speech/`;
`deploy/docker-entrypoint.sh` thành `deploy/speech-entrypoint.sh`.
Xoá: `Dockerfile.emma`, `Dockerfile.emma.dockerignore`.
Sửa nhiều nhất: `compose.emma.yaml`, `scripts/windows/emma-deploy.ps1`, `server/src/tutor/main.py`,
`server/src/tutor/config.py`, `server/pyproject.toml`, `README.md`.

## Test đã viết

| File | Số test | Phủ |
|---|---|---|
| `server/tests/unit/speech/test_wire.py` | 17 | khung, âm thanh, bản ghi, điểm phát âm, luồng cắt ở từng byte |
| `server/tests/integration/test_speech_service.py` | 14 | mọi đường của service, giới hạn kích thước, ngắt lời, hỏng giữa luồng |
| `server/tests/integration/test_remote_speech_lesson.py` | 5 | cả một buổi học qua service; speech tắt, lệch hợp đồng, từ chối rồi vào được |
| `server/tests/unit/test_service_boundaries.py` | 8 | app không import thư viện model; mỗi image chỉ gồm đúng file nó dùng; `COPY` khớp danh sách |
| `server/tests/unit/speech/test_watch.py` | 1 | vòng theo dõi speech sống tiếp sau một lỗi lạ |
| `web/tests/unit/mobile.test.ts` | +1 | thông báo "Emma đang khởi động lại" |

## Bước tiếp theo

- [ ] Task 13: chạy nhánh trên Windows (`EMMA_PORT=8788`, project `emma-next`) và đi hết bảng kiểm trong kế hoạch
- [ ] Trên Windows: `emma-deploy.ps1 -DryRun` bằng PowerShell 5.1
- [ ] Học thử một buổi hai tiến trình trên Mac: `make speech` và `TUTOR_SPEECH_URL=http://127.0.0.1:8790 make start`
- [ ] Commit, rồi làm "Lần chuyển đầu trên Windows" khi bảng kiểm đạt
