"""A connection that died without closing is noticed (tutor/keep_alive.py)."""

import asyncio

from tutor.keep_alive import Heard, keep_alive


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def run(heard: Heard, clock: Clock, steps: int, answer_every: int | None) -> tuple[int, object]:
    """Drive keep_alive for at most `steps` pings, the device answering every N pings."""
    pings = 0

    def ping() -> None:
        nonlocal pings
        pings += 1
        if answer_every and pings % answer_every == 0:
            heard.hear(pong=True)

    async def sleep(seconds: float) -> None:
        clock.now += seconds
        if pings >= steps:
            raise TimeoutError

    async def main() -> object:
        try:
            return await keep_alive(ping, heard, sleep, every_s=5, silent_s=60)
        except TimeoutError:
            return None

    silent = asyncio.run(main())
    return pings, silent


def test_a_device_that_keeps_answering_is_never_let_go():
    clock = Clock()
    heard = Heard(clock)
    heard.hear(pong=True)
    pings, silent = run(heard, clock, steps=100, answer_every=1)
    assert pings == 100 and silent is None


def test_a_device_gone_silent_is_let_go_after_a_minute():
    clock = Clock()
    heard = Heard(clock)
    heard.hear(pong=True)
    pings, silent = run(heard, clock, steps=100, answer_every=None)
    assert silent is not None and 60 < silent <= 65
    assert pings == 12  # pinged all the while it waited


def test_a_device_that_never_answered_is_not_judged_by_silence():
    # an app from before the pings (an old tab) never answers: it keeps its connection
    clock = Clock()
    heard = Heard(clock)
    pings, silent = run(heard, clock, steps=50, answer_every=None)
    assert pings == 50 and silent is None


def test_anything_heard_counts_not_only_answers():
    clock = Clock()
    heard = Heard(clock)
    heard.hear(pong=True)
    clock.now += 59
    heard.hear()  # a microphone report, say
    assert heard.silent_s == 0 and heard.answers
