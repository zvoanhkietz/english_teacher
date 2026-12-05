# Plan: Tách Emma thành các service để deploy phần nào chỉ gián đoạn phần đó

## Summary

Hôm nay Emma là **một image, một tiến trình**: web đã build, API, buổi học, Claude và cả năm model
(Whisper, Smart Turn, Kokoro, VieNeu, wav2vec2) nằm chung. Sửa một dòng CSS cũng build lại image,
khởi động lại tiến trình và nạp lại model. Plan này tách thành **web (file tĩnh do Caddy phục vụ),
app (nhẹ, không model) và speech (giữ model trên GPU)**, và sửa script deploy để chỉ build + khởi
động lại service có mã nguồn thay đổi.

## User Story

Là chủ app, tôi muốn mỗi lần push chỉ làm gián đoạn đúng phần vừa sửa, để học viên gần như không
thấy Emma nghỉ khi tôi sửa giao diện hoặc logic bài học.

## Problem → Solution

Mọi commit → build 1 image → restart tất cả → nạp lại model (trang "Emma đang nghỉ" 20-60 s)
→ 3 phần deploy độc lập: web 0 s, app vài giây (Caddy giữ request chờ), speech 15-60 s nhưng
trang, bảng điểm, API vẫn chạy.

## Metadata

- **Complexity**: Large (≈ 30 file, 13 task, 5 pha)
- **Source PRD**: N/A
- **Branch**: `feat/split-services` (tách từ `main` 57e90a8, đã tạo)
- **Quy trình**: code + test trên Mac → kiểm chứng trên Windows ở nhánh này → merge `main` → Windows tự deploy

---

## Số đo làm căn cứ (05/12/2026)

| Số đo | Kết quả | Nguồn |
|---|---|---|
| 72 commit từ 05/11: chỉ đụng `web/` | 15 (21%) | `git log --name-only` |
| ...có đụng file model (`stt.py`, `kokoro_engine.py`, `vieneu_engine.py`, ...) | 12 (17%) | như trên |
| ...còn lại (chủ yếu logic app, prompt, API, thường kèm web; vài commit chỉ deploy/tài liệu) | 45 (62%) | như trên |
| App khởi động khi **không** nạp model (Mac, engine giả, DB trong bộ nhớ) | import nhẹ 0,7 s + lifespan 0,03 s | đo bằng `TestClient` |
| `import tutor.main` hôm nay kéo theo `mlx`, `mlx_whisper`, `onnxruntime`, `torch`, `transformers` | +2,7 s, và buộc image app nặng 12,7 GB | `sys.modules` |
| Khởi động đầy đủ trên Windows (model đã có trong volume) | 15-57 s tới `app.ready` | `docker-windows.plan.md` |
| VRAM: Emma ~4,9-5,7 GB trên card 8 GB | không đủ chỗ chạy 2 bản model cùng lúc | README, `compose.emma.yaml:41-48` |

Kết luận: khoảng 80% commit không cần nạp lại model (83% không đụng file model; vài commit nữa đổi `uv.lock`); 21% không cần khởi động lại gì cả.

## Trả lời 3 câu hỏi

### 1. Tách service như thế nào

| Service | Làm gì | Image | Deploy làm gián đoạn | Tần suất đổi |
|---|---|---|---|---|
| `caddy` (cửa vào) | phục vụ file web từ volume `web-dist`; chuyển `/api`, `/ws`, `/token`, `/health` cho app; **giữ request tới 30 s** khi app đang khởi động lại | `caddy:2-alpine` | ~1 s, kéo theo app (chung network) | rất hiếm |
| `web` (job, chạy xong thoát) | chép bản build mới vào `web-dist` | `emma-web` (node build → busybox) | **0 s** | 21% commit chỉ cần cái này |
| `app` | FastAPI: API, WebSocket, buổi học, Claude, SQLite | `emma-app` (~1 GB, không torch/mlx, không GPU) | **vài giây**, trang vẫn mở, request được giữ chờ | đa số commit |
| `speech` | nghe (Whisper), đoán hết câu (Smart Turn), đọc (Kokoro, VieNeu), chấm phát âm (wav2vec2), trên GPU | `emma-speech` (~12 GB) | 15-60 s **không bắt đầu được buổi học**; mọi trang khác chạy bình thường | 17% commit |
| `cloudflared` | tunnel (không đổi) | | | |

Không tách nhỏ hơn, vì:
- **STT / TTS riêng**: một card 8 GB, mỗi tiến trình CUDA tốn thêm VRAM; hai phần này đổi cùng nhau và hiếm.
- **DB riêng**: SQLite nằm trong tiến trình app là đủ cho quy mô gia đình; tách ra chỉ thêm việc.
- **Claude riêng**: phiên Claude gắn với buổi học đang diễn ra trong app, tách ra không giảm downtime.

### 2. Source code sắp xếp lại ra sao

Giữ `server/` và `web/` nguyên chỗ (không đổi tên thư mục: ~70 file import, Makefile, README, script đều
trỏ vào đó). Phần chạy model gom vào **một package con** `tutor/speech/`; ranh giới được ghi ở đúng
một nơi cho mỗi service: file `deploy/<service>.Dockerfile.dockerignore` (danh sách cho phép).

```
server/src/tutor/
├── speech/                         MỚI: mọi thứ chỉ chạy trong service speech
│   ├── settings.py                 SpeechSettings (repo model, giọng, ngưỡng STT, GPU)
│   ├── wire.py                     hợp đồng v1 giữa app và speech (dùng chung 2 phía)
│   ├── server.py, main.py          FastAPI /health, /v1/stt|turn|tts|pron|warm
│   ├── local.py                    build_local_engines(): nạp model trong tiến trình (Mac)
│   ├── gpu_memory.py               ← tutor/gpu_memory.py
│   └── engines/                    nơi DUY NHẤT import mlx / torch / onnxruntime / kokoro / vieneu
│       ├── whisper_single_pass.py  ← audio/whisper_single_pass.py
│       ├── whisper_stt.py          ← MlxWhisperStt, _load (từ audio/stt.py)
│       ├── smart_turn.py           ← _SmartTurn, SmartTurnDetector (từ audio/turn_detector.py)
│       ├── wav2vec_pron.py         ← _Loaded, _load, Wav2VecPronScorer (từ audio/pron_engine.py)
│       ├── kokoro.py               ← tts/kokoro_engine.py
│       └── vieneu.py               ← tts/vieneu_engine.py
├── remote_speech.py                MỚI (phía app): RemoteStt/Turn/Tts/Pron gọi speech qua HTTP
├── audio/transcript.py             MỚI: RawWord, RawTranscript, pick_language, has_vietnamese_diacritics
├── audio/stt.py                    giữ kiểu + Protocol + luật lọc (không còn import mlx)
├── audio/turn_detector.py          giữ Protocol + last_window
├── audio/pron_engine.py            giữ Protocol + spoken_words + pair_words
└── main.py, config.py, session/, learner/, llm/, api/, tts/ ...   (app, như cũ)

deploy/
├── app.Dockerfile     + app.Dockerfile.dockerignore      (cho phép server/src trừ speech/engines)
├── speech.Dockerfile  + speech.Dockerfile.dockerignore   (cho phép tutor/speech + ~11 file dùng chung)
├── web.Dockerfile     + web.Dockerfile.dockerignore      (cho phép web/)
├── Caddyfile                       (tách khỏi compose.emma.yaml)
├── speech-entrypoint.sh            ← docker-entrypoint.sh (tải model, HF offline)
├── web-publish.sh                  chép dist vào volume, index.html đổi sau cùng
└── offline.html, offline-worker.js (như cũ)
```

