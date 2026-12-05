# Emma — giáo viên tiếng Anh giao tiếp chạy trên Mac

Bạn nói tiếng Anh với Emma qua micro; Emma trả lời bằng giọng nói, sửa lỗi nhẹ nhàng, tự dựng câu chuyện để dò trình độ, và giải thích bằng tiếng Việt khi bạn bí. "Bộ não" là Claude (phiên Claude cá nhân của bạn); nhận dạng giọng nói, giọng đọc và phát hiện hết lượt nói đều chạy trên máy.

Plan nền tảng: [.claude/PRPs/plans/ai-english-teacher-avatar.plan.md](.claude/PRPs/plans/ai-english-teacher-avatar.plan.md) (đã xong giọng nói, nhân vật Live2D, camera).
Plan chương trình luyện nghe–nói: [.claude/PRPs/plans/completed/speaking-coach-platform.plan.md](.claude/PRPs/plans/completed/speaking-coach-platform.plan.md) (đã xong cả 5 giai đoạn; báo cáo trong `.claude/PRPs/reports/`).

## Chạy

```bash
make setup     # lần đầu: cài thư viện, tải model (~4,5 GB)
make start     # build giao diện, mở Chrome ở http://127.0.0.1:8787
make dev       # như trên nhưng giao diện ở http://localhost:5173 (sửa code là thấy ngay)
```

`make start` nạp model từ bộ nhớ đệm trên máy và không hỏi Hugging Face (`HF_HUB_OFFLINE=1`). Nếu thiếu model, nó tự thử lại có kết nối để tải về. Muốn hỏi lại Hugging Face ngay từ đầu, ví dụ để lấy bản model mới: `TUTOR_HF_ONLINE=1 make start`. Nếu `.env` có `HF_TOKEN`, token đó được dùng cho những lần phải tải model.

Mặc định app tự nạp model trong chính tiến trình của nó. Muốn chạy như trên máy Windows (model ở một tiến trình riêng, sửa code app rồi chạy lại không phải nạp lại model): `make speech` ở một cửa sổ (cổng 8790), và `TUTOR_SPEECH_URL=http://127.0.0.1:8790 make start` ở cửa sổ kia.

Cần file `.env` ở thư mục gốc có `CLAUDE_CODE_OAUTH_TOKEN` (token Claude cá nhân, xem `.env.example`). Chỉ app đọc file này; test và công cụ dev dùng đăng nhập Claude Code trong Keychain.

## Chạy bằng Docker trên Windows (card NVIDIA)

Máy Windows có card NVIDIA chạy Emma hoàn toàn trong Docker Desktop (chế độ WSL2), mở `http://localhost:8787` trên chính máy đó. Mac vẫn chạy native bằng `make start` như trên; Docker trên Mac không có GPU nên không dùng cách này. **Chỉ một máy phục vụ học viên tại một thời điểm**: mỗi máy một database.

`compose.emma.yaml` chia Emma thành bốn phần, để sửa phần nào thì chỉ phần đó gián đoạn:

| Phần | Làm gì | Khởi động | Dựng từ |
|---|---|---|---|
| `caddy` | Cửa vào: phát giao diện web, chuyển phần còn lại cho `app`, giữ yêu cầu chờ trong lúc `app` khởi động lại | gần như không bao giờ | `deploy/Caddyfile` |
| `web` | Không phải máy chủ: chép bản giao diện mới vào volume của Caddy rồi thoát | không cần | `deploy/web.Dockerfile` |
| `app` | API, buổi học, Claude, database. Không có model | vài giây | `deploy/app.Dockerfile` |
| `speech` | Tai và giọng của Emma (Whisper, Smart Turn, hai giọng, chấm phát âm) trên GPU | khoảng một phút | `deploy/speech.Dockerfile` |

```powershell
docker compose -f compose.emma.yaml up -d --build               # build và chạy
docker compose -f compose.emma.yaml ps                          # cột thời gian chạy cho biết phần nào vừa khởi động lại
docker compose -f compose.emma.yaml logs -f app                 # log của app (speech, caddy: đổi tên ở cuối)
docker compose -f compose.emma.yaml down                        # tắt (đừng thêm -v: xoá dữ liệu)
docker compose -f compose.emma.yaml --profile tunnel up -d      # thêm tên miền (CF_DOMAIN_TOKEN trong .env)
```

Sửa gì thì phần nào khởi động lại (script deploy tự xét, theo danh sách file trong `deploy/<phần>.Dockerfile.dockerignore`):

| Commit sửa | Khởi động lại | Học viên thấy gì |
|---|---|---|
| `web/` | không phần nào | không gì cả; tải lại trang là có bản mới. Deploy ngay cả khi đang có buổi học |
| mã app (`server/src/tutor`, trừ phần dưới) | `app` | vài giây chờ; trang đang mở không báo lỗi |
| `server/src/tutor/speech`, script tải model | `speech` | khoảng một phút chưa vào được buổi học ("Emma đang khởi động lại"); trang chủ, bảng điểm, quản trị vẫn chạy |
| file hai bên cùng dùng (`speech/wire.py`, `speech/settings.py`, `audio/stt.py`…, `pyproject.toml`, `uv.lock`) | `speech` rồi `app` | như dòng trên |
| `deploy/Caddyfile`, `deploy/offline.html` | `caddy` rồi `app` | vài giây mất kết nối |
| `compose.emma.yaml` | `caddy` rồi `app`; `speech` chỉ khi phần của nó trong file đổi (Docker tự xét) | vài giây mất kết nối |
| test, README, `.claude/` | không phần nào | không gì cả |

