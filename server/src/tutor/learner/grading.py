"""Grading a recorded lesson: measure, ask Claude, score, remember, update the level.

One lesson at a time (a lock), so two lessons of one learner never race on the level. A lesson
that cannot be graded keeps its measured score and can be graded again later.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, replace
from typing import Any

import structlog

from tutor.errors import EvaluationError
from tutor.learner.challenges import ChallengeResult, Round
from tutor.learner.challenges import result as challenge_result
from tutor.learner.evaluator import EvalInput, Evaluator
from tutor.learner.level import AGREEING_LESSONS, apply_level
from tutor.learner.metrics import LessonMetrics, compute_metrics
from tutor.learner.models import Evaluation, Lesson, LessonStatus, Mistake, Profile, normalize
from tutor.learner.report import AiReport
from tutor.learner.repository import LessonRepository, ProfileRepository
from tutor.learner.scoring import LessonScores, score_lesson

log = structlog.get_logger(__name__)
MIN_LEARNER_TURNS = 3  # shorter lessons are kept but not graded
MIN_DURATION_S = 90.0
MAX_EVAL_ATTEMPTS = 2  # automatic tries; "Chấm lại" can always try once more
MIN_CHALLENGE_ROUNDS = 3  # a challenge played this far is graded even when the lesson is short
GRADABLE: tuple[LessonStatus, ...] = ("recorded", "failed")


@dataclass(frozen=True, slots=True)
class GradeOutcome:
    """Handed to the steps that run after grading (roadmap, game)."""

    lesson: Lesson
    profile: Profile
    metrics: LessonMetrics
    scores: LessonScores | None
    ai: AiReport | None
    status: LessonStatus
    recurring_mistakes: int
    challenge: ChallengeResult | None = None
    mission_type: str | None = None


@dataclass(frozen=True, slots=True)
class GradeExtra:
    """What the roadmap adds for the grader: the lesson's mission and the skills open to them."""

    mission: str | None = None
    mission_type: str | None = None
    skills: tuple[tuple[str, str], ...] = ()  # (skill id, can-do)


AfterGrade = Callable[[GradeOutcome], Awaitable[None]]
GradeContext = Callable[[Lesson, Profile], Awaitable[GradeExtra]]


async def _no_context(_lesson: Lesson, _profile: Profile) -> GradeExtra:
    return GradeExtra()


