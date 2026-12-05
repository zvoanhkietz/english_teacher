"""Speech made longer at the same pitch (WSOLA: waveform-similarity overlap-add).

Kokoro cannot read slowly itself: below ~0.89x it drags long vowels into a metallic buzz
(speech/engines/kokoro.py). So she reads at a speed that is clean, and the slowness a beginner
needs is added here, to the finished audio: short frames of it are laid down a little further
apart than they were cut, each one taken where it continues the last one best, so whole pitch
periods repeat and the voice keeps its pitch and its sound. Nothing is done to the spectrum
(the "robotic" sound of a phase vocoder comes from there).
"""

from __future__ import annotations

import numpy as np

from tutor.audio.pcm import Audio

FRAME_S = 0.020  # one frame: a few pitch periods of a voice
# how far a frame may be moved to fit: half the longest pitch period of a voice (100 Hz)
SEEK_S = 0.005
_TINY = 1e-9


def stretch(audio: Audio, factor: float, sample_rate: int) -> Audio:
    """`audio` made `factor` x longer at the same pitch. A factor of 1 or less, and audio too
    short to cut into frames, are returned as they are (speech is never made faster here)."""
    frame = 2 * round(FRAME_S * sample_rate / 2)
    hop, seek = frame // 2, round(SEEK_S * sample_rate)
    if factor <= 1.0 or len(audio) < 2 * frame + 2 * seek:
        return audio
    length = round(len(audio) * factor)
    count = (length - frame) // hop + 1
    window = np.hanning(frame + 1)[:-1]  # periodic: halves that overlap add up to one
    # `seek` of silence before the audio, and enough after it for the last frame's search
    padded = np.concatenate(
        [np.zeros(seek), audio.astype(np.float64), np.zeros(frame + hop + seek)]
    )
    energy = np.concatenate([[0.0], np.cumsum(padded**2)])
    out = np.zeros(count * hop + frame)
    out[:frame] = window * padded[seek : seek + frame]
    at = seek  # where the last frame laid down starts, in `padded`
    for k in range(1, count):
        follows = padded[at + hop : at + hop + frame]  # what came next in the recording
        first = min(round(k * hop / factor), len(padded) - frame - 2 * seek)
        region = padded[first : first + frame + 2 * seek]
        alike = np.correlate(region, follows, mode="valid")
        loud = (
            energy[first + frame : first + frame + 2 * seek + 1]
            - energy[first : first + 2 * seek + 1]
        )
        at = first + int(np.argmax(alike / np.sqrt(loud + _TINY)))
        out[k * hop : k * hop + frame] += window * padded[at : at + frame]
    return out[:length].astype(np.float32)
