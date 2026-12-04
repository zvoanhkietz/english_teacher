"""Kokoro is never asked to read slower than it can cleanly: below ~0.89x its long vowels buzz
("Oh" sounded metallic, owner 2026-12-04). The slowness a level asks for becomes a pause."""

from tutor.tts.kokoro_engine import MIN_SPEED, kokoro_speed, pause_after_s


def test_a_slow_pace_never_reads_below_the_clean_speed():
    for pace in ("A1", "A1-slow", "A1-slow~sad", "A2", "A2-slow", "B1"):
        assert kokoro_speed(pace, 2.0) >= MIN_SPEED


def test_a_natural_pace_is_read_as_before():
    assert kokoro_speed("normal", 0.0) == 1.0
    assert kokoro_speed("normal~happy", 0.0) > 1.0


def test_the_lost_slowness_becomes_a_pause_after_the_sentence():
    assert pause_after_s(3.0, "normal", 2.0) == 0.0
    a2, a1 = pause_after_s(3.0, "A2", 2.0), pause_after_s(3.0, "A1-slow", 2.0)
    assert 0 < a2 < a1 < 1.5
