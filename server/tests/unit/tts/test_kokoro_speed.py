"""Kokoro is never asked to read slower than it can cleanly: below ~0.89x its long vowels buzz
("Oh" sounded metallic, owner 2026-12-04). The slowness a level asks for is given after the
reading: the audio is made longer, and only what is left after that becomes a pause."""

import pytest

from tutor.speech.engines.kokoro import (
    MAX_STRETCH,
    MIN_SPEED,
    kokoro_speed,
    pause_after_s,
    pitch_ratio,
    stretch_of,
)

NO_STRETCH = 1.0


def test_a_slow_pace_never_reads_below_the_clean_speed():
    for pace in ("A1", "A1-slow", "A1-slow~sad", "A2", "A2-slow", "B1"):
        assert kokoro_speed(pace, 2.0) >= MIN_SPEED


def test_a_natural_pace_is_read_as_before():
    assert kokoro_speed("normal", 0.0) == 1.0
    assert kokoro_speed("normal~happy", 0.0) > 1.0
    assert stretch_of("normal", 2.0) == 1.0 and stretch_of("normal~happy", 0.0) == 1.0


def test_a_beginner_really_hears_her_slower():
    """Raised 2 semitones, 0.89x Kokoro is her natural rate: A1, A2 and B1 all heard that, and
    beginners found her too fast (five notes of the admin page, 2026-12-04/05)."""
    assert 1.0 < stretch_of("B1", 2.0) < stretch_of("A2", 2.0) < stretch_of("A1", 2.0)
    for pace, rate in (("A1", 0.80), ("A2", 0.87), ("B1", 0.94)):
        heard = kokoro_speed(pace, 2.0) * pitch_ratio(2.0) / stretch_of(pace, 2.0)
        assert heard == pytest.approx(rate, abs=0.005)
        assert pause_after_s(3.0, pace, 2.0) == 0.0  # nothing left to make up for


def test_what_stretching_cannot_give_is_still_a_pause():
    assert stretch_of("A1-slow", 2.0) == MAX_STRETCH
    assert 0 < pause_after_s(3.0, "A1-slow", 2.0) < pause_after_s(3.0, "A1-slow", 2.0, NO_STRETCH)


def test_without_stretching_the_lost_slowness_becomes_a_pause_as_before():
    assert stretch_of("A1", 2.0, NO_STRETCH) == 1.0
    assert pause_after_s(3.0, "normal", 2.0, NO_STRETCH) == 0.0
    a2 = pause_after_s(3.0, "A2", 2.0, NO_STRETCH)
    a1 = pause_after_s(3.0, "A1-slow", 2.0, NO_STRETCH)
    assert 0 < a2 < a1 < 1.5
