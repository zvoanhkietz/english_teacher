"""Who may talk with Emma live (learner/access.py): a course first, then the placement test,
then missions and free talk, the free talk within its daily time."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from tutor.errors import ValidationFailed
from tutor.fakes import FakeEvaluator
from tutor.learner import free_talk as ft
from tutor.learner.access import FREE_TALK_USED_UP, NEEDS_PLACEMENT, NO_COURSE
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
    assert chat.refusal is None and chat.limit_s == ft.LESSON_MAX_MIN * 60


async def test_a_mission_waits_for_the_placement_test_too(env):
    service, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "A2", 1, 5)
    mission = (await service.home(kiet.id)).suggestions[0]
    assert (await service.access.admit(kiet, mission.id)).refusal == NEEDS_PLACEMENT


async def test_three_chats_a_day_of_thirty_minutes_and_one_more_can_be_bought(env):
    service, clock = env
    access = service.access
    kiet = await enrolled_and_placed(service, clock)
    assert (await access.admit(kiet, None)).limit_s == ft.LESSON_MAX_MIN * 60
    await talk(service, clock, kiet.id, minutes=30)
    await talk(service, clock, kiet.id, minutes=1)  # a dropped connection: no chat used up
    await talk(service, clock, kiet.id, minutes=20)
    day = await access.free_talk_day(kiet.id)
    assert (day.chats_used, day.chats_left) == (2, 1)
    assert (await access.admit(kiet, None)).limit_s == ft.LESSON_MAX_MIN * 60
    await talk(service, clock, kiet.id, minutes=10)
    used_up = await access.admit(kiet, None)
    assert used_up.refusal == FREE_TALK_USED_UP and "Mua thêm 1 lần" in used_up.message_vi

    # missions never count against it
    mission = (await service.home(kiet.id)).suggestions[0]
    assert (await access.admit(kiet, mission.id)).refusal is None

    balance = await service.courses.balance(kiet.id)
    bought = await access.buy_free_talk(kiet)
    assert bought.chats_left == ft.EXTRA_CHATS
    assert await service.courses.balance(kiet.id) == balance - ft.EXTRA_PRICE
    events = await service.courses.wallet_events(kiet.id)
    assert (events[0].kind, events[0].amount) == ("free_talk", -ft.EXTRA_PRICE)
    assert (await access.admit(kiet, None)).limit_s == ft.LESSON_MAX_MIN * 60

    clock[0] += timedelta(days=1)  # a new day: the day's chats again, the purchase was for today
    fresh = await access.free_talk_day(kiet.id)
    assert (fresh.chats_left, fresh.used_s) == (ft.DAILY_CHATS, 0)


async def test_many_short_chats_never_add_up_to_more_than_the_days_minutes(env):
    service, clock = env
    kiet = await enrolled_and_placed(service, clock)
    for _ in range(46):  # 87.4 of the 90 minutes
        await talk(service, clock, kiet.id, minutes=1.9, turns=1)  # each too short to count
    day = await service.access.free_talk_day(kiet.id)
    assert day.chats_left == ft.DAILY_CHATS and day.left_s < 5 * 60
    assert (await service.access.admit(kiet, None)).limit_s == pytest.approx(day.left_s, abs=1)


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
    assert home.access.free_talk.chats_left == ft.DAILY_CHATS
