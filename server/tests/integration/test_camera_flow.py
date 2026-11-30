"""Webcam frames and avatar controls through the orchestrator (fake engines)."""

import asyncio
import json

import pytest

from tutor.errors import ProtocolError
from tutor.fakes import FAKE_RATE, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.protocol import LessonStart, VisionObservation, decode_binary
from tutor.session.orchestrator import Engines, Orchestrator
from tutor.session.state import TurnRules
from tutor.tts.router import TtsRouter

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 100


def make(replies):
    llm = FakeLlm(replies=list(replies))
    tts = FakeTts()
    engines = Engines(FakeStt(), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    return Orchestrator(engines, TurnRules(silence_nudge_s=30)), llm


async def drain(orch, until, timeout=2.0):
    out = []
    async with asyncio.timeout(timeout):
        while True:
            kind, data = await orch.outbox.get()
            msg = data if kind == "json" else decode_binary(data)[0]
            out.append(msg)
            if until(msg):
                return out


async def test_greeting_gets_the_photo_and_avatar_controls_reach_client():
    orch, llm = make(['<mood name="happy"/>Hi! I can see you. <gesture name="handup"/>'])
    orch.on_binary({"type": "vision.frame", "width": 448, "height": 336}, JPEG)
    orch.on_json(
        VisionObservation(type="vision.observation", face_present=True, looking_at_screen=True)
    )
    orch.on_json(LessonStart(type="lesson.start"))
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    assert llm.received[0].jpeg == JPEG
    assert "image: attached" in llm.received[0].text
    assert "camera: face present, looking at screen" in llm.received[0].text
    # her mood goes with the words it was written before; a gesture after her last words is
    # sent on its own
    first = next(m for m in out if m.get("type") == "speech.segment")
    assert first["mood"] == "happy"
    assert not any(m.get("type") == "avatar.mood" for m in out)
    assert {"type": "avatar.gesture", "name": "handup"} in out
    audio = [m for m in out if m.get("type") == "speech.audio"]
    assert audio and all(m["lang"] == "en" for m in audio)
    await orch.close()


async def test_look_tag_requests_a_fresh_frame():
    orch, _ = make(["Show me! <look/>"])
    orch.on_json(LessonStart(type="lesson.start"))
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    assert {"type": "vision.request"} in out
    assert orch.state.look_requested
    await orch.close()


def test_non_jpeg_frames_rejected():
    orch, _ = make([])
    with pytest.raises(ProtocolError):
        orch.on_binary({"type": "vision.frame", "width": 10, "height": 10}, b"GIF89a")
    with pytest.raises(ProtocolError):
        orch.on_binary({"type": "vision.frame", "width": 0, "height": 10}, JPEG)


async def test_lesson_journal_records_what_was_heard_and_said(tmp_path):
    from tutor.session.journal import FileJournal

    journal = FileJournal(tmp_path)
    llm = FakeLlm(replies=['Hello! <mood name="happy"/>'])
    tts = FakeTts()
    engines = Engines(FakeStt(), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30), journal=journal)
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    await orch.close()
    events = [json.loads(x) for x in journal.path.read_text(encoding="utf-8").splitlines()]
    kinds = [e["event"] for e in events]
    assert kinds[0] == "lesson.start" and "teacher.request" in kinds
    reply = next(e for e in events if e["event"] == "teacher.reply")
    assert reply["said"] == "Hello!" and reply["controls"] == ["mood:happy"]


async def test_a_gesture_travels_with_the_words_it_goes_with():
    orch, _ = make(['Hi there! <gesture name="index"/>Here is a tip for you. Try it.'])
    orch.on_json(LessonStart(type="lesson.start"))
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    segments = [m for m in out if m.get("type") == "speech.segment"]
    tip = next(m for m in segments if "tip" in m["text"])
    assert tip["gesture"] == "index"
    assert all(m.get("gesture") is None for m in segments if m is not tip)
    assert not any(m.get("type") == "avatar.gesture" for m in out)  # not sent ahead of time
    await orch.close()


async def test_a_mood_waits_for_its_sentence_and_new_names_are_understood():
    orch, _ = make(
        [
            '<mood name="happy"/>Well done! <mood name="curious"/><gesture name="lean"/>'
            'And what did you do next? <mood name="love"/>'
        ]
    )
    orch.on_json(LessonStart(type="lesson.start"))
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    segments = [m for m in out if m.get("type") == "speech.segment"]
    assert [(m["mood"], m["gesture"]) for m in segments] == [("happy", None), ("curious", "lean")]
    # a mood after her last words has no sentence to wait for: shown after everything is said
    love = out.index({"type": "avatar.mood", "name": "love"})
    last_audio = max(i for i, m in enumerate(out) if m.get("type") == "speech.audio")
    assert love > last_audio
    await orch.close()


async def test_stt_hears_with_the_teachers_last_two_turns_as_context():
    orch, _ = make(['Say it like this: "I build systems."', "Great job! One more time."])
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_binary(
        {"type": "utterance.audio", "utteranceId": "u1", "sampleRate": 16000},
        (0.05 * __import__("numpy").ones(16000, dtype="<f4")).tobytes(),
    )
    await drain(orch, lambda m: m.get("type") == "turn.end")  # her second turn
    orch.on_binary(
        {"type": "utterance.audio", "utteranceId": "u2", "sampleRate": 16000},
        (0.05 * __import__("numpy").ones(16000, dtype="<f4")).tobytes(),
    )
    await asyncio.sleep(0.05)
    context = orch._engines.stt.contexts[-1]
    assert "I build systems" in context and "One more time" in context
    await orch.close()


async def test_camera_off_means_no_stale_photo():
    from tutor.protocol import VisionOff

    orch, llm = make(["Hi! I can see you.", "Okay.", "Sure."])
    orch.on_binary({"type": "vision.frame", "width": 448, "height": 336}, JPEG)
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    assert llm.received[0].jpeg == JPEG
    orch.on_json(VisionOff(type="vision.off"))
    assert not orch.state.has_frame and orch.state.face_present is None
    orch.on_json(LessonStart(type="lesson.start"))  # ignored mid-lesson; just keep the loop busy
    orch.state = __import__("dataclasses").replace(orch.state, look_requested=True)
    orch.on_binary(
        {"type": "utterance.audio", "utteranceId": "u1", "sampleRate": 16000},
        (0.05 * __import__("numpy").ones(16000, dtype="<f4")).tobytes(),
    )
    await drain(orch, lambda m: m.get("type") == "turn.end")
    assert llm.received[-1].jpeg is None  # asked to look, but the camera is off
    await orch.close()
