"""A lesson from "Are you ready?" on: Claude is asked nothing until somebody answers, and a
lesson nobody answers in says goodbye and closes by itself."""

import asyncio
import json

import numpy as np

from tutor.fakes import FAKE_RATE, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.learner.recorder import LessonStartInfo
from tutor.llm.message_builder import TurnContext, render_ctx
from tutor.protocol import LessonStart, PlaybackIdle, decode_binary
from tutor.session.journal import FileJournal
from tutor.session.orchestrator import Engines, Orchestrator
from tutor.session.state import TurnRules
from tutor.tts.router import TtsRouter

QUICK = TurnRules(ready_check=True, ready_wait_s=0.05, silence_nudge_s=0.05, leave_after_s=0.05)
PATIENT = TurnRules(ready_check=True, ready_wait_s=30, silence_nudge_s=30, leave_after_s=30)


class NamedRecorder:
    """A recorder that only knows the learner's name and keeps what it is told to record."""

    def __init__(self) -> None:
        self.teacher: list[tuple[str, bool]] = []
        self.parts: list[tuple[str, str, bool]] = []  # her English, her Vietnamese, which first

    async def begin(self, profile_id, mission_id):
        return LessonStartInfo(profile_text="name: Kiet | adult", name="Kiet")

    def teacher_turn(self, text, interrupted, closing=False, text_vi="", vi_first=False):
        self.teacher.append((text, closing))
        self.parts.append((text, text_vi, vi_first))

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        async def quiet_async(*args, **kwargs):
            return None

        def quiet(*args, **kwargs):
            return None

        return quiet_async if name in ("finish", "aclose") else quiet


