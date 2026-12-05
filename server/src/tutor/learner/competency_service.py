"""Competency across lessons: after a lesson is graded its evidence moves the skills, and the
profile's CEFR level follows the overall level."""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime

import structlog

from tutor.learner import competency as cp
from tutor.learner.challenges import checked
from tutor.learner.checkpoint import BREAKTHROUGH, CHECKPOINT, FINAL, PLACEMENT
from tutor.learner.competency import Evidence, SkillState
from tutor.learner.evidence import (
    MISSION_SKILL,
    EvidenceInput,
    legacy_evidence,
    lesson_evidence,
)
from tutor.learner.grading import GradeOutcome
from tutor.learner.progress import AbilityStep
from tutor.learner.repository import LessonRepository, ProfileRepository
from tutor.learner.sqlite_competency import EvidenceRow, SqliteCompetencyRepository

log = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class SkillView:
    skill: str
    points: int  # today's value (decay included), 0..600
    band: str
    measured: bool  # False: still being measured, the number is not shown
    declining: bool
    at_gate: bool  # at the top of its band: only the exam takes it further
    secured_band: int | None
    confidence: float
    last_evidence_on: date | None
    lost: int  # points lost to decay since it was last measured


@dataclass(frozen=True, slots=True)
class CompetencyView:
    skills: tuple[SkillView, ...]
    overall: int | None  # points; None while nothing is measured
    band: str | None


# the band whose XP bar a learner fills (None: no bar yet), told by the service that knows it
RealmOf = Callable[[str], Awaitable[int | None]]


async def _no_realm(_profile_id: str) -> int | None:
    return None


def local_day(iso: str) -> date:
    return datetime.fromisoformat(iso).astimezone().date()


def skill_view(skill: str, state: SkillState, today: date) -> SkillView:
    now = cp.decayed(state, today)
    return SkillView(
        skill,
        cp.points(now),
        cp.band(now),
        cp.is_measured(state),
        cp.is_declining(state, today),
        cp.at_gate(state, today),
        state.secured_band,
        round(state.confidence, 2),
        state.last_evidence_on,
        cp.points(state.ability) - cp.points(now),
    )


def competency_view(states: dict[str, SkillState], today: date) -> CompetencyView:
    skills = tuple(skill_view(s, states.get(s, SkillState()), today) for s in cp.SKILLS)
    total = cp.overall(states, today)
    return CompetencyView(
        skills,
        None if total is None else cp.points(total),
        None if total is None else cp.band(total),
    )


def apply_stepwise(
    states: dict[str, SkillState],
    evidence: tuple[Evidence, ...],
    today: date,
    lesson_id: str | None,
    prior: float | None = None,
) -> tuple[dict[str, SkillState], tuple[EvidenceRow, ...]]:
    """Apply evidence in order, keeping what each piece did (for the report and for audit).
    `prior`: where a skill with no evidence yet is believed to be (see `apply_evidence`)."""
    out = dict(states)
    rows: list[EvidenceRow] = []
    for item in evidence:
        if item.skill not in cp.SKILLS:
            continue
        before = out.get(item.skill, SkillState())
        after = cp.apply_evidence(before, item, today, prior)
        out[item.skill] = after
        fresh = before.evidence_count == 0 and prior is not None
        was = prior if fresh and prior is not None else cp.decayed(before, today)
        rows.append(EvidenceRow(item, round(was, 4), after.ability, lesson_id))
    return out, tuple(rows)


