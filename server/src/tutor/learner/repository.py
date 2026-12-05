"""Storage contracts for learner data. Business logic depends on these, not on SQLite."""

from __future__ import annotations

from typing import Protocol

from tutor.learner.challenges import Round
from tutor.learner.models import (
    Evaluation,
    Lesson,
    LessonEnd,
    LessonStatus,
    Mistake,
    NotebookMistake,
    Profile,
    PronAttempt,
    RecurringMistake,
    Turn,
)
from tutor.llm.usage import Usage


class ProfileRepository(Protocol):
    async def find_all(self) -> tuple[Profile, ...]: ...

    async def find_by_id(self, profile_id: str) -> Profile | None: ...

    async def create(self, profile: Profile) -> Profile: ...

    async def update(self, profile: Profile) -> Profile: ...

    async def delete(self, profile_id: str) -> bool: ...

    async def set_level(self, profile_id: str, cefr: str, confidence: float) -> None: ...

    async def set_level_source(self, profile_id: str, source: str) -> None: ...


class LessonRepository(Protocol):
    async def create(self, lesson: Lesson) -> Lesson: ...

    async def set_mission(self, lesson_id: str, mission_id: str) -> None: ...

    async def append_turn(self, turn: Turn) -> None: ...

    async def delete_turn(self, lesson_id: str, seq: int) -> None: ...

    async def append_event(self, lesson_id: str, kind: str, at_s: float) -> None: ...

    async def append_mistake(self, mistake: Mistake) -> None: ...

    async def add_fact(self, profile_id: str, lesson_id: str, text: str, created_at: str) -> None:
        """Remember a lasting fact about the learner (ignored if already known)."""
        ...

    async def finish(self, end: LessonEnd) -> None: ...

    async def add_ai_usage(self, lesson_id: str, purpose: str, usage: Usage) -> None:
        """What Claude used for this lesson ("lesson": Emma's turns, "grading")."""
        ...

    async def ai_cost_since(self, since: str) -> tuple[int, float]:
        """(lessons with a learner turn, their Claude cost in USD) since a time."""
        ...

    async def close_stale(self, ended_at: str) -> int:
        """Lessons left 'active' by a crash become 'recorded'; returns how many."""
        ...

    async def find_by_id(self, lesson_id: str) -> Lesson | None: ...

    async def find_turns(self, lesson_id: str) -> tuple[Turn, ...]: ...

    async def find_mistakes(self, lesson_id: str) -> tuple[Mistake, ...]: ...

    async def find_by_profile(
        self, profile_id: str, page: int, limit: int
    ) -> tuple[tuple[Lesson, ...], int]:
        """Finished lessons, newest first, and the total count."""
        ...

    async def find_recent_recaps(self, profile_id: str, n: int) -> tuple[str, ...]: ...

    async def find_recurring_mistakes(
        self, profile_id: str, n: int
    ) -> tuple[RecurringMistake, ...]: ...

    async def find_facts(self, profile_id: str, n: int) -> tuple[str, ...]: ...

    async def find_mistake_book(self, profile_id: str, n: int) -> tuple[NotebookMistake, ...]:
        """Every distinct mistake, the most repeated and newest first."""
        ...

    async def find_events(self, lesson_id: str) -> tuple[str, ...]: ...

    async def append_round(self, lesson_id: str, r: Round) -> None: ...

    async def find_rounds(self, lesson_id: str) -> tuple[Round, ...]: ...

    async def append_pron_attempt(self, lesson_id: str, attempt: PronAttempt, at: str) -> None: ...

    async def find_pron_attempts(self, lesson_id: str) -> tuple[PronAttempt, ...]: ...

    async def save_evaluation(self, evaluation: Evaluation) -> None: ...

    async def find_by_status(
        self, statuses: tuple[LessonStatus, ...], max_attempts: int
    ) -> tuple[Lesson, ...]:
        """Lessons waiting for a grade, oldest first."""
        ...

    async def find_level_proposals(self, profile_id: str, n: int) -> tuple[tuple[str, float], ...]:
        """The grader's (cefr, confidence) of the newest graded lessons."""
        ...

    async def find_known_mistake_keys(self, profile_id: str, except_lesson: str) -> frozenset[str]:
        """Mistakes this learner made in other lessons (to tell an old mistake from a new one)."""
        ...

    async def find_since(self, profile_id: str, since: str) -> tuple[Lesson, ...]:
        """Finished lessons that started at or after `since` (ISO time)."""
        ...

    async def find_scored(self, profile_id: str, n: int) -> tuple[Lesson, ...]:
        """The newest lessons that have a score, newest first."""
        ...
