"""Emma never starts to speak while the learner may be speaking.

Her reply is prepared at once (that is what makes her quick), but its first words wait while a
"speech started" from the learner is unresolved: real words cancel the reply and join the turn
(nothing of it was heard), noise releases it. Once her audio flows, nothing is held any more:
talking over her is then an interruption, handled elsewhere.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable


class HeldOutput:
    def __init__(self, hold: Callable[[], bool]) -> None:
        self._hold = hold  # is the learner (maybe) speaking right now?
        self._queue: list[tuple[Callable[[], None], bool]] = []
        self._flowing = False
        self._dropped = False
        self._settled = asyncio.Event()

    @property
    def heard(self) -> bool:
        """Some of her audio went out."""
        return self._flowing

    @property
    def holding(self) -> bool:
        return bool(self._queue)

    def send(self, emit: Callable[[], None], *, audio: bool = False) -> None:
        """Emit now, or keep it in order until the learner turns out not to be speaking."""
        if self._dropped:
            return
        if not self._flowing and (self._queue or self._hold()):
            self._queue.append((emit, audio))
            return
        self._pass(emit, audio)

    def release(self) -> None:
        """The learner is not speaking after all: everything held goes out, in order."""
        if self._dropped or self._hold():
            return
        queue, self._queue = self._queue, []
        for emit, audio in queue:
            self._pass(emit, audio)
        self._settled.set()

    def drop(self) -> None:
        """The reply was cancelled: what was held is never heard."""
        self._dropped = True
        self._queue.clear()
        self._settled.set()

    async def settled(self) -> None:
        """Returns once nothing is held (released or dropped)."""
        while self._queue:
            self._settled.clear()
            await self._settled.wait()

    def _pass(self, emit: Callable[[], None], audio: bool) -> None:
        emit()
        if audio:
            self._flowing = True
