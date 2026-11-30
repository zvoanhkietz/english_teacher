"""Grading after a lesson: service + SQLite + fake grader."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from tutor.errors import ValidationFailed
from tutor.fakes import FAKE_REPORT, FakeEvaluator
from tutor.learner.recorder import LearnerTurnStats
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
from tutor.store.db import Database


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
async def env():
    db = Database(None)
    await db.migrate()
    clock = Clock()
    grader = FakeEvaluator()
    service = LearnerService(
        SqliteProfileRepository(db), SqliteLessonRepository(db), clock, evaluator=grader
    )
    yield service, clock, grader
    await service.aclose()
    db.close()


async def lesson(service, clock, profile_id, turns=4, minutes=3.0, notify=None):
    rec = service.recorder()
    if notify is not None:
        rec.on_graded(notify)
    await rec.begin(profile_id, None)
    rec.teacher_turn("Hi! What did you do yesterday?", interrupted=False)
    for i in range(turns):
        rec.learner_turn(f"I go to the market number {i}.", LearnerTurnStats("en", 3.0, 0.9, 1200))
        rec.teacher_turn("Nice, tell me more.", interrupted=False)
    rec.mistake("grammar", "I go", "I went to the market.", "quá khứ")
    rec.event("hint")
    clock.now += timedelta(minutes=minutes)
    lesson_id = await rec.finish()
    await settle(service)
    return lesson_id


async def settle(service):
    for _ in range(20):
        await asyncio.sleep(0)
        if not service._tasks:
            return
        await asyncio.gather(*list(service._tasks), return_exceptions=True)


async def test_a_full_lesson_is_graded_scored_and_remembered(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    told = []
    lesson_id = await lesson(service, clock, kiet.id, notify=told.append)
    detail = await service.lesson_detail(lesson_id)
    assert detail.lesson.status == "evaluated" and told == [lesson_id]
    assert detail.lesson.overall is not None and detail.lesson.summary_vi
    assert detail.lesson.report["ai"]["cefr"] == "A2"
    assert detail.lesson.metrics["learner_turns"] == 4 and detail.lesson.metrics["hints"] == 1
    # the grader's mistake duplicates Emma's correction? no: "I went yesterday" is new
    assert {m.better for m in detail.mistakes} == {"I went to the market.", "I went yesterday"}
    data = grader.calls[0]
    assert data.name == "Kiet" and len(data.turns) == 9 and data.mistakes
    memory = await service.memory_for(await service.get_profile(kiet.id))
    assert "Practise the past simple" in memory and "Goes to the market" in memory
    assert (await service.get_profile(kiet.id)).cefr == "A2"  # first confident estimate


async def test_a_short_lesson_is_kept_but_not_graded(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    lesson_id = await lesson(service, clock, kiet.id, turns=2, minutes=0.5)
    detail = await service.lesson_detail(lesson_id)
    assert detail.lesson.status == "skipped" and detail.lesson.overall is None
    assert detail.lesson.metrics["learner_turns"] == 2 and grader.calls == []


async def test_when_claude_fails_the_measured_score_stays_and_it_can_be_regraded(env):
    service, clock, grader = env
    grader.fail = True
    kiet = await service.create_profile("Kiet", "adult")
    lesson_id = await lesson(service, clock, kiet.id)
    failed = (await service.lesson_detail(lesson_id)).lesson
    assert failed.status == "failed" and failed.overall is not None
    assert failed.report["scores"]["partial"] is True and failed.eval_attempts == 1
    grader.fail = False
    again = await service.regrade(lesson_id)
    assert again.lesson.status == "evaluated" and again.lesson.eval_attempts == 2
    with pytest.raises(ValidationFailed):
        await service.regrade(lesson_id)  # already graded


async def test_lessons_left_ungraded_are_graded_at_startup(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    grader.fail = True
    lesson_id = await lesson(service, clock, kiet.id)
    grader.fail = False
    assert await service.grade_pending() == 1
    assert (await service.lesson_detail(lesson_id)).lesson.status == "evaluated"
    assert await service.grade_pending() == 0


async def test_retries_stop_after_the_limit(env):
    service, clock, grader = env
    grader.fail = True
    kiet = await service.create_profile("Kiet", "adult")
    await lesson(service, clock, kiet.id)
    await service.grade_pending()
    assert await service.grade_pending() == 0  # two attempts used


async def test_a_mistake_made_again_in_a_later_lesson_counts_as_recurring(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    await lesson(service, clock, kiet.id)
    second = await lesson(service, clock, kiet.id)
    assert (await service.lesson_detail(second)).lesson.report["recurring"] == 2


async def test_two_agreeing_lessons_move_the_level_one_step(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.profiles.set_level(kiet.id, "A1", 0.6)
    grader.report = {**FAKE_REPORT, "cefr": "B2", "confidence": 0.9}
    await lesson(service, clock, kiet.id)
    assert (await service.get_profile(kiet.id)).cefr == "A1"
    await lesson(service, clock, kiet.id)
    assert (await service.get_profile(kiet.id)).cefr == "A2"


async def test_the_trend_lists_scored_lessons_oldest_first(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    first = await lesson(service, clock, kiet.id)
    await lesson(service, clock, kiet.id, turns=1, minutes=0.2)  # skipped: no score
    second = await lesson(service, clock, kiet.id)
    assert [x.id for x in await service.trend(kiet.id)] == [first, second]
