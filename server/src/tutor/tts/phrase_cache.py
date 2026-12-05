"""Her fixed words, read once and kept: the hello ("Hi Trung! Are you ready to start?"), "Are
you still there?", the goodbyes. They are the same words in the same voice at the same pace
every time, so reading them again only made the learner wait (the hello took 1.8 s to read and
was talked over, monitor 2026-12-03). Claude's words are never kept: they differ every turn.

Kept in this process only (a restart forgets them), at most `LIMIT` lines, the least recently
used going first. Nothing is read ahead: a line is kept the first time it is said, so keeping
costs the Mac no extra work while lessons go on.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import AsyncIterator
from typing import Protocol

import structlog

from tutor.tts.base import TtsChunk
from tutor.tts.sentence_chunker import Segment

log = structlog.get_logger(__name__)

LIMIT = 64  # lines kept (a few seconds of audio each: well under 20 MB)

Key = tuple[str, str, str]  # language, words, pace


class Synth(Protocol):
    @property
    def sample_rate(self) -> int: ...

    def synthesize(self, segment: Segment, pace: str) -> AsyncIterator[TtsChunk]: ...


class PhraseCache:
    def __init__(self, limit: int = LIMIT) -> None:
        self._limit = limit
        self._lines: OrderedDict[Key, tuple[TtsChunk, ...]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: Key) -> tuple[TtsChunk, ...] | None:
        chunks = self._lines.get(key)
        if chunks is None:
            self.misses += 1
            return None
        self._lines.move_to_end(key)
        self.hits += 1
        return chunks

    def put(self, key: Key, chunks: tuple[TtsChunk, ...]) -> None:
        if not chunks:
            return
        self._lines[key] = chunks
        self._lines.move_to_end(key)
        while len(self._lines) > self._limit:
            self._lines.popitem(last=False)

    def clear(self) -> None:
        """Forget every line: the voices may have changed (the speech service restarted)."""
        self._lines.clear()

    def __len__(self) -> int:
        return len(self._lines)


PHRASES = PhraseCache()


class CachedTts:
    """The voice for a turn of fixed words: a line said before comes from the cache, a new
    one is read as usual (streamed as it is read) and kept once it was read to the end."""

    def __init__(self, tts: Synth, cache: PhraseCache = PHRASES) -> None:
        self._tts = tts
        self._cache = cache

    @property
    def sample_rate(self) -> int:
        return self._tts.sample_rate

    async def synthesize(self, segment: Segment, pace: str) -> AsyncIterator[TtsChunk]:
        key: Key = (segment.lang, segment.text.strip(), pace)
        kept = self._cache.get(key)
        if kept is not None:
            log.info("tts.phrase_hit", chars=len(key[1]))
            for chunk in kept:
                yield chunk
            return
        read: list[TtsChunk] = []
        async for chunk in self._tts.synthesize(segment, pace):
            read.append(chunk)
            yield chunk
        # only reached when the whole line was read (not when the turn was cut short)
        self._cache.put(key, tuple(read))
