"""A course from payment to settlement: the AI fee lesson by lesson, the final exam, the
statement and the refund into the wallet."""

import asyncio
from datetime import UTC, date, datetime, timedelta

import pytest

from tutor.errors import ValidationFailed
from tutor.fakes import FAKE_REPORT, FakeEvaluator
from tutor.learner.recorder import LearnerTurnStats
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_competency import SqliteCompetencyRepository
from tutor.learner.sqlite_game import SqliteGameRepository
from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository
from tutor.learner.sqlite_wallet import SqliteWalletRepository
from tutor.store.db import Database


def estimates(level, within):
    skills = ("listening", "fluency", "grammar", "vocabulary", "interaction")
    return [{"skill": s, "level": level, "within": within, "confidence": 0.8} for s in skills]


@pytest.fixture
async def env():
    db = Database(None)
    await db.migrate()
    clock = [datetime(2026, 12, 1, 3, 0, tzinfo=UTC)]
    grader = FakeEvaluator(report={**FAKE_REPORT, "mission_done": True})
    service = LearnerService(
        SqliteProfileRepository(db),
        SqliteLessonRepository(db),
        lambda: clock[0],
        evaluator=grader,
        roadmap_repo=SqliteRoadmapRepository(db),
        game_repo=SqliteGameRepository(db),
        competency_repo=SqliteCompetencyRepository(db),
        wallet_repo=SqliteWalletRepository(db),
    )
    service.game.badge_xp = False  # badge XP: test_badge_tiers.py
    yield service, clock, grader
    await service.aclose()
    db.close()


async def talk(service, clock, profile_id, mission_id=None, turns=10):
    rec = service.recorder()
    await rec.begin(profile_id, mission_id)
    for i in range(turns):
        rec.teacher_turn("Tell me more.", interrupted=False)
        rec.learner_turn(f"I went to the shop {i}.", LearnerTurnStats("en", 6.0, 0.9, 1000))
    clock[0] += timedelta(minutes=5)
    lesson_id = await rec.finish()
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)
    return lesson_id


async def fund(service, profile):
    return await service.courses.view(await service.get_profile(profile.id))