Xoá: `Dockerfile.emma`, `Dockerfile.emma.dockerignore`, `deploy/docker-entrypoint.sh`.

File dùng chung của hai phía (đổi thì cả app và speech khởi động lại): `tutor/__init__.py`,
`errors.py`, `threading_utils.py`, `logging_setup.py`, `audio/{__init__,pcm,transcript,stt,turn_detector,pron_engine,pronunciation}.py`,
`tts/{__init__,base,level,stretch}.py`, `speech/{settings,wire}.py`, `pyproject.toml`, `uv.lock`.

Phụ thuộc: một `pyproject.toml`, một `uv.lock`; gói nặng chuyển sang nhóm `speech`
(`[dependency-groups]`, `default-groups = ["dev", "speech"]` nên Mac cài như cũ). Image app cài
`--no-dev --no-group speech`.

### 3. Deploy service nào chỉ gián đoạn service đó

Script deploy tính **mã băm đầu vào của từng service** từ git, ở commit đang chạy (`deploy.ok`) và
commit mới: `git ls-tree -r <commit> -- <đường dẫn trong danh sách cho phép>`. Khác nhau thì service
đó cần deploy. Không cần file trạng thái mới, không phụ thuộc vào ID image của Docker.

| Đổi ở đâu | Build | Khởi động lại | Chờ hết buổi học? | Học viên thấy |
|---|---|---|---|---|
| chỉ `web/` | `web` | không gì cả (job chép file) | **không** | không gì; tải lại trang là có bản mới |
| mã app | `app` | `up -d --no-deps app` | có (như hôm nay) | trang đứng 3-5 s rồi chạy tiếp |
| mã speech / file dùng chung / `uv.lock` | `speech` (+`app`) | speech trước, app sau | có | 15-60 s không vào được buổi học |
| `Caddyfile`, `compose.emma.yaml` | tất cả | tất cả | có | như hôm nay |
| test, README, `.claude/` | không | không | | không gì |

Giới hạn nói thẳng: **buổi học đang diễn ra vẫn không sống qua lần khởi động lại app hay speech**
(trạng thái buổi học và phiên Claude nằm trong bộ nhớ app). Vì vậy app/speech vẫn chờ `lessons == 0`
như hôm nay; chỉ deploy web đi được ngay giữa buổi học. Chạy hai bản app song song (blue/green) để
bỏ cả việc chờ là bước sau, xem "NOT Building".

---

## UX Design

### Before
```
push bất kỳ ─► build emma-app (web + python + deps) ─► chờ lessons == 0
            ─► restart app: dừng ≤30 s + nạp 5 model 15-57 s
               học viên: trang "Emma đang nghỉ", tự thử lại mỗi 20 s
```

### After
```
push web     ─► build emma-web ─► chép vào volume            học viên: không thấy gì
push app     ─► build emma-app (giây) ─► chờ lessons == 0 ─► restart app 3-5 s
                                                              học viên: request được Caddy giữ, trang không báo lỗi
push speech  ─► build emma-speech ─► chờ lessons == 0 ─► restart speech 15-60 s
                                                              học viên: bấm học thì thấy "Emma đang khởi động lại..."
```

### Interaction Changes

| Điểm chạm | Trước | Sau | Ghi chú |
|---|---|---|---|
| Mở trang lúc app đang restart | trang nghỉ 503 | trang lên sau vài giây | `lb_try_duration 30s` |
| Mở trang lúc app chết hẳn | trang nghỉ | trang nghỉ (không đổi) | `forward_auth /health` cho `/` và `/index.html` |
| Bấm học lúc speech đang nạp | (không xảy ra riêng) | "Emma đang khởi động lại, bạn thử lại sau khoảng nửa phút nhé." | lỗi `speech_starting`, thử lại được |
| Trang đang mở, vừa deploy app | REST 403 rồi tự lấy token mới | không đổi | `web/src/api/client.ts:364`, `ws/client.ts:108` đã làm |
| Trang đang mở, vừa deploy web | | vẫn chạy bản cũ tới khi tải lại; file `/assets` cũ được giữ 7 ngày | |

---

## Mandatory Reading

| Ưu tiên | File | Dòng | Vì sao |
|---|---|---|---|
| P0 | `server/src/tutor/main.py` | 126-189, 217-327, 501-532, 742-747 | nơi dựng engine, lifespan, `/health`, `LessonGate`, `run()` |
| P0 | `server/src/tutor/session/orchestrator.py` | 119-127, 427-429, 750, 791-797, 830, 1036-1047 | `Engines` và mọi chỗ gọi engine |
| P0 | `server/src/tutor/audio/stt.py` | 39-78, 234-302 | kiểu `SttResult`, Protocol, `MlxWhisperStt` (phần chuyển đi) |
| P0 | `server/src/tutor/tts/base.py` | 79-134 | `TtsChunk`, `TtsEngine`, `stream_from_thread` (huỷ khi bị ngắt lời) |
| P0 | `compose.emma.yaml` | tất cả | lý do app nằm trong network của Caddy; Caddyfile hiện tại |
| P0 | `scripts/windows/emma-deploy.ps1` | 120-145, 167-256 | `Start-Emma`, `Invoke-Deploy`: chờ buổi học, rollback |
| P1 | `server/src/tutor/config.py` | 16-17, 85-121, 144-145 | các field chuyển sang `SpeechSettings` |
| P1 | `server/src/tutor/audio/whisper_single_pass.py` | 28-46, 72-83 | `RawWord`, `RawTranscript`, hàm thuần cần tách khỏi mlx |
| P1 | `server/src/tutor/api/web_files.py` | 16-25 | luật cache phải lặp lại trong Caddyfile |
| P1 | `server/tests/integration/test_ws_lesson.py` | 1-60 | cách test dựng app với engine giả |
| P1 | `Dockerfile.emma`, `deploy/docker-entrypoint.sh` | tất cả | thứ tự layer, dấu model `.emma-models-<hash>` |
| P2 | `.claude/PRPs/plans/docker-windows.plan.md` | 32-81 | số đo và bài học trên máy Windows |
| P2 | `server/src/tutor/fakes.py` | 24-108 | engine giả dùng cho test hợp đồng |

