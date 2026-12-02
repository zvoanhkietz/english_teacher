"""A practice sentence is measured before Emma answers: she is told, the learner is shown."""

import asyncio

import numpy as np

from tutor.audio.pronunciation import PhoneScore, PronResult, WordScore
from tutor.fakes import FAKE_RATE, FakeLlm, FakePronScorer, FakeStt, FakeTts, FakeTurnDetector
from tutor.learner.recorder import LessonStartInfo, NullRecorder
from tutor.protocol import LessonStart, decode_binary
from tutor.session.orchestrator import Engines, Orchestrator
from tutor.session.state import TurnRules
from tutor.tts.router import TtsRouter


class Recorder(NullRecorder):
    """A lesson of one kind that remembers what the orchestrator reported."""

    def __init__(self, mission_type: str | None = None) -> None:
        self.mission_type = mission_type
        self.percents: list[int] = []
        self.sentences: list[tuple[str, tuple[str, ...]]] = []

    async def begin(self, profile_id: str, mission_id: str | None) -> LessonStartInfo:
        return LessonStartInfo(lesson_id="l1", mission_type=self.mission_type)

    def pronounced(self, percent: int, text: str = "", weak: tuple[str, ...] = ()) -> None:
        self.percents.append(percent)
        self.sentences.append((text, weak))


def make(replies, heard="I think so.", mission_type=None, pron: FakePronScorer | None = None):
    llm = FakeLlm(replies=list(replies))
    stt = FakeStt(text=heard)
    tts = FakeTts()
    scorer = pron if pron is not None else FakePronScorer()
    engines = Engines(stt, FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm, scorer)
    recorder = Recorder(mission_type)
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30), recorder=recorder)
    return orch, llm, scorer, recorder


async def drain(orch, until, timeout=2.0):
    out = []
    async with asyncio.timeout(timeout):
        while True:
            kind, data = await orch.outbox.get()
            msg = data if kind == "json" else decode_binary(data)[0]
            out.append(msg)
            if until(msg):
                return out


async def start(orch, profile="p1"):
    orch.on_json(LessonStart(type="lesson.start", profile_id=profile))
    return await drain(orch, lambda m: m.get("type") == "turn.end")


async def say(orch, uid, seconds=1.0):
    audio = (0.05 * np.ones(int(16000 * seconds), dtype="<f4")).tobytes()
    orch.on_binary({"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000}, audio)
    return await drain(orch, lambda m: m.get("type") == "turn.end")


def pron_of(out):
    return [m for m in out if m.get("type") == "pron.result"]


async def test_a_drill_is_measured_and_emma_is_told_before_she_answers():
    orch, llm, scorer, recorder = make(
        ['Let us practise. Say: I think so. <drill text="I think so."/>', "Almost! Listen: think."]
    )
    await start(orch)
    out = await say(orch, "u1", seconds=1.5)
    assert scorer.calls == [(24000, "I think so.")]  # the whole recording, against her sentence
    # she answers knowing how it sounded
    assert 'pron: asked "I think so.", clarity' in llm.received[1].text
    assert "think: /θ/ sounded like /t/" in llm.received[1].text
    # the learner is shown the words and one tip, before her reply starts
    shown = pron_of(out)
    assert len(shown) == 1
    types = [m.get("type") for m in out]
    assert types.index("pron.result") < types.index("speech.segment")
    card = shown[0]
    assert card["text"] == "I think so." and 0 < card["percent"] < 100
    assert [w["word"] for w in card["words"]] == ["I", "think", "so"]
    assert card["words"][1]["phones"][0] == {"ipa": "θ", "score": 0.02, "heard": "t"}
    assert card["tip"]["word"] == "think" and card["tip"]["kind"] == "swap"
    assert "lưỡi" in card["tip"]["tipVi"]
    assert recorder.percents == [card["percent"]]
    assert recorder.sentences == [("I think so.", ("θ→t",))]  # the sentence and what was off
    await orch.close()


async def test_the_practice_is_for_the_next_turn_only():
    orch, llm, scorer, _ = make(
        ['Say: I think so. <drill text="I think so."/>', "Good. What did you do today?", "Nice."]
    )
    await start(orch)
    await say(orch, "u1")
    out = await say(orch, "u2")  # an ordinary answer: nothing to measure
    assert len(scorer.calls) == 1 and pron_of(out) == []
    assert "pron:" not in llm.received[2].text
    await orch.close()


async def test_free_talk_without_a_drill_is_never_measured():
    orch, llm, scorer, _ = make(["Hi! How are you?", "Nice."])
    await start(orch)
    out = await say(orch, "u1")
    assert scorer.calls == [] and pron_of(out) == []
    assert "pron:" not in llm.received[1].text
    await orch.close()


class HearsOtherSounds(FakePronScorer):
    """The sounds in the recording were not those of the sentence."""

    async def score(self, audio, text):
        await super().score(audio, text)
        words = tuple(WordScore(w, (PhoneScore("ə", 0.02, "k"),)) for w in text.split())
        return PronResult(text, words)


async def test_saying_something_else_is_not_measured_against_the_sentence():
    orch, llm, scorer, recorder = make(
        ['Say: I think so. <drill text="I think so."/>', "Oh! Tell me more."],
        heard="The weather is nice today.",
        pron=HearsOtherSounds(),
    )
    await start(orch)
    out = await say(orch, "u1")
    # neither the words nor the sounds were those of the sentence: nothing is shown or told
    assert len(scorer.calls) == 1 and pron_of(out) == [] and recorder.percents == []
    assert "pron:" not in llm.received[1].text
    await orch.close()


async def test_a_repeat_that_speech_recognition_wrote_differently_is_still_measured():
    # a th said as t comes back from speech recognition as other words: the sounds decide
    orch, llm, scorer, recorder = make(
        ['Say: thirty-three. <drill text="thirty-three"/>', "Good!"],
        heard="Turdy tree, is it right?",
    )
    await start(orch)
    out = await say(orch, "u1")
    assert len(pron_of(out)) == 1 and len(recorder.percents) == 1
    assert 'pron: asked "thirty-three"' in llm.received[1].text
    await orch.close()


async def test_in_a_shadowing_lesson_every_say_sentence_is_measured_without_a_tag():
    orch, llm, scorer, recorder = make(
        ["Welcome! Say: I think so.", "Good! Now say: The weather is nice."],
        mission_type="shadowing",
    )
    await start(orch)
    out = await say(orch, "u1")
    assert scorer.calls[0][1] == "I think so."
    assert len(pron_of(out)) == 1 and len(recorder.percents) == 1
    await orch.close()


async def test_a_nudge_does_not_cancel_the_sentence_she_asked_for():
    from tutor.protocol import HintRequest, PlaybackIdle

    orch, llm, scorer, _ = make(
        ['Say: I think so. <drill text="I think so."/>', "Take your time. You can do it.", "Yes!"]
    )
    await start(orch)
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))  # her audio finished: their turn
    orch.on_json(HintRequest(type="hint.request"))  # she answers the hint without a new drill
    await drain(orch, lambda m: m.get("type") == "turn.end")
    assert orch._practice == "I think so."
    out = await say(orch, "u1")
    assert len(scorer.calls) == 1 and len(pron_of(out)) == 1
    await orch.close()


