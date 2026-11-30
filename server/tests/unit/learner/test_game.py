"""XP, levels, streaks, penalties and badges (pure)."""

from dataclasses import replace
from datetime import date

from tutor.learner.badges import LessonResult, ProfileStats, badge, catalog, earned_badges
from tutor.learner.game import (
    GameState,
    LessonFacts,
    XpChange,
    after_lesson_day,
    apply_changes,
    apply_xp,
    checkin,
    lesson_changes,
    qualified,
    xp_needed,
)


def facts(**changes) -> LessonFacts:
    base = {
        "duration_s": 600.0,
        "learner_turns": 20,
        "learner_seconds": 240.0,
        "overall": 75,
        "hints": 0,
        "vi_turns": 0,
        "old_mistakes": 0,
        "mission_done": None,
    }
    return LessonFacts(**{**base, **changes})


def test_level_sizes_grow_and_stop_at_500():
    assert [xp_needed(n) for n in (1, 2, 5, 11, 50)] == [100, 140, 260, 500, 500]


def test_xp_carries_over_levels_and_penalties_stop_at_zero():
    assert apply_xp(1, 90, 60) == (2, 50, 60)
    assert apply_xp(1, 0, 300) == (3, 60, 300)  # 100 + 140 used, two levels at once
    assert apply_xp(3, 20, -50) == (3, 0, -20)  # never below 0, never down a level
    assert apply_xp(3, 0, -15) == (3, 0, 0)


def test_a_good_lesson_rewards_first_and_penalises_after():
    changes = lesson_changes(facts(hints=2, mission_done=True), first_of_day=True, streak=3)
    reasons = [c.reason for c in changes]
    assert reasons == [
        "lesson_done",
        "spoken_minutes",
        "score",
        "mission_done",
        "first_of_day",
        "streak",
        "hints",
    ]
    by = {c.reason: c.delta for c in changes}
    assert by == {
        "lesson_done": 20,
        "spoken_minutes": 24,  # 240 s of their own voice
        "score": 15,
        "mission_done": 30,
        "first_of_day": 10,
        "streak": 15,
        "hints": -6,
    }


def test_penalties_have_caps():
    by = {
        c.reason: c.delta
        for c in lesson_changes(
            facts(hints=10, vi_turns=9, old_mistakes=7, mission_done=False, learner_seconds=3600),
            first_of_day=False,
            streak=1,
        )
    }
    assert by["hints"] == -15 and by["vi_turns"] == -10 and by["old_mistakes"] == -15
    assert by["mission_failed"] == -10 and by["spoken_minutes"] == 60  # capped
    assert "streak" not in by and "first_of_day" not in by


def test_a_lesson_stopped_early_only_costs():
    short = facts(duration_s=100, learner_turns=2)
    assert not qualified(short)
    assert lesson_changes(short, True, 5) == (XpChange("abandoned", -10),)


def test_applying_reports_what_really_moved_and_levels_reached():
    state = GameState(level=1, xp=95)
    changes = (XpChange("lesson_done", 20), XpChange("hints", -30))
    new, applied, reached = apply_changes(state, changes)
    assert (new.level, new.xp) == (2, 0) and reached == (2,)
    assert [a.applied for a in applied] == [20, -15]  # only 15 was left on the new bar


def test_streak_days():
    s, first = after_lesson_day(GameState(), date(2026, 12, 1))
    assert (s.streak, first) == (1, True)
    s, first = after_lesson_day(s, date(2026, 12, 1))
    assert (s.streak, first) == (1, False)
    s, _ = after_lesson_day(s, date(2026, 12, 2))
    assert (s.streak, s.best_streak) == (2, 2)
    s, _ = after_lesson_day(s, date(2026, 12, 5))
    assert (s.streak, s.best_streak) == (1, 2)


def test_missed_days_cost_once_each_and_at_most_three():
    s = GameState(level=2, xp=100, streak=4, last_active=date(2026, 12, 1))
    same, none = checkin(s, date(2026, 12, 2))
    assert none == () and same == s  # yesterday was a lesson day
    s1, changes = checkin(s, date(2026, 12, 3))  # Dec 2 missed
    assert [c.delta for c in changes] == [-14] and s1.streak == 0  # 10% of level 2's 140
    s2, again = checkin(s1, date(2026, 12, 3))
    assert again == ()  # opening the app twice the same day
    s3, later = checkin(s2, date(2026, 12, 10))  # 8 days missed: only 2 more to the cap
    assert [c.delta for c in later] == [-14, -14]
    assert checkin(s3, date(2026, 12, 20))[1] == ()
    assert checkin(GameState(), date(2026, 12, 20)) == (GameState(), ())  # new profile


def test_badges_are_earned_once_and_level_badges_have_titles():
    stats = ProfileStats(lessons=10, learner_seconds=3700, streak=7, roadmap_done=("A1",))
    lesson = LessonResult(True, 0, 0, 92, True, (4, 5))
    got = earned_badges(stats, lesson, frozenset({"first_lesson", "streak_3"}))
    assert got == (
        "level_4",
        "level_5",
        "streak_7",
        "lessons_10",
        "talk_1h",
        "no_hint",
        "no_vietnamese",
        "listening_90",
        "cefr_up",
        "roadmap_A1",
    )
    plain = earned_badges(
        ProfileStats(1, 60, 1, ()), LessonResult(False, 3, 2, 50, False, ()), frozenset()
    )
    assert plain == ("first_lesson",)
    assert badge("level_5").title_vi == "Cấp 5 · Người nói tự tin"
    assert badge("level_x") is None and badge("nope") is None
    ids = [b.id for b in catalog(1)]
    assert "level_2" in ids and "level_5" in ids and len(ids) == len(set(ids))


def test_a_lesson_graded_late_never_moves_the_streak_back():
    s = GameState(streak=3, best_streak=3, last_active=date(2026, 12, 5))
    assert after_lesson_day(s, date(2026, 12, 4)) == (s, False)


def test_an_ungraded_recent_lesson_counts_against_missed_days():
    s = GameState(streak=2, last_active=date(2026, 12, 1))
    state, changes = checkin(s, date(2026, 12, 3), latest_lesson=date(2026, 12, 2))
    assert changes == () and state == s


def test_a_missed_day_costs_the_same_share_of_every_level():
    from tutor.learner.game import missed_day_xp

    assert [missed_day_xp(n) for n in (1, 2, 6, 11, 40)] == [-10, -14, -30, -50, -50]


def test_a_scored_challenge_earns_its_points_and_hints_cost_no_xp_there():
    short = facts(duration_s=100, learner_turns=3, hints=4)
    game = replace(
        short, challenge_score=80, challenge_rounds=5, hints_in_game=True, mission_done=True
    )
    assert qualified(game) and not qualified(short)
    by = {c.reason: c.delta for c in lesson_changes(game, False, 1)}
    assert by["challenge"] == 20 and by["mission_done"] == 30 and "hints" not in by