## External Documentation

| Chủ đề | Nguồn | Điều rút ra |
|---|---|---|
| Caddy giữ request | caddyserver.com/docs/caddyfile/directives/reverse_proxy | `lb_try_duration` mặc định 0 (tắt); đặt 30s thì client chờ tới khi upstream lên. "If the connection to the upstream failed, a retry is always allowed" (cả POST). `lb_try_interval` mặc định 250ms |
| Caddy và WebSocket | như trên | reload cấu hình sẽ đóng mọi WebSocket nếu không có `stream_close_delay` → script không bao giờ reload Caddy khi deploy app |
| Ignore file theo Dockerfile | docs.docker.com/build/concepts/context | `deploy/app.Dockerfile.dockerignore` cùng thư mục với Dockerfile, thắng `.dockerignore` gốc; có `!` để loại trừ; dòng khớp cuối cùng thắng |
| Compose | docs.docker.com/reference/cli/docker/compose/up | `--no-deps` không đụng service khác; `up` chỉ tạo lại container khi image hoặc cấu hình đổi |
| uv dependency groups | docs.astral.sh/uv/concepts/projects/dependencies | `[dependency-groups]`, `[tool.uv] default-groups`, `uv sync --no-group <tên>` |

---

## Patterns to Mirror

### ENGINE_PROTOCOL (client từ xa phải khớp đúng các chữ ký này)
```python
# SOURCE: server/src/tutor/audio/stt.py:67-78
class SttEngine(Protocol):
    async def transcribe(
        self,
        audio: Audio,
        context: str = "",
        expected: tuple[str, ...] = (),
        short_answers: bool = False,
    ) -> SttResult: ...

    async def warm(self) -> None:
        """Get ready to answer quickly (called when a lesson starts)."""

# SOURCE: server/src/tutor/tts/base.py:92-95
class TtsEngine(Protocol):
    sample_rate: int

    def synthesize(self, text: str, pace: str) -> AsyncIterator[TtsChunk]: ...
```

### STREAM_CANCEL (đóng iterator = dừng đọc; phải giữ qua HTTP)
```python
# SOURCE: server/src/tutor/tts/base.py:124-134
    model.submit(run)
    try:
        while True:
            item = await queue.get()
            if item is _DONE:
                return
            if isinstance(item, Exception):
                raise TtsError(str(item)) from item
            yield item
    finally:
        stop.set()
```

### ERROR_HANDLING (lỗi engine → lỗi có mã; đoán hết câu thì "fail open")
```python
# SOURCE: server/src/tutor/audio/stt.py:278-280
        except Exception as exc:
            log.exception("stt.failed")
            raise SttError(str(exc)) from exc

# SOURCE: server/src/tutor/session/orchestrator.py:793-797
        try:
            prob = await self._engines.turn.completion_probability(audio)
        except Exception:
            log.exception("turn.score_failed")
            prob = 1.0  # fail open: answer rather than hang
```

### LOGGING_PATTERN (structlog, tên sự kiện `vùng.việc`, không ghi lời học viên)
```python
# SOURCE: server/src/tutor/main.py:257-259
        log.info("app.loading_models", fake=settings.fake)
        app.state.engines = await asyncio.to_thread(factory, settings)
        log.info("app.ready", url=f"http://{settings.host}:{settings.port}")
```

### SETTINGS (frozen, tiền tố `TUTOR_`, ngưỡng kèm lý do)
```python
# SOURCE: server/src/tutor/config.py:16-17, 117-118
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TUTOR_", extra="ignore", frozen=True)
    ...
    mlx_cache_mb: int | None = Field(default=None, ge=0)
    gpu_log_every_s: float = Field(default=60.0, ge=0)
```

### BINARY_FRAME (đầu JSON + dữ liệu thô; `wire.py` dùng cùng khuôn, không import `protocol.py`)
```python
# SOURCE: server/src/tutor/protocol.py:26, 509-513
_HEADER_LEN = struct.Struct("<I")

def encode_binary(header: dict[str, Any], payload: bytes) -> bytes:
    head = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode()
    if len(head) > MAX_HEADER_BYTES or len(payload) > MAX_PAYLOAD_BYTES:
        raise ProtocolError("binary frame too large")
    return _HEADER_LEN.pack(len(head)) + head + payload
```

### ENGINES_FACTORY + TEST_STRUCTURE (app nhận engine qua factory; test tiêm engine giả)
```python
# SOURCE: server/src/tutor/main.py:217-224
def create_app(
    settings: Settings,
    engines_factory: Callable[[Settings], Engines] | None = None,
    web_dist: Path | None = PROJECT_ROOT / "web" / "dist",
    ...
) -> FastAPI:
    factory = engines_factory or (build_fake_engines if settings.fake else build_real_engines)

# SOURCE: server/tests/integration/test_ws_lesson.py:27-45
@pytest.fixture
def client(fakes):
    settings = Settings(_env_file=None, live_needs_course=False, journal_dir=None,
                        debug_audio_dir=None, db_path=None, ready_check=False, leave_after_s=None)

    def factory(_s):
        return Engines(fakes["stt"], fakes["turn"], TtsRouter(FakeTts(), FakeTts(), FAKE_RATE), ...)
```

### REFUSAL (từ chối bắt đầu buổi học bằng câu tiếng Việt, thử lại được)
```python
# SOURCE: server/src/tutor/session/live.py:19 và main.py:530-532
SERVER_BUSY_VI = "Emma đang bận dạy học viên khác. Bạn thử lại sau ít phút nhé."
        text = LESSON_BUSY_VI if why == "lesson_busy" else SERVER_BUSY_VI
        log.info("ws.lesson_refused", reason=why)
        return ErrorMsg(code=why, message_vi=text, recoverable=True)
```

### DEPLOY_SCRIPT (PowerShell 5.1: không `&&`, mã thoát quyết định, mọi việc ghi `deploy.log`)
```powershell
# SOURCE: scripts/windows/emma-deploy.ps1:120-127
function Start-Emma([string]$Label, [switch]$Force) {
    $t = Get-Date
    $b = Invoke-Tool 'docker' ($Compose + @('build', 'app'))
    if ($b.Code -ne 0) {
        Write-DeployLog "$Label build failed:`n$(Get-Tail $b.Output)"
        return 'failed'
    }
