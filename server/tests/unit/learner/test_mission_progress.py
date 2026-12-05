"""Emma is told the app's own count of a mission's rounds on every turn. She counted in her
head, said "that's eight questions" at six marked rounds, and the learner left a lesson that
did not count (2026-12-05)."""

from tutor.learner.challenges import Round
from tutor.learner.criteria import criteria_for
from tutor.learner.metrics import talk_share
from tutor.learner.mission_progress import (
    CLOSING_WORDS,
    Talk,
    rounds_line,
    talk_line,
    talk_missing_vi,
)

RIGHT, WRONG = Round("quick", "q", 10), Round("quick", "q", 0, solved=False)


def test_no_line_for_a_lesson_without_rounds():
    assert rounds_line((), 0, 65) is None
    assert rounds_line((RIGHT,), 0, None) is None


def test_while_rounds_are_left_it_says_how_many():
    assert rounds_line((), 8, 65) == "0 of 8 rounds marked; 8 more to play"
    line = rounds_line((RIGHT,) * 6, 8, 65)
    assert line == "6 of 8 rounds marked; 2 more to play"


def test_with_the_rounds_done_it_says_whether_the_score_passes():
    line = rounds_line((RIGHT,) * 6 + (WRONG,) * 2, 8, 65)
    assert line == "all 8 rounds marked; score so far 75, 65 passes: the goal is reached"


def test_a_score_that_does_not_pass_may_still_be_saved_by_two_more_rounds():
    low = (RIGHT,) * 4 + (WRONG,) * 4  # 50
    line = rounds_line(low, 8, 65)
    assert line is not None and line.startswith("all 8 rounds marked; score so far 50, 65 passes")
    assert "not passed yet" in line and "up to 2 more rounds" in line
    one_more = rounds_line((*low, RIGHT), 8, 65)  # the best 8 of the first 9 count
    assert (
        one_more is not None and "up to 1 more round " in one_more and "score so far 62" in one_more
    )
    final = rounds_line((*low, RIGHT, WRONG), 8, 65)
    assert final is not None and "not passed" in final and "more round" not in final


def test_an_exam_is_told_its_rounds_and_no_score():
    assert rounds_line((RIGHT,) * 3, 5, None) == "3 of 5 rounds marked; 2 more to play"
    assert rounds_line((RIGHT,) * 5, 5, None) == "all 5 rounds marked"


def test_before_the_last_round_it_says_what_that_round_decides():
    """She marks the last round and closes in the same turn: she must know then."""
    open_ = rounds_line((RIGHT,) * 5 + (WRONG,) * 2, 8, 65)  # 75 if right, 62 if wrong
    assert open_ is not None and open_.startswith("7 of 8 rounds marked; 1 more to play.")
    assert "reached if it is right, not passed yet if it is wrong" in open_
    safe = rounds_line((RIGHT,) * 7, 8, 65)
    assert safe is not None and "the goal is reached either way" in safe
    lost = rounds_line((RIGHT,) * 3 + (WRONG,) * 4, 8, 65)
    assert lost is not None and "not passed yet either way" in lost
    # two rounds left: nothing is said of the result yet, and never in an exam
    assert rounds_line((RIGHT,) * 6, 8, 65) == "6 of 8 rounds marked; 2 more to play"
    assert rounds_line((RIGHT,) * 4, 5, None) == "4 of 5 rounds marked; 1 more to play"


def test_before_the_last_spare_round_it_says_what_that_round_decides():
    low = (RIGHT,) * 4 + (WRONG,) * 4
    close = rounds_line((*low, RIGHT), 8, 65)  # 62 now; 75 with one more right round
    assert close is not None
    assert close.endswith(
        "After it: the goal is reached if it is right, not passed if it is wrong."
    )
    far = rounds_line((*low, WRONG), 8, 65)  # 50 now; 62 at best
    assert far is not None and far.endswith("After it the mission has not passed either way.")


# A conversation mission asks for turns AND for a share of the talking. Emma only knew the
# turns: she said "you've had six turns" and asked about stopping, the screen said the goal
# was reached, and the mission had not passed: "bạn nói 34% thời gian (cần 35%)" (2026-12-05).
A1_TALK = criteria_for("free_talk", 0)  # 6 turns, 35% of the talking, 2 Vietnamese turns


