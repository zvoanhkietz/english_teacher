"""Applies the game rules after each graded lesson and when the app is opened.

All changes of one profile's XP go through one lock, so a check-in and a lesson reward never
overwrite each other. A lesson is rewarded once: grading it again adds nothing.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime

import structlog

from tutor.learner.badges import LessonResult, ProfileStats, earned_badges
from tutor.learner.game import (
    AppliedXp,
    GameState,
    LessonFacts,
    after_lesson_day,
    apply_changes,
    checkin,
    lesson_changes,
    qualified,
    xp_needed,
)
from tutor.learner.grading import GradeOutcome
from tutor.learner.report import CEFR_ORDER
from tutor.learner.repository import ProfileRepository
from tutor.learner.roadmap import LEVEL_UNLOCK_SKILLS, roadmap_view
from tutor.learner.sqlite_game import EarnedBadge, LedgerRow, SqliteGameRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository

log = structlog.get_logger(__name__)
LEDGER_LIMIT = 50


@dataclass(frozen=True, slots=True)
class GameView:
    state: GameState
    xp_needed: int
    badges: tuple[EarnedBadge, ...]
    ledger: tuple[LedgerRow, ...]


def local_day(iso: str) -> date:
    """The day on this Mac's clock for a stored UTC time."""
    return datetime.fromisoformat(iso).astimezone().date()


class GameService:
    def __init__(
        self,
        repo: SqliteGameRepository,
        profiles: ProfileRepository,
        roadmap: SqliteRoadmapRepository | None,
        clock: Callable[[], datetime],
    ) -> None:
        self._repo = repo
        self._profiles = profiles
        self._roadmap = roadmap
        self._clock = clock
        self._lock = asyncio.Lock()

    async def view(self, profile_id: str, ledger: int = LEDGER_LIMIT) -> GameView:
        state = await self._repo.find_state(profile_id)
        return GameView(
            state,
            xp_needed(state.level),
            await self._repo.find_badges(profile_id),
            await self._repo.find_ledger(profile_id, ledger),
        )

    async def xp_since(self, profile_id: str, since: str) -> int:
        return await self._repo.xp_since(profile_id, since)

    async def has_lesson_xp(self, lesson_id: str) -> bool:
        return await self._repo.has_lesson_xp(lesson_id)

    async def reward_as_is(self, outcome: GradeOutcome) -> None:
        """Reward a lesson that could not be graded by Claude (measured score only)."""
        await self.after_grade(replace(outcome, status="evaluated"))

    async def lesson_ledger(self, profile_id: str, lesson_id: str) -> tuple[LedgerRow, ...]:
        return await self._repo.find_ledger(profile_id, LEDGER_LIMIT, lesson_id)

    async def checkin(self, profile_id: str) -> tuple[AppliedXp, ...]:
        """The app was opened: charge days without a lesson (each day once, at most three)."""
        async with self._lock:
            before = await self._repo.find_state(profile_id)
            today = self._clock().astimezone().date()
            latest = await self._repo.latest_qualified_start(profile_id)
            state, changes = checkin(before, today, local_day(latest) if latest else None)
            state, applied, _ = apply_changes(state, changes)
            if state != before:
                await self._repo.commit(
                    profile_id, state, applied, (), None, self._clock().isoformat()
                )
            if changes:
                log.info("game.missed_days", profile=profile_id, days=len(changes))
            return applied

    async def after_grade(self, outcome: GradeOutcome) -> None:
        lesson = outcome.lesson
        if outcome.status == "failed":
            return  # rewarded when graded again, or by the backfill once retries are used up
        async with self._lock:
            if await self._repo.has_lesson_xp(lesson.id):
                return  # graded again: rewarded already
            facts = self._facts(outcome)
            state = await self._repo.find_state(lesson.profile_id)
            first_of_day = False
            if qualified(facts):
                state, first_of_day = after_lesson_day(state, local_day(lesson.started_at))
            changes = lesson_changes(facts, first_of_day, state.streak)
            state, applied, reached = apply_changes(state, changes)
            badges = earned_badges(
                await self._stats(lesson.profile_id, state),
                LessonResult(
                    qualified(facts),
                    facts.hints,
                    facts.vi_turns,
                    outcome.scores.listening if outcome.scores else None,
                    await self._cefr_went_up(outcome),
                    reached,
                ),
                frozenset(b.badge_id for b in await self._repo.find_badges(lesson.profile_id)),
            )
            await self._repo.commit(
                lesson.profile_id, state, applied, badges, lesson.id, self._clock().isoformat()
            )
            log.info(
                "game.lesson_rewarded",
                lesson=lesson.id,
                xp=sum(a.applied for a in applied),
                level=state.level,
                badges=len(badges),
            )

    @staticmethod
    def _facts(outcome: GradeOutcome) -> LessonFacts:
        m = outcome.metrics
        challenge = outcome.challenge
        if challenge is not None:
            mission_done: bool | None = challenge.passed  # its own score decides, not the AI
        else:
            mission_done = (
                outcome.ai.mission_done if outcome.ai and outcome.lesson.mission_id else None
            )
        return LessonFacts(
            duration_s=outcome.lesson.duration_s,
            learner_turns=m.learner_turns,
            learner_seconds=m.learner_seconds,
            overall=outcome.scores.overall if outcome.scores else None,
            hints=m.hints,
            vi_turns=m.vi_turns,
            old_mistakes=outcome.recurring_mistakes,
            mission_done=mission_done,
            challenge_score=challenge.score if challenge else None,
            challenge_rounds=challenge.rounds if challenge else 0,
            hints_in_game=outcome.mission_type == "vocab_guess",
        )

    async def _stats(self, profile_id: str, state: GameState) -> ProfileStats:
        lessons, seconds = await self._repo.lesson_totals(profile_id)
        done: tuple[str, ...] = ()
        if self._roadmap is not None:
            profile = await self._profiles.find_by_id(profile_id)
            view = roadmap_view(
                profile.cefr if profile else None, await self._roadmap.find_progress(profile_id)
            )
            done = tuple(lv.level for lv in view.levels if lv.mastered >= LEVEL_UNLOCK_SKILLS)
        return ProfileStats(lessons, seconds, state.streak, done)

    async def _cefr_went_up(self, outcome: GradeOutcome) -> bool:
        before = outcome.profile.cefr
        now = await self._profiles.find_by_id(outcome.profile.id)
        after = now.cefr if now else None
        if before not in CEFR_ORDER or after not in CEFR_ORDER:
            return False
        return CEFR_ORDER.index(str(after)) > CEFR_ORDER.index(str(before))
