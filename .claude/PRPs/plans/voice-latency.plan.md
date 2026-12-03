# Plan: Emma trả lời nhanh hơn mà không đổi chất lượng buổi học

## Summary
Giảm thời gian từ lúc học viên ngừng nói tới lúc nghe tiếng Emma (hiện ~4,2 s trung vị, ~6,5 s ở 10% lượt chậm) xuống ~2,6–2,8 s / ~3,5–4 s, bằng cách cho các khâu chạy chồng lên nhau và bớt dữ liệu trên đường mạng yếu, không đổi model, không đổi quy tắc chờ học viên nói xong, không đổi lời Emma nói. Làm theo từng giai đoạn, mỗi giai đoạn có công tắc bật/tắt và số đo trước/sau trong nhật ký buổi học.

## User Story
Là học viên luyện nói với Emma (kể cả trên mạng Viettel yếu), tôi muốn nghe Emma trả lời ngay sau khi tôi nói xong, để cuộc nói chuyện tự nhiên như với người thật mà Emma vẫn nghe đúng và trả lời hay như bây giờ.

## Problem → Solution
Các khâu chạy nối tiếp: chờ im lặng 0,9 s → gửi cả câu lên → chuyển chữ → kiểm tra nói xong → Claude → đọc câu đầu → gửi âm thanh thô 24 kHz xuống qua Cloudflare. Mạng Viettel↔Cloudflare mất 20–40% gói nên các lượt chậm bị kéo dài chủ yếu ở đường mạng.
→ Đo đủ mọi khâu (kể cả chiều xuống), nén chiều xuống, đưa chiều xuống qua kênh trực tiếp khi có, stream âm thanh học viên trong lúc nói, cache bản đọc của câu cố định.

## Metadata
- **Complexity**: XL (chia 4 giai đoạn độc lập, mỗi giai đoạn Medium)
- **Source PRD**: N/A (từ phân tích trong phiên 2026-12-03)
- **PRD Phase**: N/A
- **Estimated Files**: ~25 (server ~10, web ~12, script 1, README)
- **Đã xong trước plan này**: commit `e217574` — chuyển chữ trước trong lúc chờ im lặng (`early_stt.py`, `early-preview.ts`) và số đo `wait ms=… ahead=1|0`.

---

## Số đo hiện tại (25 buổi gần nhất, nhật ký `data/logs/*.jsonl`)

| Khâu | Trung vị | 10% chậm nhất | Ghi chú |
|---|---|---|---|
| Chờ im lặng chốt câu | 0,9 s | 0,9 s | `VAD_TIMING.redemptionMs` — **không đổi** (chất lượng) |
| Gửi bản ghi lên | 0,16 s | 1,06 s | `client what=upload ms=` |
| Chuyển giọng thành chữ | 0,64 s | 0,78 s | `stt ms=`; đã che bởi `e217574` khi học viên thật sự nói xong |
| Từ lúc nhận câu tới gọi Claude (`commit_ms`) | 1,2 s | 2,2 s | gồm chuyển chữ + kiểm tra nói xong + chờ câu ngắn |
| Claude chữ đầu (`ttft_ms`) | 0,9 s | 2,2 s | dịch vụ ngoài |
| Đủ câu đầu (`first_segment_ms − ttft_ms`) | 0,24 s | ~0,4 s | đã cắt sớm ở dấu phẩy (xem dưới) |
| Đọc câu đầu (`first_tts_ms`) | 0,6 s | 0,9 s | Kokoro trên Mac |
| Gửi tiếng Emma xuống | **chưa đo** | **chưa đo** | âm thanh thô PCM16 24 kHz ≈ 48 KB/s qua Cloudflare |

Đường trực tiếp WebRTC (`direct_link.py`) đã có nhưng **chỉ chiều lên**, và chỉ mở được trong mạng nội bộ: nhật ký có `link=direct:host/v6` 145, `direct` 73, `host/v4` 29, `socket` 92 — học viên ở xa (Trung) luôn đi `socket`.

## Đợt 1 — làm ngay, không ảnh hưởng chất lượng (chốt 2026-12-03)

| Task | Việc | Vì sao không đổi chất lượng |
|---|---|---|
| 0 | Dọn comment đặt sai chỗ trong `web/src/protocol.ts` | Chỉ là chú thích |
| 1, 2 | Đo đủ các khâu (kể cả chiều xuống) + `scripts/latency_report.py` | Chỉ ghi nhật ký |
| 4 | Tiếng Emma đi qua kênh trực tiếp khi kênh đang mở | Âm thanh giữ nguyên từng byte, chỉ đổi đường đi; kênh đóng → tự về socket |
| 5 (phần đo) | Ghi loại candidate kênh trực tiếp mở được | Chỉ ghi nhật ký |
| 6 | Cache bản đọc câu cố định + đọc sẵn câu chào | Cùng câu, cùng giọng, cùng tốc độ, đọc sẵn từ trước |

