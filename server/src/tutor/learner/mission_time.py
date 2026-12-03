"""Missions' time (pure): how long one try may last, and how long a day's missions may take.

Approved 2026-12-03 ("làm nhiệm vụ không giới hạn số lần, nhưng mỗi nhiệm vụ có giới hạn thời
gian ... 1 ngày không quá 8 tiếng"): a mission may be tried as often as the learner likes
(learner/missions.py), each try ends by itself after a time set by the mission's size, and the
day's missions stop after 8 hours. Exams are never timed nor counted (learner/access.py).
"""

from __future__ import annotations

from dataclasses import dataclass

# one try, by the mission's size (learner/effort.py KIND_XP): about twice what it usually takes
MISSION_MAX_MIN = {"drill": 10, "maintenance": 10, "standard": 20, "long": 25}
DEFAULT_MAX_MIN = 20
DAILY_MIN = 480  # a day's missions, in minutes
# less than this left: a try would end as it begins, so it does not start
MIN_START_S = 60


def try_limit_s(kind: str) -> float:
    return float(MISSION_MAX_MIN.get(kind, DEFAULT_MAX_MIN) * 60)


@dataclass(frozen=True, slots=True)
class MissionDay:
    """One learner's missions today."""

    used_s: float  # mission lessons today (exams left out), in seconds

    @property
    def left_s(self) -> float:
        return max(0.0, DAILY_MIN * 60 - self.used_s)

    @property
    def can_start(self) -> bool:
        return self.left_s >= MIN_START_S

    def lesson_limit_s(self, kind: str) -> float:
        """How long the next try of a mission of this size may last."""
        return min(try_limit_s(kind), self.left_s)
