"""SQLite storage for the admin page: feedback notes, lesson ratings and digests."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from tutor.store.db import Database

STATUSES = ("new", "doing", "done", "ignored")


@dataclass(frozen=True, slots=True)
class FeedbackRow:
    id: int
    lesson_id: str | None
    profile_id: str | None
    profile_name: str
    kind: str
    area: str
    text_vi: str
    quote: str
    source: str  # grader | rating
    status: str
    created_at: str


@dataclass(frozen=True, slots=True)
class NewFeedback:
    lesson_id: str | None
    profile_id: str | None
    kind: str
    area: str
    text_vi: str
    quote: str
    source: str


@dataclass(frozen=True, slots=True)
class RatingRow:
    lesson_id: str
    profile_id: str
    profile_name: str
    stars: int
    comment: str
    reason_vi: str | None
    created_at: str
    lesson_started_at: str


class SqliteFeedbackRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def add(self, items: tuple[NewFeedback, ...], at: str) -> int:
        """Store notes; the same note for the same lesson is kept once. Returns how many new."""

        def run(c: sqlite3.Connection) -> int:
            added = 0
            for f in items:
                added += c.execute(
                    "INSERT OR IGNORE INTO feedback_items (lesson_id, profile_id, kind, area,"
                    " text_vi, quote, source, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (f.lesson_id, f.profile_id, f.kind, f.area, f.text_vi, f.quote, f.source, at),
                ).rowcount
            return added

        return await self._db.call(run)

    async def since(self, since: str, limit: int = 500) -> tuple[FeedbackRow, ...]:
        sql = (
            "SELECT f.id, f.lesson_id, f.profile_id, COALESCE(p.name, '') AS profile_name, f.kind,"
            " f.area, f.text_vi, f.quote, f.source, f.status, f.created_at FROM feedback_items f"
            " LEFT JOIN profiles p ON p.id = f.profile_id WHERE f.created_at >= ?"
            " ORDER BY f.id DESC LIMIT ?"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (since, limit)).fetchall())
        return tuple(FeedbackRow(**dict(r)) for r in rows)

    async def set_status(self, item_id: int, status: str) -> bool:
        sql = "UPDATE feedback_items SET status = ? WHERE id = ?"
        return bool(await self._db.call(lambda c: c.execute(sql, (status, item_id)).rowcount))

    async def rate(
        self, lesson_id: str, profile_id: str, stars: int, comment: str, at: str
    ) -> None:
        """A lesson's rating; rating it again replaces it (and forgets an old reason)."""
        sql = (
            "INSERT INTO lesson_ratings (lesson_id, profile_id, stars, comment, created_at)"
            " VALUES (?, ?, ?, ?, ?) ON CONFLICT (lesson_id) DO UPDATE SET stars = excluded.stars,"
            " comment = excluded.comment, reason_vi = NULL, created_at = excluded.created_at"
        )
        args = (lesson_id, profile_id, stars, comment, at)
        await self._db.call(lambda c: c.execute(sql, args))

    async def find_rating(self, lesson_id: str) -> RatingRow | None:
        rows = await self._ratings("WHERE r.lesson_id = ?", (lesson_id,))
        return rows[0] if rows else None

    async def set_reason(self, lesson_id: str, reason_vi: str) -> None:
        sql = "UPDATE lesson_ratings SET reason_vi = ? WHERE lesson_id = ?"
        await self._db.call(lambda c: c.execute(sql, (reason_vi, lesson_id)))

    async def ratings_since(self, since: str) -> tuple[RatingRow, ...]:
        return await self._ratings("WHERE r.created_at >= ?", (since,))

    async def _ratings(self, where: str, args: tuple[Any, ...]) -> tuple[RatingRow, ...]:
        sql = (
            "SELECT r.lesson_id, r.profile_id, COALESCE(p.name, '') AS profile_name, r.stars,"
            " r.comment, r.reason_vi, r.created_at, COALESCE(l.started_at, r.created_at)"
            " AS lesson_started_at FROM lesson_ratings r LEFT JOIN profiles p ON p.id ="
            f" r.profile_id LEFT JOIN lessons l ON l.id = r.lesson_id {where}"
            " ORDER BY r.created_at DESC"
        )
        rows = await self._db.call(lambda c: c.execute(sql, args).fetchall())
        return tuple(RatingRow(**dict(r)) for r in rows)

    async def add_digest(self, since: str, body: dict[str, Any], at: str) -> None:
        sql = "INSERT INTO admin_digests (since, body, created_at) VALUES (?, ?, ?)"
        payload = json.dumps(body, ensure_ascii=False)
        await self._db.call(lambda c: c.execute(sql, (since, payload, at)))

    async def latest_digest(self) -> tuple[str, dict[str, Any]] | None:
        sql = "SELECT body, created_at FROM admin_digests ORDER BY id DESC LIMIT 1"
        row = await self._db.call(lambda c: c.execute(sql).fetchone())
        return (row["created_at"], json.loads(row["body"])) if row else None
