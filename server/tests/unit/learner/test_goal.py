"""The learner's goal and the pace it takes (pure)."""

from datetime import date

from tutor.learner.curriculum import skills_for
from tutor.learner.goal import goal_view, stations_before
from tutor.learner.roadmap import Progress, roadmap_view

SET = date(2026, 12, 1)


def mastered(level: str, n: int) -> dict[str, Progress]:
    return {s.id: Progress(90.0, 2) for s in skills_for(level)[:n]}


def test_which_stations_a_goal_needs():
    assert stations_before("B1") == ("A1", "A2")
    assert stations_before("C1") == ("A1", "A2", "B1", "B2")
    assert stations_before("X9") == ()


def test_a_fresh_goal_counts_stations_passed_by_level_and_suggests_a_pace():
    g = goal_view("B1", 4, SET, roadmap_view("A2", {}), SET)
    assert (g.skills_done, g.skills_total, g.percent) == (6, 12, 50)  # A1 passed by level
    assert g.weeks_left == 18 and g.lessons_per_week == 1 and g.on_track
    assert not g.achieved and not g.overdue and g.deadline == date(2027, 3, 31)


def test_progress_and_falling_behind():
    half = roadmap_view("A2", mastered("A2", 3))
    g = goal_view("B1", 4, SET, half, date(2027, 1, 30))
    assert (g.skills_done, g.percent, g.on_track) == (9, 75, True)
    late = goal_view("B1", 4, SET, roadmap_view("A2", {}), date(2027, 3, 1))
    assert not late.on_track and late.lessons_per_week == 2  # 6 skills in 5 weeks
    over = goal_view("B1", 1, SET, roadmap_view("A2", {}), date(2027, 2, 1))
    assert over.overdue and over.weeks_left == 0


def test_reaching_the_goal_and_no_goal():
    done = roadmap_view("A2", mastered("A2", 6))
    assert goal_view("B1", 4, SET, done, SET).achieved
    assert goal_view("A2", 4, SET, roadmap_view("B1", {}), SET).achieved  # already beyond it
    assert goal_view(None, 4, SET, done, SET) is None
    assert goal_view("B1", 4, None, done, SET) is None
    assert goal_view("Z1", 4, SET, done, SET) is None