```

---

## Hợp đồng app ↔ speech (v1)

HTTP/1.1 trong network của compose, `http://speech:8790`, không mở cổng ra máy chủ. Âm thanh vào:
float32 little-endian, mono, 16 kHz. Âm thanh ra: PCM16 mono 24 kHz (`wire.TTS_SAMPLE_RATE`).
"frame" = `uint32 LE độ dài đầu` + đầu JSON + dữ liệu thô (khuôn BINARY_FRAME).

| Endpoint | Gửi | Nhận |
|---|---|---|
| `GET /health` | | 200 `{"status":"ok","contract":1}`; 503 `{"status":"loading"}` khi chưa nạp xong |
| `POST /v1/stt` | frame: đầu `{context, expected, short_answers}`, thân = âm thanh | JSON `SttResult` (mọi field, kể cả `raw_text`, `drop_reason`, `no_speech_prob`, `avg_logprob`) |
| `POST /v1/turn` | thân = âm thanh | `{"probability": 0.83}` |
| `POST /v1/pron` | frame: đầu `{text}`, thân = âm thanh | `{"result": null}` hoặc `{"result": {text, words:[{word, phones:[{ipa, score, heard}]}]}}` |
| `POST /v1/tts` | JSON `{voice: "en"\|"vi", text, pace}` | luồng: mỗi phần = `uint32 LE độ dài` + frame (đầu `{words:[{word,start_ms,duration_ms}]}`, thân = PCM16); phần cuối có đầu `{"error": "..."}` nếu hỏng giữa chừng |
| `POST /v1/warm` | | 204 (chạy `stt.warm()` và `pron.warm()`) |

Luật: chỉ thêm field, không đổi nghĩa field cũ. Đổi phá vỡ → tăng `CONTRACT`, thêm đường `/v2/...`,
và commit đó đụng `speech/wire.py` nên script deploy cả hai (speech trước, app sau).

---

## Files to Change

| File | Action | Vì sao |
|---|---|---|
| `server/src/tutor/audio/transcript.py` | CREATE | kiểu và hàm thuần tách khỏi file import mlx |
| `server/src/tutor/speech/{__init__,settings,wire,server,main,local,gpu_memory}.py` | CREATE | service speech |
| `server/src/tutor/speech/engines/*.py` (6 file) | MOVE | các lớp nạp model |
| `server/src/tutor/remote_speech.py` | CREATE | engine từ xa cho app |
| `server/src/tutor/audio/{stt,turn_detector,pron_engine}.py`, `tts/voices.py`, `session/screening.py`, `fakes.py` | UPDATE | bỏ lớp model, sửa import |
| `server/src/tutor/config.py` | UPDATE | `Settings(SpeechSettings)`; thêm `speech_url`, `speech_timeout_s` |
| `server/src/tutor/main.py` | UPDATE | chọn engine local/remote; `/health` thêm `speech`; từ chối `speech_starting` |
| `server/src/tutor/session/live.py` | UPDATE | `SPEECH_STARTING_VI` |
| `server/pyproject.toml`, `server/uv.lock` | UPDATE | nhóm `speech`; `httpx` thành phụ thuộc chính |
| `scripts/download_models.py` | UPDATE | dùng `SpeechSettings` |
| `server/tests/unit/speech/*`, `tests/integration/test_speech_service.py`, `tests/unit/test_service_boundaries.py` | CREATE | hợp đồng, ranh giới |
| ~12 file test hiện có (danh sách ở Task 3) | UPDATE | đường import mới |
| `deploy/{app,speech,web}.Dockerfile` + 3 file `.dockerignore` | CREATE | ba image |
| `deploy/Caddyfile`, `deploy/web-publish.sh`, `deploy/speech-entrypoint.sh` | CREATE | |
| `compose.emma.yaml` | UPDATE | service `web`, `speech`; app bỏ GPU; cổng `${EMMA_PORT:-8787}` |
| `Dockerfile.emma`, `Dockerfile.emma.dockerignore`, `deploy/docker-entrypoint.sh` | DELETE | thay bằng ba image |
| `scripts/windows/emma-deploy.ps1` | UPDATE | deploy theo service |
| `Makefile`, `scripts/dev.sh`, `.gitattributes`, `README.md` | UPDATE | `make speech`, tài liệu |

## NOT Building

- **Blue/green cho app** (hai bản app, bản cũ dạy nốt buổi đang học). Cần trước: token dùng chung giữa
  hai tiến trình, `LiveLessons`/`ParkedLessons` nhìn được nhau, migration chỉ thêm, chấm lại lúc khởi động
  không chạy đôi. Chỉ đáng làm khi việc chờ `lessons == 0` thực sự cản deploy.
- Buổi học sống qua lần khởi động lại app (phải lưu trạng thái Orchestrator và phiên Claude ra ngoài).
- Tách STT và TTS thành hai service; Postgres; registry / CI build image; Kubernetes.
- Đổi tên `server/` → `services/app`, tách repo.
- Xác thực giữa app và speech (cổng speech không mở ra ngoài network compose).
- Đổi luật lọc STT, giọng, prompt, hay bất kỳ hành vi dạy học nào.

---

## Step-by-Step Tasks

### Pha A — tạo đường cắt trong code (Mac, hành vi không đổi)

### Task 1: `audio/transcript.py` — tách kiểu thuần khỏi mlx
- **ACTION**: chuyển `RawWord`, `RawTranscript`, `pick_language`, `has_vietnamese_diacritics` từ
  `audio/whisper_single_pass.py:28-46, 72-83` sang file mới; sửa nơi import.
- **IMPLEMENT**: file mới chỉ import `dataclasses`, `re`. Sửa import ở `audio/stt.py:13-18`,
  `tts/voices.py:12`, `session/screening.py`, `whisper_single_pass.py` và 2 file test.
- **MIRROR**: dataclass `frozen=True, slots=True` như `stt.py:39-45`.
- **GOTCHA**: `git mv` không dùng được (tách một phần file); giữ nguyên thân hàm để diff dễ đọc.
- **VALIDATE**: `uv run --frozen pytest -q` xanh; `uv run --frozen mypy src` sạch.

### Task 2: `SpeechSettings`
- **ACTION**: tạo `speech/settings.py`; `config.Settings` kế thừa nó.
- **IMPLEMENT**: `class SpeechSettings(BaseSettings)` cùng `model_config` (MIRROR SETTINGS), chứa:
  `stt_repo, smart_turn_repo, smart_turn_file, voice_en, voice_en_pitch_semitones, voice_en_max_stretch,
  voice_vi, voice_vi_pitch_semitones, voice_en_gain_db, voice_vi_gain_db, pronunciation, pron_repo,
  no_speech_drop, compression_ratio_drop, mlx_cache_mb, gpu_log_every_s, log_file`, thêm
  `speech_host: str = "127.0.0.1"`, `speech_port: int = 8790`. Chuyển nguyên chú thích của từng field.
  `class Settings(SpeechSettings)` giữ phần còn lại, thêm `speech_url: str | None = None`
  (None: nạp model trong tiến trình) và `speech_timeout_s: float = 20.0`.
