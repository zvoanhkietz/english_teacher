import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from tutor.errors import NotFoundError, StorageError
from tutor.learner.recorder import LearnerTurnStats, NullRecorder
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
from tutor.store.db import Database


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
async def env():
    db = Database(None)
    await db.migrate()
    clock = Clock()
    ids = iter(f"id{i}" for i in range(100))
    service = LearnerService(
        SqliteProfileRepository(db), SqliteLessonRepository(db), clock, lambda: next(ids)
    )
    yield service, clock
    await service.aclose()
    db.close()


async def test_profiles_are_created_updated_and_deleted(env):
    service, _ = env
    kiet = await service.create_profile("  Kiet ", "adult", occupation=" engineer ")
    assert (kiet.name, kiet.occupation, kiet.id) == ("Kiet", "engineer", "id0")
    assert (await service.update_profile(kiet.id, name=" Kiệt ", daily_goal_min=15)).name == "Kiệt"
    assert [p.daily_goal_min for p in await service.list_profiles()] == [15]
    await service.delete_profile(kiet.id)
    with pytest.raises(NotFoundError):
        await service.get_profile(kiet.id)
    with pytest.raises(NotFoundError):
        await service.delete_profile(kiet.id)


async def test_a_whole_lesson_is_recorded_in_order(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    rec = service.recorder()
    info = await rec.begin(kiet.id, None)
    assert "name: Kiet | adult" in info.profile_text and "first lesson" in info.profile_text
    rec.teacher_turn("Hi Kiet! How are you?", interrupted=False)
    clock.advance(12)
    rec.learner_turn("I very love code", LearnerTurnStats("en", 3.2, 0.82, 900))
    rec.mistake("phrasing", "I very love", "I really love code.", "không dùng very với love")
    rec.note("Works as a software engineer.")
    rec.event("hint")
    rec.level("B1", 0.7)
    clock.advance(48)
    rec.teacher_turn("Great work today, see you!", interrupted=False, closing=True)
    lesson_id = await rec.finish()
    assert lesson_id == info.lesson_id and await rec.finish() is None  # closed once

    detail = await service.lesson_detail(lesson_id)
    assert [(t.seq, t.who) for t in detail.turns] == [
        (1, "teacher"),
        (2, "learner"),
        (3, "teacher"),
    ]
    assert detail.turns[1].words == 4 and detail.turns[1].latency_ms == 900
    assert detail.mistakes[0].better == "I really love code."
    lesson = detail.lesson
    assert (lesson.status, lesson.duration_s, lesson.learner_turns) == ("recorded", 60.0, 1)
    assert lesson.learner_seconds == 3.2 and lesson.recap == "Great work today, see you!"
    assert (await service.get_profile(kiet.id)).cefr == "B1"  # confident level guess is kept

    home = await service.home(kiet.id)
    assert home.total_lessons == 1 and home.recent[0].id == lesson_id
    second = await service.recorder().begin(kiet.id, None)  # the teacher remembers next time
    assert "Great work today" in second.profile_text
    assert "Works as a software engineer." in second.profile_text
    assert "level: B1" in second.profile_text


async def test_an_unsure_level_guess_does_not_change_the_profile(env):
    service, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    rec = service.recorder()
    await rec.begin(kiet.id, None)
    rec.level("C1", 0.3)
    await rec.finish()
    assert (await service.get_profile(kiet.id)).cefr is None


async def test_storage_trouble_never_breaks_the_lesson(env):
    service, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    rec = service.recorder()
    await rec.begin(kiet.id, None)

    async def broken(_turn):
        raise StorageError("disk full")

    service.lessons.append_turn = broken  # type: ignore[method-assign]
    rec.learner_turn("hello there", LearnerTurnStats())
    rec.event("hint")
    assert await rec.finish() is not None  # still closes cleanly


async def test_unknown_profile_and_null_recorder(env):
    service, _ = env
    with pytest.raises(NotFoundError):
        await service.recorder().begin("ghost", None)
    with pytest.raises(NotFoundError):
        await service.lesson_detail("ghost")
    null = NullRecorder()
    assert (await null.begin("x", None)).lesson_id is None
    null.learner_turn("x", LearnerTurnStats())
    null.teacher_turn("x", False)
    null.retract_learner_turn()
    null.mistake("grammar", "a", "b", "c")
    null.note("x")
    null.event("hint")
    null.level("A2", 0.9)
    assert await null.finish() is None


async def test_recording_calls_before_a_lesson_are_ignored_and_stale_lessons_closed(env):
    service, _ = env
    rec = service.recorder()
    rec.learner_turn("nobody is listening", LearnerTurnStats())
    rec.retract_learner_turn()
    rec.teacher_turn("x", False)
    rec.mistake("grammar", "a", "b", "c")
    rec.note("x")
    rec.event("hint")
    rec.level("A1", 1.0)
    kiet = await service.create_profile("Kiet", "adult")
    await service.recorder().begin(kiet.id, None)  # never finished: the server "crashed"
    await service.startup()
    page, total = await service.lessons_page(kiet.id, 1, 10)
    assert total == 1 and page[0].status == "recorded"


async def test_one_broken_write_of_any_kind_does_not_stop_the_recording(env):
    service, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    rec = service.recorder()
    await rec.begin(kiet.id, None)
    real = service.lessons.append_turn
    calls = 0

    async def flaky(turn):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("a bug, not a storage error")
        await real(turn)

    service.lessons.append_turn = flaky  # type: ignore[method-assign]
    rec.learner_turn("this one is lost", LearnerTurnStats())
    rec.learner_turn("this one is kept", LearnerTurnStats())
    rec.teacher_turn("lone surrogate \ud800 from the model", interrupted=False)  # unencodable
    lesson_id = await asyncio.wait_for(rec.finish(), 2)  # never hangs
    turns = (await service.lesson_detail(lesson_id)).turns
    assert [t.text for t in turns] == ["this one is kept"]


async def test_starting_again_while_the_last_lesson_is_closing_keeps_its_numbers(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    rec = service.recorder()
    first = await rec.begin(kiet.id, None)
    real = service.lessons.append_turn
    gate = asyncio.Event()

    async def slow(turn):
        await gate.wait()
        await real(turn)

    service.lessons.append_turn = slow  # type: ignore[method-assign]
    rec.learner_turn("hello Emma", LearnerTurnStats("en", 2.0))
    rec.teacher_turn("Bye, well done!", interrupted=False, closing=True)
    clock.advance(30)
    closing = asyncio.ensure_future(rec.finish())
    await asyncio.sleep(0)
    second = asyncio.ensure_future(rec.begin(kiet.id, None))  # pressed Start again at once
    await asyncio.sleep(0)
    gate.set()
    assert await closing == first.lesson_id
    await second
    old = (await service.lesson_detail(first.lesson_id)).lesson
    assert (old.learner_turns, old.learner_seconds, old.recap) == (1, 2.0, "Bye, well done!")
    assert old.duration_s == 30.0 and old.status == "recorded"


async def test_closing_a_lesson_survives_the_cancellation_of_whoever_asked(env):
    service, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    rec = service.recorder()
    info = await rec.begin(kiet.id, None)
    real = service.lessons.append_turn
    gate = asyncio.Event()

    async def slow(turn):
        await gate.wait()
        await real(turn)

    service.lessons.append_turn = slow  # type: ignore[method-assign]
    rec.learner_turn("hello", LearnerTurnStats())
    asker = asyncio.ensure_future(rec.finish())
    await asyncio.sleep(0)
    asker.cancel()  # the WebSocket went away while the lesson was being closed
    await asyncio.gather(asker, return_exceptions=True)
    gate.set()
    await service.aclose()  # shutdown waits for the closing work
    lesson = (await service.lesson_detail(info.lesson_id)).lesson
    assert lesson.status == "recorded" and lesson.learner_turns == 1


async def test_a_level_update_does_not_undo_a_profile_edit(env):
    service, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.update_profile(kiet.id, name="Kiệt")
    await service.profiles.set_level(kiet.id, "B1", 0.8)
    profile = await service.get_profile(kiet.id)
    assert (profile.name, profile.cefr, profile.cefr_confidence) == ("Kiệt", "B1", 0.8)


async def test_a_turn_the_learner_kept_talking_through_is_replaced_by_the_whole_one(env):
    service, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    rec = service.recorder()
    await rec.begin(kiet.id, None)
    rec.learner_turn("I love code and", LearnerTurnStats("en", 2.0))
    rec.retract_learner_turn()  # they kept talking
    rec.retract_learner_turn()  # nothing left to take back
    rec.learner_turn("I love code and music", LearnerTurnStats("en", 3.5))
    rec.teacher_turn("Me too!", interrupted=False)
    rec.retract_learner_turn()  # answered turns stand
    lesson_id = await rec.finish()
    detail = await service.lesson_detail(lesson_id)
    assert [(t.who, t.text) for t in detail.turns] == [
        ("learner", "I love code and music"),
        ("teacher", "Me too!"),
    ]
    assert (detail.lesson.learner_turns, detail.lesson.learner_seconds) == (1, 3.5)


async def test_emmas_vietnamese_is_kept_as_its_own_turn_and_the_recap_is_english(env):
    service, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    rec = service.recorder()
    await rec.begin(kiet.id, None)
    rec.teacher_turn("It means the part you like most.", False, text_vi="Nghĩa là phần bạn thích.")
    rec.teacher_turn("Bye Kiet! Practise the past tense.", False, closing=True, text_vi="Tạm biệt!")
    lesson_id = await rec.finish()
    detail = await service.lesson_detail(lesson_id)
    assert [(t.lang, t.text[:8]) for t in detail.turns] == [
        ("en", "It means"),
        ("vi", "Nghĩa là"),
        ("en", "Bye Kiet"),
        ("vi", "Tạm biệt"),
    ]
    assert detail.lesson.recap == "Bye Kiet! Practise the past tense."


async def test_a_turn_that_began_in_vietnamese_is_kept_in_the_order_it_was_said(env):
    # help in Vietnamese comes first, then one English line to say (llm/prompts.py OUTPUT FORMAT)
    service, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    rec = service.recorder()
    await rec.begin(kiet.id, None)
    rec.teacher_turn(
        "Say: It has a long neck.", False, text_vi='"Cổ" tiếng Anh là "neck".', vi_first=True
    )
    detail = await service.lesson_detail(await rec.finish())
    assert [(t.lang, t.text[:8]) for t in detail.turns] == [("vi", '"Cổ" tiế'), ("en", "Say: It ")]
