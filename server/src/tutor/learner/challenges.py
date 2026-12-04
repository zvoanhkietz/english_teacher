"""Scored challenges (pure): how each round earns points, and the challenge's score 0..100.

Emma runs the rounds in conversation and reports each one with a <round …/> tag; the points are
computed here, never by the model. Shadowing is scored on this Mac from speech recognition.

- vocab_guess: Emma defines a word, the learner guesses. 10 at once, then 8/6/4/3/2 after
  1..5 hints; still not found after 5 hints: the word is shown, 1 point.
- shadowing: Emma says a sentence, the learner repeats. % of her words heard right, times
  how clearly their sounds were said (the phoneme scorer; Whisper's confidence without it);
  the score is the average.
- quick_fire: a quick question. Right: 10 within 3 s, 7 within 6 s, 4 later; wrong: 0.
- listen_story: a question about the story. Right 10, wrong 0.
- story_build: Emma paints a scene, the learner tells what happens next, part by part. Each
  part scores by its length on this Mac (4+ words 4, 8+ words 7, 15+ words 10); a part that
  leaves the story (Emma says so) gets half.
- clarify: Emma says something vague on purpose; the learner must ask the right question to
  make it clear. Asked well 10, asked something but not what was unclear 4, no question 0.

Emma marks each round live, as the teacher: she is kind and quick. After the lesson the grader
(a strict examiner) reads the whole transcript and gives its own verdict on every round:
`checked` applies it. Its verdict decides; a round it says nothing about keeps Emma's mark.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Protocol

VOCAB_POINTS = (10, 8, 6, 4, 3, 2)  # by hints used before the right guess
VOCAB_MAX_HINTS = 5
VOCAB_REVEALED = 1  # not found after the last hint: Emma tells the word
QUICK_FAST_MS = 3000
QUICK_OK_MS = 6000
QUICK_POINTS = (10, 7, 4)  # fast, ok, slow (right answers only)
QUESTION_POINTS = 10
STORY_FULL_WORDS = 15  # words for a part to score 10 (the default; higher bands ask more)
STORY_GOOD_SHARE = 0.55  # this share of them scores 7
STORY_SOME_SHARE = 0.27  # and this share 4
STORY_TOO_SHORT = 2
CLARIFY_POINTS = {"yes": 10, "partly": 4, "no": 0}
ROUND_MAX = 10
SHADOW_CLARITY_FULL = 0.9  # Whisper word confidence counted as perfectly clear
SHADOW_MIN_COVERAGE = 0.5  # this share of the sentence's words heard: they tried to say it
SHADOW_MIN_PRON = 50  # or this much of its sounds
MIN_ROUNDS = 4  # fewer rounds: the challenge was not played far enough to pass
PASS_SCORE = 60  # a challenge scored at least this counts as done

SCORED = ("vocab_guess", "shadowing", "quick_fire", "listen_story", "story_build", "clarify")
ROUND_KIND = {
    "vocab_guess": "vocab",
    "shadowing": "shadow",
    "quick_fire": "quick",
    "listen_story": "question",
    "story_build": "story",
    "clarify": "clarify",
}

_WORD = re.compile(r"[\w']+", re.UNICODE)
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"”']?\s+")
_SAY_CUE = re.compile(
    r"\brepeat after me[.:,!]?\s*|\b(?:say|repeat)\b[^.!?:]{0,30}:\s*", re.IGNORECASE
)


@dataclass(frozen=True, slots=True)
class Round:
    kind: str  # vocab | shadow | quick | question
    item: str  # the word, the model sentence or the question
    points: int
    max_points: int = ROUND_MAX
    said: str = ""
    meaning_vi: str = ""
    hints: int = 0
    solved: bool = True
    percent: int | None = None  # shadowing only
    checked: str = ""  # the grader's verdict after the lesson: right | partly | wrong


class Verdict(Protocol):
    """One of the grader's round checks (learner/report.py RoundCheck)."""

    @property
    def round(self) -> int: ...
    @property
    def verdict(self) -> str: ...


QUESTION_PARTLY = 5
QUICK_PARTLY = 4  # right in meaning, with grammar mistakes (or close)
VOCAB_PARTLY = 4  # found only once it was nearly given away, or a near word
STORY_VERDICT = {"right": 10, "partly": 5, "wrong": 1}  # judged on quality, not length


def _checked_points(r: Round, verdict: str) -> int:
    right, partly = verdict == "right", verdict == "partly"
    if r.kind == "quick":
        return (
            (r.points if r.solved else QUICK_POINTS[1])
            if right
            else (QUICK_PARTLY if partly else 0)
        )
    if r.kind == "question":
        return QUESTION_POINTS if right else (QUESTION_PARTLY if partly else 0)
    if r.kind == "vocab":
        if right:
            return r.points if r.solved else VOCAB_POINTS[3]
        return min(r.points, VOCAB_PARTLY) if partly else VOCAB_REVEALED
    if r.kind == "story":
        return STORY_VERDICT[verdict]
    if r.kind == "clarify":
        return CLARIFY_POINTS["yes" if right else "partly" if partly else "no"]
    return r.points


