"""Learner accounts and lesson history: the one place that talks to the repositories.

Lives as long as the app (not the WebSocket), so a lesson is saved even when the tab closes.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import structlog

from tutor.errors import EvaluationError, NotFoundError, TutorError, ValidationFailed
from tutor.learner import challenges as ch
from tutor.learner import competency as cp
from tutor.learner.access import AccessService, AccessView
from tutor.learner.checkpoint import PLACEMENT, PLACEMENT_TURNS
from tutor.learner.competency_service import (
    CompetencyService,
    CompetencyView,
    mission_band,
)
from tutor.learner.course_service import CourseService, CourseView
from tutor.learner.criteria import Criteria, criteria_for
from tutor.learner.dashboard import ACTIVITY_DAYS, DayActivity, Triangle, activity, triangle
from tutor.learner.effort import DEFAULT_COMMIT_DAYS, GameState, QuestView, clamp_commit_days
from tutor.learner.evaluator import EvalInput, Evaluator
from tutor.learner.exam_service import ExamService, ExamsView
from tutor.learner.feedback_service import FeedbackService
from tutor.learner.game_service import GameService
from tutor.learner.goal import DEFAULT_GOAL_MONTHS, GoalView, goal_view
from tutor.learner.grading import (
    GRADABLE,
    MAX_EVAL_ATTEMPTS,
    MIN_DURATION_S,
    MIN_LEARNER_TURNS,
    Grader,
)
from tutor.learner.lesson_marks import LessonMark, mark_of
from tutor.learner.memory import (
    MAX_FACTS,
    MAX_RECAPS,
    MAX_RECURRING,
    build_profile_text,
    is_sensitive_note,
    skills_line,
)
from tutor.learner.missions import DailyHints, Mission
from tutor.learner.models import (
    Lesson,
    LessonEnd,
    Mistake,
    Profile,
    ProfileKind,
    PronAttempt,
    Turn,
)
from tutor.learner.notebook import (
    MAX_MISTAKES,
    MAX_WORD_LESSONS,
    Notebook,
    collect_words,
    review_brief,
)
from tutor.learner.practice import Practised, practised
from tutor.learner.progress import LEDGER_ON_HOME, DayProgress, progress, window
from tutor.learner.recorder import LearnerTurnStats, LessonStartInfo, Notify, RoundNotify
from tutor.learner.report import CEFR_ORDER, AiReport
from tutor.learner.repository import LessonRepository, ProfileRepository
from tutor.learner.roadmap import RoadmapView
from tutor.learner.roadmap_service import RoadmapService
from tutor.learner.sqlite_ai_usage import SqliteAiUsageRepository
from tutor.learner.sqlite_competency import EvidenceRow, SqliteCompetencyRepository
from tutor.learner.sqlite_feedback import SqliteFeedbackRepository
from tutor.learner.sqlite_game import EarnedBadge, LedgerRow, SqliteGameRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository
from tutor.learner.sqlite_wallet import SqliteWalletRepository
from tutor.llm.oneshot import AskJson
from tutor.llm.usage import LESSON, Usage

log = structlog.get_logger(__name__)

# an admin's profile placed at a level (start_at): this far into it, like a placement test's
# low result, so a weak first lesson moves it down and a good one up
ADMIN_START_WITHIN = 0.3
# a level the learner told: how sure of it the profile is (its skills are not measured yet)
SELF_LEVEL_CONFIDENCE = 0.2
# Emma's own level guess (<level> tag) only sets the level of a profile that has none yet;
# after that the graded lessons move it (learner/level.py)
LEVEL_MIN_CONFIDENCE = 0.5
TREND_LESSONS = 20
MAX_NOTE_CHARS = 160
MAX_TURN_CHARS = 4000
MAX_WEAK_SOUNDS = 12  # kept per practice sentence
WRITE_DRAIN_TIMEOUT_S = 10.0  # closing a lesson never waits longer than this for its writes
SHUTDOWN_GRACE_S = 5.0

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return uuid.uuid4().hex


class NoEvaluator:
    """No grader configured: lessons keep their measured score and can be graded later."""

    async def evaluate(self, data: EvalInput) -> AiReport:
        raise EvaluationError("no evaluator configured")


@dataclass(frozen=True, slots=True)
class LessonDetail:
    lesson: Lesson
    turns: tuple[Turn, ...]
    mistakes: tuple[Mistake, ...]
    mission: Mission | None = None
    xp: tuple[LedgerRow, ...] = ()
    badges: tuple[EarnedBadge, ...] = ()
    evidence: tuple[EvidenceRow, ...] = ()  # what this lesson showed about each skill
    competency: CompetencyView | None = None  # the skills today, for those it did not measure
    practised: tuple[Practised, ...] = ()  # the sentences Emma had them say, sound by sound


@dataclass(frozen=True, slots=True)
class HomeView:
    profile: Profile
    recent: tuple[Lesson, ...]
    total_lessons: int
    suggestions: tuple[Mission, ...] = ()
    game: GameState | None = None
    triangle: Triangle | None = None
    activity: tuple[DayActivity, ...] = ()
    week_xp: int = 0
    level_view: RoadmapView | None = None
    goal: GoalView | None = None
    competency: CompetencyView | None = None
    quest: QuestView | None = None
    exams: ExamsView | None = None
    course: CourseView | None = None
    balance: int | None = None  # credit in the wallet
    # the last days: XP won and lost, and the overall level at the end of each
    progress: tuple[DayProgress, ...] = ()
    ledger: tuple[LedgerRow, ...] = ()  # the newest lines of the XP book
    ledger_more: bool = False  # older lines are waiting
    day_xp: int = 0  # mission and practice XP won today (counted against the day's cap)
    # what the learner may do live: enrol, take the placement test, or everything (and how
    # much free talk is left today)
    access: AccessView | None = None


class LearnerService:
    def __init__(
        self,
        profiles: ProfileRepository,
        lessons: LessonRepository,
        clock: Clock = utc_now,
        make_id: Callable[[], str] = new_id,
        evaluator: Evaluator | None = None,
        grade_min: tuple[int, float] = (MIN_LEARNER_TURNS, MIN_DURATION_S),
        roadmap_repo: SqliteRoadmapRepository | None = None,
        game_repo: SqliteGameRepository | None = None,
        competency_repo: SqliteCompetencyRepository | None = None,
        wallet_repo: SqliteWalletRepository | None = None,
        feedback_repo: SqliteFeedbackRepository | None = None,
        analyst: AskJson | None = None,
        usage_repo: SqliteAiUsageRepository | None = None,
    ) -> None:
        self.profiles = profiles
        self.lessons = lessons
        self.clock = clock
        self.make_id = make_id
        self.grader = Grader(
            profiles,
            lessons,
            evaluator or NoEvaluator(),
            lambda: self.clock().isoformat(),
            *grade_min,
        )
        # competency first: the level it sets is what the roadmap and the game then see
        self.competency: CompetencyService | None = None
        if competency_repo is not None:
            self.competency = CompetencyService(
                competency_repo, profiles, lessons, lambda: self.clock()
            )
            self.grader.after.append(self.competency.after_grade)
        self.roadmap: RoadmapService | None = None
        if roadmap_repo is not None:
            self.roadmap = RoadmapService(
                roadmap_repo, lambda: self.clock().isoformat(), self.make_id
            )
            self.grader.context = self.roadmap.grade_context
            self.grader.after.append(self.roadmap.after_grade)
            if self.competency is not None:
                self.roadmap.band_of = self._band_of
            self.roadmap.daily_hints = self._daily_hints
            self.roadmap.today = lambda: self.clock().astimezone().date().isoformat()
        self.exams: ExamService | None = None
        if roadmap_repo is not None and self.competency is not None:
            self.exams = ExamService(
                roadmap_repo, self.competency, lambda: self.clock(), self.make_id, self._bar_of
            )
            if self.roadmap is not None:
                self.roadmap.exam_open = self.exams.may_take
        self.game: GameService | None = None
        if game_repo is not None:  # after the roadmap: badges look at its new progress
            self.game = GameService(game_repo, profiles, roadmap_repo, lambda: self.clock())
            self.grader.after.append(self.game.after_grade)
            if self.competency is not None:
                self.competency.realm_of = self.game.realm
        self.courses: CourseService | None = None
        if wallet_repo is not None and game_repo is not None and roadmap_repo is not None:
            self.courses = CourseService(
                wallet_repo,
                game_repo,
                roadmap_repo,
                profiles,
                lambda: self.clock(),
                self.make_id,
                self._overall_band,
            )
            self.grader.after.append(self.courses.after_grade)  # after the XP: needs the judge
            if self.roadmap is not None:
                self.roadmap.final_open = self.courses.may_take
        # who may talk with Emma live: a course first, then the placement test (learner/access.py)
        self.access: AccessService | None = None
        if self.courses is not None and self.exams is not None and wallet_repo is not None:
            assert roadmap_repo is not None  # the exams need it
            self.access = AccessService(
                self.courses,
                self.exams,
                roadmap_repo,
                lessons,
                wallet_repo,
                lambda: self.clock(),
            )
        self.feedback: FeedbackService | None = None
        if feedback_repo is not None:
            self.feedback = FeedbackService(
                feedback_repo, lessons, lambda: self.clock(), analyst, usage_repo
            )
            self.grader.after.append(self.feedback.after_grade)
        self.ai_usage = usage_repo  # what Claude costs, per learner (the admin page)
        self._tasks: set[asyncio.Task[Any]] = set()
        self._closers: set[asyncio.Task[Any]] = set()

    # ---------- lifecycle ----------
    async def startup(self) -> None:
        closed = await self.lessons.close_stale(self.clock().isoformat())
        if closed:
            log.info("learner.stale_lessons_closed", count=closed)
        self.spawn(self._catch_up(), "grade-pending")

    async def _catch_up(self) -> None:
        """At start: grade what was left ungraded, then count graded lessons that were never
        counted (their evidence about the skills first, then their XP)."""
        if self.game is not None:
            await self.game.startup()
        if self.competency is not None:  # no skill is left under a lid it cannot lift
            everyone = [p.id for p in await self.profiles.find_all()]
            opened = await self.competency.open_realms(everyone)
            if opened:
                log.info("learner.realms_opened", skills=opened)
        await self.grade_pending()
        if self.competency is not None:
            from tutor.learner.backfill import backfill_competency

            await backfill_competency(self.competency, self.profiles, self.lessons)
        if self.game is not None:
            from tutor.learner.backfill import backfill_xp

            await backfill_xp(self.game, self.profiles, self.lessons)

    # ---------- grading ----------
    async def grade_pending(self) -> int:
        """Grade lessons left ungraded (app closed while grading, Claude unreachable...)."""
        waiting = await self.lessons.find_by_status(GRADABLE, MAX_EVAL_ATTEMPTS)
        for lesson in waiting:
            await self.grader.grade(lesson.id)
        return len(waiting)

    def grade_later(self, lesson_id: str, notify: Notify | None = None) -> asyncio.Task[Any]:
        async def run() -> None:
            await self.grader.grade(lesson_id)
            if notify is not None:
                try:
                    notify(lesson_id)
                except Exception:  # the socket may be gone; the page reloads on its own
                    log.warning("learner.notify_failed", lesson=lesson_id)

        return self.spawn(run(), f"grade-{lesson_id[:8]}")

    async def regrade(self, lesson_id: str) -> LessonDetail:
        """'Chấm lại': grade a lesson that is waiting or failed, now."""
        detail = await self.lesson_detail(lesson_id)
        if detail.lesson.status not in GRADABLE:
            raise ValidationFailed(f"lesson {lesson_id[:12]} is {detail.lesson.status}")
        await self.grader.grade(lesson_id)
        return await self.lesson_detail(lesson_id)

    async def trend(self, profile_id: str, n: int = TREND_LESSONS) -> tuple[Lesson, ...]:
        """Scored lessons, oldest first (for the chart)."""
        await self.get_profile(profile_id)
        return tuple(reversed(await self.lessons.find_scored(profile_id, n)))

    async def aclose(self, grace_s: float = SHUTDOWN_GRACE_S) -> None:
        """App shutdown: let lessons that are closing finish, then stop everything else (write
        loops of lessons that were never finished would otherwise wait forever)."""
        if self._closers:
            await asyncio.wait(list(self._closers), timeout=grace_s)
        tasks = [*self._tasks, *self._closers]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def spawn(self, coro: Awaitable[Any], name: str) -> asyncio.Task[Any]:
        return self._track(coro, name, self._tasks)

    def spawn_closer(self, coro: Awaitable[Any], name: str) -> asyncio.Task[Any]:
        """Work that finishes a lesson: shutdown waits for it instead of cancelling it."""
        return self._track(coro, name, self._closers)

    @staticmethod
    def _track(coro: Awaitable[Any], name: str, group: set[asyncio.Task[Any]]) -> asyncio.Task[Any]:
        task: asyncio.Task[Any] = asyncio.ensure_future(coro)
        task.set_name(name)
        group.add(task)
        task.add_done_callback(group.discard)
        return task

    def recorder(self) -> ServiceRecorder:
        return ServiceRecorder(self)

    # ---------- profiles ----------
    async def list_profiles(self) -> tuple[Profile, ...]:
        return await self.profiles.find_all()

    async def get_profile(self, profile_id: str) -> Profile:
        profile = await self.profiles.find_by_id(profile_id)
        if profile is None:
            raise NotFoundError(f"profile {profile_id[:12]}")
        return profile

    async def create_profile(
        self,
        name: str,
        kind: ProfileKind,
        occupation: str = "",
        interests: str = "",
        daily_goal_min: int = 10,
        keep_audio: bool = False,
        goal_cefr: str | None = None,
        goal_months: int = DEFAULT_GOAL_MONTHS,
        commit_days: int = DEFAULT_COMMIT_DAYS,
        owner_email: str | None = None,
    ) -> Profile:
        profile = Profile(
            owner_email=owner_email,
            id=self.make_id(),
            name=name.strip(),
            kind=kind,
            created_at=self.clock().isoformat(),
            occupation=occupation.strip(),
            interests=interests.strip(),
            daily_goal_min=daily_goal_min,
            keep_audio=keep_audio,
            goal_cefr=goal_cefr,
            goal_months=goal_months,
            goal_set_at=self.clock().isoformat() if goal_cefr else None,
            commit_days=clamp_commit_days(commit_days),
        )
        log.info("learner.profile_created", profile=profile.id, kind=kind)
        created = await self.profiles.create(profile)
        if self.courses is not None:
            await self.courses.balance(created.id)  # the free credit
        return created

    async def start_at(self, profile: Profile, cefr: str, fixed: bool) -> Profile:
        """A new profile starts at `cefr` instead of taking the placement test (2026-12-05: two
        children who already spoke well were placed at A1 by a test that went wrong).

        Told by the learner (`fixed` False): the level is where their skills are believed to be;
        nothing is fixed, so the first lessons' measurements move each skill freely, across
        levels, until it is measured well enough to settle (competency.apply_evidence: about
        three measurements). Set by an admin to try a level (`fixed`): every skill is placed at
        once, low in that level, the way a placement test places them."""
        band = CEFR_ORDER.index(cefr)
        if fixed:
            competency = self.require_competency()
            states = await competency.states(profile.id)
            settled = {
                s: replace(
                    cp.place(replace(st, ability=max(st.ability, band + ADMIN_START_WITHIN)), band),
                    confidence=max(st.confidence, cp.MEASURED_AT),
                )
                for s in cp.SKILLS
                for st in (states.get(s, cp.SkillState()),)
            }
            await competency.save_states(profile.id, settled)  # the profile's level follows
        else:
            await self.profiles.set_level(profile.id, cefr, SELF_LEVEL_CONFIDENCE)
        await self.profiles.set_level_source(profile.id, "admin" if fixed else "self")
        log.info("learner.started_at", profile=profile.id, cefr=cefr, fixed=fixed)
        return await self.get_profile(profile.id)

    async def update_profile(self, profile_id: str, **changes: Any) -> Profile:
        current = await self.get_profile(profile_id)
        goal_fields = {"goal_cefr", "goal_months", "commit_days"}
        if self.courses is not None and goal_fields & set(changes):
            course = await self.courses.view(current)
            if course is not None:
                raise ValidationFailed("the goal is set by the running course")
        cleaned: dict[str, Any] = {
            k: v.strip() if isinstance(v, str) else v for k, v in changes.items()
        }
        new_goal = (
            cleaned.get("goal_cefr", current.goal_cefr),
            cleaned.get("goal_months", current.goal_months),
        )
        if new_goal != (current.goal_cefr, current.goal_months) or current.goal_set_at is None:
            # a new goal starts its clock now
            cleaned["goal_set_at"] = self.clock().isoformat() if new_goal[0] else None
        return await self.profiles.update(replace(current, **cleaned))

    async def delete_profile(self, profile_id: str) -> None:
        if not await self.profiles.delete(profile_id):
            raise NotFoundError(f"profile {profile_id[:12]}")
        log.info("learner.profile_deleted", profile=profile_id)

    # ---------- history ----------
    async def home(self, profile_id: str, recent: int = 3) -> HomeView:
        profile = await self.get_profile(profile_id)
        lessons, total = await self.lessons.find_by_profile(profile_id, 1, recent)
        ideas = await self.roadmap.suggestions(profile) if self.roadmap else ()
        played = await self.game.view(profile_id, ledger=0) if self.game else None
        game = played.state if played else None
        now = self.clock()
        today = now.astimezone().date()
        since = (now - timedelta(days=ACTIVITY_DAYS)).isoformat()
        week = await self.lessons.find_since(profile_id, since)
        road = await self.roadmap.roadmap(profile) if self.roadmap else None
        able = await self.competency.view(profile_id) if self.competency else None
        ledger, more = (
            await self.game.ledger_page(profile_id, LEDGER_ON_HOME) if self.game else ((), False)
        )
        return HomeView(
            profile,
            lessons,
            total,
            ideas,
            game,
            triangle(await self.lessons.find_scored(profile_id, 5)),
            activity(week, today),
            await self.game.xp_since(profile_id, since) if self.game else 0,
            road,
            goal_view(
                profile.goal_cefr,
                profile.goal_months,
                _local_date(profile.goal_set_at),
                road,
                today,
            )
            if road
            else None,
            able,
            played.quest if played else None,
            await self.exams.view(profile) if self.exams else None,
            await self.courses.view(profile) if self.courses else None,
            await self.courses.balance(profile_id) if self.courses else None,
            await self._progress(profile_id, today, able.overall if able else None),
            ledger,
            more,
            await self.game.day_xp(profile_id) if self.game else 0,
            await self.access.view(profile) if self.access else None,
        )

    async def _progress(
        self, profile_id: str, today: date, level_now: int | None
    ) -> tuple[DayProgress, ...]:
        """The last days for the home page's two charts (effort, and the level beside it)."""
        if self.game is None:
            return ()
        first = datetime.combine(window(today)[0], time.min).astimezone().astimezone(UTC)
        moves = await self.game.moves_since(profile_id, first.isoformat())
        steps = await self.competency.steps(profile_id) if self.competency else ()
        return progress(moves, steps, today, level_now)

    async def lessons_page(
        self, profile_id: str, page: int, limit: int
    ) -> tuple[tuple[Lesson, ...], int]:
        await self.get_profile(profile_id)
        return await self.lessons.find_by_profile(profile_id, page, limit)

    async def lesson_marks(self, lessons: Sequence[Lesson]) -> dict[str, LessonMark]:
        """For the history list: each lesson's mission, how it went and the XP it moved."""
        xp = await self.game.xp_of_lessons([x.id for x in lessons]) if self.game else {}
        marks: dict[str, LessonMark] = {}
        for lesson in lessons:
            mission = await self.roadmap.mission_of(lesson) if self.roadmap else None
            marks[lesson.id] = mark_of(mission, xp.get(lesson.id, ()))
        return marks

    async def lesson_detail(self, lesson_id: str) -> LessonDetail:
        lesson = await self.lessons.find_by_id(lesson_id)
        if lesson is None:
            raise NotFoundError(f"lesson {lesson_id[:12]}")
        xp: tuple[LedgerRow, ...] = ()
        badges: tuple[EarnedBadge, ...] = ()
        if self.game is not None:
            xp = await self.game.lesson_ledger(lesson.profile_id, lesson_id)
            view = await self.game.view(lesson.profile_id, ledger=0)
            badges = tuple(b for b in view.badges if b.lesson_id == lesson_id)
        return LessonDetail(
            lesson,
            await self.lessons.find_turns(lesson_id),
            await self.lessons.find_mistakes(lesson_id),
            await self.roadmap.mission_of(lesson) if self.roadmap else None,
            xp,
            badges,
            await self.competency.lesson_evidence(lesson_id) if self.competency else (),
            await self.competency.view(lesson.profile_id) if self.competency else None,
            practised(await self.lessons.find_pron_attempts(lesson_id)),
        )

    async def review_words(self, profile_id: str, n: int = 8) -> str:
        """New words from the latest reports, for a vocabulary challenge to review."""
        seen: list[str] = []
        for lesson in await self.lessons.find_scored(profile_id, 5):
            ai = (lesson.report or {}).get("ai") or {}
            for word in ai.get("new_words") or ():
                en = str(word.get("en", "")).strip() if isinstance(word, dict) else ""
                if en and en.lower() not in (w.lower() for w in seen):
                    seen.append(en[:40])
        return f" Words to review first: {', '.join(seen[:n])}." if seen else ""

    async def notebook(self, profile_id: str) -> Notebook:
        await self.get_profile(profile_id)
        return Notebook(
            await self.lessons.find_mistake_book(profile_id, MAX_MISTAKES),
            collect_words(await self.lessons.find_scored(profile_id, MAX_WORD_LESSONS)),
        )

    async def review_mission(self, profile_id: str, what: str) -> Mission:
        """A lesson that reviews the notebook: a word game, or quick questions on mistakes."""
        profile = await self.get_profile(profile_id)
        book = await self.notebook(profile_id)
        if not (book.words if what == "words" else book.mistakes):
            raise ValidationFailed(f"nothing to review: {what}")
        return await self.require_roadmap().review(profile, what, review_brief(book, what))

    def require_game(self) -> GameService:
        if self.game is None:
            raise NotFoundError("game")
        return self.game

    async def _daily_hints(self, profile: Profile) -> DailyHints:
        """What today's missions are built around: a skill that is sinking, else the weakest
        one that has a number; and something from the notebook to review."""
        focus, sinking = None, False
        if self.competency is not None:
            view = await self.competency.view(profile.id)
            known = [s for s in view.skills if s.measured]
            falling = [s for s in known if s.declining]
            pick = min(falling or known, key=lambda s: s.points, default=None)
            focus, sinking = (pick.skill if pick else None), bool(falling)
        book = await self.notebook(profile.id)
        what = "mistakes" if book.mistakes else "words" if book.words else None
        review = (what, review_brief(book, what)) if what else None
        return DailyHints(focus, sinking, review)

    async def _band_of(self, profile: Profile, mission_type: str) -> int:
        """The band a mission of this type is pitched at for this learner."""
        states = await self.require_competency().states(profile.id)
        return mission_band(mission_type, states, profile.cefr)

    def require_competency(self) -> CompetencyService:
        if self.competency is None:
            raise NotFoundError("competency")
        return self.competency

    async def _bar_of(self, profile: Profile) -> tuple[int, bool]:
        """The band whose XP bar the learner fills, and whether it is full."""
        from tutor.learner.effort import is_full
        from tutor.learner.sqlite_game import band_of

        if self.game is None:
            return band_of(profile.cefr), False
        state = (await self.game.view(profile.id, ledger=0)).state
        realm = state.realm if state.realm is not None else band_of(profile.cefr)
        return realm, is_full(replace(state, realm=realm))

    async def _overall_band(self, profile: Profile) -> int:
        """The band of the overall level today (the profile's own level until one is measured)."""
        if self.competency is not None:
            view = await self.competency.view(profile.id)
            if view.band in CEFR_ORDER:
                return CEFR_ORDER.index(str(view.band))
        return CEFR_ORDER.index(profile.cefr) if profile.cefr in CEFR_ORDER else 0

    def require_courses(self) -> CourseService:
        if self.courses is None:
            raise NotFoundError("courses")
        return self.courses

    def require_access(self) -> AccessService:
        if self.access is None:
            raise NotFoundError("access")
        return self.access

    def require_exams(self) -> ExamService:
        if self.exams is None:
            raise NotFoundError("exams")
        return self.exams

    def require_roadmap(self) -> RoadmapService:
        if self.roadmap is None:
            raise NotFoundError("roadmap")
        return self.roadmap

    async def memory_for(self, profile: Profile) -> str:
        return build_profile_text(
            profile,
            await self.lessons.find_recent_recaps(profile.id, MAX_RECAPS),
            await self.lessons.find_recurring_mistakes(profile.id, MAX_RECURRING),
            await self.lessons.find_facts(profile.id, MAX_FACTS),
            progress=await self._progress_line(profile.id),
            skills=await self._skills_line(profile.id),
        )

    async def _skills_line(self, profile_id: str) -> str:
        if self.competency is None:
            return ""
        today = self.clock().astimezone().date()
        return skills_line(await self.competency.states(profile_id), today)

    async def _progress_line(self, profile_id: str) -> str:
        if self.game is None:
            return ""
        state = (await self.game.view(profile_id, ledger=0)).state
        if state.level == 1 and state.streak < 2:
            return ""
        streak = f", streak {state.streak} days" if state.streak >= 2 else ""
        return f"level {state.level}{streak}"


