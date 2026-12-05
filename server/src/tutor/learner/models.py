"""Immutable learner data: profiles, lessons and what was said in them."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

ProfileKind = Literal["adult", "child"]
LessonStatus = Literal["active", "recorded", "evaluated", "skipped", "failed"]
Speaker = Literal["learner", "teacher"]

_NOT_WORD = re.compile(r"[^\w\s']+", re.UNICODE)


def normalize(text: str) -> str:
    """Lower-case, no punctuation, single spaces: the key for 'the same mistake / fact again'."""
    return " ".join(_NOT_WORD.sub(" ", text.lower()).split())


@dataclass(frozen=True, slots=True)
class Profile:
    id: str
    name: str
    kind: ProfileKind
    created_at: str
    avatar: str = ""
    occupation: str = ""
    interests: str = ""
    daily_goal_min: int = 10
    cefr: str | None = None
    cefr_confidence: float = 0.0
    keep_audio: bool = False  # keep this learner's utterances as WAV files for debugging
    goal_cefr: str | None = None  # the level they want to reach
    goal_months: int = 4
    goal_set_at: str | None = None
    commit_days: int = 5  # days a week they commit to practise (3..7)
    owner_email: str | None = None  # the account (Cloudflare login) it belongs to
    # where the starting level came from: "" the placement test, "self" the learner said it,
    # "admin" an admin placed it (store/migrations.py _V21_LEVEL_SOURCE)
    level_source: str = ""


@dataclass(frozen=True, slots=True)
class Lesson:
    id: str
    profile_id: str
    started_at: str
    ended_at: str | None = None
    duration_s: float = 0.0
    status: LessonStatus = "active"
    mission_id: str | None = None
    learner_turns: int = 0
    learner_seconds: float = 0.0
    recap: str = ""
    cefr: str | None = None
    overall: float | None = None
    speaking: float | None = None
    listening: float | None = None
    summary_vi: str | None = None
    eval_attempts: int = 0
    metrics: dict[str, Any] | None = None  # LessonMetrics.to_dict()
    report: dict[str, Any] | None = None  # {"scores": ..., "ai": AiReport | None}


@dataclass(frozen=True, slots=True)
class Evaluation:
    """The result of grading a lesson (or of deciding not to grade it)."""

    lesson_id: str
    status: LessonStatus  # evaluated | skipped | failed
    metrics: dict[str, Any]
    report: dict[str, Any] | None = None
    overall: float | None = None
    speaking: float | None = None
    listening: float | None = None
    summary_vi: str | None = None
    eval_cefr: str | None = None
    eval_confidence: float | None = None
    memory: str = ""
    attempted: bool = False  # Claude was asked (counts toward the retry limit)


@dataclass(frozen=True, slots=True)
class Turn:
    lesson_id: str
    seq: int
    who: Speaker
    text: str
    lang: str = "en"
    seconds: float | None = None
    words: int | None = None
    mean_p: float | None = None
    latency_ms: int | None = None
    interrupted: bool = False
    # learner turns: time spent speaking (pauses left out), pauses of 0.4 s or more, and
    # stretches of speech between them (audio/speech_stats.py); None before these were measured
    speech_s: float | None = None
    pauses: int | None = None
    runs: int | None = None
    # the transcript was on screen while they listened and answered; None: not recorded
    saw_text: bool | None = None


@dataclass(frozen=True, slots=True)
class PronAttempt:
    """One practice sentence, scored by the phoneme scorer."""

    text: str
    percent: int
    weak: tuple[str, ...] = ()  # the sounds that were off, e.g. "θ→t", "t→∅"


@dataclass(frozen=True, slots=True)
class Mistake:
    lesson_id: str
    profile_id: str
    kind: str
    better: str
    created_at: str
    said: str = ""
    why_vi: str = ""

    @property
    def key(self) -> str:
        return normalize(self.better)


@dataclass(frozen=True, slots=True)
class NotebookMistake:
    kind: str
    said: str
    better: str
    why_vi: str
    count: int
    last_at: str


@dataclass(frozen=True, slots=True)
class NotebookWord:
    en: str
    vi: str
    count: int


@dataclass(frozen=True, slots=True)
class RecurringMistake:
    said: str
    better: str
    count: int


@dataclass(frozen=True, slots=True)
class LessonEnd:
    """How a lesson finished (written once, when the recorder closes it)."""

    lesson_id: str
    ended_at: str
    duration_s: float
    status: LessonStatus
    learner_turns: int
    learner_seconds: float
    recap: str = ""
    cefr: str | None = None
