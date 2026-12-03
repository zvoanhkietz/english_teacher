"""SQLite storage for skill progress and missions. Every query is parameterised."""

from __future__ import annotations

import sqlite3
from dataclasses import asdict

from tutor.learner.missions import MAX_TRIES, Mission, MissionStatus
from tutor.learner.roadmap import Progress
from tutor.store.db import Database

_MISSION_COLUMNS = (
    "id, profile_id, type, title_en, title_vi, created_at, skill_id, brief_en, why_vi, source,"
    " status, lesson_id, kind, band, xp, due_on, target_skill, slot, tries"
)


def _mission(row: sqlite3.Row) -> Mission:
    return Mission(**dict(row))


class SqliteRoadmapRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def find_progress(self, profile_id: str) -> dict[str, Progress]:
        sql = "SELECT skill_id, mastery, ratings FROM skill_progress WHERE profile_id = ?"
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchall())
        return {r["skill_id"]: Progress(r["mastery"], r["ratings"]) for r in rows}

    async def save_progress(
        self, profile_id: str, skill_id: str, progress: Progress, at: str
    ) -> None:
        sql = (
            "INSERT INTO skill_progress (profile_id, skill_id, mastery, ratings, updated_at)"
            " VALUES (?, ?, ?, ?, ?) ON CONFLICT (profile_id, skill_id) DO UPDATE SET"
            " mastery = excluded.mastery, ratings = excluded.ratings,"
            " updated_at = excluded.updated_at"
        )
        args = (profile_id, skill_id, progress.mastery, progress.ratings, at)
        await self._db.call(lambda c: c.execute(sql, args))

    async def add_mission(self, mission: Mission) -> Mission:
        values = asdict(mission)
        sql = (
            f"INSERT INTO missions ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})"
        )
        await self._db.call(lambda c: c.execute(sql, tuple(values.values())))
        return mission

    async def find_mission(self, mission_id: str) -> Mission | None:
        sql = f"SELECT {_MISSION_COLUMNS} FROM missions WHERE id = ?"
        row = await self._db.call(lambda c: c.execute(sql, (mission_id,)).fetchone())
        return _mission(row) if row else None

    async def find_suggested(self, profile_id: str) -> tuple[Mission, ...]:
        sql = (
            f"SELECT {_MISSION_COLUMNS} FROM missions WHERE profile_id = ? AND status = 'suggested'"
            " AND due_on IS NULL AND source != 'exam' ORDER BY created_at DESC, rowid"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchall())
        return tuple(_mission(r) for r in rows)

    async def set_status(
        self, mission_id: str, status: MissionStatus, lesson_id: str | None = None
    ) -> None:
        sql = "UPDATE missions SET status = ?, lesson_id = COALESCE(?, lesson_id) WHERE id = ?"
        await self._db.call(lambda c: c.execute(sql, (status, lesson_id, mission_id)))

    async def claim(self, mission_id: str, lesson_id: str) -> bool:
        """Make an open mission this lesson's, in one step: two lessons can never both get it,
        and a mission that is done, in use or failed for the last time is never played again.
        Open: never played, or failed with a try left (learner/missions.py MAX_TRIES)."""
        sql = (
            "UPDATE missions SET status = 'active', lesson_id = ? WHERE id = ?"
            " AND (status = 'suggested' OR (status = 'failed' AND tries > 0 AND tries < ?))"
        )
        args = (lesson_id, mission_id, MAX_TRIES)
        changed = await self._db.call(lambda c: c.execute(sql, args).rowcount)
        return bool(changed)

    async def add_try(self, mission_id: str) -> None:
        """One more try that was judged "not passed"."""
        sql = "UPDATE missions SET tries = tries + 1 WHERE id = ?"
        await self._db.call(lambda c: c.execute(sql, (mission_id,)))

    async def trim_suggested(self, profile_id: str, keep: int) -> None:
        """Forget old ideas; the missions of a day are kept (the XP ledger points at them)."""
        sql = (
            "DELETE FROM missions WHERE profile_id = ? AND status = 'suggested'"
            " AND due_on IS NULL AND source != 'exam' AND id NOT IN ("
            " SELECT id FROM missions WHERE profile_id = ? AND status = 'suggested'"
            " AND due_on IS NULL AND source != 'exam' ORDER BY created_at DESC, rowid LIMIT ?)"
        )
        await self._db.call(lambda c: c.execute(sql, (profile_id, profile_id, keep)))

    async def find_due(self, profile_id: str, day: str) -> tuple[Mission, ...]:
        """The missions of one day, in the order they were made."""
        sql = (
            f"SELECT {_MISSION_COLUMNS} FROM missions WHERE profile_id = ? AND due_on = ?"
            " ORDER BY slot, rowid"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id, day)).fetchall())
        return tuple(_mission(r) for r in rows)

    async def set_due(self, mission_id: str, day: str, slot: int) -> None:
        sql = "UPDATE missions SET due_on = ?, slot = ? WHERE id = ?"
        await self._db.call(lambda c: c.execute(sql, (day, slot, mission_id)))

    async def expire_due(self, profile_id: str, before: str) -> None:
        """Missions of earlier days that were never started are not offered any more."""
        sql = (
            "UPDATE missions SET status = 'skipped' WHERE profile_id = ? AND status = 'suggested'"
            " AND due_on IS NOT NULL AND due_on < ?"
        )
        await self._db.call(lambda c: c.execute(sql, (profile_id, before)))

    async def set_stake(self, mission_id: str, kind: str, band: int, xp: int) -> None:
        sql = "UPDATE missions SET kind = ?, band = ?, xp = ? WHERE id = ?"
        await self._db.call(lambda c: c.execute(sql, (kind, band, xp, mission_id)))

    # ---------- exams ----------
    async def find_open_exam(
        self, profile_id: str, kind: str, skill: str, status: str = "suggested"
    ) -> Mission | None:
        """An exam of this kind and skill in this state (by default: opened, not taken yet)."""
        sql = (
            f"SELECT {_MISSION_COLUMNS} FROM missions WHERE profile_id = ? AND kind = ?"
            " AND target_skill = ? AND status = ? ORDER BY created_at DESC LIMIT 1"
        )
        args = (profile_id, kind, skill, status)
        row = await self._db.call(lambda c: c.execute(sql, args).fetchone())
        return _mission(row) if row else None

    async def last_failed_exams(self, profile_id: str, kind: str = "checkpoint") -> dict[str, str]:
        """For each skill (or "" for an exam of all skills), when its last failed exam of this
        kind was taken (the lesson's start, UTC ISO)."""
        sql = (
            "SELECT m.target_skill AS skill, MAX(l.started_at) AS at FROM missions m"
            " JOIN lessons l ON l.id = m.lesson_id WHERE m.profile_id = ?"
            " AND m.kind = ? AND m.status = 'failed' GROUP BY m.target_skill"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id, kind)).fetchall())
        return {r["skill"]: r["at"] for r in rows}

    async def count_exams(self, profile_id: str, kind: str, status: str, since: str = "") -> int:
        sql = (
            "SELECT COUNT(*) FROM missions m LEFT JOIN lessons l ON l.id = m.lesson_id"
            " WHERE m.profile_id = ? AND m.kind = ? AND m.status = ?"
            " AND COALESCE(l.started_at, m.created_at) >= ?"
        )
        args = (profile_id, kind, status, since)
        return int(await self._db.call(lambda c: c.execute(sql, args).fetchone()[0]))
