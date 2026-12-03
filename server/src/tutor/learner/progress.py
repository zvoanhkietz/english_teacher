"""The learner's last days at a glance (pure): the XP won and lost on each day, and where their
overall level stood at the end of it. Effort and ability side by side, never as one number: the
home page draws them as two charts over the same days."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from tutor.learner import competency as cp

PROGRESS_DAYS = 14
LEDGER_ON_HOME = 5  # the newest lines of the XP book shown on the home page


@dataclass(frozen=True, slots=True)
class DayProgress:
    day: date
    gained: int  # XP won on that day
    lost: int  # XP lost on that day, as a positive number
    level: int | None  # overall level in points at the end of the day (None: not measured yet)


@dataclass(frozen=True, slots=True)
class AbilityStep:
    """One piece of evidence: where it left a skill."""

    skill: str
    ability: float
    at: str  # UTC ISO


def local_day(iso: str) -> date:
    return datetime.fromisoformat(iso).astimezone().date()


def window(today: date, days: int = PROGRESS_DAYS) -> tuple[date, ...]:
    """The days shown, oldest first, ending today."""
    return tuple(today - timedelta(days=n) for n in range(days - 1, -1, -1))


def xp_by_day(moves: Iterable[tuple[str, int]], days: tuple[date, ...]) -> dict[date, list[int]]:
    """`moves`: (when, XP applied). Returns [gained, lost] for each shown day."""
    out = {day: [0, 0] for day in days}
    for at, applied in moves:
        day = local_day(at)
        if day not in out or applied == 0:
            continue
        out[day][0 if applied > 0 else 1] += abs(applied)
    return out


def blended(abilities: Mapping[str, float]) -> float | None:
    """The overall level of these skills, as `competency.overall` blends measured skills: the
    weighted mean, held back by the weakest one."""
    known = {s: v for s, v in abilities.items() if s in cp.SKILLS}
    if not known:
        return None
    total = sum(cp.WEIGHTS[s] for s in known)
    mean = sum(value * cp.WEIGHTS[s] for s, value in known.items()) / total
    return min(mean, min(known.values()) + cp.OVERALL_SPREAD)


def level_by_day(steps: Iterable[AbilityStep], days: tuple[date, ...]) -> dict[date, int | None]:
    """Where the overall level stood at the end of each shown day, from every piece of evidence
    in the order it came (evidence from before the first shown day counts too)."""
    out: dict[date, int | None] = dict.fromkeys(days)
    abilities: dict[str, float] = {}
    pending = sorted(steps, key=lambda s: s.at)
    index = 0
    for day in days:
        while index < len(pending) and local_day(pending[index].at) <= day:
            abilities[pending[index].skill] = pending[index].ability
            index += 1
        level = blended(abilities)
        out[day] = None if level is None else cp.points(level)
    return out


def progress(
    moves: Iterable[tuple[str, int]],
    steps: Iterable[AbilityStep],
    today: date,
    level_now: int | None,
    days: int = PROGRESS_DAYS,
) -> tuple[DayProgress, ...]:
    """`level_now`: the level the home page shows today (it forgets with time and counts only
    skills measured for sure). None: nothing is measured yet, and no day gets a level; else it
    is today's point, so that the chart ends where the level card stands."""
    shown = window(today, days)
    xp = xp_by_day(moves, shown)
    levels = level_by_day(steps, shown) if level_now is not None else dict.fromkeys(shown)
    if level_now is not None:
        levels[today] = level_now
    return tuple(DayProgress(day, xp[day][0], xp[day][1], levels[day]) for day in shown)
