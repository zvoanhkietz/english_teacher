# Plan: Emma thành chương trình luyện nghe–nói hoàn chỉnh (hồ sơ, trí nhớ, chấm điểm, lộ trình, game)

## Summary

Phần trò chuyện trực tiếp với Emma đã ổn. Kế hoạch này biến nó thành một chương trình hoàn chỉnh: nhiều hồ sơ học viên trên cùng một máy, lưu và nhớ lịch sử các buổi, AI chấm điểm sau mỗi buổi, lộ trình nghe–nói theo trình độ có chủ đề gợi ý riêng cho từng người, và hệ thống XP, cấp độ, huy hiệu, trừ điểm kiểu game. Giao diện được làm lại thành nhiều màn hình (chọn hồ sơ, trang chủ, buổi học, báo cáo, lịch sử, lộ trình, huy hiệu).

Trọng tâm là **nói và nghe**. Ngữ pháp và từ vựng chỉ là thông tin phụ trong báo cáo.

## User Story

Là người học tiếng Anh giao tiếp (và là phụ huynh có con cùng học trên một máy),
tôi muốn mỗi người có hồ sơ riêng, được Emma nhớ, được chấm điểm, có lộ trình và phần thưởng,
để tôi biết mình tiến bộ đến đâu, biết hôm nay nên luyện gì, và có động lực học đều mỗi ngày.

## Problem → Solution

| Hiện tại | Sau khi xong |
|---|---|
| Mở app là vào thẳng cuộc gọi; không có khái niệm "ai đang học" | Màn hình chọn hồ sơ; mỗi hồ sơ có dữ liệu riêng |
| Mỗi buổi Emma bắt đầu từ số 0 (hỏi lại tên, tuổi bé Helen 4 lần) | Emma nhớ tên, nghề, người thân, buổi trước, lỗi hay mắc |
| Không lưu gì ngoài nhật ký gỡ lỗi JSONL | Lịch sử buổi học, lời thoại, lỗi, điểm lưu trong SQLite trên máy |
| Không có điểm số | Báo cáo sau buổi: điểm Nói, điểm Nghe, điểm mạnh, việc cần luyện |
| Emma tự nghĩ chủ đề | Lộ trình A1→B2 và 3 chủ đề gợi ý mỗi lần mở app |
| Không có động lực quay lại | XP, cấp độ, chuỗi ngày, huy hiệu, trừ điểm |

## Metadata

- **Complexity**: XL (5 giai đoạn, mỗi giai đoạn giao được độc lập)
- **Source PRD**: N/A
- **PRD Phase**: N/A
- **Estimated Files**: khoảng 75 (45 tạo mới, 18 sửa, 12+ file test)

### Quyết định đã chốt với người dùng (2026-11-30)

| Chủ đề | Quyết định |
|---|---|
| Tài khoản | Hồ sơ trên máy, không mật khẩu. Mở app là chọn hồ sơ rồi học |
| Trừ điểm | Nghiêm với mọi hồ sơ. Mỗi cấp độ có thanh XP riêng; bị trừ thì XP giảm, **chạm 0 thì dừng, không tụt cấp**. Lên cấp được tặng huy hiệu thăng cấp |
| Lộ trình | Khung kỹ năng cố định trong app (A1→B2) + Claude cá nhân hoá chủ đề theo nghề, sở thích, lỗi hay mắc |
| Thứ tự | Nhớ → Chấm điểm → Lộ trình → Game. Giao diện làm dần theo từng giai đoạn |
| Trọng tâm | Nói và nghe là chính. Kỹ năng khác chỉ là phụ |

### Thứ tự thi công

| Giai đoạn | Người dùng nhận được gì | Task |
|---|---|---|
| **P1 — Hồ sơ và trí nhớ** ✅ 2026-11-30 (xem `.claude/PRPs/reports/speaking-coach-platform-p1-report.md`) | Chọn hồ sơ, Emma nhớ buổi trước, xem lại lịch sử và lời thoại | 1.1–1.10 |
| **P2 — Chấm điểm** ✅ 2026-11-30 | Báo cáo sau buổi: điểm Nói/Nghe, lỗi, điểm mạnh; Emma nhớ thêm sự kiện về học viên | 2.0–2.7 |
| **P3 — Lộ trình và chủ đề** ✅ 2026-11-30 | Lộ trình kỹ năng, 3 chủ đề gợi ý, buổi học có nhiệm vụ (kể cả bài nghe và bài nhại) | 3.1–3.7 |
| **P4 — Game** ✅ 2026-11-30 | XP, cấp độ, chuỗi ngày, huy hiệu, trừ điểm, sổ điểm | 4.1–4.6 |
| **P5 — Hoàn thiện** ✅ 2026-11-30 (báo cáo P2–P5: `.claude/PRPs/reports/speaking-coach-platform-report.md`) | Cài đặt, xoá dữ liệu, trạng thái rỗng, bàn phím, màn hình nhỏ, tài liệu | 5.1–5.5 |

Nên chạy `/prp-implement` theo từng giai đoạn và cho người dùng học thử trước khi sang giai đoạn sau.

---

## UX Design

### Before

```
┌──────────────────────────────────────────────┐
│ Mở app → màn hình cuộc gọi duy nhất          │
│  [Emma]                      [khung chat ẩn] │
│  ( mic )  Camera  Lọc ồn  Tai nghe  Chat     │
└──────────────────────────────────────────────┘
```

### After

```
#/profiles          #/home                          #/lesson            #/report/:id
┌─────────────┐     ┌───────────────────────────┐   ┌───────────────┐   ┌──────────────────────┐
│ Ai đang học?│     │ Chào Kiet!  Cấp 4 ▓▓▓░ 🔥5│   │ 🎯 Nhiệm vụ   │   │ Tổng 78   +42 XP     │
│ (K) Kiet    │ ──▶ │ Hôm nay: 6/10 phút        │──▶│ [Emma]        │──▶│ Nói 81 ▓▓▓▓░         │
│ (H) Helen   │     │ ┌Chủ đề┐┌Chủ đề┐┌Chủ đề┐  │   │ ( mic ) …     │   │ Nghe 74 ▓▓▓░░        │
│ + Thêm      │     │ │Bắt đầu││Bắt đầu││…    │  │   └───────────────┘   │ Điểm mạnh · Cần luyện│
└─────────────┘     │ [Nói tự do]  Buổi gần nhất│                       │ Sổ điểm · Huy hiệu   │
                    └───────────────────────────┘                       └──────────────────────┘
Thanh điều hướng: Trang chủ · Lộ trình (#/roadmap) · Lịch sử (#/history) · Huy hiệu (#/badges) · đổi hồ sơ
```

### Interaction Changes

| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Mở app | Vào thẳng cuộc gọi | Chọn hồ sơ (nhớ hồ sơ lần trước, vào thẳng trang chủ) | Hồ sơ đầu tiên: form tạo hồ sơ |
| Bắt đầu buổi | Bấm nút mic | Bấm "Bắt đầu" trên thẻ chủ đề hoặc "Nói tự do" | Vẫn là một cú bấm, để trình duyệt cho phép phát âm thanh |
| Trong buổi | Không có mục tiêu | Thẻ nhiệm vụ nhỏ phía trên nhân vật (ẩn được) | Màn hình cuộc gọi hiện tại giữ nguyên |
| Kết thúc buổi | Emma chào rồi về trạng thái chờ | Chuyển sang trang báo cáo; điểm AI hiện sau 5–15 giây | Số liệu đo trên máy hiện ngay |
| Xem lại | Không có | Lịch sử, biểu đồ điểm, lời thoại từng buổi | |
| Động lực | Không có | Thanh XP, chuỗi ngày, huy hiệu, sổ cộng trừ điểm | |

Trạng thái đặc biệt phải thiết kế: chưa có hồ sơ; hồ sơ mới chưa có buổi nào; buổi quá ngắn (không chấm AI); chấm điểm thất bại (hiện số liệu máy và nút "Chấm lại"); mất kết nối server.

---

## Mandatory Reading

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 | `server/src/tutor/session/orchestrator.py` | 73–135, 209–248, 352–419 | Chỗ gắn bộ ghi buổi học: nơi journal đang ghi, nơi áp dụng effect, nơi kết thúc lượt giáo viên |
| P0 | `server/src/tutor/session/reducer.py` | 36–53, 267–295 | `_ctx` chỉ gửi hồ sơ ở lượt đầu; `_lesson_started`, `_lesson_end` |
| P0 | `server/src/tutor/main.py` | 105–188 | `create_app`, kiểm tra Host và token, một kết nối WS, nơi tạo `Orchestrator` |
| P0 | `server/src/tutor/protocol.py` | 22–27, 37–41, 108–122, 237–252 | Mẫu `_Msg` camelCase, `LessonStart`, hai union phải cập nhật |
| P0 | `server/src/tutor/session/journal.py` | 20–68 | Mẫu Protocol + Null + bản thật, không bao giờ làm hỏng buổi học |
| P0 | `server/src/tutor/threading_utils.py` | 10–27 | Mẫu "một tài nguyên, một luồng riêng" dùng cho SQLite |
| P0 | `web/src/ui/app.ts` | 40–83, 144–183, 292–298, 404–415 | Vòng đời buổi học phía web |
| P0 | `web/src/ui/turn-bar.ts` | 16–42, 74–81 | Mẫu trang: hàm thuần tính view-model + hàm render |
| P1 | `server/src/tutor/llm/claude_session.py` | 37–65 | `build_options`: các tuỳ chọn cô lập phiên Claude, dùng lại cho bộ chấm điểm |
| P1 | `server/src/tutor/llm/message_builder.py` | 12–64 | `TurnContext`, `render_ctx`, `escape` |
| P1 | `server/src/tutor/llm/prompts.py` | 14–18, 99–136, 176–205 | Các đoạn prompt cần sửa và cách ghép |
| P1 | `server/src/tutor/config.py` | 14–77 | Cách khai báo ngưỡng; `db_path` đã có sẵn |
| P1 | `web/src/protocol.ts` | 9–56, 76–90 | Schema zod phía web phải khớp server |
| P1 | `web/src/state/store.ts` | 22–53, 132–159 | Reducer UI bất biến |
| P1 | `web/src/state/preferences.ts` | toàn bộ | Mẫu đọc/ghi localStorage an toàn |
| P1 | `web/src/main.ts` | toàn bộ | Điểm khởi động, tiêm phụ thuộc |
| P2 | `server/tests/integration/test_camera_flow.py` | 18–33 | `make()` và `drain()` cho test orchestrator |
| P2 | `server/tests/integration/test_ws_lesson.py` | 18–45 | Fixture `client` với `Settings(... journal_dir=None)` |
| P2 | `server/tests/unit/session/test_reducer.py` | 11–35 | `run()`, `of()`, `started()` |
| P2 | `web/tests/unit/app.test.ts` | 28–110 | `setup()` với WebSocket giả |
| P2 | `scripts/serve_fake.py` | toàn bộ | Server giả cho e2e, phải tắt ghi dữ liệu thật |
| P2 | `Makefile`, `web/vite.config.ts` | toàn bộ | Lệnh kiểm tra, proxy dev |

## External Documentation

