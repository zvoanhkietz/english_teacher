"""Applies the effort rules (learner/effort.py) after each graded lesson and when the app is
opened.

All changes of one profile's XP go through one lock, so a check-in and a lesson reward never
overwrite each other. A lesson is rewarded once: grading it again adds nothing.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta

import structlog

from tutor.learner.badges import LessonResult, ProfileStats, earned_badges
from tutor.learner.effort import (
    BREAKTHROUGH_XP,
    CAPPED_REASONS,
    DAILY_SET_SIZE,
    QUALIFIED_MIN_SECONDS,
    QUALIFIED_MIN_TURNS,
    REALM_XP,
    AppliedXp,
    GameState,
    QuestView,
    WeekFacts,
    XpChange,
    after_lesson_day,
    apply_changes,
    breakthrough_changes,
    breakthrough_passed,
    clamp_commit_days,
    daily_cap,
    daily_set_bonus,
    free_practice,
    is_slip,
    mission_changes,
    placed_in,
    quest_reward,
    quest_view,
    settle_week,
    week_start,
    xp_needed,
)
from tutor.learner.grading import MAX_EVAL_ATTEMPTS, GradeOutcome, mission_report
from tutor.learner.models import Profile
from tutor.learner.report import CEFR_ORDER
from tutor.learner.repository import ProfileRepository
from tutor.learner.roadmap import LEVEL_UNLOCK_SKILLS, roadmap_view
from tutor.learner.sqlite_game import (
    EarnedBadge,
    LedgerRow,
    SqliteGameRepository,
    WeekRow,
    band_of,
)
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository

log = structlog.get_logger(__name__)
BREAKTHROUGH = "breakthrough"
LEDGER_LIMIT = 50


@dataclass(frozen=True, slots=True)
class GameView:
    state: GameState
    xp_needed: int
    badges: tuple[EarnedBadge, ...]
    ledger: tuple[LedgerRow, ...]
    quest: QuestView | None = None  # this week's quest
    commit_days: int = 5


def local_day(iso: str) -> date:
    """The day on this Mac's clock for a stored UTC time."""
    return datetime.fromisoformat(iso).astimezone().date()


def day_bounds(first: date, days: int = 1) -> tuple[str, str]:
    """[start, end) of `days` local days from `first`, as stored times (UTC, ISO)."""
    start = datetime.combine(first, time.min).astimezone()
    end = start + timedelta(days=days)
    return start.astimezone(UTC).isoformat(), end.astimezone(UTC).isoformat()


def _proof(outcome: GradeOutcome) -> str:
    """What a lesson's XP lines rest on: what the mission asked, what was measured (JSON)."""
    m = outcome.metrics
    facts: dict[str, object] = {
        "learner_turns": m.learner_turns,
        "learner_seconds": m.learner_seconds,
        "duration_s": round(outcome.lesson.duration_s, 1),
        "overall": outcome.scores.overall if outcome.scores else None,
    }
    if outcome.mission is not None:
        facts["mission"] = mission_report(outcome.mission)
    return json.dumps(facts, ensure_ascii=False)


def _breakthrough(state: GameState, outcome: GradeOutcome) -> tuple[GameState, tuple[str, ...]]:
    """A passed breakthrough (or the course's final exam) moves the bar to the next band, once:
    graded again, the lesson is never paid twice (after_grade checks that first)."""
    mission = outcome.mission
    if mission is None or not mission.result.passed or mission.kind not in (BREAKTHROUGH, "final"):
        return state, ()
    target = mission.band if mission.band is not None else (state.realm or 0) + 1
    if target <= (state.realm or 0):
        return state, ()
    moved = replace(breakthrough_passed(state), realm=min(len(REALM_XP) - 1, target))
    return moved, (CEFR_ORDER[target],)


def week_facts(rows: tuple[WeekRow, ...]) -> WeekFacts:
    days = {local_day(r.started_at) for r in rows if r.counted}
    return WeekFacts(len(days), sum(r.passed for r in rows), sum(r.learner_seconds for r in rows))


