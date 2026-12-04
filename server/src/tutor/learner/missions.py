"""Lesson missions (what a lesson practises) and how the home screen picks three (pure)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tutor.learner.criteria import describe_for_teacher
from tutor.learner.curriculum import Skill, StarterTopic

MissionStatus = Literal["suggested", "active", "done", "failed", "skipped"]
MissionSource = Literal["roadmap", "review", "interest", "starter", "practice", "exam"]
EXAM_KINDS = ("checkpoint", "placement", "final", "breakthrough")  # learner/checkpoint.py
SUGGESTIONS = 3
# A mission that was not passed may be played again on its day, as often as the learner likes
# (decided 2026-12-03, changed the same evening: "làm nhiệm vụ không giới hạn số lần"). Only the
# first failure costs XP (learner/effort.py), a pass still pays the mission once, and time is
# what is limited (learner/mission_time.py).
MAX_SUGGESTED = 12  # unused suggestions kept per profile
SOURCE_ORDER: tuple[str, ...] = ("roadmap", "review", "interest")

TYPE_HOW: dict[str, str] = {
    "free_talk": "a natural conversation on this topic",
    "role_play": "a role-play: say the roles in one sentence, then stay in your role",
    "listen_story": (
        "a listening task: tell the story in one turn, then ask the comprehension questions, "
        "one per turn"
    ),
    "shadowing": "shadowing: say one sentence, the learner repeats it; harder each time",
    "vocab_guess": "a word game: define one English word at a time, the learner guesses it",
    "quick_fire": "quick questions: short questions, one per turn, at a brisk pace",
    "story_build": (
        "story building: paint a vivid scene in 2-3 sentences, the learner tells what happens "
        "next; each time add a small twist"
    ),
    "clarify": (
        "clarifying: say something vague on purpose, the learner must ask a question to make "
        "it clear"
    ),
}


@dataclass(frozen=True, slots=True)
class Mission:
    id: str
    profile_id: str
    type: str
    title_en: str
    title_vi: str
    created_at: str
    skill_id: str = ""
    brief_en: str = ""
    why_vi: str = ""
    source: MissionSource = "starter"
    status: MissionStatus = "suggested"
    lesson_id: str | None = None
    kind: str = ""  # how big it is (learner/effort.py KIND_XP); "" until it is started
    band: int | None = None  # the band it was pitched at, fixed when it starts
    xp: int = 0  # what it pays when passed, fixed when it starts
    due_on: str | None = None  # one of the three missions of that day (ISO date)
    slot: int | None = None  # its place among the day's missions (0, 1, 2)
    target_skill: str = ""  # the competency it trains (learner/competency.py SKILLS)
    tries: int = 0  # how often it was played and judged "not passed"


def can_retry(mission: Mission) -> bool:
    """Failed: it may be started again. Never an exam (those have their own waits,
    learner/checkpoint.py)."""
    return (
        mission.status == "failed"
        and mission.kind not in EXAM_KINDS
        and mission.source != "exam"
        and mission.tries > 0
    )


def mission_text(mission: Mission, skill: Skill | None, band: int | None = None) -> str:
    """The `mission:` line of the first <ctx>: what this lesson is about, for Emma. With a
    `band`, the numbers this learner's level asks for (how many rounds, how long) come along."""
    kind = mission.type if mission.type in TYPE_HOW else "free_talk"
    if mission.kind in ("placement", "final"):
        return f"EXAM. {mission.title_en}. {mission.brief_en}"
    parts = [f"{mission.title_en} ({kind}: {TYPE_HOW[kind]})."]
    if mission.kind in EXAM_KINDS:
        parts.insert(0, "EXAM.")
    if band is not None:
        parts.append(f"For this learner: {describe_for_teacher(kind, band)}")
    if mission.brief_en:
        parts.append(mission.brief_en)
    if skill is not None:
        parts.append(f"Goal: the learner {skill.can_do_en}.")
    return " ".join(parts)


def from_starter(topic: StarterTopic, mission_id: str, profile_id: str, created_at: str) -> Mission:
    return Mission(
        id=mission_id,
        profile_id=profile_id,
        type=topic.type,
        title_en=topic.title_en,
        title_vi=topic.title_vi,
        created_at=created_at,
        skill_id=topic.skill_id,
        brief_en=topic.brief_en,
        why_vi=topic.why_vi,
        source="starter",
    )


# the kind of mission that trains each competency (learner/competency.py SKILLS)
SKILL_DRILL: dict[str, str] = {
    "listening": "listen_story",
    "fluency": "story_build",
    "grammar": "quick_fire",
    "pronunciation": "shadowing",
    "vocabulary": "vocab_guess",
    "interaction": "clarify",
}
FIRST_FOCUS = "pronunciation"  # nothing measured yet: reading aloud is where everyone can start
# A beginner cannot yet ask "Where exactly?" about a vague sentence (two A1 lessons of a child,
# 2026-12-03/04: every question had to be given to her). At A1, interaction is trained by
# simply talking.
LOW_BAND = 0
LOW_BAND_DRILL: dict[str, str] = {"interaction": "free_talk"}


@dataclass(frozen=True, slots=True)
class DailyHints:
    """What the day's three missions are built around."""

    focus_skill: str | None = None  # the weakest skill, or one that is sinking
    sinking: bool = False  # it is sinking: the first mission is a short review of it
    review: tuple[str, str] | None = None  # ("words" | "mistakes", brief for Emma)


def drill_for(
    skill_name: str | None, candidates: tuple[Skill, ...], band: int = LOW_BAND + 1
) -> tuple[str, Skill | None]:
    """The mission type that trains this competency at the learner's `band` in it, and a
    roadmap station to do it on (one that allows the type if there is one)."""
    focus = skill_name or FIRST_FOCUS
    kind = SKILL_DRILL.get(focus, SKILL_DRILL[FIRST_FOCUS])
    if band <= LOW_BAND:
        kind = LOW_BAND_DRILL.get(focus, kind)
    fitting = next((s for s in candidates if kind in s.mission_types), None)
    return kind, fitting or (candidates[0] if candidates else None)


def station_type(station: Skill, avoid: str) -> str:
    """A mission type the station allows, different from the first mission's when possible."""
    return next((t for t in station.mission_types if t != avoid), station.mission_types[0])


def pick_suggestions(candidates: tuple[Mission, ...], n: int = SUGGESTIONS) -> tuple[Mission, ...]:
    """One from the roadmap, one reviewing mistakes, one from their life; newest first within a
    source; the rest filled with other ideas, avoiding the same mission type twice when possible."""
    chosen: list[Mission] = []
    for source in SOURCE_ORDER:
        pick = next((m for m in candidates if m.source == source and m not in chosen), None)
        if pick is not None:
            chosen.append(pick)
    rest = [m for m in candidates if m not in chosen]
    rest.sort(key=lambda m: m.type in {c.type for c in chosen})
    chosen.extend(rest)
    return tuple(chosen[:n])
