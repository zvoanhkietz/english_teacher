# Plan: Đóng gói Emma vào Docker trên máy Windows (RTX 3070), tự deploy khi `main` đổi

## Summary

Chuyển Emma từ chạy native trên Mac sang chạy **hoàn toàn trong Docker** trên máy Windows có
RTX 3070: app (GPU) + Caddy, cloudflared để dành cho bước tên miền sau. Bước này chỉ nhắm
`http://localhost:8787`. Khi `main` có commit mới, máy tự pull, build lại và chạy bản mới, không
cắt ngang buổi học đang diễn ra, và tự quay về bản cũ nếu bản mới không lên.

Nền là runbook "Chuyển Emma sang Windows" (artifact RTRLGPo85YJyacHgRpyms1), đã sửa theo kết quả
kiểm chứng trên chính máy này ngày 05/12/2026.

## User Story

Là chủ app, tôi muốn Emma chạy trên máy Windows có GPU chỉ bằng Docker, và tự cập nhật khi tôi
push lên `main`, để tôi không phải đứng máy deploy tay mà học viên vẫn không bị ngắt giữa buổi.

## Problem → Solution

Emma chỉ chạy native trên Mac (MLX/Metal), deploy bằng tay `make start` → một image Docker chạy
được trên Linux + CUDA, compose cho localhost, và một tác vụ Windows tự pull + redeploy an toàn.

## Metadata

- **Complexity**: Medium
- **Source PRD**: N/A (runbook artifact RTRLGPo85YJyacHgRpyms1)
- **Branch**: `feat/docker-windows`
- **Estimated Files**: ~11 (4 mới ở gốc/deploy, 2 script PowerShell, 2 server, 1 test, README, .gitattributes)

---

## Kết quả kiểm chứng (05/12/2026, trên máy này)

| Hạng mục | Kết quả |
|---|---|
| Máy | RTX 3070 8 GB, driver 610.88; RAM 31,7 GB; ổ C trống ~140 GB; Docker Desktop 29.9.3 trên WSL2 |
| GPU trong container | `nvidia-smi` trong `nvidia/cuda:12.6.3` thấy RTX 3070 |
| `mlx==0.32.5` trên Linux (như `uv.lock` hiện tại) | **Hỏng**: `ImportError: libmlx.so` → Emma không nghe được |
| `mlx[cpu]` | Chạy, CPU |
| `mlx[cuda12]` / `mlx[cuda13]` | Chạy, **GPU**. torch 2.15 trong lock là cu13x → chọn `cuda13` để dùng chung thư viện |
| torch 2.15 + mlx[cuda13] cùng một venv | Cả hai thấy GPU, không xung đột |
| Whisper large-v3-turbo (mlx, GPU) | ~0,33 s/câu khi nóng, word timestamps đúng |
| Build image thử (Dockerfile runbook + `mlx[cuda13]` + `uv sync --inexact`) | Thành công, ~8 phút, **24 GB** |
| Web build trong image | `copy-vendor.mjs` tải đủ Live2D, mediapipe, nền lớp học; `dist` 140 file |
| Claude CLI | Có sẵn trong `claude_agent_sdk/_bundled/claude` (Claude Code 2.1.332) |
| Khởi động app (DB trống, chưa có token) | `app.ready` sau 57 s, `/health` ok, trang chủ 200 |
| VRAM | Emma ~4,9 GB; Windows ~1,6 GB; còn ~1,5 GB |
| Chấm phát âm | `pron.loaded device=cpu` (code chỉ chọn `mps`/`cpu`) |

Đồ thử còn lại trên máy: image `emma-app:test`, volume `emma-trial-data` (xoá ở Task 8), volume
`emma_hf-cache` (giữ: chứa model đã tải, compose dùng lại).

## Quyết định (mặc định, đổi được trước khi làm)

