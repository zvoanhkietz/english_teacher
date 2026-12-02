"""The learner's voice arrives compressed (Ogg Opus) and is read back as speech samples."""

import io
import math
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from tutor.audio.pcm import STT_SAMPLE_RATE, opus_from_bytes

FIXTURE = Path(__file__).parents[2] / "fixtures" / "chrome-opus-16k.ogg"


def tone(seconds: float = 1.0, rate: int = STT_SAMPLE_RATE) -> np.ndarray:
    """The sound in the fixture: a rising tone (300 -> 1500 Hz) that swells and fades."""
    t = np.arange(int(seconds * rate)) / rate
    wave = 0.4 * np.sin(math.pi * t) * np.sin(2 * math.pi * (300 * t + 600 * t * t))
    return wave.astype(np.float32)


def opus(audio: np.ndarray, rate: int = STT_SAMPLE_RATE) -> bytes:
    out = io.BytesIO()
    sf.write(out, audio, rate, format="OGG", subtype="OPUS")
    return out.getvalue()


def test_a_recording_made_by_chrome_comes_back_whole_and_in_time():
    audio = opus_from_bytes(FIXTURE.read_bytes(), max_seconds=60)
    assert audio.dtype == np.float32
    assert len(audio) == STT_SAMPLE_RATE  # exactly the second that was recorded
    # same sound, not shifted: Chrome's own warm-up figure would move it by 4 ms (corr 0.2)
    assert np.corrcoef(audio, tone())[0, 1] > 0.98


def test_another_rate_is_brought_to_the_speech_rate():
    audio = opus_from_bytes(opus(tone(rate=48000), 48000), max_seconds=60)
    assert abs(len(audio) - STT_SAMPLE_RATE) <= 1


def test_a_recording_longer_than_allowed_is_refused_without_reading_it_all():
    with pytest.raises(ValueError, match="too long"):
        opus_from_bytes(opus(tone(2.0)), max_seconds=1)


@pytest.mark.parametrize("payload", [b"", b"not audio at all", b"OggS" + bytes(40)])
def test_bytes_that_are_not_a_recording_are_refused(payload):
    with pytest.raises(ValueError):
        opus_from_bytes(payload, max_seconds=60)


def test_another_kind_of_audio_file_is_refused():
    out = io.BytesIO()
    sf.write(out, tone(), STT_SAMPLE_RATE, format="WAV")
    with pytest.raises(ValueError, match="not an Ogg Opus"):
        opus_from_bytes(out.getvalue(), max_seconds=60)