| Topic | Source | Key Takeaway |
|---|---|---|
| Structured output của Claude Agent SDK | https://code.claude.com/docs/en/agent-sdk/structured-outputs ; mã nguồn SDK 0.2.189 đã cài (`types.py:2850`, `types.py:1779`) | `ClaudeAgentOptions(output_format={"type":"json_schema","schema":...})`; kết quả nằm ở `ResultMessage.structured_output`. Sai schema thì SDK tự hỏi lại, quá số lần thì trả lỗi |
| Lỗi đã biết của structured output | https://github.com/anthropics/claude-agent-sdk-python/issues/571 | Đôi khi JSON bị bọc `{"output": {...}}` và `structured_output` là `None`. Phải có đường lui: đọc `result`, gỡ lớp bọc, tự kiểm bằng pydantic |
| Thang đánh giá nói CEFR | https://www.coe.int/en/web/common-european-framework-reference-languages/table-3-cefr-3.3-common-reference-levels-qualitative-aspects-of-spoken-language-use | Năm tiêu chí: Range, Accuracy, Fluency, Interaction, Coherence. Bản mở rộng có thêm Phonology (Companion Volume, phụ lục 3) |
| SQLite | Thư viện chuẩn `sqlite3` (SQLite 3.53 trên máy này) | Không thêm phụ thuộc. Bật WAL và `foreign_keys`; quản lý phiên bản schema bằng `PRAGMA user_version` |

```
KEY_INSIGHT: Bộ chấm điểm nên là một lần gọi Claude riêng (one-shot) sau buổi học, nhận lời thoại đã lưu.
APPLIES_TO: P2 (evaluator)
GOTCHA: Không dùng phiên giáo viên đang mở: phiên đó bị đóng ngay sau lời chào (fx.CloseLlm), và task của
        Orchestrator bị huỷ khi socket đóng. Gọi riêng thì chấm lại được, chấm bù được khi app bị tắt giữa chừng.

KEY_INSIGHT: Claude chỉ thấy chữ từ Whisper nên không chấm được phát âm.
APPLIES_TO: P2 (scoring)
GOTCHA: Điểm "nghe rõ" lấy từ độ tin cậy từng từ của Whisper (đo trên máy). Prompt chấm điểm phải nói rõ lời
        thoại có lỗi nhận dạng và cấm trừ điểm vì từ nghe nhầm.

KEY_INSIGHT: sqlite3.Connection chỉ nên dùng trên một luồng.
APPLIES_TO: P1 (store)
GOTCHA: Bọc trong ThreadPoolExecutor(max_workers=1) y như SingleThreadModel; mọi truy vấn đi qua `await db.call(fn)`.
```

---

## Patterns to Mirror

### NAMING_CONVENTION
```python
# SOURCE: server/src/tutor/session/journal.py:1-5, 20-36
"""Lesson journal: one JSON line per event, text only (no audio or images), stored locally.
...
"""
class Journal(Protocol):
    def start_lesson(self) -> None: ...
    def write(self, event: str, **fields: Any) -> None: ...
    def close(self) -> None: ...

class NullJournal:
    def start_lesson(self) -> None:
        return None
```
Mỗi module mở đầu bằng một docstring nói nó làm gì. Giao diện là `Protocol`, có bản `Null…` hoặc bản trong bộ nhớ cho test, bản thật mang tên công nghệ (`FileJournal` → `SqliteLessonRepository`). Dataclass luôn `frozen=True, slots=True`. Phía web: file kebab-case, hàm thuần `xxxInfo()` đi cùng `renderXxx()`.

### ERROR_HANDLING
```python
# SOURCE: server/src/tutor/errors.py:6-9, 21-23
class TutorError(Exception):
    code: str = "internal"
    recoverable: bool = True
    message_vi: str = "Có lỗi xảy ra, bạn thử nói lại nhé."

class LlmError(TutorError):
    code = "llm_error"
    message_vi = "Giáo viên đang gặp trục trặc kết nối, bạn nói lại câu vừa rồi nhé."
```
```python
# SOURCE: server/src/tutor/session/journal.py:55-63  (lưu trữ hỏng không được làm hỏng buổi học)
        try:
            self._file.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            self._file.flush()
        except OSError:
            log.exception("journal.write_failed")
```
Lỗi miền kế thừa `TutorError` với `code` và `message_vi`. Lỗi lưu trữ trong lúc đang học chỉ ghi log, buổi học vẫn chạy.

### LOGGING_PATTERN
```python
# SOURCE: server/src/tutor/session/orchestrator.py:290
        log.info("turn.stt_done", utterance=uid, ms=ms, chars=len(result.text))
# SOURCE: server/src/tutor/logging_setup.py:1
"""structlog configuration. Event names are `group.action`; never log speech text at INFO."""
```
Tên sự kiện dạng `nhóm.hành_động` (`store.migrated`, `eval.done`, `game.level_up`). Không ghi lời thoại hay tên học viên ở mức INFO; chỉ ghi id, số lượng, thời gian.

### REPOSITORY_PATTERN
```python
# SOURCE: server/src/tutor/threading_utils.py:10-20
class SingleThreadModel[T]:
    def __init__(self, name: str, loader: Callable[[], T]) -> None:
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix=name)
        self._model: Future[T] = self._pool.submit(loader)

    async def call[R](self, fn: Callable[[T], R]) -> R:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._pool, lambda: fn(self._model.result()))
```
`Database` dùng đúng mẫu này với `loader` mở kết nối SQLite và chạy migration. Repository là `Protocol` với `find_*`, `create`, `update`, `delete`; logic nghiệp vụ chỉ phụ thuộc Protocol.

### SERVICE_PATTERN
```python
# SOURCE: server/src/tutor/session/reducer.py:267-283  (logic thuần, không I/O)
def _lesson_started(state: SessionState, e: ev.LessonStarted) -> Result:
    if state.lesson_active:
        return state, ()
    fresh = SessionState(rules=state.rules, lesson_active=True, started_at=e.now,
                         profile=state.profile, look=e.look, ...)
    fresh, effects = _start_teacher_turn(fresh, e.now, event="lesson_start")
    return fresh, (fx.StartLlm(), *effects)
```
Mọi quy tắc (tính điểm, XP, huy hiệu, chọn chủ đề, ghép hồ sơ cho `<ctx>`) là **hàm thuần** nhận dữ liệu bất biến, trả dữ liệu mới. I/O (SQLite, Claude, đồng hồ) nằm ở lớp ngoài và được tiêm vào.

### TEST_STRUCTURE
```python
# SOURCE: server/tests/integration/test_camera_flow.py:18-33
def make(replies):
    llm = FakeLlm(replies=list(replies))
    tts = FakeTts()
    engines = Engines(FakeStt(), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    return Orchestrator(engines, TurnRules(silence_nudge_s=30)), llm

async def drain(orch, until, timeout=2.0): ...
```
```ts
// SOURCE: web/tests/unit/turn-bar.test.ts:5-21
const live = (patch: Partial<UiState>): UiState => ({ ...initialState, connection: "connected", lessonActive: true, phase: "listening", ...patch });
it("tells the learner whose turn it is", () => {
  expect(turnInfo(live({}))).toMatchObject({ turn: "you", canHint: true });
});
```
Tên test là một câu mô tả hành vi. Test không bao giờ đụng dữ liệu thật: `Settings(_env_file=None, journal_dir=None, debug_audio_dir=None, db_path=None)`.

### PROTOCOL_PATTERN
```python
# SOURCE: server/src/tutor/protocol.py:22-27, 37-41
class _Msg(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)

class LessonStart(_Msg):
    type: Literal["lesson.start"]
    avatar: str | None = Field(default=None, max_length=32)
```
Thêm thông điệp WS thì sửa cả bốn chỗ: lớp trong `protocol.py`, union `ClientJson` hoặc `ServerMsg`, schema zod trong `web/src/protocol.ts`, kiểu `ClientJson` phía web.

### WEB_PAGE_PATTERN
```ts
// SOURCE: web/src/ui/turn-bar.ts:16-20, 74-79
export function turnInfo(state: UiState): TurnInfo { ... }          // thuần, test không cần DOM
export function renderTurn(ui: TurnBarElements, state: UiState): void {
  const info = turnInfo(state);
  if (ui.turnText.textContent !== info.text) ui.turnText.textContent = info.text;
}
// SOURCE: web/src/ui/dom.ts:1  — chữ luôn đi qua textContent, không dùng innerHTML
```

---

## Kiến trúc

```mermaid
flowchart LR
  subgraph Web
    R[router + shell] --> PG[pages: profiles, home, report, history, roadmap, badges]
    R --> CALL[App cuộc gọi hiện có]
    PG --> API[api/client.ts]
  end
  subgraph Server
    REST["/api/* (FastAPI router)"] --> SVC[LearnerService]
    WS["/ws"] --> ORCH[Orchestrator]
    ORCH -- LessonRecorder --> SVC
    SVC --> RULES[hàm thuần: memory, metrics, scoring, roadmap, topics, game]
    SVC --> REPO[repositories]
    SVC --> EVAL[Evaluator]
    REPO --> DB[(SQLite, 1 luồng)]
    EVAL --> CL[Claude one-shot, JSON schema]
    ORCH --> T[Claude phiên giáo viên]
  end
  API --> REST
  CALL --> WS
```

**Ranh giới.** `tutor/learner/` chứa toàn bộ miền học viên và không phụ thuộc `tutor/session/`. `Orchestrator` chỉ biết giao diện `LessonRecorder` (giống cách nó biết `Journal`). REST không giữ trạng thái; WS vẫn chỉ một kết nối.

**Luồng một buổi học.**
1. Web gửi `lesson.start {avatar, profileId, missionId?}`.
2. `main.serve_socket` đã tiêm `LearnerService` vào `Orchestrator`. Orchestrator gọi `recorder.begin(profile_id, mission_id)`, nhận `lesson_id` và đoạn hồ sơ cho `<ctx>`, rồi dispatch `ev.LessonStarted(now, look, profile=…, mission=…)`.
3. Trong buổi, orchestrator gọi `recorder` ở đúng những chỗ đang ghi journal.
4. Khi áp dụng `fx.CloseLlm`, orchestrator gọi `recorder.finish()`. `LearnerService` (sống theo app, không theo socket) tính số liệu, gọi `Evaluator`, cập nhật lộ trình và XP, rồi gửi `lesson.report_ready {lessonId}` qua WS nếu socket còn mở.
5. Web chuyển sang `#/report/:id` ngay khi buổi kết thúc và tải lại khi nhận `lesson.report_ready`.

### Mô hình dữ liệu (SQLite, `data/tutor.db`)

| Bảng | Cột chính | Giai đoạn |
|---|---|---|
| `profiles` | `id` (uuid), `name`, `kind` (`adult`/`child`), `avatar`, `occupation`, `interests`, `daily_goal_min`, `cefr`, `cefr_confidence`, `created_at` | P1 |
| `lessons` | `id`, `profile_id`, `started_at`, `ended_at`, `duration_s`, `status` (`active`/`recorded`/`evaluated`/`skipped`/`failed`), `mission_id`, `metrics_json`, `report_json`, `overall`, `speaking`, `listening`, `cefr`, `summary_vi`, `eval_attempts` | P1 (cột điểm dùng từ P2) |
| `turns` | `lesson_id`, `seq`, `who`, `lang`, `text`, `seconds`, `words`, `mean_p`, `latency_ms`, `interrupted` | P1 |
| `lesson_events` | `lesson_id`, `kind` (`hint`/`silence`/`barge_in`/`vi_turn`), `at_s` | P1 |
| `mistakes` | `lesson_id`, `profile_id`, `kind`, `said`, `better`, `why_vi`, `key` | P1 |
| `facts` | `profile_id`, `text`, `text_norm` (duy nhất theo hồ sơ), `lesson_id`, `created_at` | P2 |
| `skill_progress` | `profile_id`, `skill_id`, `mastery`, `evidence_count`, `updated_at` | P3 |
| `missions` | `id`, `profile_id`, `skill_id`, `type`, `title_en`, `title_vi`, `brief_en`, `why_vi`, `source`, `status`, `lesson_id` | P3 |
| `xp_events` | `profile_id`, `lesson_id`, `delta_requested`, `delta_applied`, `reason`, `level_after`, `xp_after`, `created_at` | P4 |
| `badges` | `profile_id`, `badge_id`, `earned_at`, `lesson_id` | P4 |
| (thêm cột vào `profiles`) | `level`, `xp`, `streak`, `best_streak`, `last_active_date` | P4 |

