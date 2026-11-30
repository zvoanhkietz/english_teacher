"""The learner's notebook: mistakes they keep making and words they met (for review)."""

from __future__ import annotations

from dataclasses import dataclass

from tutor.learner.models import Lesson, NotebookMistake, NotebookWord, normalize

MAX_MISTAKES = 60
MAX_WORDS = 120
MAX_WORD_LESSONS = 100
REVIEW_ITEMS = 8  # how many words or mistakes one review lesson takes


@dataclass(frozen=True, slots=True)
class Notebook:
    mistakes: tuple[NotebookMistake, ...]
    words: tuple[NotebookWord, ...]


def collect_words(lessons: tuple[Lesson, ...], limit: int = MAX_WORDS) -> tuple[NotebookWord, ...]:
    """New words from the lesson reports, newest lesson first; a word met again counts up."""
    seen: dict[str, NotebookWord] = {}
    for lesson in lessons:
        ai = (lesson.report or {}).get("ai") or {}
        for word in ai.get("new_words") or ():
            if not isinstance(word, dict):
                continue
            en = " ".join(str(word.get("en", "")).split())[:60]
            key = normalize(en)
            if not key:
                continue
            known = seen.get(key)
            vi = " ".join(str(word.get("vi", "")).split())[:120]
            seen[key] = (
                NotebookWord(en, vi, 1)
                if known is None
                else NotebookWord(known.en, known.vi or vi, known.count + 1)
            )
    return tuple(seen.values())[:limit]


def review_brief(notebook: Notebook, what: str) -> str:
    """What Emma is told for a review lesson (English, for the mission's brief)."""
    if what == "words":
        words = ", ".join(w.en for w in notebook.words[:REVIEW_ITEMS])
        return f"Review these words from earlier lessons: {words}."
    pairs = "; ".join(f"'{m.said}' -> '{m.better}'" for m in notebook.mistakes[:REVIEW_ITEMS])
    return (
        "Ask questions whose natural answers need these corrected sentences or patterns, and "
        f"check they now say them right: {pairs}."
    )
