"""Challenge points (pure)."""

from tutor.learner import challenges as ch
from tutor.learner.rules import how_to, xp_rules
from tutor.llm.tutor_script import Control, TutorScriptParser


def test_vocab_points_drop_with_each_hint_and_a_revealed_word_gets_one():
    assert [ch.vocab_points(h, True) for h in range(7)] == [10, 8, 6, 4, 3, 2, 2]
    assert ch.vocab_points(5, False) == 1 and ch.vocab_points(-3, True) == 10


def test_quick_points_reward_right_and_fast():
    assert ch.quick_points(True, 2000) == 10
    assert ch.quick_points(True, 5000) == 7
    assert ch.quick_points(True, 9000) == 4
    assert ch.quick_points(True, None) == 10
    assert ch.quick_points(False, 1000) == 0


def test_shadowing_takes_her_last_sentence_and_scores_coverage_and_clarity():
    assert ch.model_sentence("Great job! Now say: I watched a movie.") == "I watched a movie."
    assert ch.model_sentence("Repeat after me. I like tea.") == "I like tea."
    assert ch.shadow_percent("I watched a movie.", "I watched movie", 0.9) == 75
    assert ch.shadow_percent("I watched a movie.", "I watched a movie", 0.45) == 50
    assert ch.shadow_percent("", "anything", 0.9) == 0


def test_the_challenge_score_and_when_it_counts_as_done():
    vocab = tuple(ch.Round("vocab", f"w{i}", p) for i, p in enumerate((10, 8, 1)))
    assert ch.result(vocab) == ch.ChallengeResult(63, 3, False)  # three rounds: not far enough
    four = (*vocab, ch.Round("vocab", "w3", 10))
    assert ch.result(four) == ch.ChallengeResult(72, 4, True)
    shadow = (ch.Round("shadow", "a", 9, percent=90), ch.Round("shadow", "b", 5, percent=50))
    assert ch.result(shadow) == ch.ChallengeResult(70, 2, False)  # too few rounds
    assert ch.result(()) is None


def test_emma_reports_a_round_with_a_tag():
    parser = TutorScriptParser()
    tag = '<round kind="vocab" item="umbrella" hints="2" solved="yes" meaning_vi="cái ô"/>'
    events = parser.feed(f"Yes, umbrella! {tag}") + parser.flush()
    rounds = [e for e in events if isinstance(e, Control)]
    assert rounds and rounds[0].get("item") == "umbrella"
    assert not [e for e in parser.feed('<round kind="dance"/>') if isinstance(e, Control)]


def test_rules_explain_each_challenge_with_the_real_numbers():
    assert "8, 6, 4, 3, 2" in " ".join(how_to("vocab_guess"))
    assert how_to("nonsense") == how_to("free_talk")
    vocab = {r.text: r.delta for r in xp_rules("vocab_guess", level=6)}
    assert vocab["Điểm thử thách"] == "+điểm÷4"
    assert not any("Gợi ý" in t for t in vocab)  # hints are part of the game there
    assert vocab["Mỗi ngày không học (tối đa 3 ngày)"] == "−30"
    talk = {r.text for r in xp_rules("free_talk")}
    assert "Đạt nhiệm vụ" in talk and "Điểm thử thách" not in talk


def test_story_parts_score_by_length_and_half_when_off_the_story():
    assert [ch.story_points(n, True) for n in (0, 3, 4, 8, 15, 40)] == [2, 2, 4, 7, 10, 10]
    assert ch.story_points(20, False) == 5


def test_clarifying_questions():
    assert [ch.clarify_points(a) for a in ("yes", "PARTLY", "no", "maybe")] == [10, 4, 0, 0]
    assert "Hỏi đúng chỗ" in " ".join(how_to("clarify"))
    assert "15 từ" in " ".join(how_to("story_build"))
