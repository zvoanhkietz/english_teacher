"""XP, levels, streaks and penalties (pure). Strict for every profile, but never cruel:

- each level has its own XP bar; a penalty empties it at most to 0 and never drops a level;
- in one lesson the rewards are added before the penalties are taken;
- a missed day costs XP once, when the app is opened, for at most three days in a row, and
  always the same share of the bar (10%), so it is as strict at level 20 as at level 1;
- in a scored challenge the challenge's own points are the reward; hints already cost points
  there, so they cost no XP on top.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

# level size: level n needs 100 + 40 * (n - 1) XP, at most 500
XP_BASE = 100
XP_STEP = 40
XP_MAX = 500

# a lesson that counts (for the streak and the "lesson done" reward)
QUALIFIED_MIN_SECONDS = 180.0
QUALIFIED_MIN_TURNS = 5

# rewards
XP_LESSON_DONE = 20
SPOKEN_SECONDS_PER_XP = 10  # speaking is the point: +1 XP for every 10 s the learner speaks
SPOKEN_XP_CAP = 60  # ten minutes of the learner's own voice
SCORE_DIVISOR = 5  # + overall score / 5
XP_MISSION_DONE = 30
XP_STREAK_PER_DAY = 5
STREAK_BONUS_CAP_DAYS = 7
XP_FIRST_OF_DAY = 10
CHALLENGE_DIVISOR = 4  # + challenge score / 4
CHALLENGE_MIN_ROUNDS = 3  # a challenge of 3 rounds counts as a real lesson, even if short

# penalties (each kind has a cap per lesson)
XP_HINT = -3
HINT_CAP = -15
XP_VI_TURN = -2
VI_TURN_CAP = -10
XP_OLD_MISTAKE = -5
OLD_MISTAKE_CAP = -15
XP_ABANDONED = -10  # a lesson stopped before it counted
XP_MISSION_FAILED = -10
MISSED_DAY_SHARE = 0.10  # of the current level's bar
XP_MISSED_DAY_MIN = 10
MISSED_DAYS_CAP = 3


@dataclass(frozen=True, slots=True)
class XpChange:
    reason: str  # a stable key; the UI shows a Vietnamese text for it
    delta: int
    detail: str = ""  # e.g. "3 lần" for the UI


@dataclass(frozen=True, slots=True)
class AppliedXp:
    change: XpChange
    applied: int  # what really moved (a penalty stops at 0)
    level_after: int
    xp_after: int


@dataclass(frozen=True, slots=True)
class GameState:
    level: int = 1
    xp: int = 0
    streak: int = 0
    best_streak: int = 0
    last_active: date | None = None  # last day with a lesson that counted
    missed_penalized: int = 0  # missed days already charged since last_active


@dataclass(frozen=True, slots=True)
class LessonFacts:
    """What the game needs to know about one finished lesson."""

    duration_s: float
    learner_turns: int
    learner_seconds: float
    overall: int | None
    hints: int
    vi_turns: int
    old_mistakes: int
    mission_done: bool | None  # None: no mission, or not decided
    challenge_score: int | None = None  # scored challenges: 0..100
    challenge_rounds: int = 0
    hints_in_game: bool = False  # hints are part of the challenge (vocabulary guessing)


def xp_needed(level: int) -> int:
    return min(XP_MAX, XP_BASE + XP_STEP * (max(1, level) - 1))


def qualified(f: LessonFacts) -> bool:
    long_enough = f.duration_s >= QUALIFIED_MIN_SECONDS and f.learner_turns >= QUALIFIED_MIN_TURNS
    return long_enough or f.challenge_rounds >= CHALLENGE_MIN_ROUNDS


def missed_day_xp(level: int) -> int:
    return -max(XP_MISSED_DAY_MIN, round(MISSED_DAY_SHARE * xp_needed(level)))


def apply_xp(level: int, xp: int, delta: int) -> tuple[int, int, int]:
    """Returns (level, xp, applied). Gains carry over into new levels; losses stop at 0."""
    if delta < 0:
        new_xp = max(0, xp + delta)
        return level, new_xp, new_xp - xp
    xp += delta
    while xp >= xp_needed(level):
        xp -= xp_needed(level)
        level += 1
    return level, xp, delta


def _capped(count: int, each: int, cap: int) -> int:
    return max(cap, count * each)


def lesson_changes(f: LessonFacts, first_of_day: bool, streak: int) -> tuple[XpChange, ...]:
    """Rewards first, then penalties. `streak` is the streak after this lesson."""
    if not qualified(f):
        return (XpChange("abandoned", XP_ABANDONED),)
    gains = [XpChange("lesson_done", XP_LESSON_DONE)]
    spoken = min(SPOKEN_XP_CAP, int(f.learner_seconds // SPOKEN_SECONDS_PER_XP))
    if spoken:
        minutes = f"{f.learner_seconds / 60:.1f}".replace(".", ",")
        gains.append(XpChange("spoken_minutes", spoken, minutes))
    if f.overall:
        gains.append(XpChange("score", round(f.overall / SCORE_DIVISOR), f"{f.overall}"))
    if f.challenge_score is not None:
        bonus = round(f.challenge_score / CHALLENGE_DIVISOR)
        gains.append(XpChange("challenge", bonus, f"{f.challenge_score}"))
    if f.mission_done is True:
        gains.append(XpChange("mission_done", XP_MISSION_DONE))
    if first_of_day:
        gains.append(XpChange("first_of_day", XP_FIRST_OF_DAY))
    if first_of_day and streak >= 2:
        bonus = XP_STREAK_PER_DAY * min(streak, STREAK_BONUS_CAP_DAYS)
        gains.append(XpChange("streak", bonus, f"{streak}"))
    losses = []
    if f.hints and not f.hints_in_game:
        losses.append(XpChange("hints", _capped(f.hints, XP_HINT, HINT_CAP), f"{f.hints}"))
    if f.vi_turns:
        losses.append(
            XpChange("vi_turns", _capped(f.vi_turns, XP_VI_TURN, VI_TURN_CAP), f"{f.vi_turns}")
        )
    if f.old_mistakes:
        delta = _capped(f.old_mistakes, XP_OLD_MISTAKE, OLD_MISTAKE_CAP)
        losses.append(XpChange("old_mistakes", delta, f"{f.old_mistakes}"))
    if f.mission_done is False:
        losses.append(XpChange("mission_failed", XP_MISSION_FAILED))
    return (*gains, *losses)


def apply_changes(
    state: GameState, changes: tuple[XpChange, ...]
) -> tuple[GameState, tuple[AppliedXp, ...], tuple[int, ...]]:
    """Apply in order. Returns the new state, what each change did, and levels reached."""
    level, xp = state.level, state.xp
    done: list[AppliedXp] = []
    reached: list[int] = []
    for change in changes:
        before = level
        level, xp, applied = apply_xp(level, xp, change.delta)
        reached.extend(range(before + 1, level + 1))
        done.append(AppliedXp(change, applied, level, xp))
    return replace(state, level=level, xp=xp), tuple(done), tuple(reached)


def after_lesson_day(state: GameState, today: date) -> tuple[GameState, bool]:
    """A qualified lesson on `today`: update the streak. Returns (state, first lesson of the day).
    A lesson graded late, from a day before the last active one, changes nothing."""
    if state.last_active is not None and today <= state.last_active:
        return state, False
    gap = (today - state.last_active).days if state.last_active else None
    streak = state.streak + 1 if gap == 1 else 1
    new = replace(
        state,
        streak=streak,
        best_streak=max(state.best_streak, streak),
        last_active=today,
        missed_penalized=0,
    )
    return new, True


def missed_days(state: GameState, today: date, latest_lesson: date | None = None) -> int:
    """Whole days without a counted lesson between the last one and today. `latest_lesson` is
    the newest qualifying lesson on record, graded or not (grading may still be running)."""
    days = [d for d in (state.last_active, latest_lesson) if d is not None]
    if not days:
        return 0
    return max(0, (today - max(days)).days - 1)


def checkin(
    state: GameState, today: date, latest_lesson: date | None = None
) -> tuple[GameState, tuple[XpChange, ...]]:
    """Opening the app: charge missed days not charged yet (at most three), reset the streak."""
    missed = missed_days(state, today, latest_lesson)
    if missed == 0:
        return state, ()
    chargeable = min(missed, MISSED_DAYS_CAP)
    charge = chargeable - state.missed_penalized
    new = replace(state, streak=0, missed_penalized=max(state.missed_penalized, chargeable))
    if charge <= 0:
        return new, ()
    cost = missed_day_xp(state.level)
    return new, tuple(XpChange("missed_day", cost) for _ in range(charge))
