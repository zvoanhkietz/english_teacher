"""What the history list shows of each lesson: its mission, how it went and the XP it moved."""

from tutor.learner.lesson_marks import LessonMark, mark_of
from tutor.learner.missions import Mission
from tutor.learner.sqlite_game import SqliteGameRepository
from tutor.store.db import Database


def mission(**kw) -> Mission:
    base = dict(
        id="m1",
        profile_id="p",
        type="story_build",
        title_en="A trip",
        title_vi="Kể chuyện chuyến đi",
        created_at="2026-12-04T00:00:00+00:00",
    )
    return Mission(**{**base, **kw})


def test_a_free_talk_has_no_mission_and_counts_its_xp():
    assert mark_of(None, (("free_practice", 12),)) == LessonMark(xp=12)


def test_a_passed_mission_says_so_with_its_xp():
    m = mark_of(mission(), (("mission_done", 40), ("daily_set", 30)))
    assert (m.title_vi, m.mission_type, m.outcome, m.xp) == (
        "Kể chuyện chuyến đi",
        "story_build",
        "passed",
        70,
    )


def test_a_failed_or_abandoned_mission_says_so():
    assert mark_of(mission(), (("mission_failed", -12),)).outcome == "failed"
    assert mark_of(mission(), (("mission_abandoned", -35),)).outcome == "abandoned"
    # played in full, short of the mark: its own outcome, with the half it paid
    close = mark_of(mission(), (("mission_complete", 20),))
    assert (close.outcome, close.xp) == ("complete", 20)


def test_an_exam_is_marked_as_one():
    m = mark_of(mission(kind="placement", source="exam"), (("placement_done", 0),))
    assert m.exam and m.outcome == "passed"


def test_a_lesson_without_xp_lines_has_no_xp():
    assert mark_of(mission(), ()) == LessonMark(
        "Kể chuyện chuyến đi", "story_build", False, None, None
    )


async def test_the_xp_lines_of_many_lessons_come_in_one_query():
    db = Database(None)
    await db.migrate()

    def seed(c):
        c.execute("PRAGMA foreign_keys = OFF")  # only the XP lines matter here
        c.executemany(
            "INSERT INTO xp_events (profile_id, lesson_id, reason, detail, delta_requested,"
            " delta_applied, level_after, xp_after, created_at)"
            " VALUES ('p', ?, ?, '', 0, ?, 1, 0, '')",
            [
                ("l1", "mission_done", 40),
                ("l1", "daily_set", 30),
                ("l2", "free_practice", 5),
                ("l3", "free_practice", 9),
            ],
        )

    await db.call(seed)
    got = await SqliteGameRepository(db).xp_of_lessons(("l1", "l2", "nope"))
    assert got == {"l1": (("mission_done", 40), ("daily_set", 30)), "l2": (("free_practice", 5),)}
    assert await SqliteGameRepository(db).xp_of_lessons(()) == {}
    db.close()