def checked(rounds: tuple[Round, ...], checks: Iterable[Verdict]) -> tuple[Round, ...]:
    """The rounds as the grader judged them (1 = the first round). Shadowing is measured, not
    judged: it keeps its own score."""
    verdicts = {c.round: c.verdict for c in checks}
    out = []
    for number, r in enumerate(rounds, start=1):
        verdict = verdicts.get(number)
        if verdict is None or r.kind == "shadow":
            out.append(r)
            continue
        points = _checked_points(r, verdict)
        out.append(replace(r, points=points, solved=verdict != "wrong", checked=verdict))
    return tuple(out)


@dataclass(frozen=True, slots=True)
class ChallengeResult:
    score: int  # 0..100
    rounds: int
    passed: bool


def vocab_points(hints: int, solved: bool, max_hints: int = VOCAB_MAX_HINTS) -> int:
    """`max_hints`: how many hints this learner's band allows before the word is given away."""
    if not solved or hints > max_hints:
        return VOCAB_REVEALED
    return VOCAB_POINTS[min(max(0, hints), VOCAB_MAX_HINTS)]


def quick_points(correct: bool, latency_ms: int | None, fast_ms: int = QUICK_FAST_MS) -> int:
    """`fast_ms`: an answer this fast scores in full; up to twice as long scores 7."""
    if not correct:
        return 0
    if latency_ms is None or latency_ms <= fast_ms:
        return QUICK_POINTS[0]
    return QUICK_POINTS[1] if latency_ms <= 2 * fast_ms else QUICK_POINTS[2]


def story_points(word_count: int, on_topic: bool, full_words: int = STORY_FULL_WORDS) -> int:
    """`full_words`: words for a part to score in full; about half of that scores 7, a
    quarter 4."""
    steps = (
        (full_words, 10),
        (round(full_words * STORY_GOOD_SHARE), 7),
        (round(full_words * STORY_SOME_SHARE), 4),
    )
    points = next((p for least, p in steps if word_count >= least), STORY_TOO_SHORT)
    return points if on_topic else round(points / 2)


def clarify_points(asked: str) -> int:
    return CLARIFY_POINTS.get(asked.lower(), 0)


def words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def model_sentence(teacher_text: str) -> str:
    """Emma's sentence to repeat: what follows her last "Say:" ("Great! Now say: I like tea.").

    "" when she asked for no repeat in this turn: a question or a comment is not a model.
    """
    cues = list(_SAY_CUE.finditer(teacher_text))
    if not cues:
        return ""
    rest = teacher_text[cues[-1].end() :].strip()
    first = _SENTENCE_END.split(rest, maxsplit=1)[0]  # "Say: I like tea. Ready?" -> one sentence
    return first.strip().strip("\"“”'")


def attempted(model: str, heard: str, pron_percent: int | None = None) -> bool:
    """Did the learner try to say `model`? Either the words match (speech recognition), or
    the sounds do (it writes "33" for "thirty-three" and "Turdy Tree" for a th said as t)."""
    if not model:
        return False
    return coverage(model, heard) >= SHADOW_MIN_COVERAGE or (pron_percent or 0) >= SHADOW_MIN_PRON


def coverage(model: str, heard: str) -> float:
    """Share of the model's words that were heard (0..1)."""
    target = words(model)
    if not target:
        return 0.0
    said = set(words(heard))
    return sum(1 for w in target if w in said) / len(target)


def shadow_percent(
    model: str, heard: str, mean_p: float | None, pron_percent: int | None = None
) -> int:
    """Share of the model's words that were heard, times how clearly they were said.

    With a measurement of the sounds themselves (`pron_percent`) that is the score: a word
    left out already scores nothing there. Without one it is the words speech recognition
    heard, times its confidence in them.
    """
    if pron_percent is not None:
        return pron_percent
    clarity = 1.0 if mean_p is None else min(1.0, mean_p / SHADOW_CLARITY_FULL)
    return round(100 * coverage(model, heard) * clarity)


SPARE_ROUNDS = 2  # rounds past the ones asked that may replace a bad one


def _value(r: Round) -> float:
    if r.percent is not None:
        return r.percent / 100
    return r.points / r.max_points if r.max_points else 0.0


def counted(rounds: tuple[Round, ...], asked: int) -> tuple[Round, ...]:
    """The rounds a mission is judged on: the best `asked` of the first `asked + 2`, in the
    order they were played. Emma often plays more rounds than the mission asks, and a first
    round is easily lost to a slow start: neither should sink the score. The learner's skills
    are still measured on every round (learner/evidence.py)."""
    if asked <= 0:
        return rounds
    head = rounds[: asked + SPARE_ROUNDS]
    if len(head) <= asked:
        return head
    best = sorted(range(len(head)), key=lambda i: (-_value(head[i]), i))[:asked]
    return tuple(head[i] for i in sorted(best))


def result(
    rounds: tuple[Round, ...], min_rounds: int = MIN_ROUNDS, pass_score: int = PASS_SCORE
) -> ChallengeResult | None:
    """`min_rounds` and `pass_score` come from the mission's criteria (learner/criteria.py)."""
    if not rounds:
        return None
    if all(r.percent is not None for r in rounds):
        score = round(sum(r.percent or 0 for r in rounds) / len(rounds))
    else:
        score = round(100 * sum(r.points for r in rounds) / sum(r.max_points for r in rounds))
    return ChallengeResult(score, len(rounds), len(rounds) >= min_rounds and score >= pass_score)
