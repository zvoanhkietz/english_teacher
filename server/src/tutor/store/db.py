"""SQLite on one dedicated thread (a connection must not hop threads), with numbered migrations.

Everything goes through `await db.call(fn)`: `fn` gets the connection and runs in a transaction
that commits when it returns and rolls back when it raises. `path=None` is an in-memory database
(tests, fake mode).
"""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import structlog

from tutor.errors import StorageError
from tutor.store.migrations import MIGRATIONS

log = structlog.get_logger(__name__)


class Database:
    def __init__(self, path: Path | None) -> None:
        self._path = path
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="db")
        self._conn: Future[sqlite3.Connection] = self._pool.submit(self._open)

    def _open(self) -> sqlite3.Connection:
        if self._path is not None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self._path) if self._path is not None else ":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        if self._path is not None:
            conn.execute("PRAGMA journal_mode = WAL")
        return conn

    async def call[R](self, fn: Callable[[sqlite3.Connection], R]) -> R:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._pool, lambda: self._in_transaction(fn))

    def _in_transaction[R](self, fn: Callable[[sqlite3.Connection], R]) -> R:
        try:
            conn = self._conn.result()
            with conn:  # commit on return, roll back on error
                return fn(conn)
        except (sqlite3.Error, OSError, ValueError) as exc:  # ValueError: unencodable text
            raise StorageError(str(exc)) from exc

    async def migrate(self, migrations: tuple[tuple[str, ...], ...] = MIGRATIONS) -> int:
        """Run the migrations this database has not seen yet; returns the schema version."""

        def run(conn: sqlite3.Connection) -> int:
            current = int(conn.execute("PRAGMA user_version").fetchone()[0])
            for version in range(current + 1, len(migrations) + 1):
                _apply(conn, migrations[version - 1], version)
                log.info("store.migrated", version=version)
            return max(current, len(migrations))

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._pool, lambda: self._guarded(run))

    def _guarded[R](self, fn: Callable[[sqlite3.Connection], R]) -> R:
        try:
            return fn(self._conn.result())
        except (sqlite3.Error, OSError) as exc:
            raise StorageError(str(exc)) from exc

    def close(self) -> None:
        def shut() -> None:
            if self._conn.done() and not self._conn.exception():
                self._conn.result().close()

        self._pool.submit(shut)
        self._pool.shutdown(wait=True)


def _apply(conn: sqlite3.Connection, statements: tuple[str, ...], version: int) -> None:
    """One schema step, all or nothing (SQLite DDL is transactional)."""
    conn.execute("BEGIN")
    try:
        for statement in statements:
            conn.execute(statement)
        conn.execute(f"PRAGMA user_version = {int(version)}")
    except sqlite3.Error:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
