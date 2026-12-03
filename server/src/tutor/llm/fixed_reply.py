"""Words Emma says without Claude being asked: where there is nothing for her to think about."""

from __future__ import annotations

from collections.abc import AsyncIterator

from tutor.llm.base import LlmDelta, LlmDone, LlmEvent, UserTurn

# The goodbye of a lesson in which the learner never spoke: there is nothing to recap, and the
# whole conversation so far would be read again to say it (22 of 34 lessons, 2026-12-01..02).
EMPTY_LESSON_GOODBYE = (
    '<mood name="happy"/><gesture name="wave"/>Okay, bye for now! Come back when you want to'
    " talk. See you soon!"
)


class FixedReply:
    """An LlmSession that answers every turn with the same words (a fresh one per use)."""

    def __init__(self, text: str) -> None:
        self._text = text

    async def start(self) -> None:
        return None

    async def send(self, turn: UserTurn) -> AsyncIterator[LlmEvent]:
        yield LlmDelta(self._text)
        yield LlmDone(interrupted=False, ttft_ms=0)

    async def interrupt(self, turn: UserTurn) -> None:
        return None

    async def close(self) -> None:
        return None
