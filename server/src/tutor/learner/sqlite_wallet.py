"""SQLite storage for wallets and courses. Every change of money is one transaction that writes
the new balance and its ledger line together, so the two never disagree."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import date

from tutor.errors import ValidationFailed
from tutor.learner.tuition import FREE_GRANT, Course, Statement
from tutor.store.db import Database

_COURSE_COLUMNS = (
    "id, profile_id, goal_cefr, months, days_per_week, start_band, tuition, started_on, ends_on,"
    " status, extended AS extra_days, attempts, best_score, last_exam_on, created_at"
)


@dataclass(frozen=True, slots=True)
class WalletEvent:
    id: int
    kind: str  # grant | course_deposit | refund | ai_fee
    amount: int
    balance_after: int
    course_id: str | None
    lesson_id: str | None
    detail: str
    created_at: str


@dataclass(frozen=True, slots=True)
class SettledCourse:
    course: Course
    statement: Statement | None
    settled_at: str | None


def _course(row: sqlite3.Row) -> Course:
    return _course_from(dict(row))


def _statement(raw: str | None) -> Statement | None:
    if not raw:
        return None
    from tutor.learner.tuition import Line

    data = json.loads(raw)
    lines = tuple(Line(x["label_vi"], int(x["amount"])) for x in data["lines"])
    return Statement(data["outcome"], lines, int(data["refund"]), data["reason_vi"])


def _move(
    c: sqlite3.Connection,
    profile_id: str,
    kind: str,
    amount: int,
    at: str,
    course_id: str | None = None,
    lesson_id: str | None = None,
    detail: str = "",
) -> int:
    """Change the balance by `amount` and write the ledger line. Returns the new balance."""
    row = c.execute("SELECT balance FROM wallets WHERE profile_id = ?", (profile_id,)).fetchone()
    balance = int(row["balance"]) + amount
    if balance < 0:
        raise ValidationFailed("not enough credit")
    c.execute("UPDATE wallets SET balance = ? WHERE profile_id = ?", (balance, profile_id))
    c.execute(
        "INSERT INTO wallet_events (profile_id, kind, amount, balance_after, course_id,"
        " lesson_id, detail, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (profile_id, kind, amount, balance, course_id, lesson_id, detail, at),
    )
    return balance


def _ensure(c: sqlite3.Connection, profile_id: str, at: str) -> None:
    if c.execute("SELECT 1 FROM wallets WHERE profile_id = ?", (profile_id,)).fetchone():
        return
    c.execute("INSERT INTO wallets (profile_id, balance) VALUES (?, 0)", (profile_id,))
    _move(c, profile_id, "grant", FREE_GRANT, at, detail="Credit tặng khi dùng thử")


class SqliteWalletRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    # ---------- wallet ----------
    async def balance(self, profile_id: str, at: str) -> int:
        """The balance; a profile seen for the first time gets the free credit."""

        def run(c: sqlite3.Connection) -> int:
            _ensure(c, profile_id, at)
            sql = "SELECT balance FROM wallets WHERE profile_id = ?"
            return int(c.execute(sql, (profile_id,)).fetchone()["balance"])

        return await self._db.call(run)

    async def events(
        self, profile_id: str, limit: int, before: int | None = None
    ) -> tuple[WalletEvent, ...]:
        """Newest first; `before` (an event id) pages back to older ones."""
        sql = (
            "SELECT id, kind, amount, balance_after, course_id, lesson_id, detail, created_at"
            " FROM wallet_events WHERE profile_id = ? AND id < ? ORDER BY id DESC LIMIT ?"
        )
        args = (profile_id, before if before is not None else 2**62, limit)
        rows = await self._db.call(lambda c: c.execute(sql, args).fetchall())
        return tuple(WalletEvent(**dict(r)) for r in rows)

    async def charge_lesson(self, profile_id: str, lesson_id: str, amount: int, at: str) -> int:
        """The AI fee of a lesson without a course, from the wallet, once. Returns what was
        taken (never more than the balance)."""

        def run(c: sqlite3.Connection) -> int:
            _ensure(c, profile_id, at)
            if c.execute(
                "SELECT 1 FROM wallet_events WHERE lesson_id = ? AND kind = 'ai_fee'", (lesson_id,)
            ).fetchone():
                return 0
            row = c.execute("SELECT balance FROM wallets WHERE profile_id = ?", (profile_id,))
            taken = min(amount, int(row.fetchone()["balance"]))
            if taken > 0:
                _move(
                    c, profile_id, "ai_fee", -taken, at, lesson_id=lesson_id, detail="Phí dùng AI"
                )
            return taken

        return await self._db.call(run)

    async def lesson_paid(self, lesson_id: str) -> bool:
        """Whether this lesson's AI fee was taken, from the wallet or a course."""
        sql = (
            "SELECT EXISTS (SELECT 1 FROM wallet_events WHERE lesson_id = ? AND kind = 'ai_fee')"
            " OR EXISTS (SELECT 1 FROM course_events WHERE lesson_id = ? AND kind = 'ai_fee')"
        )
        args = (lesson_id, lesson_id)
        return bool(await self._db.call(lambda c: c.execute(sql, args).fetchone()[0]))

    async def set_extended(self, course_id: str, ends_on: date, days: int) -> None:
        """The one extension: the new end, and how many days it added (column `extended`)."""
        sql = (
            "UPDATE courses SET extended = ?, ends_on = ? WHERE id = ? AND status = 'active'"
            " AND extended = 0"
        )
        await self._db.call(lambda c: c.execute(sql, (days, ends_on.isoformat(), course_id)))

    async def record_attempt(self, course_id: str, score: int, day: date) -> None:
        """One more try at the final exam: counted in the database, never from a stale copy."""
        sql = (
            "UPDATE courses SET attempts = attempts + 1, best_score = MAX(COALESCE(best_score, 0),"
            " ?), last_exam_on = ? WHERE id = ? AND status = 'active'"
        )
        await self._db.call(lambda c: c.execute(sql, (score, day.isoformat(), course_id)))

    async def charged_since(self, profile_id: str, start: str, end: str) -> int:
        """Lessons that paid the AI fee in [start, end), from the wallet or a course."""
        sql = (
            "SELECT (SELECT COUNT(*) FROM wallet_events WHERE profile_id = ? AND kind = 'ai_fee'"
            " AND created_at >= ? AND created_at < ?) + (SELECT COUNT(*) FROM course_events e"
            " JOIN courses k ON k.id = e.course_id WHERE k.profile_id = ? AND e.kind = 'ai_fee'"
            " AND e.amount > 0 AND e.created_at >= ? AND e.created_at < ?)"
        )
        args = (profile_id, start, end, profile_id, start, end)
        return int(await self._db.call(lambda c: c.execute(sql, args).fetchone()[0]))

    async def spend(self, profile_id: str, kind: str, amount: int, at: str, detail: str) -> int:
        """Pay `amount` from the wallet for something bought (refused when it does not cover
        it). Returns the new balance."""

        def run(c: sqlite3.Connection) -> int:
            _ensure(c, profile_id, at)
            return _move(c, profile_id, kind, -amount, at, detail=detail)

        return await self._db.call(run)

    async def count_since(self, profile_id: str, kind: str, start: str, end: str) -> int:
        """Wallet lines of one kind in [start, end)."""
        sql = (
            "SELECT COUNT(*) FROM wallet_events WHERE profile_id = ? AND kind = ?"
            " AND created_at >= ? AND created_at < ?"
        )
        args = (profile_id, kind, start, end)
        return int(await self._db.call(lambda c: c.execute(sql, args).fetchone()[0]))

    # ---------- courses ----------
    async def start_course(self, course: Course, at: str) -> None:
        """Pay the tuition from the wallet and open the course, in one step."""

        def run(c: sqlite3.Connection) -> None:
            _ensure(c, course.profile_id, at)
            fields = asdict(course)
            extra = fields.pop("extra_days")
            values = {
                **fields,
                "extended": extra,  # the column keeps its old name: days added, 0 = none
                "started_on": course.started_on.isoformat(),
                "ends_on": course.ends_on.isoformat(),
                "last_exam_on": None,
            }
            cols = ", ".join(values)
            marks = ", ".join("?" for _ in values)
            try:
                c.execute(f"INSERT INTO courses ({cols}) VALUES ({marks})", tuple(values.values()))
            except sqlite3.IntegrityError as exc:
                raise ValidationFailed("a course is already running") from exc
            detail = f"Khoá {course.goal_cefr}, {course.months} tháng"
            _move(
                c, course.profile_id, "course_deposit", -course.tuition, at, course.id, None, detail
            )

        await self._db.call(run)

    async def find_active(self, profile_id: str) -> Course | None:
        sql = f"SELECT {_COURSE_COLUMNS} FROM courses WHERE profile_id = ? AND status = 'active'"
        row = await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchone())
        return _course(row) if row else None

    async def find_course(self, course_id: str) -> Course | None:
        sql = f"SELECT {_COURSE_COLUMNS} FROM courses WHERE id = ?"
        row = await self._db.call(lambda c: c.execute(sql, (course_id,)).fetchone())
        return _course(row) if row else None

    async def history(self, profile_id: str) -> tuple[SettledCourse, ...]:
        sql = (
            f"SELECT {_COURSE_COLUMNS}, statement, settled_at FROM courses WHERE profile_id = ?"
            " ORDER BY created_at DESC, rowid DESC"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchall())
        out = []
        for r in rows:
            f = dict(r)
            statement, settled = f.pop("statement"), f.pop("settled_at")
            out.append(SettledCourse(_course_from(f), _statement(statement), settled))
        return tuple(out)

    async def add_event(
        self,
        course_id: str,
        kind: str,
        amount: int,
        at: str,
        lesson_id: str | None = None,
        detail: str = "",
    ) -> bool:
        """A payment from the course's fund; a lesson pays each kind once. Returns whether it
        was written."""

        def run(c: sqlite3.Connection) -> bool:
            if (
                lesson_id is not None
                and c.execute(
                    "SELECT 1 FROM course_events WHERE lesson_id = ? AND kind = ?",
                    (lesson_id, kind),
                ).fetchone()
            ):
                return False
            c.execute(
                "INSERT INTO course_events (course_id, kind, amount, lesson_id, detail, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (course_id, kind, amount, lesson_id, detail, at),
            )
            return True

        return await self._db.call(run)

    async def spent(self, course_id: str, kind: str) -> int:
        sql = "SELECT COALESCE(SUM(amount), 0) FROM course_events WHERE course_id = ? AND kind = ?"
        return int(await self._db.call(lambda c: c.execute(sql, (course_id, kind)).fetchone()[0]))

    async def settle(self, course: Course, statement: Statement, at: str) -> bool:
        """Close the course with its statement and pay the refund into the wallet, once.
        Returns False when it was already settled."""
        payload = json.dumps(asdict(statement), ensure_ascii=False)

        def run(c: sqlite3.Connection) -> bool:
            done = c.execute(
                "UPDATE courses SET status = ?, statement = ?, settled_at = ?"
                " WHERE id = ? AND status = 'active'",
                (statement.outcome, payload, at, course.id),
            ).rowcount
            if not done:
                return False
            if statement.refund > 0:
                _move(
                    c,
                    course.profile_id,
                    "refund",
                    statement.refund,
                    at,
                    course.id,
                    None,
                    statement.reason_vi,
                )
            return True

        return await self._db.call(run)


def _course_from(fields: dict[str, object]) -> Course:
    started, ends, last = fields["started_on"], fields["ends_on"], fields["last_exam_on"]
    return Course(
        **{
            **fields,  # type: ignore[arg-type]
            "started_on": date.fromisoformat(str(started)),
            "ends_on": date.fromisoformat(str(ends)),
            "last_exam_on": date.fromisoformat(str(last)) if last else None,
        }
    )
