"""Free talk (pure): how long a learner may chat with Emma without a mission.

Approved 2026-12-03: a chat is a real cost (about $0.8 of Claude per hour of talk, measured), so
a lesson without a mission lasts at most 15 minutes and a day gives 30; after that the learner
may buy more time from the wallet. Missions and exams never count against it.
"""

from __future__ import annotations

from dataclasses import dataclass

LESSON_MAX_MIN = 15  # one chat
DAILY_MIN = 30  # chats in one local day
EXTRA_MIN = 10  # minutes one purchase adds to today
EXTRA_PRICE = 5  # credit for those minutes
WALLET_KIND = "free_talk"  # the wallet line of a purchase
# less than this left: a chat would end as it begins, so it does not start
MIN_START_S = 60


@dataclass(frozen=True, slots=True)
class FreeTalkDay:
    """One learner's free talk today."""

    used_s: float  # chat lessons today
    bought_min: int  # minutes bought today

    @property
    def allowance_s(self) -> float:
        return float((DAILY_MIN + self.bought_min) * 60)

    @property
    def left_s(self) -> float:
        return max(0.0, self.allowance_s - self.used_s)

    @property
    def can_start(self) -> bool:
        return self.left_s >= MIN_START_S

    @property
    def lesson_limit_s(self) -> float:
        """How long the next chat may last."""
        return min(float(LESSON_MAX_MIN * 60), self.left_s)
