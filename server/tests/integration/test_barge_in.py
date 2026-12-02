"""Barge-in and failure paths through the real orchestrator with slow fake engines."""

import asyncio

import numpy as np

from tutor.errors import LlmAuthError
from tutor.fakes import FAKE_RATE, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.protocol import (
    BargeIn,
    LessonStart,
    PlaybackIdle,
    PlaybackSegmentEnd,
    decode_binary,
    encode_binary,
)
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


def _utterance(orch, uid):
    audio = np.zeros(16000, dtype="<f4").tobytes()
    orch.on_binary({"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000}, audio)


async def test_her_reply_is_held_while_the_learner_speaks_and_dropped_when_they_go_on():
    from tutor.protocol import SpeechStarted

    orch, llm = make(tts_delay=0.0)
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, until=lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    _utterance(orch, "u1")
    await drain(orch, until=lambda m: m.get("type") == "state" and m["state"] == "thinking")
    orch.on_json(SpeechStarted(type="speech.started"))  # they carry on while she prepares
    out = await drain(orch, timeout=0.5)
    # her reply is ready, but nothing of it is sent while they speak
    assert not [m for m in out if m.get("type") in ("speech.audio", "speech.segment")]
    assert orch.state.phase == "thinking"
    _utterance(orch, "u2")  # real words: that reply is dropped, both parts answered together
    out = await drain(orch, until=lambda m: m.get("type") == "turn.end" and not m["interrupted"])
    spoken = {m["turnId"] for m in out if m.get("type") == "speech.audio"}
    assert spoken == {3}  # turn 2 was never heard
    assert "resumed:" in llm.received[-1].text
    assert 'interrupted_after: "' not in llm.received[-1].text  # nothing of it was heard
    await orch.close()


async def test_her_held_reply_goes_out_when_the_sound_was_only_noise():
    from tutor.protocol import SpeechStarted

    orch, llm = make(tts_delay=0.0)
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, until=lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    _utterance(orch, "u1")
    await drain(orch, until=lambda m: m.get("type") == "state" and m["state"] == "thinking")
    orch.on_json(SpeechStarted(type="speech.started"))
    assert not [m for m in await drain(orch, timeout=0.5) if m.get("type") == "speech.audio"]
    orch._engines.stt.text = ""  # the sound had no words in it
    _utterance(orch, "n1")
    out = await drain(orch, until=lambda m: m.get("type") == "turn.end")
    assert {m["turnId"] for m in out if m.get("type") == "speech.audio"} == {2}
    assert out[-1] == {"type": "turn.end", "turnId": 2, "interrupted": False}
    assert len(llm.received) == 2  # the same reply, not a new one
    await orch.close()


async def test_idle_between_two_sentences_does_not_end_her_turn():
    # journal 2026-12-02: the phone's queue ran empty before a long sentence arrived; its "idle"
    # was believed, and she was nudged for silence 10 s into a 20 s greeting
    orch, _ = make(tts_delay=0.0)
    orch.on_json(LessonStart(type="lesson.start"))
    out = await drain(orch, until=lambda m: m.get("type") == "turn.end")
    last = max(m["segmentId"] for m in out if m.get("_audio"))
    assert last > 0
    orch.on_json(PlaybackSegmentEnd(type="playback.segment_end", turn_id=1, segment_id=0))
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))  # sent before the rest arrived
    assert orch.state.phase == "speaking"
    assert "silence" not in orch._timers
    orch.on_json(PlaybackSegmentEnd(type="playback.segment_end", turn_id=1, segment_id=last))
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    assert orch.state.phase == "listening"
    await orch.close()


async def test_a_device_that_never_says_it_finished_is_not_waited_for_for_ever(monkeypatch):
    # journal 2026-12-02 21:20: the goodbye had played, its "idle" was taken as early, and the
    # lesson stayed open until "stop" was pressed again
    import tutor.session.orchestrator as module

    monkeypatch.setattr(module, "HEARD_GRACE_S", 0.05)
    orch, _ = make(tts_delay=0.0)
    orch.on_json(LessonStart(type="lesson.start"))
    out = await drain(orch, until=lambda m: m.get("type") == "turn.end")
    assert max(m["segmentId"] for m in out if m.get("_audio")) > 0
    orch.on_json(PlaybackSegmentEnd(type="playback.segment_end", turn_id=1, segment_id=0))
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))  # the last report it ever sends
    assert orch.state.phase == "speaking"
    # the fake voice's audio is short: once it has had time to play, the turn counts as heard
    async with asyncio.timeout(5):
        while orch.state.phase != "listening":
            await asyncio.sleep(0.05)
    assert "silence" in orch._timers  # and the lesson goes on from there
    await orch.close()


async def test_her_own_goodbye_closes_the_lesson_without_stop_being_pressed():
    llm = FakeLlm(replies=["Hi! How are you?", "Okay, bye bye! See you next time! <end/>"])
    orch, _ = make(llm=llm, tts_delay=0.0)
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, until=lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    audio = (0.05 * np.ones(16000, dtype="<f4")).tobytes()
    orch.on_binary({"type": "utterance.audio", "utteranceId": "u1", "sampleRate": 16000}, audio)
    out = await drain(orch, until=lambda m: m.get("type") == "turn.end")
    said = " ".join(m.get("text", "") for m in out if m.get("type") == "speech.segment")
    assert "bye bye" in said and "<end" not in said  # the tag is never spoken or shown
    assert orch.state.ending and orch.state.lesson_active  # her words are still playing
    orch.on_binary({"type": "utterance.audio", "utteranceId": "u2", "sampleRate": 16000}, audio)
    await asyncio.sleep(0.05)
    assert len(llm.received) == 2  # what is said over the goodbye is not answered
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=2))
    out = await drain(orch, until=lambda m: m.get("type") == "state" and m.get("state") == "idle")
    assert not orch.state.lesson_active
    assert not any(m.get("type") == "speech.segment" for m in out)  # no second goodbye
    await orch.close()


