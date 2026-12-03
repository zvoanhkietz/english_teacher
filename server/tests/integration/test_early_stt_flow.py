"""A recording transcribed ahead while the learner's device waits to be sure they finished:
Emma's answer is the same, only sooner; anything uncertain is transcribed as before."""

import asyncio
import json

import numpy as np

from tutor.fakes import FAKE_RATE, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.protocol import LessonStart, PlaybackIdle, decode_binary
from tutor.session.early_stt import SLOTS
from tutor.session.journal import FileJournal
from tutor.session.orchestrator import Engines, Orchestrator
from tutor.session.state import TurnRules
from tutor.tts.router import TtsRouter

RULES = TurnRules(ready_check=False)


def make(tmp_path, stt):
    tts = FakeTts()
    llm = FakeLlm(replies=["Hello! What did you do today?", "Nice! Tell me more."])
    engines = Engines(stt, FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    journal = FileJournal(tmp_path)
    return Orchestrator(engines, RULES, journal=journal), journal


async def drain(orch, until, timeout=3.0):
    out = []
    async with asyncio.timeout(timeout):
        while True:
            kind, data = await orch.outbox.get()
            msg = data if kind == "json" else decode_binary(data)[0]
            out.append(msg)
            if until(msg):
                return out


def frame(uid, seconds=1.0, **extra):
    audio = (0.05 * np.ones(int(16000 * seconds), dtype="<f4")).tobytes()
    return {"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000, **extra}, audio


def written(journal):
    return [json.loads(x) for x in journal.path.read_text(encoding="utf-8").splitlines()]


async def opened(orch):
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))


async def test_a_recording_that_only_added_silence_uses_the_preview_transcript(tmp_path):
    stt = FakeStt(text="I went to the market")
    orch, journal = make(tmp_path, stt)
    await opened(orch)
    orch.on_binary(*frame("p1", 1.0, preview=True))  # the learner paused: sent ahead
    await asyncio.sleep(0.01)
    orch.on_binary(*frame("u1", 1.6, earlyId="p1"))  # the recording ended: silence was added
    heard = await drain(orch, lambda m: m.get("type") == "stt.result")
    assert heard[-1]["text"] == "I went to the market"
    assert stt.calls == 1  # transcribed once, ahead
    events = written(journal)
    stt_lines = [e for e in events if e["event"] == "stt"]
    assert stt_lines[-1]["early"] is True
    assert [e["started"] for e in events if e["event"] == "stt.ahead"] == ["started"]
    assert not any(e["event"] == "utterance" and e["id"] == "p1" for e in events)  # no turn
    await orch.close()


async def test_a_learner_who_went_on_is_transcribed_as_before(tmp_path):
    stt = FakeStt()
    orch, journal = make(tmp_path, stt)
    await opened(orch)
    orch.on_binary(*frame("p1", 1.0, preview=True))
    await asyncio.sleep(0.01)
    orch.on_binary(*frame("u1", 2.5))  # they spoke again after the pause: no early id
    await drain(orch, lambda m: m.get("type") == "stt.result")
    assert stt.calls == 2
    assert all(e.get("early") is None for e in written(journal) if e["event"] == "stt")
    await orch.close()


async def test_previews_are_ignored_outside_a_lesson_and_never_hold_a_place(tmp_path):
    stt = FakeStt()
    orch, journal = make(tmp_path, stt)
    orch.on_binary(*frame("p0", 1.0, preview=True))  # before the lesson: nothing
    await asyncio.sleep(0.01)
    assert stt.calls == 0
    await opened(orch)
    orch.on_binary(*frame("p1", 1.0, preview=True))
    await orch.close()  # the connection drops with a preview pending
    await asyncio.sleep(0.01)
    assert SLOTS.running == 0
