"""Measured numbers, scores and the level rule (all pure)."""

from tutor.fakes import FAKE_REPORT
from tutor.learner.level import apply_level
from tutor.learner.metrics import LessonMetrics, compute_metrics
from tutor.learner.models import Turn
from tutor.learner.report import AiReport
from tutor.learner.scoring import curve, score_lesson


def learner(seq, text, seconds=3.0, p=0.9, lang="en", latency=1200):
    return Turn("L", seq, "learner", text, lang, seconds, len(text.split()), p, latency)


def teacher(seq, text):
    return Turn("L", seq, "teacher", text, words=len(text.split()))


def test_a_lesson_without_turns_gives_zeros_not_errors():
    m = compute_metrics((), (), 30.0)
    assert m.learner_turns == 0 and m.wpm is None and m.clarity is None
    assert m.talk_share is None and m.median_latency_ms is None


def test_measures_a_real_looking_lesson():
    turns = (
        teacher(1, "Hi Kiet, how was your weekend?"),
        learner(2, "It was great. I went to the beach.", seconds=4.0, p=0.9),
        teacher(3, "Nice! Who did you go with?"),
        learner(4, "Can you say that again", seconds=2.0, p=0.8, latency=3000),
        learner(5, "Tôi không biết", lang="vi", p=0.5, latency=5000),
        learner(6, "with my wife and", seconds=2.0, p=0.7),
    )
    m = compute_metrics(turns, ("hint", "silence", "hint"), 120.0)
    assert m.learner_turns == 4 and m.words == 8 + 5 + 3 + 4
    assert m.vi_turns == 1 and m.repeat_requests == 1 and m.hints == 2 and m.silences == 1
    assert m.unfinished_turns == 3  # only the first ends a sentence
    assert m.longest_turn_words == 8 and m.median_latency_ms == 2100
    # Vietnamese turn left out; weighted by words: (0.9*8 + 0.8*5 + 0.7*4) / 17
    assert m.clarity == round((0.9 * 8 + 0.8 * 5 + 0.7 * 4) / 17, 3)
    assert 0 < (m.talk_share or 0) < 1


def test_curve_is_flat_outside_and_linear_inside():
    pts = ((0.0, 0.0), (10.0, 100.0))
    assert curve(-5, pts) == 0 and curve(5, pts) == 50 and curve(50, pts) == 100


def good_metrics(**changes) -> LessonMetrics:
    base = {
        "duration_s": 600.0,
        "learner_turns": 20,
        "learner_seconds": 120.0,
        "words": 220,
        "wpm": 110.0,
        "mean_turn_words": 11.0,
        "clarity": 0.9,
        "median_latency_ms": 1500,
    }
    return LessonMetrics(**{**base, **changes})


def test_without_claude_the_score_is_partial_and_measured_only():
    s = score_lesson(good_metrics(), None)
    assert s.partial and "accuracy" not in s.parts and 0 <= s.overall <= 100


def test_with_claude_every_part_is_scored():
    s = score_lesson(good_metrics(), AiReport.model_validate(FAKE_REPORT))
    assert not s.partial
    assert set(s.parts) >= {"fluency", "accuracy", "comprehension", "reaction", "independence"}
    assert (
        s.overall == round(0.6 * s.speaking + 0.4 * s.listening)
        or abs(s.overall - (0.6 * s.speaking + 0.4 * s.listening)) <= 1
    )


def test_scores_stay_within_0_and_100_and_reward_independence():
    best = {k: 5 for k in ("range", "accuracy", "fluency", "interaction", "coherence")}
    top = AiReport.model_validate({**FAKE_REPORT, **best, "comprehension": 5})
    assert score_lesson(good_metrics(wpm=200, clarity=1.0), top).overall <= 100
    calm = score_lesson(good_metrics(), None)
    helped = score_lesson(good_metrics(hints=6, vi_turns=4), None)
    assert helped.listening < calm.listening
    assert score_lesson(LessonMetrics(), None).overall == 0


def test_same_input_always_gives_the_same_score():
    ai = AiReport.model_validate(FAKE_REPORT)
    assert score_lesson(good_metrics(), ai) == score_lesson(good_metrics(), ai)


def test_a_new_profile_takes_the_first_confident_estimate():
    assert apply_level(None, 0.0, (("B1", 0.7),)) == ("B1", 0.7)
    assert apply_level(None, 0.0, (("B1", 0.3),)) == (None, 0.0)
    assert apply_level("A2", 0.5, ()) == ("A2", 0.5)


def test_the_level_moves_one_step_only_when_two_lessons_agree():
    assert apply_level("A2", 0.6, (("B2", 0.8),)) == ("A2", 0.6)  # one lesson is not enough
    assert apply_level("A2", 0.6, (("B2", 0.8), ("B2", 0.7))) == ("B1", 0.8)  # one step
    assert apply_level("B1", 0.6, (("A2", 0.9), ("A2", 0.9))) == ("A2", 0.9)  # down too
    assert apply_level("A2", 0.6, (("B1", 0.8), ("B1", 0.4))) == ("A2", 0.6)  # not sure enough
    assert apply_level("B1", 0.5, (("B1", 0.8),)) == ("B1", 0.8)  # same level: more sure
