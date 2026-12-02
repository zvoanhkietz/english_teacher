"""Her first words wait while the learner may be speaking (pure, no audio)."""

import asyncio

from tutor.session.held_output import HeldOutput


def setup(speaking=False):
    state = {"speaking": speaking}
    out: list[str] = []
    held = HeldOutput(lambda: state["speaking"])
    emit = lambda name, audio=False: held.send(lambda: out.append(name), audio=audio)  # noqa: E731
    return state, out, held, emit


def test_nothing_is_held_when_the_learner_is_quiet():
    _, out, held, emit = setup()
    emit("caption")
    emit("audio", True)
    assert out == ["caption", "audio"] and held.heard and not held.holding


def test_her_words_wait_in_order_and_go_out_when_it_was_only_noise():
    state, out, held, emit = setup(speaking=True)
    emit("caption")
    emit("audio", True)
    emit("first-audio")
    assert out == [] and held.holding and not held.heard
    held.release()  # still speaking: nothing moves
    assert out == []
    state["speaking"] = False
    held.release()
    assert out == ["caption", "audio", "first-audio"] and held.heard and not held.holding


def test_once_her_audio_flows_nothing_is_held_again():
    state, out, _, emit = setup()
    emit("audio-1", True)
    state["speaking"] = True  # talking over her now is an interruption, not a hold
    emit("audio-2", True)
    assert out == ["audio-1", "audio-2"]


def test_a_cancelled_reply_is_never_heard():
    state, out, held, emit = setup(speaking=True)
    emit("caption")
    held.drop()
    state["speaking"] = False
    held.release()
    emit("late")
    assert out == [] and not held.heard


async def test_settled_waits_for_the_release_or_the_drop():
    state, _, held, emit = setup(speaking=True)
    await asyncio.wait_for(held.settled(), 0.1)  # nothing held: at once
    emit("audio", True)
    waiting = asyncio.create_task(held.settled())
    await asyncio.sleep(0.01)
    assert not waiting.done()
    state["speaking"] = False
    held.release()
    await asyncio.wait_for(waiting, 0.1)
