"""Roadmap, topic suggestions and lesson missions for each learner.

Claude only proposes topics (in the grading call); the skill framework is fixed. Anything Claude
returns is checked against the framework before it is stored.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

import structlog

from tutor.errors import NotFoundError, ValidationFailed
from tutor.learner.checkpoint import BREAKTHROUGH, CHECKPOINT, FINAL
from tutor.learner.criteria import is_scored
from tutor.learner.curriculum import MISSION_TYPES, Skill, skill, starters
from tutor.learner.effort import DAILY_SET_SIZE, KIND_XP, is_slip, mission_kind
from tutor.learner.grading import GradeExtra, GradeOutcome
from tutor.learner.missions import (
    EXAM_KINDS,
    FIRST_FOCUS,
    MAX_SUGGESTED,
    SKILL_DRILL,
    DailyHints,
    Mission,
    MissionStatus,
    can_retry,
    drill_for,
    from_starter,
    mission_text,
    station_type,
)
from tutor.learner.models import Lesson, Profile
from tutor.learner.report import CEFR_ORDER
from tutor.learner.roadmap import (
    Progress,
    RoadmapView,
    is_mastered,
    next_skill,
    open_skills,
    roadmap_view,
    update_mastery,
)
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository

log = structlog.get_logger(__name__)
DRILL_SLOT, STATION_SLOT, REVIEW_SLOT = 0, 1, 2  # the order of the day's three missions


@dataclass(frozen=True, slots=True)
class StartedMission:
    text: str  # what Emma is told
    type: str
    band: int
    kind: str
    xp: int
    exam: bool = False  # exam conditions: chat closed, no hints, no help


BandOf = Callable[[Profile, str], Awaitable[int]]


def _exam_status(kind: str, outcome: GradeOutcome) -> MissionStatus:
    """An exam that was really started is passed or failed; only a slip can be taken again.
    A placement test is never failed: until it is complete it stays open."""
    assert outcome.mission is not None
    result = outcome.mission.result
    if result.passed:
        return "done"
    if result.void:
        return "suggested"  # not a try (the connection dropped): it can be taken again
    if kind in (FINAL, BREAKTHROUGH) and result.abandoned:
        return "suggested"  # not a try: it can be taken again
    slip = is_slip(result, outcome.lesson.duration_s, outcome.metrics.learner_turns)
    return "failed" if kind in (CHECKPOINT, BREAKTHROUGH, FINAL) and not slip else "suggested"


async def _always(_profile: Profile, _mission: Mission) -> bool:
    return True


async def no_hints(_profile: Profile) -> DailyHints:
    return DailyHints()


async def band_from_level(profile: Profile, _mission_type: str) -> int:
    """Without competency: the band of the profile's own level."""
    return CEFR_ORDER.index(profile.cefr) if profile.cefr in CEFR_ORDER else 1


