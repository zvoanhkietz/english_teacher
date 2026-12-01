"""Fluency numbers from word timestamps (pure)."""

import pytest

from tutor.audio.speech_stats import PAUSE_S, SpeechStats, combine, speech_stats


def words(*times: float, each: float = 0.3) -> list[tuple[float, float]]:
    return [(t, t + each) for t in times]


def test_fluent_speech_is_one_run_without_pauses():
    stats = speech_stats([words(0.0, 0.35, 0.7, 1.05, 1.4, 1.75)])
    assert (stats.words, stats.pauses, stats.runs) == (6, 0, 1)
    assert stats.speech_s == pytest.approx(2.05)  # first word's start to last word's end
    assert stats.mean_run_words == 6 and stats.pause_ratio == 0
    assert stats.articulation_wpm == pytest.approx(6 / 2.05 * 60, abs=0.1)


def test_a_silence_inside_a_recording_is_a_pause_and_splits_the_run():
    stats = speech_stats([words(0.0, 0.35, 0.7) + words(2.0, 2.35, 2.7)])
    assert stats.pauses == 1 and stats.runs == 2 and stats.mean_run_words == 3
    assert stats.pause_s == pytest.approx(1.0)  # from 1.0 to 2.0
    assert stats.speech_s == pytest.approx(2.0)  # two stretches of 1.0 s
    assert stats.pause_ratio == pytest.approx(1 / 3, abs=0.01)


def test_a_gap_shorter_than_a_pause_is_fluent_speech():
    just_under = speech_stats([words(0.0) + words(0.3 + PAUSE_S - 0.1)])
    assert just_under.pauses == 0 and just_under.runs == 1
    at = speech_stats([words(0.0) + words(0.3 + PAUSE_S)])
    assert at.pauses == 1


def test_the_silence_between_two_recordings_of_one_turn_is_a_pause():
    stats = speech_stats([words(0.0, 0.35), words(0.0, 0.35, 0.7)], gaps_s=[1.3])
    assert (stats.words, stats.pauses, stats.runs) == (5, 1, 2)
    assert stats.pause_s == pytest.approx(1.3)
    # the microphone cut there, so it counts even when the measured gap looks tiny
    cut = speech_stats([words(0.0), words(0.0)], gaps_s=[0.0])
    assert cut.pauses == 1 and cut.pause_s == pytest.approx(PAUSE_S)


def test_empty_recordings_and_odd_timestamps_do_no_harm():
    assert speech_stats([]) == SpeechStats()
    assert speech_stats([[], []], gaps_s=[2.0]) == SpeechStats()
    assert SpeechStats().articulation_wpm is None and SpeechStats().mean_run_words is None
    assert SpeechStats().pause_ratio is None
    backwards = speech_stats([[(1.0, 0.5), (0.2, 0.9)]])  # Whisper sometimes overlaps words
    assert backwards.words == 2 and backwards.pauses == 0 and backwards.speech_s >= 0


def test_turns_add_up_and_each_turn_starts_a_new_run():
    a = speech_stats([words(0.0, 0.35, 0.7)])
    b = speech_stats([words(0.0, 0.35) + words(2.0)])
    both = combine([a, b])
    assert (both.words, both.pauses, both.runs) == (6, 1, 3)
    assert both.mean_run_words == 2
    assert combine([]) == SpeechStats()