- **GPU:** nhận giọng nói (MLX, gói `mlx[cuda13]` chỉ cài trên Linux x86_64) và giọng Anh Kokoro chạy trên card; chấm phát âm và Smart Turn chạy CPU. Đo trên RTX 3070 8 GB (05/12/2026): Whisper ~0,33 s/câu, Emma chiếm ~4,9 GB VRAM.
- **Model** nằm trong volume `emma_hf-cache`, tải một lần. Sau đó `deploy/speech-entrypoint.sh` chạy không hỏi Hugging Face, như `make start`; nó tải lại khi cấu hình model (`speech/settings.py`, `scripts/download_models.py`, các biến `TUTOR_*`) đổi. `TUTOR_HF_ONLINE=1` để luôn hỏi Hugging Face.
- **Dữ liệu** nằm trong volume `emma_emma-data` (`tutor.db`, thư mục làm việc của Claude, nhật ký buổi học, `server.log` của app và `speech.log` của phần model: bộ nhớ GPU ghi ở `speech.log`). Chuyển `tutor.db` từ Mac sang: `scripts\windows\import-mac-data.ps1 -From C:\emma\emma-move.7z` (giữ database cũ thành `tutor.db.before-import`, in số hồ sơ để so với Mac).
- **Múi giờ** của container là `Asia/Ho_Chi_Minh` (`TZ` trong `.env` để đổi): huy hiệu học sớm, học đêm, cuối tuần tính theo giờ của học viên.
- **Tự cập nhật khi `main` đổi:** chạy trong một bản clone riêng chỉ để deploy (`git clone -c core.autocrlf=false https://github.com/zvoanhkietz/english_teacher.git C:\emma\english`), rồi đăng ký tác vụ một lần bằng PowerShell quyền Administrator: `scripts\windows\install-deploy-task.ps1` (`-Branch <nhánh>` để theo nhánh khác `main`, chạy lại để đổi; `-Uninstall` để gỡ). Cứ 3 phút `scripts\windows\emma-deploy.ps1` kiểm `origin/main`. Có commit mới thì nó xét commit đó đổi phần nào (bảng trên). Chỉ đổi giao diện web: build và đưa lên ngay. Còn lại: chờ tới khi `/health` báo `"lessons": 0`, rồi pull, build và khởi động lại đúng những phần đã đổi. Bản mới không lên thì nó quay về commit cũ và bỏ qua commit hỏng cho tới khi `main` đổi tiếp. Commit đẩy lên trong lúc có người học không được deploy từng cái một: hết người học thì commit mới nhất được deploy. Cần deploy ngay dù đang có người học (sửa lỗi gấp): ghi `[force-deploy]` ở cuối tiêu đề commit hoặc thành một dòng riêng (nhắc tới nó giữa câu thì không tính). Emma đang chạy mà không trả lời `/health` hai lần liên tiếp thì nó khởi động lại app; app báo không gọi được phần model (`"speech": "down"`) và Docker cũng thấy phần đó không trả lời thì nó khởi động lại `speech`. Nhật ký ở `C:\emma\deploy.log`; chạy tay với `-DryRun` để xem nó sẽ làm gì. Muốn tắt Emma một lúc mà tác vụ không tự bật lại: tạo file `C:\emma\deploy.paused`, xoá đi để chạy lại như thường.
- **Test** chạy trong container Linux (trên Windows, `mlx` không có phần chạy): `docker run --rm --gpus all -e TZ=Asia/Ho_Chi_Minh -v "${PWD}:/repo" -v emma-test-venv:/venv -e UV_PROJECT_ENVIRONMENT=/venv -w /repo/server ghcr.io/astral-sh/uv:0.9-python3.12-bookworm sh -c "uv sync --frozen && uv run pytest"`.

## Các màn hình

| Màn hình | Có gì |
|---|---|
| Chọn hồ sơ | Mỗi người (ví dụ bố và con) một hồ sơ trên máy, không mật khẩu |
| Trang chủ | Thẻ **Năng lực** (sáu kỹ năng, mức chung, vòng ngưỡng để thi trên radar) và thẻ **Nỗ lực** (con rồng của bạn, thanh XP "Fledgling · Lv 6/10", nhiệm vụ tuần) tách riêng; thẻ **Thi lên giai đoạn mới** (còn thiếu gì, nút vào thi); ba nhiệm vụ "Hôm nay" kèm XP và trạng thái (nhiệm vụ đã xong rời khỏi các thẻ thành một dòng bên dưới; hết nhiệm vụ mở, hoặc đủ trần XP của ngày, thì các thẻ nhường chỗ cho lời chúc mừng và hẹn ngày mai); thẻ **Động lực và trình độ** (XP được và mất mỗi ngày trong 14 ngày, và ngay dưới là trình độ chung trên thang A1 → C2 theo cùng các ngày đó); thẻ **Lịch sử XP** (5 dòng cộng trừ gần nhất, có ngày giờ và lý do, "Xem thêm" để xem cũ hơn); điểm buổi gần nhất kèm thanh điểm từng hạng mục; bài xếp lớp cho hồ sơ mới; thẻ mục tiêu; thẻ **Khoá học** (quỹ còn lại, nhiệm vụ đã đạt, thi cuối khoá, gia hạn); số credit (icon đồng xu) trên thanh trên cùng; 7 ngày gần nhất; buổi gần nhất |
| Buổi học | Cuộc gọi với Emma; thẻ nhiệm vụ phía trên nhân vật (ẩn được); thanh tiến độ buổi; nút Gợi ý; kết thúc sớm thì app hỏi lại và nói rõ sẽ mất gì. Khi **thi**: khung chat bị khoá ở trạng thái đóng và không có gợi ý |
| Báo cáo buổi | Vòng điểm tổng; nhiệm vụ ĐẠT hay CHƯA ĐẠT so với ngưỡng; từng kỹ năng thay đổi bao nhiêu điểm và vì bằng chứng nào; điểm nổi bật và việc cần luyện; sổ XP của buổi; huy hiệu mới; chi tiết và lời thoại gập lại |
| Lộ trình | Con đường zigzag từ trên xuống, 32 kỹ năng nghe–nói từ A1 đến B2; mỗi đoạn đường là một giai đoạn của con rồng (Hatchling → Fledgling → Flyer → Soarer → Legend) kèm tên và ý nghĩa; mỗi kỹ năng đầy dần theo điểm, đạt 70 là xong; bấm một kỹ năng để chọn kiểu luyện |
| Sổ tay | Lỗi hay mắc (kèm câu đúng) và từ mới gom từ mọi buổi; nút "Ôn từ mới" (trò Đoán từ) và "Sửa lỗi hay mắc" (Phản xạ nhanh) |
| Lịch sử | Mọi buổi kèm điểm, biểu đồ 20 buổi gần nhất |
| Huy hiệu | Huy hiệu đã có và chưa có, sổ cộng/trừ XP |
| Quản trị (chỉ tài khoản admin) | Mức hài lòng, đánh giá thấp kèm lý do AI suy luận, ghi chú lỗi và góp ý, từng học viên, tóm tắt tuần; **Chi phí AI**: mỗi học viên bao nhiêu buổi, token vào/ra/cache, chi phí Claude (USD theo giá API và quy ra credit), phí AI đã thu và chênh lệch. Token được đếm từ phiên bản có bảng `ai_usage` (V18); buổi cũ chỉ có chi phí |
| Cài đặt | Sửa hồ sơ, mục tiêu và số ngày học mỗi tuần; đổi nhân vật và phòng; bật/tắt lưu ghi âm gỡ lỗi; tải dữ liệu về (JSON, gồm sổ XP có bằng chứng); xoá hồ sơ (gõ lại tên để xác nhận) |

