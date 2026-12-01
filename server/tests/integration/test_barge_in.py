"""Barge-in and failure paths through the real orchestrator with slow fake engines."""

import asyncio

import numpy as np

from tutor.errors import LlmAuthError
from tutor.fakes import FAKE_RATE, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.protocol import BargeIn, LessonStart, PlaybackIdle, decode_binary, encode_binary
from tutor.session.orchestrator import Engines, Orchestrator
from tutor.session.state import TurnRules
from tutor.tts.router import TtsRouter


def make(llm=None, tts_delay=0.05, llm_delay=0.0):
    llm = llm or FakeLlm(replies=["One. " * 40], delta_delay_s=llm_delay)
    tts = FakeTts(delay_s=tts_delay)
    engines = Engines(FakeStt(), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    return Orchestrator(engines, TurnRules(silence_nudge_s=30)), llm


async def drain(orch, until=None, timeout=2.0):
    out = []
    try:
        async with asyncio.timeout(timeout):
            while True:
                kind, data = await orch.outbox.get()
                msg = data if kind == "json" else {**decode_binary(data)[0], "_audio": True}
                out.append(msg)
                if until and until(msg):
                    return out
    except TimeoutError:
        return out


async def test_barge_in_stops_audio_and_reports_interrupted_text():
    orch, llm = make()
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, until=lambda m: m.get("type") == "speech.audio" and m.get("last"))
    orch.on_json(BargeIn(type="barge_in", turn_id=1, segment_id=0, played_ms=300))
    after = await drain(orch, until=lambda m: m.get("type") == "turn.end")
    assert after[-1] == {"type": "turn.end", "turnId": 1, "interrupted": True}
    assert llm.interrupts == 1
    assert orch.state.interrupted_after and "One." in orch.state.interrupted_after
    assert orch.state.phase == "listening"
    # nothing more from the cancelled turn
    leftovers = await drain(orch, timeout=0.3)
    assert not [m for m in leftovers if m.get("turnId") == 1 and m.get("type") == "speech.audio"]

    audio = np.zeros(16000, dtype="<f4").tobytes()
    orch.on_binary(
        *decode_binary(
            encode_binary(
                {"type": "utterance.audio", "utteranceId": "u1", "sampleRate": 16000}, audio
            )
        )
    )
    await drain(orch, until=lambda m: m.get("type") == "turn.end")
    assert 'interrupted_after: "' in llm.received[1].text
    await orch.close()


async def test_llm_auth_failure_reported_and_turn_released():
    class BrokenLlm(FakeLlm):
        async def start(self):
            raise LlmAuthError("401")

    orch, _ = make(llm=BrokenLlm())
    orch.on_json(LessonStart(type="lesson.start"))
    out = await drain(orch, until=lambda m: m.get("type") == "turn.end")
    errors = [m for m in out if m.get("type") == "error"]
    assert errors and errors[0]["code"] == "llm_auth" and errors[0]["recoverable"] is False
    assert orch.state.phase == "listening" and not orch.state.teacher_busy
    await orch.close()


async def test_metrics_reported_for_learner_turn():
    orch, _ = make(tts_delay=0.0)
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, until=lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    audio = np.zeros(16000, dtype="<f4").tobytes()
    orch.on_binary(
        *decode_binary(
            encode_binary(
                {"type": "utterance.audio", "utteranceId": "u1", "sampleRate": 16000}, audio
            )
        )
    )
    out = await drain(orch, until=lambda m: m.get("type") == "metrics" and m.get("turnId") == 2)
    metrics = out[-1]
    assert metrics["e2eMs"] is not None and metrics["e2eMs"] >= 0
    await orch.close()


async def test_a_listening_cue_plays_aside_and_its_echo_is_not_the_learner():
    import time
    from dataclasses import replace

    from tutor.session import effects as fx
    from tutor.session.state import Utterance

    orch, llm = make(tts_delay=0.0)
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, until=lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.state = replace(orch.state, utterances=(Utterance("u1", 1.0, time.monotonic()),))
    orch._apply(fx.SpeakCue("Go on."))
    out = await drain(orch, until=lambda m: m.get("type") == "speech.audio" and m.get("last"))
    cue = [m for m in out if m.get("type") == "speech.audio"]
    assert cue and all(m["cue"] and m["turnId"] == 1 for m in cue)
    assert not [m for m in out if m.get("type") == "speech.segment"]  # no caption, no turn
    assert orch._cue_echo("go on", time.monotonic())
    assert not orch._cue_echo("I go to school", time.monotonic())
    assert len(llm.received) == 1  # Claude was not asked
    await orch.close()
