"""Who may talk with Emma live, and for how long (approved 2026-12-03).

A learner first enrols in a course (paid from the wallet), then takes the placement test; only
then do missions and free talk open. Free talk is limited per lesson and per day
(learner/free_talk.py); more time can be bought from the wallet.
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
from tutor.learner.checkpoint import PLACEMENT
from tutor.learner.course_service import CourseService
from tutor.learner.exam_service import ExamService
from tutor.learner.game_service import day_bounds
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

REFUSALS_VI: dict[str, str] = {
    NO_COURSE: "Bạn cần đăng ký khoá học (dùng credit trong ví) để học trực tiếp với Emma.",
    NEEDS_PLACEMENT: "Làm bài kiểm tra xếp lớp trước để Emma biết trình độ của bạn nhé.",
    FREE_TALK_USED_UP: (
        f"Hôm nay bạn đã dùng hết {ft.DAILY_CHATS} lần tán gẫu. Mua thêm 1 lần "
        f"({ft.EXTRA_PRICE} credit) ở Trang chủ, hoặc làm nhiệm vụ để học tiếp."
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
        counted = sum(1 for s in chats if s >= ft.COUNTS_AFTER_S)
        bought = await self._wallet.count_since(profile_id, ft.WALLET_KIND, start, end)
        return ft.FreeTalkDay(sum(chats), counted, bought * ft.EXTRA_CHATS)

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
            return Admission()  # missions and exams are never limited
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
            detail = f"Thêm {ft.EXTRA_CHATS} lần tán gẫu"
            at = self._clock().isoformat()
            await self._wallet.spend(profile.id, ft.WALLET_KIND, ft.EXTRA_PRICE, at, detail)
            log.info("free_talk.bought", profile=profile.id, chats=ft.EXTRA_CHATS)
            return await self.free_talk_day(profile.id)