| # | Quyết định | Mặc định | Lý do |
|---|---|---|---|
| D1 | Cách tự deploy | **Task Scheduler + script PowerShell hỏi GitHub mỗi 3 phút** | Không cần mở cổng, không cần đăng ký runner; repo public cũng an toàn |
| D2 | Thư mục deploy | **Bản clone riêng `C:\emma\english`**, không deploy từ thư mục đang code | Pull vào thư mục đang sửa dở sẽ lỗi hoặc deploy code chưa commit |
| D3 | Dữ liệu | Bắt đầu **DB trống**; có lệnh nhập `tutor.db` + `voices` từ Mac khi sẵn sàng | Tránh hai máy hai DB cùng phục vụ |
| D4 | Chấm phát âm | **Giữ CPU** ở bước này | GPU chỉ còn ~1,5 GB; wav2vec2-large cần ~1,2 GB. Đo VRAM lúc có buổi học thật rồi mới chuyển |
| D5 | cloudflared | Nằm trong compose dưới **profile `tunnel`**, mặc định tắt | Chạy localhost không cần `CF_DOMAIN_TOKEN` |
| D6 | Token Claude | `CLAUDE_CODE_OAUTH_TOKEN` trong `C:\emma\english\.env` (người dùng cung cấp) | App lên được không có token nhưng Emma không trả lời |

---

## Kết quả thực hiện (05/12/2026)

| Task | Kết quả |
|---|---|
| 1 | `mlx[cuda13]` cho Linux x86_64. Khoá bằng `uv` 0.5.20 để `uv.lock` giữ định dạng cũ (uv 0.11 viết lại 2 000 dòng); diff ~70 dòng: thêm `mlx-cuda-13`, marker `platform_system` → `sys_platform` (cùng nghĩa); **không gói nào đổi phiên bản** |
| 2 | `/health` = `{"status":"ok","lessons":N}`; 867/867 test xanh trong container Linux (`TZ=Asia/Ho_Chi_Minh`); ruff, mypy sạch |
| 3 | Image **12,7 GB** (bản thử 24 GB: cache uv nằm trong image, nay là BuildKit cache mount). Lần đầu tải model rồi ghi dấu; khởi động sau **15 s, 0 request Hugging Face** |
| 4 | **Đổi so với plan:** app dùng mạng của Caddy (`network_mode: service:caddy`), không phải ngược lại. Kiểm thật: cách cũ, app khởi động lại một lần là `localhost:8787` chết (Caddy kẹt trong mạng cũ). Thêm `init: true`, `stop_grace_period: 30s`, `admin off` cho Caddy |
| 5 | Thử thật trên bản clone tạm: deploy thường; đang học thì chờ (server `/health` giả `lessons: 1`); commit hỏng → quay về bản cũ trong ~2,5 phút, lần sau bỏ qua; commit sửa → deploy; Caddy tắt → lần 2 tự khởi động lại; chạy bằng tác vụ S4U (credsStore `desktop`) → ok |
| 6 | Script xong; **chưa đăng ký** (chờ merge vào `main`) |
| 7 | `import-mac-data.ps1` thử với DB mẫu: giữ `tutor.db.before-import-<giờ>`, `integrity: ok`, đếm đúng hồ sơ; giữ `deploy.lock` khi chép |
| 8 | README mục "Chạy bằng Docker trên Windows"; đã xoá image/volume thử |

Lỗi tìm thêm khi làm: **container chạy giờ UTC** làm huy hiệu học sớm/đêm/cuối tuần tính sai ngày (`test_badge_tiers` đỏ trong container) → `TZ=Asia/Ho_Chi_Minh` trong image.

Review (agent code-reviewer) và cách xử lý: ghi nhớ commit đã chạy (`deploy.ok`) thay vì so HEAD, để deploy bị ngắt giữa chừng vẫn được làm lại; hỏi lại số buổi học sau build; khởi động lại app khi Emma im 2 lần liên tiếp; import giữ khoá deploy, bản sao lưu có giờ; `deploy.paused` để tạm dừng; `.dockerignore` dùng `**/.env`; lấy hash chỉ từ stdout; khoá chỉ bỏ qua `IOException`; rollback hỏng thì 60 phút mới thử lại. Không cần sửa: `--force-recreate caddy` không khởi động lại app (đã kiểm).

