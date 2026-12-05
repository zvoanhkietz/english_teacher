"""Exams: when one opens, what it asks, and what it pays or costs (pure rules)."""

from datetime import date

import pytest

from tutor.learner import checkpoint as ck
from tutor.learner.competency import SKILLS, SkillState, settle
from tutor.learner.criteria import MissionResult, criteria_for
from tutor.learner.effort import exam_changes, is_slip, mission_changes
from tutor.learner.missions import SKILL_DRILL, Mission, mission_text
from tutor.learner.rules import exam_how_to, exam_xp_rules

TODAY = date(2026, 12, 1)


def at_top(band=1, **over):
    fields = {
        "ability": band + 0.99,
        "peak": band + 0.99,
        "confidence": 0.8,
        "evidence_count": 6,
        "last_evidence_on": TODAY,
        "secured_band": band,
    }
    return SkillState(**{**fields, **over})


def test_an_exam_opens_only_at_the_top_of_a_band_that_was_secured():
    assert ck.gate("listening", at_top(1), TODAY, None) == ck.ExamGate("listening", 2, True)
    assert ck.gate("listening", at_top(1, ability=1.6), TODAY, None) is None  # not there yet
    assert ck.gate("listening", at_top(1, secured_band=None), TODAY, None) is None  # not placed
    assert ck.gate("listening", at_top(5), TODAY, None) is None  # C2: nothing above
    assert ck.target_band(at_top(3)) == 4 and ck.target_band(SkillState()) is None


def test_after_a_failed_exam_the_next_try_waits_three_days():
    failed = date(2026, 11, 30)
    waiting = ck.gate("grammar", at_top(2), TODAY, failed)
    assert waiting == ck.ExamGate("grammar", 3, False, date(2026, 12, 3))
    assert ck.gate("grammar", at_top(2), date(2026, 12, 3), failed).open is True


@pytest.mark.parametrize("skill", SKILLS)
def test_each_skill_is_examined_with_its_own_drill_and_fixed_material(skill):
    for band in (1, 2, 3, 4, 5):
        task = ck.exam_task(skill, band)
        assert task.type == SKILL_DRILL[skill] and len(task.brief_en) > 40
        assert ("A2", "B1", "B2", "C1", "C2")[band - 1] in task.title_vi
    assert ck.exam_task(skill, 1).brief_en != ck.exam_task(skill, 3).brief_en


def test_an_exam_asks_what_the_next_band_asks_and_more_beyond_the_table():
    assert ck.exam_criteria("shadowing", 2) == criteria_for("shadowing", 2)
    beyond = ck.exam_criteria("shadowing", 4)
    assert beyond.pass_score == criteria_for("shadowing", 3).pass_score + 10
    assert beyond.rounds == criteria_for("shadowing", 3).rounds


def test_a_placement_test_is_finished_or_given_up_never_failed():
    assert ck.judge_placement(2).abandoned is True
    part = ck.judge_placement(6)
    assert (part.passed, part.abandoned) == (False, False) and "6/8" in part.why_vi
    assert ck.judge_placement(9).passed is True


def test_an_exam_taken_with_the_chat_open_does_not_count():
    passed = MissionResult(True, 90, 70, excellent=True, why_vi="Đạt")
    assert ck.void_if_read(passed, 0.0) == passed and ck.void_if_read(passed, None) == passed
    void = ck.void_if_read(passed, 0.25)
    assert (void.passed, void.excellent) == (False, False) and "khung chat" in void.why_vi
    failed = MissionResult(False, 40, 70)
    assert ck.void_if_read(failed, 1.0) == failed


def test_an_exam_pays_a_fixed_prize_and_costs_a_fixed_price():
    won, lost = MissionResult(True, 80, 70), MissionResult(False, 50, 70)
    gone = MissionResult(False, 0, 70, abandoned=True)
    assert [(c.reason, c.delta) for c in exam_changes(won, "checkpoint", 400)] == [
        ("checkpoint_passed", 400)
    ]
    for result in (lost, gone):
        assert [(c.reason, c.delta) for c in exam_changes(result, "checkpoint", 400)] == [
            ("checkpoint_failed", -100)
        ]
    # the third exam of a day is not "the same type again": it never pays half
    assert mission_changes(won, 400, same_type_today=5, kind="checkpoint")[0].delta == 400
    assert exam_changes(won, "placement", 100)[0].reason == "placement_done"
    assert exam_changes(gone, "placement", 100)[0].delta == -50
    assert exam_changes(lost, "placement", 100) == ()  # not finished: nothing, try again
    assert is_slip(gone, 12.0, 0) and not is_slip(gone, 12.0, 1) and not is_slip(gone, 200.0, 0)
    assert is_slip(gone, 70.0, 0)  # Emma asked twice if they were ready and left: no try


