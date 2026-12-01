"""What do the effort rules pay? Five kinds of learner, from A1, over a year.

Each band has its own XP bar (A1 4 400 ... C1 13 200). A day's XP counts in full up to 250,
at half up to 400, then not at all. The breakthrough is taken as passed the day the bar is
full (the skills are assumed ready: this only measures the effort side).

Uses the real rules (tutor.learner.effort), no database, no model:
    uv run --no-env-file python ../scripts/spikes/xp_sim.py   (from server/)
"""

from dataclasses import dataclass, replace
from datetime import date, timedelta

from tutor.learner.criteria import MissionResult
from tutor.learner.effort import (
    BREAKTHROUGH_XP,
    DAILY_HALF_XP,
    DAILY_SET_XP,
    KIND_XP,
    REALM_XP,
    WEEKLY_QUEST_XP,
    GameState,
    WeekFacts,
    XpChange,
    after_lesson_day,
    apply_changes,
    breakthrough_passed,
    daily_cap,
    daily_set_bonus,
    is_full,
    mission_changes,
    mission_kind,
    quest_reward,
    settle_week,
)

WEEKS = 52
START = date(2026, 11, 30)  # a Monday
BANDS = ("A1", "A2", "B1", "B2", "C1")
DAILY_SET = ("shadowing", "free_talk", "role_play")  # a drill, a talk, a role play
MINUTES = {"shadowing": 1.5, "quick_fire": 1.5, "free_talk": 4.0, "role_play": 6.0}
PASSED, FAILED = MissionResult(True, 80, 65), MissionResult(False, 50, 65)


@dataclass(frozen=True)
class Learner:
    name: str
    commit_days: int
    days: tuple[int, ...]  # days practised in each week, cycling
    missions: tuple[str, ...] = DAILY_SET  # what they do on a day of practice
    fail_every: int = 10  # every n-th mission is failed


LEARNERS = (
    Learner("Đều đặn 5 ngày/tuần", 5, (5,)),
    Learner("Chăm 7 ngày/tuần", 7, (7,)),
    Learner("Thất thường (5 rồi 1)", 5, (5, 1)),
    Learner("Cày bài luyện ngắn", 5, (5,), ("shadowing", "quick_fire") * 5),
    Learner("Cày giao tiếp 3 giờ/ngày", 7, (7,), ("free_talk", "role_play") * 6),
)


@dataclass(frozen=True)
class Run:
    state: GameState
    earned_today: int = 0
    cut: int = 0  # XP the daily cap did not count
    reached: tuple[tuple[str, int], ...] = ()  # (band, week it was reached)


def pay(run: Run, changes: tuple[XpChange, ...], week: int) -> Run:
    capped = daily_cap(changes, run.earned_today)
    asked = sum(c.delta for c in changes if c.delta > 0 and c.reason.startswith("mission"))
    kept = sum(c.delta for c in capped if c.delta > 0 and c.reason.startswith("mission"))
    state, applied, _ = apply_changes(run.state, capped)
    gained = sum(a.applied for a in applied if a.change.reason.startswith("mission"))
    run = replace(run, state=state, earned_today=run.earned_today + max(0, gained))
    run = replace(run, cut=run.cut + asked - kept)
    if is_full(run.state) and (run.state.realm or 0) < len(REALM_XP) - 1:
        moved = breakthrough_passed(run.state)
        moved, _, _ = apply_changes(moved, (XpChange("breakthrough_passed", BREAKTHROUGH_XP),))
        band = BANDS[moved.realm or 0]
        run = replace(run, state=moved, reached=(*run.reached, (band, week)))
    return run


