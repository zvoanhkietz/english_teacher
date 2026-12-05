"""How loud Emma's voices are sent.

Learners on phones with the volume at its highest still found her quiet (feedback 2026-12-05).
Measured as the app streams them: Kokoro (English) peaks at -8/-9 dBFS with speech around
-22.5 dBFS RMS, VieNeu (Vietnamese) -6/-7 dBFS peaks and -17.8 dBFS RMS. Speech for phones is
usually around -16 dBFS, so English gets +6 dB and Vietnamese +2 dB by default (settings
voice_en_gain_db / voice_vi_gain_db), which also brings the two voices level with each other. A
soft knee above LIMIT bends the rare louder peak instead of clipping it.
"""

from __future__ import annotations

import numpy as np

from tutor.audio.pcm import Audio

LIMIT = 0.89  # -1 dBFS: below it nothing is changed but the gain


def louder(audio: Audio, gain_db: float) -> Audio:
    """`audio` (float32, -1..1) made `gain_db` louder; what would pass LIMIT is bent smoothly
    towards full scale, never over it."""
    if gain_db == 0.0 or audio.size == 0:
        return audio
    out = audio * np.float32(10 ** (gain_db / 20))
    over = np.abs(out) > LIMIT
    if np.any(over):
        room = 1.0 - LIMIT
        past = (np.abs(out[over]) - LIMIT) / room
        bent = LIMIT + room * past / (1.0 + past)  # always below 1, louder stays louder
        out[over] = np.sign(out[over]) * bent
    return out.astype(np.float32, copy=False)
