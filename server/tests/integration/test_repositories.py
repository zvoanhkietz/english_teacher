"""Profile and lesson storage on a real (in-memory) SQLite database."""

import pytest

from tutor.learner.models import Lesson, LessonEnd, Mistake, Profile, Turn
from tutor.learner.sqlite_repository import (
    MAX_FACTS_PER_PROFILE,
    SqliteLessonRepository,
    SqliteProfileRepository,
)
from tutor.store.db import Database


@pytest.fixture
async def repos():
    db = Database(None)
    await db.migrate()
    yield SqliteProfileRepository(db), SqliteLessonRepository(db)
    db.close()


KIET = Profile(id="p1", name="Kiệt", kind="adult", created_at="2026-12-01T00:00:00+00:00")


async def finished(lessons, lesson_id, started, recap=""):
    await lessons.create(Lesson(id=lesson_id, profile_id="p1", started_at=started))
    await lessons.finish(LessonEnd(lesson_id, started, 120.0, "recorded", 4, 60.0, recap, "B1"))


async def test_profile_crud(repos):
    profiles, _ = repos
    assert await profiles.find_all() == ()
    await profiles.create(KIET)
    assert await profiles.find_by_id("p1") == KIET
    renamed = await profiles.update(
        Profile(**{**{f: getattr(KIET, f) for f in KIET.__slots__}, "name": "Kiet", "cefr": "B1"})
    )
    assert (await profiles.find_by_id("p1")) == renamed
    assert await profiles.delete("p1") is True
    assert await profiles.delete("p1") is False
    assert await profiles.find_by_id("p1") is None


async def test_lesson_turns_and_mistakes_round_trip(repos):
    profiles, lessons = repos
    await profiles.create(KIET)
    await lessons.create(Lesson(id="l1", profile_id="p1", started_at="2026-12-01T10:00:00+00:00"))
    await lessons.append_turn(Turn("l1", 1, "teacher", "Hi Kiet!"))
    await lessons.append_turn(
        Turn("l1", 2, "learner", "I go market", "en", 2.5, 3, 0.8, 900, interrupted=False)
    )
    await lessons.append_event("l1", "hint", 12.0)
    await lessons.append_mistake(
        Mistake("l1", "p1", "grammar", "I went to the market.", "now", "I go market", "quá khứ")
    )
    await lessons.finish(LessonEnd("l1", "2026-12-01T10:05:00+00:00", 300.0, "recorded", 1, 2.5))
    lesson = await lessons.find_by_id("l1")
    assert lesson.status == "recorded" and lesson.duration_s == 300.0 and lesson.learner_turns == 1
    turns = await lessons.find_turns("l1")
    assert [t.who for t in turns] == ["teacher", "learner"] and turns[1].latency_ms == 900
    assert (await lessons.find_mistakes("l1"))[0].why_vi == "quá khứ"
    assert await lessons.find_by_id("nope") is None


async def test_history_is_paged_newest_first_and_hides_the_active_lesson(repos):
    profiles, lessons = repos
    await profiles.create(KIET)
    for i in range(1, 4):
        await finished(lessons, f"l{i}", f"2026-12-0{i}T10:00:00+00:00")
    await lessons.create(Lesson(id="live", profile_id="p1", started_at="2026-12-09T10:00:00+00:00"))
    page1, total = await lessons.find_by_profile("p1", page=1, limit=2)
    assert total == 3 and [x.id for x in page1] == ["l3", "l2"]
    page2, _ = await lessons.find_by_profile("p1", page=2, limit=2)
    assert [x.id for x in page2] == ["l1"]


async def test_memory_queries_recaps_recurring_mistakes_and_facts(repos):
    profiles, lessons = repos
    await profiles.create(KIET)
    await finished(lessons, "l1", "2026-12-01T10:00:00+00:00", recap="Talked about AWS.")
    await finished(lessons, "l2", "2026-12-02T10:00:00+00:00", recap="Talked about family.")
    await finished(lessons, "l3", "2026-12-03T10:00:00+00:00")
    assert await lessons.find_recent_recaps("p1", 2) == (
        "Talked about family.",
        "Talked about AWS.",
    )
    for lesson_id, better in (
        ("l1", "I really love it."),
        ("l2", "I really love it!"),
        ("l2", "x"),
    ):
        await lessons.append_mistake(
            Mistake(lesson_id, "p1", "phrasing", better, "now", "I very love")
        )
    recurring = await lessons.find_recurring_mistakes("p1", 5)
    assert [(m.better, m.count) for m in recurring] == [("I really love it!", 2)]  # newest wording
    await lessons.add_fact("p1", "l1", "Daughter Helen is 8.", "now")
    await lessons.add_fact("p1", "l2", "daughter helen is 8", "now")  # same fact, other spelling
    await lessons.add_fact("p1", "l2", "Works with AWS.", "now")
    assert await lessons.find_facts("p1", 10) == ("Works with AWS.", "Daughter Helen is 8.")


