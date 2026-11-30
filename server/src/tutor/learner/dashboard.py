"""Numbers for the home dashboard (pure): the Speaking / Listening / Vocabulary triangle and
minutes spoken per day this week."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from tutor.learner.models import Lesson

TRIANGLE_LESSONS = 5  # the triangle averages the newest graded lessons
ACTIVITY_DAYS = 7


@dataclass(frozen=True, slots=True)
class Triangle:
    speaking: int
    listening: int
    vocabulary: int | None  # needs Claude's "range" rating; None when no lesson has it
    lessons: int


@dataclass(frozen=True, slots=True)
class DayActivity:
    day: date
    minutes: int


def _vocabulary(lesson: Lesson) -> float | None:
    parts = ((lesson.report or {}).get("scores") or {}).get("parts") or {}
    value = parts.get("range")
    return float(value) if isinstance(value, int | float) else None


def triangle(scored: tuple[Lesson, ...]) -> Triangle | None:
    """`scored`: newest lessons that have a score, newest first."""
    used = [x for x in scored[:TRIANGLE_LESSONS] if x.speaking is not None]
    if not used:
        return None
    vocab = [v for v in (_vocabulary(x) for x in used) if v is not None]
    return Triangle(
        speaking=round(sum(x.speaking or 0 for x in used) / len(used)),
        listening=round(sum(x.listening or 0 for x in used) / len(used)),
        vocabulary=round(sum(vocab) / len(vocab)) if vocab else None,
        lessons=len(used),
    )


def local_day(iso: str) -> date:
    return datetime.fromisoformat(iso).astimezone().date()


def activity(lessons: tuple[Lesson, ...], today: date) -> tuple[DayActivity, ...]:
    """Minutes of lessons per day, oldest first, ending today."""
    days = [today - timedelta(days=n) for n in range(ACTIVITY_DAYS - 1, -1, -1)]
    seconds = dict.fromkeys(days, 0.0)
    for lesson in lessons:
        day = local_day(lesson.started_at)
        if day in seconds:
            seconds[day] += max(0.0, lesson.duration_s)
    return tuple(DayActivity(d, round(seconds[d] / 60)) for d in days)
