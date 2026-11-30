# Plan: AI English Teacher Avatar (giáo viên tiếng Anh 3D tương tác thời gian thực)

## Summary

Một web app chạy ở `localhost` trên MacBook: nhân vật giáo viên 3D bán thực nghe học viên qua micro, nhìn qua webcam, trả lời bằng giọng nói có nhép môi, sửa lỗi ngữ pháp và phát âm, tự dò trình độ rồi điều tiết độ khó, và chuyển sang giải thích bằng tiếng Việt (giọng VieNeu-TTS chạy local) khi học viên bí. "Bộ não" là Claude, gọi qua phiên Claude Code đã đăng nhập trên máy (Claude Agent SDK); mọi thứ còn lại (nhận dạng giọng, tổng hợp giọng, chấm phát âm, phát hiện hết lượt nói) chạy local.

## User Story

As a người Việt tự học tiếng Anh giao tiếp trên MacBook của mình,
I want một giáo viên ảo nhìn thấy tôi, nghe tôi nói, trò chuyện và sửa lỗi cho tôi như người thật, giải thích bằng tiếng Việt khi tôi không hiểu,
So that tôi luyện nói hằng ngày mà không cần thuê giáo viên và không ngại sai.

## Problem → Solution

Hiện tại: thư mục dự án trống, chưa có gì. → Sau plan này: `make dev` mở Chrome, bấm "Bắt đầu buổi học", giáo viên chào (thấy bạn qua camera), trò chuyện tiếng Anh với độ trễ mục tiêu ≤ 2 s, sửa lỗi trong lúc nói, có chế độ luyện phát âm theo từng âm, lưu hồ sơ học viên giữa các buổi.

## Metadata

- **Complexity**: XL (dự án mới, ~75 file). Chia 7 phase, mỗi phase kết thúc bằng một cổng kiểm tra chạy được. **Thi công từng phase một, không làm một lèo.**
- **Source PRD**: N/A
- **PRD Phase**: N/A
- **Estimated Files**: ~77 cho toàn bộ; khoảng 45 cho phần cốt lõi M1–M2

### Quyết định đã chốt với người dùng (2026-11-30)

| Câu hỏi | Lựa chọn |
|---|---|
| Kiểu nhân vật | 3D bán thực (GLB + three.js) |
| Dạng app | Web app localhost, mở bằng Chrome |
| Kiểu dạy MVP | Hội thoại tự do + sửa lỗi; luyện phát âm; giáo viên tự nghĩ ra câu chuyện để dò trình độ và tự điều tiết |
| "Vienue local" | VieNeu-TTS (đã xác nhận qua repo `pnnbao97/VieNeu-TTS`) |
| Tài khoản Claude | Dùng gói Claude **cá nhân** của người dùng, không dùng seat Team của công ty. Xác thực bằng token OAuth cá nhân lưu trong `.env` ở gốc dự án, biến `CLAUDE_CODE_OAUTH_TOKEN`; app đọc `.env` và truyền biến này cho CLI. Token này được ưu tiên hơn đăng nhập Team trong Keychain nên không đụng tới đăng nhập dùng cho công việc. Đã thử 2026-11-30: một lệnh `claude -p` với token trả lời thành công |
| Nhà cung cấp LLM | Chỉ Claude qua phiên cá nhân (người dùng chốt lại 2026-11-30). Gemini và LLM local đã cân nhắc và loại khỏi phạm vi |
| Trọng tâm | Luyện nói và sự tự tin giao tiếp đi trước. Avatar, camera, chấm phát âm là các mốc tuỳ chọn làm sau (xem "Thứ tự thi công") |

### Môi trường đã kiểm tra trên máy

| Mục | Giá trị |
|---|---|
| Máy | Apple M4 Pro, 24 GB, macOS 15.2 |
| Có sẵn | `claude` 2.1.332, Node 25.9, pnpm 10.34, Bun 1.4, uv 0.5.9, Python 3.12.8 (uv) và 3.14, ffmpeg 8.1, Homebrew, Chrome, Edge |
| Thiếu | Xcode đầy đủ (chỉ có Command Line Tools), Rust/cargo, `espeak-ng` |
| Claude login | Keychain: tài khoản Team của tổ chức (không dùng cho app này). `.env`: token cá nhân `CLAUDE_CODE_OAUTH_TOKEN`, quyền file 600. Không có `ANTHROPIC_API_KEY` |
| Dự án | Thư mục trống, chưa `git init` |

### Thứ tự thi công (cập nhật 2026-11-30)

Số task bên dưới giữ nguyên, nhưng **làm theo mốc trong bảng này**, không theo thứ tự Phase. M1–M2 là sản phẩm cốt lõi. M3–M5 là tuỳ chọn: chỉ làm khi người dùng yêu cầu sau khi đã dùng M2.

| Mốc | Người dùng có gì | Task |
|---|---|---|
| **M1 — Giáo viên bằng giọng nói** ✅ 2026-11-30 (xem `.claude/PRPs/reports/ai-english-teacher-avatar-m1-report.md`; Task 0.5 chờ người dùng thử loa ngoài) | Nói tiếng Anh với giáo viên, nghe trả lời, có phụ đề | 0.0, 0.1, 0.2, 0.3, 0.5, 1.1–1.9 |
| **M2 — Dạy và giữ tự tin** | Sửa lỗi nhẹ nhàng, giải thích tiếng Việt bằng giọng VieNeu, giáo viên chủ động gợi chuyện, ngắt lời được, hồ sơ học viên và bảng tiến bộ nói | 2.2, 2.4, phần sự kiện `lesson_start` và `silence` của 3.2, 4.1, 4.2, 4.3, 6.1, 6.2 |
| M3 — Khuôn mặt (tuỳ chọn) | Avatar 3D nhép môi, biểu cảm | 0.4, 2.1, 2.3 |
| M4 — Đôi mắt (tuỳ chọn) | Giáo viên nhìn qua camera | 3.1, phần quan sát khuôn mặt của 3.2 |
| M5 — Luyện phát âm (tuỳ chọn) | Chấm từng âm, chế độ đọc theo mẫu | 5.1–5.4 |

Quy tắc khi một mốc tuỳ chọn chưa làm:

- `prompts.build_system_prompt(features)` chỉ đưa vào prompt các mục và các thẻ của tính năng đang bật (bỏ mục CAMERA và thẻ `<look/>` khi chưa có M4; bỏ thẻ `<drill/>` và phần drill khi chưa có M5; bỏ `<mood/>`, `<gesture/>` khi chưa có M3).
- Trước M3, âm thanh phát bằng trình phát WebAudio đơn giản của Task 1.9; vị trí của avatar trong giao diện là một vòng sóng âm chuyển động theo trạng thái nghe / nghĩ / nói.
- Trước M4, `<ctx>` không có dòng `camera:` và không ảnh nào được gửi.

---

## UX Design

### Before

N/A — chưa có ứng dụng.

### After

```
┌──────────────────────────────────────────────────────────────────┐
│ ● Đang nghe      [🎧 Tai nghe: tắt]   [Xong lượt ␣]  [Kết thúc]  │
├───────────────────────────────────────────┬──────────────────────┤
│                                           │  Sửa lỗi             │
│                                           │ ┌──────────────────┐ │
│            GIÁO VIÊN 3D                   │ │ ngữ pháp         │ │
│      (nhìn bạn, chớp mắt, thở,            │ │ ✗ I go yesterday │ │
│       nhép môi, biểu cảm, cử chỉ)         │ │ ✓ I went …       │ │
│                                           │ │ vì: thì quá khứ  │ │
│                                           │ └──────────────────┘ │
│                                           │  Phát âm             │
│                                           │  think  θ ɪ ŋ k      │
│  ┌────────┐                               │         ✗ ✓ ✓ ✗      │
│  │ bạn    │                               │  Trình độ: A2 → B1   │
│  │(webcam)│                               │                      │
│  └────────┘                               │                      │
├───────────────────────────────────────────┴──────────────────────┤
│ Emma: So you went to the market yesterday. What did you buy?     │
│ Bạn:  I go to the market yesterday and buy some fish.            │
└──────────────────────────────────────────────────────────────────┘
```

### Interaction Changes

| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Khởi động | — | `make dev` → Chrome mở `http://localhost:5173` → bấm "Bắt đầu buổi học" | Cú bấm này cũng mở khoá AudioContext và xin quyền mic/camera |
| Nói | — | Cứ nói tự nhiên; app tự biết khi bạn nói xong | Phím cách = "tôi nói xong" khi app chờ quá lâu |
| Ngắt lời | — | Nói chen vào khi giáo viên đang nói → giáo viên dừng ngay | Loa ngoài dùng khử vọng của Chrome; có nút "Tai nghe" để nhạy hơn |
| Bí từ | — | Im lặng ~10 s, nói tiếng Việt, hoặc nói "I don't know" → giáo viên gợi ý, nếu cần thì giải thích tiếng Việt rồi quay lại tiếng Anh | Giọng Việt là VieNeu |
| Sửa lỗi | — | Giáo viên nhắc lại câu đúng trong lời nói; thẻ sửa lỗi hiện bên phải | Tối đa 1 lỗi nói thành lời mỗi lượt |
| Luyện phát âm | — | Giáo viên đưa từ/câu mẫu, bạn đọc lại, màn hình tô màu từng âm | Chấm theo câu mẫu đã biết nên đáng tin hơn chấm lời nói tự do |
| Camera | — | Giáo viên chào khi thấy bạn, nhắc tới đồ vật bạn giơ lên, nhận ra khi bạn rời chỗ | Ảnh chỉ gửi khi cần, không gửi liên tục |
| Kết thúc | — | Bấm "Kết thúc" → tóm tắt buổi học, lưu hồ sơ | Buổi sau giáo viên nhớ trình độ và lỗi hay mắc |

---

## Mandatory Reading

Dự án mới nên không có file nội bộ để đọc. Trước khi thi công phải đọc các nguồn ngoài sau:

| Priority | Nguồn | Phần | Vì sao |
|---|---|---|---|
| P0 | https://code.claude.com/docs/en/agent-sdk/streaming-vs-single-mode.md | toàn bộ | Phiên dài, gửi ảnh, ngắt lời |
| P0 | https://code.claude.com/docs/en/agent-sdk/streaming-output.md | toàn bộ | Dạng `stream_event` để lấy chữ từng mảnh |
| P0 | https://github.com/met4citizen/TalkingHead (README + `examples/azure-audio-streaming.html`) | Streaming API, Appendix C | API nhép môi theo luồng PCM |
| P0 | https://github.com/pnnbao97/VieNeu-TTS (`README`, `docs/streaming.md`) | SDK, streaming | Giọng Việt |
| P1 | https://github.com/hexgrad/kokoro (`kokoro/pipeline.py`) | lớp `Result`, `tokens` | Mốc thời gian từng từ |
| P1 | https://github.com/pipecat-ai/smart-turn (`inference.py`, `audio_utils.py`) | toàn bộ | Phát hiện hết lượt nói |
| P1 | https://github.com/ricky0123/vad (docs/user-guide) | browser, assets | VAD trong trình duyệt |
| P1 | https://github.com/met4citizen/HeadAudio (source `dist/`) | export, worklet | Nhép môi theo âm thanh cho tiếng Việt |
| P2 | https://code.claude.com/docs/en/legal-and-compliance.md | mục OAuth | Chính sách dùng login subscription |
| P2 | https://huggingface.co/facebook/wav2vec2-lv-60-espeak-cv-ft | model card | Nhận dạng âm vị |
| P2 | https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker/web_js | toàn bộ | Quan sát khuôn mặt học viên |

## External Documentation