- **GOTCHA**: `speech/settings.py` không được import `tutor.config` (file đó đổi thường xuyên).
  Tên biến môi trường không đổi (`TUTOR_VOICE_EN`...): `.env` trên hai máy giữ nguyên.
- **VALIDATE**: test mới `test_settings_keep_every_field`: tập field của `Settings` ⊇ tập field trước
  khi tách (ghi cứng danh sách hôm nay); `Settings(_env_file=None).voice_en == "af_bella"`.

### Task 3: chuyển các lớp nạp model vào `speech/engines/`
- **ACTION**: `git mv` 3 file nguyên vẹn (`whisper_single_pass.py`, `tts/kokoro_engine.py` → `kokoro.py`,
  `tts/vieneu_engine.py` → `vieneu.py`), `gpu_memory.py` → `speech/gpu_memory.py`; cắt
  `MlxWhisperStt`+`_load` (stt.py:234-302), `_SmartTurn`+`SmartTurnDetector`+`_warm`
  (turn_detector.py:31-69), `_Loaded`+`_load`+`Wav2VecPronScorer` (pron_engine.py:69-175) sang file mới.
  Tạo `speech/local.py`.
- **IMPLEMENT**: `local.py`:
  `@dataclass(frozen=True) class SpeechEngines: stt, turn, en, vi, pron` và
  `build_local_engines(s: SpeechSettings) -> SpeechEngines` = phần nạp model của
  `main.build_real_engines` (main.py:135-150, kể cả `limit_mlx_cache` trước Whisper và vòng
  `wait_loaded`). `main.build_real_engines` còn: gọi nó, dựng `teacher`, `TtsRouter`, trả `Engines`.
- **IMPORTS**: test cần sửa đường import: `tests/models/test_real_engines.py`,
  `tests/unit/audio/test_pron_engine.py`, `tests/unit/test_gpu_memory.py`, `tests/unit/test_small_units.py`,
  `tests/unit/test_journal_and_voice.py`, `tests/unit/tts/test_kokoro_speed.py`,
  `tests/unit/session/test_screening.py`; `[tool.coverage.run] omit` trong `pyproject.toml`.
- **GOTCHA**: `main.py:26` import `Wav2VecPronScorer` ở đầu file → bỏ; mọi import từ
  `tutor.speech.engines` trong app phải nằm **trong thân hàm** của `build_real_engines`.
- **VALIDATE**: test mới chạy tiến trình con:
  `python -c "import tutor.main, sys; bad = {'mlx','mlx_whisper','torch','onnxruntime','transformers','kokoro','vieneu'} & set(sys.modules); assert not bad, bad"`.
  `make test`, `make lint` xanh. Trên Mac: `make start` nạp model và học thử một câu như trước.

### Pha B — service speech và client

### Task 4: `speech/wire.py` (TDD)
- **ACTION**: viết test trước ở `tests/unit/speech/test_wire.py`, rồi cài đặt.
- **IMPLEMENT**: `CONTRACT = 1`, `TTS_SAMPLE_RATE = 24000`; `pack(head, payload)`, `unpack(frame)`
  (MIRROR BINARY_FRAME, lỗi là `ValueError`); `stt_to_json/stt_from_json`, `pron_to_json/pron_from_json`,
  `chunk_to_frame/chunk_from_frame`; `class FrameReader` nhận từng mẩu byte bất kỳ và trả các frame đủ.
- **GOTCHA**: `SttResult` có field `compare=False` (stt.py:54-57): vẫn phải đi qua dây, nhật ký buổi
  học cần chúng. `float` giữ nguyên, không làm tròn.
- **VALIDATE**: vòng đi-về bằng nhau cho `SttResult`, `PronResult` (kể cả `None`), `TtsChunk`;
  `FrameReader` với dữ liệu cắt ở mọi vị trí byte; đầu quá lớn → `ValueError`.

### Task 5: `speech/server.py` + `speech/main.py` (TDD với engine giả)
- **ACTION**: `create_speech_app(settings, engines_factory=build_local_engines) -> FastAPI` và `run()`.
- **IMPLEMENT**: lifespan nạp engine bằng `asyncio.to_thread` (MIRROR LOGGING: `speech.loading_models`,
  `speech.ready`); `/health` 503 tới khi xong. Các route theo bảng hợp đồng. `/v1/tts` trả
  `StreamingResponse`; generator bọc `engine.synthesize(...)` trong `try/finally: await agen.aclose()`
  để client ngắt kết nối thì `stop` được đặt (MIRROR STREAM_CANCEL). `voice` không phải `en`/`vi` → 422.
  GPU: `log_while_teaching(lambda: 1 if busy_recently() else 0, s.gpu_log_every_s)`.
  `run()`: `configure_logging(log_file=...)`, `uvicorn.run(..., host=s.speech_host, port=s.speech_port)`.
- **GOTCHA**: giới hạn thân request (âm thanh ≤ `MAX_SECONDS` hiện có, đọc theo `Content-Length`);
  không ghi lời học viên vào log, chỉ độ dài (như `stt.py:294`).
- **VALIDATE**: `tests/integration/test_speech_service.py` qua `httpx.ASGITransport`: từng endpoint
  với `FakeStt`, `FakeTurnDetector`, `FakeTts`, `FakePronScorer` (fakes.py:24-108).

### Task 6: `remote_speech.py` + nối vào app (TDD)
- **ACTION**: bốn lớp client theo đúng Protocol, `build_remote_engines`, chọn engine trong `main.py`.
- **IMPLEMENT**: `RemoteStt.transcribe` → `POST /v1/stt`; mọi lỗi kết nối/timeout/5xx →
  `raise SttError(...) from exc` (MIRROR ERROR_HANDLING). `RemoteTurn` để lỗi nổi lên (orchestrator đã
  fail open). `RemotePron.score` → lỗi thì `log.exception("pron.failed")` và trả `None`
  (như pron_engine.py:170-175). `RemoteTts(voice)`: `sample_rate = TTS_SAMPLE_RATE`; `synthesize` là
  async generator dùng `client.stream("POST", "/v1/tts")` + `FrameReader`; đầu có `error` hoặc lỗi
  mạng → `TtsError`; thoát generator sớm đóng response. `warm()` gọi `/v1/warm`, nuốt lỗi kèm log.
  `main.py`: `factory = build_fake_engines if fake else build_remote_engines if speech_url else build_real_engines`.
  Một task nền hỏi `GET {speech_url}/health` mỗi 2 s → `app.state.speech` ∈ `ok|starting|down`
  (`ok` cố định khi không có `speech_url`). `/health` trả thêm `"speech"`. `LessonGate.refusal`
  (main.py:509) từ chối `speech_starting` + `SPEECH_STARTING_VI` khi khác `ok` (MIRROR REFUSAL).
