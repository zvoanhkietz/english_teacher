"""The notebook: words met in lessons, and what a review lesson is told (pure)."""

from tutor.learner.models import Lesson, NotebookMistake
from tutor.learner.notebook import Notebook, collect_words, review_brief


def lesson(i: int, words) -> Lesson:
    return Lesson(f"l{i}", "p", "t", report={"ai": {"new_words": words}})


def test_words_are_collected_once_and_counted():
    lessons = (
        lesson(
            2, [{"en": "Went", "vi": ""}, {"en": "pillow", "vi": "cái gối"}, "junk", {"vi": "x"}]
        ),
        lesson(1, [{"en": "went", "vi": "đã đi"}]),
        Lesson("l0", "p", "t"),
    )
    words = collect_words(lessons)
    assert [(w.en, w.vi, w.count) for w in words] == [
        ("Went", "đã đi", 2),
        ("pillow", "cái gối", 1),
    ]
    assert collect_words(lessons, limit=1)[0].en == "Went"


def test_review_briefs_name_the_words_or_the_corrected_sentences():
    book = Notebook(
        (NotebookMistake("grammar", "I go", "I went", "vì", 3, "t"),),
        collect_words((lesson(1, [{"en": "pillow", "vi": "gối"}]),)),
    )
    assert review_brief(book, "words") == "Review these words from earlier lessons: pillow."
    assert "'I go' -> 'I went'" in review_brief(book, "mistakes")