Buổi đầu tiên của hồ sơ mới là buổi làm quen; từ buổi sau mới có chủ đề gợi ý.

**Mục tiêu.** Mỗi hồ sơ đặt được đích (A2, B1, B2 hoặc C1) và số tháng. Trang chủ tính từ lộ trình: còn bao nhiêu kỹ năng, mỗi tuần cần mấy buổi, và đang kịp hay chậm. Công thức nằm trong `server/src/tutor/learner/goal.py`.

## Cài như app

Mở `http://127.0.0.1:8787` bằng Chrome trên Mac, bấm biểu tượng cài đặt ở cuối thanh địa chỉ (hoặc menu ⋮ › "Cài đặt Emma"). App mở trong cửa sổ riêng, có biểu tượng trên Dock. Giao diện tự chuyển sang dạng điện thoại (thanh tab dưới đáy) khi cửa sổ hẹp. Trên điện thoại: mở tên miền Cloudflare (xem mục dưới) rồi "Thêm vào màn hình chính"; kéo trang xuống từ trên cùng để tải lại.

## Dùng từ điện thoại (Cloudflare)

`compose.tunnel.yaml` chạy Cloudflare Tunnel tới app đang chạy trên Mac (`make start`). Ai vào tên miền phải đăng nhập qua Cloudflare Access trước.

- **Tài khoản = email đăng nhập Cloudflare.** Server kiểm tra chữ ký token đăng nhập Cloudflare gửi kèm mỗi request (`TUTOR_CF_TEAM_DOMAIN`, `TUTOR_CF_AUD` trong `.env`). Mỗi tài khoản chỉ thấy hồ sơ của mình. Mở trên chính máy Mac thì không cần đăng nhập và thấy mọi hồ sơ.
- **Hồ sơ tạo trước khi có tài khoản** thuộc về chủ máy: đặt `TUTOR_OWNER_EMAIL` là email bạn dùng để đăng nhập Cloudflare thì mở từ điện thoại sẽ thấy chúng.
- **Nhiều thiết bị cùng lúc:** mọi trang dùng bình thường; riêng học live với Emma thì mỗi tài khoản chỉ một buổi tại một thời điểm, và cả máy tối đa `TUTOR_MAX_LIVE_LESSONS` buổi (mặc định 2).
- **Đăng xuất** ở menu tài khoản (về trang đăng xuất của Cloudflare).
- **Cho thêm người vào, hoặc gỡ ra**, không cần mở trang quản trị Cloudflare: `python3 scripts/cf_access.py list`, `python3 scripts/cf_access.py add ban@gmail.com`, `python3 scripts/cf_access.py remove ban@gmail.com` (thêm `--dry-run` để xem trước, chưa đổi gì). Script tìm ứng dụng Access của tên miền, lấy chính sách Allow của nó và sửa danh sách email trong Include; phần còn lại của chính sách giữ nguyên. Cần `CF_API_TOKEN` (quyền "Access: Apps and Policies" = Edit) và `CF_ACCOUNT_ID` trong `.env` (xem `.env.example`). Người bị gỡ còn vào được tới khi phiên đăng nhập của họ hết hạn; hồ sơ học của họ trên máy không bị xoá.
- **Trang riêng khi app tắt** (`deploy/offline.html`), thay cho trang lỗi của Cloudflare. Trang tự kiểm tra `/health` 20 giây một lần và tự vào lớp khi app chạy lại. Chỉ ai mở trang mới thấy nó; các lời gọi của app vẫn nhận lỗi như cũ. Máy Mac bật nhưng app tắt: Caddy trong `compose.tunnel.yaml` trả trang này (`make start` tự tạo lại container `web` khi cấu hình hoặc trang đổi, không đổi thì để nguyên). Máy Mac hoặc tunnel tắt: một Cloudflare Worker đứng trước tên miền trả trang này, đưa lên bằng `python3 scripts/cf_worker.py deploy` (`status`, `remove`; chạy `deploy` lại sau khi sửa trang). Worker cần token có thêm quyền "Workers Scripts" = Edit, "Workers Routes" = Edit và "Zone" = Read. Gói Free cho 100.000 yêu cầu mỗi ngày.
- **Nghe trước khi học viên nói xong hẳn.** Thiết bị chờ ~0,9 s im lặng mới chốt một câu; khi học viên đã im ~0,3 s, phần đã nói được gửi trước (`preview`) và chuyển thành chữ ngay. Câu chốt lại chỉ dùng kết quả đó khi nó trùng từng mẫu âm thanh với phần gửi trước và phần thêm vào toàn là khoảng lặng, nếu không thì chuyển lại như cũ (`web/src/audio/early-preview.ts`, `server/src/tutor/session/early_stt.py`). Mỗi lúc chỉ một phần gửi trước được xử lý trên cả máy Mac, và không bao giờ chen trước câu thật của học viên khác. Nhật ký ghi `stt.ahead`, `early=true` ở dòng `stt`, và `wait ms=… ahead=1|0`: thời gian học viên chờ từ lúc ngừng nói tới khi nghe Emma. Tắt bằng `TUTOR_EARLY_STT=false`.
- **Tiếng Emma cũng đi kênh trực tiếp.** Khi kênh WebRTC đang mở, mỗi đoạn tiếng Emma được gửi qua cả kênh trực tiếp lẫn socket; máy học viên phát bản tới trước, mỗi đoạn một lần, đúng thứ tự trong lượt (`web/src/ws/audio-order.ts`; thiếu đoạn quá 1,5 s thì phát tiếp, không bao giờ kẹt lượt). Kênh đóng thì bản socket vẫn tới, không mất gì. Mã hoá của kênh chạy chung luồng với các buổi học, nên chỉ gửi bản thứ hai khi có tối đa `TUTOR_DIRECT_DOWN_MAX_LESSONS` (mặc định 1) buổi đang học; tắt hẳn bằng `TUTOR_DIRECT_DOWN=false`. `data/server.log` ghi `direct.down` (số đoạn gửi, bỏ qua, thời gian gửi) và `direct.offer` (loại địa chỉ máy Mac có: thiếu `srflx` thì máy ở xa không nối thẳng được); báo cáo micro trong nhật ký có `direct=ice:…,local:…,remote:…` khi kênh không mở được.
- **An toàn của đường trực tiếp.** Chỉ mời sau khi kết nối đã qua Cloudflare Access và token của app; kênh WebRTC luôn mã hoá (DTLS), vân tay trao qua kênh đã xác thực; mọi tin qua kênh chịu đúng các kiểm tra như socket. **Không địa chỉ công khai nào của hai bên được đưa cho bên kia**: lời mời và câu trả lời chỉ giữ địa chỉ mạng nhà (IP nội bộ, IPv6 link-local/ULA, tên `.local`) và địa chỉ máy chuyển tiếp TURN (`direct_link.py::private_or_relay`), nên IP của Mac vẫn được giấu như qua Cloudflare Tunnel. Hàng đợi tin qua kênh tối đa 64; tràn thì đóng kênh và không mời lại kết nối đó.
- **Đường trực tiếp cho học viên ở xa (TURN).** Thứ tự: nối thẳng qua Internet → socket qua Cloudflare Tunnel → máy chuyển tiếp TURN của Cloudflare Realtime (miễn phí 1.000 GB/tháng, sau đó 0,05 USD/GB). TURN chỉ được mời khi socket đã chậm (một bản ghi quá 2 s chưa tới) mà kênh trực tiếp chưa mở; mỗi kết nối một lần (`TUTOR_TURN_WHEN=socket_slow`; `always` thì luôn kèm TURN). Cần khoá TURN trong `.env`: `TUTOR_TURN_KEY_ID`, `TUTOR_TURN_KEY_TOKEN` (khoá chỉ nằm trên Mac; máy học viên nhận mã ngắn hạn `TUTOR_TURN_TTL_S`, mặc định 1 giờ). Không có khoá: đường trực tiếp chỉ chạy trong mạng nhà như trước.
- **Rớt mạng giữa buổi thì buổi học chờ.** Server giữ buổi 90 giây (`TUTOR_RECONNECT_GRACE_S`, 0 = kết thúc ngay như trước); thiết bị tự nối lại, xin đúng buổi đó (`hello.resume`), Emma chào lại một câu và học tiếp với cùng phiên Claude (`server/src/tutor/session/parking.py`). Trong lúc chờ, buổi vẫn được tính là đang học (`/health`, giới hạn số buổi), nên deploy không cắt ngang. Quá 90 giây: buổi được lưu như thường, nhiệm vụ chưa đạt thì "không tính" chứ không bị trừ XP như bỏ dở. Tải lại trang thì buổi đang chờ kết thúc ngay.
- **Câu cố định đọc một lần.** Lời chào, "Are you still there?", lời tạm biệt được giữ lại bản đọc (tối đa 64 câu, trong bộ nhớ, `tts/phrase_cache.py`); lời của Claude không bao giờ được giữ.
- **Khi nào Emma được nói (câu từ 4 từ trở lên).** Với học viên của app, điểm Smart Turn gần như không phân biệt câu đã xong với câu đang ngập ngừng (nhật ký 01–03/12, 352 câu: 8% nói tiếp sau điểm dưới 0,1, 5% sau điểm trên 0,8). Nên câu từ 4 từ trở lên, không kết bằng chữ dở dang, được coi là xong từ điểm 0,30 (`TUTOR_NORMAL_TURN_THRESHOLD`), và điểm thấp hơn chỉ chờ thêm 0,6 s (`TUTOR_LOW_SCORE_WAIT_S`, vẫn dài hơn cho người quen ngừng lâu). Học viên nói tiếp sau đó vẫn được gộp: câu trả lời đang soạn bị huỷ và hỏi lại với cả câu. Câu ≤ 3 từ và câu dở dang giữ quy tắc cũ. Đặt 0.65 và 1.2 để quay lại như trước; `latency_report.py` in số lần huỷ và nói chen trên 100 câu trả lời để theo dõi (mốc trước khi đổi: 8,6 và 6,3).
- **Báo cáo tốc độ:** `python3 scripts/latency_report.py [--lessons 50]` in số trung vị và 10% chậm nhất của từng khâu (chờ, gửi lên, chuyển chữ, Claude, đọc câu đầu, tiếng tới máy học viên, cỡ âm thanh), tách theo đường `direct`/`socket`.
- **Đường gửi trực tiếp (WebRTC).** Trang web và bước bắt tay vẫn qua Cloudflare, nhưng những gì thiết bị gửi lên (tiếng nói, ảnh camera, tin nhắn điều khiển) đi thẳng tới máy Mac qua một kênh WebRTC, không qua Cloudflare: mạng Viettel mất 20-40% gói tin trên tuyến tới Cloudflare (đo 2026-12-02), làm mỗi câu nói mất 6-27 giây mới tới server. Kênh không mở được thì mọi thứ tự đi qua socket như cũ. Nhật ký buổi học ghi đường đang dùng (`link=direct:host/v4`, `link=socket`) và mỗi bản ghi âm tới bằng đường nào (`via=`). Tắt bằng `TUTOR_DIRECT_LINK=false`; máy chủ dò địa chỉ công khai đặt ở `TUTOR_STUN_SERVERS`.