- **IMPORTS**: `httpx` chuyển từ nhóm `dev` sang `dependencies`.
- **GOTCHA**: một `httpx.AsyncClient` cho cả app, đóng trong `finally` của lifespan. App phải khởi
  động được khi speech chưa lên. `/health` của app vẫn `status: ok` khi speech đang nạp (script
  deploy đọc field `speech` riêng). Web hiện `message_vi` của mã lỗi lạ: kiểm lại ở
  `web/src/ui/app.ts` nơi xử lý `error`; nếu cần thì thêm mã vào `web/src/protocol.ts`.
- **VALIDATE**: test một buổi học đầy đủ với engine từ xa qua `ASGITransport` (sao từ
  `test_ws_lesson.py`); test ngắt lời giữa câu → engine giả thấy iterator bị đóng; speech tắt →
  bấm học nhận `speech_starting`, `/health` = `{"status":"ok","lessons":0,"speech":"down"}`.

### Task 7: chạy hai tiến trình trên Mac
- **ACTION**: `Makefile`: `speech:` (`cd server && uv run --frozen python -m tutor.speech.main`).
  `scripts/dev.sh`: không đổi mặc định (một tiến trình); tôn trọng `TUTOR_SPEECH_URL` nếu có.
- **VALIDATE** (phiên Team, không đọc `.env`): cửa sổ 1 `make speech`; cửa sổ 2
  `TUTOR_SPEECH_URL=http://127.0.0.1:8790` chạy app; học thử: nghe đúng, hai giọng ra tiếng, ngắt lời
  được, chấm phát âm có điểm. Dừng speech giữa chừng rồi bật lại: app không chết, buổi học mới vào được.
  So `stt_ms`/`ttfa` trong nhật ký với một buổi một-tiến-trình: chênh ≤ 10 ms.

### Pha C — image và compose

### Task 8: nhóm phụ thuộc `speech`
- **ACTION**: trong `server/pyproject.toml` chuyển `mlx-whisper`, `mlx[cuda13]`, `onnxruntime`,
  `transformers`, `kokoro`, `vieneu`, `huggingface-hub`, `pip` sang `[dependency-groups] speech`;
  thêm `[tool.uv] default-groups = ["dev", "speech"]`. App giữ `misaki[en]`, `en-core-web-sm`
  (learner/ipa.py dùng), `wordfreq`, `numpy`, `soxr`, `soundfile`, `aiortc`, ...
- **GOTCHA**: (1) uv trên Mac là 0.5.9; `uv run` không có `--frozen` **viết lại ~100 dòng `uv.lock`**
  (đã gặp hôm nay). Khoá bằng đúng bản đã dùng: `docker run --rm -v "$PWD/server:/s" -w /s ghcr.io/astral-sh/uv:0.5.20 lock`,
  và trên Mac luôn `--frozen`. (2) `misaki[en]` kéo `spacy-curated-transformers`; nếu
  `uv tree --no-dev --no-group speech | grep -i torch` có kết quả thì thay `misaki[en]` bằng
  `misaki`, `num2words`, `spacy` liệt kê riêng, rồi chạy `tests/unit/learner` phần IPA.
- **VALIDATE**: diff `uv.lock` không đổi phiên bản gói nào; `uv sync --frozen` trên Mac không gỡ gói nào.

### Task 9: ba Dockerfile và danh sách cho phép
- **ACTION**: tạo `deploy/{app,speech,web}.Dockerfile` và ba `.dockerignore` (dòng đầu `*`, sau đó
  `!đường/dẫn`; chỉ thư mục và file, không ký tự đại diện, để script và test đọc được).
- **IMPLEMENT**: `app`: nền như `Dockerfile.emma:17-33` nhưng `uv sync --frozen --no-dev --no-group speech`,
  không `HF_HOME`, `HEALTHCHECK --start-period=60s`, `CMD python -m tutor.main`. `speech`: như cũ +
  `ENTRYPOINT deploy/speech-entrypoint.sh` (dấu model băm `speech/settings.py` + `download_models.py`
  + biến `TUTOR_*`), `HEALTHCHECK --start-period=15m` trên cổng 8790. `web`: stage node như
  `Dockerfile.emma:7-15`, stage cuối `busybox` chứa `/dist` và `web-publish.sh`.
  `app.Dockerfile.dockerignore`: `!server/pyproject.toml`, `!server/uv.lock`, `!server/src`, rồi
  `server/src/tutor/speech/engines`. `speech.Dockerfile.dockerignore`: danh sách "file dùng chung" ở
  mục 2 + `!server/src/tutor/speech`, `!scripts/download_models.py`, `!deploy/speech-entrypoint.sh`.
- **GOTCHA**: `.gitattributes` đã có `deploy/* text eol=lf` (đủ cho file mới). Image speech chứa
  package `tutor` không đầy đủ: đúng ý, nó không import được code app.
- **VALIDATE**: `tests/unit/test_service_boundaries.py`: duyệt import bằng `ast` từ
  `tutor/speech/main.py` (kể cả import trong thân hàm) → mọi file `tutor/...` gặp phải nằm trong danh
  sách cho phép của speech; ba file ignore chỉ dùng cú pháp đơn giản nói trên.
  `docker build -f deploy/app.Dockerfile .` và `web.Dockerfile` trên Mac; image app < 1,5 GB.

### Task 10: Caddy phục vụ web + `compose.emma.yaml`
- **ACTION**: tách Caddyfile ra `deploy/Caddyfile`; thêm service `web`, `speech`; sửa `app`.
- **IMPLEMENT** (Caddyfile, giữ khối `log` và `handle_errors` của compose.emma.yaml:88-116):
  `root * /srv/web`; `@doc path / /index.html` → `forward_auth @doc 127.0.0.1:8787 { uri /health }`
  (app chết → 502 → trang nghỉ như cũ); `@static file` → `file_server` với
  `Cache-Control: no-cache` cho `/`, `*.html`, `/sw.js`, `/manifest.webmanifest` và
  `public, max-age=31536000, immutable` cho `/assets/*` (đúng `web_files.py:16-25`); còn lại
  `reverse_proxy 127.0.0.1:8787 { header_up Host localhost:8787; lb_try_duration 30s; lb_try_interval 250ms }`.
  Compose: `caddy` mount `web-dist:/srv/web:ro`, cổng `127.0.0.1:${EMMA_PORT:-8787}:80`.
  `web`: `restart: "no"`, mount `web-dist:/srv/web`. `speech`: phần GPU, `hf-cache`, `TUTOR_MLX_CACHE_MB`,
  `PYTORCH_CUDA_ALLOC_CONF`, `TUTOR_SPEECH_HOST: 0.0.0.0`, `TUTOR_LOG_FILE: /app/data/speech.log`,
  `stop_grace_period: 30s`. `app`: bỏ `deploy.resources` và `hf-cache`, thêm
  `TUTOR_SPEECH_URL: http://speech:8790`, `depends_on: caddy, speech (service_started), web (service_completed_successfully)`.
  `web-publish.sh`: chép `/dist/assets` và file khác trước, `index.html`/`sw.js`/`manifest` ghi ra tên
  tạm rồi `mv` sau cùng; xoá file trong `/srv/web/assets` cũ hơn 7 ngày mà bản mới không có.
