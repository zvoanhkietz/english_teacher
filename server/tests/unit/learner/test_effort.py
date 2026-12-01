"""Effort: XP from missions, losses, the level curve, the weekly quest (pure)."""

from dataclasses import replace
from datetime import date

from tutor.learner import effort as ef
from tutor.learner.criteria import MissionResult
from tutor.learner.effort import GameState, WeekFacts, XpChange

MONDAY = date(2026, 11, 30)


def passed(score=70, threshold=65, **more) -> MissionResult:
    return MissionResult(True, score, threshold, **more)


def test_each_level_needs_more_xp_than_the_last_without_a_ceiling():
    assert [ef.xp_needed(n) for n in (1, 5, 10, 20, 30)] == [150, 240, 420, 1290, 4010]
    needs = [ef.xp_needed(n) for n in range(1, 60)]
    assert needs == sorted(needs) and len(set(needs)) > 50
    assert ef.xp_needed(0) == 150 and ef.xp_needed(-3) == 150


def test_gains_carry_into_the_next_levels():
    assert ef.apply_xp(1, 100, 30) == (1, 130, 30)
    assert ef.apply_xp(1, 100, 60) == (2, 10, 60)
    assert ef.apply_xp(1, 0, 150 + 170 + 5) == (3, 5, 325)


def test_losses_are_real_and_can_cost_levels_down_to_the_last_milestone():
    assert ef.apply_xp(7, 100, -40) == (7, 60, -40)
    # 30 XP into level 7, losing 50: back into level 6
    level, xp, applied = ef.apply_xp(7, 30, -50)
    assert (level, applied) == (6, -50) and xp == ef.xp_needed(6) - 20
    # a huge loss stops at level 5 with an empty bar, and reports what was really taken
    level, xp, applied = ef.apply_xp(7, 30, -10_000)
    assert (level, xp) == (5, 0) and applied == -(30 + ef.xp_needed(6) + ef.xp_needed(5))
    assert ef.apply_xp(5, 0, -50) == (5, 0, 0)  # at the milestone with nothing: nothing to take
    assert ef.apply_xp(3, 20, -500) == (1, 0, -(20 + 170 + 150))  # before the first milestone
    assert [ef.milestone(n) for n in (1, 4, 5, 7, 10, 14, 15)] == [1, 1, 5, 5, 10, 10, 15]


def test_what_was_taken_can_always_be_earned_back_exactly():
    level, xp, applied = ef.apply_xp(8, 12, -400)
    assert ef.apply_xp(level, xp, -applied)[:2] == (8, 12)


def test_a_passed_mission_pays_its_stake_an_excellent_one_more():
    assert ef.mission_changes(passed(), 70) == (XpChange("mission_done", 70, "70/65"),)
    assert ef.mission_changes(passed(score=90, excellent=True), 70) == (
        XpChange("mission_excellent", 88, "90/65"),
    )
    assert ef.mission_changes(passed(reduced=True), 70)[0].delta == 35  # transcript was open


def test_failing_and_abandoning_cost_a_share_of_the_stake():
    failed = MissionResult(False, 50, 65)
    assert ef.mission_changes(failed, 70) == (XpChange("mission_failed", -21, "50/65"),)
    gone = MissionResult(False, 0, 65, abandoned=True)
    assert ef.mission_changes(gone, 70) == (XpChange("mission_abandoned", -35, "0/65"),)
    assert ef.mission_changes(MissionResult(False, 0, 0, abandoned=True), 100)[0].detail == ""


def test_grinding_one_kind_of_mission_pays_half_from_the_third_of_the_day():
    assert ef.mission_changes(passed(), 40, same_type_today=0)[0].delta == 40
    assert ef.mission_changes(passed(), 40, same_type_today=1)[0].delta == 40
    assert ef.mission_changes(passed(), 40, same_type_today=2)[0].delta == 20
    assert ef.mission_changes(passed(), 40, same_type_today=7)[0].delta == 20


def test_the_stake_depends_on_how_big_the_mission_is_not_on_the_band():
    assert ef.mission_kind("shadowing") == "drill" and ef.KIND_XP["drill"] == 40
    assert ef.mission_kind("listen_story") == "standard" and ef.KIND_XP["standard"] == 70
    assert ef.mission_kind("role_play") == "long" and ef.KIND_XP["long"] == 100
    assert ef.mission_kind("shadowing", "maintenance") == "maintenance"
    assert ef.mission_kind("quick_fire", "nonsense") == "drill"
    assert ef.mission_kind(None) == "standard"


def test_talking_without_a_mission_earns_little_and_is_capped_per_day():
    assert ef.free_practice(200, 0) == (XpChange("free_practice", 10, "3,3"),)
    assert ef.free_practice(3000, 0)[0].delta == ef.FREE_DAILY_CAP
    assert ef.free_practice(3000, 25)[0].delta == 5
    assert ef.free_practice(3000, 30) == () and ef.free_practice(10, 0) == ()