## Lượt nói: Emma chờ bạn nói hết ý

- **Thời gian chờ theo nhịp của bạn.** Emma đo những lúc bạn ngừng giữa một ý trong buổi học và chờ lâu hơn nếu bạn hay ngừng lâu (tối đa 4 giây im lặng). Câu dừng ở "and, because, the…" hay ở tiếng ngập ngừng "um, uh, à, ờ" được coi là chưa xong. Emma không bao giờ trả lời khi bạn đang nói dở (`server/src/tutor/session/patience.py`).
- **Chưa chắc bạn nói xong thì ra hiệu đang nghe.** Emma nghiêng người lắng nghe và hiện "Emma đang chờ bạn nói tiếp…". Nếu câu rõ ràng còn dở mà bạn vẫn im, Emma nói một tiếng ngắn ("Go on.", "Take your time.") mà không gọi Claude. Im thêm 2 giây nữa thì Emma chỉ gợi bạn nói tiếp trong khoảng 8 từ, không sửa lỗi, không hỏi câu mới.
- **Nói tiếp ngay khi Emma vừa đáp** (trong 1,5 giây đầu): Emma dừng lại và trả lời cả câu đầy đủ của bạn.
- **Nút "Đợi đã"**: Emma không trả lời và không nhắc cho tới khi bạn nói tiếp, bấm lại, hoặc sau 30 giây. Không có trong bài thi.

## Trí nhớ, chấm điểm, game