class GameService:
    def __init__(
        self,
        repo: SqliteGameRepository,
        profiles: ProfileRepository,
        roadmap: SqliteRoadmapRepository | None,
        clock: Callable[[], datetime],
    ) -> None:
        self._repo = repo
        self._profiles = profiles
        self._roadmap = roadmap
        self._clock = clock
        self._lock = asyncio.Lock()

    async def startup(self) -> None:
        """XP earned under the old level curve is placed on the new one, once."""
        async with self._lock:  # never between a reward's read and its write
            moved = await self._repo.migrate_curve(self._clock().isoformat())
        if moved:
            log.info("game.curve_migrated", profiles=moved)

    async def view(self, profile_id: str, ledger: int = LEDGER_LIMIT, offset: int = 0) -> GameView:
        state = await self._repo.find_state(profile_id)
        profile = await self._profiles.find_by_id(profile_id)
        days = clamp_commit_days(profile.commit_days if profile else None)
        today = self._clock().astimezone().date()
        quest = quest_view(await self._week(profile_id, week_start(today)), days)
        return GameView(
            state,
            xp_needed(state.realm),
            await self._repo.find_badges(profile_id),
            await self._repo.find_ledger(profile_id, ledger, offset=offset) if ledger else (),
            quest,
            days,
        )

    async def xp_since(self, profile_id: str, since: str) -> int:
        return await self._repo.xp_since(profile_id, since)

    async def moves_since(self, profile_id: str, since: str) -> tuple[tuple[str, int], ...]:
        return await self._repo.moves_since(profile_id, since)

    async def ledger_page(self, profile_id: str, limit: int) -> tuple[tuple[LedgerRow, ...], bool]:
        """The newest lines of the XP book, and whether older ones are waiting."""
        rows = await self._repo.find_ledger(profile_id, limit)
        return rows, await self._repo.count_ledger(profile_id) > len(rows)

    async def day_xp(self, profile_id: str) -> int:
        """Mission and practice XP won today: what the day's cap is counted against."""
        start, end = day_bounds(self._clock().astimezone().date())
        return await self._repo.reasons_xp(profile_id, CAPPED_REASONS, start, end)

    async def has_lesson_xp(self, lesson_id: str) -> bool:
        return await self._repo.has_lesson_xp(lesson_id)

    async def xp_of_lessons(
        self, lesson_ids: Sequence[str]
    ) -> dict[str, tuple[tuple[str, int], ...]]:
        return await self._repo.xp_of_lessons(lesson_ids)

    async def reward_as_is(self, outcome: GradeOutcome) -> None:
        """Reward a lesson that could not be graded by Claude (measured score only)."""
        await self.after_grade(replace(outcome, status="evaluated"))

    async def lesson_ledger(self, profile_id: str, lesson_id: str) -> tuple[LedgerRow, ...]:
        return await self._repo.find_ledger(profile_id, LEDGER_LIMIT, lesson_id)

    async def _week(self, profile_id: str, monday: date) -> WeekFacts:
        return week_facts(await self._repo.week_lessons(profile_id, *day_bounds(monday, 7)))

    async def checkin(self, profile_id: str) -> tuple[AppliedXp, ...]:
        """The app was opened: close last week once. A week short of the commitment costs XP."""
        async with self._lock:
            profile = await self._profiles.find_by_id(profile_id)
            if profile is None:
                return ()
            before = await self._repo.find_state(profile_id)
            today = self._clock().astimezone().date()
            monday = week_start(today) - timedelta(days=7)
            if await self._repo.ungraded(profile_id, *day_bounds(monday, 7), MAX_EVAL_ATTEMPTS):
                return ()  # last week is closed once all its lessons are graded
            last = await self._week(profile_id, monday)
            joined = local_day(profile.created_at)
            state, changes = settle_week(before, last, profile.commit_days, today, joined)
            state, applied, _ = apply_changes(state, changes)
            if state != before:
                proof = {"week_active_days": last.active_days, "commit_days": profile.commit_days}
                await self._repo.commit(
                    profile_id,
                    state,
                    applied,
                    (),
                    None,
                    self._clock().isoformat(),
                    evidence=json.dumps(proof),
                )
            if changes:
                log.info(
                    "game.week_settled", profile=profile_id, xp=sum(a.applied for a in applied)
                )
            return applied

    async def _realm(self, state: GameState, outcome: GradeOutcome) -> GameState:
        """The bar of the learner's band: set with the first XP, and moved up by a placement
        test (competency is updated before this, so the profile's level is fresh)."""
        mission = outcome.mission
        placed = mission is not None and mission.kind == "placement" and mission.result.passed
        if state.realm is not None and not placed:
            return state
        fresh = await self._profiles.find_by_id(outcome.lesson.profile_id)
        return placed_in(state, band_of(fresh.cefr if fresh else outcome.profile.cefr))

    async def after_grade(self, outcome: GradeOutcome) -> None:
        lesson = outcome.lesson
        if outcome.status == "failed":
            return  # rewarded when graded again, or by the backfill once retries are used up
        async with self._lock:
            if await self._repo.has_lesson_xp(lesson.id):
                return  # graded again: rewarded already
            day = local_day(lesson.started_at)
            state = await self._realm(await self._repo.find_state(lesson.profile_id), outcome)
            state, broke_into = _breakthrough(state, outcome)
            changes, counted = await self._lesson_changes(outcome, day, state.realm)
            if counted:
                state, _ = after_lesson_day(state, day)
            state, applied, _ = apply_changes(state, changes)
            badges = await self._badges(outcome, state, counted, broke_into)
            at = self._clock().isoformat()
            await self._repo.commit(
                lesson.profile_id,
                state,
                applied,
                badges,
                lesson.id,
                at,
                lesson.mission_id if outcome.mission else None,
                _proof(outcome),
            )
            extra = await self._bonuses(outcome, state, day)
            log.info(
                "game.lesson_rewarded",
                lesson=lesson.id,
                xp=sum(a.applied for a in (*applied, *extra)),
                level=state.level,
                badges=len(badges),
            )

    async def _lesson_changes(
        self, outcome: GradeOutcome, day: date, realm: int | None
    ) -> tuple[tuple[XpChange, ...], bool]:
        """The XP this lesson moves (within the day's cap), and whether it counts as a day of
        practice."""
        changes, counted = await self._raw_changes(outcome, day, realm)
        start, end = day_bounds(day)
        earned = await self._repo.reasons_xp(outcome.lesson.profile_id, CAPPED_REASONS, start, end)
        return daily_cap(changes, earned), counted

    async def _raw_changes(
        self, outcome: GradeOutcome, day: date, realm: int | None
    ) -> tuple[tuple[XpChange, ...], bool]:
        lesson, mission = outcome.lesson, outcome.mission
        start, end = day_bounds(day)
        if mission is None:
            earned = await self._repo.reason_xp(lesson.profile_id, "free_practice", start, end)
            long_enough = (
                lesson.duration_s >= QUALIFIED_MIN_SECONDS
                and outcome.metrics.learner_turns >= QUALIFIED_MIN_TURNS
            )
            return free_practice(outcome.metrics.learner_seconds, earned), long_enough
        if is_slip(mission.result, lesson.duration_s, outcome.metrics.learner_turns):
            return (), False
        if mission.kind == BREAKTHROUGH:
            if mission.result.passed:  # paid on the new bar (see _breakthrough)
                return (XpChange("breakthrough_passed", BREAKTHROUGH_XP),), True
            return breakthrough_changes(mission.result, realm), True
        same = await self._repo.missions_passed(lesson.profile_id, start, end, mission.type)
        changes = mission_changes(mission.result, mission.stake, same, mission.kind, mission.retry)
        if mission.kind == "final" and mission.result.passed:
            changes = (XpChange("breakthrough_passed", BREAKTHROUGH_XP),)  # the goal's band
        return changes, not mission.result.abandoned

    async def _bonuses(
        self, outcome: GradeOutcome, state: GameState, day: date
    ) -> tuple[AppliedXp, ...]:
        """After the lesson's own XP is stored: the day's three missions, the week's quest."""
        profile_id, lesson_id = outcome.lesson.profile_id, outcome.lesson.id
        changes: list[XpChange] = []
        if self._roadmap is not None and outcome.mission and outcome.mission.result.passed:
            due = await self._roadmap.find_due(profile_id, day.isoformat())
            passed = sum(1 for m in due if m.status == "done")
            paid = await self._repo.has_event(profile_id, "daily_set", day.isoformat())
            bonus = daily_set_bonus(passed if len(due) >= DAILY_SET_SIZE else 0, paid)
            changes += [replace(b, detail=day.isoformat()) for b in bonus]
        profile = await self._profiles.find_by_id(profile_id)
        today = self._clock().astimezone().date()
        if profile is not None and week_start(day) == week_start(today):
            facts = await self._week(profile_id, week_start(today))
            state, quest = quest_reward(state, facts, profile.commit_days, today)
            changes += quest
        if not changes:
            return ()
        state, applied, _ = apply_changes(state, tuple(changes))
        proof = {"day": day.isoformat(), "week": week_start(day).isoformat()}
        await self._repo.commit(
            profile_id,
            state,
            applied,
            (),
            lesson_id,
            self._clock().isoformat(),
            evidence=json.dumps(proof),
        )
        return applied

    async def _badges(
        self, outcome: GradeOutcome, state: GameState, counted: bool, reached: tuple[str, ...]
    ) -> tuple[str, ...]:
        m = outcome.metrics
        result = LessonResult(
            counted,
            m.hints,
            m.vi_turns,
            outcome.scores.listening if outcome.scores else None,
            await self._cefr_went_up(outcome),
            reached,
        )
        have = frozenset(
            b.badge_id for b in await self._repo.find_badges(outcome.lesson.profile_id)
        )
        return earned_badges(await self._stats(outcome.profile, state), result, have)

    async def _stats(self, profile: Profile, state: GameState) -> ProfileStats:
        lessons, seconds = await self._repo.lesson_totals(profile.id)
        done: tuple[str, ...] = ()
        if self._roadmap is not None:
            now = await self._profiles.find_by_id(profile.id)
            view = roadmap_view(
                now.cefr if now else None, await self._roadmap.find_progress(profile.id)
            )
            done = tuple(lv.level for lv in view.levels if lv.mastered >= LEVEL_UNLOCK_SKILLS)
        return ProfileStats(lessons, seconds, state.streak, done)

    async def _cefr_went_up(self, outcome: GradeOutcome) -> bool:
        before = outcome.profile.cefr
        now = await self._profiles.find_by_id(outcome.profile.id)
        after = now.cefr if now else None
        if before not in CEFR_ORDER or after not in CEFR_ORDER:
            return False
        return CEFR_ORDER.index(str(after)) > CEFR_ORDER.index(str(before))