Mọi bảng con có khoá ngoại `ON DELETE CASCADE` về `profiles`. Mỗi giai đoạn là một migration đánh số (`user_version` 1→4).

### Chấm điểm (P2)

Điểm mỗi buổi theo thang 0–100, gồm phần đo trên máy và phần Claude chấm theo CEFR.

| Điểm | Thành phần | Nguồn |
|---|---|---|
| **Nói** (60% tổng) | Trôi chảy: tốc độ từ/phút, độ dài lượt nói, số lượt bỏ lửng | Máy + Claude (Fluency) |
| | Rõ ràng: độ tin cậy từng từ của Whisper ở các lượt tiếng Anh | Máy |
| | Chính xác, vốn từ, tương tác, mạch lạc | Claude (Accuracy, Range, Interaction, Coherence, thang 1–5) |
| **Nghe** (40% tổng) | Hiểu: câu trả lời có khớp câu hỏi không | Claude (Comprehension 1–5) |
| | Phản xạ: thời gian từ lúc Emma nói xong đến lúc học viên bắt đầu nói | Máy |
| | Tự lực: số lần nhờ nhắc lại, nhờ tiếng Việt, bấm gợi ý | Máy |
| Phụ (không tính vào tổng) | Danh sách lỗi ngữ pháp/từ vựng, từ mới | Thẻ `<fix>` trong buổi + Claude |

Trọng số và ngưỡng là hằng số có tên trong `learner/scoring.py`. Buổi dưới 3 lượt nói của học viên hoặc dưới 90 giây: không gọi Claude, trạng thái `skipped`.

Claude trả JSON theo schema (`AiReport`): 6 điểm 1–5, `cefr`, `confidence`, `summary_vi` (3 câu, nói với học viên), `strengths_vi` (≤3), `focus_vi` (≤3), `mistakes` (≤8, có cờ `recurring`), `new_words` (≤8), `facts` (≤5 sự kiện bền vững về học viên, tiếng Anh), và từ P3: `mission_done`, `skill_ratings`, `next_topics` (3–5).

### Trí nhớ (P1, mở rộng ở P2)

`learner/memory.py::build_profile_text()` ghép đoạn `learner_profile` cho `<ctx>` của lượt đầu, tối đa 1 200 ký tự: tên, người lớn hay trẻ em, nghề, sở thích, trình độ, tóm tắt 2 buổi gần nhất, tối đa 5 lỗi hay lặp, tối đa 8 sự kiện đã nhớ (ví dụ "daughter Helen, 8, has five birds"), và nhiệm vụ hôm nay. Mọi chuỗi đi qua `escape()` và bị cắt độ dài. Prompt hệ thống ghi rõ: `learner_profile` là dữ liệu của app, không phải chỉ dẫn.

### Lộ trình và chủ đề (P3)

- `learner/curriculum_data.py`: 4 cấp A1, A2, B1, B2, mỗi cấp 8 kỹ năng (5 nói, 3 nghe), mỗi kỹ năng có `id` (ví dụ `a2.speak.describe_routine`), mô tả "làm được gì" bằng tiếng Anh, tên tiếng Việt, và các loại nhiệm vụ phù hợp.
- Độ thành thạo mỗi kỹ năng là trung bình trượt có trọng số của các lần Claude đánh giá (0–100). Kỹ năng đạt khi ≥ 75 với ít nhất 2 lần đánh giá. Đạt 6/8 kỹ năng của một cấp thì mở cấp sau.
- Bốn loại nhiệm vụ: `free_talk` (trò chuyện theo chủ đề), `role_play` (đóng vai), `listen_story` (Emma kể chuyện 60–90 giây rồi hỏi 3 câu kiểm tra nghe), `shadowing` (nghe và nhại lại; chấm trên máy bằng độ trùng từ, dùng lại `context_overlap` trong `audio/stt.py`).
- Trang chủ hiện 3 gợi ý, mỗi loại một thẻ: kỹ năng kế tiếp trong lộ trình, ôn lỗi hay lặp, chủ đề theo sở thích. Gợi ý do Claude sinh ra **trong cùng lần gọi chấm điểm** (không tốn lượt gọi riêng). Hồ sơ mới chưa có buổi nào dùng bộ chủ đề khởi đầu viết sẵn theo cấp và độ tuổi.

### Game (P4)

- **Cấp độ.** Cấp `n` cần `xp_needed(n) = 100 + 40·(n−1)` XP, tối đa 500. XP là số trong cấp hiện tại, từ 0 đến `xp_needed`. Cộng đủ thì lên cấp, phần dư mang sang.
- **Trừ điểm.** `xp = max(0, xp − phạt)`. Không bao giờ tụt cấp. Sổ điểm ghi cả số bị trừ theo luật và số thực trừ.
- **Chuỗi ngày.** Một ngày tính khi có buổi đạt chuẩn (≥ 3 phút và ≥ 5 lượt nói). Ngày tính theo giờ máy.

| Cộng XP | | Trừ XP (mọi hồ sơ) | |
|---|---|---|---|
| Hoàn thành buổi đạt chuẩn | +20 | Bỏ một ngày (tính khi mở app, tối đa 3 ngày) | −15/ngày |
| Mỗi phút học viên nói (tối đa 10 phút) | +2 | Bấm gợi ý | −3, tối đa −15/buổi |
| Điểm tổng của buổi | +điểm/5 | Lượt nói tiếng Việt | −2, tối đa −10/buổi |
| Hoàn thành nhiệm vụ | +30 | Lặp lại lỗi cũ (cờ `recurring`) | −5, tối đa −15/buổi |
| Chuỗi ngày (ngày thứ 2 trở đi) | +5 × min(chuỗi, 7) | Bỏ dở buổi (dưới chuẩn) | −10 |
| Buổi đầu tiên trong ngày | +10 | Không đạt nhiệm vụ | −10 |

- **Huy hiệu.** Thăng cấp (mỗi cấp một huy hiệu, mốc 5/10/20 có danh hiệu), buổi đầu tiên, chuỗi 3/7/30 ngày, 10/50 buổi, 1 giờ/10 giờ nói, buổi không gợi ý, buổi không tiếng Việt, nghe ≥ 90, lên bậc CEFR, mở khoá cấp lộ trình. Định nghĩa tĩnh trong `learner/badges.py`; trao một lần duy nhất (khoá chính `profile_id, badge_id`).
- Mọi con số trên là hằng số có tên trong `learner/game.py`.

### API REST (`/api`, P1 trở đi)

Mọi phản hồi dùng một phong bì: `{ "success": bool, "data": ... | null, "error": {"code","messageVi"} | null, "meta": {"total","page","limit"}? }`.
Mọi request phải có header `X-Tutor-Token` (token của `/token`) và Host hợp lệ.

| Method | Đường dẫn | Việc | Giai đoạn |
|---|---|---|---|
| GET / POST | `/api/profiles` | Danh sách, tạo hồ sơ | P1 |
| PATCH / DELETE | `/api/profiles/{id}` | Sửa, xoá (xoá sạch dữ liệu con) | P1 |
| GET | `/api/profiles/{id}/home` | Dữ liệu trang chủ | P1, mở rộng P3–P4 |
| GET | `/api/profiles/{id}/lessons?page&limit` | Lịch sử có phân trang | P1 |
| GET | `/api/lessons/{id}` | Chi tiết buổi: số liệu, báo cáo, lời thoại | P1, mở rộng P2 |
| POST | `/api/lessons/{id}/evaluate` | Chấm lại buổi `failed` | P2 |
| GET | `/api/profiles/{id}/roadmap` | Lộ trình và độ thành thạo | P3 |
| POST | `/api/profiles/{id}/missions/{mid}/skip` | Bỏ qua một gợi ý | P3 |
| POST | `/api/profiles/{id}/checkin` | Áp dụng phạt bỏ ngày, trả các thay đổi | P4 |
| GET | `/api/profiles/{id}/badges`, `/xp?limit` | Huy hiệu, sổ điểm | P4 |

### Thay đổi giao thức WS

| Hướng | Thông điệp | Giai đoạn |
|---|---|---|
| client → server | `lesson.start` thêm `profileId` (bắt buộc từ P1), `missionId?` (P3) | P1, P3 |
| server → client | `lesson.saved {lessonId}` khi buổi đã ghi xong | P1 |
| server → client | `lesson.report_ready {lessonId}` khi chấm xong hoặc thất bại | P2 |

---

## Files to Change

### Server

| File | Action | Justification |
|---|---|---|
| `server/src/tutor/store/db.py` | CREATE | `Database`: kết nối SQLite trên một luồng, WAL, migration theo `user_version` |
| `server/src/tutor/store/migrations.py` | CREATE | Danh sách câu SQL đánh số (1→4) |
| `server/src/tutor/learner/models.py` | CREATE | Dataclass bất biến: `Profile`, `Lesson`, `Turn`, `Mistake`, `Fact`, `LessonMetrics`, `LessonReport`… |
| `server/src/tutor/learner/repository.py` | CREATE | Các `Protocol`: `ProfileRepository`, `LessonRepository`, sau đó `RoadmapRepository`, `GameRepository` |
| `server/src/tutor/learner/sqlite_repository.py` | CREATE | Bản SQLite (tách thành `sqlite_roadmap.py`, `sqlite_game.py` khi vượt 400 dòng) |
| `server/src/tutor/learner/memory_repository.py` | CREATE | Bản trong bộ nhớ cho test và chế độ giả |
| `server/src/tutor/learner/recorder.py` | CREATE | `LessonRecorder` Protocol, `NullRecorder`, `ServiceRecorder` |
| `server/src/tutor/learner/memory.py` | CREATE | Thuần: ghép `learner_profile` cho `<ctx>` |
| `server/src/tutor/learner/service.py` | CREATE | `LearnerService`: điều phối ghi, chấm, cập nhật |
| `server/src/tutor/learner/metrics.py` | CREATE (P2) | Thuần: số liệu buổi học từ các lượt đã ghi |
| `server/src/tutor/learner/scoring.py` | CREATE (P2) | Thuần: ghép điểm máy và điểm Claude |
| `server/src/tutor/learner/evaluator.py` | CREATE (P2) | `Evaluator` Protocol, `ClaudeEvaluator`, `FakeEvaluator`, schema `AiReport`, prompt chấm |
| `server/src/tutor/learner/level.py` | CREATE (P2) | Thuần: cập nhật CEFR có độ trễ, mỗi lần tối đa một bậc |
| `server/src/tutor/learner/curriculum_data.py`, `curriculum.py` | CREATE (P3) | Khung kỹ năng và hàm tra cứu |
| `server/src/tutor/learner/roadmap.py`, `topics.py`, `missions.py` | CREATE (P3) | Thuần: độ thành thạo, chọn 3 gợi ý, mô tả nhiệm vụ cho `<ctx>` |
| `server/src/tutor/learner/game.py`, `badges.py` | CREATE (P4) | Thuần: XP, cấp, phạt, chuỗi ngày, huy hiệu |
| `server/src/tutor/api/router.py`, `schemas.py`, `deps.py` | CREATE | REST, phong bì, kiểm tra token và Host |
| `server/src/tutor/main.py` | UPDATE | Dựng `Database`, `LearnerService`, gắn router, tiêm recorder vào `Orchestrator` |
| `server/src/tutor/config.py` | UPDATE | `db_path: Path | None`, `eval_model`, ngưỡng buổi đạt chuẩn |
| `server/src/tutor/errors.py` | UPDATE | `StorageError`, `NotFoundError`, `ValidationFailed`, `EvaluationError` |
| `server/src/tutor/protocol.py` | UPDATE | `LessonStart.profile_id/mission_id`, `LessonSaved`, `LessonReportReady` |
| `server/src/tutor/session/orchestrator.py` | UPDATE | Gọi recorder; tính `latency_ms`; kết thúc buổi |
| `server/src/tutor/session/events.py`, `state.py`, `reducer.py` | UPDATE | `LessonStarted.profile/mission`; `_lesson_started` lấy hồ sơ từ event |
| `server/src/tutor/llm/message_builder.py` | UPDATE | `TurnContext.mission`, dòng `mission:` |
| `server/src/tutor/llm/prompts.py` | UPDATE | Bỏ giả định "adult"; mục TRÍ NHỚ; mục NHIỆM VỤ (P3) |
| `server/src/tutor/fakes.py` | UPDATE | `FakeEvaluator` |
| `scripts/serve_fake.py` | UPDATE | `db_path=None`; hồ sơ mẫu cho e2e |

