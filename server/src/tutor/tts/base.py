"""TTS contracts and the thread->asyncio streaming bridge shared by engines."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from typing import Any, Protocol

from tutor.errors import TtsError
from tutor.threading_utils import SingleThreadModel

PACE = {"slow": 0.85, "normal": 1.0}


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