def make(tmp_path, rules, llm):
    tts = FakeTts()
    engines = Engines(FakeStt(), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    journal = FileJournal(tmp_path)
    recorder = NamedRecorder()
    return Orchestrator(engines, rules, recorder=recorder, journal=journal), journal, recorder


async def drain(orch, until, timeout=3.0):
    out = []
    async with asyncio.timeout(timeout):
        while True:
            kind, data = await orch.outbox.get()
            msg = data if kind == "json" else decode_binary(data)[0]
            out.append(msg)
            if until(msg):
                return out


def said(messages):
    return " ".join(m.get("text", "") for m in messages if m.get("type") == "speech.segment")


def waits(messages):
    return [m.get("what") for m in messages if m.get("type") == "lesson.wait"]


def written(journal):
    return [json.loads(x) for x in journal.path.read_text(encoding="utf-8").splitlines()]


def speech(uid):
    audio = (0.05 * np.ones(16000, dtype="<f4")).tobytes()
    return {"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000}, audio


async def test_she_asks_if_they_are_ready_and_claude_hears_of_it_with_their_answer(tmp_path):
    llm = FakeLlm(replies=["Great, let's begin! What did you do today?"])
    orch, journal, recorder = make(tmp_path, PATIENT, llm)
    orch.on_json(LessonStart(type="lesson.start", profile_id="p1"))
    opening = await drain(orch, lambda m: m.get("type") == "turn.end")

    assert said(opening) == "Hi Kiet! Are you ready to start?" and waits(opening) == ["ready"]
    assert llm.received == []  # nothing has been asked of Claude yet

    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.on_binary(*speech("u1"))
    reply = await drain(orch, lambda m: m.get("type") == "turn.end")

    assert len(llm.received) == 1
    first = llm.received[0].text
    assert 'opened: you have already said "Hi Kiet! Are you ready to start?"' in first
    assert "learner_profile: name: Kiet | adult" in first and "<learner>" in first
    assert waits(reply) == [None] and "let's begin" in said(reply)
    assert [e["why"] for e in written(journal) if e["event"] == "teacher.fixed"] == ["ready"]
    assert recorder.teacher[0] == ("Hi Kiet! Are you ready to start?", False)
    await orch.close()


async def test_a_timed_lesson_tells_her_each_turn_how_long_is_left(tmp_path):
    """2026-12-05: a mission done, she said "there's no limit" 20 s before its 10 minutes
    were up. She is told the time left; a lesson without a limit says nothing of time."""
    for limit, expected in ((600.0, "| time_left: 09:5"), (None, None)):
        llm = FakeLlm(replies=["Great, let's begin!"])
        orch, _journal, _recorder = make(tmp_path / str(limit), PATIENT, llm)
        orch.limit_next_lesson(limit)
        orch.on_json(LessonStart(type="lesson.start", profile_id="p1"))
        await drain(orch, lambda m: m.get("type") == "turn.end")
        orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
        orch.on_binary(*speech("u1"))
        await drain(orch, lambda m: m.get("type") == "turn.end")
        first = llm.received[0].text
        if expected is None:
            assert "time_left" not in first
        else:
            assert expected in first.splitlines()[1]  # on the turn line, after elapsed
        await orch.close()


async def test_help_in_vietnamese_is_said_and_recorded_before_the_english_line(tmp_path):
    reply = '<vi>"Cổ" tiếng Anh là "neck".</vi> <ask>Say: It has a long neck.</ask>'
    llm = FakeLlm(replies=[reply, "Good! What else is big?"])
    orch, _, recorder = make(tmp_path, PATIENT, llm)
    orch.on_json(LessonStart(type="lesson.start", profile_id="p1"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.on_binary(*speech("u1"))
    heard = await drain(orch, lambda m: m.get("type") == "turn.end")

    segments = [(m["lang"], m["text"]) for m in heard if m.get("type") == "speech.segment"]
    assert segments == [("vi", '"Cổ" tiếng Anh là "neck".'), ("en", "Say: It has a long neck.")]
    assert recorder.parts[-1] == ("Say: It has a long neck.", '"Cổ" tiếng Anh là "neck".', True)
    # an all-English turn after it is recorded as before
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=2))
    orch.on_binary(*speech("u2"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    assert recorder.parts[-1] == ("Good! What else is big?", "", False)
    await orch.close()


async def test_nobody_answers_and_the_lesson_closes_without_claude(tmp_path):
    llm = FakeLlm()
    orch, journal, recorder = make(tmp_path, QUICK, llm)
    assert orch.live_profile is None
    orch.on_json(LessonStart(type="lesson.start", profile_id="p1"))
    assert orch.live_profile is not None and orch.live_profile[0] == "p1"  # the admin's "live"
    heard = []
    for turn_id in (1, 2, 3):  # the question, "are you there?", the goodbye
        heard += await drain(orch, lambda m: m.get("type") == "turn.end")
        orch.on_json(PlaybackIdle(type="playback.idle", turn_id=turn_id))
    heard += await drain(orch, lambda m: m.get("type") == "state" and m.get("state") == "idle")

    await asyncio.sleep(0.05)  # the session is closed right after the screen is told
    assert llm.received == [] and llm.closed == 1
    assert orch.live_profile is None  # the lesson is over: no longer live
    assert "Are you there?" in said(heard) and "we will meet again later" in said(heard)
    assert waits(heard) == ["ready", "bye"]
    events = written(journal)
    assert [e["why"] for e in events if e["event"] == "teacher.fixed"] == [
        "ready",
        "ready",
        "not ready",
    ]
    ended = [e for e in events if e["event"] == "lesson.end"]
    assert ended == [{**ended[0], "by": "teacher", "why": "not ready"}]
    assert any(e["event"] == "lesson.closed" for e in events)
    assert all(not closing for _, closing in recorder.teacher)  # no goodbye kept as a recap
    await orch.close()


async def test_a_learner_who_goes_quiet_mid_lesson_is_asked_then_left(tmp_path):
    llm = FakeLlm(replies=["Let's begin! How are you?", "Take your time. Are you okay?"])
    orch, journal, _ = make(tmp_path, QUICK, llm)
    orch.on_json(LessonStart(type="lesson.start", profile_id="p1"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_binary(*speech("u1"))  # "ready": before the first silence runs out
    heard = await drain(orch, lambda m: m.get("type") == "turn.end" and m.get("turnId") == 2)
    for turn_id in (2, 3, 4, 5):  # her reply, Claude's nudge, "still there?", the goodbye
        orch.on_json(PlaybackIdle(type="playback.idle", turn_id=turn_id))
        if turn_id < 5:
            heard += await drain(orch, lambda m: m.get("type") == "turn.end")
    heard += await drain(orch, lambda m: m.get("type") == "state" and m.get("state") == "idle")

    assert len(llm.received) == 2 and 'type="silence"' in llm.received[1].text
    assert "Are you still there?" in said(heard) and "See you next time!" in said(heard)
    assert waits(heard)[-2:] == ["answer", "bye"]
    events = written(journal)
    assert [e["why"] for e in events if e["event"] == "teacher.fixed"][-2:] == ["silent", "away"]
    await orch.close()


def test_her_opening_words_reach_claude_as_a_line_of_the_first_context():
    text = render_ctx(TurnContext(turn=2, elapsed_s=8, opened="Hi Kiet! Are you ready to start?"))
    assert 'opened: you have already said "Hi Kiet! Are you ready to start?"' in text
    assert "do not ask again whether they are ready" in text
    assert "opened:" not in render_ctx(TurnContext(turn=3, elapsed_s=20))