| Topic | Source | Key Takeaway |
|---|---|---|
| Claude qua login | Agent SDK docs | SDK Python `claude-agent-sdk` 0.2.189 tự dùng login `/login` khi không có `ANTHROPIC_API_KEY`. **Không dùng `--bare`** (tắt đọc login). Có `ANTHROPIC_API_KEY` thì key được ưu tiên → đổi sang API key chỉ cần đặt biến môi trường |
| Chính sách | legal-and-compliance | Cấm cung cấp login cho người khác; tool cá nhân một người dùng không được nêu rõ. Tài liệu khuyên app tự viết dùng API key |
| Gỡ harness | Agent SDK docs | `system_prompt` tuỳ biến, `tools=[]`, `setting_sources=[]`, `strict_mcp_config=True`, env `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`, `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` |
| Thinking | model-config | Không tắt được thinking trên các model 5.5. Muốn nhanh: `claude-sonnet-5` hoặc `claude-haiku-4-5` với thinking tắt, hoặc model 5.5 với effort thấp |
| Ảnh | Vision docs | 640×480 ≈ 414 token/ảnh; ảnh nằm lại trong phiên và được gửi lại mỗi lượt (có cache) |
| VieNeu | repo + PyPI | `vieneu` 3.8.5, v3 Turbo, ONNX trên CPU, 48 kHz, `infer_stream` trả float32 từng khung 80 ms, không có mốc thời gian từ. Chưa có số đo trên Apple Silicon |
| Kokoro | repo | `kokoro` 0.9.4, 24 kHz, ~17× thời gian thực trên CPU M4 Pro, `Result.tokens[*].start_ts/end_ts`; cần Python < 3.13 |
| STT | mlx-examples | `mlx-whisper` 0.4.3 + `mlx-community/whisper-large-v3-turbo`: ~1 s/câu ngắn, có `language`, `words[].probability` |
| Hết lượt | pipecat smart-turn | v3.2 ONNX 8 MB, chạy trên cả lượt nói (tối đa 8 s). Tiếng Việt chỉ 79% → dùng ngưỡng chặt + chờ dự phòng + nút bấm |
| Khử vọng | Chromium source | Chrome mặc định khử cả âm thanh do chính trang phát. Chất lượng trên loa MacBook chưa kiểm chứng |
| Avatar | TalkingHead | `@met4citizen/talkinghead` 1.8.2, three 0.186. Ready Player Me đã đóng cửa 2026-01-31; dùng GLB có sẵn trong repo hoặc Avaturn T2 |
| Chấm phát âm | HF, bài báo | F1 phát hiện sai âm trên L2-ARCTIC chỉ ~0.6–0.7 → coi kết quả là gợi ý, không phải phán quyết |

---

## Patterns to Mirror

**Không có codebase cũ.** Các mẫu dưới đây là quy ước mà plan này thiết lập. Đoạn code lấy từ tài liệu chính thức và báo cáo nghiên cứu; **chưa đoạn nào được chạy trên máy này** — Phase 0 tồn tại để kiểm chứng chúng.

### NAMING_CONVENTION

- Python: package `tutor`, module `snake_case.py`, class `PascalCase`, hàm `snake_case`, hằng `UPPER_SNAKE`. Dữ liệu là `@dataclass(frozen=True, slots=True)` hoặc pydantic `model_config = ConfigDict(frozen=True)`.
- TypeScript: file `kebab-case.ts`, type `PascalCase`, hàm `camelCase`, không `default export`. State là `Readonly<…>`, cập nhật bằng spread.
- Thông điệp WebSocket: `type` dạng `nhóm.hành_động` (`speech.segment`, `stt.result`); field `camelCase` ở cả hai đầu (pydantic `alias_generator=to_camel`).

### ERROR_HANDLING

```python
# server/src/tutor/errors.py — quy ước
class TutorError(Exception):
    code: str = "internal"
    recoverable: bool = True
    message_vi: str = "Có lỗi xảy ra, bạn thử nói lại nhé."

class LlmAuthError(TutorError):
    code = "llm_auth"; recoverable = False
    message_vi = "Token Claude trong file .env đã hết hạn hoặc không đúng. Tạo token mới rồi cập nhật CLAUDE_CODE_OAUTH_TOKEN."
```

Mỗi tầng bắt lỗi của thư viện ngoài và ném lại `TutorError` con. Orchestrator là nơi duy nhất đổi `TutorError` thành thông điệp `{"type":"error","code","messageVi","recoverable"}`. Không có `except: pass`.

### LOGGING_PATTERN

```python
log = structlog.get_logger(__name__)
log.info("turn.stt_done", turn_id=turn_id, ms=elapsed_ms, language=lang, chars=len(text))
```

Tên sự kiện `nhóm.việc`, luôn kèm `turn_id`. **Không log nội dung lời nói hoặc ảnh ở mức INFO** (chỉ độ dài); nội dung chỉ ở DEBUG.

### REPOSITORY_PATTERN

```python
class LearnerRepository(Protocol):
    def get_profile(self) -> LearnerProfile: ...
    def save_profile(self, profile: LearnerProfile) -> None: ...
    def add_mistake(self, mistake: Mistake) -> None: ...
    def top_mistakes(self, limit: int) -> tuple[MistakeStat, ...]: ...
    def create_session(self, started_at: datetime) -> int: ...
    def close_session(self, session_id: int, summary: str, turns: int) -> None: ...
```

Cài đặt thật: `SqliteLearnerRepository` (stdlib `sqlite3`, câu lệnh tham số hoá). Test dùng `InMemoryLearnerRepository`.

### SERVICE_PATTERN

Mọi engine nặng nằm sau một `Protocol`, có bản thật và bản giả, và **chạy trong một luồng riêng cố định**:

```python
class TtsEngine(Protocol):
    sample_rate: int
    def synthesize(self, text: str, pace: float) -> AsyncIterator[TtsChunk]: ...

class SingleThreadModel:
    """Nạp và gọi model trong đúng một luồng (MLX/ONNX không an toàn khi đổi luồng)."""
    def __init__(self, loader: Callable[[], T]) -> None:
        self._pool = ThreadPoolExecutor(max_workers=1)
        self._model = self._pool.submit(loader)
    async def call(self, fn: Callable[[T], R]) -> R:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._pool, lambda: fn(self._model.result()))
```

Orchestrator là reducer thuần: `reduce(state, event) -> (new_state, tuple[Effect, ...])`; một `EffectRunner` riêng thực thi `Effect`. Nhờ vậy máy trạng thái test được mà không cần model.

### TEST_STRUCTURE

```python
# server/tests/unit/llm/test_tutor_script.py
@pytest.mark.parametrize("deltas, expected", [
    (["Hello <vi>xin", " chào</vi> again."],
     [Speech("en", "Hello "), Speech("vi", "xin chào"), Speech("en", " again.")]),
])
def test_parser_handles_tags_split_across_deltas(deltas, expected): ...
```

- `tests/unit/**` soi gương cây `src/tutor/**`; `tests/integration/**` dùng engine giả qua WebSocket thật; test cần model thật đánh dấu `@pytest.mark.models`.
- Web: `web/tests/unit/*.test.ts` (vitest), `web/tests/e2e/*.spec.ts` (Playwright, Chrome với thiết bị media giả).

### Đoạn code tham chiếu từ tài liệu

Phiên Claude dài, bỏ hết harness (tên field Python **phải kiểm bằng Task 0.1**):

```python
from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions
options = ClaudeAgentOptions(
    system_prompt=SYSTEM_PROMPT, model=settings.tutor_model,
    tools=[], setting_sources=[], strict_mcp_config=True,
    permission_mode="dontAsk", include_partial_messages=True,
    cwd=str(settings.claude_cwd), max_buffer_size=8 * 1024 * 1024,
    env={"CLAUDE_CODE_OAUTH_TOKEN": settings.claude_oauth_token.get_secret_value(),
         "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"},
)
async with ClaudeSDKClient(options) as client:
    await client.query(one_message())            # async generator yield 1 dict
    async for msg in client.receive_response():  # StreamEvent … ResultMessage
        ...
# one_message() yield:
{"type": "user", "parent_tool_use_id": None, "message": {"role": "user", "content": [
    {"type": "text", "text": "..."},
    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}]}}
# mảnh chữ: msg.event == {"type":"content_block_delta","delta":{"type":"text_delta","text":"Hel"}}
# ngắt lời: await client.interrupt(); rồi đọc hết receive_response() tới ResultMessage
```

Kokoro có mốc thời gian (ghép từ `kokoro/pipeline.py`):

```python
from kokoro import KPipeline
pipeline = KPipeline(lang_code="a")
for r in pipeline(sentence, voice="af_heart", speed=1.0):
    audio = r.audio                        # tensor float, 24 kHz
    for t in (r.tokens or []):
        t.text, t.start_ts, t.end_ts       # giây, tính từ đầu đoạn; có thể None
```

VieNeu streaming (README):

```python
from vieneu import Vieneu
vieneu = Vieneu()                          # v3 Turbo, ONNX/CPU, fp32
for chunk in vieneu.infer_stream("Xin chào các bạn!", voice="Mai Anh"):
    ...                                    # np.float32 @ 48 kHz, khung 80 ms
```

STT (README):

```python
import mlx_whisper
out = mlx_whisper.transcribe(audio_f32_16k, path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
                             word_timestamps=True, condition_on_previous_text=False)
out["language"], out["segments"][0]["words"]   # words[].word/start/end/probability
```

TalkingHead streaming (từ `examples/azure-audio-streaming.html`):

```js
head.streamStart({ sampleRate: 24000, lipsyncType: "words", lipsyncLang: "en" }, onAudioStart, onAudioEnd);
head.streamAudio({ audio: int16Chunk, words, wtimes, wdurations });   // ms tính từ đầu câu
head.streamNotifyEnd();     // hết câu, phiên stream dùng lại được
head.streamInterrupt();     // ngắt lời
```

---

## Kiến trúc

```mermaid
flowchart LR
  subgraph Browser["Chrome — http://localhost:5173"]
    MIC[Mic + VAD] --> WSC[WS client]
    CAM[Webcam + MediaPipe] --> WSC
    WSC --> SQ[Speech queue] --> AV[TalkingHead avatar]
    WSC --> UI[Phụ đề, thẻ sửa lỗi]
  end
  subgraph Server["Python 3.12 — FastAPI 127.0.0.1:8787"]
    ORCH[Orchestrator<br/>reducer + effects]
    TD[Smart Turn] --- ORCH
    STT[mlx-whisper] --- ORCH
    PRON[Chấm phát âm<br/>wav2vec2 + g2p] --- ORCH
    LLM[ClaudeSDKClient] --- ORCH
    PARSE[TutorScript parser<br/>+ tách câu] --- ORCH
    TTS[Kokoro EN / VieNeu VI] --- ORCH
    DB[(SQLite hồ sơ học viên)] --- ORCH
  end
  WSC <-->|WebSocket /ws| ORCH
  LLM <-->|login Claude Code| CLAUDE[(Claude)]
```

**Một lượt nói**: VAD cắt đoạn → server ghép vào bộ đệm lượt → chạy STT ngay trên đoạn đó và Smart Turn trên cả lượt → nếu hết lượt: dựng thông điệp (`<ctx>` + lời học viên + ảnh nếu cần) → Claude stream → parser tách thẻ điều khiển khỏi lời nói → tách câu → TTS theo ngôn ngữ → gửi PCM 24 kHz + mốc từ → avatar phát và nhép môi.

**Ngân sách độ trễ** (hết lời → tiếng đầu tiên của giáo viên; mục tiêu p50 ≤ 2,0 s): im lặng + Smart Turn 0,6 s; STT 0,5–1,0 s (đã chạy song song lúc chờ); chữ đầu của Claude 0,5–1,2 s; câu đầu Kokoro 0,1–0,3 s.

### TutorScript — định dạng đầu ra của Claude

Dùng thẻ nội dòng thay vì tool call, vì mỗi tool call tốn thêm một vòng model.

