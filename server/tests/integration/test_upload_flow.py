"""Recordings reach the server compressed or raw, and the app is told when each one arrived."""

import asyncio
import io
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

from tutor.fakes import FAKE_RATE, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.protocol import LessonStart, PlaybackIdle, decode_binary
from tutor.session.orchestrator import Engines, Orchestrator
from tutor.session.state import TurnRules
from tutor.tts.router import TtsRouter

CHROME = Path(__file__).parents[1] / "fixtures" / "chrome-opus-16k.ogg"


class Lines:
    """A journal kept in memory."""

    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def start_lesson(self) -> None:
        return None

    def write(self, event: str, **fields: Any) -> None:
        self.events.append((event, fields))

    def close(self) -> None:
        return None

    def named(self, event: str) -> list[dict[str, Any]]:
        return [fields for name, fields in self.events if name == event]


def make():
    llm = FakeLlm(replies=["Hello there! How are you?", "That sounds fun. Tell me more."])
    tts = FakeTts()
    stt = FakeStt()
    engines = Engines(stt, FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    journal = Lines()
    return Orchestrator(engines, TurnRules(silence_nudge_s=30), journal=journal), journal, stt, llm


async def drain(orch, until, timeout=2.0):
    out = []
    async with asyncio.timeout(timeout):
        while True:
            kind, data = await orch.outbox.get()
            msg = data if kind == "json" else decode_binary(data)[0]
            out.append(msg)
            if until(msg):
                return out


async def greeted(orch):
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))


def header(uid, codec=None):
    head = {"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000}
    return head if codec is None else {**head, "codec": codec}


def raw():
    return (0.05 * np.ones(16000, dtype="<f4")).tobytes()


def arrived(messages):
    return [m for m in messages if m.get("type") == "utterance.received"]


async def test_a_compressed_recording_is_heard_and_its_arrival_is_told():
    orch, journal, stt, llm = make()
    await greeted(orch)
    orch.on_binary(header("u1", "opus"), CHROME.read_bytes())
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    assert arrived(out) == [{"type": "utterance.received", "utteranceId": "u1", "ok": True}]
    assert stt.calls == 1
    assert "I go to the market yesterday." in llm.received[-1].text
    (line,) = journal.named("utterance")
    assert line["codec"] == "opus"
    assert line["seconds"] == 1.0
    assert line["kb"] < 6  # the same second as raw samples is 62.5 kB
    await orch.close()


async def test_a_raw_recording_from_an_app_that_does_not_compress_still_works():
    orch, journal, stt, _ = make()
    await greeted(orch)
    orch.on_binary(header("u1"), raw())
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    assert arrived(out) == [{"type": "utterance.received", "utteranceId": "u1", "ok": True}]
    assert journal.named("utterance")[0]["codec"] == "f32"
    assert stt.calls == 1
    await orch.close()


async def test_an_unreadable_compressed_recording_is_asked_for_again_as_raw_samples():
    orch, journal, stt, llm = make()
    await greeted(orch)
    orch.on_binary(header("u1", "opus"), b"OggS this is not a recording")
    out = await drain(orch, lambda m: m.get("type") == "utterance.received")
    assert out[-1] == {"type": "utterance.received", "utteranceId": "u1", "ok": False}
    assert stt.calls == 0
    assert journal.named("utterance.unreadable")[0]["id"] == "u1"
    # the app sends the same recording again, uncompressed: the lesson goes on
    orch.on_binary(header("u1", "f32"), raw())
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    assert arrived(out)[0]["ok"] is True
    assert "I go to the market yesterday." in llm.received[-1].text
    await orch.close()


async def test_a_compressed_recording_that_is_too_long_is_not_kept():
    orch, _, stt, _ = make()
    await greeted(orch)
    long = io.BytesIO()
    sf.write(long, np.zeros(16000 * 61, dtype="float32"), 16000, format="OGG", subtype="OPUS")
    orch.on_binary(header("u1", "opus"), long.getvalue())
    out = await drain(orch, lambda m: m.get("type") == "utterance.received")
    assert out[-1]["ok"] is False
    assert stt.calls == 0
    await orch.close()


async def test_a_connection_lost_in_mid_lesson_is_written_down():
    orch, journal, _, _ = make()
    await greeted(orch)
    await orch.close()
    assert journal.named("socket.closed") == [{}]


async def test_closing_outside_a_lesson_writes_nothing():
    orch, journal, _, _ = make()
    await orch.close()
    assert journal.named("socket.closed") == []


async def test_the_models_are_woken_when_a_lesson_starts_not_by_the_first_words():
    orch, journal, stt, _ = make()
    await greeted(orch)
    await asyncio.sleep(0)
    assert stt.warmed == 1
    assert stt.calls == 0  # nothing of the learner's was transcribed for it
    assert len(journal.named("models.warm")) == 1
    await orch.close()