Hôm qua (`de1e110`) chỉ làm **chiều lên**; chiều xuống (tiếng Emma) vẫn qua socket/Cloudflare (`main.py::_writer`). Task 4 hiện chỉ giúp học viên cùng mạng nội bộ với Mac (kênh chỉ mở bằng `host` candidate) cho tới khi xử lý Task 5. Rủi ro của Task 4 là thứ tự/mất đoạn khi tách đường, không phải chất lượng: phải có test đoạn âm thanh tới trước `speech.segment` và kênh đóng giữa lượt.

Để sau (cần nghe thử hoặc làm thử trước): Task 3 (Opus), Task 7 (cắt vế đầu ngắn hơn), Task 8–9 (stream âm thanh học viên).

### TODO — theo dõi Smart Turn (sau commit `3e3ed74`, 2026-12-03)
- [ ] Sau vài ngày học với quy tắc mới, chạy `python3 scripts/latency_report.py` và xem dòng cuối "mỗi 100 câu trả lời": **số lần chen ngang trên 100 câu trả lời có giữ quanh mốc cũ không (8,6 lần huỷ vì học viên nói tiếp, 6,3 lần học viên nói chen)**. Nếu tăng rõ thì nới lại hai thông số Smart Turn (`TUTOR_NORMAL_TURN_THRESHOLD` 0,30 → về 0,65; `TUTOR_LOW_SCORE_WAIT_S` 0,6 → về 1,2), rồi đo lại. Chỉ so các buổi sau lần `make start` có `3e3ed74`.

### Kết quả đợt 1 (2026-12-03, chưa commit lúc ghi)
- **Đã làm**: Task 0, 1, 2, 4, 5 (phần đo), 6. Server 768 test, web 553 test, E2E 6/6.
- **Khác plan ở Task 4**: không gửi tiếng Emma *chỉ* qua kênh trực tiếp, mà **gửi song song** (kênh + socket); máy học viên phát bản tới trước, mỗi đoạn một lần, theo số `order` của đoạn trong lượt (`web/src/ws/audio-order.ts`). Lý do: hàng phát (`SpeechQueue`) giả định đoạn tới đúng thứ tự; chỉ dùng kênh thì kênh đóng giữa lượt sẽ mất đoạn và kẹt lượt. Đoạn thiếu quá 1,5 s thì phát tiếp. Chốt tải: chỉ gửi bản thứ hai khi ≤ `TUTOR_DIRECT_DOWN_MAX_LESSONS` (1) buổi đang học.
- **Task 6**: chỉ giữ bản đọc khi câu được nói lần đầu (không đọc trước lúc khởi động) để không thêm việc cho Mac khi có người học; lời chào nhanh từ buổi thứ hai của cùng học viên (tới khi khởi động lại).
- **Kiểm chứng Task 4 trên Chrome thật** (server thử 8788): kênh nối `host/v4`, 8 mảnh / 78 KB tiếng Emma tới qua kênh; trên localhost bản socket vẫn thắng (không qua Cloudflare) — lợi ích thật chỉ đo được trên mạng Viettel sau `make start` (`arrive … via=direct` trong nhật ký).
- **Phát hiện phụ**: lỗi lint `noUnsafeOptionalChaining` trong test của `e217574` (đã sửa).

**Phát hiện khi khảo sát**: "đọc ngay vế đầu câu" **đã có sẵn** — `SentenceChunker` cắt câu đầu của lượt ở `, ; : —` khi đủ 20 ký tự (`EARLY_CUT_CHARS`). Bộ đệm cho câu nhắc ngắn cũng đã có (`_cue_audio`). Plan chỉ đo và tinh chỉnh, không làm lại.

---

## UX Design

### Before
```
Học viên nói xong ──0,9s im──▶ gửi cả câu (0,16 / 1,06s) ──▶ server chuyển chữ, Claude, đọc câu đầu
   ──▶ gửi âm thanh thô qua Cloudflare (chưa đo) ──▶ nghe Emma      ≈ 4,2 s (6,5 s lượt chậm)
```

### After
```
Học viên đang nói ──▶ âm thanh đã stream lên từng đoạn, chữ đã chuyển sẵn
Học viên nói xong ──0,9s im──▶ chỉ gửi "hết câu" ──▶ Claude, đọc câu đầu (câu cố định: có sẵn)
   ──▶ tiếng Emma nén Opus (~12 lần nhỏ hơn), qua kênh trực tiếp nếu có ──▶ nghe Emma  ≈ 2,6–2,8 s
```

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Lời Emma | như cũ | như cũ | Không đổi nội dung, giọng, nhịp |
| Thời điểm Emma bắt đầu nói | ~4,2 s sau khi học viên ngừng | ~2,7 s | Đo bằng `wait` |
| Học viên ngập ngừng giữa câu | Emma chờ 0,9 s | Emma chờ 0,9 s | Không đổi (không chen lời sớm hơn) |
| Trang quản trị | không có số tốc độ | thẻ "Tốc độ phản hồi" p50/p90 theo học viên & đường mạng | Giai đoạn 0 |

---