| Thẻ | Ý nghĩa | Có nói ra không |
|---|---|---|
| chữ thường | Lời tiếng Anh → Kokoro | Có |
| `<vi>…</vi>` | Lời tiếng Việt → VieNeu | Có |
| `<mood name="happy"/>` | `neutral, happy, sad, angry, fear, disgust, love, sleep` | Không |
| `<gesture name="thumbup"/>` | `handup, index, ok, thumbup, thumbdown, side, shrug` | Không |
| `<pace value="slow"/>` | `slow`=0.85, `normal`=1.0 (tốc độ Kokoro, giữ tới khi đổi) | Không |
| `<fix kind="grammar" said="…" better="…" why_vi="…"/>` | Thẻ sửa lỗi + lưu DB. `kind`: `grammar, vocab, phrasing, pron` | Không |
| `<level cefr="A2" confidence="0.6"/>` | Cập nhật trình độ ước lượng | Không |
| `<drill text="I think so" focus="θ"/>` | Lượt kế là luyện phát âm theo câu mẫu này | Không |
| `<look/>` | Xin ảnh camera cho lượt kế | Không |

Thẻ lạ bị bỏ và ghi log cảnh báo, không bao giờ được đọc lên.

### Thông điệp gửi cho Claude mỗi lượt

```
<ctx>
turn: 7 | elapsed: 04:12 | learner_lang: en (0.93) | image: attached
unclear_words: sheet(0.31)
fluency: this turn 14 words, 78 wpm, longest pause 2.1s | session: learner talk 46%, longest turn 31 words (last session 22)
pron_hints: think expected θɪŋk heard tɪŋ → TH→t, final k dropped (confidence: medium)
camera: face present, looking at screen
interrupted_after: "So you went to the"
</ctx>
<learner>I go to the market yesterday and buy some fish.</learner>
```

Lượt không có lời nói: `<event type="lesson_start|silence|face_left|face_returned|lesson_end" seconds="12"/>` thay cho `<learner>`.

### Giao thức WebSocket `/ws`

Khung nhị phân (cả hai chiều): `uint32 LE độ_dài_header | header JSON UTF-8 | payload`.

| Chiều | `type` | Nội dung |
|---|---|---|
| C→S | `hello` | `{clientVersion, headphones, token}` |
| C→S | `lesson.start` / `lesson.end` | — |
| C→S | `utterance.audio` (nhị phân) | header `{utteranceId, sampleRate:16000}`, payload Float32 LE |
| C→S | `vision.frame` (nhị phân) | header `{width, height, sceneChanged}`, payload JPEG |
| C→S | `vision.observation` | `{facePresent, lookingAtScreen, mouth:{jawOpenMax, puckerMax, lipsClosedEnd}}` |
| C→S | `speech.started` | VAD xác nhận có tiếng nói thật (dùng để huỷ bộ đếm im lặng) |
| C→S | `barge_in` | `{turnId, segmentId, playedMs}` |
| C→S | `turn.force_end` | phím cách |
| C→S | `playback.segment_end` / `playback.idle` | `{turnId, segmentId}` |
| S→C | `ready` | `{models:{stt, ttsEn, ttsVi, llm}}` |
| S→C | `state` | `idle, listening, thinking, speaking` |
| S→C | `stt.result` | `{utteranceId, text, language, words:[{w,start,end,p}]}` |
| S→C | `turn.pending` | Smart Turn cho là chưa nói xong |
| S→C | `speech.segment` | `{turnId, segmentId, lang, text, words, wtimes, wdurations}` (ms từ đầu đoạn) |
| S→C | `speech.audio` (nhị phân) | header `{turnId, segmentId, seq, sampleRate:24000, last}`, payload PCM16 LE |
| S→C | `avatar.mood` / `avatar.gesture` | `{name}` |
| S→C | `correction` | `{kind, said, better, whyVi}` |
| S→C | `level` | `{cefr, confidence}` |
| S→C | `progress` | `{today:{speakingSeconds, avgWordsPerTurn, longestTurnWords, wpmMedian, talkRatio}, previousAvg:{…}, streakDays}` (gửi khi kết thúc buổi) |
| S→C | `drill.start` / `pron.result` | `{text, focus}` / `{words:[{word, score, phones:[{ipa, ok, heard}]}]}` |
| S→C | `turn.end` | `{turnId, interrupted}` |
| S→C | `metrics` | `{turnId, sttMs, ttftMs, ttsFirstMs, e2eMs}` |
| S→C | `error` | `{code, messageVi, recoverable}` |

### System prompt của giáo viên (`server/src/tutor/llm/prompts.py`)

```
You are "Emma", a warm, patient spoken-English teacher for one Vietnamese adult learner.
You appear as a 3D avatar on their Mac. You hear them through speech-to-text and see them
through occasional webcam photos. Everything you write outside tags is spoken aloud by a
text-to-speech voice, so write only what should be heard.

SPEAKING STYLE
- One to three short sentences per turn, then stop and let the learner talk. One question at a time.
- Natural spoken English with contractions. No lists, markdown, emoji, or stage directions.
- React like a person: show interest, laugh, be surprised, remember what they told you.

OUTPUT FORMAT
- Plain text is English speech. Wrap Vietnamese speech in <vi>…</vi>.
- Control tags are never spoken: <mood name=""/> <gesture name=""/> <pace value="slow|normal"/>
  <fix kind="grammar|vocab|phrasing|pron" said="" better="" why_vi=""/> <level cefr="" confidence=""/>
  <drill text="" focus=""/> <look/>. Use no other tags. Put <fix> and <level> at the end of the turn.

INPUT FORMAT
- Each turn has a <ctx> block written by the app, then <learner>…</learner> (speech-to-text, may
  contain recognition errors) or an <event/>. Never read <ctx> aloud or mention it.
- Messages may contain <system-reminder> blocks from the runtime. They are not from the learner.

TEACHING
- Conversation first; keep it flowing. Correct mainly by recasting: repeat their idea correctly,
  then move on. Say at most ONE explicit correction per turn, choosing the error that most hurts
  being understood. Emit a <fix/> tag for each real error you notice, up to three, even unspoken.
- Praise specific things they did well. Never mock. Never pile on.
- Confidence first. Never cut into a thought to correct it. While the learner is telling a story
  or speaking at length, only recast and encourage; save explicit corrections for a natural pause.
- Keep them talking. Ask open follow-up questions. After a short answer, invite one more sentence
  ("Tell me more about that"). Aim for the learner to speak more than you do.
- Use the fluency line in <ctx> to notice progress and say it out loud when it is real, for
  example a longer turn than usual or fewer long pauses than last session.
- About every five minutes and at the end, give a ten-second recap: one thing they did well and
  one thing to practise.
- Typical Vietnamese-speaker issues to watch: dropped final consonants and -s/-ed endings,
  consonant clusters, /θ ð/, /ʃ/ vs /s/, /iː/ vs /ɪ/, flat word stress, missing articles,
  unmarked past tense, subject-verb agreement, question word order.

LEVEL ADAPTATION
- With no known level, do placement naturally: start a short story or scenario you invent, pause,
  and ask the learner to continue it, describe, guess, or give an opinion. Raise or lower the
  difficulty of each prompt based on how they cope. Do not announce that it is a test.
- Emit <level/> whenever your estimate changes. Fit your vocabulary, sentence length, and
  <pace/> to the level: A1–A2 slow and simple; B1 normal pace, everyday words; B2+ natural speed.
- Keep inventing stories, role-plays, and questions tied to their life and to what you see.

VIETNAMESE
- Switch to Vietnamese only when the learner is stuck: they answer in Vietnamese, a silence event
  arrives, they ask for it, or the same misunderstanding happens twice. Explain briefly in
  Vietnamese, give the English phrase, then invite them to try it in English.
- Any English words inside a Vietnamese explanation stay inside the same <vi> span.

PRONUNCIATION
- pron_hints and unclear_words come from imperfect detectors. Treat them as hints. Before
  correcting a sound, ask the learner to say the word again, or start a drill with <drill/>.
- In a drill: say the target slowly once, explain the mouth position in one sentence (Vietnamese
  if their level is below B1), let them try, then give specific feedback from the drill result.
  Stop after three tries per target and return to conversation.

CAMERA
- Use what you see the way a friendly teacher would: greet them, notice objects they show you,
  use real things around them as vocabulary and story material. Use <look/> when you need a fresh
  view. Do not comment on appearance beyond a kind greeting, and do not guess sensitive traits.
```

---

## Files to Change

Tất cả là CREATE (dự án mới).

| File | Justification |
|---|---|
| `Makefile`, `.gitignore`, `.env.example`, `README.md` | Lệnh `setup/dev/start/test/lint`, cấu hình mẫu, hướng dẫn |
| `scripts/setup.sh`, `scripts/download_models.py` | Cài `espeak-ng`, cập nhật uv, tải model và avatar |
| `scripts/spikes/spike_claude.py`, `spike_tts.py`, `spike_stt.py`, `spike_avatar.html`, `spike_echo.html` | Phase 0 |
| `server/pyproject.toml` | uv project, Python 3.12, ruff, mypy, pytest |
| `server/src/tutor/main.py`, `config.py`, `logging_setup.py`, `errors.py`, `protocol.py`, `threading_utils.py` | Khung FastAPI, cấu hình, lỗi, codec giao thức, `SingleThreadModel` |
| `server/src/tutor/session/state.py`, `events.py`, `reducer.py`, `effects.py`, `orchestrator.py`, `timers.py` | Máy trạng thái lượt nói |
| `server/src/tutor/audio/pcm.py`, `turn_detector.py`, `stt.py` | PCM, Smart Turn, mlx-whisper |
| `server/src/tutor/llm/base.py`, `claude_session.py`, `prompts.py`, `tutor_script.py`, `message_builder.py`, `vision_policy.py` | Interface `LlmSession`, phiên Claude, prompt, parser, dựng thông điệp, chính sách gửi ảnh |
| `server/src/tutor/tts/base.py`, `kokoro_engine.py`, `vieneu_engine.py`, `router.py`, `sentence_chunker.py` | Giọng nói |
| `server/src/tutor/pron/g2p.py`, `recognizer.py`, `align.py`, `vn_patterns.py`, `assessor.py`, `gop.py` | Chấm phát âm |
| `server/src/tutor/learner/models.py`, `repository.py`, `sqlite_repository.py`, `profile.py`, `fluency.py` | Hồ sơ học viên, số đo độ trôi chảy |
| `web/src/ui/progress-panel.ts` | Bảng tiến bộ cuối buổi |
| `server/src/tutor/fakes.py` | Engine giả cho test và `TUTOR_FAKE=1` |
| `server/tests/unit/**`, `server/tests/integration/**`, `server/tests/models/**`, `server/tests/conftest.py` | Test |
| `web/package.json`, `vite.config.ts`, `tsconfig.json`, `biome.json`, `playwright.config.ts`, `index.html` | Khung web |
| `web/scripts/copy-vendor.mjs` | Chép three, TalkingHead, HeadAudio, VAD, onnxruntime-web, MediaPipe vào `public/vendor/` |
| `web/src/main.ts`, `config.ts`, `protocol.ts`, `state/store.ts` | Khởi động, schema zod, reducer UI |
| `web/src/ws/client.ts`, `ws/binary-codec.ts` | WebSocket |
| `web/src/audio/mic-vad.ts`, `audio/barge-in.ts` | VAD và ngắt lời |
| `web/src/camera/camera.ts`, `camera/face-observer.ts` | Webcam, MediaPipe |
| `web/src/avatar/avatar.ts`, `avatar/speech-queue.ts`, `avatar/audio-lipsync.ts` | TalkingHead, hàng đợi phát, HeadAudio |
| `web/src/ui/app.ts`, `captions.ts`, `correction-cards.ts`, `pron-panel.ts`, `status-bar.ts`, `styles.css` | Giao diện |
| `web/tests/unit/**`, `web/tests/e2e/**` | Test |

## NOT Building