- **GOTCHA**: tên project `emma` và tên volume `emma-data`, `hf-cache`, `claude-home` giữ nguyên, nếu
  không dữ liệu thật không theo sang. `depends_on` ở `app` là để **script deploy cũ** (đang chạy lúc
  merge, chỉ biết `up -d caddy app`) vẫn kéo `speech` và `web` lên. `forward_auth` chưa kiểm trên máy:
  nếu không hợp thì bỏ, và cho trang tự hiện thông báo nghỉ khi `/token` hỏng.
- **VALIDATE**: `docker compose -f compose.emma.yaml config` sạch. Trên Mac:
  `up -d caddy web` → `curl -I localhost:8787/assets/<file>` có `immutable`, `curl -I localhost:8787/`
  trả 503 trang nghỉ (chưa có app).

### Pha D — deploy theo service

### Task 11: `emma-deploy.ps1`
- **ACTION**: thay "build app, restart app" bằng "service nào đổi thì build và khởi động lại service đó".
- **IMPLEMENT**:
  - `Get-ServicePaths $commit $svc`: đọc `git show "${commit}:deploy/$svc.Dockerfile.dockerignore"`,
    `!x` là đường dẫn nhận, dòng thường sau đó là đường dẫn loại; cộng thêm `deploy/$svc.Dockerfile*`,
    entrypoint/publish của nó. Service `caddy`: `deploy/Caddyfile`, `deploy/offline.html`.
    `compose.emma.yaml` tính vào **mọi** service.
  - `Get-InputsHash $commit $svc`: SHA-256 của `git ls-tree -r $commit -- <đường dẫn nhận>` sau khi
    lọc bỏ dòng thuộc đường dẫn loại. File ignore không có ở commit cũ → coi là đổi.
  - `$need` = service có băm khác nhau giữa `deploy.ok` và commit mới, cộng service không chạy.
    `caddy` trong `$need` → thêm `app` (chung network).
  - `$need` rỗng: `merge --ff-only`, ghi `deploy.ok`, log `nothing to restart`.
  - `$need` chỉ có `web`: build + `up -d --no-deps web`, kiểm mã thoát 0; **không chờ buổi học**.
  - Còn lại: luật chờ `lessons == 0` / `[force-deploy]` như cũ (dòng 204-211), build các service trong
    `$need`, hỏi lại số buổi học, rồi `up -d --no-deps` theo thứ tự `web`, `speech`, `caddy`, `app`.
    `Wait-Healthy`: `status == ok`, và `speech == ok` khi speech nằm trong `$need`.
  - Rollback như cũ (`reset --hard`, chạy lại cùng logic với commit cũ). `Repair-Silent`: thêm
    "app báo `speech: down` hai lần liên tiếp → `restart speech`".
  - `-DryRun` in `would deploy: web, app (speech untouched)`.
- **MIRROR**: DEPLOY_SCRIPT; `Invoke-Tool`, `Get-ToolOutput`, `Write-DeployLog` sẵn có.
- **GOTCHA**: PowerShell 5.1 (không `&&`, không `??`); `git ls-tree` in đường dẫn có dấu `/` trên
  Windows; băm bằng `[System.Security.Cryptography.SHA256]`. Build web giữa buổi học tốn CPU ~1 phút:
  theo dõi `stt_ms` lần đầu, nếu ảnh hưởng thì cho web cũng chờ.
- **VALIDATE**: trên bản clone tạm với `-DryRun`, 6 commit thử: chỉ web / chỉ app / speech / file dùng
  chung / chỉ test / chỉ README → in đúng tập service theo bảng ở mục 3.

### Task 12: tài liệu
- **ACTION**: README mục "Chạy bằng Docker trên Windows": bảng service, lệnh xem log từng service,
  bảng "đổi gì thì khởi động lại gì"; mục "Chạy": `make speech`. Không chép Caddyfile hay compose vào README.
- **VALIDATE**: mọi lệnh trong README chạy được đúng như viết.

### Pha E — kiểm chứng trên Windows rồi merge

### Task 13: chạy thử ở nhánh, chuyển bản thật
- **ACTION** (người dùng làm trên Windows, lúc không ai học):
  1. Bản clone thử `C:\emma\next` ở nhánh `feat/split-services`; tạo `C:\emma\deploy.paused`;
     `docker compose -f compose.emma.yaml stop app` ở bản thật (nhả GPU: card không chứa nổi hai bộ model).
  2. Trong `C:\emma\next`: `$env:EMMA_PORT=8788; docker compose -p emma-next -f compose.emma.yaml up -d --build`
     (volume riêng `emma-next_*`, DB trống; không bật profile `tunnel`).
  3. Chạy bảng kiểm dưới đây ở `http://localhost:8788`.
  4. `docker compose -p emma-next -f compose.emma.yaml down -v` (chỉ project thử), bật lại bản thật, xoá `deploy.paused`.
  5. Đạt → merge vào `main` và push (lệnh này tới học viên). Lần deploy đầu nạp model một lần (~1-2 phút).
- **Bảng kiểm**:
  - [ ] Học một buổi: nghe đúng, giọng Anh + Việt, ngắt lời, chấm phát âm; VRAM ≤ mức cũ (`nvidia-smi`)
  - [ ] `docker compose restart app` giữa lúc mở trang chủ: trang không báo lỗi, vào lại được sau ≤ 10 s
  - [ ] `docker compose restart speech`: trang chủ, bảng điểm vẫn chạy; bấm học thấy câu "đang khởi động lại"; ~1 phút sau học được
  - [ ] Sửa một chữ trong `web/`, deploy: không container nào khởi động lại (`docker compose ps` giữ nguyên thời gian chạy)
  - [ ] Sửa một prompt, deploy: chỉ `app` có thời gian chạy mới
