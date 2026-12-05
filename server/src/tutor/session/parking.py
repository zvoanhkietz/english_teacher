"""Lessons whose device dropped, waiting for it to come back.

A phone on a weak network loses its socket now and then. Ending the lesson right away cost the
learner their lesson (and, for a mission left half done, XP). Instead the lesson is parked here
for a while under the learner's account: the device's next socket says `hello.resume` and gets
the very same lesson back, Claude session and all (main.py serve_socket). Nobody back in time,
or a fresh page (no resume): the lesson closes as before, marked as dropped (learner/grading.py
does not count it as given up).
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from typing import Protocol

import structlog

log = structlog.get_logger(__name__)

DEFAULT_GRACE_S = 90.0


class Waiting(Protocol):
    @property
    def in_lesson(self) -> bool: ...


Close = Callable[[], Awaitable[None]]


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
        self._close_soon(account)  # an older one for this account cannot come back any more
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
            self._run(close)
            return None
        log.info("lesson.taken_back")
        return lesson

    async def finish(self, account: str) -> None:
        """Close the account's waiting lesson now (its device opened a fresh page)."""
        entry = self._waiting.pop(account, None)
        if entry is None:
            return
        _, close, timer = entry
        timer.cancel()
        log.info("lesson.parked_closed", why="fresh page")
        await close()

    async def close_all(self) -> None:
        """Shutting down: every waiting lesson is closed and saved."""
        for account in list(self._waiting):
            await self.finish(account)
        if self._closing:
            await asyncio.gather(*self._closing, return_exceptions=True)

    async def _expire(self, account: str) -> None:
        await asyncio.sleep(self.grace_s)
        entry = self._waiting.pop(account, None)
        if entry is not None:
            log.info("lesson.parked_closed", why="nobody came back")
            with contextlib.suppress(Exception):
                await entry[1]()

    def _close_soon(self, account: str) -> None:
        entry = self._waiting.pop(account, None)
        if entry is not None:
            entry[2].cancel()
            self._run(entry[1])

    def _run(self, close: Close) -> None:
        async def run() -> None:
            with contextlib.suppress(Exception):
                await close()

        task = asyncio.get_running_loop().create_task(run())
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)
