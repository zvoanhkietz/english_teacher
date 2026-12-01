"""Effort (pure): XP and the effort level. What the learner did, never what they can do
(that is learner/competency.py, and the two books never mix).

- XP comes from missions that were passed. Talking without a mission earns a little, with a
  daily cap, so sitting through lessons does not level anyone up.
- a mission pays the same XP at every band while its demands grow (learner/criteria.py): the
  better you are, the harder the same XP is to earn.
- each effort level needs 12% more XP than the one before, without a ceiling.
- XP is really lost: a failed mission costs 30% of what it would have paid, an abandoned one
  50%, a week short of the commitment 40 for each missing day plus 100. Losses can cost levels,
  down to the last milestone (every fifth level), never further.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta

from tutor.learner.criteria import MissionResult

# level n needs 150 * 1.12^(n-1) XP, rounded to tens: 150, 170, 190, 210, 240 ... 420 at 10
XP_LEVEL_BASE = 150
XP_LEVEL_GROWTH = 1.12
MILESTONE_EVERY = 5  # levels 5, 10, 15 ... are kept whatever is lost

# what a passed mission pays, by how big it is
KIND_XP = {
    "drill": 40,  # one skill, 5-8 minutes
    "standard": 70,  # a roadmap station, 10-15 minutes
    "long": 100,  # role play, 15-20 minutes
    "maintenance": 40,  # a short review of a skill that is sinking
    "placement": 100,
    "checkpoint": 400,
    "final": 400,  # the course's final exam
}
TYPE_KIND = {
    "shadowing": "drill",
    "vocab_guess": "drill",
    "quick_fire": "drill",
    "clarify": "drill",
    "free_talk": "standard",
    "listen_story": "standard",
    "story_build": "standard",
    "role_play": "long",
}
EXCELLENT_FACTOR = 1.25
REDUCED_FACTOR = 0.5  # a listening mission with the transcript open
REPEAT_FROM = 3  # the third mission of the same type in a day ...
REPEAT_FACTOR = 0.5  # ... pays half: grinding the easiest kind is not the way up
DAILY_SET_XP = 30  # all three of the day's missions passed
DAILY_SET_SIZE = 3
WEEKLY_QUEST_XP = 200

FREE_SECONDS_PER_XP = 20  # talking without a mission: 1 XP for 20 s of the learner's speech
FREE_DAILY_CAP = 30

FAILED_SHARE = 0.3
ABANDONED_SHARE = 0.5
MISSED_DAY_XP = 40  # for each committed day of the week that had no lesson
WEEKLY_MISSED_XP = 100
CHECKPOINT_FAILED_XP = 100
SLIP_SECONDS = 30.0  # a mission closed this soon with nothing said was a slip, not a try

# a lesson without a mission that still counts as a day of practice (for the streak)
QUALIFIED_MIN_SECONDS = 180.0
QUALIFIED_MIN_TURNS = 5

DEFAULT_COMMIT_DAYS = 5
MIN_COMMIT_DAYS, MAX_COMMIT_DAYS = 3, 7
QUEST_MISSIONS_PER_DAY = 2  # passed missions the weekly quest asks for, per committed day
QUEST_MINUTES_PER_DAY = 4  # minutes of the learner's own speech, per committed day


@dataclass(frozen=True, slots=True)
class XpChange:
    reason: str  # a stable key; the UI shows a Vietnamese text for it
    delta: int
    detail: str = ""  # e.g. "78/65" for the UI


@dataclass(frozen=True, slots=True)
class AppliedXp:
    change: XpChange
    applied: int  # what really moved (a loss stops at the milestone)
    level_after: int
    xp_after: int


@dataclass(frozen=True, slots=True)
class GameState:
    level: int = 1
    xp: int = 0
    streak: int = 0
    best_streak: int = 0
    last_active: date | None = None  # last day with a lesson that counted
    total_xp: int = 0  # everything earned minus everything lost, since the start
    week_awarded: date | None = None  # Monday of the last week whose quest was paid
    week_settled: date | None = None  # Monday of the last week that was closed (paid or charged)


def xp_needed(level: int) -> int:
    raw = XP_LEVEL_BASE * XP_LEVEL_GROWTH ** (max(1, level) - 1)
    return int(round(raw / 10) * 10)


def milestone(level: int) -> int:
    """The level that cannot be lost any more once `level` was reached."""
    return max(1, (level // MILESTONE_EVERY) * MILESTONE_EVERY)


def apply_xp(level: int, xp: int, delta: int) -> tuple[int, int, int]:
    """Returns (level, xp, applied). Gains carry over into new levels. Losses can cost levels,
    but stop at the last milestone with an empty bar."""
    if delta >= 0:
        xp += delta
        while xp >= xp_needed(level):
            xp -= xp_needed(level)
            level += 1
        return level, xp, delta
    floor = milestone(level)
    left = -delta
    while left > xp and level > floor:
        left -= xp + 1  # empty this bar and step down into the top of the one below
        level -= 1
        xp = xp_needed(level) - 1
    taken = min(left, xp)
    return level, xp - taken, delta + (left - taken)


def apply_changes(
    state: GameState, changes: tuple[XpChange, ...]
) -> tuple[GameState, tuple[AppliedXp, ...], tuple[int, ...]]:
    """Apply in order. Returns the new state, what each change did, and levels reached."""
    level, xp, total = state.level, state.xp, state.total_xp
    done: list[AppliedXp] = []
    reached: list[int] = []
    for change in changes:
        before = level
        level, xp, applied = apply_xp(level, xp, change.delta)
        total += applied
        reached.extend(range(before + 1, level + 1))
        done.append(AppliedXp(change, applied, level, xp))
    return replace(state, level=level, xp=xp, total_xp=total), tuple(done), tuple(reached)


def mission_kind(mission_type: str | None, kind: str | None = None) -> str:
    return kind if kind in KIND_XP else TYPE_KIND.get(mission_type or "", "standard")


def is_slip(result: MissionResult, duration_s: float, learner_turns: int) -> bool:
    """A mission opened and closed at once with nothing said: a slip, not a try."""
    return result.abandoned and duration_s < SLIP_SECONDS and learner_turns == 0


def exam_changes(result: MissionResult, kind: str, stake: int) -> tuple[XpChange, ...]:
    """XP for an exam: a fixed prize, a fixed cost; a placement test only pays or is given up."""
    detail = f"{result.score}/{result.threshold}" if result.threshold else ""
    if kind == "placement":
        if result.passed:
            return (XpChange("placement_done", stake, detail),)
        if result.abandoned:
            return (XpChange("mission_abandoned", -round(stake * ABANDONED_SHARE), detail),)
        return ()
    name = "final" if kind == "final" else "checkpoint"
    if kind == "final" and result.abandoned:
        return ()  # not a try: nothing won or lost
    if result.passed:
        return (XpChange(f"{name}_passed", stake, detail),)
    return (XpChange(f"{name}_failed", -CHECKPOINT_FAILED_XP, detail),)


def mission_changes(
    result: MissionResult, stake: int, same_type_today: int = 0, kind: str = ""
) -> tuple[XpChange, ...]:
    """XP for one judged mission. `stake` is what it pays when passed; `same_type_today` how
    many missions of this type were already passed today."""
    if kind in ("checkpoint", "placement", "final"):
        return exam_changes(result, kind, stake)
    detail = f"{result.score}/{result.threshold}" if result.threshold else ""
    if result.abandoned:
        return (XpChange("mission_abandoned", -round(stake * ABANDONED_SHARE), detail),)
    if not result.passed:
        return (XpChange("mission_failed", -round(stake * FAILED_SHARE), detail),)
    factor = EXCELLENT_FACTOR if result.excellent else 1.0
    if result.reduced:
        factor *= REDUCED_FACTOR
    if same_type_today + 1 >= REPEAT_FROM:
        factor *= REPEAT_FACTOR
    reason = "mission_excellent" if result.excellent else "mission_done"
    return (XpChange(reason, round(stake * factor), detail),)


def free_practice(spoken_s: float, earned_today: int) -> tuple[XpChange, ...]:
    """Talking without a mission: a little XP for the learner's own speech, capped per day."""
    earned = min(int(spoken_s // FREE_SECONDS_PER_XP), max(0, FREE_DAILY_CAP - earned_today))
    if earned <= 0:
        return ()
    minutes = f"{spoken_s / 60:.1f}".replace(".", ",")
    return (XpChange("free_practice", earned, minutes),)


def daily_set_bonus(passed_today: int, already_paid: bool) -> tuple[XpChange, ...]:
    if already_paid or passed_today < DAILY_SET_SIZE:
        return ()
    return (XpChange("daily_set", DAILY_SET_XP),)


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


@dataclass(frozen=True, slots=True)
class WeekFacts:
    """One week (Monday to Sunday) of a learner."""

    active_days: int = 0
    missions_passed: int = 0
    spoken_s: float = 0.0


@dataclass(frozen=True, slots=True)
class QuestView:
    days: tuple[int, int]  # (done, needed)
    missions: tuple[int, int]
    minutes: tuple[int, int]
    done: bool


def clamp_commit_days(days: int | None) -> int:
    return max(MIN_COMMIT_DAYS, min(MAX_COMMIT_DAYS, days or DEFAULT_COMMIT_DAYS))


def quest_view(facts: WeekFacts, commit_days: int) -> QuestView:
    days = clamp_commit_days(commit_days)
    need = (days, days * QUEST_MISSIONS_PER_DAY, days * QUEST_MINUTES_PER_DAY)
    have = (facts.active_days, facts.missions_passed, int(facts.spoken_s // 60))
    done = all(h >= n for h, n in zip(have, need, strict=True))
    return QuestView((have[0], need[0]), (have[1], need[1]), (have[2], need[2]), done)


def quest_reward(
    state: GameState, facts: WeekFacts, commit_days: int, today: date
) -> tuple[GameState, tuple[XpChange, ...]]:
    """During the week: pay the quest once, as soon as it is complete."""
    monday = week_start(today)
    if state.week_awarded == monday or not quest_view(facts, commit_days).done:
        return state, ()
    return replace(state, week_awarded=monday), (XpChange("weekly_quest", WEEKLY_QUEST_XP),)


def settle_week(
    state: GameState, last_week: WeekFacts, commit_days: int, today: date, joined: date
) -> tuple[GameState, tuple[XpChange, ...]]:
    """On opening the app: close last week once. A week that fell short of the commitment costs
    40 XP for each missing day and 100 for the quest. The week the learner joined in is free."""
    monday = week_start(today)
    previous = monday - timedelta(days=7)
    if state.week_settled is not None and state.week_settled >= previous:
        return state, ()
    settled = replace(state, week_settled=previous)
    if joined > previous or state.week_awarded == previous:
        return settled, ()
    days = clamp_commit_days(commit_days)
    missing = max(0, days - last_week.active_days)
    changes = []
    if missing:
        changes.append(XpChange("missed_days", -MISSED_DAY_XP * missing, f"{missing}"))
    changes.append(XpChange("weekly_missed", -WEEKLY_MISSED_XP))
    return replace(settled, streak=0 if missing else state.streak), tuple(changes)


def after_lesson_day(state: GameState, today: date) -> tuple[GameState, bool]:
    """A lesson that counted on `today`: update the streak. Returns (state, first of the day).
    A lesson graded late, from a day before the last active one, changes nothing."""
    if state.last_active is not None and today <= state.last_active:
        return state, False
    gap = (today - state.last_active).days if state.last_active else None
    streak = state.streak + 1 if gap == 1 else 1
    return (
        replace(
            state, streak=streak, best_streak=max(state.best_streak, streak), last_active=today
        ),
        True,
    )


def migrate_level(total_xp: int) -> tuple[int, int]:
    """The level and bar a lifetime total of XP gives on this curve (for XP earned under the
    old rules)."""
    level, xp, _ = apply_xp(1, 0, max(0, total_xp))
    return level, xp