def _talk(
    turns: int, seconds_each: float, teacher_words_each: int, words: str = "I like my cat"
) -> Talk:
    talk = Talk()
    for _ in range(turns):
        talk = talk.heard(words, seconds_each, "en").answered("word " * teacher_words_each)
    return talk


def test_the_live_share_is_the_reports_sum_with_her_goodbye_counted():
    talk = _talk(17, 5.0, 24)  # 85 s against 408 words: 34% in the report of a lesson so far
    assert talk_share(85.0, 408) == 0.34
    # the lesson still closes with her words: the share told now is the one the report will have
    assert talk.share == talk_share(85.0, 408 + CLOSING_WORDS) == 0.33


def test_enough_turns_with_too_little_talking_has_not_passed_yet():
    line = talk_line(_talk(17, 5.0, 24), A1_TALK, 0)
    assert line == (
        "not passed yet: the learner talks too little (33% of the talking, 35% passes)."
        " So far: 17 of 6 learner turns; with your goodbye counted, 33% of the talking is the"
        " learner's, 35% passes"
    )


def test_too_few_turns_says_how_many_are_left():
    line = talk_line(_talk(2, 6.0, 10), A1_TALK, 0)
    assert line is not None and line.startswith("not passed yet: 4 more learner turns to go. So")
    one = talk_line(_talk(5, 6.0, 10), A1_TALK, 0)
    assert one is not None and one.startswith("not passed yet: 1 more learner turn to go. So")
    start = talk_line(Talk(), A1_TALK, 0)
    assert start is not None and start.startswith(
        "not passed yet: 6 more learner turns to go; the learner talks too little (0% of"
    )


def test_with_the_numbers_reached_the_rest_is_judged_after_the_lesson():
    line = talk_line(_talk(6, 6.0, 20), A1_TALK, 0)
    assert line == (
        "the numbers are reached (6 of 6 learner turns; with your goodbye counted, 38% of the"
        " talking is the learner's, 35% passes); how well they talked is judged after the lesson"
    )


def test_answers_shorter_than_the_level_asks_are_named():
    line = talk_line(_talk(6, 6.0, 20, words="Yes"), A1_TALK, 0)
    assert line is not None and line.startswith(
        "not passed yet: their answers are too short (1 words on average, 3 pass). So far: 6 of"
    )


def test_too_many_vietnamese_turns_cannot_be_made_up_for():
    talk = _talk(6, 6.0, 20)
    for _ in range(3):
        talk = talk.heard("con không hiểu", 2.0, "vi").answered("ok")
    line = talk_line(talk, A1_TALK, 0)
    assert line is not None and line.startswith(
        "this try can no longer pass: 3 learner turns in Vietnamese, at most 2 pass (9 of 6"
    )


def test_a_turn_the_learner_went_on_with_is_counted_once():
    talk = Talk().heard("I like", 2.0, "en").taken_back().heard("I like my cat a lot", 5.0, "en")
    assert (talk.turns, talk.seconds, talk.words) == (1, 5.0, 6)
    answered = talk.answered("Nice!", "Hay quá!")
    assert answered.teacher_words == 3
    assert answered.taken_back() == answered  # she answered it: that turn stands
    assert Talk().heard("  ", 3.0, "en") == Talk()  # nothing was heard
    assert talk.answered("", " ") == talk  # she said nothing


def test_the_screen_is_told_what_is_missing_in_the_words_of_the_verdict():
    assert talk_missing_vi(_talk(17, 5.0, 24), A1_TALK, 0) == "bạn nói 33% thời gian (cần 35%)"
    assert talk_missing_vi(_talk(2, 6.0, 10), A1_TALK, 0) == "nói 2/6 lượt"
    assert talk_missing_vi(_talk(6, 6.0, 20), A1_TALK, 0) == ""
    short = talk_missing_vi(_talk(6, 6.0, 20, words="Yes"), A1_TALK, 0)
    assert short == "câu trả lời trung bình 1 từ (cần 3)"
    # Emma and the screen never disagree about whether the numbers are reached
    for talk in (
        _talk(17, 5.0, 24),
        _talk(2, 6.0, 10),
        _talk(6, 6.0, 20),
        _talk(6, 6.0, 20, "Yes"),
    ):
        line = talk_line(talk, A1_TALK, 0)
        assert line is not None
        assert ("numbers are reached" in line) == (talk_missing_vi(talk, A1_TALK, 0) == "")
