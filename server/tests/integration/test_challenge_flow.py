"""Scored challenges through the recorder, grading, XP and the roadmap."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from tutor.fakes import FakeEvaluator
from tutor.learner.missions import Mission
from tutor.learner.recorder import LearnerTurnStats
from tutor.learner.service import LearnerService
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
    )
    kiet = await service.create_profile("Kiet", "adult")
    service.game.badge_xp = False  # badge XP: test_badge_tiers.py
    yield service, clock, kiet
    await service.aclose()
    db.close()


async def mission(service, kiet, kind):
    m = Mission(
        f"m-{kind}", kiet.id, kind, "Game", "Trò chơi", clock_iso(), skill_id="a1.speak.likes"
    )
    return await service.roadmap._repo.add_mission(m)


def clock_iso():
    return "2026-12-01T03:00:00+00:00"


async def settle(service):
    while service._tasks:
        await asyncio.gather(*list(service._tasks), return_exceptions=True)


async def test_a_short_vocabulary_game_is_scored_rewarded_and_hints_cost_no_xp(env):
    service, clock, kiet = env
    m = await mission(service, kiet, "vocab_guess")
    rec = service.recorder()
    shown = []
    rec.on_round(shown.append)
    info = await rec.begin(kiet.id, m.id)
    assert "word game" in info.mission_text
    for word, hints, solved in (("umbrella", 0, "yes"), ("kitchen", 2, "yes"), ("ladder", 5, "no")):
        rec.teacher_turn(f"Define {word}", interrupted=False)
        rec.learner_turn("my guess", LearnerTurnStats("en", 2.0, 0.9, 900))
        rec.event("hint")
        rec.round({"kind": "vocab", "item": word, "hints": str(hints), "solved": solved})
    clock[0] += timedelta(minutes=1)  # short, but three rounds were played
    lesson_id = await rec.finish()
    await settle(service)
    assert [(r.item, r.points) for r in shown] == [("umbrella", 10), ("kitchen", 6), ("ladder", 1)]
    detail = await service.lesson_detail(lesson_id)
    challenge = detail.lesson.report["challenge"]
    assert challenge["score"] == 57 and challenge["rounds"] == 3 and not challenge["passed"]
    assert detail.lesson.status == "evaluated" and detail.mission.status == "failed"
    # an A2 word game asks for six words: three were played, so it is not passed
    judged = detail.lesson.report["mission"]
    assert judged["passed"] is False and "3/6 vòng" in judged["why_vi"]
    assert (detail.mission.kind, detail.mission.band, detail.mission.xp) == ("drill", 1, 40)
    # XP only moves for the mission itself: 30% of its 40 XP is lost, hints cost nothing extra
    assert [(r.reason, r.delta_requested) for r in detail.xp] == [("mission_failed", -12)]


async def test_shadowing_is_scored_when_emma_answers_and_a_merged_turn_counts_once(env):
    service, clock, kiet = env
    m = await mission(service, kiet, "shadowing")
    rec = service.recorder()
    shown = []
    rec.on_round(shown.append)
    await rec.begin(kiet.id, m.id)
    rec.teacher_turn("Good! Now say: I watched a movie.", interrupted=False)
    rec.learner_turn("I watched", LearnerTurnStats("en", 1.0, 0.9, 900))
    rec.retract_learner_turn()  # they kept talking
    rec.learner_turn("I watched a movie", LearnerTurnStats("en", 2.0, 0.9, 900))
    assert shown == []  # not scored until Emma answers
    rec.teacher_turn("Great! Say: She likes green tea.", interrupted=False)
    rec.learner_turn("She like tea", LearnerTurnStats("en", 2.0, 0.9, 900))
    await rec.finish()  # the last repeat is scored at the end
    await settle(service)
    assert [(r.item, r.percent) for r in shown] == [
        ("I watched a movie.", 100),
        ("She likes green tea.", 50),
    ]


async def test_shadowing_takes_its_clarity_from_the_measured_sounds(env):
    service, clock, kiet = env
    m = await mission(service, kiet, "shadowing")
    rec = service.recorder()
    shown = []
    rec.on_round(shown.append)
    await rec.begin(kiet.id, m.id)
    rec.pronounced(40)  # nothing was asked yet: ignored
    rec.teacher_turn("Say: I think so.", interrupted=False)
    rec.learner_turn("I think so", LearnerTurnStats("en", 1.0, 0.99, 900))
    rec.pronounced(70)  # every word was heard, but the th was not a th
    rec.teacher_turn("Almost! Say: I think so.", interrupted=False)
    rec.learner_turn("I think so", LearnerTurnStats("en", 1.0, 0.99, 900))
    rec.retract_learner_turn()  # they kept talking: the measurement goes with the turn
    rec.learner_turn("I think so yes", LearnerTurnStats("en", 1.5, 0.99, 900))
    await rec.finish()
    await settle(service)
    assert [(r.item, r.percent) for r in shown] == [("I think so.", 70), ("I think so.", 100)]


async def test_a_question_instead_of_a_repeat_is_not_scored_as_a_failed_repeat(env):
    service, clock, kiet = env
    m = await mission(service, kiet, "shadowing")
    rec = service.recorder()
    shown = []
    rec.on_round(shown.append)
    await rec.begin(kiet.id, m.id)
    rec.teacher_turn("Hi! What is your favourite kind of coffee?", interrupted=False)
    rec.learner_turn("I like black coffee", LearnerTurnStats("en", 1.0, 0.9, 900))  # an answer
    rec.teacher_turn("Nice! Say: I don't like sweet coffee.", interrupted=False)
    rec.learner_turn("Can I practice the word thirty three?", LearnerTurnStats("en", 2.0, 0.9, 900))
    rec.teacher_turn("Of course! Say: thirty-three.", interrupted=False)
    rec.learner_turn("33", LearnerTurnStats("en", 1.0, 0.9, 900))
    rec.pronounced(82)  # the words did not match, the sounds did
    rec.teacher_turn("One more time!", interrupted=False)  # the same sentence again
    rec.learner_turn("thirty three", LearnerTurnStats("en", 1.0, 0.9, 900))
    await rec.finish()
    await settle(service)
    assert [(r.item, r.percent) for r in shown] == [("thirty-three.", 82), ("thirty-three.", 100)]


async def test_a_sentence_she_was_cut_off_in_is_not_the_sentence_to_repeat(env):
    service, clock, kiet = env
    m = await mission(service, kiet, "shadowing")
    rec = service.recorder()
    shown = []
    rec.on_round(shown.append)
    await rec.begin(kiet.id, m.id)
    rec.teacher_turn("Say: I like green tea.", interrupted=False)
    rec.learner_turn("I like green tea", LearnerTurnStats("en", 1.0, 0.9, 900))
    rec.teacher_turn("Good! Now say: I like", interrupted=True)  # cut off mid-sentence
    rec.learner_turn("I like green tea", LearnerTurnStats("en", 1.0, 0.9, 900))
    await rec.finish()
    await settle(service)
    assert [(r.item, r.percent) for r in shown] == [
        ("I like green tea.", 100),
        ("I like green tea.", 100),
    ]


async def test_measured_practice_sentences_are_kept_once_the_turn_stands(env):
    service, clock, kiet = env
    m = await mission(service, kiet, "shadowing")
    rec = service.recorder()
    await rec.begin(kiet.id, m.id)
    rec.teacher_turn("Say: I think so.", interrupted=False)
    rec.learner_turn("I think", LearnerTurnStats("en", 1.0, 0.9, 900))
    rec.pronounced(40, "I think so.", ("s→∅", "oʊ→∅"))
    rec.retract_learner_turn()  # they kept talking: that measurement is not the final one
    stats = LearnerTurnStats("en", 2.0, 0.9, 900, speech_s=1.6, pauses=1, runs=2, saw_text=False)
    rec.learner_turn("I think so", stats)
    rec.pronounced(75, "I think so.", ("θ→t",))
    rec.teacher_turn("Almost! Say: I think so.", interrupted=False)
    rec.learner_turn("I think so", LearnerTurnStats("en", 1.5, 0.9, 900))
    rec.pronounced(95, "I think so.", ())
    lesson_id = await rec.finish()  # the last one is kept at the end
    await settle(service)
    attempts = await service.lessons.find_pron_attempts(lesson_id)
    assert [(a.text, a.percent, a.weak) for a in attempts] == [
        ("I think so.", 75, ("θ→t",)),
        ("I think so.", 95, ()),
    ]
    turns = [t for t in await service.lessons.find_turns(lesson_id) if t.who == "learner"]
    assert (turns[0].speech_s, turns[0].pauses, turns[0].runs, turns[0].saw_text) == (
        1.6,
        1,
        2,
        False,
    )
    assert turns[1].speech_s is None and turns[1].saw_text is None


async def test_quick_fire_uses_how_fast_they_answered(env):
    service, clock, kiet = env
    m = await mission(service, kiet, "quick_fire")
    rec = service.recorder()
    shown = []
    rec.on_round(shown.append)
    await rec.begin(kiet.id, m.id)
    for latency, correct in ((1500, "yes"), (5000, "yes"), (800, "no")):
        rec.teacher_turn("Quick question?", interrupted=False)
        rec.learner_turn("answer", LearnerTurnStats("en", 1.0, 0.9, latency))
        rec.round({"kind": "quick", "item": "q", "correct": correct})
    rec.round({"kind": "mystery", "item": "x"})
    await rec.finish()
    await settle(service)
    assert [r.points for r in shown] == [10, 7, 0]


async def test_practising_a_skill_with_a_chosen_challenge(env):
    service, _, kiet = env
    game = await service.roadmap.practice(kiet, "a1.speak.likes", "vocab_guess")
    assert game.type == "vocab_guess"
    from tutor.errors import ValidationFailed

    with pytest.raises(ValidationFailed):
        await service.roadmap.practice(kiet, "a1.speak.likes", "quick_fire")


async def test_story_parts_are_scored_on_what_the_learner_said(env):
    service, clock, kiet = env
    m = await mission(service, kiet, "story_build")
    rec = service.recorder()
    shown = []
    rec.on_round(shown.append)
    await rec.begin(kiet.id, m.id)
    parts = (
        ("Then the dog ran into the kitchen and found a huge cake on the table.", "yes"),
        ("He ate it.", "yes"),
        ("I like pizza very much and my favourite colour is blue.", "no"),
    )
    for said, on_topic in parts:
        rec.teacher_turn("What happens next?", interrupted=False)
        rec.learner_turn(said, LearnerTurnStats("en", 3.0, 0.9, 900))
        rec.round({"kind": "story", "item": "part", "on_topic": on_topic})
    rec.teacher_turn("Something vague.", interrupted=False)
    rec.learner_turn("Where exactly?", LearnerTurnStats("en", 1.0, 0.9, 900))
    rec.round({"kind": "clarify", "item": "Meet me there.", "asked": "yes"})
    await rec.finish()
    await settle(service)
    assert [(r.kind, r.points) for r in shown] == [
        ("story", 10),  # 14 words: an A2 part scores in full from 12
        ("story", 4),  # three words
        ("story", 4),
        ("clarify", 10),
    ]
    assert shown[0].said.startswith("Then the dog") and shown[3].said == "Where exactly?"


async def test_a_sentence_skipped_without_a_try_scores_zero(env):
    service, clock, kiet = env
    m = await mission(service, kiet, "shadowing")
    rec = service.recorder()
    shown = []
    rec.on_round(shown.append)
    await rec.begin(kiet.id, m.id)
    rec.teacher_turn("Say: I like green tea.", interrupted=False)
    rec.learner_turn("I like green tea", LearnerTurnStats("en", 1.0, 0.9, 900))
    rec.teacher_turn("Great! Say: The weather is lovely this afternoon.", interrupted=False)
    rec.learner_turn("next please", LearnerTurnStats("en", 1.0, 0.9, 900))  # not a try
    rec.teacher_turn("Okay! Say: I walk to work.", interrupted=False)  # she moved on
    rec.learner_turn("I walk to work", LearnerTurnStats("en", 1.0, 0.9, 900))
    await rec.finish()
    await settle(service)
    items = [(r.item, r.percent) for r in shown]
    assert ("The weather is lovely this afternoon.", 0) in items  # skipped: counted, at zero
    assert len(items) == 3  # the last sentence, left at the end, is not punished


async def test_the_examiner_decides_the_rounds_not_the_kind_teacher(env):
    """Emma marked every answer right during the game; the grader, reading the transcript, finds
    half of them wrong: the challenge is scored, judged and reported on the grader's verdicts."""
    service, clock, kiet = env
    service.grader._evaluator.report = {
        **service.grader._evaluator.report,
        "round_checks": [
            {"round": n, "verdict": "right" if n % 2 else "wrong", "why_vi": "kiểm tra"}
            for n in range(1, 7)
        ],
    }
    m = await mission(service, kiet, "quick_fire")
    rec = service.recorder()
    await rec.begin(kiet.id, m.id)
    for i in range(6):
        rec.teacher_turn(f"Quick question {i}?", interrupted=False)
        rec.learner_turn("an answer", LearnerTurnStats("en", 1.0, 0.9, 1500))
        rec.round({"kind": "quick", "item": f"q{i}", "correct": "yes"})
    rec.round({"kind": "quick", "item": "no verdict given"})  # a tag without a verdict
    clock[0] += timedelta(minutes=3)
    lesson_id = await rec.finish()
    await settle(service)
    detail = await service.lesson_detail(lesson_id)
    challenge = detail.lesson.report["challenge"]
    assert [i["checked"] for i in challenge["items"]][:6] == ["right", "wrong"] * 3
    assert challenge["items"][6]["points"] == 0  # no verdict from Emma: not a right answer
    assert challenge["score"] < 60 and not challenge["passed"]
    assert detail.lesson.report["mission"]["passed"] is False
    # the grader was shown the rounds to check
    sent = service.grader._evaluator.calls[-1]
    assert len(sent.rounds) == 7 and sent.rounds[0].item == "q0"