## Hai máy: Mac và Windows

| Cách chạy | Theo plan | Ghi chú |
|---|---|---|
| Windows + Docker (GPU) | Có | Mục tiêu của plan |
| Mac native (`make start`) | **Có, không đổi** | Gói mới chỉ cài trên Linux x86_64; file Docker và script `.ps1` là file mới Mac không dùng; `/health` chỉ thêm trường |
| Mac + Docker | Không | VM Linux của Docker trên Mac không có GPU Metal: Emma chạy CPU, quá chậm; phần GPU NVIDIA trong compose báo lỗi |
| Windows native | Không | MLX trên Windows chỉ CPU |

Quy tắc vận hành: **chỉ một máy phục vụ học viên tại một thời điểm** (mỗi máy một DB riêng).
Mac vẫn là máy phát triển và dự phòng; quay về Mac theo runbook mục "Quay về Mac".

## Mandatory Reading

| Ưu tiên | File | Vì sao |
|---|---|---|
| P0 | `server/pyproject.toml`, `server/uv.lock` | Thêm `mlx[cuda13]` chỉ cho Linux, không đổi gì cho Mac |
| P0 | `server/src/tutor/config.py:11-23,73,102,141` | `PROJECT_ROOT`, `ALLOWED_HOSTS`, đường dẫn `data/` |
| P0 | `server/src/tutor/main.py:206-273,636-642` | lifespan (nạp model, `GitSource(PROJECT_ROOT)`), `/health`, buộc host 127.0.0.1 |
| P0 | `server/src/tutor/session/live.py:23-40` | `LiveLessons.lessons_now()` cho `/health` |
| P1 | `compose.tunnel.yaml`, `deploy/offline.html` | Caddyfile + trang nghỉ dùng lại |
| P1 | `scripts/dev.sh` | Thử nạp model offline trước (`HF_HUB_OFFLINE=1`), lỗi thì online |
| P2 | `server/src/tutor/audio/pron_engine.py:132` | Chỗ đổi sang `cuda` khi làm D4 sau này |

---

## Tasks

### Task 1: `mlx[cuda13]` cho Linux trong dependency

- **Sửa** `server/pyproject.toml`: thêm
  `"mlx[cuda13]>=0.32.5 ; platform_system == 'Linux' and platform_machine == 'x86_64'"`.
  Chỉ máy Linux x86_64 (container trên Windows) nhận gói CUDA; Mac native và Linux ARM (Docker
  trên Mac M-series) không bị đụng tới. Kiểm `mlx-cuda13` có wheel nào; nếu chỉ có x86_64 thì
  marker này là bắt buộc.
- **Khoá lại** bằng `uv lock` (chạy trong container `ghcr.io/astral-sh/uv:0.9` nếu máy không có
  `uv`), rồi kiểm diff `uv.lock`: chỉ thêm `mlx-cuda13` và phụ thuộc của nó với marker Linux;
  các gói Darwin (mlx-metal, torch macOS) **không đổi phiên bản**.
- **Gotcha**: không dùng cách vá tạm `uv pip install` + `uv sync --inexact` của image thử.
- **Validate**: `uv sync --frozen` trong image; `python -c "import mlx.core as mx; print(mx.default_device())"` in `gpu`.

### Task 2: `/health` báo số buổi học đang diễn ra (TDD)

- **Test trước** (`server/tests/integration/test_api.py`): `/health` trả
  `{"status": "ok", "lessons": 0}`; có một buổi đang học thì `lessons == 1`.
- **Sửa** `main.py`: `return {"status": "ok", "lessons": app.state.live.lessons_now()}`.
- **Gotcha**: `/health` không kiểm Host; chỉ lộ một con số, không lộ tên hay hồ sơ.
- **Validate**: `uv run pytest tests/integration/test_api.py -q`.

### Task 3: Image `Dockerfile.emma` + `Dockerfile.emma.dockerignore`