Write = Callable[[], Awaitable[None]]


@dataclass(slots=True)
class _Active:
    """Everything about the lesson being recorded. Replaced as a whole, never shared between
    two lessons, so closing one lesson cannot read the next one's counters."""

    lesson: Lesson
    started: datetime
    queue: asyncio.Queue[Write | None] = field(default_factory=asyncio.Queue)
    seq: int = 0
    learner_turns: int = 0
    learner_seconds: float = 0.0
    recap: str = ""
    level: tuple[str, float] | None = None
    last_learner: Turn | None = None  # may still be retracted if they keep talking
    mission_type: str | None = None
    criteria: Criteria | None = None  # what the mission asks at its band (None: no mission)
    model: str = ""  # shadowing: the sentence Emma asked them to repeat
    model_scored: bool = False  # a repeat of `model` was scored
    # shadowing: what they said, Whisper's confidence, and the phoneme scorer's clarity
    attempt: tuple[str, float | None, int | None] | None = None
    last_latency: int | None = None
    # a practice sentence just measured; kept once Emma answers it (the turn may still change)
    pron_pending: PronAttempt | None = None
    last_said: str = ""  # the learner's latest turn (a story part is scored on it)
    ai_usage: Usage = field(default_factory=Usage)  # what Claude used for Emma's turns so far
    alerted: set[str] = field(default_factory=set)  # kinds of safety alert already sent

    def next_seq(self) -> int:
        self.seq += 1
        return self.seq


