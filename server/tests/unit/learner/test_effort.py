"""Effort: XP from missions, losses, the band bars, the daily cap, the weekly quest (pure)."""

from dataclasses import replace
from datetime import date

from tutor.learner import effort as ef
from tutor.learner.criteria import MissionResult
from tutor.learner.effort import GameState, WeekFacts, XpChange

MONDAY = date(2026, 11, 30)


def passed(score=70, threshold=65, **more) -> MissionResult:
    return MissionResult(True, score, threshold, **more)


def test_each_band_has_its_own_bar_of_ten_floors():
    assert [ef.realm_xp(r) for r in range(5)] == [4_400, 6_600, 8_800, 11_000, 13_200]
    assert ef.realm_xp(None) == 4_400 and ef.realm_xp(9) == 13_200  # C2 keeps C1's bar
    assert [ef.xp_needed(r) for r in (0, 2, 4)] == [440, 880, 1_320]
    assert ef.bar(3, 20, 0) == 900 and ef.floor_of(900, 0) == (3, 20)
    assert ef.floor_of(4_400, 0) == (10, 440)  # a full bar is the top floor, full


def test_gains_climb_the_floors_and_stop_at_a_full_bar():
    assert ef.apply_xp(1, 100, 30, 0) == (1, 130, 30)
    assert ef.apply_xp(1, 400, 60, 0) == (2, 20, 60)
    assert ef.is_full(GameState(level=10, xp=440, realm=0))
    assert not ef.is_full(GameState(level=10, xp=439, realm=0))


def test_a_full_bar_keeps_a_reserve_so_missions_still_pay_while_the_skills_catch_up():
    assert [ef.bar_cap(r) for r in (0, 1, 4)] == [5_720, 8_580, 17_160]  # full + 30%
    # past full the floor stays the top one; the XP is held as the reserve
    assert ef.apply_xp(10, 400, 100, 0) == (10, 500, 100)
    full_plus = GameState(level=10, xp=500, realm=0)
    assert ef.is_full(full_plus) and ef.reserve(full_plus) == 60
    assert ef.reserve(GameState(level=10, xp=440, realm=0)) == 0
    assert ef.reserve(GameState(level=3, xp=20, realm=0)) == 0
    # the reserve has a lid too: only what fits is applied
    assert ef.apply_xp(10, 1_700, 100, 0) == (10, 1_760, 60)
    assert ef.apply_xp(10, 1_760, 70, 0) == (10, 1_760, 0)
    # a loss is taken from the reserve first: a failed breakthrough (30% of the bar) leaves a
    # learner with a full reserve at exactly a full bar
    lost = round(ef.realm_xp(0) * ef.BREAKTHROUGH_FAIL_SHARE)
    assert ef.apply_xp(10, 1_760, -lost, 0) == (10, 440, -lost)


def test_losses_lower_the_floor_but_never_the_band():
    assert ef.apply_xp(3, 20, -500, 0) == (1, 400, -500)
    assert ef.apply_xp(1, 100, -500, 0) == (1, 0, -100)  # reports what was really taken
    assert ef.apply_xp(1, 0, -50, 2) == (1, 0, 0)


def test_what_was_taken_can_always_be_earned_back_exactly():
    level, xp, applied = ef.apply_xp(8, 12, -400, 2)
    assert ef.apply_xp(level, xp, -applied, 2)[:2] == (8, 12)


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


def test_a_completed_mission_pays_half_once_and_never_costs():
    near = MissionResult(False, 50, 66, complete=True)
    assert ef.mission_changes(near, 70) == (XpChange("mission_complete", 35, "50/66"),)
    assert ef.mission_changes(near, 70, retry=True) == (XpChange("mission_complete", 35, "50/66"),)
    assert ef.mission_changes(near, 70, completed_before=True) == ()  # that share was paid
    assert "mission_complete" in ef.CAPPED_REASONS  # it counts toward the day's XP


def test_giving_up_costs_once_and_rounds_emma_skipped_cost_nothing():
    gone = MissionResult(False, 0, 65, abandoned=True)
    assert ef.mission_changes(gone, 70) == (XpChange("mission_abandoned", -35, "0/65"),)
    assert ef.mission_changes(gone, 70, retry=True) == ()
    void = MissionResult(False, 70, 60, void=True)
    assert ef.mission_changes(void, 40) == () and ef.mission_changes(void, 40, retry=True) == ()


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
        GameState(level=1, xp=420, realm=0, total_xp=420),
        (XpChange("mission_done", 70), XpChange("mission_failed", -21)),
    )
    assert (state.level, state.xp, state.total_xp) == (2, 29, 469)
    assert [a.applied for a in applied] == [70, -21] and reached == (2,)
    assert [(a.level_after, a.xp_after) for a in applied] == [(2, 50), (2, 29)]


def test_a_days_xp_counts_in_full_to_250_at_half_to_400_then_not_at_all():
    done = XpChange("mission_done", 100, "80/65")
    assert ef.daily_cap((done,), 0) == (done,)
    assert ef.daily_cap((done,), 200) == (XpChange("mission_done", 75, "80/65 · đủ XP hôm nay"),)
    assert ef.daily_cap((done,), 300)[0].delta == 50
    assert ef.daily_cap((done,), 400) == ()
    # two at once share the room; bonuses and losses are never capped
    two = ef.daily_cap((done, done), 150)
    assert [c.delta for c in two] == [100, 50]
    kept = (XpChange("daily_set", 30), XpChange("mission_failed", -21))
    assert ef.daily_cap(kept, 999) == kept


def test_a_breakthrough_opens_a_new_bar_or_costs_30_percent_of_this_one():
    state = ef.breakthrough_passed(GameState(level=10, xp=880, realm=2, total_xp=9_000))
    assert (state.realm, state.level, state.xp, state.total_xp) == (3, 1, 0, 9_000)
    assert ef.breakthrough_changes(MissionResult(True, 80, 70), 2) == ()
    failed = ef.breakthrough_changes(MissionResult(False, 60, 70), 2)
    assert failed == (XpChange("breakthrough_failed", -2_640, "60/70"),)
    assert ef.breakthrough_changes(MissionResult(False, 0, 70, abandoned=True), 2) == ()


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


def test_a_placement_moves_the_bar_up_to_the_band_found_never_down():
    start = GameState(level=2, xp=100, realm=0)  # 540 XP on the A1 bar
    moved = ef.placed_in(start, 2)
    assert (moved.realm, moved.level, moved.xp) == (2, 1, 540)  # same XP on the B1 bar
    assert ef.placed_in(moved, 1) == moved
    assert ef.placed_in(GameState(), 3).realm == 3  # nothing known yet: that band


def test_xp_earned_under_the_old_rules_is_placed_on_the_bands_bar():
    assert ef.migrate_level(0) == (1, 0)
    assert ef.migrate_level(1_000, 0) == (3, 120)
    assert ef.migrate_level(10_000, 0) == (10, 440)  # more than the bar: full
    assert ef.migrate_level(1_000, 2) == (2, 120)


def test_an_exam_that_does_not_count_costs_and_pays_nothing():
    void = MissionResult(False, 30, 60, void=True)
    assert ef.mission_changes(void, 100, kind="checkpoint") == ()
    assert ef.mission_changes(void, 100, kind="placement") == ()
    assert ef.mission_changes(void, 100, kind="final") == ()
