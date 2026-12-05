"""SQLite storage for XP, streaks and badges. A lesson's XP and badges are written in one
transaction, so a crash never leaves half a reward."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from tutor.learner.badge_tiers import LessonFacts
from tutor.learner.effort import (
    QUALIFIED_MIN_SECONDS,
    QUALIFIED_MIN_TURNS,
    AppliedXp,
    GameState,
    migrate_level,
)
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
    mission_id: str | None = None
    evidence: str | None = None  # JSON: what was asked and what was measured


@dataclass(frozen=True, slots=True)
class WeekRow:
    started_at: str
    learner_seconds: float
    passed: int  # missions passed in this lesson
    counted: bool  # it earned XP: a day of practice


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
        realm=row["realm"],
        streak=row["streak"],
        best_streak=row["best_streak"],
        last_active=date.fromisoformat(last) if last else None,
        total_xp=row["total_xp"],
        week_awarded=_day(row["week_awarded"]),
        week_settled=_day(row["week_settled"]),
    )


def band_of(cefr: str | None) -> int:
    """The band a profile's level names (0 = A1; C2 shares C1's bar)."""
    order = ("A1", "A2", "B1", "B2", "C1", "C2")
    return min(4, order.index(cefr)) if cefr in order else 0


def _day(iso: str | None) -> date | None:
    return date.fromisoformat(iso) if iso else None


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day else None


# the bar of each level before the effort curve: 100 + 40 a level, at most 500
def _old_needed(level: int) -> int:
    return min(500, 100 + 40 * (max(1, level) - 1))


PASSED_REASONS = (
    "mission_done",
    "mission_excellent",
    "checkpoint_passed",
    "placement_done",
    "final_passed",
    "breakthrough_passed",
)
# a lesson with any XP line except these was a day of practice (a mission tried and failed is
# one; so is a lesson rewarded under the old rules)
# "refund": XP given back by hand for a lesson the app spoiled (not practice either)
NOT_PRACTICE_REASONS = ("mission_abandoned", "abandoned", "migrated", "refund")


def _num(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) else None


def _lesson_facts(r: sqlite3.Row) -> LessonFacts:
    parts = tuple(
        (name, float(r[name]))
        for name in ("pronunciation", "accuracy", "fluency", "range")
        if _num(r[name]) is not None
    )
    vi, longest = _num(r["vi_turns"]), _num(r["longest_turn"])
    return LessonFacts(
        started_at=r["started_at"],
        duration_s=float(r["duration_s"] or 0),
        learner_turns=int(r["learner_turns"] or 0),
        learner_seconds=float(r["learner_seconds"] or 0),
        vi_turns=None if vi is None else int(vi),
        longest_turn=None if longest is None else int(longest),
        overall=_num(r["overall"]),
        listening=_num(r["listening"]),
        parts=parts,
        new_words=r["new_words"] if isinstance(r["new_words"], str) else None,
        mission_id=r["mission_id"],
        mission_type=r["mission_type"],
        mission_source=r["mission_source"],
        mission_tries=int(r["tries"] or 0),
        reasons=tuple((r["reasons"] or "").split(",")) if r["reasons"] else (),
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
        mission_id: str | None = None,
        evidence: str | None = None,
    ) -> None:
        """`mission_id` and `evidence` (JSON) say where these XP lines come from, so the
        ledger can be checked line by line."""

        def run(c: sqlite3.Connection) -> None:
            c.execute(
                "INSERT INTO game_state (profile_id, level, xp, streak, best_streak, last_active,"
                " total_xp, week_awarded, week_settled, realm)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT (profile_id) DO UPDATE"
                " SET level = excluded.level, xp = excluded.xp, streak = excluded.streak,"
                " realm = excluded.realm,"
                " best_streak = excluded.best_streak, last_active = excluded.last_active,"
                " total_xp = excluded.total_xp, week_awarded = excluded.week_awarded,"
                " week_settled = excluded.week_settled",
                (
                    profile_id,
                    state.level,
                    state.xp,
                    state.streak,
                    state.best_streak,
                    _iso(state.last_active),
                    state.total_xp,
                    _iso(state.week_awarded),
                    _iso(state.week_settled),
                    state.realm,
                ),
            )
            c.executemany(
                "INSERT INTO xp_events (profile_id, lesson_id, reason, detail, delta_requested,"
                " delta_applied, level_after, xp_after, created_at, mission_id, evidence)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
                        mission_id,
                        evidence,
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

    async def xp_of_lessons(
        self, lesson_ids: Sequence[str]
    ) -> dict[str, tuple[tuple[str, int], ...]]:
        """(reason, XP applied) of each lesson, in the order written: one query for a page."""
        if not lesson_ids:
            return {}
        marks = ", ".join("?" for _ in lesson_ids)
        sql = (
            "SELECT lesson_id, reason, delta_applied FROM xp_events"
            f" WHERE lesson_id IN ({marks}) ORDER BY id"
        )
        rows = await self._db.call(lambda c: c.execute(sql, tuple(lesson_ids)).fetchall())
        out: dict[str, tuple[tuple[str, int], ...]] = {}
        for r in rows:
            out[r["lesson_id"]] = (
                *out.get(r["lesson_id"], ()),
                (r["reason"], int(r["delta_applied"])),
            )
        return out

    async def find_ledger(
        self, profile_id: str, limit: int, lesson_id: str | None = None, offset: int = 0
    ) -> tuple[LedgerRow, ...]:
        """Newest first for a profile (`offset` skips that many: "Xem thêm"); in order for one
        lesson."""
        cols = (
            "lesson_id, reason, detail, delta_requested, delta_applied, level_after, xp_after,"
            " created_at, mission_id, evidence"
        )
        if lesson_id is None:
            sql = (
                f"SELECT {cols} FROM xp_events WHERE profile_id = ?"
                " ORDER BY id DESC LIMIT ? OFFSET ?"
            )
            args: tuple[object, ...] = (profile_id, limit, offset)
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

    async def moves_since(self, profile_id: str, since: str) -> tuple[tuple[str, int], ...]:
        """(when, XP applied) of every line of the book written since `since`, oldest first."""
        sql = (
            "SELECT created_at, delta_applied FROM xp_events WHERE profile_id = ?"
            " AND created_at >= ? ORDER BY id"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id, since)).fetchall())
        return tuple((str(r["created_at"]), int(r["delta_applied"])) for r in rows)

    async def count_ledger(self, profile_id: str) -> int:
        sql = "SELECT COUNT(*) FROM xp_events WHERE profile_id = ?"
        return int(await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchone()[0]))

    async def reasons_xp(
        self, profile_id: str, reasons: tuple[str, ...], start: str, end: str
    ) -> int:
        """What these reasons moved, by the ledger's own lines written in [start, end)."""
        marks = ", ".join("?" for _ in reasons)
        sql = (
            "SELECT COALESCE(SUM(delta_applied), 0) FROM xp_events WHERE profile_id = ?"
            f" AND reason IN ({marks}) AND created_at >= ? AND created_at < ?"
        )
        args = (profile_id, *reasons, start, end)
        return int(await self._db.call(lambda c: c.execute(sql, args).fetchone()[0]))

    async def badge_history(self, profile_id: str) -> tuple[LessonFacts, ...]:
        """Every finished lesson, oldest first, with what the badge families measure: a few
        fields of its metrics and report (not the whole JSON), its mission and its XP lines."""
        sql = (
            "SELECT l.started_at, l.duration_s, l.learner_turns, l.learner_seconds,"
            " l.overall, l.listening,"
            " json_extract(l.metrics_json, '$.vi_turns') AS vi_turns,"
            " json_extract(l.metrics_json, '$.longest_turn_words') AS longest_turn,"
            " json_extract(l.report_json, '$.scores.parts.pronunciation') AS pronunciation,"
            " json_extract(l.report_json, '$.scores.parts.accuracy') AS accuracy,"
            " json_extract(l.report_json, '$.scores.parts.fluency') AS fluency,"
            " json_extract(l.report_json, '$.scores.parts.range') AS range,"
            " json_extract(l.report_json, '$.ai.new_words') AS new_words,"
            " m.id AS mission_id, m.type AS mission_type, m.source AS mission_source,"
            " COALESCE(m.tries, 0) AS tries,"
            " (SELECT group_concat(e.reason) FROM xp_events e WHERE e.lesson_id = l.id) AS reasons"
            " FROM lessons l LEFT JOIN missions m ON m.id = l.mission_id"
            " WHERE l.profile_id = ? AND l.status != 'active' ORDER BY l.started_at"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchall())
        return tuple(_lesson_facts(r) for r in rows)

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

    async def missions_passed(
        self, profile_id: str, start: str, end: str, mission_type: str | None = None
    ) -> int:
        """Missions passed in lessons that started in [start, end), of one type or of any."""
        marks = ", ".join("?" for _ in PASSED_REASONS)
        sql = (
            "SELECT COUNT(*) FROM xp_events e JOIN lessons l ON l.id = e.lesson_id"
            " LEFT JOIN missions m ON m.id = l.mission_id"
            f" WHERE e.profile_id = ? AND e.reason IN ({marks})"
            " AND l.started_at >= ? AND l.started_at < ? AND (? IS NULL OR m.type = ?)"
        )
        args = (profile_id, *PASSED_REASONS, start, end, mission_type, mission_type)
        return int(await self._db.call(lambda c: c.execute(sql, args).fetchone()[0]))

    async def reason_xp(self, profile_id: str, reason: str, start: str, end: str) -> int:
        """XP one reason has moved in lessons that started in [start, end)."""
        sql = (
            "SELECT COALESCE(SUM(e.delta_applied), 0) FROM xp_events e"
            " JOIN lessons l ON l.id = e.lesson_id WHERE e.profile_id = ? AND e.reason = ?"
            " AND l.started_at >= ? AND l.started_at < ?"
        )
        args = (profile_id, reason, start, end)
        return int(await self._db.call(lambda c: c.execute(sql, args).fetchone()[0]))

    async def has_event(self, profile_id: str, reason: str, detail: str) -> bool:
        sql = "SELECT 1 FROM xp_events WHERE profile_id = ? AND reason = ? AND detail = ? LIMIT 1"
        args = (profile_id, reason, detail)
        return bool(await self._db.call(lambda c: c.execute(sql, args).fetchone()))

    async def has_reason(self, profile_id: str, reason: str) -> bool:
        """Whether this learner's ledger has a line of this kind at all (paid-once rewards)."""
        sql = "SELECT 1 FROM xp_events WHERE profile_id = ? AND reason = ? LIMIT 1"
        args = (profile_id, reason)
        return bool(await self._db.call(lambda c: c.execute(sql, args).fetchone()))

    async def has_mission_reason(self, mission_id: str, *reasons: str) -> bool:
        """Whether a lesson of this mission already wrote a line of one of these kinds. The
        book is asked, not a counter: a counter can run ahead of the book (a grade that failed
        half way) and is not kept with the lesson (a lesson counted again at the next start)."""
        marks = ", ".join("?" for _ in reasons)
        sql = (
            "SELECT 1 FROM xp_events x LEFT JOIN lessons l ON l.id = x.lesson_id"
            f" WHERE (x.mission_id = ? OR l.mission_id = ?) AND x.reason IN ({marks}) LIMIT 1"
        )
        args = (mission_id, mission_id, *reasons)
        return bool(await self._db.call(lambda c: c.execute(sql, args).fetchone()))

    async def ungraded(self, profile_id: str, start: str, end: str, tries: int) -> int:
        """Lessons in [start, end) whose grade (and so their XP) is still to come."""
        sql = (
            "SELECT COUNT(*) FROM lessons WHERE profile_id = ? AND started_at >= ?"
            " AND started_at < ? AND (status IN ('active', 'recorded')"
            " OR (status = 'failed' AND eval_attempts < ?))"
        )
        args = (profile_id, start, end, tries)
        return int(await self._db.call(lambda c: c.execute(sql, args).fetchone()[0]))

    async def week_lessons(self, profile_id: str, start: str, end: str) -> tuple[WeekRow, ...]:
        """Each lesson that started in [start, end): when, how long the learner spoke, how many
        missions it passed, and whether it counted as practice at all."""
        passed = ", ".join("?" for _ in PASSED_REASONS)
        skipped = ", ".join("?" for _ in NOT_PRACTICE_REASONS)
        events = "SELECT COUNT(*) FROM xp_events e WHERE e.lesson_id = l.id AND e.reason"
        sql = (
            f"SELECT l.started_at, l.learner_seconds, ({events} IN ({passed})) AS passed,"
            f" ({events} NOT IN ({skipped})) AS counted"
            " FROM lessons l WHERE l.profile_id = ? AND l.started_at >= ? AND l.started_at < ?"
        )
        args = (*PASSED_REASONS, *NOT_PRACTICE_REASONS, profile_id, start, end)
        rows = await self._db.call(lambda c: c.execute(sql, args).fetchall())
        return tuple(
            WeekRow(
                r["started_at"], float(r["learner_seconds"]), int(r["passed"]), bool(r["counted"])
            )
            for r in rows
        )

    async def migrate_curve(self, at: str) -> int:
        """XP earned before the band bars keeps its worth: it is placed on the bar of the
        learner's band (from the profile's level), once. Returns how many profiles moved."""

        def run(c: sqlite3.Connection) -> int:
            rows = c.execute(
                "SELECT g.profile_id, g.level, g.xp, g.total_xp, p.cefr FROM game_state g"
                " JOIN profiles p ON p.id = g.profile_id WHERE g.realm IS NULL"
            ).fetchall()
            for row in rows:
                total = row["total_xp"] or (
                    sum(_old_needed(n) for n in range(1, row["level"])) + row["xp"]
                )
                realm = band_of(row["cefr"])
                level, xp = migrate_level(total, realm)
                c.execute(
                    "UPDATE game_state SET level = ?, xp = ?, total_xp = ?, realm = ?"
                    " WHERE profile_id = ?",
                    (level, xp, total, realm, row["profile_id"]),
                )
                c.execute(
                    "INSERT INTO xp_events (profile_id, lesson_id, reason, detail, delta_requested,"
                    " delta_applied, level_after, xp_after, created_at)"
                    " VALUES (?, NULL, 'migrated', ?, 0, 0, ?, ?, ?)",
                    (row["profile_id"], f"{row['level']}→{level}", level, xp, at),
                )
            return len(rows)

        return await self._db.call(run)
