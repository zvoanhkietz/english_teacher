"""Free talk (pure): how often and how long a learner may chat with Emma without a mission.

Approved 2026-12-03 (changed the same evening): a chat lasts at most 30 minutes and a day gives
3 of them; after that the learner may buy one more chat from the wallet. A chat is a real cost
(about $0.8 of Claude per hour of talk, measured), so the day's minutes are capped too: many
short chats never add up to more than the chats a day allows. A chat that ended within its first
minutes (a dropped connection, a wrong tap) does not use one up. Missions and exams never count.
"""

from __future__ import annotations

from dataclasses import dataclass

LESSON_MAX_MIN = 30  # one chat
DAILY_CHATS = 3  # chats in one local day
EXTRA_CHATS = 1  # chats one purchase adds to today
EXTRA_PRICE = 15  # credit for that chat (the old price per minute: 5 credit for 10 minutes)
WALLET_KIND = "free_talk"  # the wallet line of a purchase
# a chat shorter than this does not use one of the day's chats (its minutes still count)
COUNTS_AFTER_S = 120
# less than this left: a chat would end as it begins, so it does not start
MIN_START_S = 60


@dataclass(frozen=True, slots=True)
class FreeTalkDay:
    """One learner's free talk today."""

    used_s: float  # chat lessons today, in seconds
    chats_used: int  # chats today that lasted COUNTS_AFTER_S or more
    bought: int  # chats bought today

    @property
    def chats_allowed(self) -> int:
        return DAILY_CHATS + self.bought

    @property
    def chats_left(self) -> int:
        return max(0, self.chats_allowed - self.chats_used)

    @property
    def allowance_s(self) -> float:
        return float(self.chats_allowed * LESSON_MAX_MIN * 60)

    @property
    def left_s(self) -> float:
        return max(0.0, self.allowance_s - self.used_s)

    @property
    def can_start(self) -> bool:
        return self.chats_left > 0 and self.left_s >= MIN_START_S

    @property
    def lesson_limit_s(self) -> float:
        """How long the next chat may last."""
        return min(float(LESSON_MAX_MIN * 60), self.left_s)