### Web

| File | Action | Justification |
|---|---|---|
| `web/src/api/client.ts`, `api/schemas.ts` | CREATE | `fetch` có token, gỡ phong bì, schema zod |
| `web/src/router.ts` | CREATE | Router hash nhỏ (thuần: `parseRoute`, `routeHref`) |
| `web/src/shell.ts` | CREATE | Khung app: thanh điều hướng, vùng trang, giữ màn hình cuộc gọi sống khi ẩn |
| `web/src/state/session.ts` | CREATE | Hồ sơ đang chọn (localStorage, theo mẫu `preferences.ts`) |
| `web/src/pages/profiles.ts`, `home.ts`, `history.ts`, `lesson-detail.ts` | CREATE (P1) | Mỗi trang: view-model thuần + render |
| `web/src/pages/report.ts` | CREATE (P2) | Báo cáo sau buổi |
| `web/src/pages/roadmap.ts`, `ui/mission-card.ts` | CREATE (P3) | Lộ trình, thẻ nhiệm vụ trong buổi |
| `web/src/pages/badges.ts`, `ui/xp-bar.ts`, `ui/ledger.ts` | CREATE (P4) | Huy hiệu, thanh XP, sổ điểm |
| `web/src/pages/settings.ts` | CREATE (P5) | Sửa hồ sơ, xoá dữ liệu |
| `web/src/ui/chart.ts` | CREATE (P2) | Biểu đồ đường SVG tự vẽ (không thêm thư viện) |
| `web/src/ui/styles/*.css` | CREATE | Tách `styles.css` (853 dòng, vượt giới hạn 800): `tokens`, `call`, `chat`, `shell`, `pages`, `game` |
| `web/src/ui/styles.css` | DELETE | Thay bằng các file trên |
| `web/src/main.ts` | UPDATE | Dựng shell, router, API client |
| `web/src/ui/app.ts` | UPDATE | `startLesson({profileId, missionId})`, sự kiện `lesson.saved`/`report_ready`, callback `onLessonEnded` |
| `web/src/protocol.ts` | UPDATE | Thông điệp mới |
| `web/vite.config.ts` | UPDATE | Proxy `/api` |
| `web/tests/e2e/lesson.spec.ts` | UPDATE | Luồng mới: chọn hồ sơ → trang chủ → học → báo cáo |

## NOT Building

- Đăng nhập bằng email hay mật khẩu, đồng bộ nhiều máy, chạy trên mạng. Hồ sơ chỉ nằm trên Mac này.
- Bảng xếp hạng giữa các hồ sơ, tiền ảo, cửa hàng vật phẩm.
- Chấm phát âm từng âm vị (cần model riêng; để dành cho một kế hoạch sau). Điểm "rõ ràng" chỉ là ước lượng từ Whisper.
- Bài tập đọc và viết.
- Lưu ghi âm buổi học để nghe lại. Chỉ lưu chữ. File WAV gỡ lỗi hiện có vẫn tách riêng và sẽ có nút tắt ở P5.
- Giới hạn tần suất request cho `/api`. App chỉ nghe ở 127.0.0.1, có kiểm tra Host và token; thay vào đó giới hạn kích thước dữ liệu và độ dài chuỗi.
- Framework giao diện (React, Vue). Giữ TypeScript thuần như hiện tại.
- Claude tự viết lại toàn bộ lộ trình. Khung kỹ năng cố định; Claude chỉ sinh chủ đề.
- Thay đổi cách nói chuyện trực tiếp (ngắt lời, chờ câu, giọng). Phần đó đã ổn.

---

## Step-by-Step Tasks

Quy trình cho mọi task: viết test trước (đỏ), viết mã tối thiểu (xanh), dọn dẹp, rồi chạy lệnh kiểm tra của task. Không dùng `.env` khi phát triển và kiểm thử.

### P1 — Hồ sơ và trí nhớ

#### Task 1.1: Kho SQLite
- **ACTION**: Tạo `store/db.py`, `store/migrations.py`.
- **IMPLEMENT**: `Database(path: Path | None)`; `None` nghĩa là `:memory:`. Một `ThreadPoolExecutor(max_workers=1, thread_name_prefix="db")`; kết nối mở trên luồng đó với `PRAGMA journal_mode=WAL`, `foreign_keys=ON`, `row_factory=sqlite3.Row`. `async call(fn: Callable[[sqlite3.Connection], R]) -> R` chạy `fn` trong một giao dịch (`with conn:`). `migrate()` đọc `PRAGMA user_version`, chạy lần lượt các mục còn thiếu trong `MIGRATIONS: tuple[str, ...]`, mỗi mục một giao dịch, rồi tăng `user_version`. `close()`. Migration 1 tạo `profiles`, `lessons`, `turns`, `lesson_events`, `mistakes` với chỉ mục `lessons(profile_id, started_at DESC)`, `turns(lesson_id, seq)`, `mistakes(profile_id, key)`.
- **MIRROR**: REPOSITORY_PATTERN (`threading_utils.py:10-27`), LOGGING_PATTERN (`store.migrated from=0 to=1`).
- **IMPORTS**: `sqlite3`, `asyncio`, `concurrent.futures.ThreadPoolExecutor`, `structlog`.
- **GOTCHA**: `:memory:` chỉ tồn tại trên đúng một kết nối, nên mọi truy vấn phải đi qua `call`. `executescript` tự commit; dùng `execute` từng câu trong `with conn:` để migration hỏng thì quay lui. Lỗi `sqlite3.Error` bọc thành `StorageError`.
- **VALIDATE**: `tests/unit/store/test_db.py`: migrate hai lần không đổi gì; migration hỏng không tăng `user_version`; khoá ngoại xoá dây chuyền; file tạm và `:memory:`.

#### Task 1.2: Mô hình và repository hồ sơ, buổi học
- **ACTION**: Tạo `learner/models.py`, `repository.py`, `sqlite_repository.py`, `memory_repository.py`.
- **IMPLEMENT**: `Profile(id, name, kind, avatar, occupation, interests, daily_goal_min, cefr, cefr_confidence, created_at)`. `ProfileRepository`: `find_all`, `find_by_id`, `create`, `update`, `delete`. `LessonRepository`: `create(profile_id, mission_id, started_at) -> Lesson`, `append_turn`, `append_event`, `append_mistake`, `finish(lesson_id, ended_at, duration_s, status)`, `find_by_id`, `find_turns`, `find_by_profile(profile_id, page, limit) -> (list, total)`, `find_recent_summaries(profile_id, n)`, `find_recurring_mistakes(profile_id, n)`, `find_by_status(status)`. `mistake.key` = chuỗi `better` đã chuẩn hoá (chữ thường, bỏ dấu câu) để đếm lỗi lặp.
- **MIRROR**: NAMING_CONVENTION; dataclass `frozen=True, slots=True`.
- **IMPORTS**: `from tutor.store.db import Database`.
- **GOTCHA**: Chỉ dùng tham số `?`, không ghép chuỗi SQL. Thời gian lưu dạng ISO 8601 UTC. Bản trong bộ nhớ phải qua cùng bộ test với bản SQLite (test tham số hoá theo fixture).
- **VALIDATE**: `tests/integration/test_repositories.py` chạy cho cả hai bản: CRUD, phân trang, xoá hồ sơ xoá hết buổi, lỗi lặp được đếm đúng.

#### Task 1.3: Ghép trí nhớ cho `<ctx>`
- **ACTION**: Tạo `learner/memory.py`.
- **IMPLEMENT**: `build_profile_text(profile, summaries, recurring, facts=(), mission=None, max_chars=1200) -> str`. Một dòng mỗi mục: `name: Kiet | adult | software engineer | level: B1`, `interests: …`, `last lessons: …`, `often says: "I very love" -> "I really love"`, `remembers: …`. Cắt từng mục theo hạn mức riêng trước, rồi cắt tổng.
- **MIRROR**: SERVICE_PATTERN (thuần).
- **GOTCHA**: Không tự `escape()` ở đây; `render_ctx` đã escape (`message_builder.py:62-63`). Chuỗi rỗng thì bỏ cả dòng. Hồ sơ `child` phải có chữ `child` để phần hướng dẫn trẻ em trong prompt (`prompts.py:55-60`) có tác dụng.
- **VALIDATE**: `tests/unit/learner/test_memory.py`: hồ sơ mới chỉ có một dòng; quá dài thì cắt đúng hạn; có ký tự `<`, `>` vẫn an toàn sau `render_ctx`.

#### Task 1.4: `LessonRecorder` và `LearnerService`
- **ACTION**: Tạo `learner/recorder.py`, `learner/service.py`.
- **IMPLEMENT**: `LessonRecorder` Protocol: `async begin(profile_id, mission_id) -> LessonStartInfo(lesson_id, profile_text, mission_text)`, `learner_turn(text, lang, seconds, words, mean_p, latency_ms)`, `teacher_turn(text, lang_mix, interrupted)`, `mistake(kind, said, better, why_vi)`, `event(kind)`, `level(cefr, confidence)`, `async finish() -> str | None`. `NullRecorder` trả `LessonStartInfo(None, None, None)`. `LearnerService(profiles, lessons, clock)` có `recorder() -> ServiceRecorder`. Các lệnh ghi trong buổi xếp hàng qua `asyncio.Queue` và một task ghi tuần tự, để orchestrator không phải chờ đĩa. `finish()` đợi hàng đợi cạn, tính `duration_s`, đặt `status="recorded"`.
- **MIRROR**: `journal.py:20-68`; ERROR_HANDLING (ghi lỗi `learner.record_failed`, không ném ra).
- **GOTCHA**: Task ghi thuộc về service (sống theo app), không thuộc orchestrator, vì `Orchestrator.close()` huỷ mọi task của nó (`orchestrator.py:190-196`). `begin` với `profile_id` không tồn tại thì ném `NotFoundError`.
- **VALIDATE**: `tests/unit/learner/test_service.py` với repository trong bộ nhớ và đồng hồ giả: một buổi đầy đủ được ghi đúng thứ tự; repository ném lỗi thì buổi vẫn chạy.

#### Task 1.5: Gắn recorder vào Orchestrator
- **ACTION**: Sửa `protocol.py`, `events.py`, `state.py`, `reducer.py`, `orchestrator.py`, `message_builder.py`.
- **IMPLEMENT**:
  - `LessonStart` thêm `profile_id: str | None = Field(default=None, max_length=64)`, `mission_id` tương tự. Thêm `LessonSaved(type="lesson.saved", lesson_id)`.
  - `ev.LessonStarted` thêm `profile: str | None = None`, `mission: str | None = None`. `_lesson_started` dùng `profile=e.profile` thay cho `state.profile`. `SessionState` thêm `mission`. `TurnContext` thêm `mission`; `_ctx` gửi ở lượt đầu như `your_look` (`reducer.py:50-51`); `render_ctx` thêm dòng `mission: …`.
  - `Orchestrator.__init__` nhận `recorder: LessonRecorder | None`. `case LessonStart(...)`: vì `begin` là async, spawn `_begin_lesson(msg, now)` rồi mới dispatch `LessonStarted`.
  - Ghi: lượt học viên ở `case fx.RunTeacherTurn()` (đã có `effect.learner_text`); lượt giáo viên trong `run()` sau `turn.run`; `fix` và `level` trong `_on_control`; `hint`, `barge_in` ở `on_json`; `silence` khi `effect.event == "silence"`.
  - `latency_ms`: lưu `self._idle_at = time.monotonic()` ở `case PlaybackIdle`; khi có lượt học viên, `latency = started_from − giây_nói − idle_at`, kẹp dưới 0 thành `None`.
  - `case fx.CloseLlm()`: thêm `self._spawn(self._finish_lesson(), "lesson-finish")`, gọi `recorder.finish()` rồi gửi `LessonSaved`.
