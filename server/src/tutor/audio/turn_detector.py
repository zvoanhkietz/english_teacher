"""End-of-turn detection: what the lesson asks of a detector. The model (pipecat Smart Turn
v3.2) is in tutor/speech/engines/smart_turn.py."""

from __future__ import annotations

from typing import Protocol

import numpy as np

from tutor.audio.pcm import Audio

WINDOW_SECONDS = 8
SAMPLE_RATE = 16000


class TurnDetector(Protocol):
    async def completion_probability(self, turn_audio: Audio) -> float: ...


def last_window(audio: Audio, seconds: int = WINDOW_SECONDS) -> Audio:
    """Keep the last N seconds; pad with zeros at the *beginning* (as upstream does)."""
    n = seconds * SAMPLE_RATE
    if len(audio) >= n:
        return audio[-n:]
    return np.pad(audio, (n - len(audio), 0))