- Theo runbook (Node 22 build web → Python 3.12 slim + uv 0.9), bỏ dòng vá MLX vì Task 1 đã lo.
- `CMD` qua `deploy/docker-entrypoint.sh`: thử `HF_HUB_OFFLINE=1`; nếu tiến trình chết trước khi
  `/health` trả lời thì chạy lại online (giống `scripts/dev.sh`). Tránh ~40 request HF mỗi lần khởi động.
- `HEALTHCHECK` gọi `/health`, `start-period` 15 phút (lần đầu tải model).
- **Gotcha CRLF**: thêm `.gitattributes` với `*.sh text eol=lf`, `Dockerfile* text eol=lf`.
  Working copy trên máy này đang `core.autocrlf=true`.
- **Validate**: `docker compose -f compose.emma.yaml build` thành công.

### Task 4: `compose.emma.yaml`

- `app`: build `Dockerfile.emma`, `env_file: .env`, GPU (`deploy.resources.reservations.devices`),
  volumes `emma-data:/app/data`, `hf-cache:/hf` (khai báo `name: emma_hf-cache` để dùng lại cache
  đã tải), `claude-home:/root/.claude`, `./.git:/app/.git:ro` (cho `GitSource`), port
  `127.0.0.1:8787:80`, alias mạng `web`.
- `caddy`: `network_mode: service:app`, Caddyfile như runbook (ghi lại `Host: localhost:8787`,
  trang nghỉ khi 502/503/504).
- `cloudflared`: `profiles: [tunnel]`, `TUNNEL_TOKEN: ${CF_DOMAIN_TOKEN:-}`; lỗi rõ khi bật profile mà thiếu token.
- Không đặt `TUTOR_TURN_WHEN: always` ở bước localhost.
- **Validate**: `docker compose -f compose.emma.yaml config` không lỗi khi `.env` không có `CF_DOMAIN_TOKEN`.

### Task 5: Script deploy `scripts/windows/emma-deploy.ps1`

Chạy trong `C:\emma\english`, mỗi lần gọi:

1. Lấy khoá `C:\emma\deploy.lock` (đang có lần chạy khác thì thoát).
2. `git fetch origin main`; `HEAD == origin/main` và container `app` đang healthy → thoát.
3. Working tree bẩn → ghi log cảnh báo, thoát (không bao giờ `reset --hard` tự động).
4. `/health.lessons > 0` → ghi log "đang có buổi học, để lần sau", thoát.
5. Nhớ `old = HEAD`; `git merge --ff-only origin/main`; `docker compose build app`.
   Build lỗi → `git reset --hard $old`, log, thoát (container cũ vẫn chạy nguyên).
6. `docker compose up -d app` rồi `up -d --force-recreate caddy`.
7. Chờ `/health` (tối đa 15 phút). Không lên → `git reset --hard $old`, build + up lại bản cũ, log lỗi.
8. Ghi `deploy.log`: thời điểm, `old → new`, thời gian build, kết quả. Xoay log khi > 5 MB.

- Tham số `-DryRun` in ra việc sẽ làm mà không đổi gì.
- **Gotcha**: PowerShell 5.1, không dùng `&&`; kiểm `$LASTEXITCODE` sau mỗi lệnh native.

### Task 6: Đăng ký tác vụ `scripts/windows/install-deploy-task.ps1`

- Tạo Scheduled Task `Emma auto-deploy`: lặp mỗi 3 phút, chạy khi đăng nhập hoặc khởi động,
  "Run whether user is logged on or not", không chạy chồng (`MultipleInstances IgnoreNew`).
- Kèm lệnh gỡ (`-Uninstall`).
- **Gotcha**: Docker Desktop phải tự chạy khi đăng nhập Windows (Settings → General → Start Docker
  Desktop when you sign in); script ghi log rõ khi Docker chưa sẵn sàng.

### Task 7: Bản clone deploy + dữ liệu

- `git clone -c core.autocrlf=false https://github.com/zvoanhkietz/english_teacher.git C:\emma\english`.
- `.env` từ `.env.example` + token người dùng đưa.
- Lần đầu: `docker compose -f compose.emma.yaml up -d --build`.
- Khi muốn dùng dữ liệu thật: lệnh nhập (copy `tutor.db` + `voices` vào volume `emma_emma-data`
  bằng container alpine, như runbook mục 6) và lệnh sao lưu (sqlite `.backup` trong container).