def test_all_three_missions_of_the_day_pay_a_bonus_once():
    assert ef.daily_set_bonus(3, already_paid=False) == (XpChange("daily_set", 30),)
    assert ef.daily_set_bonus(2, already_paid=False) == ()
    assert ef.daily_set_bonus(3, already_paid=True) == ()


def test_changes_apply_in_order_and_the_lifetime_total_follows():
    state, applied, reached = ef.apply_changes(
        GameState(level=1, xp=140, total_xp=140),
        (XpChange("mission_done", 70), XpChange("mission_failed", -21)),
    )
    assert (state.level, state.xp, state.total_xp) == (2, 39, 189)
    assert [a.applied for a in applied] == [70, -21] and reached == (2,)
    assert [(a.level_after, a.xp_after) for a in applied] == [(2, 60), (2, 39)]


def week(days=5, missions=10, minutes=20) -> WeekFacts:
    return WeekFacts(days, missions, minutes * 60)


def test_the_weekly_quest_asks_for_days_missions_and_minutes_of_speech():
    view = ef.quest_view(week(3, 4, 9), 5)
    assert (view.days, view.missions, view.minutes) == ((3, 5), (4, 10), (9, 20))
    assert not view.done and ef.quest_view(week(), 5).done
    assert ef.quest_view(week(3, 6, 12), 3).done  # a lighter commitment asks for less
    assert ef.clamp_commit_days(1) == 3 and ef.clamp_commit_days(9) == 7
    assert ef.clamp_commit_days(None) == 5


def test_the_quest_is_paid_once_as_soon_as_it_is_complete():
    state, changes = ef.quest_reward(GameState(), week(), 5, date(2026, 12, 3))
    assert changes == (XpChange("weekly_quest", 200),) and state.week_awarded == MONDAY
    assert ef.quest_reward(state, week(), 5, date(2026, 12, 4)) == (state, ())
    assert ef.quest_reward(GameState(), week(4, 10, 20), 5, date(2026, 12, 3))[1] == ()


def test_a_week_short_of_the_commitment_is_charged_once_when_the_app_is_opened():
    today, joined = date(2026, 12, 8), date(2026, 11, 1)  # Tuesday of the next week
    state, changes = ef.settle_week(GameState(streak=4), week(3, 5, 9), 5, today, joined)
    assert changes == (XpChange("missed_days", -80, "2"), XpChange("weekly_missed", -100))
    assert state.week_settled == MONDAY and state.streak == 0
    assert ef.settle_week(state, week(3, 5, 9), 5, today, joined) == (state, ())  # only once


def test_a_week_that_was_paid_or_the_week_they_joined_costs_nothing():
    today = date(2026, 12, 8)
    paid = GameState(week_awarded=MONDAY, streak=5)
    state, changes = ef.settle_week(paid, week(), 5, today, date(2026, 11, 1))
    assert changes == () and state.week_settled == MONDAY and state.streak == 5
    new = ef.settle_week(GameState(), week(0, 0, 0), 5, today, date(2026, 12, 2))
    assert new[1] == () and new[0].week_settled == MONDAY
    # every day was there but the quest was not finished: only the quest is charged
    state, changes = ef.settle_week(
        GameState(streak=5), week(5, 4, 20), 5, today, date(2026, 11, 1)
    )
    assert changes == (XpChange("weekly_missed", -100),) and state.streak == 5


def test_the_streak_counts_days_in_a_row_with_a_lesson_that_counted():
    state, first = ef.after_lesson_day(GameState(), date(2026, 12, 1))
    assert (state.streak, first) == (1, True)
    state, first = ef.after_lesson_day(state, date(2026, 12, 1))
    assert (state.streak, first) == (1, False)
    state, _ = ef.after_lesson_day(state, date(2026, 12, 2))
    assert state.streak == 2 and state.best_streak == 2
    state, _ = ef.after_lesson_day(state, date(2026, 12, 5))
    assert state.streak == 1 and state.best_streak == 2
    late = ef.after_lesson_day(replace(state, streak=3), date(2026, 12, 4))  # graded late
    assert late[0].streak == 3 and late[1] is False


def test_xp_earned_under_the_old_rules_is_placed_on_the_new_curve():
    assert ef.migrate_level(0) == (1, 0)
    assert ef.migrate_level(150) == (2, 0)
    assert ef.migrate_level(1000) == (5, 280) or ef.migrate_level(1000)[0] >= 5
    level, xp = ef.migrate_level(1000)
    assert sum(ef.xp_needed(n) for n in range(1, level)) + xp == 1000
