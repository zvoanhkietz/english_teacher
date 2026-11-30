"""Roadmap, suggestions and missions through the service, SQLite and the fake grader."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from tutor.errors import NotFoundError, ValidationFailed
from tutor.fakes import FAKE_REPORT, FakeEvaluator
from tutor.learner.recorder import LearnerTurnStats
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository
from tutor.store.db import Database

IDEAS = [
    {
        "type": "role_play",
        "skill_id": "a2.speak.services",
        "title_en": "At the bank",
        "title_vi": "Ở ngân hàng",
        "source": "roadmap",
    },
    {
        "type": "free_talk",
        "skill_id": "z9.made.up",
        "title_en": "Your cat",
        "title_vi": "Con mèo",
        "source": "interest",
    },
    {"type": "shadowing", "title_en": "Past tense", "title_vi": "Thì quá khứ", "source": "review"},
]


@pytest.fixture
async def env():
    db = Database(None)
    await db.migrate()
    clock = [datetime(2026, 12, 1, 10, 0, tzinfo=UTC)]
    ids = iter(f"id{i}" for i in range(1000))
    grader = FakeEvaluator(
        report={
            **FAKE_REPORT,
            "mission_done": True,
            "skill_ratings": [
                {"skill_id": "a2.speak.past_events", "rating": 5},
                {"skill_id": "b2.speak.argue", "rating": 5},  # not open: ignored
            ],
            "next_topics": IDEAS,
        }
    )
    service = LearnerService(
        SqliteProfileRepository(db),
        SqliteLessonRepository(db),
        lambda: clock[0],
        lambda: next(ids),
        evaluator=grader,
        roadmap_repo=SqliteRoadmapRepository(db),
    )
    yield service, clock, grader
    await service.aclose()
    db.close()


async def run_lesson(service, clock, profile_id, mission_id=None):
    rec = service.recorder()
    info = await rec.begin(profile_id, mission_id)
    for i in range(4):
        rec.teacher_turn("Tell me more.", interrupted=False)
        rec.learner_turn(f"I went out {i}.", LearnerTurnStats("en", 3.0, 0.9, 1000))
    clock[0] += timedelta(minutes=3)
    lesson_id = await rec.finish()
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)
    return info, lesson_id


async def test_a_new_learner_gets_three_starter_topics(env):
    service, _, _ = env
    helen = await service.create_profile("Helen", "child")
    home = await service.home(helen.id)
    assert [m.title_vi for m in home.suggestions] == [
        "Những thứ con thích",
        "Nói theo Emma",
        "Chú mèo nhỏ",
    ]
    again = await service.home(helen.id)
    assert [m.id for m in again.suggestions] == [m.id for m in home.suggestions]  # stable


async def test_a_mission_lesson_tells_emma_and_moves_the_roadmap(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.profiles.set_level(kiet.id, "A2", 0.7)
    pick = (await service.home(kiet.id)).suggestions[0]
    info, lesson_id = await run_lesson(service, clock, kiet.id, pick.id)
    assert info.mission_text.startswith("Last weekend (free_talk")
    assert grader.calls[0].mission == info.mission_text
    assert ("a2.speak.past_events", "can tell what they did (past simple): weekend, trip") in (
        grader.calls[0].skills
    )
    detail = await service.lesson_detail(lesson_id)
    assert detail.mission.id == pick.id and detail.mission.status == "done"
    view = await service.roadmap.roadmap(await service.get_profile(kiet.id))
    a2 = next(lv for lv in view.levels if lv.level == "A2")
    past = next(v for v in a2.skills if v.skill.id == "a2.speak.past_events")
    assert past.mastery == 100 and past.ratings == 1
    b2 = next(lv for lv in view.levels if lv.level == "B2")
    assert all(v.ratings == 0 for v in b2.skills)
    titles = [m.title_en for m in (await service.home(kiet.id)).suggestions]
    assert titles == ["At the bank", "Past tense", "Your cat"]
    stored = await service.roadmap._repo.find_suggested(kiet.id)
    cat = next(m for m in stored if m.title_en == "Your cat")
    assert cat.skill_id == ""  # made-up skill id dropped


async def test_a_failed_mission_and_a_short_lesson(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    pick = (await service.home(kiet.id)).suggestions[0]
    grader.report = {**grader.report, "mission_done": False}
    _, lesson_id = await run_lesson(service, clock, kiet.id, pick.id)
    assert (await service.lesson_detail(lesson_id)).mission.status == "failed"
    second = (await service.home(kiet.id)).suggestions[0]
    rec = service.recorder()
    await rec.begin(kiet.id, second.id)
    await rec.finish()
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)
    assert (await service.roadmap._repo.find_mission(second.id)).status == "suggested"


async def test_skipping_and_practising_a_skill(env):
    service, _, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    other = await service.create_profile("Lan", "adult")
    first = (await service.home(kiet.id)).suggestions[0]
    with pytest.raises(NotFoundError):
        await service.roadmap.skip(other.id, first.id)  # not hers
    await service.roadmap.skip(kiet.id, first.id)
    with pytest.raises(ValidationFailed):
        await service.roadmap.skip(kiet.id, first.id)
    assert first.id not in [m.id for m in (await service.home(kiet.id)).suggestions]
    mission = await service.roadmap.practice(kiet, "a1.listen.numbers")
    assert (mission.type, mission.source, mission.title_vi) == (
        "listen_story",
        "practice",
        "Nghe số, giá, giờ",
    )
    with pytest.raises(NotFoundError):
        await service.roadmap.practice(kiet, "nope")


async def test_an_unknown_mission_still_starts_a_plain_lesson(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    info, _ = await run_lesson(service, clock, kiet.id, "ghost")
    assert info.mission_text is None


async def test_a_finished_mission_cannot_be_started_again(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    pick = (await service.home(kiet.id)).suggestions[0]
    await run_lesson(service, clock, kiet.id, pick.id)
    info, _ = await run_lesson(service, clock, kiet.id, pick.id)  # the same id again
    assert info.mission_text is None
    assert (await service.roadmap._repo.find_mission(pick.id)).status == "done"
