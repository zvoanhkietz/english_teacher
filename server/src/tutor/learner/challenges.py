"""Scored challenges (pure): how each round earns points, and the challenge's score 0..100.

Emma runs the rounds in conversation and reports each one with a <round …/> tag; the points are
computed here, never by the model. Shadowing is scored on this Mac from speech recognition.

- vocab_guess: Emma defines a word, the learner guesses. 10 at once, then 8/6/4/3/2 after
  1..5 hints; still not found after 5 hints: the word is shown, 1 point.
- shadowing: Emma says a sentence, the learner repeats. % of her words heard right, times
  how clearly they were said (Whisper's confidence); the score is the average.
- quick_fire: a quick question. Right: 10 within 3 s, 7 within 6 s, 4 later; wrong: 0.
- listen_story: a question about the story. Right 10, wrong 0.
- story_build: Emma paints a scene, the learner tells what happens next, part by part. Each
  part scores by its length on this Mac (4+ words 4, 8+ words 7, 15+ words 10); a part that
  leaves the story (Emma says so) gets half.
- clarify: Emma says something vague on purpose; the learner must ask the right question to
  make it clear. Asked well 10, asked something but not what was unclear 4, no question 0.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

VOCAB_POINTS = (10, 8, 6, 4, 3, 2)  # by hints used before the right guess
VOCAB_MAX_HINTS = 5
VOCAB_REVEALED = 1  # not found after the last hint: Emma tells the word
QUICK_FAST_MS = 3000
QUICK_OK_MS = 6000
QUICK_POINTS = (10, 7, 4)  # fast, ok, slow (right answers only)
QUESTION_POINTS = 10
STORY_POINTS = ((15, 10), (8, 7), (4, 4))  # (at least this many words, points)
STORY_TOO_SHORT = 2
CLARIFY_POINTS = {"yes": 10, "partly": 4, "no": 0}
ROUND_MAX = 10
SHADOW_CLARITY_FULL = 0.9  # Whisper word confidence counted as perfectly clear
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
_SENTENCE_BREAK = re.compile(r"(?<=[.!?:])\s+")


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


@dataclass(frozen=True, slots=True)
class ChallengeResult:
    score: int  # 0..100
    rounds: int
    passed: bool


def vocab_points(hints: int, solved: bool) -> int:
    if not solved:
        return VOCAB_REVEALED
    return VOCAB_POINTS[min(max(0, hints), VOCAB_MAX_HINTS)]


def quick_points(correct: bool, latency_ms: int | None) -> int:
    if not correct:
        return 0
    if latency_ms is None or latency_ms <= QUICK_FAST_MS:
        return QUICK_POINTS[0]
    return QUICK_POINTS[1] if latency_ms <= QUICK_OK_MS else QUICK_POINTS[2]


def story_points(word_count: int, on_topic: bool) -> int:
    points = next((p for least, p in STORY_POINTS if word_count >= least), STORY_TOO_SHORT)
    return points if on_topic else round(points / 2)


def clarify_points(asked: str) -> int:
    return CLARIFY_POINTS.get(asked.lower(), 0)


def words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def model_sentence(teacher_text: str) -> str:
    """Emma's sentence to repeat: the last one of her turn ("Great! Now say: I like tea.")."""
    last = _SENTENCE_BREAK.split(teacher_text.strip())[-1]
    return last.split(":", 1)[1].strip() if ":" in last else last


def shadow_percent(model: str, heard: str, mean_p: float | None) -> int:
    """Share of the model's words that were heard, times how clearly they were said."""
    target = words(model)
    if not target:
        return 0
    said = set(words(heard))
    coverage = sum(1 for w in target if w in said) / len(target)
    clarity = 1.0 if mean_p is None else min(1.0, mean_p / SHADOW_CLARITY_FULL)
    return round(100 * coverage * clarity)


def result(rounds: tuple[Round, ...]) -> ChallengeResult | None:
    if not rounds:
        return None
    if all(r.percent is not None for r in rounds):
        score = round(sum(r.percent or 0 for r in rounds) / len(rounds))
    else:
        score = round(100 * sum(r.points for r in rounds) / sum(r.max_points for r in rounds))
    return ChallengeResult(score, len(rounds), len(rounds) >= MIN_ROUNDS and score >= PASS_SCORE)
