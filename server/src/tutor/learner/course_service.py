"""A learner's course: paid from the wallet, the AI fee taken lesson by lesson, the final exam,
and the settlement that pays back into the wallet. The rules are in learner/tuition.py."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import date, datetime

import structlog

from tutor.errors import ValidationFailed
from tutor.learner import tuition as tu
from tutor.learner.checkpoint import BREAKTHROUGH, FINAL, final_task
from tutor.learner.game_service import day_bounds, local_day
from tutor.learner.grading import GradeOutcome
from tutor.learner.missions import Mission
from tutor.learner.models import Profile
from tutor.learner.report import CEFR_ORDER
from tutor.learner.repository import ProfileRepository
from tutor.learner.sqlite_game import SqliteGameRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository
from tutor.learner.sqlite_wallet import SettledCourse, SqliteWalletRepository, WalletEvent

log = structlog.get_logger(__name__)
BandNow = Callable[[Profile], Awaitable[int]]


@dataclass(frozen=True, slots=True)
class Quote:
    goal_cefr: str
    months: int
    days_per_week: int
    monthly: int
    tuition: int
    balance: int
    ends_on: date

    @property
    def enough(self) -> bool:
        return self.balance >= self.tuition


@dataclass(frozen=True, slots=True)
class CourseView:
    course: tu.Course
    ai_fees: int
    fund_left: int
    missions_passed: int
    missions_needed: int
    exam_open: bool
    exam_opens_on: date | None
    can_extend: bool
    days_left: int


class CourseService:
    def __init__(
        self,
        wallet: SqliteWalletRepository,
        game: SqliteGameRepository,
        roadmap: SqliteRoadmapRepository,
        profiles: ProfileRepository,
        clock: Callable[[], datetime],
        make_id: Callable[[], str],
        band_now: BandNow,
    ) -> None:
        self._wallet = wallet
        self._game = game
        self._roadmap = roadmap
        self._profiles = profiles
        self._clock = clock
        self._make_id = make_id
        self._band_now = band_now
        self._lock = asyncio.Lock()

    def _today(self) -> date:
        return self._clock().astimezone().date()

    def _at(self) -> str:
        return self._clock().isoformat()

    # ---------- reading ----------
    async def balance(self, profile_id: str) -> int:
        return await self._wallet.balance(profile_id, self._at())

    async def wallet_events(
        self, profile_id: str, limit: int = 10_000, before: int | None = None
    ) -> tuple[WalletEvent, ...]:
        await self.balance(profile_id)
        return await self._wallet.events(profile_id, limit, before)

    async def quote(self, profile: Profile, goal: str, months: int, days: int) -> Quote:
        if goal not in tu.MONTHLY_TUITION or months not in tu.COURSE_MONTHS:
            raise ValidationFailed("no such course")
        today = self._today()
        return Quote(
            goal,
            months,
            max(3, min(7, days)),
            tu.MONTHLY_TUITION[goal],
            tu.tuition(goal, months),
            await self.balance(profile.id),
            tu.course_end(today, months),
        )

    async def view(self, profile: Profile) -> CourseView | None:
        """The running course (one that has run out is settled first)."""
        await self.close_if_over(profile)
        course = await self._wallet.find_active(profile.id)
        return await self._view(profile, course) if course else None

    async def _view(self, profile: Profile, course: tu.Course) -> CourseView:
        today = self._today()
        ai = await self._wallet.spent(course.id, "ai_fee")
        passed = await self._missions_passed(course)
        at_target = await self._band_now(profile) >= CEFR_ORDER.index(course.goal_cefr)
        open_now, opens_on = tu.exam_state(course, today, at_target)
        return CourseView(
            course,
            ai,
            tu.fund_left(course, ai),
            passed,
            tu.missions_needed(course),
            open_now,
            opens_on,
            tu.can_extend(course, today),
            max(0, (course.ends_on - today).days),
        )

    async def history(self, profile_id: str) -> tuple[SettledCourse, ...]:
        return await self._wallet.history(profile_id)

    async def _missions_passed(self, course: tu.Course) -> int:
        start, _ = day_bounds(course.started_on)
        _, end = day_bounds(course.ends_on)
        return await self._game.missions_passed(course.profile_id, start, end)

    # ---------- changing ----------
    async def start(self, profile: Profile, goal: str, months: int, days: int) -> tu.Course:
        """Pay the tuition and open the course; the profile's goal follows it."""
        q = await self.quote(profile, goal, months, days)
        if not q.enough:
            raise ValidationFailed("not enough credit for this course")
        today = self._today()
        course = tu.Course(
            self._make_id(),
            profile.id,
            goal,
            months,
            q.days_per_week,
            await self._band_now(profile),
            q.tuition,
            today,
            q.ends_on,
            created_at=self._at(),
        )
        async with self._lock:
            await self._wallet.start_course(course, self._at())
        await self._profiles.update(
            replace(
                profile,
                goal_cefr=goal,
                goal_months=months,
                goal_set_at=self._at(),
                commit_days=q.days_per_week,
            )
        )
        log.info("course.started", profile=profile.id, goal=goal, months=months, tuition=q.tuition)
        return course

    async def extend(self, profile: Profile, until: date) -> tu.Course:
        """Move the end to `until` (one day to one month later), once."""
        async with self._lock:
            course = await self._active(profile)
            if not tu.can_extend(course, self._today()):
                raise ValidationFailed("this course cannot be extended")
            try:
                days = tu.extension_days(course, until)
            except ValueError as exc:
                raise ValidationFailed(str(exc)) from exc
            await self._wallet.set_extended(course.id, until, days)
            # a line in the course's ledger the moment it is paid (the fund already counts it)
            fee = tu.fee(course, tu.EXTEND_FEE)
            await self._wallet.add_event(
                course.id, "extend_fee", fee, self._at(), detail=f"Gia hạn {days} ngày"
            )
        log.info("course.extended", profile=profile.id, days=days, fee=fee)
        return replace(course, extra_days=days, ends_on=until)

    async def open_exam(self, profile: Profile) -> Mission:
        """The final exam as a mission to start a lesson with."""
        course = await self._active(profile)
        view = await self._view(profile, course)
        if not view.exam_open:
            raise ValidationFailed("the final exam is not open")
        band = CEFR_ORDER.index(course.goal_cefr)
        if await self._roadmap.find_open_exam(profile.id, FINAL, course.id, "active"):
            raise ValidationFailed("the last exam is still being graded")
        waiting = await self._roadmap.find_open_exam(profile.id, FINAL, course.id)
        if waiting is not None:
            return waiting
        task = final_task(band)
        mission = Mission(
            id=self._make_id(),
            profile_id=profile.id,
            type=task.type,
            title_en=task.title_en,
            title_vi=task.title_vi,
            created_at=self._at(),
            brief_en=task.brief_en,
            why_vi="Đạt thì khoá học hoàn thành và bạn được hoàn credit",
            source="exam",
            kind=FINAL,
            band=band,
            target_skill=course.id,  # the course it belongs to
        )
        return await self._roadmap.add_mission(mission)

    async def may_take(self, profile: Profile, mission: Mission) -> bool:
        course = await self._wallet.find_active(profile.id)
        if course is None or mission.target_skill != course.id:
            return False
        return (await self._view(profile, course)).exam_open

    async def abandon(self, profile: Profile) -> SettledCourse:
        course = await self._active(profile)
        return await self._settle(course.id, passed=False)

    async def close_if_over(self, profile: Profile) -> None:
        """A course past its last day is settled, unless its exam is still being graded."""
        course = await self._wallet.find_active(profile.id)
        if course is None or not tu.is_over(course, self._today()):
            return
        if await self._roadmap.find_open_exam(profile.id, FINAL, course.id, "active"):
            return  # settled by the exam's result
        await self._settle(course.id, passed=False)

    async def _active(self, profile: Profile) -> tu.Course:
        course = await self._wallet.find_active(profile.id)
        if course is None:
            raise ValidationFailed("no course is running")
        return course

    async def _settle(self, course_id: str, passed: bool) -> SettledCourse:
        async with self._lock:
            course = await self._wallet.find_course(course_id)  # fresh: never a stale copy
            assert course is not None
            ai = await self._wallet.spent(course.id, "ai_fee")
            done = await self._missions_passed(course)
            statement = tu.settle(course, ai, done, passed)
            if await self._wallet.settle(course, statement, self._at()):
                log.info("course.settled", course=course.id, outcome=statement.outcome)
        settled = await self._wallet.history(course.profile_id)
        return next(s for s in settled if s.course.id == course.id)

    # ---------- after a lesson ----------
    async def after_grade(self, outcome: GradeOutcome) -> None:
        await self._charge(outcome)
        mission = outcome.mission
        if mission is None or outcome.status == "failed":
            return  # an exam waits for its grade (a failed grade is retried)
        if mission.kind == FINAL:
            await self._exam_result(outcome)
        elif mission.kind == BREAKTHROUGH:
            await self._broke_through(outcome)

    async def _broke_through(self, outcome: GradeOutcome) -> None:
        """A breakthrough into the course's goal band, during the course, passes the course."""
        assert outcome.mission is not None
        mission, lesson = outcome.mission, outcome.lesson
        if not mission.result.passed or mission.band is None:
            return
        day = local_day(lesson.started_at)
        async with self._lock:
            course = await self._wallet.find_active(lesson.profile_id)
            if course is None or not course.started_on <= day <= course.ends_on:
                return
            if mission.band < CEFR_ORDER.index(course.goal_cefr):
                return
            if not await self._wallet.add_event(course.id, "exam", 0, self._at(), lesson.id):
                return  # counted once
            await self._wallet.record_attempt(course.id, mission.result.score, day)
        log.info("course.goal_reached", course=course.id, band=mission.band)
        await self._settle(course.id, passed=True)

    async def _charge(self, outcome: GradeOutcome) -> None:
        """The AI fee of a lesson in which the learner spoke: from the course that runs on
        that day, else from the wallet. The first four lessons of a day pay it."""
        lesson = outcome.lesson
        if outcome.metrics.learner_turns == 0:
            return
        day = local_day(lesson.started_at)
        at = lesson.started_at  # counted on the day of the lesson, not of its grading
        async with self._lock:
            if await self._wallet.lesson_paid(lesson.id):
                return  # graded again: paid already, from the wallet or a course
            count = await self._wallet.charged_since(lesson.profile_id, *day_bounds(day))
            amount = tu.charge_ai(count)
            course = await self._wallet.find_active(lesson.profile_id)
            if course is not None and course.started_on <= day <= course.ends_on:
                await self._wallet.add_event(
                    course.id, "ai_fee", amount, at, lesson.id, "Phí dùng AI"
                )
            elif amount:
                await self._wallet.charge_lesson(lesson.profile_id, lesson.id, amount, at)

    async def _exam_result(self, outcome: GradeOutcome) -> None:
        assert outcome.mission is not None
        lesson, mission = outcome.lesson, outcome.mission
        result = mission.result
        async with self._lock:
            course = await self._wallet.find_active(lesson.profile_id)
            if course is None or mission.target_skill != course.id:
                return  # an exam of a course that is over: it changes nothing now
            if result.abandoned or result.void:
                return  # not a try (too short, too little measured, or the connection dropped)
            if not await self._wallet.add_event(course.id, "exam", 0, self._at(), lesson.id):
                return  # an exam is counted once
            await self._wallet.record_attempt(course.id, result.score, local_day(lesson.started_at))
            tried = await self._wallet.find_course(course.id)
            if tried is not None and tried.attempts == tu.MAX_ATTEMPTS:
                fee = tu.fee(tried, tu.RETAKE_FEE)
                await self._wallet.add_event(
                    course.id, "retake_fee", fee, self._at(), detail="Thi lại"
                )
        assert tried is not None
        log.info("course.exam", course=course.id, score=result.score, passed=result.passed)
        if result.passed or tried.attempts >= tu.MAX_ATTEMPTS:
            await self._settle(course.id, passed=result.passed)