- **Trí nhớ.** Emma nhớ tên, nghề, sở thích, những điều bạn kể (tự ghi chú), nhận xét buổi trước và lỗi hay lặp lại. Đầu buổi Emma nhắc một điều cần luyện từ buổi trước.
- **Chấm điểm một buổi.** Sau mỗi buổi (từ 3 lượt nói và 1,5 phút trở lên) app gọi Claude **thêm một lần**. Claude ước lượng **trình độ tuyệt đối** (A1…C1) của từng kỹ năng trong buổi đó (không còn chấm "so với trình độ hiện tại"), kèm một câu bằng chứng. Phần còn lại là số đo trên máy. Chấm lỗi thì vẫn có số đo và nút "Chấm lại"; khi mở lại app, buổi chưa chấm sẽ được chấm bù. Điểm chỉ phản ánh những gì buổi học thể hiện: **nói càng ít thì trần điểm càng thấp** (20 giây tối đa khoảng 25 điểm, từ 3 phút không giới hạn), tỉ lệ thời gian học viên nói là một phần của điểm Nói, và lượt nào mở khung chat thì phần Nghe được tính như đọc (30 điểm). Báo cáo ghi rõ lý do khi điểm bị kéo xuống (`server/src/tutor/learner/scoring.py`).
- **Nhiệm vụ.** Tám loại: Trò chuyện, Đóng vai, Nghe kể chuyện, Nói theo, Đoán từ, Phản xạ nhanh, Kể theo tranh, Hỏi lại cho rõ. Trước mỗi nhiệm vụ app hiện cách chơi, **điều kiện đạt ở trình độ của bạn** và XP được, mất; bấm "Bắt đầu" mới vào học. Emma báo kết quả từng vòng, app tự tính điểm. Trong trò có câu trả lời ngắn, app báo trước cho bộ nhận dạng giọng nói từ đang chờ, để một tiếng "Went!" không bị coi là tạp âm.
- **Giám khảo AI kiểm tra lại mọi vòng.** Trong lúc chơi Emma chấm nhanh từng vòng (đúng/sai); sau buổi học, lần chấm của Claude (vai giám khảo khắt khe, không thêm lượt gọi) đọc lại cả bản ghi và cho kết luận riêng cho từng vòng: kết quả cuối theo giám khảo. Câu hỏi nhanh phải đúng ý **và** đúng ngữ pháp (đúng ý mà sai ngữ pháp: 4/10); kể tiếp truyện chấm theo chất lượng chứ không theo số từ; vòng không có kết luận thì tính sai. Lượt trả lời khi khung chat đang mở được đánh dấu `[read]` để giám khảo không tính là nghe. Bài nói theo: câu bị bỏ qua (không hỏi lại mà Emma chuyển câu) tính 0 điểm.
- **Trò chuyện và đóng vai** không chỉ cần đủ lượt: câu trả lời trung bình đủ dài (A1 3 từ, A2 5, B1 7, B2 10), khả năng tương tác tới trình độ của nhiệm vụ, và giám khảo xác nhận đã đạt mục tiêu.
- **Bài thi lên giai đoạn và thi cuối khoá**: ngoài điểm trung bình từ 70, **mỗi kỹ năng phải từ 55** (một kỹ năng giỏi không bù cho kỹ năng yếu). Ước lượng giám khảo không chắc thì tính thấp hơn (tối đa 0,4 bậc); các câu hỏi nghe hiểu trong bài thi được tính vào kỹ năng Nghe; giám khảo không được biết bài thi nhắm tới trình độ nào. Bài xếp lớp chỉ được tin như một thử thách, và xếp thấp hơn tối đa nửa bậc khi giám khảo không chắc.
- **Chấm phát âm.** Khi Emma nhờ bạn nói một từ hay một câu (mọi câu "Say: …" trong bài Nói theo, và **mỗi lần Emma sửa câu rồi nhờ bạn nói lại** trong lúc trò chuyện: "Say it like this: …", "Try this: …", "Can you say "…" for me?"; app tự đọc câu đó từ lời Emma, `server/src/tutor/learner/practice.py`), một model nhận dạng âm vị chạy trên máy so từng âm bạn phát ra với câu đó. Trên màn hình gọi hiện thẻ kết quả: câu được tô theo từng từ, % âm rõ, một âm nên luyện lại và mẹo đặt lưỡi, môi. Emma nhận cùng kết quả trước khi trả lời nên sửa đúng âm đó, cho thử lại tối đa hai lần rồi đi tiếp. Cần phần này vì Whisper chép theo nghĩa: bạn nói "lefreshing" nó vẫn ghi "refreshing". Kết quả là gợi ý để thử lại, không phải phán quyết: bộ chấm bắt tốt các lỗi sh→s, r→l, th→t, mất âm cuối, i ngắn/dài, nhưng hay sót th→s và có lúc báo nhầm. Lời nói tự do không được chấm âm. **Phát âm được tính vào điểm:** mỗi câu luyện lấy kết quả của **lần nói cuối** (sửa được âm sau khi Emma chỉnh thì điểm lên), thành phần "Phát âm" trong điểm Nói của buổi (20%, chỉ khi buổi có câu luyện) và bằng chứng cho kỹ năng Phát âm; báo cáo liệt kê từng câu (lần đầu → lần cuối, âm còn lệch) và giám khảo AI được biết các số đo này để nhận xét. Tắt bằng `TUTOR_PRONUNCIATION=false` (đỡ ~1,3 GB bộ nhớ). Code: `server/src/tutor/audio/pronunciation.py`, `pron_feedback.py`, `pron_engine.py`.
- **Hai sổ.** Điểm số chia làm hai sổ không bao giờ trộn vào nhau: **Năng lực** (bạn làm được gì) và **Nỗ lực** (bạn đã làm bao nhiêu). Xem mục dưới.

## Năng lực và nỗ lực

**Năng lực** là sáu kỹ năng, mỗi kỹ năng một điểm 0–600 (mỗi 100 điểm là một mức CEFR, 250 = giữa B1), và một mức chung.

| Kỹ năng | Đo bằng gì |
|---|---|
| Nghe | Câu hỏi sau truyện, ước lượng của Claude; giảm trọng số nếu khung chat đang mở |
| Nói lưu loát | Tốc độ khi đang nói, độ dài mỗi mạch nói giữa hai chỗ ngừng (từ mốc thời gian của Whisper) |
| Ngữ pháp | Ước lượng của Claude trên lời bạn nói; trò Phản xạ nhanh |
| Phát âm | % âm rõ do máy chấm trên câu đọc theo (Claude không nghe được nên không chấm) |
| Từ vựng | Độ đa dạng từ (MTLD), tỉ lệ từ ít gặp, trò Đoán từ |
| Tương tác | Ước lượng của Claude; trò Hỏi lại cho rõ |

