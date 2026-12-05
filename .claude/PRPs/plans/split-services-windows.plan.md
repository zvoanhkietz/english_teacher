# Việc còn lại trên máy Windows: kiểm nhánh `feat/split-services` rồi chuyển bản thật

Phần code đã xong và đã kiểm trên Mac (`.claude/PRPs/reports/split-services-report.md`). File này là
phần chưa làm: mọi thứ cần máy Windows có GPU. Làm lúc không ai học. Lệnh là PowerShell.

Bản thật: `C:\emma\english` (nhánh `main`), trạng thái deploy ở `C:\emma`.
Bản thử: `C:\emma-next\english` (nhánh `feat/split-services`), project compose `emma-next`, cổng 8788,
volume và image riêng (`emma-next_*`, `emma-next-app`…). Không đụng dữ liệu thật.

## Chưa kiểm được trên Mac (lý do phải làm các bước dưới)

- Image `speech` chưa từng được build hay chạy (cần Linux x86_64 có GPU).
- `scripts\windows\emma-deploy.ps1` mới chạy trên PowerShell 7 với lệnh `docker` giả; chưa chạy trên
  PowerShell 5.1 và Docker thật.
- Độ trễ mỗi lượt và bộ nhớ GPU khi model nằm ở container riêng.

## 1. Dựng bản thử

```powershell
New-Item -ItemType File C:\emma\deploy.paused                      # script deploy đứng yên
cd C:\emma\english
docker compose -f compose.emma.yaml stop app                       # nhả GPU: card không chứa nổi hai bộ model
# học viên vào lúc này thấy trang nghỉ (Caddy thật vẫn chạy)

git clone -c core.autocrlf=false -b feat/split-services https://github.com/zvoanhkietz/english_teacher.git C:\emma-next\english
cd C:\emma-next\english
Copy-Item C:\emma\english\.env .env
notepad .env        # sửa một dòng, xem ngay dưới
$env:EMMA_PORT = '8788'
docker compose -p emma-next -f compose.emma.yaml up -d --build
docker compose -p emma-next -f compose.emma.yaml logs -f speech    # chờ dòng speech.ready
```

Trong `.env` của **bản thử**: socket buổi học chỉ nhận trang từ các địa chỉ trong
`TUTOR_ALLOWED_ORIGINS`, mà cổng 8788 không có trong danh sách mặc định. Nếu đã có dòng
`TUTOR_ALLOWED_ORIGINS=[...]` thì thêm `"http://localhost:8788"` vào trong ngoặc; nếu chưa có thì thêm dòng:

```
TUTOR_ALLOWED_ORIGINS=["http://localhost:8788","http://127.0.0.1:8788"]
```

Lưu ý:
- Lần build đầu lâu (image `speech` cài torch, MLX…). Lần chạy đầu `speech` tải lại toàn bộ model
  (~4,5 GB) vào volume riêng của bản thử.
- Database của bản thử trống: phải tạo hồ sơ rồi mới học được. Biến `TUTOR_LIVE_NEEDS_COURSE=false`
  trong `.env` bản thử có thể giúp vào thẳng buổi học (chưa thử).
- Không bật profile `tunnel` ở bản thử.

- [ ] `docker compose -p emma-next -f compose.emma.yaml ps`: `caddy`, `speech`, `app` đang chạy; `web` đã thoát với mã 0
- [ ] `speech` build được và lên tới `speech.ready` (nếu hỏng: chép 30 dòng log cuối, đây là chỗ chưa từng chạy)
- [ ] `curl.exe http://localhost:8788/health` trả `{"status":"ok","lessons":0,"speech":"ok"}`

## 2. Bảng kiểm ở `http://localhost:8788`

Viết tắt: `$c = 'docker','compose','-p','emma-next','-f','compose.emma.yaml'` thì gõ `& $c[0] $c[1..5] ps`,
hoặc gõ đủ lệnh.

- [ ] Học một buổi: Emma nghe đúng, giọng Anh và giọng Việt ra tiếng, ngắt lời được, chấm phát âm có điểm
- [ ] `nvidia-smi` trong lúc học: VRAM không vượt mức cũ (~4,9 GB, 05/12/2026)
- [ ] Độ trễ: `docker compose -p emma-next -f compose.emma.yaml exec app tail -n 200 /app/data/server.log`,
      so `stt_ms` và thời gian tới tiếng đầu tiên của Emma với một buổi ở bản thật; chênh ≤ 10 ms là đạt
- [ ] `docker compose -p emma-next -f compose.emma.yaml restart app` lúc đang mở trang chủ: trang không báo
      lỗi, bấm tiếp được sau ≤ 10 s
- [ ] `docker compose -p emma-next -f compose.emma.yaml restart speech`: trang chủ, bảng điểm, trang quản
      trị vẫn chạy; bấm học thấy "Emma đang khởi động lại"; khoảng một phút sau học được
- [ ] `docker compose -p emma-next -f compose.emma.yaml stop app`, mở lại trang: sau ~10 s hiện trang nghỉ;
      `start app`: trang nghỉ tự vào lại

