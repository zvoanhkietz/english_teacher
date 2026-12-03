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

# Before a lesson costs anything she asks whether the learner is there, and when nobody answers
# (at the start or in the middle) she says goodbye and the lesson closes by itself: a lesson
# left open used to wait for ever. None of these lines holds a quoted word or a colon: the app
# would take that for a sentence the learner is asked to say (audio/practice).
READY_NUDGE = '<mood name="curious"/>Are you there? Tell me when you are ready.'
NOT_READY_GOODBYE = (
    '<mood name="happy"/><gesture name="wave"/>Maybe you are busy right now. No problem, we'
    " will meet again later. Bye bye!"
)
STILL_THERE = '<mood name="curious"/>Are you still there? Take your time, I am listening.'
AWAY_GOODBYE = (
    '<mood name="happy"/><gesture name="wave"/>It looks like you had to go. Let us stop here'
    " for today. See you next time!"
)
# the lesson's time is used up (learner/free_talk.py, learner/mission_time.py): she ends it
# kindly, in fixed words
TIME_UP_GOODBYE = (
    '<mood name="happy"/><gesture name="wave"/>Oh, our time is up for now. I really'
    " enjoyed talking with you. See you next time!"
)
MAX_NAME_CHARS = 30


def ready_question(name: str | None) -> str:
    """Her first words, as heard: a hello and the question whether they are ready."""
    known = " ".join((name or "").split())[:MAX_NAME_CHARS]
    hello = f"Hi {known}!" if known else "Hi!"
    return f"{hello} Are you ready to start?"


def as_spoken(words: str) -> str:
    """A fixed line as Emma sends it: a smile and a wave, then the words."""
    return f'<mood name="happy"/><gesture name="wave"/>{words}'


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
