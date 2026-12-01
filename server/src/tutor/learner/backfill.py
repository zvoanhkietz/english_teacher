"""Lessons graded before the game or the competency scale existed (or while a step failed) are
counted once, oldest first.

The outcome is rebuilt from what grading stored (metrics, scores, Claude's report), so the
reward is the same as if the game had run at the time. Lessons already in the ledger are left
alone, so running this at every start is safe.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog
from pydantic import ValidationError

from tutor.learner.grading import MAX_EVAL_ATTEMPTS, GradeOutcome, mission_from_report
from tutor.learner.metrics import LessonMetrics
from tutor.learner.models import Lesson, LessonStatus, Profile
from tutor.learner.report import AiReport
from tutor.learner.scoring import LessonScores

if TYPE_CHECKING:
    from tutor.learner.competency_service import CompetencyService
    from tutor.learner.game_service import GameService
    from tutor.learner.repository import LessonRepository, ProfileRepository

log = structlog.get_logger(__name__)
GRADED: tuple[LessonStatus, ...] = ("evaluated", "failed", "skipped")
MAX_BACKFILL = 500


def rebuild_outcome(lesson: Lesson, profile: Profile) -> GradeOutcome | None:
    """The grading result as stored, or None when too little was stored to rebuild it."""
    if lesson.metrics is None:
        return None
    try:
        known = set(LessonMetrics.__dataclass_fields__)
        metrics = LessonMetrics(**{k: v for k, v in lesson.metrics.items() if k in known})
        report = lesson.report or {}
        raw_scores = report.get("scores")
        scores = LessonScores(**raw_scores) if isinstance(raw_scores, dict) else None
        raw_ai = report.get("ai")
        ai = AiReport.model_validate(raw_ai) if isinstance(raw_ai, dict) else None
    except (TypeError, ValidationError):
        log.warning("game.backfill_unreadable", lesson=lesson.id)
        return None
    recurring = int(report.get("recurring") or 0)
    mission = mission_from_report(report)
    return GradeOutcome(
        lesson,
        profile,
        metrics,
        scores,
        ai,
        lesson.status,
        recurring,
        mission_type=mission.type if mission else None,
        mission=mission,
    )


async def backfill_xp(
    game: GameService, profiles: ProfileRepository, lessons: LessonRepository
) -> int:
    """Reward graded lessons that have no XP yet; returns how many were rewarded."""
    waiting = await lessons.find_by_status(GRADED, MAX_BACKFILL)
    rewarded = 0
    for lesson in waiting:
        if await game.has_lesson_xp(lesson.id):
            continue
        profile = await profiles.find_by_id(lesson.profile_id)
        outcome = rebuild_outcome(lesson, profile) if profile else None
        if outcome is None:
            continue
        if outcome.status == "failed":
            if lesson.eval_attempts < MAX_EVAL_ATTEMPTS:
                continue  # Claude may still grade it
            await game.reward_as_is(outcome)
        else:
            await game.after_grade(outcome)
        rewarded += 1
    if rewarded:
        log.info("game.backfilled", lessons=rewarded)
    return rewarded


async def backfill_competency(
    competency: CompetencyService, profiles: ProfileRepository, lessons: LessonRepository
) -> int:
    """Lessons graded before the competency scale existed give their evidence once, oldest
    first, so nobody starts from nothing. Returns how many lessons were counted."""
    counted = 0
    for lesson in await lessons.find_by_status(("evaluated",), MAX_BACKFILL):
        profile = await profiles.find_by_id(lesson.profile_id)
        outcome = rebuild_outcome(lesson, profile) if profile else None
        if outcome is not None and await competency.backfill(outcome):
            counted += 1
    if counted:
        log.info("competency.backfilled", lessons=counted)
    return counted
