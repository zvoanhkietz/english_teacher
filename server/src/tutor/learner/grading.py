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
from tutor.learner.challenges import ChallengeResult, Round, checked, counted
from tutor.learner.challenges import result as challenge_result
from tutor.learner.checkpoint import (
    BREAKTHROUGH,
    CHECKPOINT,
    FINAL,
    PLACEMENT,
    exam_criteria,
    exam_values,
    judge_final,
    judge_placement,
    void_if_read,
)
from tutor.learner.criteria import (
    Criteria,
    MissionFacts,
    MissionResult,
    criteria_for,
    is_scored,
    judge,
    void_if_dropped,
)
from tutor.learner.evaluator import EvalInput, Evaluator
from tutor.learner.metrics import LessonMetrics, compute_metrics
from tutor.learner.missions import EXAM_KINDS
from tutor.learner.models import Evaluation, Lesson, LessonStatus, Mistake, Profile, normalize
from tutor.learner.practice import practised
from tutor.learner.report import AiReport
from tutor.learner.repository import LessonRepository, ProfileRepository
from tutor.learner.scoring import LessonScores, score_lesson
from tutor.learner.tuition import EXAM_EXCELLENT, EXAM_PASS
from tutor.llm.usage import GRADING, Usage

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
    mission: MissionOutcome | None = None  # the lesson's mission, judged (None: no mission)
    rounds_played: int = 0  # every round of the lesson; the challenge counts the ones asked for


@dataclass(frozen=True, slots=True)
class MissionOutcome:
    """A mission as it was played: what it asked, what it pays, and whether it was passed."""

    type: str
    kind: str  # how big it is (learner/effort.py KIND_XP)
    band: int
    stake: int  # XP it pays when passed
    result: MissionResult
    target_skill: str = ""  # the competency it trains or examines
    retry: bool = False  # it failed before (that failure cost its XP already)

    @property
    def exam(self) -> bool:
        return self.kind in EXAM_KINDS


