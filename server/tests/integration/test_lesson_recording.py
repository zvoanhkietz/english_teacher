"""A whole lesson through the orchestrator is saved for the right learner and remembered."""

import asyncio

import numpy as np
import pytest

from tutor.fakes import FAKE_RATE, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
from tutor.protocol import (
    HintRequest,
    LessonEnd,
    LessonStart,
    PlaybackIdle,
    decode_binary,
)
from tutor.session.orchestrator import Engines, Orchestrator
from tutor.session.state import TurnRules
from tutor.store.db import Database
from tutor.tts.router import TtsRouter

GREETING = "Hi Kiet! How was your day?"
REPLY = (
    "Oh, you went to the market! "
    '<fix kind="grammar" said="I go" better="I went to the market." why_vi="quá khứ"/>'
    '<note text="Likes going to the market."/><level cefr="A2" confidence="0.8"/>'
)
GOODBYE = "Bye Kiet! You talked about the market really well today."


@pytest.fixture
async def service():
    db = Database(None)
    await db.migrate()
    svc = LearnerService(SqliteProfileRepository(db), SqliteLessonRepository(db))
    yield svc
    await svc.aclose()
    db.close()


def make(service, replies):
    llm = FakeLlm(replies=list(replies))
    tts = FakeTts()
    engines = Engines(FakeStt(), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30), recorder=service.recorder())
    return orch, llm


async def drain(orch, until, timeout=2.0):
    out = []
    async with asyncio.timeout(timeout):
        while True:
            kind, data = await orch.outbox.get()
            msg = data if kind == "json" else decode_binary(data)[0]
            out.append(msg)
            if until(msg):
                return out


