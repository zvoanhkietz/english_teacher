import json
from types import SimpleNamespace

import numpy as np

from tutor.session.journal import FileJournal, NullJournal
from tutor.speech.engines.kokoro import pitch_ratio, raise_pitch, word_timings


def test_file_journal_writes_one_json_line_per_event(tmp_path):
    j = FileJournal(tmp_path / "logs")
    j.write("ignored")  # nothing open yet
    j.start_lesson()
    j.write("stt", text="Xin chào", mean_p=0.9)
    j.write("teacher.reply", said="Hi!")
    j.close()
    lines = j.path.read_text(encoding="utf-8").splitlines()
    records = [json.loads(x) for x in lines]
    assert [r["event"] for r in records] == ["stt", "teacher.reply"]
    assert records[0]["text"] == "Xin chào" and "t" in records[0]


def test_null_journal_is_silent():
    n = NullJournal()
    n.start_lesson()
    n.write("x", a=1)
    n.close()


def test_raise_pitch_shortens_by_ratio_and_raises_frequency():
    sr = 24000
    t = np.arange(sr) / sr
    tone = np.sin(2 * np.pi * 200 * t).astype(np.float32)
    ratio = pitch_ratio(12)  # one octave
    assert ratio == 2.0
    up = raise_pitch(tone, ratio)
    assert abs(len(up) - sr / 2) < 50
    spectrum = np.abs(np.fft.rfft(up))
    peak_hz = np.argmax(spectrum) * sr / len(up)
    assert abs(peak_hz - 400) < 10
    assert raise_pitch(tone, 1.0) is tone


def test_word_timings_follow_the_pitch_speedup():
    tok = SimpleNamespace(text="Hello", start_ts=1.0, end_ts=1.5)
    (w,) = word_timings([tok], offset_s=0.0, time_scale=0.5)
    assert (w.start_ms, w.duration_ms) == (500, 250)


def test_old_debug_recordings_are_pruned(tmp_path):
    import os
    import time

    from tutor.session.screening import prune_debug_audio

    old, new = tmp_path / "old.wav", tmp_path / "new.wav"
    old.write_bytes(b"x")
    new.write_bytes(b"x")
    week_ago = time.time() - 8 * 86400
    os.utime(old, (week_ago, week_ago))
    assert prune_debug_audio(tmp_path) == 1
    assert not old.exists() and new.exists()
    assert prune_debug_audio(None) == 0 and prune_debug_audio(tmp_path / "none") == 0
