"""The app's watch on the speech service must outlive anything: lessons are let in on its word."""

import asyncio

import httpx

from tutor.remote_speech import SpeechClient


async def test_the_watch_goes_on_after_a_check_that_blew_up(monkeypatch):
    client = SpeechClient("http://127.0.0.1:9", timeout_s=1.0)
    client.state = "ok"
    calls = 0

    async def check() -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("not an HTTP error")
        client.state = "ok"
        return "ok"

    monkeypatch.setattr(client, "check", check)
    watch = asyncio.create_task(client.watch(every_s=0.01))
    try:
        await asyncio.sleep(0.005)
        assert client.state == "down"  # unknown is not "ok": no lesson starts on a guess
        await asyncio.sleep(0.05)
        assert calls >= 2
        assert client.state == "ok"
        assert not watch.done()
    finally:
        watch.cancel()
        await asyncio.gather(watch, return_exceptions=True)
        await client.aclose()


def _client_answering(replies: list[int]) -> SpeechClient:
    """A client whose /health answers come from `replies` (200: up, else: no answer)."""
    from tutor.speech import wire

    client = SpeechClient("http://speech", timeout_s=1.0)

    def handler(request: httpx.Request) -> httpx.Response:
        status = replies.pop(0)
        if status != 200:
            raise httpx.ConnectError("down", request=request)
        return httpx.Response(200, json={"status": "ok", "contract": wire.CONTRACT})

    client.http = httpx.AsyncClient(
        base_url="http://speech", transport=httpx.MockTransport(handler)
    )
    return client


async def test_one_missed_check_does_not_turn_lessons_away():
    """With four lessons the app may answer late once; three misses in a row mean down."""
    client = _client_answering([200, 0, 200, 0, 0, 0])
    try:
        assert await client.check() == "ok"
        assert await client.check() == "ok"  # one miss
        assert await client.check() == "ok"
        assert [await client.check() for _ in range(3)] == ["ok", "ok", "down"]
    finally:
        await client.aclose()


async def test_her_cached_phrases_are_read_again_when_the_service_comes_back():
    """A speech-only deploy (other voice, gain...) no longer restarts the app."""
    from tutor.tts.base import TtsChunk
    from tutor.tts.phrase_cache import PHRASES

    client = _client_answering([200, 0, 0, 0, 200])
    try:
        await client.check()
        PHRASES.put(("en", "Hi!", "normal"), (TtsChunk(pcm16=b"\0\0"),))
        for _ in range(3):
            await client.check()
        assert client.state == "down" and len(PHRASES) == 1
        assert await client.check() == "ok"
        assert len(PHRASES) == 0
    finally:
        PHRASES.clear()
        await client.aclose()
