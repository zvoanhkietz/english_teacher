"""XP and badges after graded lessons, and check-ins, through the service and SQLite."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from tutor.fakes import FakeEvaluator
from tutor.learner.game import xp_needed
from tutor.learner.recorder import LearnerTurnStats
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_game import SqliteGameRepository
from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository
from tutor.store.db import Database


@pytest.fixture
async def env():
    db = Database(None)
    await db.migrate()
    clock = [datetime(2026, 12, 1, 3, 0, tzinfo=UTC)]
    grader = FakeEvaluator()
    service = LearnerService(
        SqliteProfileRepository(db),
        SqliteLessonRepository(db),
        lambda: clock[0],
        evaluator=grader,
        roadmap_repo=SqliteRoadmapRepository(db),
        game_repo=SqliteGameRepository(db),
    )
    yield service, clock, grader
    await service.aclose()
    db.close()


async def settle(service):
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)


async def lesson(service, clock, profile_id, turns=6, minutes=5.0, hints=0):
    rec = service.recorder()
    await rec.begin(profile_id, None)
    for i in range(turns):
        rec.teacher_turn("And then?", interrupted=False)
        rec.learner_turn(f"I went to the shop {i}.", LearnerTurnStats("en", 20.0, 0.9, 1200))
    for _ in range(hints):
        rec.event("hint")
    clock[0] += timedelta(minutes=minutes)
    lesson_id = await rec.finish()
    await settle(service)
    return lesson_id


async def test_a_good_first_lesson_gives_xp_a_level_and_badges(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    lesson_id = await lesson(service, clock, kiet.id)
    view = await service.game.view(kiet.id)
    assert view.state.streak == 1 and view.state.last_active is not None
    reasons = [r.reason for r in reversed(view.ledger)]
    assert reasons[:2] == ["lesson_done", "spoken_minutes"] and "first_of_day" in reasons
    total = sum(r.delta_applied for r in view.ledger)
    assert total > 40
    detail = await service.lesson_detail(lesson_id)
    assert [r.reason for r in detail.xp] == reasons
    assert {b.badge_id for b in detail.badges} >= {"first_lesson", "no_hint", "no_vietnamese"}
    home = await service.home(kiet.id)
    assert home.game.level == view.state.level
    text = await service.memory_for(await service.get_profile(kiet.id))
    assert "progress in the app" not in text or "level" in text


async def test_a_failed_grade_waits_and_regrading_rewards_once(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    grader.fail = True
    lesson_id = await lesson(service, clock, kiet.id)
    assert (await service.game.view(kiet.id)).ledger == ()  # no XP from a half grade
    grader.fail = False
    await service.regrade(lesson_id)
    first = (await service.game.view(kiet.id)).ledger
    assert first and all(r.lesson_id == lesson_id for r in first)
    await service.grader.grade(lesson_id)  # already evaluated: nothing happens
    assert len((await service.game.view(kiet.id)).ledger) == len(first)


async def test_backfill_rewards_old_lessons_once_and_gives_up_on_failed_ones(env):
    from tutor.learner.backfill import backfill_xp

    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    game, service.game = service.game, None  # lessons graded before the game existed
    service.grader.after = [step for step in service.grader.after if step != game.after_grade]
    done = await lesson(service, clock, kiet.id)
    grader.fail = True
    stuck = await lesson(service, clock, kiet.id)
    await service.grade_pending()  # second and last try
    service.game = game
    assert await backfill_xp(game, service.profiles, service.lessons) == 2
    ledger = (await game.view(kiet.id)).ledger
    assert {r.lesson_id for r in ledger} == {done, stuck}
    assert await backfill_xp(game, service.profiles, service.lessons) == 0


async def test_a_short_lesson_costs_xp_but_never_below_zero(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    await lesson(service, clock, kiet.id, turns=2, minutes=1)
    view = await service.game.view(kiet.id)
    assert [(r.reason, r.delta_requested, r.delta_applied) for r in view.ledger] == [
        ("abandoned", -10, 0)
    ]
    assert (view.state.level, view.state.xp, view.state.streak) == (1, 0, 0)


async def test_days_in_a_row_build_a_streak_and_missed_days_cost(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    for _ in range(3):
        await lesson(service, clock, kiet.id)
        clock[0] += timedelta(days=1)
    view = await service.game.view(kiet.id)
    assert view.state.streak == 3 and view.state.best_streak == 3
    assert any(b.badge_id == "streak_3" for b in view.badges)
    before = view.state
    clock[0] += timedelta(days=3)
    charged = await service.game.checkin(kiet.id)
    assert [a.change.reason for a in charged] == ["missed_day"] * 3
    assert await service.game.checkin(kiet.id) == ()  # same day again: nothing
    after = (await service.game.view(kiet.id)).state
    assert after.streak == 0 and after.level == before.level
    assert after.xp == max(0, before.xp + sum(a.applied for a in charged))
    assert all(a.change.delta == -max(10, round(0.1 * xp_needed(before.level))) for a in charged)


async def test_an_ungraded_lesson_yesterday_is_not_a_missed_day(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    await lesson(service, clock, kiet.id)  # day 1, graded
    clock[0] += timedelta(days=1)
    rec = service.recorder()  # day 2: recorded, grading not run yet (app quit)
    await rec.begin(kiet.id, None)
    for i in range(6):
        rec.learner_turn(f"Sentence {i}.", LearnerTurnStats("en", 30.0, 0.9, 1000))
    clock[0] += timedelta(minutes=5)
    service.grade_later = lambda *_a, **_k: None  # type: ignore[method-assign]
    await rec.finish()
    clock[0] += timedelta(days=1)  # day 3: opening the app
    assert await service.game.checkin(kiet.id) == ()
    assert (await service.game.view(kiet.id)).state.streak == 1