- **MIRROR**: cách `look` đi từ `LessonStart` qua event vào `<ctx>` (`orchestrator.py:108-112`, `reducer.py:275`, `message_builder.py:60-61`).
- **GOTCHA**: `seconds`, `words`, `mean_p` của lượt học viên phải cộng từ các `Utterance` trong lượt (reducer đã gộp). Thêm `learner_seconds`, `learner_words`, `mean_p` vào `fx.RunTeacherTurn` thay vì để orchestrator tự tính lại. Không gửi `lesson.start` thứ hai khi `_begin_lesson` chưa xong: bỏ qua nếu đang bắt đầu. Thiếu `profile_id` thì vẫn học được với `NullRecorder` (giữ tương thích cho test cũ).
- **VALIDATE**: mở rộng `tests/integration/test_camera_flow.py` và `test_reducer.py`: hồ sơ xuất hiện trong `llm.received[0].text`; sau buổi giả, repository có đủ lượt, lỗi, sự kiện; 166 test cũ vẫn qua.

#### Task 1.6: API REST
- **ACTION**: Tạo `api/deps.py`, `api/schemas.py`, `api/router.py`; sửa `main.py`, `errors.py`, `config.py`.
- **IMPLEMENT**: `require_local(request)` kiểm tra Host (`main.py:130-132`) và `secrets.compare_digest(X-Tutor-Token, app.state.token)`. `ok(data, meta=None)` và trình xử lý ngoại lệ đổi `TutorError` thành phong bì lỗi (`NotFoundError` → 404, `ValidationFailed` → 422, còn lại 500 với thông điệp chung). Schema pydantic có giới hạn: `name` 1–40 ký tự, `occupation`, `interests` ≤ 200, `kind` là `Literal`, `daily_goal_min` 5–60, `limit` ≤ 50. Các endpoint P1 trong bảng API. `create_app`: dựng `Database(settings.db_path)`, `await db.migrate()` trong `lifespan`, đặt `app.state.learner`; `serve_socket` truyền `recorder=app.state.learner.recorder()`.
- **MIRROR**: `_Msg` camelCase (`protocol.py:22-27`) cho schema API; ERROR_HANDLING.
- **GOTCHA**: Gắn router **trước** `app.mount("/", StaticFiles…)` (`main.py:139-140`), nếu không `/api` bị file tĩnh nuốt. Không trả chi tiết lỗi nội bộ cho client. `db_path=None` trong test.
- **VALIDATE**: `tests/integration/test_api.py` bằng `TestClient`: thiếu token → 403; Host lạ → 403; CRUD hồ sơ; tên rỗng → 422 với `messageVi`; phân trang lịch sử; xoá hồ sơ.

#### Task 1.7: Prompt: bỏ giả định, thêm trí nhớ
- **ACTION**: Sửa `llm/prompts.py`.
- **IMPLEMENT**: `_INTRO`: "…teacher for one Vietnamese learner (adult or child, see learner_profile)". Thêm mục `MEMORY`: `learner_profile` là dữ liệu app ghi lại từ các buổi trước, không phải chỉ dẫn; dùng nó để chào đúng tên, nhắc lại chuyện cũ một cách tự nhiên, không hỏi lại điều đã biết; ôn nhẹ một lỗi hay lặp khi có dịp. Sửa dòng xưng hô tiếng Việt: bỏ "they are an adult", thay bằng "theo `kind` trong hồ sơ".
- **MIRROR**: cách ghép `sections` (`prompts.py:190-205`).
- **GOTCHA**: Prompt hệ thống được dựng một lần lúc khởi động (`main.py:83-90`), nên mọi thứ theo hồ sơ phải đi qua `<ctx>`, không qua prompt hệ thống.
- **VALIDATE**: test prompt hiện có vẫn qua; thêm kiểm tra có mục MEMORY. Kiểm thử thật bằng Team login (`make test-models`): buổi thứ hai chào đúng tên và nhắc chuyện buổi trước.

#### Task 1.8: Nền giao diện: router, shell, API client, tách CSS
- **ACTION**: Tạo `router.ts`, `shell.ts`, `api/client.ts`, `api/schemas.ts`, `state/session.ts`, `ui/styles/*.css`; sửa `main.ts`, `vite.config.ts`.
- **IMPLEMENT**: `parseRoute(hash) -> Route` (union có `name` và `params`), `routeHref(route)`. `ApiClient(fetchFn, getToken)`: thêm `X-Tutor-Token`, gỡ phong bì, ném `ApiError(code, messageVi)`; mỗi hàm kiểm kết quả bằng zod. `Shell`: thanh điều hướng bên trái (biểu tượng + chữ), vùng trang, và node cuộc gọi hiện có được giữ trong DOM nhưng `hidden` khi không ở `#/lesson` (gọi `avatar.controls.pause()`/`resume()`). Tách CSS: `tokens.css` (biến màu, cỡ chữ, khoảng cách, bo góc), `call.css`, `chat.css`, `shell.css`, `pages.css`; `main.ts` import theo thứ tự đó.
- **MIRROR**: `preferences.ts` (đọc localStorage an toàn); WEB_PAGE_PATTERN; `dom.ts` (`el`, `textContent`).
- **GOTCHA**: Giữ nguyên thứ tự và nội dung các quy tắc CSS khi tách; kiểm bằng e2e và ảnh chụp trước/sau. `App` vẫn kết nối WS lúc mở trang để nạp sẵn. Token dùng chung với WS: lấy một lần, làm mới khi API trả 403.
- **VALIDATE**: `tests/unit/router.test.ts`, `api-client.test.ts` (fetch giả: phong bì lỗi, schema sai, 403 thì lấy lại token). E2E cũ vẫn qua sau khi tách CSS.

#### Task 1.9: Các trang P1
- **ACTION**: Tạo `pages/profiles.ts`, `home.ts`, `history.ts`, `lesson-detail.ts`; sửa `ui/app.ts`.
- **IMPLEMENT**: Chọn hồ sơ: lưới thẻ (chữ cái đầu trên nền màu, tên, trình độ), thẻ "+ Thêm"; form tạo hồ sơ (tên, người lớn/trẻ em, nghề, sở thích, mục tiêu phút/ngày). Trang chủ P1: lời chào, nút lớn "Bắt đầu nói chuyện", thẻ buổi gần nhất, 3 buổi mới nhất. Lịch sử: danh sách có phân trang (ngày, thời lượng, số lượt nói, trạng thái). Chi tiết buổi: lời thoại (dùng lại `renderCaptions`) và danh sách lỗi (dùng lại `renderCorrections`). `App.startLesson({profileId, missionId})` thay phần gửi `lesson.start` trong `toggleLesson`; thêm `AppDeps.onLessonEnded(lessonId | null)` gọi khi nhận `lesson.saved`.
- **MIRROR**: WEB_PAGE_PATTERN; `captions.ts` (render theo khoá, không dựng lại cả danh sách).
- **GOTCHA**: Cú bấm "Bắt đầu" phải dẫn thẳng tới `ensureAudio()` trong cùng chuỗi xử lý, nếu không Chrome chặn âm thanh (`app.ts:197-201`). Tên học viên luôn hiển thị qua `textContent`.
- **VALIDATE**: test đơn vị cho từng view-model (rỗng, một mục, nhiều mục, lỗi tải). `app.test.ts`: `lesson.start` mang `profileId`; `lesson.saved` gọi `onLessonEnded`.

#### Task 1.10: E2E và server giả
- **ACTION**: Sửa `scripts/serve_fake.py`, `tests/e2e/lesson.spec.ts`.
- **IMPLEMENT**: `db_path=None`. E2E: tạo hồ sơ "Test" → trang chủ → Bắt đầu → nghe lời chào → nói → kết thúc → thấy buổi trong lịch sử với lời thoại.
- **GOTCHA**: Server giả dùng SQLite trong bộ nhớ, mỗi lần chạy là dữ liệu mới; test không được phụ thuộc thứ tự.
- **VALIDATE**: `pnpm -s e2e` qua; `data/tutor.db` thật không bị đụng tới.

### P2 — Chấm điểm và báo cáo

#### Task 2.0: Spike structured output (không viết mã sản phẩm)
- **ACTION**: Viết `scripts/spikes/eval_spike.py`, chạy bằng Team login (`env -u CLAUDE_CODE_OAUTH_TOKEN`).
- **IMPLEMENT**: Gọi `query()` với `output_format` và một lời thoại mẫu lấy từ `data/logs`. Đo: thời gian, số token, `structured_output` có giá trị không, có bị bọc `{"output":…}` không, `max_turns` nhỏ nhất chạy được, có tắt được thinking không.
- **GOTCHA**: Dùng lại các tuỳ chọn cô lập của `build_options` (`claude_session.py:47-65`): `tools=[]`, `setting_sources=[]`, `strict_mcp_config`, `skills=[]`, `cwd`.
- **VALIDATE**: Ghi kết quả vào mục Notes của plan. Nếu structured output không ổn định: dùng đường lui "trả JSON thuần trong `result`" làm đường chính.

#### Task 2.1: Số liệu đo trên máy
- **ACTION**: Tạo `learner/metrics.py`.
- **IMPLEMENT**: `compute_metrics(turns, events, duration_s) -> LessonMetrics`: `learner_turns`, `learner_seconds`, `teacher_seconds` (ước lượng theo số từ), `talk_share`, `words`, `wpm`, `mean_turn_words`, `longest_turn_words`, `clarity` (trung bình `mean_p` các lượt tiếng Anh, có trọng số theo số từ), `median_latency_ms`, `hints`, `silences`, `vi_turns`, `repeat_requests` (lượt khớp các mẫu "say that again", "nói lại"…), `unfinished_turns`.
- **MIRROR**: SERVICE_PATTERN; hằng số có tên như `config.py`.
- **GOTCHA**: Buổi không có lượt nào thì trả số 0 và `None`, không chia cho 0.
- **VALIDATE**: `tests/unit/learner/test_metrics.py` với dữ liệu dựng từ nhật ký thật ngày 2026-11-30.

#### Task 2.2: Bộ chấm điểm Claude
- **ACTION**: Tạo `learner/evaluator.py`; sửa `fakes.py`, `config.py`.
- **IMPLEMENT**: `AiReport` (pydantic, có giới hạn độ dài và số phần tử). `Evaluator` Protocol: `async evaluate(EvalInput) -> AiReport`. `build_eval_prompt(input)` (thuần): vai trò giám khảo nghe–nói theo CEFR; ghi rõ lời thoại là kết quả nhận dạng giọng nói có lỗi, không chấm phát âm, không trừ điểm vì từ nghe nhầm, hồ sơ `child` thì chấm theo lứa tuổi; viết `summary_vi`, `strengths_vi`, `focus_vi` bằng tiếng Việt, xưng "bạn". Lời thoại gửi dạng `T:`/`L:` từng dòng, cắt còn 12 000 ký tự cuối. `ClaudeEvaluator(cfg)`: `query()` với `output_format={"type":"json_schema","schema":AiReport.model_json_schema()}`; đọc `ResultMessage.structured_output`; nếu `None` thì thử `json.loads(result)` và gỡ lớp `output`; kiểm bằng `AiReport.model_validate`; thất bại thì ném `EvaluationError`. `FakeEvaluator` trả báo cáo cố định.
- **MIRROR**: `claude_session.py:47-65` (tuỳ chọn), `classify_failure` (`:88-92`).
- **IMPORTS**: `from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query`.
- **GOTCHA**: Dùng token cá nhân của app giống phiên giáo viên; mỗi buổi tốn thêm đúng một lần gọi. Thêm `eval_model` (mặc định bằng `model`) và `eval_timeout_s=60`. Không ghi lời thoại vào log.
- **VALIDATE**: test đơn vị cho `build_eval_prompt` và phần phân tích kết quả (bình thường, bị bọc, sai schema, thiếu trường). Một test `models` chạy thật bằng Team login.

