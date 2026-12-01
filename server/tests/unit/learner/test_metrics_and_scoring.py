"""Measured numbers and lesson scores (all pure)."""

import pytest

from tutor.fakes import FAKE_REPORT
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
    top = AiReport.model_validate(
        {**FAKE_REPORT, "estimates": [{"skill": "fluency", "level": "C2", "within": "high"}]}
    )
    assert score_lesson(good_metrics(wpm=200, clarity=1.0), top, "A1").overall <= 100
    calm = score_lesson(good_metrics(), None)
    helped = score_lesson(good_metrics(hints=6, vi_turns=4), None)
    assert helped.listening < calm.listening
    assert score_lesson(LessonMetrics(), None).overall == 0


def test_same_input_always_gives_the_same_score():
    ai = AiReport.model_validate(FAKE_REPORT)
    assert score_lesson(good_metrics(), ai) == score_lesson(good_metrics(), ai)


def estimate(level: str, within: str = "mid") -> AiReport:
    skills = ("listening", "fluency", "grammar", "vocabulary", "interaction")
    rows = [{"skill": s, "level": level, "within": within} for s in skills]
    return AiReport.model_validate({**FAKE_REPORT, "estimates": rows, "cefr": level})


def test_a_lesson_score_says_how_the_lesson_was_for_someone_of_that_level():
    from tutor.learner.scoring import ai_parts, relative_score

    assert relative_score(1.5, "A2", "A1") == 60  # the middle of their own band
    assert relative_score(2.5, "A2", "A1") == 100  # a whole band above
    assert relative_score(0.5, "A2", "A1") == 20  # a whole band below
    assert relative_score(9.0, "A2", "A1") == 100 and relative_score(-3.0, "A2", "A1") == 0
    assert relative_score(1.5, None, "A2") == 60  # level unknown: the report's own estimate
    # the same lesson is a good one for an A2 learner and a weak one for a B2 learner
    as_a2 = ai_parts(estimate("B1"), "A2")
    as_b2 = ai_parts(estimate("B1"), "B2")
    assert as_a2["accuracy"] == 100 and as_b2["accuracy"] == 20
    assert set(as_a2) == {"comprehension", "fluency", "accuracy", "range", "interaction"}


def test_being_at_your_level_no_longer_scores_like_being_above_it():
    at_level = score_lesson(good_metrics(), estimate("A2"), "A2")
    above = score_lesson(good_metrics(), estimate("B1"), "A2")
    below = score_lesson(good_metrics(), estimate("A1"), "A2")
    assert below.overall < at_level.overall < above.overall
    assert above.overall - below.overall >= 25


def test_a_report_from_before_the_competency_scale_is_scored_the_old_way():
    old = {k: v for k, v in FAKE_REPORT.items() if k != "estimates"}
    ratings = {"range": 3, "accuracy": 3, "fluency": 3, "interaction": 4, "coherence": 3}
    report = AiReport.model_validate({**old, **ratings, "comprehension": 4})
    parts = score_lesson(good_metrics(), report).parts
    assert parts["accuracy"] == 60 and parts["comprehension"] == 80 and parts["coherence"] == 60


def timed_turn(seq, text, seconds, speech_s, pauses, runs, saw_text=None, lang="en"):
    return Turn(
        "L",
        seq,
        "learner",
        text,
        lang,
        seconds,
        len(text.split()),
        0.9,
        1000,
        speech_s=speech_s,
        pauses=pauses,
        runs=runs,
        saw_text=saw_text,
    )


def test_fluency_is_measured_from_the_turns_that_have_word_timing():
    turns = (
        teacher(1, "What did you do yesterday?"),
        timed_turn(2, "I went to the market with my wife", 6.0, 4.0, 1, 2),
        timed_turn(3, "and we bought some fresh fish", 3.0, 3.0, 0, 1),
        learner(4, "It was good."),  # recorded before timing was kept: left out
        timed_turn(5, "tôi không hiểu", 2.0, 2.0, 0, 1, lang="vi"),  # not English: left out
    )
    m = compute_metrics(turns, (), 120.0)
    assert m.articulation_wpm == 120.0  # 14 words in 7.0 s of speech
    assert m.mean_run_words == pytest.approx(14 / 3, abs=0.05)
    assert m.pause_ratio == pytest.approx(2.0 / 9.0, abs=0.01)  # 2 s of silence in 9 s
    old = compute_metrics((teacher(1, "Hi"), learner(2, "I went to the market.")), (), 60.0)
    assert old.articulation_wpm is None and old.mean_run_words is None and old.pause_ratio is None


