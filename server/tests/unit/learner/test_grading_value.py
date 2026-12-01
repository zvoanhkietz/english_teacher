"""Grading that means something: the examiner checks every round Emma scored live, a
conversation must be good and not only long, an exam needs every skill, the grader knows when the
learner read instead of listening, and a placement test does not place too high (pure)."""

import pytest

from tutor.fakes import FAKE_REPORT
from tutor.learner import challenges as ch
from tutor.learner.checkpoint import FINAL_SKILL_FLOOR, exam_values, judge_final
from tutor.learner.criteria import MissionFacts, judge
from tutor.learner.evaluator import EvalInput, build_eval_prompt
from tutor.learner.evidence import PRON_CURVE, EvidenceInput, lesson_evidence
from tutor.learner.metrics import LessonMetrics
from tutor.learner.models import Turn
from tutor.learner.report import AiReport


def report(**more) -> AiReport:
    return AiReport.model_validate({**FAKE_REPORT, **more})


# ---------- A, C: the examiner's verdict on each round decides ----------
def test_the_examiner_overrules_emma_round_by_round():
    rounds = (
        ch.Round("quick", "What do you do?", 10, solved=True),  # Emma: right, fast
        ch.Round("question", "Where did Tom go?", 10, solved=True),
        ch.Round("vocab", "pillow", 8, hints=1, solved=True),
        ch.Round("story", "part 1", 10, said="and then many many many words", solved=True),
        ch.Round("clarify", "Bring the thing.", 10, solved=True),
        ch.Round("shadow", "I like tea.", 9, percent=88),
        ch.Round("quick", "Where do you live?", 0, solved=False),  # no verdict: Emma's stays
    )
    verdicts = report(
        round_checks=[
            {"round": 1, "verdict": "partly", "why_vi": "sai thì"},  # right meaning, bad grammar
            {"round": 2, "verdict": "wrong"},
            {"round": 3, "verdict": "partly"},
            {"round": 4, "verdict": "wrong"},  # long, but off the story
            {"round": 5, "verdict": "right"},
            {"round": 6, "verdict": "wrong"},  # shadowing is measured: ignored
        ]
    ).round_checks
    out = ch.checked(rounds, verdicts)
    assert [r.points for r in out] == [4, 0, 4, 1, 10, 9, 0]
    assert [r.checked for r in out] == ["partly", "wrong", "partly", "wrong", "right", "", ""]
    assert out[1].solved is False and out[4].solved is True


def test_right_after_emma_said_wrong_gets_a_fair_score_not_a_perfect_one():
    late = ch.Round("quick", "Q", 0, solved=False)
    hidden = ch.Round("vocab", "lamp", 1, hints=5, solved=False)
    verdicts = report(
        round_checks=[{"round": 1, "verdict": "right"}, {"round": 2, "verdict": "right"}]
    ).round_checks
    quick, vocab = ch.checked((late, hidden), verdicts)
    assert quick.points == ch.QUICK_POINTS[1] and vocab.points == ch.VOCAB_POINTS[3]


def test_bad_verdicts_are_dropped_and_never_fail_the_grade():
    checks = report(
        round_checks=[
            {"round": 1, "verdict": "right"},
            {"round": 1, "verdict": "wrong"},  # a second verdict for the same round
            {"round": 0, "verdict": "right"},
            {"round": 2, "verdict": "maybe"},
            "nonsense",
        ]
    ).round_checks
    assert [(c.round, c.verdict) for c in checks] == [(1, "right")]
    assert report(round_checks="none").round_checks == []


# ---------- E: the grader is told which answers were read ----------
def test_the_grader_sees_the_rounds_and_which_answers_were_read():
    turns = (
        Turn("L", 1, "teacher", "Where did Tom go?"),
        Turn("L", 2, "learner", "He went to the market", saw_text=True),
        Turn("L", 3, "learner", "Tôi không hiểu", lang="vi"),
    )
    rounds = (
        ch.Round("question", "Where did Tom go?", 10, solved=True),
        ch.Round("shadow", "I like tea.", 9, said="I like tea", percent=88),
    )
    prompt = build_eval_prompt(
        EvalInput(
            "Kiet",
            "adult",
            "A2",
            turns,
            (),
            LessonMetrics(learner_turns=2, saw_text_share=0.5),
            rounds=rounds,
        )
    )
    assert "L [read]: He went to the market" in prompt and "L [vi]: Tôi không hiểu" in prompt
    assert "transcript on screen: 50%" in prompt
    assert "1. question | Where did Tom go? | Emma: yes" in prompt
    assert "2. shadow | I like tea. | Emma: measured | learner said: I like tea" in prompt