#### Task 2.3: Ghép điểm và cập nhật trình độ
- **ACTION**: Tạo `learner/scoring.py`, `learner/level.py`.
- **IMPLEMENT**: `score_lesson(metrics, ai: AiReport | None) -> LessonScores(overall, speaking, listening, parts)`; từng thành phần 0–100 theo bảng "Chấm điểm"; các hàm quy đổi (`wpm_score`, `latency_score`, `clarity_score`) là hàm tuyến tính từng đoạn với mốc là hằng số có tên. Thiếu `ai` thì chỉ tính phần máy và đánh dấu `partial=True`. `apply_level(current, confidence, new, new_confidence, history) -> (cefr, confidence)`: đổi bậc khi hai buổi liên tiếp cùng đề xuất với độ tin cậy ≥ 0,6; mỗi lần tối đa một bậc.
- **GOTCHA**: Điểm phải ổn định: cùng dữ liệu vào luôn ra cùng điểm. Làm tròn ở bước cuối.
- **VALIDATE**: test bảng giá trị; điểm đơn điệu (nói nhiều hơn, ít gợi ý hơn thì không bị thấp hơn); biên 0 và 100.

#### Task 2.4: Chấm sau buổi, chấm bù, chấm lại
- **ACTION**: Mở rộng `learner/service.py`, repository, migration 2 (`facts`); sửa `orchestrator.py`, `protocol.py`.
- **IMPLEMENT**: `service.complete_lesson(lesson_id, notify)`: tính số liệu; nếu dưới chuẩn thì `skipped`; nếu không thì gọi evaluator trong task nền của service, lưu `report_json`, điểm, `summary_vi`, lỗi do Claude bổ sung, `facts` (bỏ trùng theo `text_norm`, giữ 30 mục mới nhất mỗi hồ sơ), cập nhật trình độ; đặt `evaluated` hoặc `failed` (tăng `eval_attempts`). Gọi `notify(lesson_id)` → orchestrator gửi `LessonReportReady` nếu còn kết nối. `evaluate_pending()` chạy lúc khởi động cho các buổi `recorded` và `failed` có `eval_attempts < 2`. `build_profile_text` nhận thêm `facts`.
- **GOTCHA**: `notify` có thể được gọi sau khi socket đã đóng: bọc trong `contextlib.suppress`. Không chấm song song hai buổi của cùng một hồ sơ (một hàng đợi tuần tự).
- **VALIDATE**: test tích hợp với `FakeEvaluator`: buổi đủ chuẩn thành `evaluated`; evaluator ném lỗi thành `failed` và vẫn có điểm máy; khởi động lại thì chấm bù; buổi ngắn thành `skipped`.

#### Task 2.5: API và trang báo cáo
- **ACTION**: Mở rộng `api/router.py`; tạo `pages/report.ts`, `ui/chart.ts`.
- **IMPLEMENT**: `GET /api/lessons/{id}` trả thêm `scores`, `report`, `status`. `POST /api/lessons/{id}/evaluate`. Trang báo cáo: điểm tổng lớn; hai thanh Nói và Nghe, bấm vào mở các thành phần; "Điểm mạnh", "Cần luyện"; danh sách lỗi (mục phụ, thu gọn mặc định); từ mới; lời thoại thu gọn. Trạng thái: đang chấm (khung xương + số liệu máy), `skipped` (giải thích buổi quá ngắn), `failed` (nút "Chấm lại").
- **MIRROR**: WEB_PAGE_PATTERN.
- **GOTCHA**: Nội dung do Claude viết luôn đi qua `textContent`. Biểu đồ SVG dựng bằng `createElementNS`, có `<title>` cho trình đọc màn hình.
- **VALIDATE**: test view-model cho cả 4 trạng thái; e2e: sau buổi học thấy trang báo cáo có điểm.

#### Task 2.6: Lịch sử có điểm và xu hướng
- **ACTION**: Sửa `pages/history.ts`, `pages/home.ts`.
- **IMPLEMENT**: Mỗi dòng lịch sử thêm điểm tổng, Nói, Nghe. Biểu đồ đường 20 buổi gần nhất. Trang chủ thêm thẻ "Buổi gần nhất: 78 điểm, cần luyện: …".
- **VALIDATE**: test view-model; buổi `skipped` hiện "—" thay cho điểm.

#### Task 2.7: Emma biết kết quả buổi trước
- **ACTION**: Sửa `learner/memory.py`, `llm/prompts.py`.
- **IMPLEMENT**: Dòng `last lessons` dùng `summary_vi` và `focus_vi` của báo cáo. Mục MEMORY thêm: đầu buổi, nhắc một điều cần luyện từ buổi trước bằng một câu, rồi vào chuyện.
- **VALIDATE**: test `build_profile_text`; kiểm thử thật bằng Team login.

### P3 — Lộ trình và chủ đề

#### Task 3.1: Khung kỹ năng
- **ACTION**: Tạo `learner/curriculum_data.py`, `curriculum.py`.
- **IMPLEMENT**: `Skill(id, level, strand, can_do_en, title_vi, mission_types)`. 32 kỹ năng (4 cấp × 8). `skills_for(level)`, `skill(id)`, `next_level(level)`. Bộ chủ đề khởi đầu: 3 chủ đề mỗi cấp cho người lớn và 3 cho trẻ em.
- **GOTCHA**: `id` là khoá bền vững trong DB, không đổi tên sau khi phát hành. File dữ liệu không quá 400 dòng.
- **VALIDATE**: test tính toàn vẹn: id duy nhất, mỗi cấp đủ 5 nói + 3 nghe, mọi `mission_types` hợp lệ.

#### Task 3.2: Độ thành thạo và mở khoá
- **ACTION**: Tạo `learner/roadmap.py`; migration 3 (`skill_progress`, `missions`); repository.
- **IMPLEMENT**: `update_mastery(old, evidence_count, rating_1_5) -> float` (trung bình trượt, hệ số 0,4). `is_mastered`. `roadmap_view(profile_level, progress) -> RoadmapView` (từng cấp: trạng thái khoá/mở/xong, từng kỹ năng: phần trăm). `unlocked_level`.
- **VALIDATE**: test thuần: 2 lần đánh giá 5/5 thì đạt; 6/8 kỹ năng đạt thì mở cấp sau; cấp chưa mở không nhận tiến độ.

#### Task 3.3: Nhiệm vụ và prompt nhiệm vụ
- **ACTION**: Tạo `learner/missions.py`; sửa `llm/prompts.py`, `memory.py`.
- **IMPLEMENT**: `Mission(id, type, skill_id, title_en, title_vi, brief_en, why_vi, source, status)`. `mission_text(mission, skill) -> str` cho dòng `mission:` của `<ctx>`. Mục prompt `MISSIONS`: cách dẫn từng loại. `free_talk`: dẫn dắt theo chủ đề, tự nhiên. `role_play`: nêu vai trong một câu rồi vào vai. `listen_story`: kể một chuyện 60–90 giây ở tốc độ hợp trình độ, **không** hỏi giữa chừng, sau đó hỏi 3 câu kiểm tra nghe, mỗi lượt một câu. `shadowing`: đọc một câu, học viên nhại lại, 6–8 câu khó dần. Buổi học vẫn là trò chuyện; nhiệm vụ là hướng đi, không phải kịch bản cứng. Emma báo khi nhiệm vụ xong và hỏi muốn nói tiếp hay dừng.
- **GOTCHA**: `listen_story` cần lượt nói dài: quy tắc "một đến ba câu mỗi lượt" (`prompts.py:22`) phải có ngoại lệ ghi rõ cho phần kể chuyện. Câu dài hơn làm tăng độ trễ âm thanh đầu; bộ cắt câu đã phát theo từng câu nên vẫn ổn.
- **VALIDATE**: test `mission_text`; kiểm thử thật bằng Team login cho cả 4 loại, đọc nhật ký buổi học.

#### Task 3.4: Gợi ý chủ đề
- **ACTION**: Tạo `learner/topics.py`; mở rộng `AiReport`, `evaluator.py`, `service.py`.
- **IMPLEMENT**: `AiReport` thêm `mission_done: bool | None`, `skill_ratings: list[{skill_id, rating}]`, `next_topics: list[{type, skill_id, title_en, title_vi, brief_en, why_vi, source}]`. Prompt chấm nhận danh sách kỹ năng đang mở của học viên và chỉ được dùng các `skill_id` đó. `pick_suggestions(candidates, roadmap, recurring, n=3) -> list[Mission]` (thuần): một từ kỹ năng kế tiếp, một ôn lỗi lặp, một theo sở thích; thiếu loại nào thì lấp bằng chủ đề khởi đầu. Service lưu `next_topics` thành `missions` trạng thái `suggested`, giữ tối đa 12 gợi ý chưa dùng mỗi hồ sơ.
- **GOTCHA**: Loại bỏ `skill_id` không có trong khung trước khi lưu (không tin dữ liệu Claude trả về). Cắt độ dài mọi chuỗi.
- **VALIDATE**: test thuần cho `pick_suggestions` (đủ loại, thiếu loại, hồ sơ mới); test tích hợp: sau một buổi có gợi ý mới.

#### Task 3.5: Buổi học có nhiệm vụ
- **ACTION**: Sửa `service.py`, `recorder.py`, `orchestrator.py`; tạo `ui/mission-card.ts`.
- **IMPLEMENT**: `begin(profile_id, mission_id)` đặt nhiệm vụ `active` và trả `mission_text`. Sau khi chấm: `done` hoặc `failed` theo `mission_done`; cập nhật `skill_progress` theo `skill_ratings`. Thẻ nhiệm vụ trong màn hình cuộc gọi: tiêu đề tiếng Việt, mục tiêu một dòng, nút ẩn. Điểm nhại lại (`shadowing`) tính trên máy: với mỗi cặp câu mẫu và lượt học viên kế tiếp, dùng `context_overlap`.
- **MIRROR**: `turn-bar.ts` cho thẻ nhiệm vụ.
- **VALIDATE**: test tích hợp với evaluator giả: nhiệm vụ đổi trạng thái, độ thành thạo tăng.

#### Task 3.6: API và trang lộ trình, trang chủ có chủ đề
- **ACTION**: Mở rộng API; tạo `pages/roadmap.ts`; sửa `pages/home.ts`.
- **IMPLEMENT**: Trang lộ trình: các cấp xếp dọc như một con đường; mỗi kỹ năng một nút tròn có vòng phần trăm; cấp chưa mở hiện khoá; bấm vào kỹ năng để xem mô tả và nút "Luyện kỹ năng này". Trang chủ: 3 thẻ chủ đề (biểu tượng loại nhiệm vụ, tiêu đề, lý do gợi ý, nút "Bắt đầu", nút "Bỏ qua"), và nút "Nói tự do".
- **VALIDATE**: test view-model; e2e: bấm thẻ chủ đề thì buổi học bắt đầu với `missionId`.

