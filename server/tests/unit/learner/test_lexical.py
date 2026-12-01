"""Vocabulary richness of what the learner said (pure)."""

import pytest

from tutor.learner.lexical import LexicalStats, lexical_stats, mtld, tokens

FREQ = {
    "i": 7.0,
    "go": 6.0,
    "to": 7.5,
    "the": 7.7,
    "market": 5.3,
    "and": 7.2,
    "buy": 5.5,
    "fish": 5.0,
    "negotiate": 4.0,
    "ubiquitous": 3.4,
    "infrastructure": 4.4,
    "it's": 6.5,
}


def zipf(word: str) -> float:
    return FREQ.get(word, 0.0)


def test_words_are_lower_case_letters_with_apostrophes():
    assert tokens("I don't GO to the market, 3 times!") == [
        "i",
        "don't",
        "go",
        "to",
        "the",
        "market",
        "times",
    ]
    assert tokens("  ...  ") == []


def test_rare_words_are_counted_among_the_words_the_list_knows():
    plain = lexical_stats(["I go to the market and buy fish."], zipf)
    assert plain.words == 8 and plain.distinct == 8 and plain.rare_share == 0
    rich = lexical_stats(["I negotiate ubiquitous infrastructure.", "Kiet Zalo xyz"], zipf)
    # i + three rare words known; the names and the unknown word are left out
    assert rich.rare_share == pytest.approx(0.75)
    assert lexical_stats(["Kiet Zalo"], zipf).rare_share is None
    assert lexical_stats([], zipf) == LexicalStats()


def test_diversity_needs_enough_words():
    assert mtld(["a", "b", "c"] * 5) is None
    assert lexical_stats(["I go to the market."], zipf).mtld is None


def test_repeating_yourself_scores_lower_than_varied_speech():
    repetitive = ["i", "go", "to", "the", "market"] * 20
    varied = [f"w{i}" for i in range(100)]
    mixed = [f"w{i % 40}" for i in range(100)]
    assert mtld(repetitive) < mtld(mixed) < mtld(varied)
    assert mtld(repetitive) < 15


def test_diversity_does_not_shrink_just_because_the_text_is_longer():
    base = [f"w{i % 30}" for i in range(120)]
    assert mtld(base * 3) == pytest.approx(mtld(base), rel=0.25)


def test_the_real_word_list_knows_common_from_rare():
    stats = lexical_stats(["I think the infrastructure is ubiquitous and refreshing."])
    assert stats.rare_share is not None and 0.2 < stats.rare_share < 0.7