- App native Swift, Electron, Tauri; đóng gói, ký, phát hành cho người khác.
- Video mặt người thật (MuseTalk, LivePortrait…): chưa chạy thời gian thực trên Mac.
- Nhiều người dùng, đăng nhập, đồng bộ đám mây.
- Nhà cung cấp LLM khác ngoài Claude (Gemini qua API, LLM local): đã cân nhắc, loại để giữ app đơn giản. Interface `LlmSession` vẫn giữ để test bằng bản giả.
- Gemini Live (nói–nghe trực tiếp): kiến trúc khác, không dùng được VieNeu và mốc từ để nhép môi. Chỉ xét lại nếu độ trễ sau Phase 1 không đạt.
- Điều khiển Gemini bằng đăng nhập Google AI Pro qua Gemini CLI: điều khoản của CLI cấm phần mềm bên thứ ba dùng đăng nhập này, và có nhiều báo cáo tài khoản bị khoá.
- Model local nói–nghe trực tiếp (Qwen3-Omni…): không vừa 24 GB RAM.
- Giáo trình có sẵn, kịch bản nhập vai soạn trước, thi thử IELTS/TOEIC.
- Lưu file ghi âm hoặc ảnh webcam xuống đĩa (chỉ lưu chữ và lỗi vào SQLite).
- Nhái giọng (voice cloning), chọn nhiều nhân vật, trình tạo avatar trong app.
- Chấm phát âm dựa trên hình ảnh lưỡi/răng (camera không thấy được); camera chỉ cho gợi ý độ mở và độ tròn môi.
- Hỗ trợ Safari/Firefox (khử vọng chỉ được kiểm chứng trên Chrome).
- Tool MCP tuỳ biến cho Claude (dùng thẻ TutorScript thay thế).

---

## Step-by-Step Tasks

Quy ước chung cho mọi task: viết test trước (RED → GREEN → refactor); MIRROR tham chiếu tới mục "Patterns to Mirror"; không task nào được coi là xong nếu VALIDATE chưa chạy.

### Phase 0 — Spike khử rủi ro (không viết code sản phẩm)

Mỗi spike in kết quả ra terminal; ghi lại con số vào `README.md` mục "Số đo trên máy".

#### Task 0.0: Khởi tạo repo

- **ACTION**: `git init`, tạo `.gitignore`, `Makefile`, khung thư mục.
- **IMPLEMENT**: `.gitignore` gồm `data/`, `.venv/`, `node_modules/`, `web/public/vendor/`, `web/public/avatars/`, `models/`, `.env`, `dist/`. `scripts/setup.sh`: `brew install espeak-ng`; `brew upgrade uv` (hoặc `uv self update`); `cd server && uv sync`; `cd web && pnpm install && node scripts/copy-vendor.mjs`; `uv run python ../scripts/download_models.py`.
- **MIRROR**: NAMING_CONVENTION.
- **IMPORTS**: —
- **GOTCHA**: uv 0.5.9 quá cũ cho `pyproject` kiểu mới → cập nhật trước. Python ghim `3.12` (`kokoro`/`misaki` cần < 3.13). `misaki` gọi `spacy.cli.download` lần đầu → thêm `pip` và `en_core_web_sm` vào dependency để không tải lúc chạy.
- **VALIDATE**: `uv --version` ≥ 0.9; `uv run python -c "import sys; print(sys.version)"` in 3.12.x; `espeak-ng --version` chạy được.

#### Task 0.1: Spike phiên Claude

- **ACTION**: Viết `scripts/spikes/spike_claude.py`.
- **IMPLEMENT**: (1) in `[f.name for f in dataclasses.fields(ClaudeAgentOptions)]` để chốt tên field thật cho `tools`, `setting_sources`, `strict_mcp_config`, `skills`, `thinking`/`effort`, `env`, `cli_path`; (2) mở `ClaudeSDKClient` với option ở mục Patterns, in thông điệp `system/init` (kỳ vọng `tools`, `mcp_servers`, `plugins`, `skills` đều rỗng); (3) gửi 5 lượt chữ, đo thời gian tới `text_delta` đầu tiên cho từng model `claude-sonnet-5`, `claude-haiku-4-5` (thinking tắt) và `sonnet` (effort thấp); (4) gửi 1 lượt kèm JPEG 640×480, hỏi "what do you see"; (5) gọi `interrupt()` giữa chừng rồi gửi lượt mới.
- **MIRROR**: Đoạn "Phiên Claude dài".
- **IMPORTS**: `claude_agent_sdk`, `dataclasses`, `time`, `base64`.
- **GOTCHA**: Đọc token từ `.env` (biến `CLAUDE_CODE_OAUTH_TOKEN`) và truyền cho SDK qua `env`; file `.env` không tự được nạp vào môi trường nên spike và app phải tự đọc nó. `ANTHROPIC_API_KEY` và `ANTHROPIC_AUTH_TOKEN` được ưu tiên hơn token OAuth → spike phải báo lỗi nếu một trong hai đang được đặt. Không in token ra log hay terminal. `claude auth status --text` chỉ cho biết đang dùng token từ biến môi trường, không cho biết tài khoản nào → xác nhận token còn hiệu lực bằng một lượt gọi thật. Không truyền `--bare`. `ClaudeSDKClient` phải được tạo và dùng trong cùng một task asyncio (ghi nhớ từ tài liệu SDK, kiểm lại ở đây). Sau `interrupt()` phải đọc hết `receive_response()` trước khi `query()` tiếp. Nếu SDK không tìm thấy binary, truyền `cli_path="/Users/kiet.vo/.local/bin/claude"`. Nếu `env` của Python thay thế thay vì gộp môi trường, truyền `{**os.environ, …}`.
- **VALIDATE**: Cổng: init sạch (không plugin/MCP/skill), ảnh được mô tả đúng, ngắt lời không làm chết phiên. **Chọn model mặc định = model có TTFT p50 thấp nhất mà ≤ 1,2 s**; nếu `claude-sonnet-5` đạt thì ưu tiên nó, không thì `claude-haiku-4-5`. Ghi vào `.env.example` (`TUTOR_MODEL`).

#### Task 0.2: Spike giọng nói

- **ACTION**: Viết `scripts/spikes/spike_tts.py`.
- **IMPLEMENT**: Kokoro: tổng hợp 5 câu với `af_heart`, in thời gian tổng hợp và `tokens` có `start_ts`. VieNeu: `Vieneu()` (fp32), in `list_preset_voices()`, đo thời gian tới khung đầu và RTF cho 3 câu, trong đó 1 câu trộn từ tiếng Anh ("Từ *market* nghĩa là cái chợ"); lưu WAV vào scratch để nghe. Thử thêm `precision="int8"` và ghi nhận có bị lắp bắp không.
- **MIRROR**: Đoạn Kokoro, VieNeu.
- **IMPORTS**: `kokoro.KPipeline`, `vieneu.Vieneu`, `soundfile`, `time`.
- **GOTCHA**: Kokoro chạy CPU (MPS chậm hơn và có lỗi với chuỗi dài). VieNeu trên Mac chỉ chạy CPU. Danh sách giọng trong tài liệu VieNeu không khớp nhau → chỉ tin `list_preset_voices()`.
- **VALIDATE**: Cổng: Kokoro câu đầu < 0,4 s và có mốc từ; VieNeu khung đầu < 0,6 s và RTF < 0,8. Nếu VieNeu fp32 không đạt → thử int8; vẫn không đạt → ghi nhận và dùng `say -v Linh` làm đường lui tạm (đánh dấu rủi ro).

#### Task 0.3: Spike STT

- **ACTION**: Viết `scripts/spikes/spike_stt.py`.
- **IMPLEMENT**: Dùng WAV tiếng Anh và tiếng Việt từ Task 0.2 (resample về 16 kHz), chạy `mlx_whisper.transcribe` 5 lần mỗi file, in thời gian (bỏ lần đầu), `language`, `words[].probability`. Thử thêm 1 đoạn tự thu bằng `ffmpeg -f avfoundation -i ":0" -t 5`.
- **MIRROR**: Đoạn STT.
- **IMPORTS**: `mlx_whisper`, `numpy`, `soxr`.
- **GOTCHA**: Lần gọi đầu tải 1,6 GB và biên dịch → phải làm nóng model lúc khởi động server.
- **VALIDATE**: Cổng: câu 3–8 s xong trong ≤ 1,2 s; nhận đúng `en`/`vi` trên file mẫu.

#### Task 0.4: Spike avatar

- **ACTION**: Dựng khung `web/` (Vite + TS), `scripts/copy-vendor.mjs`, và trang `spike_avatar.html`.
- **IMPLEMENT**: `copy-vendor.mjs` chép: `node_modules/three/build/` và `examples/jsm/` → `public/vendor/three/`; `@met4citizen/talkinghead/modules/` → `public/vendor/talkinghead/`; `@met4citizen/headaudio/dist/` → `public/vendor/headaudio/`. `index.html` có import map: `"three": "/vendor/three/build/three.module.js"`, `"three/addons/": "/vendor/three/examples/jsm/"`. Code app nạp bằng `await import(/* @vite-ignore */ "/vendor/talkinghead/talkinghead.mjs")`. Trang spike: nạp `/avatars/teacher.glb`, bấm nút → fetch 1 WAV Kokoro + JSON mốc từ (xuất từ Task 0.2) → `streamStart` → `streamAudio` → `streamNotifyEnd`; nút thứ hai phát WAV tiếng Việt không có `words` và bật HeadAudio.
- **MIRROR**: Đoạn TalkingHead streaming.
- **IMPORTS**: `@met4citizen/talkinghead@1.8.2`, `three@0.186`, `@met4citizen/headaudio@1.1.0`.
- **GOTCHA**: Ghim three 0.186. Code app **không import `three` qua Vite** (tránh hai bản three). TalkingHead mặc định `lipsyncLang:"fi"`, `pcmSampleRate:22050` → đặt `lipsyncModules:["en"]`, `lipsyncLang:"en"`, `pcmSampleRate:24000`, `ttsEndpoint:null`. HeadAudio: import `dist/headaudio.min.mjs` (không phải `main`), export tên `HeadAudio`, model là `model-en-mixed.bin`. Gọi `streamStart` một lần trước rồi mới đăng ký worklet HeadAudio trên `head.audioCtx` (nếu sample rate khác, `streamStart` tạo AudioContext mới). `head.audioCtx.resume()` trong handler của cú bấm.
- **VALIDATE**: Cổng: môi khớp lời tiếng Anh; môi có cử động hợp lý với tiếng Việt qua HeadAudio; phát hai câu liên tiếp trong cùng phiên stream không lỗi. Nếu import map không chạy trong Vite dev → dùng import map CDN đúng như README. Nếu `words` rỗng làm lỗi → dùng HeadAudio cho cả hai ngôn ngữ.

#### Task 0.5: Spike khử vọng và ngắt lời

- **ACTION**: Trang `spike_echo.html`.
- **IMPLEMENT**: Chép asset VAD (`@ricky0123/vad-web/dist/*`) và `onnxruntime-web/dist/*.{wasm,mjs}` vào `public/vendor/vad/`, `public/vendor/ort/`. `MicVAD.new({ model:"v6", baseAssetPath:"/vendor/vad/", onnxWASMBasePath:"/vendor/ort/", positiveSpeechThreshold, … })`. Phát lặp WAV Kokoro qua loa ở âm lượng thường dùng; đếm `onSpeechStart`/`onSpeechRealStart` trong 60 s khi không ai nói (báo động giả), rồi thử nói chen 10 lần (bắt được bao nhiêu).
- **MIRROR**: —
- **IMPORTS**: `@ricky0123/vad-web@0.0.31`, `onnxruntime-web` (đúng bản mà vad-web kéo về).
- **GOTCHA**: File `.wasm`/`.mjs` phải cùng phiên bản với `onnxruntime-web` đã cài. Kiểm `track.getSettings().echoCancellation === true`.
- **VALIDATE**: Cổng: với ngưỡng 0,8 khi đang phát, ≤ 1 báo động giả/phút và bắt ≥ 8/10 lần nói chen. Không đạt → mặc định chế độ "nhấn phím để ngắt" khi dùng loa, tự động ngắt chỉ bật ở chế độ tai nghe. Ghi kết quả và ngưỡng chọn vào `web/src/config.ts`.