def one_day(run: Run, learner: Learner, today: date, count: int, week: int) -> tuple[Run, int]:
    """One day of practice. Returns the run and the missions passed."""
    state, _ = after_lesson_day(run.state, today)
    run = replace(run, state=state, earned_today=0)
    by_type: dict[str, int] = {}
    passed = 0
    for i, kind in enumerate(learner.missions):
        failed = (count + i + 1) % learner.fail_every == 0
        stake = KIND_XP[mission_kind(kind)]
        result = FAILED if failed else PASSED
        run = pay(run, mission_changes(result, stake, by_type.get(kind, 0)), week)
        if not failed:
            passed += 1
            by_type[kind] = by_type.get(kind, 0) + 1
    whole = passed >= len(DAILY_SET)
    return pay(run, daily_set_bonus(passed if whole else 0, False), week), passed


def one_week(run: Run, learner: Learner, monday: date, days: int, count: int, week: int):
    facts = WeekFacts()
    for day in range(days):
        today = monday + timedelta(days=day)
        run, passed = one_day(run, learner, today, count + day * len(learner.missions), week)
        minutes = sum(MINUTES[k] for k in learner.missions)
        facts = WeekFacts(
            facts.active_days + 1, facts.missions_passed + passed, facts.spoken_s + minutes * 60
        )
        state, quest = quest_reward(run.state, facts, learner.commit_days, today)
        run = pay(replace(run, state=state), quest, week)
    return run, facts


FIRST_WEEKS = 8  # XP per week is measured here, before any bar is the top one


def simulate(learner: Learner) -> tuple[Run, int]:
    """The run after a year, and the XP of its first eight weeks."""
    run, count, last = Run(GameState(realm=0)), 0, WeekFacts()
    early = 0
    joined = START - timedelta(days=7)
    for week in range(WEEKS):
        monday = START + timedelta(weeks=week)
        state, charged = settle_week(run.state, last, learner.commit_days, monday, joined)
        run = pay(replace(run, state=state), charged, week)
        days = learner.days[week % len(learner.days)]
        run, last = one_week(run, learner, monday, days, count, week + 1)
        count += days * len(learner.missions)
        if week + 1 == FIRST_WEEKS:
            early = run.state.total_xp
    return run, early


def main() -> None:
    print(f"{'Học viên':26} {'A2':>5} {'B1':>5} {'B2':>5} {'C1':>5} {'XP/tuần':>8} {'bị cắt':>7}")
    rows = {}
    for learner in LEARNERS:
        run, early = simulate(learner)
        rows[learner.name] = (run, early)
        weeks = dict(run.reached)
        cols = " ".join(f"{weeks.get(b, '-'):>5}" for b in BANDS[1:])
        per_week = early // FIRST_WEEKS
        cut = run.cut / max(1, run.cut + run.state.total_xp)
        print(f"{learner.name:26} {cols} {per_week:>8} {cut:>7.0%}")
    print("\n(cột A2…C1: tuần thứ mấy thanh XP đầy và vượt ải được, '-' = chưa tới trong 1 năm)")
    print("(XP/tuần: trung bình 8 tuần đầu; bị cắt: phần XP nhiệm vụ trần ngày không tính)")
    (steady, _), _, _, _, (talker, t8) = rows.values()
    per_mission = {
        name: early / (5 * FIRST_WEEKS * len(lr.missions))
        for (name, (_, early)), lr in zip(rows.items(), LEARNERS, strict=True)
        if lr.days == (5,)
    }
    print("XP mỗi nhiệm vụ (5 ngày/tuần):", {k: round(v) for k, v in per_mission.items()})
    assert per_mission["Cày bài luyện ngắn"] < per_mission["Đều đặn 5 ngày/tuần"] / 2, "grinding"
    most = 7 * (DAILY_HALF_XP + DAILY_SET_XP) + WEEKLY_QUEST_XP + BREAKTHROUGH_XP
    assert t8 // FIRST_WEEKS <= most, "the daily cap must hold, however long a day is"
    assert talker.cut > 0 and steady.cut == 0, "the cap only touches grinding, not steady days"
    assert dict(steady.reached).get("A2", 99) <= 8, "a steady learner fills the A1 bar in 2 months"


if __name__ == "__main__":
    main()
