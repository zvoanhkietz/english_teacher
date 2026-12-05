from tutor.llm.avatar_looks import avatar_look
from tutor.llm.message_builder import TurnContext, render_ctx


def test_look_line_and_known_avatars_only():
    assert "witch hat" in (avatar_look("mao") or "")
    assert avatar_look("unknown") is None and avatar_look(None) is None
    text = render_ctx(TurnContext(turn=1, elapsed_s=0, your_look="a <witch>"))
    assert "your_look: a &lt;witch&gt;" in text


def test_the_pron_line_tells_her_how_the_practice_sentence_sounded():
    line = 'asked "I think so.", clarity 79% | think: /θ/ sounded like /t/'
    text = render_ctx(TurnContext(turn=3, elapsed_s=65, pron=line))
    assert 'pron: asked "I think so.", clarity 79% | think: /θ/ sounded like /t/' in text
    assert "pron:" not in render_ctx(TurnContext(turn=3, elapsed_s=65))
    # a practice sentence can never open a tag
    assert "<b>" not in render_ctx(TurnContext(turn=3, elapsed_s=65, pron='asked "<b>"'))


def test_the_progress_line_gives_her_the_apps_count_of_the_rounds():
    text = render_ctx(TurnContext(turn=9, elapsed_s=300, progress="6 of 8 rounds marked"))
    assert "mission_progress: 6 of 8 rounds marked" in text
    assert "mission_progress" not in render_ctx(TurnContext(turn=9, elapsed_s=300))


def test_a_beginner_line_tells_her_how_to_talk_to_this_learner():
    text = render_ctx(TurnContext(turn=1, elapsed_s=0, profile="name: Na", how="a beginner: x"))
    assert "for_this_learner: a beginner: x" in text
    assert "for_this_learner" not in render_ctx(
        TurnContext(turn=1, elapsed_s=0, profile="name: Na")
    )


def test_the_time_left_goes_on_the_turn_line():
    line = render_ctx(TurnContext(turn=7, elapsed_s=554, time_left_s=46.4)).splitlines()[1]
    assert line == "turn: 7 | elapsed: 09:14 | time_left: 00:46"
    assert "time_left" not in render_ctx(TurnContext(turn=7, elapsed_s=554))
