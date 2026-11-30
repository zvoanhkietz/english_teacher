import sqlite3

import pytest

from tutor.errors import StorageError
from tutor.store.db import Database
from tutor.store.migrations import MIGRATIONS


async def version(db: Database) -> int:
    return await db.call(lambda c: c.execute("PRAGMA user_version").fetchone()[0])


async def tables(db: Database) -> set[str]:
    rows = await db.call(
        lambda c: c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    )
    return {r["name"] for r in rows}


async def test_migrate_creates_the_schema_and_is_idempotent():
    db = Database(None)
    assert await db.migrate() == len(MIGRATIONS)
    assert {"profiles", "lessons", "turns", "lesson_events", "mistakes", "facts"} <= await tables(
        db
    )
    assert await db.migrate() == len(MIGRATIONS)  # nothing left to do
    assert await version(db) == len(MIGRATIONS)
    db.close()


async def test_a_failing_migration_rolls_back_and_keeps_the_version():
    db = Database(None)
    bad = (("CREATE TABLE ok (id INTEGER)",), ("CREATE TABLE half (id INTEGER)", "NOT SQL"))
    with pytest.raises(StorageError):
        await db.migrate(bad)
    assert await version(db) == 1
    assert "half" not in await tables(db)  # the whole step was rolled back
    db.close()


async def test_deleting_a_profile_deletes_its_lessons(tmp_path):
    db = Database(tmp_path / "sub" / "tutor.db")  # parent folder is created
    await db.migrate()

    def seed(c: sqlite3.Connection) -> None:
        c.execute(
            "INSERT INTO profiles (id, name, kind, created_at)"
            " VALUES ('p1', 'Kiet', 'adult', 'now')"
        )
        c.execute("INSERT INTO lessons (id, profile_id, started_at) VALUES ('l1', 'p1', 'now')")
        c.execute("INSERT INTO turns (lesson_id, seq, who, text) VALUES ('l1', 1, 'learner', 'hi')")

    await db.call(seed)
    await db.call(lambda c: c.execute("DELETE FROM profiles WHERE id = 'p1'"))
    assert await db.call(lambda c: c.execute("SELECT COUNT(*) FROM turns").fetchone()[0]) == 0
    db.close()


async def test_sql_errors_become_storage_errors_and_roll_back():
    db = Database(None)
    await db.migrate()

    def broken(c: sqlite3.Connection) -> None:
        c.execute(
            "INSERT INTO profiles (id, name, kind, created_at) VALUES ('p1', 'A', 'adult', 'now')"
        )
        c.execute("INSERT INTO nope VALUES (1)")

    with pytest.raises(StorageError):
        await db.call(broken)
    assert await db.call(lambda c: c.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]) == 0
    db.close()
