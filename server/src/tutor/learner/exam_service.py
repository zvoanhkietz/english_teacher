"""Exams for one learner: which can be taken today, and opening one as a mission.

The rules are in learner/checkpoint.py; an exam is played, judged and paid like any mission
(roadmap_service, grading, game_service), under exam conditions.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

import structlog

from tutor.errors import ValidationFailed
from tutor.learner import competency as cp
from tutor.learner.checkpoint import (
    CHECKPOINT,
    PLACEMENT,
    PLACEMENT_TASK,
    SKILL_VI,
    ExamGate,
    exam_task,
    gate,
)
from tutor.learner.competency_service import CompetencyService, local_day
from tutor.learner.missions import Mission
from tutor.learner.models import Profile
from tutor.learner.report import CEFR_ORDER
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository

log = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ExamsView:
    placement_open: bool  # a new learner can take the placement test
    gates: tuple[ExamGate, ...]  # skills at the top of their band


class ExamService:
    def __init__(
        self,
        repo: SqliteRoadmapRepository,
        competency: CompetencyService,
        clock: Callable[[], datetime],
        make_id: Callable[[], str],
    ) -> None:
        self._repo = repo
        self._competency = competency
        self._clock = clock
        self._make_id = make_id
        self._lock = asyncio.Lock()  # two requests at once never open two exams

    async def may_take(self, profile: Profile, mission: Mission) -> bool:
        """An exam opened earlier may still be taken: its skill is at the top of the band the
        exam opens, and no failed try is being waited out."""
        gates = (await self.view(profile.id)).gates
        return any(
            g.skill == mission.target_skill and g.open and g.target_band == mission.band
            for g in gates
        )

    async def view(self, profile_id: str) -> ExamsView:
        today = self._clock().astimezone().date()
        states = await self._competency.states(profile_id)
        failed = await self._repo.last_failed_exams(profile_id)
        found = (
            gate(s, states[s], today, local_day(failed[s]) if s in failed else None)
            for s in cp.SKILLS
            if s in states
        )
        placed = any(st.secured_band is not None for st in states.values())
        taken = await self._repo.count_exams(profile_id, PLACEMENT, "done")
        return ExamsView(not placed and taken == 0, tuple(g for g in found if g is not None))

    async def open(self, profile: Profile, skill: str | None) -> Mission:
        """The exam as a mission to start a lesson with. `skill` None: the placement test."""
        async with self._lock:
            return await self._open(profile, skill)

    async def _open(self, profile: Profile, skill: str | None) -> Mission:
        view = await self.view(profile.id)
        if skill is None:
            if not view.placement_open:
                raise ValidationFailed("the placement test is for learners not placed yet")
            return await self._placement(profile)
        found = next((g for g in view.gates if g.skill == skill), None)
        if found is None:
            raise ValidationFailed(f"{skill[:20]} is not at the top of its band")
        if not found.open:
            raise ValidationFailed(f"the {skill[:20]} exam opens again on {found.retry_on}")
        return await self._checkpoint(profile, found)

    async def _placement(self, profile: Profile) -> Mission:
        waiting = await self._repo.find_open_exam(profile.id, PLACEMENT, "")
        if waiting is not None:
            return waiting
        task = PLACEMENT_TASK
        mission = Mission(
            id=self._make_id(),
            profile_id=profile.id,
            type=task.type,
            title_en=task.title_en,
            title_vi=task.title_vi,
            created_at=self._clock().isoformat(),
            brief_en=task.brief_en,
            why_vi="Để biết bạn đang ở bậc nào trong từng kỹ năng",
            source="exam",
            kind=PLACEMENT,
        )
        log.info("exam.opened", profile=profile.id, kind=PLACEMENT)
        return await self._repo.add_mission(mission)

    async def _checkpoint(self, profile: Profile, found: ExamGate) -> Mission:
        waiting = await self._repo.find_open_exam(profile.id, CHECKPOINT, found.skill)
        if waiting is not None:
            return waiting
        task = exam_task(found.skill, found.target_band)
        level = CEFR_ORDER[found.target_band]
        mission = Mission(
            id=self._make_id(),
            profile_id=profile.id,
            type=task.type,
            title_en=task.title_en,
            title_vi=task.title_vi,
            created_at=self._clock().isoformat(),
            brief_en=task.brief_en,
            why_vi=f"Đạt thì kỹ năng {SKILL_VI[found.skill]} được mở bậc {level}",
            source="exam",
            kind=CHECKPOINT,
            band=found.target_band,
            target_skill=found.skill,
        )
        log.info("exam.opened", profile=profile.id, kind=CHECKPOINT, skill=found.skill)
        return await self._repo.add_mission(mission)