class Grader:
    def __init__(
        self,
        profiles: ProfileRepository,
        lessons: LessonRepository,
        evaluator: Evaluator,
        now_iso: Callable[[], str],
        min_turns: int = MIN_LEARNER_TURNS,
        min_duration_s: float = MIN_DURATION_S,
    ) -> None:
        self._min_turns = min_turns
        self._min_duration_s = min_duration_s
        self._profiles = profiles
        self._lessons = lessons
        self._evaluator = evaluator
        self._now_iso = now_iso
        self._lock = asyncio.Lock()
        self.context: GradeContext = _no_context
        self.after: list[AfterGrade] = []

    async def grade(self, lesson_id: str) -> GradeOutcome | None:
        async with self._lock:
            lesson = await self._lessons.find_by_id(lesson_id)
            if lesson is None or lesson.status not in GRADABLE:
                return None
            profile = await self._profiles.find_by_id(lesson.profile_id)
            if profile is None:
                return None
            outcome = await self._grade(lesson, profile)
            for step in self.after:
                try:
                    await step(outcome)
                except Exception:  # a later step failing must not undo the grade
                    log.exception("eval.after_failed", lesson=lesson.id)
            return outcome

    async def _grade(self, lesson: Lesson, profile: Profile) -> GradeOutcome:
        turns = await self._lessons.find_turns(lesson.id)
        events = await self._lessons.find_events(lesson.id)
        extra = await self.context(lesson, profile)
        metrics = compute_metrics(
            turns, events, lesson.duration_s, shadowing=extra.mission_type == "shadowing"
        )
        rounds = await self._lessons.find_rounds(lesson.id)
        challenge = challenge_result(rounds)
        played = challenge is not None and challenge.rounds >= MIN_CHALLENGE_ROUNDS
        too_short = metrics.learner_turns < self._min_turns or (
            lesson.duration_s < self._min_duration_s
        )
        if too_short and not played:
            report = _challenge_report(challenge, rounds) if challenge else None
            await self._lessons.save_evaluation(
                Evaluation(lesson.id, "skipped", metrics.to_dict(), report)
            )
            log.info("eval.skipped", lesson=lesson.id, turns=metrics.learner_turns)
            return GradeOutcome(
                lesson, profile, metrics, None, None, "skipped", 0, challenge, extra.mission_type
            )
        mistakes = await self._lessons.find_mistakes(lesson.id)
        data = EvalInput(
            profile.name,
            profile.kind,
            profile.cefr,
            turns,
            mistakes,
            metrics,
            extra.mission,
            extra.skills,
            profile.interests,
            profile.occupation,
        )
        try:
            ai: AiReport | None = await self._evaluator.evaluate(data)
        except EvaluationError as exc:
            log.warning("eval.failed", lesson=lesson.id, detail=str(exc)[:160])
            ai = None
        outcome = await self._save(lesson, profile, metrics, mistakes, ai, rounds)
        return replace(outcome, challenge=challenge, mission_type=extra.mission_type)

    async def _save(
        self,
        lesson: Lesson,
        profile: Profile,
        metrics: LessonMetrics,
        mistakes: tuple[Mistake, ...],
        ai: AiReport | None,
        rounds: tuple[Round, ...] = (),
    ) -> GradeOutcome:
        scores = score_lesson(metrics, ai)
        recurring = 0
        if ai is not None:
            await self._remember(lesson, ai, mistakes)
            known = await self._lessons.find_known_mistake_keys(profile.id, lesson.id)
            keys = {normalize(m.better) for m in mistakes} | {
                normalize(m.better) for m in ai.mistakes
            }
            recurring = len(keys & known)
        report: dict[str, Any] = {
            "scores": scores.to_dict(),
            "ai": ai.model_dump() if ai is not None else None,
            "recurring": recurring,
        }
        challenge = challenge_result(rounds)
        if challenge is not None:
            report.update(_challenge_report(challenge, rounds))
        status: LessonStatus = "evaluated" if ai is not None else "failed"
        await self._lessons.save_evaluation(
            Evaluation(
                lesson.id,
                status,
                metrics.to_dict(),
                report,
                scores.overall,
                scores.speaking,
                scores.listening,
                ai.summary_vi if ai else None,
                ai.cefr if ai else None,
                ai.confidence if ai else None,
                _memory(ai) if ai else "",
                attempted=True,
            )
        )
        if ai is not None:
            await self._update_level(profile)
        log.info("eval.done", lesson=lesson.id, status=status, overall=scores.overall)
        return GradeOutcome(lesson, profile, metrics, scores, ai, status, recurring)

    async def _remember(self, lesson: Lesson, ai: AiReport, noted: tuple[Mistake, ...]) -> None:
        now = self._now_iso()
        already = {normalize(m.better) for m in noted}
        for m in ai.mistakes:
            if m.better.strip() and normalize(m.better) not in already:
                already.add(normalize(m.better))
                item = Mistake(
                    lesson.id, lesson.profile_id, m.kind, m.better, now, m.said, m.why_vi
                )
                await self._lessons.append_mistake(item)
        for fact in ai.facts:
            if fact.strip():
                await self._lessons.add_fact(lesson.profile_id, lesson.id, fact, now)

    async def _update_level(self, profile: Profile) -> None:
        proposals = await self._lessons.find_level_proposals(profile.id, AGREEING_LESSONS)
        cefr, confidence = apply_level(profile.cefr, profile.cefr_confidence, proposals)
        if cefr is not None and (cefr, confidence) != (profile.cefr, profile.cefr_confidence):
            await self._profiles.set_level(profile.id, cefr, confidence)
            if cefr != profile.cefr:
                log.info("eval.level_changed", profile=profile.id, to=cefr)


def _memory(ai: AiReport) -> str:
    """What Emma reads about this lesson next time (English)."""
    focus = "; ".join(ai.focus_vi[:2])
    parts = [ai.recap_en.strip()]
    if focus:
        parts.append(f"(learner's practice list, in Vietnamese: {focus})")
    return " ".join(p for p in parts if p)


def _challenge_report(challenge: ChallengeResult, rounds: tuple[Round, ...]) -> dict[str, Any]:
    return {
        "challenge": {
            "score": challenge.score,
            "rounds": challenge.rounds,
            "passed": challenge.passed,
            "items": [asdict(r) for r in rounds],
        }
    }