@dataclass(frozen=True, slots=True)
class GradeExtra:
    """What the roadmap adds for the grader: the lesson's mission and the skills open to them."""

    mission: str | None = None
    mission_type: str | None = None
    skills: tuple[tuple[str, str], ...] = ()  # (skill id, can-do)
    band: int | None = None  # the band the mission was pitched at; None: no mission to judge
    kind: str = ""
    stake: int = 0
    target_skill: str = ""
    retry: bool = False  # the mission failed in an earlier lesson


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
        corrected = await self._lessons.find_mistakes(lesson.id)
        sounds = await self._lessons.find_pron_attempts(lesson.id)
        metrics = compute_metrics(
            turns,
            events,
            lesson.duration_s,
            shadowing=extra.mission_type == "shadowing",
            grammar_mistakes=sum(1 for m in corrected if m.kind == "grammar"),
            pron=sounds,
        )
        rounds = await self._lessons.find_rounds(lesson.id)
        challenge = _challenge(rounds, extra)
        played = challenge is not None and challenge.rounds >= MIN_CHALLENGE_ROUNDS
        too_short = metrics.learner_turns < self._min_turns or (
            lesson.duration_s < self._min_duration_s
        )
        if too_short and not played:
            skipped = GradeOutcome(
                lesson, profile, metrics, None, None, "skipped", 0, challenge, extra.mission_type
            )
            skipped = replace(skipped, rounds_played=len(rounds))
            skipped = replace(skipped, mission=_judged(extra, skipped))
            report = _challenge_report(challenge, rounds) if challenge else {}
            if skipped.mission is not None:
                report["mission"] = mission_report(skipped.mission)
            await self._lessons.save_evaluation(
                Evaluation(lesson.id, "skipped", metrics.to_dict(), report or None)
            )
            log.info("eval.skipped", lesson=lesson.id, turns=metrics.learner_turns)
            return skipped
        mistakes = corrected
        data = EvalInput(
            profile.name,
            profile.kind,
            profile.cefr,
            turns,
            mistakes,
            metrics,
            _mission_for_grader(extra),
            extra.skills,
            profile.interests,
            profile.occupation,
            rounds,
            practised(sounds),
        )
        try:
            ai: AiReport | None = await self._evaluator.evaluate(data)
        except EvaluationError as exc:
            log.warning("eval.failed", lesson=lesson.id, detail=str(exc)[:160])
            ai = None
        if ai is not None:
            await self._lessons.add_ai_usage(lesson.id, GRADING, Usage(*ai.tokens, ai.cost_usd))
        outcome = await self._save(lesson, profile, metrics, mistakes, ai, rounds, extra)
        return outcome

    async def _save(
        self,
        lesson: Lesson,
        profile: Profile,
        metrics: LessonMetrics,
        mistakes: tuple[Mistake, ...],
        ai: AiReport | None,
        rounds: tuple[Round, ...] = (),
        extra: GradeExtra | None = None,
    ) -> GradeOutcome:
        extra = extra or GradeExtra()
        if ai is not None:
            rounds = checked(rounds, ai.round_checks)  # the examiner's verdicts decide
        scores = score_lesson(metrics, ai, profile.cefr)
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
        challenge = _challenge(rounds, extra)
        if challenge is not None:
            report.update(_challenge_report(challenge, rounds))
        status: LessonStatus = "evaluated" if ai is not None else "failed"
        outcome = GradeOutcome(
            lesson, profile, metrics, scores, ai, status, recurring, challenge, extra.mission_type
        )
        measured = (
            await self._final_values(lesson, ai, rounds, extra.band or 0)
            if extra.kind in (FINAL, BREAKTHROUGH)
            else {}
        )
        outcome = replace(outcome, rounds_played=len(rounds))
        outcome = replace(outcome, mission=_judged(extra, outcome, measured))
        if outcome.mission is not None:
            report["mission"] = mission_report(outcome.mission)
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
        log.info("eval.done", lesson=lesson.id, status=status, overall=scores.overall)
        return outcome

    async def _final_values(
        self, lesson: Lesson, ai: AiReport | None, rounds: tuple[Round, ...], band: int
    ) -> dict[str, float]:
        """Where an exam puts each skill: Claude's estimates (an unsure one counts lower), the
        listening questions it asked and checked, and the measured sounds of the sentences read
        aloud (three or more)."""
        from tutor.learner.evidence import PRON_CURVE

        sounds = [a.percent for a in await self._lessons.find_pron_attempts(lesson.id)]
        return exam_values(ai, rounds, band, sounds, PRON_CURVE)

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


def _challenge(rounds: tuple[Round, ...], extra: GradeExtra) -> ChallengeResult | None:
    """The challenge's score, passed or not by what the mission asked at its band."""
    if extra.band is None or not is_scored(extra.mission_type):
        return challenge_result(rounds)
    asked = _asked(extra)
    if extra.kind not in EXAM_KINDS:  # a mission is judged on the rounds it asked for
        rounds = counted(rounds, asked.rounds)
    return challenge_result(rounds, asked.rounds, asked.pass_score)


EXAM_FOR_GRADER = (
    "An exam of every skill. Judge only what the learner shows here; the level the exam was "
    "set at says nothing about the learner's level."
)


def _mission_for_grader(extra: GradeExtra) -> str | None:
    """The grader never learns the level an exam aims at: it would pull the estimates to it."""
    return EXAM_FOR_GRADER if extra.kind in EXAM_KINDS else extra.mission