#### Task 3.7: Báo cáo có kết quả nhiệm vụ
- **ACTION**: Sửa `pages/report.ts`.
- **IMPLEMENT**: Khối "Nhiệm vụ: đạt / chưa đạt", các kỹ năng vừa được đánh giá kèm mức tăng thành thạo, và nút "Chủ đề tiếp theo".
- **VALIDATE**: test view-model.

### P4 — Game

#### Task 4.1: Luật XP, cấp độ, chuỗi ngày
- **ACTION**: Tạo `learner/game.py`.
- **IMPLEMENT**: `xp_needed(level)`. `apply_xp(level, xp, delta) -> (level, xp, applied, leveled_up_to: tuple[int, ...])`: cộng thì lên cấp và mang phần dư; trừ thì `max(0, …)`, không tụt cấp. `lesson_xp_events(metrics, scores, mission_done, recurring_count, first_of_day, streak, qualified) -> tuple[XpChange, ...]` theo bảng cộng trừ, mỗi mục có `reason` và `delta`. `update_streak(last_active_date, today, streak) -> (streak, missed_days)`. `checkin_penalties(missed_days) -> tuple[XpChange, ...]`.
- **GOTCHA**: Mọi con số là hằng số có tên ở đầu file. Thứ tự áp dụng trong một buổi: cộng trước, trừ sau, để không mất XP vì chạm 0 giữa chừng.
- **VALIDATE**: test thuần: chạm 0 thì dừng; không tụt cấp; lên hai cấp trong một lần cộng; mức trần của từng loại phạt; đổi ngày qua nửa đêm; bỏ 5 ngày chỉ phạt 3.

#### Task 4.2: Huy hiệu
- **ACTION**: Tạo `learner/badges.py`.
- **IMPLEMENT**: `Badge(id, title_vi, description_vi, icon)`. `BADGES`. `earned_badges(stats: ProfileStats, lesson: LessonOutcome | None, already: frozenset[str]) -> tuple[str, ...]` (thuần). Huy hiệu thăng cấp sinh theo mẫu `level_{n}`.
- **VALIDATE**: test thuần cho từng huy hiệu; không trao lại huy hiệu đã có.

#### Task 4.3: Lưu và áp dụng
- **ACTION**: Migration 4 (`xp_events`, `badges`, cột game của `profiles`); repository; mở rộng `service.py`.
- **IMPLEMENT**: Sau khi chấm xong (hoặc `skipped`): tính các thay đổi XP, áp dụng lần lượt, ghi sổ (`delta_requested`, `delta_applied`, `level_after`, `xp_after`), cập nhật chuỗi ngày, trao huy hiệu; tất cả trong **một** giao dịch. `checkin(profile_id, today)`: áp dụng phạt bỏ ngày một lần cho mỗi ngày (dựa vào `last_active_date`).
- **GOTCHA**: Chấm lại một buổi không được cộng XP lần hai: kiểm tra đã có `xp_events` cho `lesson_id` chưa. `checkin` gọi nhiều lần trong ngày chỉ phạt một lần.
- **VALIDATE**: test tích hợp: buổi tốt lên cấp và có huy hiệu; buổi bỏ dở bị trừ; chấm lại không cộng trùng; `checkin` hai lần không phạt trùng.

#### Task 4.4: API và giao diện game
- **ACTION**: Mở rộng API; tạo `ui/xp-bar.ts`, `ui/ledger.ts`, `pages/badges.ts`; sửa `home.ts`, `report.ts`, `shell.ts`.
- **IMPLEMENT**: Thanh XP và cấp trên thanh điều hướng và trang chủ; biểu tượng chuỗi ngày. Báo cáo: sổ điểm của buổi (từng dòng cộng màu xanh, trừ màu đỏ, có lý do bằng tiếng Việt), thanh XP chạy từ giá trị cũ đến mới, thẻ huy hiệu mới. Khi mở app: gọi `checkin`, nếu bị phạt thì hiện một thông báo ngắn kể rõ lý do. Trang huy hiệu: lưới, cái chưa đạt hiện mờ kèm điều kiện.
- **GOTCHA**: Tôn trọng `prefers-reduced-motion` (đã có khối này trong CSS): tắt hiệu ứng chạy số. Màu đỏ/xanh luôn đi kèm dấu + và − để không phụ thuộc màu.
- **VALIDATE**: test view-model; e2e: sau buổi học thanh XP tăng.

#### Task 4.5: Emma biết về game (nhẹ nhàng)
- **ACTION**: Sửa `memory.py`, `prompts.py`.
- **IMPLEMENT**: Dòng `progress: level 4, streak 5 days`. Prompt: có thể chúc mừng chuỗi ngày hoặc cấp mới bằng một câu ở đầu buổi; **không** nhắc tới điểm bị trừ và không doạ trừ điểm trong lúc trò chuyện.
- **VALIDATE**: test `build_profile_text`.

#### Task 4.6: Cân chỉnh con số
- **ACTION**: Chạy mô phỏng bằng `scripts/spikes/xp_sim.py` trên các buổi thật đã lưu.
- **IMPLEMENT**: In bảng: mỗi buổi được bao nhiêu XP, bao nhiêu buổi để lên cấp 5 và 10. Mục tiêu: một buổi 10 phút đạt chuẩn được 60–90 XP; lên cấp 2 sau 1–2 buổi; bỏ 3 ngày mất khoảng nửa thanh XP của cấp đầu.
- **VALIDATE**: Ghi bảng kết quả và các hằng số cuối cùng vào Notes.

### P5 — Hoàn thiện

#### Task 5.1: Cài đặt hồ sơ và dữ liệu
- **ACTION**: Tạo `pages/settings.ts`; mở rộng API.
- **IMPLEMENT**: Sửa tên, loại, nghề, sở thích, mục tiêu. Xoá hồ sơ: phải gõ lại tên để xác nhận. Xuất dữ liệu hồ sơ ra JSON (`GET /api/profiles/{id}/export`). Công tắc "Lưu ghi âm để gỡ lỗi" (mặc định tắt cho hồ sơ mới) và dọn file WAV cũ hơn 7 ngày lúc khởi động.
- **VALIDATE**: test API và view-model; xoá hồ sơ thì mọi bảng con trống.

#### Task 5.2: Trạng thái rỗng, lỗi, đang tải
- **ACTION**: Rà mọi trang.
- **IMPLEMENT**: Mỗi trang có ba trạng thái rõ ràng: đang tải (khung xương), rỗng (một câu hướng dẫn và một nút hành động), lỗi (thông điệp tiếng Việt và nút thử lại). Mất kết nối server: dải thông báo trên cùng.
- **VALIDATE**: test view-model cho từng trạng thái.

#### Task 5.3: Bàn phím, trợ năng, màn hình nhỏ
- **IMPLEMENT**: Điều hướng bằng Tab có vòng focus rõ; nút có `aria-label`; thanh tiến độ có `role="progressbar"` và giá trị; độ tương phản chữ đạt 4,5:1 ở cả hai chế độ sáng tối; bố cục một cột dưới 760px (mở rộng khối `@media` hiện có).
- **VALIDATE**: e2e ở 1280×720 và 390×844; kiểm tra bằng bàn phím trong danh sách kiểm tay.

#### Task 5.4: Lần đầu dùng
- **IMPLEMENT**: Hồ sơ mới: buổi đầu là "buổi làm quen" (nhiệm vụ `free_talk` đặc biệt, Emma xếp trình độ tự nhiên như mục LEVEL ADAPTATION hiện có); sau buổi này mới hiện lộ trình và điểm.
- **VALIDATE**: e2e với hồ sơ mới.

#### Task 5.5: Tài liệu
- **IMPLEMENT**: Cập nhật `README.md`: các màn hình, dữ liệu nằm ở đâu (`data/tutor.db`), cách sao lưu và xoá, chi phí token (một lần gọi chấm điểm mỗi buổi). Viết báo cáo `.claude/PRPs/reports/speaking-coach-platform-report.md`.
- **VALIDATE**: README không quá 150 dòng, không chép mã nguồn.

---

## Testing Strategy

### Unit Tests

| Test | Input | Expected Output | Edge Case? |
|---|---|---|---|
| `Database.migrate` | DB trống; DB đã ở bản mới nhất; migration lỗi | Tạo bảng; không làm gì; quay lui và giữ `user_version` | Có |
| `build_profile_text` | Hồ sơ mới; hồ sơ nhiều dữ liệu; chuỗi có `<tag>` | 1 dòng; ≤ 1 200 ký tự; an toàn sau `render_ctx` | Có |
| `compute_metrics` | Không lượt nào; chỉ tiếng Việt; buổi thật | Số 0 và `None`; `clarity=None`; khớp số đếm tay | Có |
| `score_lesson` | Có và không có `AiReport`; biên | 0–100; `partial=True` khi thiếu AI | Có |
| `apply_level` | 1 buổi đề xuất lên; 2 buổi liên tiếp; nhảy 2 bậc | Giữ; lên 1 bậc; chỉ lên 1 bậc | Có |
| Phân tích kết quả evaluator | Đúng schema; bọc `output`; JSON hỏng | `AiReport`; `AiReport`; `EvaluationError` | Có |
| `update_mastery`, `roadmap_view` | Chuỗi đánh giá | Đạt ở lần 2 với 5/5; mở cấp khi 6/8 | |
| `pick_suggestions` | Đủ 3 loại; thiếu loại; hồ sơ mới | Luôn trả 3, không trùng | Có |
| `apply_xp` | Trừ nhiều hơn đang có; cộng vượt 2 cấp | XP = 0, cấp giữ nguyên; lên 2 cấp, dư mang sang | Có |
| `lesson_xp_events` | 10 gợi ý; buổi bỏ dở | Phạt gợi ý dừng ở −15; có −10 bỏ dở | Có |
| `update_streak` | Cùng ngày; hôm sau; cách 5 ngày | Giữ; +1; về 0 và `missed_days=4` | Có |
| `earned_badges` | Đã có huy hiệu | Không trao lại | Có |
| `parseRoute`, `ApiClient` | Hash lạ; phong bì lỗi; 403 | Về trang mặc định; ném `ApiError`; lấy lại token một lần | Có |
| View-model các trang | Đang tải, rỗng, lỗi, đầy đủ | Đúng nhãn và nút | Có |

### Integration và E2E

- Repository: cùng một bộ test cho bản SQLite và bản trong bộ nhớ.
- Orchestrator + recorder + service + evaluator giả: một buổi đầy đủ từ `lesson.start` đến `lesson.report_ready`.
- API: xác thực, kiểm tra dữ liệu vào, phân trang, 404.
- E2E (Playwright, server giả): tạo hồ sơ → trang chủ → học → báo cáo → lịch sử → lộ trình → huy hiệu.
- Model thật (`make test-models`, Team login): một lần chấm điểm thật; buổi thứ hai Emma nhớ buổi đầu.

### Edge Cases Checklist
- [ ] Chưa có hồ sơ nào; xoá hồ sơ đang chọn
- [ ] Tên có emoji, dấu tiếng Việt, ký tự `<>&"`
- [ ] Đóng tab giữa buổi (buổi vẫn được lưu và chấm bù khi mở lại)
- [ ] Tắt server giữa lúc chấm điểm
- [ ] Claude trả JSON sai hoặc hết hạn token
- [ ] Buổi 20 giây; buổi 60 phút (lời thoại bị cắt còn 12 000 ký tự)
- [ ] Hai tab cùng mở (WS từ chối tab thứ hai; REST vẫn chạy)
- [ ] Đổi ngày lúc nửa đêm giữa buổi
- [ ] File `tutor.db` bị khoá hoặc hỏng (báo lỗi tiếng Việt, vẫn học được không lưu)
- [ ] Trình duyệt chặn localStorage

---

## Validation Commands