- Mỗi lần đo là một **bằng chứng** có trọng số (bài kiểm tra 1,0 · thử thách 0,8 · Claude chấm buổi có nhiệm vụ 0,6 · số đo 0,5 · Claude chấm buổi tự do 0,4). Điểm chỉ dịch một phần về phía bằng chứng, nên một buổi hay không đủ để lên mức mới. Kỹ năng chưa đủ bằng chứng thì chưa hiện số.
- **Suy giảm.** Sau 7 ngày không luyện một kỹ năng, điểm của nó giảm dần, nhiều nhất một mức; luyện càng nhiều thì quên càng chậm (chu kỳ bán rã 21–111 ngày). Khi có kỹ năng đang giảm, nhiệm vụ đầu tiên trong ngày là bài ôn giữ kỹ năng đó.
- **Đỉnh mức.** Điểm một kỹ năng dừng ở x99 cho đến khi rồng lớn thêm một giai đoạn (xem dưới): không kỹ năng nào lên mức mới một mình.
- **Bài xếp lớp** (hồ sơ mới, khoảng 8 phút, +100 XP một lần): không có đạt hay trượt, đo xong thì mỗi kỹ năng có mức khởi đầu, và con rồng bắt đầu ở giai đoạn ứng với trình độ chung. Không làm thì app vẫn tự xếp sau vài buổi.
- Mức chung là trung bình có trọng số, không vượt quá kỹ năng yếu nhất 100 điểm. Trình độ CEFR của hồ sơ đi theo mức chung.

**Nỗ lực** là XP. Trình độ chung được thể hiện bằng **con rồng** của học viên, mỗi mức CEFR một giai đoạn: **Hatchling (A1) → Fledgling (A2) → Flyer (B1) → Soarer (B2) → Legend (C1)**. Mỗi giai đoạn có thanh XP riêng chia 10 Lv ("Flyer · Lv 6/10"): A1 4 400 · A2 6 600 · B1 8 800 · B2 11 000 · C1 13 200 XP. Làm nhiệm vụ vừa lấp thanh XP vừa thêm bằng chứng năng lực. XP chỉ đến từ nhiệm vụ được chấm đạt. Tên giai đoạn nằm ở `web/src/ui/dragon.ts`, hình ở `web/public/dragons/` (vẽ bằng Google Gemini, cắt và tách nền bằng `scripts/spikes/dragon_sheet.py`) (bản đối xứng phía server: `server/src/tutor/learner/dragon.py`); đây là từ duy nhất app dùng để nói "bạn đang ở đâu", mã A1…C1 chỉ là nhãn nhỏ.

**Thi lên giai đoạn mới** là cách duy nhất để rồng lớn lên. Bài thi mở khi thanh XP đã đầy **và** cả sáu kỹ năng đã đo, mỗi kỹ năng từ 70/100 trở lên trong mức hiện tại (vòng đứt nét trên radar). Đây là một bài thi đủ sáu kỹ năng ở mức kế tiếp, khoảng 12 phút, chat khoá, không gợi ý; đạt từ 70 điểm.
- Đạt: rồng lớn thêm một giai đoạn, cả sáu kỹ năng mở mức mới, thanh XP mới bắt đầu với 400 XP, nhận huy hiệu của giai đoạn đó.
- Trượt: mất 30% thanh XP, chờ 3 ngày và lấp đầy thanh lại. Bỏ dở hoặc đo chưa đủ để chấm: không mất gì, bài vẫn mở.
- Trong khoá học, lên tới giai đoạn của mục tiêu là đạt khoá học (tất toán ngay). Thi cuối khoá cũng là bài thi lên giai đoạn đó.

| Việc | XP |
|---|---|
| Luyện ngắn (Nói theo, Đoán từ, Phản xạ nhanh, Hỏi lại) | +40 |
| Nhiệm vụ chuẩn (Trò chuyện, Nghe kể chuyện, Kể theo tranh) | +70 |
| Nhiệm vụ dài (Đóng vai) | +100 |
| Vượt ngưỡng đạt từ 20 điểm | × 1,25 |
| Đủ ba nhiệm vụ "Hôm nay" | +30 |
| Nhiệm vụ tuần (đủ số ngày cam kết, 2 nhiệm vụ đạt và 4 phút nói cho mỗi ngày đó) | +200 |
| Nói tự do không có nhiệm vụ | 1 XP mỗi 20 giây bạn nói, tối đa 30 mỗi ngày |
| Hoàn thành mà chưa đạt (làm đủ số vòng và thiếu dưới 20 điểm; hoặc nói đủ lượt nhưng chưa đạt mục tiêu) | +50% XP của nhiệm vụ, một lần cho mỗi nhiệm vụ; nhiệm vụ vẫn mở để làm lại cho đạt |
| Nhiệm vụ không đạt / bỏ dở | −30% / −50% XP của nhiệm vụ đó, chỉ lần đầu của mỗi nhiệm vụ |
| Emma hỏi chưa đủ số vòng dù bạn đã trả lời đủ | "Chưa tính": không cộng, không trừ, không mất lượt |
| Làm lại nhiệm vụ không đạt | bao nhiêu lần cũng được, trong ngày của nhiệm vụ: đạt thì nhận XP của nhiệm vụ, phần đã trừ của lần trượt đầu không hoàn; trượt hay bỏ dở thêm không bị trừ nữa |
| Tuần học thiếu so với cam kết | −40 mỗi ngày thiếu, −100 vì hụt nhiệm vụ tuần |

