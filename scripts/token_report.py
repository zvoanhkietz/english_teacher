"""What each lesson asked of Claude, from the lesson journals (`data/logs/lesson-*.jsonl`).

    python scripts/token_report.py [journal directory] [how many of the newest lessons]

One line per lesson: its turns, the tokens of each kind, what they are worth at API prices,
how many photos went along, and how often the cache had to be written again in the middle
("rewrites": a turn after the first that read nothing from the cache, i.e. a pause longer than
the cache lives). Lessons from before 2026-12-03 have no token counts and show "-".
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "data" / "logs"
DEFAULT_LESSONS = 20


@dataclass(frozen=True)
class LessonTokens:
    name: str
    turns: int = 0
    counted: int = 0  # turns whose tokens were written down
    fixed: int = 0  # turns answered without Claude
    photos: int = 0
    cache_read: int = 0
    cache_write: int = 0
    fresh_in: int = 0
    out: int = 0
    usd: float = 0.0
    rewrites: int = 0


def read_lesson(path: Path) -> LessonTokens:
    t = LessonTokens(path.stem.removeprefix("lesson-"))
    values = dict(t.__dict__)
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue  # a line cut short by a crash
        kind = entry.get("event")
        if kind == "teacher.request":
            values["turns"] += 1
            values["photos"] += 1 if entry.get("image") else 0
        elif kind == "teacher.fixed":
            values["fixed"] += 1
        elif kind == "teacher.reply" and isinstance(entry.get("tokens"), dict):
            used = entry["tokens"]
            values["counted"] += 1
            values["cache_read"] += int(used.get("cache_read", 0))
            values["cache_write"] += int(used.get("cache_write", 0))
            values["fresh_in"] += int(used.get("in", 0))
            values["out"] += int(used.get("out", 0))
            values["usd"] += float(used.get("usd", 0.0))
            if values["counted"] > 1 and not used.get("cache_read") and used.get("cache_write"):
                values["rewrites"] += 1
    return LessonTokens(**values)


def line(t: LessonTokens) -> str:
    if not t.counted:
        return f"{t.name:17s} {t.turns:5d} {t.photos:6d}   (no token counts)"
    per_turn = t.usd / t.counted
    return (
        f"{t.name:17s} {t.turns:5d} {t.photos:6d} {t.fixed:5d} {t.cache_read:10d} "
        f"{t.cache_write:9d} {t.fresh_in:7d} {t.out:6d} {t.rewrites:8d} "
        f"{t.usd:8.4f} {per_turn:8.4f}"
    )


def main(argv: list[str]) -> int:
    folder = Path(argv[1]) if len(argv) > 1 else DEFAULT_DIR
    newest = int(argv[2]) if len(argv) > 2 else DEFAULT_LESSONS
    files = sorted(folder.glob("lesson-*.jsonl"))[-newest:]
    if not files:
        print(f"no lesson journals in {folder}")
        return 1
    print(
        f"{'lesson':17s} {'turns':>5s} {'photos':>6s} {'fixed':>5s} {'cache read':>10s} "
        f"{'cache wr':>9s} {'fresh':>7s} {'out':>6s} {'rewrites':>8s} {'usd':>8s} {'usd/turn':>8s}"
    )
    lessons = [read_lesson(f) for f in files]
    for t in lessons:
        print(line(t))
    counted = [t for t in lessons if t.counted]
    if counted:
        usd = sum(t.usd for t in counted)
        turns = sum(t.counted for t in counted)
        print(f"\n{len(counted)} lessons with counts: ${usd:.4f}, ${usd / turns:.4f} per turn")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