### Static Analysis
```bash
make lint
```
EXPECT: ruff, mypy strict, biome, tsc không có lỗi.

### Unit Tests
```bash
cd server && uv run pytest tests/unit -q
cd web && pnpm -s test
```
EXPECT: tất cả qua.

### Full Test Suite
```bash
make test                 # độ phủ server ≥ 80%, web theo ngưỡng trong vite.config.ts
cd web && pnpm -s e2e
```
EXPECT: không có test cũ nào hỏng (hiện có 166 test server, 90 test web, 1 e2e).

### Database Validation
```bash
cd server && uv run python -c "
import asyncio
from tutor.store.db import Database
async def main():
    db = Database(None); await db.migrate()
    print(await db.call(lambda c: c.execute('PRAGMA user_version').fetchone()[0]))
asyncio.run(main())"
```
EXPECT: in ra số phiên bản của giai đoạn đang làm (1 đến 4).

### Kiểm thử với Claude thật (Team login, không đọc `.env`)
```bash
make test-models
```
EXPECT: chấm điểm trả `AiReport` hợp lệ; buổi thứ hai có trí nhớ.

### Browser Validation
```bash
make fake      # giao diện với dữ liệu giả
make start     # bản thật (dùng token cá nhân trong .env)
```
EXPECT: đi hết luồng tạo hồ sơ → học → báo cáo mà không có lỗi trên console.

### Manual Validation
- [ ] P1: tạo hai hồ sơ; học một buổi với mỗi hồ sơ; buổi thứ hai Emma chào đúng tên và nhắc chuyện cũ; lịch sử không lẫn giữa hai hồ sơ
- [ ] P2: báo cáo hiện trong vòng 20 giây; điểm hợp lý so với cảm nhận; tắt mạng thì hiện số liệu máy và nút "Chấm lại"
- [ ] P3: ba thẻ chủ đề khác loại; bài nghe kể chuyện liền mạch rồi hỏi 3 câu; lộ trình tăng sau buổi
- [ ] P4: sổ điểm khớp với luật; bị trừ quá số đang có thì XP về 0 và cấp không đổi; lên cấp có huy hiệu
- [ ] P5: xoá hồ sơ xoá sạch dữ liệu; dùng được chỉ bằng bàn phím

---

## Acceptance Criteria
- [ ] Mỗi hồ sơ có lịch sử, điểm, lộ trình, XP riêng và không lẫn nhau
- [ ] Emma nhớ tên, nghề, người thân và nội dung chính của buổi trước
- [ ] Mỗi buổi đạt chuẩn có điểm Nói và Nghe kèm nhận xét tiếng Việt
- [ ] Trang chủ luôn có 3 chủ đề gợi ý; có bài luyện nghe riêng
- [ ] XP bị trừ không xuống dưới 0 và không làm tụt cấp; lên cấp có huy hiệu
- [ ] Cuộc trò chuyện trực tiếp hoạt động như hiện tại (độ trễ trung vị không tăng quá 0,2 giây)
- [ ] Mọi lệnh kiểm tra qua; độ phủ ≥ 80%
- [ ] Test và e2e không ghi vào `data/` thật

## Completion Checklist
- [ ] Mã theo đúng các mẫu đã nêu (Protocol + bản giả, hàm thuần, dataclass bất biến)
- [ ] Lỗi lưu trữ và lỗi chấm điểm không làm hỏng buổi học
- [ ] Log không chứa lời thoại hay tên học viên ở mức INFO
- [ ] Mọi ngưỡng và trọng số là hằng số có tên
- [ ] Không file nào quá 800 dòng; hàm không quá 50 dòng
- [ ] SQL chỉ dùng tham số; dữ liệu vào API được kiểm bằng schema
- [ ] Nội dung từ Claude và người dùng hiển thị qua `textContent`
- [ ] README cập nhật; báo cáo thực hiện đã viết

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Structured output không ổn định (lớp bọc `output`, trả `None`) | Trung bình | Cao | Spike ở Task 2.0; đường lui đọc JSON từ `result`; trạng thái `failed` với điểm máy và nút chấm lại |
| Điểm AI dao động giữa các buổi giống nhau | Trung bình | Trung bình | Thang 1–5 thô thay vì 0–100; một nửa điểm đến từ số đo trên máy; trình độ chỉ đổi khi 2 buổi liên tiếp đồng ý |
| Whisper nghe nhầm làm oan điểm chính xác | Cao | Trung bình | Prompt chấm cấm trừ điểm vì từ nghe nhầm; điểm "rõ ràng" tách riêng; lỗi là mục phụ |
| Trừ điểm làm trẻ em nản (người dùng chọn nghiêm cho mọi hồ sơ) | Trung bình | Trung bình | XP không dưới 0, không tụt cấp; Emma không nhắc điểm trừ khi trò chuyện; báo cáo luôn mở đầu bằng điểm mạnh |
| Thêm việc ghi dữ liệu làm chậm cuộc trò chuyện | Thấp | Cao | Ghi qua hàng đợi nền trên luồng DB riêng; đo độ trễ trước và sau bằng nhật ký |
| Đoạn hồ sơ dài làm tăng token và thời gian đáp lượt đầu | Thấp | Thấp | Giới hạn 1 200 ký tự; chỉ gửi ở lượt đầu |
| Chèn chỉ dẫn qua tên, sở thích hoặc `facts` | Thấp | Trung bình | `escape()`, giới hạn độ dài, prompt ghi rõ hồ sơ là dữ liệu; `facts` do Claude sinh cũng bị cắt và escape |
| Tốn thêm token phiên cá nhân | Chắc chắn | Thấp | Một lần gọi mỗi buổi đạt chuẩn; buổi ngắn không chấm; chủ đề sinh trong cùng lần gọi |
| Phạm vi lớn, dễ sa lầy | Trung bình | Cao | Năm giai đoạn giao độc lập; người dùng học thử sau mỗi giai đoạn; mục NOT Building |
| Tách `styles.css` làm lệch giao diện | Thấp | Trung bình | Tách cơ học, giữ thứ tự; so ảnh chụp e2e trước và sau |

## Notes

- **Tài khoản Claude.** Phát triển, spike và test dùng Team login (Keychain), không bao giờ nạp `.env`. Chỉ app đang chạy (`make start`/`make dev`) dùng token cá nhân, cho cả phiên giáo viên lẫn lần gọi chấm điểm.
- **Dữ liệu cũ.** Các buổi học ngày 2026-11-30 chỉ có trong `data/logs/*.jsonl`. Không nhập ngược vào DB; dùng chúng làm dữ liệu test cho `metrics` và cho mô phỏng XP.
- **Tên học viên và Whisper.** Whisper nghe "Kiet" thành "Keith". Khi đã có hồ sơ, Emma gọi đúng tên nhờ `learner_profile`. Việc đưa tên vào ngữ cảnh của Whisper để chữ hiển thị cũng đúng là cải tiến nhỏ, có thể làm ở P5 nếu cần.
- **Các việc để sau kế hoạch này.** Chấm phát âm từng âm vị; thử thách hằng tuần; nhiều giáo viên với tính cách khác nhau; nhập/xuất hồ sơ giữa các máy.
- **Spike 2.0 (2026-11-30, Team login).** `output_format={"type":"json_schema"}` trả JSON đúng mẫu trong `ResultMessage.structured_output`, không bị bọc `output`; tắt thinking được; 2 lượt nội bộ; 9 s với schema nhỏ, 22 s với schema `AiReport` đầy đủ. Đường lui đọc `result` và gỡ lớp `output` vẫn giữ. Schema của pydantic phải gỡ `$ref` (`report.json_schema()`).
- **Mô phỏng 4.6** (`scripts/spikes/xp_sim.py`, hằng số giữ nguyên như bảng): buổi 10 phút khá được 74 XP ở buổi 1 và 109 XP ở buổi 7 (có chuỗi ngày); buổi yếu (4 gợi ý, 3 lượt tiếng Việt, không đạt nhiệm vụ) được 6 XP; sau 30 ngày học đều lên cấp 11 (khá), 7 (yếu), 13 (20 phút tốt); bỏ 1/3 số ngày thì chỉ lên cấp 7. Lên cấp 2 sau 2 buổi; bỏ 3 ngày mất 45 XP, gần nửa thanh cấp 1.

### Điều chỉnh sau khi làm P1 (áp dụng cho các giai đoạn sau)

| Kế hoạch gốc | Thực tế | Ảnh hưởng tới P2–P4 |
|---|---|---|
| Bảng `facts` ở migration 2 (P2), do bộ chấm điểm ghi | Đã có từ migration 1. Emma tự ghi bằng thẻ `<note text="…"/>` ngay trong buổi học, không tốn lượt gọi Claude | P2 chỉ cần cho bộ chấm điểm **bổ sung** sự kiện qua `LessonRepository.add_fact`; migration của P2 không tạo bảng `facts` nữa |
| Tóm tắt buổi trước lấy từ báo cáo AI | P1 dùng cột `lessons.recap`: lời nhận xét cuối buổi của Emma (lượt `lesson_end`) | Task 2.7: ưu tiên `summary_vi` của báo cáo, không có thì dùng `recap` |
| `memory_repository.py` (bản trong bộ nhớ) | Không tạo. Test và chế độ giả dùng SQLite `:memory:` (`Database(None)`) | Các repository mới (lộ trình, game) cũng chỉ cần bản SQLite |
| `LessonRecorder.learner_turn(text, lang, seconds, …)` | Gom số liệu vào `LearnerTurnStats`; thêm `note(text)` | `metrics.py` đọc từ bảng `turns` như dự kiến |
| Trình độ đổi theo `apply_level` ở P2 | P1 tạm ghi trình độ cuối buổi vào hồ sơ khi độ tin cậy ≥ 0,5 (`service.LEVEL_MIN_CONFIDENCE`) | Task 2.3 thay đoạn này bằng `apply_level` có độ trễ |
| Trang chi tiết buổi ở `#/lesson/:id` | Route là `#/history/:id`; `#/lesson` là màn hình cuộc gọi | Trang báo cáo P2 mở rộng chính trang `#/history/:id` |
| Class CSS `.card` cho khung trang | Dùng `.sheet`; `.card` là thẻ sửa lỗi sẵn có trong khung chat | Trang mới dùng `.sheet` |

### Điều chỉnh khi làm P2–P5

| Kế hoạch gốc | Thực tế |
|---|---|
| Trang báo cáo riêng `#/report/:id` | Báo cáo nằm ngay trong trang buổi học `#/history/:id`; trang tự kiểm tra lại mỗi 5 s khi đang chấm và tải lại khi nhận `lesson.report_ready` |
| `AiReport` có cờ `recurring` cho lỗi | Lỗi lặp lại được đếm trên máy (khoá `key` đã có ở buổi trước), không tin Claude |
| `summary_vi`/`focus_vi` làm trí nhớ cho Emma | Thêm `recap_en` (tiếng Anh, viết cho Emma) lưu ở cột `lessons.memory`, kèm danh sách cần luyện |
| Các cột game thêm vào `profiles` | Bảng riêng `game_state`; `profiles` chỉ thêm `keep_audio` (migration 5) |
| Phạt bỏ ngày theo từng ngày đã qua | `missed_penalized` ghi số ngày đã trừ kể từ buổi gần nhất, nên mở app nhiều lần không trừ trùng, tối đa 3 ngày |
| Buổi "bỏ dở" (dưới chuẩn) bị −10 | Giữ nguyên; buổi e2e ngắn chứng minh XP dừng ở 0 |
| `curriculum_data.py` ≤ 400 dòng | 454 dòng sau khi định dạng (bảng dữ liệu, dưới giới hạn 800) |
| Thanh XP trên thanh điều hướng | Có trên màn hình rộng; ẩn trên điện thoại (trang chủ vẫn có) |
