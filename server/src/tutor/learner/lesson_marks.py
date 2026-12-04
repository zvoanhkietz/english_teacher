"""What the history list shows of each lesson besides its scores: the mission it ran (if any),
how that went and the XP the lesson moved (pure)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from tutor.learner.missions import EXAM_KINDS, Mission

Outcome = Literal["passed", "complete", "failed", "abandoned"]

# the reasons in xp_events that tell how a lesson's mission or exam went (learner/effort.py)
_OUTCOMES: dict[str, Outcome] = {
    "mission_done": "passed",
    "mission_excellent": "passed",
    "placement_done": "passed",
    "checkpoint_passed": "passed",
    "mission_complete": "complete",
    "mission_failed": "failed",
    "mission_abandoned": "abandoned",
    "abandoned": "abandoned",
}


@dataclass(frozen=True, slots=True)
class LessonMark:
    title_vi: str | None = None
    mission_type: str | None = None
    exam: bool = False
    xp: int | None = None  # None: the lesson moved no XP (or none was recorded)
    outcome: Outcome | None = None


def mark_of(mission: Mission | None, xp_lines: Sequence[tuple[str, int]]) -> LessonMark:
    """`xp_lines`: (reason, XP applied) of one lesson, in the order they were written."""
    outcome = next((_OUTCOMES[r] for r, _ in xp_lines if r in _OUTCOMES), None)
    xp = sum(delta for _, delta in xp_lines) if xp_lines else None
    if mission is None:
        return LessonMark(xp=xp, outcome=outcome)
    exam = mission.kind in EXAM_KINDS or mission.source == "exam"
    return LessonMark(mission.title_vi, mission.type, exam, xp, outcome)
