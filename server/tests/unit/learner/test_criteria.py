"""What a mission asks, by band, and whether it was passed (pure)."""

import pytest

from tutor.learner import criteria as cr
from tutor.learner.criteria import MissionFacts, criteria_for, judge


def test_the_same_mission_asks_more_at_a_higher_band():
    for kind in ("shadowing", "quick_fire", "vocab_guess", "story_build", "clarify"):
        marks = [criteria_for(kind, band).pass_score for band in range(4)]
        assert marks == sorted(marks) and marks[0] < marks[-1], kind
    assert [criteria_for("shadowing", b).sentence_words for b in range(4)] == [5, 8, 12, 16]
    assert [criteria_for("listen_story", b).story_words for b in range(4)] == [40, 70, 110, 160]
    assert criteria_for("listen_story", 0).slow and not criteria_for("listen_story", 2).slow
    assert [criteria_for("vocab_guess", b).max_hints for b in range(4)] == [5, 4, 3, 3]
    assert [criteria_for("free_talk", b).turns for b in range(4)] == [6, 8, 10, 12]
    assert criteria_for("role_play", 2) == criteria_for("free_talk", 2)


def test_bands_outside_the_table_use_its_ends_and_unknown_kinds_are_conversation():
    assert criteria_for("quick_fire", 5) == criteria_for("quick_fire", 3)
    assert criteria_for("quick_fire", -1) == criteria_for("quick_fire", 0)
    assert criteria_for("dance", 1) == criteria_for("free_talk", 1)
    assert criteria_for(None, 1) == criteria_for("free_talk", 1)
    assert cr.is_scored("vocab_guess") and not cr.is_scored("role_play") and not cr.is_scored(None)


def scored(score: int, rounds: int, **more) -> MissionFacts:
    return MissionFacts(challenge_score=score, challenge_rounds=rounds, **more)


def test_a_result_that_passes_at_a2_fails_at_b1():
    same = scored(66, 10)
    assert judge("quick_fire", 1, same).passed  # A2 asks for 65
    b1 = judge("quick_fire", 2, same)
    assert not b1.passed and b1.threshold == 70 and "cần 70" in b1.why_vi


def test_playing_too_few_rounds_does_not_pass_and_barely_trying_is_abandoning():
    short = judge("quick_fire", 1, scored(100, 6))  # 8 rounds are asked
    assert not short.passed and not short.abandoned and "6/8" in short.why_vi
    gone = judge("quick_fire", 1, scored(100, 3))
    assert gone.abandoned and not gone.passed
    assert judge("quick_fire", 1, MissionFacts()).abandoned


def test_well_above_the_mark_is_excellent():
    assert judge("vocab_guess", 1, scored(85, 6)).excellent
    assert not judge("vocab_guess", 1, scored(84, 6)).excellent
    assert not judge("vocab_guess", 1, scored(40, 6)).excellent


def test_a_listening_mission_with_the_transcript_open_is_passed_but_pays_less():
    heard = judge("listen_story", 1, scored(75, 4, saw_text_share=0.0))
    read = judge("listen_story", 1, scored(75, 4, saw_text_share=0.5))
    unknown = judge("listen_story", 1, scored(75, 4))
    assert heard.passed and not heard.reduced
    assert read.passed and read.reduced and "khung chat" in read.why_vi
    assert unknown.reduced  # not told: reading is assumed
    # a beginner may read along; and reading does not matter outside listening
    assert not judge("listen_story", 0, scored(67, 3, saw_text_share=1.0)).reduced
    assert not judge("quick_fire", 1, scored(90, 8, saw_text_share=1.0)).reduced
    assert not judge("listen_story", 1, scored(50, 4, saw_text_share=1.0)).reduced  # failed anyway


def talk(**changes) -> MissionFacts:
    base = {
        "learner_turns": 10,
        "talk_share": 0.5,
        "vi_turns": 0,
        "overall": 70,
        "goal_reached": True,
    }
    return MissionFacts(**{**base, **changes})


