from tutor.llm.avatar_looks import avatar_look
from tutor.llm.message_builder import TurnContext, render_ctx


def test_look_line_and_known_avatars_only():
    assert "witch hat" in (avatar_look("mao") or "")
    assert avatar_look("unknown") is None and avatar_look(None) is None
    text = render_ctx(TurnContext(turn=1, elapsed_s=0, your_look="a <witch>"))
    assert "your_look: a &lt;witch&gt;" in text
