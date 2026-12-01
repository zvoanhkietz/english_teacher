"""Calibration: do the numbers measured on this Mac agree with the grader's estimates?

For every graded lesson it puts the measured value of a skill (words per minute, pauses, word
variety -> ability, through the curves of learner/evidence.py) next to the grader's estimate of
the same skill, and prints how far apart they are on average. A measured curve that sits a band
above the grader needs its anchors moved; that is what this script is for.

It works on a COPY of the database and prints numbers only (never what was said).
Usage (from server/):  uv run --no-env-file python ../scripts/spikes/calibrate_competency.py [db]
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import statistics
import sys
import tempfile
from pathlib import Path

from tutor.learner.evidence import EvidenceInput, legacy_evidence, lesson_evidence
from tutor.learner.metrics import LessonMetrics
from tutor.learner.report import AiReport

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "tutor.db"


def lessons(db: Path) -> list[sqlite3.Row]:
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "copy.db"
        shutil.copy(db, copy)  # the real file is only read, once, to copy it
        conn = sqlite3.connect(copy)
        conn.row_factory = sqlite3.Row
        sql = (
            "SELECT metrics_json AS metrics, report_json AS report, eval_cefr"
            " FROM lessons WHERE status = 'evaluated'"
        )
        return conn.execute(sql).fetchall()


def pairs(rows: list[sqlite3.Row]) -> dict[str, list[tuple[float, float]]]:
    """skill -> [(measured value, grader's value)] for lessons that have both."""
    known = set(LessonMetrics.__dataclass_fields__)
    out: dict[str, list[tuple[float, float]]] = {}
    for row in rows:
        try:
            raw = json.loads(row["metrics"] or "{}")
            metrics = LessonMetrics(**{k: v for k, v in raw.items() if k in known})
            ai = AiReport.model_validate((json.loads(row["report"] or "{}")).get("ai"))
        except (ValueError, TypeError):
            continue
        graded = {
            e.skill: e.value
            for e in lesson_evidence(EvidenceInput(metrics, ai))
            if e.source.startswith("ai")
        }
        graded = graded or {e.skill: e.value for e in legacy_evidence(ai, row["eval_cefr"])}
        for e in lesson_evidence(EvidenceInput(metrics, None)):
            if e.source == "measured" and e.skill in graded:
                out.setdefault(e.skill, []).append((e.value, graded[e.skill]))
    return out


def main() -> int:
    db = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DB
    if not db.exists():
        print(f"no database at {db}")
        return 1
    found = pairs(lessons(db))
    if not found:
        print("no lesson has both a measurement and a grade yet")
        return 0
    print(f"{'skill':<12} {'lessons':>7} {'measured':>9} {'grader':>7} {'measured - grader':>18}")
    for skill, both in sorted(found.items()):
        measured = statistics.mean(m for m, _ in both)
        graded = statistics.mean(g for _, g in both)
        gap = measured - graded
        print(f"{skill:<12} {len(both):>7} {measured:>9.2f} {graded:>7.2f} {gap:>+18.2f}")
    print("(values on the ability scale: 1.0 is one CEFR band; a gap above ~0.5 means the")
    print(" curve's anchors in learner/evidence.py should move)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