- **Càng giỏi càng khó.** Điều kiện đạt lấy theo mức của kỹ năng mà nhiệm vụ luyện, còn XP thì giữ nguyên. Ví dụ Nói theo: A1 là 6 câu tối đa 5 từ, đạt từ 60% âm rõ; B2 là 8 câu tối đa 16 từ, đạt từ 75%. Bảng đầy đủ ở `server/src/tutor/learner/criteria.py`.
- **Chấm theo số vòng nhiệm vụ yêu cầu.** Nhiệm vụ 6 vòng thì tính 6 vòng tốt nhất trong 8 vòng đầu (thừa tối đa 2 vòng để gỡ một vòng hỏng); vòng chơi thêm sau đó không kéo điểm xuống. Bài thi vẫn tính mọi vòng, và năng lực vẫn đo trên mọi vòng.
- Lần thứ ba trong ngày của cùng một loại nhiệm vụ chỉ còn nửa XP. Nghe kể chuyện từ A2 trở lên mà mở khung chat thì còn nửa XP.
- **Chống cày.** XP nhiệm vụ mỗi ngày tính đủ tới 250, một nửa tới 400, sau đó 0 (thưởng bộ ba, nhiệm vụ tuần và các khoản trừ không bị trần). Học tiếp vẫn được và vẫn tính năng lực; chỉ thanh XP dừng. Nhiệm vụ giao tiếp (Trò chuyện 70, Đóng vai 100) cho nhiều XP hơn bài luyện ngắn (40).
- XP mất có thể làm tụt Lv, nhưng rồng không bao giờ nhỏ lại. Thanh đầy vẫn giữ thêm tới 30% làm **XP dự trữ**: khoản trừ lấy từ dự trữ trước, và khi thi lên giai đoạn mới đạt thì dự trữ được mang sang thanh mới. Quá mức đó XP thêm không tính nữa: lúc đó việc cần làm là đưa kỹ năng tới ngưỡng rồi thi. Khi rồng lên một giai đoạn, kỹ năng nào còn xếp ở mức thấp hơn cũng được mở mức đó, để không kỹ năng nào kẹt dưới ngưỡng thi.
- XP kiếm theo luật cũ được đặt lên thanh của giai đoạn hiện tại (một dòng "chuyển đổi" trong sổ).
- Con số nằm trong `server/src/tutor/learner/effort.py` và `checkpoint.py`; chạy thử năm kiểu học viên: `cd server && uv run --no-env-file python ../scripts/spikes/xp_sim.py`; xem tỉ lệ đạt thật theo loại nhiệm vụ và mức, từng tuần: `uv run --no-env-file python ../scripts/spikes/mission_stats.py` (chỉ đọc database, không in tên học viên). Học đều 5 ngày/tuần (3 nhiệm vụ/ngày) được khoảng 1 260 XP/tuần, đầy thanh A1 sau 4 tuần; cày 10 bài luyện ngắn mỗi ngày chỉ được 33 XP mỗi nhiệm vụ (học đều: 84).

## Credit và khoá học

1 credit = 1 000 đ. Trong giai đoạn dùng thử, mỗi hồ sơ được tặng **20 000 credit**. Không có tiền thật nào đi qua app.

- **Đăng ký khoá học:** chọn mục tiêu (giai đoạn rồng, ví dụ Soarer · B2), số tháng và số ngày học mỗi tuần. Học phí mỗi tháng: A2 1 200 · B1 1 500 · B2 1 800 · C1 2 200 credit. Học phí chuyển từ ví vào **quỹ của khoá**; trong lúc khoá chạy, mục tiêu trong Cài đặt bị khoá theo khoá học.
- **Trong khoá:** mỗi buổi có nói trừ 10 credit phí dùng AI (tối đa 4 buổi tính phí mỗi ngày). Không có khoá thì phí này trừ thẳng vào ví.
- **Thi cuối khoá:** mở trong 14 ngày cuối (hoặc sớm hơn khi mức chung đã tới mục tiêu). Đủ sáu kỹ năng ở mức mục tiêu, đạt từ 70 điểm. Lên tới giai đoạn mục tiêu trước đó cũng là đạt khoá. Trượt thì thi lại sau 3 ngày, mất 10% học phí, chỉ một lần. Gia hạn được một lần: chọn số ngày hoặc ngày kết thúc mới, muộn nhất một tháng sau ngày kết thúc, mất 10% học phí dù gia hạn bao nhiêu ngày.
- **Tất toán:** đạt thì phần còn lại của quỹ được hoàn về ví, sau khi giữ 10% phí hệ thống, theo tỉ lệ nhiệm vụ đã đạt (đủ khi đạt 2 nhiệm vụ cho mỗi ngày học đã cam kết; nhiệm vụ thứ ba trong ngày là phần thưởng thêm) và điểm thi (0,8 khi vừa đạt, đủ khi từ 90 điểm). Trượt cả hai lần nhưng trên 50 điểm: hoàn 40% học phí, không vượt số còn trong quỹ. Bỏ cuộc, không thi, hoặc hết hạn: không hoàn. Bảng tất toán liệt kê từng khoản, không bao giờ âm.
- Con số nằm trong `server/src/tutor/learner/tuition.py`.

### Trước khi nhận tiền thật

Những thứ dưới đây **chưa có**, và phải có trước khi con số trên gắn với tiền:

- **Máy chủ tin cậy.** Điểm đang được tính và lưu trên máy học viên, trong một file SQLite mà ai cũng sửa được.
- **Chống gian lận.** Chưa có nhận diện giọng nói (người khác nói hộ), chưa phát hiện tiếng phát lại từ loa, và việc khoá chat khi thi do chính trình duyệt của học viên thực hiện.
- **Độ tin cậy của phép đo.** Bộ chấm âm có sót và có báo nhầm; Whisper đôi khi sửa hộ ngữ pháp; Claude chấm có dao động giữa các lần. Cần quy trình khiếu nại và chấm lại do người thật quyết định.
- **Pháp lý.** Nhận cọc, hoàn tiền và điều khoản mất tiền cần luật sư ở nơi bạn kinh doanh xem xét.
- **Tài khoản Claude.** App đang chạy bằng gói Claude cá nhân, chỉ hợp để dùng thử trong gia đình. Bán cho người khác thì phải chuyển sang API key trả theo lượng dùng.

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

## Ghi chú trong trang quản trị và mã nguồn

