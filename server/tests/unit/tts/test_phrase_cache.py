"""Her fixed words are read once and kept; Claude's words never are."""

import asyncio

from tutor.fakes import FAKE_RATE, FakeTts
from tutor.tts.phrase_cache import CachedTts, PhraseCache
from tutor.tts.router import TtsRouter
from tutor.tts.sentence_chunker import Segment

HELLO = Segment("en", "Hi Trung! Are you ready to start?")


def router(engine):
    return TtsRouter(engine, engine, FAKE_RATE)


async def read(tts, segment, pace="A2"):
    return [c async for c in tts.synthesize(segment, pace)]


async def test_a_line_said_before_comes_from_the_cache_exactly_as_read():
    engine = FakeTts()
    cache = PhraseCache()
    first = await read(CachedTts(router(engine), cache), HELLO)
    again = await read(CachedTts(router(engine), cache), HELLO)
    assert again == first and len(engine.calls) == 1  # read once
    assert (cache.hits, cache.misses) == (1, 1)


async def test_another_pace_or_language_is_another_line():
    engine = FakeTts()
    cache = PhraseCache()
    await read(CachedTts(router(engine), cache), HELLO, "A2")
    await read(CachedTts(router(engine), cache), HELLO, "A2-slow")
    await read(CachedTts(router(engine), cache), Segment("vi", HELLO.text), "A2")
    assert len(engine.calls) == 3


async def test_a_line_cut_short_is_not_kept():
    engine = FakeTts(delay_s=0.05)
    cache = PhraseCache()
    reading = CachedTts(router(engine), cache).synthesize(HELLO, "A2")
    await reading.__anext__()  # the learner talked over her after the first piece
    await reading.aclose()
    assert len(cache) == 0
    await read(CachedTts(router(engine), cache), HELLO)
    assert len(engine.calls) == 2 and len(cache) == 1


async def test_the_least_recently_used_line_goes_first():
    engine = FakeTts()
    cache = PhraseCache(limit=2)
    tts = CachedTts(router(engine), cache)
    for words in ("one two three", "four five six", "one two three", "seven eight nine"):
        await read(tts, Segment("en", words))
    assert len(cache) == 2
    await read(tts, Segment("en", "one two three"))  # kept: used recently
    await read(tts, Segment("en", "four five six"))  # gone: read again
    assert engine.calls.count("four five six") == 2 and engine.calls.count("one two three") == 1
    await asyncio.sleep(0)
