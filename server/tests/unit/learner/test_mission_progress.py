"""Emma is told the app's own count of a mission's rounds on every turn. She counted in her
head, said "that's eight questions" at six marked rounds, and the learner left a lesson that
did not count (2026-12-05)."""

from tutor.learner.challenges import Round
from tutor.learner.mission_progress import rounds_line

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