async def test_rounds_emma_never_asked_cost_the_learner_nothing(env):
    # a real lesson, 2026-12-03: the learner answered eight times in five minutes and Emma got
    # through two of the rounds; it was judged "failed" and cost XP
    service, clock, kiet = env
    m = await mission(service, kiet, "vocab_guess")  # six words are asked at A2
    rec = service.recorder()
    await rec.begin(kiet.id, m.id)
    for i in range(7):
        rec.teacher_turn(f"Let me explain again, {i}.", interrupted=False)
        rec.learner_turn("okay, I am listening", LearnerTurnStats("en", 2.0, 0.9, 900))
        if i < 3:
            rec.round({"kind": "vocab", "item": f"word{i}", "hints": "0", "solved": "yes"})
    clock[0] += timedelta(minutes=5)
    lesson_id = await rec.finish()
    await settle(service)
    detail = await service.lesson_detail(lesson_id)
    judged = detail.lesson.report["mission"]
    assert judged["void"] is True and judged["passed"] is False and not judged["abandoned"]
    assert "3/6 vòng" in judged["why_vi"] and "không tính" in judged["why_vi"]
    assert detail.xp == ()  # nothing won, nothing lost
    again = await service.roadmap._repo.find_mission(m.id)
    assert (again.status, again.tries) == ("suggested", 0)  # open, and not a try


