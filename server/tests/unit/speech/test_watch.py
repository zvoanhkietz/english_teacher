"""The app's watch on the speech service must outlive anything: lessons are let in on its word."""

import asyncio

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