def speech(uid):
    audio = (0.05 * np.ones(16000, dtype="<f4")).tobytes()
    return {"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000}, audio


async def run_lesson(orch, profile_id):
    orch.on_json(LessonStart(type="lesson.start", profile_id=profile_id))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.on_json(HintRequest(type="hint.request"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=2))
    orch.on_binary(*speech("u1"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=3))
    orch.on_json(LessonEnd(type="lesson.end"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=4))  # the goodbye finished playing
    out = await drain(orch, lambda m: m.get("type") == "lesson.saved")
    return out[-1]["lessonId"]


async def test_the_lesson_is_saved_with_turns_mistakes_notes_and_level(service):
    kiet = await service.create_profile("Kiet", "adult", occupation="software engineer")
    orch, llm = make(service, [GREETING, "You could say: I went out.", REPLY, GOODBYE])
    lesson_id = await run_lesson(orch, kiet.id)

    assert "learner_profile: name: Kiet | adult | software engineer" in llm.received[0].text
    detail = await service.lesson_detail(lesson_id)
    assert [(t.who, t.text) for t in detail.turns] == [
        ("teacher", GREETING),
        ("teacher", "You could say: I went out."),
        ("learner", "I go to the market yesterday."),
        ("teacher", "Oh, you went to the market!"),
        ("teacher", GOODBYE),
    ]
    learner = detail.turns[2]
    assert learner.seconds == 1.0 and learner.words == 6 and learner.mean_p == 0.95
    assert (
        learner.latency_ms is None
    )  # the test "spoke" before her audio finished: no reaction time
    assert detail.mistakes[0].better == "I went to the market."
    assert detail.lesson.status == "recorded" and detail.lesson.learner_turns == 1
    assert detail.lesson.recap == GOODBYE and detail.lesson.cefr == "A2"
    assert (await service.get_profile(kiet.id)).cefr == "A2"
    await orch.close()

    # next lesson: the teacher is told what happened and what she noted
    orch2, llm2 = make(service, [GREETING])
    orch2.on_json(LessonStart(type="lesson.start", profile_id=kiet.id))
    await drain(orch2, lambda m: m.get("type") == "turn.end")
    first = llm2.received[0].text
    assert "level: A2" in first and "Likes going to the market." in first
    assert "You talked about the market really well today." in first
    await orch2.close()


async def test_closing_the_tab_mid_lesson_still_saves_it(service):
    kiet = await service.create_profile("Kiet", "adult")
    orch, _ = make(service, [GREETING])
    orch.on_json(LessonStart(type="lesson.start", profile_id=kiet.id))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    await orch.close()  # no lesson.end: the socket just went away
    page, total = await service.lessons_page(kiet.id, 1, 10)
    assert total == 1 and page[0].status == "recorded"
    assert [t.text for t in (await service.lesson_detail(page[0].id)).turns] == [GREETING]


async def test_an_unknown_profile_still_gets_a_lesson_but_nothing_is_saved(service):
    orch, llm = make(service, [GREETING])
    orch.on_json(LessonStart(type="lesson.start", profile_id="ghost"))
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    assert any(m.get("type") == "error" and m["code"] == "not_found" for m in out)
    assert "learner_profile" not in llm.received[0].text
    await orch.close()


async def test_starting_twice_opens_only_one_lesson(service):
    kiet = await service.create_profile("Kiet", "adult")
    orch, llm = make(service, [GREETING])
    start = LessonStart(type="lesson.start", profile_id=kiet.id)
    orch.on_json(start)
    orch.on_json(start)  # double click
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(start)  # already in a lesson
    await asyncio.sleep(0.05)
    assert len(llm.received) == 1
    await orch.close()
    assert (await service.lessons_page(kiet.id, 1, 10))[1] == 1


async def test_a_lesson_without_a_profile_works_as_before(service):
    orch, llm = make(service, [GREETING, GOODBYE])
    orch.on_json(LessonStart(type="lesson.start"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.on_json(LessonEnd(type="lesson.end"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=2))
    out = await drain(orch, lambda m: m.get("type") == "state" and m["state"] == "idle")
    assert not any(m.get("type") == "lesson.saved" for m in out)
    await orch.close()


def test_reaction_time_is_the_gap_between_her_last_word_and_the_learners_first(service):
    from tutor.llm.message_builder import TurnContext
    from tutor.session import effects as fx

    orch, _ = make(service, [])
    turn = fx.RunTeacherTurn(1, TurnContext(turn=1, elapsed_s=0), learner_started_at=101.5)
    assert orch._latency_ms(turn) is None  # she has not finished speaking yet
    orch._idle_at = 100.0
    assert orch._latency_ms(turn) == 1500
    orch._idle_at = 102.0  # they started before she finished
    assert orch._latency_ms(turn) is None
    orch._idle_at = 10.0  # away from the desk for a while
    assert orch._latency_ms(turn) is None


async def test_ending_while_she_is_still_thinking_keeps_the_learners_last_words(service):
    kiet = await service.create_profile("Kiet", "adult")
    orch, llm = make(service, [GREETING, REPLY, GOODBYE])
    orch.on_json(LessonStart(type="lesson.start", profile_id=kiet.id))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    llm.delta_delay_s = 0.05  # she takes a moment to answer
    orch.on_binary(*speech("u1"))
    await drain(orch, lambda m: m.get("type") == "state" and m["state"] == "thinking")
    orch.on_json(LessonEnd(type="lesson.end"))  # End pressed before her first word
    llm.delta_delay_s = 0.0
    await drain(orch, lambda m: m.get("type") == "turn.end" and m["turnId"] == 3)
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=3))
    lesson_id = (await drain(orch, lambda m: m.get("type") == "lesson.saved"))[-1]["lessonId"]
    detail = await service.lesson_detail(lesson_id)
    assert ("learner", "I go to the market yesterday.") in [(t.who, t.text) for t in detail.turns]
    assert detail.lesson.learner_turns == 1
    await orch.close()


async def test_a_message_said_in_two_parts_is_recorded_once(service):
    kiet = await service.create_profile("Kiet", "adult")
    orch, llm = make(service, [GREETING, REPLY, REPLY, GOODBYE])
    orch.on_json(LessonStart(type="lesson.start", profile_id=kiet.id))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    llm.delta_delay_s = 0.05
    orch.on_binary(*speech("u1"))
    await drain(orch, lambda m: m.get("type") == "state" and m["state"] == "thinking")
    orch.on_binary(*speech("u2"))  # they kept talking before she said anything
    llm.delta_delay_s = 0.0
    await drain(orch, lambda m: m.get("type") == "turn.end" and not m["interrupted"])
    await orch.close()
    page, _ = await service.lessons_page(kiet.id, 1, 10)
    turns = (await service.lesson_detail(page[0].id)).turns
    learner = [t.text for t in turns if t.who == "learner"]
    assert learner == ["I go to the market yesterday. I go to the market yesterday."]


async def test_closing_the_tab_mid_answer_keeps_the_turn_being_answered(service):
    kiet = await service.create_profile("Kiet", "adult")
    orch, llm = make(service, [GREETING, REPLY])
    orch.on_json(LessonStart(type="lesson.start", profile_id=kiet.id))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    llm.delta_delay_s = 0.05
    orch.on_binary(*speech("u1"))
    await drain(orch, lambda m: m.get("type") == "state" and m["state"] == "thinking")
    await orch.close()  # the tab is gone
    page, _ = await service.lessons_page(kiet.id, 1, 10)
    assert page[0].status == "recorded" and page[0].learner_turns == 1


async def test_pressing_end_while_the_lesson_is_still_opening_cancels_it(service):
    kiet = await service.create_profile("Kiet", "adult")
    orch, llm = make(service, [GREETING])
    orch.on_json(LessonStart(type="lesson.start", profile_id=kiet.id))
    orch.on_json(LessonEnd(type="lesson.end"))  # changed their mind at once
    out = await drain(orch, lambda m: m.get("type") == "state" and m["state"] == "idle")
    assert not any(m.get("type") == "speech.segment" for m in out)
    assert llm.received == [] and not orch.state.lesson_active
    await orch.close()


@pytest.mark.parametrize("keep", [False, True])
async def test_debug_recordings_follow_the_profile_setting(service, tmp_path, keep):
    kiet = await service.create_profile("Kiet", "adult", keep_audio=keep)
    llm = FakeLlm(replies=[GREETING, REPLY, GOODBYE, GOODBYE])
    tts = FakeTts()
    engines = Engines(FakeStt(), FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    orch = Orchestrator(
        engines,
        TurnRules(silence_nudge_s=30),
        recorder=service.recorder(),
        debug_audio_dir=tmp_path,
    )
    await run_lesson(orch, kiet.id)
    await orch.close()
    assert bool(list(tmp_path.glob("*.wav"))) is keep


async def test_the_word_being_guessed_helps_speech_recognition_until_the_round_ends(service):
    from tutor.learner.missions import Mission
    from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository

    kiet = await service.create_profile("Kiet", "adult")
    repo = SqliteRoadmapRepository(service.lessons._db)
    from tutor.learner.roadmap_service import RoadmapService

    service.roadmap = RoadmapService(repo, lambda: "2026-12-01T00:00:00+00:00", lambda: "mid")
    await repo.add_mission(Mission("m1", kiet.id, "vocab_guess", "Game", "Trò", "t"))
    llm = FakeLlm(
        replies=[
            'You sleep on it. <word text="pillow"/> What\'s the word?',
            'Yes! <round kind="vocab" item="pillow" hints="0" solved="yes"/> Next one.',
            GOODBYE,
        ]
    )
    tts, stt = FakeTts(), FakeStt(text="Pillow.")
    engines = Engines(stt, FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30), recorder=service.recorder())
    orch.on_json(LessonStart(type="lesson.start", profile_id=kiet.id, mission_id="m1"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.on_binary(*speech("u1"))
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    assert stt.expected[-1] == ("pillow",)
    assert any(m.get("type") == "round.result" and m["points"] == 10 for m in out)
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=2))
    orch.on_binary(*speech("u2"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    assert stt.expected[-1] == ()  # the round is over: nothing is expected any more
    await orch.close()


async def test_emma_is_told_the_apps_count_of_the_rounds_on_every_turn(service):
    from tutor.learner.criteria import criteria_for
    from tutor.learner.missions import Mission
    from tutor.learner.roadmap_service import RoadmapService
    from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository

    kiet = await service.create_profile("Kiet", "adult")
    repo = SqliteRoadmapRepository(service.lessons._db)
    service.roadmap = RoadmapService(repo, lambda: "2026-12-01T00:00:00+00:00", lambda: "mid")
    await repo.add_mission(Mission("m1", kiet.id, "quick_fire", "Quick", "Nhanh", "t"))
    llm = FakeLlm(
        replies=[
            "Do you like tea?",
            'Right! <round kind="quick" item="Do you like tea?" correct="yes"/> Do you cook?',
            GOODBYE,
        ]
    )
    tts, stt = FakeTts(), FakeStt(text="Yes, I do.")
    engines = Engines(stt, FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30), recorder=service.recorder())
    orch.on_json(LessonStart(type="lesson.start", profile_id=kiet.id, mission_id="m1"))
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    asked = next(m["rounds"] for m in out if m.get("type") == "lesson.info")
    assert asked >= criteria_for("quick_fire", 0).rounds
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.on_binary(*speech("u1"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=2))
    orch.on_binary(*speech("u2"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    sent = [turn.text for turn in llm.received]
    assert f"mission_progress: 0 of {asked} rounds marked" in sent[1]
    assert f"mission_progress: 1 of {asked} rounds marked" in sent[2]
    await orch.close()


async def test_a_conversation_mission_tells_emma_and_the_screen_how_much_the_learner_talks(
    service,
):
    """A learner left a conversation mission at "six turns", sure of having passed: 34% of the
    talking was theirs and 35% passes; neither Emma nor the screen knew (2026-12-05)."""
    from tutor.learner.missions import Mission
    from tutor.learner.roadmap_service import RoadmapService
    from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository

    kiet = await service.create_profile("Kiet", "adult")
    repo = SqliteRoadmapRepository(service.lessons._db)
    service.roadmap = RoadmapService(repo, lambda: "2026-12-01T00:00:00+00:00", lambda: "mid")
    await repo.add_mission(Mission("m1", kiet.id, "free_talk", "Weekend", "Cuối tuần", "t"))
    long_turn = "That is lovely to hear, I really like that. " * 6 + "What did you do then?"
    llm = FakeLlm(replies=["Hi! What did you do?", long_turn, GOODBYE])
    tts, stt = FakeTts(), FakeStt(text="I played.")
    engines = Engines(stt, FakeTurnDetector(), TtsRouter(tts, tts, FAKE_RATE), lambda: llm)
    orch = Orchestrator(engines, TurnRules(silence_nudge_s=30), recorder=service.recorder())
    orch.on_json(LessonStart(type="lesson.start", profile_id=kiet.id, mission_id="m1"))
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    asked = next(m["turns"] for m in out if m.get("type") == "lesson.info")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.on_binary(*speech("u1"))
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=2))
    orch.on_binary(*speech("u2"))
    out += await drain(orch, lambda m: m.get("type") == "turn.end")
    sent = [turn.text for turn in llm.received]
    for said, turns in zip(sent, (0, 1, 2), strict=True):
        assert "mission_progress: not passed yet" in said
        assert f"So far: {turns} of {asked} learner turns" in said
    assert "the learner talks too little" in sent[2]
    shown = [m for m in out if m.get("type") == "talk.progress"]
    assert shown and shown[-1]["reached"] is False
    assert f"nói 2/{asked} lượt" in shown[-1]["missingVi"]
    assert shown[-1]["needShare"] >= 35 and 0 < shown[-1]["share"] < shown[-1]["needShare"]
    await orch.close()
    # a chat without a mission is told nothing and shows nothing
    orch, llm = make(service, ["Hi!", "Nice!"])
    orch.on_json(LessonStart(type="lesson.start", profile_id=kiet.id))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.on_binary(*speech("u1"))
    out = await drain(orch, lambda m: m.get("type") == "turn.end")
    assert all("mission_progress" not in turn.text for turn in llm.received)
    assert not [m for m in out if m.get("type") == "talk.progress"]
    await orch.close()


async def test_a_beginners_lesson_tells_emma_once_how_to_talk_to_them(service):
    beginner = await service.create_profile("Na", "adult")
    await service.update_profile(beginner.id, cefr="A1")
    orch, llm = make(service, ["Hi Na! Do you like tea?", "Nice! Is your room big or small?"])
    orch.on_json(LessonStart(type="lesson.start", profile_id=beginner.id))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
    orch.on_binary(*speech("u1"))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    first, second = llm.received[0].text, llm.received[1].text
    assert "for_this_learner: a beginner" in first and "level: A1" in first
    assert "for_this_learner" not in second
    await orch.close()
    # a learner above A1 is told nothing more than the prompt's level rules
    other = await service.create_profile("Lan", "adult")
    await service.update_profile(other.id, cefr="B1")
    orch, llm = make(service, ["Hi Lan!"])
    orch.on_json(LessonStart(type="lesson.start", profile_id=other.id))
    await drain(orch, lambda m: m.get("type") == "turn.end")
    assert "for_this_learner" not in llm.received[0].text
    await orch.close()


async def test_in_an_exam_the_screen_is_told_and_hint_requests_are_ignored():
    from tutor.learner.sqlite_competency import SqliteCompetencyRepository
    from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository

    db = Database(None)
    await db.migrate()
    svc = LearnerService(
        SqliteProfileRepository(db),
        SqliteLessonRepository(db),
        roadmap_repo=SqliteRoadmapRepository(db),
        competency_repo=SqliteCompetencyRepository(db),
    )
    try:
        kiet = await svc.create_profile("Kiet", "adult")
        exam = await svc.exams.open(kiet, "placement")
        orch, llm = make(svc, [GREETING, "Thanks.", GOODBYE])
        orch.on_json(LessonStart(type="lesson.start", profile_id=kiet.id, mission_id=exam.id))
        seen = await drain(orch, lambda m: m.get("type") == "turn.end")
        info = next(m for m in seen if m.get("type") == "lesson.info")
        assert info["exam"] is True and info["turns"] == 8 and info["rounds"] == 0
        assert "mission: EXAM. Placement test." in llm.received[0].text
        orch.on_json(PlaybackIdle(type="playback.idle", turn_id=1))
        orch.on_json(HintRequest(type="hint.request"))  # no help in an exam
        orch.on_binary(*speech("u1"))
        await drain(orch, lambda m: m.get("type") == "turn.end")
        orch.on_json(PlaybackIdle(type="playback.idle", turn_id=2))
        orch.on_json(LessonEnd(type="lesson.end"))
        await drain(orch, lambda m: m.get("type") == "turn.end")
        orch.on_json(PlaybackIdle(type="playback.idle", turn_id=3))
        out = await drain(orch, lambda m: m.get("type") == "lesson.saved")
        detail = await svc.lesson_detail(out[-1]["lessonId"])
        assert len(llm.received) == 3  # greeting, the answer to their speech, goodbye
        assert [t.who for t in detail.turns] == ["teacher", "learner", "teacher", "teacher"]
        # the chat was never reported open: the exam was taken without reading
        assert detail.turns[1].saw_text is False
    finally:
        await svc.aclose()
        db.close()


async def test_what_claude_cost_is_kept_for_each_lesson(service):
    kiet = await service.create_profile("Kiet", "adult")
    orch, _ = make(service, [GREETING, "You could say: I went out.", REPLY, GOODBYE])
    lesson_id = await run_lesson(orch, kiet.id)
    lessons, usd = await service.lessons.ai_cost_since("2000-01-01")
    assert lessons == 1 and usd == pytest.approx(4 * 0.002)  # four turns of Emma's
    assert lesson_id


async def test_the_history_list_marks_each_lesson(tmp_path):
    """The list carries how each lesson went (mission, outcome, XP): a lesson with none is plain."""
    from tutor.api.schemas import LessonOut
    from tutor.learner.lesson_marks import LessonMark

    out = LessonOut.model_validate(
        LessonOut.of(
            _lesson_for_marks(), LessonMark("Kể chuyện", "story_build", False, -12, "failed")
        ).model_dump()
    )
    assert (out.mission_title_vi, out.outcome, out.xp) == ("Kể chuyện", "failed", -12)
    plain = LessonOut.of(_lesson_for_marks())
    assert (plain.mission_title_vi, plain.xp, plain.outcome, plain.exam) == (
        None,
        None,
        None,
        False,
    )


def _lesson_for_marks():
    from tutor.learner.models import Lesson

    return Lesson(id="l1", profile_id="p", started_at="2026-12-04T00:00:00+00:00")