def test_a_conversation_passes_when_the_learner_carries_it():
    assert judge("free_talk", 1, talk()).passed
    assert judge("role_play", 1, talk(goal_reached=None)).passed  # no verdict: the facts decide
    few = judge("free_talk", 1, talk(learner_turns=6))
    assert not few.passed and "6/8 lượt" in few.why_vi
    quiet = judge("free_talk", 1, talk(talk_share=0.3))
    assert not quiet.passed and "30%" in quiet.why_vi and "35%" in quiet.why_vi
    # A1 30%, A2 35% (2026-12-05): a beginner at 32% has talked enough
    assert judge("free_talk", 0, talk(learner_turns=6, talk_share=0.32)).passed
    assert not judge("free_talk", 1, talk(talk_share=0.32)).passed
    assert not judge("free_talk", 2, talk(vi_turns=1)).passed  # B1: no Vietnamese at all
    assert judge("free_talk", 1, talk(vi_turns=1)).passed  # A2 allows one
    missed = judge("role_play", 1, talk(goal_reached=False))
    assert not missed.passed and "mục tiêu" in missed.why_vi
    assert judge("free_talk", 1, talk(learner_turns=3)).abandoned


def test_a_beginner_mission_tells_emma_how_easy_its_questions_are():
    """A1 learners met open questions and stories of five numbers (2026-12-04/05)."""
    story = cr.describe_for_teacher("listen_story", 0)
    assert "at most two numbers" in story and "two answers to choose from" in story
    quick = cr.describe_for_teacher("quick_fire", 0)
    assert "yes or no" in quick and "two answers to choose from" in quick
    assert 'correct="yes"' in quick  # choosing one of the two is a right answer
    for kind in ("listen_story", "quick_fire"):
        assert "Beginner" not in cr.describe_for_teacher(kind, 1)


def test_a_beginner_is_talked_to_in_questions_they_can_answer_in_every_lesson():
    """In a free chat an A1 learner still met "What do you eat for breakfast?" and questions
    about writing code (admin notes #94, #98): the level rules of the prompt were not enough."""
    line = cr.beginner_talk("A1")
    assert line is not None and "yes or no" in line and "two answers to choose from" in line
    assert "not about the tasks of their job" in line
    assert 'Never "Why...?" or "How...?"' in line


def test_a_beginner_is_asked_in_steps_that_go_down_after_a_miss_and_up_after_two_good_answers():
    """2026-12-05: children missed "black or white?" choices, while an A1 adult who spoke whole
    sentences stayed on yes/no questions and asked to be pushed."""
    line = cr.beginner_talk("A1")
    assert line is not None
    assert line.index("say after you") < line.index("yes or no") < line.index("choose from")
    assert "a step lower" in line and "two good answers in a row: one step higher" in line
    assert "skills says their listening" in line  # where to start comes from the skills line
    assert cr.beginner_talk("a1") == line
    for level in ("A2", "B1", "C1", None, ""):
        assert cr.beginner_talk(level) is None


def test_the_numbers_are_told_to_emma_and_to_the_learner():
    assert "about 110 words" in cr.describe_for_teacher("listen_story", 2)
    assert "normal speed" in cr.describe_for_teacher("listen_story", 2)
    assert "slowly" in cr.describe_for_teacher("listen_story", 0)
    assert "at most 8 words" in cr.describe_for_teacher("shadowing", 1)
    assert "at most 3 hints" in cr.describe_for_teacher("vocab_guess", 2)
    assert "10 learner turns" in cr.describe_for_teacher("free_talk", 2)
    for kind in ("quick_fire", "story_build", "clarify"):
        assert str(criteria_for(kind, 1).rounds) in cr.describe_for_teacher(kind, 1)
    assert cr.describe_for_learner("quick_fire", 1) == "Chơi đủ 8 vòng và đạt từ 65 điểm."
    listening = cr.describe_for_learner("listen_story", 1)
    assert "3/4 câu hỏi" in listening and "Đóng khung chat" in listening
    assert "Đóng khung chat" not in cr.describe_for_learner("listen_story", 0)
    assert "không nói tiếng Việt" in cr.describe_for_learner("free_talk", 2)
    assert "tối đa 1 lượt tiếng Việt" in cr.describe_for_learner("free_talk", 1)


