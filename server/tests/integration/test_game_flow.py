"""Effort XP after graded lessons and when the app is opened, through the service and SQLite."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from tutor.fakes import FAKE_REPORT, FakeEvaluator
from tutor.learner.effort import GameState, migrate_level
from tutor.learner.recorder import LearnerTurnStats
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_game import SqliteGameRepository
from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository
from tutor.store.db import Database

STATION = "a2.speak.past_events"


@pytest.fixture
async def env():
    db = Database(None)
    await db.migrate()
    clock = [datetime(2026, 12, 1, 3, 0, tzinfo=UTC)]  # a Tuesday
    grader = FakeEvaluator(report={**FAKE_REPORT, "mission_done": True})
    service = LearnerService(
        SqliteProfileRepository(db),
        SqliteLessonRepository(db),
        lambda: clock[0],
        evaluator=grader,
        roadmap_repo=SqliteRoadmapRepository(db),
        game_repo=SqliteGameRepository(db),
    )
    service.game.badge_xp = False  # badge XP: test_badge_tiers.py
    yield service, clock, grader
    await service.aclose()
    db.close()


async def settle(service):
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)


async def talk(service, clock, profile_id, mission_id=None, turns=10, seconds=6.0, minutes=4.0):
    """One lesson of plain conversation; `seconds` is how long each learner turn lasts."""
    rec = service.recorder()
    await rec.begin(profile_id, mission_id)
    for i in range(turns):
        rec.teacher_turn("Tell me more.", interrupted=False)
        rec.learner_turn(f"I went to the shop {i}.", LearnerTurnStats("en", seconds, 0.9, 1000))
    clock[0] += timedelta(minutes=minutes)
    lesson_id = await rec.finish()
    await settle(service)
    return lesson_id


async def shadow(service, clock, profile_id, mission_id, rounds=6):
    """A reading-aloud mission in which every sentence is repeated word for word."""
    rec = service.recorder()
    await rec.begin(profile_id, mission_id)
    for _ in range(rounds):
        rec.teacher_turn("Say: I watched a movie.", interrupted=False)
        rec.learner_turn("I watched a movie", LearnerTurnStats("en", 2.0, 0.9, 900))
    clock[0] += timedelta(minutes=4)
    lesson_id = await rec.finish()
    await settle(service)
    return lesson_id


async def station(service, profile):
    return await service.roadmap.practice(profile, STATION, "free_talk")


async def ledger(service, profile_id):
    """(reason, asked, applied), oldest first."""
    rows = (await service.game.view(profile_id)).ledger
    return [(r.reason, r.delta_requested, r.delta_applied) for r in reversed(rows)]


async def test_talking_without_a_mission_earns_little_and_stops_at_the_daily_cap(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    first = await talk(service, clock, kiet.id, turns=6, seconds=20.0)  # two minutes of speech
    assert await ledger(service, kiet.id) == [("free_practice", 6, 6)]
    await talk(service, clock, kiet.id, turns=10, seconds=60.0)  # worth 30: 24 are left today
    await talk(service, clock, kiet.id, turns=10, seconds=60.0)  # the cap is reached: nothing
    assert await ledger(service, kiet.id) == [("free_practice", 6, 6), ("free_practice", 24, 24)]
    view = await service.game.view(kiet.id)
    assert (view.state.level, view.state.xp, view.state.total_xp) == (1, 30, 30)
    assert view.state.streak == 1 and view.xp_needed == 440  # a floor of the A1 bar
    detail = await service.lesson_detail(first)
    assert [r.reason for r in detail.xp] == ["free_practice"]
    assert "first_lesson" in {b.badge_id for b in detail.badges}
    clock[0] += timedelta(days=1)
    await talk(service, clock, kiet.id, turns=6, seconds=20.0)  # a new day, a new allowance
    assert (await ledger(service, kiet.id))[-1] == ("free_practice", 6, 6)
    assert (await service.game.view(kiet.id)).state.streak == 2


async def test_a_mission_pays_when_passed_and_costs_when_failed_or_abandoned(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    passed = await talk(service, clock, kiet.id, (await station(service, kiet)).id)
    assert await ledger(service, kiet.id) == [("mission_done", 70, 70)]
    judged = (await service.lesson_detail(passed)).lesson.report["mission"]
    assert judged["passed"] is True and judged["stake"] == 70
    # talked enough, in English, but the examiner did not see the goal reached: completed
    grader.report = {**grader.report, "mission_done": False}
    near = await station(service, kiet)
    await talk(service, clock, kiet.id, near.id)
    assert (await ledger(service, kiet.id))[-1] == ("mission_complete", 35, 35)
    assert (await service.roadmap._repo.find_mission(near.id)).status == "failed"  # try again
    await talk(service, clock, kiet.id, near.id)  # completed again: that share was paid
    assert len(await ledger(service, kiet.id)) == 2
    # five of the eight turns it asks for: not passed, and not completed either
    await talk(service, clock, kiet.id, (await station(service, kiet)).id, turns=5)
    assert (await ledger(service, kiet.id))[-1] == ("mission_failed", -21, -21)
    # two of the eight turns, then closed: it was given up
    left = await station(service, kiet)
    short = await talk(service, clock, kiet.id, left.id, turns=2)
    assert (await ledger(service, kiet.id))[-1] == ("mission_abandoned", -35, -35)
    detail = await service.lesson_detail(short)
    assert detail.lesson.status == "skipped" and detail.lesson.report["mission"]["abandoned"]
    assert (await service.roadmap._repo.find_mission(left.id)).status == "suggested"
    state = (await service.game.view(kiet.id)).state
    assert (state.level, state.xp, state.total_xp) == (1, 49, 49)
    # opened by mistake and closed at once, nothing said: it costs nothing
    await talk(service, clock, kiet.id, left.id, turns=0, minutes=0.2)
    assert len(await ledger(service, kiet.id)) == 4
    # given up a second time: like a failure, only the first time costs
    await talk(service, clock, kiet.id, left.id, turns=2)
    assert len(await ledger(service, kiet.id)) == 4
    # a loss never takes more than there is
    await talk(service, clock, kiet.id, (await station(service, kiet)).id, turns=2)
    await talk(service, clock, kiet.id, (await station(service, kiet)).id, turns=2)
    assert (await ledger(service, kiet.id))[-1] == ("mission_abandoned", -35, -14)
    assert (await service.game.view(kiet.id)).state.xp == 0


async def test_the_third_mission_of_one_type_in_a_day_pays_half(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    for _ in range(3):
        await talk(service, clock, kiet.id, (await station(service, kiet)).id)
    assert [row[1] for row in await ledger(service, kiet.id)] == [70, 70, 35]
    clock[0] += timedelta(days=1)
    await talk(service, clock, kiet.id, (await station(service, kiet)).id)
    assert (await ledger(service, kiet.id))[-1] == ("mission_done", 70, 70)  # a new day
    state = (await service.game.view(kiet.id)).state
    assert (state.level, state.xp) == (1, 245)  # a floor of the A1 bar is 440


async def test_all_three_missions_of_the_day_bring_a_bonus_once(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    drill, road, review = (await service.home(kiet.id)).suggestions
    await shadow(service, clock, kiet.id, drill.id)
    await talk(service, clock, kiet.id, road.id)
    assert [r[0] for r in await ledger(service, kiet.id)] == ["mission_excellent", "mission_done"]
    last = await talk(service, clock, kiet.id, review.id)
    assert await ledger(service, kiet.id) == [
        ("mission_excellent", 50, 50),  # every sentence word for word: 25% more than 40
        ("mission_done", 70, 70),
        ("mission_done", 70, 70),
        ("daily_set", 30, 30),
    ]
    assert [r.reason for r in (await service.lesson_detail(last)).xp] == [
        "mission_done",
        "daily_set",
    ]
    done = (await service.home(kiet.id)).suggestions
    assert [m.status for m in done] == ["done", "done", "done"]  # still shown, ticked off
    await talk(service, clock, kiet.id, (await station(service, kiet)).id)
    assert (await ledger(service, kiet.id))[-1] == ("mission_done", 35, 35)  # no second bonus


async def test_the_weekly_quest_pays_once_and_a_kept_week_costs_nothing(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult", commit_days=3)
    for day in range(3):  # three days, two missions a day, five minutes of speech a day
        for _ in range(2):
            mission = await station(service, kiet)
            await talk(service, clock, kiet.id, mission.id, seconds=15.0)
        quest = (await service.game.view(kiet.id)).quest
        assert quest.days == (day + 1, 3) and quest.done is (day == 2)
        clock[0] += timedelta(days=1)
    rows = await ledger(service, kiet.id)
    assert rows[-1] == ("weekly_quest", 200, 200) and len(rows) == 7
    await talk(service, clock, kiet.id, (await station(service, kiet)).id)
    assert [r[0] for r in await ledger(service, kiet.id)].count("weekly_quest") == 1
    clock[0] += timedelta(days=7)
    assert await service.game.checkin(kiet.id) == ()  # last week's quest was done


async def test_opening_the_app_closes_a_short_week_once(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")  # five days a week
    await talk(service, clock, kiet.id, (await station(service, kiet)).id)
    clock[0] += timedelta(days=7)
    assert await service.game.checkin(kiet.id) == ()  # the week they joined in is free
    await talk(service, clock, kiet.id, (await station(service, kiet)).id)  # one day of five
    before = (await service.game.view(kiet.id)).state
    assert (before.xp, before.streak) == (140, 1)
    clock[0] += timedelta(days=7)
    charged = await service.game.checkin(kiet.id)
    assert [(a.change.reason, a.change.delta, a.applied) for a in charged] == [
        ("missed_days", -160, -140),
        ("weekly_missed", -100, 0),
    ]
    assert await service.game.checkin(kiet.id) == ()  # the same week is never charged twice
    after = (await service.game.view(kiet.id)).state
    assert (after.level, after.xp, after.streak) == (1, 0, 0)


async def test_a_failed_grade_waits_and_regrading_rewards_once(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    grader.fail = True
    lesson_id = await talk(service, clock, kiet.id, (await station(service, kiet)).id)
    assert await ledger(service, kiet.id) == []  # no XP from a half grade
    grader.fail = False
    await service.regrade(lesson_id)
    await settle(service)
    assert await ledger(service, kiet.id) == [("mission_done", 70, 70)]
    await service.grader.grade(lesson_id)  # already evaluated: nothing happens
    assert len(await ledger(service, kiet.id)) == 1


async def test_backfill_rewards_old_lessons_once_with_their_mission(env):
    from tutor.learner.backfill import backfill_xp

    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    game, service.game = service.game, None  # lessons graded while the game was not running
    service.grader.after = [step for step in service.grader.after if step != game.after_grade]
    free = await talk(service, clock, kiet.id, turns=6, seconds=20.0)
    with_mission = await talk(service, clock, kiet.id, (await station(service, kiet)).id)
    service.game = game
    assert await backfill_xp(game, service.profiles, service.lessons) == 2
    rows = (await game.view(kiet.id)).ledger
    assert {(r.lesson_id, r.reason) for r in rows} == {
        (free, "free_practice"),
        (with_mission, "mission_done"),
    }
    assert await backfill_xp(game, service.profiles, service.lessons) == 0


async def test_xp_from_the_old_level_curve_is_moved_to_the_new_one_once(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    old = GameState(level=3, xp=50)  # under the old bars of 100 and 140: 290 XP in all
    await service.game._repo.commit(kiet.id, old, (), (), None, clock[0].isoformat())
    await service.game.startup()
    state = (await service.game.view(kiet.id)).state
    assert state.total_xp == 290 and state.realm == 0
    assert (state.level, state.xp) == migrate_level(290, 0) == (1, 290)
    assert await ledger(service, kiet.id) == [("migrated", 0, 0)]
    await service.game.startup()
    assert len(await ledger(service, kiet.id)) == 1


async def test_a_mission_already_played_pays_nothing_when_started_again(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    mission = await station(service, kiet)
    await talk(service, clock, kiet.id, mission.id)
    replay = await talk(service, clock, kiet.id, mission.id)  # the same id, sent again
    assert (await service.lesson_detail(replay)).lesson.mission_id is None
    assert [r[0] for r in await ledger(service, kiet.id)] == ["mission_done", "free_practice"]


async def test_two_lessons_cannot_both_take_one_mission(env):
    service, _, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    mission = await station(service, kiet)
    first, second = service.recorder(), service.recorder()
    a, b = await asyncio.gather(first.begin(kiet.id, mission.id), second.begin(kiet.id, mission.id))
    assert sorted(x.mission_text is not None for x in (a, b)) == [False, True]
    await first.finish()
    await second.finish()


async def test_last_week_is_closed_only_once_its_lessons_are_graded(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    clock[0] += timedelta(days=7)  # past the week they joined in
    grader.fail = True  # Claude is down on Sunday
    await talk(service, clock, kiet.id, (await station(service, kiet)).id)
    clock[0] += timedelta(days=7)
    assert await service.game.checkin(kiet.id) == ()  # one try is left: wait for it
    grader.fail = False
    await service.grade_pending()
    await settle(service)
    charged = await service.game.checkin(kiet.id)
    assert [a.change.reason for a in charged] == ["missed_days", "weekly_missed"]
    assert charged[0].change.delta == -40 * 4  # the graded lesson's day was a day of practice


async def test_a_week_rewarded_under_the_old_rules_counts_as_practice(env):
    from tutor.learner.effort import AppliedXp, XpChange

    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    clock[0] += timedelta(days=7)
    for day in range(5):  # five lessons rewarded by the old game
        lesson_id = await talk(service, clock, kiet.id, turns=0, minutes=0.1)
        old = AppliedXp(XpChange("lesson_done", 20), 20, 1, 20 * (day + 1))
        state = (await service.game.view(kiet.id)).state
        at = clock[0].isoformat()
        await service.game._repo.commit(kiet.id, state, (old,), (), lesson_id, at)
        clock[0] += timedelta(days=1)
    clock[0] += timedelta(days=3)
    charged = await service.game.checkin(kiet.id)
    # all five days were days of practice; only the weekly quest (new rules) was not met
    assert [a.change.reason for a in charged] == ["weekly_missed"]


# ---------- trying a failed mission again (decided 2026-12-03) ----------
async def test_a_failed_mission_can_be_tried_once_more_and_pays_once(env):
    from tutor.learner.missions import can_retry

    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    mission = await station(service, kiet)
    find = service.roadmap._repo.find_mission
    await talk(service, clock, kiet.id, mission.id, turns=5)  # eight turns are asked
    failed = await find(mission.id)
    assert (failed.status, failed.tries) == ("failed", 1) and can_retry(failed)

    retry = await talk(service, clock, kiet.id, mission.id)  # the same mission, once more
    done = await find(mission.id)
    assert (done.status, done.tries, done.lesson_id) == ("done", 1, retry)
    # the failed try stays lost, the pass pays the mission once: 70 - 21 in all, never more
    assert await ledger(service, kiet.id) == [("mission_failed", -21, 0), ("mission_done", 70, 70)]
    assert (await service.lesson_detail(retry)).lesson.report["mission"]["passed"] is True

    await talk(service, clock, kiet.id, mission.id)  # done: a third time is a plain lesson
    assert [r[0] for r in await ledger(service, kiet.id)][2:] == ["free_practice"]


async def test_a_failed_mission_can_be_tried_again_and_again_and_only_the_first_failure_costs(env):
    # decided 2026-12-03 (changed the same evening): tries are not counted any more, only time
    # (learner/mission_time.py); only the first failure costs XP, a pass still pays once
    from tutor.learner.missions import can_retry

    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    first = await talk(service, clock, kiet.id, (await station(service, kiet)).id)  # 70 to lose
    assert first
    mission = await station(service, kiet)
    for _ in range(4):
        await talk(service, clock, kiet.id, mission.id, turns=5)  # eight turns are asked
    again = await service.roadmap._repo.find_mission(mission.id)
    assert (again.status, again.tries) == ("failed", 4) and can_retry(again)
    failures = [r[:2] for r in await ledger(service, kiet.id) if r[0] == "mission_failed"]
    assert failures == [("mission_failed", -21)]  # once, however often it was tried
    passed = await talk(service, clock, kiet.id, mission.id)
    assert (await service.roadmap._repo.find_mission(mission.id)).status == "done"
    assert (await service.lesson_detail(passed)).lesson.report["mission"]["passed"] is True


async def test_the_next_start_never_charges_a_second_try_again(env):
    # a second try writes no XP line; the backfill at the next start must not read that as
    # "never counted" and charge the failure or the giving-up once more
    from tutor.learner.backfill import backfill_xp

    service, clock, _ = env
    for name, turns, cost in (("Kiet", 2, "mission_abandoned"), ("Lan", 5, "mission_failed")):
        learner = await service.create_profile(name, "adult")
        await talk(service, clock, learner.id, (await station(service, learner)).id)  # 70
        mission = await station(service, learner)
        for _ in range(2):  # given up twice (Kiet), failed twice (Lan): eight turns are asked
            await talk(service, clock, learner.id, mission.id, turns=turns)
        costs = [r for r in await ledger(service, learner.id) if r[1] < 0]
        assert [r[0] for r in costs] == [cost]
        await backfill_xp(service.game, service.profiles, service.lessons)
        assert [r for r in await ledger(service, learner.id) if r[1] < 0] == costs


async def test_a_mission_given_up_while_the_grader_was_down_still_costs_once(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await talk(service, clock, kiet.id, (await station(service, kiet)).id)  # 70 to lose
    mission = await station(service, kiet)
    grader.fail = True
    # three of the eight turns asked: enough to be sent to the grader, too few to be a try
    lesson_id = await talk(service, clock, kiet.id, mission.id, turns=3)
    assert [r for r in await ledger(service, kiet.id) if r[1] < 0] == []  # not graded yet
    grader.fail = False
    await service.regrade(lesson_id)
    await settle(service)
    assert [r[:2] for r in await ledger(service, kiet.id) if r[1] < 0] == [
        ("mission_abandoned", -35)
    ]


async def test_a_mission_of_the_day_is_tried_again_on_its_day_only(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await talk(service, clock, kiet.id)  # a first lesson: from now on the day has missions
    drill = (await service.home(kiet.id)).suggestions[1]
    grader.report = {**grader.report, "mission_done": False}
    await talk(service, clock, kiet.id, drill.id)
    today = {m.id: m for m in (await service.home(kiet.id)).suggestions}
    assert (today[drill.id].status, today[drill.id].tries) == ("failed", 1)
    clock[0] += timedelta(days=1)
    rec = service.recorder()
    info = await rec.begin(kiet.id, drill.id)  # yesterday's: no longer open
    assert info.mission_text is None
    await rec.finish()
    await settle(service)


def test_an_exam_that_failed_gets_no_extra_try_from_this_rule():
    from dataclasses import replace

    from tutor.learner.missions import Mission, can_retry

    plain = Mission("m1", "p1", "free_talk", "Talk", "Nói", "2026-12-01", status="failed", tries=1)
    assert can_retry(plain)
    for change in ({"kind": "checkpoint"}, {"kind": "breakthrough"}, {"source": "exam"}):
        assert not can_retry(replace(plain, **change))
    assert not can_retry(replace(plain, tries=0))  # failed before tries were counted: closed
    assert can_retry(replace(plain, tries=7))  # no limit on how often (only on time)
    assert not can_retry(replace(plain, status="suggested"))


# ---------- the home page: the XP book, the day's XP, the last days ----------
async def test_home_carries_the_newest_ledger_lines_the_days_xp_and_two_weeks(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    for _ in range(3):
        await talk(service, clock, kiet.id, (await station(service, kiet)).id)
    for _ in range(4):  # five of the eight turns each asks for: failed
        await talk(service, clock, kiet.id, (await station(service, kiet)).id, turns=5)
    home = await service.home(kiet.id)
    assert len(home.ledger) == 5 and home.ledger_more  # 7 lines: 5 shown, older ones waiting
    assert home.ledger[0].reason == "mission_failed"  # newest first
    assert home.day_xp == 70 + 70 + 35  # the third of a kind in a day pays half
    assert len(home.progress) == 14 and home.progress[-1].day.isoformat() == "2026-12-01"
    today = home.progress[-1]
    assert (today.gained, today.lost) == (175, 84)
    assert all((d.gained, d.lost) == (0, 0) for d in home.progress[:-1])
    assert all(d.level is None for d in home.progress)  # no competency book in this setup

    clock[0] += timedelta(days=1)
    tomorrow = await service.home(kiet.id)
    assert tomorrow.day_xp == 0 and tomorrow.progress[-2].gained == 175
    few = await service.create_profile("Lan", "adult")
    empty = await service.home(few.id)
    assert empty.ledger == () and not empty.ledger_more and empty.day_xp == 0


async def test_badges_pay_their_xp_once_and_show_how_far_the_next_tier_is(env):
    service, clock, _ = env
    service.game.badge_xp = True
    kiet = await service.create_profile("Kiet", "adult")
    await talk(service, clock, kiet.id, turns=6, seconds=20.0)
    rows = (await service.game.view(kiet.id)).ledger
    paid = sorted((r.detail, r.delta_applied) for r in rows if r.reason == "badge")
    assert ("Buổi học đầu tiên", 20) in paid and ("Toàn tiếng Anh", 20) in paid
    clock[0] += timedelta(hours=1)
    await talk(service, clock, kiet.id, turns=6, seconds=20.0)
    again = [r for r in (await service.game.view(kiet.id)).ledger if r.reason == "badge"]
    assert len(again) == len(paid)  # nothing new, nothing paid twice
    view = await service.game.view(kiet.id)
    assert view.facts["lessons"] == 2 and view.facts["all_english"] == 2