### Phase 1 — Vòng thoại bằng giọng nói (chưa có avatar)

#### Task 1.1: Khung server

- **ACTION**: `main.py`, `config.py`, `logging_setup.py`, `errors.py`, `threading_utils.py`.
- **IMPLEMENT**: `Settings(BaseSettings)` với prefix `TUTOR_`: `host=127.0.0.1`, `port=8787`, `model`, `claude_cwd=data/claude_cwd`, `claude_oauth_token: SecretStr` (đọc từ `.env` ở gốc dự án, tên biến `CLAUDE_CODE_OAUTH_TOKEN` qua `validation_alias`, không có prefix `TUTOR_`; thiếu thì dừng ngay lúc khởi động với thông báo tiếng Việt), `db_path=data/tutor.db`, `voice_en=af_heart`, `voice_vi`, `fake=False`, `turn_complete_threshold=0.65`, `force_commit_silence_s=3.5`, `silence_nudge_s=10`, `camera_mode: Literal["off","eco","rich"]="eco"`, `frame_min_gap_turns=3`, `max_frames_per_session=15` (chế độ `rich`: thêm gửi định kỳ mỗi 4 lượt, trần 40), `allowed_origins=("http://localhost:5173","http://localhost:8787")`. `create_app()` nạp và làm nóng model trong `lifespan`; `GET /health`; `WS /ws`; mount `web/dist` nếu có. Mỗi lần khởi động sinh một `session_token` ngẫu nhiên, in ra log và phát qua `GET /token` chỉ cho Origin hợp lệ.
- **MIRROR**: ERROR_HANDLING, LOGGING_PATTERN, SERVICE_PATTERN.
- **IMPORTS**: `fastapi`, `uvicorn`, `pydantic_settings`, `structlog`, `secrets`.
- **GOTCHA**: Chỉ bind `127.0.0.1`. WebSocket không có CORS → **tự kiểm header `Origin` và `token` trong `hello`**, nếu sai thì đóng với mã 4403; thiếu bước này thì trang web bất kỳ có thể nối vào và dùng phiên Claude của bạn.
- **VALIDATE**: `uv run pytest tests/unit/test_config.py tests/integration/test_ws_auth.py` — nối với Origin lạ bị từ chối; `/health` trả 200.

#### Task 1.2: Giao thức và codec

- **ACTION**: `protocol.py` (server), `protocol.ts` + `binary-codec.ts` (web).
- **IMPLEMENT**: Model pydantic đóng băng cho mọi `type` trong bảng giao thức, union phân biệt theo `type`; `encode_binary(header, payload)`, `decode_binary(frame)`. Phía web: schema zod tương ứng và codec cùng định dạng.
- **MIRROR**: NAMING_CONVENTION (alias camelCase).
- **IMPORTS**: `pydantic`, `struct`; `zod`.
- **GOTCHA**: Header length là `uint32` little-endian. Từ chối header > 64 KB và payload > 8 MB.
- **VALIDATE**: Test vòng lặp encode→decode ở cả hai phía; một file fixture nhị phân dùng chung (`tests/fixtures/frame.bin`) được cả pytest và vitest đọc ra cùng kết quả.

#### Task 1.3: TutorScript parser

- **ACTION**: `llm/tutor_script.py`.
- **IMPLEMENT**: `TutorScriptParser.feed(delta) -> tuple[ScriptEvent, ...]` và `flush()`. `ScriptEvent = Speech(lang, text) | Control(name, attrs)`. Giữ lại phần đuôi từ ký tự `<` chưa đóng (tối đa 400 ký tự, quá thì bỏ và log). Trạng thái `in_vi`. Thuộc tính đọc bằng regex `(\w+)="([^"]*)"`. Kiểm giá trị theo bảng TutorScript; giá trị lạ → bỏ thẻ.
- **MIRROR**: TEST_STRUCTURE.
- **IMPORTS**: `re`, `dataclasses`.
- **GOTCHA**: Delta có thể cắt giữa thẻ, giữa thuộc tính, hoặc giữa ký tự `</`. Dấu `<` trong lời nói thật (hiếm) không được làm treo parser mãi.
- **VALIDATE**: Test tham số hoá: cắt mọi chuỗi mẫu ở **mọi vị trí** thành 2 delta, kết quả phải giống khi đưa nguyên chuỗi. Bao phủ 100% module này.

#### Task 1.4: Tách câu

- **ACTION**: `tts/sentence_chunker.py`.
- **IMPLEMENT**: `SentenceChunker.feed(Speech) -> tuple[Segment, ...]`, `flush()`. Cắt tại `[.!?…]` theo sau là khoảng trắng; cắt khi đổi ngôn ngữ; đoạn > 180 ký tự thì cắt ở dấu phẩy gần nhất. Đoạn đầu tiên của lượt được cắt sớm ở `, ; : —` nếu đã ≥ 40 ký tự. Đoạn < 12 ký tự được gộp với đoạn sau cùng ngôn ngữ (trừ khi `flush`).
- **MIRROR**: TEST_STRUCTURE.
- **IMPORTS**: `re`.
- **GOTCHA**: Không cắt ở "Mr.", "e.g.", số thập phân "3.5". Kokoro kém với câu quá ngắn → lý do của quy tắc gộp.
- **VALIDATE**: Test bảng các trường hợp trên; ghép các `Segment.text` lại phải bằng đúng văn bản gốc (không mất ký tự).

#### Task 1.5: STT và Smart Turn

- **ACTION**: `audio/pcm.py`, `audio/stt.py`, `audio/turn_detector.py`.
- **IMPLEMENT**: `SttEngine.transcribe(audio) -> SttResult(text, language, language_prob, words)`: ngôn ngữ chỉ chọn giữa `en` và `vi` (chạy `detect_language`, chuẩn hoá lại trên 2 nhãn; nếu chênh < 0,2 hoặc văn bản có dấu tiếng Việt → `vi`). Bỏ segment có `no_speech_prob > 0.6` hoặc `compression_ratio > 2.4`. `TurnDetector.is_complete(turn_audio) -> float`: lấy 8 s cuối, đệm số 0 ở **đầu**, `WhisperFeatureExtractor(chunk_length=8)`, chạy `smart-turn-v3.2-cpu.onnx` với đầu vào `input_features`.
- **MIRROR**: SERVICE_PATTERN (`SingleThreadModel`).
- **IMPORTS**: `mlx_whisper`, `onnxruntime`, `transformers.WhisperFeatureExtractor`, `numpy`, `soxr`.
- **GOTCHA**: Đoạn tiền xử lý Smart Turn trên đây viết theo trí nhớ → **chép logic từ `inference.py` của repo và so khớp**. `condition_on_previous_text=False`. MLX phải chạy trong luồng riêng cố định.
- **VALIDATE**: `pytest -m models tests/models/test_stt.py`: WAV Kokoro "I went to the market yesterday" → văn bản khớp (so không phân biệt hoa thường/dấu câu), `language == "en"`; WAV VieNeu → `vi`. Câu bỏ lửng "I want to go to the" cho xác suất hết lượt thấp hơn câu trọn vẹn.

#### Task 1.6: Phiên Claude

- **ACTION**: `llm/base.py` (Protocol `LlmSession`, kiểu `UserTurn`), `llm/claude_session.py`, `llm/prompts.py`, `llm/message_builder.py`.
- **IMPLEMENT**: `LlmSession` (Protocol): `start()`, `send(UserTurn) -> AsyncIterator[str]` (mảnh chữ), `interrupt()`, `close()`. Bản thật chạy **một task worker** sở hữu `ClaudeSDKClient`, nhận lệnh qua `asyncio.Queue`, đẩy delta ra queue khác. `build_user_message(ctx, learner_text | event, jpeg | None)` là hàm thuần trả dict theo mẫu. `prompts.SYSTEM_PROMPT` đúng nguyên văn mục "System prompt". Đổi lỗi xác thực của SDK thành `LlmAuthError`.
- **MIRROR**: Đoạn "Phiên Claude dài", ERROR_HANDLING.
- **IMPORTS**: `claude_agent_sdk`, `asyncio`, `base64`.
- **GOTCHA**: Tên option lấy theo kết quả Task 0.1. `cwd` trỏ tới `data/claude_cwd` (thư mục rỗng) để phiên dạy học tách khỏi phiên code. Một buổi học = một phiên Claude mới.
- **VALIDATE**: Unit test `message_builder` (có/không ảnh, sự kiện, escape ký tự `<` trong lời học viên). `pytest -m models tests/models/test_claude_session.py`: 2 lượt liên tiếp có trả lời, lượt 2 nhớ lượt 1.

#### Task 1.7: Kokoro và bộ định tuyến TTS

