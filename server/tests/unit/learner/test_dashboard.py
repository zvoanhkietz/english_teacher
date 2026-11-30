"""The home dashboard numbers (pure)."""

from datetime import date

from tutor.learner.dashboard import activity, triangle
from tutor.learner.models import Lesson


def scored(i: int, speaking: float, listening: float, vocab: float | None, day: str = "01"):
    parts = {"range": vocab} if vocab is not None else {}
    return Lesson(
        f"l{i}",
        "p",
        f"2026-12-{day}T03:00:00+00:00",
        duration_s=600,
        speaking=speaking,
        listening=listening,
        report={"scores": {"parts": parts}},
    )


def test_triangle_averages_the_newest_lessons():
    lessons = tuple(scored(i, 60 + i, 70, 50 if i % 2 else None) for i in range(7))
    t = triangle(lessons)
    assert (t.speaking, t.listening, t.vocabulary, t.lessons) == (62, 70, 50, 5)
    assert triangle(()) is None
    assert triangle((scored(1, 50, 50, None),)).vocabulary is None


def test_activity_has_seven_days_ending_today():
    days = activity((scored(1, 1, 1, None, "05"), scored(2, 1, 1, None, "05")), date(2026, 12, 6))
    assert len(days) == 7 and days[-1].day == date(2026, 12, 6)
    assert [d.minutes for d in days] == [0, 0, 0, 0, 0, 20, 0]
