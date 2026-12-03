"""The last days at a glance: XP won and lost per day, and the level at the end of each."""

from datetime import date, datetime

from tutor.learner.progress import (
    AbilityStep,
    blended,
    level_by_day,
    progress,
    window,
    xp_by_day,
)

TODAY = date(2026, 12, 3)


def at(day: int, hour: int = 12) -> str:
    """A moment of that December day on this machine's clock, as the app stores it (UTC)."""
    return datetime(2026, 12, day, hour).astimezone().isoformat()


def test_the_window_ends_today_and_is_two_weeks_long():
    days = window(TODAY)
    assert len(days) == 14 and days[-1] == TODAY and days[0] == date(2026, 11, 20)
    assert window(TODAY, 3) == (date(2026, 12, 1), date(2026, 12, 2), TODAY)


def test_xp_is_summed_per_day_with_gains_and_losses_apart():
    days = window(TODAY, 3)
    moves = [(at(1), 70), (at(1, 20), -21), (at(2), 40), (at(2, 13), 30), (at(3), -35), (at(3), 0)]
    moves.append((at(1, 9).replace("2026-12-01", "2026-11-01"), 500))  # before the window
    assert xp_by_day(moves, days) == {days[0]: [70, 21], days[1]: [70, 0], days[2]: [0, 35]}


def test_the_overall_level_is_the_weighted_mean_held_back_by_the_weakest_skill():
    assert blended({}) is None and blended({"not_a_skill": 3.0}) is None
    assert blended({"grammar": 1.5}) == 1.5
    even = blended({"grammar": 1.5, "fluency": 1.5, "listening": 1.5})
    assert even is not None and abs(even - 1.5) < 1e-9
    held = blended({"grammar": 0.2, "fluency": 3.0, "listening": 3.0})
    assert held is not None and held < 2.0  # far from the mean of the three


def test_the_level_of_a_day_counts_all_evidence_up_to_its_end():
    days = window(TODAY, 3)
    steps = [
        AbilityStep("grammar", 1.0, at(1).replace("2026-12-01", "2026-11-10")),  # long before
        AbilityStep("grammar", 1.2, at(2)),
        AbilityStep("fluency", 1.4, at(3, 9)),
        AbilityStep("fluency", 1.6, at(3, 18)),  # the last word of the day counts
    ]
    levels = level_by_day(steps, days)
    assert levels[days[0]] == 100 and levels[days[1]] == 120
    assert levels[days[2]] is not None and 120 < levels[days[2]] <= 160
    assert level_by_day([], days) == dict.fromkeys(days)


def test_progress_ends_at_the_level_the_home_page_shows_today():
    steps = [AbilityStep("grammar", 1.2, at(2))]
    days = progress([(at(3), 40)], steps, TODAY, level_now=118, days=3)
    assert [(d.gained, d.lost, d.level) for d in days] == [
        (0, 0, None),
        (0, 0, 120),
        (40, 0, 118),
    ]
    # nothing measured for sure yet: no day claims a level
    unmeasured = progress([(at(3), 40)], steps, TODAY, level_now=None, days=3)
    assert [d.level for d in unmeasured] == [None, None, None]
