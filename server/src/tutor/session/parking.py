"""Lessons whose device dropped, waiting for it to come back.

A phone on a weak network loses its socket now and then. Ending the lesson right away cost the
learner their lesson (and, for a mission left half done, XP). Instead the lesson is parked here
for a while under the learner's account: the device's next socket says `hello.resume` and gets
the very same lesson back, Claude session and all (main.py serve_socket). Nobody back in time:
the lesson closes as dropped (learner/grading.py does not count it as a try). Only a connection
that broke is parked: a tab closed or a page reloaded closes its lesson as before.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Protocol

import structlog

log = structlog.get_logger(__name__)

DEFAULT_GRACE_S = 90.0
POLL_S = 0.05


class Waiting(Protocol):
    @property
    def in_lesson(self) -> bool: ...


# closes the lesson; True: nobody came back for it (it was dropped), False: closed on purpose
Close = Callable[[bool], Awaitable[None]]


class ParkedLessons[T: Waiting]:
    """At most one waiting lesson per account."""

    def __init__(self, grace_s: float = DEFAULT_GRACE_S) -> None:
        self.grace_s = grace_s
        self._waiting: dict[str, tuple[T, Close, asyncio.Task[None]]] = {}
        self._closing: set[asyncio.Task[None]] = set()

    def __len__(self) -> int:
        return len(self._waiting)

    def park(self, account: str, lesson: T, close: Close) -> None:
        """Keep `lesson` for `grace_s`; `close` ends it if nobody takes it back."""
        old = self._waiting.pop(account, None)
        if old is not None:  # an older one for this account cannot come back any more
            old[2].cancel()
            self._run(old[1], True)
        timer = asyncio.create_task(self._expire(account), name=f"parked-{account}")
        self._waiting[account] = (lesson, close, timer)
        log.info("lesson.parked", grace_s=self.grace_s)

    def take(self, account: str) -> T | None:
        """The account's waiting lesson, if it is still going on; it waits no more."""
        entry = self._waiting.pop(account, None)
        if entry is None:
            return None
        lesson, close, timer = entry
        timer.cancel()
        if not lesson.in_lesson:  # it ended while waiting (its time ran out): close it
            self._run(close, False)
            return None
        log.info("lesson.taken_back")
        return lesson

    async def take_when_parked(self, account: str, timeout_s: float) -> T | None:
        """Like take, waiting up to `timeout_s` for the lesson to be parked: its old socket is
        being let go right now (main.py: a half-open connection replaced by a new one)."""
        deadline = asyncio.get_running_loop().time() + timeout_s
        while account not in self._waiting:
            if asyncio.get_running_loop().time() >= deadline:
                return None
            await asyncio.sleep(POLL_S)
        return self.take(account)

    async def finish(self, account: str) -> None:
        """Close the account's waiting lesson now: the learner starts another one."""
        entry = self._waiting.pop(account, None)
        if entry is None:
            return
        _, close, timer = entry
        timer.cancel()
        log.info("lesson.parked_closed", why="a new lesson")
        await self._guarded(close, False)

    async def close_all(self) -> None:
        """Shutting down: every waiting lesson is closed and saved (as dropped: the learner
        did nothing wrong), and closes already under way are waited for."""
        for account in list(self._waiting):
            _, close, timer = self._waiting.pop(account)
            timer.cancel()
            await self._guarded(close, True)
        if self._closing:
            await asyncio.gather(*self._closing, return_exceptions=True)

    async def _expire(self, account: str) -> None:
        await asyncio.sleep(self.grace_s)
        entry = self._waiting.pop(account, None)
        if entry is None:
            return
        log.info("lesson.parked_closed", why="nobody came back")
        me = asyncio.current_task()
        if me is not None:  # a shutdown now waits for this close (close_all)
            self._closing.add(me)
            me.add_done_callback(self._closing.discard)
        await self._guarded(entry[1], True)

    def _run(self, close: Close, dropped: bool) -> None:
        task = asyncio.get_running_loop().create_task(self._guarded(close, dropped))
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)

    @staticmethod
    async def _guarded(close: Close, dropped: bool) -> None:
        try:
            await close(dropped)
        except Exception:  # one lesson that fails to close must not stop the others
            log.exception("lesson.parked_close_failed")
