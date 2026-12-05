"""The slowness a beginner needs and Kokoro cannot read cleanly is given after the reading:
the audio is made longer at the same pitch."""

import numpy as np

from tutor.audio.pcm import Audio
from tutor.tts.stretch import stretch

RATE = 24000


def tone(hz: float, seconds: float) -> Audio:
    t = np.arange(round(RATE * seconds)) / RATE
    return (0.5 * np.sin(2 * np.pi * hz * t)).astype(np.float32)


def main_hz(audio: Audio) -> float:
    spectrum = np.abs(np.fft.rfft(audio * np.hanning(len(audio))))
    return float(np.argmax(spectrum) * RATE / len(audio))


def test_stretching_makes_it_longer_at_the_same_pitch():
    for hz in (160.0, 220.0, 310.0):  # a woman's voice, low to high
        out = stretch(tone(hz, 1.0), 1.25, RATE)
        assert out.dtype == np.float32
        assert abs(len(out) / RATE - 1.25) < 0.02
        assert abs(main_hz(out) - hz) < 2.0


def test_a_stretched_tone_stays_smooth():
    out = stretch(tone(220.0, 1.0), 1.3, RATE)
    middle = out[2400:-2400]
    frames = middle[: len(middle) // 240 * 240].reshape(-1, 240)
    loudness = np.sqrt((frames**2).mean(axis=1))
    assert loudness.min() > 0.9 * loudness.max()  # no gaps and no doubled patches


def test_a_sound_stays_at_its_place_in_the_sentence():
    quiet = np.zeros(RATE, dtype=np.float32)
    quiet[12000:12240] = tone(220.0, 0.01)  # a short sound in the middle of a second
    out = stretch(quiet, 1.25, RATE)
    loudest = int(np.argmax(np.abs(out)))
    assert abs(loudest / RATE - 0.5 * 1.25) < 0.03


def test_what_needs_no_stretching_is_left_alone():
    audio = tone(220.0, 0.5)
    assert stretch(audio, 1.0, RATE) is audio
    assert stretch(audio, 0.9, RATE) is audio  # it never makes speech faster
    tiny = tone(220.0, 0.01)
    assert stretch(tiny, 1.25, RATE) is tiny  # too short to cut into frames


def test_any_length_and_any_factor_gives_the_length_asked_for():
    noise = np.random.default_rng(7).normal(0, 0.1, 3 * RATE).astype(np.float32)
    for samples in (1400, 1441, 2399, 5000, 24001, 3 * RATE):
        for factor in (1.01, 1.062, 1.148, 1.25, 1.3, 1.6):
            out = stretch(noise[:samples], factor, RATE)
            assert len(out) == round(samples * factor)
            assert np.isfinite(out).all() and np.abs(out).max() <= np.abs(noise).max() * 1.5
