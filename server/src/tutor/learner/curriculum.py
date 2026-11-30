"""Look-ups on the fixed roadmap (pure)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tutor.learner.curriculum_data import SKILL_ROWS, STARTER_ROWS

LEVELS: tuple[str, ...] = ("A1", "A2", "B1", "B2")
MISSION_TYPES: tuple[str, ...] = (
    "free_talk",
    "role_play",
    "listen_story",
    "shadowing",
    "vocab_guess",
    "quick_fire",
    "story_build",
    "clarify",
)
Strand = Literal["speak", "listen"]


@dataclass(frozen=True, slots=True)
class Skill:
    id: str
    level: str
    strand: Strand
    can_do_en: str
    title_vi: str
    mission_types: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StarterTopic:
    type: str
    skill_id: str
    title_en: str
    title_vi: str
    brief_en: str
    why_vi: str


SKILLS: tuple[Skill, ...] = tuple(
    Skill(sid, sid[:2].upper(), strand, can, title, types)  # type: ignore[arg-type]
    for sid, strand, can, title, types in SKILL_ROWS
)
_BY_ID = {s.id: s for s in SKILLS}


def skill(skill_id: str) -> Skill | None:
    return _BY_ID.get(skill_id)


def skills_for(level: str) -> tuple[Skill, ...]:
    return tuple(s for s in SKILLS if s.level == level)


def level_of(cefr: str | None) -> str:
    """The roadmap level for a CEFR level (C1/C2 learners work on B2; unknown starts at A1)."""
    if cefr in LEVELS:
        return str(cefr)
    return "B2" if cefr in ("C1", "C2") else "A1"


def next_level(level: str) -> str | None:
    i = LEVELS.index(level) if level in LEVELS else -1
    return LEVELS[i + 1] if 0 <= i < len(LEVELS) - 1 else None


def starters(level: str, kind: str) -> tuple[StarterTopic, ...]:
    rows = STARTER_ROWS.get((level_of(level), "child" if kind == "child" else "adult"), ())
    return tuple(StarterTopic(*row) for row in rows)
