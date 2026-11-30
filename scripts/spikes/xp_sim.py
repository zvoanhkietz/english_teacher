"""Task 4.6: how fast does a learner level up? Prints XP per lesson for typical learners.

uv run --no-env-file python ../scripts/spikes/xp_sim.py   (from server/)
"""

from datetime import date, timedelta

from tutor.learner.game import (
    GameState,
    LessonFacts,
    after_lesson_day,
    apply_changes,
    checkin,
    lesson_changes,
)

PROFILES = {
    # (minutes, learner speaking s, overall, hints, vi turns, old mistakes, mission done)
    "10 phút, khá": (10, 240, 70, 1, 0, 1, True),
    "10 phút, yếu": (10, 150, 50, 4, 3, 2, False),
    "20 phút, tốt": (20, 600, 82, 0, 0, 0, True),
}


def run(name: str, spec: tuple, days: int = 30, skip_every: int = 0) -> None:
    minutes, spoken, overall, hints, vi, old, mission = spec
    state, day, first = GameState(), date(2026, 12, 1), []
    for i in range(days):
        today = day + timedelta(days=i)
        state, missed = checkin(state, today)
        state, _, _ = apply_changes(state, missed)
        if skip_every and i % skip_every == skip_every - 1:
            continue
        f = LessonFacts(minutes * 60, 25, spoken, overall, hints, vi, old, mission)
        state, first_of_day = after_lesson_day(state, today)
        changes = lesson_changes(f, first_of_day, state.streak)
        state, applied, _ = apply_changes(state, changes)
        first.append(sum(a.applied for a in applied))
    print(f"{name:16} XP buổi 1: {first[0]:3}  buổi 7: {first[6]:3}  sau {days} ngày: cấp {state.level}")


for name, spec in PROFILES.items():
    run(name, spec)
run("khá, bỏ 1/3 ngày", PROFILES["10 phút, khá"], skip_every=3)