class ServiceRecorder:
    """Records one lesson at a time for one connection. Writes are queued and run in order."""

    def __init__(self, service: LearnerService) -> None:
        self._service = service
        self._active: _Active | None = None
        self._notify: Notify | None = None
        self._on_round: RoundNotify | None = None

    def on_round(self, notify: RoundNotify) -> None:
        self._on_round = notify

    def on_graded(self, notify: Notify) -> None:
        self._notify = notify

    async def begin(self, profile_id: str, mission_id: str | None) -> LessonStartInfo:
        await self.finish()  # a lesson left open on this connection is closed first
        svc = self._service
        profile = await svc.get_profile(profile_id)
        text = await svc.memory_for(profile)
        started = svc.clock()
        lesson = Lesson(id=svc.make_id(), profile_id=profile.id, started_at=started.isoformat())
        await svc.lessons.create(lesson)
        mission, kind, band, begun = None, None, None, None
        if mission_id and svc.roadmap is not None:
            begun = await svc.roadmap.start(profile, mission_id, lesson.id)
            if begun is not None:  # only a mission really started belongs to the lesson
                await svc.lessons.set_mission(lesson.id, mission_id)
                lesson = replace(lesson, mission_id=mission_id)
                mission, kind, band = begun.text, begun.type, begun.band
                if kind == "vocab_guess" and not begun.exam:
                    mission += await svc.review_words(profile.id)
        asked = criteria_for(kind, band) if band is not None else None
        active = _Active(lesson, started, mission_type=kind, criteria=asked)
        self._active = active
        svc.spawn(_write_loop(active.queue), f"record-{lesson.id[:8]}")
        log.info("learner.lesson_started", lesson=lesson.id, profile=profile.id)
        placement = begun is not None and begun.kind == PLACEMENT
        return LessonStartInfo(
            lesson.id,
            text,
            mission,
            kind,
            profile.keep_audio,
            band,
            exam=begun is not None and begun.exam,
            goal_turns=PLACEMENT_TURNS if placement else (asked.turns if asked else 0),
            goal_rounds=asked.rounds if asked and not placement else 0,
            cefr=profile.cefr,
            name=profile.name,
        )

    def learner_turn(self, text: str, stats: LearnerTurnStats) -> None:
        active = self._active
        if active is None or not text.strip():
            return
        active.learner_turns += 1
        active.learner_seconds += stats.seconds
        active.last_latency = stats.latency_ms
        active.last_said = text.strip()
        if active.mission_type == "shadowing" and active.model:
            active.attempt = (text.strip(), stats.mean_p, None)
        turn = Turn(
            active.lesson.id,
            active.next_seq(),
            "learner",
            text.strip()[:MAX_TURN_CHARS],
            stats.lang,
            round(stats.seconds, 2),
            len(text.split()),
            stats.mean_p,
            stats.latency_ms,
            speech_s=stats.speech_s,
            pauses=stats.pauses,
            runs=stats.runs,
            saw_text=stats.saw_text,
        )
        active.last_learner = turn
        active.queue.put_nowait(lambda: self._service.lessons.append_turn(turn))

    def retract_learner_turn(self) -> None:
        active = self._active
        turn = active.last_learner if active is not None else None
        if active is None or turn is None:
            return
        active.last_learner = None
        active.attempt = None  # the whole turn comes again
        active.pron_pending = None
        active.learner_turns -= 1
        active.learner_seconds -= turn.seconds or 0.0
        active.queue.put_nowait(lambda: self._service.lessons.delete_turn(turn.lesson_id, turn.seq))

    def ai_usage(self, usage: Usage) -> None:
        if self._active is not None and not usage.empty:
            self._active.ai_usage = self._active.ai_usage + usage

    def teacher_turn(
        self,
        text: str,
        interrupted: bool,
        closing: bool = False,
        text_vi: str = "",
        vi_first: bool = False,
    ) -> None:
        active = self._active
        if active is None or not (text.strip() or text_vi.strip()):
            return
        active.last_learner = None  # she answered it: that turn stands
        self._score_attempt(active)
        self._keep_pron(active)
        if active.mission_type == "shadowing" and not interrupted:
            # "One more time!" names no sentence: the one she asked for before still stands;
            # nor does a turn that was cut off in the middle of its sentence
            self._next_model(active, ch.model_sentence(text))
        if closing:
            active.recap = (text or text_vi).strip()
        parts = ((text, "en"), (text_vi, "vi"))
        for said, lang in reversed(parts) if vi_first else parts:  # in the order she said them
            if said.strip():
                self._keep_teacher_turn(active, said.strip(), lang, interrupted)

    def _keep_teacher_turn(self, active: _Active, said: str, lang: str, interrupted: bool) -> None:
        turn = Turn(
            active.lesson.id,
            active.next_seq(),
            "teacher",
            said[:MAX_TURN_CHARS],
            lang,
            words=len(said.split()),
            interrupted=interrupted,
        )
        active.queue.put_nowait(lambda: self._service.lessons.append_turn(turn))

    def pronounced(self, percent: int, text: str = "", weak: tuple[str, ...] = ()) -> None:
        active = self._active
        if active is None:
            return
        if active.attempt is not None:
            said, mean_p, _ = active.attempt
            active.attempt = (said, mean_p, percent)
        if text.strip():
            active.pron_pending = PronAttempt(text.strip()[:200], percent, weak[:MAX_WEAK_SOUNDS])

    def _keep_pron(self, active: _Active) -> None:
        attempt, active.pron_pending = active.pron_pending, None
        if attempt is None:
            return
        lesson_id, at = active.lesson.id, self._service.clock().isoformat()
        active.queue.put_nowait(
            lambda: self._service.lessons.append_pron_attempt(lesson_id, attempt, at)
        )

    def round(self, attrs: dict[str, str]) -> None:
        active = self._active
        if active is None:
            return
        scored = self._round_from_tag(active, attrs)
        if scored is not None:
            self._keep_round(active, scored)

    def _round_from_tag(self, active: _Active, attrs: dict[str, str]) -> ch.Round | None:
        kind = attrs.get("kind", "")
        item = " ".join(attrs.get("item", "").split())[:120]
        # a tag without its verdict is not a right answer (the grader checks every round anyway)
        yes = attrs.get("correct", attrs.get("solved", "no")).lower() in ("yes", "true", "1")
        needs = active.criteria
        if kind == "vocab":
            hints = min(ch.VOCAB_MAX_HINTS, max(0, _int(attrs.get("hints"))))
            meaning = " ".join(attrs.get("meaning_vi", "").split())[:160]
            allowed = needs.max_hints if needs and needs.max_hints else ch.VOCAB_MAX_HINTS
            return ch.Round(
                "vocab",
                item,
                ch.vocab_points(hints, yes, allowed),
                meaning_vi=meaning,
                hints=hints,
                solved=yes,
            )
        if kind == "quick":
            fast = needs.fast_ms if needs and needs.fast_ms else ch.QUICK_FAST_MS
            points = ch.quick_points(yes, active.last_latency, fast)
            return ch.Round("quick", item, points, solved=yes)
        if kind == "question":
            return ch.Round("question", item, ch.QUESTION_POINTS if yes else 0, solved=yes)
        if kind == "story":
            on_topic = attrs.get("on_topic", "yes").lower() != "no"
            said = active.last_said
            full = needs.part_words if needs and needs.part_words else ch.STORY_FULL_WORDS
            points = ch.story_points(len(said.split()), on_topic, full)
            return ch.Round("story", item or said[:80], points, said=said[:200], solved=on_topic)
        if kind == "clarify":
            asked = attrs.get("asked", "yes" if yes else "no")
            points = ch.clarify_points(asked)
            return ch.Round("clarify", item, points, said=active.last_said[:200], solved=points > 0)
        log.warning("learner.unknown_round", kind=kind[:20])
        return None

    def _next_model(self, active: _Active, sentence: str) -> None:
        """A new sentence to repeat. One she moved on from without a try scores 0: skipping
        the hard sentences must not raise the average."""
        if not sentence or sentence == active.model:
            return
        asked = active.last_said.strip().endswith("?")  # they asked for another sentence
        if active.model and not active.model_scored and not asked:
            skipped = ch.Round("shadow", active.model[:200], 0, solved=False, percent=0)
            self._keep_round(active, skipped)
        active.model, active.model_scored = sentence, False

    def _score_attempt(self, active: _Active) -> None:
        """Shadowing: the learner's repeat stands once Emma answers it; score it now."""
        if active.attempt is None or not active.model:
            return
        said, mean_p, pron_percent = active.attempt
        active.attempt = None
        if not ch.attempted(active.model, said, pron_percent):
            return  # they asked or said something else: that is not a failed repeat
        percent = ch.shadow_percent(active.model, said, mean_p, pron_percent)
        active.model_scored = True
        scored = ch.Round(
            "shadow", active.model[:200], round(percent / 10), said=said[:200], percent=percent
        )
        self._keep_round(active, scored)

    def _keep_round(self, active: _Active, scored: ch.Round) -> None:
        lesson_id = active.lesson.id
        active.queue.put_nowait(lambda: self._service.lessons.append_round(lesson_id, scored))
        if self._on_round is not None:
            try:
                self._on_round(scored)
            except Exception:  # the socket may be gone
                log.warning("learner.round_notify_failed")

    def mistake(self, kind: str, said: str, better: str, why_vi: str) -> None:
        active = self._active
        if active is None or not better.strip():
            return
        lesson = active.lesson
        created = self._service.clock().isoformat()
        item = Mistake(lesson.id, lesson.profile_id, kind, better.strip(), created, said, why_vi)
        active.queue.put_nowait(lambda: self._service.lessons.append_mistake(item))

    def note(self, text: str) -> None:
        active = self._active
        fact = " ".join(text.split())[:MAX_NOTE_CHARS]
        if active is None or not fact:
            return
        if is_sensitive_note(fact):
            log.info("memory.note_dropped", reason="sensitive")  # not the note: it is theirs
            return
        lesson = active.lesson
        created = self._service.clock().isoformat()
        active.queue.put_nowait(
            lambda: self._service.lessons.add_fact(lesson.profile_id, lesson.id, fact, created)
        )

    def alert(self, kind: str, why_vi: str) -> None:
        """A sign of danger: on the admin's list at once, not after the lesson's grading."""
        active = self._active
        feedback = self._service.feedback
        if active is None or feedback is None or kind in active.alerted:
            return
        active.alerted.add(kind)
        lesson = active.lesson
        log.warning("safety.alert", kind=kind, lesson=lesson.id)  # no words: they are the learner's
        active.queue.put_nowait(
            lambda: feedback.safety_alert(lesson.id, lesson.profile_id, kind, why_vi)
        )

    def event(self, kind: str) -> None:
        active = self._active
        if active is None:
            return
        lesson_id = active.lesson.id
        at_s = round((self._service.clock() - active.started).total_seconds(), 1)
        active.queue.put_nowait(lambda: self._service.lessons.append_event(lesson_id, kind, at_s))

    def level(self, cefr: str, confidence: float) -> None:
        if self._active is not None:
            self._active.level = (cefr, confidence)

    async def finish(self) -> str | None:
        active, self._active = self._active, None
        if active is None:
            return None
        # The service owns the closing work: it completes even if this caller (a WebSocket
        # being torn down) is cancelled while waiting.
        closing = self._service.spawn_closer(self._close(active), f"close-{active.lesson.id[:8]}")
        await asyncio.shield(closing)
        return active.lesson.id

    async def _close(self, active: _Active) -> None:
        svc = self._service
        lesson = active.lesson
        self._score_attempt(active)  # the last repeat, if Emma never answered it
        self._keep_pron(active)
        active.queue.put_nowait(None)  # stops the write loop after everything queued so far
        try:
            await asyncio.wait_for(active.queue.join(), WRITE_DRAIN_TIMEOUT_S)
        except TimeoutError:
            log.error("learner.writes_not_drained", lesson=lesson.id)
        ended = svc.clock()
        end = LessonEnd(
            lesson.id,
            ended.isoformat(),
            round((ended - active.started).total_seconds(), 1),
            "recorded",
            active.learner_turns,
            round(active.learner_seconds, 1),
            active.recap,
            active.level[0] if active.level else None,
        )
        try:
            await svc.lessons.finish(end)
            await svc.lessons.add_ai_usage(lesson.id, LESSON, active.ai_usage)
            await self._first_level(lesson.profile_id, active.level)
        except TutorError:
            log.exception("learner.finish_failed", lesson=lesson.id)
            return
        log.info("learner.lesson_recorded", lesson=lesson.id, turns=active.learner_turns)
        svc.grade_later(lesson.id, self._notify)

    async def _first_level(self, profile_id: str, level: tuple[str, float] | None) -> None:
        if level is None or level[1] < LEVEL_MIN_CONFIDENCE:
            return
        profile = await self._service.profiles.find_by_id(profile_id)
        if profile is not None and profile.cefr is None:
            await self._service.profiles.set_level(profile_id, *level)


async def _write_loop(queue: asyncio.Queue[Write | None]) -> None:
    while True:
        write = await queue.get()
        try:
            if write is None:
                return
            await write()
        except Exception:  # whatever goes wrong with one write must not stop the lesson
            log.exception("learner.record_failed")
        finally:
            queue.task_done()


def _int(value: str | None) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return 0


def _local_date(iso: str | None) -> date | None:
    return datetime.fromisoformat(iso).astimezone().date() if iso else None
