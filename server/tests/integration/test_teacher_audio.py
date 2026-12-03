"""Her audio: each piece numbered in its turn (it may come by two roads), the journal says how
much went down, and her fixed words are read once."""

import asyncio
import json

from tutor.fakes import FAKE_RATE, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.protocol import LessonStart, PlaybackIdle, decode_binary
from tutor.session.journal import FileJournal
from tutor.session.orchestrator import Engines, Orchestrator
from tutor.session.state import TurnRules
from tutor.tts.phrase_cache import PHRASES
from tutor.tts.router import TtsRouter


def make(tmp_path, tts, rules):
    llm = FakeLlm(replies=["Hello there! What did you do today? Tell me everything, please."])
    engines = Engines(FakeStt(), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    journal = FileJournal(tmp_path)
    return Orchestrator(engines, rules, journal=journal), journal


async def until(orch, done, timeout=3.0):
    out = []
    async with asyncio.timeout(timeout):
        while True:
            kind, data = await orch.outbox.get()
            msg = data if kind == "json" else decode_binary(data)[0]
            out.append(msg)
            if done(msg):
                return out


def written(journal):
    return [json.loads(x) for x in journal.path.read_text(encoding="utf-8").splitlines()]


async def test_every_piece_of_her_turn_is_numbered_and_the_journal_counts_them(tmp_path):
    orch, journal = make(tmp_path, FakeTts(), TurnRules(ready_check=False))
    orch.on_json(LessonStart(type="lesson.start"))
    heard = await until(orch, lambda m: m.get("type") == "turn.end")
    audio = [m for m in heard if m.get("type") == "speech.audio"]
    assert len(audio) > 2
    assert [m["order"] for m in audio] == list(range(len(audio)))  # across her segments
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    await asyncio.sleep(0.05)
    reply = next(e for e in written(journal) if e["event"] == "teacher.reply")
    assert reply["audio_kb"] > 0 and 0 < reply["first_kb"] <= reply["audio_kb"]
    await orch.close()


async def test_her_fixed_hello_is_read_once_and_kept(tmp_path):
    PHRASES._lines.clear()
    tts = FakeTts()
    rules = TurnRules(ready_check=True, ready_wait_s=30, silence_nudge_s=30, leave_after_s=30)
    for lesson in range(2):  # two lessons in a row (same learner, same pace)
        orch, _ = make(tmp_path / str(lesson), tts, rules)
        orch.on_json(LessonStart(type="lesson.start"))
        heard = await until(orch, lambda m: m.get("type") == "turn.end")
        assert any(m.get("type") == "speech.audio" for m in heard)
        assert all(m.get("order") is not None for m in heard if m.get("type") == "speech.audio")
        await orch.close()
    hello = [c for c in tts.calls if "ready" in c.lower()]
    assert len(hello) == 1  # read for the first lesson, kept for the second
