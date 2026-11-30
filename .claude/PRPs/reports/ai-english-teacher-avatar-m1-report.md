# Implementation Report: Emma — M1 (voice teacher)

## Summary

Milestone M1 of the plan: a localhost web app on the Mac where the learner talks to "Emma" by voice. Browser VAD → Python server (Smart Turn end-of-turn, single-pass mlx-whisper STT) → one long-lived Claude session per lesson (Agent SDK, harness stripped) → TutorScript parser → sentence chunker → Kokoro (EN, word timings) / VieNeu (VI) → WebAudio playback with captions, correction cards, CEFR level, barge-in, silence nudges, lesson start/end. Runtime uses the personal token from `.env`; all dev tests use the Team Keychain login.

## Assessment vs Reality

| Metric | Predicted (Plan) | Actual |
|---|---|---|
| Complexity | XL overall; M1 ≈ 45 files | M1: 33 server src+test files, 20 web files, 8 scripts/config |
| Confidence | 8/10 for Phase 0–1 | Met; two real bugs found only by the live E2E run |
| Turn latency (utterance at server → first teacher audio) | p50 ≤ 2.5 s (Phase 1 gate) | 2.43 s on the real E2E run (+~0.6 s VAD silence) |

## Tasks Completed

| # | Task | Status | Notes |
|---|---|---|---|
| 0.0 | Repo init | done | uv 0.5.9 worked; `uv self update` hit GitHub rate limit, not needed |
| 0.1 | Claude spike | done | init: tools/MCP empty; built-in skills/plugins still listed (no Skill tool, harmless) |
| 0.2 | TTS spike | done | VieNeu fp32 first chunk 84 ms, RTF 0.15; int8 not needed |
| 0.3 | STT spike | done | stock transcribe 1.4 s → wrote single-pass encoder path: 0.63–0.87 s |
| 0.5 | Echo/barge-in spike | **pending user** | needs a human at the speakers; defaults from research, headphones toggle shipped |
| 1.1–1.9 | Server, protocol, parser, chunker, STT, turn detector, Claude session, TTS, orchestrator, web | done | VieNeu (planned M2 Task 2.2) pulled into M1 |

## Validation Results

| Level | Status | Notes |
|---|---|---|
| Static analysis | pass | ruff, ruff format, mypy --strict (server); tsc, biome (web) |
| Unit + integration | pass | server 89 tests, 95% coverage; web 44 tests, 96% statements |
| Real models | pass | 6 tests: Kokoro timings, STT EN/VI, VieNeu, Smart Turn, Claude memory, stale-interrupt |
| Build | pass | `pnpm build` |
| E2E | pass | Chrome + fake mic: fake engines, and real engines + Claude (Team login) |

## Deviations from Plan

- **Model**: default `claude-sonnet-5` with thinking disabled (0.68 s TTFT with the real prompt) instead of `sonnet` 5.5 low effort (0.97 s). Same reply quality on 6 sample turns.
- **STT**: `whisper_single_pass.py` replaces `mlx_whisper.transcribe` (which re-runs the encoder for language ID and word alignment). Language label = Vietnamese diacritics in the text, Whisper LID only reported.
- **LLM interrupt API**: `interrupt(turn)` targets one turn; a session-wide flag let a late barge-in cancel the next turn (lesson goodbye was swallowed).
- **Speech queue**: a new teacher turn stops leftover audio of the old one; otherwise playback never reported idle and the lesson hung on "speaking".
- **First-segment early cut**: 20 chars instead of 40 (Kokoro time scales with length).
- **VieNeu short-text padding**: not implemented (would change the teacher's words).
- **Avatar slot**: an animated orb (as planned before M3).

## Issues Encountered

| Issue | Resolution |
|---|---|
| mlx-whisper 1.4 s per utterance | single encoder pass (0.63–0.87 s) |
| Late interrupt hit the next turn | per-turn interrupt + real-Claude regression test |
| Lesson stuck on "speaking" after ending mid-turn | queue resets on new turn + unit test |
| `e2e_ms` serialised as `e2EMs` | explicit alias |
| Echo-cancellation warning wiped by lesson start | dispatch order fixed + test |
| Kokoro slower live (0.83 s) than isolated (0.45 s) | open: likely CPU contention between torch and ONNX threads |

## Tests Written

| Test file | Area |
|---|---|
| `server/tests/unit/llm/test_tutor_script.py` | parser, every split point |
| `server/tests/unit/tts/test_sentence_chunker.py` | chunking, no words lost |
| `server/tests/unit/session/test_reducer.py` | 25 state-machine cases |
| `server/tests/unit/test_small_units.py` | protocol, pcm, STT filters, prompts, Claude options, thread bridge |
| `server/tests/integration/test_ws_lesson.py`, `test_barge_in.py` | WS auth/origin/busy, full lesson, barge-in, auth failure, metrics |
| `server/tests/models/test_real_engines.py` | real models + Claude |
| `web/tests/unit/*.test.ts` | protocol, store, speech queue, barge-in, socket, rendering, app wiring |
| `web/tests/e2e/lesson.spec.ts` | full lesson in Chrome |

## Next Steps

- [ ] User: try `make start` on laptop speakers (echo / barge-in check, Task 0.5)
- [ ] M2: learner profile + fluency progress (4.1–4.3), lesson summary, error UX polish (6.1)
- [ ] Investigate Kokoro CPU contention (torch thread count vs VieNeu ONNX threads)
- [ ] `/code-review` before the first commit