## Mandatory Reading

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 | `server/src/tutor/session/early_stt.py` | all | Mẫu cho tính năng có công tắc, giới hạn tải toàn máy, dùng lại kết quả có điều kiện |
| P0 | `web/src/audio/early-preview.ts` | all | Đọc bộ đệm của vad-web (bản ghim 0.0.31), điều kiện "chỉ thêm khoảng lặng" |
| P0 | `server/src/tutor/session/orchestrator.py` | 377-440, 534-536, 636-675, 720-750 | Nhận âm thanh, preview, gửi âm thanh, cache câu nhắc |
| P0 | `server/src/tutor/session/teacher_turn.py` | 200-232 | `_send_chunk`: nơi gửi từng đoạn tiếng Emma + mốc `first_audio_at` |
| P0 | `web/src/ws/client.ts` | 147-159 | `onMessage` → `parseSpeechAudio` → `onAudio` |
| P0 | `web/src/protocol.ts` | 10-25, 199-245 | `Ready`, `parseSpeechAudio`, frame builders |
| P1 | `server/src/tutor/direct_link.py` | 1-120 | Kênh trực tiếp chiều lên, `Reassembler` (khung chia mảnh) |
| P1 | `web/src/ws/direct-link.ts` | all | Phía máy học viên của kênh trực tiếp |
| P1 | `web/src/audio/utterance-upload.ts` | 60-120 | Cờ khả năng server (`serverReadsCompressed`), hàng đợi nén giữ thứ tự |
| P1 | `web/src/audio/opus-encode.ts`, `ogg-opus.ts` | all | Bộ mã Opus WebCodecs + đóng gói Ogg phía máy học viên |
| P1 | `server/src/tutor/audio/pcm.py` | 22-45 | `opus_from_bytes` (soundfile/libsndfile) |
| P1 | `web/src/audio/pcm-player.ts` | all | Phát PCM16 nối tiếp không hở |
| P1 | `server/src/tutor/tts/sentence_chunker.py` | 1-90 | Cắt sớm câu đầu (`EARLY_CUT_CHARS`) |
| P1 | `server/src/tutor/llm/fixed_reply.py` | all | Các câu cố định (chào hỏi, nhắc, tạm biệt) |
| P2 | `scripts/token_report.py` | all | Mẫu script đọc nhật ký để báo cáo |
| P2 | `server/tests/integration/test_early_stt_flow.py` | all | Mẫu test tích hợp qua orchestrator |
| P2 | `web/tests/unit/app.test.ts` | 60-160, 220-275 | Harness `setup()` + `ws().server(...)` |

## External Documentation