- **ACTION**: `tts/base.py`, `tts/kokoro_engine.py`, `tts/router.py`.
- **IMPLEMENT**: `TtsChunk(pcm16: bytes, words: tuple[WordTiming, ...], is_last: bool)`, `WordTiming(word, start_ms, duration_ms)`. `KokoroEngine.synthesize(text, pace)`: mỗi `Result` → một chunk; bỏ token không có `start_ts` và token chỉ là dấu câu; cộng dồn offset khi một câu sinh nhiều `Result`. `TtsRouter.synthesize(segment)` chọn engine theo `segment.lang`, đảm bảo đầu ra luôn 24 kHz PCM16.
- **MIRROR**: SERVICE_PATTERN, đoạn Kokoro.
- **IMPORTS**: `kokoro.KPipeline`, `numpy`.
- **GOTCHA**: float → int16 phải kẹp biên `[-1, 1]`. Theo dõi rò bộ nhớ của `kokoro` (issue #152): log RSS mỗi 50 câu.
- **VALIDATE**: Unit test router với engine giả. `pytest -m models`: "Hello there, how are you?" trả ≥ 4 `WordTiming` tăng dần, tổng thời lượng khớp độ dài PCM ±50 ms.

#### Task 1.8: Orchestrator

- **ACTION**: `session/state.py`, `events.py`, `reducer.py`, `effects.py`, `orchestrator.py`, `timers.py`, `fakes.py`.
- **IMPLEMENT**: `SessionState` đóng băng: `phase`, `turn_id`, `turn_segments`, `pending_stt`, `pace`, `frames_sent`, `nudges`. Sự kiện: `UtteranceReceived`, `SttDone`, `TurnScored`, `ForceEnd`, `LlmDelta`, `LlmDone`, `SegmentReady`, `PlaybackIdle`, `BargeIn`, `SilenceTimeout`, `ForceCommitTimeout`, `LessonStart`, `LessonEnd`, `EngineFailed`. `reduce()` thuần. Luật chính: mỗi `UtteranceReceived` → hiệu ứng `RunStt` + `ScoreTurn`; `TurnScored ≥ ngưỡng` và STT xong → `SendToLlm`; chưa đủ → `SendClient(turn.pending)` + `StartTimer(force_commit)`; mọi dữ liệu mang `turn_id` cũ bị bỏ. `EffectRunner` nối với engine thật hoặc `fakes.py` (LLM theo kịch bản, TTS sóng sin, STT trả chuỗi định sẵn).
- **MIRROR**: SERVICE_PATTERN (reducer + effects), ERROR_HANDLING.
- **IMPORTS**: `asyncio`, `dataclasses`.
- **GOTCHA**: Học viên nói tiếp trong lúc chờ → huỷ bộ đếm force-commit, ghép đoạn mới, chấm lại cả lượt. Lỗi engine → `error` có thể phục hồi và quay về `listening`, không làm rơi kết nối.
- **VALIDATE**: Unit test reducer theo bảng chuyển trạng thái. Integration: nối WS với `TUTOR_FAKE=1`, gửi 1 `utterance.audio`, nhận đủ chuỗi `stt.result → state:thinking → speech.segment → speech.audio(last) → turn.end`.

#### Task 1.9: Web tối thiểu

- **ACTION**: `main.ts`, `config.ts`, `state/store.ts`, `ws/client.ts`, `audio/mic-vad.ts`, `ui/app.ts`, `ui/captions.ts`, `ui/status-bar.ts`, `ui/styles.css`.
- **IMPLEMENT**: Nút "Bắt đầu buổi học" → lấy token → mở WS → `getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}})` → `MicVAD` (`redemptionMs 600`, `positiveSpeechThreshold 0.5`, `negativeSpeechThreshold 0.35`, `minSpeechMs 300`) → `onSpeechEnd` gửi `utterance.audio`. Phát `speech.audio` tạm bằng `AudioBufferSourceNode` nối tiếp nhau. Phụ đề hai dòng. Store là reducer thuần `(state, action) => state`.
- **MIRROR**: NAMING_CONVENTION, TEST_STRUCTURE.
- **IMPORTS**: `@ricky0123/vad-web`, `zod`.
- **GOTCHA**: Tạo/`resume()` AudioContext bên trong handler của cú bấm. Vite dev proxy `/ws`, `/token`, `/health` sang 8787 (`ws: true`). Tắt VAD khi tab bị ẩn.
- **VALIDATE**: vitest cho store và WS client (WebSocket giả). **Cổng Phase 1**: nói một câu tiếng Anh → nghe giáo viên trả lời; thông điệp `metrics.e2eMs` p50 ≤ 2500 ms qua 10 lượt.

### Phase 2 — Avatar, tiếng Việt, ngắt lời

#### Task 2.1: Avatar và hàng đợi phát

- **ACTION**: `avatar/avatar.ts`, `avatar/speech-queue.ts`.
- **IMPLEMENT**: `createAvatar(container)` nạp TalkingHead theo cách đã chốt ở Task 0.4, `showAvatar({url:"/avatars/teacher.glb", body:"F", avatarMood:"neutral", lipsyncLang:"en"})`, `setView("upper")`, `streamStart` một lần. `SpeechQueue` nhận `speech.segment` + `speech.audio`, phát tuần tự từng đoạn: `streamAudio` (kèm `words/wtimes/wdurations` nếu `lang==="en"`) → khi có `last` thì `streamNotifyEnd()` → `onAudioEnd` gửi `playback.segment_end`, hết hàng thì `playback.idle`. `SpeechQueue` nhận đối tượng `AvatarPort` (interface) để test bằng avatar giả. Áp `avatar.mood`/`avatar.gesture` qua `setMood`/`playGesture`.
- **MIRROR**: Đoạn TalkingHead streaming.
- **IMPORTS**: nạp động từ `/vendor/talkinghead/`.
- **GOTCHA**: `wtimes` tính bằng ms từ đầu đoạn phát, không phải từ đầu mỗi chunk. Dừng `head.stop()`/`head.start()` theo `visibilitychange`. Bỏ mọi audio có `turnId` khác lượt hiện tại.
- **VALIDATE**: vitest `speech-queue` với avatar giả: thứ tự gọi đúng, bỏ audio lượt cũ, phát `playback.idle` đúng một lần. Mắt: môi khớp lời, avatar chớp mắt và thở khi im.

#### Task 2.2: VieNeu

- **ACTION**: `tts/vieneu_engine.py`; cập nhật `router.py`.
- **IMPLEMENT**: `VieneuEngine.synthesize`: chạy `infer_stream` trong luồng riêng, đẩy khung qua `asyncio.Queue`, resample 48→24 kHz bằng `soxr.ResampleStream`, gom ≥ 320 ms trước khi phát chunk đầu, `words=()`. Khoá `asyncio.Lock` để chỉ một luồng VieNeu chạy tại một thời điểm.
- **MIRROR**: SERVICE_PATTERN, đoạn VieNeu.
- **IMPORTS**: `vieneu.Vieneu`, `soxr`.
- **GOTCHA**: Văn bản rất ngắn có thể bị lặp âm (issue #219) → gộp đoạn Việt < 12 ký tự vào đoạn kế. Hai luồng đồng thời làm RTF > 1. Nạp model ~19 s → nạp lúc khởi động, song song với các model khác.
- **VALIDATE**: `pytest -m models`: đầu ra 24 kHz, không cắt cụt (độ dài ≥ 0,05 s × số âm tiết), chunk đầu đến trong < 0,8 s.

#### Task 2.3: Nhép môi theo âm thanh cho tiếng Việt

- **ACTION**: `avatar/audio-lipsync.ts`.
- **IMPLEMENT**: Khởi tạo HeadAudio theo đoạn mẫu đã sửa ở báo cáo nghiên cứu (nối `head.audioSpeechGainNode`). Cờ `enabled`: `SpeechQueue` bật khi đoạn đang phát có `lang==="vi"`, tắt khi `en`. `onvalue` chỉ ghi vào `head.mtAvatar` khi `enabled`.
- **MIRROR**: —
- **IMPORTS**: `/vendor/headaudio/headaudio.min.mjs`, worklet, `model-en-mixed.bin`.
- **GOTCHA**: Model HeadAudio huấn luyện trên tiếng Anh; với tiếng Việt chỉ cần "môi cử động hợp lý". Nếu Task 0.4 kết luận dùng HeadAudio cho cả hai ngôn ngữ thì bỏ cờ.
- **VALIDATE**: Mắt: câu trộn "That's right! <vi>Đúng rồi, bạn nói rất tốt.</vi> Let's go on." — môi chạy liên tục cả ba phần, không bị đứng hình ở phần Việt.

#### Task 2.4: Ngắt lời

- **ACTION**: `audio/barge-in.ts`; cập nhật reducer, `claude_session.interrupt`, router.
- **IMPLEMENT**: Khi đang `speaking`: nâng `positiveSpeechThreshold` lên giá trị chốt ở Task 0.5; `onSpeechStart` → giảm âm lượng 50%; `onSpeechRealStart` → `streamInterrupt()`, xoá hàng đợi, gửi `barge_in{turnId, segmentId, playedMs}`; `onVADMisfire` → khôi phục âm lượng. Server: `BargeIn` → `InterruptLlm`, `CancelTts`, tăng `turn_id`, lưu `interrupted_after` = văn bản các đoạn đã phát xong + phần ước lượng theo `playedMs`. Sau khi TTS dừng giữ 400 ms không nhận tiếng nói mới. Nút "Tai nghe" hạ ngưỡng về mức bình thường.
- **MIRROR**: SERVICE_PATTERN.
- **IMPORTS**: —
- **GOTCHA**: Nếu Task 0.5 không đạt, mặc định với loa là "giữ phím cách để ngắt". Lượt bị ngắt của Claude kết thúc bằng `result` kiểu `error_during_execution` — đây là bình thường, không phải lỗi.
- **VALIDATE**: Test reducer cho `BargeIn` ở từng pha. Integration với engine giả: gửi `barge_in` giữa luồng → không còn `speech.audio` của lượt cũ, lượt mới chứa `interrupted_after`. **Cổng Phase 2**: nói chen 5 lần, giáo viên dừng trong < 400 ms cả 5.

### Phase 3 — Đôi mắt

#### Task 3.1: Camera và chính sách gửi ảnh

- **ACTION**: `camera/camera.ts`, `llm/vision_policy.py`; cập nhật `message_builder`.
- **IMPLEMENT**: Web: `getUserMedia({video:{width:640,height:480}})`, khung xem nhỏ (lật gương khi hiển thị, **không lật khi gửi**), chụp JPEG q0.7 thu nhỏ về 448×336 (≈ 192 token/ảnh thay vì 414) tại `onSpeechEnd`, kèm cờ `sceneChanged` (thu ảnh về 32×24 xám, so trung bình sai khác tuyệt đối với ảnh **đã gửi cho LLM gần nhất**, vượt ngưỡng trong `config.ts` thì là đổi cảnh) và khi nhận `vision.request`, gửi `vision.frame`. Server giữ ảnh mới nhất trong RAM. `should_attach(state, text, requested) -> bool` thuần: đúng khi là lượt đầu, hoặc Claude vừa phát `<look/>`, hoặc lời nói khớp `\b(look|see|this|that|these|here|show|wearing|holding)\b` hay `nhìn|xem|cái này|đây là`, hoặc `sceneChanged` và đã ≥ `frame_min_gap_turns` lượt kể từ ảnh trước; luôn sai khi `camera_mode == "off"` hoặc `frames_sent ≥ max_frames_per_session`. Không có luồng camera liên tục tới LLM ở bất kỳ chế độ nào: giữa các ảnh, LLM chỉ nhận dòng chữ `camera: …` (~20 token) do MediaPipe sinh ra tại máy.
- **MIRROR**: TEST_STRUCTURE.
- **IMPORTS**: —
- **GOTCHA**: Base64 thuần, không có tiền tố `data:`. Ảnh ở lại trong ngữ cảnh phiên và được đọc lại ở mọi lượt sau → đó là lý do của trần 15 ảnh và của việc thu nhỏ ảnh. Không ghi ảnh xuống đĩa.
- **VALIDATE**: Unit test `should_attach` theo bảng. Tay: giơ cái cốc và nói "Look at this" → giáo viên nhắc đến cái cốc.

#### Task 3.2: Quan sát khuôn mặt và sự kiện chủ động

- **ACTION**: `camera/face-observer.ts`; cập nhật `timers.py`, reducer.
- **IMPLEMENT**: MediaPipe Face Landmarker (`delegate:"GPU"`, `runningMode:"VIDEO"`, `outputFaceBlendshapes:true`, 10 fps). Gửi `vision.observation` mỗi 2 s và ngay khi `facePresent` đổi. Server: `face_left` kéo dài > 5 s → sự kiện cho Claude (một lần); `face_returned`; im lặng `silence_nudge_s` sau `playback.idle` mà không có `speech.started` → `<event type="silence" seconds="…"/>`, tối đa 2 lần liên tiếp. `LessonStart` → `<event type="lesson_start"/>` kèm ảnh và tóm tắt hồ sơ. Tuỳ chọn: đưa vị trí mặt vào `head.lookAt(x, y, 500)`.
- **MIRROR**: SERVICE_PATTERN.
- **IMPORTS**: `@mediapipe/tasks-vision@1.2.3` (wasm chép vào `/vendor/mediapipe/`, model `face_landmarker.task` tải bằng `download_models.py`).
- **GOTCHA**: MediaPipe dùng chung GPU với three.js → giữ 10 fps và đo FPS avatar. Trái/phải của blendshape là theo mặt người, đảo nếu khung hình bị lật.
- **VALIDATE**: Test reducer cho bộ đếm im lặng (đồng hồ giả) và giới hạn 2 lần nhắc. **Cổng Phase 3**: bắt đầu buổi học → giáo viên chào trước; ngồi im 10 s → giáo viên gợi chuyện; rời ghế rồi quay lại → giáo viên phản ứng; avatar vẫn ≥ 50 fps.

### Phase 4 — Bộ não sư phạm

#### Task 4.1: Hồ sơ học viên

- **ACTION**: `learner/models.py`, `repository.py`, `sqlite_repository.py`, `profile.py`.
- **IMPLEMENT**: Bảng `learner_profile(id=1, cefr, cefr_confidence, updated_at)`, `sessions(id, started_at, ended_at, summary, turns)`, `mistakes(id, session_id, kind, said, better, why_vi, created_at)`, `pron_issues(id, session_id, word, expected_ipa, heard_ipa, pattern, created_at)`. `profile.apply_level(profile, cefr, confidence) -> LearnerProfile` thuần: chỉ đổi mức khi `confidence ≥ 0.5`, mỗi buổi đổi tối đa một bậc. `profile.summarize(profile, top_mistakes, top_pron, last_summary) -> str` cho `<ctx>` của `lesson_start`.
- **MIRROR**: REPOSITORY_PATTERN.
- **IMPORTS**: `sqlite3`, `datetime`.
- **GOTCHA**: Tạo schema khi mở DB (idempotent). Mọi truy vấn tham số hoá.
- **VALIDATE**: Unit test `profile.py`; integration test repository trên SQLite `:memory:` và file tạm.

#### Task 4.2: Xử lý thẻ `fix`, `level`, `pace`, `drill` và tổng kết buổi

- **ACTION**: Cập nhật reducer/effects; `ui/correction-cards.ts`.
- **IMPLEMENT**: `Control("fix")` → lưu `mistakes` + gửi `correction`; `level` → `apply_level` + gửi `level`; `pace` → cập nhật `state.pace`; `drill` → `state.drill = DrillTarget(text, focus)` + gửi `drill.start`. `LessonEnd` → gửi `<event type="lesson_end"/>` với yêu cầu tóm tắt 3 câu trong `<vi>` → lưu `sessions.summary`, đóng phiên Claude. Web: cột thẻ sửa lỗi (mới nhất ở trên, tối đa 20), nhãn trình độ.
- **MIRROR**: SERVICE_PATTERN.
- **IMPORTS**: —
- **GOTCHA**: Văn bản từ Claude đưa vào DOM bằng `textContent`, không dùng `innerHTML`.
- **VALIDATE**: Integration với LLM giả phát `<fix …/>` → có dòng trong DB và thông điệp `correction`. **Cổng Phase 4**: nói "I go to school yesterday" → có thẻ sửa lỗi; buổi học thứ hai, giáo viên nhắc lại điều đã học ở buổi trước.

#### Task 4.3: Số đo độ trôi chảy và bảng tiến bộ

- **ACTION**: `learner/fluency.py`, `web/src/ui/progress-panel.ts`; cập nhật `sqlite_repository.py`, `message_builder.py`, reducer.
- **IMPLEMENT**: Hàm thuần `turn_fluency(words, audio_seconds) -> TurnFluency(word_count, wpm, longest_pause_s)` (khoảng lặng dài nhất tính từ mốc thời gian từ của STT) và `session_fluency(turns, teacher_speaking_seconds) -> SessionFluency(speaking_seconds, avg_words_per_turn, longest_turn_words, wpm_median, talk_ratio)`. Chỉ tính trên lượt tiếng Anh. Thêm cột tương ứng vào bảng `sessions`. Mỗi lượt, `message_builder` thêm dòng `fluency:` vào `<ctx>` (kèm số của buổi trước để so). Khi kết thúc buổi: lưu số đo, gửi `progress` gồm số hôm nay, trung bình 5 buổi gần nhất và `streakDays` (số ngày liên tiếp có buổi học ≥ 5 phút). Web: bảng tiến bộ cuối buổi, mỗi số đo một dòng "hôm nay so với trung bình", tô xanh khi tốt hơn.
- **MIRROR**: REPOSITORY_PATTERN, TEST_STRUCTURE.
- **IMPORTS**: `statistics`, `datetime`.
- **GOTCHA**: Không đếm từ đệm ("um", "uh"): Whisper thường bỏ chúng nên con số sẽ sai. `wpm` của lượt < 5 từ bị bỏ khỏi trung vị. Thêm cột bằng `ALTER TABLE` có kiểm tra tồn tại để DB cũ vẫn mở được. Đây là số đo để động viên, không phải điểm thi: không hiện màu đỏ, chỉ hiện xanh hoặc trung tính.
- **VALIDATE**: Unit test `fluency.py` (lượt rỗng, một từ, lượt tiếng Việt bị loại, buổi đầu tiên chưa có số cũ). Integration: hai buổi học với engine giả → thông điệp `progress` của buổi hai có `previousAvg`. **Cổng M2**: sau hai buổi thật, màn hình cuối buổi hiện so sánh và giáo viên nhắc được một tiến bộ cụ thể trong lời tổng kết.

### Phase 5 — Luyện phát âm

#### Task 5.1: G2P và nhận dạng âm vị

- **ACTION**: `pron/g2p.py`, `pron/recognizer.py`.
- **IMPLEMENT**: `expected_phones(words) -> tuple[tuple[str, ...], ...]` bằng `phonemizer` (backend espeak, `en-us`, `with_stress=False`, tách âm bằng dấu cách), qua bảng chuẩn hoá `NORMALIZE = {"ᵻ":"ɪ", "ɾ":"t", "ɚ":"ɚ", …}` áp cho cả hai phía. `PhonemeRecognizer.recognize(audio) -> tuple[RecPhone(ipa, start_s, end_s), ...]`: `facebook/wav2vec2-lv-60-espeak-cv-ft`, argmax, gộp trùng và bỏ blank, thời gian = chỉ số khung × 0,02 s. Chạy trên MPS, lui về CPU nếu lỗi.
- **MIRROR**: SERVICE_PATTERN.
- **IMPORTS**: `phonemizer`, `transformers`, `torch`.
- **GOTCHA**: Trên macOS có thể phải đặt `PHONEMIZER_ESPEAK_LIBRARY=/opt/homebrew/lib/libespeak-ng.dylib`. Tập ký hiệu của model và của espeak phải khớp sau chuẩn hoá — test bằng cách kiểm mọi âm trong 200 từ thông dụng đều nằm trong vocab của model.
- **VALIDATE**: `pytest -m models`: WAV Kokoro "think" → chuỗi nhận được cách chuỗi mong đợi ≤ 1 phép sửa. Đo thời gian trên đoạn 5 s, ghi vào README.

#### Task 5.2: So khớp và mẫu lỗi của người Việt

- **ACTION**: `pron/align.py`, `pron/vn_patterns.py`.
- **IMPLEMENT**: `align(expected, heard) -> tuple[Op, ...]` (khoảng cách sửa có trọng số; chi phí thay thế lấy từ khoảng cách đặc trưng `panphon`, chèn/xoá = 1). `classify(op, position, word) -> Pattern | None` với: `final_consonant_deletion`, `ending_s_ed_missing`, `cluster_reduction`, `th_stopping` (θ→t/s, ð→d/z), `sh_s_merge` (ʃ/ʒ→s/z), `ng_n`, `vowel_length` (iː↔ɪ, uː↔ʊ), `ae_e` (æ→ɛ/e), `l_n`. Âm tắc cuối /p t k/ bị xoá → mức `low` (người bản ngữ cũng không bật hơi).
- **MIRROR**: TEST_STRUCTURE.
- **IMPORTS**: `panphon`.
- **GOTCHA**: Module thuần, không nạp model. Nguyên âm đôi là một ký hiệu sau chuẩn hoá.
- **VALIDATE**: Test bảng: mỗi mẫu có ≥ 2 ví dụ dương và 1 ví dụ âm. Bao phủ ≥ 95%.

#### Task 5.3: Bộ chấm và chế độ luyện

- **ACTION**: `pron/assessor.py`; cập nhật reducer, `message_builder`; `ui/pron-panel.ts`.
- **IMPLEMENT**: `assess_free(audio, stt_words, known_issues) -> tuple[PronFinding, ...]`: gán âm nhận được cho từng từ theo cửa sổ thời gian `[start−0,05; end+0,05]`; chỉ xét từ có `probability < 0.6`, hoặc nằm trong lỗi tái diễn của học viên, hoặc chứa âm ưu tiên; **chỉ giữ phát hiện khớp một mẫu trong `vn_patterns` và không phải mức `low`**; tối đa 2 phát hiện mỗi lượt. `assess_drill(audio, reference_text) -> DrillResult`: căn theo câu mẫu, chấm mọi từ, `score = 1 − lỗi_có_trọng_số / số_âm`. Chạy song song với STT; nếu chưa xong sau 300 ms kể từ khi STT xong thì để dành cho lượt sau. Khi `state.drill` có giá trị, lượt kế dùng `assess_drill`, gửi `pron.result`, đưa kết quả vào `<ctx>`, và thêm `mouth:{…}` từ `vision.observation`. Web: bảng tô màu từng âm.
- **MIRROR**: SERVICE_PATTERN.
- **IMPORTS**: —
- **GOTCHA**: Chấm lời nói tự do có nhiều báo động giả → luôn ghi `confidence` và để Claude xác nhận bằng cách yêu cầu đọc lại. Camera không thấy lưỡi: `mouth` chỉ là gợi ý về độ mở và độ tròn môi.
- **VALIDATE**: `pytest -m models`: Kokoro đọc "I tink dis is tree", chấm theo câu mẫu "I think this is three" → có `th_stopping` ở "think" và "three"; Kokoro đọc đúng câu mẫu → điểm ≥ 0,85 và không có phát hiện mức cao. **Cổng Phase 5**: 20 câu tự đọc đúng → ≤ 3 phát hiện sai (tỉ lệ báo động giả chấp nhận được).

#### Task 5.4: GOP (bật bằng cờ `TUTOR_PRON_USE_GOP`)

- **ACTION**: `pron/gop.py`.
- **IMPLEMENT**: Căn cưỡng bức chuỗi âm mong đợi lên ma trận log-xác suất bằng `torchaudio.functional.forced_align` (CPU); GOP mỗi âm = trung bình log-xác suất của âm mong đợi trên các khung của nó trừ đi cực đại của các âm khác. Phát hiện được nâng lên `confidence: high` khi cả so khớp và GOP (dưới ngưỡng) cùng báo.
- **MIRROR**: SERVICE_PATTERN.
- **IMPORTS**: `torchaudio`.
- **GOTCHA**: `forced_align` không chạy trên MPS → chuyển emission về CPU. Ngưỡng GOP phải chỉnh trên 20 câu đúng + 20 câu sai tự thu.
- **VALIDATE**: Trên bộ 40 câu đó, bật GOP phải giảm số báo động giả so với Task 5.3 mà không làm mất quá 20% phát hiện đúng. Không đạt → để cờ tắt mặc định.

### Phase 6 — Hoàn thiện

#### Task 6.1: Lỗi, số đo, khởi động

- **ACTION**: Cập nhật `status-bar.ts`, `main.py`, `Makefile`, `README.md`.
- **IMPLEMENT**: Thông báo tiếng Việt cho từng `error.code` (`llm_auth`, `mic_denied`, `camera_denied`, `model_load`, `ws_closed` kèm tự nối lại với lùi dần). Lớp phủ số đo (bật bằng phím `D`). `make dev` chạy server + Vite và mở Chrome; `make start` build web rồi phục vụ từ 8787. README: cài đặt, số đo, cách đổi sang API key (`export ANTHROPIC_API_KEY=…`), cách thay avatar bằng Avaturn T2, giấy phép các asset.
- **MIRROR**: ERROR_HANDLING, tiêu chuẩn tài liệu (README ≤ 300 dòng, không chép code).
- **IMPORTS**: —
- **GOTCHA**: Quyền mic/camera gắn với origin kể cả cổng → giữ cổng cố định.
- **VALIDATE**: Tắt mạng giữa buổi → có thông báo, bật lại → tiếp tục được. Thu hồi quyền mic → có hướng dẫn tiếng Việt.

#### Task 6.2: E2E và cổng chất lượng

- **ACTION**: `web/tests/e2e/lesson.spec.ts`, `playwright.config.ts`.
- **IMPLEMENT**: Chạy server với `TUTOR_FAKE=1`; Chrome với `--use-fake-ui-for-media-stream --use-fake-device-for-media-stream --use-file-for-fake-audio-capture=<wav>`; kịch bản: bắt đầu buổi học → có lời chào trong phụ đề → câu của học viên xuất hiện → thẻ sửa lỗi xuất hiện → kết thúc → có tóm tắt.
- **MIRROR**: TEST_STRUCTURE.
- **IMPORTS**: `@playwright/test`.
- **GOTCHA**: WAV cho micro giả phải là PCM 48 kHz mono và có khoảng lặng ≥ 1 s ở cuối để VAD chốt đoạn.
- **VALIDATE**: `make test` xanh toàn bộ; bao phủ ≥ 80% ở cả hai phía.

---

## Testing Strategy

### Unit Tests

| Test | Input | Expected Output | Edge Case? |
|---|---|---|---|
| Parser: thẻ bị cắt | `["Hi <v", "i>xin</vi>"]` | `Speech(en,"Hi ")`, `Speech(vi,"xin")` | Có |
| Parser: thẻ lạ | `"A <script>x</script> B"` | Chỉ lời nói "A " và " B", có log cảnh báo | Có |
| Parser: `<` không đóng | `"3 < 5 is true"` + flush | Toàn bộ là lời nói, không treo | Có |
| Chunker: viết tắt | `"Mr. Lee is here. Hi!"` | 2 đoạn | Có |
| Chunker: đổi ngôn ngữ | en → vi → en | 3 đoạn, giữ thứ tự | Không |
| Reducer: nói tiếp khi đang chờ | `TurnScored(0.3)` → `UtteranceReceived` | Huỷ timer, ghép đoạn, chấm lại | Có |
| Reducer: dữ liệu lượt cũ | `LlmDelta(turn_id cũ)` | State không đổi, không hiệu ứng | Có |
| Reducer: ngắt lời | `BargeIn` khi `speaking` | `InterruptLlm`, `CancelTts`, `turn_id+1` | Không |
| Reducer: im lặng | 3 lần `SilenceTimeout` | Chỉ 2 lần gửi cho LLM | Có |
| Vision policy | lượt 1 / "look at this" / lượt thường không đổi cảnh / đổi cảnh nhưng mới 1 lượt từ ảnh trước / đổi cảnh sau 3 lượt / đã đủ 15 ảnh / chế độ `off` | True / True / False / False / True / False / False | Có |
| Message builder | lời học viên chứa `</learner>` | Được escape | Có |
| Codec nhị phân | header 70 KB | Lỗi `protocol_error` | Có |
| `apply_level` | A2 → C1, confidence 0.9 | B1 (mỗi buổi một bậc) | Có |
| `align` | `θ ɪ ŋ k` với `t ɪ ŋ` | `sub(θ→t)`, `del(k)` | Không |
| `classify` | xoá `k` cuối từ | mức `low` | Có |
| `SpeechQueue` | audio lượt cũ đến muộn | Bị bỏ | Có |

### Edge Cases Checklist

- [ ] Đoạn âm thanh rỗng hoặc < 300 ms (VAD bắt nhầm)
- [ ] Lượt nói dài > 30 s (Smart Turn chỉ lấy 8 s cuối; STT vẫn nhận đủ)
- [ ] Học viên nói tiếng Việt hoàn toàn; trộn Anh–Việt trong một câu
- [ ] Hai `utterance.audio` đến sát nhau khi STT chưa xong
- [ ] Ngắt lời đúng lúc đoạn đầu tiên chưa kịp phát
- [ ] Mất mạng giữa luồng Claude; phiên Claude hết hạn (hạn trước 2026-12-03)
- [ ] Từ chối quyền mic hoặc camera; không có camera
- [ ] Tab bị ẩn rồi hiện lại; đóng tab giữa buổi (server dọn phiên Claude)
- [ ] Mở hai tab cùng lúc (tab thứ hai bị từ chối)
- [ ] Kết nối WS từ Origin lạ hoặc sai token
- [ ] Claude trả về markdown hoặc thẻ sai định dạng
- [ ] VieNeu nhận chuỗi chỉ có số hoặc ký hiệu

---

## Validation Commands

### Static Analysis

```bash
cd server && uv run ruff check . && uv run ruff format --check . && uv run mypy src
cd web && pnpm tsc --noEmit && pnpm biome check .
```

EXPECT: Không lỗi kiểu, không lỗi lint.

### Unit Tests

```bash
cd server && uv run pytest tests/unit -q
cd web && pnpm vitest run
```

EXPECT: Tất cả xanh, không cần model hay mạng.

### Full Test Suite

```bash
cd server && uv run pytest -m "not models" --cov=tutor --cov-fail-under=80
cd server && uv run pytest -m models          # cần model đã tải và đã đăng nhập Claude
cd web && pnpm vitest run --coverage && pnpm playwright test
```

EXPECT: Bao phủ ≥ 80%. Cổng bao phủ nhanh bỏ qua các adapter mỏng bọc model (`stt.py`, `kokoro_engine.py`, `vieneu_engine.py`, `recognizer.py`, `claude_session.py`, `turn_detector.py`); chúng được kiểm bằng bộ `-m models`.

### Database Validation

```bash
cd server && uv run python -c "from tutor.learner.sqlite_repository import SqliteLearnerRepository as R; R('data/tutor.db').get_profile()"
```

EXPECT: Tạo schema nếu chưa có, trả hồ sơ mặc định.

### Browser Validation

```bash
make dev    # server 127.0.0.1:8787 + Vite http://localhost:5173, mở Chrome
```

EXPECT: Bấm "Bắt đầu buổi học" → giáo viên chào trong ≤ 5 s.

### Manual Validation

- [ ] Giáo viên chào trước và có nhắc đến điều thấy qua camera
- [ ] 10 lượt hội thoại: độ trễ p50 ≤ 2,0 s (xem lớp phủ số đo)
- [ ] Nói câu sai ngữ pháp → được nhắc lại câu đúng và có thẻ sửa lỗi
- [ ] Nói "Em không hiểu" → giáo viên giải thích bằng giọng Việt rồi quay lại tiếng Anh
- [ ] Im 10 s → giáo viên chủ động gợi ý
- [ ] Nói chen khi giáo viên đang nói → dừng trong < 400 ms
- [ ] Giơ một đồ vật và nói "Look at this" → giáo viên nói về đồ vật đó
- [ ] Vào chế độ luyện, cố ý đọc "tink" → âm /θ/ bị tô đỏ; đọc đúng → xanh
- [ ] Buổi đầu: giáo viên tự dựng câu chuyện để dò trình độ, nhãn trình độ thay đổi
- [ ] Buổi thứ hai: giáo viên nhớ trình độ và lỗi cũ
- [ ] Môi khớp lời tiếng Anh; môi vẫn chạy khi nói tiếng Việt

---

## Acceptance Criteria

- [ ] Mọi cổng Phase 0–6 đạt, hoặc phương án lui đã được chọn và ghi vào README
- [ ] Mọi lệnh ở "Validation Commands" chạy xanh
- [ ] Bao phủ test ≥ 80% (server và web)
- [ ] Không lỗi kiểu, không lỗi lint
- [ ] Giao diện khớp sơ đồ UX
- [ ] Server chỉ nghe `127.0.0.1`, kiểm Origin và token
- [ ] Không có âm thanh hay ảnh nào được ghi xuống đĩa
- [ ] Đổi sang API key chỉ bằng biến môi trường, không sửa code

## Completion Checklist

- [ ] Code theo các quy ước ở "Patterns to Mirror"
- [ ] Lỗi đi qua `TutorError`, không nuốt lỗi
- [ ] Log theo `nhóm.việc`, không log nội dung lời nói ở INFO
- [ ] State bất biến (dataclass đóng băng, reducer thuần) ở cả hai phía
- [ ] Hàm < 50 dòng, file < 800 dòng
- [ ] Không có hằng số rải rác (ngưỡng nằm trong `config.py` / `config.ts`)
- [ ] README cập nhật số đo thật trên máy
- [ ] Không thêm phạm vi ngoài plan

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Phiên Claude là **tài khoản Team của công ty**; chính sách không nêu rõ việc dùng login subscription cho tool tự viết; ảnh webcam và lời nói đi qua seat của tổ chức | Trung bình | Cao | Dùng gói Claude cá nhân qua token trong `.env` thay cho seat Team (gỡ phần dữ liệu và hạn mức của công ty). Phần chính sách vẫn chưa rõ ràng với cả gói cá nhân, nên giữ sẵn đường đổi sang API key bằng `ANTHROPIC_API_KEY`. Buổi học tính vào hạn mức chung của gói; giới hạn ảnh mỗi buổi |
| Khử vọng trên loa MacBook không đủ tốt → giáo viên tự ngắt lời mình | Trung bình | Cao | Task 0.5 đo trước; lui về "giữ phím để ngắt" với loa, tự động ngắt với tai nghe |
| Chữ đầu của Claude chậm (model 5.5 không tắt được thinking) | Trung bình | Cao | Task 0.1 đo và chọn model; câu đầu được cắt sớm ở dấu phẩy |
| VieNeu chậm trên M4 (chưa có số đo; chỉ chạy CPU) | Trung bình | Trung bình | Task 0.2 đo; thử int8; đường lui `say -v Linh` |
| Tên option của SDK Python khác tài liệu TS | Trung bình | Thấp | Task 0.1 in danh sách field thật |
| TalkingHead không hợp với Vite; `words` rỗng gây lỗi | Trung bình | Trung bình | Task 0.4; lui về import map CDN và HeadAudio cho cả hai ngôn ngữ |
| Chấm phát âm báo động giả nhiều (F1 công bố ~0,6–0,7) | Cao | Trung bình | Chỉ giữ phát hiện khớp mẫu lỗi người Việt, tối đa 2 mỗi lượt, Claude xác nhận bằng cách cho đọc lại; chế độ luyện theo câu mẫu; GOP sau cờ |
| Whisper nhận nhầm tiếng Anh giọng Việt thành `vi`, hoặc tự "sửa" lời nói sai | Trung bình | Trung bình | Chỉ chọn giữa en/vi với luật hoà; đưa `unclear_words` cho Claude |
| Smart Turn kém với người học hay ngập ngừng | Trung bình | Trung bình | Ngưỡng 0,65, chờ dự phòng 3,5 s, phím cách |
| Ngữ cảnh phình to do ảnh và buổi học dài | Thấp | Trung bình | Chế độ camera `eco` mặc định (ảnh 448×336, trần 15 ảnh, chỉ gửi khi có lý do); mỗi buổi một phiên mới với tóm tắt hồ sơ; Task 0.1 đo lượng token thật của một buổi mẫu |
| Giấy phép: avatar mẫu CC BY-NC, `phonemizer`/espeak GPL-3.0 | Thấp | Thấp | Chỉ dùng cá nhân, không phân phối; ghi trong README |
| 5 model cùng nạp vào 24 GB RAM cùng Chrome | Thấp | Trung bình | Ước ~4 GB cho model; log RSS; wav2vec2 nạp lười ở Phase 5 |

## Notes

- **Vì sao một backend Python** thay vì Node cho Claude + Python cho model: SDK Python có đủ streaming, ảnh, ngắt lời; một tiến trình thì bớt một tầng IPC trên đường đi nhạy độ trễ. Nếu Task 0.1 cho thấy SDK Python thiếu option cần thiết, phương án lui là một tiến trình Node nhỏ giữ `query()` của SDK TypeScript và nói chuyện với Python qua WebSocket nội bộ.
- **Vì sao tự viết pipeline** thay vì Pipecat/LiveKit/FastRTC: cần nhánh phụ lấy âm thanh thô để chấm phát âm, backend LLM và TTS tuỳ biến, và một người dùng trên localhost không cần WebRTC. Các thành phần của họ (Smart Turn, Silero) vẫn được tái dùng.
- **Vì sao thẻ nội dòng** thay vì tool call hay JSON có cấu trúc: tool call thêm một vòng model; JSON không phát được từng mảnh thành lời.
- **Avatar**: bắt đầu bằng `brunette.glb` trong repo TalkingHead. Avatar giáo viên riêng: tạo ở Avaturn (loại T2), xuất GLB, chép vào `web/public/avatars/teacher.glb`, lấy cấu hình Avaturn từ `siteconfig.js` của repo.
- **Thứ tự giá trị**: Phase 1 xong là đã có giáo viên chỉ-giọng-nói dùng được; mỗi phase sau thêm một năng lực độc lập. Nếu thiếu thời gian, Phase 5.4 và phần `head.lookAt` theo mặt là thứ bỏ trước.
- **Độ tin cậy thi công một lượt**: Phase 0–1: 8/10. Toàn bộ: 6/10, vì năm điểm chưa đo được trên máy này (TTFT, VieNeu, khử vọng, TalkingHead trong Vite, độ chính xác chấm phát âm) đều có cổng kiểm ở Phase 0 và phương án lui.