- **Quay về**: `git revert` commit merge trên `main` rồi push; image cũ còn trong cache nên lên lại trong vài phút. Plan này không có migration DB.

---

## Testing Strategy

### Unit Tests

| Test | Vào | Mong đợi | Ca biên? |
|---|---|---|---|
| `wire` vòng đi-về `SttResult` | kết quả có `words`, `drop_reason`, `None` | bằng bản gốc, kể cả field chẩn đoán | có |
| `FrameReader` | luồng cắt ở từng byte | đủ frame, đúng thứ tự | có |
| `wire.unpack` | đầu dài hơn frame / không phải JSON | `ValueError` | có |
| `Settings` giữ mọi field | | tập field ⊇ danh sách hôm nay | |
| import nhẹ | `import tutor.main` trong tiến trình con | không có mlx/torch/onnxruntime/transformers/kokoro/vieneu | |
| ranh giới service | cây import của `tutor.speech.main` | ⊆ danh sách cho phép của speech | |
| `RemoteStt` khi speech tắt | lỗi kết nối | `SttError` | có |
| `RemoteTts` đóng sớm | thoát vòng `async for` sau phần đầu | engine phía server thấy `stop` | có |
| `/health` app | speech `loading` / `ok` / tắt | field `speech` tương ứng, `status` luôn `ok` | có |
| `LessonGate` | speech chưa `ok` | `ErrorMsg(code="speech_starting", recoverable=True)` | |

### Edge Cases Checklist
- [ ] Âm thanh rỗng / quá dài gửi tới `/v1/stt`, `/v1/pron`
- [ ] `voice` lạ ở `/v1/tts` → 422
- [ ] Speech chết giữa câu TTS → `TtsError`, phụ đề vẫn hiện (hành vi sẵn có)
- [ ] App khởi động trước speech; speech khởi động trước app
- [ ] Hai buổi học cùng gọi STT (model một luồng: xếp hàng như hôm nay)
- [ ] Hợp đồng lệch (`contract` khác) → app log `speech.contract_mismatch`, từ chối bắt đầu buổi học

---

## Validation Commands

```bash
# Mac, phiên Team (không đọc .env), luôn --frozen để uv 0.5.9 không viết lại uv.lock
cd server && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --frozen --no-env-file pytest --cov=tutor --cov-fail-under=80 -q
cd server && uv run --frozen ruff check . && uv run --frozen ruff format --check . && uv run --frozen mypy src
cd web && pnpm -s test:coverage && pnpm -s lint && pnpm -s typecheck
cd server && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --frozen --no-env-file pytest -m models tests/models -q
docker build -f deploy/app.Dockerfile -t emma-app . && docker build -f deploy/web.Dockerfile -t emma-web .
docker compose -f compose.emma.yaml config -q
```
EXPECT: mọi lệnh xanh; `git status` sạch sau khi chạy (đặc biệt `server/uv.lock`).

```powershell
# Windows
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows\emma-deploy.ps1 -DryRun
docker compose -f compose.emma.yaml ps        # cột thời gian chạy cho biết service nào vừa khởi động lại
```

## Acceptance Criteria
- [ ] Commit chỉ đổi `web/` deploy xong mà không container nào khởi động lại, kể cả khi đang có buổi học
- [ ] Commit chỉ đổi mã app khởi động lại đúng `app`; từ lúc dừng tới `/health` ok ≤ 10 s; model không nạp lại
- [ ] Khởi động lại `speech` không làm trang chủ, bảng điểm, trang quản trị lỗi
- [ ] Commit chỉ đổi test / README / `.claude` không khởi động lại gì
- [ ] Mac: `make start` một tiến trình chạy như trước; `make test`, `make lint` xanh, coverage ≥ 80%
- [ ] Độ trễ mỗi lượt (STT, tiếng đầu tiên của Emma) không tăng quá 10 ms so với trước
- [ ] Dữ liệu thật (`emma_emma-data`) và model (`emma_hf-cache`) dùng lại nguyên vẹn sau khi chuyển

## Completion Checklist
- [ ] Không file nào trong `tutor/` ngoài `speech/engines/` import mlx/torch/onnxruntime/kokoro/vieneu ở đầu file
- [ ] Lỗi engine từ xa đi qua `SttError`/`TtsError` như engine tại chỗ
- [ ] Log không chứa lời học viên, token, email
- [ ] Không secret, email, tên học viên trong file mới (repo public)
- [ ] README cập nhật; plan chuyển vào `plans/completed/` kèm báo cáo

## Risks

| Rủi ro | Khả năng | Ảnh hưởng | Giảm thiểu |
|---|---|---|---|
| Thêm một chặng HTTP làm Emma trả lời chậm hơn | Thấp | vài ms mỗi lượt | cùng máy, giữ kết nối; đo ở Task 7, ngưỡng 10 ms |
| Ngắt lời không dừng được TTS qua HTTP | Trung bình | Emma nói đè | test riêng ở Task 5-6; kiểm tay ở Task 7 và 13 |
| App và speech lệch hợp đồng sau một lần deploy lẻ | Thấp | buổi học lỗi | hợp đồng chỉ thêm; `wire.py` là file dùng chung nên đổi nó thì deploy cả hai; app kiểm `contract` |
| Lần chuyển đầu trên máy thật | Trung bình | Emma nghỉ vài phút | làm lúc vắng, `deploy.paused`, chạy thử ở project `emma-next` trước; quay về bằng `git revert` |
| `uv.lock` bị viết lại khi chuyển nhóm phụ thuộc | Trung bình | Mac hoặc image hỏng | khoá bằng uv 0.5.20 trong container; kiểm diff không đổi phiên bản |
| Trang đang mở xin file `/assets` của bản cũ | Thấp | trang trắng | publish không xoá file cũ trong 7 ngày |
| Danh sách cho phép thiếu một file mà speech import | Thấp | image speech không khởi động | test ranh giới bằng `ast`; build image trong Task 9 |
| Cổng speech không có xác thực | Thấp | ai vào được network compose gọi được model | không publish cổng; cloudflared chỉ trỏ `web:80` |

## Notes

- Quyết định mặc định, đổi được trước khi làm: giữ một `pyproject.toml` (không tách repo/package);
  luật lọc STT ở lại trong speech (đổi chúng thì speech khởi động lại, ~4 lần/tháng); Mac mặc định
  vẫn một tiến trình.
- Lợi thêm ngoài downtime: image app còn ~1 GB nên build và rollback nhanh; test trên Windows không
  cần GPU cho phần app; sau này muốn chạy blue/green chỉ còn phải lo phần app nhẹ.
- Bộ nhớ `git-main-only` (commit thẳng `main`) không còn đúng cho việc này: làm ở nhánh, kiểm trên
  Windows, rồi mới merge.