## 3. Script deploy trên PowerShell 5.1 (chỉ đọc, không đổi gì)

Chạy trong bản thử. `-DryRun` chỉ hỏi git, Docker và `/health` của bản thật rồi in ra nó *sẽ* làm gì.
Trạng thái của nó nằm ở `C:\emma-next`, không phải `C:\emma`.

```powershell
cd C:\emma-next\english
$ps = 'powershell','-NoProfile','-ExecutionPolicy','Bypass','-File','scripts\windows\emma-deploy.ps1','-Branch','feat/split-services','-DryRun'

git rev-parse HEAD~1 | Set-Content -Encoding ASCII C:\emma-next\deploy.ok
& $ps[0] $ps[1..8]     # lần A

git rev-parse HEAD~2 | Set-Content -Encoding ASCII C:\emma-next\deploy.ok
& $ps[0] $ps[1..8]     # lần B

Remove-Item C:\emma-next\deploy.ok
```

- [ ] Không có chữ đỏ (lỗi cú pháp hay `PropertyNotFound` là lỗi tương thích 5.1: chép lại nguyên văn)
- [ ] Lần A (commit cuối chỉ đổi file trong `.claude/`): chỉ kể những phần của **bản thật** đang không
      chạy, ví dụ `...: speech, app (web, caddy untouched)`; không được kể đủ bốn phần
- [ ] Lần B (commit trước đó đổi `compose.emma.yaml`): `...: web, speech, caddy, app`

Nếu sau này có thêm commit trên nhánh thì `HEAD~1`, `HEAD~2` không còn đúng hai commit đó; khi ấy lấy
mã commit từ `git log --oneline -5`.

## 4. Dọn bản thử, bật lại bản thật

```powershell
cd C:\emma-next\english
docker compose -p emma-next -f compose.emma.yaml down -v           # -v chỉ xoá volume của emma-next
cd C:\emma\english
docker compose -f compose.emma.yaml start app                      # KHÔNG thêm -v ở đây, không down
curl.exe http://localhost:8787/health
# bảng kiểm chưa đạt thì: Remove-Item C:\emma\deploy.paused  (bản thật chạy như cũ), báo lại lỗi
```

- [ ] Bản thật trả lời `/health`, vào học được như trước

## 5. Chuyển bản thật (khi mục 1-3 đạt)

Ngay sau khi `main` đổi, cái chạy trên máy vẫn là script deploy **cũ**. Nó cho `speech` nạp model trong
lúc app cũ còn giữ model trên card 8 GB, và nếu hỏng thì quay về mà không dừng `speech`. Thứ tự dưới đây
để script **mới** làm lần chuyển (nó chờ hết buổi học, dừng app cũ trước, quay về sạch):

```powershell
# 1. deploy.paused vẫn còn (tạo ở mục 1). Nếu đã xoá: New-Item -ItemType File C:\emma\deploy.paused
# 2. merge nhánh vào main và push (trên Mac hoặc GitHub)
cd C:\emma\english
git pull --ff-only                                                 # 3. script mới đã nằm trên đĩa
Remove-Item C:\emma\deploy.paused                                  # 4. lần chạy kế tiếp (≤ 3 phút) là script mới
Get-Content C:\emma\deploy.log -Tail 20 -Wait
```

- [ ] `deploy.log` có dòng `starting ... : web, speech, caddy, app`, rồi `stopping it before the speech service loads them`, rồi `ok: ... is running`
- [ ] `docker compose -f compose.emma.yaml ps`: bốn phần như ở bản thử; `http://localhost:8787` và tên miền vào học được
- [ ] Dữ liệu còn nguyên (số hồ sơ, lịch sử buổi học): volume `emma_emma-data` được dùng lại

Lần đầu `speech` kiểm lại model với Hugging Face (chỉ tải cái thiếu); trong lúc đó trang chủ chạy, bấm
học thấy "Emma đang khởi động lại".

**Quay về nếu hỏng:** script tự quay về bố cục cũ và ghi `rolled back` trong `deploy.log`. Nếu thấy
`ROLLBACK FAILED`: `docker stop emma-speech-1`, rồi `docker compose -f compose.emma.yaml up -d --build`
trong `C:\emma\english`. Muốn bỏ hẳn: `git revert` commit merge trên `main` rồi push.

## 6. Sau khi chuyển: xem đúng là chỉ phần đổi mới khởi động lại

- [ ] Sửa một chữ trong `web/`, push `main`: `deploy.log` ghi `web (speech, caddy, app untouched)`;
      `docker compose -f compose.emma.yaml ps` không phần nào có thời gian chạy mới; tải lại trang thấy chữ mới
- [ ] Sửa một prompt, push `main`: chỉ `app` có thời gian chạy mới; model không nạp lại
- [ ] Push một commit chỉ đổi README: `deploy.log` ghi `nothing to restart`

## Biết trước, chưa sửa

- `/health` trả lời chậm quá 5 s bị script coi là "không có buổi học" (có từ trước khi tách).
- Xong hết thì chuyển file này vào `.claude/PRPs/plans/completed/`.
