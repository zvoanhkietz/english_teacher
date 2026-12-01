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
