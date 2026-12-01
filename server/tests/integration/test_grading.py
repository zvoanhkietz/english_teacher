"""Grading after a lesson: service + SQLite + fake grader."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from tutor.errors import ValidationFailed
from tutor.fakes import FAKE_REPORT, FakeEvaluator
from tutor.learner.recorder import LearnerTurnStats
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_competency import SqliteCompetencyRepository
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
        SqliteProfileRepository(db),
        SqliteLessonRepository(db),
        clock,
        evaluator=grader,
        competency_repo=SqliteCompetencyRepository(db),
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
    assert (await service.get_profile(kiet.id)).cefr == "A2"  # a first guess from the skills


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


def claims(level: str) -> dict:
    skills = ("listening", "fluency", "grammar", "vocabulary", "interaction")
    rows = [{"skill": s, "level": level, "within": "mid", "confidence": 0.9} for s in skills]
    return {**FAKE_REPORT, "estimates": rows, "cefr": level, "confidence": 0.9}


async def test_the_level_follows_the_skills_and_one_good_lesson_does_not_jump_a_band(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.profiles.set_level(kiet.id, "A1", 0.6)
    grader.report = claims("B2")
    await lesson(service, clock, kiet.id)
    assert (await service.get_profile(kiet.id)).cefr == "A1"  # one lesson says little
    for _ in range(8):
        await lesson(service, clock, kiet.id)
    profile = await service.get_profile(kiet.id)
    assert profile.cefr in ("A1", "A2")  # it climbs, slowly; B2 is nowhere near
    view = await service.competency.view(kiet.id)
    assert all(s.points < 300 for s in view.skills if s.measured)


async def test_a_lessons_evidence_is_counted_once_however_often_the_step_runs(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    grader.fail = True
    lesson_id = await lesson(service, clock, kiet.id)
    grader.fail = False
    outcome = await service.grader.grade(lesson_id)  # graded again: now it counts
    assert outcome is not None and outcome.status == "evaluated"
    before = await service.competency.states(kiet.id)
    rows = await service.competency.lesson_evidence(lesson_id)
    assert rows and {r.evidence.skill for r in rows} >= {"listening", "grammar", "fluency"}
    assert all(r.lesson_id == lesson_id and r.created_at for r in rows)
    await service.competency.after_grade(outcome)  # the same lesson once more
    assert await service.competency.states(kiet.id) == before
    assert await service.competency.lesson_evidence(lesson_id) == rows


async def test_a_new_learner_has_skills_being_measured_then_numbers(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    empty = await service.competency.view(kiet.id)
    assert empty.overall is None and not any(s.measured for s in empty.skills)
    assert empty.skills[0].skill == "listening" and len(empty.skills) == 6
    await lesson(service, clock, kiet.id)  # four short answers: far too little to judge
    assert not any(s.measured for s in (await service.competency.view(kiet.id)).skills)
    for _ in range(10):  # ten lessons with enough speech in them
        await lesson(service, clock, kiet.id, turns=20, minutes=8.0)
        clock.now += timedelta(days=1)
    view = await service.competency.view(kiet.id)
    by = {s.skill: s for s in view.skills}
    assert by["grammar"].measured and by["grammar"].band == "A2"
    assert not by["pronunciation"].measured  # nothing was read aloud
    assert view.overall is not None and view.band in ("A2", "B1")
    assert view.overall == pytest.approx(
        sum(s.points for s in view.skills if s.measured)
        / sum(1 for s in view.skills if s.measured),
        abs=60,
    )
    home = await service.home(kiet.id)
    assert home.competency == view


async def test_a_failed_grading_adds_no_evidence_until_it_is_graded_again(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    grader.fail = True
    lesson_id = await lesson(service, clock, kiet.id)
    assert await service.competency.lesson_evidence(lesson_id) == ()
    grader.fail = False
    await service.regrade(lesson_id)
    assert await service.competency.lesson_evidence(lesson_id) != ()


async def test_the_trend_lists_scored_lessons_oldest_first(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    first = await lesson(service, clock, kiet.id)
    await lesson(service, clock, kiet.id, turns=1, minutes=0.2)  # skipped: no score
    second = await lesson(service, clock, kiet.id)
    assert [x.id for x in await service.trend(kiet.id)] == [first, second]


async def test_lessons_graded_before_the_competency_scale_are_counted_once_at_start():
    from tutor.learner.backfill import backfill_competency
    from tutor.learner.models import Evaluation

    db = Database(None)
    await db.migrate()
    clock = Clock()
    profiles, lessons = SqliteProfileRepository(db), SqliteLessonRepository(db)
    old_service = LearnerService(profiles, lessons, clock, evaluator=FakeEvaluator())
    kiet = await old_service.create_profile("Kiet", "adult")
    ids = [await lesson(old_service, clock, kiet.id) for _ in range(3)]
    # as the old grader stored it: ratings relative to the level, no estimates
    ratings = {"range": 3, "accuracy": 3, "fluency": 4, "interaction": 4, "comprehension": 4}
    old_ai = {**{k: v for k, v in FAKE_REPORT.items() if k != "estimates"}, **ratings}
    for lesson_id in ids:
        stored = await lessons.find_by_id(lesson_id)
        await lessons.save_evaluation(
            Evaluation(
                lesson_id,
                "evaluated",
                stored.metrics,
                {"ai": old_ai},
                70,
                70,
                70,
                eval_cefr="A2",
                eval_confidence=0.7,
                attempted=True,
            )
        )
    await old_service.aclose()

    service = LearnerService(
        profiles,
        lessons,
        clock,
        evaluator=FakeEvaluator(),
        competency_repo=SqliteCompetencyRepository(db),
    )
    assert await backfill_competency(service.competency, profiles, lessons) == 3
    states = await service.competency.states(kiet.id)
    assert set(states) == {"listening", "fluency", "grammar", "vocabulary", "interaction"}
    assert 1.0 < states["grammar"].ability < 2.0 and states["grammar"].evidence_count == 3
    rows = await service.competency.lesson_evidence(ids[0])
    assert all(r.evidence.source == "legacy" for r in rows)
    assert await backfill_competency(service.competency, profiles, lessons) == 0  # only once
    assert (await service.get_profile(kiet.id)).cefr == "A2"
    await service.aclose()
    db.close()


async def test_practice_sentences_are_the_only_evidence_of_pronunciation(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    rec = service.recorder()
    await rec.begin(kiet.id, None)
    rec.teacher_turn("Hi! Say: I think so.", interrupted=False)
    for percent in (60, 70, 80, 90):
        rec.learner_turn("I think so today my friend.", LearnerTurnStats("en", 3.0, 0.9, 1200))
        rec.pronounced(percent, "I think so.", ("θ→t",) if percent < 80 else ())
        rec.teacher_turn("Good. Say: I think so.", interrupted=False)
    clock.now += timedelta(minutes=4)
    lesson_id = await rec.finish()
    for _ in range(100):
        if (await service.lessons.find_by_id(lesson_id)).status != "recorded":
            break
        await asyncio.sleep(0.01)
    rows = await service.competency.lesson_evidence(lesson_id)
    sounds = [r for r in rows if r.evidence.skill == "pronunciation"]
    assert len(sounds) == 1 and sounds[0].evidence.source == "measured"
    assert "Âm rõ 75% qua 4 câu" in sounds[0].evidence.detail and "θ→t" in sounds[0].evidence.detail
    assert sounds[0].evidence.value == pytest.approx(2.0)
