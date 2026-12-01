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


async def run_lesson(service, clock, profile_id, mission_id=None, turns=10):
    rec = service.recorder()
    info = await rec.begin(profile_id, mission_id)
    for i in range(turns):
        rec.teacher_turn("Tell me more.", interrupted=False)
        rec.learner_turn(
            f"I went out with my friends on day {i}.", LearnerTurnStats("en", 3.0, 0.9, 1000)
        )
    clock[0] += timedelta(minutes=3)
    lesson_id = await rec.finish()
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)
    return info, lesson_id


async def test_a_new_learner_gets_three_missions_for_the_day(env):
    service, clock, _ = env
    helen = await service.create_profile("Helen", "child")
    today = (await service.home(helen.id)).suggestions
    assert len(today) == 3 and all(m.due_on == "2026-12-01" for m in today)
    drill, station, topic = today
    # nothing is measured yet: the first is reading aloud, on a station of their level
    assert (drill.type, drill.target_skill, drill.source) == (
        "shadowing",
        "pronunciation",
        "roadmap",
    )
    assert station.skill_id.startswith("a1.") and station.type != "shadowing"
    assert station.why_vi == "Kỹ năng tiếp theo trên lộ trình"
    assert topic.source == "starter"  # nothing to review yet
    again = (await service.home(helen.id)).suggestions
    assert [m.id for m in again] == [m.id for m in today]  # made once a day
    clock[0] += timedelta(days=1)
    tomorrow = (await service.home(helen.id)).suggestions
    assert len(tomorrow) == 3 and not {m.id for m in tomorrow} & {m.id for m in today}
    old = [await service.roadmap._repo.find_mission(m.id) for m in today]
    assert all(m.status == "skipped" for m in old)  # yesterday's are not offered any more


async def test_a_mission_lesson_tells_emma_and_moves_the_roadmap(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.profiles.set_level(kiet.id, "A2", 0.7)
    kiet = await service.get_profile(kiet.id)
    await service.home(kiet.id)  # today's missions exist before the lesson
    pick = await service.roadmap.practice(kiet, "a2.speak.past_events", "free_talk")
    info, lesson_id = await run_lesson(service, clock, kiet.id, pick.id)
    assert "(free_talk: a natural conversation" in info.mission_text
    # the band's numbers come along: an A2 conversation asks for eight learner turns
    assert "at least 8 learner turns" in info.mission_text and info.band == 1
    assert grader.calls[0].mission == info.mission_text
    assert ("a2.speak.past_events", "can tell what they did (past simple): weekend, trip") in (
        grader.calls[0].skills
    )
    detail = await service.lesson_detail(lesson_id)
    assert detail.mission.id == pick.id and detail.mission.status == "done"
    assert (detail.mission.kind, detail.mission.band, detail.mission.xp) == ("standard", 1, 70)
    judged = detail.lesson.report["mission"]
    assert judged["passed"] is True and judged["stake"] == 70 and judged["why_vi"]
    view = await service.roadmap.roadmap(await service.get_profile(kiet.id))
    a2 = next(lv for lv in view.levels if lv.level == "A2")
    past = next(v for v in a2.skills if v.skill.id == "a2.speak.past_events")
    assert past.mastery == 100 and past.ratings == 1
    b2 = next(lv for lv in view.levels if lv.level == "B2")
    assert all(v.ratings == 0 for v in b2.skills)
    # the grader's ideas wait for the coming days; a made-up skill id is dropped
    stored = await service.roadmap._repo.find_suggested(kiet.id)
    assert {m.title_en for m in stored} >= {"At the bank", "Past tense", "Your cat"}
    assert next(m for m in stored if m.title_en == "Your cat").skill_id == ""
    clock[0] += timedelta(days=1)
    tomorrow = (await service.home(kiet.id)).suggestions
    assert tomorrow[1].title_en == "At the bank"  # the roadmap idea is tomorrow's station


async def test_a_failed_mission_and_a_lesson_that_was_only_opened(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    pick = await service.roadmap.practice(kiet, "a2.speak.past_events", "free_talk")
    grader.report = {**grader.report, "mission_done": False}
    _, lesson_id = await run_lesson(service, clock, kiet.id, pick.id)
    detail = await service.lesson_detail(lesson_id)
    assert detail.mission.status == "failed"
    assert "mục tiêu" in detail.lesson.report["mission"]["why_vi"]
    second = await service.roadmap.practice(kiet, "a2.speak.past_events", "free_talk")
    _, short = await run_lesson(service, clock, kiet.id, second.id, turns=0)
    # stopped before anything was said: not judged, and it can be tried again
    assert (await service.roadmap._repo.find_mission(second.id)).status == "suggested"
    assert (await service.lesson_detail(short)).lesson.status == "skipped"


async def test_too_few_turns_do_not_pass_a_conversation_mission(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    pick = await service.roadmap.practice(kiet, "a2.speak.past_events", "free_talk")
    _, lesson_id = await run_lesson(service, clock, kiet.id, pick.id, turns=5)
    detail = await service.lesson_detail(lesson_id)
    assert detail.mission.status == "failed"
    assert "5/8 lượt" in detail.lesson.report["mission"]["why_vi"]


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
    pick = await service.roadmap.practice(kiet, "a2.speak.past_events", "free_talk")
    await run_lesson(service, clock, kiet.id, pick.id)
    info, _ = await run_lesson(service, clock, kiet.id, pick.id)  # the same id again
    assert info.mission_text is None
    assert (await service.roadmap._repo.find_mission(pick.id)).status == "done"