| Topic | Source | Key Takeaway |
|---|---|---|
| WebCodecs trên Safari | [caniuse WebCodecs](https://caniuse.com/webcodecs), [AudioDecoder](https://caniuse.com/mdn-api_audiodecoder) | `AudioDecoder` đầy đủ từ Safari 26; 16.4–18.7 chỉ một phần → **phải dò khả năng trên máy, có đường lui PCM** |
| Opus trong Web Audio Safari | [WebKit 238546](https://bugs.webkit.org/show_bug.cgi?id=238546), [WebKit 226922](https://lists.webkit.org/pipermail/webkit-unassigned/2021-June/982861.html) | WebM Opus ổn định từ Safari 17.4; **chưa có nguồn xác nhận Ogg Opus trong `decodeAudioData`** → thử trên iPhone thật trước khi bật |
| Opus codec registration | [W3C](https://www.w3.org/TR/webcodecs-opus-codec-registration/) | Gói Opus thô cho `AudioDecoder` (không cần vỏ Ogg) |
| libsndfile phía server | đã kiểm: libsndfile 1.2.2, `'OPUS' in sf.available_subtypes('OGG')` = True | Server ghi được Ogg Opus bằng `soundfile` có sẵn, không thêm thư viện |

```
KEY_INSIGHT: Safari cũ không giải mã được Opus một cách chắc chắn.
APPLIES_TO: Giai đoạn 1 (nén chiều xuống).
GOTCHA: Máy học viên tự thử giải mã một mẫu Opus nhỏ lúc kết nối; chỉ khi được mới báo `opusDown: true` trong `hello`. Không được thì server gửi PCM như cũ.
```

---

## Patterns to Mirror

### FEATURE_FLAG + CAPABILITY HANDSHAKE
```python
# SOURCE: server/src/tutor/config.py:31-34
    direct_link: bool = True
    # transcribe what the learner said while their device still waits to be sure they finished
    # (session/early_stt.py): Emma answers ~0.6 s sooner, the answer itself is the same
    early_stt: bool = True
```
```python
# SOURCE: server/src/tutor/protocol.py:185-190 (Ready)
    opus: bool = True
    # this server transcribes previews ahead (an older one would take them for recordings)
    early: bool = False
```
```ts
// SOURCE: web/src/audio/utterance-upload.ts:68-76
  serverReadsCompressed(reads: boolean, ahead = false): void {
    this.serverReads = reads;
    this.serverAhead = ahead;
  }
```
Quy tắc: mỗi khả năng mới = 1 cờ `TUTOR_*` + 1 trường trong `Ready`/`Hello` (mặc định `False` để bản cũ không vỡ) + máy học viên chỉ dùng khi bên kia nói có.

### SHARED LOAD LIMIT (toàn máy Mac)
```python
# SOURCE: server/src/tutor/session/early_stt.py:50-66, 85-101
class EarlySlots:
    def take(self) -> bool: ...
...
        task.add_done_callback(lambda _: self._slots.give_back())
```
GOTCHA đã gặp: trả chỗ trong `finally` của coroutine là **sai** — task bị huỷ trước khi chạy sẽ giữ chỗ mãi. Luôn dùng `add_done_callback`.

### JOURNAL LINE (mỗi khâu một dòng, khoá ngắn)
```python
# SOURCE: server/src/tutor/session/orchestrator.py:418-432
        self._journal.write(
            "stt.ahead",
            id=head.utterance_id[:8],
            seconds=round(len(audio) / head.sample_rate, 2),
            started=what,
        )
```
```ts
// SOURCE: web/src/ui/app.ts:742-747
    this.diag("wait", `ms=${ms} ahead=${this.waitAhead ? 1 : 0}`);
```

### ERROR_HANDLING (lỗi khâu phụ không làm hỏng buổi học)
```python
# SOURCE: server/src/tutor/session/orchestrator.py:412-425 (_recording)
        try:
            return opus_from_bytes(payload, MAX_UTTERANCE_S)
        except ValueError as exc:
            self._journal.write("utterance.unreadable", id=head.utterance_id[:8], why=str(exc)[:80])
            self.send(UtteranceArrived(utterance_id=head.utterance_id, ok=False))
            return None
```
Quy tắc: mọi đường nhanh đều có đường lui về cách cũ, và ghi lý do vào nhật ký.

### TEST_STRUCTURE (server)
```python
# SOURCE: server/tests/integration/test_early_stt_flow.py
def make(tmp_path, stt):
    tts = FakeTts()
    llm = FakeLlm(replies=[...])
    engines = Engines(stt, FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    return Orchestrator(engines, RULES, journal=FileJournal(tmp_path)), journal
...
    heard = await drain(orch, lambda m: m.get("type") == "stt.result")
```
### TEST_STRUCTURE (web)
```ts
// SOURCE: web/tests/unit/app.test.ts (setup harness)
const { layout, ws, open, mic } = setup({ ids: ["p1", "u1"] });
await open();
ws().server({ type: "ready", models: {}, opus: false, early: true });
```

---

## Files to Change

| File | Action | Justification |
|---|---|---|
| `scripts/latency_report.py` | CREATE | Báo cáo p50/p90 từng khâu từ nhật ký (giai đoạn 0) |
| `server/src/tutor/api/admin_routes.py`, `web/src/pages/admin*.ts` | UPDATE | Thẻ "Tốc độ phản hồi" (giai đoạn 0, tuỳ chọn) |
| `server/src/tutor/session/teacher_turn.py` | UPDATE | Ghi số byte/đoạn tiếng gửi xuống; nén Opus |
| `server/src/tutor/audio/pcm.py` | UPDATE | `opus_bytes(pcm16, rate)` dùng soundfile |
| `server/src/tutor/protocol.py` | UPDATE | `SpeechAudioHeader.codec`, `Hello.opus_down`, `Ready.stream_up`, khung `utterance.part`/`utterance.end` |
| `server/src/tutor/direct_link.py`, `main.py` | UPDATE | Gửi chiều xuống qua kênh trực tiếp |
| `web/src/audio/opus-decode.ts` | CREATE | Dò khả năng + giải mã Opus → Int16 giữ thứ tự |
| `web/src/ws/client.ts`, `web/src/ws/direct-link.ts` | UPDATE | Nhận tiếng Emma qua kênh trực tiếp; giải mã trước `onAudio` |
| `web/src/audio/utterance-stream.ts` | CREATE | Stream âm thanh học viên trong lúc nói (giai đoạn 3) |
| `server/src/tutor/session/utterance_stream.py`, `server/src/tutor/audio/ogg_mux.py` | CREATE | Ghép các gói Opus thành một bản ghi (giai đoạn 3) |
| `server/src/tutor/tts/phrase_cache.py` | CREATE | Cache bản đọc câu cố định (giai đoạn 2) |
| `web/src/protocol.ts` | UPDATE | Dọn comment đặt sai chỗ (xem Task 0) + trường mới |
| `README.md` | UPDATE | Mỗi giai đoạn một dòng, tên cờ tắt |

## NOT Building

- **Rút 0,9 s chờ im lặng hay khoảng chờ câu ngắn** — Emma sẽ chen lời người đang ngập ngừng (đổi chất lượng).
- **Đổi model Claude** sang model nhanh hơn — câu trả lời/sửa lỗi kém đi.
- **Chuyển giọng thành chữ trên máy học viên** (Whisper WebGPU, Moonshine…) — model nhỏ nghe kém hơn, máy yếu nóng (#44), chấm phát âm vẫn cần âm thanh trên server.
- **Viết lại server bằng Go/Rust** — Python chỉ điều phối; thời gian nằm ở mạng, model (đã chạy native MLX/ONNX) và Claude. Lợi vài ms, rủi ro rất cao.
- **Cho Emma nói "Mm-hm…" để lấp khoảng trống** — đổi trải nghiệm buổi học; đã có cơ chế đáp lời ngắn riêng.
- **Stream chuyển chữ bằng cửa sổ trượt Whisper** — tốn sức Mac, kết quả có thể khác; `e217574` đã che phần lớn.
- **Các quyết định kinh doanh** (ghi ở mục Notes, không phải task): gọi Claude sớm trước khi chốt câu (tốn thêm lượt gọi), khoá API thay gói cá nhân, nâng phần cứng/tách máy, số người học cùng lúc.

---

## Step-by-Step Tasks

### Giai đoạn 0 — Đo đủ (làm trước, không đổi hành vi)

#### Task 0: Dọn comment đặt sai chỗ
- **ACTION**: Trong `web/src/protocol.ts` ~dòng 210, comment `/** \`overlap\`: the learner started speaking… */` đang nằm trên `AheadMark` (do `e217574` chèn vào giữa). Chuyển nó xuống ngay trên `export function utteranceFrame`.
- **VALIDATE**: `pnpm -s lint && pnpm -s typecheck`.

#### Task 1: Đo chiều xuống
- **ACTION**: Ghi đủ số để tách "mạng chiều xuống" khỏi các khâu khác.
- **IMPLEMENT**:
  - Server (`teacher_turn.py::_send_chunk`): cộng dồn byte gửi của mỗi lượt; khi lượt xong ghi vào dòng `teacher.reply` thêm `audio_kb` và `first_chunk_kb`.
  - Web (`app.ts`): khi nhận đoạn `speech.audio` đầu tiên của lượt mới sau một câu của học viên → `diag("arrive", "ms=<từ lúc gửi câu tới lúc nhận đoạn đầu> kb=<cỡ đoạn đầu>")`. Mốc bắt đầu = lúc `upload.push` (đã có `waitFrom`, thêm `sentAt`).
  - Suy ra: `mạng hai chiều ≈ arrive.ms − e2e_ms` (e2e đo trên server từ lúc nhận câu tới lúc có tiếng đầu).
- **MIRROR**: JOURNAL LINE.
- **GOTCHA**: Không so đồng hồ máy học viên với đồng hồ Mac; mọi hiệu số đều lấy trong cùng một máy.
- **VALIDATE**: Test app: nhận `speech.audio` sau `onSpeechEnd` → có `diag arrive`; test server: `teacher.reply` có `audio_kb`.

#### Task 2: Báo cáo tốc độ
- **ACTION**: `scripts/latency_report.py [--days N] [--profile NAME]` đọc `data/logs/*.jsonl` (chỉ đọc, đường dẫn mặc định từ `config.journal_dir`), in p50/p90 của: `wait` (tách `ahead=1/0`), `upload`, `stt` (tách `early`), `commit_ms`, `ttft_ms`, `first_tts_ms`, `arrive`, `audio_kb`, theo đường `link=` (direct/socket).
- **MIRROR**: `scripts/token_report.py` (cách tìm file, in bảng, stdlib).
- **VALIDATE**: Unit test với 2 file nhật ký giả trong `tmp_path`.
- **Tuỳ chọn**: thẻ "Tốc độ phản hồi" trong tab Tổng quan của trang quản trị (cùng số, 7 ngày), theo mẫu `admin_costs.py`.

**Mốc quyết định sau giai đoạn 0**: chạy 2–3 ngày, đọc báo cáo. Nếu `arrive − e2e` (mạng) nhỏ ở lượt chậm thì giai đoạn 1 xuống ưu tiên thấp.

### Giai đoạn 1 — Chiều xuống nhẹ và ngắn hơn

#### Task 3: Nén tiếng Emma bằng Opus (có đường lui)
- **ACTION**: Server nén mỗi `TtsChunk.pcm16` thành Ogg Opus khi máy học viên báo giải mã được.
- **IMPLEMENT**:
  - `protocol.py`: `Hello.opus_down: bool = False`; `SpeechAudioHeader.codec: Literal["pcm16","opus"] = "pcm16"`.
  - `pcm.py`: `opus_bytes(pcm16: bytes, rate: int) -> bytes` qua `soundfile` (format `OGG`, subtype `OPUS`, 24 kHz → libsndfile chấp nhận 8/12/16/24/48 kHz), bitrate mặc định của libsndfile (kiểm tra nghe ≥ 32 kbit/s). Hàm thuần, test được.
  - `teacher_turn.py::_send_chunk` và đường câu nhắc (`orchestrator.py:735-747`): nếu kết nối có `opus_down` → gửi `codec="opus"` + byte Opus; lỗi nén → gửi PCM, ghi `audio.opus_failed` một lần.
  - Web `audio/opus-decode.ts`: `opusDownSupported(): Promise<boolean>` thử giải mã một mẫu Ogg Opus nhúng sẵn (vài trăm byte, tạo bằng chính `pcm.py` trong test) bằng `AudioContext.decodeAudioData`; `decodeOpusChunk(bytes, ctx) -> Int16Array`.
  - `ws/client.ts::onMessage`: nếu `header.codec === "opus"` → giải mã (async) rồi mới `onAudio`, **giữ đúng thứ tự** bằng một chuỗi promise theo kết nối; lỗi giải mã → `onBadMessage` + báo server chuyển về PCM (`{type:"audio.pcm"}`).
  - `hello` gửi `opusDown` theo kết quả dò.
- **MIRROR**: FEATURE_FLAG + CAPABILITY HANDSHAKE; ERROR_HANDLING; mẫu nén chiều lên `utterance-upload.ts` (`gaveUp`, `upload.raw why=`).
- **IMPORTS**: server `soundfile as sf`, `io`; web không thêm gói.
- **GOTCHA**:
  - Mỗi đoạn là một file Ogg riêng có `pre-skip` ~6,5 ms ở đầu; nối các đoạn phải **cắt đúng pre-skip** nếu không sẽ có tiếng tách giữa các đoạn → test nghe thử nối 3 đoạn.
  - Khẩu hình (`words/wtimes`) dựa vào thời lượng: độ dài sau giải mã phải bằng độ dài PCM gốc (±1 khung 20 ms); test khẳng định.
  - Safari: chưa chắc giải mã Ogg Opus (xem External Documentation) → chỉ bật khi dò thành công trên chính máy đó. Phải thử trên iPhone của Helen trước khi coi là xong.
  - `decodeAudioData` chạy trên luồng chính: đo `LoopMeter` trước/sau.
- **VALIDATE**: test `pcm.py` (nén→giải mã ≈ cùng độ dài); test client giữ thứ tự khi đoạn 2 giải mã xong trước đoạn 1; E2E Chrome: `audio_kb` giảm ~10 lần, buổi học chạy bình thường; nghe thử 5 câu so với PCM.

#### Task 4: Tiếng Emma đi qua kênh trực tiếp khi kênh đang mở
- **ACTION**: Dùng kênh WebRTC sẵn có (`direct_link.py`) cho cả chiều xuống.
- **IMPLEMENT**:
  - Server: `DirectLink.send(frame: bytes)` chia mảnh bằng `_PIECE` (giống chiều lên); orchestrator `send_audio` → nếu `inbox.link` đang mở thì gửi qua kênh, không thì socket. Tin JSON vẫn đi socket (giữ thứ tự điều khiển đơn giản).
  - Web `ws/direct-link.ts`: thêm `Reassembler` chiều xuống (port từ Python) → `parseSpeechAudio` → cùng `onAudio`.
  - Thứ tự giữa JSON (socket) và âm thanh (kênh): âm thanh tự mang `turnId/segmentId/seq`; `SpeechQueue` đã sắp theo các khoá này — **kiểm chứng** bằng test đoạn âm thanh tới trước `speech.segment`.
- **MIRROR**: `Reassembler` trong `direct_link.py:29-57`.
- **GOTCHA**: kênh đóng giữa lượt → các đoạn còn lại phải đi socket, không mất đoạn (gửi lại từ `seq` chưa xác nhận hoặc đơn giản: chuyển hẳn về socket từ lượt sau và chấp nhận mất lượt hiện tại? → chọn: lượt đang gửi tiếp tục trên socket từ đoạn kế tiếp; test).
- **VALIDATE**: test tích hợp với `DirectLink` giả; E2E trong mạng nội bộ: `arrive` giảm.

#### Task 5: Đường trực tiếp cho học viên ở xa (nghiên cứu + quyết định, chưa code)
- **ACTION**: Đo vì sao học viên ở xa không mở được kênh (chỉ có `host` candidate trong nhật ký): STUN đã cấu hình (`config.py:36-38`) nhưng không thấy `srflx`.
- **IMPLEMENT**: ghi loại candidate thành công vào nhật ký (`link=direct:srflx/...`), thử với 1 học viên ở xa; nếu NAT không cho xuyên → so sánh 3 lựa chọn: (a) TURN của Cloudflare Calls (miễn phí theo hạn mức, nhưng vẫn qua địa chỉ Cloudflare — có thể dính lỗi mất gói Viettel), (b) coturn trên một VPS nhỏ ở Việt Nam/Singapore (~5 USD/tháng), (c) giữ socket. Viết kết quả vào plan này rồi mới code.
- **VALIDATE**: bảng đo `arrive` theo `link=` trong báo cáo Task 2.

### Giai đoạn 2 — Câu cố định có sẵn tiếng

#### Task 6: Cache bản đọc câu cố định
- **ACTION**: `tts/phrase_cache.py`: LRU nhỏ (≤ 64 mục, khoá `(lang, text, pace, voice)`), chỉ dùng cho câu từ `FixedReply` (chào "Hi <tên>! Are you ready…", nhắc, tạm biệt) — không cho câu của Claude.
- **IMPLEMENT**: Bọc `TtsRouter.synthesize` cho đường `FixedReply`; **đọc trước** câu chào ngay khi `LessonStart` biết tên (trong lúc mở hồ sơ), vì buổi giám sát thấy câu chào mất 1,8 s để đọc và bị ngắt.
- **MIRROR**: `_cue_audio` (`orchestrator.py:232, 726-737`) — đã làm đúng việc này cho câu nhắc.
- **GOTCHA**: cache theo tiến trình (mất khi `make start`) là đủ; không ghi đĩa. Giới hạn bộ nhớ: 64 × ~150 KB PCM ≈ 10 MB.
- **VALIDATE**: test lần 2 cùng câu không gọi TTS; journal `teacher.fixed` có `cached=true`; `wait` của lượt chào giảm.

#### Task 7: Tinh chỉnh cắt sớm câu đầu (chỉ sau khi nghe thử)
- **ACTION**: Không code trước. Tạo 6 cặp mẫu `EARLY_CUT_CHARS` = 20 (hiện tại) và 12, đưa bạn nghe; chỉ đổi nếu bạn thấy không khác.
- **VALIDATE**: `first_segment_ms − ttft_ms` trước/sau trong báo cáo.

### Giai đoạn 3 — Stream âm thanh học viên trong lúc nói

#### Task 8: Spike (1 ngày, có thể bỏ)
- **ACTION**: Chứng minh trên Chrome + Safari: giữ một `AudioEncoder` Opus mở suốt lúc học viên nói, gửi gói ngay khi có, server ghép thành Ogg (port `ogg-opus.ts` sang `audio/ogg_mux.py`) và `opus_from_bytes` ra **đúng** bản ghi như khi gửi cả câu.
- **GOTCHA**: bộ đệm vad-web chỉ **thêm** khung khi đang nói (bị cắt về `preSpeechPadFrames` khi chưa nói) → bắt đầu stream từ lúc `speaking` = true, gói đầu gồm cả phần đệm trước; lúc chốt câu gửi phần khung còn lại + `utterance.end {id, frames}`. Kiểm tra số khung server nhận = độ dài `audio` của `onSpeechEnd`; khác → gửi lại cả câu như cũ.
- **VALIDATE**: so sánh mẫu: Whisper ra cùng chữ trên 30 bản ghi thật (như cách đã đo khi chọn 48 kbit/s ở `opus-encode.ts`).

#### Task 9: Stream thật (chỉ khi spike đạt)
- **IMPLEMENT**:
  - Giao thức: `utterance.part {utteranceId, seq, codec:"opus"}` + `utterance.end {utteranceId, frames, overlap}`; `Ready.stream_up: bool`.
  - Server `session/utterance_stream.py`: giữ gói theo `utteranceId` (giới hạn `MAX_UTTERANCE_S`, `MAX_PENDING_UTTERANCES`), khi `end` → ghép → vào đúng `on_binary` hiện tại (dùng chung kiểm tra trùng, journal `utterance`, `_screened`). Bản xem trước của `early_stt` lấy từ gói đã có trên server (không cần máy học viên gửi preview riêng nữa).
  - Web `audio/utterance-stream.ts` thay `UtteranceUpload.push` khi `stream_up`; mất kết nối giữa câu → gửi lại cả câu bằng đường cũ.
- **MIRROR**: `early_stt.py` (điều kiện dùng lại), `utterance-upload.ts` (đường lui).
- **VALIDATE**: test tích hợp: gói tới lẻ/mất gói/kết nối đổi giữa câu; E2E; `upload` p90 giảm ~1 s trong báo cáo.

---

## Testing Strategy

### Unit Tests

| Test | Input | Expected Output | Edge Case? |
|---|---|---|---|
| latency_report percentiles | 2 nhật ký giả | p50/p90 đúng, tách `ahead`, `link` | nhật ký rỗng/dòng hỏng |
| opus_bytes round trip | 1 s sine 24 kHz | giải mã ≈ 24000 mẫu (±480) | PCM rỗng → không gửi |
| client opus order | đoạn 2 giải mã xong trước đoạn 1 | `onAudio` theo seq 0,1 | lỗi giải mã → về PCM |
| direct downstream | khung 300 KB chia mảnh | ghép đúng | kênh đóng giữa khung |
| phrase cache | cùng câu 2 lần | TTS gọi 1 lần | khác `pace` → gọi lại |
| stream assemble | 12 gói + end | = bản ghi gửi một lần | thiếu gói → đường cũ |

### Edge Cases Checklist
- [ ] Trình duyệt không giải mã được Opus (Safari cũ) → PCM
- [ ] Học viên ngắt lời Emma giữa lúc đang giải mã các đoạn (barge-in: `stopAll` phải bỏ cả đoạn đang giải mã)
- [ ] Kênh trực tiếp đóng giữa lượt
- [ ] 2–3 buổi học cùng lúc (giới hạn tải toàn máy như `EarlySlots`)
- [ ] Mất mạng giữa câu khi đang stream
- [ ] Server cũ / app cũ (mọi trường mới mặc định tắt)

---

## Validation Commands

### Static Analysis
```bash
cd server && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file ruff check . && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file ruff format --check . && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file mypy src
cd web && pnpm -s lint && pnpm -s typecheck
```
EXPECT: không lỗi (cảnh báo `nextBand` không dùng trong `competency.ts` là có sẵn)

### Unit + Integration Tests
```bash
cd server && env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file pytest -q
cd web && npx vitest run
```
EXPECT: tất cả đạt (mốc hiện tại: server 755, web 542)

### Browser Validation (KHÔNG đụng app đang chạy ở 8787, KHÔNG build vào web/dist)
```bash
S=<scratchpad>
(cd web && npx vite build --outDir $S/dist-e2e --emptyOutDir)
# server thử ở 8788 dùng bản build tạm + nhật ký tạm (xem serve_fake.py, đổi web_dist và journal_dir)
# chạy Playwright với config tạm: testDir tuyệt đối, webServer: undefined; xong thì tắt 8788
```
EXPECT: E2E 6/6; nhật ký tạm có các dòng mới (`arrive`, `audio_kb`, `codec=opus`…)

### Manual Validation
- [ ] Nghe thử 5 câu Emma bản Opus vs PCM (không thấy khác)
- [ ] iPhone (Safari) của Helen: buổi học chạy, `hello` báo đúng `opusDown`
- [ ] Trung (ở xa, Mac): `wait` trước/sau theo báo cáo
- [ ] Mỗi giai đoạn: chạy 2–3 ngày rồi so báo cáo trước khi sang giai đoạn sau

---

## Acceptance Criteria
- [ ] Giai đoạn 0: báo cáo có đủ mọi khâu, kể cả chiều xuống
- [ ] Trung vị `wait` ≤ 3,0 s và p90 ≤ 4,5 s sau giai đoạn 1–2 (đo trên ≥ 100 lượt)
- [ ] Không có thay đổi nào ở: lời Emma, giọng, thời điểm chốt câu, kết quả chuyển chữ (so trên 30 bản ghi thật cho giai đoạn 3)
- [ ] Mỗi tính năng có cờ `TUTOR_*` tắt được, ghi trong README
- [ ] Tất cả lệnh kiểm tra đạt; không build vào `web/dist` khi app đang chạy

## Completion Checklist
- [ ] Theo đúng mẫu: cờ + bắt tay khả năng + đường lui + dòng nhật ký
- [ ] Giới hạn tải toàn máy cho mọi việc chạy nền mới
- [ ] Test theo harness có sẵn (`make()`, `drain()`, `setup()`, `ws().server`)
- [ ] Không thêm thư viện server (soundfile có Opus), không thêm gói web
- [ ] README cập nhật từng giai đoạn
- [ ] Commit mỗi giai đoạn riêng, chỉ khi được yêu cầu, quét secret trước khi commit

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Safari không giải mã Ogg Opus | Cao | Trung bình | Dò trên máy, đường lui PCM, thử iPhone thật trước khi coi là xong |
| Tiếng tách giữa các đoạn Opus | Trung bình | Cao (nghe ra) | Cắt pre-skip đúng; nghe thử; tắt bằng cờ |
| Thứ tự âm thanh/điều khiển khi tách đường (kênh vs socket) | Trung bình | Cao | Âm thanh tự mang turn/segment/seq; test đoạn tới trước |
| Spike stream thất bại (khung không khớp) | Trung bình | Thấp | Giai đoạn 3 là tuỳ chọn; `e217574` đã có phần lớn lợi ích STT |
| TURN qua Cloudflare vẫn dính mất gói Viettel | Cao | Trung bình | Đo trước (Task 5), cân nhắc VPS khu vực |
| Mac quá tải khi 2–3 buổi cùng lúc (nén Opus thêm việc) | Thấp | Trung bình | Nén Opus nhẹ (~ms/đoạn); đo `LoopMeter`/thời gian gửi |

## Notes
- **Quyết định kinh doanh để bạn cân nhắc (không nằm trong task)**:
  1. *Gọi Claude sớm* (ngay khi có chữ, trước khi chốt câu; huỷ nếu học viên nói tiếp): bớt tới ~1 s ở lượt phải chờ thêm, đổi lại tốn thêm lượt gọi Claude.
  2. *Khoá API thay gói cá nhân*: gọi thẳng API, bỏ lớp Agent SDK (cần đo lớp này tốn bao nhiêu trước), tính tiền theo lượng.
  3. *Phần cứng / tách dịch vụ*: chuyển chữ và đọc giọng sang máy có GPU khi số học viên tăng; hoặc giữ `max_live_lessons` = 2.
- **Kiến trúc đích**: đường ống chồng khâu (như Pipecat/LiveKit Agents) — stream lên, chuyển chữ dần, Claude sớm, đọc theo vế, nén chiều xuống. Plan này đi từng bước tới đó mà không thay khung hiện tại.
- **Ngôn ngữ lập trình**: không phải nút thắt (xem NOT Building).
- **Thứ tự đề xuất**: 0 → 1 (Task 3, 4; Task 5 song song chỉ đo) → 2 → 3 (spike trước). Mốc dừng sau mỗi giai đoạn để đọc số đo.
- **Confidence (một lượt làm đúng)**: giai đoạn 0: 9/10; 1: 6/10 (Safari, pre-skip); 2: 8/10; 3: 5/10 (phụ thuộc spike).
