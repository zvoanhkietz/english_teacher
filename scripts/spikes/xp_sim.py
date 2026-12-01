"""Task 3.6: what do the effort rules pay? Four kinds of learner over 16 weeks.

Uses the real rules (tutor.learner.effort), no database, no model:
    uv run --no-env-file python ../scripts/spikes/xp_sim.py   (from server/)
"""

from dataclasses import dataclass
from datetime import date, timedelta

from tutor.learner.criteria import MissionResult
from tutor.learner.effort import (
    KIND_XP,
    GameState,
    WeekFacts,
    after_lesson_day,
    apply_changes,
    daily_set_bonus,
    mission_changes,
    mission_kind,
    quest_reward,
    settle_week,
    week_start,
)
from tutor.learner.stake import plan_xp, refund_share

WEEKS = 16
START = date(2026, 11, 30)  # a Monday
DAILY_SET = ("shadowing", "free_talk", "quick_fire")  # a drill, a station, a review
MINUTES = {"shadowing": 1.5, "quick_fire": 1.5, "free_talk": 4.0}  # the learner's own speech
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
    Learner("Cày một loại dễ", 5, (5,), ("shadowing",) * 5),
)


def one_day(
    state: GameState, learner: Learner, today: date, count: int
) -> tuple[GameState, int, float]:
    """One day of practice. Returns the state, missions passed and minutes spoken."""
    state, _ = after_lesson_day(state, today)
    passed_by_type: dict[str, int] = {}
    passed = 0
    for i, kind in enumerate(learner.missions):
        failed = (count + i + 1) % learner.fail_every == 0
        result = FAILED if failed else PASSED
        stake = KIND_XP[mission_kind(kind)]
        changes = mission_changes(result, stake, passed_by_type.get(kind, 0))
        state, _, _ = apply_changes(state, changes)
        if not failed:
            passed += 1
            passed_by_type[kind] = passed_by_type.get(kind, 0) + 1
    whole_set = learner.missions == DAILY_SET and passed == len(DAILY_SET)
    state, _, _ = apply_changes(state, daily_set_bonus(passed if whole_set else 0, False))
    return state, passed, sum(MINUTES[k] for k in learner.missions)


def one_week(
    state: GameState, learner: Learner, monday: date, days: int, count: int
) -> tuple[GameState, WeekFacts]:
    facts = WeekFacts()
    for day in range(days):
        today = monday + timedelta(days=day)
        state, passed, minutes = one_day(state, learner, today, count + day * len(learner.missions))
        facts = WeekFacts(
            facts.active_days + 1, facts.missions_passed + passed, facts.spoken_s + minutes * 60
        )
        state, quest = quest_reward(state, facts, learner.commit_days, today)
        state, _, _ = apply_changes(state, quest)
    return state, facts


def run(learner: Learner) -> dict[str, object]:
    """Each week's net is what it earned minus what it was charged for when it was closed."""
    state, count, last = GameState(), 0, WeekFacts()
    net: list[int] = []
    totals: dict[int, int] = {}
    joined = START - timedelta(days=7)  # the first week already counts
    for week in range(WEEKS + 1):  # one more Monday, to close the last week
        monday = START + timedelta(weeks=week)
        assert week_start(monday) == monday
        before = state.total_xp
        state, charged = settle_week(state, last, learner.commit_days, monday, joined)
        state, _, _ = apply_changes(state, charged)
        if net:
            net[-1] += state.total_xp - before  # the charge belongs to the week it closes
        if week == WEEKS:
            break
        before = state.total_xp
        days = learner.days[week % len(learner.days)]
        state, last = one_week(state, learner, monday, days, count)
        count += days * len(learner.missions)
        net.append(state.total_xp - before)
        totals[week + 1] = state.total_xp
    return {
        "name": learner.name,
        "w4": totals[4],
        "w8": totals[8],
        "w16": state.total_xp,
        "level": state.level,
        "lost_weeks": sum(1 for n in net if n < 0),
        "refund": refund_share(state.total_xp, plan_xp(4, learner.commit_days), 0, 6),
    }


def main() -> None:
    head = ("Học viên", "4 tuần", "8 tuần", "16 tuần", "cấp", "tuần lỗ", "hoàn (chưa thi)")
    print(
        f"{head[0]:24} {head[1]:>8} {head[2]:>8} {head[3]:>8} {head[4]:>4} {head[5]:>8}"
        f" {head[6]:>16}"
    )
    rows = [run(learner) for learner in LEARNERS]
    for r in rows:
        print(
            f"{r['name']:24} {r['w4']:>8} {r['w8']:>8} {r['w16']:>8} {r['level']:>4}"
            f" {r['lost_weeks']:>8} {r['refund']:>15.0%}"
        )
    steady, _, erratic, grinder = rows
    assert grinder["w16"] < steady["w16"], "grinding one easy kind must pay less than a steady week"
    assert erratic["lost_weeks"] > 0, "a week short of the commitment must cost XP"
    print("\nĐạt: cày một loại dễ được ít XP hơn học đều; tuần bỏ dở bị lỗ XP.")


if __name__ == "__main__":
    main()
