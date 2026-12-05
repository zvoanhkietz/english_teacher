"""One graded lesson as evidence about the six skills (pure)."""

import pytest

from tutor.fakes import FAKE_REPORT
from tutor.learner import evidence as ev
from tutor.learner.challenges import Round
from tutor.learner.evidence import EvidenceInput, lesson_evidence
from tutor.learner.metrics import LessonMetrics
from tutor.learner.report import AiReport


def metrics(**changes) -> LessonMetrics:
    base = {"learner_turns": 12, "words": 150, "wpm": 95.0, "hints": 0, "vi_turns": 0}
    return LessonMetrics(**{**base, **changes})


def report(level: str = "B1", within: str = "mid", confidence: float = 1.0) -> AiReport:
    skills = ("listening", "fluency", "grammar", "vocabulary", "interaction")
    rows = [
        {"skill": s, "level": level, "within": within, "confidence": confidence} for s in skills
    ]
    return AiReport.model_validate({**FAKE_REPORT, "estimates": rows})


def by_skill(found, source: str | None = None) -> dict:
    return {e.skill: e for e in found if source is None or e.source == source}


def test_the_graders_estimate_becomes_evidence_on_the_absolute_scale():
    found = by_skill(
        lesson_evidence(EvidenceInput(metrics(saw_text_share=0.0), report())), "ai_free"
    )
    assert set(found) == {"listening", "fluency", "grammar", "vocabulary", "interaction"}
    assert found["grammar"].value == 2.5  # B1, mid
    assert found["grammar"].weight == pytest.approx(ev.SOURCE_AI_FREE)
    assert "pronunciation" not in found  # she cannot hear it


def test_a_mission_is_trusted_more_than_free_talk_and_an_exam_most():
    free = by_skill(lesson_evidence(EvidenceInput(metrics(), report())))["grammar"]
    mission = lesson_evidence(EvidenceInput(metrics(), report(), mission_type="role_play"))
    exam = lesson_evidence(EvidenceInput(metrics(), report(), mission_type="role_play", exam=True))
    assert free.weight < by_skill(mission, "ai_mission")["grammar"].weight
    assert by_skill(exam, "exam")["grammar"].weight == pytest.approx(1.0)


def test_an_unsure_estimate_counts_for_less():
    sure = by_skill(lesson_evidence(EvidenceInput(metrics(), report(confidence=1.0))))["grammar"]
    unsure = by_skill(lesson_evidence(EvidenceInput(metrics(), report(confidence=0.0))))["grammar"]
    assert unsure.weight == pytest.approx(sure.weight / 2)


def test_help_costs_weight_down_to_a_floor():
    assert ev.help_factor(metrics()) == 1.0
    assert ev.help_factor(metrics(hints=3)) == pytest.approx(0.85**3)
    assert ev.help_factor(metrics(hints=2, vi_turns=1)) == pytest.approx(0.85**3)
    assert ev.help_factor(metrics(hints=50)) == ev.HELP_FLOOR
    assert ev.help_factor(metrics(hints=3), count_hints=False) == 1.0


def test_too_little_speech_is_weak_evidence_for_the_speaking_skills_only():
    assert (
        ev.sample_factor(30) == 0.25 and ev.sample_factor(500) == 1.0 and ev.sample_factor(0) == 0
    )
    few = by_skill(
        lesson_evidence(EvidenceInput(metrics(words=30, saw_text_share=0.0), report())), "ai_free"
    )
    many = by_skill(
        lesson_evidence(EvidenceInput(metrics(words=150, saw_text_share=0.0), report())), "ai_free"
    )
    assert few["grammar"].weight == pytest.approx(many["grammar"].weight * 0.25)
    assert few["listening"].weight == many["listening"].weight
    silent = lesson_evidence(
        EvidenceInput(metrics(words=0, wpm=None, saw_text_share=0.0), report())
    )
    assert set(by_skill(silent)) == {"listening"}  # nothing was said: nothing to judge speaking by


def test_listening_while_reading_the_transcript_is_worth_less():
    assert ev.listening_factor(0.0) == 1.0 and ev.listening_factor(1.0) == pytest.approx(0.3)
    blind = by_skill(
        lesson_evidence(EvidenceInput(metrics(saw_text_share=0.0), report())), "ai_free"
    )
    reading = by_skill(
        lesson_evidence(EvidenceInput(metrics(saw_text_share=1.0), report())), "ai_free"
    )
    assert reading["listening"].weight == pytest.approx(blind["listening"].weight * 0.3)
    assert reading["grammar"].weight == blind["grammar"].weight  # reading does not help grammar


