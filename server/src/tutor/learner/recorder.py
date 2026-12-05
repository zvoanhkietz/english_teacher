"""What the lesson engine tells the learner store while a lesson runs.

The orchestrator only knows this interface (like it knows `Journal`). Recording must never slow
down or break a lesson: calls return at once and failures are logged, not raised.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from tutor.llm.usage import Usage

if TYPE_CHECKING:
    from tutor.learner.challenges import Round

Notify = Callable[[str], None]  # called with a lesson id once its report is ready
RoundNotify = Callable[["Round"], None]  # a challenge round was just scored


@dataclass(frozen=True, slots=True)
class LessonStartInfo:
    lesson_id: str | None = None
    profile_text: str | None = None  # goes into the first <ctx> as learner_profile
    mission_text: str | None = None
    mission_type: str | None = None
    keep_audio: bool = True  # lessons without a profile keep the old behaviour
    band: int | None = None  # the band the mission is pitched at (its numbers follow from it)
    exam: bool = False  # exam conditions: chat closed, no hints
    goal_turns: int = 0  # learner turns the mission asks for (0: it does not count turns)
    goal_rounds: int = 0  # rounds the mission asks for
    cefr: str | None = None  # the learner's level (None: not placed yet): sets her pace
    name: str | None = None  # what Emma calls them in her first words


@dataclass(frozen=True, slots=True)
class LearnerTurnStats:
    lang: str = "en"
    seconds: float = 0.0
    mean_p: float | None = None
    latency_ms: int | None = None
    speech_s: float | None = None
    pauses: int | None = None
    runs: int | None = None
    saw_text: bool | None = None


class LessonRecorder(Protocol):
    def on_graded(self, notify: Notify) -> None: ...

    def on_round(self, notify: RoundNotify) -> None: ...

    def round(self, attrs: dict[str, str]) -> None:
        """Emma's <round …/> tag: one challenge round finished."""
        ...

    async def begin(self, profile_id: str, mission_id: str | None) -> LessonStartInfo: ...

    def learner_turn(self, text: str, stats: LearnerTurnStats) -> None: ...

    def retract_learner_turn(self) -> None:
        """The learner kept talking: the turn just recorded comes again, whole, in the next one."""
        ...

    def teacher_turn(
        self,
        text: str,
        interrupted: bool,
        closing: bool = False,
        text_vi: str = "",
        vi_first: bool = False,
    ) -> None:
        """`text`: her English; `text_vi`: what she said in Vietnamese (kept as its own turn);
        `vi_first`: the Vietnamese came before the English (help first, then the line to say)."""
        ...

    def ai_usage(self, usage: Usage) -> None:
        """What one of Emma's turns used (tokens, and USD as Claude reports it)."""
        ...

    def pronounced(self, percent: int, text: str = "", weak: tuple[str, ...] = ()) -> None:
        """How clearly the learner's latest turn, a practice sentence, was said (0..100),
        with the sentence and the sounds that were off."""
        ...

    def mistake(self, kind: str, said: str, better: str, why_vi: str) -> None: ...

    def note(self, text: str) -> None:
        """A lasting fact about the learner that the teacher wants to remember."""
        ...

    def alert(self, kind: str, why_vi: str) -> None:
        """A sign of danger in what the learner said (prompts.py SAFETY): tell the admin now."""
        ...

    def event(self, kind: str) -> None: ...

    def level(self, cefr: str, confidence: float) -> None: ...

    async def finish(self) -> str | None:
        """Close the lesson; returns its id, or None when nothing was being recorded."""
        ...


class NullRecorder:
    def on_graded(self, notify: Notify) -> None:
        return None

    def on_round(self, notify: RoundNotify) -> None:
        return None

    def round(self, attrs: dict[str, str]) -> None:
        return None

    async def begin(self, profile_id: str, mission_id: str | None) -> LessonStartInfo:
        return LessonStartInfo()

    def learner_turn(self, text: str, stats: LearnerTurnStats) -> None:
        return None

    def retract_learner_turn(self) -> None:
        return None

    def teacher_turn(
        self,
        text: str,
        interrupted: bool,
        closing: bool = False,
        text_vi: str = "",
        vi_first: bool = False,
    ) -> None:
        return None

    def ai_usage(self, usage: Usage) -> None:
        return None

    def pronounced(self, percent: int, text: str = "", weak: tuple[str, ...] = ()) -> None:
        return None

    def mistake(self, kind: str, said: str, better: str, why_vi: str) -> None:
        return None

    def note(self, text: str) -> None:
        return None

    def alert(self, kind: str, why_vi: str) -> None:
        return None

    def event(self, kind: str) -> None:
        return None

    def level(self, cefr: str, confidence: float) -> None:
        return None

    async def finish(self) -> str | None:
        return None
