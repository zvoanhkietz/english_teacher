"""Who may talk with Emma live (learner/access.py): a course first, then the placement test,
then missions and free talk, the free talk within its daily time."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from tutor.errors import ValidationFailed
from tutor.fakes import FakeEvaluator
from tutor.learner import free_talk as ft
from tutor.learner import mission_time as mt
from tutor.learner.access import FREE_TALK_USED_UP, MISSIONS_USED_UP, NEEDS_PLACEMENT, NO_COURSE
from tutor.learner.effort import mission_kind
from tutor.learner.recorder import LearnerTurnStats
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_competency import SqliteCompetencyRepository
from tutor.learner.sqlite_game import SqliteGameRepository
from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository
from tutor.learner.sqlite_wallet import SqliteWalletRepository
from tutor.store.db import Database


@pytest.fixture
async def env():
    db = Database(None)
    await db.migrate()
    clock = [datetime(2026, 12, 1, 3, 0, tzinfo=UTC)]
    service = LearnerService(
        SqliteProfileRepository(db),
        SqliteLessonRepository(db),
        lambda: clock[0],
        evaluator=FakeEvaluator(),
        roadmap_repo=SqliteRoadmapRepository(db),
        game_repo=SqliteGameRepository(db),
        competency_repo=SqliteCompetencyRepository(db),
        wallet_repo=SqliteWalletRepository(db),
    )
    yield service, clock
    await service.aclose()
    db.close()


async def talk(service, clock, profile_id, mission_id=None, minutes=5.0, turns=8):
    rec = service.recorder()
    await rec.begin(profile_id, mission_id)
    for i in range(turns):
        rec.teacher_turn("Tell me more.", interrupted=False)
        rec.learner_turn(f"I went to the shop {i}.", LearnerTurnStats("en", 6.0, 0.9, 1000))
    clock[0] += timedelta(minutes=minutes)
    await rec.finish()
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)


async def enrolled_and_placed(service, clock, goal="A2", months=1):
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, goal, months, 5)
    exam = await service.exams.open(kiet, "placement")
    await talk(service, clock, kiet.id, exam.id)
    return kiet


async def test_a_new_learner_enrols_then_takes_the_placement_test_then_everything_opens(env):
    service, clock = env
    access = service.access
    kiet = await service.create_profile("Kiet", "adult")
    assert await access.stage(kiet) == "enroll"
    assert (await access.admit(kiet, None)).refusal == NO_COURSE
    assert (await access.admit(kiet, None)).message_vi.startswith("Bạn cần đăng ký khoá học")

    await service.courses.start(kiet, "A2", 1, 5)
    assert await access.stage(kiet) == "placement"
    assert (await access.admit(kiet, None)).refusal == NEEDS_PLACEMENT  # no free talk yet
    exam = await service.exams.open(kiet, "placement")
    placement = await access.admit(kiet, exam.id)
    assert placement.refusal is None and placement.limit_s is None  # an exam has no time limit

    await talk(service, clock, kiet.id, exam.id)
    assert await access.stage(kiet) == "open"
    chat = await access.admit(kiet, None)
    assert chat.refusal is None and chat.limit_s == ft.DAILY_MIN * 60


async def test_a_mission_waits_for_the_placement_test_too(env):
    service, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "A2", 1, 5)
    mission = (await service.home(kiet.id)).suggestions[0]
    assert (await service.access.admit(kiet, mission.id)).refusal == NEEDS_PLACEMENT


async def test_three_hours_a_day_in_as_many_chats_as_wanted_and_more_can_be_bought(env):
    service, clock = env
    access = service.access
    kiet = await enrolled_and_placed(service, clock)
    # one chat may use the whole day: no limit of its own, nor on how many chats
    assert (await access.admit(kiet, None)).limit_s == ft.DAILY_MIN * 60
    for _ in range(10):
        await talk(service, clock, kiet.id, minutes=10)
    day = await access.free_talk_day(kiet.id)
    assert day.left_s == pytest.approx((ft.DAILY_MIN - 100) * 60, abs=60)
    assert (await access.admit(kiet, None)).limit_s == pytest.approx(day.left_s, abs=1)
    await talk(service, clock, kiet.id, minutes=80)
    used_up = await access.admit(kiet, None)
    assert used_up.refusal == FREE_TALK_USED_UP and "3 tiếng" in used_up.message_vi

    # missions never count against it
    mission = (await service.home(kiet.id)).suggestions[0]
    assert (await access.admit(kiet, mission.id)).refusal is None

    balance = await service.courses.balance(kiet.id)
    bought = await access.buy_free_talk(kiet)
    assert bought.left_s == pytest.approx(ft.EXTRA_MIN * 60, abs=60)
    assert await service.courses.balance(kiet.id) == balance - ft.EXTRA_PRICE
    events = await service.courses.wallet_events(kiet.id)
    assert (events[0].kind, events[0].amount) == ("free_talk", -ft.EXTRA_PRICE)
    assert (await access.admit(kiet, None)).limit_s == pytest.approx(bought.left_s, abs=1)

    clock[0] += timedelta(days=1)  # a new day: three hours again, the purchase was for today
    fresh = await access.free_talk_day(kiet.id)
    assert (fresh.left_s, fresh.used_s) == (ft.DAILY_MIN * 60, 0)


async def test_free_talk_cannot_be_bought_before_it_is_open_or_without_credit(env):
    service, clock = env
    newcomer = await service.create_profile("An", "adult")
    with pytest.raises(ValidationFailed):
        await service.access.buy_free_talk(newcomer)
    kiet = await enrolled_and_placed(service, clock, "C1", 9)  # leaves little in the wallet
    balance = await service.courses.balance(kiet.id)
    assert 0 < balance < 1000
    for _ in range(balance // ft.EXTRA_PRICE):
        await service.access.buy_free_talk(kiet)
    with pytest.raises(ValidationFailed):
        await service.access.buy_free_talk(kiet)  # the wallet is empty


async def test_the_home_page_says_what_the_learner_may_do(env):
    service, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    home = await service.home(kiet.id)
    assert home.access is not None and home.access.stage == "enroll"
    assert home.access.free_talk.left_s == ft.DAILY_MIN * 60


# ---------- missions: as often as wanted, each try timed, 8 hours a day (2026-12-03) ----------
def test_a_try_is_timed_by_the_missions_size_within_the_days_hours():
    assert mt.try_limit_s("drill") == 10 * 60
    assert mt.try_limit_s("standard") == 20 * 60
    assert mt.try_limit_s("long") == 25 * 60
    assert mt.try_limit_s("something new") == mt.DEFAULT_MAX_MIN * 60
    fresh = mt.MissionDay(0)
    assert fresh.can_start and fresh.lesson_limit_s("long") == 25 * 60
    late = mt.MissionDay(mt.DAILY_MIN * 60 - 300)  # five minutes of the day left
    assert late.lesson_limit_s("long") == 300
    assert not mt.MissionDay(mt.DAILY_MIN * 60 - 30).can_start


async def test_missions_stop_after_eight_hours_a_day_and_exams_never_count(env):
    service, clock = env
    access = service.access
    kiet = await enrolled_and_placed(service, clock)  # the placement test: an exam, not counted
    missions = (await service.home(kiet.id)).suggestions
    first = missions[0]
    kind = mission_kind(first.type, first.kind)
    assert (await access.admit(kiet, first.id)).limit_s == mt.try_limit_s(kind)
    assert (await access.mission_day(kiet.id)).used_s == 0
    for m in missions[:3]:
        await talk(service, clock, kiet.id, m.id, minutes=160)
    used_up = await access.admit(kiet, first.id)
    assert used_up.refusal == MISSIONS_USED_UP and "8 tiếng" in used_up.message_vi
    # free talk is its own time
    assert (await access.admit(kiet, None)).refusal is None
    clock[0] += timedelta(days=1)
    assert (await access.admit(kiet, first.id)).refusal is None
