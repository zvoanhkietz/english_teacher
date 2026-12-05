"""What can be measured about a lesson on this Mac, without asking Claude (pure)."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from itertools import pairwise
from statistics import median
from typing import Any

from tutor.audio.speech_stats import SpeechStats, combine
from tutor.learner.lexical import lexical_stats
from tutor.learner.models import PronAttempt, Turn
from tutor.learner.practice import mean_percent, practised

TEACHER_WORDS_PER_SECOND = 2.5  # Emma speaks ~150 words a minute
# The learner asks to hear something again, or says they did not understand.
MIN_WORDS_FOR_ERROR_RATE = 40  # fewer words: a rate per 100 words would be noise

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
    # the device dropped and never came back: the lesson closed as dropped (session/parking.py)
    drops: int = 0
    vi_turns: int = 0
    repeat_requests: int = 0
    unfinished_turns: int = 0
    # shadowing lessons: how much of Emma's model sentence the learner repeated (0..1)
    shadow_match: float | None = None
    # fluency from word timestamps (audio/speech_stats.py); None when no turn has them
    articulation_wpm: float | None = None  # words per minute of speech, pauses left out
    mean_run_words: float | None = None  # words between two pauses, on average
    pause_ratio: float | None = None  # share of the speaking time that was silence
    # vocabulary (learner/lexical.py)
    mtld: float | None = None
    rare_share: float | None = None  # of their different words: outside the ~3,000 most common
    # grammar mistakes noticed per 100 words (an underestimate: speech recognition tidies up)
    errors_per_100: float | None = None
    # share of the learner's turns answered with the transcript on screen; None: not recorded
    saw_text_share: float | None = None
    # sentences Emma asked them to say, measured sound by sound (learner/practice.py)
    pron_sentences: int = 0
    pron_tries: int = 0
    pron_percent: float | None = None  # how clearly, at the last try of each sentence
    pron_first_percent: float | None = None  # and at the first try

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_metrics(
    turns: tuple[Turn, ...],
    events: tuple[str, ...],
    duration_s: float,
    shadowing: bool = False,
    grammar_mistakes: int = 0,
    pron: tuple[PronAttempt, ...] = (),
) -> LessonMetrics:
    said = practised(pron)
    at_first, at_last = mean_percent(said, first=True), mean_percent(said)
    learner = [t for t in turns if t.who == "learner"]
    english = [t for t in learner if t.lang == "en"]
    speech = _speech(english)
    lexical = lexical_stats([t.text for t in english])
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
        talk_share=talk_share(seconds, sum(_word_count(t) for t in teacher)),
        words=sum(words),
        wpm=round(sum(words) / seconds * 60, 1) if seconds > 0 else None,
        mean_turn_words=round(sum(words) / len(words), 1) if words else None,
        longest_turn_words=max(words, default=0),
        clarity=_clarity(learner),
        median_latency_ms=round(median(latencies)) if latencies else None,
        hints=events.count("hint"),
        silences=events.count("silence"),
        barge_ins=events.count("barge_in"),
        drops=events.count("dropped"),
        vi_turns=sum(1 for t in learner if t.lang == "vi"),
        repeat_requests=sum(1 for t in learner if _REPEAT_REQUEST.search(t.text)),
        unfinished_turns=sum(1 for t in learner if not _ENDS_SENTENCE.search(t.text)),
        shadow_match=shadow_match(turns) if shadowing else None,
        articulation_wpm=speech.articulation_wpm,
        mean_run_words=speech.mean_run_words,
        pause_ratio=speech.pause_ratio,
        mtld=lexical.mtld,
        rare_share=lexical.rare_share,
        errors_per_100=_per_100(grammar_mistakes, lexical.words),
        saw_text_share=_saw_text_share(learner),
        pron_sentences=len(said),
        pron_tries=len(pron),
        pron_percent=round(at_last, 1) if at_last is not None else None,
        pron_first_percent=round(at_first, 1) if at_first is not None else None,
    )


def _speech(english: list[Turn]) -> SpeechStats:
    """The lesson's fluency sample: every English learner turn that has timing."""
    return combine(
        [
            SpeechStats(_word_count(t), t.speech_s, t.pauses or 0, _pause_s(t), t.runs or 1)
            for t in english
            if t.speech_s is not None and t.speech_s > 0
        ]
    )


def _pause_s(turn: Turn) -> float:
    """Silence inside the turn: its whole length minus the time spent speaking."""
    return max(0.0, (turn.seconds or 0.0) - (turn.speech_s or 0.0))


def _per_100(count: int, words: int) -> float | None:
    return round(count / words * 100, 1) if words >= MIN_WORDS_FOR_ERROR_RATE else None


def _saw_text_share(learner: list[Turn]) -> float | None:
    known = [t.saw_text for t in learner if t.saw_text is not None]
    return round(sum(1 for seen in known if seen) / len(known), 2) if known else None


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


def talk_share(learner_s: float, teacher_words: int) -> float | None:
    """The learner's share of the talking: their speaking time against Emma's, which is taken
    from her words (how slowly her voice reads them to a beginner must not count against the
    learner). The one sum for it: the lesson's report and the count Emma is told while the
    lesson runs (learner/mission_progress.py) both use it."""
    return _ratio(learner_s, learner_s + teacher_words / TEACHER_WORDS_PER_SECOND)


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
