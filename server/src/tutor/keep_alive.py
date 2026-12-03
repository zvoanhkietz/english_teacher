"""Notice a connection that died without closing.

A learner's network can stall the socket so that nothing arrives either way while neither end
sees it close (2026-12-03: a lesson sat frozen for 15 minutes on a lossy line). The server pings
every few seconds; the device answers, and a device that stops hearing pings reconnects
(web/src/ws/client.ts). Here: a device that has answered before and then stays silent for
SILENT_CLOSE_S is let go, so its lesson ends and is saved instead of running on unseen.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

PING_EVERY_S = 5.0
# generous: a phone whose screen locks for a moment must not lose its lesson
SILENT_CLOSE_S = 60.0
CLOSE_SILENT = 4408  # the close code for a device gone silent (it reconnects)


@dataclass(slots=True)
class Heard:
    """When this device was last heard from, by any road."""

    clock: Callable[[], float] = time.monotonic
    last: float = field(default=0.0)
    answers: bool = False  # it has answered a ping: only such a device is judged by silence

    def __post_init__(self) -> None:
        self.last = self.clock()

    def hear(self, pong: bool = False) -> None:
        self.last = self.clock()
        self.answers = self.answers or pong

    @property
    def silent_s(self) -> float:
        return self.clock() - self.last


async def keep_alive(
    ping: Callable[[], None],
    heard: Heard,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    every_s: float | None = None,
    silent_s: float | None = None,
) -> float:
    """Ping until the device has been silent too long; returns how long it was silent."""
    every = PING_EVERY_S if every_s is None else every_s
    silent = SILENT_CLOSE_S if silent_s is None else silent_s
    while True:
        await sleep(every)
        if heard.answers and heard.silent_s > silent:
            return heard.silent_s
        ping()