async def test_a_long_drill_text_is_cut_and_whitespace_tidied():
    long = "word " * 80
    orch, _, _, _ = make(
        ['Say it. <drill text="  I   think\n so.  "/>', f'<drill text="{long}"/>Ok.']
    )
    await start(orch)
    assert orch._practice == "I think so."
    await say(orch, "u1")
    assert len(orch._practice) == 160
    await orch.close()


async def test_a_clear_sentence_is_reported_as_clear_with_no_tip():
    orch, llm, _, _ = make(
        ['Say: I like so. <drill text="I like so."/>', "Perfect!"], heard="I like so."
    )
    await start(orch)
    out = await say(orch, "u1")
    card = pron_of(out)[0]
    assert card["percent"] == 100 and card["tip"] is None
    assert "clarity 100% (clear)" in llm.received[1].text
    await orch.close()


async def test_without_a_scorer_lessons_work_as_before():
    llm = FakeLlm(replies=['Say: I think so. <drill text="I think so."/>', "Good."])
    tts = FakeTts()
    engines = Engines(
        FakeStt(text="I think so."), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm
    )
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30))
    await start(orch)
    out = await say(orch, "u1")
    assert pron_of(out) == [] and "pron:" not in llm.received[1].text
    await orch.close()


async def test_a_scorer_that_cannot_judge_changes_nothing():
    class Deaf(FakePronScorer):
        async def score(self, audio, text):
            await super().score(audio, text)
            return None

    orch, llm, scorer, recorder = make(
        ['Say: I think so. <drill text="I think so."/>', "Good."], pron=Deaf()
    )
    await start(orch)
    out = await say(orch, "u1")
    assert len(scorer.calls) == 1 and pron_of(out) == [] and recorder.percents == []
    assert "pron:" not in llm.received[1].text
    await orch.close()


