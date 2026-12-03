"""TTS contracts and the thread->asyncio streaming bridge shared by engines."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from typing import Any, Protocol

from tutor.errors import TtsError
from tutor.threading_utils import SingleThreadModel

# How fast she speaks English, as a share of her natural rate. The learner's level sets it:
# a beginner needs every word, and the rate rises with the level until it is natural at B2.
# "Slow" is one step slower still, for when they ask her to slow down or lose the thread.
LEVEL_SPEED = {"A1": 0.80, "A2": 0.87, "B1": 0.94}
NATURAL = 1.0
SLOWER = 0.9
# someone whose level is not known yet (the placement test) is spoken to like an A2 learner
UNKNOWN_LEVEL = "A2"


def pace_for(level: str | None, slow: bool = False) -> str:
    """The name of the pace for a learner of `level` (a CEFR level, or None when unknown)."""
    base = (level or UNKNOWN_LEVEL).upper()
    if base not in LEVEL_SPEED:
        return "slow" if slow else "normal"  # B2 and above: her natural rate
    return f"{base}-slow" if slow else base


PACE = {
    "normal": NATURAL,
    "slow": round(NATURAL * SLOWER, 3),
    **dict(LEVEL_SPEED),
    **{f"{level}-slow": round(speed * SLOWER, 3) for level, speed in LEVEL_SPEED.items()},
}


def slower(pace: str) -> str:
    """One step slower than `pace`, never two: the main request of a turn is said this way."""
    if pace == "slow" or pace.endswith("-slow"):
        return pace
    return f"{pace}-slow" if pace in LEVEL_SPEED else "slow"


def speed_of(pace: str) -> float:
    return PACE.get(pace, NATURAL)


@dataclass(frozen=True, slots=True)
class WordTiming:
    word: str
    start_ms: int
    duration_ms: int


@dataclass(frozen=True, slots=True)
class TtsChunk:
    pcm16: bytes
    words: tuple[WordTiming, ...] = ()


class TtsEngine(Protocol):
    sample_rate: int

    def synthesize(self, text: str, pace: str) -> AsyncIterator[TtsChunk]: ...


_DONE = object()


async def stream_from_thread[M](
    model: SingleThreadModel[M], produce: Callable[[M, threading.Event], Iterator[TtsChunk]]
) -> AsyncIterator[TtsChunk]:
    """Run a blocking chunk generator on the model thread and yield chunks as they arrive.

    Closing the async iterator (e.g. on barge-in) sets `stop`, so the producer quits
    between chunks instead of synthesising the rest of the sentence.
    """
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[Any] = asyncio.Queue()
    stop = threading.Event()

    def run(m: M) -> None:
        try:
            for chunk in produce(m, stop):
                if stop.is_set():
                    break
                loop.call_soon_threadsafe(queue.put_nowait, chunk)
        except Exception as exc:  # surfaced to the consumer below
            loop.call_soon_threadsafe(queue.put_nowait, exc)
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, _DONE)

    model.submit(run)
    try:
        while True:
            item = await queue.get()
            if item is _DONE:
                return
            if isinstance(item, Exception):
                raise TtsError(str(item)) from item
            yield item
    finally:
        stop.set()
