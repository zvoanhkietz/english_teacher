"""Exams and decay through the service: placement, a band opened or not, the wait after a
failed try, and skills that sink when they are not practised."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from tutor.errors import ValidationFailed
from tutor.fakes import FakeEvaluator
from tutor.learner.competency import SKILLS, SkillState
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
    service.game.badge_xp = False  # badge XP: test_badge_tiers.py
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
    view = await service.exams.view(kiet)
    assert view.placement_open is True and view.breakthrough is not None
    exam = await service.exams.open(kiet, "placement")
    assert (exam.kind, exam.source, exam.title_vi) == ("placement", "exam", "Bài xếp lớp")
    assert (await service.exams.open(kiet, "placement")).id == exam.id  # opened once, not twice
    info, lesson_id = await talk(service, clock, kiet.id, exam.id)
    assert info.exam is True and info.mission_text.startswith("EXAM. Placement test.")
    assert (info.goal_turns, info.goal_rounds) == (8, 0)
    detail = await service.lesson_detail(lesson_id)
    assert detail.mission.status == "done" and detail.lesson.report["mission"]["passed"] is True
    # what Claude estimated counts at full weight; what the machine measured counts as always
    assert {e.evidence.source for e in detail.evidence} == {"exam", "measured"}
    assert await reasons(service, kiet.id) == [("placement_done", 100)]
    # placed at A2: the XP bar is A2's, not A1's
    assert (await service.game.view(kiet.id)).state.realm == 1
    skills = {s.skill: s for s in (await service.competency.view(kiet.id)).skills}
    # one lesson was enough: every skill it measured has a band and a number
    assert skills["grammar"].measured and skills["grammar"].secured_band == 1
    assert not skills["pronunciation"].measured  # nothing was read aloud in this one
    assert (await service.exams.view(kiet)).placement_open is False
    with pytest.raises(ValidationFailed):
        await service.exams.open(kiet, "placement")  # once


async def test_a_second_placement_test_cannot_be_opened_while_the_first_is_being_graded(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    exam = await service.exams.open(kiet, "placement")
    rec = service.recorder()
    await rec.begin(kiet.id, exam.id)
    # being played (and, after it, waiting for its grade): closed, as on 2026-12-04 it was not
    assert (await service.exams.view(kiet)).placement_open is False
    with pytest.raises(ValidationFailed):
        await service.exams.open(kiet, "placement")
    for i in range(8):
        rec.teacher_turn("Tell me more.", interrupted=False)
        rec.learner_turn(f"I went to the shop {i}.", LearnerTurnStats("en", 6.0, 0.9, 1000))
    await finish(service, clock, rec)
    assert await reasons(service, kiet.id) == [("placement_done", 100)]


async def test_the_placement_test_pays_once_even_when_two_were_taken(env):
    from dataclasses import replace

    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    first = await service.exams.open(kiet, "placement")
    again = replace(first, id="second-placement")  # opened before the first was graded
    await service.roadmap._repo.add_mission(again)
    await talk(service, clock, kiet.id, first.id)
    await talk(service, clock, kiet.id, again.id)
    assert (await service.roadmap._repo.find_mission(again.id)).status == "done"
    assert await reasons(service, kiet.id) == [("placement_done", 100)]


async def test_the_band_of_the_xp_bar_is_open_for_a_skill_placed_one_band_lower(env):
    from tutor.learner.checkpoint import breakthrough
    from tutor.learner.competency import ceiling

    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await talk(service, clock, kiet.id, (await service.exams.open(kiet, "placement")).id)
    assert (await service.game.view(kiet.id)).state.realm == 1  # the A2 bar
    today = clock[0].astimezone().date()
    # as one learner really was: vocabulary placed in A1, standing at its top, under an A2 bar
    low = SkillState(0.99, 0.99, 0.63, 11, today, 0)
    await service.competency.save_states(kiet.id, {"vocabulary": low})
    stuck = (await service.competency.states(kiet.id))["vocabulary"]
    assert ceiling(stuck) == 0.99  # the breakthrough asks 1.70: out of reach

    assert await service.competency.open_realms([kiet.id]) == 1
    states = await service.competency.states(kiet.id)
    assert states["vocabulary"].secured_band == 1 and states["vocabulary"].ability == 0.99
    way = breakthrough(states, 1, False, today, None)
    assert all(ceiling(states[s.skill]) * 100 >= s.needed for s in way.skills if s.skill in states)
    assert await service.competency.open_realms([kiet.id]) == 0  # again: nothing to do
    # and a skill that is placed lower later is opened with the next lesson
    await service.competency.save_states(kiet.id, {"listening": low})
    await talk(service, clock, kiet.id, None)
    assert (await service.competency.states(kiet.id))["listening"].secured_band == 1


async def test_a_placement_test_left_half_way_stays_open(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    exam = await service.exams.open(kiet, "placement")
    await talk(service, clock, kiet.id, exam.id, turns=6)
    assert (await service.roadmap._repo.find_mission(exam.id)).status == "suggested"
    assert await reasons(service, kiet.id) == []  # not finished: nothing won, nothing lost
    assert (await service.exams.open(kiet, "placement")).id == exam.id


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


def estimates(level, within):
    skills = ("listening", "fluency", "grammar", "vocabulary", "interaction")
    return [{"skill": s, "level": level, "within": within, "confidence": 0.8} for s in skills]


async def ready_to_break_through(service, clock, profile_id, realm=1, full=True, reserve=0):
    """The A2 bar full (or not, or with a reserve past full), and all six skills 75 points
    into A2."""
    from tutor.learner.effort import GameState, floor_of, realm_xp

    today = clock[0].astimezone().date()
    skills = {s: SkillState(realm + 0.75, realm + 0.75, 0.8, 6, today, realm) for s in SKILLS}
    await service.competency.save_states(profile_id, skills)
    filled = realm_xp(realm) + reserve if full else realm_xp(realm) // 2
    level, xp = floor_of(filled, realm)
    state = GameState(level=level, xp=xp, realm=realm)
    await service.game._repo.commit(profile_id, state, (), (), None, clock[0].isoformat())


async def test_the_breakthrough_opens_with_a_full_bar_and_every_skill_ready(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await ready_to_break_through(service, clock, kiet.id, full=False)
    way = (await service.exams.view(kiet)).breakthrough
    assert (way.to_band, way.xp_full, way.skills_ready, way.open) == (2, False, True, False)
    with pytest.raises(ValidationFailed):
        await service.exams.open(kiet, "breakthrough")
    await ready_to_break_through(service, clock, kiet.id)
    today = clock[0].astimezone().date()
    weak = SkillState(1.6, 1.6, 0.8, 6, today, 1)  # 60 points into A2: not yet
    await service.competency.save_states(kiet.id, {"listening": weak})
    way = (await service.exams.view(kiet)).breakthrough
    assert way.xp_full and not way.skills_ready and not way.open
    assert [s.skill for s in way.skills if not s.ready] == ["listening"]
    assert way.skills[0].needed == 170


async def test_passing_the_breakthrough_opens_the_next_band_and_a_new_bar(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await ready_to_break_through(service, clock, kiet.id)
    exam = await service.exams.open(kiet, "breakthrough")
    assert (exam.kind, exam.band, exam.title_vi) == ("breakthrough", 2, "Thi lên Flyer (B1)")
    assert (await service.exams.open(kiet, "breakthrough")).id == exam.id  # opened once
    service.grader._evaluator.report = {
        **service.grader._evaluator.report,
        "estimates": estimates("B1", "low"),
    }
    await talk(service, clock, kiet.id, exam.id, turns=10)
    # the grader is never told the level the exam aims at (it would pull its estimates there)
    from tutor.learner.grading import EXAM_FOR_GRADER

    sent = service.grader._evaluator.calls[-1]
    assert sent.mission == EXAM_FOR_GRADER and "B1" not in sent.mission
    state = (await service.game.view(kiet.id)).state
    assert (state.realm, state.level, state.xp) == (2, 1, 400)  # the B1 bar starts with 400
    assert await reasons(service, kiet.id) == [("breakthrough_passed", 400)]
    skills = (await service.competency.view(kiet.id)).skills
    assert all(s.secured_band == 2 for s in skills)  # every skill may now grow into B1
    badges = {b.badge_id for b in (await service.game.view(kiet.id)).badges}
    assert "realm_B1" in badges
    assert (await service.exams.view(kiet)).breakthrough.open is False  # a new, empty bar


async def test_the_reserve_moves_into_the_new_bar_and_cushions_a_failed_breakthrough(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await ready_to_break_through(service, clock, kiet.id, reserve=350)
    before = (await service.game.view(kiet.id)).state.total_xp
    exam = await service.exams.open(kiet, "breakthrough")
    grader = service.grader._evaluator
    grader.report = {**grader.report, "estimates": estimates("B1", "low")}
    await talk(service, clock, kiet.id, exam.id, turns=10)
    state = (await service.game.view(kiet.id)).state
    assert (state.realm, state.level, state.xp) == (2, 1, 750)  # 400, and the 350 held back
    # moved, not earned again: one line, and the learner's total grows by the 400 only
    rows = (await service.game.view(kiet.id)).ledger
    assert [(r.reason, r.detail, r.delta_applied) for r in rows] == [
        ("breakthrough_passed", "350", 400)
    ]
    assert state.total_xp == before + 400
    # a learner who fails with a full reserve (30% of the bar) still has a full bar
    lan = await service.create_profile("Lan", "adult")
    await ready_to_break_through(service, clock, lan.id, reserve=1980)
    exam = await service.exams.open(lan, "breakthrough")
    grader.report = {**grader.report, "estimates": estimates("A2", "mid")}
    await talk(service, clock, lan.id, exam.id, turns=10)
    assert await reasons(service, lan.id) == [("breakthrough_failed", -1980)]
    way = (await service.exams.view(lan)).breakthrough
    assert way.xp_full and way.retry_on is not None  # the three days still have to pass


async def test_failing_the_breakthrough_costs_30_percent_of_the_bar_and_three_days(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await ready_to_break_through(service, clock, kiet.id)
    exam = await service.exams.open(kiet, "breakthrough")
    service.grader._evaluator.report = {
        **service.grader._evaluator.report,
        "estimates": estimates("A2", "mid"),
    }
    await talk(service, clock, kiet.id, exam.id, turns=10)
    assert await reasons(service, kiet.id) == [("breakthrough_failed", -1980)]  # 30% of 6 600
    state = (await service.game.view(kiet.id)).state
    assert state.realm == 1 and (state.level, state.xp) == (8, 0)  # 4 620 of 6 600
    way = (await service.exams.view(kiet)).breakthrough
    assert not way.xp_full and way.retry_on is not None
    assert (await service.roadmap._repo.find_mission(exam.id)).status == "failed"


async def test_a_breakthrough_with_the_chat_open_does_not_count(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await ready_to_break_through(service, clock, kiet.id)
    exam = await service.exams.open(kiet, "breakthrough")
    service.grader._evaluator.report = {
        **service.grader._evaluator.report,
        "estimates": estimates("B1", "high"),
    }
    rec = service.recorder()
    await rec.begin(kiet.id, exam.id)
    for i in range(10):
        rec.teacher_turn("Tell me more.", interrupted=False)
        rec.learner_turn(f"I went out {i}.", LearnerTurnStats("en", 6.0, 0.9, 1000, saw_text=True))
    await finish(service, clock, rec)
    assert (await service.game.view(kiet.id)).state.realm == 1
    assert (await reasons(service, kiet.id))[0][0] == "breakthrough_failed"


async def test_a_breakthrough_that_closed_cannot_be_started(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await ready_to_break_through(service, clock, kiet.id)
    exam = await service.exams.open(kiet, "breakthrough")
    clock[0] += timedelta(days=60)  # not practised: the skills sank below the line
    info, _ = await talk(service, clock, kiet.id, exam.id, turns=10)
    assert info.exam is False and info.mission_text is None
    assert (await service.game.view(kiet.id)).state.realm == 1


async def test_two_requests_at_once_open_one_breakthrough(env):
    service, clock = env
    kiet = await service.create_profile("Kiet", "adult")
    await ready_to_break_through(service, clock, kiet.id)
    a, b = await asyncio.gather(
        service.exams.open(kiet, "breakthrough"), service.exams.open(kiet, "breakthrough")
    )
    assert a.id == b.id
