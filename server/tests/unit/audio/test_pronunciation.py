import itertools

import numpy as np
import pytest

from tutor.audio import pronunciation as pron
from tutor.audio.pronunciation import EN_PHONES, PhoneScore, WordScore

COL = {name: i + 1 for i, name in enumerate(EN_PHONES)}
WIDTH = len(EN_PHONES) + 1


def view(*frames: dict[str, float]) -> np.ndarray:
    """Log-probabilities, one dict per frame: {"θ": 0.9} (the rest is spread thinly; "_" is
    the blank)."""
    rows = []
    for frame in frames:
        row = np.full(WIDTH, 1e-4)
        for name, p in frame.items():
            row[0 if name == "_" else COL[name]] = p
        rows.append(np.log(row / row.sum()))
    return np.asarray(rows)


def said(*phones: str) -> np.ndarray:
    """A clear recording of `phones`: each sound for two frames, a pause between."""
    frames: list[dict[str, float]] = [{"_": 0.98}]
    for p in phones:
        frames += [{p: 0.97}, {p: 0.97}, {"_": 0.98}]
    return view(*frames)


def test_the_english_view_keeps_only_english_sounds_and_renormalises():
    raw = np.log(np.array([[0.1, 0.2, 0.6, 0.1], [0.25, 0.25, 0.25, 0.25]]))
    out = pron.english_view(raw, [0, 2])  # blank and one sound; the foreign ones are dropped
    assert np.allclose(np.exp(out).sum(axis=1), 1.0)
    assert np.exp(out[0, 1]) == pytest.approx(0.6 / 0.7)


def test_alignment_finds_each_sound_in_order():
    spans = pron.forced_align(said("θ", "ɪ", "ŋ", "k"), [COL[p] for p in ("θ", "ɪ", "ŋ", "k")])
    assert [len(s) for s in spans] == [2, 2, 2, 2]
    assert spans[0] == (1, 2) and spans[3] == (10, 11)
    assert all(a[-1] < b[0] for a, b in itertools.pairwise(spans))  # in order


def test_alignment_handles_a_doubled_sound_and_too_little_audio():
    # "tt" needs a pause between the two: the same sound cannot be entered from itself
    spans = pron.forced_align(said("t", "t"), [COL["t"], COL["t"]])
    assert spans[0] and spans[1] and spans[0][-1] < spans[1][0]
    assert pron.forced_align(view({"t": 0.9}), [COL["t"], COL["s"]]) == ((), ())
    assert pron.forced_align(said("t"), []) == ()


def test_a_doubled_sound_without_room_for_the_pause_between_cannot_be_aligned():
    # two frames hold "t s" but not "t t": the second t needs a frame of silence before it
    two = view({"t": 0.9}, {"t": 0.9})
    assert pron.forced_align(two, [COL["t"], COL["s"]]) != ((), ())
    assert pron.forced_align(two, [COL["t"], COL["t"]]) == ((), ())
    scores = pron.score_phones(two, ("t", "t"))
    assert [s.score for s in scores] == [0.0, 0.0]


def test_clear_speech_scores_high():
    scores = pron.score_phones(said("θ", "ɪ", "ŋ", "k"), ("θ", "ɪ", "ŋ", "k"))
    assert [s.ipa for s in scores] == ["θ", "ɪ", "ŋ", "k"]
    assert all(s.score > 0.9 and s.heard == s.ipa and s.credit == 1.0 for s in scores)


def test_a_swapped_sound_scores_low_and_names_what_was_heard():
    scores = pron.score_phones(said("t", "ɪ", "ŋ", "k"), ("θ", "ɪ", "ŋ", "k"))  # "tink"
    assert scores[0].score < 0.05 and scores[0].heard == "t" and scores[0].credit == 0.0
    assert all(s.score > 0.9 for s in scores[1:])


def test_a_dropped_final_consonant_is_reported_as_left_out():
    scores = pron.score_phones(said("w", "ɛ", "n"), ("w", "ɛ", "n", "t"))  # "wen"
    assert scores[-1].score < 0.05 and scores[-1].heard == ""
    assert all(s.score > 0.9 for s in scores[:-1])


def test_sounds_native_speakers_swap_count_as_the_same():
    assert pron.same_as("ɾ") == {"ɾ", "t", "d"}
    assert pron.same_as("θ") == {"θ"}
    # a flap said as a clear /d/ ("water"), and the end of "happy" said long
    assert pron.score_phones(said("d"), ("ɾ",))[0].score > 0.9
    assert pron.score_phones(said("iː"), ("i",))[0].score > 0.9
    # but "live" said as "leave" is a different vowel
    assert pron.score_phones(said("iː"), ("ɪ",))[0].score < 0.05


def test_an_unsure_sound_gets_half_credit():
    half = view({"_": 0.98}, {"θ": 0.3, "t": 0.3, "s": 0.3}, {"_": 0.98})
    score = pron.score_phones(half, ("θ",))[0]
    assert pron.WEAK <= score.score < pron.GOOD and score.credit == 0.5


def test_audio_too_short_scores_nothing():
    scores = pron.score_phones(view({"t": 0.9}), ("t", "s", "k"))
    assert all(s.score == 0.0 and s.heard == "" for s in scores)


def test_words_and_percent():
    good, weak, off = PhoneScore("a", 0.9, "a"), PhoneScore("b", 0.3, "p"), PhoneScore("c", 0, "")
    result = pron.assemble("ab c", [("ab", ("a", "b")), ("c", ("c",))], [good, weak, off])
    assert [w.word for w in result.words] == ["ab", "c"]
    assert result.words[0].score == 0.75 and result.words[1].score == 0.0
    assert result.percent == 50  # (1 + 0.5 + 0) / 3
    assert pron.assemble("", [], []).percent == 0
    assert WordScore("hm", ()).score == 1.0  # a word with no sounds to judge is not an error


def test_every_english_sound_has_a_column_and_groups_use_real_sounds():
    assert len(set(EN_PHONES)) == len(EN_PHONES)
    for group in pron.SAME:
        assert group <= set(EN_PHONES), group