def test_the_listening_pass_mark_matches_the_answers_needed():
    for band in range(4):
        c = criteria_for("listen_story", band)
        assert round(100 * c.need_right / c.rounds) >= c.pass_score
        assert round(100 * (c.need_right - 1) / c.rounds) < c.pass_score
        assert pytest.approx(c.need_right / c.rounds, abs=0.2) == c.pass_score / 100


def test_rounds_emma_did_not_get_to_are_not_the_learners_failure():
    # four rounds asked; the learner answered eight times and Emma only ran two of them
    waited = judge("clarify", 0, scored(70, 2, learner_turns=8))
    assert waited.void and not waited.passed and not waited.abandoned and not waited.complete
    assert "2/4" in waited.why_vi and "không tính" in waited.why_vi
    # the learner hardly answered: as before, not passed, or given up
    assert not judge("clarify", 0, scored(70, 2, learner_turns=3)).void
    assert judge("clarify", 0, scored(70, 1, learner_turns=1)).abandoned
    # an exam is passed or it is not
    exam = judge("clarify", 0, scored(70, 2, learner_turns=8), practice=False)
    assert not exam.void and not exam.passed


def test_played_in_full_and_just_short_of_the_mark_is_completed_not_passed():
    near = judge("listen_story", 0, scored(50, 3))  # 66 to pass
    assert near.complete and not near.passed and "Hoàn thành" in near.why_vi
    assert judge("listen_story", 0, scored(46, 3)).complete  # 20 below: still completed
    far = judge("listen_story", 0, scored(45, 3))
    assert not far.complete and not far.passed and "cần 66" in far.why_vi
    assert not judge("listen_story", 0, scored(66, 3)).complete  # passed is passed
    assert not judge("listen_story", 0, scored(60, 2)).complete  # not played in full
    assert not judge("listen_story", 0, scored(50, 3), practice=False).complete


def test_the_result_says_when_more_rounds_were_played_than_counted():
    more = judge("shadowing", 0, scored(66, 6, rounds_played=15))
    assert more.passed and "6 vòng tốt nhất trong 8 vòng đầu" in more.why_vi
    assert "tốt nhất" not in judge("shadowing", 0, scored(66, 6, rounds_played=6)).why_vi


def test_a_conversation_carried_but_not_well_enough_is_completed():
    off = judge(
        "free_talk", 1, talk(graded=True, interaction=1.2, mean_turn_words=6.0, goal_reached=False)
    )
    assert off.complete and not off.passed and off.why_vi.startswith("Hoàn thành, chưa đạt")
    short = judge("free_talk", 1, talk(learner_turns=6, goal_reached=False))
    assert not short.complete and not short.passed  # too few turns: that is not carrying it
    assert not judge("free_talk", 1, talk(vi_turns=3)).complete
    assert not judge("free_talk", 1, talk()).complete  # passed


def test_a_lesson_cut_off_by_the_connection_is_not_a_try():
    abandoned = cr.MissionResult(False, 20, 60, abandoned=True, why_vi="Mới chơi 1/6 vòng")
    dropped = cr.void_if_dropped(abandoned, dropped=True)
    # void: no XP either way; abandoned: no exam attempt, can be taken again, not a practice day
    assert dropped.void and dropped.abandoned and not dropped.passed
    assert "Mất kết nối" in dropped.why_vi
    failed = cr.MissionResult(False, 40, 60)
    assert cr.void_if_dropped(failed, dropped=True).void
    passed = cr.MissionResult(True, 80, 60)
    assert cr.void_if_dropped(passed, dropped=True) == passed  # done before the drop: it counts
    assert cr.void_if_dropped(abandoned, dropped=False) == abandoned
