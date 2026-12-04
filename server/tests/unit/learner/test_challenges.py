"""Challenge points (pure)."""

from tutor.learner import challenges as ch
from tutor.learner.rules import how_to, xp_rules
from tutor.llm.tutor_script import Control, TutorScriptParser


def test_vocab_points_drop_with_each_hint_and_a_revealed_word_gets_one():
    assert [ch.vocab_points(h, True) for h in range(7)] == [10, 8, 6, 4, 3, 2, 1]
    assert ch.vocab_points(5, False) == 1 and ch.vocab_points(-3, True) == 10


def test_a_higher_band_allows_fewer_hints_and_asks_for_faster_and_longer_answers():
    # B1: three hints, then the word is given away
    assert [ch.vocab_points(h, True, max_hints=3) for h in range(5)] == [10, 8, 6, 4, 1]
    # quick fire: full points within the band's time, 7 within twice that
    assert ch.quick_points(True, 2400, fast_ms=2500) == 10
    assert ch.quick_points(True, 4000, fast_ms=2500) == 7
    assert ch.quick_points(True, 5500, fast_ms=2500) == 4
    assert ch.quick_points(True, 3500, fast_ms=4000) == 10
    # story parts: 25 words for full points at B2, where 15 were enough before
    assert [ch.story_points(n, True, full_words=25) for n in (5, 7, 14, 25)] == [2, 4, 7, 10]
    assert ch.story_points(15, True, full_words=25) == 7
    # and the pass mark and number of rounds come from the mission
    rounds = tuple(ch.Round("quick", f"q{i}", 7) for i in range(6))
    assert ch.result(rounds).passed  # the defaults: 4 rounds, 60 points
    assert not ch.result(rounds, min_rounds=8).passed
    assert not ch.result(rounds, pass_score=75).passed


def test_quick_points_reward_right_and_fast():
    assert ch.quick_points(True, 2000) == 10
    assert ch.quick_points(True, 5000) == 7
    assert ch.quick_points(True, 9000) == 4
    assert ch.quick_points(True, None) == 10
    assert ch.quick_points(False, 1000) == 0


def test_shadowing_takes_her_last_sentence_and_scores_coverage_and_clarity():
    assert ch.model_sentence("Great job! Now say: I watched a movie.") == "I watched a movie."
    assert ch.model_sentence("Repeat after me. I like tea.") == "I like tea."
    assert ch.model_sentence('Say it slowly: "thirty-three."') == "thirty-three."
    assert ch.model_sentence("Say: one. Good. Now say: two.") == "two."  # her last one
    # a question or a comment is not a sentence to repeat
    assert ch.model_sentence("So tell me, what's your favorite kind of coffee?") == ""
    assert ch.model_sentence("You say it very well. What do you like?") == ""
    assert ch.model_sentence("One more time!") == ""
    # only the sentence to repeat, not what she adds after it
    assert ch.model_sentence("Say: I like tea. Ready?") == "I like tea."
    assert ch.model_sentence('Now say: "Where is it?" Take your time.') == "Where is it?"
    assert ch.model_sentence("") == ""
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


def test_rules_explain_each_mission_with_the_numbers_of_the_learners_band():
    a2 = " ".join(how_to("vocab_guess", 1))
    assert "8, 6, 4, 3, 2" in a2 and "6 từ" in a2 and "Quá 4 gợi ý" in a2
    assert "Để đạt: Chơi đủ 6 vòng và đạt từ 65 điểm." in a2
    b1 = " ".join(how_to("vocab_guess", 2))
    assert "8 từ" in b1 and "Quá 3 gợi ý" in b1 and "đạt từ 70 điểm" in b1
    assert "khoảng 110 từ, tốc độ thường" in " ".join(how_to("listen_story", 2))
    assert "nói chậm" in " ".join(how_to("listen_story", 0))
    assert "trong 3 giây: 10 điểm; trong 6 giây: 7" in " ".join(how_to("quick_fire", 1))
    assert "trong 2,5 giây: 10 điểm; trong 5 giây: 7" in " ".join(how_to("quick_fire", 3))
    assert how_to("nonsense", 1) == how_to("free_talk", 1)
    assert "Nói ít nhất 8 lượt" in " ".join(how_to("free_talk", 1))


