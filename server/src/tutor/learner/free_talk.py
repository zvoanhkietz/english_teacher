"""Free talk (pure): how long a learner may chat with Emma without a mission.

Approved 2026-12-03 (changed twice the same evening; last: "chỉ giới hạn 3 tiếng/ngày, không
giới hạn số lần"): a day gives 3 hours of chat, in as many chats as the learner likes, and one
chat may run until the day's time is used. After that the learner may buy more time from the
wallet. A chat is a real cost (about $0.8 of Claude per hour of talk, measured). Missions and
exams never count.
"""

from __future__ import annotations

from dataclasses import dataclass

DAILY_MIN = 180  # minutes of chat in one local day
EXTRA_MIN = 30  # minutes one purchase adds to today
EXTRA_PRICE = 15  # credit for those minutes (the old price: 5 credit for 10 minutes)
WALLET_KIND = "free_talk"  # the wallet line of a purchase
# less than this left: a chat would end as it begins, so it does not start
MIN_START_S = 60


@dataclass(frozen=True, slots=True)
class FreeTalkDay:
    """One learner's free talk today."""

    used_s: float  # chat lessons today, in seconds
    bought: int  # purchases today

    @property
    def allowance_s(self) -> float:
        return float((DAILY_MIN + self.bought * EXTRA_MIN) * 60)

    @property
    def left_s(self) -> float:
        return max(0.0, self.allowance_s - self.used_s)

    @property
    def can_start(self) -> bool:
        return self.left_s >= MIN_START_S

    @property
    def lesson_limit_s(self) -> float:
        """How long the next chat may last: whatever is left of the day."""
        return self.left_s
