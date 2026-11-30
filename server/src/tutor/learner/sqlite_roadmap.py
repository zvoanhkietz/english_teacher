"""SQLite storage for skill progress and missions. Every query is parameterised."""

from __future__ import annotations

import sqlite3
from dataclasses import asdict

from tutor.learner.missions import Mission, MissionStatus
from tutor.learner.roadmap import Progress
from tutor.store.db import Database

_MISSION_COLUMNS = (
    "id, profile_id, type, title_en, title_vi, created_at, skill_id, brief_en, why_vi, source,"
    " status, lesson_id"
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
            " ORDER BY created_at DESC, rowid"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchall())
        return tuple(_mission(r) for r in rows)

    async def set_status(
        self, mission_id: str, status: MissionStatus, lesson_id: str | None = None
    ) -> None:
        sql = "UPDATE missions SET status = ?, lesson_id = COALESCE(?, lesson_id) WHERE id = ?"
        await self._db.call(lambda c: c.execute(sql, (status, lesson_id, mission_id)))

    async def trim_suggested(self, profile_id: str, keep: int) -> None:
        sql = (
            "DELETE FROM missions WHERE profile_id = ? AND status = 'suggested' AND id NOT IN ("
            " SELECT id FROM missions WHERE profile_id = ? AND status = 'suggested'"
            " ORDER BY created_at DESC, rowid LIMIT ?)"
        )
        await self._db.call(lambda c: c.execute(sql, (profile_id, profile_id, keep)))