class CompetencyService:
    def __init__(
        self,
        repo: SqliteCompetencyRepository,
        profiles: ProfileRepository,
        lessons: LessonRepository,
        clock: Callable[[], datetime],
    ) -> None:
        self._repo = repo
        self._profiles = profiles
        self._lessons = lessons
        self._clock = clock
        self._lock = asyncio.Lock()
        self.realm_of: RealmOf = _no_realm

    async def states(self, profile_id: str) -> dict[str, SkillState]:
        return await self._repo.find_states(profile_id)

    async def view(self, profile_id: str) -> CompetencyView:
        today = self._clock().astimezone().date()
        return competency_view(await self._repo.find_states(profile_id), today)

    async def recent_lesson_values(self, profile_id: str, n: int) -> tuple[tuple[float, ...], ...]:
        return await self._repo.recent_lesson_values(profile_id, n)

    async def lesson_evidence(self, lesson_id: str) -> tuple[EvidenceRow, ...]:
        return await self._repo.find_lesson_evidence(lesson_id)

    async def steps(self, profile_id: str) -> tuple[AbilityStep, ...]:
        """Where each piece of evidence left its skill, oldest first (the level over time)."""
        return await self._repo.find_steps(profile_id)

    async def after_grade(self, outcome: GradeOutcome) -> None:
        lesson = outcome.lesson
        async with self._lock:
            await self._open_band(outcome)  # an exam's result does not wait for Claude
            await self._open_realm(lesson.profile_id)
            if outcome.status == "failed":
                return  # measured when it is graded again
            if await self._repo.has_lesson_evidence(lesson.id):
                return  # graded again: its evidence was counted
            mission = outcome.mission
            if mission is not None and mission.kind == PLACEMENT and mission.result.void:
                return  # a placement that showed too little English measures nothing
            states = await self._repo.find_states(lesson.profile_id)
            data = await self._input(outcome, states)
            rows = await self.record(
                lesson.profile_id, lesson_evidence(data), lesson.started_at, lesson.id
            )
            await self._placed(outcome, {r.evidence.skill for r in rows})

    async def _open_band(self, outcome: GradeOutcome) -> None:
        """A passed exam opens its band: a breakthrough (or the course's final exam) for all six
        skills, an older single-skill exam for its skill. Once, however often it is counted."""
        mission = outcome.mission
        if mission is None or not mission.result.passed:
            return
        if mission.kind in (BREAKTHROUGH, FINAL):
            names: tuple[str, ...] = cp.SKILLS
        elif mission.kind == CHECKPOINT:
            names = (mission.target_skill,)
        else:
            return
        profile_id = outcome.lesson.profile_id
        states = await self._repo.find_states(profile_id)
        opened = {
            s: cp.open_band(states.get(s, SkillState()), mission.band)
            for s in names
            if cp.open_band(states.get(s, SkillState()), mission.band) != states.get(s)
        }
        if opened:
            await self.save_states(profile_id, opened)
            log.info("competency.band_opened", profile=profile_id, skills=len(opened))

    async def _open_realm(self, profile_id: str) -> int:
        """The band of the learner's XP bar is open for every skill. A skill placed one band
        lower would otherwise stop at the top of its own band (`ceiling`) and never reach what
        the breakthrough asks: a point it could not get to. Its measured value stays where it
        is; only the lid is lifted. Returns how many skills were opened."""
        realm = await self.realm_of(profile_id)
        if realm is None:
            return 0
        states = await self._repo.find_states(profile_id)
        opened = {
            s: cp.open_band(st, realm)
            for s, st in states.items()
            if st.secured_band is not None and st.secured_band < realm
        }
        if opened:
            await self.save_states(profile_id, opened)
            log.info("competency.realm_opened", profile=profile_id, skills=len(opened))
        return len(opened)

    async def open_realms(self, profile_ids: Iterable[str]) -> int:
        """At start: lift that lid for everyone it still holds down. Running it again changes
        nothing."""
        opened = 0
        for profile_id in profile_ids:
            async with self._lock:
                opened += await self._open_realm(profile_id)
        return opened

    async def _placed(self, outcome: GradeOutcome, measured: set[str]) -> None:
        """A finished placement test fixes the starting band of every skill it measured."""
        mission = outcome.mission
        if mission is None or mission.kind != PLACEMENT or not mission.result.passed:
            return
        profile_id = outcome.lesson.profile_id
        states = await self._repo.find_states(profile_id)
        changed = {s: cp.settle(states[s]) for s in measured if s in states}
        if changed:
            await self.save_states(profile_id, changed)
            log.info("competency.placed", profile=profile_id, skills=len(changed))

    async def backfill(self, outcome: GradeOutcome) -> bool:
        """A lesson graded before competency existed: count what its stored report says.
        Returns whether anything was added."""
        lesson = outcome.lesson
        if outcome.ai is None or await self._repo.has_lesson_evidence(lesson.id):
            return False
        if outcome.ai.estimates:
            await self.after_grade(outcome)
        else:
            found = legacy_evidence(outcome.ai, lesson.cefr)
            async with self._lock:
                await self.record(lesson.profile_id, found, lesson.started_at, lesson.id)
        return await self._repo.has_lesson_evidence(lesson.id)

    async def record(
        self, profile_id: str, evidence: tuple[Evidence, ...], at_iso: str, lesson_id: str | None
    ) -> tuple[EvidenceRow, ...]:
        """Apply evidence dated `at_iso`, save it, and let the profile's level follow."""
        if not evidence:
            return ()
        today = local_day(at_iso)
        states = await self._repo.find_states(profile_id)
        profile = await self._profiles.find_by_id(profile_id)
        known = profile.cefr if profile is not None else None
        prior = cp.level_value(known, 0.5) if known else None
        after, rows = apply_stepwise(states, evidence, today, lesson_id, prior)
        changed = {s: st for s, st in after.items() if states.get(s) != st}
        await self._repo.commit(profile_id, changed, rows, self._clock().isoformat())
        await self._follow(profile_id, after, today)
        log.info("competency.updated", profile=profile_id, lesson=lesson_id, evidence=len(rows))
        return rows

    async def save_states(self, profile_id: str, states: dict[str, SkillState]) -> None:
        """Store skills changed by something other than evidence (an exam passed, a placement)."""
        await self._repo.commit(profile_id, states, (), self._clock().isoformat())
        every = await self._repo.find_states(profile_id)
        await self._follow(profile_id, every, self._clock().astimezone().date())

    async def _follow(self, profile_id: str, states: dict[str, SkillState], today: date) -> None:
        """The profile's CEFR level is the band of the overall level (a first guess until
        enough is measured)."""
        total = cp.overall(states, today)
        guess = total if total is not None else cp.overall(states, today, provisional=True)
        if guess is None:
            return
        known = [s for s in states.values() if s.evidence_count > 0]
        confidence = round(sum(s.confidence for s in known) / len(known), 2) if known else 0.0
        profile = await self._profiles.find_by_id(profile_id)
        cefr = cp.band(guess)
        if profile is not None and (profile.cefr, profile.cefr_confidence) != (cefr, confidence):
            await self._profiles.set_level(profile_id, cefr, confidence)
            if profile.cefr != cefr:
                log.info("competency.level_changed", profile=profile_id, to=cefr)

    async def _input(self, outcome: GradeOutcome, states: dict[str, SkillState]) -> EvidenceInput:
        rounds = await self._lessons.find_rounds(outcome.lesson.id)
        if outcome.ai is not None:  # as the examiner judged them, like the lesson's score
            rounds = checked(rounds, outcome.ai.round_checks)
        attempts = await self._lessons.find_pron_attempts(outcome.lesson.id)
        mission = outcome.mission
        pitched = mission_band(outcome.mission_type, states, outcome.profile.cefr)
        if mission is not None and mission.kind in (CHECKPOINT, BREAKTHROUGH, FINAL):
            pitched = mission.band  # an exam is played at the band it opens
        return EvidenceInput(
            metrics=outcome.metrics,
            ai=outcome.ai,
            rounds=rounds,
            mission_type=outcome.mission_type,
            band=pitched,
            exam=outcome.mission is not None and outcome.mission.exam,
            placement=outcome.mission is not None and outcome.mission.kind == PLACEMENT,
            pron_percents=tuple(a.percent for a in attempts),
            pron_weak=most_common_sounds(a.weak for a in attempts),
        )


def most_common_sounds(weak: Iterable[tuple[str, ...]], n: int = 3) -> tuple[str, ...]:
    """The sounds that were off most often across a lesson's practice sentences."""
    counts = Counter(sound for attempt in weak for sound in attempt)
    return tuple(sound for sound, _ in counts.most_common(n))


def mission_band(mission_type: str | None, states: dict[str, SkillState], cefr: str | None) -> int:
    """The band a mission is pitched at: the learner's band in the skill it trains."""
    skill = MISSION_SKILL.get(mission_type or "")
    state = states.get(skill or "")
    if state is not None and state.evidence_count > 0:
        return cp.band_index(state.ability)
    return cp.band_index(cp.level_value(cefr or "A2", 0.5))