async def test_a_mistake_said_twice_in_one_lesson_is_not_recurring(repos):
    profiles, lessons = repos
    await profiles.create(KIET)
    await finished(lessons, "l1", "2026-12-01T10:00:00+00:00")
    for better in ("I went home.", "I went home!"):
        await lessons.append_mistake(Mistake("l1", "p1", "grammar", better, "now", "I go home"))
    assert await lessons.find_recurring_mistakes("p1", 5) == ()


async def test_only_the_newest_facts_are_kept(repos):
    profiles, lessons = repos
    await profiles.create(KIET)
    await finished(lessons, "l1", "2026-12-01T10:00:00+00:00")
    for i in range(MAX_FACTS_PER_PROFILE + 5):
        await lessons.add_fact("p1", "l1", f"fact number {i}", "now")
    facts = await lessons.find_facts("p1", 100)
    assert (
        len(facts) == MAX_FACTS_PER_PROFILE
        and facts[0] == f"fact number {MAX_FACTS_PER_PROFILE + 4}"
    )


async def test_deleting_a_profile_removes_everything_and_stale_lessons_are_closed(repos):
    profiles, lessons = repos
    await profiles.create(KIET)
    await lessons.create(Lesson(id="l1", profile_id="p1", started_at="2026-12-01T10:00:00+00:00"))
    await lessons.append_turn(Turn("l1", 1, "learner", "hello"))
    assert await lessons.close_stale("2026-12-01T11:00:00+00:00") == 1
    assert (await lessons.find_by_id("l1")).status == "recorded"
    await profiles.delete("p1")
    assert await lessons.find_by_id("l1") is None and await lessons.find_turns("l1") == ()


async def test_a_lesson_cut_off_by_a_crash_gets_its_counts_and_an_estimated_length():
    from tutor.learner.models import Lesson, Profile, Turn
    from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
    from tutor.store.db import Database

    db = Database(None)
    await db.migrate()
    profiles, lessons = SqliteProfileRepository(db), SqliteLessonRepository(db)
    await profiles.create(Profile("p", "Kiet", "adult", "t"))
    await lessons.create(Lesson("l", "p", "2026-12-01T10:00:00+00:00"))
    await lessons.append_turn(Turn("l", 1, "teacher", "one two three four five", words=5))
    await lessons.append_turn(Turn("l", 2, "learner", "hi", seconds=3.0, latency_ms=1000))
    assert await lessons.close_stale("2026-12-01T11:00:00+00:00") == 1
    stale = await lessons.find_by_id("l")
    assert (stale.status, stale.learner_turns, stale.learner_seconds) == ("recorded", 1, 3.0)
    assert stale.duration_s == 2.0 + 3.0 + 1.0
    db.close()


async def test_the_upgrade_to_effort_rules_closes_the_weeks_before_it():
    """V10: weeks played under the old rules are never charged under the new ones."""
    import sqlite3
    import tempfile
    from pathlib import Path

    from tutor.store.migrations import MIGRATIONS

    path = Path(tempfile.mkdtemp()) / "old.db"
    db = Database(path)
    await db.migrate(MIGRATIONS[:9])
    await db.call(
        lambda c: c.execute(
            "INSERT INTO profiles (id, name, kind, created_at) VALUES ('p', 'K', 'adult', 't')"
        )
    )
    await db.call(lambda c: c.execute("INSERT INTO game_state (profile_id) VALUES ('p')"))
    await db.migrate()
    db.close()
    row = sqlite3.connect(path).execute("SELECT week_settled FROM game_state").fetchone()
    from datetime import date, timedelta

    today = date.today()
    assert row[0] == (today - timedelta(days=today.weekday() + 7)).isoformat()
