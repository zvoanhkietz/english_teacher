"""Exams and decay through the service: placement, a band opened or not, the wait after a
failed try, and skills that sink when they are not practised."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from tutor.errors import ValidationFailed
from tutor.fakes import FakeEvaluator
from tutor.learner.competency import SkillState
from tutor.learner.recorder import LearnerTurnStats
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_competency import SqliteCompetencyRepository
from tutor.learner.sqlite_game import SqliteGameRepository
from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository
from tutor.store.db import Database


@pytest.fixture
async def env():
    db = Database(None)
    await db.migrate()
    clock = [datetime(2026, 12, 1, 3, 0, tzinfo=UTC)]
    service = LearnerService(
        SqliteProfileRepository(db),
        SqliteLessonRepository(db),
        lambda: clock[0],
        evaluator=FakeEvaluator(),
        roadmap_repo=SqliteRoadmapRepository(db),
        game_repo=SqliteGameRepository(db),
        competency_repo=SqliteCompetencyRepository(db),
    )
    yield service, clock
    await service.aclose()
    db.close()


async def settle(service):
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)


async def finish(service, clock, rec, minutes=5.0):
    clock[0] += timedelta(minutes=minutes)
    lesson_id = await rec.finish()
    await settle(service)
    return lesson_id


async def talk(service, clock, profile_id, mission_id, turns=8):
    rec = service.recorder()
    info = await rec.begin(profile_id, mission_id)
    for i in range(turns):
        rec.teacher_turn("Tell me more.", interrupted=False)
        rec.learner_turn(f"I went to the shop {i}.", LearnerTurnStats("en", 6.0, 0.9, 1000))
    return info, await finish(service, clock, rec)


async def repeat(service, clock, profile_id, mission_id, said, rounds=8, saw_text=False):
    """A reading-aloud exam: Emma says the same sentence each round, the learner says `said`."""
    rec = service.recorder()
    info = await rec.begin(profile_id, mission_id)
    for _ in range(rounds):
        rec.teacher_turn("Say: She likes green tea.", interrupted=False)
        rec.learner_turn(said, LearnerTurnStats("en", 2.0, 0.9, 900, saw_text=saw_text))
    return info, await finish(service, clock, rec)


async def at_the_top(service, clock, profile_id, skill="pronunciation", band=1):
    """This skill has reached the top of its band."""
    today = clock[0].astimezone().date()
    state = SkillState(band + 0.99, band + 0.99, 0.8, 6, today, band)
    await service.competency.save_states(profile_id, {skill: state})


async def reasons(service, profile_id):
    rows = (await service.game.view(profile_id)).ledger
    return [(r.reason, r.delta_requested) for r in reversed(rows)]


async def test_a_new_learner_takes_the_placement_test_once(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    view = await service.exams.view(kiet.id)
    assert view.placement_open is True and view.gates == ()
    exam = await service.exams.open(kiet, None)
    assert (exam.kind, exam.source, exam.title_vi) == ("placement", "exam", "Bài xếp lớp")
    assert (await service.exams.open(kiet, None)).id == exam.id  # opened once, not twice
    info, lesson_id = await talk(service, clock, kiet.id, exam.id)
    assert info.exam is True and info.mission_text.startswith("EXAM. Placement test.")
    assert (info.goal_turns, info.goal_rounds) == (8, 0)
    detail = await service.lesson_detail(lesson_id)
    assert detail.mission.status == "done" and detail.lesson.report["mission"]["passed"] is True
    # what Claude estimated counts at full weight; what the machine measured counts as always
    assert {e.evidence.source for e in detail.evidence} == {"exam", "measured"}
    assert await reasons(service, kiet.id) == [("placement_done", 100)]
    skills = {s.skill: s for s in (await service.competency.view(kiet.id)).skills}
    # one lesson was enough: every skill it measured has a band and a number
    assert skills["grammar"].measured and skills["grammar"].secured_band == 1
    assert not skills["pronunciation"].measured  # nothing was read aloud in this one
    assert (await service.exams.view(kiet.id)).placement_open is False
    with pytest.raises(ValidationFailed):
        await service.exams.open(kiet, None)


async def test_a_placement_test_left_half_way_stays_open(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    exam = await service.exams.open(kiet, None)
    await talk(service, clock, kiet.id, exam.id, turns=6)
    assert (await service.roadmap._repo.find_mission(exam.id)).status == "suggested"
    assert await reasons(service, kiet.id) == []  # not finished: nothing won, nothing lost
    assert (await service.exams.open(kiet, None)).id == exam.id


async def test_a_passed_exam_opens_the_next_band(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    with pytest.raises(ValidationFailed):
        await service.exams.open(kiet, "pronunciation")  # not at the top of a band
    await at_the_top(service, clock, kiet.id)
    gates = (await service.home(kiet.id)).exams.gates
    assert [(g.skill, g.target_band, g.open) for g in gates] == [("pronunciation", 2, True)]
    exam = await service.exams.open(kiet, "pronunciation")
    assert (exam.type, exam.kind, exam.band, exam.target_skill) == (
        "shadowing",
        "checkpoint",
        2,
        "pronunciation",
    )
    info, lesson_id = await repeat(service, clock, kiet.id, exam.id, "She likes green tea")
    # the exam is played at B1: eight sentences of up to twelve words
    assert info.exam and "EXAM." in info.mission_text and "8 sentences" in info.mission_text
    assert (info.band, info.goal_rounds) == (2, 8)
    detail = await service.lesson_detail(lesson_id)
    assert detail.mission.status == "done" and detail.mission.xp == 400
    assert await reasons(service, kiet.id) == [("checkpoint_passed", 400)]
    skill = next(
        s for s in (await service.competency.view(kiet.id)).skills if s.skill == "pronunciation"
    )
    assert skill.secured_band == 2 and skill.at_gate is False
    assert (await service.exams.view(kiet.id)).gates == ()


async def test_a_failed_exam_costs_xp_and_can_be_retaken_after_three_days(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await at_the_top(service, clock, kiet.id)
    exam = await service.exams.open(kiet, "pronunciation")
    _, lesson_id = await repeat(service, clock, kiet.id, exam.id, "She like tea")
    detail = await service.lesson_detail(lesson_id)
    judged = detail.lesson.report["mission"]
    assert detail.mission.status == "failed" and judged["passed"] is False
    assert (judged["score"], judged["threshold"]) == (50, 70)
    assert await reasons(service, kiet.id) == [("checkpoint_failed", -100)]
    waiting = (await service.exams.view(kiet.id)).gates[0]
    assert waiting.open is False and waiting.retry_on.isoformat() == "2026-12-04"
    with pytest.raises(ValidationFailed):
        await service.exams.open(kiet, "pronunciation")
    clock[0] += timedelta(days=3)
    again = await service.exams.open(kiet, "pronunciation")
    assert again.id != exam.id and again.status == "suggested"


async def test_an_exam_with_the_chat_open_is_void_and_a_slip_costs_nothing(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await at_the_top(service, clock, kiet.id)
    exam = await service.exams.open(kiet, "pronunciation")
    rec = service.recorder()  # opened by mistake, closed at once
    await rec.begin(kiet.id, exam.id)
    await finish(service, clock, rec, minutes=0.2)
    assert (await service.roadmap._repo.find_mission(exam.id)).status == "suggested"
    assert await reasons(service, kiet.id) == []
    _, lesson_id = await repeat(
        service, clock, kiet.id, exam.id, "She likes green tea", saw_text=True
    )
    judged = (await service.lesson_detail(lesson_id)).lesson.report["mission"]
    assert judged["passed"] is False and "khung chat" in judged["why_vi"]
    assert await reasons(service, kiet.id) == [("checkpoint_failed", -100)]


async def test_a_skill_left_alone_sinks_and_the_day_starts_with_a_review_of_it(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    today = clock[0].astimezone().date()
    await service.competency.save_states(
        kiet.id,
        {
            "listening": SkillState(2.5, 2.5, 0.8, 10, today, 2),
            "grammar": SkillState(1.2, 1.2, 0.8, 10, today, 1),
        },
    )
    first = (await service.home(kiet.id)).suggestions[0]
    assert (first.target_skill, first.kind) == ("grammar", "")  # the weakest skill
    lost = {}
    for days in (10, 40, 90):
        clock[0] = datetime(2026, 12, 1, 3, 0, tzinfo=UTC) + timedelta(days=days)
        view = await service.competency.view(kiet.id)
        skill = next(s for s in view.skills if s.skill == "listening")
        lost[days] = (skill.declining, skill.lost)
    assert lost[10][0] is True and 0 < lost[10][1] < lost[40][1] < lost[90][1] <= 100
    drill = (await service.home(kiet.id)).suggestions[0]
    assert drill.kind == "maintenance" and "đang giảm" in drill.why_vi
    info, _ = await talk(service, clock, kiet.id, drill.id, turns=0)
    assert info.exam is False
    assert (await service.roadmap._repo.find_mission(drill.id)).xp == 40


async def test_an_exam_passed_while_claude_is_down_still_opens_the_band(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await at_the_top(service, clock, kiet.id)
    exam = await service.exams.open(kiet, "pronunciation")
    service.grader._evaluator.fail = True
    _, lesson_id = await repeat(service, clock, kiet.id, exam.id, "She likes green tea")
    skill = next(
        s for s in (await service.competency.view(kiet.id)).skills if s.skill == "pronunciation"
    )
    assert skill.secured_band == 2  # the score came from the rounds, not from Claude
    assert await reasons(service, kiet.id) == []  # the prize waits for the grade
    service.grader._evaluator.fail = False
    await service.regrade(lesson_id)
    await settle(service)
    assert await reasons(service, kiet.id) == [("checkpoint_passed", 400)]
    again = next(
        s for s in (await service.competency.view(kiet.id)).skills if s.skill == "pronunciation"
    )
    assert again.secured_band == 2  # counted again: no second band


async def test_an_exam_opened_earlier_cannot_be_taken_once_its_skill_has_sunk(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await at_the_top(service, clock, kiet.id)
    exam = await service.exams.open(kiet, "pronunciation")
    clock[0] += timedelta(days=60)  # not practised: no longer at the top of the band
    info, _ = await repeat(service, clock, kiet.id, exam.id, "She likes green tea")
    assert info.exam is False and info.mission_text is None
    assert await reasons(service, kiet.id) == []
    skill = next(
        s for s in (await service.competency.view(kiet.id)).skills if s.skill == "pronunciation"
    )
    assert skill.secured_band == 1


async def test_two_requests_at_once_open_one_exam(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await at_the_top(service, clock, kiet.id)
    a, b = await asyncio.gather(
        service.exams.open(kiet, "pronunciation"), service.exams.open(kiet, "pronunciation")
    )
    assert a.id == b.id
