"""What can be measured about a lesson on this Mac, without asking Claude (pure)."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from itertools import pairwise
from statistics import median
from typing import Any

from tutor.learner.models import Turn

TEACHER_WORDS_PER_SECOND = 2.5  # Emma speaks ~150 words a minute
# The learner asks to hear something again, or says they did not understand.
_REPEAT_REQUEST = re.compile(
    r"\b(say (that|it) again|repeat|pardon|again please|slowly|didn'?t (catch|understand)|"
    r"don'?t understand|what do you mean)\b|nói lại|lặp lại|chậm lại|không hiểu",
    re.IGNORECASE,
)
_ENDS_SENTENCE = re.compile(r"[.!?…]\s*$")
_WORD = re.compile(r"[\w']+", re.UNICODE)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?:])\s+")


@dataclass(frozen=True, slots=True)
class LessonMetrics:
    duration_s: float = 0.0
    learner_turns: int = 0
    learner_seconds: float = 0.0
    teacher_seconds: float = 0.0
    talk_share: float | None = None  # learner speaking time / all speaking time
    words: int = 0
    wpm: float | None = None
    mean_turn_words: float | None = None
    longest_turn_words: int = 0
    clarity: float | None = None  # Whisper word confidence on English turns (0..1)
    median_latency_ms: int | None = None
    hints: int = 0
    silences: int = 0
    barge_ins: int = 0
    vi_turns: int = 0
    repeat_requests: int = 0
    unfinished_turns: int = 0
    # shadowing lessons: how much of Emma's model sentence the learner repeated (0..1)
    shadow_match: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_metrics(
    turns: tuple[Turn, ...], events: tuple[str, ...], duration_s: float, shadowing: bool = False
) -> LessonMetrics:
    learner = [t for t in turns if t.who == "learner"]
    teacher = [t for t in turns if t.who == "teacher"]
    words = [_word_count(t) for t in learner]
    seconds = sum(t.seconds or 0.0 for t in learner)
    teacher_s = sum(_word_count(t) for t in teacher) / TEACHER_WORDS_PER_SECOND
    latencies = [t.latency_ms for t in learner if t.latency_ms is not None]
    return LessonMetrics(
        duration_s=round(duration_s, 1),
        learner_turns=len(learner),
        learner_seconds=round(seconds, 1),
        teacher_seconds=round(teacher_s, 1),
        talk_share=_ratio(seconds, seconds + teacher_s),
        words=sum(words),
        wpm=round(sum(words) / seconds * 60, 1) if seconds > 0 else None,
        mean_turn_words=round(sum(words) / len(words), 1) if words else None,
        longest_turn_words=max(words, default=0),
        clarity=_clarity(learner),
        median_latency_ms=round(median(latencies)) if latencies else None,
        hints=events.count("hint"),
        silences=events.count("silence"),
        barge_ins=events.count("barge_in"),
        vi_turns=sum(1 for t in learner if t.lang == "vi"),
        repeat_requests=sum(1 for t in learner if _REPEAT_REQUEST.search(t.text)),
        unfinished_turns=sum(1 for t in learner if not _ENDS_SENTENCE.search(t.text)),
        shadow_match=shadow_match(turns) if shadowing else None,
    )


def shadow_match(turns: tuple[Turn, ...]) -> float | None:
    """For each learner turn right after Emma: the share of her last sentence's words they said.
    Emma says a little more around it ("Great! Now say: ..."), so her last sentence is the model."""
    scores = []
    for before, after in pairwise(turns):
        if before.who != "teacher" or after.who != "learner":
            continue
        model = _words(_SENTENCE_BREAK.split(before.text.strip())[-1])
        said = set(_words(after.text))
        if model:
            scores.append(sum(1 for w in model if w in said) / len(model))
    return round(sum(scores) / len(scores), 3) if scores else None


def _words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def _word_count(turn: Turn) -> int:
    return turn.words if turn.words is not None else len(turn.text.split())


def _ratio(part: float, whole: float) -> float | None:
    return round(part / whole, 2) if whole > 0 else None


def _clarity(learner: list[Turn]) -> float | None:
    """Mean word confidence of English turns, weighted by how many words each turn has."""
    scored = [
        (t.mean_p, _word_count(t)) for t in learner if t.lang == "en" and t.mean_p is not None
    ]
    total = sum(w for _, w in scored)
    if total == 0:
        return None
    return round(sum(p * w for p, w in scored if p is not None) / total, 3)