async def test_a_goodbye_the_learner_talks_over_does_not_close_the_lesson():
    llm = FakeLlm(
        replies=["Hi! How are you?", "Okay, bye bye! See you next time! " * 6 + "<end/>"],
        delta_delay_s=0.01,
    )
    orch, _ = make(llm=llm, tts_delay=0.05)
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, until=lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    audio = (0.05 * np.ones(16000, dtype="<f4")).tobytes()
    orch.on_binary({"type": "utterance.audio", "utteranceId": "u1", "sampleRate": 16000}, audio)
    await drain(orch, until=lambda m: m.get("_audio"))
    orch.on_json(BargeIn(type="barge_in", turn_id=2, segment_id=0, played_ms=200))
    await drain(orch, until=lambda m: m.get("type") == "turn.end")
    assert not orch.state.ending and orch.state.lesson_active
    await orch.close()


async def _say(orch, uid):
    audio = (0.05 * np.ones(16000, dtype="<f4")).tobytes()
    orch.on_binary({"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000}, audio)
    await drain(orch, until=lambda m: m.get("type") == "turn.end")


async def test_her_pace_follows_the_level_she_finds_and_slows_when_asked():
    llm = FakeLlm(
        replies=[
            "Hi there! How are you today?",
            'Nice to meet you. <level cefr="A1" confidence="0.8"/>',
            'Sure, I will go slowly. <pace value="slow"/>',
            'You are doing well. <pace value="normal"/><level cefr="B2" confidence="0.9"/>',
            "Let us go on then.",
        ]
    )
    tts = FakeTts()
    engines = Engines(FakeStt(), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30))
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, until=lambda m: m.get("type") == "turn.end")
    assert set(tts.paces) == {"A2"}  # not placed yet: like an A2 learner
    paces = []
    for turn in range(2, 6):
        orch.on_json(PlaybackIdle(type="playback.idle", turn_id=turn - 1))
        before = len(tts.paces)
        await _say(orch, f"u{turn}")
        paces.append(tts.paces[before:])
    # a tag takes effect from the next sentence on (it comes at the end of these replies)
    assert set(paces[0]) == {"A2"}
    assert set(paces[1]) == {"A1"}
    assert set(paces[2]) == {"A1-slow"}
    assert set(paces[3]) == {"normal"}
    await orch.close()


async def test_a_lesson_starts_at_the_pace_of_the_learners_level():
    from tutor.learner.recorder import LessonStartInfo, NullRecorder

    class Placed(NullRecorder):
        async def begin(self, profile_id, mission_id):
            return LessonStartInfo(cefr="B1")

    tts = FakeTts()
    llm = FakeLlm(replies=["Hi! Good to see you again."])
    engines = Engines(FakeStt(), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30), recorder=Placed())
    orch.on_json(LessonStart(type="lesson.start", profile_id="p1"))
    await drain(orch, until=lambda m: m.get("type") == "turn.end")
    assert set(tts.paces) == {"B1"}
    await orch.close()


class UnsureStt(FakeStt):
    """Hears words, but is not sure of any of them (a noise, a voice across the room)."""

    async def transcribe(self, audio, context="", expected=(), short_answers=False):
        heard = await super().transcribe(audio, context, expected, short_answers)
        from dataclasses import replace

        return replace(heard, words=tuple(replace(w, p=0.2) for w in heard.words))


async def test_a_noise_while_the_lesson_opens_does_not_cost_her_greeting():
    llm = FakeLlm(replies=["Hi Keith! Good to see you. How was your day?"], delta_delay_s=0.02)
    tts = FakeTts()
    engines = Engines(
        UnsureStt(text="I have to go."),
        FakeTurnDetector(),
        TtsRouter(tts, tts, FAKE_RATE),
        lambda: llm,
    )
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30))
    orch.on_json(LessonStart(type="lesson.start"))
    await asyncio.sleep(0.03)  # her greeting is being prepared, nothing heard yet
    assert orch.state.phase == "thinking"
    audio = (0.05 * np.ones(16000, dtype="<f4")).tobytes()
    orch.on_binary({"type": "utterance.audio", "utteranceId": "n1", "sampleRate": 16000}, audio)
    out = await drain(orch, until=lambda m: m.get("type") == "turn.end")
    assert out[-1] == {"type": "turn.end", "turnId": 1, "interrupted": False}
    assert any(m.get("_audio") for m in out)  # she greeted them
    assert len(llm.received) == 1  # and the noise was not answered
    await orch.close()


async def test_clear_words_while_the_lesson_opens_are_still_answered():
    llm = FakeLlm(replies=["Hi Keith! Good to see you.", "My name is Emma!"], delta_delay_s=0.02)
    tts = FakeTts()
    stt = FakeStt(text="What's your name?")
    engines = Engines(stt, FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30))
    orch.on_json(LessonStart(type="lesson.start"))
    await asyncio.sleep(0.03)
    audio = (0.05 * np.ones(16000, dtype="<f4")).tobytes()
    orch.on_binary({"type": "utterance.audio", "utteranceId": "q1", "sampleRate": 16000}, audio)
    async with asyncio.timeout(5):
        while len(llm.received) < 2:
            await asyncio.sleep(0.02)
    assert "What's your name?" in llm.received[-1].text
    await orch.close()
