from tutor.audio import pron_feedback as fb
from tutor.audio.pronunciation import EN_PHONES, PhoneScore, PronResult, WordScore


def ok(ipa: str) -> PhoneScore:
    return PhoneScore(ipa, 0.95, ipa)


def off(ipa: str, heard: str, score: float = 0.01) -> PhoneScore:
    return PhoneScore(ipa, score, heard)


def word(text: str, *phones: PhoneScore) -> WordScore:
    return WordScore(text, phones)


def sentence(*words: WordScore) -> PronResult:
    return PronResult(" ".join(w.word for w in words), words)


ME = word("I", ok("aɪ"))
SO = word("so", ok("s"), ok("oʊ"))


def test_a_clear_sentence_needs_no_work():
    clear = sentence(ME, word("think", ok("θ"), ok("ɪ"), ok("ŋ"), ok("k")), SO)
    assert fb.focus(clear) is None and fb.is_clear(clear)
    assert fb.teacher_line(clear) == 'asked "I think so", clarity 100% (clear)'


def test_th_said_as_t_gets_the_tongue_tip():
    tink = sentence(ME, word("think", off("θ", "t"), ok("ɪ"), ok("ŋ"), ok("k")), SO)
    found = fb.focus(tink)
    assert found is not None
    assert (found.word, found.ipa, found.heard, found.kind) == ("think", "θ", "t", "swap")
    assert "lưỡi" in found.tip_vi and "/t/" in found.tip_vi
    # one wrong sound in a short sentence still scores 86%: it is reported all the same
    assert fb.teacher_line(tink) == 'asked "I think so", clarity 86% | think: /θ/ sounded like /t/'


def test_a_dropped_final_consonant_is_named_as_such():
    wen = sentence(ME, word("went", ok("w"), ok("ɛ"), ok("n"), off("t", "")))
    found = fb.focus(wen)
    assert found is not None and found.kind == "final" and found.heard == ""
    assert "âm cuối /t/" in found.tip_vi and "went" in found.tip_vi
    assert "went: final /t/ missing" in fb.teacher_line(wen)


def test_emma_is_told_about_the_same_sound_the_learner_is_shown():
    # the vowel scored lowest, but the dropped final /t/ is what the card asks to try again
    marke = sentence(
        word("market", ok("m"), ok("ɑːɹ"), ok("k"), off("ɪ", "", 0.0), off("t", "", 0.01))
    )
    found = fb.focus(marke)
    assert found is not None and (found.ipa, found.kind) == ("t", "final")
    assert "market: final /t/ missing" in fb.teacher_line(marke)


def test_a_sound_lost_inside_a_word_and_an_unknown_swap():
    lost = sentence(word("street", ok("s"), off("t", ""), ok("ɹ"), ok("iː"), ok("t")))
    found = fb.focus(lost)
    assert found is not None and found.kind == "missing" and "street" in found.tip_vi
    assert "/t/ missing" in fb.teacher_line(lost) and "final" not in fb.teacher_line(lost)
    odd = sentence(word("map", off("m", "k"), ok("æ"), ok("p")))
    found = fb.focus(odd)
    assert found is not None and found.kind == "unclear" and "/k/" in found.tip_vi


def test_a_typical_swap_comes_before_other_weak_sounds_and_only_one_is_chosen():
    both = sentence(
        word("map", off("m", "k", 0.0), ok("æ"), ok("p")),  # odd, and the lowest score
        word("fish", ok("f"), ok("ɪ"), off("ʃ", "s", 0.1)),  # typical: sh -> s
        word("three", off("θ", "t", 0.05), ok("ɹ"), ok("iː")),  # the most typical of all
    )
    found = fb.focus(both)
    assert found is not None and (found.word, found.ipa) == ("three", "θ")


def test_of_two_equal_swaps_the_worse_one_is_chosen():
    two = sentence(
        word("think", off("θ", "t", 0.1), ok("ɪ"), ok("ŋ"), ok("k")),
        word("three", off("θ", "t", 0.0), ok("ɹ"), ok("iː")),
    )
    found = fb.focus(two)
    assert found is not None and found.word == "three"


def test_unsure_sounds_are_not_called_errors():
    unsure = sentence(word("think", PhoneScore("θ", 0.3, "t"), ok("ɪ"), ok("ŋ"), ok("k")), SO, SO)
    assert fb.focus(unsure) is None  # nothing was clearly wrong
    unsure_low = sentence(word("the", PhoneScore("ð", 0.3, "d"), PhoneScore("ə", 0.3, "ɛ")))
    assert fb.focus(unsure_low) is None
    assert "the: a little unclear" in fb.teacher_line(unsure_low)


def test_emma_hears_about_at_most_three_words_the_one_to_work_on_first():
    bad = [word(f"w{i}", off("s", "ʃ"), ok("iː")) for i in range(4)]
    worst = word("zero", off("z", "s"), off("ɪɹ", "i"), off("oʊ", "ɔ"))
    result = sentence(*bad, worst)
    line = fb.teacher_line(result)
    assert line.count("|") == fb.MAX_WEAK_WORDS
    chosen = fb.focus(result)
    assert chosen is not None and chosen.word == "w0"  # s -> sh is the more typical swap
    notes = line.split(" | ")[1:]
    assert notes[0].startswith("w0:")  # what the learner is shown comes first
    assert notes[1].startswith("zero:")  # then the weakest


def test_in_a_clear_sentence_one_odd_sound_is_not_made_into_a_lesson():
    # "it is" said for "it's": one low sound, 97% overall
    many = [word(f"w{i}", ok("l"), ok("aɪ"), ok("k")) for i in range(10)]
    odd = sentence(*many, word("it's", ok("ɪ"), ok("t"), off("s", "z")))
    assert odd.percent >= fb.CLEAR_PERCENT
    assert fb.focus(odd) is None and fb.is_clear(odd)
    assert fb.teacher_line(odd).endswith("(clear)")
    # but a typical swap or a dropped ending is still worth a word, even there
    th = sentence(*many, word("think", off("θ", "t"), ok("ɪ"), ok("ŋ"), ok("k")))
    assert th.percent >= fb.CLEAR_PERCENT and fb.focus(th) is not None and not fb.is_clear(th)
    ending = sentence(*many, word("went", ok("w"), ok("ɛ"), ok("n"), off("t", "")))
    found = fb.focus(ending)
    assert found is not None and found.kind == "final"


def test_tips_only_name_real_sounds():
    for tip in fb.TIPS:
        assert tip.targets <= set(EN_PHONES) and tip.heard <= set(EN_PHONES), tip
    assert set(EN_PHONES) >= fb.VOWELS
