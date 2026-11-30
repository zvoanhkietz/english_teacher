"""Lesson missions (what a lesson practises) and how the home screen picks three (pure)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tutor.learner.curriculum import Skill, StarterTopic

MissionStatus = Literal["suggested", "active", "done", "failed", "skipped"]
MissionSource = Literal["roadmap", "review", "interest", "starter", "practice"]
SUGGESTIONS = 3
MAX_SUGGESTED = 12  # unused suggestions kept per profile
SOURCE_ORDER: tuple[str, ...] = ("roadmap", "review", "interest")

TYPE_HOW: dict[str, str] = {
    "free_talk": "a natural conversation on this topic",
    "role_play": "a role-play: say the roles in one sentence, then stay in your role",
    "listen_story": (
        "a listening task: tell the story (60-90 seconds), then ask 3 comprehension questions, "
        "one per turn"
    ),
    "shadowing": (
        "shadowing: say one sentence, the learner repeats it; 6-8 sentences, harder each time"
    ),
    "vocab_guess": (
        "a word game: define one English word at a time, the learner guesses it; up to 5 hints"
    ),
    "quick_fire": "quick questions: 8-10 short questions, one per turn, at a brisk pace",
    "story_build": (
        "story building: paint a vivid scene in 2-3 sentences, the learner tells what happens "
        "next; 4-5 parts, each time add a small twist"
    ),
    "clarify": (
        "clarifying: say something vague on purpose, the learner must ask a question to make "
        "it clear; 6-8 rounds"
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


def mission_text(mission: Mission, skill: Skill | None) -> str:
    """The `mission:` line of the first <ctx>: what this lesson is about, for Emma."""
    kind = mission.type if mission.type in TYPE_HOW else "free_talk"
    parts = [f"{mission.title_en} ({kind}: {TYPE_HOW[kind]})."]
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