def _judged(
    extra: GradeExtra, outcome: GradeOutcome, measured: dict[str, float] | None = None
) -> MissionOutcome | None:
    if extra.mission_type is None or extra.band is None:
        return None
    if extra.kind in (FINAL, BREAKTHROUGH) and outcome.ai is None and outcome.status != "skipped":
        return None  # judged once Claude has graded it
    m, challenge = outcome.metrics, outcome.challenge
    facts = MissionFacts(
        challenge_score=challenge.score if challenge else None,
        challenge_rounds=challenge.rounds if challenge else 0,
        learner_turns=m.learner_turns,
        talk_share=m.talk_share,
        vi_turns=m.vi_turns,
        overall=outcome.scores.overall if outcome.scores else None,
        goal_reached=outcome.ai.mission_done if outcome.ai else None,
        graded=outcome.ai is not None,
        interaction=_estimate(outcome.ai, "interaction"),
        mean_turn_words=m.mean_turn_words,
        saw_text_share=m.saw_text_share,
        duration_s=outcome.lesson.duration_s,
        rounds_played=outcome.rounds_played,
    )
    if extra.kind == PLACEMENT:
        from tutor.learner.evidence import PLACEMENT_SURE

        sure = (
            sum(1 for e in outcome.ai.estimates if e.confidence >= PLACEMENT_SURE)
            if outcome.ai is not None
            else None
        )
        result = judge_placement(m.learner_turns, m.learner_turns - m.vi_turns, sure)
    elif extra.kind in (FINAL, BREAKTHROUGH):
        result = judge_final(measured or {}, extra.band, m.learner_turns, EXAM_PASS, EXAM_EXCELLENT)
    else:
        result = judge(
            extra.mission_type, extra.band, facts, _asked(extra), practice=extra.kind != CHECKPOINT
        )
    if extra.kind in (CHECKPOINT, FINAL, BREAKTHROUGH):
        result = void_if_read(result, m.saw_text_share)
    result = void_if_dropped(result, m.drops > 0)
    return MissionOutcome(
        extra.mission_type,
        extra.kind,
        extra.band,
        extra.stake,
        result,
        extra.target_skill,
        extra.retry,
    )


def _estimate(ai: AiReport | None, skill: str) -> float | None:
    if ai is None:
        return None
    return next((e.value for e in ai.estimates if e.skill == skill), None)


def _asked(extra: GradeExtra) -> Criteria:
    """What the mission asks: an exam asks what its band asks, past the table a higher mark."""
    band = extra.band or 0
    if extra.kind == CHECKPOINT:
        return exam_criteria(extra.mission_type or "", band)
    return criteria_for(extra.mission_type, band)


def mission_report(mission: MissionOutcome) -> dict[str, Any]:
    """The judged mission as the report page shows it."""
    r = mission.result
    return {
        "type": mission.type,
        "kind": mission.kind,
        "scored": is_scored(mission.type),  # score and threshold are points on one scale
        "band": mission.band,
        "stake": mission.stake,
        "passed": r.passed,
        "score": r.score,
        "threshold": r.threshold,
        "excellent": r.excellent,
        "abandoned": r.abandoned,
        "reduced": r.reduced,
        "void": r.void,
        "complete": r.complete,
        "why_vi": r.why_vi,
        "target_skill": mission.target_skill,
    }


def mission_from_report(report: dict[str, Any] | None) -> MissionOutcome | None:
    """The judged mission back from a stored report (for lessons rewarded later)."""
    raw = (report or {}).get("mission")
    if not isinstance(raw, dict):
        return None
    try:
        result = MissionResult(
            bool(raw["passed"]),
            int(raw["score"]),
            int(raw["threshold"]),
            bool(raw.get("excellent")),
            bool(raw.get("abandoned")),
            bool(raw.get("reduced")),
            str(raw.get("why_vi") or ""),
            bool(raw.get("void")),
            bool(raw.get("complete")),
        )
        return MissionOutcome(
            str(raw["type"]),
            str(raw["kind"]),
            int(raw["band"]),
            int(raw["stake"]),
            result,
            str(raw.get("target_skill") or ""),
        )
    except (KeyError, TypeError, ValueError):
        return None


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
