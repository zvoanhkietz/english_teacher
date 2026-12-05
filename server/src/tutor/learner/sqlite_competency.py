"""SQLite storage for competency: the state of each skill, and the evidence behind it.
Every query is parameterised."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from tutor.learner.competency import Evidence, SkillState
from tutor.learner.progress import AbilityStep
from tutor.store.db import Database


@dataclass(frozen=True, slots=True)
class EvidenceRow:
    """One piece of evidence as it was applied: what it said, and what it did to the skill."""

    evidence: Evidence
    before: float
    after: float
    lesson_id: str | None = None
    created_at: str = ""


def _state(row: sqlite3.Row) -> SkillState:
    on = row["last_evidence_on"]
    return SkillState(
        row["ability"],
        row["peak"],
        row["confidence"],
        row["evidence_count"],
        date.fromisoformat(on) if on else None,
        row["secured_band"],
    )


def _row(row: sqlite3.Row) -> EvidenceRow:
    evidence = Evidence(row["skill"], row["value"], row["weight"], row["source"], row["detail"])
    return EvidenceRow(
        evidence, row["ability_before"], row["ability_after"], row["lesson_id"], row["created_at"]
    )


class SqliteCompetencyRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def find_states(self, profile_id: str) -> dict[str, SkillState]:
        sql = "SELECT * FROM skill_state WHERE profile_id = ?"
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchall())
        return {r["skill"]: _state(r) for r in rows}

    async def commit(
        self, profile_id: str, states: dict[str, SkillState], rows: tuple[EvidenceRow, ...], at: str
    ) -> None:
        """Save the skills that changed and the evidence that changed them, together."""

        def run(c: sqlite3.Connection) -> None:
            c.executemany(
                "INSERT INTO skill_state (profile_id, skill, ability, peak, confidence,"
                " evidence_count, last_evidence_on, secured_band) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT (profile_id, skill) DO UPDATE SET ability = excluded.ability,"
                " peak = excluded.peak, confidence = excluded.confidence,"
                " evidence_count = excluded.evidence_count,"
                " last_evidence_on = excluded.last_evidence_on,"
                " secured_band = excluded.secured_band",
                [
                    (
                        profile_id,
                        skill,
                        s.ability,
                        s.peak,
                        s.confidence,
                        s.evidence_count,
                        s.last_evidence_on.isoformat() if s.last_evidence_on else None,
                        s.secured_band,
                    )
                    for skill, s in states.items()
                ],
            )
            c.executemany(
                "INSERT INTO skill_evidence (profile_id, lesson_id, skill, value, weight, source,"
                " detail, ability_before, ability_after, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        profile_id,
                        r.lesson_id,
                        r.evidence.skill,
                        r.evidence.value,
                        r.evidence.weight,
                        r.evidence.source,
                        r.evidence.detail,
                        r.before,
                        r.after,
                        at,
                    )
                    for r in rows
                ],
            )

        await self._db.call(run)

    async def has_lesson_evidence(self, lesson_id: str) -> bool:
        sql = "SELECT 1 FROM skill_evidence WHERE lesson_id = ? LIMIT 1"
        return bool(await self._db.call(lambda c: c.execute(sql, (lesson_id,)).fetchone()))

    async def find_lesson_evidence(self, lesson_id: str) -> tuple[EvidenceRow, ...]:
        sql = "SELECT * FROM skill_evidence WHERE lesson_id = ? ORDER BY id"
        rows = await self._db.call(lambda c: c.execute(sql, (lesson_id,)).fetchall())
        return tuple(_row(r) for r in rows)

    async def find_steps(self, profile_id: str) -> tuple[AbilityStep, ...]:
        """Where each piece of evidence left its skill, oldest first (for the level chart)."""
        sql = (
            "SELECT skill, ability_after, created_at FROM skill_evidence WHERE profile_id = ?"
            " ORDER BY id"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchall())
        return tuple(
            AbilityStep(str(r["skill"]), float(r["ability_after"]), str(r["created_at"]))
            for r in rows
        )

    async def recent_lesson_values(self, profile_id: str, n: int) -> tuple[tuple[float, ...], ...]:
        """The grader's values of the skills it judges, for each of the `n` newest lessons that
        have them, newest first (checkpoint.ahead_of)."""
        sql = (
            "SELECT lesson_id, value FROM skill_evidence WHERE profile_id = ?"
            " AND lesson_id IS NOT NULL AND source IN ('exam', 'ai_free', 'ai_mission')"
            " AND skill IN ('listening', 'fluency', 'grammar', 'vocabulary', 'interaction')"
            " ORDER BY id DESC"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchall())
        lessons: dict[str, list[float]] = {}
        for r in rows:
            if r["lesson_id"] not in lessons and len(lessons) >= n:
                continue
            lessons.setdefault(r["lesson_id"], []).append(float(r["value"]))
        return tuple(tuple(v) for v in lessons.values())

    async def count_evidence(self, profile_id: str) -> int:
        sql = "SELECT COUNT(*) FROM skill_evidence WHERE profile_id = ?"
        return int(await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchone()[0]))
