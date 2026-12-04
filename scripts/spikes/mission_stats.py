"""How do the missions go for real learners? Pass rates and XP, week by week, from the database.

Answers the questions the effort rules are tuned by (learner/effort.py, learner/criteria.py):
how often each kind of mission is passed, completed, failed, given up or not counted, at each
band; where the XP comes from; and how much of the XP taken away could not be taken (the bar
was already at its floor).

Reads the database read-only and prints no learner's name:
    uv run --no-env-file python ../scripts/spikes/mission_stats.py [tutor.db]   (from server/)
"""

import json
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "tutor.db"
LOCAL = ZoneInfo("Asia/Ho_Chi_Minh")
EXAM_KINDS = ("checkpoint", "placement", "final", "breakthrough")
BANDS = ("A1", "A2", "B1", "B2", "C1", "C2")
OUTCOMES = ("passed", "complete", "failed", "abandoned", "void", "unjudged")
HEAD = {
    "passed": "Đạt",
    "complete": "Hoàn thành",
    "failed": "Trượt",
    "abandoned": "Bỏ dở",
    "void": "Chưa tính",
    "unjudged": "Chưa chấm",
}
# how a lesson's mission went when its report has no verdict: the XP line it wrote
BY_REASON = {
    "mission_done": "passed",
    "mission_excellent": "passed",
    "mission_complete": "complete",
    "mission_failed": "failed",
    "mission_abandoned": "abandoned",
}

MISSION_LESSONS = """
    SELECT l.id, l.started_at, l.report_json, m.type, m.band
    FROM lessons l JOIN missions m ON m.id = l.mission_id
    WHERE m.kind NOT IN ('checkpoint', 'placement', 'final', 'breakthrough')
      AND m.source != 'exam'
    ORDER BY l.started_at
"""
XP_LINES = "SELECT lesson_id, reason, delta_requested, delta_applied, created_at FROM xp_events"


def week_of(stamp: str) -> date:
    """The Monday of the week a moment falls in, on the learners' clock."""
    day = datetime.fromisoformat(stamp).astimezone(LOCAL).date()
    return day - timedelta(days=day.weekday())


def outcome_of(report_json: str | None, reasons: list[str]) -> str:
    try:
        judged = (json.loads(report_json) if report_json else {}).get("mission")
    except ValueError:
        judged = None
    if isinstance(judged, dict):
        if judged.get("void"):
            return "void"
        if judged.get("abandoned"):
            return "abandoned"
        if judged.get("passed"):
            return "passed"
        return "complete" if judged.get("complete") else "failed"
    return next((BY_REASON[r] for r in reasons if r in BY_REASON), "unjudged")


def band_name(band: int | None) -> str:
    return BANDS[band] if band is not None and 0 <= band < len(BANDS) else "?"


def share(part: int, whole: int) -> str:
    return f"{part} ({round(100 * part / whole)}%)" if whole else "0"


def print_missions(rows: list[sqlite3.Row], reasons: dict[str, list[str]]) -> None:
    weeks: dict[date, dict[tuple[str, str], Counter[str]]] = defaultdict(
        lambda: defaultdict(Counter)
    )
    for row in rows:
        went = outcome_of(row["report_json"], reasons.get(row["id"], []))
        weeks[week_of(row["started_at"])][(row["type"], band_name(row["band"]))][went] += 1
    head = "  ".join(f"{HEAD[o]:>12}" for o in OUTCOMES)
    for week in sorted(weeks):
        print(f"\nTuần từ {week:%d/%m/%Y}: nhiệm vụ theo loại và mức")
        print(f"  {'loại':<14}{'mức':<5}{'lượt':>5}  {head}")
        total: Counter[str] = Counter()
        for (kind, band), went in sorted(weeks[week].items()):
            n = sum(went.values())
            total.update(went)
            cells = "  ".join(f"{share(went[o], n):>12}" for o in OUTCOMES)
            print(f"  {kind:<14}{band:<5}{n:>5}  {cells}")
        n = sum(total.values())
        cells = "  ".join(f"{share(total[o], n):>12}" for o in OUTCOMES)
        print(f"  {'tất cả':<14}{'':<5}{n:>5}  {cells}")


def print_xp(lines: list[sqlite3.Row]) -> None:
    weeks: dict[date, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    for line in lines:
        cell = weeks[week_of(line["created_at"])][line["reason"]]
        cell[0] += 1
        cell[1] += line["delta_requested"]
        cell[2] += line["delta_applied"]
    for week in sorted(weeks):
        by_reason = weeks[week]
        gained = sum(c[2] for c in by_reason.values() if c[2] > 0)
        asked = sum(c[1] for c in by_reason.values() if c[1] < 0)
        taken = sum(c[2] for c in by_reason.values() if c[1] < 0)
        print(f"\nTuần từ {week:%d/%m/%Y}: XP theo lý do")
        print(f"  {'lý do':<22}{'dòng':>5}{'theo luật':>11}{'đã áp':>8}{'phần được':>11}")
        for reason, (n, requested, applied) in sorted(by_reason.items(), key=lambda kv: -kv[1][2]):
            part = f"{round(100 * applied / gained)}%" if applied > 0 and gained else ""
            print(f"  {reason:<22}{n:>5}{requested:>+11}{applied:>+8}{part:>11}")
        print(f"  XP được: +{gained}. XP trừ theo luật: {asked}, áp được: {taken},")
        print(f"  không áp được (thanh đã ở sàn): {asked - taken}.")


def main(path: Path) -> int:
    if not path.is_file():
        print(f"Không thấy database: {path}", file=sys.stderr)
        return 1
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        lessons = db.execute(MISSION_LESSONS).fetchall()
        lines = db.execute(XP_LINES).fetchall()
    finally:
        db.close()
    reasons: dict[str, list[str]] = defaultdict(list)
    for line in lines:
        if line["lesson_id"]:
            reasons[line["lesson_id"]].append(line["reason"])
    print(f"{len(lessons)} buổi nhiệm vụ (không tính bài thi), {len(lines)} dòng XP.")
    print_missions(lessons, reasons)
    print_xp(lines)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DB))