class RoadmapService:
    def __init__(
        self,
        repo: SqliteRoadmapRepository,
        now_iso: Callable[[], str],
        make_id: Callable[[], str],
    ) -> None:
        self._repo = repo
        self._now_iso = now_iso
        self._make_id = make_id
        # the learner's band in the skill a mission trains (set by the service that knows it)
        self.band_of: BandOf = band_from_level
        # what the day's missions are built around (weakest skill, things to review)
        self.daily_hints: Callable[[Profile], Awaitable[DailyHints]] = no_hints
        # whether an exam may still be taken (its skill is at the top of its band, no wait)
        self.exam_open: Callable[[Profile, Mission], Awaitable[bool]] = _always
        # whether the course's final exam may be taken now
        self.final_open: Callable[[Profile, Mission], Awaitable[bool]] = _always
        # today's date on this Mac's clock
        self.today: Callable[[], str] = lambda: (
            datetime.fromisoformat(self._now_iso()).astimezone().date().isoformat()
        )

    # ---------- reading ----------
    async def roadmap(self, profile: Profile) -> RoadmapView:
        return roadmap_view(profile.cefr, await self._repo.find_progress(profile.id))

    async def suggestions(self, profile: Profile) -> tuple[Mission, ...]:
        """The day's three missions (made once a day): one for the weakest skill, one roadmap
        station, one review. A mission the learner skipped is not replaced."""
        today = self.today()
        await self._repo.expire_due(profile.id, today)
        due = await self._repo.find_due(profile.id, today)
        if len(due) < DAILY_SET_SIZE:
            await self._make_daily(profile, today, len(due))
            due = await self._repo.find_due(profile.id, today)
        return tuple(m for m in due if m.status != "skipped")[:DAILY_SET_SIZE]

    async def _make_daily(self, profile: Profile, today: str, have: int) -> None:
        hints = await self.daily_hints(profile)
        progress = await self._repo.find_progress(profile.id)
        view = roadmap_view(profile.cefr, progress)
        stations = tuple(
            v.skill for lv in view.levels if lv.level == view.current for v in lv.skills
        )
        todo = tuple(s for s in stations if not is_mastered(progress.get(s.id, Progress())))
        focus_drill = SKILL_DRILL.get(hints.focus_skill or FIRST_FOCUS, SKILL_DRILL[FIRST_FOCUS])
        band = await self.band_of(profile, focus_drill)  # their band in the skill it trains
        drill_type, drill_station = drill_for(hints.focus_skill, todo or stations, band)
        if have < 1:
            await self._daily_drill(profile, hints, drill_type, drill_station, today)
        if have < 2:
            await self._daily_station(profile, next_skill(view), drill_type, today)
        await self._daily_review(profile, hints, today)

    def _due(self, profile: Profile, today: str, slot: int, **fields: Any) -> Mission:
        return Mission(
            id=self._make_id(),
            profile_id=profile.id,
            created_at=self._now_iso(),
            due_on=today,
            slot=slot,
            **fields,
        )

    async def _daily_drill(
        self, profile: Profile, hints: DailyHints, kind: str, station: Skill | None, today: str
    ) -> None:
        focus = hints.focus_skill or FIRST_FOCUS
        why = (
            "Kỹ năng này đang giảm, ôn lại một chút"
            if hints.sinking
            else "Kỹ năng yếu nhất của bạn"
        )
        await self._repo.add_mission(
            self._due(
                profile,
                today,
                DRILL_SLOT,
                type=kind,
                title_en=(station.can_do_en.capitalize() if station else "Practice"),
                title_vi=(station.title_vi if station else "Luyện tập"),
                skill_id=station.id if station else "",
                brief_en=f"Practise this: the learner {station.can_do_en}." if station else "",
                why_vi=why,
                source="roadmap",
                kind="maintenance" if hints.sinking else "",
                target_skill=focus,
            )
        )

    async def _daily_station(
        self, profile: Profile, station: Skill | None, avoid: str, today: str
    ) -> None:
        idea = await self._idea(profile.id, ("roadmap",))
        if idea is not None:
            await self._repo.set_due(idea.id, today, STATION_SLOT)
            return
        if station is None:
            await self._daily_topic(profile, today, STATION_SLOT)
            return
        await self._repo.add_mission(
            self._due(
                profile,
                today,
                STATION_SLOT,
                type=station_type(station, avoid),
                title_en=station.can_do_en.capitalize(),
                title_vi=station.title_vi,
                skill_id=station.id,
                brief_en=f"Practise this skill: the learner {station.can_do_en}.",
                why_vi="Kỹ năng tiếp theo trên lộ trình",
                source="roadmap",
            )
        )

    async def _daily_review(self, profile: Profile, hints: DailyHints, today: str) -> None:
        if hints.review is None:
            idea = await self._idea(profile.id, ("review", "interest", "starter"))
            if idea is not None:
                await self._repo.set_due(idea.id, today, REVIEW_SLOT)
            else:
                await self._daily_topic(profile, today, REVIEW_SLOT)
            return
        what, brief = hints.review
        words = what == "words"
        await self._repo.add_mission(
            self._due(
                profile,
                today,
                REVIEW_SLOT,
                type="vocab_guess" if words else "quick_fire",
                title_en="Review your new words" if words else "Fix your frequent mistakes",
                title_vi="Ôn từ mới" if words else "Sửa lỗi hay mắc",
                brief_en=brief[:300],
                why_vi="Từ sổ tay của bạn",
                source="review",
                target_skill="vocabulary" if words else "grammar",
            )
        )

    async def _daily_topic(self, profile: Profile, today: str, slot: int) -> None:
        """Nothing else to offer: a starter topic for their level that is not due yet."""
        taken = {m.title_en for m in await self._repo.find_due(profile.id, today)}
        topic = next(
            (t for t in starters(profile.cefr or "A1", profile.kind) if t.title_en not in taken),
            None,
        )
        if topic is not None:
            mission = from_starter(topic, self._make_id(), profile.id, self._now_iso())
            await self._repo.add_mission(replace(mission, due_on=today, slot=slot))

    async def _idea(self, profile_id: str, sources: tuple[str, ...]) -> Mission | None:
        """The newest idea the grader stored from one of these sources, not due yet."""
        pool = await self._repo.find_suggested(profile_id)
        return next((m for m in pool if m.source in sources), None)

    # ---------- changing ----------
    async def skip(self, profile_id: str, mission_id: str) -> None:
        mission = await self._own(profile_id, mission_id)
        if mission.status != "suggested":
            raise ValidationFailed(f"mission {mission_id[:12]} is {mission.status}")
        await self._repo.set_status(mission_id, "skipped")

    async def practice(self, profile: Profile, skill_id: str, kind: str | None = None) -> Mission:
        """'Luyện kỹ năng này' on the roadmap: a mission for one skill, of a type it allows."""
        target = skill(skill_id)
        if target is None:
            raise NotFoundError(f"skill {skill_id[:40]}")
        if kind is not None and kind not in target.mission_types:
            raise ValidationFailed(f"{kind[:20]} does not practise {skill_id[:40]}")
        mission = Mission(
            id=self._make_id(),
            profile_id=profile.id,
            type=kind or target.mission_types[0],
            title_en=target.can_do_en.capitalize(),
            title_vi=target.title_vi,
            created_at=self._now_iso(),
            skill_id=target.id,
            brief_en=f"Practise this skill: the learner {target.can_do_en}.",
            why_vi="Bạn chọn từ lộ trình",
            source="practice",
        )
        return await self._repo.add_mission(mission)

    async def review(self, profile: Profile, what: str, brief: str) -> Mission:
        words = what == "words"
        mission = Mission(
            id=self._make_id(),
            profile_id=profile.id,
            type="vocab_guess" if words else "quick_fire",
            title_en="Review your new words" if words else "Fix your frequent mistakes",
            title_vi="Ôn từ mới" if words else "Sửa lỗi hay mắc",
            created_at=self._now_iso(),
            brief_en=brief[:300],
            why_vi="Từ sổ tay của bạn",
            source="review",
        )
        return await self._repo.add_mission(mission)

    async def restore(self, profile_id: str, mission_id: str) -> None:
        """Undo "Bỏ qua": the topic is suggested again."""
        mission = await self._own(profile_id, mission_id)
        if mission.status == "skipped":
            await self._repo.set_status(mission_id, "suggested")

    async def start(
        self, profile: Profile, mission_id: str, lesson_id: str
    ) -> StartedMission | None:
        """A lesson starts with this mission. Its band, its size and what it pays are fixed
        now, so the learner is judged by the demands they were shown."""
        mission = await self._repo.find_mission(mission_id)
        if mission is None or mission.profile_id != profile.id:
            log.warning("roadmap.unknown_mission", mission=mission_id[:12])
            return None
        # done or in use: never rewarded twice; failed: again, as often as wanted, on its day
        again = can_retry(mission) and mission.due_on in (None, self.today())
        if mission.status != "suggested" and not again:
            log.warning("roadmap.mission_not_open", mission=mission_id[:12], status=mission.status)
            return None
        kind = mission_kind(mission.type, mission.kind)
        gate = {
            CHECKPOINT: self.exam_open,
            BREAKTHROUGH: self.exam_open,
            FINAL: self.final_open,
        }.get(kind)
        if gate is not None and not await gate(profile, mission):
            log.warning("roadmap.exam_closed", mission=mission_id[:12])
            return None
        # an exam is pitched at the band it opens, fixed when it was made
        fixed = kind in (CHECKPOINT, BREAKTHROUGH, FINAL) and mission.band is not None
        band = mission.band if fixed else await self.band_of(profile, mission.type)
        assert band is not None
        if not await self._repo.claim(mission_id, lesson_id):
            log.warning("roadmap.mission_taken", mission=mission_id[:12])
            return None
        await self._repo.set_stake(mission_id, kind, band, KIND_XP[kind])
        text = mission_text(mission, skill(mission.skill_id), band)
        return StartedMission(text, mission.type, band, kind, KIND_XP[kind], kind in EXAM_KINDS)

    async def find(self, profile_id: str, mission_id: str) -> Mission:
        """One of this learner's missions (NotFoundError when it is not theirs)."""
        return await self._own(profile_id, mission_id)

    async def mission_of(self, lesson: Lesson) -> Mission | None:
        return await self._repo.find_mission(lesson.mission_id) if lesson.mission_id else None

    # ---------- grading hooks ----------
    async def grade_context(self, lesson: Lesson, profile: Profile) -> GradeExtra:
        progress = await self._repo.find_progress(profile.id)
        skills = tuple((s.id, s.can_do_en) for s in open_skills(profile.cefr, progress))
        mission = await self.mission_of(lesson)
        if mission is None or mission.lesson_id != lesson.id:
            return GradeExtra(skills=skills)  # a mission is only judged in the lesson it ran in
        return GradeExtra(
            mission_text(mission, skill(mission.skill_id), mission.band),
            mission.type,
            skills,
            band=mission.band,
            kind=mission_kind(mission.type, mission.kind),
            stake=mission.xp,
            target_skill=mission.target_skill,
            retry=mission.tries > 0,  # read before this lesson's own failure is counted
        )

    async def after_grade(self, outcome: GradeOutcome) -> None:
        await self._close_mission(outcome)
        if outcome.ai is None:
            return
        progress = await self._repo.find_progress(outcome.profile.id)
        allowed = {s.id for s in open_skills(outcome.profile.cefr, progress)}
        now = self._now_iso()
        for rating in outcome.ai.skill_ratings:
            if rating.skill_id in allowed:
                new = update_mastery(progress.get(rating.skill_id, Progress()), rating.rating)
                await self._repo.save_progress(outcome.profile.id, rating.skill_id, new, now)
        await self._store_ideas(outcome, allowed, now)

    async def _close_mission(self, outcome: GradeOutcome) -> None:
        mission = await self.mission_of(outcome.lesson)
        if mission is None or mission.status != "active":
            return
        judged = outcome.mission.result if outcome.mission else None
        status: MissionStatus
        if judged is not None and mission.kind in EXAM_KINDS:
            status = _exam_status(mission.kind, outcome)
        elif judged is not None and judged.void:
            status = "suggested"  # Emma did not get through the rounds: not a try
        elif judged is not None and judged.abandoned:
            status = "suggested"  # stopped before it could be judged: it can be tried again
            if not is_slip(judged, outcome.lesson.duration_s, outcome.metrics.learner_turns):
                await self._repo.add_try(mission.id)  # given up once: giving up again is free
        elif outcome.ai is None and not is_scored(mission.type):
            return  # a conversation not graded yet: decide when it is
        elif judged is not None:
            status = "done" if judged.passed else "failed"
            if not judged.passed:  # failed before: a later failure costs nothing more
                await self._repo.add_try(mission.id)
        else:  # a mission from before missions had a band
            status = "failed" if outcome.ai and outcome.ai.mission_done is False else "done"
        await self._repo.set_status(mission.id, status)

    async def _store_ideas(self, outcome: GradeOutcome, allowed: set[str], now: str) -> None:
        assert outcome.ai is not None
        for idea in outcome.ai.next_topics:
            if not idea.title_en.strip() or not idea.title_vi.strip():
                continue
            await self._repo.add_mission(
                Mission(
                    id=self._make_id(),
                    profile_id=outcome.profile.id,
                    type=idea.type if idea.type in MISSION_TYPES else "free_talk",
                    title_en=idea.title_en,
                    title_vi=idea.title_vi,
                    created_at=now,
                    skill_id=idea.skill_id if idea.skill_id in allowed else "",
                    brief_en=idea.brief_en,
                    why_vi=idea.why_vi,
                    source=idea.source,
                )
            )
        await self._repo.trim_suggested(outcome.profile.id, MAX_SUGGESTED)

    async def _own(self, profile_id: str, mission_id: str) -> Mission:
        mission = await self._repo.find_mission(mission_id)
        if mission is None or mission.profile_id != profile_id:
            raise NotFoundError(f"mission {mission_id[:12]}")
        return mission
