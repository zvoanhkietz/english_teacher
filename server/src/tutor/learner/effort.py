"""Effort (pure): XP fills the bar of the learner's band (their "realm"), in ten floors. What
the learner did, never what they can do (that is learner/competency.py).

- XP comes from missions that were passed. Talking without a mission earns a little.
- each band has its own bar: A1 4 400, A2 6 600, B1 8 800, B2 11 000, C1 13 200 XP, about a
  month to three months of steady practice. A full bar, with every skill far enough into the
  band, opens the breakthrough exam (learner/checkpoint.py) into the next band.
- a mission pays the same XP at every band while its demands grow (learner/criteria.py).
- a full bar keeps a reserve of up to 30% more: missions still pay while the skills catch up.
- no grinding: a day's XP counts in full up to 250, at half up to 400, then not at all. Lessons
  still count for the skills; only the bar stops.
- XP is really lost: a failed mission costs 30% of what it would have paid, an abandoned one
  50% (the first failure or giving up only: trying it again to get better costs nothing
  more). A mission played in full and just short of its pass mark is "completed": half the XP,
  once, and no loss; it still has to be passed to count. A week short of the commitment costs
  40 for each missing day plus 100, a failed breakthrough 30% of the bar. Losses lower the
  floor, never the band.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta

from tutor.learner.criteria import MissionResult

# the bar of each band (A1, A2, B1, B2, C1); C2 keeps C1's
REALM_XP = (4_400, 6_600, 8_800, 11_000, 13_200)
FLOORS = 10  # a bar is climbed level by level ("Flyer · Lv 6/10")
DAILY_FULL_XP = 250  # a day's XP counts in full up to here ...
DAILY_HALF_XP = 400  # ... at half up to here, then not at all
CAPPED_REASONS = ("mission_done", "mission_excellent", "mission_complete", "free_practice")
# what a mission costs once, however often it is tried again (see mission_changes `retry`)
MISSION_COSTS = ("mission_failed", "mission_abandoned")
BREAKTHROUGH_XP = 400  # a passed breakthrough starts the new bar with this
BREAKTHROUGH_FAIL_SHARE = 0.3  # of the bar, lost with a failed breakthrough
# A full bar keeps filling, this far past full: the skills take longer than the bar, and while
# the learner waits for them a mission must still pay. The reserve cushions a failed
# breakthrough and moves into the new bar with a passed one.
RESERVE_SHARE = 0.3

# what a passed mission pays, by how big it is
KIND_XP = {
    "drill": 40,  # one skill, 5-8 minutes
    "standard": 70,  # a roadmap station, 10-15 minutes
    "long": 100,  # role play, 15-20 minutes
    "maintenance": 40,  # a short review of a skill that is sinking
    "placement": 100,
    "checkpoint": 400,
    "breakthrough": 400,  # the exam into the next band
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
COMPLETE_FACTOR = 0.5  # played in full, just short of the pass mark (criteria.COMPLETE_MARGIN)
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
# A mission closed this soon with nothing said was a slip, not a try. Long enough for Emma to
# ask "are you ready?", ask once more and say goodbye to a learner who was not there (about
# 60 s, session/reducer.py); 30 s until 2026-12-03, when she did not yet close lessons herself.
SLIP_SECONDS = 120.0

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
    level: int = 1  # the floor of the bar, 1..10
    xp: int = 0  # XP into that floor
    realm: int | None = None  # the band whose bar is filled (0 = A1); None: not known yet
    streak: int = 0
    best_streak: int = 0
    last_active: date | None = None  # last day with a lesson that counted
    total_xp: int = 0  # everything earned minus everything lost, since the start
    week_awarded: date | None = None  # Monday of the last week whose quest was paid
    week_settled: date | None = None  # Monday of the last week that was closed (paid or charged)


def realm_xp(realm: int | None) -> int:
    """The whole bar of a band."""
    return REALM_XP[max(0, min(len(REALM_XP) - 1, realm or 0))]


def bar_cap(realm: int | None) -> int:
    """The most a band's bar holds: full, and the reserve on top of it."""
    return realm_xp(realm) + round(realm_xp(realm) * RESERVE_SHARE)


def xp_needed(realm: int | None) -> int:
    """One floor of the band's bar."""
    return realm_xp(realm) // FLOORS


def bar(level: int, xp: int, realm: int | None) -> int:
    """XP filled into the band's bar so far."""
    return (max(1, level) - 1) * xp_needed(realm) + xp