def rounds(kind: str, *points: int) -> tuple[Round, ...]:
    return tuple(Round(kind, f"q{i}", p) for i, p in enumerate(points))


def test_a_scored_challenge_is_evidence_for_the_skill_it_trains():
    data = EvidenceInput(
        metrics(saw_text_share=0.0),
        None,
        rounds("question", 10, 10, 0, 10),
        "listen_story",
        band=2,
    )
    (found,) = [e for e in lesson_evidence(data) if e.source == "challenge"]
    assert found.skill == "listening" and found.weight == pytest.approx(ev.SOURCE_CHALLENGE)
    assert found.value == pytest.approx(2.5 + 0.15 * 1.25)  # 75 points: above the middle of B1
    assert "75" in found.detail


def test_a_challenge_pitched_higher_proves_more_and_a_failed_one_pulls_down():
    passed_a2 = EvidenceInput(metrics(), None, rounds("quick", 10, 10, 7, 7), "quick_fire", band=1)
    passed_b1 = EvidenceInput(metrics(), None, rounds("quick", 10, 10, 7, 7), "quick_fire", band=2)
    failed_b1 = EvidenceInput(metrics(), None, rounds("quick", 0, 0, 4, 0), "quick_fire", band=2)
    value = lambda d: by_skill(lesson_evidence(d), "challenge")["grammar"].value  # noqa: E731
    assert value(passed_b1) == pytest.approx(value(passed_a2) + 1.0)
    assert value(failed_b1) < 2.0  # failing a B1 challenge is evidence of being below B1


def test_a_short_challenge_and_hints_count_for_less_but_not_twice_in_the_word_game():
    two = EvidenceInput(metrics(), None, rounds("quick", 10, 10), "quick_fire")
    assert by_skill(lesson_evidence(two), "challenge")["grammar"].weight == pytest.approx(0.4)
    hinted = EvidenceInput(metrics(hints=3), None, rounds("vocab", 8, 6, 4, 10), "vocab_guess")
    assert by_skill(lesson_evidence(hinted), "challenge")["vocabulary"].weight == pytest.approx(0.8)
    spoken_vi = EvidenceInput(
        metrics(vi_turns=2), None, rounds("vocab", 8, 6, 4, 10), "vocab_guess"
    )
    assert by_skill(lesson_evidence(spoken_vi), "challenge")["vocabulary"].weight < 0.8


def test_pronunciation_comes_only_from_measured_sounds():
    none = lesson_evidence(EvidenceInput(metrics(), report(), mission_type="shadowing"))
    assert "pronunciation" not in by_skill(none)
    # shadowing rounds without the phoneme scorer are words heard, not sounds: no evidence
    words_only = EvidenceInput(metrics(), None, rounds("shadow", 9, 9, 9, 9), "shadowing")
    assert "pronunciation" not in by_skill(lesson_evidence(words_only))
    measured = EvidenceInput(metrics(), None, pron_percents=(75, 75, 75, 75))
    found = by_skill(lesson_evidence(measured))["pronunciation"]
    assert found.value == pytest.approx(2.0) and found.weight == pytest.approx(0.5)
    assert "75%" in found.detail
    one = by_skill(lesson_evidence(EvidenceInput(metrics(), None, pron_percents=(90,))))
    assert one["pronunciation"].weight == pytest.approx(0.125)  # one sentence says little


def test_speaking_rate_is_measured_evidence_for_fluency():
    found = by_skill(lesson_evidence(EvidenceInput(metrics(wpm=95.0), None)), "measured")["fluency"]
    assert found.value == pytest.approx(2.0) and found.weight == pytest.approx(0.5)
    assert found.detail == "95 từ/phút"
    slow = by_skill(lesson_evidence(EvidenceInput(metrics(wpm=55.0), None)), "measured")["fluency"]
    assert slow.value < 1.0


def test_a_lesson_with_nothing_to_judge_gives_no_evidence():
    assert lesson_evidence(EvidenceInput(LessonMetrics())) == ()