async def test_a_mission_is_judged_on_the_rounds_it_asked_for_not_on_every_round_played(env):
    service, clock, kiet = env
    m = await mission(service, kiet, "vocab_guess")  # six words, 65 to pass
    rec = service.recorder()
    await rec.begin(kiet.id, m.id)
    # two words lost at the start, then six good ones, then three more that never count
    played = [(5, "no"), (5, "no"), *[(1, "yes")] * 6, *[(5, "no")] * 3]
    for i, (hints, solved) in enumerate(played):
        rec.teacher_turn(f"Define word {i}", interrupted=False)
        rec.learner_turn("my guess", LearnerTurnStats("en", 2.0, 0.9, 900))
        rec.round({"kind": "vocab", "item": f"word{i}", "hints": str(hints), "solved": solved})
    clock[0] += timedelta(minutes=6)
    lesson_id = await rec.finish()
    await settle(service)
    detail = await service.lesson_detail(lesson_id)
    challenge, judged = detail.lesson.report["challenge"], detail.lesson.report["mission"]
    assert (challenge["score"], challenge["rounds"]) == (80, 6)  # six words found after 1 hint
    assert len(challenge["items"]) == 11  # the report still lists every round
    assert judged["passed"] is True and "6 vòng tốt nhất trong 8 vòng đầu" in judged["why_vi"]
    assert [(r.reason, r.delta_requested) for r in detail.xp] == [("mission_done", 40)]
