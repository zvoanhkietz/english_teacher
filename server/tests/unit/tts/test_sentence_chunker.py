import pytest

from tutor.llm.tutor_script import Speech
from tutor.tts.sentence_chunker import MAX_CHARS, Segment, SentenceChunker


def chunk(pieces: list[Speech]) -> list[Segment]:
    c = SentenceChunker()
    out: list[Segment] = []
    for p in pieces:
        out.extend(c.feed(p))
    out.extend(c.flush())
    return out


def texts(segments: list[Segment]) -> list[str]:
    return [s.text.strip() for s in segments]


def test_two_sentences():
    out = chunk([Speech("en", "Mr. Lee is here today. Hi there, how are you?")])
    assert texts(out) == ["Mr. Lee is here today.", "Hi there, how are you?"]


def test_decimal_not_cut():
    out = chunk([Speech("en", "The price went up 3.5 percent this year. Wow.")])
    assert texts(out)[0] == "The price went up 3.5 percent this year."


def test_short_first_sentence_merged():
    out = chunk([Speech("en", "Nice! You went to the market yesterday. ")])
    assert texts(out) == ["Nice! You went to the market yesterday."]


def test_language_switch_cuts():
    out = chunk(
        [
            Speech("en", "Good try. "),
            Speech("vi", "Từ này nghĩa là chợ."),
            Speech("en", " Say it again."),
        ]
    )
    assert [(s.lang, s.text.strip()) for s in out] == [
        ("en", "Good try."),
        ("vi", "Từ này nghĩa là chợ."),
        ("en", "Say it again."),
    ]


def test_first_segment_cut_early_at_comma():
    text = "So you went to the market with your mother yesterday, and what did you buy there"
    c = SentenceChunker()
    first = c.feed(Speech("en", text))
    assert first and first[0].text.strip().endswith("yesterday,")


def test_second_segment_not_cut_early():
    c = SentenceChunker()
    c.feed(Speech("en", "That is a really lovely story about your family. "))
    later = c.feed(Speech("en", "So you went to the market with your mother yesterday, and"))
    assert later == ()


def test_overlong_segment_split():
    long = "word " * 60
    out = chunk([Speech("en", long)])
    assert all(len(s.text) <= MAX_CHARS for s in out)
    assert len(out) >= 2


@pytest.mark.parametrize("step", [1, 3, 7])
def test_no_words_lost_when_streamed(step):
    text = (
        "Hello Kiet! I think you did really well today, honestly. "
        "Let's try once more: e.g. say it slowly. Okay?"
    )
    pieces = [Speech("en", text[i : i + step]) for i in range(0, len(text), step)]
    out = chunk(pieces)
    assert "".join(s.text for s in out).split() == text.split()


def test_flush_resets_language():
    c = SentenceChunker()
    c.feed(Speech("vi", "chào bạn nhé"))
    c.flush()
    assert c.feed(Speech("en", "x")) == ()
    assert c.flush() == (Segment("en", "x"),)


def test_whitespace_only_dropped():
    assert chunk([Speech("en", "   ")]) == []


def test_a_tag_ends_the_finished_sentence_before_it_however_short():
    c = SentenceChunker()
    assert c.feed(Speech("en", "Well done! ")) == ()  # short: waits to be merged
    assert texts(list(c.cut_sentence())) == ["Well done!"]
    assert c.cut_sentence() == ()  # nothing left


def test_words_that_only_end_like_an_abbreviation_end_the_sentence():
    # "best." ends in "st.", "items." in "ms.": they are not St. or Ms.
    out = chunk([Speech("en", "That one is the best. These are your items. (Dr. Lee said so.)")])
    assert texts(out) == ["That one is the best.", "These are your items.", "(Dr. Lee said so.)"]
    c = SentenceChunker()
    c.feed(Speech("en", "The best. "))
    assert texts(list(c.cut_sentence())) == ["The best."]


def test_a_tag_inside_a_sentence_does_not_split_it():
    c = SentenceChunker()
    c.feed(Speech("en", "I think you should "))
    assert c.cut_sentence() == ()
    c.feed(Speech("en", "ask Mr. "))
    assert c.cut_sentence() == ()  # an abbreviation is not the end
    c.feed(Speech("en", "Lee."))
    assert texts(list(c.flush())) == ["I think you should ask Mr. Lee."]


def test_the_main_request_is_cut_into_its_own_segment():
    out = chunk([Speech("en", "Oh nice, a trip "), Speech("en", "Where to?", ask=True)])
    assert [(s.text.strip(), s.ask) for s in out] == [
        ("Oh nice, a trip", False),
        ("Where to?", True),
    ]


# Helen's lesson, 2026-12-05: the model wrote its question and then the same question in <ask>
# (13 of 24 turns), so she heard every question twice and answered over the second one.
def ask_turn(before: str, ask: str) -> list[tuple[str, bool]]:
    out = chunk([Speech("en", before), Speech("en", ask, ask=True), Speech("en", "")])
    return [(s.text.strip(), s.ask) for s in out]


def test_question_repeated_in_ask_is_said_once():
    assert ask_turn(
        "Yes! I know you have a cat at home.\n\nIs your cat big or small?",
        "Is your cat big or small?",
    ) == [
        ("Yes! I know you have a cat at home.", False),
        ("Is your cat big or small?", True),
    ]


@pytest.mark.parametrize(
    ("before", "ask"),
    [
        ("Is your cat big or small?", "Is your cat big, or small?"),  # punctuation differs
        ("Is it a elephant, or a bird?", "Is it an elephant, or a bird?"),  # one word fixed
        ("Do you want to keep talking, or stop now?", "Keep talking, or stop now?"),  # shortened
    ],
)
def test_near_copies_of_the_question_are_dropped(before: str, ask: str):
    assert ask_turn(f"Great job, Helen! {before}", ask) == [
        ("Great job, Helen!", False),
        (ask, True),
    ]


def test_a_lone_repeated_question_keeps_only_the_ask():
    assert ask_turn("Do you like cats?", "Do you like cats?") == [("Do you like cats?", True)]


@pytest.mark.parametrize(
    ("before", "ask"),
    [
        ("Say it again, Helen.", "Is your cat big, or small?"),
        ("Listen: fun.", "Say: fun."),  # a model to copy is meant to be heard twice
        ("Did you like it?", "What did you eat there?"),  # a different question
    ],
)
def test_other_sentences_before_the_ask_are_kept(before: str, ask: str):
    assert ask_turn(before, ask) == [(before, False), (ask, True)]


def test_question_before_an_empty_ask_is_still_said():
    out = chunk([Speech("en", "Do you like cats?"), Speech("en", " ", ask=True)])
    assert texts(out) == ["Do you like cats?"]
