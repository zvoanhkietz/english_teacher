"""How fast the teacher speaks follows the learner's level."""

from tutor.tts.base import LEVEL_SPEED, pace_for, slower, speed_of


def test_beginners_are_spoken_to_slowly_and_the_rate_rises_with_the_level():
    speeds = [speed_of(pace_for(level)) for level in ("A1", "A2", "B1", "B2", "C1")]
    assert speeds == sorted(speeds)
    assert speeds[0] == LEVEL_SPEED["A1"] < 0.85
    assert speeds[-2:] == [1.0, 1.0]  # natural from B2 on


def test_slow_is_one_step_slower_than_the_level_asks_for():
    for level in ("A1", "A2", "B1", "B2"):
        assert speed_of(pace_for(level, slow=True)) < speed_of(pace_for(level))
    assert round(speed_of(pace_for("A1", slow=True)), 2) == 0.72


def test_a_learner_not_placed_yet_is_spoken_to_like_an_a2_learner():
    assert pace_for(None) == pace_for("A2") == "A2"
    assert pace_for("a2") == "A2"  # however the level is written


def test_an_unknown_pace_name_is_her_natural_rate():
    assert speed_of("whatever") == 1.0
    assert speed_of("normal") == 1.0
    assert speed_of("slow") == 0.9


def test_one_step_slower_never_slows_twice():
    # the main request of a turn is said one step slower (session/teacher_turn.py)
    assert slower("A1") == "A1-slow" and slower("A1-slow") == "A1-slow"
    assert slower("normal") == "slow" and slower("slow") == "slow"
