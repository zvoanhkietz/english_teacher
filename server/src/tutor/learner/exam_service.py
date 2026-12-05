"""Exams for one learner: the placement test, and the breakthrough into the next band.

The rules are in learner/checkpoint.py; an exam is played, judged and paid like any mission
(roadmap_service, grading, game_service), under exam conditions.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

import structlog

from tutor.errors import ValidationFailed
from tutor.learner.checkpoint import (
    AHEAD_OF,
    BREAKTHROUGH,
    PLACEMENT,
    PLACEMENT_TASK,
    Breakthrough,
    breakthrough,
    breakthrough_task,
)
from tutor.learner.competency_service import CompetencyService, local_day
from tutor.learner.dragon import stage_name
from tutor.learner.missions import Mission
from tutor.learner.models import Profile
from tutor.learner.report import CEFR_ORDER
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository

log = structlog.get_logger(__name__)
# (the band whose XP bar the learner fills, whether that bar is full)
BarOf = Callable[[Profile], Awaitable[tuple[int, bool]]]


async def _no_bar(profile: Profile) -> tuple[int, bool]:
    order = ("A1", "A2", "B1", "B2", "C1")
    return (order.index(profile.cefr) if profile.cefr in order else 0), False


@dataclass(frozen=True, slots=True)
class ExamsView:
    placement_open: bool  # a new learner can take the placement test
    breakthrough: Breakthrough | None  # the way into the next band (None at the top)


class ExamService:
    def __init__(
        self,
        repo: SqliteRoadmapRepository,
        competency: CompetencyService,
        clock: Callable[[], datetime],
        make_id: Callable[[], str],
        bar_of: BarOf = _no_bar,
    ) -> None:
        self._repo = repo
        self._competency = competency
        self._clock = clock
        self._make_id = make_id
        self.bar_of = bar_of
        self._lock = asyncio.Lock()  # two requests at once never open two exams

    async def view(self, profile: Profile) -> ExamsView:
        today = self._clock().astimezone().date()
        states = await self._competency.states(profile.id)
        realm, full = await self.bar_of(profile)
        failed = (await self._repo.last_failed_exams(profile.id, BREAKTHROUGH)).get("")
        recent = await self._competency.recent_lesson_values(profile.id, AHEAD_OF)
        way = breakthrough(
            states, realm, full, today, local_day(failed) if failed else None, recent
        )
        placed = any(st.secured_band is not None for st in states.values())
        taken = await self._repo.count_exams(profile.id, PLACEMENT, "done")
        # one being played, or played and not graded yet: a second one must not be opened
        waiting = await self._repo.count_exams(profile.id, PLACEMENT, "active")
        # a learner who said their level (or was placed by an admin) skips the test
        told = profile.level_source != ""
        return ExamsView(not placed and not told and taken == 0 and waiting == 0, way)

    async def may_take(self, profile: Profile, mission: Mission) -> bool:
        """A breakthrough opened earlier may still be taken: still open, for the same band."""
        way = (await self.view(profile)).breakthrough
        return way is not None and way.open and way.to_band == mission.band

    async def open(self, profile: Profile, kind: str) -> Mission:
        """The exam as a mission to start a lesson with: "placement" or "breakthrough"."""
        async with self._lock:
            view = await self.view(profile)
            if kind == PLACEMENT:
                if not view.placement_open:
                    raise ValidationFailed("the placement test is for learners not placed yet")
                return await self._placement(profile)
            way = view.breakthrough
            if way is None or not way.open:
                raise ValidationFailed("the breakthrough is not open")
            return await self._breakthrough(profile, way)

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
            why_vi="Để biết trình độ của bạn ở từng kỹ năng",
            source="exam",
            kind=PLACEMENT,
        )
        log.info("exam.opened", profile=profile.id, kind=PLACEMENT)
        return await self._repo.add_mission(mission)

    async def _breakthrough(self, profile: Profile, way: Breakthrough) -> Mission:
        waiting = await self._repo.find_open_exam(profile.id, BREAKTHROUGH, "")
        if waiting is not None and waiting.band == way.to_band:
            return waiting
        task = breakthrough_task(way.to_band)
        level = CEFR_ORDER[way.to_band]
        mission = Mission(
            id=self._make_id(),
            profile_id=profile.id,
            type=task.type,
            title_en=task.title_en,
            title_vi=task.title_vi,
            created_at=self._clock().isoformat(),
            brief_en=task.brief_en,
            why_vi=f"Đạt thì rồng lớn thành {stage_name(way.to_band)}: sáu kỹ năng mở {level}",
            source="exam",
            kind=BREAKTHROUGH,
            band=way.to_band,
        )
        log.info("exam.opened", profile=profile.id, kind=BREAKTHROUGH, band=level)
        return await self._repo.add_mission(mission)