### Task 8: Tài liệu + dọn đồ thử

- README: mục "Chạy bằng Docker trên Windows" (build, chạy, cập nhật, tự deploy, sao lưu, giới hạn).
- `docker rmi emma-app:test`, `docker volume rm emma-trial-data`.

---

## Validation

```powershell
# server
cd server; uv run pytest -q; uv run ruff check .; uv run mypy src
# image + app
docker compose -f compose.emma.yaml build
docker compose -f compose.emma.yaml up -d
curl.exe http://localhost:8787/health          # {"status":"ok","lessons":0}
docker compose -f compose.emma.yaml exec app /app/server/.venv/bin/python -c "import torch, mlx.core as mx; print(torch.cuda.is_available(), mx.default_device())"
# deploy
powershell -File scripts\windows\emma-deploy.ps1 -DryRun
```

Kiểm tay:
- Mở `http://localhost:8787`, học thử vài câu: Emma nghe đúng, trả lời, giọng Anh + Việt ra tiếng.
- Đo VRAM (`nvidia-smi`) lúc đang học → quyết D4.
- Tự deploy: push một commit nhỏ lên `main` → trong ~3 phút + thời gian build, `deploy.log` ghi
  `old → new` và `/health` ok. Thử lúc đang học: script chờ, không restart.
- Thử rollback: commit làm app không khởi động (trên nhánh thử, trỏ script tạm vào nhánh đó) → quay về bản cũ.

## Acceptance Criteria

- [ ] `uv.lock` có `mlx-cuda13` chỉ cho Linux x86_64; phần Mac không đổi phiên bản
- [ ] **Trên Mac** (người dùng chạy sau khi merge): `git pull`, `cd server && uv sync --frozen`,
      `make test` xanh, `make start` lên và học được một buổi như trước
- [ ] `docker compose -f compose.emma.yaml up -d` chạy không cần `CF_DOMAIN_TOKEN`
- [ ] Trong container: torch thấy CUDA, MLX ở `gpu`; `/health` trả `lessons`
- [ ] Học được một buổi qua `http://localhost:8787`
- [ ] Commit mới trên `main` tự deploy; đang có buổi học thì chờ; bản hỏng thì quay về
- [ ] Test server xanh, ruff + mypy sạch

## Risks

| Rủi ro | Khả năng | Ảnh hưởng | Giảm thiểu |
|---|---|---|---|
| VRAM 8 GB chật khi học (Whisper + Kokoro + VieNeu + Windows) | Trung bình | OOM, buổi học lỗi | Đo lúc học; giữ chấm phát âm ở CPU; có thể đẩy VieNeu về CPU |
| `uv lock` đổi phiên bản gói phía Mac | Thấp | Mac khởi động lỗi | Kiểm diff lock; chỉ chấp nhận thêm gói có marker Linux |
| Image 24 GB, build lại khi đổi lock mất ~8 phút | Chắc chắn | Deploy chậm, tốn ổ | Thứ tự layer giữ cache; `docker image prune` định kỳ trong script deploy |
| Caddy mất mạng khi app bị tạo lại | Chắc chắn | Trang báo nghỉ | Script luôn `--force-recreate caddy` sau `up app` |
| Hai máy cùng phục vụ một tên miền / hai DB | Thấp (chưa bật tunnel) | Dữ liệu tách đôi | Bước tên miền làm sau, theo runbook mục 6 |
| Docker Desktop chưa chạy khi tác vụ chạy | Trung bình | Deploy bị bỏ lần đó | Bật "Start when you sign in"; lần sau tự làm lại |

## Ngoài phạm vi (làm sau)

- Tên miền `tx.sefinv.app` (bật profile `tunnel`, tắt tunnel trên Mac).
- Chấm phát âm trên GPU (D4).
- Đường thẳng WebRTC trong mạng nhà, TURN.
- Postgres thay SQLite.