def test_vocabulary_and_the_share_of_turns_answered_with_the_transcript_open():
    spoken = " ".join(
        f"I really enjoy negotiating ubiquitous infrastructure number {i}" for i in range(10)
    )
    turns = (
        teacher(1, "Tell me about your work."),
        timed_turn(2, spoken, 30.0, 25.0, 3, 4, saw_text=True),
        timed_turn(3, "Yes I do.", 2.0, 2.0, 0, 1, saw_text=False),
        learner(4, "Okay."),  # not recorded: does not count either way
    )
    m = compute_metrics(turns, (), 300.0)
    assert m.mtld is not None and m.rare_share is not None and m.rare_share > 0.2
    assert m.saw_text_share == 0.5
    assert compute_metrics((learner(1, "Hi there."),), (), 30.0).saw_text_share is None
    assert compute_metrics((learner(1, "Hi there."),), (), 30.0).mtld is None


def test_grammar_corrections_per_100_words_need_enough_words():
    many = tuple(learner(i, "I go to the market with my wife every day") for i in range(1, 7))
    assert compute_metrics(many, (), 300.0, grammar_mistakes=3).errors_per_100 == pytest.approx(5.0)
    assert compute_metrics(many, (), 300.0).errors_per_100 == 0.0
    assert compute_metrics(many[:1], (), 60.0, grammar_mistakes=2).errors_per_100 is None


# ---------- a lesson can only score what it shows ----------
def silent_speaker_lesson() -> LessonMetrics:
    """A real lesson: the phone's speaker gave nothing, the learner read Emma's words on screen
    and said 31 words in five minutes."""
    return LessonMetrics(
        duration_s=286.3,
        learner_turns=5,
        learner_seconds=19.9,
        teacher_seconds=79.2,
        talk_share=0.2,
        words=31,
        wpm=93.7,
        mean_turn_words=6.2,
        clarity=0.814,
        saw_text_share=1.0,
    )


def listening_only(level: str) -> AiReport:
    row = {"skill": "listening", "level": level, "within": "mid", "confidence": 0.5}
    return AiReport.model_validate({**FAKE_REPORT, "estimates": [row], "cefr": level})


def test_twenty_seconds_of_speech_cannot_score_like_a_good_lesson():
    s = score_lesson(silent_speaker_lesson(), listening_only("A1"), "A1")
    assert s.overall <= 30  # it used to be 72
    assert s.cap is not None and s.overall <= s.cap
    assert any("20 giây" in n for n in s.notes)


def test_listening_with_the_words_on_screen_is_reading():
    heard = score_lesson(good_metrics(saw_text_share=0.0), estimate("A2"), "A2")
    half = score_lesson(good_metrics(saw_text_share=0.5), estimate("A2"), "A2")
    read = score_lesson(good_metrics(saw_text_share=1.0), estimate("A2"), "A2")
    assert read.listening < half.listening < heard.listening
    assert read.listening <= 35
    assert any("khung chat" in n for n in read.notes) and heard.notes == ()


def test_how_much_the_learner_speaks_counts_in_speaking():
    quiet = score_lesson(good_metrics(talk_share=0.1), estimate("A2"), "A2")
    talkative = score_lesson(good_metrics(talk_share=0.45), estimate("A2"), "A2")
    assert quiet.speaking < talkative.speaking
    assert quiet.parts["volume"] < talkative.parts["volume"]


def test_a_full_lesson_is_not_capped():
    s = score_lesson(good_metrics(learner_seconds=200.0, talk_share=0.45), estimate("B1"), "A2")
    assert s.cap is None and s.notes == ()