# ---------- B: a conversation is passed by talking well ----------
def talk(**more) -> MissionFacts:
    base = {
        "learner_turns": 10,
        "talk_share": 0.5,
        "graded": True,
        "interaction": 1.5,
        "mean_turn_words": 8.0,
        "goal_reached": True,
    }
    return MissionFacts(**{**base, **more})


def test_enough_turns_of_one_word_do_not_pass_a_conversation():
    assert judge("free_talk", 1, talk()).passed  # A2: eight turns, 40%, good turns
    short = judge("free_talk", 1, talk(mean_turn_words=3.0))
    assert not short.passed and "trung bình 3 từ (cần 5)" in short.why_vi
    weak = judge("free_talk", 1, talk(interaction=0.8))  # still A1 in a conversation at A2
    assert not weak.passed and "tương tác" in weak.why_vi
    unsure = judge("role_play", 1, talk(goal_reached=None))  # the goal must be confirmed
    assert not unsure.passed and "mục tiêu" in unsure.why_vi
    unseen = judge("free_talk", 1, talk(interaction=None))
    assert not unseen.passed


def test_without_claude_a_conversation_is_judged_on_its_length_as_before():
    assert judge("free_talk", 1, talk(graded=False, interaction=None, goal_reached=None)).passed


# ---------- D: an exam needs every skill, sure estimates and its listening answers ----------
def test_one_strong_skill_cannot_carry_a_weak_one_through_an_exam():
    at_goal = {"listening": 2.6, "fluency": 2.6, "grammar": 2.6, "vocabulary": 2.6}
    assert judge_final(at_goal, 2, 10, 70, 90).passed
    lopsided = {**at_goal, "fluency": 3.6, "listening": 1.6}  # average still high
    result = judge_final(lopsided, 2, 10, 70, 90)
    assert not result.passed and result.score >= 70
    assert "Nghe" in result.why_vi and f"từ {FINAL_SKILL_FLOOR}" in result.why_vi


def test_an_unsure_estimate_counts_lower_and_the_listening_questions_count():
    ai = report(
        estimates=[
            {"skill": "grammar", "level": "B1", "within": "mid", "confidence": 1.0},
            {"skill": "fluency", "level": "B1", "within": "mid", "confidence": 0.0},
            {"skill": "listening", "level": "B1", "within": "mid", "confidence": 1.0},
        ]
    )
    asked = tuple(ch.Round("question", f"q{i}", p) for i, p in enumerate((10, 0, 0)))
    values = exam_values(ai, asked, 2, [90, 90, 90], PRON_CURVE)
    assert values["grammar"] == pytest.approx(2.5)
    assert values["fluency"] == pytest.approx(2.1)  # no confidence: 0.4 band lower
    # one question in three: the listening estimate is pulled down
    assert values["listening"] < 2.5 and "pronunciation" in values
    assert "listening" not in exam_values(None, asked[:1], 2, [], PRON_CURVE)


# ---------- G: the placement test places carefully ----------
def test_a_placement_guess_is_trusted_like_a_challenge_and_an_unsure_one_starts_lower():
    ai = report(estimates=[{"skill": "grammar", "level": "B1", "within": "mid", "confidence": 0.4}])
    m = LessonMetrics(learner_turns=10, words=150, saw_text_share=0.0)
    exam = next(e for e in lesson_evidence(EvidenceInput(m, ai, exam=True)) if e.source == "exam")
    placed = next(
        e
        for e in lesson_evidence(EvidenceInput(m, ai, exam=True, placement=True))
        if e.skill == "grammar"
    )
    assert placed.value == pytest.approx(2.5 - 0.6 * 0.5)  # B1 mid, 0.3 lower when unsure
    assert placed.weight < exam.weight