def test_emma_and_the_learner_are_told_it_is_an_exam():
    task = ck.exam_task("pronunciation", 2)
    exam = Mission("m", "p", task.type, task.title_en, task.title_vi, "t", kind="checkpoint")
    text = mission_text(exam, None, 2)
    assert text.startswith("EXAM. ") and "8 sentences, each at most 12 words" in text
    placement = Mission("m", "p", "free_talk", "Placement test", "Bài xếp lớp", "t")
    placed = mission_text(
        Mission(**{**_fields(placement), "kind": "placement", "brief_en": "Four parts."}), None, 1
    )
    assert placed == "EXAM. Placement test. Four parts."
    lines = exam_how_to("checkpoint", "shadowing", 2)
    assert "8 câu, mỗi câu tối đa 12 từ." in lines and "khung chat đóng" in " ".join(lines)
    assert lines[-1] == "Để đạt: Chơi đủ 8 vòng và đạt từ 70 điểm."
    assert exam_how_to("checkpoint", "shadowing", 4)[-1].endswith("đạt từ 85 điểm.")
    assert [r.delta for r in exam_xp_rules("checkpoint")] == ["+400", "−100", "3 ngày"]
    assert [r.delta for r in exam_xp_rules("placement")] == ["+100", "−50"]
    way = exam_how_to("breakthrough", "free_talk", 2)
    assert way[0].startswith("Bài thi lên Flyer (B1)") and "400 XP" in way[-2]
    assert way[-1].startswith("Không đạt: mất 30% thanh XP")
    assert [r.delta for r in exam_xp_rules("breakthrough")] == ["+400", "−30% thanh", "0", "3 ngày"]
    assert "không có đạt hay trượt" in " ".join(exam_how_to("placement", "free_talk", 0)).lower()


def _fields(mission):
    return {name: getattr(mission, name) for name in mission.__dataclass_fields__}


def test_a_placement_fixes_the_band_where_the_skill_stands_and_shows_its_number():
    fresh = SkillState(ability=1.62, peak=1.62, confidence=0.25, evidence_count=1)
    placed = settle(fresh)
    assert placed.secured_band == 1 and placed.ability == 1.62 and placed.confidence == 0.5


def test_a_listening_exam_beyond_the_table_asks_for_the_right_answers_its_mark_needs():
    beyond = ck.exam_criteria("listen_story", 4)
    assert beyond.pass_score == 90 and beyond.need_right == 5  # 4 of 5 would only be 80
    assert ck.exam_criteria("listen_story", 2).need_right == 4
    assert ck.exam_criteria("shadowing", 4).need_right == 0


def test_the_final_exam_is_scored_over_six_skills_at_the_goal_band():
    every = {s: 2.0 for s in SKILLS}  # all at the start of B1
    assert ck.final_score(every, 2) == 70
    assert ck.final_score({**every, "grammar": 2.5}, 2) == round((5 * 70 + 95) / 6)
    assert ck.final_score({"grammar": 2.0, "fluency": 2.5}, 2) == round((70 + 95) / 2)
    assert ck.final_score({s: 1.0 for s in SKILLS}, 2) == 20  # a band below
    assert ck.final_score({}, 2) == 0  # nothing measured
    done = ck.judge_final(every, 2, learner_turns=12, pass_mark=70, excellent=90)
    assert (done.passed, done.excellent, done.score) == (True, False, 70)
    gone = ck.judge_final(every, 2, learner_turns=3, pass_mark=70, excellent=90)
    assert gone.abandoned and not gone.passed
    thin = ck.judge_final({"grammar": 3.0, "fluency": 3.0}, 2, 12, 70, 90)
    assert thin.abandoned and "Chưa đo đủ" in thin.why_vi
    task = ck.final_task(2)
    assert "B1" in task.title_vi and "<drill" in task.brief_en
    final = Mission("m", "p", task.type, task.title_en, task.title_vi, "t", brief_en="X.")
    assert mission_text(Mission(**{**_fields(final), "kind": "final"}), None, 2).startswith(
        "EXAM. Final exam (B1). X."
    )
    lines = exam_how_to("final", "free_talk", 2)
    assert "từ 70 điểm" in " ".join(lines) and "khung chat" in " ".join(lines)
    assert [r.delta for r in exam_xp_rules("final")] == ["+400", "−100", "−10% học phí"]


def test_a_placement_that_shows_too_little_english_is_not_counted():
    """2026-12-05: a test drowned by the family's talk placed a 7th-grader at A1."""
    few_english = ck.judge_placement(9, english_turns=3, sure_skills=4)
    assert few_english.void and not few_english.passed and not few_english.abandoned
    assert "Chưa xếp lớp được" in few_english.why_vi
    unsure = ck.judge_placement(9, english_turns=9, sure_skills=1)
    assert unsure.void
    assert ck.judge_placement(9, english_turns=9, sure_skills=4).passed is True


def test_learners_graded_a_level_above_their_bar_take_the_exam_before_it_is_full():
    """2026-12-05: two children placed at A1 by a test gone wrong waited for a whole XP bar."""
    a2_lessons = ((1.5, 1.6, 1.2, 1.4, 1.5), (1.4, 1.1, 1.5, 1.6, 1.3), (0.6, 0.7, 0.5))
    assert ck.ahead_of(0, a2_lessons) is True  # 2 of the last 3 at A2 or above
    assert ck.ahead_of(1, a2_lessons) is False
    assert ck.ahead_of(0, ((1.5, 1.6),)) is False  # one lesson is not enough
    states = {s: SkillState(0.9, 0.9, 0.8, 6, date(2026, 12, 5), 0) for s in SKILLS}
    way = ck.breakthrough(states, 0, False, date(2026, 12, 5), None, a2_lessons)
    assert way is not None and way.ahead and way.open  # skills ready, bar not full
    slow = ck.breakthrough(states, 0, False, date(2026, 12, 5), None, ())
    assert slow is not None and not slow.open
