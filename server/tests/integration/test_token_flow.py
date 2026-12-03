"""A lesson asks Claude only for what needs her: a fitted prompt, no call when nobody spoke,
and every reply's tokens in the journal."""

import asyncio
import json

import numpy as np

from tutor.fakes import FAKE_RATE, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.learner.recorder import LessonStartInfo
from tutor.llm.fixed_reply import EMPTY_LESSON_GOODBYE
from tutor.llm.prompts import LessonKind
from tutor.protocol import LessonEnd, LessonStart, PlaybackIdle, decode_binary
from tutor.session.journal import FileJournal
from tutor.session.orchestrator import Engines, Orchestrator
from tutor.session.state import TurnRules
from tutor.tts.router import TtsRouter


class MissionRecorder:
    """A recorder that only knows what kind of lesson is starting."""

    def __init__(self, info: LessonStartInfo) -> None:
        self._info = info

    async def begin(self, profile_id, mission_id):
        return self._info

    def __getattr__(self, name):  # everything else a recorder is told: not looked at here
        if name.startswith("__"):
            raise AttributeError(name)

        def ignore(*args, **kwargs):
            return None

        async def ignore_async(*args, **kwargs):
            return None

        return ignore_async if name in ("finish", "aclose") else ignore


def make(tmp_path, llm, **engine_extra):
    tts = FakeTts()
    engines = Engines(
        FakeStt(), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm, **engine_extra
    )
    journal = FileJournal(tmp_path)
    return Orchestrator(engines, TurnRules(silence_nudge_s=30), journal=journal), journal


async def drain(orch, until, timeout=2.0):
    out = []
    async with asyncio.timeout(timeout):
        while True:
            kind, data = await orch.outbox.get()
            msg = data if kind == "json" else decode_binary(data)[0]
            out.append(msg)
            if until(msg):
                return out


def written(journal):
    return [json.loads(x) for x in journal.path.read_text(encoding="utf-8").splitlines()]


def speech(uid):
    audio = (0.05 * np.ones(16000, dtype="<f4")).tobytes()
    return {"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000}, audio


async def test_nobody_spoke_so_the_goodbye_is_not_asked_of_claude(tmp_path):
    llm = FakeLlm(replies=["Hi! How are you?"])
    orch, journal = make(tmp_path, llm)
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.on_json(LessonEnd(type="lesson.end"))
    out = await drain(orch, lambda m: m.get("type") == "turn.end")

    assert len(llm.received) == 1  # the greeting: the only thing Claude was asked for
    said = " ".join(m.get("text", "") for m in out if m.get("type") == "speech.segment")
    assert "bye for now" in said.lower() and "<" not in said
    events = written(journal)
    assert next(e for e in events if e["event"] == "teacher.fixed")["turn"] == 2
    goodbye = [e for e in events if e["event"] == "teacher.reply"][-1]
    assert goodbye["raw"] == EMPTY_LESSON_GOODBYE and goodbye["tokens"] is None
    await orch.close()


async def test_a_learner_who_spoke_gets_claudes_goodbye_and_tokens_are_journaled(tmp_path):
    llm = FakeLlm(replies=["Hi! How are you?", "Nice! Tell me more.", "Bye! You did well."])
    orch, journal = make(tmp_path, llm)
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.on_binary(*speech("u1"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=2))
    orch.on_json(LessonEnd(type="lesson.end"))
    await drain(orch, lambda m: m.get("type") == "turn.end")

    assert len(llm.received) == 3 and 'type="lesson_end"' in llm.received[2].text
    events = written(journal)
    assert not [e for e in events if e["event"] == "teacher.fixed"]
    replies = [e for e in events if e["event"] == "teacher.reply"]
    assert replies[-1]["raw"] == "Bye! You did well."
    assert replies[0]["tokens"] == {
        "in": 10,
        "out": 20,
        "cache_read": 3000,
        "cache_write": 0,
        "usd": 0.002,
    }
    await orch.close()


async def test_the_teacher_is_fitted_to_the_kind_of_lesson(tmp_path):
    asked: list[LessonKind] = []
    llm = FakeLlm(replies=["Hi! Let's play a word game."])

    def fitted(lesson: LessonKind) -> FakeLlm:
        asked.append(lesson)
        return llm

    tts = FakeTts()
    engines = Engines(
        FakeStt(),
        FakeTurnDetector(),
        TtsRouter(tts, tts, FAKE_RATE),
        lambda: FakeLlm(),
        llm_for=fitted,
    )
    info = LessonStartInfo(
        lesson_id=None, mission_text="Words (vocab_guess).", mission_type="vocab_guess"
    )
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30), recorder=MissionRecorder(info))
    orch.on_json(LessonStart(type="lesson.start", profile_id="p1", mission_id="m1"))
    await drain(orch, lambda m: m.get("type") == "turn.end")

    assert asked == [LessonKind("vocab_guess", exam=False)]
    assert len(llm.received) == 1 and "mission: Words (vocab_guess)." in llm.received[0].text
    await orch.close()


async def test_without_a_fitted_teacher_the_plain_one_teaches(tmp_path):
    llm = FakeLlm(replies=["Hi!"])
    orch, _ = make(tmp_path, llm)
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    assert llm.started == 1 and len(llm.received) == 1
    await orch.close()
