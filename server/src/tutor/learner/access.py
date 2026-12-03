"""Who may talk with Emma live, and for how long (approved 2026-12-03).

A learner first enrols in a course (paid from the wallet), then takes the placement test; only
then do missions and free talk open. Free talk is limited per day (learner/free_talk.py; more
time can be bought from the wallet), missions per try and per day (learner/mission_time.py);
exams never.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

import structlog

from tutor.errors import ValidationFailed
from tutor.learner import free_talk as ft
from tutor.learner import mission_time as mt
from tutor.learner.checkpoint import PLACEMENT
from tutor.learner.course_service import CourseService
from tutor.learner.effort import mission_kind
from tutor.learner.exam_service import ExamService
from tutor.learner.game_service import day_bounds
from tutor.learner.missions import EXAM_KINDS, Mission
from tutor.learner.models import Profile
from tutor.learner.repository import LessonRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository
from tutor.learner.sqlite_wallet import SqliteWalletRepository

log = structlog.get_logger(__name__)

Stage = Literal["enroll", "placement", "open"]
ENROLL: Final = "enroll"
PLACE: Final = "placement"
OPEN: Final = "open"

# why a lesson may not start, as the error code the app shows
NO_COURSE = "no_course"
NEEDS_PLACEMENT = "needs_placement"
FREE_TALK_USED_UP = "free_talk_used_up"
MISSIONS_USED_UP = "missions_used_up"

REFUSALS_VI: dict[str, str] = {
    NO_COURSE: "Bạn cần đăng ký khoá học (dùng credit trong ví) để học trực tiếp với Emma.",
    NEEDS_PLACEMENT: "Làm bài kiểm tra xếp lớp trước để Emma biết trình độ của bạn nhé.",
    FREE_TALK_USED_UP: (
        f"Hôm nay bạn đã tán gẫu hết {ft.DAILY_MIN // 60} tiếng. Mua thêm {ft.EXTRA_MIN} phút "
        f"({ft.EXTRA_PRICE} credit) ở Trang chủ, hoặc làm nhiệm vụ để học tiếp."
    ),
    MISSIONS_USED_UP: (
        f"Hôm nay bạn đã làm nhiệm vụ đủ {mt.DAILY_MIN // 60} tiếng. Nghỉ ngơi một chút, "
        "mai làm tiếp nhé."
    ),
}


@dataclass(frozen=True, slots=True)
class Admission:
    """Whether a lesson may start: a refusal code, or how long it may last (None: no limit)."""

    refusal: str | None = None
    limit_s: float | None = None

    @property
    def message_vi(self) -> str:
        return REFUSALS_VI.get(self.refusal or "", "")


@dataclass(frozen=True, slots=True)
class AccessView:
    stage: Stage
    free_talk: ft.FreeTalkDay


class AccessService:
    def __init__(
        self,
        courses: CourseService,
        exams: ExamService,
        roadmap: SqliteRoadmapRepository,
        lessons: LessonRepository,
        wallet: SqliteWalletRepository,
        clock: Callable[[], datetime],
    ) -> None:
        self._courses = courses
        self._exams = exams
        self._roadmap = roadmap
        self._lessons = lessons
        self._wallet = wallet
        self._clock = clock
        self._lock = asyncio.Lock()  # two taps never buy twice on one balance check

    async def stage(self, profile: Profile) -> Stage:
        if await self._courses.view(profile) is None:
            return ENROLL
        if (await self._exams.view(profile)).placement_open:
            return PLACE
        return OPEN

    async def free_talk_day(self, profile_id: str) -> ft.FreeTalkDay:
        start, end = day_bounds(self._clock().astimezone().date())
        lessons = await self._lessons.find_since(profile_id, start)
        chats = [x.duration_s for x in lessons if x.mission_id is None and x.started_at < end]
        bought = await self._wallet.count_since(profile_id, ft.WALLET_KIND, start, end)
        return ft.FreeTalkDay(sum(chats), bought)

    async def mission_day(self, profile_id: str) -> mt.MissionDay:
        """Today's mission lessons, exams left out (they are never limited)."""
        start, end = day_bounds(self._clock().astimezone().date())
        lessons = await self._lessons.find_since(profile_id, start)
        used = 0.0
        for lesson in lessons:
            if lesson.mission_id is None or lesson.started_at >= end:
                continue
            mission = await self._roadmap.find_mission(lesson.mission_id)
            if mission is None or not _is_exam(mission):
                used += lesson.duration_s
        return mt.MissionDay(used)

    async def view(self, profile: Profile) -> AccessView:
        return AccessView(await self.stage(profile), await self.free_talk_day(profile.id))

    async def admit(self, profile: Profile, mission_id: str | None) -> Admission:
        stage = await self.stage(profile)
        if stage == ENROLL:
            return Admission(NO_COURSE)
        if mission_id is not None:
            mission = await self._roadmap.find_mission(mission_id)
            placement = mission is not None and mission.kind == PLACEMENT
            if stage == PLACE and not placement:
                return Admission(NEEDS_PLACEMENT)
            if mission is None or _is_exam(mission):
                return Admission()  # an exam is never timed
            missions = await self.mission_day(profile.id)
            if not missions.can_start:
                return Admission(MISSIONS_USED_UP)
            kind = mission_kind(mission.type, mission.kind)
            return Admission(limit_s=missions.lesson_limit_s(kind))
        if stage == PLACE:
            return Admission(NEEDS_PLACEMENT)
        day = await self.free_talk_day(profile.id)
        if not day.can_start:
            return Admission(FREE_TALK_USED_UP)
        return Admission(limit_s=day.lesson_limit_s)

    async def buy_free_talk(self, profile: Profile) -> ft.FreeTalkDay:
        """More free talk for today, paid from the wallet (only once missions are open)."""
        async with self._lock:
            if await self.stage(profile) != OPEN:
                raise ValidationFailed("free talk is not open yet")
            detail = f"Thêm {ft.EXTRA_MIN} phút tán gẫu"
            at = self._clock().isoformat()
            await self._wallet.spend(profile.id, ft.WALLET_KIND, ft.EXTRA_PRICE, at, detail)
            log.info("free_talk.bought", profile=profile.id, minutes=ft.EXTRA_MIN)
            return await self.free_talk_day(profile.id)


def _is_exam(mission: Mission) -> bool:
    return mission.kind in EXAM_KINDS or mission.source == "exam"
