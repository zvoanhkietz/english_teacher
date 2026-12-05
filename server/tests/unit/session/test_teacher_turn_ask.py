"""The main request of a turn (<ask>…</ask>): a beat of silence before it, said a little slower,
and marked for the screen (learners with weak listening lost it, 2026-12-04)."""

import asyncio

from tutor.fakes import FAKE_RATE, FakeLlm, FakeTts
from tutor.llm.base import UserTurn
from tutor.protocol import SpeechAudioHeader, SpeechSegment
from tutor.session.teacher_turn import ASK_PAUSE_MS, TeacherTurn, TurnIO
from tutor.tts.router import TtsRouter


def play(reply: str, pace: str = "A2"):
    en = FakeTts()
    sent: list = []
    audio: list[tuple[SpeechAudioHeader, bytes]] = []
    io = TurnIO(
        send_json=sent.append,
        send_audio=lambda h, b: audio.append((h, b)),
        on_first_audio=lambda: None,
        on_control=lambda _c: None,
        pace=lambda: pace,
    )

    async def llm():
        return FakeLlm(replies=[reply])

    turn = TeacherTurn(1, llm(), TtsRouter(en, FakeTts(), FAKE_RATE), io)
    asyncio.run(turn.run(UserTurn(text="hi")))
    return en, [m for m in sent if isinstance(m, SpeechSegment)], audio


def test_the_request_is_its_own_segment_marked_for_the_screen():
    _en, segments, _audio = play("Oh no, he lost his seat. <ask>Where did he go next?</ask>")
    assert [(s.text, s.ask) for s in segments] == [
        ("Oh no, he lost his seat.", False),
        ("Where did he go next?", True),
    ]


def test_the_request_is_said_one_step_slower():
    en, _segments, _audio = play("Oh, he lost his seat. <ask>Where did he go next?</ask>")
    assert en.paces == ["A2", "A2-slow"]


def test_a_beat_of_silence_comes_before_the_request_and_the_words_wait_for_it():
    _en, _segments, audio = play("Oh, he lost his seat. <ask>Where did he go next?</ask>")
    ask = [(h, b) for h, b in audio if h.segment_id == 1]
    _first, pcm = ask[0]
    pause = bytes(2 * FAKE_RATE * ASK_PAUSE_MS // 1000)
    assert pcm.startswith(pause) and len(pcm) > len(pause)  # the beat, then her words
    spoken = next(h for h, _ in ask if h.words)
    assert spoken.wtimes[0] >= ASK_PAUSE_MS


def test_small_pieces_of_her_voice_go_out_as_half_seconds():
    """VieNeu streams 0.12-0.3 s pieces; each one late on the socket was a stutter (2026-12-05)."""
    _en, _segments, audio = play("One two three four five six seven eight nine ten.")
    sizes = [len(b) / 2 / FAKE_RATE for _h, b in audio]
    assert all(s >= 0.5 for s in sizes[:-1]) and len(sizes) < 5
    words = [w for h, _ in audio for w in h.words]
    assert words[:3] == ["One", "two", "three"]  # nothing lost in the joining


def test_a_turn_that_is_only_the_request_starts_at_once():
    en, _segments, audio = play("<ask>What is your name?</ask>")
    assert audio[0][1] != bytes(len(audio[0][1])) and en.paces == ["A2-slow"]


def test_her_feeling_goes_with_every_sentence_after_it():
    en, _segments, _audio = play(
        '<mood name="happy"/>Yay, you did it all by yourself! <ask>What comes next?</ask>'
    )
    assert en.paces and all(p.endswith("~happy") for p in en.paces)
    assert en.paces[-1] == "A2-slow~happy"


def test_without_a_feeling_the_pace_is_her_level_only():
    en, _segments, _audio = play("You went to the beach. <ask>What did you do there?</ask>")
    assert en.paces == ["A2", "A2-slow"]
