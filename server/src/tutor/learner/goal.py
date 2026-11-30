"""The learner's goal: reach a level by a date. How far they are and the pace it takes (pure).

Reaching level X means finishing every roadmap station below X (6 of its 8 skills mastered).
The pace is an estimate, shown as one: a skill takes about three good lessons, and a lesson
practises about two skills.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil

from tutor.learner.curriculum import LEVELS
from tutor.learner.report import CEFR_ORDER
from tutor.learner.roadmap import LEVEL_UNLOCK_SKILLS, RoadmapView

GOAL_LEVELS: tuple[str, ...] = ("A2", "B1", "B2", "C1")
DEFAULT_GOAL_MONTHS = 4
DAYS_PER_MONTH = 30
LESSONS_PER_SKILL = 1.5  # ~3 good ratings per skill, ~2 skills rated per lesson
MAX_LESSONS_PER_WEEK = 14
ON_TRACK_SLACK = 0.10  # being this far behind the straight line still counts as on track


@dataclass(frozen=True, slots=True)
class GoalView:
    target: str
    deadline: date
    weeks_left: int
    skills_done: int
    skills_total: int
    percent: int
    lessons_per_week: int  # the suggested pace (an estimate)
    on_track: bool
    achieved: bool
    overdue: bool


def stations_before(target: str) -> tuple[str, ...]:
    """Roadmap stations to finish to reach `target` (C1 = the whole roadmap)."""
    if target not in CEFR_ORDER:
        return ()
    return tuple(lv for lv in LEVELS if CEFR_ORDER.index(lv) < CEFR_ORDER.index(target))


def goal_view(
    target: str | None,
    months: int,
    set_on: date | None,
    roadmap: RoadmapView,
    today: date,
) -> GoalView | None:
    if target not in GOAL_LEVELS or set_on is None:
        return None
    needed = stations_before(target)
    total = LEVEL_UNLOCK_SKILLS * len(needed)
    done = 0
    for level in roadmap.levels:
        if level.level in needed:
            passed = level.state == "done"
            done += LEVEL_UNLOCK_SKILLS if passed else min(LEVEL_UNLOCK_SKILLS, level.mastered)
    deadline = set_on + timedelta(days=DAYS_PER_MONTH * max(1, months))
    days_left = (deadline - today).days
    weeks_left = max(0, ceil(days_left / 7))
    remaining = total - done
    span = max(1, (deadline - set_on).days)
    elapsed = min(1.0, max(0.0, (today - set_on).days / span))
    share = done / total if total else 1.0
    start_share = _share_at_start(roadmap, needed)
    expected = start_share + (1 - start_share) * elapsed
    pace = ceil(remaining * LESSONS_PER_SKILL / max(1, weeks_left)) if remaining else 0
    return GoalView(
        target=target,
        deadline=deadline,
        weeks_left=weeks_left,
        skills_done=done,
        skills_total=total,
        percent=round(share * 100),
        lessons_per_week=min(MAX_LESSONS_PER_WEEK, pace),
        on_track=share + ON_TRACK_SLACK >= expected,
        achieved=remaining <= 0,
        overdue=days_left < 0 and remaining > 0,
    )


def _share_at_start(roadmap: RoadmapView, needed: tuple[str, ...]) -> float:
    """Stations already passed by level (not by lessons) were done before the goal was set."""
    if not needed:
        return 1.0
    given = sum(
        1 for lv in roadmap.levels if lv.level in needed and lv.state == "done" and lv.mastered == 0
    )
    return given / len(needed)