def test_xp_rules_say_what_a_mission_pays_and_costs():
    vocab = {r.text: r.delta for r in xp_rules("vocab_guess", 40)}
    assert vocab["Đạt nhiệm vụ"] == "+40" and vocab["Vượt ngưỡng đạt từ 20 điểm"] == "+50"
    failed = "Không đạt (chỉ lần đầu: làm lại bao nhiêu lần cũng không mất thêm)"
    assert vocab[failed] == "−12" and vocab["Bỏ dở giữa chừng (chỉ lần đầu)"] == "−20"
    assert vocab["Hoàn thành, còn thiếu dưới 20 điểm (một lần; làm lại để đạt)"] == "+20"
    assert vocab["Đủ 3 nhiệm vụ trong ngày"] == "+30"
    assert vocab["Cùng một loại nhiệm vụ lần thứ 3 trong ngày"] == "còn 50%"
    assert not any("Gợi ý" in t for t in vocab)  # hints already cost points inside the game
    story = {r.text: r.delta for r in xp_rules("listen_story", 70)}
    assert story["Đạt nhưng có mở khung chat"] == "+35"
    talk = {r.text: r.delta for r in xp_rules("role_play", 100)}
    assert talk["Đạt nhiệm vụ"] == "+100" and "Vượt ngưỡng đạt từ 20 điểm" not in talk
    near = "Hoàn thành: nói đủ nhưng giám khảo AI chưa thấy đạt mục tiêu (một lần)"
    assert talk[near] == "+50"
    free = xp_rules("free_talk")  # no mission: a little XP for speaking, nothing to lose
    assert [r.delta for r in free] == ["+1", "0"] and "tối đa 30 XP mỗi ngày" in free[0].text


def test_story_parts_score_by_length_and_half_when_off_the_story():
    assert [ch.story_points(n, True) for n in (0, 3, 4, 8, 15, 40)] == [2, 2, 4, 7, 10, 10]
    assert ch.story_points(20, False) == 5


def test_clarifying_questions():
    assert [ch.clarify_points(a) for a in ("yes", "PARTLY", "no", "maybe")] == [10, 4, 0, 0]
    assert "Hỏi đúng chỗ" in " ".join(how_to("clarify"))
    story = " ".join(how_to("story_build", 1))
    assert "từ 12 từ trở lên" in story and "giám khảo AI chấm từng đoạn" in story
    assert "từ 25 từ" in " ".join(how_to("story_build", 3))


def test_shadowing_uses_the_measured_sounds_when_there_are_some():
    model = "She likes green tea."
    assert ch.coverage(model, "she likes green tea") == 1.0
    assert ch.coverage(model, "She like tea") == 0.5
    assert ch.coverage("", "anything") == 0.0
    # the sounds were measured: that is the score, whatever speech recognition wrote
    assert ch.shadow_percent(model, "She likes green tea", 0.99, pron_percent=60) == 60
    assert ch.shadow_percent("thirty-three", "33", 0.9, pron_percent=70) == 70
    # no measurement: words heard times confidence, as before
    assert ch.shadow_percent(model, "She likes green tea", 0.9) == 100


def test_a_repeat_is_an_attempt_when_the_words_or_the_sounds_match():
    model = "I don't like sweet coffee because it's too sugary for me."
    assert ch.attempted(model, "I don't like sweet coffee because it's too sugary")
    # they asked something instead: not a failed repeat
    assert not ch.attempted(model, "Can I practice the word 33? It is hard for me.")
    assert not ch.attempted(model, "Can I practice the word 33?", pron_percent=30)
    # speech recognition wrote it differently, but the sounds were those of the sentence
    assert ch.attempted("thirty-three", "33", pron_percent=85)
    assert ch.attempted("thirty-three", "Turdy Tree.", pron_percent=60)
    assert not ch.attempted("", "anything", pron_percent=90)  # nothing was asked


def shadows(*percents: int) -> tuple[ch.Round, ...]:
    return tuple(ch.Round("shadow", f"s{i}", p // 10, percent=p) for i, p in enumerate(percents))


def test_a_mission_counts_the_best_rounds_asked_for_among_the_first_two_more():
    # six sentences asked, fifteen played, the first two lost to a slow start (a real lesson)
    played = shadows(0, 0, 61, 78, 72, 57, 96, 29, 67, 58, 70, 50, 55, 77, 77)
    kept = ch.counted(played, 6)
    assert [r.percent for r in kept] == [61, 78, 72, 57, 96, 29]  # in the order played
    assert ch.result(played, 6, 60).score == 56 and not ch.result(played, 6, 60).passed
    judged = ch.result(kept, 6, 60)
    assert (judged.score, judged.rounds, judged.passed) == (66, 6, True)
    # rounds after the first eight never count, however good
    assert ch.counted(shadows(10, 10, 10, 10, 10, 10, 10, 10, 100, 100), 6) == shadows(*[10] * 6)


def test_counting_changes_nothing_when_no_more_rounds_were_played_than_asked():
    exact = tuple(ch.Round("quick", f"q{i}", p) for i, p in enumerate((10, 0, 7, 4)))
    assert ch.counted(exact, 4) == exact and ch.counted(exact, 6) == exact
    assert ch.counted(exact, 0) == exact  # a conversation asks for no rounds
    one_more = (*exact, ch.Round("quick", "q4", 10))
    assert [r.points for r in ch.counted(one_more, 4)] == [10, 7, 4, 10]  # the 0 is dropped
