"""Skill mastery and which roadmap levels are open (pure).

Mastery (0..100) is a moving average of the grader's 1..5 ratings. A skill is mastered at 75+
with at least two ratings; 6 of 8 mastered skills open the next level. The learner's own CEFR
level and everything below it are open from the start.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tutor.learner.curriculum import LEVELS, Skill, level_of, next_level, skills_for

MASTERY_WEIGHT = 0.4  # how much one new rating moves the average
MASTERED_AT = 70.0  # two lessons rated 4 ("did it well") master a skill
MASTERED_MIN_RATINGS = 2
LEVEL_UNLOCK_SKILLS = 6

LevelState = Literal["locked", "open", "done"]


@dataclass(frozen=True, slots=True)
class Progress:
    mastery: float = 0.0
    ratings: int = 0


@dataclass(frozen=True, slots=True)
class SkillView:
    skill: Skill
    mastery: int
    ratings: int
    mastered: bool


@dataclass(frozen=True, slots=True)
class LevelView:
    level: str
    state: LevelState
    skills: tuple[SkillView, ...]
    mastered: int


@dataclass(frozen=True, slots=True)
class RoadmapView:
    current: str  # the level being worked on
    levels: tuple[LevelView, ...]


def rating_to_mastery(rating: int) -> float:
    """1 could not do it .. 3 managed with mistakes (60) .. 5 easily (100)."""
    return min(5, max(1, rating)) * 20.0


def update_mastery(old: Progress, rating: int) -> Progress:
    target = rating_to_mastery(rating)
    if old.ratings == 0:
        return Progress(round(target, 1), 1)
    value = old.mastery + MASTERY_WEIGHT * (target - old.mastery)
    return Progress(round(value, 1), old.ratings + 1)


def is_mastered(p: Progress) -> bool:
    return p.mastery >= MASTERED_AT and p.ratings >= MASTERED_MIN_RATINGS


def mastered_count(level: str, progress: dict[str, Progress]) -> int:
    return sum(1 for s in skills_for(level) if is_mastered(progress.get(s.id, Progress())))


def open_levels(cefr: str | None, progress: dict[str, Progress]) -> tuple[str, ...]:
    start = level_of(cefr)
    opened = list(LEVELS[: LEVELS.index(start) + 1])
    level: str | None = start
    while level is not None and mastered_count(level, progress) >= LEVEL_UNLOCK_SKILLS:
        level = next_level(level)
        if level is not None:
            opened.append(level)
    return tuple(opened)


def open_skills(cefr: str | None, progress: dict[str, Progress]) -> tuple[Skill, ...]:
    levels = open_levels(cefr, progress)
    return tuple(s for lv in levels for s in skills_for(lv))


def roadmap_view(cefr: str | None, progress: dict[str, Progress]) -> RoadmapView:
    """Levels below the learner's own CEFR level count as passed: their road starts there."""
    opened = open_levels(cefr, progress)
    start = LEVELS.index(level_of(cefr))
    views = []
    for level in LEVELS:
        skills = tuple(
            SkillView(
                s,
                round(progress.get(s.id, Progress()).mastery),
                progress.get(s.id, Progress()).ratings,
                is_mastered(progress.get(s.id, Progress())),
            )
            for s in skills_for(level)
        )
        done = sum(1 for v in skills if v.mastered)
        state: LevelState = "locked"
        if level in opened:
            passed = LEVELS.index(level) < start or done >= LEVEL_UNLOCK_SKILLS
            state = "done" if passed else "open"
        views.append(LevelView(level, state, skills, done))
    current = next((v.level for v in views if v.state == "open"), opened[-1])
    return RoadmapView(current, tuple(views))


def next_skill(view: RoadmapView) -> Skill | None:
    """The weakest skill of the level being worked on (speaking first on ties)."""
    level = next((lv for lv in view.levels if lv.level == view.current), None)
    if level is None:
        return None
    todo = [v for v in level.skills if not v.mastered]
    if not todo:
        return None
    todo.sort(key=lambda v: (v.mastery, v.skill.strand != "speak"))
    return todo[0].skill