def audio_of(uid, seconds=1.0):
    audio = (0.05 * np.ones(int(16000 * seconds), dtype="<f4")).tobytes()
    return {"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000}, audio


async def test_a_sentence_said_in_two_parts_is_measured_whole():
    from tutor.protocol import PlaybackIdle

    orch, llm, scorer, recorder = make(
        ['Say: I think so. <drill text="I think so."/>', "Hmm.", "Good!"], heard="I think so."
    )
    await start(orch)
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    llm.delta_delay_s = 0.05
    orch.on_binary(*audio_of("u1", 1.0))
    await drain(orch, lambda m: m.get("type") == "state" and m["state"] == "thinking")
    orch.on_binary(*audio_of("u2", 0.5))  # they paused, then went on: her answer is dropped
    llm.delta_delay_s = 0.0
    out = await drain(orch, lambda m: m.get("type") == "turn.end" and not m["interrupted"])
    # the answer that stands was given knowing how the whole sentence sounded
    # both recordings, her sentence (the fake hears the whole sentence in each recording)
    assert scorer.calls[-1] == (24000, "I think so. I think so.")
    assert 'pron: asked "I think so.' in llm.received[-1].text
    assert pron_of(out) and recorder.percents
    await orch.close()


async def test_she_asks_in_her_own_words_and_the_sentence_is_measured_without_a_tag():
    orch, llm, scorer, recorder = make(
        ['Nice! Say it like this: "I think so."', "Great! One more time.", "Perfect!"]
    )
    await start(orch)
    out = await say(orch, "u1")
    assert scorer.calls[0][1] == "I think so."
    assert len(pron_of(out)) == 1 and len(recorder.percents) == 1
    # "One more time." names no sentence: the same one is measured again
    await say(orch, "u2")
    assert scorer.calls[1][1] == "I think so." and len(recorder.percents) == 2
    await orch.close()


async def test_a_turn_she_could_not_finish_does_not_change_the_sentence():
    from tutor.protocol import BargeIn

    orch, llm, scorer, _ = make(
        ['Say: I think so. <drill text="I think so."/>', "Good! " * 40, "Yes!"],
        heard="I think so.",
        mission_type="shadowing",
    )
    await start(orch)
    assert orch._practice == "I think so."
    llm.delta_delay_s = 0.01
    orch.on_binary(*audio_of("u1"))
    await drain(orch, lambda m: m.get("type") == "speech.segment")  # she starts her answer
    orch.on_json(BargeIn(type="barge_in", turn_id=2, segment_id=0, played_ms=100))  # cut off
    await drain(orch, lambda m: m.get("type") == "turn.end" and m["interrupted"])
    assert orch._practice == "I think so."  # half an answer names no new sentence
    await orch.close()


async def test_a_slow_scorer_does_not_hold_her_answer(monkeypatch):
    import tutor.session.orchestrator as module

    class Slow(FakePronScorer):
        async def score(self, audio, text):
            await asyncio.sleep(1.0)
            return await super().score(audio, text)

    monkeypatch.setattr(module, "PRON_TIMEOUT_S", 0.05)
    orch, llm, _, recorder = make(
        ['Say: I think so. <drill text="I think so."/>', "Good."], pron=Slow()
    )
    await start(orch)
    out = await say(orch, "u1")  # answered well within the test's two seconds
    assert pron_of(out) == [] and recorder.percents == []
    assert "pron:" not in llm.received[1].text
    await orch.close()


async def test_noise_does_not_stay_in_the_practice_recordings():
    orch, _, scorer, _ = make(['Say: I think so. <drill text="I think so."/>', "Good."], heard="")
    await start(orch)
    orch.on_binary(*audio_of("noise1"))
    await asyncio.sleep(0.05)
    assert orch._practice_audio == {}  # nothing was said: not kept
    await orch.close()


async def test_only_the_latest_recordings_are_kept():
    from tutor.session.orchestrator import MAX_PENDING_UTTERANCES

    orch, _, _, _ = make(["Hi!"])
    for i in range(MAX_PENDING_UTTERANCES + 3):
        orch._keep_for_practice(f"u{i}", np.zeros(4, dtype=np.float32))
    assert len(orch._practice_audio) == MAX_PENDING_UTTERANCES
    assert (
        "u0" not in orch._practice_audio
        and f"u{MAX_PENDING_UTTERANCES + 2}" in orch._practice_audio
    )
    await orch.close()


async def test_the_app_tells_whether_the_transcript_was_on_screen_for_each_turn():
    from tutor.protocol import UiChat

    class Stats(Recorder):
        def __init__(self) -> None:
            super().__init__()
            self.seen: list[bool | None] = []

        def learner_turn(self, text, stats) -> None:
            self.seen.append(stats.saw_text)

    llm = FakeLlm(replies=["Hi!", "One.", "Two.", "Three."])
    tts = FakeTts()
    engines = Engines(
        FakeStt(text="I think so yes."),
        FakeTurnDetector(),
        TtsRouter(tts, tts, FAKE_RATE),
        lambda: llm,
    )
    recorder = Stats()
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30), recorder=recorder)
    await start(orch)
    await say(orch, "u1")  # nobody said the panel is closed: reading is assumed
    orch.on_json(UiChat(type="ui.chat", open=False))
    await say(orch, "u2")  # closed now, but it was open while Emma's last turn was heard
    await say(orch, "u3")  # closed all through her turn and their answer
    orch.on_json(UiChat(type="ui.chat", open=True))
    orch.on_json(UiChat(type="ui.chat", open=False))  # a peek counts
    await say(orch, "u4")
    assert recorder.seen == [True, True, False, True]
    await orch.close()