def test_an_old_report_gives_weak_evidence_around_the_level_it_was_graded_at():
    old = {k: v for k, v in FAKE_REPORT.items() if k != "estimates"}
    ratings = {"range": 3, "accuracy": 2, "fluency": 4, "interaction": 5, "comprehension": 3}
    found = by_skill(ev.legacy_evidence(AiReport.model_validate({**old, **ratings}), "B1"))
    assert set(found) == {"listening", "fluency", "grammar", "vocabulary", "interaction"}
    assert found["vocabulary"].value == 2.5  # 3/5 = what B1 asks: the middle of B1
    assert found["grammar"].value == pytest.approx(2.17)
    assert found["interaction"].value == pytest.approx(3.16)
    assert all(e.weight == ev.SOURCE_LEGACY and e.source == "legacy" for e in found.values())
    # no level stored with the lesson: the report's own estimate is used
    assert (
        by_skill(ev.legacy_evidence(AiReport.model_validate({**old, **ratings}), None))[
            "vocabulary"
        ].value
        == 1.5
    )
    assert ev.legacy_evidence(AiReport.model_validate(FAKE_REPORT), "A2") == ()


def test_fluency_uses_speed_and_run_length_when_word_timing_exists():
    timed = metrics(articulation_wpm=115.0, mean_run_words=5.0, wpm=40.0)
    found = by_skill(lesson_evidence(EvidenceInput(timed, None)), "measured")["fluency"]
    assert found.value == pytest.approx(2.0)  # both curves say B1; the old words/minute is unused
    assert found.detail == "115 từ/phút khi nói, mỗi mạch 5 từ"
    # fast but in short bursts is not fluent
    choppy = metrics(articulation_wpm=155.0, mean_run_words=2.0)
    assert by_skill(lesson_evidence(EvidenceInput(choppy, None)))["fluency"].value < 2.5


def test_vocabulary_is_measured_from_variety_and_rare_words():
    rich = metrics(mtld=58.0, rare_share=0.15)
    found = by_skill(lesson_evidence(EvidenceInput(rich, None)), "measured")["vocabulary"]
    assert found.value == pytest.approx(3.0) and found.weight == pytest.approx(0.5)
    assert "độ đa dạng từ 58" in found.detail and "15% từ ít gặp" in found.detail
    plain = metrics(mtld=20.0, rare_share=0.01)
    assert by_skill(lesson_evidence(EvidenceInput(plain, None)))["vocabulary"].value < 1.0
    # too few words for the rare-word share: variety alone, or nothing
    short = metrics(words=40, mtld=None, rare_share=0.5)
    assert "vocabulary" not in by_skill(lesson_evidence(EvidenceInput(short, None)))


def test_few_noticed_grammar_mistakes_are_not_evidence_of_good_grammar():
    clean = metrics(errors_per_100=0.0)
    assert "grammar" not in by_skill(lesson_evidence(EvidenceInput(clean, None)))


def test_the_sounds_most_often_off_are_named():
    data = EvidenceInput(metrics(), None, pron_percents=(70, 80), pron_weak=("θ→t", "t→∅"))
    assert "hay lệch: θ→t, t→∅" in by_skill(lesson_evidence(data))["pronunciation"].detail


def test_listening_evidence_assumes_reading_until_the_app_says_otherwise():
    unknown = by_skill(lesson_evidence(EvidenceInput(metrics(), report())), "ai_free")
    closed = by_skill(
        lesson_evidence(EvidenceInput(metrics(saw_text_share=0.0), report())), "ai_free"
    )
    half = by_skill(
        lesson_evidence(EvidenceInput(metrics(saw_text_share=0.5), report())), "ai_free"
    )
    assert unknown["listening"].weight == pytest.approx(closed["listening"].weight * 0.3)
    assert half["listening"].weight == pytest.approx(closed["listening"].weight * 0.65)


def test_an_unsure_placement_estimate_places_no_one():
    """2026-12-05: unsure estimates of a disturbed placement test were pulled to zero (A1)."""
    data = dict(exam=True, placement=True, mission_type="free_talk")
    unsure = lesson_evidence(EvidenceInput(metrics(), report("A1", "low", 0.2), **data))
    assert by_skill(unsure, "exam") == {}
    sure = by_skill(lesson_evidence(EvidenceInput(metrics(), report("B1", "mid", 0.8), **data)))
    assert set(sure) >= {"grammar", "vocabulary"} and sure["grammar"].value > 2.0
