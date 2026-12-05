"""Emma's voices are made louder on the server, never past full scale (tts/level.py)."""

import numpy as np

from tutor.tts.level import LIMIT, louder


def rms_db(a):
    return 20 * np.log10(np.sqrt(np.mean(a**2)))


def test_quiet_speech_gets_the_gain_it_is_given():
    t = np.linspace(0, 1, 24000, dtype=np.float32)
    quiet = (0.1 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)  # peak -20 dBFS
    out = louder(quiet, 6.0)
    assert abs((rms_db(out) - rms_db(quiet)) - 6.0) < 0.05
    assert out.dtype == np.float32 and out.shape == quiet.shape


def test_peaks_are_bent_below_full_scale_not_clipped():
    loud = np.array([0.0, 0.5, 0.8, 0.95, -0.95, 1.0], dtype=np.float32)
    out = louder(loud, 6.0)
    assert np.all(np.abs(out) < 1.0)
    assert np.all(np.diff(np.abs(out[1:4])) > 0)  # louder stays louder: no flat tops
    assert abs(out[1]) > LIMIT  # 0.5 doubled crosses the knee and is bent, still below 1


def test_no_gain_changes_nothing_and_empty_stays_empty():
    a = np.array([0.1, -0.2, 0.3], dtype=np.float32)
    assert np.array_equal(louder(a, 0.0), a)
    assert louder(np.zeros(0, dtype=np.float32), 6.0).size == 0
