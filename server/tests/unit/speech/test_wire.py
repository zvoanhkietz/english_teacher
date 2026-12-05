"""What the app and the speech service send each other (tutor/speech/wire.py)."""

import numpy as np
import pytest

from tutor.audio.pronunciation import PhoneScore, PronResult, WordScore
from tutor.audio.stt import SttResult, Word
from tutor.speech import wire
from tutor.tts.base import TtsChunk, WordTiming

HEARD = SttResult(
    "I went to the market.",
    "en",
    0.97,
    (Word("I", 0.0, 0.2, 0.99), Word("went", 0.25, 0.5, 0.42)),
    raw_text="I go to the market.",
    drop_reason="",
    no_speech_prob=0.013,
    avg_logprob=-0.31,
)


def test_a_frame_carries_a_json_head_and_raw_bytes():
    frame = wire.pack({"text": "xin chào", "n": 3}, b"\x00\x01\x02")
    assert wire.unpack(frame) == ({"text": "xin chào", "n": 3}, b"\x00\x01\x02")
    assert wire.unpack(wire.pack({})) == ({}, b"")


@pytest.mark.parametrize(
    "frame",
    [
        b"",
        b"\x01\x00",  # shorter than the length itself
        b"\xff\xff\xff\x7f{}",  # a head longer than the frame
        b"\x05\x00\x00\x00nope!",  # not JSON
        b"\x02\x00\x00\x00[]",  # JSON, but not an object
    ],
)
def test_a_broken_frame_is_refused(frame):
    with pytest.raises(wire.WireError):
        wire.unpack(frame)


def test_a_head_too_large_is_not_packed():
    with pytest.raises(wire.WireError):
        wire.pack({"text": "x" * (wire.MAX_HEAD_BYTES + 1)})


def test_what_was_heard_comes_back_whole_with_its_diagnostics():
    back = wire.stt_from_json(wire.stt_to_json(HEARD))
    assert back == HEARD
    # the fields left out of equality are what the lesson journal reads
    assert back.raw_text == HEARD.raw_text
    assert back.no_speech_prob == HEARD.no_speech_prob
    assert back.avg_logprob == HEARD.avg_logprob
    assert back.words[1].p == 0.42


def test_a_dropped_utterance_keeps_why_it_was_dropped():
    dropped = SttResult("", "en", 0.5, (), raw_text="Thank you.", drop_reason="hallucination")
    back = wire.stt_from_json(wire.stt_to_json(dropped))
    assert back.is_empty
    assert (back.raw_text, back.drop_reason) == ("Thank you.", "hallucination")
    assert back.no_speech_prob is None and back.avg_logprob is None


def test_a_pronunciation_result_comes_back_whole_and_none_stays_none():
    result = PronResult(
        "think so",
        (
            WordScore("think", (PhoneScore("θ", 0.2, "t"), PhoneScore("ɪ", 0.9, "ɪ"))),
            WordScore("so", ()),
        ),
    )
    back = wire.pron_from_json(wire.pron_to_json(result))
    assert back == result
    assert back is not None and back.percent == result.percent
    assert wire.pron_from_json(wire.pron_to_json(None)) is None


def test_a_piece_of_her_voice_comes_back_with_its_word_timings():
    chunk = TtsChunk(
        b"\x01\x00\x02\x00", (WordTiming("Hello", 0, 180), WordTiming("there", 200, 240))
    )
    assert wire.chunk_from_frame(wire.chunk_to_frame(chunk)) == chunk
    silent = TtsChunk(bytes(8))
    assert wire.chunk_from_frame(wire.chunk_to_frame(silent)) == silent


def test_a_failure_in_the_middle_of_her_voice_is_told_as_such():
    with pytest.raises(wire.SpeechFailed, match="kokoro broke"):
        wire.chunk_from_frame(wire.error_frame("kokoro broke"))


def test_the_stream_is_read_back_whatever_the_size_of_the_pieces_it_arrives_in():
    chunks = [TtsChunk(bytes([i]) * (2 * i + 2), (WordTiming(f"w{i}", i, 10),)) for i in range(4)]
    stream = b"".join(wire.stream_part(wire.chunk_to_frame(c)) for c in chunks)
    for size in range(1, len(stream) + 1):
        reader = wire.FrameReader()
        frames = []
        for at in range(0, len(stream), size):
            frames.extend(reader.feed(stream[at : at + size]))
        assert [wire.chunk_from_frame(f) for f in frames] == chunks
        assert reader.pending == 0


def test_a_stream_that_stops_in_the_middle_of_a_piece_shows_it():
    stream = wire.stream_part(wire.chunk_to_frame(TtsChunk(b"\x00" * 10)))
    reader = wire.FrameReader()
    assert reader.feed(stream[:-3]) == []
    assert reader.pending > 0


def test_a_piece_announced_larger_than_allowed_is_refused():
    reader = wire.FrameReader()
    with pytest.raises(wire.WireError):
        reader.feed((wire.MAX_PART_BYTES + 1).to_bytes(4, "little"))


def test_audio_goes_as_float32_and_comes_back_the_same():
    audio = np.linspace(-1, 1, 1600, dtype=np.float32)
    back = wire.audio_from_bytes(wire.audio_to_bytes(audio))
    assert back.dtype == np.float32 and np.array_equal(back, audio)
    with pytest.raises(wire.WireError):
        wire.audio_from_bytes(b"\x00\x01\x02")
    with pytest.raises(wire.WireError):
        wire.audio_from_bytes(bytes(wire.MAX_AUDIO_BYTES + 4))


def test_a_reply_missing_a_field_is_refused_not_guessed():
    with pytest.raises(wire.WireError):
        wire.stt_from_json({"text": "hi"})
    with pytest.raises(wire.WireError):
        wire.pron_from_json({"result": {"text": "hi"}})