async def test_lessons_pay_the_ai_fee_from_the_wallet_and_four_a_day_at_most(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    assert await service.courses.balance(kiet.id) == 20000
    for _ in range(5):
        await talk(service, clock, kiet.id)
    await talk(service, clock, kiet.id, turns=0)  # nothing said: nothing to pay
    assert await service.courses.balance(kiet.id) == 20000 - 4 * 10
    clock[0] += timedelta(days=1)
    await talk(service, clock, kiet.id)
    assert await service.courses.balance(kiet.id) == 20000 - 5 * 10
    kinds = [e.kind for e in await service.courses.wallet_events(kiet.id)]
    assert kinds == ["ai_fee"] * 5 + ["grant"]


async def test_a_course_is_paid_from_the_wallet_and_its_fund_pays_for_lessons(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    course = await service.courses.start(kiet, "A2", 1, 5)
    assert course.tuition == 1200 and await service.courses.balance(kiet.id) == 18800
    kiet = await service.get_profile(kiet.id)
    assert (kiet.goal_cefr, kiet.goal_months, kiet.commit_days) == ("A2", 1, 5)
    await talk(service, clock, kiet.id)
    view = await fund(service, kiet)
    assert (view.ai_fees, view.fund_left) == (10, 1190)
    assert await service.courses.balance(kiet.id) == 18800  # the wallet is not touched
    with pytest.raises(ValidationFailed):
        await service.courses.open_exam(kiet)  # opens 14 days before the end


async def test_passing_the_final_exam_settles_the_course_and_refunds_the_wallet(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "A2", 1, 5)
    clock[0] += timedelta(days=20)
    exam = await service.courses.open_exam(kiet)
    assert (exam.kind, exam.band) == ("final", 1)
    assert (await service.courses.open_exam(kiet)).id == exam.id
    grader.report = {**grader.report, "estimates": estimates("A2", "high")}
    lesson_id = await talk(service, clock, kiet.id, exam.id)
    detail = await service.lesson_detail(lesson_id)
    judged = detail.lesson.report["mission"]
    # five skills well into A2; the sixth (no sentence read aloud) is left out, not zero
    assert judged["passed"] is True and judged["score"] == 100
    assert await service.courses.view(kiet) is None
    settled = (await service.courses.history(kiet.id))[0]
    st = settled.statement
    assert settled.course.status == "passed" and st.outcome == "passed"
    assert sum(line.amount for line in st.lines) == st.refund > 0
    assert [line.label_vi.split(" (")[0] for line in st.lines][:3] == [
        "Học phí đã nạp",
        "Phí hệ thống",
        "Phí dùng AI",
    ]
    assert await service.courses.balance(kiet.id) == 20000 - 1200 + st.refund
    rows = (await service.game.view(kiet.id)).ledger
    # the final is the breakthrough into the goal band: a new bar, started with 400 XP
    assert rows[0].reason == "breakthrough_passed" and rows[0].delta_applied == 400
    state = (await service.game.view(kiet.id)).state
    assert (state.realm, state.level, state.xp) == (1, 1, 400)  # the A2 bar


async def test_two_failed_exams_end_the_course_and_above_half_marks_refund_forty_percent(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "B1", 1, 5)
    clock[0] += timedelta(days=17)
    grader.report = {**grader.report, "estimates": estimates("A2", "high")}
    first = await service.courses.open_exam(kiet)
    await talk(service, clock, kiet.id, first.id)
    view = await fund(service, kiet)
    assert view.course.attempts == 1 and view.exam_open is False
    assert view.exam_opens_on == clock[0].astimezone().date() + timedelta(days=3)
    assert (await service.roadmap._repo.find_mission(first.id)).status == "failed"
    clock[0] += timedelta(days=3)
    second = await service.courses.open_exam(kiet)
    assert second.id != first.id
    await talk(service, clock, kiet.id, second.id)
    settled = (await service.courses.history(kiet.id))[0]
    st = settled.statement
    assert settled.course.status == "failed" and settled.course.attempts == 2
    assert st.refund == 600 and "Phí thi lại" in " ".join(x.label_vi for x in st.lines)
    assert await service.courses._wallet.spent(settled.course.id, "retake_fee") == 150
    assert await service.courses.balance(kiet.id) == 20000 - 1500 + 600


async def test_a_course_that_runs_out_without_an_exam_refunds_nothing(env):
    service, clock, _ = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "A2", 1, 5)
    clock[0] += timedelta(days=10)
    with pytest.raises(ValidationFailed):
        await service.courses.extend(kiet, date(2027, 1, 31))  # past a month after 30/12
    await service.courses.extend(kiet, date(2027, 1, 2))  # three more days
    course = (await fund(service, kiet)).course
    assert await service.courses._wallet.spent(course.id, "extend_fee") == 120  # 10% of 1 200
    assert (await fund(service, kiet)).fund_left == 1080  # paid from the fund, not the wallet
    with pytest.raises(ValidationFailed):
        await service.courses.extend(kiet, date(2027, 1, 5))  # once
    clock[0] += timedelta(days=22)  # 30 days + 3: the last day, still running
    assert (await fund(service, kiet)).days_left == 0
    clock[0] += timedelta(days=1)
    assert (await service.home(kiet.id)).course is None  # settled when it was looked at
    settled = (await service.courses.history(kiet.id))[0]
    assert settled.course.status == "abandoned" and settled.statement.refund == 0
    assert await service.courses.balance(kiet.id) == 18800


async def test_an_exam_cannot_be_started_once_it_has_closed(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "A2", 1, 5)
    clock[0] += timedelta(days=20)
    exam = await service.courses.open_exam(kiet)
    await service.courses.abandon(kiet)
    lesson_id = await talk(service, clock, kiet.id, exam.id)
    assert (await service.lesson_detail(lesson_id)).lesson.mission_id is None
    assert all(r.reason != "final_passed" for r in (await service.game.view(kiet.id)).ledger)


async def pay(service, profile_id):
    return await service.courses.balance(profile_id)


async def test_giving_up_after_one_failed_try_refunds_nothing(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "B1", 1, 5)
    clock[0] += timedelta(days=17)
    grader.report = {**grader.report, "estimates": estimates("A2", "high")}
    await talk(service, clock, kiet.id, (await service.courses.open_exam(kiet)).id)
    settled = await service.courses.abandon(kiet)
    assert settled.statement.refund == 0 and settled.course.attempts == 1


async def test_an_exam_that_measured_too_little_is_not_a_try(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "A2", 1, 5)
    clock[0] += timedelta(days=20)
    grader.report = {**grader.report, "estimates": estimates("A2", "high")[:2]}
    exam = await service.courses.open_exam(kiet)
    await talk(service, clock, kiet.id, exam.id)
    view = await fund(service, kiet)
    assert view.course.attempts == 0 and view.exam_open is True
    assert (await service.roadmap._repo.find_mission(exam.id)).status == "suggested"
    assert all(r.reason != "final_failed" for r in (await service.game.view(kiet.id)).ledger)


async def test_with_claude_down_the_exam_waits_and_counts_once_when_graded(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "B1", 1, 5)
    clock[0] += timedelta(days=17)
    grader.report = {**grader.report, "estimates": estimates("A2", "high")}
    grader.fail = True
    exam = await service.courses.open_exam(kiet)
    lesson_id = await talk(service, clock, kiet.id, exam.id)
    assert (await service.roadmap._repo.find_mission(exam.id)).status == "active"
    with pytest.raises(ValidationFailed):
        await service.courses.open_exam(kiet)  # the last one is still being graded
    assert (await fund(service, kiet)).course.attempts == 0
    grader.fail = False
    await service.regrade(lesson_id)
    await service.grader.grade(lesson_id)  # graded already: nothing happens
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)
    view = await fund(service, kiet)
    assert view.course.attempts == 1 and view.course.best_score is not None


