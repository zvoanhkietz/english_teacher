from tutor.audio.pron_engine import pair_words, spoken_words


def test_words_are_taken_as_written_without_punctuation():
    assert spoken_words("Say: I don't think so, Kiet!") == (
        "Say",
        "I",
        "don't",
        "think",
        "so",
        "Kiet",
    )
    assert spoken_words("It costs 3 dollars - well-done.") == (
        "It",
        "costs",
        "3",
        "dollars",
        "well-done",
    )
    assert spoken_words("  ...  ") == ()


def test_each_written_word_gets_its_sounds():
    paired = pair_words(("I", "think"), [["aɪ"], ["θ", "ɪ", "ŋ", "k"]])
    assert paired == (("I", ("aɪ",)), ("think", ("θ", "ɪ", "ŋ", "k")))


def test_sounds_the_scorer_does_not_know_are_left_out():
    # espeak may write a foreign name with a sound outside English
    assert pair_words(("Bach",), [["b", "ɑː", "x"]]) == (("Bach", ("b", "ɑː")),)


def test_a_different_split_cannot_be_paired():
    # espeak read "3" as "three" (fine) but "don't" as two words (not fine)
    assert pair_words(("don't", "go"), [["d", "oʊ", "n"], ["t"], ["ɡ", "oʊ"]]) is None
