"""How fast the teacher speaks follows the learner's level."""

from tutor.tts.base import LEVEL_SPEED, pace_for, slower, speed_of, tone_semitones, with_tone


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


def test_her_feeling_colours_the_pace_a_little():
    # flat speech sounded unnatural (owner, 2026-12-04): glad lines a bit quicker and higher,
    # sad ones a bit slower and lower
    assert with_tone("A2", "happy") == "A2~happy"
    assert speed_of("A2~happy") > speed_of("A2") > speed_of("A2~sad")
    assert tone_semitones("A2~happy") > 0 > tone_semitones("A2~sad")
    assert tone_semitones("A2") == 0


def test_a_feeling_without_a_tone_leaves_the_pace_as_it_is():
    assert with_tone("A2", "neutral") == "A2" and with_tone("A2", None) == "A2"


def test_the_main_request_keeps_her_feeling_when_said_slower():
    assert slower("A2~happy") == "A2-slow~happy" and slower("normal~sad") == "slow~sad"


def test_a_raised_vietnamese_voice_is_read_as_if_recorded_faster():
    # Ngọc Linh +2 (chosen by ear 2026-12-04): higher and ~12% quicker together, no artefacts
    from tutor.speech.engines.vieneu import SOURCE_RATE, source_rate

    assert source_rate(0.0) == SOURCE_RATE
    assert round(source_rate(2.0) / SOURCE_RATE, 3) == 1.122