async def test_an_old_exam_graded_late_never_touches_a_new_course(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "A2", 1, 5)
    clock[0] += timedelta(days=20)
    grader.report = {**grader.report, "estimates": estimates("A2", "high")}
    grader.fail = True
    old = await talk(service, clock, kiet.id, (await service.courses.open_exam(kiet)).id)
    await service.courses.abandon(kiet)
    await service.courses.start(await service.get_profile(kiet.id), "A2", 1, 5)
    grader.fail = False
    await service.regrade(old)
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)
    view = await fund(service, kiet)
    assert view is not None and view.course.status == "active" and view.course.attempts == 0


async def test_a_lesson_never_pays_twice_even_when_the_course_ends_in_between(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "A2", 1, 5)
    grader.fail = True
    lesson_id = await talk(service, clock, kiet.id)
    assert (await fund(service, kiet)).ai_fees == 10
    await service.courses.abandon(kiet)
    before = await pay(service, kiet.id)
    grader.fail = False
    await service.regrade(lesson_id)
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)
    assert await pay(service, kiet.id) == before


async def test_lessons_graded_the_next_day_count_against_the_day_they_were_taken(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    grader.fail = True
    lessons = [await talk(service, clock, kiet.id) for _ in range(6)]
    clock[0] += timedelta(days=1)
    grader.fail = False
    for lesson_id in lessons:
        await service.regrade(lesson_id)
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)
    assert await pay(service, kiet.id) == 20000 - 4 * 10
    await talk(service, clock, kiet.id)  # today's first lesson still pays
    assert await pay(service, kiet.id) == 20000 - 5 * 10


async def test_an_exam_on_the_last_day_graded_after_it_still_settles_the_course(env):
    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "A2", 1, 5)
    clock[0] += timedelta(days=29)  # the last day
    grader.report = {**grader.report, "estimates": estimates("A2", "high")}
    grader.fail = True
    lesson_id = await talk(service, clock, kiet.id, (await service.courses.open_exam(kiet)).id)
    clock[0] += timedelta(days=1)
    assert (await service.home(kiet.id)).course is not None  # waits for the exam's grade
    grader.fail = False
    await service.regrade(lesson_id)
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)
    settled = (await service.courses.history(kiet.id))[0]
    assert settled.course.status == "passed" and settled.statement.refund > 0


async def test_breaking_through_into_the_goal_band_passes_the_course(env):
    from tutor.learner.competency import SKILLS, SkillState
    from tutor.learner.effort import GameState, floor_of, realm_xp

    service, clock, grader = env
    kiet = await service.create_profile("Kiet", "adult")
    await service.courses.start(kiet, "B1", 3, 5)
    today = clock[0].astimezone().date()
    ready = {s: SkillState(1.75, 1.75, 0.8, 6, today, 1) for s in SKILLS}  # 75 into A2
    await service.competency.save_states(kiet.id, ready)
    level, xp = floor_of(realm_xp(1), 1)  # the A2 bar full
    state = GameState(level=level, xp=xp, realm=1)
    await service.game._repo.commit(kiet.id, state, (), (), None, clock[0].isoformat())
    exam = await service.exams.open(kiet, "breakthrough")
    assert (exam.kind, exam.band) == ("breakthrough", 2)
    grader.report = {**grader.report, "estimates": estimates("B1", "low")}
    await talk(service, clock, kiet.id, exam.id)
    assert await service.courses.view(kiet) is None  # long before the final exam opens
    settled = (await service.courses.history(kiet.id))[0]
    assert settled.course.status == "passed" and settled.statement.refund > 0
