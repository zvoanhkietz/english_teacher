"""SQLite storage for XP, streaks and badges. A lesson's XP and badges are written in one
transaction, so a crash never leaves half a reward."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from tutor.learner.game import QUALIFIED_MIN_SECONDS, QUALIFIED_MIN_TURNS, AppliedXp, GameState
from tutor.store.db import Database


@dataclass(frozen=True, slots=True)
class LedgerRow:
    lesson_id: str | None
    reason: str
    detail: str
    delta_requested: int
    delta_applied: int
    level_after: int
    xp_after: int
    created_at: str


@dataclass(frozen=True, slots=True)
class EarnedBadge:
    badge_id: str
    earned_at: str
    lesson_id: str | None


def _state(row: sqlite3.Row | None) -> GameState:
    if row is None:
        return GameState()
    last = row["last_active"]
    return GameState(
        level=row["level"],
        xp=row["xp"],
        streak=row["streak"],
        best_streak=row["best_streak"],
        last_active=date.fromisoformat(last) if last else None,
        missed_penalized=row["missed_penalized"],
    )


class SqliteGameRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def find_state(self, profile_id: str) -> GameState:
        sql = "SELECT * FROM game_state WHERE profile_id = ?"
        return _state(await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchone()))

    async def commit(
        self,
        profile_id: str,
        state: GameState,
        applied: tuple[AppliedXp, ...],
        badges: tuple[str, ...],
        lesson_id: str | None,
        at: str,
    ) -> None:
        def run(c: sqlite3.Connection) -> None:
            c.execute(
                "INSERT INTO game_state (profile_id, level, xp, streak, best_streak, last_active,"
                " missed_penalized) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (profile_id) DO UPDATE"
                " SET level = excluded.level, xp = excluded.xp, streak = excluded.streak,"
                " best_streak = excluded.best_streak, last_active = excluded.last_active,"
                " missed_penalized = excluded.missed_penalized",
                (
                    profile_id,
                    state.level,
                    state.xp,
                    state.streak,
                    state.best_streak,
                    state.last_active.isoformat() if state.last_active else None,
                    state.missed_penalized,
                ),
            )
            c.executemany(
                "INSERT INTO xp_events (profile_id, lesson_id, reason, detail, delta_requested,"
                " delta_applied, level_after, xp_after, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        profile_id,
                        lesson_id,
                        a.change.reason,
                        a.change.detail,
                        a.change.delta,
                        a.applied,
                        a.level_after,
                        a.xp_after,
                        at,
                    )
                    for a in applied
                ],
            )
            c.executemany(
                "INSERT OR IGNORE INTO badges (profile_id, badge_id, earned_at, lesson_id)"
                " VALUES (?, ?, ?, ?)",
                [(profile_id, b, at, lesson_id) for b in badges],
            )

        await self._db.call(run)

    async def has_lesson_xp(self, lesson_id: str) -> bool:
        sql = "SELECT 1 FROM xp_events WHERE lesson_id = ? LIMIT 1"
        return bool(await self._db.call(lambda c: c.execute(sql, (lesson_id,)).fetchone()))

    async def find_ledger(
        self, profile_id: str, limit: int, lesson_id: str | None = None
    ) -> tuple[LedgerRow, ...]:
        cols = (
            "lesson_id, reason, detail, delta_requested, delta_applied, level_after, xp_after,"
            " created_at"
        )
        if lesson_id is None:
            sql = f"SELECT {cols} FROM xp_events WHERE profile_id = ? ORDER BY id DESC LIMIT ?"
            args: tuple[object, ...] = (profile_id, limit)
        else:
            sql = f"SELECT {cols} FROM xp_events WHERE lesson_id = ? ORDER BY id LIMIT ?"
            args = (lesson_id, limit)
        rows = await self._db.call(lambda c: c.execute(sql, args).fetchall())
        return tuple(LedgerRow(**dict(r)) for r in rows)

    async def find_badges(self, profile_id: str) -> tuple[EarnedBadge, ...]:
        sql = (
            "SELECT badge_id, earned_at, lesson_id FROM badges WHERE profile_id = ?"
            " ORDER BY earned_at, rowid"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchall())
        return tuple(EarnedBadge(**dict(r)) for r in rows)

    async def latest_qualified_start(self, profile_id: str) -> str | None:
        """Start time of the newest lesson long enough to count, graded or not."""
        sql = (
            "SELECT MAX(started_at) AS latest FROM lessons WHERE profile_id = ?"
            " AND status != 'active' AND duration_s >= ? AND learner_turns >= ?"
        )
        args = (profile_id, QUALIFIED_MIN_SECONDS, QUALIFIED_MIN_TURNS)
        row = await self._db.call(lambda c: c.execute(sql, args).fetchone())
        return str(row["latest"]) if row and row["latest"] else None

    async def xp_since(self, profile_id: str, since: str) -> int:
        sql = (
            "SELECT COALESCE(SUM(delta_applied), 0) AS xp FROM xp_events"
            " WHERE profile_id = ? AND created_at >= ?"
        )
        row = await self._db.call(lambda c: c.execute(sql, (profile_id, since)).fetchone())
        return int(row["xp"])

    async def lesson_totals(self, profile_id: str) -> tuple[int, float]:
        """(qualified lessons, seconds the learner spoke in all lessons)."""
        sql = (
            "SELECT COALESCE(SUM(duration_s >= ? AND learner_turns >= ?), 0) AS qualified,"
            " COALESCE(SUM(learner_seconds), 0) AS seconds FROM lessons"
            " WHERE profile_id = ? AND status != 'active'"
        )
        args = (QUALIFIED_MIN_SECONDS, QUALIFIED_MIN_TURNS, profile_id)
        row = await self._db.call(lambda c: c.execute(sql, args).fetchone())
        return int(row["qualified"]), float(row["seconds"])
