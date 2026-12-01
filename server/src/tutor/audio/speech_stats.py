"""How fluently a turn was spoken, from the time of each word (pure).

Fluency research splits it into speed, breakdown and repair. From Whisper's word timestamps the
first two can be measured: how fast the learner articulates (pauses left out), and how long they
keep going between pauses (the "mean length of run", the measure that follows proficiency most
closely together with speech rate). Filled pauses ("um") cannot: Whisper leaves them out.

A pause is a silence of 0.4 s or more, inside a recording or between two recordings of the
same turn (the microphone cuts a recording after about a second of silence, so the long pauses
are exactly those between recordings).
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass

PAUSE_S = 0.4
TIME_STEP_S = 0.05  # Whisper's word times are not exact: round to this


@dataclass(frozen=True, slots=True)
class SpeechStats:
    words: int = 0
    speech_s: float = 0.0  # time spent speaking, pauses left out
    pauses: int = 0
    pause_s: float = 0.0
    runs: int = 0  # stretches of speech between pauses

    @property
    def articulation_wpm(self) -> float | None:
        return round(self.words / self.speech_s * 60, 1) if self.speech_s > 0 else None

    @property
    def mean_run_words(self) -> float | None:
        return round(self.words / self.runs, 1) if self.runs > 0 else None

    @property
    def pause_ratio(self) -> float | None:
        total = self.speech_s + self.pause_s
        return round(self.pause_s / total, 3) if total > 0 else None


def _step(seconds: float) -> float:
    return round(max(0.0, seconds) / TIME_STEP_S) * TIME_STEP_S


def speech_stats(
    recordings: Sequence[Sequence[tuple[float, float]]], gaps_s: Sequence[float] = ()
) -> SpeechStats:
    """`recordings`: for each recording of the turn, the (start, end) of each word in it.
    `gaps_s`: the silence between one recording and the next (one fewer than recordings)."""
    words = pauses = 0
    speech = pause = 0.0
    spoken = [r for r in recordings if r]
    for recording in spoken:
        words += len(recording)
        speech += sum(_step(end - start) for start, end in recording)
        for (_, before), (after, _) in itertools.pairwise(recording):
            gap = _step(after - before)
            if gap >= PAUSE_S:
                pauses += 1
                pause += gap
            else:
                speech += gap  # a short gap is part of fluent speech
    for gap in list(gaps_s)[: max(0, len(spoken) - 1)]:
        pauses += 1  # the microphone only cuts on a real silence
        pause += max(PAUSE_S, _step(gap))
    return SpeechStats(words, round(speech, 2), pauses, round(pause, 2), pauses + 1 if words else 0)


def combine(parts: Sequence[SpeechStats]) -> SpeechStats:
    """Several turns as one sample (a new turn starts a new run)."""
    return SpeechStats(
        sum(p.words for p in parts),
        round(sum(p.speech_s for p in parts), 2),
        sum(p.pauses for p in parts),
        round(sum(p.pause_s for p in parts), 2),
        sum(p.runs for p in parts),
    )
