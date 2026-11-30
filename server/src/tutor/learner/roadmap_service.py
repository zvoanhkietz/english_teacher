"""Roadmap, topic suggestions and lesson missions for each learner.

Claude only proposes topics (in the grading call); the skill framework is fixed. Anything Claude
returns is checked against the framework before it is stored.
"""

from __future__ import annotations

from collections.abc import Callable

import structlog

from tutor.errors import NotFoundError, ValidationFailed
from tutor.learner.curriculum import MISSION_TYPES, skill, starters
from tutor.learner.grading import GradeExtra, GradeOutcome
from tutor.learner.missions import (
    MAX_SUGGESTED,
    SUGGESTIONS,
    Mission,
    MissionStatus,
    from_starter,
    mission_text,
    pick_suggestions,
)
from tutor.learner.models import Lesson, Profile
from tutor.learner.roadmap import (
    Progress,
    RoadmapView,
    open_skills,
    roadmap_view,
    update_mastery,
)
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository

log = structlog.get_logger(__name__)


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

    # ---------- reading ----------
    async def roadmap(self, profile: Profile) -> RoadmapView:
        return roadmap_view(profile.cefr, await self._repo.find_progress(profile.id))

    async def suggestions(self, profile: Profile) -> tuple[Mission, ...]:
        """Three topics for the home screen; starter topics fill in until the grader has ideas."""
        picks = pick_suggestions(await self._repo.find_suggested(profile.id))
        if len(picks) >= SUGGESTIONS:
            return picks
        known = {m.title_en for m in picks}
        now = self._now_iso()  # one batch: they keep their order
        for topic in starters(profile.cefr or "A1", profile.kind):
            if topic.title_en not in known and len(known) < SUGGESTIONS:
                known.add(topic.title_en)
                mission = from_starter(topic, self._make_id(), profile.id, now)
                await self._repo.add_mission(mission)
        return pick_suggestions(await self._repo.find_suggested(profile.id))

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
        self, profile_id: str, mission_id: str, lesson_id: str
    ) -> tuple[str, str] | None:
        """A lesson starts with this mission: returns (text Emma gets in <ctx>, mission type)."""
        mission = await self._repo.find_mission(mission_id)
        if mission is None or mission.profile_id != profile_id:
            log.warning("roadmap.unknown_mission", mission=mission_id[:12])
            return None
        if mission.status != "suggested":  # done or in use: never rewarded twice
            log.warning("roadmap.mission_not_open", mission=mission_id[:12], status=mission.status)
            return None
        await self._repo.set_status(mission_id, "active", lesson_id)
        return mission_text(mission, skill(mission.skill_id)), mission.type

    async def mission_of(self, lesson: Lesson) -> Mission | None:
        return await self._repo.find_mission(lesson.mission_id) if lesson.mission_id else None

    # ---------- grading hooks ----------
    async def grade_context(self, lesson: Lesson, profile: Profile) -> GradeExtra:
        progress = await self._repo.find_progress(profile.id)
        skills = tuple((s.id, s.can_do_en) for s in open_skills(profile.cefr, progress))
        mission = await self.mission_of(lesson)
        if mission is None:
            return GradeExtra(skills=skills)
        return GradeExtra(mission_text(mission, skill(mission.skill_id)), mission.type, skills)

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
        status: MissionStatus
        if outcome.challenge is not None and outcome.challenge.rounds > 0:
            status = "done" if outcome.challenge.passed else "failed"
        elif outcome.status == "skipped":
            status = "suggested"  # too short to tell: offer it again
        elif outcome.ai is None:
            return  # not graded yet: decide when it is
        else:
            status = "failed" if outcome.ai.mission_done is False else "done"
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
