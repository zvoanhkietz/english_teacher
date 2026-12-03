"""A preview transcribed ahead: used only for a recording that added nothing but silence to it."""

import asyncio

import numpy as np
import pytest

from tutor.fakes import FakeStt
from tutor.session.early_stt import EarlySlots, EarlyStt, SttArgs

AUDIO = np.zeros(1600, dtype=np.float32)
ARGS = SttArgs("Hello there", (), False)


async def test_the_preview_transcript_is_used_for_the_same_recording():
    stt = FakeStt(text="I like tea")
    early = EarlyStt(stt, EarlySlots())
    assert early.start("p1", AUDIO, ARGS, busy=False) == "started"
    result = await early.take("p1", ARGS)
    assert result is not None and result.text == "I like tea" and stt.calls == 1


async def test_nothing_is_reused_when_the_learner_went_on_or_anything_changed():
    stt = FakeStt()
    early = EarlyStt(stt, EarlySlots())
    early.start("p1", AUDIO, ARGS, busy=False)
    assert await early.take(None, ARGS) is None  # they spoke again: no early id
    early.start("p2", AUDIO, ARGS, busy=False)
    assert await early.take("p1", ARGS) is None  # another preview
    early.start("p3", AUDIO, ARGS, busy=False)
    assert await early.take("p3", SttArgs("She spoke meanwhile", (), False)) is None
    assert await early.take("p3", ARGS) is None  # each preview serves once


async def test_a_busy_lesson_or_a_busy_mac_transcribes_no_preview():
    slots = EarlySlots(limit=1)
    first, second = EarlyStt(FakeStt(delay_s=0.05), slots), EarlyStt(FakeStt(), slots)
    assert first.start("a", AUDIO, ARGS, busy=True) == "busy"  # a real recording goes first
    assert first.start("a", AUDIO, ARGS, busy=False) == "started"
    assert second.start("b", AUDIO, ARGS, busy=False) == "full"  # another learner's: later
    await first.take("a", ARGS)
    assert slots.running == 0
    assert second.start("b", AUDIO, ARGS, busy=False) == "started"
    second.drop()  # cancelled before it even began
    await asyncio.sleep(0.01)
    assert slots.running == 0  # a dropped preview gives its place back


async def test_a_failed_preview_is_transcribed_again_and_a_stopped_lesson_stops():
    class Broken(FakeStt):
        async def transcribe(self, *args, **kwargs):
            raise RuntimeError("model crashed")

    early = EarlyStt(Broken(), EarlySlots())
    early.start("p1", AUDIO, ARGS, busy=False)
    assert await early.take("p1", ARGS) is None

    slow = EarlyStt(FakeStt(delay_s=1.0), EarlySlots())
    slow.start("p2", AUDIO, ARGS, busy=False)
    waiting = asyncio.create_task(slow.take("p2", ARGS))
    await asyncio.sleep(0.01)
    waiting.cancel()  # the lesson is stopped while it waits
    with pytest.raises(asyncio.CancelledError):
        await waiting