def floor_of(filled: int, realm: int | None) -> tuple[int, int]:
    """(floor, XP into it) for a filled bar; a full bar is the top floor, full, and the reserve
    is XP past the top floor's own."""
    need = xp_needed(realm)
    level = min(FLOORS, filled // need + 1)
    return level, filled - (level - 1) * need


def apply_xp(level: int, xp: int, delta: int, realm: int | None = 0) -> tuple[int, int, int]:
    """Returns (floor, XP into it, applied). The bar fills up to full and its reserve, no
    further; a loss empties it down to the first floor, never into the band below."""
    filled = bar(level, xp, realm)
    after = max(0, min(bar_cap(realm), filled + delta))
    new_level, new_xp = floor_of(after, realm)
    return new_level, new_xp, after - filled


def is_full(state: GameState) -> bool:
    return bar(state.level, state.xp, state.realm) >= realm_xp(state.realm)


def reserve(state: GameState) -> int:
    """XP held past a full bar."""
    return max(0, bar(state.level, state.xp, state.realm) - realm_xp(state.realm))


def apply_changes(
    state: GameState, changes: tuple[XpChange, ...]
) -> tuple[GameState, tuple[AppliedXp, ...], tuple[int, ...]]:
    """Apply in order. Returns the new state, what each change did, and floors reached."""
    level, xp, total = state.level, state.xp, state.total_xp
    done: list[AppliedXp] = []
    reached: list[int] = []
    for change in changes:
        before = level
        level, xp, applied = apply_xp(level, xp, change.delta, state.realm)
        total += applied
        reached.extend(range(before + 1, level + 1))
        done.append(AppliedXp(change, applied, level, xp))
    return replace(state, level=level, xp=xp, total_xp=total), tuple(done), tuple(reached)


def daily_cap(changes: tuple[XpChange, ...], earned_today: int) -> tuple[XpChange, ...]:
    """A day's mission and practice XP: in full up to 250, at half up to 400, then nothing.
    Losses and the day's and week's bonuses are never capped."""
    out: list[XpChange] = []
    earned = max(0, earned_today)
    for c in changes:
        if c.reason not in CAPPED_REASONS or c.delta <= 0:
            out.append(c)
            continue
        full = max(0, min(c.delta, DAILY_FULL_XP - earned))
        rest = c.delta - full
        half_room = max(0, DAILY_HALF_XP - max(earned, DAILY_FULL_XP))
        half = min(half_room, rest // 2)
        earned += full + half
        if full + half > 0:
            note = "" if full + half == c.delta else " · đủ XP hôm nay"
            out.append(replace(c, delta=full + half, detail=c.detail + note))
    return tuple(out)


def placed_in(state: GameState, realm: int) -> GameState:
    """A placement test found the learner higher than their bar: the bar moves up to that band,
    keeping the XP already in it. Never down."""
    if state.realm is not None and realm <= state.realm:
        return state
    level, xp = floor_of(min(bar(state.level, state.xp, state.realm), realm_xp(realm)), realm)
    return replace(state, realm=realm, level=level, xp=xp)


def breakthrough_passed(state: GameState) -> GameState:
    """Into the next band: a new, empty bar."""
    realm = min(len(REALM_XP), (state.realm or 0) + 1)
    return replace(state, realm=realm, level=1, xp=0)


def breakthrough_changes(result: MissionResult, realm: int | None) -> tuple[XpChange, ...]:
    """A breakthrough failed costs 30% of the bar; one passed is paid on the new bar (see
    `breakthrough_passed`), so it moves nothing here. An abandoned one (stopped half way, or too
    little measured to judge) was not a try: nothing won, nothing lost, still open."""
    detail = f"{result.score}/{result.threshold}" if result.threshold else ""
    if result.passed or result.abandoned:
        return ()
    return (
        XpChange("breakthrough_failed", -round(realm_xp(realm) * BREAKTHROUGH_FAIL_SHARE), detail),
    )


def mission_kind(mission_type: str | None, kind: str | None = None) -> str:
    return kind if kind in KIND_XP else TYPE_KIND.get(mission_type or "", "standard")


def is_slip(result: MissionResult, duration_s: float, learner_turns: int) -> bool:
    """A mission opened and closed at once with nothing said: a slip, not a try."""
    return result.abandoned and duration_s < SLIP_SECONDS and learner_turns == 0


def exam_changes(result: MissionResult, kind: str, stake: int) -> tuple[XpChange, ...]:
    """XP for an exam: a fixed prize, a fixed cost; a placement test only pays or is given up."""
    if result.void:
        return ()  # not a try (the connection dropped and never came back): nothing either way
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
    result: MissionResult,
    stake: int,
    same_type_today: int = 0,
    kind: str = "",
    retry: bool = False,
    completed_before: bool = False,
) -> tuple[XpChange, ...]:
    """XP for one judged mission. `stake` is what it pays when passed; `same_type_today` how
    many missions of this type were already passed today; `retry`: it was failed or given up
    before, and that was paid already; `completed_before`: its "completed" share was paid."""
    if kind in ("checkpoint", "placement", "final"):
        return exam_changes(result, kind, stake)
    detail = f"{result.score}/{result.threshold}" if result.threshold else ""
    if result.void:
        return ()  # Emma did not get through the rounds: not a try
    if result.abandoned:
        if retry:
            return ()  # like a failure: only the first one costs
        return (XpChange("mission_abandoned", -round(stake * ABANDONED_SHARE), detail),)
    if result.complete:
        if completed_before:
            return ()  # paid once; a later pass still pays the mission in full
        return (XpChange("mission_complete", round(stake * COMPLETE_FACTOR), detail),)
    if not result.passed:
        if retry:
            return ()  # practising it again: welcome, the first failure was the cost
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


def migrate_level(total_xp: int, realm: int | None = 0) -> tuple[int, int]:
    """The floor and XP that XP earned before the band bars gives on the band's bar."""
    return floor_of(max(0, min(realm_xp(realm), total_xp)), realm)