Ghi chú (#số trong tab Góp ý) được nối với các commit:

- **Commit ghi tên ghi chú nó sửa** trên một dòng riêng của message: `Ghi chú: #32 #33`. Lần `make start` tiếp theo, các ghi chú đó thành **Xong**, kèm commit (bấm vào mở trên GitHub) và ngày sửa.
- **Commit không ghi tên ghi chú nào:** lúc khởi động, Claude được hỏi một lần cho cả loạt commit mới xem chúng có thể đã sửa ghi chú nào. Ghi chú đó hiện "Có thể đã xong" kèm lý do, chờ bạn bấm "Đúng, xong rồi" hoặc "Không phải". Lần khởi động đầu tiên chỉ ghi nhận lịch sử, không hỏi Claude.
- **Tái diễn:** một ghi chú đã Xong mà sau ngày sửa lại có ghi chú mới cùng loại và cùng khu vực (bộ chấm tự tạo sau mỗi buổi) thì được gắn nhãn "Tái diễn", và nhóm của nó đếm số lần tái diễn. Khu vực do bộ chấm tự đặt tên nên hai ghi chú cùng một chuyện mà khác tên khu vực sẽ không được nối với nhau.

Chỉ chạy với cơ sở dữ liệu thật (`data/tutor.db`), không chạy trong kiểm thử hay app giả (`server/src/tutor/learner/code_links.py`).

## Emma chờ ai, và khi nào tự đóng buổi học

Bên phải đầu Emma có một đám mây cho biết cô đang làm gì và bạn làm được gì: đang nói, đang nghĩ, đến lượt bạn, đang nghe bạn, chờ bạn nghĩ ("Đợi đã"), "Sẵn sàng chưa?", "Bạn còn đó không?", "Hẹn gặp lại!". Đám mây hiện cả khi khung chat đóng và trên điện thoại; nó chỉ nêu trạng thái, không hiện lời của bài học (`web/src/ui/head-cue.ts`).

Buổi học mở đầu bằng câu có sẵn "Hi …! Are you ready to start?". Claude chưa được hỏi gì cho tới khi học viên trả lời (nói gì cũng được, hoặc bấm Gợi ý); lúc đó Emma mới chào theo hồ sơ và vào bài. Không ai trả lời sau 15 giây: Emma hỏi lại một lần, chờ thêm 30 giây rồi chào "we will meet again later" và buổi học tự đóng, không tốn token nào. Nhiệm vụ của buổi như vậy không bị tính là bỏ cuộc (dưới 2 phút và chưa nói câu nào).

Giữa buổi mà học viên im lặng: sau 10 giây Emma gợi ý bằng câu hỏi dễ hơn (Claude), 10 giây nữa cô hỏi "Are you still there?" (câu có sẵn), thêm 30 giây thì chào và buổi học tự đóng, được lưu và chấm như khi bấm dừng. Nút "Đợi đã" tạm ngừng việc này. Chỉnh bằng `TUTOR_READY_CHECK`, `TUTOR_READY_WAIT_S`, `TUTOR_SILENCE_NUDGE_S`, `TUTOR_LEAVE_AFTER_S`.

## Tiết kiệm token

Camera: Emma luôn biết bạn có ngồi trước máy và có nhìn màn hình không (MediaPipe tính ngay trên máy, khoảng 20 token/lượt). Ảnh thật (448×336, ~290 token và nằm lại trong lịch sử của buổi) chỉ gửi khi: chào đầu buổi, bạn nhờ nhìn ("look at this", "what is this?", "nhìn này"), Emma tự xin nhìn, hoặc cảnh đổi rõ (cách ảnh trước ít nhất 5 lượt); tối đa 8 ảnh/buổi. Các từ thường ngày như "this", "that", "here" không gửi ảnh. Chỉnh bằng `TUTOR_CAMERA_MODE=off|eco|rich`, `TUTOR_MAX_FRAMES_PER_SESSION`, `TUTOR_FRAME_MIN_GAP_TURNS`.

Những gì app làm để mỗi buổi tốn ít token hơn mà không đổi cách dạy (đo ngày 2026-12-03, `server/src/tutor/llm/sdk_env.py`):

- Buổi học ghi cache ở mức 5 phút thay vì 1 giờ, và bỏ dòng đếm token Claude Code tự chèn vào mỗi lượt.
- Chấm điểm và các phân tích của trang quản trị là một lần hỏi, không ghi cache.
- Prompt của Emma chỉ mang luật của loại nhiệm vụ đang học; bài thi mang đủ mọi loại.
- Buổi mà học viên chưa nói câu nào: lời tạm biệt là câu có sẵn, không hỏi Claude. Buổi dưới 5 lượt nói không được Claude chấm (`TUTOR_EVAL_MIN_TURNS`).

Xem token từng buổi (lượt, ảnh, đọc/ghi cache, tiền theo giá API): `python scripts/token_report.py`.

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
| Chấm phát âm một câu (wav2vec2 trên GPU của máy) | 0,1–0,5 s, cộng vào độ trễ của lượt đó |

## Kiểm tra

```bash
make test          # test nhanh (server + web), không cần model
make test-models   # model thật + Claude bằng đăng nhập Keychain, không đọc .env
make lint
cd web && pnpm e2e # Chrome + micro giả, engine giả
```

## Giới hạn đã biết

- Whisper có xu hướng "sửa hộ" ngữ pháp: bạn nói "I go yesterday" đôi khi được ghi thành "I went yesterday", nên Emma không thấy lỗi để sửa.
- Chấm phát âm chỉ hoạt động trên câu đã biết trước (Emma nhờ đọc); lỗi phát âm trong lời nói tự do vẫn không được phát hiện. Bộ chấm được huấn luyện trên giọng bản ngữ nên có sót và có báo nhầm.
- **Trọng âm và ngữ điệu chưa được chấm.** Khảo sát trên giọng máy (2026-12-01): đoán trọng âm từ (REcord / reCORD) đúng 51–87% tuỳ giọng và cách đo, câu hỏi lên giọng đúng 95% với giọng macOS nhưng 50% với Kokoro. Chưa đạt ngưỡng 80% ổn định nên kỹ năng Phát âm hiện chỉ dựa trên âm đúng hay sai.

## Chưa kiểm chứng

Cử chỉ của Emma mới được kiểm bằng ảnh chụp và số đo từng khung hình; cảm giác "giống người" cần bạn xem trực tiếp.

Khử tiếng vọng khi dùng **loa ngoài** cần người thật thử: nói chen khi Emma đang nói, và để Emma nói một lúc khi bạn im lặng (Emma không được tự ngắt lời mình). Nếu Emma hay tự ngắt, hãy đeo tai nghe.

## Giấy phép thành phần

Kokoro-82M và VieNeu-TTS v3 Turbo: Apache-2.0. wav2vec2-lv-60-espeak-cv-ft (chấm phát âm): Apache-2.0; espeak-ng và phonemizer (chuyển chữ thành âm vị): GPL-3.0. Smart Turn: BSD-2. Whisper: MIT. HeadAudio, web-noise-suppressor: MIT. MediaPipe: Apache-2.0. Live2D: nhân vật mẫu Mao/Haru/Hiyori và ảnh lớp học theo Live2D Free Material License, khung Cubism Web theo Live2D Open Software License, lõi Cubism là "Redistributable Code" theo Live2D Proprietary Software License; miễn phí cho cá nhân và doanh nghiệp nhỏ (doanh thu dưới 10 triệu yên/năm), khi đăng nội dung lên mạng cần ghi "This content uses sample data owned and copyrighted by Live2D Inc.". Ảnh `web/public/emma.jpg` là ảnh chụp nhân vật mẫu Mao: This content uses sample data owned and copyrighted by Live2D Inc. untitled-pixi-live2d-engine, PixiJS: MIT. Ảnh nền dựng từ ảnh 360° CC0 của Poly Haven (`scripts/make_background.py`). Dùng cá nhân, không phân phối lại.
